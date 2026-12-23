"""Rule gates of the PHASE_11 engine, part A: one switch for every operation that waits for a decision.

Same idea as ``warehouse/gates.py``: the switch is the reviewed registry of ``engine/rules.py``; there is no
environment or database toggle. Two kinds of reference:

* ``DEC-###``  a logged decision. Its gate is open when the decision is in the registry.
* ``N11-x``    a proposal of ``docs/discovery/PHASE_11_DECISION_INPUTS.md`` that has **no decision number
  yet**. :data:`PROPOSAL_DECISION` maps it to its number once the log has one; until then the gate is closed
  and answers ``RULE_NOT_APPROVED`` with ``errors[] = {"field": "pending_proposal", "code": "N11-x"}`` and no
  ``decision_id``. Opening = two reviewed lines: the number here, the decision in the registry.

What is behind the gates is the *recommended* option of each proposal (:data:`IMPLEMENTED_OPTION`); nothing
here is a decision. DEC-111 (employer, 2026-12-22: a rule is approved and published by a second person or the
owner, never by an author) is answered. Its line is still missing in the registry, because the registry takes
a decision only together with a reviewed implementation: it is added after the review of this step.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Final

from platform_core.engine import rules

from .refusals import R11, ProposalNotDecided, refuse

PROPOSAL_DECISION: Final[Mapping[str, str | None]] = MappingProxyType(
    {
        "N11-1": None,  # who may do what (the approver of rules is DEC-111)
        "N11-2": None,  # what the registry covers and how scopes rank
        "N11-3": None,  # the open rest: is one person enough for a rollback
        "N11-4": None,  # dynamic fields and form layouts
    }
)
OPERATION_GATES: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "createRule": ("N11-2",),
        "approveRuleRevision": ("DEC-111",),
        "rejectRuleRevision": ("DEC-111",),
        "publishRuleRevision": ("DEC-111",),
        "rollbackRule": ("DEC-111", "N11-3"),
        "publishDynamicField": ("N11-4",),
        "retireDynamicField": ("N11-4",),
        "approveFormLayoutRevision": ("N11-4",),
        "rejectFormLayoutRevision": ("N11-4",),
        "publishFormLayoutRevision": ("N11-4",),
        "rollbackFormLayout": ("N11-4",),
        "updateDynamicFieldValues": ("N11-4",),
    }
)
CONDITIONAL_GATES: Final[Mapping[str, str]] = MappingProxyType(
    {
        # two scopes of one rule fit the same record: which one wins is a business rule
        "scope_precedence": "N11-2",
        # no permission exists to change a serial, so nobody can be asked for it
        "serial_values": "N11-1",
    }
)
IMPLEMENTED_OPTION: Final[Mapping[str, str]] = MappingProxyType(
    {
        "N11-2": "(a) catalogue, module rules read-only; style > product > line > unit > factory",
        "N11-3": "(a) one authorised person who wrote none of it, MFA, reason; (b) by ROLLBACK_NEEDS_REVIEW",
        "N11-4": "(a) five forms, second person approves, mandatory only for new records, no S3 field",
    }
)
# N11-3 (b): the restored revision goes to IN_REVIEW and a second person decides it. One reviewed line.
ROLLBACK_NEEDS_REVIEW: Final[bool] = False


def _decision(ref: str) -> str | None:
    return ref if ref.startswith("DEC-") else PROPOSAL_DECISION[ref]


def is_open(ref: str) -> bool:
    decision_id = _decision(ref)
    return decision_id is not None and rules.is_rule_approved(decision_id)


def closed(operation: str) -> list[str]:
    return [ref for ref in OPERATION_GATES[operation] if not is_open(ref)]


def require(refs: Iterable[str]) -> None:
    for ref in refs:
        if is_open(ref):
            continue
        decision_id = _decision(ref)
        if decision_id is None:
            raise ProposalNotDecided(ref)
        refuse(
            R11.GOVERNANCE_NOT_OPEN,
            detail=f"blocked until {decision_id} is in the reviewed registry",
            decision_id=decision_id,
        )


def require_operation(operation: str) -> None:
    require(OPERATION_GATES[operation])


def require_condition(condition: str) -> None:
    require((CONDITIONAL_GATES[condition],))
