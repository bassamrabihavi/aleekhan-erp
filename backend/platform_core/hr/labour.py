"""Labour rate of a skill group from real pay (DEC-021 (c), P10-D9): the pure calculation.

rate = sum of the pay of the members for one period / sum of their attendance minutes in it, rial per
person-minute. Pay is the full cost to the employer **per Jalali year** (``policy.PAY_PERIOD``). The minutes
are those of the working calendar with every break deducted; idle time and planned absences are not deducted.
Which rows are read is decided in ``labour_runs``, who may see the rate in ``costing.access``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import assert_never

from platform_core.costing.pure import QTY_STEP, ZERO, exact, group_rate
from platform_core.planning import calendar_windows as cw
from platform_core.product_identity.jalali import to_jalali

from .policy import PayPeriod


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


def period_days(period: PayPeriod, as_of: dt.date) -> list[dt.date]:
    """Every day of the pay period that contains ``as_of``."""
    if period is not PayPeriod.JALALI_YEAR:
        assert_never(period)
    year = to_jalali(as_of)[0]
    near = (as_of + dt.timedelta(days=n) for n in range(-366, 367))
    return [d for d in near if to_jalali(d)[0] == year]


def attendance_minutes(cal: cw.CalendarDef, day: dt.date, crew: str | None) -> int | None:
    """Minutes of the shifts that START on ``day``, every break deducted, also one that counts as work for
    planning. ``None`` = a SHORT_DAY, whose hours the calendar does not give."""
    ids, short = cw.shifts_on(cal, day, crew)
    if short:
        return None
    windows: list[cw.Window] = []
    for sid in ids:
        shift = cal.shifts[sid]
        breaks = tuple(replace(b, counts_as_work=False) for b in shift.breaks)
        windows.extend(cw.shift_windows(replace(shift, breaks=breaks), day))
    return cw.total_minutes(windows)


def calculate(
    members: Sequence[MemberInput], *, resource_class_id: uuid.UUID, pay_as_of: dt.date, rule_version: str
) -> RunResult:
    """Independent of the order. ``input_hash`` covers ids, minutes, date and rule and never a pay value: a
    single value could be found by trying."""
    if len({m.member_id for m in members}) != len(members):
        raise ValueError("a member counts once")
    rate = group_rate([(m.salary_value, m.minutes) for m in members])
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
