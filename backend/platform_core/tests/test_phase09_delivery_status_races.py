"""PHASE_09 / 09.6 (work-ahead): the status of the serial and its order on two real connections. The second
command is proven to WAIT for the first and is then judged by the committed result; none of them deadlocks.
Every race runs with the audit chain lock (``chain``) and with the row locks alone (``rows``). SYNTHETIC
values only."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from platform_core.commercial import changes
from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase02_engine as e
from platform_core.dispatch.models import DispatchShipment
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import returns
from platform_core.engine import uow
from platform_core.engine.errors import AleekhanError
from platform_core.models import OutboxEvent
from platform_core.product_identity.models import Serial

from .phase09_delivery_world import Depot, depot, ordered, second_goods, with_package
from .phase09_world import codes
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase06_db_races import phase06_race as phase06_race  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase06_race")]


@pytest.fixture(params=["chain", "rows"])
def w(request: pytest.FixtureRequest, phase06_race: None, monkeypatch: pytest.MonkeyPatch) -> Depot:
    """The second line of the order is ``w.other``; its goods are made where a test needs them."""
    first, second = ordered(2)
    out = depot(ordered=with_package(first))
    out.other = second  # type: ignore[attr-defined]
    if request.param == "rows":  # the lock is still taken when an audit row is written, after the row locks
        monkeypatch.setattr(uow, "acquire_chain_lock", lambda _using: None)
    return out


def _both_ready(w: Depot) -> tuple[DispatchShipment, DispatchShipment]:
    """All goods of both lines are picked, each line in a shipment of its own."""
    other: CustomerOrderLine = w.other  # type: ignore[attr-defined]
    rec, loc = second_goods(w, other)
    one = w.pick(w.plan(10))
    two = w.pick(w.plan(10, None, other), (rec, loc, 10))
    return one, two


def _states(w: Depot) -> list[str]:
    lines = CustomerOrderLine.objects.filter(order=w.ln.order_id).order_by("line_no")
    serials = [Serial.objects.get(pk=ln.serial_id).status for ln in lines if ln.serial_id]
    return [*serials, CustomerOrder.objects.get(pk=w.ln.order_id).status]


def _order_steps() -> list[str]:
    found = OutboxEvent.objects.filter(event_type="commercial.order.delivery_status_changed").order_by("id")
    return [x.payload["status"] for x in found]


def _race(first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    return _second_session_waits_for_first(second, first)


def _ready(p: e.People, w: Depot, kind: str, items: list[dict[str, Any]] | None = None) -> Callable[[], Any]:
    """An approved change request; the call applies it."""
    o = CustomerOrder.objects.get(pk=w.ln.order_id)
    cr = changes.create_change_request(
        p.co.caller, o.pk, kind=kind, items=items or [], reason="synthetic change",
        expected_version=o.row_version, submit=True,
    )  # fmt: skip
    cr = changes.decide_change_request(p.cm.caller, cr.pk, approve=True, expected_version=cr.row_version)
    return lambda: changes.apply_change_request(p.po.caller, cr.pk, expected_version=cr.row_version)


# ======================================================================================== one order
def test_two_lines_of_one_order_leave_at_once(w: Depot) -> None:
    """The second departure sees the first serial closed, so the order is fulfilled and not left partial."""
    one, two = _both_ready(w)
    result = _race(lambda: w.depart(one), lambda: w.depart(two, w.wo2))
    assert isinstance(result, DispatchShipment), result
    assert _states(w) == ["CLOSED", "CLOSED", "FULFILLED"]
    assert _order_steps() == ["PARTIAL_FULFILLED", "FULFILLED"]


def test_one_line_comes_back_while_the_other_leaves(w: Depot) -> None:
    one, two = _both_ready(w)
    w.depart(one)
    w.deliver(one, 10)
    result = _race(lambda: w.depart(two), lambda: w.back(one, 1))
    assert not isinstance(result, BaseException), result
    assert _states(w) == ["PARTIALLY_DELIVERED", "CLOSED", "PARTIAL_FULFILLED"]
    w.call(returns.cancel_return, w.co, result, reason="synthetic")
    assert _states(w) == ["CLOSED", "CLOSED", "FULFILLED"]


# ======================================================================================== the quantity
def test_a_departure_against_a_lowered_quantity(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    ready = w.pick(w.plan(4, dl))
    lower = _ready(e.people(), w, "QTY_CHANGE", [{"line_id": str(w.ln.pk), "quantity": 5}])
    result = _race(lambda: w.depart(ready), lower)
    assert isinstance(result, AleekhanError) and codes(result) == ["QTY_BELOW_SHIPPED"], result
    w.ln.refresh_from_db()
    assert w.ln.quantity == 10 and w.quantities() == (7, 0, 3, 0)


def test_a_lowered_quantity_against_a_departure(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    ready = w.pick(w.plan(4, dl))
    lower = _ready(e.people(), w, "QTY_CHANGE", [{"line_id": str(w.ln.pk), "quantity": 5}])
    result = _race(lower, lambda: w.depart(ready))
    assert isinstance(result, AleekhanError) and codes(result) == [R9.SHIP_EXCEEDS_ORDER], result
    assert w.quantities() == (3, 0, 2, 0) and _states(w)[0] == "PARTIALLY_DELIVERED"


# ======================================================================================== hold
def test_a_hold_stops_the_departure_that_waits(w: Depot) -> None:
    ready = w.pick(w.plan(4))
    result = _race(_ready(e.people(), w, "HOLD"), lambda: w.depart(ready))
    assert isinstance(result, AleekhanError) and codes(result) == [R9.ORDER_ON_HOLD], result
    assert _states(w) == ["IN_PRODUCTION", "ALLOCATED", "ON_HOLD"]


def test_a_hold_that_waits_for_a_departure_remembers_the_new_state(w: Depot) -> None:
    ready = w.pick(w.plan(4))
    p = e.people()
    result = _race(lambda: w.depart(ready), _ready(p, w, "HOLD"))
    assert not isinstance(result, BaseException), result
    o = CustomerOrder.objects.get(pk=w.ln.order_id)
    assert (o.status, o.status_before_hold) == ("ON_HOLD", "PARTIAL_FULFILLED")
    _ready(p, w, "RESUME")()
    assert _states(w) == ["PARTIALLY_DELIVERED", "ALLOCATED", "PARTIAL_FULFILLED"]
