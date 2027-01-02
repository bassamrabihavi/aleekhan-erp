"""PHASE_09 / 09.6 (work-ahead): the serial and its order show the true delivery (DEC-020, C9-6, C9-7, C9-14),
hold and quantity change of a partly delivered order (DEC-128 (a), C9-8), and the demand that is still owed.
Everything goes through the engine; the rules of the database (0909) are proved with plain statements.
SYNTHETIC values only."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from django.db.models.functions import Now

from platform_core.commercial import changes
from platform_core.commercial.fulfilment import set_delivery_status
from platform_core.commercial.models import CustomerOrder, CustomerOrderLine, OrderChangeRequest, OrderStatus
from platform_core.devtools import phase02_engine as e
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch import partners
from platform_core.dispatch.commands import Command
from platform_core.dispatch.delivery_models import DispatchSerialCloseout
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import deliveries, returns, shipments
from platform_core.engine.errors import AleekhanError, EngineContractError, NotFound
from platform_core.engine.uow import NothingToDo, unit_of_work, unit_of_work_or_nothing
from platform_core.engineering.bom_models import BomNode
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.planning import programs
from platform_core.planning.models import ProgramVersion
from platform_core.product_identity.models import Serial, SerialStatus
from platform_core.product_identity.serials import mark_in_production
from platform_core.production import models as m
from platform_core.warehouse import separations
from platform_core.warehouse.models import SeparationLine

from . import phase06_world
from .phase09_delivery_world import Depot, depot, ordered, second_goods, with_package
from .phase09_world import NOTE, pairs, refused, rows

pytestmark = pytest.mark.django_db
S, ORD = SerialStatus, OrderStatus


@pytest.fixture
def w() -> Depot:
    return depot(ordered=with_package(*ordered(1)))


@pytest.fixture
def p(w: Depot) -> e.People:
    return e.people()


def serial_of(ln: CustomerOrderLine) -> Serial:
    assert ln.serial_id is not None
    return Serial.objects.get(pk=ln.serial_id)


def order_of(w: Depot) -> CustomerOrder:
    return CustomerOrder.objects.get(pk=w.ln.order_id)


def states(w: Depot) -> tuple[str, str]:
    """(serial, order), and nothing waits for the commit that would refuse them."""
    p8.settle()
    return serial_of(w.ln).status, order_of(w).status


def demand(ln: CustomerOrderLine) -> int | None:
    with connection.cursor() as cur:
        cur.execute("SELECT quantity FROM public.planning_demand_v WHERE order_line_id = %s", [ln.pk])
        found = cur.fetchall()
    return found[0][0] if found else None


def steps(prefix: str = "") -> list[tuple[str, str]]:
    names = ("identity.serial.delivery_status_changed", "commercial.order.delivery_status_changed")
    found = OutboxEvent.objects.filter(event_type__in=names).order_by("id")
    return [(e.event_type.split(".")[1], e.payload["status"]) for e in found if prefix in e.event_type]


def reason_of(fn: Any) -> str:
    """The first reason of a refusal; nothing was written."""
    before = rows()
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert rows() == before
    return str(exc.value.errors[0].code) if exc.value.errors else str(exc.value.code)


def qty(p: e.People, ln: CustomerOrderLine, to: int) -> Any:
    items = [{"line_id": str(ln.pk), "quantity": to}]
    return e.applied(p, CustomerOrder.objects.get(pk=ln.order_id), "QTY_CHANGE", items)


# ====================================================================== the steps
def test_three_of_ten_then_seven_of_ten(w: Depot) -> None:
    """FG-01."""
    dl, before = w.document(w.ln, 10), order_of(w)
    assert states(w) == (S.IN_PRODUCTION, ORD.RELEASED_TO_PLAN) and demand(w.ln) == 10
    w.gone(3, dl)
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED) and demand(w.ln) == 7
    w.gone(7, dl)
    assert states(w) == (S.CLOSED, ORD.FULFILLED) and demand(w.ln) is None
    assert steps() == [
        ("serial", "PARTIALLY_DELIVERED"),
        ("order", "PARTIAL_FULFILLED"),
        ("serial", "DELIVERED"),
        ("serial", "CLOSED"),
        ("order", "FULFILLED"),
    ]
    after = order_of(w)
    assert after.current_version == before.current_version and after.updated_by_id == w.wo.pk
    audited = AuditEvent.objects.filter(action__endswith=".delivery_status").order_by("chain_seq")
    assert [((a.before or {})["status"], (a.after or {})["status"]) for a in audited] == [
        ("IN_PRODUCTION", "PARTIALLY_DELIVERED"),
        ("RELEASED_TO_PLAN", "PARTIAL_FULFILLED"),
        ("PARTIALLY_DELIVERED", "DELIVERED"),
        ("DELIVERED", "CLOSED"),
        ("PARTIAL_FULFILLED", "FULFILLED"),
    ]


def test_everything_at_once_passes_delivered(w: Depot) -> None:
    w.gone(10)
    assert states(w) == (S.CLOSED, ORD.FULFILLED)
    assert steps() == [("serial", "DELIVERED"), ("serial", "CLOSED"), ("order", "FULFILLED")]


def test_a_repeated_call_writes_nothing(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    for part, status in ((3, S.PARTIALLY_DELIVERED), (7, S.CLOSED)):
        w.gone(part, dl)
        before = rows()
        for _ in range(2):
            with unit_of_work_or_nothing(w.wo.caller.context(None)) as uow:
                set_delivery_status(uow, w.ln.serial_id, status)  # type: ignore[arg-type]
                assert rows() == before  # no row, no audit, no event
                raise NothingToDo


def _refused(w: Depot, seven: Any) -> Any:
    w.deliver(seven, 5, 2)
    return w.refusal()


def _returned(w: Depot, seven: Any) -> Any:
    w.deliver(seven, 7)
    return w.back(seven, 2)


@pytest.mark.parametrize("back", [_refused, _returned])
def test_goods_that_come_back_open_the_serial_and_their_replacement_leaves(w: Depot, back: Any) -> None:
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    seven = w.gone(7, dl)
    r = back(w, seven)
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED)
    w.count_in(r, 2)
    assert demand(w.ln) == 2
    w.judged(r, ("RELEASED", 1, w.rec), ("SCRAP", 1, w.rec))
    w.close(r)
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED) and demand(w.ln) == 2
    more = w.document(w.ln, 2)
    w.gone(1, more, (w.new_release(r), w.a, 1))
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED) and demand(w.ln) == 1
    new = w.release(1)  # the scrapped piece is made again
    w.receive(1, rec=new, loc=w.b)
    w.gone(1, more, (new, w.b, 1))
    assert states(w) == (S.CLOSED, ORD.FULFILLED) and demand(w.ln) is None


def test_lost_goods_are_made_again_and_leave(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 8, 0, 2)
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED) and demand(w.ln) == 2
    new = w.release(2)
    w.receive(2, rec=new, loc=w.b)
    w.gone(2, w.document(w.ln, 2), (new, w.b, 2))
    assert states(w) == (S.CLOSED, ORD.FULFILLED)


def test_a_cancelled_return_closes_the_serial_again(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    r = w.back(sh, 2)
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED)
    assert demand(w.ln) is None  # nothing is owed until the pieces are here
    w.call(returns.cancel_return, w.co, r, reason=NOTE)
    assert states(w) == (S.CLOSED, ORD.FULFILLED)


def test_a_serial_that_is_not_in_production_is_not_delivered(w: Depot) -> None:
    (other,) = ordered(1)

    def tell(status: str) -> Any:
        with unit_of_work(w.wo.caller.context(None)) as uow:
            set_delivery_status(uow, other.serial_id, status)  # type: ignore[arg-type]

    for status in (S.PARTIALLY_DELIVERED, S.CLOSED):
        assert reason_of(lambda s=status: tell(s)) == "STATE_NOT_ALLOWED"
    for wrong in (S.DELIVERED, S.IN_PRODUCTION, S.CANCELLED, "SYN"):
        with pytest.raises(EngineContractError):
            tell(wrong)
    assert serial_of(other).status == S.ALLOCATED


# ====================================================================== the database says so too
def _write(table: str, pk: Any, **cols: Any) -> None:
    sets = ", ".join(f"{c} = %s" for c in cols)
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute(f"UPDATE {table} SET {sets} WHERE id = %s", [*cols.values(), pk])  # noqa: S608 - fixed names


def _changed(ln: CustomerOrderLine, to: int) -> None:
    """A new version of the order with another quantity, as an applied change request writes it."""
    with transaction.atomic():
        o = CustomerOrder.objects.get(pk=ln.order_id)
        version = o.current_version + 1
        CustomerOrder.objects.filter(pk=o.pk).update(current_version=version, updated_by=o.created_by)
        CustomerOrderLine.objects.filter(pk=ln.pk).update(quantity=to, order_version=version)


@pytest.mark.parametrize("gone", [0, 3, 10])
def test_no_statement_writes_another_state(w: Depot, gone: int) -> None:
    if gone:
        w.gone(gone)
    serial, order = states(w)
    for status in set(SerialStatus.values) - {serial}:
        with pytest.raises(DatabaseError, match="ck_identity_serial_"):
            _write("identity_serial", w.ln.serial_id, status=status)
    for status in set(OrderStatus.values) - {order, "ON_HOLD"}:
        with pytest.raises(DatabaseError, match="ck_commercial_order_"):
            _write("commercial_customer_order", w.ln.order_id, status=status)
    assert states(w) == (serial, order)


def test_a_step_that_is_forgotten_is_refused_at_the_commit(w: Depot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The quantities say CLOSED: each half of the way there is refused, the whole way is accepted."""
    monkeypatch.setattr(partners, "serial_delivery", lambda *_a: None)
    monkeypatch.setattr(Command, "settle", lambda _self: None)  # else the command itself is refused
    sh = w.pick(w.plan(10))
    serial, order = ("identity_serial", w.ln.serial_id), ("commercial_customer_order", w.ln.order_id)
    way = [(*serial, "DELIVERED"), (*serial, "CLOSED"), (*order, "FULFILLED")]
    for done, rule in enumerate(("serial", "serial", "order", None)):
        point = transaction.savepoint()
        w.depart(sh)
        with pytest.raises(DatabaseError, match="ck_identity_serial_lifecycle"):
            _write(*serial, status="CLOSED")  # DELIVERED comes first
        with pytest.raises(DatabaseError, match="ck_identity_serial_lifecycle"):
            _write(*serial, status="PARTIALLY_DELIVERED")  # not true
        with pytest.raises(DatabaseError, match="ck_commercial_order_"):
            _write(*order, status="FULFILLED")  # its serial is not closed yet
        for table, pk, status in way[:done]:
            _write(table, pk, status=status)
        if rule:
            with (
                pytest.raises(DatabaseError, match=f"ck_dispatch_{rule}_status_follows"),
                transaction.atomic(),
            ):
                p8.settle()
        else:
            p8.settle()
        transaction.savepoint_rollback(point)
        sh.refresh_from_db()


def test_what_a_held_order_returns_to_cannot_be_rewritten(w: Depot, p: e.People) -> None:
    w.gone(3)
    e.applied(p, order_of(w), "HOLD")
    for before in ("CONFIRMED", "RELEASED_TO_PLAN"):
        with pytest.raises(DatabaseError, match="ck_commercial_order_held_state_kept"):
            _write("commercial_customer_order", w.ln.order_id, status_before_hold=before)


# ====================================================================== several lines
def test_an_order_is_fulfilled_when_every_living_line_is_closed() -> None:
    first, second, third = ordered(3)
    e.applied(e.people(), first.order, "CANCEL_LINE", [{"line_id": str(third.pk)}])
    first, second, third = (CustomerOrderLine.objects.get(pk=ln.pk) for ln in (first, second, third))
    w = depot(ordered=with_package(first))
    p8.settle()
    rec, loc = second_goods(w, second)

    def all_states() -> list[str]:
        p8.settle()
        found = [serial_of(ln).status for ln in (first, second, third)]
        return [*found, order_of(w).status]

    # one shipment with both serials: a part of each
    sh = w.shipment((first, 4), (second, 3))
    docs = [w.document(first, 10), w.document(second, 10)]
    w.call(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, *docs))
    one, two = f9.sh_lines(sh)
    chosen = [
        {"shipment_line_id": sl.pk, "picks": [{"qc_release_id": r.pk, "location_id": at.pk, "qty": sl.qty}]}
        for sl, r, at in ((one, w.rec, w.a), (two, rec, loc))
    ]
    w.call(deliveries.pick_shipment, w.wo, sh, lines=chosen)
    w.depart(sh)
    assert all_states() == ["PARTIALLY_DELIVERED", "PARTIALLY_DELIVERED", "CANCELLED", "PARTIAL_FULFILLED"]
    assert steps("order") == [("order", "PARTIAL_FULFILLED")]
    assert (demand(first), demand(second), demand(third)) == (6, 7, None)
    # the first serial is complete, the order is not
    w.gone(6, docs[0])
    assert all_states() == ["CLOSED", "PARTIALLY_DELIVERED", "CANCELLED", "PARTIAL_FULFILLED"]
    assert (demand(first), demand(second)) == (None, 7)
    rest = w.plan(7, docs[1], second)
    w.depart(w.pick(rest, (rec, loc, 7)))
    assert all_states() == ["CLOSED", "CLOSED", "CANCELLED", "FULFILLED"]
    # goods of one line come back: only its serial opens, and with it the order
    w.deliver(rest, 7)
    w.back(rest, 1)
    assert all_states() == ["CLOSED", "PARTIALLY_DELIVERED", "CANCELLED", "PARTIAL_FULFILLED"]
    assert [s for _kind, s in steps("order")] == ["PARTIAL_FULFILLED", "FULFILLED", "PARTIAL_FULFILLED"]


def test_a_line_that_has_not_left_keeps_the_order_partial_and_its_own_quantity() -> None:
    first, second = ordered(2)
    w = depot(ordered=with_package(first))
    p = e.people()
    w.gone(10)
    assert states(w) == (S.CLOSED, ORD.PARTIAL_FULFILLED)
    assert serial_of(second).status == S.ALLOCATED and demand(second) == 10
    # what happens to a serial that has not left, or has left altogether, is not decided: refused
    assert reason_of(lambda: qty(p, second, 5)) == "RELEASED_KIND_NOT_ALLOWED"
    assert reason_of(lambda: qty(p, first, 5)) == "RELEASED_KIND_NOT_ALLOWED"
    for ln in (first, second):
        with pytest.raises(DatabaseError, match="ck_commercial_line_frozen_after_release"):
            _changed(ln, 5)


# ====================================================================== hold
def test_a_partly_delivered_order_is_held_and_resumed(w: Depot, p: e.People) -> None:
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    ready = w.pick(w.plan(4, dl))
    e.applied(p, order_of(w), "HOLD")
    held = order_of(w)
    assert (held.status, held.status_before_hold) == ("ON_HOLD", "PARTIAL_FULFILLED")
    assert demand(w.ln) is None  # as for every held order
    refused(lambda: w.depart(ready), R9.ORDER_ON_HOLD)
    assert reason_of(lambda: qty(p, w.ln, 5)) == "ORDER_ON_HOLD"
    e.applied(p, held, "RESUME")
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED) and demand(w.ln) == 7
    w.depart(ready)
    assert demand(w.ln) == 3


def test_an_order_that_was_completed_while_it_was_held_is_fulfilled_when_it_is_resumed(
    w: Depot, p: e.People
) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    r = w.back(sh, 2)
    e.applied(p, order_of(w), "HOLD")
    w.call(returns.cancel_return, w.co, r, reason=NOTE)
    assert states(w) == (S.CLOSED, ORD.ON_HOLD)  # a hold is not lifted by the delivery
    e.applied(p, order_of(w), "RESUME")
    assert states(w) == (S.CLOSED, ORD.FULFILLED)
    assert [s for _kind, s in steps("order")] == ["FULFILLED", "PARTIAL_FULFILLED", "FULFILLED"]


def test_an_order_held_before_the_first_goods_leave_stays_as_it_was(w: Depot, p: e.People) -> None:
    e.applied(p, order_of(w), "HOLD")
    e.applied(p, order_of(w), "RESUME")
    assert states(w) == (S.IN_PRODUCTION, ORD.RELEASED_TO_PLAN) and steps() == []


def test_a_fulfilled_order_is_neither_held_nor_changed(w: Depot, p: e.People) -> None:
    w.gone(10)
    for kind, items in (
        ("HOLD", []),
        ("QTY_CHANGE", [{"line_id": str(w.ln.pk), "quantity": 5}]),
        ("DUE_DATE_CHANGE", [{"line_id": str(w.ln.pk), "requested_due_date": "2030-04-01"}]),
    ):
        assert reason_of(lambda k=kind, i=items: e.applied(p, order_of(w), k, i)) == "STATE_NOT_ALLOWED"


# ====================================================================== the quantity
def test_the_quantity_is_lowered_to_what_has_left_and_no_further(w: Depot, p: e.People) -> None:
    w.gone(3)
    serial = w.ln.serial_id
    assert reason_of(lambda: qty(p, w.ln, 2)) == "QTY_BELOW_SHIPPED"
    assert reason_of(lambda: qty(p, w.ln, 11)) == "RELEASED_KIND_NOT_ALLOWED"  # more: not decided
    qty(p, w.ln, 5)
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED) and demand(w.ln) == 2
    assert w.history() == []
    qty(p, w.ln, 3)
    assert states(w) == (S.CLOSED, ORD.FULFILLED) and demand(w.ln) is None
    assert w.history() == [("CLOSE", "ORDER_QTY_CHANGED")]
    row = DispatchSerialCloseout.objects.get(serial=serial)
    assert (row.ordered_qty, row.triggered_by_id) == (3, p.po.pk)
    w.ln.refresh_from_db()
    assert w.ln.serial_id == serial and w.ln.quantity == 3 and order_of(w).current_version == 3


def test_what_is_on_its_way_back_counts_as_left_until_it_is_counted(w: Depot, p: e.People) -> None:
    sh = w.gone(6)
    w.deliver(sh, 6)
    r = w.back(sh, 2)
    assert reason_of(lambda: qty(p, w.ln, 5)) == "QTY_BELOW_SHIPPED"
    w.count_in(r, 2)
    w.judged(r, ("RELEASED", 2, w.rec))
    w.close(r)
    qty(p, w.ln, 4)
    assert states(w) == (S.CLOSED, ORD.FULFILLED)


def test_the_quantity_is_asked_again_when_it_is_applied(w: Depot, p: e.People) -> None:
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    o = order_of(w)
    cr = changes.create_change_request(
        p.co.caller, o.pk, kind="QTY_CHANGE", items=[{"line_id": str(w.ln.pk), "quantity": 4}],
        reason="synthetic change", expected_version=o.row_version, submit=True,
    )  # fmt: skip
    cr = changes.decide_change_request(p.cm.caller, cr.pk, approve=True, expected_version=cr.row_version)
    w.gone(2, dl)
    cr.refresh_from_db()
    apply = lambda: changes.apply_change_request(p.po.caller, cr.pk, expected_version=cr.row_version)  # noqa: E731
    assert reason_of(apply) == "QTY_BELOW_SHIPPED"


def test_the_database_keeps_what_has_left(w: Depot) -> None:
    w.gone(3)
    with pytest.raises(DatabaseError, match="ck_commercial_line_quantity_left"):
        _changed(w.ln, 2)
    with pytest.raises(DatabaseError, match="ck_commercial_line_frozen_after_release"):
        _changed(w.ln, 11)
    with (
        pytest.raises(DatabaseError, match="ck_dispatch_"),
        transaction.atomic(),
    ):  # closed, and nobody says so
        _changed(w.ln, 3)
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS trg_dispatch_line_quantity_follows IMMEDIATE")


def test_after_the_release_the_quantity_still_waits_for_the_first_departure(w: Depot, p: e.People) -> None:
    assert reason_of(lambda: qty(p, w.ln, 5)) == "RELEASED_KIND_NOT_ALLOWED"
    with pytest.raises(DatabaseError, match="ck_commercial_line_frozen_after_release"):
        _changed(w.ln, 5)


def test_goods_that_were_picked_do_not_leave_beyond_a_lowered_quantity(w: Depot, p: e.People) -> None:
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    ready = w.pick(w.plan(7, dl))
    qty(p, w.ln, 5)
    refused(lambda: w.depart(ready), R9.SHIP_EXCEEDS_ORDER)
    w.call(shipments.cancel_shipment, w.wo, ready, reason=NOTE)
    w.gone(2, dl)
    assert states(w) == (S.CLOSED, ORD.FULFILLED)


def test_other_changes_of_a_partly_delivered_order(w: Depot, p: e.People) -> None:
    w.gone(3)
    due = [{"line_id": str(w.ln.pk), "requested_due_date": "2030-04-01"}]
    e.applied(p, order_of(w), "DUE_DATE_CHANGE", due)
    w.ln.refresh_from_db()
    assert w.ln.requested_due_date == dt.date(2030, 4, 1)
    cancel = [{"line_id": str(w.ln.pk)}]
    assert reason_of(lambda: e.applied(p, order_of(w), "CANCEL_LINE", cancel)) == "CANCEL_AFTER_RELEASE"
    assert reason_of(lambda: e.applied(p, order_of(w), "CANCEL_ORDER")) == "CANCEL_AFTER_RELEASE"
    assert states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED)


# ====================================================================== who reads these states
def test_production_goes_on_for_a_partly_delivered_serial(w: Depot) -> None:
    """C9-7: work on the rest is started, posted and received."""
    w.gone(3)
    op = m.BatchOperation.objects.filter(work_batch=w.goods.batch).order_by("pk")[1]
    m.ProductionActivity.objects.create(
        batch_operation=op, pass_kind="FIRST", started_at=Now(), created_by=user()
    )
    with unit_of_work_or_nothing(w.wo.caller.context(None)) as uow:
        assert mark_in_production(uow, w.rec.serial_id) is False  # the status is not set back
        raise NothingToDo
    more = w.release(4)  # submitted, inspected, booked and packed by Production
    w.receive(4, rec=more, loc=w.b)
    assert w.on_hand(w.b, more) == 4 and states(w) == (S.PARTIALLY_DELIVERED, ORD.PARTIAL_FULFILLED)


def test_material_is_separated_for_what_is_still_owed(w: Depot) -> None:
    po = phase06_world.people().po
    mat, _unit = phase06_world.stock_material()
    rev = w.goods.package.released_bom_revision
    assert rev is not None
    part = f4.node(BomNode.objects.get(bom_revision=rev, parent_node=None), f4.uom("COUNT"), qty="1")
    f4.line(
        part, "EXTRA_LEATHER", 1, material=mat, material_code_snapshot=mat.code, resolution="RESOLVED",
        net_qty=Decimal("1.5"), qty_uom_id=mat.base_uom_id, waste_source="LINE", waste_rate=Decimal(0),
        waste_reason=NOTE,
    )  # fmt: skip
    w.gone(4)
    sep = separations.create_separation(po.caller, serial_id=w.rec.serial_id)
    p8.settle()
    assert SeparationLine.objects.get(separation=sep).required_qty == Decimal(9)  # 6 owed, 1.5 each


def forecast_of(w: Depot, pieces: int = 25) -> tuple[Any, ProgramVersion]:
    """An approved program that expects so many pieces of the product in the month of the order."""
    po, head = e.holder("planning_officer"), e.holder("planning_manager")
    prog = programs.create_program(
        po.caller, kind="SEASON", code="PG-1409-1", title_fa="برنامه ساختگی",
        period_start=dt.date(2030, 3, 1), period_end=dt.date(2030, 5, 31),
    )  # fmt: skip
    v = programs.create_program_version(po.caller, prog.pk)
    programs.add_forecast_line(
        po.caller, v.pk, expected_version=v.row_version,
        product_id=w.ln.style.product_id, quantity=str(pieces),
        period_start=dt.date(2030, 3, 1), period_end=dt.date(2030, 3, 31),
    )  # fmt: skip
    v.refresh_from_db()
    v = programs.submit_program_version(po.caller, v.pk, expected_version=v.row_version)
    v = programs.decide_program_version(head.caller, v.pk, approve=True, expected_version=v.row_version)
    return po, v


def test_delivered_pieces_do_not_give_their_forecast_back(w: Depot) -> None:
    """DEC-089 (a): firm = what is owed; the forecast stays consumed by the whole order line."""
    po, v = forecast_of(w)

    def bucket() -> tuple[Any, ...]:
        (b,) = programs.demand_buckets(po.caller, v.pk)
        assert (b["consumed_stale"], b["consumption_stale"]) == ("0", False)
        return b["consumed"], b["firm"], b["firm_orders"], b["remaining_forecast"], b["total_demand"]

    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    preview = programs.preview_consumption(po.caller, v.pk)
    assert [r["consumed_qty"] for r in preview["rows"]] == ["10"]  # the order line, not only its rest
    programs.apply_consumption(po.caller, v.pk, preview_hash=preview["preview_hash"])
    assert bucket() == ("10", "7", 1, "15", "22")
    w.gone(7, dl)
    assert bucket() == ("10", "0", 0, "15", "15") and programs.firm_demand() == []


def test_a_lowered_quantity_gives_its_forecast_back(w: Depot, p: e.People) -> None:
    """REV-1941: the customer no longer wants these pieces, so the forecast expects them again. The ledger row
    stays as it was; what it holds too much is stale and said."""
    po, v = forecast_of(w)
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    preview = programs.preview_consumption(po.caller, v.pk)
    programs.apply_consumption(po.caller, v.pk, preview_hash=preview["preview_hash"])

    def bucket() -> tuple[Any, ...]:
        (b,) = programs.demand_buckets(po.caller, v.pk)
        assert b["consumed"] == "10" and b["consumption_stale"] is (b["consumed_stale"] != "0")
        assert b["consumption_pending"] is False
        return b["consumed_stale"], b["firm"], b["remaining_forecast"], b["total_demand"]

    assert bucket() == ("0", "7", "15", "22")
    qty(p, w.ln, 5)
    assert bucket() == ("5", "2", "20", "22")  # not 15 and 17
    assert programs.preview_consumption(po.caller, v.pk)["rows"] == []  # an order consumes once
    w.gone(1, dl)
    assert bucket() == ("5", "1", "20", "21")  # a delivery alone gives nothing back
    qty(p, w.ln, 4)
    assert bucket() == ("6", "0", "21", "21") and states(w) == (S.CLOSED, ORD.FULFILLED)


def test_two_orders_of_one_forecast_line_cover_it_together() -> None:
    """REV-1947: 15 expected, two orders of 10; the first one took 10 of it, the second one the 5 that were
    left. When the first one is lowered, the second one covers what it gives back. Before: 17."""
    first, _ = ordered(2, one_product=True)
    w, p = depot(ordered=with_package(first)), e.people()
    po, v = forecast_of(w, 15)
    preview = programs.preview_consumption(po.caller, v.pk)
    assert [r["consumed_qty"] for r in preview["rows"]] == ["10", "5"]
    programs.apply_consumption(po.caller, v.pk, preview_hash=preview["preview_hash"])

    def bucket() -> tuple[Any, ...]:
        (b,) = programs.demand_buckets(po.caller, v.pk)
        assert b["consumed"] == "15" and b["consumption_stale"] is (b["consumed_stale"] != "0")
        assert b["consumption_pending"] is False
        return b["consumed_stale"], b["firm"], b["remaining_forecast"], b["total_demand"]

    assert bucket() == ("0", "20", "0", "20")
    w.gone(3, w.document(first, 10))
    assert bucket() == ("0", "17", "0", "17")
    qty(p, first, 5)
    assert bucket() == ("0", "12", "0", "12")  # 5 + 10 ordered of 15 expected, 3 have left
    qty(p, first, 3)
    assert bucket() == ("2", "10", "2", "12")  # 13 ordered: the forecast expects 2 more


# ====================================================================== a request open at the last departure
def _open(w: Depot, p: e.People, kind: str, items: list[dict[str, Any]] | None = None) -> OrderChangeRequest:
    o = order_of(w)
    return changes.create_change_request(
        p.co.caller, o.pk, kind=kind, items=items or [], reason="synthetic change",
        expected_version=o.row_version, submit=True,
    )  # fmt: skip


def _decide(who: Any, cr: OrderChangeRequest, *, approve: bool = True) -> OrderChangeRequest:
    return changes.decide_change_request(
        who.caller, cr.pk, approve=approve, expected_version=cr.row_version, note="synthetic note"
    )


def _withdraw(who: Any, cr: OrderChangeRequest) -> OrderChangeRequest:
    return changes.withdraw_change_request(
        who.caller, cr.pk, expected_version=cr.row_version, reason="synthetic reason"
    )


@pytest.mark.parametrize("way", ["withdraw", "reject"])
def test_a_request_of_a_fulfilled_order_is_not_approved_and_has_a_way_out(
    w: Depot, p: e.People, way: str
) -> None:
    """REV-1943."""
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    cr = _open(w, p, "HOLD")
    w.gone(7, dl)
    assert reason_of(lambda: _decide(p.cm, cr)) == "STATE_NOT_ALLOWED"
    with pytest.raises(DatabaseError, match="ck_commercial_cr_order_fulfilled"):
        _write("commercial_order_change_request", cr.pk, status="APPROVED")
    done = _withdraw(p.co, cr) if way == "withdraw" else _decide(p.cm, cr, approve=False)
    assert done.status == ("WITHDRAWN" if way == "withdraw" else "REJECTED")
    assert states(w) == (S.CLOSED, ORD.FULFILLED)


def test_an_approved_request_of_a_fulfilled_order_is_withdrawn_by_its_requester(
    w: Depot, p: e.People
) -> None:
    """REV-1943: nobody can apply it. While it is applicable it cannot be withdrawn, as before."""
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    cr = _decide(p.cm, _open(w, p, "HOLD"))
    assert reason_of(lambda: _withdraw(p.co, cr)) == "STATE_NOT_ALLOWED"
    with pytest.raises(DatabaseError, match="ck_commercial_cr_lifecycle"):
        _write("commercial_order_change_request", cr.pk, status="WITHDRAWN")
    last = w.gone(7, dl)
    apply = lambda: changes.apply_change_request(p.po.caller, cr.pk, expected_version=cr.row_version)  # noqa: E731
    assert reason_of(apply) == "STATE_NOT_ALLOWED"
    with pytest.raises(NotFound):
        _withdraw(p.co2, cr)  # only the requester
    assert _withdraw(p.co, cr).status == "WITHDRAWN"
    w.deliver(last, 7)
    w.back(last, 1)  # the order is open again and takes a new request
    assert _open(w, p, "HOLD").status == "SUBMITTED"


def test_planning_rejects_but_does_not_approve_for_a_fulfilled_order(w: Depot, p: e.People) -> None:
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    due = [{"line_id": str(w.ln.pk), "requested_due_date": "2030-04-01"}]
    cr = _decide(p.cm, _open(w, p, "DUE_DATE_CHANGE", due))
    w.gone(7, dl)

    def planning(*, approve: bool) -> OrderChangeRequest:
        return changes.planning_decide_change_request(
            p.po.caller, cr.pk, approve=approve, expected_version=cr.row_version, note="synthetic note"
        )

    assert reason_of(lambda: planning(approve=True)) == "STATE_NOT_ALLOWED"
    assert planning(approve=False).status == "REJECTED"
