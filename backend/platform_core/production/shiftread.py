"""To which shift a moment on a line belongs (discovery 7.3.2, the strict reading)."""

from __future__ import annotations

import datetime as dt
import uuid

from .models import ShiftInstance


def shift_of(line_id: uuid.UUID | None, at: dt.datetime) -> ShiftInstance | None:
    """The opened shift of the line whose planned window holds ``at``; its end no longer belongs to it."""
    if line_id is None:
        return None
    rows = ShiftInstance.objects.filter(line_id=line_id, planned_start_at__lte=at, planned_end_at__gt=at)
    rows = rows.exclude(status="WITHDRAWN")
    return rows.order_by("-planned_start_at", "-pk").first()
