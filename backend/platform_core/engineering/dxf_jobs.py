"""Job runner of queued DXF extraction runs (PHASE_03 / 03.6; ENG-01, T12; job type ``dxf_extraction``).

``start_extraction`` (engineering officer, page 8) only QUEUES a run. This runner executes the queued runs
under the job-run lifecycle of PHASE_01 (``jobs.service``: QUEUED -> RUNNING -> SUCCEEDED / FAILED, visible on
page 36 and in ``manage.py job_status``), one job run per extraction run (task key ``dxf_extraction:<run
id>``, idempotent: a second runner finds the job and skips it):

* **retries + backoff**: reading the stored bytes is retried on transient I/O errors (``OSError``,
  ``TimeoutError``, ``ConnectionError``) with exponential backoff (``engine.outbox.backoff_delay``; TECHNICAL
  DEFAULT 3 attempts, 1 s x 2^n capped at 10 s). A permanent failure (purged bytes, hash / parser / unit
  mismatch, unreadable file) is not retried.
* **compensation**: the parse runs outside any transaction and the candidates are published in ONE transaction
  (``dxf.execute_extraction``): a failure publishes nothing (T12, DB guard), the run is FAILED with a stable
  code and the job FAILED with the same code - there is nothing to undo.
* **freshness / monitoring**: a run left RUNNING longer than the lease (a crashed runner) is failed with
  ``RUN_STALE`` by :func:`fail_stale_runs` (its job too); :func:`queue_health` gives the counts and the age of
  the oldest queued run for ``ops.monitoring``.
* Watched-folder scanning stays refused (DEC-066 OPEN): only explicitly registered artifacts are queued.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final

from django.db import transaction
from django.db.models import Min
from django.db.models.functions import Now

from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.outbox import backoff_delay
from platform_core.jobs import service as jobs
from platform_core.jobs.models import JobRun, JobState

from . import dxf, dxf_parse
from .models import DxfExtractionRun, RunState

logger = logging.getLogger(__name__)
JOB_TYPE: Final = "dxf_extraction"
E_RUN_STALE: Final = "RUN_STALE"
TRANSIENT_IO: Final = (OSError, TimeoutError, ConnectionError)


@dataclass(frozen=True)
class RunnerPolicy:
    """TECHNICAL DEFAULT (not a business rule; ops to confirm): loader retries and the RUNNING lease."""

    max_attempts: int = 3
    base: timedelta = timedelta(seconds=1)
    factor: int = 2
    cap: timedelta = timedelta(seconds=10)
    lease: timedelta = timedelta(minutes=30)
    batch_size: int = 20


RUNNER_POLICY: Final = RunnerPolicy()


def _system() -> RequestContext:
    return RequestContext(Actor.system(), request_id=uuid.uuid4())


def retrying(
    loader: dxf.Loader, policy: RunnerPolicy, sleep: Callable[[float], None], stats: dict[str, int]
) -> dxf.Loader:
    def load(rev: DocumentRevision) -> bytes:
        attempt = 0
        while True:
            attempt += 1
            try:
                return loader(rev)
            except dxf_parse.DxfParseError:
                raise  # permanent (purged / unreadable): never retried
            except TRANSIENT_IO:
                if attempt >= policy.max_attempts:
                    raise
                stats["loader_retries"] = stats.get("loader_retries", 0) + 1
                delay = backoff_delay(
                    attempt, base=policy.base, factor=policy.factor, cap=policy.cap, jitter_key=str(rev.pk)
                )
                sleep(delay.total_seconds())

    return load


@dataclass
class RunnerStats:
    picked: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    stale_failed: int = 0
    loader_retries: int = 0


def _job_for(run: DxfExtractionRun) -> JobRun:
    job = jobs.enqueue(_system(), job_type=JOB_TYPE, task_key=f"{JOB_TYPE}:{run.pk}")
    with transaction.atomic():
        DxfExtractionRun.objects.filter(pk=run.pk, job_run__isnull=True, state=RunState.QUEUED).update(
            job_run=job, updated_at=Now()
        )
    return job


def run_one(
    run_id: uuid.UUID,
    *,
    loader: dxf.Loader = dxf.stored_bytes,
    policy: RunnerPolicy = RUNNER_POLICY,
    sleep: Callable[[float], None] = time.sleep,
    stats: RunnerStats | None = None,
) -> DxfExtractionRun:
    """Execute one QUEUED run under its job run (no-op for a run that is no longer QUEUED)."""
    out = stats or RunnerStats()
    run = DxfExtractionRun.objects.get(pk=run_id)
    if run.state != RunState.QUEUED:
        out.skipped += 1
        return run
    job = _job_for(run)
    if job.state != JobState.QUEUED:  # another runner owns it
        out.skipped += 1
        return DxfExtractionRun.objects.get(pk=run_id)
    jobs.start(job.pk, worker_task_id=f"dxf-runner:{uuid.uuid4().hex[:12]}")
    retries: dict[str, int] = {}
    try:
        result = dxf.execute_extraction(_system(), run.pk, loader=retrying(loader, policy, sleep, retries))
    except Exception:
        jobs.finish(job.pk, ok=False, error_code="JOB_FAILED")
        out.failed += 1
        raise
    finally:
        out.loader_retries += retries.get("loader_retries", 0)
    if result.state == RunState.SUCCEEDED:
        jobs.finish(job.pk, ok=True)
        out.succeeded += 1
    else:
        jobs.finish(job.pk, ok=False, error_code=result.error_code or "JOB_FAILED")
        out.failed += 1
    return result


def fail_stale_runs(*, policy: RunnerPolicy = RUNNER_POLICY) -> int:
    """RUNNING longer than the lease (the runner died mid-parse): FAILED ``RUN_STALE``, nothing published."""
    cutoff = db_now() - policy.lease
    stale = list(
        DxfExtractionRun.objects.filter(state=RunState.RUNNING, started_at__lt=cutoff).values_list(
            "pk", "job_run_id"
        )
    )
    n = 0
    for run_id, job_id in stale:
        r = dxf._fail(_system(), run_id, E_RUN_STALE)
        n += int(r.error_code == E_RUN_STALE)
        if job_id is not None and JobRun.objects.filter(pk=job_id, state=JobState.RUNNING).exists():
            jobs.finish(job_id, ok=False, error_code=E_RUN_STALE)
    return n


def run_queued(
    *,
    loader: dxf.Loader = dxf.stored_bytes,
    policy: RunnerPolicy = RUNNER_POLICY,
    sleep: Callable[[float], None] = time.sleep,
) -> RunnerStats:
    """One pass: fail stale runs, then execute up to ``batch_size`` QUEUED runs, oldest first."""
    stats = RunnerStats(stale_failed=fail_stale_runs(policy=policy))
    ids = list(
        DxfExtractionRun.objects.filter(state=RunState.QUEUED)
        .order_by("created_at", "id")
        .values_list("pk", flat=True)[: policy.batch_size]
    )
    for run_id in ids:
        stats.picked += 1
        try:
            run_one(run_id, loader=loader, policy=policy, sleep=sleep, stats=stats)
        except Exception:  # recorded on the job (JOB_FAILED); the next run is still processed
            logger.warning("dxf extraction run failed in the runner", extra={"run_id": str(run_id)})
    return stats


def queue_health() -> dict[str, Any]:
    """Counts only, for monitoring: queued / running runs and the age of the oldest queued one (seconds)."""
    now = db_now()
    oldest = DxfExtractionRun.objects.filter(state=RunState.QUEUED).aggregate(m=Min("created_at"))["m"]
    running_since = DxfExtractionRun.objects.filter(state=RunState.RUNNING).aggregate(m=Min("started_at"))[
        "m"
    ]
    return {
        "queued": DxfExtractionRun.objects.filter(state=RunState.QUEUED).count(),
        "running": DxfExtractionRun.objects.filter(state=RunState.RUNNING).count(),
        "failed": DxfExtractionRun.objects.filter(state=RunState.FAILED).count(),
        "oldest_queued_age_s": int((now - oldest).total_seconds()) if oldest else 0,
        "oldest_running_age_s": int((now - running_since).total_seconds()) if running_since else 0,
    }
