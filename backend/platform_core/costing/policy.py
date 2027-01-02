"""Costing rules that are NOT approved yet, one value each (PHASE_10 / 10.3). A decision changes one value
here in a reviewed commit, together with :data:`RULE_VERSION` when it changes a calculated estimate; there
is no setting, environment variable or database toggle.

Answered (docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md): DEC-021 (c), a labour rate is computed from the
real pay of the skill group (``hr/labour_runs``), machine rates are entered; overhead is one entered rate
per minute of labour (:data:`OVERHEAD_DRIVER`, employer card 2026-12-23 07:37 UTC); P10-D9 (a), pay is the
full cost to the employer for one Jalali year. Applied as defaults and approved by the employer 2026-12-24
08:23 UTC: P10-D8 (:data:`SMALL_GROUP_BELOW`); one set-up per order; tooling, packaging, waiting time and
fixed order cost are part of the overhead rate. A component without a policy is a named problem, never zero
and never a guess.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

DEC_021: Final = "DEC-021"
RULE_VERSION: Final = "p10-standard-cost-4"

# P10-D8, approved by the employer 2026-12-24: a group with FEWER members than this is small, its rate is pay
# data. None would treat every labour group as small (closed).
# It is also the number of persons below which a combination of visible rates is hidden (hr/disclosure.py).
SMALL_GROUP_BELOW: int | None = 3

# DEC-176 second question (REV-1084), PROVISIONAL (DEC-068 default, 2027-01-02): how often an offer that is
# still valid may be prolonged on figures from before it. 1 = once; None = without limit; 0 = never. It
# changes no calculated estimate, so RULE_VERSION stays.
RENEWALS_WITHOUT_FRESH_ESTIMATE: int | None = 1


# The one approved overhead driver. The minutes of set-up labour count too (our own choice, packet DEC-021).
OVERHEAD_DRIVER: Final = "LABOUR_MINUTE"


class HiddenReason(StrEnum):
    """Why a labour rate is shown only with ``hr.payroll.read``. General on purpose: never who or how much."""

    SMALL_GROUP = "SMALL_GROUP"
    COMPARISON = "COMPARISON"  # other visible rates and this one together would give somebody's pay away


class ReviewBy(StrEnum):
    """Who reviews an estimate (P10-D16, PROVISIONAL)."""

    FINANCE = "FINANCE"
    OWNER = "OWNER"


class OpenComponent(StrEnum):
    """Cost components whose way of charging is a policy value here."""

    WAITING = "WAITING"
    OVERHEAD = "OVERHEAD"
    TOOLING = "TOOLING"
    PACKAGING = "PACKAGING"
    FIXED_ORDER = "FIXED_ORDER"


class Charge(StrEnum):
    NOT_APPROVED = "NOT_APPROVED"  # COMPONENT_POLICY_MISSING on every estimate
    IN_OVERHEAD_RATE = "IN_OVERHEAD_RATE"  # paid with the overhead rate: no line, the estimate names it
    PER_LABOUR_MINUTE = "PER_LABOUR_MINUTE"  # OVERHEAD only: rate x minutes of all labour, set-up included


@dataclass(frozen=True)
class CostPolicy:
    charges: Mapping[OpenComponent, Charge] = field(
        default_factory=lambda: MappingProxyType(
            {
                **dict.fromkeys(OpenComponent, Charge.IN_OVERHEAD_RATE),
                OpenComponent.OVERHEAD: Charge.PER_LABOUR_MINUTE,
            }
        )
    )
    # A standard gives set-up minutes per BATCH. An order has one set-up of labour and of machine per
    # operation, whatever its quantity. None = every set-up line has the problem COMPONENT_POLICY_MISSING.
    setup_batches: Decimal | None = Decimal(1)


CURRENT: CostPolicy = CostPolicy()

# What the overhead rate paid for under each rule version. An estimate says it for the rule it was calculated
# with, so a later answer never changes what an old estimate says. A rule that is not here included nothing.
_IN_OVERHEAD_RATE: Final[Mapping[str, tuple[OpenComponent, ...]]] = MappingProxyType(
    {
        "p10-standard-cost-4": (
            OpenComponent.WAITING,
            OpenComponent.TOOLING,
            OpenComponent.PACKAGING,
            OpenComponent.FIXED_ORDER,
        )
    }
)


def in_overhead_rate(rule_version: str | None) -> list[str]:
    return [c.value for c in _IN_OVERHEAD_RATE.get(rule_version or "", ())]


def pay_restricted(member_count: int, *, flagged_small: bool) -> bool:
    """Is the group too small to show its rate without ``hr.payroll.read``? One member always is (P10-C3)."""
    below = SMALL_GROUP_BELOW
    return below is None or flagged_small or member_count <= 1 or member_count < below


def hidden_reason(member_count: int, *, flagged_small: bool, reveals_pay: bool) -> HiddenReason | None:
    """``None`` = everybody with ``costing.rate.read`` sees the rate."""
    if pay_restricted(member_count, flagged_small=flagged_small):
        return HiddenReason.SMALL_GROUP
    return HiddenReason.COMPARISON if reveals_pay else None
