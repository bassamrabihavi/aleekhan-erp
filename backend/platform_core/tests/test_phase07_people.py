"""07.4, DEC-120 (c): presence on a shift, and what one person did on it. Synthetic people and times."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, NotFound, VersionConflict
from platform_core.maintenance.models import Downtime
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.production import models as m
from platform_core.production import performance, shifts
from platform_core.production.refusals import R7
from platform_core.workforce.models import ShiftAssignment, WorkforceMember

from .phase07_floor import Doubles, as_owner, doubles, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, count, fix, open_shift, spoil, undo
from .test_phase07_orders import logged, rows, sent, uid

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db
MINUTE = dt.timedelta(minutes=1)


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    return Plant(CHAIN).running(6)


# =============================================================================================== presence
def tell(p: Plant, s: m.ShiftInstance, *who: tuple[Any, Any], **over: Any) -> m.ShiftInstance:
    given: dict[str, Any] = {
        "entries": [{"member_id": x.pk, "present": yes} for x, yes in who],
        "expected_version": s.row_version,
    }
    return shifts.record_presence(over.pop("caller", p.sup), s.pk, **{**given, **over})


def present(s: m.ShiftInstance) -> dict[Any, bool]:
    return dict(m.ShiftPresence.objects.filter(shift_instance=s).values_list("member_id", "present"))


def test_the_supervisor_says_who_is_there(plant: Plant) -> None:
    s, mate = open_shift(plant), plant.person(plant.line)[1]
    s.refresh_from_db()
    v = s.row_version
    s = tell(plant, s, (plant.member, True), (mate, False))
    assert present(s) == {plant.member.pk: True, mate.pk: False}
    assert s.row_version > v  # two supervisors do not overwrite each other
    with pytest.raises(VersionConflict):
        tell(plant, s, (mate, True), expected_version=v)
    s = tell(plant, s, (mate, True))  # he came later; the others stay as they are
    assert present(s) == {plant.member.pk: True, mate.pk: True}
    assert sent("production.shift.presence_recorded") == logged("production.shift.record_presence") == 2
    before, v = rows(), s.row_version
    s = tell(plant, s, (mate, True))  # nothing new
    assert rows() == before and s.row_version == v


def test_presence_is_yes_or_no_and_says_nothing_more(plant: Plant) -> None:
    """No reason is taken; the event names nobody; the audit names the people, never the answer."""
    s = open_shift(plant)
    s.refresh_from_db()
    gone = f5.member(home_line=plant.line)
    WorkforceMember.objects.filter(pk=gone.pk).update(status="INACTIVE")
    before = rows()
    entry = {"member_id": plant.member.pk, "present": False}
    for entries in (
        [],
        "x",
        [{**entry, "reason": "ill"}],
        [{**entry, "present": 1}],
        [entry, entry],
        [{"member_id": plant.member.pk}],
        [{**entry, "member_id": uid()}],
        [{**entry, "member_id": plant.person(new_line())[1].pk}],
        [{**entry, "member_id": gone.pk}],
    ):
        with refuses(R7.REQUIRED if entries == [] else R7.INVALID):
            tell(plant, s, entries=entries)
    assert rows() == before and not present(s)
    s = tell(plant, s, (plant.member, False))
    event = OutboxEvent.objects.get(event_type="production.shift.presence_recorded")
    assert str(plant.member.pk) not in str(event.payload)
    audit = AuditEvent.objects.get(action="production.shift.record_presence")
    assert audit.after == {"member_ids": [str(plant.member.pk)]}


def test_who_records_presence_and_until_when(plant: Plant) -> None:
    s = open_shift(plant)
    s.refresh_from_db()
    for caller in (plant.operator, with_role("management_viewer")[1]):
        with pytest.raises(AccessDenied):
            tell(plant, s, (plant.member, True), caller=caller)
    with pytest.raises(NotFound):
        tell(plant, s, (plant.member, True), caller=supervisor(new_line()))
    h = shifts.submit_handover(plant.sup, s.pk, expected_version=s.row_version, note="")
    s.refresh_from_db()
    s = tell(plant, s, (plant.member, True))  # still open to the count of the day
    assert h.status == "SUBMITTED" and present(s) == {plant.member.pk: True}
    with as_owner():
        m.ShiftInstance.objects.filter(pk=s.pk).update(status="CLOSED")
    s.refresh_from_db()
    with refuses(R7.SHIFT_CLOSED):
        tell(plant, s, (plant.member, False))


def test_a_person_lent_to_the_line_for_the_day(plant: Plant) -> None:
    guest, s = plant.person(new_line())[1], open_shift(plant)
    s.refresh_from_db()
    day = dt.timedelta(days=1)
    a = ShiftAssignment.objects.create(
        member=guest,
        line=plant.line,
        calendar=f5.calendar(),
        valid_from=s.business_date - 3 * day,
        valid_to=s.business_date,
    )
    with refuses(R7.INVALID):  # the last day is not part of it
        tell(plant, s, (guest, True))
    ShiftAssignment.objects.filter(pk=a.pk).update(valid_to=s.business_date + day)
    assert present(tell(plant, s, (guest, True))) == {guest.pk: True}


# =============================================================================================== figures
def earlier(a: m.ProductionActivity, begin_: int, end: int | None = None) -> None:
    """The work, as if it had run from ``begin_`` to ``end`` minutes ago."""
    now = db_now()
    with as_owner():
        m.ProductionActivity.objects.filter(pk=a.pk).update(started_at=now - begin_ * MINUTE)
        m.ActivityParticipant.objects.filter(activity=a).update(
            from_at=now - begin_ * MINUTE, to_at=None if end is None else now - end * MINUTE
        )


def stop(
    p: Plant, begin_: int, end: int | None, *, outside: bool = True, **over: Any
) -> m.ProductionDowntime:
    now = db_now()
    d = m.ProductionDowntime.objects.create(
        line=p.line,
        reason_code=f7.reason("LINE_STOP", outside_operator_control=outside),
        started_at=now - begin_ * MINUTE,
        recorded_by=user(),
        **over,
    )
    if end is not None:
        rows_ = m.ProductionDowntime.objects.filter(pk=d.pk)
        rows_.update(ended_at=now - end * MINUTE, status="RESOLVED")
    return d


def of(caller: Any, s: m.ShiftInstance) -> list[performance.PersonRow]:
    return performance.shift_performance(caller, s.pk)[1]


def about(x: Decimal, minutes: int) -> bool:
    return abs(x - minutes) < 1  # the clock runs on while the test does


def test_what_a_person_did(plant: Plant) -> None:
    a = begin(plant)
    s = open_shift(plant)  # from an hour ago to an hour from now
    count(plant, a, 3)
    wrong = count(plant, a, 1)
    undo(plant, wrong)
    spoil(plant, a, 1)
    fix(plant, a, 1)
    (r,) = of(plant.sup, s)
    assert (r.member_id, r.opc_operation_id) == (plant.member.pk, plant.ops["cut"].pk)
    assert (r.good, r.scrap, r.rework, r.group_work) == (3, 1, 1, False)
    earlier(a, 90)  # what was before the shift does not belong to it
    (r,) = of(plant.sup, s)
    assert about(r.worked_min, 60) and r.excluded_min == r.rework_min == 0
    earlier(a, 90, 70)
    assert of(plant.sup, s) == []


def test_stops_outside_his_control_count_once(plant: Plant) -> None:
    a, s = begin(plant), open_shift(plant)
    earlier(a, 50, 10)
    stop(plant, 40, 30)
    stop(plant, 35, 25)  # overlaps the first
    stop(plant, 24, 20, outside=False)  # his own matter
    gone = stop(plant, 24, None)
    m.ProductionDowntime.objects.filter(pk=gone.pk).update(status="CANCELLED")
    (r,) = of(plant.sup, s)
    assert [round(r.worked_min, 2), round(r.excluded_min, 2)] == [40, 15]
    station = m.ProductionStation.objects.create(line=plant.line, code="SYN-ST-1", title_fa="ایستگاه ساختگی")
    stop(plant, 20, 15, station=station)  # he worked elsewhere
    assert round(of(plant.sup, s)[0].excluded_min, 2) == 15
    stop(plant, 14, None)  # still open; his work ended ten minutes ago
    assert round(of(plant.sup, s)[0].excluded_min, 1) == 19


def test_the_minutes_of_a_machine_come_from_maintenance(plant: Plant) -> None:
    a, s = begin(plant), open_shift(plant)
    earlier(a, 50, 10)
    machine, now = f5.machine(user(), home_line=plant.line), db_now()
    down = Downtime.objects.create(
        machine=machine,
        kind="BREAKDOWN",
        reason_text="ساختگی",
        start_at=now - 45 * MINUTE,
        recorded_by=user(),
    )
    stop(plant, 20, 19, machine_downtime=down)
    assert of(plant.sup, s)[0].excluded_min == 0  # he did not work on it
    with as_owner():
        m.ProductionActivity.objects.filter(pk=a.pk).update(machine=machine)
    assert round(of(plant.sup, s)[0].excluded_min, 1) == 35  # to the end of his work, not one minute


def test_two_works_at_once_count_each_minute_once(plant: Plant) -> None:
    """REV-1018."""
    s = open_shift(plant)
    a, b = begin(plant), begin(plant)
    stop(plant, 25, 15)
    earlier(a, 30)
    earlier(b, 20)
    count(plant, a, 1)
    count(plant, b, 2)
    (r,) = of(plant.sup, s)
    assert about(r.worked_min, 30) and about(r.excluded_min, 10) and r.good == 3


def test_a_group_is_marked_and_its_count_not_divided(plant: Plant) -> None:
    a, s = begin(plant), open_shift(plant)
    caller, mate = plant.person(plant.line)
    m.ActivityParticipant.objects.create(activity=a, member=mate, from_at=db_now())
    count(plant, a, 2)
    found = {r.member_id: r for r in of(plant.sup, s)}
    assert {k: (r.good, r.group_work) for k, r in found.items()} == {
        plant.member.pk: (2, True),
        mate.pk: (2, True),
    }
    assert [r.member_id for r in of(caller, s)] == [mate.pk]  # his own row says so too, without a name


def test_who_sees_whom(plant: Plant) -> None:
    a, s = begin(plant), open_shift(plant)
    count(plant, a, 1)
    mate_caller, _mate = plant.person(plant.line)
    for role in ("production_manager", "management_viewer"):
        assert [r.member_id for r in of(with_role(role)[1], s)] == [plant.member.pk]
    assert [r.member_id for r in of(plant.operator, s)] == [plant.member.pk]
    for stranger in (mate_caller, supervisor(new_line())):  # took no part; another line
        with pytest.raises(NotFound):
            of(stranger, s)
    for role in ("planning_manager", "qa_inspector", "warehouse_officer", "owner_admin"):
        with pytest.raises(AccessDenied):
            of(with_role(role)[1], s)
    with pytest.raises(NotFound):
        performance.shift_performance(plant.pm, uid())
    with as_owner():
        m.ShiftInstance.objects.filter(pk=s.pk).update(status="WITHDRAWN")
    assert of(plant.sup, s) == []  # it counts as never opened


def test_the_rows_stand_by_name_and_the_reads_do_not_grow(plant: Plant) -> None:
    """Never in the order of a figure (no ranking)."""
    s = open_shift(plant)
    done = {}
    for i, name in enumerate(("ساختگی پ", "ساختگی الف", "ساختگی ب")):
        caller, member = plant.person(plant.line, display_label=name)
        a = begin(plant, caller=caller)
        count(plant, a, 1 + i % 2, caller=caller)
        done[name] = member.pk
        if i == 0:
            with CaptureQueriesContext(connection) as few:
                of(plant.sup, s)
    with CaptureQueriesContext(connection) as many:
        found = of(plant.sup, s)
    assert [r.display_label for r in found] == sorted(done)
    assert len(many) == len(few)
