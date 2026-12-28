"""07.4: stops of a line and their reasons (DEC-119 (a)), and the one step Production makes on a serial
(synthetic data)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from types import MappingProxyType
from typing import Any

import pytest
from django.db import connection, transaction
from django.db.utils import DatabaseError

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import caller as caller_of
from platform_core.devtools.engine_fixtures import give_role, with_role
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, MfaRequired, NotFound, VersionConflict
from platform_core.maintenance.models import Downtime
from platform_core.planning.calendar_windows import TEHRAN, local_day
from platform_core.product_identity.models import Serial
from platform_core.production import downtimes, floor, lists, p7common, policy, reads
from platform_core.production import models as m
from platform_core.production.refusals import LATE_STOP, R7

from .phase07_floor import Doubles, as_owner, days_ago, doubles, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, open_shift
from .test_phase07_orders import WHY, logged, rows, sent, uid

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db
HOUR = dt.timedelta(hours=1)
SECOND = dt.timedelta(seconds=1)


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    return Plant(CHAIN).running(6)


def stop(p: Plant, **over: Any) -> m.ProductionDowntime:
    given: dict[str, Any] = {"line_id": p.line.pk, "started_at": db_now() - SECOND}
    if "reason_code_id" not in over:
        given["reason_code_id"] = f7.reason("LINE_STOP").pk
    return downtimes.start_downtime(over.pop("caller", p.sup), **{**given, **over})


# ------------------------------------------------------------------------------------------- stops
def test_the_supervisor_records_and_ends_a_stop(plant: Plant) -> None:
    d = stop(plant, note="synthetic")
    assert (d.status, d.recorded_by_id, d.ended_at) == ("OPEN", plant.sup.user_id, None)
    assert sent("production.downtime.started", production_downtime_id=d.pk, line_id=plant.line.pk) == 1
    assert [x.production_downtime_id for x in reads.open_downtimes(plant.sup, line_id=plant.line.pk)] == [
        d.pk
    ]
    before = rows()
    now = db_now()
    with pytest.raises(VersionConflict):
        downtimes.resolve_downtime(plant.sup, d.pk, ended_at=now, expected_version=99)
    for wrong in (d.started_at - HOUR, now + HOUR, now.replace(tzinfo=None)):
        with refuses(R7.INVALID):
            downtimes.resolve_downtime(plant.sup, d.pk, ended_at=wrong, expected_version=d.row_version)
    assert rows() == before
    done = downtimes.resolve_downtime(plant.sup, d.pk, ended_at=now, expected_version=d.row_version)
    assert (done.status, done.ended_at) == ("RESOLVED", now)
    assert sent("production.downtime.resolved") == logged("production.downtime.resolve") == 1
    with refuses(R7.STATE_NOT_ALLOWED):
        downtimes.cancel_downtime(plant.sup, d.pk, reason=WHY, expected_version=done.row_version)
    wrong_one = stop(plant)
    gone = downtimes.cancel_downtime(
        plant.sup, wrong_one.pk, reason=WHY, expected_version=wrong_one.row_version
    )
    assert gone.status == "CANCELLED" and sent("production.downtime.cancelled") == 1
    assert reads.open_downtimes(plant.sup) == []


def test_who_may_not_record_a_stop(plant: Plant) -> None:
    d, other = stop(plant), supervisor(new_line())
    before = rows()
    for nobody in (plant.operator, with_role("maintenance_officer")[1]):
        with pytest.raises(AccessDenied):
            stop(plant, caller=nobody)
    acts: tuple[Callable[[], Any], ...] = (
        lambda: stop(plant, caller=other),
        lambda: downtimes.resolve_downtime(other, d.pk, ended_at=db_now(), expected_version=1),
        lambda: downtimes.cancel_downtime(other, d.pk, reason=WHY, expected_version=1),
        lambda: downtimes.cancel_downtime(plant.sup, uid(), reason=WHY, expected_version=1),
    )
    for act in acts:
        with pytest.raises(NotFound):
            act()
    assert m.ProductionDowntime.objects.count() == 1 and rows()[3:] == before[3:]


def test_what_a_stop_refuses(plant: Plant) -> None:
    before = m.ProductionDowntime.objects.count()
    for reason in (f7.reason("LINE_STOP", "PROPOSED"), f7.reason("PAUSE"), f7.reason("LINE_STOP", "RETIRED")):
        with refuses(R7.REASON_CODE_NOT_ACTIVE):
            stop(plant, reason_code_id=reason.pk)
    with refuses(R7.INVALID):
        stop(plant, started_at=db_now() + HOUR)
    midnight = dt.datetime.combine(local_day(db_now()), dt.time.min, TEHRAN)
    for long_ago in (dt.datetime(1, 1, 1, tzinfo=dt.UTC), midnight - SECOND):  # of an earlier day
        with refuses(R7.REVERSAL_WINDOW_CLOSED):
            stop(plant, started_at=long_ago)
    with refuses(R7.INVALID):
        stop(plant, activity_id=uid())
    station = lists.create_station(plant.pm, line_id=new_line().pk, code="SYN-FAR", title_fa="ساختگی")
    with refuses(R7.STATION_ON_OTHER_LINE):
        stop(plant, station_id=station.pk)
    assert m.ProductionDowntime.objects.count() == before
    assert stop(plant, activity_id=begin(plant).pk).activity_id is not None


def test_a_stop_begins_on_the_day_of_the_last_shift(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1031, while the rule about late stops is switched off: yesterday's stop can still be recorded while
    yesterday had the last shift, or it is open."""
    off = policy.Policy(
        MappingProxyType({k: v for k, v in policy.IN_FORCE.options.items() if k != LATE_STOP})
    )
    monkeypatch.setattr(p7common, "IN_FORCE", off)
    old = days_ago(open_shift(plant), 3)
    midnight = dt.datetime.combine(old.business_date, dt.time.min, TEHRAN)
    midnight = min(midnight, old.planned_start_at)  # the shift of this test may begin the evening before
    with refuses(R7.INVALID):
        stop(plant, started_at=midnight - SECOND)
    assert stop(plant, started_at=midnight).started_at == midnight
    open_shift(plant)
    assert stop(plant, started_at=midnight).started_at == midnight  # the old one is still open
    with as_owner():
        m.ShiftInstance.objects.filter(pk=old.pk).update(status="CLOSED")
    with refuses(R7.INVALID):
        stop(plant, started_at=midnight)


def test_the_stop_of_a_machine_stays_with_maintenance(plant: Plant) -> None:
    needs = f7.reason("LINE_STOP", needs_machine=True)
    with refuses(R7.MACHINE_DOWNTIME_REQUIRED):
        stop(plant, reason_code_id=needs.pk)

    def broken(line: Any) -> Downtime:
        machine = f5.machine(user(), home_line=line)
        return Downtime.objects.create(
            machine=machine, kind="BREAKDOWN", reason_text=WHY, start_at=db_now() - HOUR, recorded_by=user()
        )

    with refuses(R7.INVALID):
        stop(plant, reason_code_id=needs.pk, machine_downtime_id=broken(new_line()).pk)
    own = broken(plant.line)
    assert stop(plant, reason_code_id=needs.pk, machine_downtime_id=own.pk).machine_downtime_id == own.pk
    own.refresh_from_db()
    assert own.status == "OPEN"


# ------------------------------------------------------------------------------------------- reasons
def test_another_person_approves_a_reason(plant: Plant) -> None:
    given: dict[str, Any] = {"kind": "LINE_STOP", "title_fa": "ساختگی", "outside_operator_control": True}
    row = lists.propose_reason_code(plant.sup, code="SYN-A", needs_machine=False, **given)
    mine = lists.propose_reason_code(plant.pm, code="SYN-B", needs_machine=False, **given)
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        stop(plant, reason_code_id=row.pk)
    with pytest.raises(AccessDenied):
        lists.approve_reason_code(plant.sup, row.pk, expected_version=row.row_version)
    with pytest.raises(VersionConflict):
        lists.approve_reason_code(plant.pm, row.pk, expected_version=99)
    with refuses(R7.APPROVER_IS_REQUESTER):
        lists.approve_reason_code(plant.pm, mine.pk, expected_version=mine.row_version)
    with pytest.raises(NotFound):
        lists.approve_reason_code(plant.pm, uid(), expected_version=1)
    with pytest.raises(MfaRequired):
        stale = caller_of(with_role("production_manager")[0], mfa=False)
        lists.approve_reason_code(stale, row.pk, expected_version=row.row_version)
    done = lists.approve_reason_code(plant.pm, row.pk, expected_version=row.row_version)
    assert (done.status, done.approved_by_id) == ("ACTIVE", plant.pm.user_id)
    assert sent("production.reason_code.approved", reason_code_id=row.pk) == 1
    assert stop(plant, reason_code_id=row.pk).reason_code_id == row.pk


def test_one_person_with_both_roles_still_needs_another(plant: Plant) -> None:
    given: dict[str, Any] = {"kind": "PAUSE", "title_fa": "ساختگی", "needs_machine": False}
    both = with_role("production_manager")[0]
    give_role(both, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=plant.line.org_unit)
    caller = caller_of(both)
    row = lists.propose_reason_code(caller, code="SYN-C", outside_operator_control=False, **given)
    with refuses(R7.APPROVER_IS_REQUESTER):
        lists.approve_reason_code(caller, row.pk, expected_version=row.row_version)


# ------------------------------------------------------------------------------------------- serial
def move(serial: Serial, status: str) -> None:
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("UPDATE identity_serial SET status = %s WHERE id = %s", [status, serial.pk])


def test_the_first_start_puts_the_serial_into_production(plant: Plant) -> None:
    serial = plant.serial
    serial.refresh_from_db()
    assert serial.status == "ALLOCATED"
    with pytest.raises(DatabaseError, match="ck_identity_serial_lifecycle"):
        move(serial, "IN_PRODUCTION")  # nothing was started
    a = begin(plant)
    serial.refresh_from_db()
    version = serial.row_version
    assert serial.status == "IN_PRODUCTION"
    assert sent("identity.serial.in_production", id=serial.pk) == 1
    assert logged("identity.serial.start_production") == 1
    floor.close_activity(plant.operator, a.pk, expected_version=a.row_version)
    begin(plant)
    serial.refresh_from_db()
    assert serial.row_version == version and sent("identity.serial.in_production") == 1


def test_every_other_step_of_a_serial_is_still_refused(plant: Plant) -> None:
    begin(plant)
    states = ("ALLOCATED", "PARTIALLY_DELIVERED", "DELIVERED", "CLOSED", "CANCELLED")
    for wanted in states:
        with pytest.raises(DatabaseError, match="ck_identity_serial"):
            move(plant.serial, wanted)
    second = Plant(CHAIN).running(6)
    for wanted in states[1:-1]:
        with pytest.raises(DatabaseError, match="ck_identity_serial"):
            move(second.serial, wanted)
    with pytest.raises(DatabaseError, match="ck_identity_serial_lifecycle"):
        move(second.serial, "IN_PRODUCTION")  # the work of another serial does not count


def test_the_guard_of_0020_changes_by_one_condition() -> None:
    """0909 (PHASE_09) adds one more: the delivery, and only as its quantities say."""
    guards = f7.migration("phase07_db_guards")
    delivery = f7.migration("phase09_delivery_status")
    new, old = guards.SERIAL_FWD, guards.SERIAL_REV
    assert len(new) > len(old) and "IN_PRODUCTION" not in old
    start = new.index("\n        AND NOT (OLD.status = 'ALLOCATED' AND NEW.status = 'IN_PRODUCTION'")
    end = new.index("w.serial_id = NEW.id))", start) + len("w.serial_id = NEW.id))")
    assert new[:start] + new[end:] == old
    with connection.cursor() as cur:
        cur.execute("SELECT prosrc FROM pg_proc WHERE proname = 'identity_serial_guard'")
        assert cur.fetchone()[0] == delivery.AFTER["identity_serial_guard"].split("$fn$")[1]
    assert delivery.BEFORE["identity_serial_guard"].split("$fn$")[1] == new.split("$fn$")[1]
