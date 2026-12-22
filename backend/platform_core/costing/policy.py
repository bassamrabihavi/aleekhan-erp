"""Costing rules that are NOT approved yet, one value each (PHASE_10 / 10.3). A decision changes one value
here in a reviewed commit, together with :data:`RULE_VERSION` when it changes a calculated estimate; there
is no setting, environment variable or database toggle.

Answered (docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md): DEC-021 (c), a labour rate is computed from the
real pay of the skill group, machine rates are entered; P10-D9 (a), pay is the full cost to the employer.
Everything in this module is an open follow-up and is closed: a missing policy is a named problem, never
zero and never a guess.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

DEC_021: Final = "DEC-021"
RULE_VERSION: Final = "p10-standard-cost-1"

# P10-D8, open: a group with FEWER members than this is small, its rate is pay data. None = not approved:
# every labour group is treated as small (fail closed).
SMALL_GROUP_BELOW: int | None = None


class OpenComponent(StrEnum):
    """Cost components without an approved way of charging them."""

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


@dataclass(frozen=True)
class CostPolicy:
    charges: Mapping[OpenComponent, Charge] = field(
        default_factory=lambda: MappingProxyType(dict.fromkeys(OpenComponent, Charge.NOT_APPROVED))
    )
    # A standard gives set-up minutes per BATCH; how many batches one estimate has is not decided. None =
    # every set-up line has the problem COMPONENT_POLICY_MISSING.
    setup_batches: Decimal | None = None


CURRENT: CostPolicy = CostPolicy()


def pay_restricted(member_count: int, *, flagged_small: bool) -> bool:
    """Is the rate of a labour group readable only with ``hr.payroll.read``? One member always is (P10-C3)."""
    below = SMALL_GROUP_BELOW
    return below is None or flagged_small or member_count <= 1 or member_count < below
