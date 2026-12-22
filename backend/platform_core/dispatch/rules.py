"""Pure quantity, document and state rules of dispatch (PHASE_09, docs/discovery/PHASE_09_DISCOVERY.md s.6-7).

No database, no clock, no permission: callers load the facts under row locks and pass them in. Quantities are
whole numbers in the unit of the order line. Rules waiting for a decision (grade order, ERP receipt match) are
inputs here, never answered here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from platform_core.engine.state import StateMachine


class Refusal(StrEnum):
    QC_RELEASE_NOT_ACTIVE = "QC_RELEASE_NOT_ACTIVE"
    QC_HOLD_ACTIVE = "QC_HOLD_ACTIVE"
    GRADE_NOT_ELIGIBLE = "GRADE_NOT_ELIGIBLE"
    ERP_DOCUMENT_REQUIRED = "ERP_DOCUMENT_REQUIRED"
    DOCUMENT_QTY_EXCEEDED = "DOCUMENT_QTY_EXCEEDED"
    SHIP_EXCEEDS_ORDER = "SHIP_EXCEEDS_ORDER"
    ORDER_ON_HOLD = "ORDER_ON_HOLD"
    SERIAL_NOT_SHIPPABLE = "SERIAL_NOT_SHIPPABLE"
    LOCATION_IN_QUARANTINE = "LOCATION_IN_QUARANTINE"


class ShipmentState(StrEnum):
    DRAFT = "DRAFT"
    DOCUMENT_MATCHED = "DOCUMENT_MATCHED"
    PICKED = "PICKED"
    DISPATCHED = "DISPATCHED"
    CUSTOMER_RECEIVED = "CUSTOMER_RECEIVED"
    RETURN_PENDING = "RETURN_PENDING"
    RECONCILED = "RECONCILED"
    CANCELLED = "CANCELLED"


_S = ShipmentState
SHIPMENT_MACHINE: Final = StateMachine(
    name="dispatch.shipment",
    states=frozenset(_S),
    transitions={
        _S.DRAFT: frozenset({_S.DOCUMENT_MATCHED, _S.CANCELLED}),
        _S.DOCUMENT_MATCHED: frozenset({_S.PICKED, _S.DRAFT, _S.CANCELLED}),
        _S.PICKED: frozenset({_S.DISPATCHED, _S.DRAFT, _S.CANCELLED}),
        # DISPATCHED -> PICKED: authorised reversal of a departure recorded by mistake (N9-6)
        _S.DISPATCHED: frozenset({_S.CUSTOMER_RECEIVED, _S.RETURN_PENDING, _S.PICKED}),
        _S.CUSTOMER_RECEIVED: frozenset({_S.RETURN_PENDING, _S.RECONCILED}),
        _S.RETURN_PENDING: frozenset({_S.RECONCILED}),
    },
    rule_gates={
        (_S.DISPATCHED, _S.CUSTOMER_RECEIVED): "DEC-020",
        (_S.DISPATCHED, _S.RETURN_PENDING): "DEC-020",
    },
)


def _whole(name: str, value: int, *, minimum: int = 0) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be a whole number")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


@dataclass(frozen=True)
class LineFlow:
    """One dispatched shipment line. ``refused`` came back before acceptance, ``returned`` after it."""

    shipped: int
    received: int = 0
    refused: int = 0
    lost: int = 0
    returned: int = 0

    def __post_init__(self) -> None:
        _whole("shipped", self.shipped, minimum=1)
        for name in ("received", "refused", "lost", "returned"):
            _whole(name, getattr(self, name))
        if self.received + self.refused + self.lost > self.shipped:
            raise ValueError("received + refused + lost exceed shipped")
        if self.returned > self.received:
            raise ValueError("returned exceeds received")

    @property
    def in_transit(self) -> int:
        return self.shipped - self.received - self.refused - self.lost


@dataclass(frozen=True)
class SerialQuantities:
    ordered: int
    in_transit: int
    delivered: int
    ever_received: bool

    @property
    def net_shipped(self) -> int:
        return self.delivered + self.in_transit

    @property
    def outstanding(self) -> int:
        return self.ordered - self.net_shipped


def serial_quantities(
    ordered: int, lines: Iterable[LineFlow], *, earlier_delivered: int = 0
) -> SerialQuantities:
    """Quantities of one serial from its DISPATCHED lines (reversed and cancelled ones are not passed)."""
    _whole("ordered", ordered, minimum=1)
    _whole("earlier_delivered", earlier_delivered)
    flows = list(lines)
    received = sum(f.received for f in flows) + earlier_delivered
    result = SerialQuantities(
        ordered=ordered,
        in_transit=sum(f.in_transit for f in flows),
        delivered=received - sum(f.returned for f in flows),
        ever_received=received > 0,
    )
    if result.outstanding < 0:
        raise ValueError("net shipped exceeds the ordered quantity (INV-09-05)")
    return result


def delivery_status(q: SerialQuantities, *, open_returns: int = 0) -> str | None:
    """Serial status caused by dispatch, or None while the customer has received nothing (INV-09-07)."""
    _whole("open_returns", open_returns)
    if q.delivered == q.ordered and q.in_transit == 0 and open_returns == 0:
        return "DELIVERED"
    return "PARTIALLY_DELIVERED" if q.ever_received else None


@dataclass(frozen=True)
class DispatchFacts:
    """Facts of one pick, read under lock at pick and again at dispatch (INV-09-04)."""

    release_state: str  # PHASE_08: ACTIVE / ON_HOLD / WITHDRAWN
    grade_eligible: bool  # answered by PHASE_08 (DEC-019, N9-4)
    serial_status: str
    order_status: str
    location_in_quarantine: bool
    receipt_document_missing: bool  # True only when N9-2 demands the match and it is absent


NOT_SHIPPABLE_SERIAL: Final = frozenset({"CANCELLED", "DELIVERED", "CLOSED"})
SHIPPABLE_ORDER: Final = frozenset({"RELEASED_TO_PLAN", "PARTIAL_FULFILLED"})


def dispatch_refusals(facts: DispatchFacts) -> tuple[Refusal, ...]:
    """Every reason that blocks the goods; empty = may go. Unknown states block (deny by default)."""
    out: list[Refusal] = []
    if facts.release_state == "ON_HOLD":
        out.append(Refusal.QC_HOLD_ACTIVE)
    elif facts.release_state != "ACTIVE":
        out.append(Refusal.QC_RELEASE_NOT_ACTIVE)
    if not facts.grade_eligible:
        out.append(Refusal.GRADE_NOT_ELIGIBLE)
    if facts.serial_status in NOT_SHIPPABLE_SERIAL:
        out.append(Refusal.SERIAL_NOT_SHIPPABLE)
    if facts.order_status == "ON_HOLD":
        out.append(Refusal.ORDER_ON_HOLD)
    elif facts.order_status not in SHIPPABLE_ORDER:
        out.append(Refusal.SERIAL_NOT_SHIPPABLE)
    if facts.location_in_quarantine:
        out.append(Refusal.LOCATION_IN_QUARANTINE)
    if facts.receipt_document_missing:
        out.append(Refusal.ERP_DOCUMENT_REQUIRED)
    return tuple(dict.fromkeys(out))


def quantity_refusals(
    qty: int, *, outstanding: int, document_qty: int, document_drawn: int
) -> tuple[Refusal, ...]:
    """INV-09-05 and INV-09-06 for one shipment line."""
    _whole("qty", qty, minimum=1)
    out: list[Refusal] = []
    if qty > outstanding:
        out.append(Refusal.SHIP_EXCEEDS_ORDER)
    if qty > document_qty - document_drawn:
        out.append(Refusal.DOCUMENT_QTY_EXCEEDED)
    return tuple(out)


@dataclass(frozen=True)
class DocumentKey:
    """Identity of a Rahkaran sales issue. The number is text; whether it restarts yearly is asked in N9-2."""

    fiscal_year: str
    document_no: str


@dataclass(frozen=True)
class DocumentContent:
    customer_id: str
    lines: frozenset[tuple[int, str, int]]  # (line_no, serial_id, qty)

    @classmethod
    def of(cls, customer_id: str, lines: Sequence[tuple[int, str, int]]) -> DocumentContent:
        if len({line_no for line_no, _serial, _qty in lines}) != len(lines) or not lines:
            raise ValueError("document lines need unique line numbers and at least one line")
        for _line_no, _serial, qty in lines:
            _whole("qty", qty, minimum=1)
        return cls(customer_id=customer_id, lines=frozenset(lines))


class DocumentOutcome(StrEnum):
    NEW = "NEW"
    SAME = "SAME"
    CONFLICT = "CONFLICT"


def classify_document(
    known: Mapping[DocumentKey, DocumentContent], key: DocumentKey, content: DocumentContent
) -> DocumentOutcome:
    """FG-02: a repeated message is SAME and changes nothing; other content under the same key is CONFLICT."""
    existing = known.get(key)
    if existing is None:
        return DocumentOutcome.NEW
    return DocumentOutcome.SAME if existing == content else DocumentOutcome.CONFLICT
