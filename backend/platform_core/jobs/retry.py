"""Retry of a housekeeping run from the web (PHASE_11 / 11.3, D4; DEC-139 (a)).

* The failed or cancelled run stays as it is. The retry is a **new** QUEUED run of the same type that names it
  in ``retry_of``; the database allows one retry per run (UNIQUE) and never of a protected type.
* Owner or IT, by role as well as by permission, like the dead letters (``ops/dead_letters.py``), and
  with a fresh MFA, whatever the flag of the permission says (REV-1272).
* Only :data:`jobs.service.HOUSEKEEPING_TYPES`: these jobs are idempotent sweeps. DXF, solver and BOM jobs
  belong to their modules (``JOB_OWNED_BY_MODULE``, DEC-073). The card of DEC-139 did not say this: our
  reading.
* Nothing runs in the request: :func:`run_queued_retries` executes the queue (``manage.py run_housekeeping
  --queued``). It also takes a run whose process died between queueing and starting it (11.6). Runs that died
  later are closed and repeated by ``jobs/recovery.py``.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Final

from django.db.models import Q

from platform_core.authz.policy import IT_OPS_ROLE, OWNER_ROLE, Caller, holds_role, require_fresh_mfa
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, JobProtected, StateTransitionNotAllowed
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, check_version, reason_of
from platform_core.rules.refusals import R11, refuse

from . import service
from .models import JobRun, JobState

logger = logging.getLogger(__name__)
RETRY: Final = "platform.ops.job.retry"
ALLOWED_ROLES: Final = (OWNER_ROLE, IT_OPS_ROLE)  # DEC-139 (a)
BATCH: Final = 20  # TECHNICAL DEFAULT: runs of one pass
ORPHAN_AFTER: Final = timedelta(minutes=15)  # TECHNICAL DEFAULT: a run starts right after it was queued


def retry_job(
    caller: Caller,
    run_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> JobRun:
    authorize(caller, RETRY)
    if not any(holds_role(caller.user_id, r) for r in ALLOWED_ROLES):
        raise AccessDenied()
    require_fresh_mfa(caller)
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
        return create_repeat(uow, old, requested_by=caller.user_id, reason=why)


def create_repeat(uow: UnitOfWork, old: JobRun, *, requested_by: uuid.UUID | None, reason: str) -> JobRun:
    """The new QUEUED run. ``old`` is locked and checked by the caller."""
    run = JobRun.objects.create(
        job_type_id=old.job_type_id,
        task_key=f"{old.job_type_id}:retry:{old.pk}",
        requested_by_id=requested_by,
        retry_of=old,
    )
    run.refresh_from_db()
    service._audit(uow, "retry", run, before={"retry_of": str(old.pk), "state": old.state}, reason=reason)
    return run


def run_queued_retries(*, on_step: Callable[[], None] = lambda: None) -> dict[str, int]:
    """One pass. A second runner that takes the same run loses the state check and skips it."""
    stats = {"picked": 0, "failed": 0}
    queued = JobRun.objects.filter(
        Q(retry_of__isnull=False) | Q(queued_at__lt=db_now() - ORPHAN_AFTER),
        state=JobState.QUEUED,
        job_type_id__in=service.HOUSEKEEPING_TYPES,
    )
    for run in list(queued.order_by("queued_at", "id")[:BATCH]):
        on_step()
        try:
            done = service.execute_housekeeping(run)
        except StateTransitionNotAllowed:  # cancelled, or taken by another runner
            continue
        stats["picked"] += 1
        stats["failed"] += done.state == JobState.FAILED
    return stats
