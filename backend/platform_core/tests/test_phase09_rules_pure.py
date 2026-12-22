"""PHASE_09 pure dispatch rules: Gate examples (FG-01, FG-02, QC-02) and properties. No database."""

from __future__ import annotations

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
    earlier_delivery_refusals,
    quantity_refusals,
    return_refusals,
    serial_quantities,
)
from platform_core.engine.errors import RuleNotApproved, StateTransitionNotAllowed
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


def test_earlier_deliveries_count() -> None:
    q = serial_quantities(10, [LineFlow(6, received=6)], earlier_delivered=4)
    assert delivery_status(q) == "CLOSED"


def test_earlier_delivery_is_limited_to_what_is_outstanding() -> None:
    q = serial_quantities(10, [LineFlow(6)])
    assert earlier_delivery_refusals(q, 4) == ()
    assert earlier_delivery_refusals(q, 5) == (Refusal.SHIP_EXCEEDS_ORDER,)
    with pytest.raises(ValueError, match="at least 1"):
        earlier_delivery_refusals(q, 0)


def test_correcting_or_returning_an_earlier_delivery_reopens_the_serial() -> None:
    """REV9-23: 10 typed for 1, then goods from before the system coming back."""
    assert delivery_status(serial_quantities(10, [], earlier_delivered=10)) == "CLOSED"
    q = serial_quantities(10, [], earlier_delivered=1)
    assert (q.outstanding, delivery_status(q)) == (9, "PARTIALLY_DELIVERED")
    q = serial_quantities(10, [], earlier_delivered=10, earlier_returned=4)
    assert (q.outstanding, delivery_status(q)) == (4, "PARTIALLY_DELIVERED")
    with pytest.raises(ValueError, match="earlier_returned exceeds"):
        serial_quantities(10, [], earlier_delivered=1, earlier_returned=2)


def test_a_return_needs_the_receipt_of_its_own_line_only() -> None:
    """REV9-21: nobody reported the other line; then seven received, two refused, one unknown."""
    assert return_refusals(5, already_returned=0, qty=2) == ()
    assert return_refusals(5, already_returned=4, qty=2) == (Refusal.RETURN_EXCEEDS_DELIVERED,)
    assert return_refusals(0, already_returned=0, qty=1) == (Refusal.RETURN_EXCEEDS_DELIVERED,)
    q = serial_quantities(10, [LineFlow(10, received=7, refused=2)])
    assert (q.in_transit, q.outstanding, delivery_status(q)) == (1, 2, "PARTIALLY_DELIVERED")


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
    assert shippable == {"ALLOCATED", "IN_PRODUCTION", "PARTIALLY_DELIVERED"}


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


# ------------------------------------------------------------------------------- shipment machine
def test_shipment_machine() -> None:
    s = ShipmentState
    SHIPMENT_MACHINE.assert_transition(s.DRAFT, s.DOCUMENT_MATCHED)
    for src, dst in [
        (s.DRAFT, s.DISPATCHED),
        (s.DISPATCHED, s.CANCELLED),
        (s.DISPATCHED, s.PICKED),  # reversal waits for N9-6
        (s.CUSTOMER_RECEIVED, s.PICKED),
    ]:
        with pytest.raises(StateTransitionNotAllowed):
            SHIPMENT_MACHINE.assert_transition(src, dst)
    assert SHIPMENT_MACHINE.terminal_states == {s.RECONCILED, s.CANCELLED}


def test_open_decisions_gate_the_machine() -> None:
    """DEC-019 (grade) for pick and dispatch; DEC-020 is approved, so the receipt is open."""
    s = ShipmentState
    for src, dst, decision in [
        (s.DOCUMENT_MATCHED, s.PICKED, "DEC-019"),
        (s.PICKED, s.DISPATCHED, "DEC-019"),
    ]:
        assert SHIPMENT_MACHINE.rule_gates[(src, dst)] == decision
        with pytest.raises(RuleNotApproved):
            SHIPMENT_MACHINE.assert_transition(src, dst)
    SHIPMENT_MACHINE.assert_transition(s.DISPATCHED, s.CUSTOMER_RECEIVED)
    SHIPMENT_MACHINE.assert_transition(s.DISPATCHED, s.RETURN_PENDING)
