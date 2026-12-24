"""Calendar-effective working windows (pure; INV-05-08, TC12, DEC-013 (a) / DEC-034 (a) APPROVED;
overtime is not counted until its rule is given).

A calendar revision is data typed in by the factory (nothing seeded): shifts in local wall time (Asia/Tehran),
breaks with "counts as work" yes / no / not decided, a week pattern (ISO weekday -> shifts), an optional crew
rotation (crew -> shift on cycle day n, ``None`` = off) and dated exceptions. This module turns one revision
into half-open UTC windows ``[start, end)`` for a span of local dates:

* the week pattern gives the shifts of a date; with a rotation and a crew the rotation decides instead (cycle
  day = days since ``valid_from`` mod cycle + 1);
* exceptions: HOLIDAY / CLOSURE remove the whole day (``shift`` NULL) or one shift; EXTRA_DAY adds the named
  shift; SHORT_DAY is **not specified** (05.2 open item) - the day / shift is removed and a warning
  ``CALENDAR_SHORT_DAY_UNSPECIFIED`` is returned (no capacity is invented);
* breaks are subtracted unless ``counts_as_work`` is True (NULL = not decided -> excluded, DEC-013);
* a shift crossing midnight ends on the next date; local wall time -> UTC through ``zoneinfo`` (tzdata).

Nothing here guesses: a date without a shift has no window; no revision -> no window (the caller reports
``NO_CALENDAR`` / ``CALENDAR_NOT_APPROVED`` and capacity NULL, never 0).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final
from zoneinfo import ZoneInfo

TEHRAN: Final = ZoneInfo("Asia/Tehran")
Window = tuple[dt.datetime, dt.datetime]


@dataclass(frozen=True)
class BreakDef:
    start_local: dt.time
    end_local: dt.time
    counts_as_work: bool | None


@dataclass(frozen=True)
class ShiftDef:
    shift_id: str
    start_local: dt.time
    end_local: dt.time
    crosses_midnight: bool
    breaks: tuple[BreakDef, ...] = ()


@dataclass(frozen=True)
class ExceptionDef:
    day: dt.date
    kind: str  # HOLIDAY / CLOSURE / SHORT_DAY / EXTRA_DAY
    shift_id: str | None


@dataclass(frozen=True)
class CalendarDef:
    revision_id: str
    calendar_id: str
    status: str
    valid_from: dt.date
    valid_to: dt.date | None
    rotation_cycle_days: int | None
    shifts: Mapping[str, ShiftDef]
    week: Mapping[int, tuple[str, ...]]  # ISO weekday -> shift ids
    rotation: Mapping[tuple[str, int], str | None] = field(default_factory=dict)  # (crew, cycle day) -> shift
    exceptions: tuple[ExceptionDef, ...] = ()

    def covers(self, day: dt.date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day < self.valid_to)


def shifts_on(cal: CalendarDef, day: dt.date, crew: str | None = None) -> tuple[list[str], bool]:
    """Shift ids worked on ``day`` (local date) and whether a SHORT_DAY exception removed something."""
    if not cal.covers(day):
        return [], False
    rotation_crews = {c for c, _d in cal.rotation}
    if cal.rotation_cycle_days and crew is not None and crew in rotation_crews:
        cycle_day = (day - cal.valid_from).days % cal.rotation_cycle_days + 1
        sid = cal.rotation.get((crew, cycle_day))
        ids = [sid] if sid is not None else []
    else:
        ids = list(cal.week.get(day.isoweekday(), ()))
    short = False
    for ex in cal.exceptions:
        if ex.day != day:
            continue
        if ex.kind == "EXTRA_DAY":
            if ex.shift_id is not None and ex.shift_id not in ids:
                ids.append(ex.shift_id)
            continue
        if ex.kind == "SHORT_DAY":
            short = True
        if ex.shift_id is None:
            ids = []
        else:
            ids = [s for s in ids if s != ex.shift_id]
    return sorted(ids, key=lambda s: (cal.shifts[s].start_local, s)), short


def _local(day: dt.date, t: dt.time) -> dt.datetime:
    return dt.datetime.combine(day, t, tzinfo=TEHRAN).astimezone(dt.UTC)


def shift_windows(shift: ShiftDef, day: dt.date) -> list[Window]:
    """The shift on ``day`` minus its non-working breaks, in UTC."""
    start = _local(day, shift.start_local)
    end_day = day + dt.timedelta(days=1) if shift.crosses_midnight else day
    end = _local(end_day, shift.end_local)
    cuts: list[Window] = []
    for b in shift.breaks:
        if b.counts_as_work is True:
            continue
        b_day = day
        if shift.crosses_midnight and b.start_local < shift.start_local:
            b_day = day + dt.timedelta(days=1)
        b_end_day = b_day + dt.timedelta(days=1) if b.end_local < b.start_local else b_day
        cuts.append((_local(b_day, b.start_local), _local(b_end_day, b.end_local)))
    return subtract([(start, end)], cuts)


def windows(
    cal: CalendarDef, first_day: dt.date, last_day: dt.date, crew: str | None = None
) -> tuple[list[Window], list[dt.date]]:
    """Windows of every local date in ``[first_day, last_day]`` (inclusive) + the SHORT_DAY dates."""
    out: list[Window] = []
    short_days: list[dt.date] = []
    day = first_day
    while day <= last_day:
        ids, short = shifts_on(cal, day, crew)
        if short:
            short_days.append(day)
        for sid in ids:
            out.extend(shift_windows(cal.shifts[sid], day))
        day += dt.timedelta(days=1)
    return merge(out), short_days


def local_day(instant: dt.datetime) -> dt.date:
    return instant.astimezone(TEHRAN).date()


# ------------------------------------------------------------------------------------------- interval algebra
def merge(ws: Iterable[Window]) -> list[Window]:
    """Sorted, non-overlapping union (touching windows are joined)."""
    out: list[Window] = []
    for s, e in sorted(w for w in ws if w[0] < w[1]):
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1] = (out[-1][0], e)
        else:
            out.append((s, e))
    return out


def subtract(ws: Sequence[Window], cuts: Iterable[Window]) -> list[Window]:
    out = merge(ws)
    for cs, ce in merge(cuts):
        nxt: list[Window] = []
        for s, e in out:
            if ce <= s or e <= cs:
                nxt.append((s, e))
                continue
            if s < cs:
                nxt.append((s, cs))
            if ce < e:
                nxt.append((ce, e))
        out = nxt
    return out


def clip(ws: Sequence[Window], lo: dt.datetime, hi: dt.datetime) -> list[Window]:
    return [(max(s, lo), min(e, hi)) for s, e in ws if s < hi and lo < e]


def total_minutes(ws: Iterable[Window]) -> int:
    """Whole minutes of a set of windows (calendar data are minute-aligned; seconds are cut, never added)."""
    return sum(int((e - s).total_seconds()) // 60 for s, e in merge(ws))
