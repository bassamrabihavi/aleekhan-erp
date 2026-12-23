"""Read-only facts for the rule simulation (D11): what orders and plan offer as rule inputs.

Each adapter names the inputs it can supply, with type and unit, and yields one :class:`Fact` per record. Only
SELECTs, no write, no estimate. A domain without an adapter is reported ``NOT_AVAILABLE`` with the phase it
needs; a figure is never made up (D12-D14).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from platform_core.commercial.models import CustomerOrderLine
from platform_core.planning.models import Commitment

from .expression import Value
from .models import RuleScopeLevel as L
from .models import RuleValueType as VT

ORDER_READ: Final = "commercial.order.read"
PLAN_READ: Final = "planning.schedule.read"
FINISHED_ORDER: Final = ("CANCELLED", "FULFILLED", "CLOSED")

# domain -> code of what is missing
NOT_AVAILABLE: Final[Mapping[str, str]] = {
    "WAREHOUSE": "NEEDS_PHASE_06",
    "PRODUCTION": "NEEDS_PHASE_07",
    "QUALITY": "NEEDS_PHASE_08",
    "COSTING": "NEEDS_PHASE_10",
}


@dataclass(frozen=True)
class Fact:
    counted_as: uuid.UUID  # what the figure counts (an order, a serial)
    style_id: uuid.UUID
    product_id: uuid.UUID
    values: Mapping[str, Value | None]  # None = the record has no such value
    units: Mapping[str, str]  # of the values that have one


@dataclass(frozen=True)
class Adapter:
    domain: str
    permission: str
    inputs: Mapping[str, str]  # input key -> value type
    facts: Callable[[], Iterator[Fact]]


# an order record knows its product and style, but no line or organisation unit
SCOPE_LEVELS: Final = frozenset({L.FACTORY, L.PRODUCT, L.STYLE})
_ORDER_INPUTS: Final = {
    "order_type": VT.TEXT,
    "order_date": VT.DATE,
    "order_line_due_date": VT.DATE,
    "order_line_quantity": VT.INTEGER,
}
_PLAN_INPUTS: Final = {
    **_ORDER_INPUTS,
    "committed_date": VT.DATE,
    "commitment_firmness": VT.TEXT,
    "commitment_status": VT.TEXT,
}


def _order_values(ln: CustomerOrderLine) -> dict[str, Value | None]:
    return {
        "order_type": ln.order.order_type_id,
        "order_date": ln.order.order_date,
        "order_line_due_date": ln.requested_due_date or ln.order.requested_due_date,
        "order_line_quantity": Decimal(ln.quantity),
    }


def _units(ln: CustomerOrderLine) -> dict[str, str]:
    return {"order_line_quantity": ln.uom_id}


def _orders() -> Iterator[Fact]:
    """Open lines of orders that are not finished or cancelled; the figure counts orders."""
    lines: Any = (
        CustomerOrderLine.objects.filter(status__in=("OPEN", "CONFIRMED"))
        .exclude(order__status__in=FINISHED_ORDER)
        .select_related("order", "style")
        .order_by("order_id", "line_no")
    )
    for ln in lines.iterator(chunk_size=500):
        yield Fact(ln.order_id, ln.style_id, ln.style.product_id, _order_values(ln), _units(ln))


def _plan() -> Iterator[Fact]:
    """The current commitment of every serial; the figure counts serials."""
    rows: Any = (
        Commitment.objects.exclude(status="SUPERSEDED")
        .select_related("order_line__order", "order_line__style")
        .order_by("serial_id")
    )
    for c in rows.iterator(chunk_size=500):
        ln = c.order_line
        values = {
            **_order_values(ln),
            "committed_date": c.committed_date,
            "commitment_firmness": c.firmness,
            "commitment_status": c.status,
        }
        yield Fact(c.serial_id, ln.style_id, ln.style.product_id, values, _units(ln))


ADAPTERS: Final = (
    Adapter("ORDERS", ORDER_READ, _ORDER_INPUTS, _orders),
    Adapter("PLANNING", PLAN_READ, _PLAN_INPUTS, _plan),
)
