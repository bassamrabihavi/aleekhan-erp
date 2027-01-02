"""Stops of a line, a station or an activity (07.4, DEC-119 (a) APPROVED 2026-12-23).

The supervisor records them with an approved reason; an operator only pauses his own work. The stop of a
machine belongs to Maintenance (PHASE_05): a reason that needs a machine names that record, and its minutes
are read there (P07-INV-12).

After the end of the day (DEC-154) only the production manager cancels a stop. A stop of an earlier day that
nobody recorded he records late, with a reason (DEC-159 (a), provisional by the
two-hour rule, switched in ``policy.PROVISIONAL``): the row keeps the reason as its mark, it lies over no
recorded stop of the line, and the figures of that day are read from it like from any other. Ending a stop
that still runs stays with the line.

A finished late stop that was entered wrongly he voids, with a reason (DEC-164 (a), APPROVED
2026-12-30): it leaves the figures and nothing overlaps it any more; the entry, who voided it, when and why
stay. A stop recorded in time is never voided.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Final

from django.db.models import Q, QuerySet
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork
from platform_core.maintenance.models import Downtime
from platform_core.planning.calendar_windows import TEHRAN, local_day

from .batches import active_line
from .models import (
    STOP_UNDONE,
    ProductionActivity,
    ProductionDowntime,
    ProductionStation,
    ShiftInstance,
)
from .p7common import (
    active_reason,
    authorize,
    aware7,
    changing,
    check_version,
    edge7,
    has_action,
    line_scope,
    policy_in_force,
    reason7,
    record7,
    text7,
    uuid7,
)
from .refusals import LATE_STOP, R7, VOID_STOP, refuse
from .shiftread import day_over, day_over_at, not_too_late, shift_of

RECORD: Final = "production.downtime.record"


def _event(
    uow: UnitOfWork, d: ProductionDowntime, verb: str, event: str, before: str = "", reason: str = ""
) -> None:
    d.refresh_from_db()
    record7(
        uow,
        "production.downtime",
        verb,
        event,
        d,
        {"production_downtime_id": d.pk, "line_id": d.line_id},
        before={"status": before} if before else None,
        after={
            "status": d.status,
            "reason_code_id": str(d.reason_code_id),
            "recorded_late": bool(d.late_reason),
        },
        reason=reason,
    )


def _past(value: Any, field: str) -> dt.datetime:
    """``None``: now, by the clock of the server (REV-1053); a device never has to know the time."""
    if value is None:
        return db_now()
    at = aware7(value, field=field)
    if at > db_now():
        refuse(R7.INVALID, field=field, detail="a stop is recorded when it happened, not before")
    return at


def _shifts(line_id: uuid.UUID) -> QuerySet[ShiftInstance]:
    return ShiftInstance.objects.filter(line_id=line_id).exclude(status="WITHDRAWN").order_by("business_date")


def _begin(shift: ShiftInstance) -> dt.datetime:
    """The day of a shift begins at midnight in the factory, or with the shift when that starts before."""
    return min(dt.datetime.combine(shift.business_date, dt.time.min, TEHRAN), shift.planned_start_at)


def _not_before(line_id: uuid.UUID, machine_downtime_id: uuid.UUID | None) -> dt.datetime:
    """How far back a stop may begin (REV-1031), read from records: the day of the last shift of the line, or
    of an older one that is still open; without any shift today; and the stop of the machine it stands for, if
    that began earlier.

    ASSUMPTION of ours (REV-1042). While DEC-159 is in force, a stop of an earlier day never comes here
    (:func:`_late`); without it, yesterday's stop is refused once yesterday is handed over and today's
    shift is open."""
    today = local_day(db_now())
    rows = _shifts(line_id).filter(business_date__lte=today)
    last, still_open = rows.last(), rows.filter(status="OPEN").first()
    midnight = dt.datetime.combine(today, dt.time.min, TEHRAN)
    begin = min((_begin(s) for s in (last, still_open) if s), default=midnight)
    if machine_downtime_id is None:
        return begin
    return min(begin, Downtime.objects.values_list("start_at", flat=True).get(pk=machine_downtime_id))


def _late(caller: Caller, line_id: uuid.UUID, at: dt.datetime, end: dt.datetime | None, reason: Any) -> str:
    """The reason of a stop recorded after its day, checked; empty while its day has not ended."""
    policy = policy_in_force()
    if reason is not None or end is not None:
        policy.require(LATE_STOP)
    if LATE_STOP not in policy.options or not day_over_at(line_id, at, db_now()):
        if reason is not None or end is not None:
            field = "late_reason" if reason is not None else "ended_at"
            refuse(R7.INVALID, field=field, detail="only for a stop of a day that has ended")
        return ""
    not_too_late(caller, RECORD, line_scope(line_id), over=True)
    if reason is None:
        refuse(R7.REQUIRED, field="late_reason", detail="the day of this stop has ended")
    why = reason7(reason, field="late_reason")
    first = _shifts(line_id).first()
    if first is None or at < _begin(first):
        refuse(R7.INVALID, field="started_at", detail="before the first shift of this line")
    over = ProductionDowntime.objects.filter(line_id=line_id).exclude(status__in=STOP_UNDONE)
    over = over.filter(Q(ended_at__isnull=True) | Q(ended_at__gt=at))
    if (over if end is None else over.filter(started_at__lt=end)).exists():
        refuse(R7.STOP_OVERLAPS, field="started_at", detail="a stop of this line is recorded for that time")
    return why


def _machine_stop(value: Any, line_id: uuid.UUID, *, needed: bool) -> uuid.UUID | None:
    if value is None:
        if needed:
            refuse(R7.MACHINE_DOWNTIME_REQUIRED, field="machine_downtime_id")
        return None
    pk = uuid7(value, field="machine_downtime_id")
    rows = Downtime.objects.filter(pk=pk).exclude(status="CANCELLED")
    if not rows.filter(machine__home_line_id=line_id).exists():
        refuse(R7.INVALID, field="machine_downtime_id", detail="no such stop of a machine of this line")
    return pk


def _at_that_time(
    machine_downtime_id: uuid.UUID,
    at: dt.datetime,
    end: dt.datetime | None,
    field: str = "machine_downtime_id",
) -> None:
    """The minutes of such a stop are those of the machine (P07-INV-12), so a late stop names one that ran in
    its own time; otherwise the figures of another day would change (REV-1217). Asked when it is recorded and
    again when it gets its end (REV-1941, :func:`_ends_with_it`)."""
    rows = Downtime.objects.filter(pk=machine_downtime_id)
    rows = rows.filter(Q(actual_recovery_at__isnull=True) | Q(actual_recovery_at__gt=at))
    if not (rows if end is None else rows.filter(start_at__lt=end)).exists():
        refuse(R7.INVALID, field=field, detail="that machine did not stand at this time")


def _ends_with_it(row: ProductionDowntime, machine_downtime_id: uuid.UUID, end: dt.datetime) -> None:
    """When Maintenance meanwhile released that machine with a time not after the beginning of this stop, or
    cancelled its stop, no end could ever lie in it. The stop gives no minutes then
    (``performance.counts_for_people``), so its own end is free and the line is not left with it
    (REV-2102)."""
    stop = Downtime.objects.get(pk=machine_downtime_id)
    gone = stop.actual_recovery_at is not None and stop.actual_recovery_at <= row.started_at
    if stop.status != "CANCELLED" and not gone:
        _at_that_time(stop.pk, row.started_at, end, "ended_at")


def start_downtime(
    caller: Caller,
    *,
    line_id: Any,
    reason_code_id: Any,
    started_at: Any = None,
    station_id: Any = None,
    activity_id: Any = None,
    machine_downtime_id: Any = None,
    note: Any = "",
    ended_at: Any = None,
    late_reason: Any = None,
    request_id: uuid.UUID | None = None,
) -> ProductionDowntime:
    """It stops no work by itself: running activities are paused by their people. ``late_reason`` and
    ``ended_at`` belong to a stop of an earlier day; without an end it still runs."""
    has_action(caller, RECORD)
    wanted = uuid7(line_id, field="line_id")

    def may() -> None:
        authorize(caller, RECORD, line_scope(wanted))

    may()
    policy_in_force().require("DEC-119")
    line, at, text = active_line(wanted), _past(started_at, "started_at"), text7(note, field="note")
    end = None if ended_at is None else _past(ended_at, "ended_at")
    if end is not None and end <= at:
        refuse(R7.INVALID, field="ended_at", detail="a stop ends after it began")
    station = None if station_id is None else uuid7(station_id, field="station_id")
    if station and not ProductionStation.objects.filter(pk=station, line=line).exists():
        refuse(R7.STATION_ON_OTHER_LINE, field="station_id")
    activity = None if activity_id is None else uuid7(activity_id, field="activity_id")
    if activity:
        rows = ProductionActivity.objects.filter(pk=activity, batch_operation__line=line)
        if not rows.exists():
            refuse(R7.INVALID, field="activity_id", detail="no such work on this line")
    with changing(caller, None, may, request_id) as uow:
        late = _late(caller, wanted, at, end, late_reason)
        shift = shift_of(wanted, at)
        if not late and shift is not None and shift.status == "OPEN":  # without DEC-159
            not_too_late(caller, RECORD, line_scope(wanted), over=day_over(shift, db_now()))
        why = active_reason(reason_code_id, "LINE_STOP")
        machine = _machine_stop(machine_downtime_id, wanted, needed=why.needs_machine)
        if late and machine is not None:
            _at_that_time(machine, at, end)
        if not late and at < _not_before(wanted, machine):
            refuse(
                R7.INVALID,
                field="started_at",
                detail="before the last shift of the line, or before the stop of the machine",
            )
        row = ProductionDowntime.objects.create(
            line=line,
            station_id=station,
            activity_id=activity,
            reason_code=why,
            machine_downtime_id=machine,
            started_at=at,
            recorded_by_id=caller.user_id,
            created_by_id=caller.user_id,
            note=text,
            late_reason=late,
        )
        _event(uow, row, "start", "started", reason=late)
        if end is not None:  # late and over: both steps at once
            ProductionDowntime.objects.filter(pk=row.pk).update(
                status="RESOLVED", ended_at=end, updated_by_id=caller.user_id, updated_at=Now()
            )
            _event(uow, row, "resolve", "resolved", "OPEN", late)
    return row


def _find(caller: Caller, production_downtime_id: Any) -> ProductionDowntime:
    has_action(caller, RECORD)
    pk = uuid7(production_downtime_id, field="production_downtime_id")
    row = ProductionDowntime.objects.filter(pk=pk).first()
    if row is None:
        raise NotFound()
    authorize(caller, RECORD, line_scope(row.line_id))
    return row


def _end(
    caller: Caller,
    row: ProductionDowntime,
    state: str,
    expected_version: int,
    request_id: uuid.UUID | None,
    *,
    verb: str,
    before: str = "OPEN",
    reason: str = "",
    **values: Any,
) -> ProductionDowntime:
    def may() -> None:
        authorize(caller, RECORD, line_scope(row.line_id))

    with changing(caller, None, may, request_id) as uow:
        policy_in_force().require("DEC-119")
        row.refresh_from_db()
        if state == "CANCELLED":
            over = day_over_at(row.line_id, row.started_at, db_now())
            not_too_late(caller, RECORD, line_scope(row.line_id), over=over)
        if state == "VOIDED":
            policy_in_force().require(VOID_STOP)
            not_too_late(caller, RECORD, line_scope(row.line_id), over=True)
        check_version(row, expected_version)
        if state == "VOIDED" and not row.late_reason:
            refuse(R7.STATE_NOT_ALLOWED, field="status", detail="only a stop recorded late is voided")
        edge7("production_downtime", row.status, state)
        if state == "RESOLVED" and row.late_reason and row.machine_downtime_id is not None:
            _ends_with_it(row, row.machine_downtime_id, values["ended_at"])
        ProductionDowntime.objects.filter(pk=row.pk).update(
            status=state, **values, updated_by_id=caller.user_id, updated_at=Now()
        )
        _event(uow, row, verb, state.lower(), before, reason)
    return row


def resolve_downtime(
    caller: Caller,
    production_downtime_id: Any,
    *,
    ended_at: Any = None,
    expected_version: int,
    note: Any = None,
    request_id: uuid.UUID | None = None,
) -> ProductionDowntime:
    """The line runs again. A ``note`` replaces the one of the start. A late stop that names the stop of a
    machine does not end before that one began; one recorded with the wrong machine is cancelled. When that
    machine was released before this stop began, the stop ends like any other (REV-2102)."""
    row = _find(caller, production_downtime_id)
    at = _past(ended_at, "ended_at")
    if at <= row.started_at:
        refuse(R7.INVALID, field="ended_at", detail="a stop ends after it began")
    values: dict[str, Any] = {"ended_at": at}
    if note is not None:
        values["note"] = text7(note, field="note")
    return _end(caller, row, "RESOLVED", expected_version, request_id, verb="resolve", **values)


def cancel_downtime(
    caller: Caller,
    production_downtime_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ProductionDowntime:
    """Recorded by mistake. A resolved stop is not cancelled. After the end of the day only the production
    manager takes it back, also when the stop still runs."""
    row, why = _find(caller, production_downtime_id), reason7(reason)
    return _end(caller, row, "CANCELLED", expected_version, request_id, verb="cancel", reason=why)


def void_downtime(
    caller: Caller,
    production_downtime_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ProductionDowntime:
    """A finished late stop that was entered wrongly: the production manager alone, once. The right one is
    recorded late again; a late stop that still runs is cancelled."""
    row, why = _find(caller, production_downtime_id), reason7(reason)
    return _end(
        caller,
        row,
        "VOIDED",
        expected_version,
        request_id,
        verb="void",
        before="RESOLVED",
        reason=why,
        voided_by_id=caller.user_id,
        voided_at=Now(),
        void_reason=why,
    )
