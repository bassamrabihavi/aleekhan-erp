"""A stop of an earlier day that nobody recorded (packet part 4, question 10 (a), PROVISIONAL): the production
manager records it with a reason, it is marked, and the figures of that day follow (synthetic data)."""

from __future__ import annotations

import datetime as dt
from types import MappingProxyType
from typing import Any

import pytest
from django.db import transaction
from django.db.utils import DatabaseError

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, NotFound, ValidationFailed
from platform_core.maintenance.models import Downtime
from platform_core.production import downtimes, p7common, performance, policy, shifts
from platform_core.production import models as m
from platform_core.production.refusals import LATE_STOP, R7

from .phase07_floor import Doubles, as_owner, days_ago, doubles, new_line, refuses, settle, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, open_shift
from .test_phase07_orders import WHY, logged, sent

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db
MINUTE = dt.timedelta(minutes=1)
DAY = dt.timedelta(days=1)


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    return Plant(CHAIN).running(6)


@pytest.fixture
def day(plant: Plant) -> m.ShiftInstance:
    """The shift of the day before yesterday, handed over by nobody."""
    return days_ago(open_shift(plant), 2)


def late(p: Plant, at: dt.datetime, minutes: int | None = 10, **over: Any) -> m.ProductionDowntime:
    given: dict[str, Any] = {
        "line_id": p.line.pk,
        "started_at": at,
        "ended_at": None if minutes is None else at + minutes * MINUTE,
        "late_reason": WHY,
    }
    given |= over
    if "reason_code_id" not in given:
        given["reason_code_id"] = f7.reason("LINE_STOP").pk
    return downtimes.start_downtime(given.pop("caller", p.pm), **given)


def test_the_production_manager_records_it_and_it_is_marked(plant: Plant, day: m.ShiftInstance) -> None:
    d = late(plant, day.planned_start_at)
    settle()
    assert (d.status, d.late_reason, d.recorded_by_id) == ("RESOLVED", WHY, plant.pm.user_id)
    assert d.ended_at == d.started_at + 10 * MINUTE
    for step in ("start", "resolve"):
        assert logged(f"production.downtime.{step}") == 1
    assert sent("production.downtime.started") == sent("production.downtime.resolved") == 1
    runs = late(plant, day.planned_start_at + 20 * MINUTE, None)  # it still runs: the line ends it
    settle()
    assert (runs.status, runs.ended_at) == ("OPEN", None)
    done = downtimes.resolve_downtime(plant.sup, runs.pk, expected_version=runs.row_version)
    assert (done.status, done.late_reason) == ("RESOLVED", WHY)


@pytest.mark.parametrize("handed_over", [False, True])
def test_nobody_else_may(plant: Plant, day: m.ShiftInstance, handed_over: bool) -> None:
    if handed_over:
        shifts.submit_handover(plant.sup, day.pk, expected_version=day.row_version)
    at = day.planned_start_at
    for caller, how in ((plant.operator, AccessDenied), (supervisor(new_line()), NotFound)):
        with pytest.raises(how):
            late(plant, at, caller=caller)
    for over in ({}, {"late_reason": None, "ended_at": None}):  # with and without saying that it is late
        with refuses(R7.REVERSAL_WINDOW_CLOSED):
            late(plant, at, caller=plant.sup, **over)
    assert m.ProductionDowntime.objects.count() == 0
    assert late(plant, at).late_reason == WHY


def test_what_a_late_stop_refuses(plant: Plant, day: m.ShiftInstance) -> None:
    at, now = day.planned_start_at, db_now()
    late(plant, at + 30 * MINUTE)
    count = m.ProductionDowntime.objects.count()
    with refuses(R7.REQUIRED):
        late(plant, at, late_reason=None)
    for wrong in ("", "  ", "ab"):
        with pytest.raises(ValidationFailed):
            late(plant, at, late_reason=wrong)
    for over in ({"ended_at": at}, {"ended_at": now + DAY}, {"started_at": now + DAY, "ended_at": None}):
        with refuses(R7.INVALID):
            late(plant, at, **over)
    with refuses(R7.INVALID):  # before the first day the line ever worked
        late(plant, at - 5 * DAY)
    with refuses(R7.INVALID):  # today is recorded as always
        late(plant, now - dt.timedelta(microseconds=1), None)
    with refuses(R7.INVALID):
        late(plant, now - dt.timedelta(microseconds=1), None, late_reason=None, ended_at=now)
    assert m.ProductionDowntime.objects.count() == count


def test_it_lies_over_no_recorded_stop_of_the_line(plant: Plant, day: m.ShiftInstance) -> None:
    at = day.planned_start_at + 60 * MINUTE
    mine = late(plant, at)
    for start, minutes in ((-5, 6), (0, 10), (3, 2), (9, 5), (-5, 30), (-5, None)):
        with refuses(R7.STOP_OVERLAPS):
            late(plant, at + start * MINUTE, minutes)
    late(plant, at - 5 * MINUTE, 5)  # they may touch
    late(plant, at + 10 * MINUTE, 5)
    with as_owner():
        m.ProductionDowntime.objects.filter(pk=mine.pk).update(status="CANCELLED", ended_at=None)
    assert late(plant, at).status == "RESOLVED"  # a cancelled one is none
    other = Plant(CHAIN).running(6)
    days_ago(open_shift(other), 2)
    assert late(other, at).status == "RESOLVED"  # nor is one of another line


def test_the_figures_of_that_day_follow(plant: Plant, day: m.ShiftInstance) -> None:
    begin(plant)
    with as_owner():
        m.ActivityParticipant.objects.update(from_at=day.planned_start_at)

    def minutes(shift: m.ShiftInstance) -> tuple[Any, Any]:
        (row,) = performance.shift_performance(plant.pm, shift.pk)[1]
        return row.excluded_min, row.undecided_min

    before = minutes(day)
    today = open_shift(plant)
    outside = f7.reason("LINE_STOP", outside_operator_control=True)
    late(plant, day.planned_start_at + MINUTE, 15, reason_code_id=outside.pk)
    after = minutes(day)
    assert (after[0] - before[0], after[1]) == (15, before[1])
    assert minutes(today)[0] == 0


def test_the_stop_of_a_machine_is_named_too(plant: Plant, day: m.ShiftInstance) -> None:
    at, needs = day.planned_start_at, f7.reason("LINE_STOP", needs_machine=True)
    with refuses(R7.MACHINE_DOWNTIME_REQUIRED):
        late(plant, at, reason_code_id=needs.pk)
    broken = Downtime.objects.create(
        machine=f5.machine(user(), home_line=plant.line),
        kind="BREAKDOWN",
        reason_text=WHY,
        start_at=at,
        recorded_by=user(),
    )
    d = late(plant, at, reason_code_id=needs.pk, machine_downtime_id=broken.pk)
    assert d.machine_downtime_id == broken.pk


def test_one_line_of_the_policy_switches_it_off(
    plant: Plant, day: m.ShiftInstance, monkeypatch: pytest.MonkeyPatch
) -> None:
    marked = late(plant, day.planned_start_at)
    left = {k: v for k, v in policy.IN_FORCE.options.items() if k != LATE_STOP}
    monkeypatch.setattr(p7common, "IN_FORCE", policy.Policy(MappingProxyType(left)))
    at = day.planned_start_at + 30 * MINUTE
    with refuses(R7.LATE_STOP_RULE_NOT_APPROVED):
        late(plant, at)
    # DEC-154 alone again: the shift nobody handed over
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        late(plant, at, None, late_reason=None, caller=plant.sup)
    assert late(plant, at, None, late_reason=None).late_reason == ""
    marked.refresh_from_db()
    assert marked.late_reason == WHY


def test_the_database_holds_it_too(plant: Plant, day: m.ShiftInstance) -> None:
    d = late(plant, day.planned_start_at)
    settle()
    cause = f7.reason("LINE_STOP")

    def row(at: dt.datetime, why: str = WHY) -> None:
        with transaction.atomic():
            m.ProductionDowntime.objects.create(
                line=plant.line, reason_code=cause, started_at=at, late_reason=why, recorded_by=user()
            )
            settle()

    for name, at in (("late_overlap", d.started_at - MINUTE), ("late_past", db_now() + DAY)):
        with pytest.raises(DatabaseError, match=name):
            row(at)
    with pytest.raises(DatabaseError, match="ck_production_downtime_late"):
        row(d.started_at - DAY, "ab")
    with pytest.raises(DatabaseError), transaction.atomic():
        m.ProductionDowntime.objects.filter(pk=d.pk).update(late_reason="")
