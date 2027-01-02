"""Business-rule gate: unknown or unapproved rules are blocked (handoff AGENTS / PHASE_00 Gate).

Every code path that applies a business rule depending on an owner decision (``DEC-###``) must call
:func:`require_approved_rule` first. Until the decision is APPROVED *and* its implementation is reviewed, the
call raises :class:`RuleNotApproved` (HTTP 409, ``code=RULE_NOT_APPROVED``, ``decision_id``).

The registry of approved rule decisions is deliberately an in-code constant, not a setting or a DB row: it can
only change through a reviewed commit (no environment toggle can unlock a rule). In PHASE_00 it is empty:
code/die/stock and all other business rules are locked (PHASE_00 Gate). From PHASE_06 / 06.4 a decision
applied as ``PROVISIONAL (DEC-068 default)`` in ``control/decisions/DECISION_LOG.md`` may be opened here
as well (the employer's 2-hour default rule; listed in every report and Gate packet, reversible, a later
answer wins). Open so far, APPROVED by the employer: DEC-015 (a), DEC-016 (c), DEC-095 (c),
DEC-097 (a) and (06.8 final wiring, cards of 2026-12-24 ~04:35 UTC) DEC-096 (a), DEC-098 (a), DEC-017 (b),
DEC-101 (a) and DEC-106 (a) - every PHASE_06 P0 decision; DEC-011 (the time-study method sheet signed by
Engineering and Production, 2026-12-24 11:33 UTC) opens standard / policy approval and publication; from
PHASE_11 DEC-110 (what the assistant may
send), DEC-111 (who approves and publishes a rule), DEC-133 (what page 47 covers), DEC-136 (dynamic fields and
form layouts), DEC-137 (how long the texts of the assistant are kept), DEC-135 (two people for a rollback
and for the retirement of a field; default since 2026-12-24, confirmed the same day), DEC-144 (which scope
of a rule wins; default since 2026-12-24, confirmed 2026-12-27) and DEC-139 (failed jobs and events on the
web; default since 2026-12-28, confirmed 2026-12-30).
Governance decisions approved in ``control/`` (e.g. DEC-045 about the backup drill) are not business
rules and do not belong here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import wraps
from types import MappingProxyType
from typing import Final, ParamSpec, TypeVar

from .errors import DECISION_ID_RE, RuleNotApproved

# decision_id -> short note (commit / review reference). Add an entry only together with the implementation
# of that rule and its golden tests (golden test ``test_no_business_rule_approved_in_phase_00`` guards it).
# Read-only view (REV-0010): runtime code cannot insert an entry and unlock a rule; the private dict below is
# the only source and is edited in reviewed commits only.
_APPROVED_RULE_DECISIONS: Final[dict[str, str]] = {
    # PHASE_06 / 06.4: DEC-015 (a) "meaning of stock" opened as PROVISIONAL (DEC-068 default, 2026-12-22
    # 12:31 UTC); 06.8: APPROVED option (a) by the employer (card 2026-12-23 10:32 UTC,
    # control/decisions/DECISION_LOG.md), confirming the default. Implementation = warehouse/gates.py
    # PROVISIONAL["DEC-015"], reviewed in 06.3 (reports/phase-06/step-3/REVIEW.md). Removing this line closes
    # every DEC-015 gate again.
    "DEC-015": (
        "APPROVED option (a) (employer 2026-12-23 10:32 UTC); 06.4 / 06.8; reports/phase-06/step-3/REVIEW.md"
    ),
    # PHASE_06 / 06.8: DEC-016 (c) "Rahkaran snapshot validity" APPROVED by the employer (card 2026-12-23
    # 11:30 UTC, DECISION_LOG.md): the warehouse manager accounts each export after checking its totals
    # (accounter != uploader), two exports with the same date are accepted and flagged SAME_AS_OF (0055), an
    # item missing from a file is only counted; the allowed age stays the labelled 24 h TECHNICAL_DEFAULT
    # (seed 0006) until the employer gives a number. Built in 06.3 R1 (reports/phase-06/step-3/REVIEW.md).
    # Removing this line closes snapshot accounting and reconciliation again.
    "DEC-016": "APPROVED option (c) (employer 2026-12-23 11:30 UTC); 06.8; reports/phase-06/step-3/REVIEW.md",
    # PHASE_06 / 06.8: DEC-097 (N6-4) reservation APPROVED option (a) by the employer (card 2026-12-23
    # 11:46 UTC, DECISION_LOG.md): the warehouse reserves chosen rolls / lots per serial (suggestion: nearest
    # expiry, then oldest), the missing part is a SHORTAGE, serials are served in the order the warehouse
    # confirms, a release needs a reason (warehouse/separations.py, built in 06.3 R1). reserveSeparation
    # stays closed while DEC-017 and DEC-096 are open. Removing this line closes the DEC-097 gate again.
    "DEC-097": "APPROVED option (a) (employer 2026-12-23 11:46 UTC); 06.8; reports/phase-06/step-3/REVIEW.md",
    # PHASE_06 / 06.4: DEC-095 (N6-2) opening balance APPROVED by the employer, option (c) (card 2026-12-22
    # 13:33 UTC, DECISION_LOG.md): unlotted opening from the accounted Rahkaran totals now, physical counts in
    # waves (warehouse/postings.post_opening_balance, migration 0056). Removing this line closes the gate.
    "DEC-095": "APPROVED option (c) (employer 2026-12-22 13:33 UTC); 06.4; reports/phase-06/step-4/REPORT.md",
    # PHASE_06 / 06.8 final wiring: the last five PHASE_06 P0 decisions APPROVED by the employer (cards in the
    # PHASE_06 thread 2026-12-24 04:34 .. 04:36 UTC, DECISION_LOG.md), each replacing its PROVISIONAL (DEC-068
    # default) of the same option. The engine already implements the approved option (built in 06.3 R1 behind
    # the closed gate, reports/phase-06/step-3/REVIEW.md); removing a line closes its gates again.
    # DEC-096 (N6-3) (a): exact match only (lot grade = order grade, an ungraded lot never serves a graded
    # line, customer-supplied lots only for that customer) - setLotGrade, reserveSeparation.
    "DEC-096": "APPROVED option (a) (employer 2026-12-24 04:34 UTC); 06.8; reports/phase-06/step-3/REVIEW.md",
    # DEC-098 (N6-5) (a): a GAP falls only by warehouse receipts and closes at qty_open = 0; supply's delivery
    # notice never closes it; cancel with a reason - closeGapCase, cancelGapCase.
    "DEC-098": "APPROVED option (a) (employer 2026-12-24 04:35 UTC); 06.8; reports/phase-06/step-3/REVIEW.md",
    # DEC-017 (b): units from the Rahkaran files; a conversion is used only through an APPROVED factor row
    # (proposer != approver, PHASE_04 material/units.py); per-material factors entered by hand - receipt,
    # reservation, requirement run and the unit_conversion_used paths.
    "DEC-017": "APPROVED option (b) (employer 2026-12-24 04:35 UTC); 06.8; reports/phase-06/step-3/REVIEW.md",
    # DEC-101 (N6-8) (a): every cell kept raw; formula text only for integration.raw_cell.read holders (data
    # integration officer, warehouse manager, owner); formulas never run - listRawCells.
    "DEC-101": "APPROVED option (a) (employer 2026-12-24 04:36 UTC); 06.8; reports/phase-06/step-3/REVIEW.md",
    # DEC-106 (N6-13) (a): net requirement as built (warehouse/pure.py); startRequirementRun stays PLANNED
    # (no input assembly, not routed).
    "DEC-106": "APPROVED option (a) (employer 2026-12-24 04:36 UTC); 06.8; reports/phase-06/step-3/REVIEW.md",
    # PHASE_04 engine after the PHASE_06 Gate packet: DEC-011 time-study method sheet signed by Engineering
    # and Production (1405/10/03; delivered by the employer 2026-12-24 11:33 UTC, DECISION_LOG.md).
    # Implementation = engineering/time_method.py (the eight sheet items as constants and pure checks) +
    # time_standards.py (sampling rule, median, unrated, allowance, ESTIMATE, re-study causes), matrix v6.3 /
    # migration 0062 (planning_manager publishes) and 0063. Removing this line closes time-policy approval
    # and standard approval / publication again (RULE_NOT_APPROVED TIME_METHOD_NOT_APPROVED).
    "DEC-011": (
        "APPROVED option (a) + signed method sheet (employer 2026-12-24 11:33 UTC); PHASE_04 engine; "
        "reports/phase-04/dec011"
    ),
    # PHASE_11 / 11.3: DEC-111 (N11-3) APPROVED by the employer (card 2026-12-22 17:29 UTC, DECISION_LOG.md):
    # a rule is approved and published by a second person or the owner, never by one of its authors
    # (rules/common.py, migration 1102). A rule still needs its own decision (``decision_id``) before it is
    # published or used, and a rollback also needs DEC-135. Removing this line closes them.
    "DEC-111": "APPROVED second person or owner, never the author (employer 2026-12-22 17:29 UTC); 11.3; "
    "reports/phase-11/step-3/REVIEW.md",
    # PHASE_11 / 11.3: DEC-110 (N11-5) APPROVED by the employer (card 2026-12-22 16:47 UTC): orders, serials,
    # plan and stock without customer names may be sent to the cloud service; price, payroll and contact never
    # (ai/policy.py, ai/outbound.py). It opens only the approval of a tool for a role: sending also needs
    # DEC-137, DEC-140, a provider, a ceiling and the permissions. Removing this line closes every tool.
    "DEC-110": "APPROVED orders, serials, plan and stock without customer names (employer "
    "2026-12-22 16:47 UTC); 11.3; reports/phase-11/step-3/REVIEW.md",
    # PHASE_11 / 11.3: DEC-133 (N11-2) APPROVED option (a) by the employer (card 2026-12-23 04:34 UTC): page
    # 47 shows all rules, existing rules are changed only in their modules, new ones in the registry
    # (rules/catalogue.py, rules/registry.py). It opens the creation of a rule and nothing else; which scope
    # wins was not on the card (N11-12 = DEC-144, below). Removing this line closes it.
    "DEC-133": "APPROVED option (a) (employer 2026-12-23 04:34 UTC); 11.3; reports/phase-11/step-3/REVIEW.md",
    # PHASE_11 / 11.4: DEC-137 (N11-6) APPROVED option (a) by the employer (card 2026-12-23 06:07 UTC,
    # DECISION_LOG.md): questions and answers are kept 90 days, then the text is deleted; only the user reads
    # it (ai/retention.py, ai/policy.py RETENTION_DAYS, ai/conversations.py). It does not turn the assistant
    # on: that also needs DEC-140, a provider, a ceiling and the permissions. Removing this line closes it.
    "DEC-137": "APPROVED option (a) 90 days (employer 2026-12-23 06:07 UTC); 11.4; "
    "reports/phase-11/step-3/REVIEW.md",
    # PHASE_11 / 11.4: DEC-136 (N11-4) APPROVED option (a) by the employer (card 2026-12-23 11:30 UTC):
    # dynamic fields and layouts first for customer, product, style, order and serial; a second person
    # approves, never the author; a mandatory field counts only for records made after its start
    # (params/fields.py, params/layouts.py, params/form_fields.py). No S3 field: a limit of the design, not
    # of his answer. The values of a serial also wait for DEC-134. Removing this line closes it.
    "DEC-136": "APPROVED option (a) five forms, second person approves (employer "
    "2026-12-23 11:30 UTC); 11.4; reports/phase-11/step-3/REVIEW.md",
    # PHASE_11 / 11.6: DEC-135 (the open rest of N11-3) opened as PROVISIONAL (DEC-068 default, 2026-12-24),
    # APPROVED by the employer on 2026-12-24 08:23 UTC (he confirmed all provisional items; DECISION_LOG.csv).
    # Putting back an earlier rule or layout and retiring a dynamic field need two people; the second is no
    # author and not the person who asked, the owner included (rules/lifecycle.py, params/fields.py,
    # migration 1104). Removing this line closes the three operations again.
    "DEC-135": "APPROVED two people, never an author or who asked (employer 2026-12-24 08:23 UTC); 11.6; "
    "reports/phase-11/step-6/REVIEW_R2.md",
    # PHASE_11 / 11.8: DEC-144 (N11-12) opened as PROVISIONAL (DEC-068 default, 2026-12-24 14:44 UTC),
    # APPROVED by the employer on 2026-12-27 05:09 UTC (card: the rule of the style applies to that style, the
    # others keep the rule of the factory). Two or more scopes of one rule fit a record: the more specific one
    # wins, style > product > line > unit > factory (rules/effective.py); the card named style and factory
    # only, the levels between follow the same principle. Removing this line: the lookup stops again.
    "DEC-144": "APPROVED option (a) the more specific scope wins (employer 2026-12-27 05:09 UTC); 11.8; "
    "reports/phase-11/step-8/REVIEW_R2.md",
    # PHASE_11 / 11.8: DEC-139 (N11-8) opened as PROVISIONAL (DEC-068 default, 2026-12-28), APPROVED by the
    # employer on 2026-12-30 13:17 UTC (card: owner and IT see page 36 and repeat, only the owner discards
    # for good). See jobs/retry.py, ops/dead_letters.py. "Housekeeping jobs only" was not on the card: our
    # reading (DEC-073). It grants no permission: until DEC-134 everybody gets 403. Not force stop (DEC-024),
    # not the repeats the system makes itself (answered apart, 2027-01-02 07:25 UTC: at most three,
    # jobs/recovery.py; this line does not close them). Removing this line closes the three.
    "DEC-139": "APPROVED option (a) owner and IT repeat, only the owner discards (employer "
    "2026-12-30 13:17 UTC); 11.8; reports/phase-11/step-8/REVIEW_R4.md",
    # PHASE_11 / 11.8: DEC-138 (N11-7) APPROVED option (a) by the employer (card 2026-12-30 16:14 UTC): a
    # suggestion of the assistant is only a note with a link to a page; the person acts there himself with his
    # own rights (ai/proposals.py, ai/pages.py). Which pages can be linked, that the link is optional and that
    # the person keeps the note himself are our reading. It turns nothing on: a note needs an answered
    # question, so DEC-140. Removing this line closes it.
    "DEC-138": "APPROVED option (a) a note with a link, nothing executes it (employer 2026-12-30 16:14 UTC); "
    "11.8; reports/phase-11/step-8/REVIEW_R7.md",
}
APPROVED_RULE_DECISIONS: Final[Mapping[str, str]] = MappingProxyType(_APPROVED_RULE_DECISIONS)

P = ParamSpec("P")
R = TypeVar("R")


def _check_id(decision_id: str) -> None:
    if not DECISION_ID_RE.fullmatch(decision_id):
        raise ValueError(f"decision_id must match DEC-###, got {decision_id!r}")


def is_rule_approved(decision_id: str) -> bool:
    _check_id(decision_id)
    return decision_id in APPROVED_RULE_DECISIONS


def require_approved_rule(decision_id: str, *, rule: str = "") -> None:
    """Raise :class:`RuleNotApproved` unless ``decision_id`` is in the approved registry."""
    if not is_rule_approved(decision_id):
        detail = f"Rule '{rule}' is blocked until {decision_id} is approved." if rule else ""
        raise RuleNotApproved(decision_id, detail)


def rule_gated(decision_id: str, *, rule: str = "") -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorator form: the wrapped function never runs while the decision is not approved."""
    _check_id(decision_id)

    def deco(fn: Callable[P, R]) -> Callable[P, R]:
        @wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            require_approved_rule(decision_id, rule=rule or fn.__qualname__)
            return fn(*args, **kwargs)

        return wrapper

    return deco
