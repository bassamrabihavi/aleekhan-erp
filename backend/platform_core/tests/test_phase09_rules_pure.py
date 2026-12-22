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
    ShipmentState,
    classify_document,
    delivery_status,
    dispatch_refusals,
    quantity_refusals,
    serial_quantities,
)
from platform_core.engine.errors import RuleNotApproved, StateTransitionNotAllowed

OK = DispatchFacts(
    release_state="ACTIVE",
    grade_eligible=True,
    serial_status="PARTIALLY_DELIVERED",
    order_status="PARTIAL_FULFILLED",
    location_in_quarantine=False,
    receipt_document_missing=False,
)


# ------------------------------------------------------------------------------- FG-01: 3 of 10, then 7
def test_gate_three_then_seven_of_ten() -> None:
    q = serial_quantities(10, [])
    assert (q.net_shipped, q.outstanding, delivery_status(q)) == (0, 10, None)

    q = serial_quantities(10, [LineFlow(3)])
    assert (q.in_transit, q.delivered, q.outstanding, delivery_status(q)) == (3, 0, 7, None)

    q = serial_quantities(10, [LineFlow(3, received=3)])
    assert (q.delivered, q.outstanding, delivery_status(q)) == (3, 7, "PARTIALLY_DELIVERED")
    assert quantity_refusals(7, outstanding=q.outstanding, document_qty=10, document_drawn=3) == ()
    assert quantity_refusals(8, outstanding=q.outstanding, document_qty=10, document_drawn=3) == (
        Refusal.SHIP_EXCEEDS_ORDER,
        Refusal.DOCUMENT_QTY_EXCEEDED,
    )

    q = serial_quantities(10, [LineFlow(3, received=3), LineFlow(7)])
    assert (q.outstanding, delivery_status(q)) == (0, "PARTIALLY_DELIVERED")  # left, not yet received

    q = serial_quantities(10, [LineFlow(3, received=3), LineFlow(7, received=7)])
    assert (q.delivered, q.outstanding, delivery_status(q)) == (10, 0, "DELIVERED")
    assert delivery_status(q, open_returns=1) == "PARTIALLY_DELIVERED"


def test_refused_lost_and_returned_goods_are_owed_again() -> None:
    q = serial_quantities(10, [LineFlow(10, received=7, refused=2, lost=1)])
    assert (q.delivered, q.in_transit, q.outstanding) == (7, 0, 3)
    q = serial_quantities(10, [LineFlow(10, received=10, returned=10)])
    assert (q.delivered, q.outstanding, delivery_status(q)) == (0, 10, "PARTIALLY_DELIVERED")


def test_earlier_deliveries_count() -> None:
    q = serial_quantities(10, [LineFlow(6, received=6)], earlier_delivered=4)
    assert delivery_status(q) == "DELIVERED"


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
    for ask in asks:
        before = serial_quantities(ordered, flows)
        if quantity_refusals(
            ask, outstanding=before.outstanding, document_qty=ordered * 99, document_drawn=0
        ):
            assert ask > before.outstanding
            continue
        received = data.draw(st.integers(0, ask))
        refused = data.draw(st.integers(0, ask - received))
        lost = data.draw(st.integers(0, ask - received - refused))
        returned = data.draw(st.integers(0, received))
        flows.append(LineFlow(ask, received, refused, lost, returned))
        q = serial_quantities(ordered, flows)
        assert 0 <= q.net_shipped <= ordered
        assert q.delivered + q.in_transit + q.outstanding == ordered
        away = sum(f.refused + f.lost + f.returned for f in flows)
        assert q.net_shipped == sum(f.shipped for f in flows) - away
        if delivery_status(q) == "DELIVERED":
            assert q.outstanding == 0 and q.in_transit == 0


# ------------------------------------------------------------------------------- FG-02: repeated document
def test_repeated_document_changes_nothing() -> None:
    key = DocumentKey("1405", "0042")
    content = DocumentContent.of("customer-a", [(1, "serial-a", 10)])
    known: dict[DocumentKey, DocumentContent] = {}
    assert classify_document(known, key, content) is DocumentOutcome.NEW
    known[key] = content
    assert classify_document(known, key, content) is DocumentOutcome.SAME
    changed = DocumentContent.of("customer-a", [(1, "serial-a", 11)])
    assert classify_document(known, key, changed) is DocumentOutcome.CONFLICT
    # numbers are text: a leading zero is another document; another year is another document
    assert classify_document(known, DocumentKey("1405", "42"), content) is DocumentOutcome.NEW
    assert classify_document(known, DocumentKey("1406", "0042"), content) is DocumentOutcome.NEW


def test_one_document_serves_partial_shipments_up_to_its_quantity() -> None:
    assert quantity_refusals(3, outstanding=10, document_qty=10, document_drawn=0) == ()
    assert quantity_refusals(7, outstanding=7, document_qty=10, document_drawn=3) == ()
    assert quantity_refusals(1, outstanding=5, document_qty=10, document_drawn=10) == (
        Refusal.DOCUMENT_QTY_EXCEEDED,
    )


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
        ({"receipt_document_missing": True}, Refusal.ERP_DOCUMENT_REQUIRED),
    ],
)
def test_each_block_is_reported(change: dict[str, object], reason: Refusal) -> None:
    assert dispatch_refusals(OK) == ()
    assert dispatch_refusals(replace(OK, **change)) == (reason,)  # type: ignore[arg-type]


def test_all_blocks_are_listed_once() -> None:
    worst = DispatchFacts("ON_HOLD", False, "CANCELLED", "CANCELLED", True, True)
    reasons = dispatch_refusals(worst)
    assert len(reasons) == len(set(reasons)) == 5


# ------------------------------------------------------------------------------- shipment machine
def test_shipment_machine() -> None:
    s = ShipmentState
    for src, dst in [(s.DRAFT, s.DOCUMENT_MATCHED), (s.DOCUMENT_MATCHED, s.PICKED), (s.PICKED, s.DISPATCHED)]:
        SHIPMENT_MACHINE.assert_transition(src, dst)
    for src, dst in [(s.DRAFT, s.DISPATCHED), (s.DISPATCHED, s.CANCELLED), (s.CUSTOMER_RECEIVED, s.PICKED)]:
        with pytest.raises(StateTransitionNotAllowed):
            SHIPMENT_MACHINE.assert_transition(src, dst)
    assert SHIPMENT_MACHINE.terminal_states == {s.RECONCILED, s.CANCELLED}


def test_customer_receipt_waits_for_dec_020() -> None:
    with pytest.raises(RuleNotApproved):
        SHIPMENT_MACHINE.assert_transition(ShipmentState.DISPATCHED, ShipmentState.CUSTOMER_RECEIVED)
