"""A stop of an earlier day that nobody recorded (DEC-159 (a), PROVISIONAL): the production
manager records it with a reason, it is marked, and the figures of that day follow (synthetic data)."""

from __future__ import annotations

import datetime as dt
from types import MappingProxyType
from typing import Any

import pytest
from django.db import transaction
from django.db.models.functions import Now
from django.db.utils import DatabaseError

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, NotFound, ValidationFailed, VersionConflict
from platform_core.maintenance import register
from platform_core.maintenance.models import Downtime
from platform_core.production import downtimes, p7common, performance, policy, shifts
from platform_core.production import models as m
from platform_core.production.refusals import LATE_STOP, R7, VOID_STOP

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


def test_the_stop_of_a_machine_it_names_ran_at_the_same_time(plant: Plant, day: m.ShiftInstance) -> None:
    """REV-1217: the minutes are those of the machine, so another day would change."""
    at = day.planned_start_at + 60 * MINUTE
    needs = f7.reason("LINE_STOP", needs_machine=True)
    machine = f5.machine(user(), home_line=plant.line)

    def broken(start: int, end: int | None) -> Downtime:
        """From ``start`` to ``end`` minutes after the late stop begins; None: it still stands."""
        over: dict[str, Any] = {}
        if end is not None:
            over = {"status": "RELEASED", "actual_recovery_at": at + end * MINUTE, "released_by": user()}
        with as_owner():
            return Downtime.objects.create(
                machine=machine,
                kind="BREAKDOWN",
                reason_text=WHY,
                start_at=at + start * MINUTE,
                recorded_by=user(),
                **over,
            )

    def stop(d: Downtime, minutes: int | None = 10) -> m.ProductionDowntime:
        return late(plant, at, minutes, reason_code_id=needs.pk, machine_downtime_id=d.pk)

    before = m.ProductionDowntime.objects.count()
    for start, end in ((-30, -10), (-30, 0), (10, 20), (10, None), (24 * 60, None)):  # touching is not enough
        d = broken(start, end)
        with refuses(R7.INVALID, field="machine_downtime_id"):
            stop(d)
        with pytest.raises(DatabaseError, match="ck_production_downtime_late_machine"), transaction.atomic():
            m.ProductionDowntime.objects.create(
                line=plant.line,
                reason_code=needs,
                started_at=at,
                late_reason=WHY,
                machine_downtime=d,
                recorded_by=user(),
            )
            rows = m.ProductionDowntime.objects.filter(machine_downtime=d)
            rows.update(status="RESOLVED", ended_at=at + 10 * MINUTE)
            settle()
    assert m.ProductionDowntime.objects.count() == before
    for start, end in ((-30, 1), (9, 30), (2, 5), (-5, None)):
        with transaction.atomic():
            assert stop(broken(start, end)).status == "RESOLVED"
            settle()
            transaction.set_rollback(True)
    with refuses(R7.INVALID):  # over before the stop began
        stop(broken(-30, -10), None)
    assert stop(broken(30, None), None).status == "OPEN"  # the stop still runs, so it reaches every later one


def test_a_late_stop_that_gets_its_end_later_is_asked_again(plant: Plant, day: m.ShiftInstance) -> None:
    """REV-1941: recorded while it still ran, with a machine that stood only today, and ended before that."""
    needs = f7.reason("LINE_STOP", needs_machine=True, outside_operator_control=True)
    machine, today = f5.machine(user(), home_line=plant.line), open_shift(plant)
    begin(plant)
    with as_owner():
        m.ProductionActivity.objects.update(machine=machine)
        m.ActivityParticipant.objects.update(from_at=today.planned_start_at)
        broken = Downtime.objects.create(
            machine=machine,
            kind="BREAKDOWN",
            reason_text=WHY,
            start_at=today.planned_start_at,
            recorded_by=user(),
        )

    def minutes() -> Any:
        (row,) = performance.shift_performance(plant.pm, today.pk)[1]
        return row.excluded_min

    def runs() -> m.ProductionDowntime:
        d = late(plant, day.planned_start_at, None, reason_code_id=needs.pk, machine_downtime_id=broken.pk)
        settle()
        return d

    def end(d: m.ProductionDowntime, at: dt.datetime) -> m.ProductionDowntime:
        return downtimes.resolve_downtime(plant.sup, d.pk, ended_at=at, expected_version=d.row_version)

    d = runs()
    for at in (d.started_at + 5 * MINUTE, broken.start_at):  # touching is not enough
        with refuses(R7.INVALID, field="ended_at"):
            end(d, at)
        with pytest.raises(DatabaseError, match="ck_production_downtime_late_machine"), transaction.atomic():
            m.ProductionDowntime.objects.filter(pk=d.pk).update(status="RESOLVED", ended_at=at)
            settle()
    d.refresh_from_db()
    assert d.status == "OPEN"
    # the wrong machine: the production manager cancels it, also when that machine ran again before the stop
    with as_owner():
        Downtime.objects.filter(pk=broken.pk).update(
            start_at=d.started_at - 20 * MINUTE,
            status="RELEASED",
            actual_recovery_at=d.started_at - 10 * MINUTE,
            released_by=user(),
        )
    downtimes.cancel_downtime(plant.pm, d.pk, reason=WHY, expected_version=d.row_version)
    settle()
    with as_owner():
        Downtime.objects.filter(pk=broken.pk).update(
            start_at=today.planned_start_at, status="OPEN", actual_recovery_at=None, released_by=None
        )
    assert minutes() == 0
    # the right machine: the end lies in its stop
    done = end(runs(), broken.start_at + MINUTE)
    settle()
    assert done.status == "RESOLVED"


@pytest.mark.parametrize("gone", ["released", "cancelled"])
def test_a_late_stop_that_still_runs_ends_when_its_machine_is_gone(
    plant: Plant, day: m.ShiftInstance, gone: str
) -> None:
    """REV-2102: no end could lie in the stop of the machine any more, and the line stays able to end it. It
    counts for nobody, and the row says so (REV-2103)."""
    needs = f7.reason("LINE_STOP", needs_machine=True, outside_operator_control=True)
    at = day.planned_start_at + 60 * MINUTE
    broken = Downtime.objects.create(
        machine=f5.machine(user(), home_line=plant.line),
        kind="BREAKDOWN",
        reason_text=WHY,
        start_at=day.planned_start_at,
        recorded_by=user(),
    )
    d = late(plant, at, None, reason_code_id=needs.pk, machine_downtime_id=broken.pk)
    settle()
    assert performance.counts_for_people(d)
    left: dict[str, Any] = {"status": "CANCELLED", "cancel_reason": WHY, "start_at": at + 20 * MINUTE}
    if gone == "released":
        left = {"status": "RELEASED", "actual_recovery_at": at - 30 * MINUTE, "released_by": user()}
    with as_owner():
        Downtime.objects.filter(pk=broken.pk).update(**left)
    with refuses(R7.INVALID, field="ended_at"):  # a stop still ends after it began
        downtimes.resolve_downtime(plant.sup, d.pk, ended_at=at, expected_version=d.row_version)
    done = downtimes.resolve_downtime(
        plant.sup, d.pk, ended_at=at + 10 * MINUTE, expected_version=d.row_version
    )
    settle()
    assert done.status == "RESOLVED" and not performance.counts_for_people(
        m.ProductionDowntime.objects.get(pk=d.pk)
    )
    # a new late stop is asked as before: also the database takes no machine that ran again
    if gone == "released":
        with refuses(R7.INVALID, field="machine_downtime_id"):
            late(plant, at + 20 * MINUTE, None, reason_code_id=needs.pk, machine_downtime_id=broken.pk)


def test_a_late_stop_ends_beside_a_stop_of_today(plant: Plant, day: m.ShiftInstance) -> None:
    """Only the machine is asked again: a stop recorded in time while the late one ran hinders nobody."""
    runs = late(plant, day.planned_start_at, None)
    settle()
    plain = downtimes.start_downtime(
        plant.sup, line_id=plant.line.pk, reason_code_id=f7.reason("LINE_STOP").pk
    )
    runs = downtimes.resolve_downtime(plant.sup, runs.pk, expected_version=runs.row_version)
    settle()
    assert (runs.status, plain.status) == ("RESOLVED", "OPEN")


def test_a_machine_released_before_the_late_stop_that_names_it(plant: Plant, day: m.ShiftInstance) -> None:
    """The machine still stood when the stop was recorded; then Maintenance releases it with the time at which
    it really ran again, a day before that stop. Maintenance is not hindered, and no other day gets minutes
    from the stop (the rest of REV-1941)."""
    begin(plant)
    with as_owner():
        m.ActivityParticipant.objects.update(from_at=day.planned_start_at)
        machine = f5.machine(user(), home_line=plant.line)
        m.ProductionActivity.objects.update(machine=machine)
    broken = Downtime.objects.create(
        machine=machine,
        kind="BREAKDOWN",
        reason_text=WHY,
        start_at=day.planned_start_at,
        recorded_by=user(),
    )
    needs = f7.reason("LINE_STOP", needs_machine=True, outside_operator_control=True)
    mine = late(plant, day.planned_start_at + DAY, reason_code_id=needs.pk, machine_downtime_id=broken.pk)
    settle()

    def released(at: dt.datetime) -> Any:
        with transaction.atomic():
            register.release_downtime(
                with_role("maintenance_officer")[1],
                broken.pk,
                expected_version=broken.row_version,
                actual_recovery_at=at,
            )
            settle()
            (row,) = performance.shift_performance(plant.pm, day.pk)[1]
            stop = m.ProductionDowntime.objects.get(pk=mine.pk)
            assert performance.counts_for_people(stop) == (row.excluded_min > 0)
            transaction.set_rollback(True)
        return row.excluded_min

    assert released(mine.started_at + MINUTE) > 10  # it stood then: its minutes are those of the machine
    assert released(mine.started_at) == released(day.planned_start_at + 10 * MINUTE) == 0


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


# --------------------------------------------------------------- a late stop that was entered wrongly
def void(p: Plant, d: m.ProductionDowntime, **over: Any) -> m.ProductionDowntime:
    given: dict[str, Any] = {"reason": "SYN wrong time", "expected_version": d.row_version} | over
    return downtimes.void_downtime(given.pop("caller", p.pm), d.pk, **given)


def test_a_wrong_late_stop_is_voided_and_everything_about_it_stays(
    plant: Plant, day: m.ShiftInstance
) -> None:
    d = late(plant, day.planned_start_at)
    before = (d.started_at, d.ended_at, d.late_reason, d.reason_code_id, d.recorded_by_id, d.created_at)
    gone = void(plant, d)
    settle()
    assert (gone.status, gone.voided_by_id, gone.void_reason) == (
        "VOIDED",
        plant.pm.user_id,
        "SYN wrong time",
    )
    assert gone.voided_at is not None
    assert before == (
        *(gone.started_at, gone.ended_at, gone.late_reason),
        *(gone.reason_code_id, gone.recorded_by_id, gone.created_at),
    )
    assert logged("production.downtime.void") == sent("production.downtime.voided") == 1
    # nothing overlaps it any more: the right one is recorded for the same time, and voided in its turn
    right = late(plant, day.planned_start_at + 5 * MINUTE)
    settle()
    assert void(plant, right).status == "VOIDED"
    settle()


def test_a_voided_stop_leaves_the_figures(plant: Plant, day: m.ShiftInstance) -> None:
    begin(plant)
    with as_owner():
        m.ActivityParticipant.objects.update(from_at=day.planned_start_at)

    def minutes() -> Any:
        (row,) = performance.shift_performance(plant.pm, day.pk)[1]
        return row.excluded_min

    none = minutes()
    cause = f7.reason("LINE_STOP", outside_operator_control=True)
    d = late(plant, day.planned_start_at + 30 * MINUTE, reason_code_id=cause.pk)
    assert minutes() == none + 10
    void(plant, d)
    assert minutes() == none


def test_who_voids_and_what(plant: Plant, day: m.ShiftInstance) -> None:
    d = late(plant, day.planned_start_at)
    for caller, how in ((plant.operator, AccessDenied), (supervisor(new_line()), NotFound)):
        with pytest.raises(how):
            void(plant, d, caller=caller)
    with refuses(
        R7.REVERSAL_WINDOW_CLOSED
    ):  # the supervisor of the line has the right for stops of today only
        void(plant, d, caller=plant.sup)
    for wrong in (None, "", "  ", "ab"):
        with pytest.raises(ValidationFailed):
            void(plant, d, reason=wrong)
    with pytest.raises(VersionConflict):
        void(plant, d, expected_version=d.row_version + 1)
    gone = void(plant, d)
    with refuses(R7.STATE_NOT_ALLOWED):  # once
        void(plant, gone)
    with refuses(R7.STATE_NOT_ALLOWED):
        downtimes.cancel_downtime(plant.pm, gone.pk, reason=WHY, expected_version=gone.row_version)
    runs = late(plant, day.planned_start_at + 30 * MINUTE, None)
    with refuses(R7.STATE_NOT_ALLOWED):  # it still runs: it is cancelled, as before
        void(plant, runs)
    # a stop recorded in time, also when its day is over
    now = db_now()
    kind = f7.reason("LINE_STOP").pk
    downtimes.cancel_downtime(plant.pm, runs.pk, reason=WHY, expected_version=runs.row_version)
    plain = downtimes.start_downtime(plant.sup, line_id=plant.line.pk, reason_code_id=kind)
    plain = downtimes.resolve_downtime(plant.sup, plain.pk, expected_version=plain.row_version)
    with refuses(R7.STATE_NOT_ALLOWED):
        void(plant, plain)
    assert plain.started_at >= now and plain.status == "RESOLVED"


def test_one_line_of_the_policy_switches_voiding_off(
    plant: Plant, day: m.ShiftInstance, monkeypatch: pytest.MonkeyPatch
) -> None:
    gone, stays = (
        void(plant, late(plant, day.planned_start_at)),
        late(plant, day.planned_start_at + 20 * MINUTE),
    )
    left = {k: v for k, v in policy.IN_FORCE.options.items() if k != VOID_STOP}
    monkeypatch.setattr(p7common, "IN_FORCE", policy.Policy(MappingProxyType(left)))
    with refuses(R7.VOID_STOP_RULE_NOT_APPROVED):
        void(plant, stays)
    gone.refresh_from_db()
    assert gone.status == "VOIDED"
    assert late(plant, day.planned_start_at).status == "RESOLVED"  # still no overlap with it


def test_the_database_voids_only_a_finished_late_stop(plant: Plant, day: m.ShiftInstance) -> None:
    d = late(plant, day.planned_start_at)
    settle()
    plain = downtimes.start_downtime(
        plant.sup, line_id=plant.line.pk, reason_code_id=f7.reason("LINE_STOP").pk
    )
    plain = downtimes.resolve_downtime(plant.sup, plain.pk, expected_version=plain.row_version)
    who = plant.pm.user_id
    full = {"voided_by_id": who, "updated_by_id": who, "voided_at": Now(), "void_reason": WHY}

    def raw(row: m.ProductionDowntime, **values: Any) -> None:
        with transaction.atomic():
            m.ProductionDowntime.objects.filter(pk=row.pk).update(**{"status": "VOIDED", **full} | values)
            settle()

    for row, over in (
        (plain, {}),
        (d, {"voided_by_id": plant.sup.user_id}),
        (d, {"ended_at": d.ended_at + MINUTE if d.ended_at else None}),
        (d, {"note": "SYN"}),
        (d, {"started_at": d.started_at - MINUTE}),
        (d, {"late_reason": "SYN other"}),
        (d, {"void_reason": ""}),
        (d, {"void_reason": "ab"}),
        (d, {"voided_at": None}),
        (d, {"status": "RESOLVED"}),
        (d, {"status": "OPEN", "ended_at": None}),
    ):
        with pytest.raises(DatabaseError):
            raw(row, **over)
    raw(d)
    for over in ({}, {"void_reason": "SYN again"}, {"status": "RESOLVED"}):
        with pytest.raises(DatabaseError):
            raw(d, **over)
