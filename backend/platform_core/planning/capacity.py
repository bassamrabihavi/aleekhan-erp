"""Capacity read model (PHASE_05 / 05.3; INV-05-08, INV-05-11, TC11, TC12; DEC-013 / DEC-034 (a)
APPROVED, overtime not counted until its rule is given; page 31 "available capacity").

Minutes per resource per local date, computed from **APPROVED** calendar revisions only (the solver of a
WHAT_IF scenario may use draft calendars, labelled; this read model never does):

* line: the windows of its calendar (no headcount, no capacity column - C-154);
* person (roster entry): the calendar / crew of the ACTIVE shift assignment covering the date, minus RECORDED
  planned absences; a person is counted once per window (TC12);
* machine: the calendar of its home line minus downtime (OPEN: from start to the estimated recovery, or to
  the end of the period when open-ended - INV-05-11; RELEASED: to the actual recovery; CANCELLED: none);
  ``slots`` = approved parallel slots (NULL = 1, C-179); minutes are per slot.

No approved revision covering the date -> ``minutes`` = ``None`` (unknown), never 0. Minutes are whole
minutes as text; no quantity, no SWU (DEC-012 (b)), no headcount figure is produced. Only ids are returned
(never a person's label).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engineering.models import RevisionStatus
from platform_core.maintenance.models import Downtime, DowntimeStatus, Machine, MachineStatus
from platform_core.resources.models import (
    CalendarBreak,
    CalendarException,
    CalendarRevision,
    CalendarRotationDay,
    CalendarShift,
    CalendarWeekDay,
    LineInstance,
    LineStatus,
)
from platform_core.workforce.models import (
    AbsenceStatus,
    AssignmentStatus,
    MemberStatus,
    PlannedAbsence,
    ShiftAssignment,
)

from . import calendar_windows as cw
from .p5common import authorize
from .refusals import R5, refuse

CAPACITY_READ: Final = "planning.capacity.read"
MAX_SPAN_DAYS: Final = 92  # TECHNICAL DEFAULT (response size), not a business number
_OPEN_STATES: Final = (RevisionStatus.APPROVED, RevisionStatus.SUBMITTED, RevisionStatus.DRAFT)


# ------------------------------------------------------------------------------------------- loading
def _defs(revs: list[CalendarRevision]) -> list[cw.CalendarDef]:
    ids = [r.pk for r in revs]
    shifts = list(CalendarShift.objects.filter(calendar_revision_id__in=ids))
    breaks: dict[uuid.UUID, list[cw.BreakDef]] = defaultdict(list)
    for b in CalendarBreak.objects.filter(calendar_revision_id__in=ids).order_by("start_local"):
        breaks[b.shift_id].append(cw.BreakDef(b.start_local, b.end_local, b.counts_as_work))
    by_rev: dict[uuid.UUID, dict[str, cw.ShiftDef]] = defaultdict(dict)
    for s in shifts:
        by_rev[s.calendar_revision_id][str(s.pk)] = cw.ShiftDef(
            str(s.pk), s.start_local, s.end_local, s.crosses_midnight, tuple(breaks.get(s.pk, ()))
        )
    week: dict[uuid.UUID, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for w in CalendarWeekDay.objects.filter(calendar_revision_id__in=ids):
        week[w.calendar_revision_id][w.iso_weekday].append(str(w.shift_id))
    rot: dict[uuid.UUID, dict[tuple[str, int], str | None]] = defaultdict(dict)
    for r in CalendarRotationDay.objects.filter(calendar_revision_id__in=ids):
        rot[r.calendar_revision_id][(r.crew_code, r.cycle_day)] = str(r.shift_id) if r.shift_id else None
    exc: dict[uuid.UUID, list[cw.ExceptionDef]] = defaultdict(list)
    for e in CalendarException.objects.filter(calendar_revision_id__in=ids):
        exc[e.calendar_revision_id].append(
            cw.ExceptionDef(e.exception_date, e.kind, str(e.shift_id) if e.shift_id else None)
        )
    return [
        cw.CalendarDef(
            revision_id=str(r.pk),
            calendar_id=str(r.calendar_id),
            status=r.status,
            valid_from=r.valid_from,
            valid_to=r.valid_to,
            rotation_cycle_days=r.rotation_cycle_days,
            shifts=by_rev[r.pk],
            week={k: tuple(sorted(v)) for k, v in week[r.pk].items()},
            rotation=rot[r.pk],
            exceptions=tuple(sorted(exc[r.pk], key=lambda x: (x.day, x.kind, x.shift_id or ""))),
        )
        for r in revs
    ]


def load_calendars(
    calendar_ids: Iterable[uuid.UUID], first: dt.date, last: dt.date, *, approved_only: bool
) -> dict[str, list[cw.CalendarDef]]:
    """Revisions of each calendar that touch ``[first, last]`` (APPROVED only, or also SUBMITTED / DRAFT)."""
    states = (RevisionStatus.APPROVED,) if approved_only else _OPEN_STATES
    revs = list(
        CalendarRevision.objects.filter(
            calendar_id__in=list(calendar_ids), status__in=states, valid_from__lte=last
        )
        .exclude(valid_to__isnull=False, valid_to__lte=first)
        .order_by("calendar_id", "revision_no")
    )
    out: dict[str, list[cw.CalendarDef]] = defaultdict(list)
    for d in _defs(revs):
        out[d.calendar_id].append(d)
    return dict(out)


def revision_on(defs: list[cw.CalendarDef], day: dt.date) -> cw.CalendarDef | None:
    """The APPROVED revision covering ``day``; else (only when drafts were loaded) the newest open draft."""
    covering = [d for d in defs if d.covers(day)]
    approved = [d for d in covering if d.status == RevisionStatus.APPROVED]
    if approved:
        return approved[0]  # one APPROVED per calendar and date (EXCLUDE, 0047)
    return covering[-1] if covering else None


@dataclass
class CalendarSpan:
    windows: list[cw.Window]
    revisions: dict[str, str]  # revision id -> status
    short_days: list[dt.date]
    uncovered_days: list[dt.date]


def calendar_span(
    defs: list[cw.CalendarDef], first: dt.date, last: dt.date, crew: str | None = None
) -> CalendarSpan:
    out = CalendarSpan([], {}, [], [])
    day = first
    while day <= last:
        rev = revision_on(defs, day)
        if rev is None:
            out.uncovered_days.append(day)
        else:
            out.revisions[rev.revision_id] = rev.status
            ws, short = cw.windows(rev, day, day, crew)
            out.windows.extend(ws)
            out.short_days.extend(short)
        day += dt.timedelta(days=1)
    out.windows = cw.merge(out.windows)
    return out


def downtime_cuts(machine_ids: Iterable[uuid.UUID], hi: dt.datetime) -> dict[str, list[cw.Window]]:
    """Unavailable intervals per machine (INV-05-11: an OPEN downtime without an estimate runs to ``hi``)."""
    cuts: dict[str, list[cw.Window]] = defaultdict(list)
    rows = Downtime.objects.filter(
        machine_id__in=list(machine_ids), status__in=(DowntimeStatus.OPEN, DowntimeStatus.RELEASED)
    ).order_by("start_at", "id")
    for d in rows:
        if d.status == DowntimeStatus.RELEASED:
            end = d.actual_recovery_at or d.start_at
        else:
            end = d.estimated_recovery_at or hi
        if d.start_at < end:
            cuts[str(d.machine_id)].append((d.start_at, max(end, d.start_at)))
    return dict(cuts)


def absence_cuts(member_ids: Iterable[uuid.UUID]) -> dict[str, list[cw.Window]]:
    cuts: dict[str, list[cw.Window]] = defaultdict(list)
    for a in PlannedAbsence.objects.filter(member_id__in=list(member_ids), status=AbsenceStatus.RECORDED):
        cuts[str(a.member_id)].append((a.start_at, a.end_at))
    return dict(cuts)


def day_bounds(day: dt.date) -> cw.Window:
    lo = dt.datetime.combine(day, dt.time(0), tzinfo=cw.TEHRAN).astimezone(dt.UTC)
    hi = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(0), tzinfo=cw.TEHRAN).astimezone(dt.UTC)
    return lo, hi


def _per_day(
    span: CalendarSpan, first: dt.date, last: dt.date, cuts: list[cw.Window]
) -> list[dict[str, Any]]:
    days: list[dict[str, Any]] = []
    ws = cw.subtract(span.windows, cuts)
    day = first
    while day <= last:
        lo, hi = day_bounds(day)
        covered = day not in span.uncovered_days
        days.append(
            {
                "date": day.isoformat(),
                "minutes": str(cw.total_minutes(cw.clip(ws, lo, hi))) if covered else None,
            }
        )
        day += dt.timedelta(days=1)
    return days


# ------------------------------------------------------------------------------------------- read model
def available_minutes(
    caller: Caller, *, first_day: dt.date, last_day: dt.date, line_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Available minutes per line / person / machine and local date, APPROVED calendars only."""
    authorize(caller, CAPACITY_READ)
    return compute_available(first_day=first_day, last_day=last_day, line_id=line_id)


def compute_available(
    *, first_day: dt.date, last_day: dt.date, line_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """:func:`available_minutes` without the permission check (05.4: read models of other operations, e.g.
    the page-3 control tower, that already checked their own permission)."""
    if not isinstance(first_day, dt.date) or not isinstance(last_day, dt.date) or last_day < first_day:
        refuse(R5.INTERVAL_INVALID, field="first_day")
    if (last_day - first_day).days + 1 > MAX_SPAN_DAYS:
        refuse(R5.HORIZON_TOO_LONG, field="last_day")
    lines_qs = LineInstance.objects.filter(status=LineStatus.ACTIVE).order_by("code")
    if line_id is not None:
        lines_qs = lines_qs.filter(pk=line_id)
    lines = list(lines_qs)
    line_ids = [ln.pk for ln in lines]
    _lo, hi = day_bounds(last_day)
    lo, _hi = day_bounds(first_day)
    assignments = list(
        ShiftAssignment.objects.filter(
            status=AssignmentStatus.ACTIVE,
            line_id__in=line_ids,
            member__status=MemberStatus.ACTIVE,
            valid_from__lte=last_day,
        )
        .exclude(valid_to__isnull=False, valid_to__lte=first_day)
        .order_by("member_id", "valid_from")
    )
    machines = list(
        Machine.objects.filter(home_line_id__in=line_ids)
        .exclude(status=MachineStatus.RETIRED)
        .order_by("code")
    )
    cal_ids = {ln.calendar_id for ln in lines if ln.calendar_id} | {a.calendar_id for a in assignments}
    cals = load_calendars(cal_ids, first_day, last_day, approved_only=True)
    absences = absence_cuts({a.member_id for a in assignments})
    downs = downtime_cuts([m.pk for m in machines], hi)
    line_spans: dict[uuid.UUID, CalendarSpan | None] = {}
    out_lines = []
    for ln in lines:
        span = (
            calendar_span(cals.get(str(ln.calendar_id), []), first_day, last_day) if ln.calendar_id else None
        )
        line_spans[ln.pk] = span
        out_lines.append(
            {
                "line_id": str(ln.pk),
                "calendar_id": str(ln.calendar_id) if ln.calendar_id else None,
                "calendar_revision_ids": sorted(span.revisions) if span else [],
                "days": _per_day(span, first_day, last_day, [])
                if span
                else [{"date": d["date"], "minutes": None} for d in _blank(first_day, last_day)],
            }
        )
    out_persons = []
    for a in assignments:
        first = max(first_day, a.valid_from)
        last = min(last_day, a.valid_to - dt.timedelta(days=1)) if a.valid_to else last_day
        span = calendar_span(cals.get(str(a.calendar_id), []), first, last, a.crew_code)
        days = _per_day(span, first, last, absences.get(str(a.member_id), []))
        out_persons.append(
            {
                "member_id": str(a.member_id),
                "line_id": str(a.line_id),
                "assignment_id": str(a.pk),
                "days": days,
            }
        )
    out_machines = []
    for m in machines:
        span = line_spans.get(m.home_line_id) if m.home_line_id else None
        if span is None:
            days = [{"date": d["date"], "minutes": None} for d in _blank(first_day, last_day)]
        else:
            days = _per_day(span, first_day, last_day, cw.clip(downs.get(str(m.pk), []), lo, hi))
        out_machines.append(
            {
                "machine_id": str(m.pk),
                "line_id": str(m.home_line_id) if m.home_line_id else None,
                "slots": m.slots_approved or 1,
                "slots_approved": m.slots_approved is not None,
                "days": days,
            }
        )
    return {
        "first_day": first_day.isoformat(),
        "last_day": last_day.isoformat(),
        "basis": "APPROVED_CALENDARS_ONLY",
        "lines": out_lines,
        "persons": out_persons,
        "machines": out_machines,
    }


def _blank(first: dt.date, last: dt.date) -> list[dict[str, Any]]:
    out = []
    day = first
    while day <= last:
        out.append({"date": day.isoformat()})
        day += dt.timedelta(days=1)
    return out


__all__ = [
    "CalendarSpan",
    "absence_cuts",
    "available_minutes",
    "calendar_span",
    "compute_available",
    "day_bounds",
    "downtime_cuts",
    "load_calendars",
    "revision_on",
]
