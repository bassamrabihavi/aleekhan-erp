"""State machines of PHASE_07 (discovery section 8). 07.2 takes its lifecycle guards from :data:`EDGES`; a
test then compares both. The batch and order states are derived from quantities (``status``); their edges
list every change that a single action can cause."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from types import MappingProxyType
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


def _all(sources: Iterable[str], targets: Iterable[str]) -> tuple[str, ...]:
    targets = tuple(targets)
    edges = (f"{a}>{b}" for a in sources for b in targets if a != b)
    return tuple(e for e in edges if e not in _NEVER)


# received goods come back first, then the units; accepted material stays accepted
_NEVER: Final = frozenset({"FG_RECEIVED>SCRAPPED", "SCRAPPED>FG_RECEIVED", "MATERIAL_READY>PLANNED"})
_EARLY = ("PLANNED", "MATERIAL_READY", "CUTTING")
_WORK = ("WORK_IN_PROGRESS", "QC_PENDING", "QC_RELEASED", "REWORK", "HOLD", "FG_RECEIVED", "SCRAPPED")
EDGES: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "production_work_order": (
            ">DRAFT",
            "DRAFT>RELEASED",
            "DRAFT>CANCELLED",  # a released order: only after DEC-123, not built
            "RELEASED>IN_PROGRESS",
            "RELEASED>COMPLETED",  # the first posting scraps the only units there are
            "RELEASED>ON_HOLD",
            "IN_PROGRESS>ON_HOLD",
            "ON_HOLD>RELEASED",
            "ON_HOLD>IN_PROGRESS",
            "ON_HOLD>COMPLETED",  # running work was finished during the hold
            "IN_PROGRESS>COMPLETED",
            "COMPLETED>IN_PROGRESS",
            "COMPLETED>CLOSED",
            "CLOSED>COMPLETED",  # reversed finished-goods receipt
        ),
        "production_work_batch": (
            ">PLANNED",
            ">REWORK",  # RETURNED_GOODS
            ">SCRAPPED",  # RETURNED_GOODS, scrap outcome
            *_all(
                ("",), ("MATERIAL_READY", "CUTTING", "WORK_IN_PROGRESS")
            ),  # a split takes its progress along
            *_all(_EARLY, (*_EARLY, "WORK_IN_PROGRESS", "SCRAPPED")),  # back only by an undo or a merge
            *_all(_WORK, _WORK),
            *_all(("WORK_IN_PROGRESS", "SCRAPPED"), _EARLY),
            *_all((*_EARLY, "WORK_IN_PROGRESS", "SCRAPPED"), ("MERGED",)),
            *_all(("PLANNED", "MATERIAL_READY"), ("CANCELLED",)),
        ),
        "production_batch_operation": (
            ">OPEN",
            "OPEN>IN_PROGRESS",
            "IN_PROGRESS>OPEN",  # its only entry was reversed
            "IN_PROGRESS>DONE",
            "DONE>IN_PROGRESS",
            "OPEN>SKIPPED",
            "SKIPPED>OPEN",
        ),
        "production_activity": (
            ">RUNNING",
            "RUNNING>PAUSED",
            "PAUSED>RUNNING",
            "RUNNING>CLOSED",
            "PAUSED>CLOSED",
        ),
        "production_rework_order": (
            ">OPEN",
            "OPEN>IN_PROGRESS",
            "OPEN>DONE",
            "IN_PROGRESS>DONE",
            "DONE>IN_PROGRESS",  # its return or scrap was reversed
            "OPEN>CANCELLED",
        ),
        "production_line_split_request": (
            ">REQUESTED",
            "REQUESTED>APPROVED",
            "REQUESTED>REJECTED",
            "REQUESTED>WITHDRAWN",
        ),
        "production_replacement_request": (
            ">REQUESTED",
            "REQUESTED>APPROVED",
            "REQUESTED>REJECTED",
            "APPROVED>CANCELLED",
        ),
        "production_batch_transfer": (
            ">PROPOSED",
            "PROPOSED>ACCEPTED",
            "PROPOSED>DISPUTED",
            "PROPOSED>WITHDRAWN",
            "ACCEPTED>SENT_BACK",
        ),
        "production_material_receipt": (
            ">PENDING",
            "PENDING>ACCEPTED",
            "PENDING>DISPUTED",
            # a corrected count
            "ACCEPTED>DISPUTED",
            "DISPUTED>ACCEPTED",
        ),
        "production_material_return_request": (">OPEN", "OPEN>POSTED", "OPEN>CANCELLED"),
        "production_shift_instance": (
            ">OPEN",
            "OPEN>HANDOVER_PENDING",
            "HANDOVER_PENDING>CLOSED",
            "OPEN>WITHDRAWN",
        ),
        "production_shift_handover": (">SUBMITTED", "SUBMITTED>ACCEPTED", "SUBMITTED>DISPUTED"),
        "production_downtime": (">OPEN", "OPEN>RESOLVED", "OPEN>CANCELLED", "RESOLVED>VOIDED"),
        "production_reason_code": (">PROPOSED", "PROPOSED>ACTIVE", "ACTIVE>RETIRED"),
        "production_offline_conflict": (">OPEN", "OPEN>APPLIED", "OPEN>DISCARDED"),
        "maintenance_order": (">OPEN", "OPEN>DONE", "OPEN>CANCELLED"),
    }
)
MACHINES: Final[Mapping[str, StateMachine]] = MappingProxyType(
    {name: _machine(name, edges) for name, edges in EDGES.items()}
)
