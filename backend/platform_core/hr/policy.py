"""HR rules that are NOT approved yet, one value each (PHASE_10 / 10.3), as in ``costing/policy``: changed
only by a reviewed commit. The size of a small group (P10-D8, PROVISIONAL: fewer than 3 members) is
``costing.policy.SMALL_GROUP_BELOW``."""

from __future__ import annotations

from enum import StrEnum
from typing import Final

# P10-D6, open: the skill levels in use. None = no scale is approved: no level is proposed or approved. The
# table takes 1 to 5 at most.
SKILL_LEVELS: frozenset[int] | None = None


class PayPeriod(StrEnum):
    JALALI_YEAR = "JALALI_YEAR"


# Employer card 2026-12-23 08:14 UTC (packet "Period of a pay value"): a pay value is the full employer cost
# of ONE WHOLE JALALI YEAR. Another period needs a member of PayPeriod, its days in ``labour.period_days`` and
# a new version here.
PAY_PERIOD: Final = PayPeriod.JALALI_YEAR
LABOUR_RULE_VERSION: Final = "p10-labour-rate-1"
