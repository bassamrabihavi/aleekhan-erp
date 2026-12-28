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

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase07_factories as f7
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
from platform_core.dispatch.stock_models import FgCountLine, FgReceipt, FgStockBalance, FgStockLedgerEntry
from platform_core.production.models import QcSubmission, WorkBatch, WorkOrder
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
    f.unreceived_alone(w.g, receipt.pk)  # committed alone
    by = user()
    with (
        pytest.raises(IntegrityError, match="ck_dispatch_return_reversed_alone"),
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
        close(book, lambda: f.unreceived_alone(w.g, oid))
    book()  # committed alone
    with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_booked_again"):
        close()
    f.unreceived_alone(w.g, oid)
    f.close_return(w.g, r, w.loc)
    assert f.on_hand(new, w.loc) == 10


def test_nothing_more_leaves_for_a_receipt_that_was_sent_back(w: World) -> None:
    """REV-0970, the case of the review: receipts of 6 and 4 in two places, the 4 go back, later 4 more."""
    rec, a, b = w.g.released(10), f.location(), f.location()
    f.receive(w.g, rec, 6, location=a)
    r = f.send_receipt_back(w.g, f.receive(w.g, rec, 4, location=b))
    left = {f.on_hand(rec, a), f.on_hand(rec, b)}
    assert left == {2, 4} or left == {6, 0}

    def more() -> None:
        for place in (a, b):
            given = {"from_location": place, "goods_return": r, "receipt": r.receipt, "reason": f.REASON}
            with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_within_return"):
                f.entry("RECEIPT_RETURN", rec, 1, recorded_by=r.authorized_by, **given)

    more()
    f.count_back(r, 4)
    more()
    f.reinspect(w.g, r, [("RELEASED", 4, rec, "A+")])
    f.close_return(w.g, r)
    more()
    assert f.on_hand(rec, a) + f.on_hand(rec, b) == 6
    qty = f.on_hand(rec, a)
    f.depart(f.pick_all(w.matched(qty), rec, a))  # a receipt that went back in order stops nothing else
    assert (f.on_hand(rec, a), f.on_hand(rec, b)) == (0, 6 - qty)


def test_a_wrong_grade_takes_nothing_later(w: World) -> None:
    p.hold(w.rec)
    r = f.send_grade_back(w.rec)
    given = {"from_location": w.loc, "goods_return": r, "reason": f.REASON}
    with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_within_return"):
        f.entry("RECEIPT_RETURN", w.rec, 1, recorded_by=r.authorized_by, **given)
    f.count_back(r, 10)


def test_quarantine_takes_and_gives_a_return_only_once(w: World) -> None:
    """REV-0970 for the other kinds, in every state of the return."""
    sh = f.depart(w.picked(6))
    r, place = f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 4), f.location(kind="QUARANTINE")
    f.count_back(r, 3, place)
    other = f.location(kind="QUARANTINE")
    into: dict[str, Any] = {"serial": r.serial, "goods_return": r, "recorded_by": r.received_by}

    def refused_again() -> None:
        for to in (place, other):
            with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_within_return"):
                f.entry("RETURN_IN", None, 1, to_location=to, **into)

    refused_again()
    f.reinspect(w.g, r, [("RELEASED", 1, w.rec, "A+"), ("SCRAP", 2, w.rec, None)])
    refused_again()
    outs = f.close_return(w.g, r)
    refused_again()
    for o in outs:
        given = {"from_location": place, "recorded_by": o.recorded_by}
        with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_within_return"):
            f.outcome_entry(o, **given)
        with pytest.raises(IntegrityError, match="ck_dispatch_return_outcome_reinspected"):
            f.outcome(r, "SCRAP", 1, user())
    f.deliver(sh, received=3)
    gone = f.cancel_return(f.authorize("AFTER_ACCEPTANCE", _line(sh), 1))
    with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_return_in_fits"):  # it was never counted
        f.entry("RETURN_IN", None, 1, to_location=place, **{**into, "goods_return": gone})


def test_a_committed_fact_gets_no_second_entry(w: World) -> None:
    """The same question for a receipt, a count, a pick and a decision on blocked goods (REV-0970)."""
    other = f.location()
    receipt = FgReceipt.objects.get()
    c = f.counted(w.loc, w.rec, 9)
    f.approve_count(c)
    line = FgCountLine.objects.select_related("count").get(count=c)
    f.depart(w.picked(4))
    (row,) = DispatchPick.objects.all()
    by = DispatchShipment.objects.get().dispatched_by
    assert by is not None
    blocked = p.blocked(p.hold(w.rec), 2)
    f.issue_blocked(blocked, w.loc, 2)
    f.move(w.rec, 2, w.loc, other)
    acts: list[tuple[str, Callable[[], Any]]] = [
        ("uq_fg_stock_ledger_receipt_once", lambda: f.receipt_entry(receipt)),
        ("ck_fg_stock_ledger_receipt_fits", lambda: f.receipt_entry(receipt, to_location=other)),
        ("uq_fg_stock_ledger_count_once", lambda: f.difference(line)),
        ("ck_fg_stock_ledger_count_fits", lambda: f.difference(line, from_location=other)),
        ("uq_fg_stock_ledger_pick_once", lambda: f.dispatch_entry(row, by)),
        ("ck_fg_stock_ledger_dispatch_fits", lambda: f.dispatch_entry(row, by, from_location=other)),
        ("ck_fg_stock_ledger_issue_quantity", lambda: f.issue_blocked(blocked, w.loc, 1)),
        ("ck_fg_stock_ledger_issue_quantity", lambda: f.issue_blocked(blocked, other, 1)),
    ]
    for rule, act in acts:
        with pytest.raises(IntegrityError, match=rule):
            act()
    assert w.balance() == (1, 0)


def test_a_closeout_is_caused_by_its_own_transaction(w: World) -> None:
    """REV-0974: an earlier departure of the same person is not the cause."""
    early, by = user(), user()
    f.depart(w.picked(3), early)
    sh = w.picked(7)

    def leave(who: Any) -> None:
        with transaction.atomic():
            f.step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=Now())
            for x in f.living_picks(sh):
                f.dispatch_entry(x, by)
            f.closeout(w.serial, "CLOSE", "DISPATCHED", who)
            f.follow_status(w.serial, by)

    with pytest.raises(IntegrityError, match="ck_dispatch_serial_closeout_caused"):
        leave(early)
    leave(by)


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
        f.follow_status(w.serial, who)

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


def _answer(sh: DispatchShipment, *lines: DispatchShipmentLine) -> None:
    """The customer took these lines, up to the commit: the checks of the commit have not run."""
    by = user()
    f.proof(sh, by)
    for sl in lines:
        DispatchShipmentLine.objects.filter(pk=sl.pk).update(received_qty=sl.qty, updated_by=by)
    f.step(sh, by, "CUSTOMER_RECEIVED")


def test_a_delivery_and_a_departure_of_one_serial_do_not_deadlock(w: World) -> None:
    """REV-0972: the same serial and the same document, in both orders."""
    three, seven, by = f.depart(w.picked(3)), w.picked(7), user()
    result = _second_session_waits_for_first(
        lambda: f.depart(seven, by), lambda: _answer(three, _line(three))
    )
    assert isinstance(result, DispatchShipment), result
    assert (_state(three), _state(seven), w.history()) == ("CUSTOMER_RECEIVED", "DISPATCHED", ["CLOSE"])
    assert f.drawn(w.dl) == 10


def test_only_the_match_and_its_undoing_lock_the_document_line(w: World) -> None:
    """REV-0972: the commit check locks the order lines after the step, so the step holds no document line."""
    sh = f.depart(w.picked(3))
    f.deliver(sh, received=3)
    sql = "SELECT 1 FROM public.dispatch_sales_document_line WHERE id = %s FOR NO KEY UPDATE NOWAIT"
    other = connection.copy()
    try:
        with transaction.atomic():
            f.step(sh, user(), "RECONCILED")
            with other.cursor() as cur:
                cur.execute(sql, [w.dl.pk])  # refused at once when the line is held
    finally:
        other.close()


def test_a_delivery_waits_for_a_departure_of_the_same_serial(w: World) -> None:
    three, seven, who, by = f.depart(w.picked(3)), w.picked(7), user(), user()

    def leave() -> None:
        f.step(seven, who, "DISPATCHED", dispatched_by=who, dispatched_at=Now())
        for x in f.living_picks(seven):
            f.dispatch_entry(x, who)
        f.follow(w.serial, "DISPATCHED", who)

    result = _second_session_waits_for_first(lambda: f.deliver(three, received=3, by=by), leave)
    assert result is None, result
    assert (_state(three), _state(seven), w.history()) == ("CUSTOMER_RECEIVED", "DISPATCHED", ["CLOSE"])


class SameRoute(p.Goods):
    """A batch of another serial of the same style: same package, same route, same standard."""

    def __init__(self, one: p.Goods, line: Any) -> None:
        self.__dict__.update(one.__dict__)
        self.line, self.serial, self.packed = line, line.serial, set()
        order = WorkOrder.objects.create(
            order_no=f"SYN-WO-{uuid.uuid4().hex[:10]}",
            serial=self.serial,
            quantity=20,
            uom_id="PIECE",
            created_by=user(),
        )
        self.order = f7.release(order, one.package)
        place = f5.line()
        self.book(lambda b: b.create_batch(20, self.facts), lines={o.pk: place.pk for o in self.ops.values()})
        self.batch = WorkBatch.objects.get(work_order=self.order)

    def submission(self, qty: int = 10, gate: str = "gate") -> QcSubmission:
        super().submission(qty, gate)
        rows = QcSubmission.objects.filter(batch_operation__work_batch=self.batch)
        return rows.order_by("-submission_no")[0]


class Pair:
    """Two serials of one order and one customer, 10 of each in the store, one document with both."""

    def __init__(self) -> None:
        lines = f5.confirmed_lines(2, required_quality_requirement="A+")[0]
        assert lines[0].serial is not None
        package = f6.released_package(lines[0].serial.style_revision, user(), user())
        one = p.Goods(ordered=(lines[0], package))
        made = one.released(10)  # before the route is shared: it asks for the last submission of the route
        two = SameRoute(one, lines[1])
        self.goods = dict(zip((one.line.pk, two.line.pk), (one, two), strict=True))
        self.store = {k: f.in_store(g, made if g is one else g.released(10)) for k, g in self.goods.items()}
        # by the id of the order line, which is the order of the locks
        self.low, self.high = sorted(lines, key=lambda x: x.pk)
        doc = f.document(self.low.order.customer)
        self.docs = {ln.pk: f.document_line(doc, ln, 10, no) for no, ln in enumerate(lines, 1)}

    def picked(self, *lines: Any) -> DispatchShipment:
        sh = f.shipment(self.low.order.customer)
        for no, ln in enumerate(lines, 1):
            f.shipment_line(sh, ln, 4, no)
        f.match(sh, [self.docs[ln.pk] for ln in lines])
        return f.pick(sh, [(sl, *self.store[sl.order_line_id], 4) for sl in f.sh_lines(sh)])


def test_two_shipments_with_crossed_lines_do_not_deadlock() -> None:
    """REV-0972: a command that touches the last line first still takes all locks in the one order."""
    x = Pair()
    left = f.depart(x.picked(x.high, x.low))
    waiting, by = x.picked(x.low, x.high), user()
    first = {sl.order_line_id: sl for sl in f.sh_lines(left)}
    result = _second_session_waits_for_first(
        lambda: f.depart(waiting, by), lambda: _answer(left, first[x.high.pk], first[x.low.pk])
    )
    assert isinstance(result, DispatchShipment), result
    assert (_state(left), _state(waiting)) == ("CUSTOMER_RECEIVED", "DISPATCHED")


def test_a_return_takes_all_order_lines_of_its_shipment() -> None:
    x = Pair()
    left, waiting, by = f.depart(x.picked(x.low, x.high)), x.picked(x.high, x.low), user()
    sl = next(y for y in f.sh_lines(left) if y.order_line_id == x.high.pk)

    def back() -> None:
        who = user()
        f.goods_return("DISPATCH_ENTRY_ERROR", 1, who, shipment_line=sl)
        f.step(left, who, "RETURN_PENDING")

    result = _second_session_waits_for_first(lambda: f.depart(waiting, by), back)
    assert isinstance(result, DispatchShipment), result
    assert DispatchReturn.objects.count() == 1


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


# ==================================================================== correction of a result (N9-14)
def _numbers(sh: DispatchShipment) -> tuple[int, int, int]:
    sl = _line(sh)
    return sl.received_qty, sl.refused_qty, sl.lost_qty


def test_a_correction_is_one_transaction(w: World) -> None:
    """The proof of an earlier transaction, also of the same person, lowers nothing."""
    sh, by = f.depart(w.picked(10)), user()
    f.deliver(sh, received=10)
    with transaction.atomic():
        f.proof(sh, by, correction_reason=f.REASON)  # committed alone
    mine = DispatchShipmentLine.objects.filter(shipment=sh)
    with pytest.raises(IntegrityError, match="ck_dispatch_shipment_line_draft_only"):  # all was accepted
        mine.update(received_qty=7, updated_by=by)
    f.correct(sh, received=7, by=by)
    assert (_numbers(sh), _state(sh)) == ((7, 0, 0), "DISPATCHED")
    with pytest.raises(IntegrityError, match="ck_dispatch_shipment_line_results_grow"):
        mine.update(received_qty=6, updated_by=by)  # the correction above is committed and over
    f.correct(sh, received=7, lost=3, by=by)
    assert (_numbers(sh), _state(sh), w.history()) == ((7, 0, 3), "RETURN_PENDING", ["CLOSE", "REOPEN"])
    f.correct(sh, received=10, by=by)
    assert (_numbers(sh), _state(sh)) == ((10, 0, 0), "CUSTOMER_RECEIVED")
    assert w.history() == ["CLOSE", "REOPEN", "CLOSE"]
    kept = DispatchDeliveryProof.objects.filter(shipment=sh).exclude(results_when_superseded=None)
    assert kept.count() == 4 == DispatchDeliveryProof.objects.count() - 1


def test_a_correction_waits_for_a_return_and_a_return_for_a_correction(w: World) -> None:
    sh = f.depart(w.picked(10))
    f.deliver(sh, received=10)
    result = _second_session_waits_for_first(
        lambda: f.correct(sh, received=5), lambda: f.authorize("AFTER_ACCEPTANCE", _line(sh), 8)
    )
    _refused(result, "ck_dispatch_shipment_line_used_by_return")
    assert _numbers(sh) == (10, 0, 0)
    f.cancel_return(DispatchReturn.objects.get())
    result = _second_session_waits_for_first(
        lambda: f.authorize("AFTER_ACCEPTANCE", _line(sh), 8), lambda: f.correct(sh, received=5)
    )
    _refused(result, "ck_dispatch_return_within_line")
    assert _numbers(sh) == (5, 0, 0)
