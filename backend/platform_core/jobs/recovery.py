"""Housekeeping runs whose process died (PHASE_11 / 11.6). Called by ``manage.py run_housekeeping --queued``.

* **Close.** A run that was started, is silent for :data:`LEASE` and has no living process
  (``ops/liveness``) ends as FAILED ``RUN_STALE``; one whose stop was requested ends as CANCELLED. A slow run
  is left alone, however long it takes: nothing is stopped by force (DEC-024).
* **Repeat.** The system repeats a run that died, as a new run with ``retry_of``: at most :data:`MAX_REPEATS`
  times, so four runs in a row (employer, 2027-01-02 07:25 UTC, extension of DEC-139); a repeat by a person
  counts too. It waits :data:`BACKOFF`, then twice as long each time: 5, 10, 20 minutes. After that the last
  failure stays visible on page 36 (FAILED, ``HOUSEKEEPING_FAILING``). It is not repeated when a later run of
  the same type exists, or after :data:`REPEAT_WITHIN` (the daily pass does the work). A run that failed with
  an error is not repeated here: the next daily pass or a person does that (DEC-139).
* **No double effect.** Every housekeeping job commits batch by batch and starts again from what is left, one
  run is repeated once (UNIQUE ``retry_of``), and two sweeps meet at the row lock.

Jobs of other modules (drawings, solver, BOM) and protected jobs are not touched.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Final

from django.db.models import QuerySet
from django.db.models.functions import Coalesce

from platform_core.engine.context import db_now
from platform_core.engine.uow import NothingToDo, unit_of_work_or_nothing
from platform_core.ops import liveness

from . import retry, service
from .models import JobRun, JobState

MAX_REPEATS: Final = 3  # after the first run: «بله، حداکثر ۳ بار»
# TECHNICAL DEFAULTS (IT confirms), like the other runners. The waiting times and the 24 hours were not on the
# card: our reading
LEASE: Final = timedelta(minutes=30)
BACKOFF: Final = timedelta(minutes=5)
REPEAT_WITHIN: Final = timedelta(hours=24)
E_RUN_STALE: Final = "RUN_STALE"
ACTIVE: Final = (JobState.RUNNING, JobState.CANCEL_REQUESTED)


def silent_since(before: datetime, *, using: str = "default") -> QuerySet[JobRun]:
    """Active housekeeping runs without a sign (checkpoint or start) since ``before``."""
    return (
        JobRun.objects.using(using)
        .annotate(last_sign=Coalesce("last_checkpoint_at", "started_at"))
        .filter(job_type_id__in=service.HOUSEKEEPING_TYPES, state__in=ACTIVE, last_sign__lt=before)
    )


def close_dead(*, lease: timedelta = LEASE) -> int:
    return close_rows(lease=lease)[0]


def close_rows(*, lease: timedelta = LEASE) -> tuple[int, int]:
    """``(closed, failed)``: a run that cannot be closed does not stop the others (REV-1192)."""
    before = db_now() - lease
    ids = list(silent_since(before).values_list("pk", flat=True))
    alive = liveness.owned(liveness.JOB_RUN, ids)

    def close(pk: uuid.UUID) -> int:
        with unit_of_work_or_nothing(service._system()) as uow:
            run = service._lock(pk)
            if run.state not in ACTIVE:  # another sweep was faster
                raise NothingToDo()
            if run.state == JobState.CANCEL_REQUESTED:
                service._set(uow, run, JobState.CANCELLED, "cancelled_after_crash")
            else:
                service._set(uow, run, JobState.FAILED, "finish", error_code=E_RUN_STALE)
            return 1
        return 0

    return liveness.each(liveness.JOB_RUN, [pk for pk in ids if pk not in alive], close)


def _attempt(run: JobRun) -> int:
    n = 1
    while run.retry_of is not None:
        run = run.retry_of
        n += 1
    return n


def repeat_dead(*, now: datetime | None = None) -> int:
    return repeat_rows(now=now)[0]


def repeat_rows(*, now: datetime | None = None) -> tuple[int, int]:
    at = now or db_now()
    dead = JobRun.objects.filter(
        job_type_id__in=service.HOUSEKEEPING_TYPES,
        state=JobState.FAILED,
        error_code=E_RUN_STALE,
        finished_at__gte=at - REPEAT_WITHIN,
    )
    ended = dict(dead.order_by("finished_at", "id").values_list("pk", "finished_at"))

    def repeat(pk: uuid.UUID) -> int:
        with unit_of_work_or_nothing(service._system()) as uow:
            old = service._lock(pk)
            attempt = _attempt(old)
            later = JobRun.objects.filter(job_type_id=old.job_type_id, queued_at__gt=old.queued_at)
            due = ended[pk] + BACKOFF * 2 ** (attempt - 1)
            if attempt > MAX_REPEATS or at < due or later.exists():
                raise NothingToDo()
            retry.create_repeat(uow, old, requested_by=None, reason="the process of the run died")
            return 1
        return 0

    return liveness.each(liveness.JOB_RUN, ended, repeat)


def run_pass(*, on_step: Callable[[], None] = lambda: None) -> dict[str, int]:
    """Close the dead, queue their repeats, then run what waits."""
    closed, stuck = close_rows()
    repeated, unrepeated = repeat_rows()
    stats = {"stale_closed": closed, "repeated": repeated, **retry.run_queued_retries(on_step=on_step)}
    return {**stats, "failed": stats["failed"] + stuck + unrepeated}
