"""Read-only commitment list for callers outside the planning pages (PHASE_11 / 11.3, D17).

The rows of ``listCommitments`` with permission and record scope checked here. No write function."""

from __future__ import annotations

import uuid
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.product_identity.usecase import authorize

from .models import Commitment, CommitmentStatus

SCHEDULE_READ: Final = "planning.schedule.read"
STATUSES: Final = tuple(str(s) for s in CommitmentStatus.values)


def read_commitments(
    caller: Caller, *, serial_id: uuid.UUID | None = None, status: str | None = None, max_rows: int
) -> dict[str, Any]:
    """Without a serial: the current commitments (a superseded one only when it is asked for)."""
    authorize(caller, SCHEDULE_READ)
    qs = Commitment.objects.order_by("committed_date", "id")
    if serial_id is not None:
        qs = qs.filter(serial_id=serial_id)
    elif status is None:
        qs = qs.exclude(status=CommitmentStatus.SUPERSEDED)
    if status is not None:
        qs = qs.filter(status=status)
    rows = list(qs[: max_rows + 1])
    return {
        "items": [
            {
                "commitment_id": c.pk,
                "row_version": c.row_version,
                "serial_id": c.serial_id,
                "version_no": c.version_no,
                "committed_date": c.committed_date,
                "requested_due_date": c.requested_due_date,
                "firmness": c.firmness,
                "status": c.status,
                "unverified_constraints": list(c.unverified_constraints or []),
            }
            for c in rows[:max_rows]
        ],
        "truncated": len(rows) > max_rows,
    }
