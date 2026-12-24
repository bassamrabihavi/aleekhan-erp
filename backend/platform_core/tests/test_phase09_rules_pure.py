"""PHASE_09 pure dispatch rules: Gate examples (FG-01, FG-02, QC-02) and properties. No database."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from platform_core.dispatch.rules import (
    SHIPMENT_MACHINE,
    DispatchFacts,
    DocumentContent,
    DocumentKey,
    DocumentOutcome,
    LineFlow,
    Refusal,
    ShipAsk,
    ShipmentState,
    classify_document,
    delivery_status,
    dispatch_refusals,
    left_per_release,
    quantity_refusals,
    return_refusals,
    serial_quantities,
)
from platform_core.engine.errors import StateTransitionNotAllowed
from platform_core.product_identity.models import SerialStatus

OK = DispatchFacts(
    release_state="ACTIVE",
    grade_eligible=True,
    serial_status="PARTIALLY_DELIVERED",
    order_status="PARTIAL_FULFILLED",
    location_in_quarantine=False,
    sales_document_state="MATCHED",
    sales_document_fits=True,
)


def ask(qty: int, *, left: int, document: int) -> tuple[Refusal, ...]:
    return quantity_refusals([ShipAsk("s", "d", qty)], outstanding={"s": left}, document_left={"d": document})


# ------------------------------------------------------------------------------- FG-01: 3 of 10, then 7
def test_gate_three_then_seven_of_ten() -> None:
    q = serial_quantities(10, [])
    assert (q.net_shipped, q.outstanding, delivery_status(q)) == (0, 10, None)

    q = serial_quantities(10, [LineFlow(3)])
    assert (q.in_transit, q.delivered, q.outstanding, delivery_status(q)) == (3, 0, 7, "PARTIALLY_DELIVERED")

    q = serial_quantities(10, [LineFlow(3, received=3)])
    assert (q.delivered, q.outstanding, delivery_status(q)) == (3, 7, "PARTIALLY_DELIVERED")
    assert ask(7, left=q.outstanding, document=7) == ()
    assert ask(8, left=q.outstanding, document=7) == (
        Refusal.SHIP_EXCEEDS_ORDER,
        Refusal.DOCUMENT_QTY_EXCEEDED,
    )

    q = serial_quantities(10, [LineFlow(3, received=3), LineFlow(7)])
    assert (q.in_transit, q.outstanding, delivery_status(q)) == (7, 0, "CLOSED")  # left is enough (DEC-020)

    q = serial_quantities(10, [LineFlow(3, received=3), LineFlow(7, received=7)])
    assert (q.delivered, q.outstanding, delivery_status(q)) == (10, 0, "CLOSED")
    assert delivery_status(q, open_returns=1) == "PARTIALLY_DELIVERED"


def test_refused_lost_and_returned_goods_are_owed_again() -> None:
    q = serial_quantities(10, [LineFlow(10, received=7, refused=2, lost=1)])
    assert (q.delivered, q.in_transit, q.outstanding) == (7, 0, 3)
    q = serial_quantities(10, [LineFlow(10, received=10, returned=10)])
    assert (q.delivered, q.outstanding, delivery_status(q)) == (0, 10, "PARTIALLY_DELIVERED")


def test_a_return_needs_the_receipt_of_its_own_line_only() -> None:
    """REV9-21: nobody reported the other line; then seven received, two refused, one unknown."""
    line, too_many = LineFlow(5, received=5), (Refusal.RETURN_EXCEEDS_DELIVERED,)
    assert return_refusals(line, wrong_entry=False, awaiting_count=0, qty=2) == ()
    assert return_refusals(line, wrong_entry=False, awaiting_count=4, qty=2) == too_many
    assert return_refusals(LineFlow(5), wrong_entry=False, awaiting_count=0, qty=1) == too_many
    q = serial_quantities(10, [LineFlow(10, received=7, refused=2)])
    assert (q.in_transit, q.outstanding, delivery_status(q)) == (1, 2, "PARTIALLY_DELIVERED")


def test_a_departure_recorded_by_mistake_frees_only_what_is_counted() -> None:
    """DEC-129 and REV9-26: ten authorised, three found; the other seven stay in transit."""
    wrong = LineFlow(10)
    assert return_refusals(wrong, wrong_entry=True, awaiting_count=0, qty=10) == ()
    q = serial_quantities(10, [wrong])
    assert (q.outstanding, delivery_status(q, open_returns=1)) == (0, "PARTIALLY_DELIVERED")
    assert ask(1, left=q.outstanding, document=10) == (
        Refusal.SHIP_EXCEEDS_ORDER,
    )  # nothing before the count

    q = serial_quantities(10, [LineFlow(10, refused=3)])
    assert (q.in_transit, q.outstanding) == (7, 3)
    assert ask(3, left=q.outstanding, document=3) == ()
    assert ask(4, left=q.outstanding, document=4) == (Refusal.SHIP_EXCEEDS_ORDER,)


def test_returns_of_one_line_are_not_subtracted_twice() -> None:
    """REV9-28: a second wrong-entry return, accepted goods after one, and the uncounted rest of a return."""
    too_many = (Refusal.RETURN_EXCEEDS_DELIVERED,)
    line = LineFlow(10, refused=4)
    assert return_refusals(line, wrong_entry=True, awaiting_count=0, qty=6) == ()
    assert return_refusals(line, wrong_entry=True, awaiting_count=0, qty=7) == too_many
    line = LineFlow(10, received=6, refused=4)
    assert return_refusals(line, wrong_entry=False, awaiting_count=0, qty=6) == ()
    line = LineFlow(10, received=10, returned=3)  # five authorised, three arrived
    assert return_refusals(line, wrong_entry=False, awaiting_count=0, qty=2) == ()
    assert return_refusals(line, wrong_entry=False, awaiting_count=0, qty=8) == too_many


def test_impossible_quantities_are_refused() -> None:
    with pytest.raises(ValueError, match="INV-09-05"):
        serial_quantities(10, [LineFlow(6), LineFlow(5)])
    with pytest.raises(ValueError, match="exceed shipped"):
        LineFlow(3, received=2, lost=2)
    with pytest.raises(ValueError, match="exceeds received"):
        LineFlow(3, received=1, returned=2)
    with pytest.raises(ValueError, match="at least 1"):
        LineFlow(0)
    with pytest.raises(TypeError):
        LineFlow(1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        LineFlow(True)


@given(ordered=st.integers(1, 200), asks=st.lists(st.integers(1, 60), max_size=20), data=st.data())
def test_property_any_sequence_keeps_the_balance(ordered: int, asks: list[int], data: st.DataObject) -> None:
    """Ship whatever the rule lets through; totals always add up and never pass the order."""
    flows: list[LineFlow] = []
    for qty in asks:
        before = serial_quantities(ordered, flows)
        if ask(qty, left=before.outstanding, document=ordered * 99):
            assert qty > before.outstanding
            continue
        received = data.draw(st.integers(0, qty))
        refused = data.draw(st.integers(0, qty - received))
        lost = data.draw(st.integers(0, qty - received - refused))
        returned = data.draw(st.integers(0, received))
        flows.append(LineFlow(qty, received, refused, lost, returned))
        q = serial_quantities(ordered, flows)
        assert 0 <= q.net_shipped <= ordered
        assert q.delivered + q.in_transit + q.outstanding == ordered
        away = sum(f.refused + f.lost + f.returned for f in flows)
        assert q.net_shipped == sum(f.shipped for f in flows) - away
        assert (delivery_status(q) == "CLOSED") == (q.outstanding == 0)
        assert delivery_status(q, open_returns=1) == "PARTIALLY_DELIVERED"


# ------------------------------------------------------------------------------- FG-02: repeated document
def test_repeated_document_changes_nothing() -> None:
    key = DocumentKey.of("1405", "0042")
    content = DocumentContent.of("customer-a", [(1, "serial-a", 10)])
    known: dict[DocumentKey, DocumentContent] = {}
    assert classify_document(known, key, content) is DocumentOutcome.NEW
    known[key] = content
    assert classify_document(known, key, content) is DocumentOutcome.SAME
    changed = DocumentContent.of("customer-a", [(1, "serial-a", 11)])
    assert classify_document(known, key, changed) is DocumentOutcome.CONFLICT


def test_document_number_is_normalised_and_similar_numbers_are_reported() -> None:
    key = DocumentKey.of("1405", "0042")
    for year, number in [("۱۴۰۵", "۰۰۴۲"), ("1405", " 00 42 "), ("1405", "٠٠٤٢\u200f")]:
        assert DocumentKey.of(year, number) == key
    persian = DocumentKey.of("1405", "\u06a9\u06cc-7a")  # one paper number, typed on two keyboards
    assert persian == DocumentKey.of("1405", "\u0643\u064a-7A") == DocumentKey.of("1405", "\u0643\u0649-7A")
    for other in (DocumentKey.of("1405", "42"), DocumentKey.of("1406", "0042")):
        assert other != key and other.resembles(key)
    assert not DocumentKey.of("1405", "0043").resembles(key)
    assert not key.resembles(key)
    for year, number in [("05", "42"), ("1405", "  ")]:
        with pytest.raises(ValueError, match="four-digit year"):
            DocumentKey.of(year, number)


def test_one_document_serves_partial_shipments_up_to_its_quantity() -> None:
    assert ask(3, left=10, document=10) == ()
    assert ask(7, left=7, document=7) == ()
    assert ask(1, left=5, document=0) == (Refusal.DOCUMENT_QTY_EXCEEDED,)


def test_lines_of_one_shipment_are_judged_together() -> None:
    two = [ShipAsk("s", "d", 6), ShipAsk("s", "d", 6)]
    assert quantity_refusals(two, outstanding={"s": 10}, document_left={"d": 10}) == (
        Refusal.SHIP_EXCEEDS_ORDER,
        Refusal.DOCUMENT_QTY_EXCEEDED,
    )
    split = [ShipAsk("s", "d1", 6), ShipAsk("s", "d2", 4)]
    assert quantity_refusals(split, outstanding={"s": 10}, document_left={"d1": 6, "d2": 4}) == ()
    assert quantity_refusals(split, outstanding={}, document_left={}) == (
        Refusal.SHIP_EXCEEDS_ORDER,
        Refusal.DOCUMENT_QTY_EXCEEDED,
    )
    with pytest.raises(ValueError, match="document_left"):
        quantity_refusals(split, outstanding={"s": 10}, document_left={"d1": -1})


def test_refused_goods_are_sent_again_without_counting_twice() -> None:
    """Refused goods arriving back change nothing more: 3 are owed, not 6 (REV9-05)."""
    first = LineFlow(10, received=7, refused=3)
    assert serial_quantities(10, [first]).outstanding == 3
    q = serial_quantities(10, [first, LineFlow(3, received=3)])
    assert (q.outstanding, delivery_status(q)) == (0, "CLOSED")


def test_document_lines_are_checked() -> None:
    with pytest.raises(ValueError, match="unique line numbers"):
        DocumentContent.of("c", [(1, "a", 1), (1, "b", 1)])
    with pytest.raises(ValueError, match="at least one line"):
        DocumentContent.of("c", [])


# ------------------------------------------------------------------------------- QC-02 and other blocks
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"release_state": "ON_HOLD"}, Refusal.QC_HOLD_ACTIVE),
        ({"release_state": "WITHDRAWN"}, Refusal.QC_RELEASE_NOT_ACTIVE),
        ({"release_state": "SOMETHING_NEW"}, Refusal.QC_RELEASE_NOT_ACTIVE),
        ({"grade_eligible": False}, Refusal.GRADE_NOT_ELIGIBLE),
        ({"serial_status": "CANCELLED"}, Refusal.SERIAL_NOT_SHIPPABLE),
        ({"serial_status": "CLOSED"}, Refusal.SERIAL_NOT_SHIPPABLE),
        ({"order_status": "ON_HOLD"}, Refusal.ORDER_ON_HOLD),
        ({"order_status": "CANCELLED"}, Refusal.SERIAL_NOT_SHIPPABLE),
        ({"order_status": "DRAFT"}, Refusal.SERIAL_NOT_SHIPPABLE),
        ({"location_in_quarantine": True}, Refusal.LOCATION_IN_QUARANTINE),
        ({"release_state": None}, Refusal.RETURN_NOT_REINSPECTED),
        ({"sales_document_state": None}, Refusal.ERP_DOCUMENT_REQUIRED),
        ({"sales_document_state": "ENTERED"}, Refusal.SALES_DOCUMENT_NOT_VALID),
        ({"sales_document_state": "CANCELLED"}, Refusal.SALES_DOCUMENT_NOT_VALID),
        ({"sales_document_state": "CONFLICT"}, Refusal.SALES_DOCUMENT_NOT_VALID),
        ({"sales_document_fits": False}, Refusal.SALES_DOCUMENT_NOT_VALID),
    ],
)
def test_each_block_is_reported(change: dict[str, object], reason: Refusal) -> None:
    assert dispatch_refusals(OK) == ()
    assert dispatch_refusals(replace(OK, **change)) == (reason,)  # type: ignore[arg-type]


def test_only_listed_serial_statuses_ship() -> None:
    shippable = {
        status
        for status in [*SerialStatus.values, "", "UNKNOWN", "ON_HOLD"]
        if dispatch_refusals(replace(OK, serial_status=status)) == ()
    }
    assert shippable == {"IN_PRODUCTION", "PARTIALLY_DELIVERED"}


def test_all_blocks_are_listed_once() -> None:
    worst = DispatchFacts("ON_HOLD", False, "CANCELLED", "CANCELLED", True, None, False)
    reasons = dispatch_refusals(worst)
    assert len(reasons) == len(set(reasons)) == 5


# ------------------------------------------------------------------------------- closing a serial (DEC-020)
@pytest.mark.parametrize(
    "line",
    [
        LineFlow(10, received=10, returned=2),
        LineFlow(10, received=8, refused=2),
        LineFlow(10, received=8, lost=2),
    ],
)
def test_goods_that_did_not_stay_with_the_customer_reopen_the_serial(line: LineFlow) -> None:
    assert delivery_status(serial_quantities(10, [LineFlow(10)])) == "CLOSED"
    q = serial_quantities(10, [line])
    assert (q.outstanding, delivery_status(q)) == (2, "PARTIALLY_DELIVERED")
    assert delivery_status(serial_quantities(10, [line, LineFlow(2)])) == "CLOSED"


# ------------------------------------------------------------------------------- pieces per release
def test_the_numbers_per_release_leave_out_what_was_decided() -> None:
    shipped = {"a": 5, "b": 2}
    assert left_per_release(shipped, {}, [], 7) == shipped
    assert left_per_release(shipped, {"a": 1, "b": 2}, [], 3) == {"a": 4}  # nothing left: not named
    # an undecided count takes at most itself from any release, so both together fit under "a" and "b"
    assert left_per_release({"a": 9, "b": 7}, {}, [3], 4) == {"a": 9, "b": 7}
    # one release: the books never count more than has left, so nobody ever waits
    assert left_per_release({"a": 7}, {"a": 2}, [3], 2) == {"a": 5}
    # both could be the two pieces of "b": the second question waits for the first decision
    assert left_per_release(shipped, {}, [2], 1) is None
    assert left_per_release(shipped, {"a": 2}, [], 1) == {"a": 3, "b": 2}
    # a decision from before these numbers existed took one too many; the next return is not stopped by it
    assert left_per_release(shipped, {"b": 3}, [], 4) == {"a": 5}
    for wrong in ([0], [-1]):
        with pytest.raises(ValueError, match="at least 1"):
            left_per_release(shipped, {}, wrong, 1)


@given(data=st.data())
def test_property_no_return_is_stopped_and_no_release_is_overrun(data: st.DataObject) -> None:
    """Goods of several returns come back; for each piece the truth is known. In any order of counts and
    decisions: the true decision always fits into the numbers given, even the worst wrong ones never take
    more from a release than it had, and everybody is asked in the end."""
    keys = "abc"[: data.draw(st.integers(1, 3), label="releases")]
    shipped = {k: data.draw(st.integers(1, 6), label=k) for k in keys}
    pieces = data.draw(st.permutations([k for k, n in shipped.items() for _ in range(n)]), label="pieces")
    counted: list[Counter[str]] = []  # what is truly in each return
    while pieces and len(counted) < 5:
        n = data.draw(st.integers(1, min(4, len(pieces))), label="count")
        counted.append(Counter(pieces[:n]))
        pieces = pieces[n:]
    honest = data.draw(st.booleans(), label="QC finds the truth")
    arriving, unasked = list(range(len(counted))), list[int]()
    asked: dict[int, dict[str, int]] = {}
    decided: Counter[str] = Counter()

    def ask() -> None:
        for r in list(unasked):
            waiting = [counted[x].total() for x in asked]
            given_now = left_per_release(shipped, decided, waiting, counted[r].total())
            if given_now is None:
                assert asked, "a return on its own is never kept waiting"
                continue
            assert sum(given_now.values()) >= counted[r].total()
            asked[r] = given_now
            unasked.remove(r)

    while arriving or asked:
        if arriving and (not asked or data.draw(st.booleans(), label="a count comes first")):
            unasked.append(arriving.pop(0))
        else:
            r = data.draw(st.sampled_from(sorted(asked)), label="decided")
            limits = asked.pop(r)
            if honest:
                assert all(limits.get(k, 0) >= n for k, n in counted[r].items())
                decided += counted[r]
            else:
                todo = counted[r].total()
                for k in data.draw(st.permutations(sorted(limits)), label="taken from"):
                    n = min(todo, limits[k])
                    decided[k] += n
                    todo -= n
            assert all(decided[k] <= n for k, n in shipped.items())
        ask()
    assert not unasked


# ------------------------------------------------------------------------------- shipment machine
def test_shipment_machine() -> None:
    s = ShipmentState
    SHIPMENT_MACHINE.assert_transition(s.DRAFT, s.DOCUMENT_MATCHED)
    for src, dst in [
        (s.DRAFT, s.DISPATCHED),
        (s.DISPATCHED, s.CANCELLED),
        (s.DISPATCHED, s.PICKED),  # a wrong entry is a return (DEC-129)
        (s.CUSTOMER_RECEIVED, s.PICKED),
    ]:
        with pytest.raises(StateTransitionNotAllowed):
            SHIPMENT_MACHINE.assert_transition(src, dst)
    assert SHIPMENT_MACHINE.terminal_states == {s.RECONCILED, s.CANCELLED}


def test_no_open_decision_gates_the_machine() -> None:
    """The answered parts of DEC-019 are asked per grade, by the release and its permit. The decision itself
    is OPEN: what keeps pick and departure closed is that nobody has the permission (REV-1901), see
    ``test_the_departure_is_given_to_nobody_while_dec019_is_open``. DEC-020 is approved."""
    s = ShipmentState
    assert not SHIPMENT_MACHINE.rule_gates
    SHIPMENT_MACHINE.assert_transition(s.DOCUMENT_MATCHED, s.PICKED)
    SHIPMENT_MACHINE.assert_transition(s.PICKED, s.DISPATCHED)
    SHIPMENT_MACHINE.assert_transition(s.DISPATCHED, s.CUSTOMER_RECEIVED)
    SHIPMENT_MACHINE.assert_transition(s.DISPATCHED, s.RETURN_PENDING)
