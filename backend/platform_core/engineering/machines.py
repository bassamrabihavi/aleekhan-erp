"""PHASE_03 state machines of the engine (03.3), STATE_TRANSITIONS section 6 as decided on 2026-12-07.

Every machine lists exactly the edges of the 03.2 DB guard (migration 0031 ``LIFECYCLES``; test
``test_phase03_engine_machines.py`` proves the two are identical), so the engine refuses a transition with the
stable 409 ``STATE_TRANSITION_NOT_ALLOWED`` before the database would refuse it. Initial states are listed
separately (``INITIAL``). Rules that are decided but locked (package release, DEC-063) are refused by the
use case
with ``RULE_NOT_APPROVED`` even though the edge exists in the graph.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Final

from platform_core.engine.state import StateMachine


def _machine(name: str, edges: Iterable[str]) -> tuple[StateMachine, frozenset[str]]:
    """``edges`` in the 0031 notation: ``"A>B"`` = allowed transition, ``">A"`` = allowed initial state."""
    transitions: dict[str, set[str]] = {}
    initial: set[str] = set()
    states: set[str] = set()
    for edge in edges:
        src, dst = edge.split(">")
        states.add(dst)
        if src:
            states.add(src)
            transitions.setdefault(src, set()).add(dst)
        else:
            initial.add(dst)
    machine = StateMachine(
        name=name,
        states=frozenset(states),
        transitions={k: frozenset(v) for k, v in transitions.items()},
    )
    return machine, frozenset(initial)


_REV = (">DRAFT", "DRAFT>SUBMITTED", "SUBMITTED>APPROVED", "SUBMITTED>REJECTED", "APPROVED>SUPERSEDED")
_TOOL = (
    ">DRAFT",
    "DRAFT>ACTIVE",
    "DRAFT>RETIRED",
    "ACTIVE>REVIEW_REQUIRED",
    "REVIEW_REQUIRED>ACTIVE",
    "ACTIVE>RETIRED",
    "REVIEW_REQUIRED>RETIRED",
)
# (table, column) -> edges; the keys are the 0031 LIFECYCLES keys
EDGES: Final[Mapping[tuple[str, str], tuple[str, ...]]] = MappingProxyType(
    {
        ("engineering_dxf_artifact", "status"): (
            ">REGISTERED",
            "REGISTERED>CURRENT_APPROVED",
            "REGISTERED>REJECTED",
            "CURRENT_APPROVED>SUPERSEDED",
        ),
        ("engineering_dxf_extraction_run", "state"): (
            ">QUEUED",
            "QUEUED>RUNNING",
            "QUEUED>FAILED",
            "QUEUED>CANCELLED",
            "RUNNING>SUCCEEDED",
            "RUNNING>FAILED",
            "RUNNING>CANCELLED",
        ),
        ("engineering_die_candidate", "status"): (
            ">EXTRACTED",
            "EXTRACTED>REJECTED",
            "EXTRACTED>NEEDS_INFO",
            "EXTRACTED>TRIAGED",
            "NEEDS_INFO>REJECTED",
            "NEEDS_INFO>TRIAGED",
            "TRIAGED>LINKED_TO_TRACKER",
            "LINKED_TO_TRACKER>CODE_PENDING",
            "CODE_PENDING>ERP_MATCHED",
            "ERP_MATCHED>ENGINEERING_APPROVED",
            "ENGINEERING_APPROVED>TOOL_READY",
        ),
        ("engineering_die", "status"): (
            ">DRAFT",
            ">ACTIVE",
            ">DISPUTED",
            "DRAFT>ACTIVE",
            "DRAFT>RETIRED",
            "ACTIVE>RETIRED",
            "DISPUTED>ACTIVE",
            "DISPUTED>RETIRED",
        ),
        ("engineering_die_revision", "status"): _REV,
        ("engineering_cliche_revision", "status"): _REV,
        ("engineering_jig_revision", "status"): _REV,
        ("engineering_skiving_revision", "status"): _REV,
        ("engineering_cliche_revision", "customer_approval"): (
            ">NOT_REQUESTED",
            "NOT_REQUESTED>PENDING",
            "PENDING>APPROVED",
            "PENDING>REJECTED",
        ),
        ("engineering_die_compatibility", "status"): (
            ">PROPOSED",
            "PROPOSED>APPROVED",
            "PROPOSED>REJECTED",
            "PROPOSED>WITHDRAWN",
            "APPROVED>WITHDRAWN",
        ),
        ("engineering_die_code_rule_revision", "status"): (
            ">DRAFT",
            "DRAFT>ACTIVE",
            "DRAFT>RETIRED",
            "ACTIVE>RETIRED",
        ),
        ("engineering_die_code", "status"): (
            ">RESERVED",
            ">LEGACY",
            ">DISPUTED",
            "RESERVED>CONFIRMED",
            "RESERVED>CANCELLED",
            "LEGACY>DISPUTED",
            "DISPUTED>LEGACY",
        ),
        ("engineering_die_tracker_link", "status"): (
            ">SUGGESTED",
            "SUGGESTED>CONFIRMED",
            "SUGGESTED>REJECTED",
            "CONFIRMED>REVOKED",
        ),
        ("engineering_cliche", "status"): (
            ">IMPORTED_UNVERIFIED",
            ">DISPUTED",
            ">DRAFT",
            "IMPORTED_UNVERIFIED>DISPUTED",
            "IMPORTED_UNVERIFIED>ACTIVE",
            "IMPORTED_UNVERIFIED>RETIRED",
            "DISPUTED>IMPORTED_UNVERIFIED",
            "DISPUTED>ACTIVE",
            "DISPUTED>RETIRED",
            "DRAFT>ACTIVE",
            "DRAFT>RETIRED",
            "ACTIVE>RETIRED",
        ),
        ("engineering_cliche_conflict", "status"): (">OPEN", "OPEN>RESOLVED", "OPEN>DISMISSED"),
        ("engineering_jig", "status"): _TOOL,
        ("engineering_skiving_plan", "status"): _TOOL,
        ("engineering_change_request", "status"): (
            ">DRAFT",
            "DRAFT>SUBMITTED",
            "DRAFT>WITHDRAWN",
            "SUBMITTED>WITHDRAWN",
            "SUBMITTED>APPROVED",
            "SUBMITTED>REJECTED",
            "APPROVED>IMPLEMENTED",
        ),
        ("engineering_technical_package", "status"): (
            ">DRAFT",
            "DRAFT>UNDER_REVIEW",
            "UNDER_REVIEW>APPROVED",
            "UNDER_REVIEW>REJECTED",
            "APPROVED>RELEASED",  # in the graph, refused by the use case + DB until PHASE_04 (DEC-063)
            "RELEASED>SUPERSEDED",
        ),
        ("engineering_tool_fabrication_request", "status"): (
            ">NEED_DRAFT",
            "NEED_DRAFT>NEED_APPROVED",
            "NEED_APPROVED>IN_SUPPLY",
            "IN_SUPPLY>IN_FABRICATION",
            "IN_FABRICATION>READY_ANNOUNCED",
            "IN_FABRICATION>PARTIALLY_RECEIVED",
            "IN_FABRICATION>RECEIVED",
            "READY_ANNOUNCED>PARTIALLY_RECEIVED",
            "READY_ANNOUNCED>RECEIVED",
            "PARTIALLY_RECEIVED>RECEIVED",
            "RECEIVED>READY_FOR_USE",
            "NEED_DRAFT>CANCELLED",
            "NEED_APPROVED>CANCELLED",
            "IN_SUPPLY>CANCELLED",
            "IN_FABRICATION>CANCELLED",
            "READY_ANNOUNCED>CANCELLED",
        ),
        ("toolroom_location", "status"): (">ACTIVE", "ACTIVE>INACTIVE", "INACTIVE>ACTIVE"),
        ("toolroom_tool_instance", "condition"): (
            ">AVAILABLE",
            ">QUARANTINED",
            "QUARANTINED>AVAILABLE",
            "QUARANTINED>UNDER_REPAIR",
            "QUARANTINED>SCRAPPED",
            "QUARANTINED>MISSING",
            "AVAILABLE>ISSUED",
            "AVAILABLE>UNDER_REPAIR",
            "AVAILABLE>MISSING",
            "AVAILABLE>SCRAPPED",
            "ISSUED>AVAILABLE",
            "ISSUED>UNDER_REPAIR",
            "ISSUED>MISSING",
            "UNDER_REPAIR>AVAILABLE",
            "UNDER_REPAIR>SCRAPPED",
            "UNDER_REPAIR>MISSING",
            "MISSING>AVAILABLE",
            "MISSING>UNDER_REPAIR",
            "MISSING>SCRAPPED",
        ),
    }
)

_BUILT = {key: _machine(f"{key[0]}.{key[1]}", edges) for key, edges in EDGES.items()}
MACHINES: Final[Mapping[tuple[str, str], StateMachine]] = MappingProxyType(
    {k: v[0] for k, v in _BUILT.items()}
)
INITIAL: Final[Mapping[tuple[str, str], frozenset[str]]] = MappingProxyType(
    {k: v[1] for k, v in _BUILT.items()}
)

DXF: Final = MACHINES[("engineering_dxf_artifact", "status")]
RUN: Final = MACHINES[("engineering_dxf_extraction_run", "state")]
CANDIDATE: Final = MACHINES[("engineering_die_candidate", "status")]
DIE: Final = MACHINES[("engineering_die", "status")]
REVISION: Final = MACHINES[("engineering_die_revision", "status")]  # same graph for the four tool kinds
CUSTOMER_APPROVAL: Final = MACHINES[("engineering_cliche_revision", "customer_approval")]
COMPATIBILITY: Final = MACHINES[("engineering_die_compatibility", "status")]
DIE_RULE: Final = MACHINES[("engineering_die_code_rule_revision", "status")]
DIE_CODE: Final = MACHINES[("engineering_die_code", "status")]
TRACKER_LINK: Final = MACHINES[("engineering_die_tracker_link", "status")]
CLICHE: Final = MACHINES[("engineering_cliche", "status")]
CLICHE_CONFLICT: Final = MACHINES[("engineering_cliche_conflict", "status")]
JIG: Final = MACHINES[("engineering_jig", "status")]
SKIVING_PLAN: Final = MACHINES[("engineering_skiving_plan", "status")]
CHANGE: Final = MACHINES[("engineering_change_request", "status")]
PACKAGE: Final = MACHINES[("engineering_technical_package", "status")]
FABRICATION: Final = MACHINES[("engineering_tool_fabrication_request", "status")]
INSTANCE: Final = MACHINES[("toolroom_tool_instance", "condition")]
