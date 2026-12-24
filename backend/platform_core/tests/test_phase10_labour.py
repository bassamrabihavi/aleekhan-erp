"""PHASE_10 / 10.3b: labour rate runs and the labour rates from them: a known answer, breaks, holidays and the
ends of the year, refusals, permissions, and attacks that try to get a person's pay out of what Finance may
read. SYNTHETIC people, calendars and pay only."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from django.db.models.functions import Now

from platform_core.costing import rates, read
from platform_core.costing.models import RateCard, RateRevision
from platform_core.costing.refusals import R10
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import caller
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engine.errors import AccessDenied, AleekhanError, MfaRequired
from platform_core.engine.redaction import REDACTED
from platform_core.engineering.opc_models import ResourceClass
from platform_core.hr import commands as hr_commands
from platform_core.hr import labour, labour_runs, pay, vault
from platform_core.hr.labour import period_days
from platform_core.hr.models import LabourRateRun, LabourRateRunInput, PayAccessLog, PayRecord
from platform_core.hr.policy import PayPeriod
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.planning import calendar_windows as cw
from platform_core.product_identity.jalali import to_jalali
from platform_core.resources.models import (
    CalendarBreak,
    CalendarException,
    CalendarRevision,
    CalendarRotationDay,
    CalendarWeekDay,
    ResourceCalendar,
)
from platform_core.tests import phase06_world
from platform_core.tests import phase10_world as w
from platform_core.tests.phase10_api import Session
from platform_core.workforce.models import ShiftAssignment, SkillValidity, WorkforceMember

db = pytest.mark.django_db
D = Decimal
ON = dt.date(2020, 2, 1)  # 12 Bahman 1398
FIRST, LAST = dt.date(2019, 3, 21), dt.date(2020, 3, 19)  # 1 Farvardin and 29 Esfand 1398, 365 days
DAY = dt.timedelta(days=1)
OLD = dt.date(2019, 1, 1)
SECRET = "synthetic 987654"
YES = {"decision": "APPROVE", "note": SECRET}


# ------------------------------------------------------------------------------------------------ the world
def calendar(
    *,
    exceptions: Sequence[tuple[dt.date, str]] = (),
    counted: bool | None = True,
    rotation: bool = False,
    **over: Any,
) -> ResourceCalendar:
    """Saturday to Wednesday 07:00 - 16:30 with breaks of 20 and 30 minutes, one of which counts as work for
    planning: 570 - 50 = 520 minutes."""
    maker, cal = user(), f5.calendar()
    rev = f5.calendar_revision(cal, maker, **{"valid_from": OLD, **over})
    s = f5.shift(rev, "S1", dt.time(7), dt.time(16, 30))
    for start, end, work in ((dt.time(9), dt.time(9, 20), counted), (dt.time(12), dt.time(12, 30), None)):
        CalendarBreak.objects.create(
            calendar_revision=rev, shift=s, start_local=start, end_local=end, counts_as_work=work
        )
    for weekday in (6, 7, 1, 2, 3):
        CalendarWeekDay.objects.create(calendar_revision=rev, iso_weekday=weekday, shift=s)
    if rotation:
        for n in (1, 2):
            CalendarRotationDay.objects.create(
                calendar_revision=rev, crew_code="A", cycle_day=n, shift=s if n == 1 else None
            )
    for day, kind in exceptions:
        CalendarException.objects.create(calendar_revision=rev, exception_date=day, kind=kind)
    f4.decide(CalendarRevision, rev, maker, user())
    return cal


def assign(m: WorkforceMember, cal: ResourceCalendar, **over: Any) -> ShiftAssignment:
    data: dict[str, Any] = {"valid_from": OLD, "created_by": user(), **over}
    return ShiftAssignment.objects.create(member=m, line=f5.line(), calendar=cal, **data)


def rewrite(m: WorkforceMember, **over: Any) -> None:
    """TEST-ONLY: the assignment of ``m`` as if it had been written so (the triggers allow no such change)."""
    with w.unguarded():
        ShiftAssignment.objects.filter(member=m).update(**over)


def skilled(
    m: WorkforceMember, cls: ResourceClass, level: str = "TRAINED", since: dt.date = OLD, **over: Any
) -> SkillValidity:
    row = SkillValidity.objects.create(
        member=m, resource_class=cls, skill_status=level, valid_from=since, proposed_by=user(), **over
    )
    SkillValidity.objects.filter(pk=row.pk).update(status="APPROVED", decided_by=user(), decided_at=Now())
    row.refresh_from_db()
    return row


def raise_pay(m: WorkforceMember, value: str, start: dt.date = f.D0) -> PayRecord:
    return f.pay_record(f.approved_pay_request(m, start, value))


def person(cls: ResourceClass, cal: ResourceCalendar, value: str | None, **over: Any) -> WorkforceMember:
    m = f5.member()
    skilled(m, cls, **over)
    assign(m, cal)
    if value is not None:
        raise_pay(m, value)
    return m


def group(*values: str, cal: ResourceCalendar | None = None) -> tuple[ResourceClass, list[WorkforceMember]]:
    cls, cal = f5.resource_class("SKILL"), cal or calendar()
    return cls, [person(cls, cal, v) for v in values]


def hr() -> Who:
    return w.holder("hr.labour_rate.run", w.PAYROLL)


def run(who: Who, cls: ResourceClass, on: dt.date = ON) -> LabourRateRun:
    return labour_runs.create_labour_rate_run(who.caller, resource_class_id=cls.pk, as_of=on)


def refused(reason: str, who: Who, cls: ResourceClass, on: Any = ON) -> list[str]:
    """The fields of the refusal; nothing is written."""
    before = LabourRateRun.objects.count(), AuditEvent.objects.count(), OutboxEvent.objects.count()
    with pytest.raises(AleekhanError) as info:
        run(who, cls, on)
    assert {e.code for e in info.value.errors} == {reason}, info.value.errors
    assert before == (LabourRateRun.objects.count(), AuditEvent.objects.count(), OutboxEvent.objects.count())
    return [e.field for e in info.value.errors]


def rate_of(who: Who, made: LabourRateRun, start: str = "2020-02-01") -> RateRevision:
    card = RateCard.objects.filter(resource_class=made.resource_class).first()
    card = card or f.rate_card("LABOUR", resource_class=made.resource_class)
    return rates.propose_rate(
        who.caller, card.pk, labour_rate_run_id=str(made.pk), effective_from=start, reason=SECRET
    )


# ------------------------------------------------------------------------------------------------ the period
def test_the_period_is_the_jalali_year_of_the_day() -> None:
    def year(day: dt.date) -> tuple[dt.date, dt.date, int]:
        days = period_days(PayPeriod.JALALI_YEAR, day)
        assert day in days and days == sorted(set(days))
        return days[0], days[-1], len(days)

    assert year(ON) == year(FIRST) == year(LAST) == (FIRST, LAST, 365)
    assert year(FIRST - DAY) == (dt.date(2018, 3, 21), dt.date(2019, 3, 20), 365)
    leap = (dt.date(2020, 3, 20), dt.date(2021, 3, 20), 366)  # 1399: Esfand has 30 days
    assert to_jalali(leap[0]) == (1399, 1, 1) and to_jalali(leap[1]) == (1399, 12, 30)
    assert to_jalali(LAST) == (1398, 12, 29)
    assert year(LAST + DAY) == year(leap[1]) == year(leap[1] - DAY) == leap
    assert year(leap[1] + DAY) == (dt.date(2021, 3, 21), dt.date(2022, 3, 20), 365)


def test_a_night_shift_belongs_to_the_day_it_starts_and_every_break_is_deducted() -> None:
    rest = (
        cw.BreakDef(dt.time(23, 50), dt.time(0, 10), True),
        cw.BreakDef(dt.time(3), dt.time(3, 15), None),
    )
    night = cw.ShiftDef("n", dt.time(22), dt.time(6), True, rest)
    cal = cw.CalendarDef("r", "c", "APPROVED", OLD, None, None, {"n": night}, {LAST.isoweekday(): ("n",)})
    assert labour.attendance_minutes(cal, LAST, None) == 480 - 35  # also on the last evening of the year
    assert labour.attendance_minutes(cal, LAST + DAY, None) == 0


# ------------------------------------------------------------------------------------------------ an answer
@db
def test_known_answer_with_breaks_a_holiday_and_the_ends_of_the_year() -> None:
    """1398 has 365 days from a Thursday on: 53 Thursdays and 52 Fridays, so 260 working days, one of them a
    holiday. 259 x 520 = 134680 minutes a person. (1200000 + 1440000 + 1560000) / 404040 = 10.39501... ->
    10.3950. The holidays on the working days next to the year do not count."""
    outside = [(dt.date(2019, 3, 20), "HOLIDAY"), (dt.date(2020, 3, 21), "HOLIDAY")]
    cal = calendar(exceptions=[(dt.date(2020, 2, 11), "HOLIDAY"), *outside])
    cls, (a, b) = group("1200000", "1440000", cal=cal)
    learner = person(cls, cal, "1560000", level="LEARNER")
    raise_pay(a, "9999999", ON + dt.timedelta(days=1))  # after the day: not in force
    skilled(f5.member(), f5.resource_class("SKILL"))  # does not count: the skill of another class
    skilled(left := f5.member(), cls)  # nor this one: inactive
    WorkforceMember.objects.filter(pk=left.pk).update(status="INACTIVE")

    made = run(hr(), cls)
    assert (made.member_count, made.total_minutes, made.small_group, made.reveals_pay) == (
        3, D(404040), False, False,
    )  # fmt: skip
    inputs = LabourRateRunInput.objects.filter(run=made)
    assert {(i.member_id, i.minutes) for i in inputs} == {(m.pk, D(134680)) for m in (a, b, learner)}
    assert (made.rule_version, made.created_by_id) == ("p10-labour-rate-1", made.created_by_id)

    fin = w.holder(*w.COSTING)
    rev = rate_of(fin, made)
    assert (rev.amount_rial, rev.labour_rate_run_id, rev.status) == (D("10.3950"), made.pk, "PROPOSED")
    shown = read.list_rate_revisions(fin.caller, rev.card_id)[0]
    assert (shown["amount_rial"], shown["hidden_reason"], shown["small_group"]) == ("10.395", None, False)


@db
def test_a_leap_year_counts_30_esfand() -> None:
    """1399 has 366 days, from Friday 2020-03-20 on, and ends on Saturday
    2021-03-20 (30 Esfand), which is a working day: 52 weeks x 5 + 1 = 261."""
    cls, _members = group("1000", "1000", "1000")
    made = run(hr(), cls, dt.date(2020, 6, 1))
    assert made.total_minutes == 3 * 261 * 520
    assert run(hr(), cls, LAST).total_minutes == 3 * 260 * 520
    assert run(hr(), cls, LAST + DAY).total_minutes == made.total_minutes


@db
def test_everybody_has_the_whole_year_of_his_calendar_and_crew_on_the_day() -> None:
    """a: always there. b: changed calendar on 1 February and has the new one for the whole year. c: crew A of
    a rotation, every second day from 2019-01-01, joined ten days before. An absence does not count."""
    plain, late = calendar(), calendar(exceptions=[(dt.date(2019, 6, 12), "HOLIDAY")])
    turns = calendar(rotation=True, rotation_cycle_days=2)
    cls = f5.resource_class("SKILL")
    a, b, c = (f5.member() for _ in range(3))
    for m in (a, b, c):
        skilled(m, cls)
        raise_pay(m, "1000")
    assign(a, plain)
    assign(b, plain)
    rewrite(b, valid_to=ON, status="ENDED")
    assign(b, late, valid_from=ON)
    assign(c, turns, crew_code="A", valid_from=ON - 10 * DAY)
    made = run(hr(), cls)
    turn = sum(1 for n in range(365) if (FIRST + n * DAY - OLD).days % 2 == 0)
    got = dict(LabourRateRunInput.objects.filter(run=made).values_list("member_id", "minutes"))
    assert got == {a.pk: 260 * 520, b.pk: 259 * 520, c.pk: turn * 520}
    assert made.total_minutes == (260 + 259 + turn) * 520


# ------------------------------------------------------------------------------------------------ refusals
@db
def test_a_due_pay_change_that_is_not_applied_yet_refuses_the_run() -> None:
    """REV-1282: nobody without the pay permission learns that somebody's pay changes."""
    cls, members = group("1000", "1000", "1000", "1000")
    who, plain = hr(), w.holder("hr.labour_rate.run")
    before = run(who, cls)
    f.approved_pay_request(members[1], ON + DAY, "7000")  # starts after the day
    f.pay_request(members[2], ON, "7000")  # nobody has approved it
    assert run(who, cls).total_minutes == before.total_minutes
    for m in members:
        f.approved_pay_request(m, ON - DAY if m == members[0] else ON, "2000")
    named = [f"member:{pk}" for pk in sorted(m.pk for m in members)]
    assert refused("LABOUR_DATA_PENDING", who, cls) == named
    assert refused("LABOUR_DATA_PENDING", plain, cls) == ["as_of"]
    with pytest.raises(AleekhanError) as info:
        run(plain, cls)
    assert info.value.transient  # REV-1359: the same key works once the change is applied
    told = f"{info.value.detail} {info.value.errors}".lower()
    assert not any(word in told for word in ("pay", "salary", "member", "change", "approv"))
    pay.apply_due_pay()
    after = run(who, cls)
    records = LabourRateRunInput.objects.filter(run=after).values_list(
        "pay_record__effective_from", flat=True
    )
    assert sorted(records) == [ON - DAY, ON, ON, ON]
    fin = w.holder(*w.COSTING)
    assert rate_of(fin, after).amount_rial == (D(8000) / after.total_minutes).quantize(D("0.0001"))


@db
def test_missing_data_refuse_the_run_and_only_a_reader_of_pay_is_told_who() -> None:
    cal = calendar()
    cls, members = group("1000", "1000", "1000", cal=cal)
    who, plain = hr(), w.holder("hr.labour_rate.run")
    stale = Who(who.user, caller(who.user, mfa=False))

    def both(reason: str, *named: WorkforceMember, first: dt.date | None = None) -> None:
        """``first`` = the day that the text names, to both; a member is never in it."""
        assert refused(reason, who, cls) == [f"member:{pk}" for pk in sorted(m.pk for m in named)]
        assert refused(reason, plain, cls) == ["as_of"]
        for one in (who, plain):
            with pytest.raises(AleekhanError) as info:
                run(one, cls)
            assert str(info.value.detail).endswith(f": {first}") if first else ": 20" not in str(info.value)
            assert not any(str(m.pk) in str(info.value.detail) for m in named)

    unpaid = person(cls, cal, None)
    both("LABOUR_PAY_MISSING", unpaid)
    raise_pay(unpaid, "5", ON + dt.timedelta(days=1))
    both("LABOUR_PAY_MISSING", unpaid)  # not in force yet
    raise_pay(m := person(cls, cal, None), "5")
    WorkforceMember.objects.filter(pk=unpaid.pk).update(status="INACTIVE")

    for period in ({"valid_from": ON + DAY}, {"valid_to": ON, "status": "ENDED"}):  # not on the day itself
        rewrite(m, **period)
        both("LABOUR_ASSIGNMENT_MISSING", m)
        rewrite(m, valid_from=OLD, valid_to=None, status="ACTIVE")

    for key, end, first in (("valid_to", LAST, LAST), ("valid_from", FIRST + DAY, FIRST)):  # one day short
        over: dict[str, Any] = {key: end}
        rewrite(members[0], calendar=calendar(**over))
        both("LABOUR_CALENDAR_NOT_APPROVED", members[0], first=first)
    ends = calendar(valid_to=dt.date(2019, 9, 1))
    rewrite(members[0], calendar=ends)
    rewrite(members[1], calendar=calendar(valid_to=dt.date(2019, 8, 1)))
    both("LABOUR_CALENDAR_NOT_APPROVED", *members[:2], first=dt.date(2019, 8, 1))
    rewrite(members[1], calendar=cal)
    short = calendar(exceptions=[(dt.date(2019, 5, 1), "SHORT_DAY"), (LAST + DAY, "SHORT_DAY")])
    rewrite(members[0], calendar=short)
    both("LABOUR_SHORT_DAY", members[0], first=dt.date(2019, 5, 1))
    empty = calendar(rotation=True, rotation_cycle_days=1 + 1)
    with w.unguarded() as cur:
        cur.execute("UPDATE resource_calendar_rotation_day SET shift_id = NULL")
    rewrite(members[0], calendar=empty, crew_code="A")
    both("LABOUR_NO_MINUTES", members[0])
    rewrite(members[0], calendar=cal, crew_code=None)
    assert run(who, cls).member_count == 4
    with pytest.raises(MfaRequired):
        run(stale, cls)


@db
def test_a_draft_calendar_and_a_replaced_one_do_not_count() -> None:
    cls, members = group("1000", "1000", "1000")
    with w.unguarded() as cur:
        cur.execute("UPDATE resource_calendar_revision SET status = 'SUPERSEDED'")
    assert len(refused("LABOUR_CALENDAR_NOT_APPROVED", hr(), cls)) == len(members)


@db
def test_a_wrong_class_or_day_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    who = hr()
    cls, _members = group("1000", "1000", "1000")
    assert refused("LABOUR_GROUP_EMPTY", who, f5.resource_class("SKILL")) == ["resource_class_id"]
    refused("LABOUR_GROUP_EMPTY", who, cls, OLD - dt.timedelta(days=1))  # nobody had the skill yet
    refused("RATE_CLASS_MISMATCH", who, f5.resource_class("MACHINE_CLASS"))
    for bad in (dt.date(2999, 1, 1), dt.date(1, 1, 1), "x"):
        refused("INVALID", who, cls, bad)
    refused("REQUIRED", who, cls, None)
    monkeypatch.setattr(labour_runs, "MAX_AMOUNT", D("0.001"))  # told to HR, never to Finance
    refused("INVALID", who, cls)


@db
def test_a_labour_rate_names_a_run_of_its_class_and_is_never_typed() -> None:
    cls, _members = group("1000", "1000", "1000")
    made, fin = run(hr(), cls), w.holder(*w.COSTING)
    other = f.rate_card("LABOUR")
    base: dict[str, Any] = {"effective_from": "2020-02-01", "reason": "x"}

    def no(reason: R10, card: RateCard, **over: Any) -> None:
        with pytest.raises(AleekhanError) as info:
            rates.propose_rate(fin.caller, card.pk, **base, **over)
        assert [e.code for e in info.value.errors] == [reason.value]

    no(R10.RATE_CLASS_MISMATCH, other, labour_rate_run_id=made.pk)
    no(R10.INVALID, other, labour_rate_run_id=uuid.uuid4())
    no(R10.INVALID, other, amount_rial="5")
    no(R10.INVALID, other, amount_rial="5", labour_rate_run_id=made.pk)
    no(R10.REQUIRED, other)
    no(R10.INVALID, f.rate_card("MACHINE"), labour_rate_run_id=made.pk, amount_rial="5")
    assert not RateRevision.objects.exists()


@db
def test_the_run_permission_goes_to_the_hr_officer_and_finance_decides_the_rate() -> None:
    cls, _members = group("1000", "1000", "1000")
    officer, cost, finance = (role_holder(r) for r in ("hr_officer", "cost_officer", "finance_manager"))
    for who in (cost, finance, role_holder("hr_manager"), role_holder("owner_admin")):
        with pytest.raises(AccessDenied):
            run(who, cls)
    made = run(officer, cls)
    with pytest.raises(AccessDenied):
        rate_of(officer, made)
    with pytest.raises(AccessDenied):
        labour_runs.list_labour_rate_runs(officer.caller)
    with pytest.raises(AccessDenied):
        rate_of(finance, made)
    rev = rate_of(cost, made)
    for who, error in ((cost, AccessDenied), (officer, AccessDenied)):
        with pytest.raises(error):
            rates.decide_rate(who.caller, rev.pk, decision="APPROVE", note="x", expected_version=1)
    both = w.holder(*w.COSTING)  # both permissions: still never the own proposal
    own = rate_of(both, made)
    with pytest.raises(AleekhanError) as info:
        rates.decide_rate(both.caller, own.pk, decision="APPROVE", note="x", expected_version=1)
    assert [e.code for e in info.value.errors] == ["APPROVER_IS_MAKER"]
    done = rates.decide_rate(finance.caller, rev.pk, decision="APPROVE", note="x", expected_version=1)
    assert done.status == "APPROVED"


# ------------------------------------------------------------------------------------------------ attacks
class Reader:
    """Finance, who knows from elsewhere who is in a group, their minutes, and when somebody got a rise. He
    takes every labour rate the system shows him and makes one equation of it: rate x minutes = sum of
    the pay."""

    def __init__(self) -> None:
        self.who = w.holder(*w.COSTING)

    def amounts(self) -> dict[uuid.UUID, Decimal]:
        out: dict[uuid.UUID, Decimal] = {}
        for card in read.list_rate_cards(self.who.caller, limit=200):
            for r in read.list_rate_revisions(self.who.caller, uuid.UUID(card["id"]), limit=200):
                assert ("amount_rial" in r) is (r["hidden_reason"] is None)
                assert r["reason"] == (SECRET if r["hidden_reason"] is None else REDACTED)
                if "amount_rial" in r:
                    out[uuid.UUID(r["labour_rate_run_id"])] = D(r["amount_rial"])
        return out

    def sums(self, amounts: dict[uuid.UUID, Decimal]) -> dict[uuid.UUID, Decimal]:
        runs = LabourRateRun.objects.in_bulk(amounts)
        return {pk: amount * runs[pk].total_minutes for pk, amount in amounts.items()}


def attack(
    runs: Sequence[LabourRateRun], weights: Sequence[int | Decimal], pay: str, plus: int = 0
) -> list[LabourRateRun]:
    """``weights`` x the runs (and ``plus``) gives ``pay``. With all amounts the attack works; with what
    Finance is shown one of the runs it needs is missing. Returns the hidden ones."""
    finance = Reader()
    for n, made in enumerate(runs, 1):
        rate_of(finance.who, made, f"2020-02-{n:02d}")
    stored = RateRevision.objects.filter(labour_rate_run__isnull=False)
    everything = finance.sums(dict(stored.values_list("labour_rate_run_id", "amount_rial")))
    found = sum((k * everything[r.pk] for k, r in zip(weights, runs, strict=True)), D(plus))
    slack = sum((abs(k) * r.total_minutes for k, r in zip(weights, runs, strict=True)), D(0))
    slack *= D("0.00005")
    assert abs(found - D(pay)) <= slack < D(pay) / 100, (found, pay, slack)  # the attack itself is real
    shown = finance.amounts()
    hidden = [r for r in runs if r.pk not in shown]
    assert hidden, "Finance has every equation of the attack"
    listed = {i["id"]: i for i in labour_runs.list_labour_rate_runs(finance.who.caller, limit=200)}
    for r in runs:
        item = listed[str(r.pk)]
        assert set(item) == {"id", "resource_class_id", "as_of", "hidden", "hidden_reason"}
        assert (item["hidden"], item["hidden_reason"]) == (
            (True, "COMPARISON") if r in hidden else (False, None)
        )
    return hidden


PAYS = ("7100000", "8200000", "9300000", "6400000")
SEVEN = (*PAYS, "6600000", "7700000", "5500000")
D1, D2 = dt.date(2020, 1, 10), dt.date(2020, 1, 20)


def general_rise(
    members: Sequence[WorkforceMember], days: Sequence[dt.date], factor: str = "1.2", fixed: int = 0
) -> None:
    for m, value, start in zip(members, SEVEN, days, strict=False):
        raise_pay(m, str(int(D(value) * D(factor)) + fixed), start)


@db
def test_attack_one_joiner() -> None:
    cal = calendar()
    cls, _members = group(*PAYS, cal=cal)
    who = hr()
    before = run(who, cls)
    person(cls, cal, "5500000")
    after = run(who, cls)
    assert attack([before, after], [-1, 1], "5500000") == [after]


@db
def test_attack_one_joiner_between_two_days_of_one_year_and_over_the_new_year() -> None:
    """Every run of one Jalali year has the same minutes per person, so the two rates compare directly. In
    the next year the minutes are others, and the comparison works as well."""
    cal = calendar()
    cls, _members = group(*PAYS, cal=cal)
    joined = dt.date(2020, 1, 15)
    skilled(joiner := f5.member(), cls, since=joined)
    assign(joiner, cal, valid_from=joined)
    raise_pay(joiner, "5500000", joined)
    who = hr()
    early, same = run(who, cls, f.D0), run(who, cls, f.D0 + DAY)
    later, next_year = run(who, cls, ON), run(who, cls, dt.date(2020, 4, 1))
    assert early.total_minutes == same.total_minutes == 4 * 260 * 520
    assert (later.total_minutes, next_year.total_minutes) == (5 * 260 * 520, 5 * 261 * 520)
    assert (early.reveals_pay, same.reveals_pay) == (False, False)
    hidden = [later, next_year]
    assert attack([early, same, later, next_year], [-1, 0, 1, 0], "5500000") == hidden
    with w.unguarded():
        RateRevision.objects.all().delete()
    assert attack([early, same, later, next_year], [0, -1, 0, 1], "5500000") == hidden


@db
def test_attack_one_leaver() -> None:
    cls, members = group(*PAYS)
    who = hr()
    before = run(who, cls)
    WorkforceMember.objects.filter(pk=members[0].pk).update(status="INACTIVE")
    after = run(who, cls)
    assert attack([before, after], [1, -1], PAYS[0]) == [after]


@db
def test_attack_one_pay_rise() -> None:
    cls, members = group(*PAYS)
    who = hr()
    before = run(who, cls)
    raise_pay(members[0], "8000000", ON)
    after = run(who, cls)
    assert after.member_count == before.member_count
    assert attack([before, after], [-1, 1], "900000") == [after]  # the rise of one person


@db
def test_attack_two_overlapping_groups_with_different_minutes() -> None:
    one, two = calendar(), calendar(exceptions=[(ON, "HOLIDAY")])
    cls, members = group(*PAYS, cal=one)
    rewrite(members[1], calendar=two)
    other = f5.resource_class("SKILL")
    for m in members[1:]:
        skilled(m, other)
    who = hr()
    first, second = run(who, cls), run(who, other)
    assert first.total_minutes - second.total_minutes == 260 * 520
    assert attack([first, second], [1, -1], PAYS[0]) == [second]


@db
def test_attack_three_runs_where_no_two_are_enough() -> None:
    """a+b+c+d and e+f+g+h against a+..+g: only the three together give h."""
    cal = calendar()
    left, ms = group(*PAYS, cal=cal)
    right, ns = group("6600000", "7700000", "8800000", "5100000", cal=cal)
    third = f5.resource_class("SKILL")
    for m in (*ms, *ns[:3]):
        skilled(m, third)
    who = hr()
    runs = [run(who, c) for c in (left, right, third)]
    assert attack(runs, [1, 1, -1], "5100000") == [runs[2]]


@db
@pytest.mark.parametrize("days", [[D1] * 6, [D1] * 3 + [D2] * 3])
def test_attack_a_known_general_rise_that_one_person_did_not_get(days: list[dt.date]) -> None:
    """REV-1241: (1.2 x sum 1 - sum 2) / 0.2, also when the rise starts on different days."""
    cls, members = group(*SEVEN)
    who = hr()
    before = run(who, cls, f.D0)
    general_rise(members[:6], days)
    after = run(who, cls)
    assert attack([before, after], [6, -5], SEVEN[6]) == [after]


@db
def test_attack_a_later_record_without_a_change() -> None:
    """REV-1242 (b): three of them have one record more, with the same pay."""
    cls, members = group(*SEVEN)
    who = hr()
    before = run(who, cls, f.D0)
    general_rise(members[:6], [D1] * 6)
    general_rise(members[:3], [D2] * 3)
    after = run(who, cls)
    assert attack([before, after], [6, -5], SEVEN[6]) == [after]


@db
def test_attack_another_percentage_for_one_person() -> None:
    """REV-1242 (a): everybody 20 % on one day, one person 25 %."""
    cls, members = group(*SEVEN)
    who = hr()
    before = run(who, cls, f.D0)
    general_rise(members[:6], [D1] * 6)
    raise_pay(members[6], "6875000", D1)
    after = run(who, cls)
    assert attack([before, after], [-24, 20], SEVEN[6]) == [after]


@db
def test_attack_a_rise_with_a_fixed_amount() -> None:
    """Six get 10 % and 500,000, one nothing."""
    cls, members = group(*SEVEN)
    who = hr()
    before = run(who, cls, f.D0)
    general_rise(members[:6], [D1] * 6, "1.1", 500_000)
    after = run(who, cls)
    assert attack([before, after], [11, -10], SEVEN[6], plus=30_000_000) == [after]


@db
def test_attack_a_general_rise_overlapping_groups_and_three_runs() -> None:
    """a+b+c+d before the rise, e+f+g+h and a+..+g after it: only the three together give h."""
    cal = calendar()
    left, ms = group(*PAYS, cal=cal)
    right, ns = group("6600000", "7700000", "5500000", "5100000", cal=cal)
    third = f5.resource_class("SKILL")
    for m in (*ms, *ns[:3]):
        skilled(m, third)
    who = hr()
    runs = [run(who, left, f.D0)]
    general_rise([*ms, *ns[:3]], [D1, D2] * 4)
    raise_pay(ns[3], "6120000", D1)
    runs += [run(who, right), run(who, third)]
    assert attack(runs, [D("1.2"), 1, -1], "6120000") == [runs[2]]


@db
def test_a_general_rise_for_everybody_and_no_change_stay_visible(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The ordinary year of a group. Each pay record is decrypted once per run, and no pay is written down."""
    caplog.set_level("DEBUG")
    cls, members = group(*SEVEN)
    who = hr()
    runs = [run(who, cls, f.D0), run(who, cls, f.D0 + DAY)]
    general_rise(members, [D1, D2] * 3 + [D1])
    runs += [run(who, cls)]
    opened: list[uuid.UUID] = []
    real = vault.unseal

    def unseal(sealed: Any, *, key_ref: str, request_id: uuid.UUID) -> Decimal:
        opened.append(request_id)
        return real(sealed, key_ref=key_ref, request_id=request_id)

    monkeypatch.setattr(vault, "unseal", unseal)
    runs += [run(who, cls)]
    assert [r.reveals_pay for r in runs] == [False] * 4
    assert len(opened) == len(set(opened)) == 14  # seven old and seven new records
    written = [json.dumps(row, default=str) for row in AuditEvent.objects.values()]
    written += [json.dumps(row, default=str) for row in OutboxEvent.objects.values()]
    written += [r.getMessage() for r in caplog.records]
    pays = {*SEVEN, *(str(int(D(v) * D("1.2"))) for v in SEVEN)}
    assert not [p for p in pays if any(p in line for line in written)]


@db
def test_the_order_of_the_runs_does_not_matter_and_a_hidden_run_hides_no_other() -> None:
    cal = calendar()
    cls, _members = group(*PAYS, cal=cal)
    who = hr()
    first = run(who, cls)
    person(cls, cal, "5500000")
    joined = run(who, cls)
    apart, _others = group("1000000", "2000000", "3000000", cal=cal)
    free = run(who, apart)
    again = run(who, cls)  # still one person more than the visible one
    for _ in range(2):  # now three more than the visible one, two more than the hidden ones
        person(cls, cal, "4000000")
    later = run(who, cls)
    got = [r.reveals_pay for r in (first, joined, free, again, later)]
    assert got == [False, True, False, True, False]


@db
def test_the_same_run_again_tells_nothing_new_and_stays_visible() -> None:
    cls, _members = group(*PAYS)
    who = hr()
    runs = [run(who, cls), run(who, cls), run(who, cls, f.D0)]
    assert len({r.pk for r in runs}) == 3 and not any(r.reveals_pay for r in runs)
    assert runs[0].input_hash == runs[1].input_hash != runs[2].input_hash
    finance = Reader()
    for n, made in enumerate(runs, 1):
        rate_of(finance.who, made, f"2020-02-{n:02d}")
    assert len(set(finance.sums(finance.amounts()).values())) == 1


@db
@pytest.mark.parametrize("size", [1, 2])
def test_a_small_group_is_hidden_as_before(size: int) -> None:
    cls, _members = group(*PAYS[:size])
    made = run(hr(), cls)
    assert (made.small_group, made.reveals_pay) == (True, True)
    finance = Reader()
    rate_of(finance.who, made)
    assert finance.amounts() == {}
    (item,) = labour_runs.list_labour_rate_runs(finance.who.caller)
    assert (item["hidden"], item["hidden_reason"]) == (True, "SMALL_GROUP")


@db
def test_the_outcome_never_changes() -> None:
    from django.db import DatabaseError, transaction

    cls, _members = group(*PAYS)
    made = run(hr(), cls)
    with pytest.raises(DatabaseError), transaction.atomic():
        LabourRateRun.objects.filter(pk=made.pk).update(reveals_pay=True)
    with pytest.raises(DatabaseError), transaction.atomic():
        f.labour_run(cls, list(PayRecord.objects.all()), small_group=True, reveals_pay=False)


# ------------------------------------------------------------------------------------------------ over HTTP
@pytest.fixture
def http(api_db: None, clear_cache: None) -> None:
    phase06_world.catalogue()


@pytest.mark.django_db(transaction=True)
def test_the_whole_way_over_http_with_a_rate_nobody_in_finance_sees(
    http: None,
) -> None:
    """HR runs, the cost officer proposes, the finance manager approves without the amount; an estimate with
    it has no figure at all for them, and with a visible rate it is complete."""
    officer, cost, finance = (
        Session.of(role_holder(r)) for r in ("hr_officer", "cost_officer", "finance_manager")
    )
    world = w.world(members=3)  # its labour rate is 10 from 2020-01-01
    assert world.labour is not None
    card, cls = world.labour.card, world.labour.card.resource_class
    assert cls is not None
    cal = calendar()
    for r in LabourRateRunInput.objects.filter(run=world.labour.labour_rate_run).select_related("member"):
        skilled(r.member, cls)
        assign(r.member, cal)
    joiner = person(cls, cal, "7654321")

    overhead = cost.do("createCostRateCard", {
        "code": "SYN-OVH", "name_fa": "سربار ساختگی", "kind": "OVERHEAD", "overhead_driver": "LABOUR_MINUTE",
    })  # fmt: skip
    typed = {"amount_rial": "4", "effective_from": "2020-01-01", "reason": SECRET}
    rev = cost.do("proposeCostRateRevision", typed, target=overhead["id"])
    cost.fail("decideCostRateRevision", YES, status=403, target=rev["id"], version=1)
    finance.do("decideCostRateRevision", YES, target=rev["id"], version=1)
    # 216.8 of w.world + overhead 3.75 min at 4 = 15
    est = finance.ask("getEstimate", target=cost.do("createEstimate", world.body)["id"])
    assert (est["total_amount_rial"], est["rule_version"]) == ("231.8", "p10-standard-cost-4")

    for who in (cost, finance):
        who.fail("createLabourRateRun", {"resource_class_id": str(cls.pk), "as_of": "2020-02-01"}, status=403)
    made = officer.do("createLabourRateRun", {"resource_class_id": str(cls.pk), "as_of": "2020-02-01"})
    assert (made["member_count"], made["hidden_reason"]) == (4, "COMPARISON")
    items = cost.ask("listLabourRateRuns", query={"resource_class_id": str(cls.pk)})["items"]
    assert {(i["id"], i["hidden"]) for i in items} == {
        (made["id"], True), (str(world.labour.labour_rate_run_id), False),
    }  # fmt: skip
    assert cost.ask("listLabourRateRuns", query={"resource_class_id": str(uuid.uuid4())})["items"] == []

    offer = {"labour_rate_run_id": made["id"], "effective_from": "2020-02-02", "reason": SECRET}
    rev = cost.do("proposeCostRateRevision", offer, target=card.pk)
    seen = finance.ask("listCostRateRevisions", target=card.pk)["items"]
    done = finance.do("decideCostRateRevision", YES, target=rev["id"], version=rev["row_version"])
    assert done["status"] == "APPROVED"
    for shown in (rev, next(r for r in seen if r["id"] == rev["id"]), done):
        assert "amount_rial" not in shown and shown["hidden_reason"] == "COMPARISON"
        assert shown["reason"] == REDACTED and shown["small_group"] is False

    # total minus visible lines: no line, no total, not even the overhead that has the labour minutes in it
    for who in (cost, finance):
        first = cost.do("createEstimate", {**world.body, "as_of": "2020-02-02"})
        for body in (first, who.ask("getEstimate", target=first["id"]),
                     *(e for e in who.ask("listEstimates")["items"] if e["id"] == first["id"])):  # fmt: skip
            assert body["completeness"] == "COMPLETE" and body["problem_count"] == 0
            assert not {"lines", "total_amount_rial", "unit_cost_rial"} & set(body)

    # nothing that was stored or sent on the way holds a pay value, a rate, a member or a count
    amount = RateRevision.objects.get(pk=rev["id"]).amount_rial
    texts = [
        *(json.dumps([a.before, a.after, a.scope, a.reason]) for a in AuditEvent.objects.all()),
        *(json.dumps(o.payload) for o in OutboxEvent.objects.all()),
        *(json.dumps(i.response_body, default=str) for i in IdempotencyRecord.objects.all()),
    ]
    assert len(texts) > 20
    for text in texts:
        assert "7654321" not in text and f"{amount:f}" not in text and f"{amount.normalize():f}" not in text
    written = json.dumps([a.after for a in AuditEvent.objects.filter(action="hr.labour_rate_run.create")])
    assert str(joiner.pk) not in written and "member_count" not in written and "reveals" not in written
    (event,) = OutboxEvent.objects.filter(event_type="hr.labour_rate_run.created")
    assert set(event.payload) == {"id", "resource_class_id"}
    assert not PayAccessLog.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_repeated_request_makes_one_run(http: None) -> None:
    cls, _members = group("1000", "1000", "1000")
    who, key = hr(), uuid.uuid4()
    body = {"resource_class_id": str(cls.pk), "as_of": ON.isoformat()}
    first = hr_commands.run(who.caller, key=key, operation="createLabourRateRun", body=body)
    again = hr_commands.run(who.caller, key=key, operation="createLabourRateRun", body=body)
    assert again.replayed and again.response.body == first.response.body
    assert LabourRateRun.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_a_person_starts_a_few_runs_a_minute(http: None, settings: Any) -> None:
    """REV-1336: a limit of its own, per person, and it does not touch other work."""
    settings.ALEEKHAN_THROTTLE_RATES = {**settings.ALEEKHAN_THROTTLE_RATES, "labour_run": "2/min"}
    cls, _members = group("1000", "1000", "1000")
    body = {"resource_class_id": str(cls.pk), "as_of": ON.isoformat()}
    one, two = (Session.of(role_holder("hr_officer")) for _ in range(2))
    for status in (201, 201, 429):
        one.ask("createLabourRateRun", body, status=status)
    one.ask("listHrMembers")
    two.ask("createLabourRateRun", body, status=201)
    assert LabourRateRun.objects.count() == 3


@db
def test_a_run_is_computed_again_from_its_records_and_a_changed_one_is_refused() -> None:
    cls, _members = group("1000", "1000", "1000")
    made = run(hr(), cls)
    records = LabourRateRunInput.objects.filter(run=made).select_related("pay_record")
    pay = sum(
        vault.unseal(
            i.pay_record.salary_value_encrypted, key_ref=i.pay_record.salary_value_key_ref,
            request_id=i.pay_record.source_request_id,
        )
        for i in records
    )  # fmt: skip
    assert abs(Fraction(labour_runs.amount(made)) - Fraction(pay) / Fraction(made.total_minutes)) <= Fraction(
        1, 20000
    )
    with w.unguarded() as cur:
        cur.execute("UPDATE hr_labour_rate_run_input SET minutes = minutes + 3 - 2 * seq WHERE seq < 3")
    with pytest.raises(Exception, match="do not give its hash"):
        labour_runs.amount(made)
