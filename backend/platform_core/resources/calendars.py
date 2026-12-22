"""Working calendars and their revisions (PHASE_05 / 05.3; STATE_TRANSITIONS 8.2; DEC-013 (a) / DEC-034 (a)
PROVISIONAL; INV-05-05).

* A calendar (FACTORY / LINE / CREW) carries no content; content lives in revisions valid on
  ``[valid_from, valid_to)``. **Nothing is seeded** - every shift, break, weekday, crew rotation day and
  exception is entered by the factory.
* Revision lifecycle: DRAFT (content editable) -> SUBMITTED (at least one shift and a week pattern or a
  rotation; DB guard too) -> APPROVED (``resource.calendar.approve``, approver != maker) / REJECTED (reason).
  One open (DRAFT / SUBMITTED) revision per calendar. A new revision may copy the content of a parent
  revision of the same calendar (lineage ``parent_revision``).
* Approval supersedes every APPROVED revision of the same calendar whose validity overlaps the new one, in
  the same transaction (DB: one APPROVED revision per calendar and date). The superseded revision's dates are
  frozen (05.2 guard), so the days it covered outside the new revision have no APPROVED calendar any more -
  the capacity read model reports them as uncovered and the solver never invents time for them (reported
  gap, see 05.3 REPORT).
* A shift crossing midnight is derived from its clock times (``end < start``); a shift of zero length is
  refused. The shifts worked on one weekday never overlap (checked here, minutes after local midnight).
* Breaks: ``counts_as_work`` NULL = not decided -> the time is excluded (DEC-013 (a)).
"""

from __future__ import annotations

import datetime as dt
import itertools
import re
import uuid
from collections.abc import Iterable
from typing import Any, Final

from django.db.models import Max, Q
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.engineering.models import RevisionStatus
from platform_core.planning.common import CODE_PATTERN, CREW_PATTERN, SHIFT_CODE_PATTERN
from platform_core.planning.machines import CALENDAR_REVISION
from platform_core.planning.p5common import (
    authorize,
    check_version,
    edge5,
    lock,
    not_same,
    reason5,
    record5,
    text5,
)
from platform_core.planning.refusals import R5, refuse

from .models import (
    CalendarBreak,
    CalendarException,
    CalendarRevision,
    CalendarRotationDay,
    CalendarScope,
    CalendarShift,
    CalendarWeekDay,
    ExceptionKind,
    ResourceCalendar,
)

READ: Final = "resource.calendar.read"
MANAGE: Final = "resource.calendar.manage"
APPROVE: Final = "resource.calendar.approve"
CAL_RES: Final = "resource.calendar"
REV_RES: Final = "resource.calendar_revision"
_CODE_RE: Final = re.compile(CODE_PATTERN)
_SHIFT_RE: Final = re.compile(SHIFT_CODE_PATTERN)
_CREW_RE: Final = re.compile(CREW_PATTERN)
_OPEN: Final = (RevisionStatus.DRAFT, RevisionStatus.SUBMITTED)


def _payload(r: CalendarRevision) -> dict[str, Any]:
    return {
        "id": str(r.pk),
        "calendar_id": str(r.calendar_id),
        "revision_no": r.revision_no,
        "status": r.status,
    }


def _date(value: Any, *, field: str, required: bool = True) -> dt.date | None:
    if value is None and not required:
        return None
    if not isinstance(value, dt.date) or isinstance(value, dt.datetime):
        refuse(R5.INVALID, field=field)
    return value


def _time(value: Any, *, field: str) -> dt.time:
    if not isinstance(value, dt.time) or value.tzinfo is not None:
        refuse(R5.INVALID, field=field, detail="a local wall-clock time (Asia/Tehran) without a zone")
    if value.second or value.microsecond:
        refuse(R5.INVALID, field=field, detail="calendar times are whole minutes")
    return value


def _cycle(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 366:
        refuse(R5.INVALID, field="rotation_cycle_days")
    return value


def _minutes(t: dt.time) -> int:
    return t.hour * 60 + t.minute


def _span(s: CalendarShift) -> tuple[int, int]:
    a, b = _minutes(s.start_local), _minutes(s.end_local)
    return a, (b + 1440 if s.crosses_midnight else b)


# --------------------------------------------------------------------------------------------- calendars
def create_calendar(
    caller: Caller, *, code: str, title_fa: str, scope_kind: str, request_id: uuid.UUID | None = None
) -> ResourceCalendar:
    authorize(caller, MANAGE)
    c = text5(code, field="code", max_len=32, required=True)
    if not _CODE_RE.fullmatch(c):
        refuse(R5.INVALID, field="code")
    if scope_kind not in CalendarScope.values:
        refuse(R5.INVALID, field="scope_kind")
    title = text5(title_fa, field="title_fa", max_len=200, required=True)
    with unit_of_work(caller.context(request_id)) as uow:
        if ResourceCalendar.objects.filter(code=c).exists():
            refuse(R5.INVALID, field="code", detail="the calendar code is taken")
        cal = ResourceCalendar.objects.create(
            code=c,
            title_fa=title,
            scope_kind=scope_kind,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        cal.refresh_from_db()
        record5(
            uow,
            resource=CAL_RES,
            verb="create",
            event="created",
            obj=cal,
            payload={"id": str(cal.pk), "scope_kind": cal.scope_kind},
        )
    return cal


def _copy_content(src: CalendarRevision, dst: CalendarRevision, user_id: uuid.UUID) -> None:
    who = {"created_by_id": user_id, "updated_by_id": user_id}
    shift_map: dict[uuid.UUID, uuid.UUID] = {}
    for s in CalendarShift.objects.filter(calendar_revision=src).order_by("shift_code"):
        n = CalendarShift.objects.create(
            calendar_revision=dst,
            shift_code=s.shift_code,
            title_fa=s.title_fa,
            start_local=s.start_local,
            end_local=s.end_local,
            crosses_midnight=s.crosses_midnight,
            **who,
        )
        shift_map[s.pk] = n.pk
    for b in CalendarBreak.objects.filter(calendar_revision=src).order_by("shift_id", "start_local"):
        CalendarBreak.objects.create(
            calendar_revision=dst,
            shift_id=shift_map[b.shift_id],
            start_local=b.start_local,
            end_local=b.end_local,
            counts_as_work=b.counts_as_work,
            **who,
        )
    for w in CalendarWeekDay.objects.filter(calendar_revision=src).order_by("iso_weekday", "shift_id"):
        CalendarWeekDay.objects.create(
            calendar_revision=dst, iso_weekday=w.iso_weekday, shift_id=shift_map[w.shift_id], **who
        )
    if dst.rotation_cycle_days is not None:
        for d in CalendarRotationDay.objects.filter(
            calendar_revision=src, cycle_day__lte=dst.rotation_cycle_days
        ).order_by("crew_code", "cycle_day"):
            CalendarRotationDay.objects.create(
                calendar_revision=dst,
                crew_code=d.crew_code,
                cycle_day=d.cycle_day,
                shift_id=shift_map[d.shift_id] if d.shift_id else None,
                **who,
            )
    lo, hi = dst.valid_from, dst.valid_to
    for e in CalendarException.objects.filter(calendar_revision=src, exception_date__gte=lo).order_by(
        "exception_date", "shift_id"
    ):
        if hi is not None and e.exception_date >= hi:
            continue
        CalendarException.objects.create(
            calendar_revision=dst,
            exception_date=e.exception_date,
            kind=e.kind,
            shift_id=shift_map[e.shift_id] if e.shift_id else None,
            note=e.note,
            **who,
        )


def create_calendar_revision(
    caller: Caller,
    calendar_id: uuid.UUID,
    *,
    valid_from: dt.date,
    valid_to: dt.date | None = None,
    rotation_cycle_days: int | None = None,
    parent_revision_id: uuid.UUID | None = None,
    change_reason: str = "",
    request_id: uuid.UUID | None = None,
) -> CalendarRevision:
    """A DRAFT revision; with ``parent_revision_id`` the parent's content is copied (shift ids remapped;
    exceptions outside the new validity and rotation days outside the new cycle are not copied)."""
    authorize(caller, MANAGE)
    lo = _date(valid_from, field="valid_from")
    hi = _date(valid_to, field="valid_to", required=False)
    assert lo is not None
    if hi is not None and not lo < hi:
        refuse(R5.INTERVAL_INVALID, field="valid_to", detail="validity is half-open [valid_from, valid_to)")
    cycle = _cycle(rotation_cycle_days)
    with unit_of_work(caller.context(request_id)) as uow:
        cal = lock(ResourceCalendar, calendar_id)
        if CalendarRevision.objects.filter(calendar=cal, status__in=_OPEN).exists():
            refuse(R5.OPEN_VERSION_EXISTS, field="calendar_id")
        last = CalendarRevision.objects.filter(calendar=cal).aggregate(m=Max("revision_no"))["m"] or 0
        why = (
            reason5(change_reason, field="change_reason", max_len=1000)
            if last
            else text5(change_reason, field="change_reason", max_len=1000)
        )
        parent = None
        if parent_revision_id is not None:
            parent = CalendarRevision.objects.filter(pk=parent_revision_id, calendar=cal).first()
            if parent is None:
                refuse(R5.INVALID, field="parent_revision_id")
        rev = CalendarRevision.objects.create(
            calendar=cal,
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why,
            valid_from=lo,
            valid_to=hi,
            rotation_cycle_days=cycle,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        if parent is not None:
            _copy_content(parent, rev, caller.user_id)
        rev.refresh_from_db()
        record5(uow, resource=REV_RES, verb="create", event="created", obj=rev, payload=_payload(rev))
    return rev


# ------------------------------------------------------------------------------------- draft content
def _draft(revision_id: uuid.UUID, expected_version: int) -> CalendarRevision:
    rev = lock(CalendarRevision, revision_id)
    check_version(rev, expected_version)
    if rev.status != RevisionStatus.DRAFT:
        refuse(R5.STATE_NOT_ALLOWED, field="status", detail="calendar content changes only while DRAFT")
    return rev


def _changed(uow: UnitOfWork, caller: Caller, rev: CalendarRevision, change: str, ref_id: uuid.UUID) -> None:
    CalendarRevision.objects.filter(pk=rev.pk).update(updated_by_id=caller.user_id, updated_at=Now())
    rev.refresh_from_db()
    record5(
        uow,
        resource=REV_RES,
        verb=change.lower(),
        event="content_changed",
        obj=rev,
        payload={**_payload(rev), "change": change, "ref_id": str(ref_id)},
    )


def _shift_of(rev: CalendarRevision, shift_id: Any, *, field: str = "shift_id") -> CalendarShift:
    s = CalendarShift.objects.filter(pk=shift_id, calendar_revision=rev).first()
    if s is None:
        refuse(R5.INVALID, field=field, detail="the shift belongs to the same calendar revision")
    return s


def _no_overlap(shifts: Iterable[CalendarShift], *, field: str) -> None:
    spans = sorted(_span(s) for s in shifts)
    for (_a1, b1), (a2, _b2) in itertools.pairwise(spans):
        if a2 < b1:
            refuse(R5.INTERVAL_INVALID, field=field, detail="the shifts of one day never overlap")


def add_shift(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    shift_code: str,
    title_fa: str,
    start_local: dt.time,
    end_local: dt.time,
    request_id: uuid.UUID | None = None,
) -> CalendarShift:
    authorize(caller, MANAGE)
    code = text5(shift_code, field="shift_code", max_len=16, required=True)
    if not _SHIFT_RE.fullmatch(code):
        refuse(R5.INVALID, field="shift_code")
    title = text5(title_fa, field="title_fa", max_len=100, required=True)
    a, b = _time(start_local, field="start_local"), _time(end_local, field="end_local")
    if a == b:
        refuse(R5.INTERVAL_INVALID, field="end_local", detail="a shift has a length")
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _draft(revision_id, expected_version)
        if CalendarShift.objects.filter(calendar_revision=rev, shift_code=code).exists():
            refuse(R5.INVALID, field="shift_code", detail="the shift code is taken in this revision")
        s = CalendarShift.objects.create(
            calendar_revision=rev,
            shift_code=code,
            title_fa=title,
            start_local=a,
            end_local=b,
            crosses_midnight=b < a,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        _changed(uow, caller, rev, "SHIFT_ADDED", s.pk)
    return s


def remove_shift(
    caller: Caller,
    shift_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> CalendarRevision:
    """Removes the shift and every break / weekday / rotation day / exception that names it (DRAFT)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        s = CalendarShift.objects.filter(pk=shift_id).first()
        if s is None:
            raise NotFound()
        rev = _draft(s.calendar_revision_id, expected_version)
        for model in (CalendarBreak, CalendarWeekDay, CalendarRotationDay, CalendarException):
            model.objects.filter(shift_id=s.pk).delete()
        CalendarShift.objects.filter(pk=s.pk).delete()
        _changed(uow, caller, rev, "SHIFT_REMOVED", shift_id)
    return rev


def add_break(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    shift_id: uuid.UUID,
    start_local: dt.time,
    end_local: dt.time,
    counts_as_work: bool | None = None,
    request_id: uuid.UUID | None = None,
) -> CalendarBreak:
    """``counts_as_work`` None = not decided (excluded from working time, DEC-013 (a))."""
    authorize(caller, MANAGE)
    a, b = _time(start_local, field="start_local"), _time(end_local, field="end_local")
    if a == b:
        refuse(R5.INTERVAL_INVALID, field="end_local")
    if counts_as_work is not None and not isinstance(counts_as_work, bool):
        refuse(R5.INVALID, field="counts_as_work")
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _draft(revision_id, expected_version)
        s = _shift_of(rev, shift_id)
        lo, hi = _span(s)
        off_a = (_minutes(a) - lo) % 1440
        off_b = (_minutes(b) - lo) % 1440 or 1440
        if not off_a < off_b <= hi - lo:
            refuse(R5.INTERVAL_INVALID, field="start_local", detail="a break lies inside its shift")
        if CalendarBreak.objects.filter(shift=s, start_local=a).exists():
            refuse(R5.INVALID, field="start_local", detail="a break with this start exists")
        brk = CalendarBreak.objects.create(
            calendar_revision=rev,
            shift=s,
            start_local=a,
            end_local=b,
            counts_as_work=counts_as_work,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        _changed(uow, caller, rev, "BREAK_ADDED", brk.pk)
    return brk


def remove_break(
    caller: Caller, break_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> CalendarRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        brk = CalendarBreak.objects.filter(pk=break_id).first()
        if brk is None:
            raise NotFound()
        rev = _draft(brk.calendar_revision_id, expected_version)
        CalendarBreak.objects.filter(pk=brk.pk).delete()
        _changed(uow, caller, rev, "BREAK_REMOVED", break_id)
    return rev


def set_week_day(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    iso_weekday: int,
    shift_ids: list[uuid.UUID],
    request_id: uuid.UUID | None = None,
) -> CalendarRevision:
    """Replaces the shifts worked on one ISO weekday (an empty list = the weekday is not worked)."""
    authorize(caller, MANAGE)
    if isinstance(iso_weekday, bool) or not isinstance(iso_weekday, int) or not 1 <= iso_weekday <= 7:
        refuse(R5.INVALID, field="iso_weekday")
    if len(set(shift_ids)) != len(shift_ids):
        refuse(R5.INVALID, field="shift_ids", detail="a shift is named once")
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _draft(revision_id, expected_version)
        shifts = [_shift_of(rev, sid, field="shift_ids") for sid in shift_ids]
        _no_overlap(shifts, field="shift_ids")
        CalendarWeekDay.objects.filter(calendar_revision=rev, iso_weekday=iso_weekday).delete()
        first: uuid.UUID | None = None
        for s in shifts:
            w = CalendarWeekDay.objects.create(
                calendar_revision=rev,
                iso_weekday=iso_weekday,
                shift=s,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            first = first or w.pk
        _changed(uow, caller, rev, "WEEK_DAY_SET", first or rev.pk)
    return rev


def set_rotation_day(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    crew_code: str,
    cycle_day: int,
    shift_id: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> CalendarRotationDay:
    """DEC-034 (a): crew -> shift on cycle day n (``shift_id`` None = the crew is off that day)."""
    authorize(caller, MANAGE)
    crew = text5(crew_code, field="crew_code", max_len=16, required=True)
    if not _CREW_RE.fullmatch(crew):
        refuse(R5.INVALID, field="crew_code")
    if isinstance(cycle_day, bool) or not isinstance(cycle_day, int) or cycle_day < 1:
        refuse(R5.INVALID, field="cycle_day")
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _draft(revision_id, expected_version)
        if rev.rotation_cycle_days is None or cycle_day > rev.rotation_cycle_days:
            refuse(R5.INVALID, field="cycle_day", detail="rotation days lie inside the revision's cycle")
        shift = _shift_of(rev, shift_id) if shift_id is not None else None
        CalendarRotationDay.objects.filter(
            calendar_revision=rev, crew_code=crew, cycle_day=cycle_day
        ).delete()
        d = CalendarRotationDay.objects.create(
            calendar_revision=rev,
            crew_code=crew,
            cycle_day=cycle_day,
            shift=shift,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        _changed(uow, caller, rev, "ROTATION_DAY_SET", d.pk)
    return d


def add_exception(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    exception_date: dt.date,
    kind: str,
    shift_id: uuid.UUID | None = None,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> CalendarException:
    """HOLIDAY / CLOSURE / SHORT_DAY (whole day or one shift) / EXTRA_DAY (names the worked shift). A
    SHORT_DAY's reduced hours are not modelled (DEC-013 values pending): the planner excludes that day /
    shift and reports ``CALENDAR_SHORT_DAY_UNSPECIFIED``."""
    authorize(caller, MANAGE)
    day = _date(exception_date, field="exception_date")
    assert day is not None
    if kind not in ExceptionKind.values:
        refuse(R5.INVALID, field="kind")
    if kind == ExceptionKind.EXTRA_DAY and shift_id is None:
        refuse(R5.REQUIRED, field="shift_id", detail="an extra working day names the worked shift")
    text = text5(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _draft(revision_id, expected_version)
        if day < rev.valid_from or (rev.valid_to is not None and day >= rev.valid_to):
            refuse(R5.OUTSIDE_HORIZON, field="exception_date", detail="inside the revision's validity")
        shift = _shift_of(rev, shift_id) if shift_id is not None else None
        if CalendarException.objects.filter(
            calendar_revision=rev, exception_date=day, shift_id=shift.pk if shift else None
        ).exists():
            refuse(R5.INVALID, field="exception_date", detail="an exception for this day / shift exists")
        e = CalendarException.objects.create(
            calendar_revision=rev,
            exception_date=day,
            kind=kind,
            shift=shift,
            note=text,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        _changed(uow, caller, rev, "EXCEPTION_ADDED", e.pk)
    return e


def remove_exception(
    caller: Caller, exception_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> CalendarRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        e = CalendarException.objects.filter(pk=exception_id).first()
        if e is None:
            raise NotFound()
        rev = _draft(e.calendar_revision_id, expected_version)
        CalendarException.objects.filter(pk=e.pk).delete()
        _changed(uow, caller, rev, "EXCEPTION_REMOVED", exception_id)
    return rev


# --------------------------------------------------------------------------------------------- lifecycle
def submit_calendar_revision(
    caller: Caller, revision_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> CalendarRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        rev = lock(CalendarRevision, revision_id)
        check_version(rev, expected_version)
        edge5(CALENDAR_REVISION, rev.status, RevisionStatus.SUBMITTED)
        has_shift = CalendarShift.objects.filter(calendar_revision=rev).exists()
        has_pattern = (
            CalendarWeekDay.objects.filter(calendar_revision=rev).exists()
            or CalendarRotationDay.objects.filter(calendar_revision=rev).exists()
        )
        if not (has_shift and has_pattern):
            refuse(R5.CALENDAR_REVISION_EMPTY, field="content")
        CalendarRevision.objects.filter(pk=rev.pk).update(
            status=RevisionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        rev.refresh_from_db()
        record5(uow, resource=REV_RES, verb="submit", event="submitted", obj=rev, payload=_payload(rev))
    return rev


def decide_calendar_revision(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> CalendarRevision:
    authorize(caller, APPROVE)
    note = text5(reason, field="reason", max_len=1000) if approve else reason5(reason, max_len=1000)
    target = RevisionStatus.APPROVED if approve else RevisionStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        # lock order: the calendar first, then its revisions (ERD 10.1)
        head = CalendarRevision.objects.filter(pk=revision_id).values_list("calendar_id", flat=True).first()
        if head is None:
            raise NotFound()
        lock(ResourceCalendar, head)
        rev = lock(CalendarRevision, revision_id)
        check_version(rev, expected_version)
        not_same(caller, rev.created_by_id, R5.APPROVER_IS_MAKER, field="revision")
        edge5(CALENDAR_REVISION, rev.status, target)
        if approve:
            overlap = Q(valid_to__isnull=True) | Q(valid_to__gt=rev.valid_from)
            if rev.valid_to is not None:
                overlap &= Q(valid_from__lt=rev.valid_to)
            for old in (
                CalendarRevision.objects.select_for_update()
                .filter(calendar_id=rev.calendar_id, status=RevisionStatus.APPROVED)
                .filter(overlap)
                .order_by("revision_no")
            ):
                CalendarRevision.objects.filter(pk=old.pk).update(
                    status=RevisionStatus.SUPERSEDED, updated_by_id=caller.user_id, updated_at=Now()
                )
                old.refresh_from_db()
                record5(
                    uow,
                    resource=REV_RES,
                    verb="supersede",
                    event="superseded",
                    obj=old,
                    payload=_payload(old),
                )
        CalendarRevision.objects.filter(pk=rev.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        rev.refresh_from_db()
        record5(
            uow,
            resource=REV_RES,
            verb="approve" if approve else "reject",
            event="approved" if approve else "rejected",
            obj=rev,
            payload=_payload(rev),
            reason=note,
        )
    return rev


# --------------------------------------------------------------------------------------------- 05.4 replace
UNSET: Final = object()


def _shift_spec(i: int, raw: dict[str, Any]) -> dict[str, Any]:
    f = f"shifts[{i}]"
    code = text5(raw.get("shift_code"), field=f"{f}.shift_code", max_len=16, required=True)
    if not _SHIFT_RE.fullmatch(code):
        refuse(R5.INVALID, field=f"{f}.shift_code")
    a = _time(raw.get("start_local"), field=f"{f}.start_local")
    b = _time(raw.get("end_local"), field=f"{f}.end_local")
    if a == b:
        refuse(R5.INTERVAL_INVALID, field=f"{f}.end_local", detail="a shift has a length")
    given = raw.get("crosses_midnight")
    if given is not None and bool(given) != (b < a):
        refuse(R5.INVALID, field=f"{f}.crosses_midnight", detail="derived from the clock times")
    return {
        "shift_code": code,
        "title_fa": text5(raw.get("title_fa"), field=f"{f}.title_fa", max_len=100, required=True),
        "start_local": a,
        "end_local": b,
        "breaks": list(raw.get("breaks") or []),
    }


def replace_calendar_content(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    valid_from: Any = UNSET,
    valid_to: Any = UNSET,
    shifts: Any = UNSET,
    week_pattern: Any = UNSET,
    rotation: Any = UNSET,
    exceptions: Any = UNSET,
    request_id: uuid.UUID | None = None,
) -> CalendarRevision:
    """05.4 ``updateCalendarRevision`` (DRAFT only): replaces the validity and / or whole content sections in
    one unit of work. Shifts are matched by ``shift_code``; a section that is not given keeps its rows
    (re-linked to the new shift of the same code - a section naming a removed code is refused). Breaks are
    given inside their shift; ``counts_as_work`` NULL = not decided (excluded, DEC-013 (a)). Rotation =
    DEC-034 (a): one shift code (or NULL = off) per crew and cycle day. Same checks as the single-row edits
    above (one shift per code, no zero-length shift, breaks inside their shift, the shifts of a weekday
    never overlap, exceptions inside the validity, an extra day names its shift). One ``content_changed``
    event (``CONTENT_REPLACED``)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _draft(revision_id, expected_version)
        lo = rev.valid_from if valid_from is UNSET else _date(valid_from, field="valid_from")
        hi = rev.valid_to if valid_to is UNSET else _date(valid_to, field="valid_to", required=False)
        assert lo is not None
        if hi is not None and not lo < hi:
            refuse(
                R5.INTERVAL_INVALID, field="valid_to", detail="validity is half-open [valid_from, valid_to)"
            )
        old_shifts = {s.pk: s for s in CalendarShift.objects.filter(calendar_revision=rev)}
        code_of = {pk: s.shift_code for pk, s in old_shifts.items()}
        old_breaks = [
            (code_of[b.shift_id], b.start_local, b.end_local, b.counts_as_work)
            for b in CalendarBreak.objects.filter(calendar_revision=rev)
        ]
        old_week = [
            (w.iso_weekday, code_of[w.shift_id])
            for w in CalendarWeekDay.objects.filter(calendar_revision=rev)
        ]
        old_rot = [
            (r.crew_code, r.cycle_day, code_of.get(r.shift_id) if r.shift_id else None)
            for r in CalendarRotationDay.objects.filter(calendar_revision=rev)
        ]
        old_exc = [
            (e.exception_date, e.kind, code_of.get(e.shift_id) if e.shift_id else None, e.note)
            for e in CalendarException.objects.filter(calendar_revision=rev)
        ]
        # ---- target content (python values, validated)
        new_shifts: list[dict[str, Any]]
        if shifts is UNSET:
            new_shifts = [
                {
                    "shift_code": s.shift_code,
                    "title_fa": s.title_fa,
                    "start_local": s.start_local,
                    "end_local": s.end_local,
                    "breaks": [
                        {"start_local": b[1], "end_local": b[2], "counts_as_work": b[3]}
                        for b in old_breaks
                        if b[0] == s.shift_code
                    ],
                }
                for s in sorted(old_shifts.values(), key=lambda x: x.shift_code)
            ]
        else:
            new_shifts = [_shift_spec(i, dict(x)) for i, x in enumerate(shifts or [])]
        codes = [s["shift_code"] for s in new_shifts]
        if len(set(codes)) != len(codes):
            refuse(R5.INVALID, field="shifts", detail="a shift code is used once per revision")
        week = (
            old_week
            if week_pattern is UNSET
            else [(int(d["iso_weekday"]), str(c)) for d in (week_pattern or []) for c in d["shift_codes"]]
        )
        if rotation is UNSET:
            cycle = rev.rotation_cycle_days
            rot = old_rot
        elif rotation is None:
            cycle, rot = None, []
        else:
            cycle = _cycle(rotation.get("cycle_days"))
            rot = []
            for i, crew in enumerate(rotation.get("crews") or []):
                crew_code = text5(
                    crew.get("crew_code"), field=f"rotation.crews[{i}]", max_len=16, required=True
                )
                if not _CREW_RE.fullmatch(crew_code):
                    refuse(R5.INVALID, field=f"rotation.crews[{i}].crew_code")
                seq = list(crew.get("shift_sequence") or [])
                if cycle is None or len(seq) != cycle:
                    refuse(
                        R5.INVALID,
                        field=f"rotation.crews[{i}].shift_sequence",
                        detail="one entry per cycle day",
                    )
                rot.extend((crew_code, n + 1, code) for n, code in enumerate(seq))
        exc = (
            old_exc
            if exceptions is UNSET
            else [
                (e["date"], e["kind"], c, e.get("note") or "")
                for e in (exceptions or [])
                for c in (e.get("shift_codes") or [None])
            ]
        )
        known = set(codes)
        code: str | None
        for _d, code in week:
            if code not in known:
                refuse(R5.INVALID, field="week_pattern", detail="a weekday names a shift of the revision")
        for _crew, _n, code in rot:
            if code is not None and code not in known:
                refuse(R5.INVALID, field="rotation", detail="a rotation day names a shift of the revision")
        for d, kind, code, note in exc:
            if kind not in ExceptionKind.values:
                refuse(R5.INVALID, field="exceptions")
            if kind == ExceptionKind.EXTRA_DAY and code is None:
                refuse(R5.REQUIRED, field="exceptions", detail="an extra working day names the worked shift")
            if code is not None and code not in known:
                refuse(R5.INVALID, field="exceptions", detail="an exception names a shift of the revision")
            if d < lo or (hi is not None and d >= hi):
                refuse(R5.OUTSIDE_HORIZON, field="exceptions", detail="inside the revision's validity")
            text5(note, field="exceptions.note", max_len=500)
        if len({(d, c) for d, _k, c, _n in exc}) != len(exc):
            refuse(R5.INVALID, field="exceptions", detail="one exception per day and shift")
        # ---- write: children first (FKs), then the revision validity / cycle, then the new rows
        for model in (CalendarBreak, CalendarWeekDay, CalendarRotationDay, CalendarException):
            model.objects.filter(calendar_revision=rev).delete()
        CalendarShift.objects.filter(calendar_revision=rev).delete()
        CalendarRevision.objects.filter(pk=rev.pk).update(
            valid_from=lo,
            valid_to=hi,
            rotation_cycle_days=cycle,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        rev.refresh_from_db()
        by_code: dict[str, CalendarShift] = {}
        for i, spec in enumerate(new_shifts):
            s = CalendarShift.objects.create(
                calendar_revision=rev,
                shift_code=spec["shift_code"],
                title_fa=spec["title_fa"],
                start_local=spec["start_local"],
                end_local=spec["end_local"],
                crosses_midnight=spec["end_local"] < spec["start_local"],
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            by_code[s.shift_code] = s
            starts: set[dt.time] = set()
            for j, b in enumerate(spec["breaks"]):
                f = f"shifts[{i}].breaks[{j}]"
                a, z = (
                    _time(b.get("start_local"), field=f"{f}.start_local"),
                    _time(b.get("end_local"), field=f"{f}.end_local"),
                )
                cw = b.get("counts_as_work")
                if cw is not None and not isinstance(cw, bool):
                    refuse(R5.INVALID, field=f"{f}.counts_as_work")
                span_lo, span_hi = _span(s)
                off_a = (_minutes(a) - span_lo) % 1440
                off_b = (_minutes(z) - span_lo) % 1440 or 1440
                if a == z or not off_a < off_b <= span_hi - span_lo or a in starts:
                    refuse(
                        R5.INTERVAL_INVALID, field=f"{f}.start_local", detail="a break lies inside its shift"
                    )
                starts.add(a)
                CalendarBreak.objects.create(
                    calendar_revision=rev,
                    shift=s,
                    start_local=a,
                    end_local=z,
                    counts_as_work=cw,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
        days: dict[int, list[CalendarShift]] = {}
        for d, code in week:
            if not 1 <= d <= 7:
                refuse(R5.INVALID, field="week_pattern")
            if by_code[code] in days.setdefault(d, []):
                refuse(R5.INVALID, field="week_pattern", detail="a shift is named once per weekday")
            days[d].append(by_code[code])
        for d, ss in sorted(days.items()):
            _no_overlap(ss, field="week_pattern")
            for s in ss:
                CalendarWeekDay.objects.create(
                    calendar_revision=rev,
                    iso_weekday=d,
                    shift=s,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
        for crew_code, n, code in rot:
            if cycle is None or n > cycle:
                refuse(R5.INVALID, field="rotation", detail="rotation days lie inside the revision's cycle")
            CalendarRotationDay.objects.create(
                calendar_revision=rev,
                crew_code=crew_code,
                cycle_day=n,
                shift=by_code[code] if code is not None else None,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        for d, kind, code, note in exc:
            CalendarException.objects.create(
                calendar_revision=rev,
                exception_date=d,
                kind=kind,
                shift=by_code[code] if code is not None else None,
                note=note,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        _changed(uow, caller, rev, "CONTENT_REPLACED", rev.pk)
    return rev
