"""Sign of life of the console runners (PHASE_11 / 11.3, D5).

``with heartbeat("run_capacity_solves") as beat:`` writes one row per process, moves ``last_seen_at`` with
every ``beat()`` and closes the row at the end. A crashed process leaves its row open. The process also holds
a session lock (11.6, ``liveness``), so a slow one is not reported as dead.

* It is operational state, not evidence: no audit row, no event. On start, closed rows of the same runner are
  replaced, and so are open rows that are silent for :data:`FORGET_AFTER`; the newest crash stays visible
  until a later pass has ended well.
* **Monitoring never stops work.** A heartbeat that cannot be written is logged and the runner goes on.
* The runners are started by a timer. "Alive" therefore means: a pass was seen within :attr:`Runner.silence`.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Final

from django.db import DatabaseError, transaction
from django.db.models import Q
from django.db.models.functions import Now

from platform_core.engine.context import db_now

from . import liveness
from .models import RunnerHeartbeat
from .monitoring import DUE_BACKLOG_WARN, HOUSEKEEPING_MAX_AGE

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Runner:
    name_fa: str
    silence: timedelta | None  # None: started by a person when needed, silence means nothing


RETENTION_SILENCE: Final = timedelta(hours=3)  # TECHNICAL DEFAULT: hourly timer
# TECHNICAL DEFAULT: the windows are the existing monitoring limits (minute timers 15 min, daily jobs 26 h)
RUNNERS: Final[Mapping[str, Runner]] = MappingProxyType(
    {
        "run_outbox_dispatcher": Runner("ارسال رویدادها", DUE_BACKLOG_WARN),
        "run_capacity_solves": Runner("حل ظرفیت", DUE_BACKLOG_WARN),
        "run_dxf_extractions": Runner("خواندن نقشه", DUE_BACKLOG_WARN),
        "run_housekeeping": Runner("کارهای نگهداری", HOUSEKEEPING_MAX_AGE),
        "run_housekeeping_queued": Runner("تکرار کارهای نگهداری", DUE_BACKLOG_WARN),
        "run_rule_simulations": Runner("شبیه‌سازی قانون", DUE_BACKLOG_WARN),
        "run_ai_requests": Runner("پرسش‌های دستیار", DUE_BACKLOG_WARN),
        "run_ai_retention": Runner("حذف متن‌های قدیمی دستیار", RETENTION_SILENCE),
        "bom_import_dry_run": Runner("خواندن آزمایشی BOM", None),
    }
)
# TECHNICAL DEFAULT: longest pause inside one pass (= the lease of the slowest runner, the solver)
PASS_SILENCE: Final = timedelta(minutes=30)
FORGET_AFTER: Final = timedelta(days=7)

Beat = Callable[[], None]


def _write(what: Callable[[], object]) -> None:
    try:
        with transaction.atomic():
            what()
    except DatabaseError:
        logger.warning("runner heartbeat was not written")


@contextmanager
def heartbeat(runner_key: str) -> Iterator[Beat]:
    if runner_key not in RUNNERS:
        raise ValueError(f"unknown runner {runner_key!r}")
    pk = uuid.uuid4()
    mine = RunnerHeartbeat.objects.filter(pk=pk)
    _write(lambda: _start(runner_key, pk))

    def beat() -> None:
        _write(lambda: mine.update(last_seen_at=Now(), updated_at=Now()))
        _write(lambda: liveness.keep(liveness.RUNNER, pk))  # again, if the session was lost (REV-1193)

    with ExitStack() as held:
        _write(lambda: held.enter_context(liveness.owning(liveness.RUNNER, pk)))
        try:
            yield beat
        finally:
            _write(lambda: mine.update(last_seen_at=Now(), stopped_at=Now(), updated_at=Now()))


def _start(runner_key: str, pk: uuid.UUID) -> None:
    rows = RunnerHeartbeat.objects.filter(runner_key=runner_key)
    closed = rows.filter(stopped_at__isnull=False)
    newest = closed.order_by("-last_seen_at", "-id").values_list("last_seen_at", flat=True).first()
    drop = Q(stopped_at__isnull=False) | Q(last_seen_at__lt=db_now() - FORGET_AFTER)
    if newest is not None:  # a crash before the last good pass is settled
        drop |= Q(last_seen_at__lt=min(newest, db_now() - PASS_SILENCE))
    still_open = rows.filter(stopped_at__isnull=True).values_list("pk", flat=True)
    rows.filter(drop).exclude(pk__in=liveness.owned(liveness.RUNNER, still_open)).delete()
    RunnerHeartbeat.objects.create(id=pk, runner_key=runner_key)


@dataclass(frozen=True)
class RunnerState:
    runner_key: str
    last_seen_at: datetime | None
    active: bool  # a pass is running now
    lost: bool  # the newest pass never ended, is silent too long and its process is gone
    slow: bool  # the same, but the process is alive: nothing stops it (DEC-024), a person looks
    silent: bool  # no pass within the window of the runner


def runner_states(*, now: datetime | None = None, using: str = "default") -> list[RunnerState]:
    now = now or db_now(using)
    rows: dict[str, RunnerHeartbeat] = {}
    for row in RunnerHeartbeat.objects.using(using).order_by("last_seen_at", "id"):
        rows[row.runner_key] = row
    open_rows = [r.pk for r in rows.values() if r.stopped_at is None]
    alive = liveness.owned(liveness.RUNNER, open_rows, using=using)
    out = []
    for key, runner in RUNNERS.items():
        newest = rows.get(key)
        if newest is None:
            out.append(
                RunnerState(
                    key, None, active=False, lost=False, slow=False, silent=runner.silence is not None
                )
            )
            continue
        age = now - newest.last_seen_at
        running = newest.stopped_at is None
        window = runner.silence
        if window is not None and running:
            window = max(window, PASS_SILENCE)
        out.append(
            RunnerState(
                key,
                newest.last_seen_at,
                active=running and (age <= PASS_SILENCE or newest.pk in alive),
                lost=running and age > PASS_SILENCE and newest.pk not in alive,
                slow=running and age > PASS_SILENCE and newest.pk in alive,
                silent=window is not None and age > window and newest.pk not in alive,
            )
        )
    return out
