"""PHASE_08 / 08.3c (WORK-AHEAD): the inspection of a material lot and the release from the quarantine
(N8-4 = DEC-151 APPROVED, option a, employer card 2026-12-24 08:13 UTC). Synthetic data only.

What the module docstring of ``quality.services.lots`` and migration 0807 call INTERIM is no employer
decision."""

from __future__ import annotations

import datetime as dt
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
from platform_core.quality.models import QualitySpecRevision
from platform_core.quality.refusals import R8
from platform_core.quality.services import files, lots, product_reads, reads, standards
from platform_core.warehouse import holds as wh
from platform_core.warehouse import ports as warehouse_ports
from platform_core.warehouse import postings
from platform_core.warehouse.models import MaterialLot, QualityHold, StockLedgerEntry
from platform_core.warehouse.refusals import R6
from platform_core.warehouse.refusals import REASON_CODE as R6_CODE

from . import phase06_world as w6
from .phase08_names import V81
from .phase08_world import NOTE, World, planned_block, refused, world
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
    w: World, i: QualityLotInspection, by: Who | None = None, qty: str = "2.5", **kw: Any
) -> QualityLotInspection:
    i.refresh_from_db()
    kw.setdefault("written_result", None if i.spec_revision_id else NOTE)
    w.call(lots.submit_lot_inspection, by or w.m, i, inspected_quantity=qty, note=NOTE, **kw)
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
    assert exc.value.errors[0].code == reason.value, exc.value.errors
    for cause in exc.value.errors[1:]:  # which of the things behind that reason (REV-1401)
        assert cause.field == "hold" and cause.code in planned_block()["hold_release_causes"]["causes"]
    assert str(exc.value.code) == str(R6_CODE[reason])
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


# ------------------------------------------------------------------------------- DEC-156
def bare(w: World, lt: MaterialLot, by: Who | None = None) -> QualityLotInspection:
    """An inspection of a material that has no approved standard."""
    out = w.call(lots.start_incoming_inspection, by or w.m, material_lot_id=lt.pk)
    i = QualityLotInspection.objects.get(pk=out.id)
    assert i.spec_revision is None
    return i


def marked(lt: MaterialLot) -> bool:
    return lots.without_standard([lt.pk]) == {lt.pk}


def test_without_a_standard_the_result_is_written_and_the_decider_gives_a_reason(
    w: World, lot: LotAndHold
) -> None:
    lt, h = lot
    i = bare(w, lt)
    refused(lambda: measure(w, i), R8.NO_APPROVED_SPEC)
    refused(lambda: submit(w, i, written_result=None), R8.REQUIRED, at="written_result")
    refused(lambda: submit(w, i, written_result="x"), code="VALIDATION_FAILED")
    submit(w, i, written_result="  SYN result  ")
    assert i.written_result == "SYN result" and not marked(lt)
    refused(lambda: decide(w, i, h), R8.REQUIRED, at="without_standard_reason")
    refused(lambda: decide(w, i, h, by=w.m, without_standard_reason=NOTE), R8.APPROVER_IS_MAKER)  # DEC-143
    refused(
        lambda: decide(w, i, h, "KEEP_ON_HOLD", without_standard_reason=NOTE),
        R8.INVALID,
        at="without_standard_reason",
    )
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
    decide(w, i, h, without_standard_reason=NOTE)
    assert (i.without_standard_reason, status(lt), marked(lt)) == (NOTE, "RELEASED", True)
    texts = [str(e.payload) for e in OutboxEvent.objects.filter(aggregate_id=str(i.pk))]
    assert texts and not any("SYN result" in x or NOTE in x for x in texts)

    lf.material_standard(lt.material)  # approved: the mark goes away, nothing was written
    assert not marked(lt) and status(lt) == "RELEASED"


def test_with_a_standard_nothing_is_written_down(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = start(w, lt)
    measure(w, i)
    refused(lambda: submit(w, i, written_result=NOTE), R8.INVALID, at="written_result")
    submit(w, i)
    refused(lambda: decide(w, i, h, without_standard_reason=NOTE), R8.INVALID, at="without_standard_reason")
    decide(w, i, h)
    assert status(lt) == "RELEASED" and not marked(lt)


def test_a_standard_that_came_before_the_decision_is_used(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = submit(w, bare(w, lt))
    lf.material_standard(lt.material)
    no = refused(
        lambda: decide(w, i, h, without_standard_reason=NOTE), R8.INSPECTION_OUTDATED, at="disposition"
    )
    assert "STANDARD_CAME_LATER" in str(no.detail)
    decide(w, i, h, "KEEP_ON_HOLD")
    decide(w, inspect(w, lt), h)
    assert status(lt) == "RELEASED" and not marked(lt)


def ended(rev: Any) -> None:
    f8.end_revision(rev, "RETIRED")


def test_rev1361_a_lot_inspected_by_an_ended_standard_is_inspected_again(w: World, lot: LotAndHold) -> None:
    """INTERIM. The result by the old revision releases nothing, whether or not a new one is in force."""
    lt, h = lot
    i = inspect(w, lt)
    ended(lf.material_standard(lt.material))
    no = refused(lambda: decide(w, i, h), R8.INSPECTION_OUTDATED, at="disposition")
    assert "STANDARD_ENDED" in str(no.detail)
    with (
        pytest.raises(IntegrityError, match=r"ck_warehouse_quality_hold_inspected.*STANDARD_ENDED"),
        transaction.atomic(),
    ):
        lf.decide(i, h, w.a.user)
        lf.lift(h, w.a.user)
    i.refresh_from_db()
    h.refresh_from_db()
    decide(w, i, h, "KEEP_ON_HOLD")
    old = QualitySpecRevision.objects.get(spec__material=lt.material)
    new = f8.spec_revision(old.spec, revision_no=old.revision_no + 1)
    f8.characteristic(new)
    f8.approve_revision(f8.submit(new))
    i = inspect(w, lt)
    assert i.spec_revision == new
    decide(w, i, h)
    assert status(lt) == "RELEASED"


def test_rev1361_a_newer_revision_between_submission_and_decision(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = inspect(w, lt)
    old = lf.material_standard(lt.material)
    new = f8.spec_revision(old.spec, revision_no=2)
    f8.characteristic(new)
    f8.submit(new)
    f8.end_revision(old, "SUPERSEDED")
    f8.approve_revision(new)
    no = refused(lambda: decide(w, i, h), R8.INSPECTION_OUTDATED, at="disposition")
    assert "STANDARD_ENDED" in str(no.detail) and status(lt) == "QUARANTINE"


def test_rev1364_an_empty_lot_is_not_released(w: World, lot: LotAndHold) -> None:
    """INTERIM. The wrong receipt is taken back after the submission: kept or rejected, never released."""
    lt, h = lot
    i = inspect(w, lt)
    empty(lt)
    no = refused(lambda: decide(w, i, h), R8.INSPECTION_OUTDATED, at="disposition")
    assert "LOT_EMPTY" in str(no.detail)
    with (
        pytest.raises(IntegrityError, match=r"ck_warehouse_quality_hold_inspected.*LOT_EMPTY"),
        transaction.atomic(),
    ):
        lf.decide(i, h, w.a.user)
        lf.lift(h, w.a.user)
    i.refresh_from_db()
    h.refresh_from_db()
    decide(w, i, h, "REJECT_LOT")
    assert status(lt) == "REJECTED"


def test_rev1362_the_mark_goes_when_a_standard_was_in_force_after_the_start(
    w: World, lot: LotAndHold
) -> None:
    lt, h = lot
    decide(w, submit(w, bare(w, lt)), h, without_standard_reason=NOTE)
    assert marked(lt)
    spec = f8.spec(subject="MATERIAL", material=lt.material)

    def approved(no: int, **cols: Any) -> Any:
        rev = f8.spec_revision(spec, revision_no=no)
        f8.characteristic(rev)
        return f8.approve_revision(f8.submit(rev), **cols)

    later = Now() + dt.timedelta(days=2)
    first = approved(1, effective_from=later)
    assert marked(lt)  # approved, but its day has not come
    first.refresh_from_db()
    f8.step(first, user(), "RETIRED", effective_to=first.effective_from)
    assert marked(lt)  # it never came into force
    second = approved(2)
    assert not marked(lt)
    ended(second)
    assert not marked(lt)  # was in force after the start: the mark does not come back


def test_rev1362_a_standard_taken_back_before_its_day_never_was_in_force(w: World, lot: LotAndHold) -> None:
    """Also not once its day is over: its window is empty."""
    lt, h = lot
    decide(w, submit(w, bare(w, lt)), h, without_standard_reason=NOTE)
    rev = f8.spec_revision(f8.spec(subject="MATERIAL", material=lt.material))
    f8.characteristic(rev)
    f8.approve_revision(f8.submit(rev), effective_from=Now() + dt.timedelta(seconds=2))
    rev.refresh_from_db()
    f8.step(rev, user(), "RETIRED", effective_to=rev.effective_from)
    with connection.cursor() as cur:
        cur.execute("SELECT pg_sleep(2.1)")
    assert marked(lt)


def test_rev1362_a_standard_that_ended_before_the_start_leaves_the_mark(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    ended(lf.material_standard(lt.material))
    decide(w, submit(w, bare(w, lt)), h, without_standard_reason=NOTE)
    assert marked(lt)


def test_every_other_rule_holds_without_a_standard(w: World, lot: LotAndHold) -> None:
    """DEC-151, DEC-149, DEC-153 and the interim rules on the hold and the quantity."""
    lt, h = lot
    go: Any = {"without_standard_reason": NOTE}
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")
    i = bare(w, lt)
    w.call(lots.record_lot_defect, w.m, i, defect_id=f8.defect(severity="CRITICAL").pk, quantity="1")
    submit(w, i)
    refused(lambda: decide(w, i, h, **go), R8.CRITICAL_DEFECT_HOLDS_WORK, at="disposition")
    refused(lambda: decide(w, i, h, "KEEP_ON_HOLD"), R8.NCR_REQUIRED, at="ncr_id")
    case = lf.case(lt).pk
    decide(w, i, h, "KEEP_ON_HOLD", ncr_id=case)
    i = submit(w, bare(w, lt, w.o), w.o)
    refused(lambda: decide(w, i, h, by=w.m, **go), R8.APPROVER_IS_MAKER, at="disposition")  # found it before
    refused(lambda: decide(w, i, h, **go), R8.NCR_REQUIRED, at="ncr_id")
    f6.post("RECEIPT", lt, "1", user(), to_location=f6.bin_location(), receipt=lt.receipt)
    refused(lambda: decide(w, i, h, ncr_id=case, **go), R8.INSPECTION_OUTDATED, at="disposition")
    decide(w, i, h, "KEEP_ON_HOLD", ncr_id=case)
    decide(w, submit(w, bare(w, lt, w.o), w.o), h, ncr_id=case, **go)
    assert status(lt) == "RELEASED" and marked(lt)


def test_the_mark_of_a_remnant_and_of_the_newest_release(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    decide(w, submit(w, bare(w, lt)), h, without_standard_reason=NOTE)
    good: Any = {"lot_kind": "REMNANT", "parent_lot": lt, "usable_qty": Decimal(1)}
    piece = f6.lot(lt.material, user(), "RELEASED", **good)
    other = lf.quarantined()[0]
    assert lots.without_standard([lt.pk, piece.pk, other.pk]) == {lt.pk, piece.pk}
    assert lots.without_standard([]) == frozenset()
    lf.material_standard(lt.material)
    assert lots.without_standard([lt.pk, piece.pk]) == frozenset()


def test_direct_writes_without_a_standard(lot: LotAndHold) -> None:
    lt, h = lot
    i, by = lf.draft(lt, standard=False), user()
    of = QualityLotInspection.objects.filter(pk=i.pk)

    def no(rule: str, fn: Callable[[], Any]) -> None:
        with pytest.raises(IntegrityError, match=rule), transaction.atomic():
            fn()

    of.update(inspected_quantity=1, updated_by=i.created_by)
    done: Any = {"inspected_by": i.created_by, "submitted_at": Now()}
    no("ck_quality_lot_inspection_written_result", lambda: f8.step(i, i.created_by, "SUBMITTED", **done))
    no("quality_lot_inspection", lambda: of.update(written_result=NOTE, updated_by=by))
    lf.submit(i)
    no("ck_quality_lot_inspection_without_standard", lambda: lf.decide(i, h, by))
    no(
        "ck_quality_lot_inspection_without_standard",
        lambda: lf.decide(i, h, by, "REJECT_LOT", without_standard_reason=NOTE),
    )
    lf.material_standard(lt.material)
    with transaction.atomic():  # the decision stands, the hold does not follow it
        lf.decide(i, h, by, without_standard_reason=NOTE)
        no("ck_warehouse_quality_hold_inspected.*STANDARD_CAME_LATER", lambda: lf.lift(h, by))
        transaction.set_rollback(True)
    checked = lf.draft(lf.quarantined(material=lt.material)[0])
    lf.measure(checked)
    QualityLotInspection.objects.filter(pk=checked.pk).update(
        inspected_quantity=1, updated_by=checked.created_by
    )
    done = {"inspected_by": checked.created_by, "submitted_at": Now(), "written_result": NOTE}
    no(
        "ck_quality_lot_inspection_written_result",
        lambda: f8.step(checked, checked.created_by, "SUBMITTED", **done),
    )


# ------------------------------------------------------------------------------------------- criteria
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
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
    refused6(lambda: release(w.a, h, "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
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
    # matrix 8.1 (DEC-143): who inspects never decides
    assert V81.GRANTS["quality.inspection.record"] == ("qa_inspector", "qc_inspector")
    assert V81.GRANTS["quality.incoming_inspection.decide"] == ("quality_manager",)
    refused(lambda: start(w, lt, w.nobody), code="ACCESS_DENIED")
    refused(lambda: start(w, lt, holder("syn_quality_all")), code="ACCESS_DENIED")  # may not see holds
    i = inspect(w, lt)
    inspector = holder("qa_inspector")
    for who in (w.nobody, inspector):
        refused(lambda x=who: decide(w, i, h, by=x), code="ACCESS_DENIED")  # type: ignore[misc]
    refused(lambda: reads.get_record(w.nobody.caller, "lot_inspection", i.pk), code="ACCESS_DENIED")
    assert reads.get_record(inspector.caller, "lot_inspection", i.pk) == i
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
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
    assert out.related["lot_defect_id"]
    case = lf.case(lt).pk
    decide(w, i, h, "KEEP_ON_HOLD", ncr_id=case)
    clean = inspect(w, lt, w.o)
    refused(lambda: decide(w, clean, h, by=w.m), R8.APPROVER_IS_MAKER, at="disposition")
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
@pytest.mark.parametrize("what", ["RELEASE", "REJECT_LOT"])
def test_the_hold_page_never_decides_on_an_open_inspection(w: World, lot: LotAndHold, what: str) -> None:
    """REV-1350, P1: the page was opened before two inspections; the version of the hold is still the same."""
    lt, h = lot
    seen = h.row_version
    if what == "RELEASE":
        refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")
    decide(w, inspect(w, lt), h, "KEEP_ON_HOLD")
    if what == "RELEASE":
        refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_KEEPS_HOLD")
    i = start(w, lt)
    measure(w, i)
    refused6(lambda: release(w.a, h, what), R6.LOT_INSPECTION_REQUIRED, str(i.pk))
    wrong = w.call(lots.record_lot_defect, w.m, i, defect_id=f8.defect(severity="CRITICAL").pk, quantity="1")
    w.call(lots.record_lot_defect, w.m, i, defect_id=f8.defect(severity="MAJOR").pk, quantity="9",
           supersedes_lot_defect_id=wrong.related["lot_defect_id"])  # fmt: skip
    submit(w, i)
    h.refresh_from_db()
    assert h.row_version == seen
    refused6(
        lambda: release(w.a, h, what), R6.LOT_INSPECTION_REQUIRED, f"inspection {i.pk} of this lot is open"
    )
    i.refresh_from_db()
    assert (i.status, status(lt)) == ("SUBMITTED", "QUARANTINE")
    decide(w, i, h, what, ncr_id=lf.case(lt).pk)
    assert status(lt) == ("RELEASED" if what == "RELEASE" else "REJECTED")


def test_the_hold_page_rejects_without_an_inspection_or_after_its_decision(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    release(w.a, h, "REJECT_LOT")
    assert status(lt) == "REJECTED" and not QualityLotInspection.objects.filter(material_lot=lt).exists()
    lt, h = lf.quarantined()
    decide(w, inspect(w, lt), h, "KEEP_ON_HOLD")
    release(w.a, h, "REJECT_LOT")
    assert status(lt) == "REJECTED"


def test_who_inspected_the_lot_last_does_not_reject_it(w: World, lot: LotAndHold) -> None:
    """REV-1354, P5 (INTERIM): also after another person decided to keep it; only the newest counts."""
    lt, h = lot
    decide(w, inspect(w, lt), h, "KEEP_ON_HOLD")
    refused6(lambda: release(w.m, h, "REJECT_LOT"), R6.APPROVER_IS_MAKER, "interim rule")
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_quality_hold_rejected_by_other"),
        transaction.atomic(),
    ):
        lf.lift(h, w.m.user, "LOT_REJECTED")
    decide(w, inspect(w, lt, w.o), h, "KEEP_ON_HOLD")
    release(w.m, h, "REJECT_LOT")
    assert status(lt) == "REJECTED"


@pytest.mark.parametrize("critical", [True, False])
def test_another_person_rejects_a_lot_that_became_empty(w: World, lot: LotAndHold, critical: bool) -> None:
    """REV-1355, P22: the wrong receipt is taken back while the inspection is a draft."""
    lt, h = lot
    i = start(w, lt)
    measure(w, i)
    if critical:
        bad = f8.defect(severity="CRITICAL").pk
        w.call(lots.record_lot_defect, w.m, i, defect_id=bad, quantity="1")
    refused6(lambda: release(w.a, h, "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
    empty(lt)
    refused(lambda: submit(w, i), R8.INSPECTED_QUANTITY_INVALID)
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
    refused6(lambda: release(w.m, h, "REJECT_LOT"), R6.APPROVER_IS_MAKER, "interim rule")
    if critical:
        i.refresh_from_db()
        refused(
            lambda: w.call(lots.cancel_lot_inspection, w.m, i, reason=NOTE), R8.CRITICAL_DEFECT_HOLDS_WORK
        )
        refused6(lambda: release(w.a, h, "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "DEC-153")
        lf.case(lt)
    release(w.a, h, "REJECT_LOT")
    assert status(lt) == "REJECTED"
    i.refresh_from_db()
    w.call(lots.cancel_lot_inspection, w.m, i, reason=NOTE)  # nothing stays open
    i.refresh_from_db()
    assert i.status == "CANCELLED"


def empty(lt: MaterialLot) -> None:
    row = StockLedgerEntry.objects.get(lot=lt)
    f6.post(
        "REVERSAL", lt, str(row.qty), user(), from_location=row.to_location, reverses_entry=row, reason=NOTE
    )


def test_every_refusal_names_whose_rule_it_is(w: World, lot: LotAndHold) -> None:
    """REV-1356: only what the employer decided carries a decision number."""
    lt, h = lot
    decided = {
        "INSPECTION_MISSING": "DEC-151",
        "RELEASED_BY_INSPECTOR": "DEC-143",
        "CRITICAL_DEFECT": "DEC-149",
        "NCR_REQUIRED": "DEC-153",
        "PARENT_STOPPED_LATER": "DEC-170",
    }
    interim = {
        "REJECTED_BY_INSPECTOR",
        "INSPECTION_OUTDATED",
        "STANDARD_CAME_LATER",
        "STANDARD_ENDED",
        "LOT_EMPTY",
        "MEASUREMENTS_INCOMPLETE",
        "MEASUREMENT_OUTSIDE_LIMITS",
    }
    plain = {"INSPECTION_NOT_SUBMITTED", "INSPECTION_KEEPS_HOLD"}  # a state, no rule
    assert set(lots._WHY) == set(decided) | interim | plain
    for why, (_reason, text) in lots._WHY.items():
        assert ("interim rule" in text) == (why in interim), why
        assert ("DEC-" in text) == (why in decided) and decided.get(why, "") in text, why
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "DEC-151")
    i = start(w, lt)
    submit(w, i)
    no = refused(lambda: decide(w, i, h), R8.MEASUREMENTS_INCOMPLETE, at="disposition")
    assert "interim rule" in str(no.detail) and "DEC-" not in str(no.detail)


def test_a_defect_is_not_larger_than_the_lot(w: World, lot: LotAndHold) -> None:
    """REV-1358 a, P23: compared at the submission; a replaced entry does not count."""
    i = start(w, lot[0])
    measure(w, i)
    code = f8.defect().pk
    big = w.call(lots.record_lot_defect, w.m, i, defect_id=code, quantity="500")
    refused(lambda: submit(w, i), R8.INSPECTED_QUANTITY_INVALID)
    w.call(lots.record_lot_defect, w.m, i, defect_id=code, quantity="10",
           supersedes_lot_defect_id=big.related["lot_defect_id"])  # fmt: skip
    assert submit(w, i).status == "SUBMITTED"


def test_the_warehouse_without_quality_releases_nothing(w: World, lot: LotAndHold) -> None:
    inspect(w, lot[0])
    with warehouse_ports.connected(None):
        refused6(lambda: release(w.a, lot[1]), R6.LOT_INSPECTION_REQUIRED, "not connected")
        refused6(lambda: release(w.a, lot[1], "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "not connected")
    refused6(lambda: release(w.a, lot[1]), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")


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
    decide(w, i, h, "KEEP_ON_HOLD")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_KEEPS_HOLD")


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
    refused(lambda: decide(w, i, h), R8.MEASUREMENT_OUTSIDE_LIMITS, at="disposition")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
    decide(w, i, h, "KEEP_ON_HOLD")
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_KEEPS_HOLD")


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


def test_a_direct_write_does_not_open_a_lot_past_a_rejected_hold(w: World, lot: LotAndHold) -> None:
    """REV-1352, P2: inspected and released once; a later hold is ended as a rejection."""
    lt, h = lot
    by = user()

    def no(rule: str, fn: Callable[[], Any]) -> None:
        with pytest.raises(IntegrityError, match=rule), transaction.atomic():
            fn()

    decide(w, inspect(w, lt), h)
    later = wh.apply_quality_hold(holder("qa_inspector").caller, lot_id=lt.pk, reason=NOTE)
    no("ck_warehouse_quality_hold_inspected.*INSPECTION_OUTDATED", lambda: lf.lift(later, by))
    no("ck_warehouse_material_lot_release_no_active_hold", lambda: lf.lot_status(lt, by))
    i = lf.draft(lt)
    no("ck_warehouse_quality_hold_inspection_waits.*DRAFT", lambda: lf.lift(later, by, "LOT_REJECTED"))
    lf.measure(i)
    lf.submit(i)
    no("ck_warehouse_quality_hold_inspection_waits.*SUBMITTED", lambda: lf.lift(later, by, "LOT_REJECTED"))
    lf.decide(i, later, by, "KEEP_ON_HOLD")
    lf.lift(later, by, "LOT_REJECTED")
    no("ck_warehouse_material_lot_rejected_hold", lambda: lf.lot_status(lt, by))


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
