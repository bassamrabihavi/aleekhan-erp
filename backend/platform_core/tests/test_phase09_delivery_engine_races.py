"""PHASE_09 / 09.3 part B, second half (work-ahead): pick, departure, delivery and return on two real
connections. The second command is proven to WAIT for the first and is then judged by the committed result.
Every race runs with the audit chain lock (``chain``) and with the row locks alone (``rows``). SYNTHETIC
values only."""

from __future__ import annotations

import queue
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection, connections, transaction
from django.db.models import Sum

from platform_core.devtools import phase08_product_factories as p8
from platform_core.dispatch.commands import Outcome
from platform_core.dispatch.delivery_models import DispatchReturn, DispatchSerialCloseout
from platform_core.dispatch.models import DispatchShipment
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import deliveries, returns, shipments
from platform_core.dispatch.stock_models import FgReceipt, FgStockLedgerEntry
from platform_core.engine import uow
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.models import OutboxEvent
from platform_core.quality.product_models import QualityReleaseRecord, QualityReturnNotice

from .phase09_delivery_world import Depot, depot
from .phase09_world import NOTE, codes
from .test_phase05_db_races import WAIT_S, _second_session_waits_for_first
from .test_phase06_db_races import phase06_race as phase06_race  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase06_race")]


@pytest.fixture(params=["chain", "rows"])
def w(request: pytest.FixtureRequest, phase06_race: None, monkeypatch: pytest.MonkeyPatch) -> Depot:
    out = depot()
    if request.param == "rows":  # the lock is still taken when an audit row is written, after the row locks
        monkeypatch.setattr(uow, "acquire_chain_lock", lambda _using: None)
    return out


def _race(w: Depot, first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    result = _second_session_waits_for_first(second, first)
    w.balances_are_exact()
    return result


def _is(result: Any, *expected: R9 | str) -> None:
    assert isinstance(result, AleekhanError), result
    assert codes(result) == [str(r) for r in expected] or str(result.code) in expected, result


def _own[M: (DispatchShipment, DispatchReturn, FgReceipt)](obj: M) -> M:
    """The record as the second session knows it: the version before the first command."""
    return type(obj)._default_manager.get(pk=obj.pk)


def _left() -> int:
    return FgStockLedgerEntry.objects.filter(kind="DISPATCH").aggregate(s=Sum("qty"))["s"] or 0


# ======================================================================================== departure
def test_a_shipment_leaves_once(w: Depot) -> None:
    sh = w.pick(w.plan(4))
    late = _own(sh)
    _is(_race(w, lambda: w.depart(sh), lambda: w.depart(late, w.wo2)), "VERSION_CONFLICT")
    assert (_left(), w.on_hand(w.a)) == (4, 6)
    assert OutboxEvent.objects.filter(event_type="dispatch.shipment.dispatched").count() == 1


def test_one_departure_message_sent_twice_posts_once(w: Depot) -> None:
    sh = w.pick(w.plan(4))
    given = {"left_at": db_now().isoformat(), "idempotency_key": uuid.uuid4()}
    both = [lambda s=s: w.call(deliveries.dispatch_shipment, w.wo, s, **given) for s in (sh, _own(sh))]
    result = _race(w, *both)
    assert isinstance(result, Outcome) and result.replayed, result
    assert _left() == 4


def test_two_departures_of_one_serial_close_it_once(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    three, seven = w.pick(w.plan(3, dl)), w.pick(w.plan(7, dl))
    result = _race(w, lambda: w.depart(three), lambda: w.depart(seven, w.wo2))
    assert isinstance(result, DispatchShipment), result
    assert w.quantities() == (10, 0, 0, 0) and w.history() == [("CLOSE", "DISPATCHED")]


def test_the_same_pieces_are_picked_once(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    three, seven = w.plan(3, dl), w.plan(7, dl)
    w.move(5, w.a, w.b)
    _is(_race(w, lambda: w.pick(three), lambda: w.pick(seven, who=w.wo2)), R9.STOCK_NOT_AVAILABLE)


def test_a_hold_of_quality_stops_the_departure_that_waits(w: Depot) -> None:
    sh = w.pick(w.plan(4))
    _is(_race(w, lambda: p8.hold(w.rec), lambda: w.depart(sh)), R9.QC_HOLD_ACTIVE)
    assert _left() == 0


def test_a_hold_of_quality_stops_the_pick_that_waits(w: Depot) -> None:
    sh = w.plan(4)
    _is(_race(w, lambda: p8.hold(w.rec), lambda: w.pick(sh)), R9.QC_HOLD_ACTIVE)


def test_a_hold_that_comes_after_the_departure_keeps_the_rest(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    sh, rest = w.pick(w.plan(4, dl)), w.plan(6, dl)
    result = _race(w, lambda: w.depart(sh), lambda: p8.hold(w.rec))
    assert not isinstance(result, BaseException), result
    with pytest.raises(AleekhanError) as exc:
        w.pick(rest)
    assert codes(exc.value) == [R9.QC_HOLD_ACTIVE] and _left() == 4


def test_a_departure_against_the_way_back_to_draft(w: Depot) -> None:
    sh = w.pick(w.plan(4))
    late, reopen = _own(sh), shipments.reopen_shipment_draft
    _is(
        _race(w, lambda: w.call(reopen, w.wo, sh, reason=NOTE), lambda: w.depart(late, w.wo2)),
        "VERSION_CONFLICT",
    )
    assert (_left(), w.on_hand(w.a)) == (0, 10)


# ======================================================================================== delivery
def test_a_delivery_and_a_departure_of_one_serial(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    three = w.gone(3, dl)
    seven = w.pick(w.plan(7, dl))
    result = _race(w, lambda: w.deliver(three, 2, 1), lambda: w.depart(seven))
    assert isinstance(result, DispatchShipment), result
    # one piece is refused, so the serial is not closed by the departure of the rest
    assert w.quantities() == (7, 2, 1, 1) and w.history() == []


def test_a_departure_and_a_delivery_of_one_serial(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    three = w.gone(3, dl)
    seven = w.pick(w.plan(7, dl))
    result = _race(w, lambda: w.depart(seven), lambda: w.deliver(three, 2, 1))
    assert isinstance(result, Outcome), result
    assert w.quantities() == (7, 2, 1, 1)
    assert w.history() == [("CLOSE", "DISPATCHED"), ("REOPEN", "GOODS_REFUSED")]


def test_two_answers_of_one_customer(w: Depot) -> None:
    sh = w.gone(4)
    late = _own(sh)
    _is(_race(w, lambda: w.deliver(sh, 4), lambda: w.deliver(late, 3, 1, who=w.co2)), "VERSION_CONFLICT")
    assert not DispatchReturn.objects.exists() and w.quantities()[:2] == (0, 4)


# ======================================================================================== returns
def test_two_returns_never_exceed_what_was_accepted(w: Depot) -> None:
    sh = w.gone(6)
    w.deliver(sh, 6)
    asked = w.asked(sh, 4)

    def back(who: Any) -> Outcome:
        return w.call(returns.authorize_return, who, **asked)

    _is(_race(w, lambda: back(w.co), lambda: back(w.co2)), R9.RETURN_EXCEEDS_DELIVERED)
    assert DispatchReturn.objects.get().qty == 4


def test_a_return_and_the_departure_of_the_rest(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    six = w.gone(6, dl)
    w.deliver(six, 6)
    four = w.pick(w.plan(4, dl))
    result = _race(w, lambda: w.back(six, 2), lambda: w.depart(four))
    assert isinstance(result, DispatchShipment), result
    assert w.history() == [] and DispatchSerialCloseout.objects.count() == 0
    assert w.quantities()[3] == 1


def test_a_return_waits_for_the_end_of_its_shipment(w: Depot) -> None:
    """It reads the state after the lock: a reconciled shipment stays reconciled."""
    sh = w.gone(6)
    w.deliver(sh, 6)
    asked = w.asked(sh, 2)
    result = _race(w, lambda: w.reconcile(sh), lambda: w.call(returns.authorize_return, w.co, **asked))
    assert isinstance(result, Outcome), result
    assert _own(sh).state == "RECONCILED" and w.quantities()[3] == 1


def test_goods_of_a_return_are_counted_once(w: Depot) -> None:
    sh = w.gone(6)
    w.deliver(sh, 6)
    r = w.back(sh, 3)
    late = _own(r)
    _is(_race(w, lambda: w.count_in(r, 3), lambda: w.count_in(late, 2, w.wo)), "VERSION_CONFLICT")
    assert FgStockLedgerEntry.objects.filter(kind="RETURN_IN").get().qty == 3


def test_a_return_is_counted_or_cancelled(w: Depot) -> None:
    sh = w.gone(6)
    w.deliver(sh, 6)
    r = w.back(sh, 3)
    late = _own(r)
    cancel = lambda: w.call(returns.cancel_return, w.co, late, reason=NOTE)  # noqa: E731
    _is(_race(w, lambda: w.count_in(r, 3), cancel), "VERSION_CONFLICT")
    r.refresh_from_db()
    assert (r.state, r.counted_qty) == ("RECEIVED_IN_QUARANTINE", 3)


@pytest.mark.parametrize("store_first", [True, False])
def test_a_count_and_a_decision_on_two_returns_of_one_line(w: Depot, store_first: bool) -> None:
    """Quality locks the shipment line before the releases, our count holds the releases already. Both take
    the batches first, so they wait for each other in one order and never in a circle."""
    sh = w.gone(6)
    w.deliver(sh, 6)
    first, other = w.count_in(w.back(sh, 3), 3), w.back(sh, 3)
    late = _own(other)
    steps = [lambda: w.count_in(late, 3), lambda: w.judged(first, ("SCRAP", 3, w.rec))]
    result = _race(w, *(steps if store_first else reversed(steps)))
    assert not isinstance(result, BaseException), result
    w.close(_own(first))
    w.judged(_own(other), ("SCRAP", 3, w.rec))
    w.close(_own(other))
    assert w.quantities() == (0, 0, 10, 0)


def test_a_return_is_closed_once(w: Depot) -> None:
    sh = w.gone(6)
    w.deliver(sh, 6)
    r = w.count_in(w.back(sh, 3), 3)
    parts = w.judged(r, ("RELEASED", 3, w.rec))
    r.refresh_from_db()
    late = _own(r)
    twice = [lambda x=x, who=who: w.close(x, who, outcomes=parts) for x, who in ((r, w.wo), (late, w.wo2))]
    _is(_race(w, *twice), "VERSION_CONFLICT")
    assert w.on_hand(w.a, w.new_release(r)) == 3


def test_a_receipt_goes_back_once(w: Depot) -> None:
    receipt = FgReceipt.objects.get()
    late = _own(receipt)
    result = _race(w, lambda: w.send_back(receipt), lambda: w.send_back(late, w.wm2))
    _is(result, R9.RECEIPT_ALREADY_RETURNED)
    assert DispatchReturn.objects.count() == 1 and w.on_hand(w.a) == 0


def test_a_receipt_goes_back_or_its_goods_are_picked(w: Depot) -> None:
    receipt, sh = FgReceipt.objects.get(), w.plan(4)
    _is(_race(w, lambda: w.pick(sh), lambda: w.send_back(receipt)), R9.STOCK_NOT_AVAILABLE)
    other = _planned_again(w, sh)
    _is(_race(w, lambda: w.send_back(receipt), lambda: w.pick(other)), R9.STOCK_NOT_AVAILABLE)


def test_a_count_takes_the_locks_in_the_order_of_quality(w: Depot) -> None:
    """REV-1905: the notice before the release. Another session holds the notice and then asks for the
    release; with the release taken first by the count, the two would wait for each other."""
    r = w.send_back(FgReceipt.objects.get())
    notice = QualityReturnNotice.objects.get(return_id=r.pk)
    pids: queue.Queue[int] = queue.Queue()
    result: list[Any] = [None]

    def count() -> None:
        try:
            with connections["default"].cursor() as cur:
                cur.execute("SELECT pg_backend_pid()")
                pids.put(cur.fetchone()[0])
            result[0] = w.count_in(r, 9)
        except BaseException as exc:  # asserted below
            result[0] = exc
        finally:
            connections.close_all()

    store = threading.Thread(target=count)
    with transaction.atomic(), connection.cursor() as cur:
        QualityReturnNotice.objects.select_for_update(no_key=True).get(pk=notice.pk)
        cur.execute("SELECT pg_backend_pid()")
        me = cur.fetchone()[0]
        store.start()
        other, end = pids.get(timeout=WAIT_S), time.monotonic() + WAIT_S
        waits = False
        while not waits and store.is_alive() and time.monotonic() < end:
            cur.execute("SELECT %s = ANY(pg_blocking_pids(%s))", [me, other])
            waits = cur.fetchone()[0]
            time.sleep(0.05)
        assert waits, f"the count did not wait for the notice: {result[0]!r}"
        QualityReleaseRecord.objects.select_for_update(no_key=True).get(pk=w.rec.pk)
    store.join(timeout=WAIT_S)
    assert isinstance(result[0], DispatchReturn), result[0]
    assert result[0].counted_qty == 9


def _planned_again(w: Depot, sh: DispatchShipment) -> DispatchShipment:
    """The picked shipment is cancelled, and a new one planned."""
    w.call(shipments.cancel_shipment, w.wo, sh, reason=NOTE)
    return w.plan(4)
