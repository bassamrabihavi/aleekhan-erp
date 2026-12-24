"""PHASE_09 / 09.2 part B2 (WORK-AHEAD) on real transactions: what only a COMMIT, an earlier transaction or
a second connection can show. The second session waits and is judged against the committed result. Synthetic
data only; raw rows, no engine."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.delivery_models import (
    DispatchDeliveryProof,
    DispatchPick,
    DispatchReturn,
    DispatchSerialCloseout,
)
from platform_core.dispatch.models import DispatchShipment, DispatchShipmentLine
from platform_core.dispatch.stock_models import FgReceipt, FgStockBalance, FgStockLedgerEntry
from platform_core.quality.product_models import QualityReleaseRecord
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase06_db_races import phase06_race as phase06_race  # pytest fixture
from platform_core.tests.test_phase08_db_races import _refused
from platform_core.tests.test_phase08_db_races import phase08_race as phase08_race  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase08_race")]


class World:
    """10 ordered, 10 released and received into one place, one document of 10."""

    def __init__(self) -> None:
        self.g = p.Goods()
        self.rec, self.loc = f.in_store(self.g, self.g.released(10))
        self.line, self.serial = self.g.line, self.g.serial
        self.dl = f.document_for(self.line, 10)

    def matched(self, qty: int) -> DispatchShipment:
        return f.matched_shipment(self.line, qty, self.dl)

    def picked(self, qty: int) -> DispatchShipment:
        return f.pick_all(self.matched(qty), self.rec, self.loc)

    def balance(self) -> tuple[int, int]:
        b = FgStockBalance.objects.get(qc_release=self.rec, location=self.loc)
        return b.on_hand_qty, b.picked_qty

    def history(self) -> list[str]:
        rows = DispatchSerialCloseout.objects.filter(serial=self.serial).order_by("seq")
        return [x.action for x in rows]


@pytest.fixture
def w() -> World:
    return World()


def _state(sh: DispatchShipment) -> str:
    return DispatchShipment.objects.get(pk=sh.pk).state


def _line(sh: DispatchShipment) -> DispatchShipmentLine:
    return f.sh_lines(sh)[0]


# ======================================================================================== at commit
def test_half_a_departure_does_not_survive_the_commit(w: World) -> None:
    sh, by = w.picked(4), user()
    with pytest.raises(IntegrityError, match="ck_dispatch_shipment_posted"):
        f.step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=Now())
    assert (_state(sh), w.balance()) == ("PICKED", (10, 4))
    with pytest.raises(IntegrityError, match="ck_dispatch_pick_with_picked"):
        f.pick_row(_line(w.matched(1)), w.rec, w.loc, 1)
    assert DispatchPick.objects.count() == 1


def test_production_takes_a_receipt_back_in_the_same_transaction(w: World) -> None:
    """INV-09-13: neither the reversal nor the new booking of the good part may be an older one."""
    receipt = FgReceipt.objects.get()
    w.g.unreceive(receipt.pk)  # committed alone
    by = user()
    with (
        pytest.raises(IntegrityError, match="ck_dispatch_return_reversed_in_production"),
        transaction.atomic(),
    ):
        r = f.goods_return("RECEIPT_ENTRY_ERROR", 10, by, receipt=receipt)
        f.out_of_store(r, w.rec, by)
        f.noticed(r, [w.rec], by)
    assert not DispatchReturn.objects.exists()


def test_the_good_part_is_booked_again_in_the_same_transaction(w: World) -> None:
    r = f.count_back(f.send_receipt_back(w.g, FgReceipt.objects.get()), 10)
    f.reinspect(w.g, r, [("RELEASED", 10, w.rec, "A+")])
    new, by = QualityReleaseRecord.objects.get(customer_return_id=r.pk), user()
    given: dict[str, Any] = {"new_qc_release": new, "to_location": w.loc}
    with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_booked_again"), transaction.atomic():
        o = f.outcome(r, "RELEASED", 10, by, **given)
        f.step(r, by, "CLOSED")
        f.outcome_entry(o)
    oid = uuid.uuid4()

    def close(*first: Callable[[], Any]) -> None:
        with transaction.atomic():
            for act in first:
                act()
            o = f.outcome(r, "RELEASED", 10, by, id=oid, **given)
            f.step(r, by, "CLOSED")
            f.outcome_entry(o)

    def book() -> None:
        f.receive_again(w.g, new, oid, 10)

    with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_booked_again"):  # and taken back again
        close(book, lambda: w.g.unreceive(oid))
    book()  # committed alone
    with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_booked_again"):
        close()
    w.g.unreceive(oid)
    f.close_return(w.g, r, w.loc)
    assert f.on_hand(new, w.loc) == 10


@pytest.mark.parametrize("level", ["REPEATABLE READ", "SERIALIZABLE"])
def test_sums_are_refused_outside_read_committed(w: World, level: str) -> None:
    by = user()
    one, two = w.picked(4), w.matched(4)
    left = f.depart(w.picked(2))
    sl = _line(left)
    acts: tuple[Callable[[], Any], ...] = (
        lambda: f.pick_row(_line(two), w.rec, w.loc, 4),
        lambda: f.step(one, by, "DISPATCHED", dispatched_by=by, dispatched_at=Now()),
        lambda: f.goods_return("DISPATCH_ENTRY_ERROR", 1, by, shipment_line=sl),
        lambda: DispatchShipmentLine.objects.filter(pk=sl.pk).update(lost_qty=1, updated_by=by),
        lambda: f.closeout(w.serial, "CLOSE", "DISPATCHED", by),
    )
    for act in acts:
        with pytest.raises(IntegrityError, match="ck_phase09_read_committed"), transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(f"SET TRANSACTION ISOLATION LEVEL {level}")
            act()


# ======================================================================================== departures
def test_two_departures_of_one_serial_wait_for_each_other(w: World) -> None:
    """FG-01: the second one sees the first, so it is the one that closes the serial."""
    three, seven, by = w.picked(3), w.picked(7), user()
    result = _second_session_waits_for_first(lambda: f.depart(seven, by), lambda: f.depart(three))
    assert isinstance(result, DispatchShipment), result
    assert (_state(three), _state(seven), w.balance()) == ("DISPATCHED", "DISPATCHED", (0, 0))
    closed = DispatchSerialCloseout.objects.get(serial=w.serial)
    assert (closed.seq, closed.action, closed.in_transit_qty) == (1, "CLOSE", 10)
    assert closed.triggered_by_id == by.pk


def test_departures_under_different_releases_wait_for_the_serial(w: World) -> None:
    """Nothing but the order line is common to the two."""
    more, place = f.in_store(w.g, w.g.released(7))
    three, by = w.picked(3), user()
    seven = f.pick_all(w.matched(7), more, place)

    def leave() -> None:  # the checks of its commit come later, so only the step itself holds the serial
        who = user()
        f.step(three, who, "DISPATCHED", dispatched_by=who, dispatched_at=Now())
        for x in f.living_picks(three):
            f.dispatch_entry(x, who)

    result = _second_session_waits_for_first(lambda: f.depart(seven, by), leave)
    assert isinstance(result, DispatchShipment), result
    assert w.history() == ["CLOSE"]


def test_a_shipment_leaves_once(w: World) -> None:
    sh, by = w.picked(4), user()
    again = DispatchShipment.objects.get(pk=sh.pk)
    result = _second_session_waits_for_first(lambda: f.depart(again, by), lambda: f.depart(sh))
    assert isinstance(result, IntegrityError), result
    assert FgStockLedgerEntry.objects.filter(kind="DISPATCH").count() == 1
    assert w.balance() == (6, 0)


def test_a_departure_waits_for_a_hold_and_a_hold_for_a_departure(w: World) -> None:
    first, second, by = w.picked(4), w.picked(3), user()
    held: list[Any] = []
    result = _second_session_waits_for_first(lambda: f.depart(first, by), lambda: held.append(p.hold(w.rec)))
    _refused(result, "ck_dispatch_pick_release_active")
    assert (_state(first), w.balance()) == ("PICKED", (10, 7))
    p.lift(held[0])
    rec = QualityReleaseRecord.objects.get(pk=w.rec.pk)
    result = _second_session_waits_for_first(lambda: p.hold(rec, by), lambda: f.depart(first))
    assert not isinstance(result, BaseException), result
    assert (_state(first), QualityReleaseRecord.objects.get(pk=rec.pk).state) == ("DISPATCHED", "ON_HOLD")
    with pytest.raises(IntegrityError, match="ck_dispatch_pick_release_active"):
        f.depart(second)


def test_a_departure_waits_for_a_conflict_of_its_document(w: World) -> None:
    sh, by = w.picked(4), user()
    result = _second_session_waits_for_first(
        lambda: f.depart(sh, by), lambda: f.step(w.dl.sales_document, user(), "CONFLICT")
    )
    _refused(result, "ck_dispatch_shipment_document_usable")
    assert (_state(sh), w.balance()) == ("PICKED", (10, 4))


def test_a_conflict_waits_for_a_departure_that_was_first(w: World) -> None:
    sh, by = w.picked(4), user()
    doc = w.dl.sales_document
    result = _second_session_waits_for_first(lambda: f.step(doc, by, "CONFLICT"), lambda: f.depart(sh))
    assert not isinstance(result, BaseException), result
    assert (_state(sh), type(doc).objects.get(pk=doc.pk).state) == ("DISPATCHED", "CONFLICT")


# ======================================================================================== picks
def test_two_picks_never_take_the_same_piece(w: World) -> None:
    f.move(w.rec, 2, w.loc, f.location())  # 8 are left here
    one, two, by = w.matched(6), w.matched(4), user()
    result = _second_session_waits_for_first(
        lambda: f.pick(two, [(_line(two), w.rec, w.loc, 4)], by), lambda: f.pick_all(one, w.rec, w.loc)
    )
    _refused(result, "ck_fg_stock_balance_picked_within_on_hand")
    assert (_state(two), w.balance()) == ("DOCUMENT_MATCHED", (8, 6))


def test_a_move_waits_for_a_pick(w: World) -> None:
    sh, to, by = w.matched(6), f.location(), user()
    result = _second_session_waits_for_first(
        lambda: f.move(w.rec, 5, w.loc, to, recorded_by=by), lambda: f.pick_all(sh, w.rec, w.loc)
    )
    _refused(result, "ck_fg_stock_balance_picked_within_on_hand")
    assert w.balance() == (10, 6)


# ======================================================================================== returns
def test_a_pick_waits_for_a_receipt_that_goes_back(w: World) -> None:
    sh, by = w.matched(4), user()
    receipt = FgReceipt.objects.get()
    result = _second_session_waits_for_first(
        lambda: f.pick(sh, [(_line(sh), w.rec, w.loc, 4)], by), lambda: f.send_receipt_back(w.g, receipt)
    )
    _refused(result, "ck_fg_stock_balance_picked_within_on_hand")
    assert w.balance() == (0, 0)


def test_a_receipt_does_not_go_back_while_its_goods_leave(w: World) -> None:
    sh, by = w.picked(4), user()
    receipt = FgReceipt.objects.get()
    result = _second_session_waits_for_first(
        lambda: f.send_receipt_back(w.g, receipt, by), lambda: f.depart(sh)
    )
    _refused(result, "ck_dispatch_return_goods_in_stock")
    assert (w.balance(), DispatchReturn.objects.count()) == ((6, 0), 0)


def test_a_departure_waits_for_a_return_of_the_same_serial(w: World) -> None:
    """INV-09-07: the last goods leave while a return of the first ones is opened. Whoever comes second sees
    the other: the serial is not closed with an open return."""
    three, seven = f.depart(w.picked(3)), w.picked(7)
    sl, by = _line(three), user()
    result = _second_session_waits_for_first(
        lambda: f.depart(seven, by), lambda: f.authorize("DISPATCH_ENTRY_ERROR", sl, 1)
    )
    assert isinstance(result, DispatchShipment), result
    assert (_state(seven), w.history()) == ("DISPATCHED", [])


def test_a_return_waits_for_a_departure_of_the_same_serial(w: World) -> None:
    three, seven = f.depart(w.picked(3)), w.picked(7)
    sl, by = _line(three), user()
    result = _second_session_waits_for_first(
        lambda: f.authorize("DISPATCH_ENTRY_ERROR", sl, 1, by), lambda: f.depart(seven)
    )
    assert isinstance(result, DispatchReturn), result
    assert w.history() == ["CLOSE", "REOPEN"]


def test_a_return_from_a_reconciled_shipment_waits_too(w: World) -> None:
    """No step of a shipment takes the serial here, only the return itself."""
    three, seven = f.depart(w.picked(3)), w.picked(7)
    f.deliver(three, received=3)
    f.reconcile(three)
    sl, by = _line(three), user()
    result = _second_session_waits_for_first(
        lambda: f.authorize("AFTER_ACCEPTANCE", sl, 1, by), lambda: f.depart(seven)
    )
    assert isinstance(result, DispatchReturn), result
    assert w.history() == ["CLOSE", "REOPEN"]


def test_a_loss_that_did_not_see_the_last_departure_is_refused(w: World) -> None:
    """The result of one shipment, the departure of another: the check of the commit waits for the serial."""
    three, seven = f.depart(w.picked(3)), w.picked(7)
    sl, by = _line(three), user()

    def lose() -> None:
        with transaction.atomic():
            f.proof(three, by)
            DispatchShipmentLine.objects.filter(pk=sl.pk).update(lost_qty=1, updated_by=by)
            f.step(three, by, "RETURN_PENDING")  # and no closeout: nothing was closed when it looked

    result = _second_session_waits_for_first(lose, lambda: f.depart(seven))
    _refused(result, "ck_dispatch_serial_closeout_follows")
    assert w.history() == ["CLOSE"]


def test_two_returns_of_one_line_never_exceed_it(w: World) -> None:
    sl, by = _line(f.depart(w.picked(4))), user()
    result = _second_session_waits_for_first(
        lambda: f.authorize("DISPATCH_ENTRY_ERROR", sl, 3, by),
        lambda: f.authorize("DISPATCH_ENTRY_ERROR", sl, 2),
    )
    _refused(result, "ck_dispatch_return_within_line")
    assert DispatchReturn.objects.get().qty == 2


def test_a_proof_is_not_taken_away_while_an_answer_is_written(w: World) -> None:
    sh, by = f.depart(w.picked(4)), user()
    f.proof(sh)

    def answer() -> None:
        DispatchShipmentLine.objects.filter(shipment=sh).update(received_qty=1, updated_by=user())

    result = _second_session_waits_for_first(
        lambda: DispatchDeliveryProof.objects.update(superseded_at=Now(), updated_by=by), answer
    )
    _refused(result, "ck_dispatch_shipment_proof")
    assert DispatchDeliveryProof.objects.get().superseded_at is None
