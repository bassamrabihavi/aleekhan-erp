"""Die candidate states after LINKED_TO_TRACKER mirror their die (STATE_TRANSITIONS 6.2): the code reserved ->
CODE_PENDING, confirmed -> ERP_MATCHED, a die revision approved -> ENGINEERING_APPROVED, the first copy
available
with fit confirmed -> TOOL_READY. Only candidates in the exact predecessor state move (the machine is a
chain);
each move is audited and emitted. Geometry, handles and raw texts never change."""

from __future__ import annotations

import uuid

from platform_core.engine.uow import UnitOfWork

from . import machines
from .common import record
from .models import CandidateStatus, DieCandidate

PREDECESSOR = {
    CandidateStatus.CODE_PENDING: CandidateStatus.LINKED_TO_TRACKER,
    CandidateStatus.ERP_MATCHED: CandidateStatus.CODE_PENDING,
    CandidateStatus.ENGINEERING_APPROVED: CandidateStatus.ERP_MATCHED,
    CandidateStatus.TOOL_READY: CandidateStatus.ENGINEERING_APPROVED,
}


def advance_candidates(uow: UnitOfWork, die_id: uuid.UUID, to: str, *, user_id: uuid.UUID | None) -> int:
    src = PREDECESSOR[CandidateStatus(to)]
    moved = 0
    for c in DieCandidate.objects.select_for_update().filter(linked_die_id=die_id, status=src).order_by("id"):
        assert machines.CANDIDATE.can(c.status, to)
        DieCandidate.objects.filter(pk=c.pk).update(status=to, updated_by_id=user_id)
        c.refresh_from_db()
        record(
            uow,
            action="engineering.die_candidate.mirror",
            resource_type="engineering.die_candidate",
            obj=c,
            event="engineering.die_candidate.status_changed",
            payload={"id": str(c.pk), "status": c.status, "die_id": str(die_id)},
            before={"status": src},
            after={"status": c.status},
        )
        moved += 1
    return moved
