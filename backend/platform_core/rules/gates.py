"""Rule gates of the PHASE_11 engine: one switch for every operation that waits for a decision.

Same idea as ``warehouse/gates.py``: the switch is the reviewed registry of ``engine/rules.py``; there is no
environment or database toggle. Two kinds of reference:

* ``DEC-###``  a logged decision. Its gate is open when the decision is in the registry.
* ``N11-x``    a proposal of ``docs/discovery/PHASE_11_DECISION_INPUTS.md``. :data:`PROPOSAL_DECISION` maps
  it to its number of the decision log; a closed gate then answers ``RULE_NOT_APPROVED`` with that
  ``decision_id``.
  A proposal without a number answers without ``decision_id`` and with
  ``errors[] = {"field": "pending_proposal", "code": ...}`` (today only
  ``PHASE_06_GATE``). Opening = one reviewed line in the registry.

What is behind the gates is the *recommended* option of each proposal (:data:`IMPLEMENTED_OPTION`); nothing
here is a decision. DEC-111 (employer, 2026-12-22: a rule is approved and published by a second person or the
owner, never by an author) and DEC-110 (which data the assistant may send) are in the registry since the
reviews of 11.3, DEC-137 (texts are kept 90 days, read by their user only) and DEC-136 (fields and layouts)
since 11.4.
DEC-135 (two people put a version back or retire a field) is open since 11.6, first as a default of
DEC-068; APPROVED by the employer on 2026-12-24 08:23 UTC.
DEC-144 (the more specific scope of a rule wins) is open since 2026-12-24 14:44 UTC, first as a default of
DEC-068; APPROVED by the employer on 2026-12-27 05:09 UTC.
DEC-139 (failed jobs and events on the web) is open since 2026-12-28, first as a default of DEC-068;
APPROVED by the employer on 2026-12-30 13:17 UTC.
DEC-138 (a suggestion is a note with a link) is open since 2026-12-30: APPROVED by the employer, 16:14 UTC.
DEC-024 (force stop) is answered with no (employer, 2026-12-30 16:15 UTC: safe stop only). It has no gate and
no line in the registry: there is nothing behind it that could be opened (``jobs.service.force_kill``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.engine import rules

from .refusals import R11, ProposalNotDecided, refuse

PROPOSAL_DECISION: Final[Mapping[str, str | None]] = MappingProxyType(
    {
        "N11-1": "DEC-134",  # who may do what (the approver of rules is DEC-111)
        "N11-2": "DEC-133",  # what page 47 covers: APPROVED (a). Not which scope wins: that is N11-12
        "N11-3": "DEC-135",  # two people for a rollback or a retirement: APPROVED (REV-1175)
        "N11-4": "DEC-136",  # dynamic fields and form layouts: APPROVED (a)
        "N11-6": "DEC-137",  # how long questions and answers are kept, and who reads them
        "N11-7": "DEC-138",  # suggestions of the assistant: APPROVED (a)
        "N11-8": "DEC-139",  # retry and dead letters on the web: APPROVED (a)
        "N11-9": "DEC-140",  # provider, account, terms and cost ceiling of the assistant
        "N11-10": "DEC-141",  # more data for the cloud service (capacity, downtime, GAP, production)
        "N11-11": "DEC-142",  # how long health samples are kept (they block the rollback of 1103)
        "N11-12": "DEC-144",  # two scopes of one rule fit: the more specific one wins: APPROVED (a)
        # no number: a condition, not a decision of the log
        "PHASE_06_GATE": None,  # the stock tool of the assistant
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
        "retireDynamicField": ("N11-4", "N11-3"),  # the request; the next two are its decision
        "approveDynamicFieldRetirement": ("N11-4", "N11-3"),
        "rejectDynamicFieldRetirement": ("N11-4", "N11-3"),
        "approveFormLayoutRevision": ("N11-4",),
        "rejectFormLayoutRevision": ("N11-4",),
        "publishFormLayoutRevision": ("N11-4",),
        "rollbackFormLayout": ("N11-4", "N11-3"),
        "updateDynamicFieldValues": ("N11-4",),
        "retryJob": ("N11-8",),
        "replayDeadLetter": ("N11-8",),
        "discardDeadLetter": ("N11-8",),
        "sampleHealth": ("N11-11",),
        "createAiConversation": ("N11-6", "N11-9"),
        "askAiQuestion": ("N11-6", "N11-9"),
        "confirmAiQuestion": ("N11-6", "N11-9"),
        "createAiActionProposal": ("N11-7",),
        # N11-6 too: the database refuses ON without a retention decision
        "enableAiGateway": ("N11-9", "N11-6"),
        "setAiBudget": ("N11-9",),
        "approveAiToolPermission": ("DEC-110",),
    }
)
CONDITIONAL_GATES: Final[Mapping[str, str]] = MappingProxyType(
    {
        # two scopes of one rule fit the same record: which one wins is a business rule
        "scope_precedence": "N11-12",
        # no permission exists to change a serial, so nobody can be asked for it
        "serial_values": "N11-1",
    }
)
IMPLEMENTED_OPTION: Final[Mapping[str, str]] = MappingProxyType(
    {
        "N11-2": "(a) catalogue of all rules, module rules read-only, new rules in the registry",
        "N11-3": "(b) two people: never who asked or an author, the owner included",
        "N11-4": "(a) five forms, second person approves, mandatory only for new records, no S3 field",
        "N11-6": "(a) encrypted, read by its user only, deleted after the period (90 days, ai/policy.py)",
        "N11-7": "(a) a note with a link to a page of ai/pages.py; nothing executes it",
        "N11-12": "(a) the more specific scope wins: style > product > line > unit > factory",
        "N11-8": "(a) replay and retry owner / IT, discard owner; housekeeping jobs only is our reading",
    }
)
# N11-3 (b), DEC-135 APPROVED. True: a restored rule or layout goes to IN_REVIEW and a second
# person decides it. The database demands the same (1104); docs/engine/PHASE_11_ENGINE.md section 12 says
# how to go back to one person.
ROLLBACK_NEEDS_REVIEW: Final[bool] = True
# The same for the retirement of a dynamic field. False: the request is approved at once by who makes it.
RETIREMENT_NEEDS_REVIEW: Final[bool] = True


def decision_of(ref: str) -> str | None:
    """The logged number behind a reference, or ``None`` while there is none."""
    return ref if ref.startswith("DEC-") else PROPOSAL_DECISION[ref]


def is_open(ref: str) -> bool:
    decision_id = decision_of(ref)
    return decision_id is not None and rules.is_rule_approved(decision_id)


def closed(operation: str) -> list[str]:
    return [ref for ref in OPERATION_GATES[operation] if not is_open(ref)]


def refuse_ref(ref: str, detail: str = "") -> NoReturn:
    """The refusal that names what is missing: the number, or the proposal while it has none."""
    decision_id = decision_of(ref)
    if decision_id is None:
        raise ProposalNotDecided(ref, detail)
    refuse(
        R11.GOVERNANCE_NOT_OPEN,
        detail=detail or f"blocked until {decision_id} is in the reviewed registry",
        decision_id=decision_id,
    )


def require(refs: Iterable[str]) -> None:
    for ref in refs:
        if not is_open(ref):
            refuse_ref(ref)


def require_operation(operation: str) -> None:
    require(OPERATION_GATES[operation])


def require_condition(condition: str) -> None:
    require((CONDITIONAL_GATES[condition],))
