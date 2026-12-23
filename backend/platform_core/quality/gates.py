"""Rule gates of the PHASE_08 engine (08.3, independent part): one switch per open decision.

Every gate is CLOSED. The switch is :data:`APPROVED_GATES`, a read-only constant that changes only by a
reviewed commit (REV-0010: no environment or database toggle). It does not use the registry of
``engine/rules.py``, because that one knows only whole ``DEC-###`` ids: DEC-019 consists of questions that are
answered one by one, and the N8 proposals have no DEC id yet. An entry "DEC-019" there opens nothing here. At
integration the N8 keys are renamed to their DEC ids.

Open because decided by the employer (DEC-019, no gate): Q1 (same or higher grade is free, products), Q2 for
products (A+ > A > B > C), Q3 (a standard belongs to one customer, no fallback). Still open, not gated here
because no operation of this step applies them: Q4 (where the required grade is set), Q5 (which revision a
running order uses), Q7, N8-4, N8-5, N8-7, N8-9. N8-1 (roles) has no gate: nobody holds a quality permission.

:data:`IMPLEMENTED` says what the code behind a closed gate does. These are recommended options that the
employer has NOT approved; nothing there is a decision.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from .refusals import GATE_REASON, refuse

# gate id -> review reference. Empty: no open question has been answered.
APPROVED_GATES: Mapping[str, str] = MappingProxyType({})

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
        "DEC-019-Q6": (
            "(b): quality and commercial approve, the customer's consent file is attached for a lower grade, "
            "engineering is added for material and process; one person never counts in two capacities (open)"
        ),
        "N8-2": "(a): one severity per code, approved by a second person; no hold rule for critical defects",
        "N8-3": "(b): a factory table approved by a second person; no number is shipped",
        "N8-6": (
            "(a): at least one action, checker and verifier did not act themselves, evidence at closing, "
            "a failed action is answered by a new one, an impossible one is cancelled by a second person"
        ),
        "N8-8": "(a): one form for every kind; no effect on material lots (DEC-096)",
    }
)


def is_open(gate: str) -> bool:
    if gate not in GATE_REASON:
        raise ValueError(f"unknown gate {gate!r}")
    return gate in APPROVED_GATES


def require(gate: str, *, field: str = "") -> None:
    """409 RULE_NOT_APPROVED naming the decision while its gate is closed."""
    if not is_open(gate):
        refuse(GATE_REASON[gate], field=field)


def require_operation(operation: str) -> None:
    for gate in OPERATION_GATES.get(operation, ()):
        require(gate)


def require_condition(operation: str, condition: str, *, field: str = "") -> None:
    require(CONDITIONAL_GATES[operation, condition], field=field)
