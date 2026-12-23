"""``manage.py run_dxf_extractions [--status]`` - execute queued DXF extraction runs once (03.6).

Each queued run is executed under its own job run (job type ``dxf_extraction``; page 36 and ``job_status``):
loader retries with backoff on transient I/O errors, all-or-nothing publication of the candidates (T12), stale
RUNNING runs failed with ``RUN_STALE``. For a systemd timer until the Celery worker (ADR-001) is wired.
``--status`` prints the queue health (counts and ages only) without running anything. Exit code 1 when a run
of this pass failed.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = "Execute the queued DXF extraction runs (read-only parse) under the job-run lifecycle."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--status", action="store_true", help="print queue health only")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.engineering import dxf_jobs
        from platform_core.ops.heartbeat import heartbeat

        if opts["status"]:
            self.stdout.write(json.dumps(dxf_jobs.queue_health()))
            return
        with heartbeat("run_dxf_extractions"):
            stats = dxf_jobs.run_queued()
        self.stdout.write(json.dumps(asdict(stats)))
        if stats.failed:
            raise CommandError(f"failed runs: {stats.failed}", returncode=1)
