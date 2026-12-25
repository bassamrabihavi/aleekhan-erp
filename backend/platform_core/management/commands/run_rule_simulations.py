"""``manage.py run_rule_simulations [--stale-only]`` - one pass of the rule simulation queue (11.3, D11).

``simulateRuleImpact`` (HTTP 202) only queues a simulation. This command computes the queued ones, oldest
first, and closes runs whose runner died (``RUN_STALE``). For a systemd timer, like the other runners. Prints
counts only. Exit code 1 when a simulation of this pass failed.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = "Compute the queued rule simulations and close dead ones."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--stale-only", action="store_true", help="only close runs whose runner died")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.ops.heartbeat import heartbeat
        from platform_core.rules import simulation

        with heartbeat("run_rule_simulations") as beat:
            if opts["stale_only"]:
                stale, stuck = simulation.fail_stale_rows()
                stats = {"stale_failed": stale, "picked": 0, "failed": stuck}
            else:
                stats = simulation.run_queued(on_step=beat)
        self.stdout.write(json.dumps(stats, sort_keys=True))
        if stats["failed"]:
            raise CommandError(f"failed simulations: {stats['failed']}", returncode=1)
