"""Rule gates of the PHASE_08 engine (08.3, independent part): one switch per open decision.

A gate is closed unless the employer decided it. The switch is :data:`APPROVED_GATES`, a read-only
constant that changes only by a reviewed commit (REV-0010: no environment or database toggle). It does not
use the registry of ``engine/rules.py``, because that one knows only whole ``DEC-###`` ids: DEC-019
consists of questions that are answered one by one, and the undecided N8 proposals have no DEC id. An entry
"DEC-019" there opens nothing here. The keys keep the N8 names (N8-3 is DEC-145, N8-6 is DEC-147,
N8-5 is DEC-150, N8-2 is DEC-149, N8-4 is DEC-151).

Open because decided by the employer (DEC-019, no gate): Q1 (same or higher grade is free, products), Q2 for
products (A+ > A > B > C), Q3 (a standard belongs to one customer, no fallback). Q6 (who approves a permit for
a lower grade), N8-3 (sampling), N8-4 (inspection of a lot before its release), N8-5 (hand-over with
production), N8-6 (closing a case) and N8-2 (defect list) had a gate and are decided too: see
:data:`APPROVED_GATES`.
Still open: Q4 (where the required grade is set), Q5 (which revision a running order uses), Q7, N8-7 (effect
of an invalid calibration), N8-9. They have no gate here because no command applies them: the standard of an
inspection is named by the person who starts it and never chosen by the system, and a calibration state is
recorded and decides nothing.
N8-1 (roles) is decided and has no gate: the matrix migration gives the rights, and a right opens no gate.

:data:`IMPLEMENTED` says what the code behind a closed gate does. These are recommended options that the
employer has NOT approved; nothing there is a decision.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from .refusals import GATE_REASON, refuse

# gate id -> the decision that opened it
APPROVED_GATES: Mapping[str, str] = MappingProxyType(
    {
        "DEC-019-Q6": (
            "employer card, 2026-12-23 04:34 UTC: a permit for a lower grade needs the quality manager and "
            "the commercial manager, two different people, and the written consent of the customer. The "
            "longest window of a permit is not decided. Other kinds of permit stay closed (N8-8)"
        ),
        "N8-3": (
            "employer card, 2026-12-23 06:31 UTC (DEC-145): every product is inspected until a "
            "sampling table of the factory is registered and approved. So a second person may approve "
            "a table; without an approved one the inspected quantity is the submitted quantity "
            "(``pure.least_inspected``). No table and no number is shipped"
        ),
        "N8-6": (
            "employer card, 2026-12-23 10:32 UTC (DEC-147): a case closes only when at least one "
            "corrective action was done and the quality manager, who is not the person who carried it out, "
            "verifies its effect with evidence. Nobody who worked on the case checks, verifies or closes it "
            "(REV-1281). Not decided: the number format (INTERIM), a waiting period before the check (none "
            "is enforced), who decides when the quality manager worked on the case himself (refused)"
        ),
        "N8-2": (
            "DEC-149 APPROVED, option a: message of the employer, 2026-12-24 08:23 UTC that "
            "what went ahead provisionally is approved: a fixed list of defects, each with one severity, "
            "approved by the quality manager; a critical defect always holds the work "
            "(``pure.critical_refusal``). No code is shipped"
        ),
        "N8-4": (
            "employer card, 2026-12-24 08:13 UTC (DEC-151 APPROVED, option a): every material needs a "
            "recorded inspection before it is released from the quarantine. He may exempt material groups "
            "later: there is no list and no switch for it. Interim rules of this step: integration notes, "
            "section 34. No grade: the list of material grades is open (DEC-019 Q2)"
        ),
        "N8-5": (
            "employer card, 2026-12-24 04:36 UTC (DEC-150 APPROVED, option a): production submits a "
            "counted quantity; quality divides it into released, rework, held and scrap, never more than was "
            "submitted; every reworked piece is inspected again under a new number. Interim rules of this "
            "step that the card does not name are listed in the integration notes (section 25)"
        ),
    }
)
# NOT approved: a recommended option applies because no answer came in time (DEC-068). None at present.
PROVISIONAL_GATES: Mapping[str, str] = MappingProxyType({})

# operation (contract operationId) -> the gates that close it as a whole
OPERATION_GATES: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "approveDefectCode": ("N8-2",),
        "approveSamplePlanRevision": ("N8-3",),
        "approveNcrAction": ("N8-6",),
        "verifyNcr": ("N8-6",),
        "closeNcr": ("N8-6",),
        "cancelApprovedCapaAction": ("N8-6",),
        "recordCapaEffectiveness": ("N8-6",),
        "approveDeviationPermit": ("DEC-019-Q6",),
        "startIncomingInspection": ("N8-4",),
        "decideIncomingInspection": ("N8-4",),
        "startProductInspection": ("N8-5",),
        "decideQcDisposition": ("N8-5",),
        "reverseQcDisposition": ("N8-5",),
        "withdrawReleaseRecord": ("N8-5",),
        "correctReleaseRecord": ("N8-5",),
        "releaseProductHold": ("N8-5",),
        "startReturnInspection": ("N8-5",),
        "decideReturnDisposition": ("N8-5",),
        "decideBlockedGoods": ("N8-5",),
        "endBlockedGoodsDisposition": ("N8-5",),
    }
)
# (operation, condition of the record) -> gate; checked after the record is read, before anything is written
CONDITIONAL_GATES: Final[Mapping[tuple[str, str], str]] = MappingProxyType(
    {
        ("approveQualityGrade", "material_grade"): "DEC-019-Q2-MATERIAL",
        ("approveDeviationPermit", "kind_not_grade"): "N8-8",
    }
)
IMPLEMENTED_LABEL: Final = "recommended option, built behind its closed gate; NOT approved by the employer"
IMPLEMENTED: Final[Mapping[str, str]] = MappingProxyType(
    {
        "DEC-019-Q2-MATERIAL": "a material grade is approved by a second person, without a rank; no list",
        "N8-8": (
            "(a): one form for every kind; quality and commercial approve, engineering is added for material "
            "and process; one person never counts in two capacities; no effect on material lots (DEC-096)"
        ),
    }
)


def is_open(gate: str) -> bool:
    if gate not in GATE_REASON:
        raise ValueError(f"unknown gate {gate!r}")
    return gate in APPROVED_GATES or gate in PROVISIONAL_GATES


def require(gate: str, *, field: str = "") -> None:
    """409 RULE_NOT_APPROVED naming the decision while its gate is closed."""
    if not is_open(gate):
        refuse(GATE_REASON[gate], field=field)


def require_operation(operation: str) -> None:
    for gate in OPERATION_GATES.get(operation, ()):
        require(gate)


def require_condition(operation: str, condition: str, *, field: str = "") -> None:
    require(CONDITIONAL_GATES[operation, condition], field=field)
