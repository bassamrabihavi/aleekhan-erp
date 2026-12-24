"""Stops of a line, a station or an activity (07.4, DEC-119 (a) APPROVED 2026-12-23).

The supervisor records them with an approved reason; an operator only pauses his own work. The stop of a
machine belongs to Maintenance (PHASE_05): a reason that needs a machine names that record, and its minutes
are read there (P07-INV-12).

A shift nobody handed over (DEC-154): after the end of its day only the production manager adds a stop to it
or cancels one. Ending a stop that still runs stays with the line.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork
from platform_core.maintenance.models import Downtime
from platform_core.planning.calendar_windows import TEHRAN, local_day

from .batches import active_line
from .models import ProductionActivity, ProductionDowntime, ProductionStation, ShiftInstance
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
from .refusals import R7, refuse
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
        after={"status": d.status, "reason_code_id": str(d.reason_code_id)},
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


def _not_before(line_id: uuid.UUID, machine_downtime_id: uuid.UUID | None) -> dt.datetime:
    """How far back a stop may begin (REV-1031), read from records: the day of the last shift of the line, or
    of an older one that is still open; without any shift today; and the stop of the machine it stands for, if
    that began earlier.

    ASSUMPTION of ours, not a decision (REV-1042): asked in the decision packet, part 4, question 10. It also
    refuses yesterday's stop once yesterday is handed over and today's shift is open."""
    today = local_day(db_now())
    rows = ShiftInstance.objects.filter(line_id=line_id, business_date__lte=today)
    days = rows.exclude(status="WITHDRAWN").values_list("business_date", flat=True)
    last, still_open = days.order_by("-business_date").first(), days.filter(status="OPEN")
    day = min((d for d in (last, still_open.order_by("business_date").first()) if d), default=today)
    begin = dt.datetime.combine(day, dt.time.min, TEHRAN)
    if machine_downtime_id is None:
        return begin
    return min(begin, Downtime.objects.values_list("start_at", flat=True).get(pk=machine_downtime_id))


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
    request_id: uuid.UUID | None = None,
) -> ProductionDowntime:
    """It stops no work by itself: running activities are paused by their people."""
    has_action(caller, RECORD)
    wanted = uuid7(line_id, field="line_id")

    def may() -> None:
        authorize(caller, RECORD, line_scope(wanted))

    may()
    policy_in_force().require("DEC-119")
    line, at, text = active_line(wanted), _past(started_at, "started_at"), text7(note, field="note")
    station = None if station_id is None else uuid7(station_id, field="station_id")
    if station and not ProductionStation.objects.filter(pk=station, line=line).exists():
        refuse(R7.STATION_ON_OTHER_LINE, field="station_id")
    activity = None if activity_id is None else uuid7(activity_id, field="activity_id")
    if activity:
        rows = ProductionActivity.objects.filter(pk=activity, batch_operation__line=line)
        if not rows.exists():
            refuse(R7.INVALID, field="activity_id", detail="no such work on this line")
    with changing(caller, None, may, request_id) as uow:
        shift = shift_of(wanted, at)
        if shift is not None and shift.status == "OPEN":
            not_too_late(caller, RECORD, line_scope(wanted), over=day_over(shift, db_now()))
        why = active_reason(reason_code_id, "LINE_STOP")
        machine = _machine_stop(machine_downtime_id, wanted, needed=why.needs_machine)
        if at < _not_before(wanted, machine):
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
        )
        _event(uow, row, "start", "started")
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
        check_version(row, expected_version)
        edge7("production_downtime", row.status, state)
        ProductionDowntime.objects.filter(pk=row.pk).update(
            status=state, **values, updated_by_id=caller.user_id, updated_at=Now()
        )
        _event(uow, row, verb, state.lower(), "OPEN", reason)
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
    """The line runs again. A ``note`` replaces the one of the start."""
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
