"""The shift of a line: open, target, close and hand over (07.3 part B, discovery sections 5 and 8;
DEC-118 (a)).

The window comes from the APPROVED calendar and is never typed. One handover per line and shift: the
supervisor freezes what is open, the supervisor of the next working day of the line accepts or disputes, and
both close the shift. A handover that waits never stops the opening of that next shift.

A shift is opened on its own calendar day only (REV-1001, REV-1002), so no handover is decided on the day of
its shift. Opened by mistake, it is withdrawn by the same person while nothing hangs on it.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Final

from django.db.models import Q, QuerySet
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork
from platform_core.planning import calendar_windows
from platform_core.planning.calendar_windows import local_day
from platform_core.planning.capacity import load_calendars, revision_on
from platform_core.resources.models import CalendarShift, LineInstance
from platform_core.workforce.models import WorkforceMember
from platform_core.workforce.namesakes import marked

from .batches import active_line
from .book import pieces
from .models import (
    OfflineConflict,
    ProductionActivity,
    ShiftHandover,
    ShiftHandoverLine,
    ShiftInstance,
    ShiftPresence,
    ShiftTargetRevision,
)
from .ownline import assigned
from .p7common import (
    authorize,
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
    yes_no,
)
from .reads import open_downtimes, open_wip
from .refusals import R7, refuse
from .shiftread import day_over, not_too_late

MANAGE: Final = "production.shift.manage"
TARGET: Final = "production.shift_target.manage"
_LIMIT: Final = Decimal(10) ** 10  # numeric(14, 4)


def find_shift(caller: Caller, action: str, shift_instance_id: Any) -> ShiftInstance:
    has_action(caller, action)
    pk = uuid7(shift_instance_id, field="shift_instance_id")
    row = ShiftInstance.objects.filter(pk=pk).first()
    if row is None:
        raise NotFound()
    authorize(caller, action, line_scope(row.line_id))
    return row


def _event(
    uow: UnitOfWork, shift: ShiftInstance, verb: str, event: str, reason: str = "", **after: Any
) -> None:
    payload = {"shift_instance_id": shift.pk, "line_id": shift.line_id}
    record7(uow, "production.shift", verb, event, shift, payload, after=after, reason=reason)


# ------------------------------------------------------------------------------------------- open
@dataclass(frozen=True)
class PlannedShift:
    shift_id: uuid.UUID
    title_fa: str
    start: dt.datetime
    end: dt.datetime
    shift_instance_id: uuid.UUID | None


def _window(calendar_id: uuid.UUID | None, day: dt.date, shift_id: uuid.UUID) -> tuple[uuid.UUID, Any, Any]:
    """Revision, start and end. A day the calendar does not work, or a shift of another day, is no shift."""
    found = None
    if calendar_id is not None:
        loaded = load_calendars([calendar_id], day, day, approved_only=True)
        found = revision_on(loaded.get(str(calendar_id), []), day)
    if found is None:
        refuse(R7.CALENDAR_NOT_APPROVED, field="business_date")
    if str(shift_id) not in calendar_windows.shifts_on(found, day)[0]:
        refuse(R7.INVALID, field="shift_id", detail="the calendar of the line has no such shift on this date")
    whole = replace(found.shifts[str(shift_id)], breaks=())
    ((start, end),) = calendar_windows.shift_windows(whole, day)
    return uuid.UUID(found.revision_id), start, end


def planned_shifts(line: LineInstance, day: dt.date) -> list[PlannedShift] | None:
    """The shifts the approved calendar of the line has on this day, so that a supervisor can name the one he
    opens. ``None``: no approved calendar; an empty list: the calendar does not work on this day."""
    if line.calendar_id is None:
        return None
    loaded = load_calendars([line.calendar_id], day, day, approved_only=True)
    found = revision_on(loaded.get(str(line.calendar_id), []), day)
    if found is None:
        return None
    ids = [uuid.UUID(x) for x in calendar_windows.shifts_on(found, day)[0]]
    titles = dict(CalendarShift.objects.filter(pk__in=ids).values_list("pk", "title_fa"))
    opened = ShiftInstance.objects.filter(line=line, business_date=day).exclude(status="WITHDRAWN")
    known = dict(opened.values_list("shift_id", "pk"))
    out = []
    for pk in ids:
        _revision, start, end = _window(line.calendar_id, day, pk)
        out.append(PlannedShift(pk, titles[pk], start, end, known.get(pk)))
    return sorted(out, key=lambda x: (x.start, str(x.shift_id)))


def open_shift(
    caller: Caller,
    *,
    line_id: Any,
    business_date: Any,
    shift_id: Any,
    request_id: uuid.UUID | None = None,
) -> ShiftInstance:
    """Today's shift. The caller is its supervisor; he decides on the handover of the working day before."""
    wanted = uuid7(line_id, field="line_id")

    def may() -> None:
        authorize(caller, MANAGE, line_scope(wanted))

    may()
    line, shift = active_line(wanted), uuid7(shift_id, field="shift_id")
    if not isinstance(business_date, dt.date) or isinstance(business_date, dt.datetime):
        refuse(R7.INVALID, field="business_date")
    with changing(caller, None, may, request_id) as uow:
        if business_date != local_day(db_now()):
            refuse(R7.SHIFT_NOT_TODAY, field="business_date", detail="a shift is opened on its own day")
        same = ShiftInstance.objects.filter(line=line, business_date=business_date, shift_id=shift)
        if same.exclude(status="WITHDRAWN").exists():
            refuse(R7.SHIFT_ALREADY_OPEN)
        revision, start, end = _window(line.calendar_id, business_date, shift)
        row = ShiftInstance.objects.create(
            line=line,
            business_date=business_date,
            calendar_revision_id=revision,
            shift_id=shift,
            planned_start_at=start,
            planned_end_at=end,
            supervisor_id=caller.user_id,
            created_by_id=caller.user_id,
        )
        row.refresh_from_db()
        _event(uow, row, "open", "opened", business_date=business_date.isoformat())
    return row


def withdraw_shift(
    caller: Caller,
    shift_instance_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ShiftInstance:
    """A shift opened by mistake: only by the person who opened it, on the same day, while nothing hangs on it
    (an own wrong entry, as DEC-117 (a)). It then counts as never opened, and the right one can be opened.
    An absent supervisor is another matter: ``standin.replace_supervisor``."""
    shift, why = find_shift(caller, MANAGE, shift_instance_id), reason7(reason)

    def may() -> None:
        authorize(caller, MANAGE, line_scope(shift.line_id))

    with changing(caller, None, may, request_id) as uow:
        shift.refresh_from_db()
        check_version(shift, expected_version)
        edge7("production_shift_instance", shift.status, "WITHDRAWN")
        if caller.user_id != shift.supervisor_id or shift.replaced_supervisor_id is not None:
            raise AccessDenied("only the person who opened the shift withdraws it")
        if shift.business_date != local_day(db_now()):
            refuse(R7.SHIFT_NOT_TODAY, detail="a shift is withdrawn on its own day")
        used = [
            ShiftTargetRevision.objects.filter(shift_instance=shift),
            ShiftPresence.objects.filter(shift_instance=shift),
            ShiftHandover.objects.filter(
                shift_instance__line_id=shift.line_id, decided_at__gte=shift.created_at
            ),
        ]
        if any(rows.exists() for rows in used):
            refuse(R7.STATE_NOT_ALLOWED, detail="the shift was used: target, presence or a decided handover")
        _move(caller, shift, "WITHDRAWN")
        _event(uow, shift, "withdraw", "withdrawn", reason=why)
        shift.refresh_from_db()
    return shift


# ------------------------------------------------------------------------------------------- target
def _minutes(value: Any) -> Decimal:
    """Person-minutes, never SWU (DEC-113)."""
    if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value < _LIMIT:
        refuse(R7.INVALID, field="target_person_min")
    if value != round(value, 4):
        refuse(R7.INVALID, field="target_person_min", detail="at most four decimals")
    return value


def revise_shift_target(
    caller: Caller,
    shift_instance_id: Any,
    *,
    target_person_min: Any,
    reason: Any,
    request_id: uuid.UUID | None = None,
) -> ShiftTargetRevision:
    """Adds a revision, the earlier ones stay. The latest revision once more is a repetition."""
    shift = find_shift(caller, TARGET, shift_instance_id)
    target, why = _minutes(target_person_min), reason7(reason)
    out: list[ShiftTargetRevision] = []

    def may() -> None:
        authorize(caller, TARGET, line_scope(shift.line_id))

    with changing(caller, None, may, request_id) as uow:
        shift.refresh_from_db()
        last = ShiftTargetRevision.objects.filter(shift_instance=shift).order_by("-revision_no").first()
        if last is not None and (last.target_person_min, last.reason, last.created_by_id) == (
            target,
            why,
            caller.user_id,
        ):
            out.append(last)
            raise NothingToDo
        if shift.status != "OPEN":
            refuse(R7.SHIFT_CLOSED)
        not_too_late(caller, TARGET, line_scope(shift.line_id), over=day_over(shift, db_now()))
        out.append(
            ShiftTargetRevision.objects.create(
                shift_instance=shift,
                revision_no=1 if last is None else last.revision_no + 1,
                target_person_min=target,
                source="ADJUSTED",
                reason=why,
                created_by_id=caller.user_id,
            )
        )
        _event(uow, shift, "revise_target", "target_revised", revision_no=out[0].revision_no, reason=why)
    return out[0]


# ------------------------------------------------------------------------------------------- presence
def _presence(values: Any) -> dict[uuid.UUID, bool]:
    """Yes or no for each person. Nothing else is taken, above all no reason (DEC-120 (c))."""
    if isinstance(values, (str, bytes, Mapping)) or not isinstance(values, Iterable):
        refuse(R7.INVALID, field="entries")
    out: dict[uuid.UUID, bool] = {}
    for i, v in enumerate(values):
        at = f"entries[{i}]"
        if not isinstance(v, Mapping) or set(v) != {"member_id", "present"}:
            refuse(R7.INVALID, field=at)
        member = uuid7(v["member_id"], field=f"{at}.member_id")
        if member in out:
            refuse(R7.INVALID, field=at, detail="a person is listed twice")
        out[member] = yes_no(v["present"], field=f"{at}.present")
    if not out:
        refuse(R7.REQUIRED, field="entries")
    return out


def people_of(line_id: uuid.UUID, day: dt.date) -> QuerySet[WorkforceMember]:
    """Who belongs to the line on this day: it is his home line, or he is assigned to it."""
    lent = assigned(day).filter(line_id=line_id)
    return WorkforceMember.objects.filter(
        Q(home_line_id=line_id) | Q(pk__in=lent.values("member_id")), status="ACTIVE"
    )


def presence_list(shift: ShiftInstance) -> list[tuple[WorkforceMember, bool | None]]:
    """The people of the line on that day and whoever was already marked; None: nothing is recorded of him.
    Each carries ``name_mark`` (REV-1964)."""
    known = dict(ShiftPresence.objects.filter(shift_instance=shift).values_list("member_id", "present"))
    people = WorkforceMember.objects.filter(
        Q(pk__in=people_of(shift.line_id, shift.business_date).values("pk")) | Q(pk__in=known)
    )
    return [(p, known.get(p.pk)) for p in marked(people).order_by("display_label", "pk")]


def record_presence(
    caller: Caller,
    shift_instance_id: Any,
    *,
    entries: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ShiftInstance:
    """Who of the people of the line is there. Who is not listed stays as he was, or unknown. The audit names
    the people, the event nobody, and neither the answer: it is personal and stays in its own row only.
    After the end of the day only the production manager (DEC-154)."""
    shift, given = find_shift(caller, MANAGE, shift_instance_id), _presence(entries)

    def may() -> None:
        authorize(caller, MANAGE, line_scope(shift.line_id))
        policy_in_force().require("DEC-120")

    with changing(caller, None, may, request_id) as uow:
        shift.refresh_from_db()
        check_version(shift, expected_version)
        if shift.status not in ("OPEN", "HANDOVER_PENDING"):
            refuse(R7.SHIFT_CLOSED)
        not_too_late(caller, MANAGE, line_scope(shift.line_id), over=day_over(shift, db_now()))
        if people_of(shift.line_id, shift.business_date).filter(pk__in=given).count() != len(given):
            refuse(R7.INVALID, field="entries", detail="somebody is not an active person of this line")
        known = {p.member_id: p for p in ShiftPresence.objects.filter(shift_instance=shift)}
        changed = sorted(k for k, yes in given.items() if k not in known or known[k].present != yes)
        if not changed:
            raise NothingToDo
        for member in changed:
            if member in known:
                ShiftPresence.objects.filter(pk=known[member].pk).update(
                    present=given[member], updated_by_id=caller.user_id, updated_at=Now()
                )
            else:
                ShiftPresence.objects.create(
                    shift_instance=shift,
                    member_id=member,
                    present=given[member],
                    created_by_id=caller.user_id,
                )
        ShiftInstance.objects.filter(pk=shift.pk).update(updated_by_id=caller.user_id, updated_at=Now())
        _event(uow, shift, "record_presence", "presence_recorded", member_ids=[str(k) for k in changed])
        shift.refresh_from_db()
    return shift


# ------------------------------------------------------------------------------------------- handover
def _handover_event(uow: UnitOfWork, h: ShiftHandover, verb: str, event: str, before: str) -> None:
    h.refresh_from_db()
    record7(
        uow,
        "production.shift",
        verb,
        event,
        h.shift_instance,
        {
            "shift_instance_id": h.shift_instance_id,
            "handover_id": h.pk,
            "status": h.status,
            "same_person": h.same_person,
        },
        before={"status": before},
        after={"status": h.status, "same_person": h.same_person, "line_count": h.line_count},
    )


def _move(caller: Caller, shift: ShiftInstance, state: str) -> None:
    edge7("production_shift_instance", shift.status, state)
    ShiftInstance.objects.filter(pk=shift.pk).update(
        status=state, updated_by_id=caller.user_id, updated_at=Now()
    )


def submit_handover(
    caller: Caller,
    shift_instance_id: Any,
    *,
    expected_version: int,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> ShiftHandover:
    """Open pieces, running work and stops as they stand now; the figures never change afterwards. Running
    work is listed, not stopped."""
    shift = find_shift(caller, MANAGE, shift_instance_id)
    text = text7(note, field="note", max_len=1000)

    def may() -> None:
        authorize(caller, MANAGE, line_scope(shift.line_id))

    with changing(caller, None, may, request_id) as uow:
        shift.refresh_from_db()
        check_version(shift, expected_version)
        if db_now() < shift.planned_start_at:
            refuse(R7.STATE_NOT_ALLOWED, detail="the shift has not begun")
        _move(caller, shift, "HANDOVER_PENDING")
        wip = open_wip(caller, line_id=shift.line_id)
        running = ProductionActivity.objects.filter(
            batch_operation__line_id=shift.line_id, state__in=("RUNNING", "PAUSED")
        ).order_by("started_at", "pk")
        stops = open_downtimes(caller, line_id=shift.line_id)
        conflicts = OfflineConflict.objects.filter(
            status="OPEN", offline_event__activity__batch_operation__line_id=shift.line_id
        )
        row = ShiftHandover.objects.create(
            shift_instance=shift,
            open_downtime_ids=[str(d.production_downtime_id) for d in stops],
            open_activity_ids=[str(pk) for pk in running.values_list("pk", flat=True)],
            open_offline_conflict_count=conflicts.count(),
            line_count=len(wip),
            note=text,
            given_by_id=caller.user_id,
            created_by_id=caller.user_id,
        )
        ShiftHandoverLine.objects.bulk_create(
            ShiftHandoverLine(
                handover=row,
                batch_operation_id=w.batch_operation_id,
                ready_qty=w.ready_qty,
                rework_open_qty=w.rework_open_qty,
                qc_undecided_qty=w.qc_undecided_qty,
            )
            for w in wip
        )
        _handover_event(uow, row, "submit_handover", "handover_submitted", "OPEN")
    return row


def next_shift(shift: ShiftInstance) -> ShiftInstance | None:
    """The first shift opened on the line for a later day; its supervisor receives (DEC-118 (a)). It cannot be
    opened ahead, so nothing is received on the day of the shift itself."""
    rows = ShiftInstance.objects.filter(line_id=shift.line_id, business_date__gt=shift.business_date)
    return rows.exclude(status="WITHDRAWN").order_by("planned_start_at").first()


def _counts(values: Any) -> dict[uuid.UUID, int]:
    if isinstance(values, (str, bytes, Mapping)) or not isinstance(values, Iterable):
        refuse(R7.INVALID, field="counts")
    out: dict[uuid.UUID, int] = {}
    for i, v in enumerate(values):
        at = f"counts[{i}]"
        if not isinstance(v, Mapping) or set(v) != {"batch_operation_id", "counted_qty"}:
            refuse(R7.INVALID, field=at)
        op = uuid7(v["batch_operation_id"], field=f"{at}.batch_operation_id")
        if op in out:
            refuse(R7.INVALID, field=at, detail="an operation is listed twice")
        out[op] = pieces(v["counted_qty"], field=f"{at}.counted_qty", minimum=0)
    return out


def decide_handover(
    caller: Caller,
    handover_id: Any,
    *,
    accept: bool,
    expected_version: int,
    counts: Any = (),
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> ShiftHandover:
    """Accept or dispute; both close the shift. A dispute records the count of the receiver and changes no
    quantity: differences are corrected by entries."""
    has_action(caller, MANAGE)
    yes_no(accept, field="accept")
    pk = uuid7(handover_id, field="handover_id")
    row = ShiftHandover.objects.select_related("shift_instance").filter(pk=pk).first()
    if row is None:
        raise NotFound()
    shift = row.shift_instance

    def may() -> None:
        authorize(caller, MANAGE, line_scope(shift.line_id))

    may()
    given, text = _counts(counts), text7(note, field="note", max_len=1000)
    with changing(caller, None, may, request_id) as uow:
        row.refresh_from_db()
        shift.refresh_from_db()
        check_version(row, expected_version)
        state = "ACCEPTED" if accept else "DISPUTED"
        edge7("production_shift_handover", row.status, state)
        following = next_shift(shift)
        if following is None or local_day(db_now()) <= shift.business_date:
            refuse(R7.STATE_NOT_ALLOWED, detail="the shift of the next working day is not opened yet")
        if following.supervisor_id != caller.user_id:
            raise AccessDenied("only the supervisor of the next working day of the line decides")
        if following.replaced_supervisor_id is not None and caller.user_id == row.given_by_id:
            refuse(R7.SUPERVISOR_HANDED_OVER, detail="handed over after he took the place of another one")
        lines = {x.batch_operation_id: x for x in ShiftHandoverLine.objects.filter(handover=row)}
        if set(given) - set(lines):
            refuse(R7.INVALID, field="counts", detail="an operation is not part of this handover")
        for op, n in given.items():
            ShiftHandoverLine.objects.filter(pk=lines[op].pk).update(counted_qty=n)
        ShiftHandover.objects.filter(pk=row.pk).update(
            status=state,
            received_by_id=caller.user_id,
            same_person=caller.user_id == row.given_by_id,
            decided_at=Now(),
            decision_note=text,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _move(caller, shift, "CLOSED")
        verb = "accept_handover" if accept else "dispute_handover"
        _handover_event(uow, row, verb, "handed_over", "SUBMITTED")
    return row
