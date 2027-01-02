"""07.3 part B: work orders and batches through the services (synthetic data)."""

from __future__ import annotations

import uuid
from functools import partial
from typing import Any

import pytest
from django.db import DatabaseError, transaction

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools.engine_fixtures import with_role
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, AleekhanError, NotFound, VersionConflict
from platform_core.engineering.models import TechnicalPackage
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.production import batches, floor, orders, p7common, ports, preview, route
from platform_core.production import models as m
from platform_core.production.figures import operation_figures
from platform_core.production.refusals import R7
from platform_core.production.route import OpFacts, RouteFacts

from .phase07_floor import Doubles, cancel_line, doubles, key, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_engine_pure import BAG
from .test_phase07_guards import LINE, ROOT

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db
uid = uuid.uuid4
WHY = "synthetic reason"

ALTERNATIVES = RouteFacts(
    (
        OpFacts("cut", node="root"),
        OpFacts("hand", node="root", group="G"),
        OpFacts("press", node="root", group="G"),
        OpFacts("gate", "QC", node="root", gate=True),
    ),
    (("cut", "hand"), ("cut", "press"), ("hand", "gate"), ("press", "gate")),
    (ROOT,),
)


@pytest.fixture
def plant() -> Plant:
    return Plant(LINE)


@pytest.fixture
def running(plant: Plant) -> Plant:
    return plant.running(6)


def sent(event: str, **payload: Any) -> int:
    fields = {f"payload__{k}": v if v is None else str(v) for k, v in payload.items()}
    return OutboxEvent.objects.filter(event_type=event, **fields).count()


def logged(action: str) -> int:
    return AuditEvent.objects.filter(action=action).count()


def rows() -> tuple[int, ...]:
    counted: tuple[Any, ...] = (m.WorkOrder, m.WorkBatch, m.ProductionPosting, AuditEvent, OutboxEvent)
    return tuple(x.objects.count() for x in counted)


# ------------------------------------------------------------------------------------------- the order
def test_an_order_takes_its_quantity_from_the_released_order_line(plant: Plant) -> None:
    order = plant.create()
    assert (order.status, order.quantity, order.uom_id) == ("DRAFT", 6, "PIECE")
    assert sent("production.work_order.created", work_order_id=order.pk, serial_id=plant.serial.pk) == 1
    assert logged("production.work_order.create") == 1
    before = rows()
    with refuses(R7.WORK_ORDER_EXISTS):
        plant.create()
    assert rows() == before


def test_a_serial_outside_the_demand_gets_no_order(plant: Plant) -> None:
    other, _ = f6.serial_with_package()
    with refuses(R7.SERIAL_NOT_RELEASED):
        orders.create_work_order(plant.pm, serial_id=other.pk)
    with pytest.raises(NotFound):
        orders.create_work_order(plant.pm, serial_id=uid())


def test_who_may_run_an_order(plant: Plant) -> None:
    with pytest.raises(AccessDenied):
        orders.create_work_order(plant.sup, serial_id=plant.serial.pk)
    order = plant.create()
    officer = with_role("planning_officer")[1]
    with pytest.raises(AccessDenied):  # creates, but does not release
        orders.release_work_order(
            officer, order.pk, expected_version=order.row_version, confirmed_separate_pairs=[]
        )
    with pytest.raises(NotFound):
        orders.hold_work_order(plant.pm, uid(), expected_version=1, reason=WHY)


def test_the_release_pins_the_package(plant: Plant) -> None:
    draft = plant.create().row_version
    order = plant.release()
    assert order.status == "RELEASED" and order.schedule_version_id is None
    assert order.technical_package_id == plant.package.pk
    assert order.bom_revision_id == plant.package.released_bom_revision_id
    assert order.opc_revision_id == plant.package.released_opc_revision_id
    assert order.released_by_id == plant.pm.user_id
    assert sent("production.work_order.released", work_order_id=order.pk) == 1
    before = rows()
    with pytest.raises(VersionConflict):  # the repetition
        orders.release_work_order(plant.pm, order.pk, expected_version=draft, confirmed_separate_pairs=[])
    with refuses(R7.STATE_NOT_ALLOWED):
        orders.release_work_order(
            plant.pm, order.pk, expected_version=order.row_version, confirmed_separate_pairs=[]
        )
    assert rows() == before


def test_the_release_needs_exactly_the_derived_pairs() -> None:
    plant = Plant(BAG)
    order = plant.create()
    release = partial(orders.release_work_order, plant.pm, order.pk, expected_version=order.row_version)
    with refuses(R7.SEPARATE_PIECES_NOT_CONFIRMED):
        release(confirmed_separate_pairs=[])
    wrong = {"first_operation_id": uid(), "second_operation_id": uid()}
    with refuses(R7.SEPARATE_PIECES_NOT_CONFIRMED):
        release(confirmed_separate_pairs=[*plant.pairs(), wrong])
    with refuses(R7.INVALID):
        release(confirmed_separate_pairs=[{"first_operation_id": uid()}])
    assert not m.WorkOrderSeparatePair.objects.exists()
    plant.release()
    stored = list(m.WorkOrderSeparatePair.objects.all())
    named = [{plant.names[p.first_operation_id], plant.names[p.second_operation_id]} for p in stored]
    assert {"body", "handle"} in named and len(named) == len(plant.pairs())
    assert {p.confirmed_by_id for p in stored} == {plant.pm.user_id}


def test_the_route_is_checked_before_any_lock(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    order, seen = plant.create(), []
    real = route.check_release_confirmed

    def check(*a: Any, **kw: Any) -> Any:
        seen.append("check")
        return real(*a, **kw)

    def lock(*a: Any, **kw: Any) -> Any:
        seen.append("lock")
        return changing(*a, **kw)

    changing = p7common.changing
    monkeypatch.setattr(orders, "check_release_confirmed", check)
    monkeypatch.setattr(orders, "changing", lock)
    orders.release_work_order(
        plant.pm, order.pk, expected_version=order.row_version, confirmed_separate_pairs=[]
    )
    assert seen == ["check", "lock"]


def test_another_package_during_the_check_stops_the_release(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = plant.create()
    found = iter([plant.package, TechnicalPackage(pk=uid())])
    monkeypatch.setattr(orders, "_package", lambda _: next(found))
    with refuses(R7.PACKAGE_NOT_RELEASED):
        orders.release_work_order(
            plant.pm, order.pk, expected_version=order.row_version, confirmed_separate_pairs=[]
        )


def test_hold_and_resume(running: Plant, doubles: Doubles) -> None:
    order = running.fresh()
    with refuses(R7.REQUIRED):
        orders.hold_work_order(running.pm, order.pk, expected_version=order.row_version, reason=" ")
    held = orders.hold_work_order(running.pm, order.pk, expected_version=order.row_version, reason=WHY)
    assert (held.status, held.hold_reason) == ("ON_HOLD", WHY)
    with refuses(R7.STATE_NOT_ALLOWED):
        orders.hold_work_order(running.pm, order.pk, expected_version=held.row_version, reason=WHY)
    with pytest.raises(VersionConflict):
        orders.resume_work_order(running.pm, order.pk, expected_version=order.row_version, reason=WHY)
    back = orders.resume_work_order(running.pm, order.pk, expected_version=held.row_version, reason=WHY)
    assert back.status == "RELEASED"
    with refuses(R7.STATE_NOT_ALLOWED):
        orders.resume_work_order(running.pm, order.pk, expected_version=back.row_version, reason=WHY)
    assert sent("production.work_order.held") == sent("production.work_order.resumed") == 1


def test_an_order_that_is_not_finished_is_not_closed(running: Plant, doubles: Doubles) -> None:
    order = running.fresh()
    with refuses(R7.STATE_NOT_ALLOWED):
        orders.close_work_order(running.pm, order.pk, expected_version=order.row_version, reason=WHY)


def test_cancelling_waits_for_its_decision(plant: Plant) -> None:
    order = plant.create()
    with pytest.raises(AccessDenied):  # nobody holds the right before the decision
        orders.cancel_work_order(plant.pm, order.pk, expected_version=1, reason=WHY)


# ------------------------------------------------------------------------------------------- batches
def test_a_batch_on_a_line(plant: Plant) -> None:
    plant.create()
    with refuses(R7.STATE_NOT_ALLOWED):
        plant.new_batch(4)  # not released yet
    plant.release()
    k = key()
    batch = plant.new_batch(4, idempotency_key=k)
    assert (batch.planned_qty, batch.status, batch.batch_kind) == (4, "PLANNED", "STANDARD")
    ops = m.BatchOperation.objects.filter(work_batch=batch)
    assert {o.line_id for o in ops} == {plant.line.pk} and ops.count() == len(LINE.ops)
    assert sent("production.batch.created", work_batch_id=batch.pk) == 1
    before = rows()
    assert plant.new_batch(4, idempotency_key=k).pk == batch.pk
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        plant.new_batch(2, idempotency_key=k)
    with refuses(R7.BATCH_QTY_EXCEEDS_ORDER):
        plant.new_batch(3)
    for wrong in (0, -1, 1.5, "2", True, None):
        with refuses(R7.REQUIRED if wrong is None else R7.QUANTITY_NOT_INTEGER):
            plant.new_batch(wrong)
    assert rows() == before


def test_a_batch_belongs_to_the_line_of_its_supervisor(plant: Plant) -> None:
    plant.running()
    other = new_line()
    with pytest.raises(NotFound):
        plant.new_batch(2, line_id=other.pk)
    with pytest.raises(NotFound):  # no line: only a factory-wide right
        plant.new_batch(2, line_id=None)
    with pytest.raises(AccessDenied):
        plant.new_batch(2, caller=plant.operator)
    free = plant.new_batch(2, line_id=None, caller=plant.pm)
    assert not m.BatchOperation.objects.filter(work_batch=free, line__isnull=False).exists()
    type(other).objects.filter(pk=other.pk).update(status="INACTIVE")
    with refuses(R7.INVALID):
        plant.new_batch(2, line_id=other.pk, caller=plant.pm)


def test_a_route_with_alternatives_needs_the_choice() -> None:
    plant = Plant(ALTERNATIVES).running()
    with refuses(R7.ALTERNATIVE_NOT_CHOSEN):
        plant.new_batch(6)
    pick = {"opc_operation_id": plant.ops["hand"].pk, "decision": "EXECUTE", "reason": WHY}
    batch = plant.new_batch(6, route_decisions=[pick])
    assert (plant.op("hand").state, plant.op("press").state) == ("OPEN", "SKIPPED")
    assert plant.op("hand").route_decision_reason == WHY
    op = plant.op("press")
    batches.decide_route(plant.sup, op.pk, decision="EXECUTE", reason=WHY, expected_version=op.row_version)
    assert (plant.op("hand").state, plant.op("press").state) == ("SKIPPED", "OPEN")
    assert sent("production.batch.route_decided", work_batch_id=batch.pk) == 1
    assert plant.book.batches[0].route.m == {plant.ops[n].pk: 1 for n in ("cut", "press", "gate")}


def test_an_optional_operation_is_skipped_at_once_and_stays_so_after_a_split() -> None:
    plant = Plant(LINE).running()
    skip = {"opc_operation_id": plant.ops["polish"].pk, "decision": "SKIP", "reason": WHY}
    batch = plant.new_batch(4, route_decisions=[skip])
    new = batches.split_batch(
        plant.sup,
        batch.pk,
        qty=1,
        completed_operation_ids=[],
        reason=WHY,
        expected_version=batch.row_version,
        idempotency_key=key(),
    )
    for b in (batch, new):
        op = plant.op("polish", b)
        assert (op.state, op.route_decision, op.route_decision_reason) == ("SKIPPED", "SKIP", WHY)
        assert plant.ops["polish"].pk not in plant.book.batches[0].route.m


def test_an_optional_operation_is_skipped(running: Plant) -> None:
    op, cut = running.op("polish"), running.op("cut")
    skip = partial(batches.decide_route, decision="SKIP", reason=WHY)
    with refuses(R7.OPERATION_NOT_OPTIONAL):
        skip(running.sup, cut.pk, expected_version=cut.row_version)
    with pytest.raises(NotFound):
        skip(supervisor(new_line()), op.pk, expected_version=op.row_version)
    with refuses(R7.INVALID):
        batches.decide_route(running.sup, op.pk, decision="NO", reason=WHY, expected_version=1)
    done = skip(running.sup, op.pk, expected_version=op.row_version)
    assert done.state == "SKIPPED" and done.route_decision_reason == WHY
    with pytest.raises(VersionConflict):
        skip(running.sup, op.pk, expected_version=op.row_version)


def test_a_batch_goes_to_another_line_before_it_has_units(running: Plant) -> None:
    other, batch = new_line(), running.batch()
    assign = partial(batches.assign_batch_line, batch_operation_ids=running.op_ids(["cut", "paint"]))
    with pytest.raises(NotFound):  # his line, but not the new one
        assign(running.sup, batch.pk, line_id=other.pk, expected_version=batch.row_version)
    with pytest.raises(NotFound):
        assign(supervisor(other), batch.pk, line_id=other.pk, expected_version=batch.row_version)
    with refuses(R7.INVALID):
        assign(running.pm, batch.pk, line_id=running.line.pk, expected_version=batch.row_version)
    moved = assign(running.pm, batch.pk, line_id=other.pk, expected_version=batch.row_version)
    assert moved.row_version > batch.row_version
    assert running.op("cut").line_id == running.op("paint").line_id == other.pk
    assert running.op("stamp").line_id == running.line.pk
    assert sent("production.batch.line_assigned", work_batch_id=batch.pk) == 1
    with pytest.raises(VersionConflict):
        assign(running.pm, batch.pk, line_id=running.line.pk, expected_version=batch.row_version)
    with refuses(R7.INVALID):
        batches.assign_batch_line(
            running.pm,
            batch.pk,
            line_id=other.pk,
            batch_operation_ids=[uid()],
            expected_version=moved.row_version,
        )


def test_a_second_line_needs_an_approved_split(plant: Plant) -> None:
    plant.running(3)
    other = new_line()
    with refuses(R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL):
        plant.new_batch(3, line_id=other.pk, caller=plant.pm)
    second = plant.new_batch(3)
    with refuses(R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL):
        batches.assign_batch_line(
            plant.pm,
            second.pk,
            line_id=other.pk,
            batch_operation_ids=plant.op_ids(["cut"], second),
            expected_version=second.row_version,
        )


def split(p: Plant, qty: Any, done: list[str], **over: Any) -> m.WorkBatch:
    batch = p.batch()
    given: dict[str, Any] = {
        "qty": qty,
        "completed_operation_ids": p.op_ids(done),
        "reason": WHY,
        "expected_version": batch.row_version,
        "idempotency_key": key(),
    }
    return batches.split_batch(over.pop("caller", p.sup), batch.pk, **{**given, **over})


def test_split_and_merge(running: Plant) -> None:
    first, k = running.batch(), key()
    new = split(running, 2, [], idempotency_key=k)
    first.refresh_from_db()
    assert (first.planned_qty, new.planned_qty) == (4, 2)
    assert {o.line_id for o in m.BatchOperation.objects.filter(work_batch=new)} == {running.line.pk}
    ends = {"source_work_batch_id": first.pk, "target_work_batch_id": new.pk}
    assert sent("production.batch.split", **ends, line_split_request_id=None) == 1
    assert m.BatchLink.objects.get(kind="SPLIT").reason == WHY
    before = rows()
    assert split(running, 2, [], idempotency_key=k).pk == new.pk
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        split(running, 1, [], idempotency_key=k)
    with refuses(R7.SPLIT_TAKES_WHOLE_BATCH):
        split(running, 4, [])
    with refuses(R7.SPLIT_POINT_NOT_UNIFORM):
        split(running, 1, ["paint"])
    with refuses(R7.SPLIT_UNITS_NOT_FREE):
        split(running, 1, ["setup", "cut"] if "setup" in running.book.batches[0].route.m else ["cut"])
    with pytest.raises(VersionConflict):
        split(running, 1, [], expected_version=first.row_version - 1)
    with pytest.raises(NotFound):
        split(running, 1, [], caller=supervisor(new_line()))
    assert rows() == before

    merge = partial(batches.merge_batches, running.sup, first.pk, reason=WHY)
    with refuses(R7.REQUIRED):
        merge(other_batch_ids=[], expected_version=first.row_version, idempotency_key=key())
    k = key()
    whole = merge(other_batch_ids=[new.pk], expected_version=first.row_version, idempotency_key=k)
    new.refresh_from_db()
    assert whole.planned_qty == 6 and (new.status, new.merged_into_id) == ("MERGED", first.pk)
    assert sent("production.batch.merged", source_work_batch_id=new.pk, target_work_batch_id=first.pk) == 1
    again = merge(other_batch_ids=[new.pk], expected_version=first.row_version, idempotency_key=k)
    assert again.pk == first.pk
    with refuses(R7.STATE_NOT_ALLOWED):
        merge(other_batch_ids=[new.pk], expected_version=whole.row_version, idempotency_key=key())


def test_only_batches_of_one_order_and_one_line_are_merged(plant: Plant) -> None:
    plant.running(3)
    first, second = plant.batch(), plant.new_batch(3)
    stranger = Plant(LINE).running(2)
    merge = partial(
        batches.merge_batches,
        plant.pm,
        first.pk,
        reason=WHY,
        expected_version=first.row_version,
        idempotency_key=key(),
    )
    with refuses(R7.INVALID):
        merge(other_batch_ids=[stranger.batch().pk])
    m.BatchOperation.objects.filter(work_batch=second).update(line=None)
    with refuses(R7.MERGE_BATCH_NOT_FREE):
        merge(other_batch_ids=[second.pk])


def test_without_quality_and_finished_goods_an_order_stays_open(running: Plant) -> None:
    """Material is connected to the own tables (07.2 part B); nobody asked for a return here."""
    assert ports.open_returns(running.order.pk) is False
    with pytest.raises(AleekhanError):
        orders.close_work_order(
            running.pm, running.order.pk, reason=WHY, expected_version=running.order.row_version
        )


def test_nothing_new_begins_for_a_cancelled_customer_order(doubles: Doubles) -> None:
    """REV-1016. What becomes of an order that was released before is DEC-123."""
    draft, released = Plant(LINE), Plant(LINE).running(4)
    draft.create()
    pairs = draft.pairs()
    for p in (draft, released):
        cancel_line(p.serial.pk, p.pm)
    before = rows()
    with refuses(R7.SERIAL_CANCELLED):
        orders.release_work_order(
            draft.pm,
            draft.order.pk,
            expected_version=draft.order.row_version,
            confirmed_separate_pairs=pairs,
        )
    with refuses(R7.SERIAL_CANCELLED):
        released.new_batch(2)
    with refuses(R7.SERIAL_CANCELLED):
        floor.start_operation(released.operator, released.op("cut").pk, idempotency_key=key())
    assert rows() == before
    ops = m.BatchOperation.objects.filter(pk=released.op("cut").pk)
    shown = preview.start_blockers(released.sup, list(ops), operation_figures([released.batch().pk]))
    assert R7.SERIAL_CANCELLED in shown[ops[0].pk]
    with pytest.raises(DatabaseError, match="ck_production_work_order_serial"), transaction.atomic():
        m.WorkOrder.objects.filter(pk=draft.order.pk).update(status="RELEASED")
    with pytest.raises(DatabaseError, match="ck_production_activity_serial"), transaction.atomic():
        m.ProductionActivity.objects.create(
            batch_operation=ops[0], pass_kind="FIRST", started_at=db_now(), created_by_id=released.sup.user_id
        )
