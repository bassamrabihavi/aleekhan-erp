"""To which shift a moment on a line belongs (discovery 7.3.2, the strict reading), and who corrects then."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Collection

from .models import ShiftInstance
from .policy import CorrectedBy, corrected_by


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
