"""PHASE_08 / 08.3c (WORK-AHEAD): the inspection of a material lot and the release from the quarantine
(N8-4 = DEC-151 APPROVED, option a, employer card 2026-12-24 08:13 UTC). Synthetic data only.

What the module docstring of ``quality.services.lots`` and migration 0807 call INTERIM is no employer
decision."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.errors import AleekhanError
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.quality import gates
from platform_core.quality.commands import PERMISSION
from platform_core.quality.lot_models import (
    QualityLotDefect,
    QualityLotEvidence,
    QualityLotInspection,
    QualityLotMeasurement,
)
from platform_core.quality.refusals import R8
from platform_core.quality.services import files, lots, product_reads, reads, standards
from platform_core.warehouse import holds as wh
from platform_core.warehouse import ports as warehouse_ports
from platform_core.warehouse import postings
from platform_core.warehouse.models import MaterialLot, QualityHold, StockLedgerEntry
from platform_core.warehouse.refusals import R6
from platform_core.warehouse.refusals import REASON_CODE as R6_CODE

from . import phase06_world as w6
from .phase08_names import V80
from .phase08_world import NOTE, World, refused, world
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db
LOT_EVENTS = ("started", "measured", "defect_found", "evidence_attached", "submitted", "decided")
LotAndHold = tuple[MaterialLot, QualityHold]


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def lot() -> LotAndHold:
    return lf.quarantined()


def start(w: World, lt: MaterialLot, by: Who | None = None, **kw: Any) -> QualityLotInspection:
    lf.material_standard(lt.material)
    out = w.call(lots.start_incoming_inspection, by or w.m, material_lot_id=lt.pk, **kw)
    return QualityLotInspection.objects.get(pk=out.id)


def measure(
    w: World, i: QualityLotInspection, by: Who | None = None, result: str = "CONFORMING", **kw: Any
) -> Any:
    kw = {"characteristic_no": 1, "sample_no": 1, "visual_result": result, **kw}
    out = w.call(lots.record_lot_measurement, by or w.m, i, **kw)
    i.refresh_from_db()
    return out


def submit(
    w: World, i: QualityLotInspection, by: Who | None = None, qty: str = "2.5"
) -> QualityLotInspection:
    i.refresh_from_db()
    w.call(lots.submit_lot_inspection, by or w.m, i, inspected_quantity=qty, note=NOTE)
    i.refresh_from_db()
    return i


def inspect(
    w: World, lt: MaterialLot, by: Who | None = None, result: str = "CONFORMING"
) -> QualityLotInspection:
    i = start(w, lt, by)
    measure(w, i, by, result)
    return submit(w, i, by)


def decide(
    w: World, i: QualityLotInspection, h: QualityHold, what: str = "RELEASE", by: Who | None = None, **kw: Any
) -> Any:
    h.refresh_from_db()
    kw = {"quality_hold_version": h.row_version, **kw}
    out = w.call(
        lots.decide_incoming_inspection, by or w.a, i, disposition=what, quality_hold_id=h.pk, note=NOTE, **kw
    )
    i.refresh_from_db()
    h.refresh_from_db()
    settle()
    return out


def release(who: Who, h: QualityHold, what: str = "RELEASE") -> None:
    """Page 24 of PHASE_06: the hold itself, without the command of Quality."""
    h.refresh_from_db()
    wh.release_quality_hold(who.caller, h.pk, disposition=what, note=NOTE, expected_version=h.row_version)
    h.refresh_from_db()
    settle()


def settle() -> None:
    with connection.cursor() as cur:  # what a real commit would check
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")


def refused6(fn: Callable[[], Any], reason: R6, why: str = "") -> None:
    before = StockLedgerEntry.objects.count(), AuditEvent.objects.count(), OutboxEvent.objects.count()
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert [e.code for e in exc.value.errors] == [reason.value], exc.value.errors
    assert str(exc.value.code) == str(R6_CODE[reason]) and "DEC-151" in str(exc.value.detail)
    assert why in str(exc.value.detail)
    assert before == (
        StockLedgerEntry.objects.count(),
        AuditEvent.objects.count(),
        OutboxEvent.objects.count(),
    )


def status(lt: MaterialLot) -> str:
    lt.refresh_from_db()
    return str(lt.quality_status)


# ------------------------------------------------------------------------------------------- the way of a lot
def test_a_lot_is_inspected_by_one_person_and_released_by_another(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    lf.material_standard(lt.material)
    w.do(lots.start_incoming_inspection, w.m, material_lot_id=lt.pk, spec_revision_id=None, note=NOTE)
    i = QualityLotInspection.objects.get(material_lot=lt)
    assert (i.status, i.sequence_no) == ("DRAFT", 1) and i.spec_revision == lf.material_standard(lt.material)
    w.do(lots.record_lot_measurement, w.m, i, characteristic_no=1, sample_no=1, visual_result="CONFORMING")
    minor = f8.defect(applies_to="MATERIAL")
    w.do(lots.record_lot_defect, w.m, i, defect_id=minor.pk, quantity="0.25", note=NOTE)
    file = f8.clean_file(w.m.user)
    w.do(lots.attach_lot_evidence, w.m, i, evidence_document_revision_ids=[file.pk], note=NOTE)
    w.do(lots.submit_lot_inspection, w.m, i, inspected_quantity="2.5", note=NOTE)
    assert (i.status, i.inspected_quantity, i.lot_quantity) == ("SUBMITTED", Decimal("2.5"), Decimal(10))
    assert i.covered_holds == [h.pk] and i.inspected_by == w.m.user and status(lt) == "QUARANTINE"
    w.do(
        lots.decide_incoming_inspection, w.a, i,
        disposition="RELEASE", quality_hold_id=h.pk, quality_hold_version=h.row_version, note=NOTE,
    )  # fmt: skip
    h.refresh_from_db()
    assert (i.status, i.disposition, i.quality_hold_id, i.decided_by) == (
        "DECIDED",
        "RELEASE",
        h.pk,
        w.a.user,
    )
    assert (h.status, h.released_by) == ("RELEASED", w.a.user) and status(lt) == "RELEASED"
    assert list(product_reads.lot_measurements(w.a.caller, i.pk).values_list("judgement", flat=True)) == [
        "WITHIN"
    ]
    assert product_reads.lot_defects(w.a.caller, i.pk).get().severity == "MINOR"
    assert [r.pk for r in files.files(w.a.caller, "lot_inspection", i.pk)] == [file.pk]
    assert files.attached_ids("lot_inspection", i.pk) == {file.pk}
    assert reads.list_records(w.a.caller, "lot_inspection", state="DECIDED") == [i]
    done = set(OutboxEvent.objects.values_list("event_type", flat=True))
    assert {f"quality.lot_inspection.{v}" for v in LOT_EVENTS} <= done
    # ids and states only
    for e in OutboxEvent.objects.filter(aggregate_type="quality.lot_inspection"):
        assert set(e.payload) == {"id", "material_lot_id", "status"}


def test_a_lot_stays_on_hold_and_is_inspected_again(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    first = inspect(w, lt, result="NON_CONFORMING")
    refused(lambda: decide(w, first, h), R8.MEASUREMENT_OUTSIDE_LIMITS, at="disposition")
    decide(w, first, h, "KEEP_ON_HOLD")
    assert (first.status, h.status, status(lt)) == ("DECIDED", "ACTIVE", "QUARANTINE")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_KEEPS_HOLD")
    second = inspect(w, lt)
    assert second.sequence_no == 2
    decide(w, second, h)
    assert status(lt) == "RELEASED"


def test_a_lot_is_rejected_with_all_its_holds(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    more = lf.hold(lt, kind="QUALITY_HOLD")
    i = inspect(w, lt, result="NON_CONFORMING")
    decide(w, i, h, "REJECT_LOT")
    more.refresh_from_db()
    assert (i.disposition, h.status, more.status) == ("REJECT_LOT", "LOT_REJECTED", "LOT_REJECTED")
    assert status(lt) == "REJECTED"
    refused(lambda: start(w, lt), R8.LOT_HOLD_NOT_ACTIVE, at="material_lot_id")


# ------------------------------------------------------------------------------------------- the standard
def test_the_standard_is_the_one_of_the_material_and_is_never_chosen(w: World, lot: LotAndHold) -> None:
    lt, _h = lot
    refused(
        lambda: standards.approved_material_standard(w.m.caller, material_id=lt.material_id),
        R8.NO_APPROVED_SPEC,
    )
    other = lf.material_standard(f6.material()[0])
    mine = lf.material_standard(lt.material)
    assert standards.approved_material_standard(w.m.caller, material_id=lt.material_id) == mine
    refused(
        lambda: standards.approved_material_standard(w.nobody.caller, material_id=lt.material_id),
        code="ACCESS_DENIED",
    )
    refused(lambda: start(w, lt, spec_revision_id=other.pk), R8.NO_APPROVED_SPEC, at="spec_revision_id")
    assert start(w, lt, spec_revision_id=mine.pk).spec_revision == mine
    with pytest.raises(IntegrityError, match="ck_quality_lot_inspection_standard"), transaction.atomic():
        lf.draft(lf.quarantined(material=lt.material)[0], standard=False)


def test_without_a_standard_a_lot_is_kept_or_rejected_and_never_released(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    out = w.call(lots.start_incoming_inspection, w.m, material_lot_id=lt.pk)
    i = QualityLotInspection.objects.get(pk=out.id)
    assert i.spec_revision is None
    refused(lambda: measure(w, i), R8.NO_APPROVED_SPEC)
    submit(w, i)
    refused(lambda: decide(w, i, h), R8.NO_APPROVED_SPEC, at="disposition")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "NO_APPROVED_SPEC")
    # a standard approved afterwards does not repair the inspection
    lf.material_standard(lt.material)
    refused(lambda: decide(w, i, h), R8.NO_APPROVED_SPEC)
    decide(w, i, h, "KEEP_ON_HOLD")
    decide(w, inspect(w, lt), h)
    assert status(lt) == "RELEASED"


def test_a_material_standard_needs_a_characteristic_and_no_grade(w: World) -> None:
    """The list of material grades is open, so the engine cannot ask for a grade criterion there."""
    sp = f8.spec(subject="MATERIAL", material=f6.material()[0])
    r = f8.spec_revision(sp, created_by=w.m.user)
    refused(
        lambda: w.call(standards.submit_spec_revision, w.m, r, note=NOTE),
        R8.SPEC_WITHOUT_CRITERIA,
        at="characteristics",
    )
    f8.characteristic(r)
    w.call(standards.submit_spec_revision, w.m, r, note=NOTE)
    r.refresh_from_db()
    w.call(standards.approve_spec_revision, w.a, r, note=NOTE)
    assert standards.approved_material_standard(w.m.caller, material_id=sp.material_id).pk == r.pk


# ------------------------------------------------------------------------------------------- recording
def test_values_are_judged_and_replaced_not_changed(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    rev = f8.spec_revision(f8.spec(subject="MATERIAL", material=lt.material))
    f8.characteristic(rev)
    f8.characteristic(rev, 2, kind="MEASURED", uom="mm", lower=Decimal("1.0"), upper=Decimal("2.0"))
    f8.approve_revision(f8.submit(rev))
    i = start(w, lt)
    refused(lambda: measure(w, i, characteristic_no=9), R8.SUBJECT_REFERENCE_MISMATCH, at="characteristic_no")
    refused(lambda: measure(w, i, value="1"), R8.INVALID, at="value")
    refused(lambda: measure(w, i, characteristic_no=2, visual_result=None), R8.REQUIRED, at="value")
    refused(
        lambda: measure(w, i, characteristic_no=2, visual_result=None, value="1", uom="cm"), R8.UNIT_MISMATCH
    )
    bad = measure(w, i, characteristic_no=2, visual_result=None, value="2.1", uom="mm")
    first = QualityLotMeasurement.objects.get(pk=bad.related["measurement_id"])
    assert first.judgement == "OUTSIDE"
    refused(
        lambda: measure(w, i, characteristic_no=1, supersedes_measurement_id=first.pk),
        code="STATE_TRANSITION_NOT_ALLOWED",
    )
    measure(w, i, characteristic_no=2, visual_result=None, value="1.9", supersedes_measurement_id=first.pk)
    submit(w, i)
    refused(
        lambda: decide(w, i, h), R8.MEASUREMENTS_INCOMPLETE, at="disposition"
    )  # characteristic 1 has none
    refused(lambda: measure(w, i), R8.INSPECTION_NOT_DRAFT)
    decide(w, i, h, "KEEP_ON_HOLD")
    again = start(w, lt)
    measure(w, again)
    measure(w, again, characteristic_no=2, visual_result=None, value="1.9")
    decide(w, submit(w, again), h)
    assert status(lt) == "RELEASED"


def test_defects_and_files_of_a_lot(w: World, lot: LotAndHold) -> None:
    i = start(w, lot[0])

    def found(**kw: Any) -> Any:
        i.refresh_from_db()
        return w.call(lots.record_lot_defect, w.m, i, **{"quantity": "1", **kw})

    refused(
        lambda: found(defect_id=f8.defect(applies_to="PRODUCT").pk),
        R8.SUBJECT_REFERENCE_MISMATCH,
        at="defect_id",
    )
    refused(
        lambda: found(defect_id=f8.defect(approved=False).pk), R8.DEFECT_CODE_NOT_APPROVED, at="defect_id"
    )
    d = f8.defect(severity="MAJOR")
    refused(lambda: found(defect_id=d.pk, quantity="0"), R8.INVALID, at="quantity")
    refused(lambda: found(defect_id=d.pk, quantity=None), R8.REQUIRED, at="quantity")
    refused(lambda: found(defect_id=d.pk, quantity=1.5), code="VALIDATION_FAILED")
    file = f8.clean_file(user(), owner_entity_type="quality_lot_inspection", owner_entity_id=str(i.pk))
    out = found(defect_id=d.pk, evidence_document_revision_ids=[file.pk])
    row = QualityLotDefect.objects.get(pk=out.related["lot_defect_id"])
    assert (
        row.severity == "MAJOR" and QualityLotEvidence.objects.get(lot_defect=row).document_revision == file
    )
    found(defect_id=d.pk, supersedes_lot_defect_id=row.pk)

    def attach(rev: Any) -> Any:
        i.refresh_from_db()
        return w.call(lots.attach_lot_evidence, w.m, i, evidence_document_revision_ids=[rev.pk])

    refused(lambda: attach(f8.clean_file(user())), code="NOT_FOUND")  # somebody else's
    refused(lambda: attach(f8.clean_file(w.m.user, clean=False)), R8.EVIDENCE_NOT_CLEAN)
    refused(lambda: files.files(w.nobody.caller, "lot_inspection", i.pk), code="ACCESS_DENIED")


def test_the_inspected_quantity_is_recorded_and_no_sample_size_is_asked(w: World, lot: LotAndHold) -> None:
    i = start(w, lot[0])
    measure(w, i)
    refused(lambda: submit(w, i, qty="10.000001"), R8.INSPECTED_QUANTITY_INVALID)
    refused(lambda: submit(w, i, qty="0"), R8.INVALID, at="inspected_quantity")
    submit(w, i, qty="0.000001")  # INTERIM: no least quantity; DEC-145 speaks of products only
    assert i.inspected_quantity == Decimal("0.000001")


def test_an_open_inspection_a_draft_and_a_cancelled_one(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = start(w, lt)
    refused(lambda: start(w, lt), R8.INSPECTION_ALREADY_OPEN, at="material_lot_id")
    refused(lambda: decide(w, i, h), R8.INSPECTION_NOT_SUBMITTED, at="inspection_id")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_NOT_SUBMITTED")
    refused6(lambda: release(w.a, h, "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_NOT_SUBMITTED")
    w.do(lots.cancel_lot_inspection, w.m, i, reason=NOTE)
    assert OutboxEvent.objects.filter(event_type="quality.lot_inspection.cancelled").count() == 1
    refused(lambda: w.call(lots.cancel_lot_inspection, w.m, i, reason=NOTE), R8.INSPECTION_NOT_DRAFT)
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")
    done = inspect(w, lt)
    assert done.sequence_no == 2
    refused(lambda: w.call(lots.cancel_lot_inspection, w.m, done, reason=NOTE), R8.INSPECTION_NOT_DRAFT)


# ------------------------------------------------------------------------------------------- people
def test_nobody_decides_on_an_inspection_he_worked_on(w: World, lot: LotAndHold) -> None:
    """DEC-143. ``w.m``, ``w.a``, ``w.a2`` and ``w.o`` hold every right: only the person counts."""
    lt, h = lot
    i = start(w, lt, w.m)
    measure(w, i, w.a2)
    submit(w, i, w.o)
    for who in (w.m, w.a2, w.o):
        for what in ("RELEASE", "KEEP_ON_HOLD", "REJECT_LOT"):
            refused(lambda x=who, y=what: decide(w, i, h, y, x), R8.APPROVER_IS_MAKER, at="inspection_id")  # type: ignore[misc]
            if what != "KEEP_ON_HOLD":
                refused6(lambda x=who, y=what: release(x, h, y), R6.APPROVER_IS_MAKER)  # type: ignore[misc]
    decide(w, i, h, by=w.a)
    assert status(lt) == "RELEASED"


def test_who_applied_the_hold_does_not_lift_it_here_either(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    decide(w, inspect(w, lt), h)
    mine = wh.apply_quality_hold(holder_apply(w).caller, lot_id=lt.pk, reason=NOTE)
    i = inspect(w, lt)
    with pytest.raises(AleekhanError) as exc:
        decide(w, i, mine, by=holder_apply(w))
    assert [e.code for e in exc.value.errors] == ["APPROVER_IS_MAKER"]
    i.refresh_from_db()
    assert i.status == "SUBMITTED"  # nothing of the decision stayed
    decide(w, i, mine)
    assert status(lt) == "RELEASED"


_appliers: dict[int, Who] = {}


def holder_apply(w: World) -> Who:
    """One person of quality who may also stop a lot."""
    return _appliers.setdefault(id(w), holder("syn_quality_all", "quality_manager", "qa_inspector"))


def test_rights(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    assert PERMISSION["startIncomingInspection"] == "quality.inspection.record"
    assert PERMISSION["decideIncomingInspection"] == "quality.incoming_inspection.decide"
    # outside the tests nobody holds them: they are not seeded by matrix 8.0
    assert {"quality.inspection.record", "quality.incoming_inspection.decide"} <= set(V80.LATER)
    refused(lambda: start(w, lt, w.nobody), code="ACCESS_DENIED")
    refused(lambda: start(w, lt, holder("syn_quality_all")), code="ACCESS_DENIED")  # may not see holds
    i = inspect(w, lt)
    inspector = holder("qa_inspector")
    for who in (w.nobody, inspector):
        refused(lambda x=who: decide(w, i, h, by=x), code="ACCESS_DENIED")  # type: ignore[misc]
        refused(lambda x=who: reads.get_record(x.caller, "lot_inspection", i.pk), code="ACCESS_DENIED")  # type: ignore[misc]
    # the right of Quality alone does not lift a hold: the warehouse asks for its own
    half = holder("syn_quality_all", "qa_inspector")
    with pytest.raises(AleekhanError) as exc:
        decide(w, i, h, by=half)
    assert [e.code for e in exc.value.errors] == ["QA_RELEASE_NOT_BY_WAREHOUSE"]
    i.refresh_from_db()
    assert i.status == "SUBMITTED"


def test_the_gate_is_open_by_the_decision(w: World, lot: LotAndHold, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "DEC-151" in gates.APPROVED_GATES["N8-4"] and gates.is_open("N8-4")
    i = inspect(w, lot[0])
    monkeypatch.setattr(
        gates, "APPROVED_GATES", {k: v for k, v in gates.APPROVED_GATES.items() if k != "N8-4"}
    )
    refused(lambda: decide(w, i, lot[1]), R8.INCOMING_POLICY_NOT_DECIDED)
    refused(lambda: start(w, lf.quarantined()[0]), R8.INCOMING_POLICY_NOT_DECIDED)


# ------------------------------------------------------------------------------------------- critical defects
def test_a_critical_defect_holds_the_lot(w: World, lot: LotAndHold) -> None:
    """DEC-149: not cancelled, not released on this inspection, and not by who found it on a later one."""
    lt, h = lot
    critical = f8.defect(severity="CRITICAL")
    i = start(w, lt)
    measure(w, i)
    out = w.call(lots.record_lot_defect, w.m, i, defect_id=critical.pk, quantity="1")
    i.refresh_from_db()
    refused(
        lambda: w.call(lots.cancel_lot_inspection, w.m, i, reason=NOTE),
        R8.CRITICAL_DEFECT_HOLDS_WORK,
        at="inspection_id",
    )
    submit(w, i)
    refused(lambda: decide(w, i, h), R8.CRITICAL_DEFECT_HOLDS_WORK, at="disposition")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "CRITICAL_DEFECT")
    assert out.related["lot_defect_id"]
    case = lf.case(lt).pk
    decide(w, i, h, "KEEP_ON_HOLD", ncr_id=case)
    clean = inspect(w, lt, w.o)
    refused(lambda: decide(w, clean, h, by=w.m), R8.APPROVER_IS_MAKER, at="disposition")
    refused6(lambda: release(w.m, h), R6.APPROVER_IS_MAKER)
    refused(lambda: decide(w, clean, h, by=w.a), R8.NCR_REQUIRED, at="ncr_id")  # still the same finding
    decide(w, clean, h, by=w.a, ncr_id=case)
    assert status(lt) == "RELEASED"


def test_a_wrong_critical_entry_is_replaced_and_still_decided_by_another_person(
    w: World, lot: LotAndHold
) -> None:
    lt, h = lot
    i = start(w, lt)
    measure(w, i)
    wrong = w.call(lots.record_lot_defect, w.m, i, defect_id=f8.defect(severity="CRITICAL").pk, quantity="1")
    i.refresh_from_db()
    w.call(
        lots.record_lot_defect, w.m, i, defect_id=f8.defect().pk, quantity="1",
        supersedes_lot_defect_id=wrong.related["lot_defect_id"],
    )  # fmt: skip
    i.refresh_from_db()
    refused(lambda: w.call(lots.cancel_lot_inspection, w.m, i, reason=NOTE), R8.CRITICAL_DEFECT_HOLDS_WORK)
    submit(w, i)
    seen = product_reads.replaced_criticals(w.a.caller, i.pk, kind="lot_inspection")  # REV-1344
    assert [str(pk) for pk in seen] == [wrong.related["lot_defect_id"]]
    refused(lambda: decide(w, i, h, by=w.m), R8.APPROVER_IS_MAKER)
    refused(lambda: decide(w, i, h, by=w.a), R8.NCR_REQUIRED, at="ncr_id")  # INTERIM
    decide(w, i, h, by=w.a, ncr_id=lf.case(lt).pk)
    assert status(lt) == "RELEASED"


# ------------------------------------------------------------------------------------------- PHASE_06 path
def test_the_hold_page_needs_the_inspection_and_records_the_decision(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")
    i = inspect(w, lt)
    release(w.a, h)
    i.refresh_from_db()
    assert (i.status, i.disposition, i.decided_by, i.quality_hold_id) == (
        "DECIDED",
        "RELEASE",
        w.a.user,
        h.pk,
    )
    assert status(lt) == "RELEASED"
    assert (
        OutboxEvent.objects.filter(
            event_type="quality.lot_inspection.decided", aggregate_id=str(i.pk)
        ).count()
        == 1
    )


def test_a_rejection_needs_no_inspection_but_closes_the_one_that_waits(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    release(w.a, h, "REJECT_LOT")
    assert status(lt) == "REJECTED" and not QualityLotInspection.objects.filter(material_lot=lt).exists()
    lt, h = lf.quarantined()
    i = inspect(w, lt)
    release(w.a, h, "REJECT_LOT")
    i.refresh_from_db()
    assert (i.status, i.disposition, status(lt)) == ("DECIDED", "REJECT_LOT", "REJECTED")


def test_the_warehouse_without_quality_releases_nothing(w: World, lot: LotAndHold) -> None:
    inspect(w, lot[0])
    with warehouse_ports.connected(None):
        refused6(lambda: release(w.a, lot[1]), R6.LOT_INSPECTION_REQUIRED, "not connected")
        refused6(lambda: release(w.a, lot[1], "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "not connected")
    release(w.a, lot[1])


def test_two_holds_and_a_hold_after_the_inspection(w: World, lot: LotAndHold) -> None:
    """A partial release leaves the lot closed; a hold that came later needs a new inspection (INTERIM)."""
    lt, h = lot
    second = lf.hold(lt, kind="QUALITY_HOLD")
    i = inspect(w, lt)
    assert set(i.covered_holds or ()) == {h.pk, second.pk}
    decide(w, i, h)
    assert (h.status, status(lt)) == ("RELEASED", "QUARANTINE")
    release(w.a, second)  # the same inspection covers it
    assert status(lt) == "RELEASED"

    later = wh.apply_quality_hold(holder("qa_inspector").caller, lot_id=lt.pk, reason=NOTE)
    assert status(lt) == "ON_HOLD"
    refused6(lambda: release(w.a, later), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_OUTDATED")
    decide(w, inspect(w, lt), later)
    assert status(lt) == "RELEASED"


def test_a_hold_between_the_submission_and_the_decision(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = inspect(w, lt)
    later = lf.hold(lt, kind="QUALITY_HOLD")
    refused(lambda: decide(w, i, later), R8.INSPECTION_OUTDATED, at="disposition")
    decide(w, i, h)  # the hold it covers; the lot itself stays closed
    assert status(lt) == "QUARANTINE"
    refused6(lambda: release(w.a, later), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_OUTDATED")
    decide(w, inspect(w, lt), later)
    assert status(lt) == "RELEASED"


def test_a_lot_that_grew_is_inspected_again(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = inspect(w, lt)
    f6.post("RECEIPT", lt, "1", user(), to_location=f6.bin_location(), receipt=lt.receipt)
    refused(lambda: decide(w, i, h), R8.INSPECTION_OUTDATED, at="disposition")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_OUTDATED")


def test_the_named_hold_is_an_active_one_of_this_lot_in_the_version_that_was_seen(
    w: World, lot: LotAndHold
) -> None:
    lt, h = lot
    foreign = lf.quarantined()[1]
    i = inspect(w, lt)
    refused(lambda: decide(w, i, foreign), R8.SUBJECT_REFERENCE_MISMATCH, at="quality_hold_id")
    refused(lambda: decide(w, i, h, quality_hold_version=h.row_version + 1), code="VERSION_CONFLICT")
    refused(lambda: decide(w, i, h, expected_version=i.row_version + 1), code="VERSION_CONFLICT")
    refused(lambda: decide(w, i, h, "SHIP"), code="VALIDATION_FAILED")


def test_a_lot_that_never_was_in_quarantine_is_free_until_somebody_inspects_it(w: World) -> None:
    lt, _where, _entry = f6.received_lot("5")
    h = wh.apply_quality_hold(holder("qa_inspector").caller, lot_id=lt.pk, reason=NOTE)
    release(w.a, h)
    assert status(lt) == "RELEASED"
    h = wh.apply_quality_hold(holder("qa_inspector").caller, lot_id=lt.pk, reason=NOTE)
    i = inspect(w, lt, result="NON_CONFORMING")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "MEASUREMENT_OUTSIDE_LIMITS")
    decide(w, i, h, "REJECT_LOT")


# ------------------------------------------------------------------------------------------- origin of a lot
@pytest.fixture
def p(w: World, monkeypatch: pytest.MonkeyPatch) -> w6.People:
    w6.grant_withheld()
    w6.open_rules(monkeypatch, *w6.ALL_GATES)
    return w6.people()


def test_received_and_returned_lots(w: World, p: w6.People) -> None:
    mat, _unit = w6.stock_material()
    loc = w6.bin_()
    line = {
        "material_id": mat.pk, "lot_no": "SYN-L-1", "lot_kind": "ROLL", "qty": "8",
        "uom": mat.base_uom_id, "to_location_id": loc.pk,
    }  # fmt: skip
    _rc, res = postings.post_receipt(
        p.who.caller, received_at=f6.T0, lines=[line], idempotency_key=uuid.uuid4()
    )
    lt = res.lots[0]
    h = QualityHold.objects.get(lot=lt)
    refused6(lambda: release(p.qm, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")
    decide(w, inspect(w, lt), h)
    assert status(lt) == "RELEASED"


def test_a_remnant_starts_released_only_when_its_parent_is(lot: LotAndHold) -> None:
    lt, _h = lot
    good = {"lot_kind": "REMNANT", "parent_lot": lt, "usable_qty": Decimal(1)}
    f6.lot(lt.material, user(), "QUARANTINE", **good)
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_material_lot_remnant_of_released"),
        transaction.atomic(),
    ):
        f6.lot(lt.material, user(), "RELEASED", **good)


# ------------------------------------------------------------------------------------------- database only
def test_direct_writes_do_not_open_a_lot(lot: LotAndHold) -> None:
    lt, h = lot
    by = user()

    def no(rule: str, fn: Callable[[], Any]) -> None:
        with pytest.raises(IntegrityError, match=rule), transaction.atomic():
            fn()

    no("ck_warehouse_quality_hold_inspected.*INSPECTION_MISSING", lambda: lf.lift(h, by))
    no("ck_warehouse_material_lot_release_no_active_hold", lambda: lf.lot_status(lt, by))  # 0052
    bare = f6.lot(lt.material, by, "QUARANTINE")  # even without a hold
    no("ck_warehouse_material_lot_inspected.*INSPECTION_MISSING", lambda: lf.lot_status(bare, by))
    i = lf.inspected(lt)
    no("ck_warehouse_quality_hold_inspected.*INSPECTION_NOT_DECIDED", lambda: lf.lift(h, by))
    inspector = i.created_by
    no("ck_quality_lot_inspection_decided_by_outsider", lambda: lf.decide(i, h, inspector))
    no("ck_quality_lot_inspection_hold", lambda: lf.decide(i, lf.quarantined()[1], by))

    def decided_and_forgotten() -> None:
        lf.decide(i, h, by)
        settle()

    no("ck_quality_lot_inspection_carried_out", decided_and_forgotten)
    lf.decide(i, h, by)
    no("ck_warehouse_quality_hold_inspected.*RELEASED_BY_INSPECTOR", lambda: lf.lift(h, inspector))
    lf.lift(h, by)
    settle()
    lf.lot_status(lt, by)
    assert status(lt) == "RELEASED"


def test_direct_writes_do_not_change_an_inspection(lot: LotAndHold) -> None:
    lt, _h = lot
    critical = f8.defect(severity="CRITICAL")
    i = lf.draft(lt)
    row = QualityLotDefect.objects.create(
        inspection=i, defect=critical, severity="CRITICAL", quantity=1, recorded_by=i.created_by
    )
    of = QualityLotInspection.objects.filter(pk=i.pk)

    def no(rule: str, fn: Callable[[], Any]) -> None:
        with pytest.raises(IntegrityError, match=rule), transaction.atomic():
            fn()

    no("ck_quality_lot_defect_code", lambda: QualityLotDefect.objects.create(
        inspection=i, defect=critical, severity="MINOR", quantity=1, recorded_by=i.created_by))  # fmt: skip
    no("append-only", lambda: QualityLotDefect.objects.filter(pk=row.pk).update(severity="MINOR"))
    no("append-only", lambda: QualityLotDefect.objects.filter(pk=row.pk).delete())
    no("append-only", lambda: of._raw_delete(of.db))
    stop = {"cancelled_by": user(), "cancelled_at": Now(), "cancel_reason": NOTE}
    no("ck_quality_lot_inspection_critical_stays", lambda: f8.step(i, user(), "CANCELLED", **stop))
    no("material_lot_id", lambda: of.update(material_lot=lf.quarantined()[0], updated_by=user()))
    no("DRAFT", lambda: of.update(status="DECIDED", updated_by=user()))
    no("uq_quality_lot_inspection_one_open", lambda: lf.draft(lt))
    no("ck_quality_lot_inspection_next_number", lambda: lf.draft(lf.quarantined()[0], sequence_no=5))
    no("ck_quality_lot_measurement_judgement", lambda: lf.measure(i, judgement="OUTSIDE"))
    lf.measure(i)
    lf.submit(i)
    no("ck_quality_lot_measurement_draft_only", lambda: lf.measure(i, sample_no=2))
    no("ck_quality_lot_inspection_frozen", lambda: of.update(inspected_quantity=3, updated_by=user()))
    no("quality_lot_inspection", lambda: of.update(covered_holds=[uuid.uuid4()], updated_by=user()))
