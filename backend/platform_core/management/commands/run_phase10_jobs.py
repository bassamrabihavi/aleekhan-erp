"""``manage.py run_phase10_jobs [--status]`` - one pass over the scheduled jobs of PHASE_10 (10.6):
approved pay changes whose start date has come, certificates and quotes after their last valid day.

For a timer every few minutes (``ops/jobs/run_phase10_jobs.sh``); which job runs is decided in
``jobs.phase10``. Prints one JSON object of results, codes and counts. Exit code 1 when a job of this pass
failed or could not run. ``--status`` runs nothing. See docs/ops/PHASE_10_JOBS.md.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = "Run the PHASE_10 sweeps that are due (pay changes, certificates, quotes)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--status", action="store_true", help="print the state only, run nothing")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.jobs import phase10

        if opts["status"]:
            state = {k: j.as_dict() for k, j in phase10.health().items()}
            self.stdout.write(json.dumps(state, sort_keys=True))
            return
        results = phase10.run_due()
        self.stdout.write(json.dumps(results, sort_keys=True))
        bad = [k for k, r in results.items() if r["result"] in ("FAILED", "NOT_RUN")]
        if bad:
            raise CommandError(f"failed: {','.join(bad)}", returncode=1)
