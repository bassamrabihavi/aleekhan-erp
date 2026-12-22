"""State machines of the costing engine = the ``LIFECYCLES`` edges of migration 1002 (asserted by the pure
tests)."""

from __future__ import annotations

from typing import Final

from platform_core.engine.state import StateMachine
from platform_core.warehouse.machines import _machine

_PERIOD: Final = (">PROPOSED", "PROPOSED>APPROVED", "PROPOSED>REJECTED", "APPROVED>SUPERSEDED")
EDGES: Final[dict[str, tuple[str, ...]]] = {
    "costing_rate_revision": _PERIOD,
    "costing_material_price_revision": _PERIOD,
    "costing_estimate": (">DRAFT", "DRAFT>CALCULATED", "CALCULATED>REVIEWED", "REVIEWED>SUPERSEDED"),
    "costing_quote_revision": (
        ">DRAFT",
        "DRAFT>REVIEWED",
        "REVIEWED>ISSUED",
        "ISSUED>EXPIRED",
        "ISSUED>REVISED",
        "ISSUED>WITHDRAWN",
    ),
}
PERIOD: Final[StateMachine] = _machine("costing_period", _PERIOD)
ESTIMATE: Final[StateMachine] = _machine("costing_estimate", EDGES["costing_estimate"])
QUOTE: Final[StateMachine] = _machine("costing_quote_revision", EDGES["costing_quote_revision"])
