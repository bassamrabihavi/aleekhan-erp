"""Retry of a housekeeping run from the web (PHASE_11 / 11.3, D4; N11-8).

* The failed or cancelled run stays as it is. The retry is a **new** QUEUED run of the same type that names it
  in ``retry_of``; the database allows one retry per run (UNIQUE) and never of a protected type.
* Only :data:`jobs.service.HOUSEKEEPING_TYPES`: these jobs are idempotent sweeps. DXF, solver and BOM jobs
  belong to their modules (``JOB_OWNED_BY_MODULE``, DEC-073).
* Nothing runs in the request: :func:`run_queued_retries` executes the queue (``manage.py run_housekeeping
  --queued``).
"""

from __future__ import annotations

import logging
import uuid
from typing import Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import JobProtected, StateTransitionNotAllowed
from platform_core.engine.uow import unit_of_work
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, check_version, reason_of
from platform_core.rules.refusals import R11, refuse

from . import service
from .models import JobRun, JobState

logger = logging.getLogger(__name__)
RETRY: Final = "platform.ops.job.retry"
BATCH: Final = 20  # TECHNICAL DEFAULT: runs of one pass


def retry_job(
    caller: Caller,
    run_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> JobRun:
    authorize(caller, RETRY)
    gates.require_operation("retryJob")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        old = service._lock(run_id)
        check_version(old, expected_version)
        if old.job_type.protected:
            raise JobProtected("a protected job is not repeated from here")
        if old.job_type_id not in service.HOUSEKEEPING_TYPES:
            refuse(R11.JOB_OWNED_BY_MODULE, detail="repeat it in its own module (DEC-073)")
        if old.state not in (JobState.FAILED, JobState.CANCELLED):
            refuse(R11.JOB_NOT_RETRYABLE, field="state", detail=f"not possible in {old.state}")
        if JobRun.objects.filter(retry_of=old).exists():
            refuse(R11.JOB_NOT_RETRYABLE, field="retry_of", detail="this run was already repeated")
        run = JobRun.objects.create(
            job_type_id=old.job_type_id,
            task_key=f"{old.job_type_id}:retry:{old.pk}",
            requested_by_id=caller.user_id,
            retry_of=old,
        )
        run.refresh_from_db()
        service._audit(uow, "retry", run, before={"retry_of": str(old.pk), "state": old.state}, reason=why)
    return run


def run_queued_retries() -> dict[str, int]:
    """One pass. A second runner that takes the same run loses the state check and skips it."""
    stats = {"picked": 0, "failed": 0}
    queued = JobRun.objects.filter(
        state=JobState.QUEUED, retry_of__isnull=False, job_type_id__in=service.HOUSEKEEPING_TYPES
    )
    for run in list(queued.order_by("queued_at", "id")[:BATCH]):
        try:
            done = service.execute_housekeeping(run)
        except StateTransitionNotAllowed:  # cancelled, or taken by another runner
            continue
        stats["picked"] += 1
        stats["failed"] += done.state == JobState.FAILED
    return stats
