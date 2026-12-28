"""PHASE_08 / slice 1 (WORK-AHEAD): goods that come back, blocked goods and the use of a permit, as services
inside the process. PHASE_09 does not exist: these tests call what it will call, with synthetic ids."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest
from django.db import connection, transaction

from platform_core.devtools.phase02_engine import holder
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError, EngineContractError
from platform_core.models import OutboxEvent
from platform_core.production import interfaces as production
from platform_core.production import ports
from platform_core.production.models import ReworkOrder, WorkBatch
from platform_core.production.refusals import R7, reason_of
from platform_core.quality import product_models as q
from platform_core.quality.refusals import R8
from platform_core.quality.services import (
    blocked,
    holds,
    inspections,
    permit_use,
    product_reads,
    records,
    returns,
)

from . import test_phase08_product_engine as engine
from .phase08_product_world import Plant, file_for, receive, with_store
from .phase08_world import NOTE, World, refused, world
from .test_phase08_engine_services import product_events
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db
Record = q.QualityReleaseRecord


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def plant(w: World) -> Plant:
    return Plant(w)


def part(
    plant: Plant, outcome: str, qty: int, old: Any, code: str | None = "A+", **kw: Any
) -> dict[str, Any]:
    row: dict[str, Any] = {"outcome": outcome, "quantity": qty, "original_release_record_id": old.pk, **kw}
    if outcome == "RELEASED":
        row["grade_id"] = plant.g.grades[code or "A+"].pk
    return row


def decide(plant: Plant, back: q.QualityReturnReinspection, *parts: dict[str, Any], by: Any = None) -> Any:
    back.refresh_from_db()
    kw = {"parts": list(parts), "note": NOTE, "ncr_id": plant.case}
    return plant.w.call(returns.decide_return, by or plant.w.a, back, **kw)


def shipped(plant: Plant, qty: int = 6, **kw: Any) -> Record:
    """Released, told to Production and received in the store."""
    rec = plant.released(qty, **kw)
    assert rec.disposition is not None
    plant.g.tell(rec.disposition)
    receive(rec, qty)
    return rec


# ================================================================================ what PHASE_09 calls
def test_a_notice_binds_the_records_and_is_idempotent(w: World, plant: Plant) -> None:
    with with_store():
        rec = shipped(plant, 5)
    back, line = uuid.uuid4(), uuid.uuid4()
    said: dict[str, Any] = {"return_id": back, "release_record_ids": [rec.pk], "received_quantity": 3}
    with pytest.raises(EngineContractError), transaction.atomic():
        connection.in_atomic_block, was = False, connection.in_atomic_block
        try:
            returns.announce(w.o.caller, **said)
        finally:
            connection.in_atomic_block = was
    with transaction.atomic():
        pk = returns.announce(w.o.caller, **said)
        assert returns.announce(w.o.caller, **said) == pk
        refused(
            lambda: returns.announce(w.o.caller, **{**said, "received_quantity": 4}),
            R8.RETURN_REQUEST_CONTENT_DIFFERS,
        )
        for fn, kw in (
            (records.withdraw, {}),
            (
                records.correct,
                {
                    "evidence_document_revision_ids": file_for(w.a),
                    "replacements": [{"grade_id": plant.g.grades["A+"].pk, "quantity": 5}],
                },
            ),
        ):
            refused(partial(w.call, fn, w.a, rec, reason=NOTE, **kw), R8.RELEASE_RECORD_IN_USE)
        counted: dict[str, Any] = {
            "return_id": back,
            "origin": "REFUSED",
            "counted_quantity": 2,
            "reason": NOTE,
            "received_at": db_now(),
            "shipment_line_id": line,
            "shipped_quantities": [(rec.pk, 3)],
        }
        refused(
            lambda: returns.request_reinspection(w.o.caller, **{**counted, "counted_quantity": 4}),
            R8.RETURN_QUANTITY_EXCEEDED,
        )
        refused(
            lambda: returns.request_reinspection(w.o.caller, **{**counted, "shipment_line_id": None}),
            R8.INVALID,
        )
        refused(
            lambda: returns.request_reinspection(
                w.o.caller,
                **{
                    **counted,
                    "origin": "RECEIPT_ENTRY_ERROR",
                    "shipment_line_id": None,
                    "shipped_quantities": None,
                },
            ),
            R8.RETURN_REQUEST_CONTENT_DIFFERS,
        )

        def request(**kw: Any) -> uuid.UUID:
            return returns.request_reinspection(w.o.caller, **{**counted, **kw})

        refused(lambda: request(shipped_quantities=None), R8.REQUIRED, at="shipped_quantities")
        refused(lambda: request(shipped_quantities=[]), R8.INVALID, at="shipped_quantities")
        twice = [(rec.pk, 1), (rec.pk, 2)]
        refused(lambda: request(shipped_quantities=twice), R8.INVALID, at="shipped_quantities")
        refused(lambda: request(shipped_quantities=[(rec.pk, 0)]), code="VALIDATION_FAILED")
        other = [(uuid.uuid4(), 3)]
        refused(lambda: request(shipped_quantities=other), R8.RELEASE_NOT_OF_RETURN, at="shipped_quantities")
        refused(
            lambda: request(shipped_quantities=[(rec.pk, 1)]),
            R8.RETURN_QUANTITY_EXCEEDED,
            at="counted_quantity",
        )
        refused(lambda: request(shipped_quantities=[(rec.pk, 6)]), R8.RETURN_QUANTITY_EXCEEDED)  # released: 5
        one = returns.request_reinspection(w.o.caller, **counted)
        assert returns.request_reinspection(w.o.caller, **counted) == one
        refused(
            lambda: returns.request_reinspection(w.o.caller, **{**counted, "counted_quantity": 1}),
            R8.RETURN_REQUEST_CONTENT_DIFFERS,
        )
        refused(lambda: request(shipped_quantities=[(rec.pk, 2)]), R8.RETURN_REQUEST_CONTENT_DIFFERS)
        assert request(shipped_quantities=[(str(rec.pk), 3)]) == one
        refused(lambda: returns.counted_zero(w.o.caller, return_id=back), R8.RETURN_REQUEST_CONTENT_DIFFERS)


def test_no_record_gets_more_back_than_was_shipped_under_it(w: World, plant: Plant) -> None:
    """PHASE_09 fixes the list with the request; the decision keeps to it per record, over all its parts."""

    def rows() -> tuple[int, ...]:
        kinds = (q.QualityReturnDisposition, q.QualityReleaseRecord, q.QualityGradeResult)
        return tuple(k.objects.count() for k in kinds)

    with with_store():
        a, b = shipped(plant), shipped(plant)
        good = partial(part, plant, "RELEASED")
        back = plant.came_back([a, b], 3, shipped=[(a.pk, 1), (b.pk, 3)])
        before = rows()
        for parts in ((good(1, b), good(2, a)), (good(1, a), good(1, b), good(1, a))):
            last = f"parts[{len(parts) - 1}].quantity"
            no = refused(partial(decide, plant, back, *parts), R8.RETURN_QUANTITY_EXCEEDED, at=last)
            assert "shipped" in str(no.detail) and rows() == before
        decide(plant, back, good(1, a), good(2, b))
        only_b = plant.came_back([a, b], 3, shipped=[(b.pk, 4)])  # a is not listed: nothing was shipped
        refused(lambda: decide(plant, only_b, good(1, a), good(2, b)), R8.RETURN_QUANTITY_EXCEEDED)
        decide(plant, only_b, good(3, b))
        back.refresh_from_db()
        assert back.state == "DECIDED"


def test_rev1360_all_returns_of_a_shipment_line_stay_within_what_left(w: World, plant: Plant) -> None:
    """The probe of the review: 5 of 10 pieces left on the line, and 3 come back three times."""
    line = uuid.uuid4()
    with with_store():
        rec = shipped(plant, 10)

        def back(n: int, gross: int = 5, on: uuid.UUID = line) -> q.QualityReturnReinspection:
            return plant.came_back([rec], n, "AFTER_ACCEPTANCE", shipped=[(rec.pk, gross)], line=on)

        first = back(3)
        no = refused(lambda: back(3), R8.RETURN_QUANTITY_EXCEEDED, at="counted_quantity")
        assert "together" in str(no.detail)
        decide(plant, first, part(plant, "RELEASED", 3, rec))
        refused(lambda: back(3), R8.RETURN_QUANTITY_EXCEEDED, at="counted_quantity")  # decided pieces count
        for gross in (9, 2, 4):  # 2: what is left; the number is not net
            refused(lambda: back(2, gross), R8.RETURN_REQUEST_CONTENT_DIFFERS, at="shipped_quantities")  # noqa: B023
        decide(plant, back(2), part(plant, "RELEASED", 2, rec))
        refused(lambda: back(1), R8.RETURN_QUANTITY_EXCEEDED, at="counted_quantity")
        back(4, on=uuid.uuid4())  # another line has its own number


def test_rev1360_two_releases_on_one_line(w: World, plant: Plant) -> None:
    """A notice names only the records it knows, so the lists of one line can differ in their records."""
    line, good = uuid.uuid4(), partial(part, plant, "RELEASED")
    with with_store():
        a, b = shipped(plant), shipped(plant)
        both = [(a.pk, 3), (b.pk, 2)]

        def back(n: int, *of: tuple[uuid.UUID, int]) -> q.QualityReturnReinspection:
            named = [r for r in (a, b) if r.pk in {pk for pk, _n in of}]
            return plant.came_back(named, n, shipped=list(of), line=line)

        one = back(2, *both)
        refused(lambda: back(4, *both), R8.RETURN_QUANTITY_EXCEEDED, at="counted_quantity")
        two = back(2, both[0])  # two of the three pieces of a are bound now
        refused(lambda: back(2, both[0]), R8.RETURN_QUANTITY_EXCEEDED, at="counted_quantity")
        refused(lambda: back(1, (b.pk, 1)), R8.RETURN_REQUEST_CONTENT_DIFFERS, at="shipped_quantities")
        no = refused(lambda: decide(plant, one, good(2, a)), R8.RETURN_QUANTITY_EXCEEDED, at="parts")
        assert "open return" in str(no.detail)
        decide(plant, one, good(1, a), good(1, b))
        decide(plant, two, good(2, a))
        last = back(1, *both)
        refused(lambda: decide(plant, last, good(1, a)), R8.RETURN_QUANTITY_EXCEEDED, at="parts[0].quantity")
        decide(plant, last, good(1, b))


@pytest.mark.parametrize("origin", ["RECEIPT_ENTRY_ERROR", "GRADE_ERROR"])
def test_goods_that_were_not_shipped_name_no_shipped_quantity(w: World, plant: Plant, origin: str) -> None:
    rec = plant.released(5)
    kw: dict[str, Any] = {"return_id": uuid.uuid4(), "origin": origin, "counted_quantity": 1, "reason": NOTE,
                          "received_at": db_now(), "shipped_quantities": [(rec.pk, 1)]}  # fmt: skip
    with transaction.atomic():
        refused(lambda: returns.request_reinspection(w.o.caller, **kw), R8.INVALID, at="shipped_quantities")


def test_a_count_of_zero_frees_the_records(w: World, plant: Plant) -> None:
    rec, back = plant.released(5), uuid.uuid4()
    with transaction.atomic():
        returns.announce(w.o.caller, return_id=back, release_record_ids=[rec.pk], received_quantity=3)
        returns.counted_zero(w.o.caller, return_id=back)
        returns.counted_zero(w.o.caller, return_id=back)
    w.call(records.withdraw, w.a, rec, reason=NOTE)


# ================================================================================ the decision
def test_refused_goods_get_a_new_record_and_the_old_one_stays_used(w: World, plant: Plant) -> None:
    with with_store():
        rec = shipped(plant)
        back = plant.came_back([rec], 4)
        less = part(plant, "RELEASED", 3, rec)
        refused(lambda: decide(plant, back, less), R8.QUANTITY_SUM_MISMATCH, at="parts")
        stranger = Plant(w, grades=plant.g.grades).released(4)
        other = part(plant, "RELEASED", 4, stranger)
        at = "parts[0].original_release_record_id"
        refused(lambda: decide(plant, back, other), R8.RELEASE_NOT_OF_RETURN, at=at)
        refused(lambda: decide(plant, back, part(plant, "RELEASED", 4, rec), by=w.m), R8.APPROVER_IS_MAKER)
        refused(
            lambda: decide(plant, back, part(plant, "RELEASED", 4, rec, "B")), R8.DEVIATION_PERMIT_NOT_NAMED
        )
        refused(lambda: decide(plant, back, part(plant, "SCRAP", 4, rec)), R8.SCRAP_NOT_CONFIRMED)
        rows = [part(plant, "RELEASED", 4, rec)]
        w.do(returns.decide_return, w.a, back, parts=rows, note=NOTE)
        new = Record.objects.get(return_part__return_disposition__return_reinspection=back)
        assert (new.origin, new.quantity, new.disposition_id, new.state) == (
            "CUSTOMER_RETURN",
            4,
            None,
            "ACTIVE",
        )
        refused(lambda: decide(plant, back, *rows), R8.RETURN_ALREADY_DECIDED)
        refused(lambda: w.call(records.withdraw, w.a, new, reason=NOTE), R8.RELEASE_RECORD_IN_USE)
        refused(lambda: w.call(records.withdraw, w.a, rec, reason=NOTE), R8.RELEASE_RECORD_IN_USE)


@pytest.mark.parametrize("outcome", ["REWORK", "SCRAP"])
def test_refused_goods_for_rework_wait_for_the_port_of_phase_09(w: World, plant: Plant, outcome: str) -> None:
    """Nothing is written when Production cannot ask for the return."""
    with with_store():
        rec = shipped(plant)
        back = plant.came_back([rec], 4)
    parts = part(plant, "RELEASED", 3, rec), part(plant, outcome, 1, rec, scrap_confirmed=outcome == "SCRAP")
    assert (
        reason_of(refused(lambda: decide(plant, back, *parts), code="STATE_TRANSITION_NOT_ALLOWED"))
        == R7.INTERFACE_NOT_CONNECTED
    )
    assert not q.QualityReturnDisposition.objects.exists()
    back.refresh_from_db()
    assert back.state != "DECIDED"
    with with_store() as store:  # what PHASE_09 will answer
        store.returns[back.return_id] = ports.CustomerReturn(
            return_id=back.return_id, serial_id=plant.g.serial.pk, returned_qty=4
        )
        decide(plant, back, *parts)
    row = q.QualityReturnDispositionPart.objects.get(outcome=outcome)
    assert row.quantity == 1
    batch = WorkBatch.objects.get(source_id=back.return_id)  # one piece, in a batch of its own
    assert (batch.source_kind, batch.serial_id) == ("CUSTOMER_RETURN", plant.g.serial.pk)
    made = ReworkOrder.objects.filter(batch_operation__work_batch=batch, qty=1).count()
    assert made == (1 if outcome == "REWORK" else 0)


def test_a_wrong_receipt_goes_back_under_the_same_decision(w: World, plant: Plant) -> None:
    with with_store():
        rec = plant.released(6)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        receipt = receive(rec, 6)
        back = plant.came_back([rec], 5, "RECEIPT_ENTRY_ERROR", receipt=receipt)
        parts = (
            part(plant, "RELEASED", 2, rec),
            part(plant, "REWORK", 2, rec),
            part(plant, "SCRAP", 1, rec, scrap_confirmed=True),
        )
        out = decide(plant, back, *parts)
        given = ReworkOrder.objects.filter(
            batch_operation__work_batch__source_id=out.related["return_disposition_id"]
        )
        assert list(given.values_list("qty", flat=True)) == [2]
        new = Record.objects.get(return_part__isnull=False)
        assert new.disposition_id == rec.disposition_id
        receive(new, 2)
        with pytest.raises(Exception):  # noqa: B017 - never more than the new record
            receive(new, 1)


def test_a_wrong_grade_is_released_anew_or_goes_to_rework_and_scrap(w: World) -> None:
    plant = Plant(w, required="B")
    with with_store():
        rec = shipped(plant, code="A")
        plant.hold(rec)
        back = plant.came_back([rec], 6, "GRADE_ERROR")
        out = decide(
            plant,
            back,
            part(plant, "RELEASED", 3, rec, "B"),
            part(plant, "REWORK", 2, rec),
            part(plant, "SCRAP", 1, rec, scrap_confirmed=True),
        )
    new = Record.objects.get(return_part__isnull=False)
    assert (new.grade.code, new.quantity) == ("B", 3)
    made = WorkBatch.objects.filter(source_id=out.related["return_disposition_id"])
    assert sorted(made.values_list("source_kind", "planned_qty")) == [
        ("STORE_BLOCKED", 1),
        ("STORE_BLOCKED", 2),
    ]
    assert ReworkOrder.objects.get(batch_operation__work_batch__in=made).qty == 2


def test_a_critical_defect_in_a_return_releases_nothing(w: World, plant: Plant) -> None:
    """DEC-149."""
    from platform_core.devtools import phase08_factories as f8

    with with_store():
        rec = shipped(plant)
        back = uuid.uuid4()
        with transaction.atomic():
            returns.announce(w.o.caller, return_id=back, release_record_ids=[rec.pk], received_quantity=2)
            pk = returns.request_reinspection(
                w.o.caller,
                return_id=back,
                origin="REFUSED",
                counted_quantity=2,
                reason=NOTE,
                received_at=db_now(),
                shipment_line_id=uuid.uuid4(),
                shipped_quantities=[(rec.pk, 2)],
            )
        assert plant.g.spec is not None
        again = partial(
            inspections.start_return_inspection, return_reinspection_id=pk, spec_revision_id=plant.g.spec.pk
        )
        unnamed = partial(inspections.start_return_inspection, return_reinspection_id=pk)
        refused(lambda: w.call(unnamed, w.m), R8.REQUIRED, at="spec_revision_id")
        out = w.call(again, w.m)
        i = q.QualityInspection.objects.get(pk=out.id)
        refused(
            lambda: w.call(again, w.m),
            R8.INSPECTION_ALREADY_OPEN,
        )
        plant.answer(i)
        w.call(inspections.record_defect, w.m, i, defect_id=f8.defect(severity="CRITICAL").pk, quantity=1)
        i.refresh_from_db()
        w.call(inspections.submit_inspection, w.m, i, inspected_quantity=2, note=NOTE)
        ret = q.QualityReturnReinspection.objects.get(pk=pk)
        refused(lambda: decide(plant, ret, part(plant, "RELEASED", 2, rec)), R8.CRITICAL_DEFECT_HOLDS_WORK)


def test_a_cancelled_inspection_of_a_return_starts_again(w: World, plant: Plant) -> None:
    with with_store():
        rec = shipped(plant)
        back = plant.came_back([rec], 2)
        i = q.QualityInspection.objects.get(return_reinspection=back)
        w.do(inspections.cancel_inspection, w.m, i, reason=NOTE)
        refused(lambda: decide(plant, back, part(plant, "RELEASED", 2, rec)), R8.INSPECTION_NOT_SUBMITTED)
        w.call(
            inspections.start_return_inspection,
            w.m,
            return_reinspection_id=back.pk,
            spec_revision_id=i.spec_revision_id,
        )


# ================================================================================ blocked goods
def test_blocked_goods_leave_the_store_piece_by_piece(w: World, plant: Plant) -> None:
    with with_store():
        rec = shipped(plant)
        h = plant.hold(rec)
        cut: dict[str, Any] = {"product_hold_id": h.pk, "quantity": 4, "reason": NOTE}
        refused(lambda: w.call(blocked.decide_blocked, w.a, kind="SCRAP", **cut), R8.SCRAP_NOT_CONFIRMED)
        refused(
            lambda: w.call(blocked.decide_blocked, w.a, kind="REWORK", **{**cut, "quantity": 7}),
            R8.BLOCKED_GOODS_QUANTITY_EXCEEDED,
        )
        refused(lambda: w.call(blocked.decide_blocked, w.m, kind="REWORK", **cut), R8.APPROVER_IS_MAKER)
        out = w.do(blocked.decide_blocked, w.a, kind="REWORK", **cut)
        h.refresh_from_db()
        refused(lambda: w.call(holds.release_hold, w.a2, h, note=NOTE), R8.BLOCKED_GOODS_STILL_OPEN)

        def issue(total: int) -> str:
            with transaction.atomic():
                return blocked.goods_issued(
                    w.o.caller, blocked_goods_disposition_id=out.id, issued_quantity=total
                )

        assert issue(3) == issue(3) == "OPEN"
        refused(lambda: issue(5), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED)
        refused(lambda: issue(2), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED)
        assert issue(4) == issue(4) == "ISSUED"
        made = ReworkOrder.objects.filter(batch_operation__work_batch__source_id=out.id).values_list(
            "qty", flat=True
        )
        assert sorted(made) == [1, 3]  # exactly what left, once
        w.call(holds.release_hold, w.a2, h, note=NOTE)


# ================================================================================ permits at dispatch
def test_rev1341_the_part_that_left_before_is_ended_by_another_person(w: World, plant: Plant) -> None:
    """10 released, 6 received, 4 of them shipped without a permit: Quality does not see that."""
    with with_store() as store:
        rec = plant.released(10)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        receive(rec, 6)
        h = plant.hold(rec)
        out = w.call(
            blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=6, reason=NOTE
        )
        b = q.QualityBlockedGoodsDisposition.objects.get(pk=out.id)
        seen = b.row_version

        def issue(total: int) -> str:
            with transaction.atomic():
                return blocked.goods_issued(
                    w.o.caller, blocked_goods_disposition_id=b.pk, issued_quantity=total
                )

        issue(2)

        def lone(total: int, n: int = 1) -> None:
            """REV-1357, P7: a call to Production that no posting of the store stands behind."""
            with pytest.raises(AleekhanError) as exc, transaction.atomic():
                production.open_returned_goods_rework(
                    w.o.caller, source_kind="STORE_BLOCKED", source_id=b.pk, serial_id=rec.serial_id,
                    source_work_batch_id=rec.work_batch_id, outcome="REWORK", returned_qty=total, qty=n,
                    idempotency_key=uuid.uuid4().hex,
                )  # fmt: skip
            assert [e.code for e in exc.value.errors] == [str(R7.RETURN_EXCEEDS_RETURNED_QTY)]

        assert [(x.qty, x.posted) for x in ports.goods_decision(b.pk)] == [(6, 2)]
        lone(6, 4)
        lone(6)
        h.refresh_from_db()
        refused(lambda: w.call(holds.release_hold, w.a2, h, note=NOTE), R8.BLOCKED_GOODS_STILL_OPEN)
        refused(lambda: plant.came_back([rec], 2), R8.RETURN_QUANTITY_EXCEEDED)

        end = partial(w.call, blocked.end_blocked)
        refused(lambda: end(w.a2, b, reason=NOTE, expected_version=seen), code="VERSION_CONFLICT")
        b.refresh_from_db()
        refused(lambda: end(w.a2, b, reason=""), R8.REQUIRED)
        refused(lambda: end(w.a, b, reason=NOTE), R8.APPROVER_IS_MAKER, at="blocked_goods_disposition_id")
        refused(lambda: end(w.m, b, reason=NOTE), R8.APPROVER_IS_MAKER)  # he inspected
        batches = WorkBatch.objects.count()
        held = h.row_version
        done = end(w.a2, b, reason=NOTE)
        b.refresh_from_db()
        h.refresh_from_db()
        assert (done.state, b.issued_quantity, b.ended_by_id) == ("ENDED", 2, w.a2.pk)
        assert h.status == "ACTIVE" and h.row_version > held  # the hold stays its own step
        rec.refresh_from_db()
        assert rec.state == "ON_HOLD" and WorkBatch.objects.count() == batches  # nothing is booked
        assert [(x.qty, x.posted) for x in ports.goods_decision(b.pk)] == [(2, 2)]
        lone(2)
        lone(6)
        refused(lambda: end(w.a2, b, reason=NOTE), R8.STATE_NOT_ALLOWED)
        assert issue(2) == "ENDED"  # a repetition
        refused(lambda: issue(3), R8.STATE_NOT_ALLOWED)  # posted out after the end
        refused(lambda: issue(6), R8.STATE_NOT_ALLOWED)

        back = plant.came_back([rec], 2, port=store)
        refused(lambda: plant.came_back([rec], 3), R8.RETURN_QUANTITY_EXCEEDED)  # 6 - 2 posted - 2 back = 2
        decide(plant, back, part(plant, "RELEASED", 2, rec))
        refused(  # he ended it
            lambda: w.call(holds.release_hold, w.a2, h, note=NOTE), R8.APPROVER_IS_MAKER, at="product_hold_id"
        )
        w.call(holds.release_hold, w.a, h, note=NOTE)
        refused(lambda: receive(rec, 5), code="STATE_TRANSITION_NOT_ALLOWED")
        receive(rec, 4)


def test_the_use_of_a_permit_is_booked_once_and_comes_back_with_a_wrong_dispatch(
    w: World, plant: Plant
) -> None:
    dp = plant.g.permit("A", 6)
    line = uuid.uuid4()

    def book(*lines: tuple[uuid.UUID, Any, int]) -> tuple[uuid.UUID, ...]:
        rows = [{"shipment_line_id": a, "release_record_id": r.pk, "quantity": n} for a, r, n in lines]
        with transaction.atomic():
            return permit_use.book_use(w.o.caller, lines=rows)

    with with_store():
        rec, plain = shipped(plant, 6, code="A", permit=dp), plant.released(2)
        assert book((uuid.uuid4(), plain, 2)) == ()
        used = book((line, rec, 4), (line, plain, 1))
        assert len(used) == 1 and book((line, rec, 4)) == used
        refused(lambda: book((line, rec, 3)), R8.INVALID)
        refused(lambda: book((uuid.uuid4(), rec, 3)), R8.DEVIATION_QUANTITY_EXCEEDED)
        given = product_reads.grade_allowance(w.a.caller, plant.g.serial.pk, plant.g.grades["A"].pk)
        assert given.permit_remaining_quantity == 0
        back = plant.came_back([rec], 4, "DISPATCH_ENTRY_ERROR")
        rows = [part(plant, "RELEASED", 4, rec, "A", deviation_permit_id=dp.pk)]
        w.call(returns.decide_return, w.a, back, parts=rows, note=NOTE)  # the room of the four pieces is free
    kinds = product_reads.permit_uses(w.a.caller, dp.pk).values_list("entry_kind", "quantity")
    assert sorted(kinds) == [("GIVE_BACK", 4), ("USE", 4)]


def test_these_calls_have_no_permission_of_their_own_but_production_checks_its_caller(
    w: World, plant: Plant
) -> None:
    with with_store():
        rec = shipped(plant)
        out = w.call(
            blocked.decide_blocked,
            w.a,
            product_hold_id=plant.hold(rec).pk,
            kind="REWORK",
            quantity=1,
            reason=NOTE,
        )
        with pytest.raises(Exception) as exc, transaction.atomic():
            blocked.goods_issued(
                holder("employee").caller, blocked_goods_disposition_id=out.id, issued_quantity=1
            )
        assert str(getattr(exc.value, "code", "")) == "ACCESS_DENIED"
    assert q.QualityBlockedGoodsDisposition.objects.get(pk=out.id).issued_quantity == 0


def test_every_event_of_the_product_part_is_emitted_by_a_command(w: World) -> None:
    """The scenarios of both files once more, each taken back; together they emit the whole catalogue."""
    seen: set[str] = set()
    scenarios: tuple[Callable[..., None], ...] = (
        engine.test_a_decision_divides_the_pieces_and_production_books_the_same,
        engine.test_a_decision_is_taken_back_whole_with_its_records,
        engine.test_a_repetition_returns_the_first_answer_and_other_content_is_refused,
        engine.test_the_part_that_is_not_received_is_corrected_under_a_hold,
        engine.test_reads,
        test_a_count_of_zero_frees_the_records,
        test_refused_goods_get_a_new_record_and_the_old_one_stays_used,
        test_blocked_goods_leave_the_store_piece_by_piece,
        test_rev1341_the_part_that_left_before_is_ended_by_another_person,
        test_the_use_of_a_permit_is_booked_once_and_comes_back_with_a_wrong_dispatch,
        test_a_cancelled_inspection_of_a_return_starts_again,
    )
    for scenario in scenarios:
        with transaction.atomic():
            alone = "plant" not in inspect.signature(scenario).parameters
            scenario(*((w,) if alone else (w, Plant(w))))
            seen |= set(OutboxEvent.objects.values_list("event_type", flat=True))
            transaction.set_rollback(True)
    want = {t for t in product_events() if not t.startswith("quality.lot_inspection.")}
    assert want <= seen, want - seen


@pytest.mark.parametrize("origin", ["REFUSED", "RECEIPT_ENTRY_ERROR"])
def test_rev1321_production_gets_exactly_the_decided_parts(w: World, plant: Plant, origin: str) -> None:
    """No table compares them, so the engine has to be right. Two parts of one kind are two batches."""
    with with_store() as store:
        rec = plant.released(9)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        receipt = receive(rec, 9)
        wrong = receipt if origin == "RECEIPT_ENTRY_ERROR" else None
        back = plant.came_back([rec], 9, origin, receipt=wrong, port=store)
        out = decide(
            plant,
            back,
            part(plant, "RELEASED", 2, rec),
            part(plant, "REWORK", 1, rec),
            part(plant, "REWORK", 3, rec),
            part(plant, "SCRAP", 3, rec, scrap_confirmed=True),
        )
        source = back.return_id if wrong is None else uuid.UUID(out.related["return_disposition_id"])
        made = WorkBatch.objects.filter(source_id=source)
        assert sorted(made.values_list("planned_qty", "returned_qty")) == [(1, 9), (3, 9), (3, 9)]
        again = ReworkOrder.objects.filter(batch_operation__work_batch__in=made)
        assert sorted(again.values_list("qty", flat=True)) == [1, 3]
        assert WorkBatch.objects.filter(source_id__isnull=False).count() == 3
