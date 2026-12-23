"""``manage.py run_outbox_dispatcher [--drain | --loop --interval N] [--rebuild-projection]`` (03.6).

Delivers outbox events to the registered in-process consumers (``integration.dispatcher``: today the
Engineering tool location projection, REV-0337) with the integration retry policy (exponential backoff,
lease recovery, DEAD_LETTER + compensation record). For a systemd timer (one pass, the default) or a service
(``--loop``) until the Celery worker of ADR-001 is wired. Prints counts and safe error codes only.
``--rebuild-projection`` repairs every tool projection row from the toolroom copies (after a dead letter).
"""

from __future__ import annotations

import json
import time
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = "Run outbox dispatch passes for the registered consumers."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--drain", action="store_true", help="repeat passes until nothing is due")
        parser.add_argument("--loop", action="store_true", help="run passes forever (service mode)")
        parser.add_argument("--interval", type=float, default=5.0, help="seconds between --loop passes")
        parser.add_argument("--rebuild-projection", action="store_true")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.integration import dispatcher
        from platform_core.ops.heartbeat import heartbeat

        if opts["drain"] and opts["loop"]:
            raise CommandError("give at most one of --drain / --loop")
        if opts["interval"] <= 0:
            raise CommandError("--interval must be positive")
        if opts["rebuild_projection"]:
            from django.db import transaction

            from platform_core.engineering.projection import rebuild_all

            with transaction.atomic():
                self.stdout.write(json.dumps({"projection_rows_rebuilt": rebuild_all()}))
        with heartbeat("run_outbox_dispatcher") as beat:
            while True:
                beat()
                stats = dispatcher.drain() if opts["drain"] else dispatcher.run_pass()
                out = {
                    "claimed": stats.claimed,
                    "delivered": stats.delivered,
                    "failed": stats.failed,
                    "dead_lettered": stats.dead_lettered,
                    "lost": stats.lost,
                    "compensation_errors": stats.compensation_errors,
                    "errors": sorted(set(stats.errors))[:20],
                }
                self.stdout.write(json.dumps(out))
                if not opts["loop"]:
                    break
                time.sleep(opts["interval"])
