"""To which shift a moment on a line belongs (discovery 7.3.2, the strict reading), and who corrects then."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Final

from platform_core.authz.policy import Caller, RecordScope
from platform_core.planning.calendar_windows import local_day

from .models import ShiftInstance
from .p7common import grants_on
from .policy import CorrectedBy, corrected_by, line_corrects_until
from .refusals import R7, refuse

_TURN: Final = {
    CorrectedBy.LINE: frozenset({"operator_terminal", "line_supervisor"}),
    CorrectedBy.PRODUCTION_MANAGER: frozenset({"production_manager"}),
}


def shift_of(line_id: uuid.UUID | None, at: dt.datetime) -> ShiftInstance | None:
    """The opened shift of the line whose planned window holds ``at``; its end no longer belongs to it."""
    if line_id is None:
        return None
    rows = ShiftInstance.objects.filter(line_id=line_id, planned_start_at__lte=at, planned_end_at__gt=at)
    rows = rows.exclude(status="WITHDRAWN")
    return rows.order_by("-planned_start_at", "-pk").first()


def turn_of(shift: ShiftInstance | None, now: dt.datetime) -> CorrectedBy:
    """Who corrects the entries of ``shift`` now; without an opened shift only the production manager."""
    if shift is None:
        return CorrectedBy.PRODUCTION_MANAGER
    return corrected_by(shift.status, shift.business_date, shift.planned_end_at, now)


def day_over(shift: ShiftInstance, now: dt.datetime) -> bool:
    """The calendar day of the shift has ended, whether it was handed over or not."""
    return now >= line_corrects_until(shift.business_date, shift.planned_end_at)


def day_over_at(line_id: uuid.UUID, at: dt.datetime, now: dt.datetime) -> bool:
    """:func:`day_over` of the shift that holds ``at``. A moment outside every opened shift belongs to its own
    calendar day (a reading of ours: stops also happen before a shift is opened and after it ends)."""
    shift = shift_of(line_id, at)
    return now >= line_corrects_until(local_day(at), at) if shift is None else day_over(shift, now)


def _roles(caller: Caller, action: str, scope: RecordScope) -> set[str]:
    return {g.role_code for g in grants_on(caller, action, scope)}


def own_turn(caller: Caller, action: str, scope: RecordScope, turn: CorrectedBy) -> None:
    """A wrong entry or count (DEC-117 (a), DEC-154): only who has the turn, also not the production manager
    while it is that of the line."""
    if not _roles(caller, action, scope) & _TURN[turn]:
        refuse(R7.REVERSAL_WINDOW_CLOSED)


def not_too_late(caller: Caller, action: str, scope: RecordScope, *, over: bool) -> None:
    """The other records of a day - presence, stops, targets (DEC-154, REV-1182): whoever has the right, and
    once the day is ``over`` only the production manager."""
    if over:
        own_turn(caller, action, scope, CorrectedBy.PRODUCTION_MANAGER)


def turns_of(
    moments: Collection[tuple[uuid.UUID | None, dt.datetime]], now: dt.datetime
) -> list[CorrectedBy]:
    """:func:`turn_of` the shift of each (line, moment), with one statement for a whole page of a list."""
    lines = {line for line, _ in moments if line is not None}
    of_line: dict[uuid.UUID, list[ShiftInstance]] = defaultdict(list)
    if lines:
        times = [at for _, at in moments]
        rows = ShiftInstance.objects.filter(
            line_id__in=lines, planned_start_at__lte=max(times), planned_end_at__gt=min(times)
        ).exclude(status="WITHDRAWN")
        for s in rows.order_by("-planned_start_at", "-pk"):
            of_line[s.line_id].append(s)

    def turn(line: uuid.UUID | None, at: dt.datetime) -> CorrectedBy:
        mine = of_line.get(line, ()) if line is not None else ()
        return turn_of(next((s for s in mine if s.planned_start_at <= at < s.planned_end_at), None), now)

    return [turn(line, at) for line, at in moments]
