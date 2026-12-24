"""The scheduled jobs of PHASE_10 (10.6): when each one runs, its retries and its health.

The three sweeps are housekeeping job types (migration 1006), so page 36, ``job_status`` and
``run_housekeeping`` know them. :func:`run_due` is called every few minutes (``manage.py run_phase10_jobs``).
It runs a job when due records are ready, or when it has not succeeded yet on this day in Tehran.

Waiting (:data:`RETRY_BASE`, longer each time, never given up) belongs to the record that failed: all others
are handled at the next pass, and while one is left every run ends FAILED (REV-1281). Only when a whole run
failed without naming a record, was cancelled or died, the job itself waits. A run that is open longer than
:data:`LEASE` is a dead one and is closed ``RUN_STALE``. Two passes at once are harmless: every sweep looks at
a record again under its lock.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Final

from django.db import ProgrammingError, transaction
from django.db.models import Count, Max, Q, QuerySet

from platform_core.engine.context import db_now
from platform_core.engine.outbox import backoff_delay
from platform_core.product_identity.jalali import TEHRAN

from .models import JobRun, JobState
from .sweeps import PHASE10_TYPES, Sweep, failures

logger = logging.getLogger(__name__)
# TECHNICAL DEFAULTS, no business rules; IT confirms them on staging
LEASE: Final = dt.timedelta(minutes=30)  # as the runners of PHASE_03 and 04
RETRY_BASE: Final = dt.timedelta(minutes=5)  # 5, 10, 20, 40, 80, 160 minutes, then every 4 hours
RETRY_CAP: Final = dt.timedelta(hours=4)
START_WARN: Final = dt.timedelta(hours=1)  # after midnight in Tehran, when a day of start or expiry begins
_OPEN: Final = (JobState.RUNNING, JobState.CANCEL_REQUESTED)
_INCOMPLETE: Final = ("PAY_SWEEP_INCOMPLETE", "SWEEP_INCOMPLETE")
Since = Callable[[Iterable[uuid.UUID], str], Mapping[uuid.UUID, dt.datetime]]


def _sweeps() -> dict[str, Sweep]:
    from platform_core.costing.quotes import quote_sweep
    from platform_core.hr.pay import pay_sweep
    from platform_core.hr.skills import certificate_sweep

    return dict(zip(PHASE10_TYPES, (pay_sweep(), certificate_sweep(), quote_sweep()), strict=True))


def sweeps() -> dict[str, Callable[[], int]]:
    """For ``run_housekeeping``: every due record is tried, also one that is waiting."""
    return dict(_sweeps())


def _due() -> dict[str, tuple[QuerySet[Any, uuid.UUID], Since]]:
    from platform_core.costing.quotes import ended_quote_revisions
    from platform_core.hr.pay import due_pay_members, last_pay_written
    from platform_core.hr.skills import ended_certificates

    def never(_keys: Iterable[uuid.UUID], _using: str) -> Mapping[uuid.UUID, dt.datetime]:
        return {}  # a certificate or a quote revision expires once

    pay, certificate, quote = PHASE10_TYPES
    return {
        pay: (due_pay_members(), last_pay_written),
        certificate: (ended_certificates(), never),
        quote: (ended_quote_revisions(), never),
    }


@dataclass(frozen=True)
class JobHealth:
    """Counts and times only."""

    pending: (
        int | None
    )  # due persons, certificates or quote revisions; None = this database role may not look
    failing: int  # those of them that failed at least once
    waiting: int  # those of them whose next attempt has not come yet
    running: int
    stale_running: int
    not_started: bool  # records are ready since midnight and no run was started
    done_today: bool
    failed_attempts: int  # of the whole job, since the last run that worked
    next_attempt_at: dt.datetime | None  # of the job, otherwise of the first waiting record
    skip: frozenset[uuid.UUID] = field(default=frozenset(), repr=False)
    job_waits: bool = field(default=False, repr=False)

    def as_dict(self) -> dict[str, Any]:
        out = asdict(self)
        del out["skip"], out["job_waits"]
        at = self.next_attempt_at
        return {**out, "next_attempt_at": at.isoformat() if at else None}


def _runs(job_type: str, using: str) -> QuerySet[JobRun]:
    return JobRun.objects.using(using).filter(job_type_id=job_type)


def _wait(attempts: int) -> dt.timedelta:
    return backoff_delay(attempts, base=RETRY_BASE, factor=2, cap=RETRY_CAP)


def _records(
    due: QuerySet[Any, uuid.UUID], since: Since, using: str
) -> tuple[int | None, dict[uuid.UUID, dt.datetime]]:
    """How many records are due, and the next attempt of those that failed."""
    try:
        with transaction.atomic(using=using):
            keys = list(due.using(using))
            last = since(keys, using)
    except ProgrammingError as exc:
        if getattr(exc.__cause__, "sqlstate", None) != "42501":  # the read-only role sees no pay table
            raise
        return None, {}
    failed = failures(keys, since=last, using=using) if keys else {}
    return len(keys), {key: at[-1] + _wait(len(at)) for key, at in failed.items()}


def health(*, using: str = "default", now: dt.datetime | None = None) -> dict[str, JobHealth]:
    now = now or db_now(using)
    midnight = now.astimezone(TEHRAN).replace(hour=0, minute=0, second=0, microsecond=0)
    out: dict[str, JobHealth] = {}
    for job_type, (due, since) in _due().items():
        pending, retry = _records(due, since, using)
        waiting = {key: at for key, at in retry.items() if now < at}
        runs = _runs(job_type, using)
        worked = Q(state=JobState.SUCCEEDED) | Q(error_code__in=_INCOMPLETE)
        seen = runs.aggregate(
            started=Max("started_at"),
            ok=Max("started_at", filter=Q(state=JobState.SUCCEEDED)),
            worked=Max("finished_at", filter=worked),
        )
        lost = runs.filter(state__in=(JobState.FAILED, JobState.CANCELLED))
        lost = lost.exclude(error_code__in=_INCOMPLETE)
        if seen["worked"] is not None:
            lost = lost.filter(finished_at__gt=seen["worked"])
        bad = lost.aggregate(n=Count("id"), at=Max("finished_at"))
        again = bad["at"] + _wait(bad["n"]) if bad["n"] else None
        job_waits = again is not None and now < again
        opened = runs.filter(state__in=_OPEN)
        out[job_type] = JobHealth(
            pending=pending,
            failing=len(retry),
            waiting=len(waiting),
            running=opened.count(),
            stale_running=opened.filter(started_at__lt=now - LEASE).count(),
            not_started=(pending or 0) > len(waiting)
            and now >= midnight + START_WARN
            and (seen["started"] is None or seen["started"] < midnight),
            done_today=seen["ok"] is not None and seen["ok"] >= midnight,
            failed_attempts=bad["n"],
            next_attempt_at=again if job_waits else min(waiting.values(), default=None),
            skip=frozenset(waiting),
            job_waits=job_waits,
        )
    return out


def verdict(jobs: dict[str, JobHealth]) -> list[str]:
    """Besides ``HOUSEKEEPING_FAILING`` (the newest run) and ``HOUSEKEEPING_OVERDUE`` (26 hours): a dead run,
    a failure that is still open whatever run came after it, and due records without any run."""
    found = {
        "PHASE10_JOB_STALE": any(j.stale_running for j in jobs.values()),
        "PHASE10_JOB_FAILING": any(j.failing or (j.pending and j.failed_attempts) for j in jobs.values()),
        "PHASE10_JOB_NOT_STARTED": any(j.not_started for j in jobs.values()),
    }
    return [reason for reason, true in found.items() if true]


def _pass(job_type: str) -> tuple[str, str]:
    from . import service

    now = db_now()
    stale = _runs(job_type, "default").filter(state__in=_OPEN, started_at__lt=now - LEASE)
    for run_id in list(stale.values_list("pk", flat=True)):
        service.finish_stale(run_id, started_before=now - LEASE, error_code="RUN_STALE", states=_OPEN)
    job = health(now=db_now())[job_type]
    if job.pending is None:
        raise PermissionError("the database role of the jobs may not read the due records")
    if job.running:
        return "ALREADY_RUNNING", ""
    if job.job_waits:
        return "WAITING_FOR_RETRY", ""
    if job.pending == job.waiting:  # nothing is ready
        if job.waiting:
            return "WAITING_FOR_RETRY", ""
        if job.done_today:
            return "NOTHING_DUE", ""
    sweep = _sweeps()[job_type]
    sweep.skip = job.skip
    run = service.run_job(job_type, fn=sweep)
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
