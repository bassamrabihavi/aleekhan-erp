"""PHASE_05 state machines (STATE_TRANSITIONS section 8). The edges equal the 0047 DB lifecycle guards
(``LIFECYCLES``; asserted by ``test_phase05_engine_pure.py``) - the engine refuses first with a stable reason,
the database refuses anything the engine missed."""

from __future__ import annotations

from typing import Final

from platform_core.engine.state import StateMachine


def _machine(name: str, edges: tuple[str, ...]) -> StateMachine:
    states: set[str] = set()
    transitions: dict[str, set[str]] = {}
    for e in edges:
        src, dst = e.split(">")
        states.add(dst)
        if src:
            states.add(src)
            transitions.setdefault(src, set()).add(dst)
    return StateMachine(
        name=name,
        states=frozenset(states),
        transitions={k: frozenset(v) for k, v in transitions.items()},
    )


_REV = ("DRAFT>SUBMITTED", "SUBMITTED>APPROVED", "SUBMITTED>REJECTED", "APPROVED>SUPERSEDED")
PROGRAM_VERSION: Final = _machine("program_version", (">DRAFT", *_REV, "APPROVED>CLOSED"))
CALENDAR_REVISION: Final = _machine("calendar_revision", (">DRAFT", *_REV))
SCENARIO: Final = _machine("capacity_scenario", (">DRAFT", "DRAFT>ARCHIVED"))
RUN: Final = _machine(
    "scenario_run",
    (
        ">QUEUED",
        "QUEUED>RUNNING",
        "QUEUED>CANCELLED",
        "QUEUED>FAILED",
        "RUNNING>CANCEL_REQUESTED",
        "RUNNING>SUCCEEDED",
        "RUNNING>FAILED",
        "CANCEL_REQUESTED>CANCELLED",
        "CANCEL_REQUESTED>FAILED",
    ),
)
RUN_APPROVAL: Final = _machine("scenario_run_approval", (">NONE", "NONE>APPROVED", "NONE>REJECTED"))
TRANSFER: Final = _machine(
    "resource_transfer", (">PROPOSED", "PROPOSED>APPROVED", "PROPOSED>REJECTED", "PROPOSED>REMOVED")
)
ESTIMATE: Final = _machine("planning_estimate", (">PROPOSED", "PROPOSED>APPROVED", "PROPOSED>REJECTED"))
SCHEDULE: Final = _machine("schedule_version", (">COMMITTED", "COMMITTED>SUPERSEDED"))
_C = ("ON_TRACK", "AT_RISK", "LATE")
COMMITMENT: Final = _machine(
    "commitment",
    (
        *(f">{s}" for s in _C),
        *(f"{a}>{b}" for a in _C for b in _C if a != b),
        *(f"{a}>SUPERSEDED" for a in _C),
    ),
)
FASTTRACK: Final = _machine(
    "fasttrack_request",
    (
        ">REQUESTED",
        "REQUESTED>APPROVED",
        "REQUESTED>REJECTED",
        "REQUESTED>WITHDRAWN",
        "APPROVED>EXPIRED",
    ),
)

# table, column -> machine (the subset of 0047 LIFECYCLES the engine drives)
BY_TABLE: Final = {
    ("planning_program_version", "status"): PROGRAM_VERSION,
    ("resource_calendar_revision", "status"): CALENDAR_REVISION,
    ("planning_capacity_scenario", "status"): SCENARIO,
    ("planning_scenario_run", "state"): RUN,
    ("planning_scenario_run", "approval_status"): RUN_APPROVAL,
    ("planning_resource_transfer", "status"): TRANSFER,
    ("planning_estimate", "status"): ESTIMATE,
    ("planning_schedule_version", "status"): SCHEDULE,
    ("planning_commitment", "status"): COMMITMENT,
    ("planning_fasttrack_request", "status"): FASTTRACK,
}
