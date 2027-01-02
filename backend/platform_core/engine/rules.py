"""Business-rule gate: unknown or unapproved rules are blocked (handoff AGENTS / PHASE_00 Gate).

Every code path that applies a business rule depending on an owner decision (``DEC-###``) must call
:func:`require_approved_rule` first. Until the decision is APPROVED *and* its implementation is reviewed, the
call raises :class:`RuleNotApproved` (HTTP 409, ``code=RULE_NOT_APPROVED``, ``decision_id``).

The registry of approved rule decisions is deliberately an in-code constant, not a setting or a DB row: it can
only change through a reviewed commit (no environment toggle can unlock a rule). In PHASE_00 it is empty:
code/die/stock and all other business rules are locked (PHASE_00 Gate). From PHASE_06 / 06.4 a decision
applied as ``PROVISIONAL (DEC-068 default)`` in ``control/decisions/DECISION_LOG.md`` may be opened here
as well (the employer's 2-hour default rule; listed in every report and Gate packet, reversible, a later
answer wins). Open so far, all APPROVED by the employer: DEC-015 (a), DEC-016 (c), DEC-095 (c),
DEC-097 (a) and (06.8 final wiring, cards of 2026-12-24 ~04:35 UTC) DEC-096 (a), DEC-098 (a), DEC-017 (b),
DEC-101 (a) and DEC-106 (a) - every PHASE_06 P0 decision; DEC-011 (the time-study method sheet signed by
Engineering and Production, 2026-12-24 11:33 UTC) opens standard / policy approval and publication.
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
    # PHASE_07 / 07.3 (work ahead): N7-2 to N7-6 and N7-8 APPROVED (a), N7-9 (c) by the employer,
    # 2026-12-22 / 23 (control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md). Implementation = production/
    # (policy.IMPLEMENTED), reviewed in reports/phase-07/step-3/REVIEW.md. Removing a line
    # closes the operations that need it.
    "DEC-113": "APPROVED option (a) (employer); 07.3; reports/phase-07/step-3/REVIEW.md",
    "DEC-114": "APPROVED option (a) (employer); 07.3; reports/phase-07/step-3/REVIEW.md",
    "DEC-115": "APPROVED option (a) (employer); 07.3; reports/phase-07/step-3/REVIEW.md",
    "DEC-116": "APPROVED option (a) (employer); 07.3; reports/phase-07/step-3/REVIEW.md",
    "DEC-117": "APPROVED option (a) (employer); 07.3; reports/phase-07/step-3/REVIEW.md",
    "DEC-119": "APPROVED option (a) (employer 2026-12-23 10:34 UTC); 07.4; reports/phase-07/step-4/REPORT.md",
    "DEC-120": "APPROVED option (c) (employer 2026-12-23 11:29 UTC); 07.4; reports/phase-07/step-4/REPORT.md",
    "DEC-124": "APPROVED option (a) (employer 2026-12-24 04:36 UTC); 07.4; reports/phase-07/step-4/REPORT.md",
    # the hall board, with a display account of its own (card of 08:28 UTC)
    "DEC-121": "APPROVED option (a) (employer 2026-12-24 08:23 UTC); 07.4; reports/phase-07/step-4/REPORT.md",
    # material on the floor; the three measured groups were named at 08:28 UTC
    "DEC-122": "APPROVED option (a) (employer 2026-12-24 06:54 UTC); 07.2; reports/phase-07/step-4/REPORT.md",
    # own work only on an own line; another supervisor for an absent one; voiding a late stop that was
    # entered wrongly (cards of 2026-12-30). DEC-165 of the same day (which stop reasons are outside the
    # control of the operator) opens no operation, so it has no line here: migration 0702 holds the answer
    "DEC-160": "APPROVED option (a) (employer 2026-12-30 13:17 UTC); 07.4; reports/phase-07/step-4/REVIEW.md",
    "DEC-161": "APPROVED option (a) (employer 2026-12-30 13:17 UTC); 07.4; reports/phase-07/step-4/REVIEW.md",
    "DEC-164": "APPROVED option (a) (employer 2026-12-30 13:17 UTC); 07.4; reports/phase-07/step-4/REVIEW.md",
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
