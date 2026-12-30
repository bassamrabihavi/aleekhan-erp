"""Who sees which cost figure (PHASE_10 / 10.3; P10-C3, C21, C23, INV-10-07, INV-10-08).

* Total, unit cost, margin and margin basis need ``costing.margin.read``; lines need
  ``costing.breakdown.read`` too.
* **Pay-restricted**: the rate of a small labour group (P10-D8: fewer than 3 members), and one
  that would give somebody's pay away together with other visible rates (``reveals_pay``, decided once when
  the run is made: ``hr/disclosure.py``). Its amount needs ``hr.payroll.read`` with a fresh MFA. Whoever sees
  total and material lines can subtract, and unit cost = price - margin, so for an estimate with such a rate
  ALL of lines, total, unit cost, margin and margin basis are absent without that permission. Free text next
  to the rate is masked: it may quote the amount.
* Answers of writes are built with :data:`WRITE`: idempotency records store them, so they hold no cost,
  margin or labour rate, whatever the caller may read.
* Showing a restricted figure is audited in the same transaction, and for a group of one person also logged in
  ``hr_pay_access_log``: there the rate is that person's pay. If that fails, the read fails, and
  so it does inside an outer transaction, which could undo the rows.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Final

from platform_core.authz.policy import (
    OWNER_ROLE,
    Caller,
    ScopeFacts,
    can,
    effective_grants,
    grant_allows,
    require_step_up,
)
from platform_core.engine.errors import AccessDenied, MfaRequired
from platform_core.engine.uow import unit_of_work
from platform_core.hr.models import LabourRateRun, LabourRateRunInput, PayAccessLog
from platform_core.product_identity.usecase import GLOBAL_RECORD

from .models import EstimateLine
from .p10common import outermost
from .policy import HiddenReason, ReviewBy, hidden_reason

BREAKDOWN: Final = "costing.breakdown.read"
MARGIN: Final = "costing.margin.read"
PAYROLL: Final = "hr.payroll.read"
REVIEW: Final = "costing.estimate.review"
PURPOSE: Final = "labour rate of a group of one person shown in costing"


def _may(caller: Caller, action: str) -> bool:
    try:
        if not can(caller, action, GLOBAL_RECORD):
            return False
        require_step_up(caller, action)
    except (AccessDenied, MfaRequired):  # not in the catalogue, or no fresh MFA: the field stays absent
        return False
    return True


@dataclass(frozen=True)
class Access:
    breakdown: bool = False
    margin: bool = False
    payroll: bool = False

    @classmethod
    def of(cls, caller: Caller) -> Access:
        return cls(_may(caller, BREAKDOWN), _may(caller, MARGIN), _may(caller, PAYROLL))


WRITE: Final = Access()
# what the role finance_manager sees; it never holds hr.payroll.read (matrix, DEC-022)
FINANCE_VIEW: Final = Access(breakdown=True, margin=True)


def reviewer_kinds(caller: Caller) -> frozenset[ReviewBy]:
    """Which estimates the caller may review (P10-D16): the role that gives the permission decides."""
    return frozenset(
        ReviewBy.OWNER if g.role_code == OWNER_ROLE else ReviewBy.FINANCE
        for g in effective_grants(caller.user_id, REVIEW)
        if grant_allows(g, GLOBAL_RECORD, ScopeFacts(caller.user_id))
    )


def run_hidden(run: LabourRateRun | None) -> HiddenReason | None:
    if run is None:
        return None
    return hidden_reason(run.member_count, flagged_small=run.small_group, reveals_pay=run.reveals_pay)


def run_restricted(run: LabourRateRun | None) -> bool:
    return run_hidden(run) is not None


def restricted_runs(estimate_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, set[uuid.UUID]]:
    """Estimate -> the pay-restricted labour rate runs its lines are priced with (absent = none)."""
    out: dict[uuid.UUID, set[uuid.UUID]] = {}
    rows = EstimateLine.objects.filter(
        estimate_id__in=estimate_ids, rate_revision__labour_rate_run__isnull=False
    ).values_list(
        "estimate_id",
        "rate_revision__labour_rate_run_id",
        "rate_revision__labour_rate_run__member_count",
        "rate_revision__labour_rate_run__small_group",
        "rate_revision__labour_rate_run__reveals_pay",
    )
    for estimate_id, run_id, members, small, reveals in rows.distinct():
        if hidden_reason(members, flagged_small=small, reveals_pay=reveals) is not None:
            out.setdefault(estimate_id, set()).add(run_id)
    return out


def log_restricted(
    caller: Caller, resource: str, run_ids: Iterable[uuid.UUID], request_id: uuid.UUID | None
) -> None:
    """Call before a read returns figures that reveal the rates of ``run_ids``. Refused inside an outer
    transaction: its rollback would remove the log after the figure was shown (as REV-1068)."""
    runs = sorted(set(run_ids))
    if not runs:
        return
    outermost()
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        uow.audit(
            action="costing.restricted_rate.read",
            resource_type=resource,
            scope={"labour_rate_run_ids": [str(r) for r in runs]},
        )
        members = LabourRateRunInput.objects.filter(run_id__in=runs, run__member_count=1)
        for member_id in members.values_list("member_id", flat=True).distinct():
            PayAccessLog.objects.create(
                actor_id=caller.user_id, member_id=member_id, purpose=PURPOSE, request_id=request_id
            )
