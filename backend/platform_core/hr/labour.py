"""Labour rate of a skill group from real pay (DEC-021 (c), P10-D9 (a)): the calculation only.

WHICH minutes a member's pay is divided by is not decided, so they are a parameter and no service calls this
module; ``costing.rates.create_labour_rate_run`` refuses. Whether LEARNER members count is open
too. From which size a group is small is P10-D8 (PROVISIONAL, ``costing.policy.SMALL_GROUP_BELOW``) and is
decided where the rate is shown, not here.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from platform_core.costing.pure import QTY_STEP, ZERO, exact, group_rate


@dataclass(frozen=True)
class MemberInput:
    member_id: uuid.UUID
    pay_record_id: uuid.UUID
    minutes: Decimal
    salary_value: Decimal = field(repr=False)


@dataclass(frozen=True)
class RunResult:
    member_count: int
    total_minutes: Decimal
    input_hash: str
    amount_rial: Decimal = field(repr=False)  # the rate; for one member it is that person's pay


def calculate(
    members: Sequence[MemberInput], *, resource_class_id: uuid.UUID, pay_as_of: dt.date, rule_version: str
) -> RunResult:
    """Independent of the order. ``input_hash`` covers ids, minutes, date and rule and never a pay value: a
    single value could be found by trying."""
    if len({m.member_id for m in members}) != len(members):
        raise ValueError("a member counts once")
    rate = group_rate((m.salary_value, m.minutes) for m in members)
    with exact():
        if any(m.minutes % QTY_STEP for m in members):
            raise ValueError("minutes have at most 6 decimals")
        total = sum((m.minutes for m in members), ZERO)
        rows = sorted(
            [str(m.member_id), str(m.pay_record_id), format(m.minutes.quantize(QTY_STEP), "f")]
            for m in members
        )
    doc = [rule_version, str(resource_class_id), pay_as_of.isoformat(), rows]
    digest = hashlib.sha256(json.dumps(doc, separators=(",", ":")).encode()).hexdigest()
    return RunResult(len(members), total, digest, rate)
