"""State machines of the PHASE_06 engine (06.3) = the ``LIFECYCLES`` edges of migration 0052 (asserted by
``test_phase06_engine_pure.py``); the DB guard ``phase03_state_guard`` enforces the same edges underneath.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Final

from platform_core.engine.state import StateMachine


def _machine(name: str, edges: Iterable[str]) -> StateMachine:
    states: set[str] = set()
    tr: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        src, dst = e.split(">")
        states.add(dst)
        if src:
            states.add(src)
            tr[src].add(dst)
    return StateMachine(name, frozenset(states), {k: frozenset(v) for k, v in tr.items()})


_GAP_OPEN = ("OPEN", "REFERRED_TO_SUPPLY", "SUPPLY_ANNOUNCED")
EDGES: Final[dict[str, tuple[str, ...]]] = {
    "warehouse_location": (">ACTIVE", "ACTIVE>RETIRED"),
    "integration_import_profile": (">DRAFT", "DRAFT>ACTIVE", "DRAFT>RETIRED", "ACTIVE>RETIRED"),
    "integration_import_profile_revision": (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>REJECTED",
        "APPROVED>RETIRED",
    ),
    "integration_reconciliation": (">OPEN", "OPEN>SIGNED_OFF", "OPEN>CANCELLED"),
    "integration_reconciliation_finding": (">OPEN", "OPEN>DECIDED"),
    "warehouse_material_lot": (
        ">QUARANTINE",
        ">RELEASED",
        "QUARANTINE>RELEASED",
        "RELEASED>ON_HOLD",
        "ON_HOLD>RELEASED",
        "QUARANTINE>REJECTED",
        "ON_HOLD>REJECTED",
    ),
    "warehouse_quality_hold": (">ACTIVE", "ACTIVE>RELEASED", "ACTIVE>LOT_REJECTED"),
    "warehouse_separation": (">OPEN", "OPEN>CLOSED", "OPEN>CANCELLED"),
    "warehouse_separation_line": (
        ">REQUESTED",
        "REQUESTED>RESERVED",
        "REQUESTED>SHORTAGE",
        "SHORTAGE>RESERVED",
        "RESERVED>SHORTAGE",
        "RESERVED>PARTIALLY_ISSUED",
        "SHORTAGE>PARTIALLY_ISSUED",
        "RESERVED>ISSUED",
        "PARTIALLY_ISSUED>ISSUED",
        "ISSUED>CLOSED",
        "PARTIALLY_ISSUED>CLOSED",
        "REQUESTED>RELEASED",
        "RESERVED>RELEASED",
        "SHORTAGE>RELEASED",
    ),
    "warehouse_reservation": (
        ">RESERVED",
        "RESERVED>PARTIALLY_ISSUED",
        "RESERVED>ISSUED",
        "PARTIALLY_ISSUED>ISSUED",
        "RESERVED>RELEASED",
        "PARTIALLY_ISSUED>CLOSED",
    ),
    "warehouse_cycle_count": (
        ">OPEN",
        "OPEN>SUBMITTED",
        "OPEN>CANCELLED",
        "SUBMITTED>APPROVED",
        "SUBMITTED>REJECTED",
    ),
    "warehouse_source_snapshot": (">STAGED", "STAGED>ACCOUNTED", "STAGED>REJECTED", "ACCOUNTED>SUPERSEDED"),
    "warehouse_gap_case": (
        ">OPEN",
        "OPEN>REFERRED_TO_SUPPLY",
        "REFERRED_TO_SUPPLY>SUPPLY_ANNOUNCED",
        *(f"{s}>CLOSED" for s in _GAP_OPEN),
        *(f"{s}>CANCELLED" for s in _GAP_OPEN),
    ),
}

LOCATION: Final = _machine("warehouse_location", EDGES["warehouse_location"])
PROFILE: Final = _machine("integration_import_profile", EDGES["integration_import_profile"])
PROFILE_REVISION: Final = _machine(
    "integration_import_profile_revision", EDGES["integration_import_profile_revision"]
)
RECONCILIATION: Final = _machine("integration_reconciliation", EDGES["integration_reconciliation"])
FINDING: Final = _machine("integration_reconciliation_finding", EDGES["integration_reconciliation_finding"])
LOT: Final = _machine("warehouse_material_lot", EDGES["warehouse_material_lot"])
HOLD: Final = _machine("warehouse_quality_hold", EDGES["warehouse_quality_hold"])
SEPARATION: Final = _machine("warehouse_separation", EDGES["warehouse_separation"])
LINE: Final = _machine("warehouse_separation_line", EDGES["warehouse_separation_line"])
RESERVATION: Final = _machine("warehouse_reservation", EDGES["warehouse_reservation"])
COUNT: Final = _machine("warehouse_cycle_count", EDGES["warehouse_cycle_count"])
SNAPSHOT: Final = _machine("warehouse_source_snapshot", EDGES["warehouse_source_snapshot"])
GAP: Final = _machine("warehouse_gap_case", EDGES["warehouse_gap_case"])
