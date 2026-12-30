"""Queues and subsystems of page 36 (PHASE_11 / 11.3, D2): read models and the stored samples.

* Everything shown was measured: a state word, counts, ages and reason codes. There is no percentage, CPU or
  RAM figure (P11-C-14). What nothing measures is ``UNKNOWN``.
* The measurements are the ones of ``ops/monitoring.py``; the limits are its technical defaults. No name of a
  person or customer, no payload, file name or error text appears.
* :func:`sample_health` stores one row per subsystem. It is **closed** (gate ``N11-11`` = DEC-142):
  samples cannot be deleted and one sample blocks the rollback of 1103, so a retention period and its deletion
  come first.
"""

from __future__ import annotations

import functools
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from django.db import models, transaction
from django.db.models import Count, Min

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.jobs import recovery
from platform_core.jobs.models import JobRun, JobState
from platform_core.jobs.service import HOUSEKEEPING_TYPES
from platform_core.models import DeliveryStatus
from platform_core.rules import gates
from platform_core.rules.p11common import authorize

from . import liveness
from . import monitoring as M
from .assistant_health import (
    COST_STOP,
    STORE_UNUSABLE,
    AssistantHealth,
    assistant_health,
    retention_reasons,
)
from .heartbeat import RUNNERS, RunnerState, runner_states
from .models import HealthSample, SubsystemState

logger = logging.getLogger(__name__)
HEALTH_READ: Final = "platform.ops.health.read"
QUEUE_READ: Final = "platform.ops.job.read"
UP, DEGRADED, DOWN, UNKNOWN = (
    SubsystemState.UP,
    SubsystemState.DEGRADED,
    SubsystemState.DOWN,
    SubsystemState.UNKNOWN,
)
# TECHNICAL DEFAULT, like the other queues: a request waiting longer means that no runner takes it
QUEUE_WAIT_WARN: Final = timedelta(minutes=15)


@dataclass(frozen=True)
class Reading:
    state: SubsystemState
    reason_codes: tuple[str, ...] = ()
    last_success_at: datetime | None = None


@dataclass(frozen=True)
class Queue:
    queue_key: str
    name_fa: str
    waiting: int
    running: int
    failed: int
    dead_letter: int
    oldest_waiting_age: int | None
    reason_codes: tuple[str, ...]
    critical: bool = False

    def as_dict(self, now: datetime) -> dict[str, Any]:
        verdict = "CRITICAL" if self.critical else ("WARN" if self.reason_codes else "OK")
        return {
            "queue_key": self.queue_key,
            "name_fa": self.name_fa,
            "waiting": self.waiting,
            "running": self.running,
            "failed": self.failed,
            "dead_letter": self.dead_letter,
            "oldest_waiting_age_seconds": self.oldest_waiting_age,
            "verdict": verdict,
            "reason_codes": list(self.reason_codes),
            "as_of": now,
        }


def _age(now: datetime, since: datetime | None) -> int | None:
    return None if since is None else max(0, int((now - since).total_seconds()))


# ------------------------------------------------------------------------------------------------- queues
def _outbox(now: datetime) -> tuple[Queue, datetime | None]:
    """The queue and the time of the last delivery."""
    q = M.delivery_figures(now=now)
    return Queue(
        queue_key="event_outbox",
        name_fa="صف رویدادها",
        waiting=q.counts[DeliveryStatus.PENDING],
        running=q.counts[DeliveryStatus.DISPATCHED],
        failed=q.counts[DeliveryStatus.FAILED],
        dead_letter=q.counts[DeliveryStatus.DEAD_LETTER],
        oldest_waiting_age=_age(now, q.oldest_pending_at),
        reason_codes=tuple(q.reasons),
        critical="DEAD_LETTER_PRESENT" in q.reasons,
    ), q.integration.last_acked_at


def _run_queue(
    key: str,
    name_fa: str,
    qs: Any,
    now: datetime,
    *,
    since: str = "created_at",
    active: Sequence[str] = ("RUNNING",),
    silent: Any = None,
    kind: str = "",
) -> Queue:
    """``silent``: runs without a sign of life for longer than their lease; ``kind``: see ``liveness``."""
    queued = qs.filter(state="QUEUED").aggregate(n=Count("id"), t=Min(since))
    reasons = []
    if queued["t"] is not None and now - queued["t"] > QUEUE_WAIT_WARN:
        reasons.append("QUEUE_BACKLOG")
    if silent is not None:
        ids = set(silent.values_list("pk", flat=True))
        alive = liveness.owned(kind, ids, using=qs.db)
        reasons += [c for c, some in (("RUN_STALE", ids - alive), ("RUN_SLOW", alive)) if some]
    return Queue(
        queue_key=key,
        name_fa=name_fa,
        waiting=queued["n"],
        running=qs.filter(state__in=active).count(),
        failed=qs.filter(state="FAILED", finished_at__gte=now - timedelta(hours=24)).count(),
        dead_letter=0,
        oldest_waiting_age=_age(now, queued["t"]),
        reason_codes=tuple(reasons),
    )


def _housekeeping_queue(now: datetime, using: str = "default") -> Queue:
    return _run_queue(
        "housekeeping",
        "کارهای نگهداری",
        JobRun.objects.using(using).filter(job_type_id__in=HOUSEKEEPING_TYPES),
        now,
        since="queued_at",
        active=_JOB_ACTIVE,
        silent=recovery.silent_since(now - recovery.LEASE, using=using),
        kind=liveness.JOB_RUN,
    )


def _simulation_queue(now: datetime, using: str = "default") -> Queue:
    from platform_core.rules.models import RuleSimulation
    from platform_core.rules.simulation import LEASE

    rows = RuleSimulation.objects.using(using)
    return _run_queue(
        "rule_simulation",
        "شبیه‌سازی قانون",
        rows.all(),
        now,
        silent=rows.filter(state="RUNNING", updated_at__lt=now - LEASE),
        kind=liveness.SIMULATION,
    )


def _question_queue(now: datetime, using: str = "default") -> Queue:
    from platform_core.ai.models import AiRequest
    from platform_core.ai.policy import LIMITS

    rows = AiRequest.objects.using(using)
    return _run_queue(
        "ai_request",
        "پرسش‌های دستیار",
        rows.all(),
        now,
        since="confirmed_at",
        silent=rows.filter(state="RUNNING", started_at__lt=now - LIMITS.lease),
        kind=liveness.AI_REQUEST,
    )


def _module_queue(
    key: str, name_fa: str, h: M.DxfExtractionHealth | M.CapacitySolveHealth, failed: int, codes: list[str]
) -> Queue:
    """A queue whose module measures it already: the same figures, not read again."""
    wait = h.oldest_queued_age_seconds
    if wait is not None and wait >= QUEUE_WAIT_WARN.total_seconds() and not codes:
        codes = ["QUEUE_BACKLOG"]
    return Queue(
        queue_key=key,
        name_fa=name_fa,
        waiting=h.queued,
        running=h.running,
        failed=failed,
        dead_letter=0,
        oldest_waiting_age=wait,
        reason_codes=tuple(codes),
    )


def _dxf_queue(now: datetime) -> Queue:
    h = M.dxf_extraction_health(now=now)
    return _module_queue("dxf_extraction", "خواندن نقشه", h, h.failed_24h, M.dxf_extraction_verdict(h))


def _solver_queue(now: datetime) -> Queue:
    h = M.capacity_solve_health(now=now)
    failed = sum(h.failed_24h.values())
    return _module_queue("capacity_solve", "حل ظرفیت", h, failed, M.capacity_solve_verdict(h))


QUEUES: Final[tuple[tuple[str, Callable[[datetime], Queue]], ...]] = (
    ("event_outbox", lambda now: _outbox(now)[0]),
    ("housekeeping", _housekeeping_queue),
    ("dxf_extraction", _dxf_queue),
    ("capacity_solve", _solver_queue),
    ("rule_simulation", _simulation_queue),
    ("ai_request", _question_queue),
)


def runner_status(*, using: str = "default", now: datetime | None = None) -> tuple[dict[str, Any], list[str]]:
    """For ``manage.py job_status`` (11.6): the runners, the queues of PHASE_11 and the reasons (``warn``).

    A runner that was never seen is a reason too, like a housekeeping job that never ran: a timer that nobody
    installed must not look healthy. A runner a person starts by hand is never missing."""
    now = now or db_now(using)
    queues = [f(now, using) for f in (_housekeeping_queue, _simulation_queue, _question_queue)]
    readings = [(s, _runner(s)) for s in runner_states(now=now, using=using)]
    due = [r for s, r in readings if RUNNERS[s.runner_key].silence is not None or s.lost or s.slow]
    reasons = [c for r in due for c in r.reason_codes]
    reasons += [f"{q.queue_key.upper()}_{c}" for q in queues for c in q.reason_codes]
    block = {
        "runners": {
            s.runner_key: {
                "state": str(r.state),
                "reason_codes": list(r.reason_codes),
                "last_seen_at": None if s.last_seen_at is None else s.last_seen_at.isoformat(),
            }
            for s, r in readings
        },
        "queues": {
            q.queue_key: {
                k: v for k, v in q.as_dict(now).items() if k not in ("queue_key", "name_fa", "as_of")
            }
            for q in queues
        },
    }
    return block, list(dict.fromkeys(reasons))


_JOB_ACTIVE: Final = (JobState.RUNNING, JobState.CANCEL_REQUESTED)


def queues(caller: Caller) -> list[dict[str, Any]]:
    authorize(caller, QUEUE_READ)
    now = db_now()
    return [read(now).as_dict(now) for _key, read in QUEUES]


def queue(caller: Caller, queue_key: str) -> dict[str, Any]:
    authorize(caller, QUEUE_READ)
    read = dict(QUEUES).get(queue_key)
    if read is None:
        raise NotFound()
    now = db_now()
    return read(now).as_dict(now)


# --------------------------------------------------------------------------------------------- subsystems
def _from_codes(codes: Sequence[str], last: datetime | None = None) -> Reading:
    return Reading(DEGRADED if codes else UP, tuple(codes), last)


def _probe(name: str) -> Reading:
    from platform_core.api import views as probes

    check = {"database": probes._check_database, "migrations": probes._check_migrations}.get(
        name, probes._check_cache
    )
    up = probes._safe(name, check) == "up"
    return Reading(UP) if up else Reading(DOWN, ("CHECK_FAILED",))


def _events() -> Reading:
    q, last = _outbox(db_now())
    return _from_codes(q.reason_codes, last)  # a dead letter needs a person; the pipeline itself still runs


def _housekeeping() -> Reading:
    jobs = M.housekeeping_health()
    _verdict, codes = M.housekeeping_verdict(jobs)
    done = [j.last_succeeded_at for j in jobs if j.last_succeeded_at]
    return _from_codes(codes, max(done, default=None))


def _dxf() -> Reading:
    h = M.dxf_extraction_health()
    return _from_codes(M.dxf_extraction_verdict(h), h.last_succeeded_at)


def _bom() -> Reading:
    h = M.bom_dry_run_health()
    return _from_codes(M.bom_dry_run_verdict(h), h.last_succeeded_at)


def _solver() -> Reading:
    h = M.capacity_solve_health()
    return _from_codes(M.capacity_solve_verdict(h), h.last_succeeded_at)


def _imports() -> Reading:
    sources = M.import_health()
    done = [s.last_applied_at for s in sources if s.last_applied_at]
    return _from_codes(M.import_verdict(sources), max(done, default=None))


def _assistant(health: Callable[[], AssistantHealth] | None = None) -> Reading:
    """The switch, not the provider: nobody calls a provider only to see whether it is there."""
    from platform_core.ai.models import AiRequest

    h = (health or assistant_health)()
    if h.stopped_by == "COST_REPORT":  # the system stopped it; only the owner turns it on again
        return Reading(DOWN, ("AI_GATEWAY_SUSPENDED", COST_STOP))
    if h.state != "ON":
        return Reading(UNKNOWN, (f"AI_GATEWAY_{h.state}",))
    finished = AiRequest.objects.filter(finished_at__isnull=False).order_by("-finished_at")
    last = finished.filter(state="ANSWERED").values_list("finished_at", flat=True).first()
    newest = finished.values_list("state", flat=True).first()
    if newest is None:
        return Reading(UNKNOWN, ("NOT_MEASURED",))
    return (
        Reading(DEGRADED, ("AI_LAST_REQUEST_FAILED",), last) if newest == "FAILED" else Reading(UP, (), last)
    )


def _assistant_texts(health: Callable[[], AssistantHealth] | None = None) -> Reading:
    """DEC-137, measured by the result: no text and no key is older than its period; keys are there."""
    h = (health or assistant_health)()
    reasons = tuple(retention_reasons(h))
    state = DOWN if STORE_UNUSABLE in reasons else DEGRADED if reasons else UP
    return Reading(state, reasons, h.last_text_deleted_at)


def _runner(s: RunnerState) -> Reading:
    if s.slow:
        return Reading(DEGRADED, ("RUNNER_SLOW",), s.last_seen_at)
    if s.lost:
        return Reading(DOWN, ("RUNNER_LOST",), s.last_seen_at)
    if s.last_seen_at is None:
        return Reading(UNKNOWN, ("RUNNER_NEVER_SEEN",))
    return Reading(DOWN, ("RUNNER_SILENT",), s.last_seen_at) if s.silent else Reading(UP, (), s.last_seen_at)


SUBSYSTEMS: Final[tuple[tuple[str, str, Callable[[], Reading]], ...]] = (
    ("database", "پایگاه داده", lambda: _probe("database")),
    ("migrations", "نسخه پایگاه داده", lambda: _probe("migrations")),
    ("cache", "حافظه موقت", lambda: _probe("cache")),
    ("event_pipeline", "ارسال رویدادها", _events),
    ("housekeeping", "کارهای نگهداری", _housekeeping),
    ("data_import", "ورود داده", _imports),
    ("dxf_extraction", "خواندن نقشه", _dxf),
    ("bom_dry_run", "خواندن آزمایشی BOM", _bom),
    ("capacity_solver", "حل ظرفیت", _solver),
    ("ai_assistant", "دستیار هوشمند", _assistant),
    ("ai_text_retention", "حذف متن‌های دستیار پس از مهلت", _assistant_texts),
)


def _measure() -> list[tuple[str, str, Reading]]:
    out = []
    once = functools.cache(assistant_health)  # two parts show it; a failure is not kept
    shared: dict[Callable[..., Reading], Callable[[], Reading]] = {
        _assistant: lambda: _assistant(once),
        _assistant_texts: lambda: _assistant_texts(once),
    }
    for key, name_fa, read in SUBSYSTEMS:
        read = shared.get(read, read)
        try:
            with transaction.atomic():
                out.append((key, name_fa, read()))
        except Exception:  # one broken measurement does not hide the others; type and frames only
            logger.warning("health reading failed", exc_info=True, extra={"component": key})
            out.append((key, name_fa, Reading(UNKNOWN, ("READING_FAILED",))))
    out += [(s.runner_key, RUNNERS[s.runner_key].name_fa, _runner(s)) for s in runner_states()]
    return out


def subsystem_health(caller: Caller) -> dict[str, Any]:
    authorize(caller, HEALTH_READ)
    readings = _measure()
    now = db_now()
    return {
        "checked_at": now,
        "items": [
            {
                "subsystem_key": key,
                "name_fa": name_fa,
                "state": str(r.state),
                "checked_at": now,
                "reason_codes": list(r.reason_codes),
                "last_success_at": r.last_success_at,
            }
            for key, name_fa, r in readings
        ],
    }


# ------------------------------------------------------------------------------------------------ samples
def health_samples(
    caller: Caller,
    *,
    subsystem_key: str | None = None,
    from_time: datetime | None = None,
    to_time: datetime | None = None,
) -> models.QuerySet[HealthSample]:
    """Newest first; the view pages through it."""
    authorize(caller, HEALTH_READ)
    qs = HealthSample.objects.order_by("-sampled_at", "-id")
    if subsystem_key is not None:
        qs = qs.filter(subsystem_key=subsystem_key)
    if from_time is not None:
        qs = qs.filter(sampled_at__gte=from_time)
    if to_time is not None:
        qs = qs.filter(sampled_at__lt=to_time)
    return qs


def sample_view(s: HealthSample) -> dict[str, Any]:
    return {
        "sample_id": str(s.pk),
        "subsystem_key": s.subsystem_key,
        "state": s.state,
        "reason_codes": s.reason_codes,
        "sampled_at": s.sampled_at,
    }


def sample_health() -> int:
    """One sample per subsystem, called by a timer. Refused before anything is measured or stored."""
    gates.require_operation("sampleHealth")
    at = db_now()
    rows = [
        HealthSample(
            id=uuid.uuid4(),
            subsystem_key=key,
            state=r.state,
            reason_codes=list(r.reason_codes),
            sampled_at=at,
        )
        for key, _name, r in _measure()
    ]
    with transaction.atomic():
        HealthSample.objects.bulk_create(rows)
    return len(rows)
