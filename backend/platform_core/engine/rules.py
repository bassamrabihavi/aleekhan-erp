"""Business-rule gate: unknown or unapproved rules are blocked (handoff AGENTS / PHASE_00 Gate).

Every code path that applies a business rule depending on an owner decision (``DEC-###``) must call
:func:`require_approved_rule` first. Until the decision is APPROVED *and* its implementation is reviewed, the
call raises :class:`RuleNotApproved` (HTTP 409, ``code=RULE_NOT_APPROVED``, ``decision_id``).

The registry of approved rule decisions is deliberately an in-code constant, not a setting or a DB row: it can
only change through a reviewed commit (no environment toggle can unlock a rule). In PHASE_00 it is empty:
code/die/stock and all other business rules are locked (PHASE_00 Gate). From PHASE_06 / 06.4 a decision
applied as ``PROVISIONAL (DEC-068 default)`` in ``control/decisions/DECISION_LOG.md`` may be opened here
as well (the employer's 2-hour default rule; listed in every report and Gate packet, reversible, a later
answer wins): DEC-015 (PROVISIONAL) and DEC-095 (APPROVED option (c) by the employer) so far.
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
    # PHASE_06 / 06.4: DEC-015 (a) "meaning of stock" is PROVISIONAL (DEC-068 default: card asked 2026-12-22
    # 10:25 UTC, unanswered 2 h, applied 12:31 UTC - control/decisions/DECISION_LOG.md). Implementation =
    # warehouse/gates.py PROVISIONAL["DEC-015"], reviewed in 06.3 (reports/phase-06/step-3/REVIEW.md).
    # Reversible: removing this line closes every DEC-015 gate again; a later employer answer wins.
    "DEC-015": "PROVISIONAL (DEC-068 default) option (a); 06.4; reports/phase-06/step-3/REVIEW.md",
    # PHASE_06 / 06.4: DEC-095 (N6-2) opening balance APPROVED by the employer, option (c) (card 2026-12-22
    # 13:33 UTC, DECISION_LOG.md): unlotted opening from the accounted Rahkaran totals now, physical counts in
    # waves (warehouse/postings.post_opening_balance, migration 0056). Removing this line closes the gate.
    "DEC-095": "APPROVED option (c) (employer 2026-12-22 13:33 UTC); 06.4; reports/phase-06/step-4/REPORT.md",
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
