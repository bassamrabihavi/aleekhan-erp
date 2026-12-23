"""A line whose APPROVED calendar has the same shift every day (synthetic; no figure of the factory)."""

from __future__ import annotations

from datetime import date, time
from typing import Any

from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.phase01_factories import user
from platform_core.resources.models import CalendarBreak, CalendarRevision, CalendarShift, CalendarWeekDay


def daily_calendar(start: time = time(0, 0), end: time = time(23, 59), **over: Any) -> CalendarShift:
    """One break, so that a window that leaves it out would be seen."""
    maker = user()
    rev = f5.calendar_revision(f5.calendar(), maker, **{"valid_from": date(2020, 1, 1), **over})
    shift = f5.shift(rev, start=start, end=end)
    CalendarBreak.objects.create(
        calendar_revision=rev, shift=shift, start_local=time(1, 0), end_local=time(2, 0), counts_as_work=False
    )
    for day in (1, 2, 3, 4, 5, 6, 7):
        CalendarWeekDay.objects.create(calendar_revision=rev, iso_weekday=day, shift=shift)
    f4.decide(CalendarRevision, rev, maker, user())
    return shift


def give_calendar(line: Any, shift: CalendarShift) -> None:
    line.calendar_id = shift.calendar_revision.calendar_id
    line.save(update_fields=["calendar"])
