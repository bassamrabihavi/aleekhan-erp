"""The scheduled jobs of PHASE_10 (10.6): when each one runs, its retries and its health.

The three sweeps are housekeeping job types (migration 1006), so page 36, ``job_status`` and
``run_housekeeping`` know them. :func:`run_due` is called every few minutes (``manage.py run_phase10_jobs``)
and runs a job when it has not succeeded yet on this day in Tehran or when due records exist. After a run that
failed, was cancelled or died it waits :data:`RETRY`, longer each time, and never gives up. A run that is
RUNNING longer than :data:`LEASE` is a dead one and is closed ``RUN_STALE``. Two passes at once are harmless:
every sweep looks at a record again under its lock.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, Final

from django.db.models import Count, Max, QuerySet

from platform_core.engine.context import db_now
from platform_core.engine.outbox import backoff_delay
from platform_core.product_identity.jalali import TEHRAN

from .models import JobRun, JobState
from .sweeps import PHASE10_TYPES, Sweep

logger = logging.getLogger(__name__)
# TECHNICAL DEFAULTS, no business rules; IT confirms them on staging
LEASE: Final = dt.timedelta(minutes=30)  # as the runners of PHASE_03 and 04
RETRY_BASE: Final = dt.timedelta(minutes=5)  # 5, 10, 20, 40, 80, 160 minutes, then every 4 hours
RETRY_CAP: Final = dt.timedelta(hours=4)


def sweeps() -> dict[str, Callable[[], int]]:
    from platform_core.costing.quotes import quote_sweep
    from platform_core.hr.pay import pay_sweep
    from platform_core.hr.skills import certificate_sweep

    made: tuple[Sweep, ...] = (pay_sweep(), certificate_sweep(), quote_sweep())
    return dict(zip(PHASE10_TYPES, made, strict=True))


def _due() -> dict[str, QuerySet[Any, uuid.UUID]]:
    from platform_core.costing.quotes import ended_quote_revisions
    from platform_core.hr.pay import due_pay_members
    from platform_core.hr.skills import ended_certificates

    return dict(
        zip(PHASE10_TYPES, (due_pay_members(), ended_certificates(), ended_quote_revisions()), strict=True)
    )


@dataclass(frozen=True)
class JobHealth:
    """Counts and times only."""

    pending: int  # persons, certificates or quote revisions that are due now
    running: int
    stale_running: int
    done_today: bool
    failed_attempts: int  # since the last success
    next_attempt_at: dt.datetime | None  # not before; None = no failure to wait for

    def as_dict(self) -> dict[str, Any]:
        at = self.next_attempt_at
        return {**asdict(self), "next_attempt_at": at.isoformat() if at else None}


def _runs(job_type: str, using: str) -> QuerySet[JobRun]:
    return JobRun.objects.using(using).filter(job_type_id=job_type)


def health(*, using: str = "default", now: dt.datetime | None = None) -> dict[str, JobHealth]:
    now = now or db_now(using)
    midnight = now.astimezone(TEHRAN).replace(hour=0, minute=0, second=0, microsecond=0)
    out: dict[str, JobHealth] = {}
    for job_type, due in _due().items():
        runs = _runs(job_type, using)
        ok = runs.filter(state=JobState.SUCCEEDED).aggregate(started=Max("started_at"), at=Max("finished_at"))
        lost = runs.filter(state__in=(JobState.FAILED, JobState.CANCELLED))
        if ok["at"] is not None:
            lost = lost.filter(finished_at__gt=ok["at"])
        bad = lost.aggregate(n=Count("id"), at=Max("finished_at"))
        wait = backoff_delay(bad["n"], base=RETRY_BASE, factor=2, cap=RETRY_CAP) if bad["n"] else None
        active = runs.filter(state=JobState.RUNNING)
        out[job_type] = JobHealth(
            pending=due.using(using).count(),
            running=active.count(),
            stale_running=active.filter(started_at__lt=now - LEASE).count(),
            done_today=ok["started"] is not None and ok["started"] >= midnight,
            failed_attempts=bad["n"],
            next_attempt_at=bad["at"] + wait if wait else None,
        )
    return out


def verdict(jobs: dict[str, JobHealth]) -> list[str]:
    """``HOUSEKEEPING_FAILING`` / ``_OVERDUE`` already cover the rest."""
    return ["PHASE10_JOB_STALE"] if any(j.stale_running for j in jobs.values()) else []


def _pass(job_type: str) -> tuple[str, str]:
    from . import service

    now = db_now()
    stale = _runs(job_type, "default").filter(state=JobState.RUNNING, started_at__lt=now - LEASE)
    for run_id in list(stale.values_list("pk", flat=True)):
        service.finish_stale(run_id, started_before=now - LEASE, error_code="RUN_STALE")
    job = health()[job_type]
    if job.running:
        return "ALREADY_RUNNING", ""
    if job.next_attempt_at is not None and db_now() < job.next_attempt_at:
        return "WAITING_FOR_RETRY", ""
    if job.done_today and not job.pending:
        return "NOTHING_DUE", ""
    run = service.run_job(job_type)
    return run.state, run.error_code


def run_due() -> dict[str, dict[str, str]]:
    """One pass over all jobs; whatever happens to one of them, the others get their turn."""
    out: dict[str, dict[str, str]] = {}
    for job_type in PHASE10_TYPES:
        try:
            result, code = _pass(job_type)
        except Exception as exc:  # for example no database; the type only
            logger.error("job %s could not run: %s", job_type, type(exc).__name__)
            result, code = "NOT_RUN", "JOB_NOT_RUN"
        out[job_type] = {"result": result, "error_code": code}
    return out
