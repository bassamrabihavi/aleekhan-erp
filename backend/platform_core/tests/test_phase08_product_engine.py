"""PHASE_08 / slice 1 (WORK-AHEAD): inspection, QC decision, release records and holds through the services,
with the booking of Production in the same transaction. Synthetic data only.

N8-5 = DEC-150 is decided (employer card, 2026-12-24 04:36 UTC). The rule for critical defects is DEC-149
(APPROVED, option a, employer 2026-12-24 08:23 UTC); the rules that the module docstrings of the services call
INTERIM are no employer decisions."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest
from django.db import connection

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.errors import AleekhanError
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.production import batches, floor, interfaces, ports, transfers
from platform_core.production.models import (
    BatchOperation,
    BatchTransfer,
    MeasuringInstrument,
    ProductionActivity,
    QcDispositionEntry,
    QcDispositionReversal,
    ReworkOrder,
    WipBalance,
    WorkBatch,
)
from platform_core.production.refusals import R7, reason_of
from platform_core.production.start import Hold
from platform_core.quality import gates
from platform_core.quality import product_models as q
from platform_core.quality.commands import PERMISSION
from platform_core.quality.refusals import R8
from platform_core.quality.services import (
    blocked,
    defects,
    dispositions,
    files,
    goods,
    holds,
    inspections,
    product_reads,
    reads,
    records,
    returns,
    standards,
    uploads,
)

from .phase07_floor import new_line, supervisor
from .phase07_plant import Plant as FloorPlant
from .phase08_product_world import Plant, file_for, receive, unreceive, with_store
from .phase08_world import NOTE, World, refused, world
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db
Record = q.QualityReleaseRecord


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def plant(w: World) -> Plant:
    return Plant(w)


def critical() -> Any:
    return f8.defect(severity="CRITICAL")


# ======================================================================================== the whole path
def test_a_decision_divides_the_pieces_and_production_books_the_same(w: World, plant: Plant) -> None:
    sub = plant.g.submission(10)
    i = plant.start(sub)
    assert (i.kind, i.status, i.required_grade_mapping, i.serial_id) == (
        "PRODUCT",
        "DRAFT",
        "EXACT_CODE",
        plant.g.serial.pk,
    )
    w.do(inspections.record_measurement, w.m, i, characteristic_no=1, sample_no=1, value="2.0")
    w.do(inspections.record_measurement, w.m, i, characteristic_no=2, sample_no=1, visual_result="CONFORMING")
    w.do(inspections.record_measurement, w.m, i, characteristic_no=3, sample_no=1, value="1")
    w.do(inspections.record_defect, w.m, i, defect_id=f8.defect(severity="MINOR").pk, quantity=1,
         evidence_document_revision_ids=file_for(w.m))  # fmt: skip
    w.do(inspections.attach_evidence, w.m, i, evidence_document_revision_ids=file_for(w.m))
    w.do(inspections.propose_grades, w.m, i, lines=[{"grade_id": plant.g.grades["A+"].pk, "quantity": 6}])
    w.do(inspections.submit_inspection, w.m, i, inspected_quantity=10, note=NOTE)
    parts = plant.lines(
        ("RELEASED", "UNDECIDED", 5, "A+"),
        ("REWORK", "UNDECIDED", 2, None),
        ("HOLD", "UNDECIDED", 2, None),
        ("SCRAP", "UNDECIDED", 1, None),
    )
    out = w.do(dispositions.decide, w.a, i, lines=parts, note=NOTE)
    d = q.QualityDisposition.objects.get(pk=out.related["disposition_id"])
    booked = QcDispositionEntry.objects.filter(disposition_id=d.pk).order_by("line_no")
    assert [(b.outcome, b.source, b.qty) for b in booked] == [
        ("RELEASED", "UNDECIDED", 5),
        ("REWORK", "UNDECIDED", 2),
        ("HOLD", "UNDECIDED", 2),
        ("SCRAP", "UNDECIDED", 1),
    ]
    rec = Record.objects.get(disposition=d)
    assert (rec.state, rec.quantity, rec.grade.code, rec.released_by_id) == ("ACTIVE", 5, "A+", w.a.pk)
    assert goods.open_quantity(sub.pk) == (0, 2) and ReworkOrder.objects.filter(qty=2).count() == 1
    # the reworked pieces come back under a new number and are inspected again
    again = plant.g.rework(2)
    assert (again.submission_no, again.parent_submission_id) == (sub.submission_no + 1, sub.pk)
    second = plant.decide(plant.inspect(again), ("RELEASED", "UNDECIDED", 2, "A+"))
    # held pieces are decided later, in a decision of its own
    later = plant.decide(plant.inspect(sub), ("RELEASED", "HELD", 2, "A+"))
    assert (second.sequence_no, later.sequence_no) == (1, 2)
    assert goods.open_quantity(sub.pk) == goods.open_quantity(again.pk) == (0, 0)


def test_a_decision_is_taken_back_whole_with_its_records(w: World, plant: Plant) -> None:
    sub = plant.g.submission(8)
    d = plant.decide(plant.inspect(sub), ("RELEASED", "UNDECIDED", 5, "A+"), ("HOLD", "UNDECIDED", 3, None))
    rec = Record.objects.get(disposition=d)
    h = plant.hold(rec)
    out = w.do(dispositions.reverse, w.a, d, reason=NOTE, evidence_document_revision_ids=file_for(w.a),
               expected_version=d.inspection.row_version)  # fmt: skip
    rec.refresh_from_db()
    h.refresh_from_db()
    assert (rec.state, h.status, goods.open_quantity(sub.pk)) == ("WITHDRAWN", "RECORD_WITHDRAWN", (8, 0))
    assert (
        str(QcDispositionReversal.objects.get(disposition_id=d.pk).reversal_id) == out.related["reversal_id"]
    )
    refused(lambda: plant.reverse(d), R8.DISPOSITION_ALREADY_REVERSED)
    plant.decide(plant.inspect(sub), ("RELEASED", "UNDECIDED", 8, "A+"))  # decided anew


def test_a_middle_gate_releases_without_grade_and_record(w: World) -> None:
    plant = Plant(w, mid_gate=True)
    i = plant.inspect(plant.g.submission(4, "mid"))
    refused(lambda: plant.decide(i, ("RELEASED", "UNDECIDED", 4, "A+")), R8.QUALITY_GATE_NOT_FINAL)
    grade = [{"grade_id": plant.g.grades["A+"].pk, "quantity": 4}]
    refused(
        lambda: w.call(inspections.propose_grades, w.m, i, lines=grade), R8.QUALITY_GATE_NOT_FINAL, at="lines"
    )
    d = plant.decide(i, ("RELEASED", "UNDECIDED", 4, None))
    assert not Record.objects.filter(disposition=d).exists()
    plant.released(4)


# ======================================================================================== all or nothing
def test_nothing_remains_when_production_refuses(
    w: World, plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    from platform_core.production.refusals import refuse

    def no(*_a: Any, **_k: Any) -> None:
        refuse(R7.WORK_ORDER_CLOSED)

    i = plant.inspect(plant.g.submission(4))
    key = uuid.uuid4()
    line = plant.lines(("RELEASED", "UNDECIDED", 4, "A+"))
    with monkeypatch.context() as m:
        m.setattr(interfaces, "apply_quality_disposition", no)
        refused(
            lambda: w.call(dispositions.decide, w.a, i, lines=line, note=NOTE, idempotency_key=key),
            R8.DISPOSITION_IN_USE,
        )
    assert not q.QualityDisposition.objects.exists() and not Record.objects.exists()
    i.refresh_from_db()
    assert i.status == "SUBMITTED"
    w.call(dispositions.decide, w.a, i, lines=line, note=NOTE, idempotency_key=key)  # the key is free again


def test_a_decision_that_production_does_not_book_is_refused(
    w: World, plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P08-INV-31, seen inside the command and not at COMMIT."""
    i = plant.inspect(plant.g.submission(4))
    monkeypatch.setattr(interfaces, "apply_quality_disposition", lambda *a, **k: None)
    refused(lambda: plant.decide(i, ("RELEASED", "UNDECIDED", 4, "A+")), code="STATE_TRANSITION_NOT_ALLOWED")
    assert not q.QualityDisposition.objects.exists()


def test_a_repetition_returns_the_first_answer_and_other_content_is_refused(w: World, plant: Plant) -> None:
    rec = plant.released(6)
    out = w.do(holds.apply_hold, w.o, release_record_id=rec.pk, reason=NOTE)
    h = q.QualityProductHold.objects.get(pk=out.id)
    w.do(holds.release_hold, w.a, h, note=NOTE, evidence_document_revision_ids=file_for(w.a))
    rec.refresh_from_db()
    w.do(records.withdraw, w.a, rec, reason=NOTE)
    assert rec.state == "WITHDRAWN"
    w.do(records.correct, w.a, rec, reason=NOTE, evidence_document_revision_ids=file_for(w.a),
         replacements=[{"grade_id": plant.g.grades["A+"].pk, "quantity": 6}])  # fmt: skip
    i = plant.start(plant.g.submission(3))
    w.do(inspections.cancel_inspection, w.m, i, reason=NOTE)


# ======================================================================================== persons
def test_who_inspected_never_decides(w: World, plant: Plant) -> None:
    """P08-INV-11, DEC-143: starter, recorder, submitter and proposer, each alone."""
    sub, spec = plant.g.submission(4), plant.g.spec.pk  # type: ignore[union-attr]
    i = plant.start(sub, w.a, spec_revision_id=spec)
    plant.answer(i, w.a2)
    w.call(inspections.submit_inspection, w.m, i, inspected_quantity=4, note=NOTE)
    i.refresh_from_db()
    w.call(inspections.propose_grades, w.o, i, lines=[{"grade_id": plant.g.grades["A+"].pk, "quantity": 4}])
    i.refresh_from_db()
    part = ("RELEASED", "UNDECIDED", 4, "A+")
    for who in (w.a, w.a2, w.m, w.o):
        said = refused(partial(plant.decide, i, part, by=who), R8.APPROVER_IS_MAKER)
        assert (
            said.detail == "who inspected the goods does not decide on them"
        )  # not the word of the database
    d = plant.decide(i, part, by=holder("syn_quality_all", "quality_manager"))
    rec = Record.objects.get(disposition=d)
    refused(lambda: w.call(records.withdraw, w.a2, rec, reason=NOTE), R8.APPROVER_IS_MAKER)
    refused(lambda: plant.reverse(d, w.m), R8.APPROVER_IS_MAKER)
    h = plant.hold(rec, holder("syn_quality_all"))
    refused(lambda: w.call(holds.release_hold, w.o, h, note=NOTE), R8.APPROVER_IS_MAKER)


def test_who_applied_a_hold_does_not_lift_it(w: World, plant: Plant) -> None:
    h = plant.hold(plant.released(3), w.a2)
    refused(lambda: w.call(holds.release_hold, w.a2, h, note=NOTE), R8.HOLD_RELEASED_BY_APPLIER)
    w.call(holds.release_hold, w.a, h, note=NOTE)


def test_who_submitted_the_pieces_does_not_decide_them(w: World, plant: Plant) -> None:
    sub = plant.g.submission(4)
    i = plant.inspect(sub)
    from platform_core.identity.models import User

    from .phase07_floor import as_owner

    with as_owner(), connection.cursor() as cur:
        cur.execute(
            "UPDATE production_posting SET recorded_by_id = %s WHERE id = %s", [w.a.pk, sub.transaction_id]
        )
    assert User.objects.filter(pk=w.a.pk).exists()
    refused(lambda: plant.decide(i, ("RELEASED", "UNDECIDED", 4, "A+")), R8.APPROVER_IS_MAKER)


def test_no_role_without_a_cell_reaches_the_product_part() -> None:
    """403 for every command and read, also with fresh MFA. The hand-over of the store opens none of them."""
    who = holder("employee", "operator_terminal", "warehouse_manager", "production_manager").caller
    x, key = uuid.uuid4(), uuid.uuid4()
    kw: dict[str, Any] = {"idempotency_key": key}
    v = {"expected_version": 1, **kw}
    calls: dict[str, Callable[[], Any]] = {
        "startProductInspection": lambda: inspections.start_product_inspection(who, qc_submission_id=x, **kw),
        "startReturnInspection": lambda: inspections.start_return_inspection(
            who, return_reinspection_id=x, **kw
        ),
        "recordInspectionMeasurement": lambda: inspections.record_measurement(
            who, x, characteristic_no=1, sample_no=1, **kw
        ),
        "recordInspectionDefect": lambda: inspections.record_defect(who, x, defect_id=x, quantity=1, **kw),
        "attachInspectionEvidence": lambda: inspections.attach_evidence(
            who, x, evidence_document_revision_ids=[x], **v
        ),
        "submitInspection": lambda: inspections.submit_inspection(
            who, x, inspected_quantity=1, note=NOTE, **v
        ),
        "cancelInspection": lambda: inspections.cancel_inspection(who, x, reason=NOTE, **v),
        "proposeActualGrades": lambda: inspections.propose_grades(who, x, lines=[], **v),
        "decideQcDisposition": lambda: dispositions.decide(who, x, lines=[], note=NOTE, **v),
        "reverseQcDisposition": lambda: dispositions.reverse(
            who, x, reason=NOTE, evidence_document_revision_ids=[x], **v
        ),
        "withdrawReleaseRecord": lambda: records.withdraw(who, x, reason=NOTE, **v),
        "correctReleaseRecord": lambda: records.correct(
            who, x, reason=NOTE, evidence_document_revision_ids=[x], replacements=[], **v
        ),
        "applyProductHold": lambda: holds.apply_hold(who, release_record_id=x, reason=NOTE, **kw),
        "releaseProductHold": lambda: holds.release_hold(who, x, note=NOTE, **v),
        "decideReturnDisposition": lambda: returns.decide_return(
            who, x, parts=[], note=NOTE, inspection_version=1, **v
        ),
        "decideBlockedGoods": lambda: blocked.decide_blocked(
            who, product_hold_id=x, kind="SCRAP", quantity=1, reason=NOTE, **v
        ),
        "endBlockedGoodsDisposition": lambda: blocked.end_blocked(who, x, reason=NOTE, **v),
    }
    from .phase08_names import V81

    lots = {"startIncomingInspection", "decideIncomingInspection"}  # test_phase08_lot_inspection
    files = {op for op, action in PERMISSION.items() if action == uploads.RIGHT}  # test_api_phase08_uploads
    assert set(calls) == {op for op, action in PERMISSION.items() if action in V81.PERMISSIONS} - lots - files
    for kind in ("inspection", "release_record", "product_hold", "return_reinspection", "blocked_goods"):
        calls[kind] = partial(reads.get_record, who, kind, x)
    calls["submissions"] = lambda: product_reads.submissions_to_inspect(who)
    calls["decision"] = lambda: product_reads.decision(who, x)
    calls["status"] = lambda: product_reads.release_status(who, x)
    calls["allowance"] = lambda: product_reads.grade_allowance(who, x, x)
    calls["replaced"] = lambda: product_reads.replaced_criticals(who, x)
    calls["uncorrected"] = lambda: product_reads.uncorrected(who)
    for name, call in calls.items():
        refused(call, code="ACCESS_DENIED")
        assert name
    assert ports.quality_rights() == ports.QualityRights(
        "quality.qc_disposition.decide",
        "quality.qc_disposition.reverse",
        "quality.blocked_goods.hand_over",
    )


def test_decisions_need_fresh_mfa_and_an_unknown_id_is_not_found(w: World, plant: Plant) -> None:
    i = plant.inspect(plant.g.submission(2))
    late = holder("syn_quality_all", "quality_manager", mfa=False)
    line = plant.lines(("HOLD", "UNDECIDED", 2, None))
    refused(lambda: w.call(dispositions.decide, late, i, lines=line, note=NOTE), code="MFA_REQUIRED")
    for fn, kw in (
        (dispositions.decide, {"lines": line, "note": NOTE}),
        (records.withdraw, {"reason": NOTE}),
    ):
        refused(
            partial(fn, w.a.caller, uuid.uuid4(), expected_version=1, idempotency_key=uuid.uuid4(), **kw),
            code="NOT_FOUND",
        )
    refused(
        lambda: w.call(
            dispositions.decide, w.a, i, lines=line, note=NOTE, expected_version=i.row_version - 1
        ),
        code="VERSION_CONFLICT",
    )
    refused(
        lambda: w.call(dispositions.decide, w.a, i, lines=line, note=NOTE, expected_version=None),
        code="PRECONDITION_REQUIRED",
    )
    refused(
        lambda: w.call(dispositions.decide, w.a, i, lines=line, note=NOTE, idempotency_key=None),
        code="IDEMPOTENCY_KEY_REQUIRED",
    )


def test_the_decision_n8_5_is_a_switch(w: World, plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    sub = plant.g.submission(2)
    i = plant.inspect(sub)
    monkeypatch.setattr(gates, "APPROVED_GATES", {})
    refused(lambda: plant.decide(i, ("HOLD", "UNDECIDED", 2, None)), R8.QC_HANDOVER_NOT_DECIDED)
    refused(lambda: plant.start(sub), R8.QC_HANDOVER_NOT_DECIDED)


# ======================================================================================== inspection
def test_one_open_inspection_and_only_open_pieces(w: World, plant: Plant) -> None:
    sub = plant.g.submission(4)
    i = plant.start(sub)
    refused(lambda: plant.start(sub), R8.INSPECTION_ALREADY_OPEN)
    refused(lambda: plant.decide(i, ("HOLD", "UNDECIDED", 4, None)), R8.INSPECTION_NOT_SUBMITTED)
    plant.answer(i)
    for n in (3, 5):  # N8-3: every piece without an approved sampling table, never more than there are
        refused(
            partial(w.call, inspections.submit_inspection, w.m, i, inspected_quantity=n, note=NOTE),
            R8.INSPECTED_QUANTITY_INVALID,
        )
    w.call(inspections.submit_inspection, w.m, i, inspected_quantity=4, note=NOTE)
    i.refresh_from_db()
    refused(
        lambda: w.call(inspections.record_measurement, w.m, i, characteristic_no=1, sample_no=2, value="2"),
        R8.INSPECTION_NOT_DRAFT,
    )
    plant.decide(i, ("SCRAP", "UNDECIDED", 4, None))
    refused(lambda: plant.start(sub), R8.SUBMISSION_NOTHING_OPEN)
    refused(
        lambda: w.call(
            inspections.cancel_inspection, w.m, i, reason=NOTE, expected_version=i.row_version + 1
        ),
        R8.STATE_NOT_ALLOWED,
    )


def test_a_sampling_table_allows_fewer_pieces(w: World) -> None:
    plant = Plant(w, sample=(20, 2))
    i = plant.start(plant.g.submission(8))
    assert i.sample_plan_revision_id is not None
    plant.answer(i)
    refused(
        lambda: w.call(inspections.submit_inspection, w.m, i, inspected_quantity=1, note=NOTE),
        R8.INSPECTED_QUANTITY_INVALID,
    )
    w.call(inspections.submit_inspection, w.m, i, inspected_quantity=2, note=NOTE)
    i.refresh_from_db()
    plant.decide(i, ("RELEASED", "UNDECIDED", 8, "A+"))


def test_values_are_judged_by_the_standard_and_replaced_not_changed(w: World, plant: Plant) -> None:
    i = plant.start(plant.g.submission(3))

    def value(no: int, **kw: Any) -> q.QualityMeasurement:
        out = w.call(inspections.record_measurement, w.m, i, characteristic_no=no, sample_no=1, **kw)
        return q.QualityMeasurement.objects.get(pk=out.related["measurement_id"])

    refused(lambda: value(1, value=2.0), R8.INVALID)  # a float
    refused(lambda: value(1), R8.REQUIRED)
    refused(lambda: value(1, value="2", uom="cm"), R8.UNIT_MISMATCH)
    refused(lambda: value(9, value="2"), R8.SUBJECT_REFERENCE_MISMATCH)
    refused(lambda: value(2, value="2"), R8.REQUIRED)
    bad = value(1, value="2.51")
    assert (bad.judgement, bad.instrument_calibration) == ("OUTSIDE", "NOT_REQUIRED")
    assert [value(2, visual_result="CONFORMING").judgement] == ["WITHIN"]
    free = value(3, value="7")
    assert (free.judgement, free.instrument_calibration) == ("NOT_JUDGED", "NOT_VERIFIED")
    refused(lambda: value(1, value="2"), code="VALIDATION_FAILED")  # the same piece twice
    i.refresh_from_db()
    w.call(inspections.submit_inspection, w.m, i, inspected_quantity=3, note=NOTE)
    i.refresh_from_db()
    refused(lambda: plant.decide(i, ("RELEASED", "UNDECIDED", 3, "A+")), R8.MEASUREMENT_OUTSIDE_LIMITS)
    plant.decide(i, ("HOLD", "UNDECIDED", 3, None))


def test_a_corrected_value_clears_the_grade_and_an_instrument_shows_its_true_state(
    w: World, plant: Plant
) -> None:
    i = plant.start(plant.g.submission(3))
    tool = MeasuringInstrument.objects.create(
        instrument_no="SYN-GAUGE", title_fa="SYN", created_by_id=w.m.pk, updated_by_id=w.m.pk
    )
    one = w.call(inspections.record_measurement, w.m, i, characteristic_no=1, sample_no=1, value="9")
    old = one.related["measurement_id"]
    w.call(
        inspections.record_measurement,
        w.m,
        i,
        characteristic_no=1,
        sample_no=1,
        value="2",
        supersedes_measurement_id=old,
    )
    w.call(
        inspections.record_measurement, w.m, i, characteristic_no=2, sample_no=1, visual_result="CONFORMING"
    )
    w.call(
        inspections.record_measurement,
        w.m,
        i,
        characteristic_no=3,
        sample_no=1,
        value="1",
        instrument_id=tool.pk,
    )
    assert q.QualityMeasurement.objects.get(instrument=tool).instrument_calibration == "NEVER_CALIBRATED"
    i.refresh_from_db()
    w.call(inspections.submit_inspection, w.m, i, inspected_quantity=3, note=NOTE)
    i.refresh_from_db()
    plant.decide(i, ("RELEASED", "UNDECIDED", 3, "A+"))  # the effect of the state is N8-7, open


def test_no_grade_without_all_values_or_without_a_standard(w: World, plant: Plant) -> None:
    sub = plant.g.submission(3)
    i = plant.inspect(sub, answered=False)
    refused(lambda: plant.decide(i, ("RELEASED", "UNDECIDED", 3, "A+")), R8.MEASUREMENTS_INCOMPLETE)
    plant.decide(i, ("HOLD", "UNDECIDED", 3, None))
    # nobody starts without it by mistake while the customer has one in force (the system chooses none,
    # DEC-019 Q5 is open)
    refused(partial(plant.start, sub, spec_revision_id=None), R8.REQUIRED, at="spec_revision_id")
    assert plant.g.spec is not None
    f8.end_revision(plant.g.spec, "RETIRED")
    plain = plant.start(sub, spec_revision_id=None)
    refused(
        lambda: w.call(
            inspections.record_measurement, w.m, plain, characteristic_no=1, sample_no=1, value="2"
        ),
        R8.NO_APPROVED_SPEC,
    )
    w.call(inspections.submit_inspection, w.m, plain, inspected_quantity=3, note=NOTE)
    plain.refresh_from_db()
    at = "lines[0].grade_id"
    refused(lambda: plant.decide(plain, ("RELEASED", "HELD", 3, "A+")), R8.NO_APPROVED_SPEC, at=at)
    plant.decide(plain, ("REWORK", "HELD", 3, None))  # needs no standard


def test_a_standard_of_others_makes_no_standard_compulsory(w: World) -> None:
    """REV-1381: one of another customer or of another kind of product cannot be named here, so it must not be
    asked for; the inspection would never start."""
    plant = Plant(w, standard=False)
    sub, serial = plant.g.submission(3), plant.g.serial
    own_kind = serial.style_revision.style.product.product_type

    def in_force(**scope: Any) -> None:
        f8.approve_revision(f8.submit(f8.spec_revision(f8.spec(**scope))))

    in_force()  # another customer, all his products
    in_force(product_class=own_kind)
    in_force(customer=serial.customer, product_class=f2.product_type())
    assert not standards.product_standard_in_force(serial)
    i = plant.start(sub, spec_revision_id=None)
    assert i.spec_revision_id is None
    in_force(customer=serial.customer, product_class=own_kind)
    assert standards.product_standard_in_force(serial)


def test_a_grade_that_the_standard_does_not_name_is_not_given(w: World) -> None:
    """DEC-019 Q3: no fallback."""
    grades = f8.product_grades()
    plant = Plant(w, required="A", grades={c: grades[c] for c in ("A+", "A")})
    i = plant.inspect(plant.g.submission(3))
    rows = [{"kind": "RELEASED", "source": "UNDECIDED", "quantity": 3, "grade_id": grades["B"].pk}]
    refused(
        lambda: w.call(dispositions.decide, w.a, i, lines=rows, note=NOTE),
        R8.NO_APPROVED_SPEC,
        at="lines[0].grade_id",
    )


def test_only_the_standard_of_the_customer_in_force_is_pinned(w: World, plant: Plant) -> None:
    sub = plant.g.submission(3)
    other = p.Goods(grades=plant.g.grades).spec
    draft = f8.spec_revision(f8.spec())
    for spec in (other.pk, draft.pk, uuid.uuid4()):  # type: ignore[union-attr]
        refused(partial(plant.start, sub, spec_revision_id=spec), R8.NO_APPROVED_SPEC)


# ======================================================================================== critical defects
def test_a_critical_defect_always_holds_the_work(w: World, plant: Plant) -> None:
    """DEC-149. The hold ends by the decision of another person, never by a submission (REV-1330)."""
    port = ports._connected.quality
    assert port is not None
    sub = plant.g.submission(5)
    batch = plant.g.batch.pk

    def state() -> Hold:
        return ports.batch_hold(w.nobody.caller, batch)

    assert state() == Hold.CLEAR and ports.batch_hold(w.nobody.caller, uuid.uuid4()) == Hold.UNKNOWN
    i = plant.start(sub)
    plant.answer(i)
    code = critical()
    out = w.call(inspections.record_defect, w.m, i, defect_id=code.pk, quantity=1)
    row = q.QualityInspectionDefect.objects.get(pk=out.related["inspection_defect_id"])
    assert row.severity == "CRITICAL" and state() == Hold.ON_HOLD
    refused(
        lambda: w.call(inspections.cancel_inspection, w.m, i, reason=NOTE, expected_version=out.row_version),
        R8.CRITICAL_DEFECT_HOLDS_WORK,
    )
    w.call(
        inspections.submit_inspection,
        w.m,
        i,
        inspected_quantity=5,
        note=NOTE,
        expected_version=out.row_version,
    )
    i.refresh_from_db()
    for parts in (
        [("RELEASED", "UNDECIDED", 4, "A+"), ("SCRAP", "UNDECIDED", 1, None)],
        [("RELEASED", "UNDECIDED", 1, "A+")],
    ):
        refused(partial(plant.decide, i, *parts), R8.CRITICAL_DEFECT_HOLDS_WORK)
    plant.open_case()
    # the bad piece is scrapped, the others are not held by name; the work still is
    d = plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))
    assert goods.open_quantity(sub.pk) == (4, 0) and state() == Hold.ON_HOLD
    plant.reverse(d)
    assert state() == Hold.ON_HOLD
    clean = plant.start(sub)
    assert state() == Hold.ON_HOLD  # a new inspection that only began clears nothing
    plant.answer(clean)
    w.call(inspections.submit_inspection, w.m, clean, inspected_quantity=5, note=NOTE)
    assert state() == Hold.ON_HOLD  # nobody decided yet
    clean.refresh_from_db()
    d = plant.decide(clean, ("RELEASED", "UNDECIDED", 4, "A+"))
    assert goods.open_quantity(sub.pk) == (1, 0) and state() == Hold.CLEAR
    plant.reverse(d)
    assert state() == Hold.ON_HOLD  # the decision that ended it is gone


def test_a_wrong_critical_entry_is_replaced_while_the_inspection_is_a_draft(w: World, plant: Plant) -> None:
    i = plant.start(plant.g.submission(2))
    plant.answer(i)
    wrong = w.call(inspections.record_defect, w.m, i, defect_id=critical().pk, quantity=1)
    w.call(inspections.record_defect, w.m, i, defect_id=f8.defect(severity="MINOR").pk, quantity=1,
           supersedes_inspection_defect_id=wrong.related["inspection_defect_id"])  # fmt: skip
    i.refresh_from_db()
    w.call(inspections.submit_inspection, w.m, i, inspected_quantity=2, note=NOTE)
    i.refresh_from_db()
    plant.open_case()  # INTERIM: a replaced entry needs a case as well
    plant.decide(i, ("RELEASED", "UNDECIDED", 2, "A+"))


def test_only_approved_defects_of_products_and_the_manager_approves_them(w: World, plant: Plant) -> None:
    i = plant.start(plant.g.submission(2))
    proposed = f8.defect(approved=False)

    def note(d: Any) -> Any:
        return w.call(inspections.record_defect, w.m, i, defect_id=d.pk, quantity=1)

    refused(lambda: note(proposed), R8.DEFECT_CODE_NOT_APPROVED, at="defect_id")
    of_materials = f8.defect(applies_to="MATERIAL")
    refused(lambda: note(of_materials), R8.SUBJECT_REFERENCE_MISMATCH, at="defect_id")
    boss = holder("quality_manager")  # the role of the shipped matrix
    w.do(defects.approve_defect, boss, proposed, note=NOTE)
    note(proposed)


# ======================================================================================== quantities and
# grades
def test_a_decision_never_takes_more_than_there_is(w: World, plant: Plant) -> None:
    sub = plant.g.submission(6)
    i = plant.inspect(sub)
    cases: list[tuple[list[Any], R8]] = [
        ([("HOLD", "UNDECIDED", 7, None)], R8.DISPOSITION_EXCEEDS_UNDECIDED),
        ([("HOLD", "UNDECIDED", 4, None), ("SCRAP", "UNDECIDED", 3, None)], R8.DISPOSITION_EXCEEDS_UNDECIDED),
        ([("SCRAP", "HELD", 1, None)], R8.DISPOSITION_EXCEEDS_HELD),
        ([("HOLD", "UNDECIDED", 1, None), ("SCRAP", "HELD", 1, None)], R8.DISPOSITION_EXCEEDS_HELD),
        ([("HOLD", "HELD", 1, None)], R8.HELD_UNITS_ALREADY_HELD),
        ([("SCRAP", "UNDECIDED", 0, None)], R8.INVALID),
        ([], R8.REQUIRED),
        ([("SCRAP", "UNDECIDED", 1, "A+")], R8.INVALID),
    ]
    for parts, why in cases:
        exceeds = why in (R8.DISPOSITION_EXCEEDS_UNDECIDED, R8.DISPOSITION_EXCEEDS_HELD)
        refused(partial(plant.decide, i, *parts), why, at="lines" if exceeds else None)
    refused(
        lambda: w.call(
            dispositions.decide,
            w.a,
            i,
            note=NOTE,
            lines=[{"kind": "RELEASED", "source": "UNDECIDED", "quantity": 1}],
        ),
        R8.REQUIRED,
    )
    plant.decide(i, ("HOLD", "UNDECIDED", 2, None))
    j = plant.inspect(sub)  # 4 undecided, 2 held
    refused(lambda: plant.decide(j, ("SCRAP", "HELD", 3, None)), R8.DISPOSITION_EXCEEDS_HELD)
    plant.decide(j, ("SCRAP", "HELD", 2, None), ("RELEASED", "UNDECIDED", 4, "A+"))


def test_a_lower_grade_needs_the_named_permit_with_room(w: World, plant: Plant) -> None:
    dp = plant.g.permit("A", 5)
    i = plant.inspect(plant.g.submission(8))
    refused(lambda: plant.decide(i, ("RELEASED", "UNDECIDED", 3, "A")), R8.DEVIATION_PERMIT_NOT_NAMED)
    named = plant.lines(("RELEASED", "UNDECIDED", 1, "B"))
    named[0]["deviation_permit_id"] = dp.pk  # a permit for A covers no B
    at = "lines[0].deviation_permit_id"
    refused(
        lambda: w.call(dispositions.decide, w.a, i, lines=named, note=NOTE),
        R8.DEVIATION_DOES_NOT_MATCH,
        at=at,
    )
    named = plant.lines(("RELEASED", "UNDECIDED", 1, "A+"))
    named[0]["deviation_permit_id"] = dp.pk
    at = "lines[0].deviation_permit_id"
    refused(
        lambda: w.call(dispositions.decide, w.a, i, lines=named, note=NOTE),
        R8.DEVIATION_DOES_NOT_MATCH,
        at=at,
    )
    two = [("RELEASED", "UNDECIDED", 3, "A"), ("RELEASED", "UNDECIDED", 3, "A")]
    at = "lines[1].deviation_permit_id"  # together 6 of 5: the second line is one too many
    refused(lambda: plant.decide(i, *two, permit=dp), R8.DEVIATION_QUANTITY_EXCEEDED, at=at)
    d = plant.decide(
        i,
        ("RELEASED", "UNDECIDED", 3, "A"),
        ("RELEASED", "UNDECIDED", 2, "A"),
        ("RELEASED", "UNDECIDED", 3, "A+"),
        permit=dp,
    )
    assert Record.objects.filter(disposition=d, deviation_permit=dp).count() == 2
    given = product_reads.grade_allowance(w.a.caller, plant.g.serial.pk, plant.g.grades["A"].pk)
    assert (given.verdict, given.allowed_quantity, given.permit_remaining_quantity) == (
        "ALLOWED_BY_PERMIT",
        5,
        0,
    )
    plant.reverse(d)
    given = product_reads.grade_allowance(w.a.caller, plant.g.serial.pk, plant.g.grades["A"].pk)
    assert (given.allowed_quantity, given.permit_remaining_quantity) == (0, 5)  # the room is back


def test_an_order_without_a_known_grade_releases_nothing(w: World) -> None:
    for text in (None, "SYN-UNKNOWN"):
        plant = Plant(
            w, required=text, grades=f8.product_grades() if text is None else {g.code: g for g in _grades()}
        )
        i = plant.inspect(plant.g.submission(2))
        assert i.required_grade_mapping == ("NO_REQUIREMENT" if text is None else "NOT_MAPPED")
        refused(lambda: plant.decide(i, ("RELEASED", "UNDECIDED", 2, "A+")), R8.REQUIRED_GRADE_NOT_MAPPED)  # noqa: B023
        plant.decide(i, ("HOLD", "UNDECIDED", 2, None))


def _grades() -> Any:
    from platform_core.quality.models import QualityGrade

    return QualityGrade.objects.filter(applies_to="PRODUCT", status="APPROVED").order_by("rank")


# ======================================================================================== release records,
# holds
def test_a_received_record_is_neither_withdrawn_nor_reversed(w: World, plant: Plant) -> None:
    with with_store():
        d = plant.decide(plant.inspect(plant.g.submission(5)), ("RELEASED", "UNDECIDED", 5, "A+"))
        rec = Record.objects.get(disposition=d)
        plant.g.tell(d)  # packed
        receipt = receive(rec, 2)
        refused(lambda: w.call(records.withdraw, w.a, rec, reason=NOTE), R8.RELEASE_RECORD_IN_USE)
        refused(lambda: plant.reverse(d), R8.DISPOSITION_IN_USE)
        unreceive(receipt)
        w.call(records.withdraw, w.a, rec, reason=NOTE)
        rec.refresh_from_db()
        assert rec.state == "WITHDRAWN"
        refused(lambda: w.call(records.withdraw, w.a, rec, reason=NOTE), R8.RELEASE_RECORD_WITHDRAWN)
        refused(lambda: receive(rec, 1), code="STATE_TRANSITION_NOT_ALLOWED")
        refused(lambda: plant.reverse(d), R8.DISPOSITION_IN_USE)  # packed: production says no
    assert [r.pk for r in product_reads.uncorrected(w.a.caller)] == [rec.pk]


def test_a_correction_replaces_exactly_the_pieces_with_the_same_or_a_lower_grade(w: World) -> None:
    plant = Plant(w, required="B")
    g = plant.g.grades
    rec = plant.released(6, "A")

    def fix(rec: Any, *parts: tuple[str, int], **kw: Any) -> Any:
        rows = [{"grade_id": g[c].pk, "quantity": n} for c, n in parts]
        kw.setdefault("evidence_document_revision_ids", file_for(w.a))
        return w.call(records.correct, w.a, rec, reason=NOTE, replacements=rows, **kw)

    refused(lambda: fix(rec, ("B", 5)), R8.QUANTITY_SUM_MISMATCH, at="replacements")
    refused(lambda: fix(rec, ("B", 3), ("A+", 3)), R8.CORRECTION_GRADE_HIGHER, at="replacements[1].grade_id")
    refused(lambda: fix(rec, ("C", 6)), R8.DEVIATION_PERMIT_NOT_NAMED)
    refused(lambda: fix(rec, ("B", 6), evidence_document_revision_ids=[]), R8.NCR_EVIDENCE_MISSING)
    fix(rec, ("B", 4), ("A", 2))
    new = Record.objects.filter(replaces=rec).order_by("quantity")
    assert [(r.grade.code, r.quantity, r.disposition_id, r.origin) for r in new] == [
        ("A", 2, rec.disposition_id, "CORRECTION"),
        ("B", 4, rec.disposition_id, "CORRECTION"),
    ]
    rec.refresh_from_db()
    refused(lambda: fix(rec, ("B", 6)), R8.RELEASE_RECORD_WITHDRAWN)
    assert not product_reads.uncorrected(w.a.caller).exists()
    assert rec.disposition is not None
    plant.reverse(rec.disposition)  # takes the corrections back as well
    assert not Record.objects.exclude(state="WITHDRAWN").exists()
    last = Record.objects.filter(replaces=rec).latest("quantity")
    refused(lambda: fix(last, ("B", 4)), R8.DISPOSITION_ALREADY_REVERSED)


def test_the_part_that_is_not_received_is_corrected_under_a_hold(w: World) -> None:
    plant = Plant(w, required="B")
    with with_store():
        rec = plant.released(6, "A")
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        receive(rec, 2)
        rows = [{"grade_id": plant.g.grades["B"].pk, "quantity": 3}]

        def fix(rows: Any = rows) -> Any:
            rec.refresh_from_db()
            return w.call(
                records.correct,
                w.a,
                rec,
                reason=NOTE,
                replacements=rows,
                evidence_document_revision_ids=file_for(w.a),
            )

        refused(fix, R8.RELEASE_RECORD_IN_USE)  # not held
        plant.hold(rec)
        refused(
            lambda: fix([{**rows[0], "quantity": 5}]), R8.RELEASE_RECORD_IN_USE
        )  # one of them is received
        fix()
        rec.refresh_from_db()
        assert (rec.state, rec.closed_for_receipt_quantity) == ("ON_HOLD", 3)
        new = Record.objects.get(replaces=rec)
        receive(new, 3)
        w.call(holds.release_hold, w.a, q.QualityProductHold.objects.get(release_record=rec), note=NOTE)
        refused(lambda: receive(rec, 2), code="STATE_TRANSITION_NOT_ALLOWED")
        receive(rec, 1)


def test_a_split_record_without_a_receipt_goes_back_with_its_decision(w: World) -> None:
    """After a part was replaced and the receipt taken back, only the whole decision is reversed."""
    plant = Plant(w, required="B")
    with with_store():
        rec = plant.released(6, "A")
        d = rec.disposition
        assert d is not None
        plant.g.tell(d)
        receipt = receive(rec, 2)
        plant.hold(rec)
        files = file_for(w.a)

        def fix(qty: int) -> Any:
            rec.refresh_from_db()
            rows = [{"grade_id": plant.g.grades["B"].pk, "quantity": qty}]
            kw = {"replacements": rows, "evidence_document_revision_ids": files}
            return w.call(records.correct, w.a, rec, reason=NOTE, **kw)

        fix(3)
        unreceive(receipt)
        for qty in (3, 6):
            refused(partial(fix, qty), R8.RELEASE_RECORD_IN_USE)
        refused(lambda: w.call(records.withdraw, w.a, rec, reason=NOTE), R8.RELEASE_RECORD_IN_USE)
        receipt = receive(Record.objects.get(replaces=rec), 1)
        refused(lambda: plant.reverse(d), R8.DISPOSITION_IN_USE)


def test_a_hold_stops_receipt_and_start_and_is_lifted_once(w: World, plant: Plant) -> None:
    with with_store():
        rec = plant.released(4)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        h = plant.hold(rec)
        batch = plant.g.batch.pk
        other = plant.released(3)
        assert other.disposition is not None
        plant.g.tell(other.disposition)
        assert ports.batch_hold(w.nobody.caller, batch) == Hold.CLEAR  # it stops its own record only
        receive(other, 3)
        refused(lambda: plant.hold(rec), R8.PRODUCT_ON_HOLD)
        refused(lambda: receive(rec, 1), code="STATE_TRANSITION_NOT_ALLOWED")
        w.call(holds.release_hold, w.a, h, note=NOTE)
        h.refresh_from_db()
        refused(lambda: w.call(holds.release_hold, w.a, h, note=NOTE), R8.RELEASE_NOT_ON_HOLD)
        receive(rec, 1)
    w2 = plant.released(2)
    w.call(records.withdraw, w.a, w2, reason=NOTE)
    refused(lambda: plant.hold(w2), R8.RELEASE_RECORD_WITHDRAWN)


class Shop:
    """The people and lines of PHASE_07 on the order of ``plant``: gate and packing on two lines.
    Made before the first piece, because an operation with units keeps its line."""

    def __init__(self, plant: Plant) -> None:
        g, self.near, self.far = plant.g, new_line(), new_line()
        self.pm = with_role("production_manager")[1]
        self.sup, self.packers = supervisor(self.near), supervisor(self.far)
        self.packer, _member = FloorPlant.person(self.far)
        self.batch, self.ops = g.batch.pk, g.ops
        for line, names in ((self.near, ("cut", "gate")), (self.far, ("pack",))):
            batches.assign_batch_line(
                self.pm,
                self.batch,
                line_id=line.pk,
                batch_operation_ids=[self.op(n).pk for n in names],
                expected_version=WorkBatch.objects.get(pk=self.batch).row_version,
                reason=NOTE,
            )

    def op(self, name: str) -> BatchOperation:
        return BatchOperation.objects.get(work_batch=self.batch, opc_operation=self.ops[name])

    def give(self, qty: int) -> BatchTransfer:
        t = transfers.propose_transfer(
            self.sup, self.batch, to_line_id=self.far.pk, qty=qty, idempotency_key=uuid.uuid4().hex
        )
        return transfers.receive_transfer(
            self.packers, t.pk, received_qty=qty, expected_version=t.row_version
        )

    def start(self) -> ProductionActivity:
        return floor.start_operation(self.packer, self.op("pack").pk, idempotency_key=uuid.uuid4().hex)

    def pack(self, a: ProductionActivity, qty: int) -> Any:
        return floor.record_output(self.packer, a.pk, good_qty=qty, idempotency_key=uuid.uuid4().hex)


def test_held_pieces_stop_only_themselves(w: World, plant: Plant) -> None:
    """DEC-150: 5 good pieces go on to the next line, are packed and received; the 3 held ones do not move."""
    shop, first = Shop(plant), plant.released(2)
    with with_store():
        shop.give(2)
        a = shop.start()
        sub = plant.g.submission(6)
        i = plant.inspect(sub)
        d = plant.decide(i, ("HOLD", "UNDECIDED", 3, None), ("RELEASED", "UNDECIDED", 3, "A+"))
        assert ports.batch_hold(w.nobody.caller, plant.g.batch.pk) == Hold.CLEAR
        with pytest.raises(AleekhanError) as exc:
            shop.give(4)
        assert reason_of(exc.value) == R7.COMPLETE_SETS_EXCEEDED
        shop.give(3)
        shop.pack(a, 5)
        with pytest.raises(AleekhanError) as exc:
            shop.pack(a, 1)
        assert reason_of(exc.value) == R7.OUTPUT_EXCEEDS_INPUT
        receive(first, 2)
        receive(Record.objects.get(disposition=d), 3)
        assert goods.open_quantity(sub.pk) == (0, 3)


def test_a_start_goes_on_beside_held_pieces(w: World, plant: Plant) -> None:
    """DEC-150, both sides: Quality says CLEAR and Production counts held pieces as no work."""
    shop, sub = Shop(plant), plant.g.submission(6)
    plant.decide(plant.inspect(sub), ("HOLD", "UNDECIDED", 3, None), ("RELEASED", "UNDECIDED", 3, "A+"))
    with with_store():
        shop.give(3)
        assert ports.batch_hold(w.nobody.caller, plant.g.batch.pk) == Hold.CLEAR
        a = shop.start()
        shop.pack(a, 3)
        with pytest.raises(AleekhanError) as exc:
            shop.pack(a, 1)  # a held one
        assert reason_of(exc.value) == R7.OUTPUT_EXCEEDS_INPUT


def test_a_critical_defect_stops_the_good_pieces_as_well(w: World, plant: Plant) -> None:
    """DEC-149."""
    shop = Shop(plant)
    plant.released(2)
    with with_store():
        i = plant.start(plant.g.submission(3))
        w.call(inspections.record_defect, w.m, i, defect_id=critical().pk, quantity=1)
        for act in (lambda: shop.give(2), shop.start):
            with pytest.raises(AleekhanError) as exc:
                act()
            assert R7.BATCH_ON_QUALITY_HOLD in {e.code for e in exc.value.errors}


# ======================================================================================== reads
def test_reads(w: World, plant: Plant) -> None:
    sub = plant.g.submission(6)
    waiting = product_reads.submissions_to_inspect(w.m.caller)
    assert [(x.submission.pk, x.undecided, x.held) for x in waiting] == [(sub.pk, 6, 0)]
    i = plant.start(sub)
    plant.answer(i)
    for n in (5, 4):
        w.call(
            inspections.propose_grades, w.m, i, lines=[{"grade_id": plant.g.grades["A+"].pk, "quantity": n}]
        )
        i.refresh_from_db()
    refused(
        lambda: w.call(
            inspections.propose_grades, w.m, i, lines=[{"grade_id": plant.g.grades["A+"].pk, "quantity": 7}]
        ),
        R8.QUANTITY_SUM_MISMATCH,
    )
    sheet = product_reads.actual_grades(w.m.caller, i.pk)
    assert ([x.quantity for x in sheet.lines], sheet.open_quantity, sheet.ungraded_quantity) == ([4], 6, 2)
    w.call(inspections.submit_inspection, w.m, i, inspected_quantity=6, note=NOTE)
    i.refresh_from_db()
    d = plant.decide(i, ("RELEASED", "UNDECIDED", 5, "A+"), ("HOLD", "UNDECIDED", 1, None))
    assert [x.stage for x in product_reads.actual_grades(w.m.caller, i.pk).lines] == ["FINAL"]
    assert product_reads.measurements(w.m.caller, i.pk).count() == 3
    assert not product_reads.defects_found(w.m.caller, i.pk).exists()
    seen = product_reads.decision(w.m.caller, d.pk)
    assert [ln.kind for ln in seen.lines] == ["RELEASED", "HOLD"] and list(seen.records) == [seen.lines[0].pk]
    status = product_reads.release_status(w.a.caller, plant.g.serial.pk)
    assert (status.active_quantity, status.on_hold_quantity, status.submission_held_quantity) == (5, 0, 1)
    assert [(g.verdict, g.allowed_quantity) for g in status.grades] == [("ALLOWED_SAME_OR_HIGHER", 5)]
    low = product_reads.grade_allowance(w.a.caller, plant.g.serial.pk, plant.g.grades["C"].pk)
    assert (low.verdict, low.allowed_quantity, low.refusal) == ("REFUSED", 0, "DEVIATION_NOT_VALID")
    assert [x.pk for x in reads.list_records(w.a.caller, "release_record", state="ACTIVE")] == [
        *seen.records.values()
    ]
    assert [x.held for x in product_reads.submissions_to_inspect(w.m.caller)] == [1]
    assert not product_reads.submissions_to_inspect(w.m.caller, offset=1)


def test_files_of_an_inspection_open_with_it(w: World, plant: Plant) -> None:
    i = plant.start(plant.g.submission(2))
    mine, other = file_for(w.m), file_for(w.m)
    w.call(
        inspections.record_defect,
        w.m,
        i,
        defect_id=f8.defect().pk,
        quantity=1,
        evidence_document_revision_ids=mine,
    )
    assert set(files.files(w.a.caller, "inspection", i.pk).values_list("pk", flat=True)) == set(mine)
    assert files.attached_ids("inspection", i.pk) == set(mine) and other
    i.refresh_from_db()
    refused(
        lambda: w.call(inspections.attach_evidence, w.m, i, evidence_document_revision_ids=[uuid.uuid4()]),
        code="NOT_FOUND",
    )


def test_no_text_grade_or_quantity_leaves_in_an_event(w: World, plant: Plant) -> None:
    test_a_decision_is_taken_back_whole_with_its_records(w, plant)
    rows = OutboxEvent.objects.filter(event_type__startswith="quality.")
    assert rows.count() > 10
    for e in rows:
        for key, value in e.payload.items():
            assert key in ("status", "state") or uuid.UUID(value), (e.event_type, key)
    for a in AuditEvent.objects.filter(resource_type__startswith="quality."):
        assert not a.after, a.action


def test_production_keeps_the_same_pieces(w: World, plant: Plant) -> None:
    """The balances of Production after a decision and its reversal are those before it."""

    def balance() -> list[tuple[str, int]]:
        rows = WipBalance.objects.filter(batch_operation__work_batch=plant.g.batch, qty__gt=0)
        return sorted(rows.values_list("bucket", "qty"))

    sub = plant.g.submission(9)
    before = balance()
    d = plant.decide(plant.inspect(sub), ("RELEASED", "UNDECIDED", 5, "A+"), ("SCRAP", "UNDECIDED", 4, None))
    assert balance() != before
    plant.reverse(d)
    assert balance() == before


def test_an_error_of_production_without_a_translation_goes_out_as_it_is() -> None:
    from platform_core.production.refusals import refuse

    with pytest.raises(AleekhanError) as exc, dispositions.booked_by_production():
        refuse(R7.INTERFACE_NOT_CONNECTED)
    assert reason_of(exc.value) == R7.INTERFACE_NOT_CONNECTED
