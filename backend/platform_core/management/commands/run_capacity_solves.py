"""``manage.py run_capacity_solves [--stale-only] [--status]`` - one worker pass of the PHASE_05 solver
(05.4).

``startScenarioRun`` (HTTP 202) only queues a run and its PHASE_01 job run (job type ``capacity_solve``,
page 36). Until the Celery worker of ADR-001 D4 is wired, this command is the worker entry point for a
systemd timer / cron: it fails RUNNING runs whose lease expired (``RUN_STALE``, crashed worker) and executes
up to ``WorkerPolicy.batch_size`` QUEUED runs, oldest first (``planning.runs.run_queued``: the CP-SAT search
runs outside any transaction, the result is written in one short transaction, cancel is honoured, a time
limit is never reported as OPTIMAL). ``--stale-only`` runs only ``fail_stale_runs``; ``--status`` prints the
queue counts without running anything. Output: one JSON line of counts (no ids, no labels). Exit code 1 when
a run of this pass ended FAILED.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = "Execute queued capacity solver runs (capacity_solve jobs) and fail stale ones."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--stale-only", action="store_true", help="only fail runs whose lease expired")
        parser.add_argument("--status", action="store_true", help="print queue counts only")

    def handle(self, *args: Any, **opts: Any) -> None:
        from django.db.models import Count

        from platform_core.engine.context import db_now
        from platform_core.ops.heartbeat import heartbeat
        from platform_core.planning import runs
        from platform_core.planning.models import RunState, ScenarioRun

        if opts["status"]:
            counts = {
                row["state"]: row["n"]
                for row in ScenarioRun.objects.values("state").annotate(n=Count("id")).order_by("state")
            }
            self.stdout.write(json.dumps({"runs_by_state": counts}, sort_keys=True))
            return
        if opts["stale_only"]:
            with heartbeat("run_capacity_solves"):
                stale = runs.fail_stale_runs()
            self.stdout.write(json.dumps({"stale_failed": stale, "picked": 0}))
            return
        started = db_now()
        with heartbeat("run_capacity_solves"):
            stats = runs.run_queued()
        failed = ScenarioRun.objects.filter(state=RunState.FAILED, finished_at__gte=started).count()
        self.stdout.write(json.dumps({**stats, "failed": failed}, sort_keys=True))
        if failed:
            raise CommandError(f"failed runs: {failed}", returncode=1)
