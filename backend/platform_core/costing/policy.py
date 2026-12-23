"""Costing rules that are NOT approved yet, one value each (PHASE_10 / 10.3). A decision changes one value
here in a reviewed commit, together with :data:`RULE_VERSION` when it changes a calculated estimate; there
is no setting, environment variable or database toggle.

Answered (docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md): DEC-021 (c), a labour rate is computed from the
real pay of the skill group (``hr/labour_runs``), machine rates are entered; overhead is one entered rate per
minute of running labour (:data:`OVERHEAD_DRIVER`, employer card 2026-12-23 07:37 UTC); P10-D9 (a), pay is the
full cost to the employer for one Jalali year. P10-D8 is PROVISIONAL (:data:`SMALL_GROUP_BELOW`). Everything
else in this module is an open follow-up and is closed: a missing policy is a named problem, never zero and
never a guess.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

DEC_021: Final = "DEC-021"
RULE_VERSION: Final = "p10-standard-cost-3"

# P10-D8, PROVISIONAL (DEC-068 default, 2026-12-23): a group with FEWER members than this is small, its rate
# is pay data. A later answer of the employer wins. None would treat every labour group as small (closed).
# It is also the number of persons below which a combination of visible rates is hidden (hr/disclosure.py).
SMALL_GROUP_BELOW: int | None = 3


# The one approved overhead driver. Set-up labour is not in it while set-up is closed (our own choice).
OVERHEAD_DRIVER: Final = "LABOUR_MINUTE"


class HiddenReason(StrEnum):
    """Why a labour rate is shown only with ``hr.payroll.read``. General on purpose: never who or how much."""

    SMALL_GROUP = "SMALL_GROUP"
    COMPARISON = "COMPARISON"  # other visible rates and this one together would give somebody's pay away


class OpenComponent(StrEnum):
    """Cost components whose way of charging is a policy value here."""

    WAITING = "WAITING"
    OVERHEAD = "OVERHEAD"
    TOOLING = "TOOLING"
    PACKAGING = "PACKAGING"
    FIXED_ORDER = "FIXED_ORDER"


class Charge(StrEnum):
    NOT_APPROVED = "NOT_APPROVED"  # COMPONENT_POLICY_MISSING on every estimate
    NOT_CHARGED = (
        "NOT_CHARGED"  # decided: no part of the standard cost (a charged component needs its formula)
    )
    PER_LABOUR_MINUTE = "PER_LABOUR_MINUTE"  # OVERHEAD only: rate x minutes of the LABOUR lines


@dataclass(frozen=True)
class CostPolicy:
    charges: Mapping[OpenComponent, Charge] = field(
        default_factory=lambda: MappingProxyType(
            {
                **dict.fromkeys(OpenComponent, Charge.NOT_APPROVED),
                OpenComponent.OVERHEAD: Charge.PER_LABOUR_MINUTE,
            }
        )
    )
    # A standard gives set-up minutes per BATCH; how many batches one estimate has is not decided. None =
    # every set-up line has the problem COMPONENT_POLICY_MISSING.
    setup_batches: Decimal | None = None


CURRENT: CostPolicy = CostPolicy()


def pay_restricted(member_count: int, *, flagged_small: bool) -> bool:
    """Is the group too small to show its rate without ``hr.payroll.read``? One member always is (P10-C3)."""
    below = SMALL_GROUP_BELOW
    return below is None or flagged_small or member_count <= 1 or member_count < below


def hidden_reason(member_count: int, *, flagged_small: bool, reveals_pay: bool) -> HiddenReason | None:
    """``None`` = everybody with ``costing.rate.read`` sees the rate."""
    if pay_restricted(member_count, flagged_small=flagged_small):
        return HiddenReason.SMALL_GROUP
    return HiddenReason.COMPARISON if reveals_pay else None
