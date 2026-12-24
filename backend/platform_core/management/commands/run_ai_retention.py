"""``manage.py run_ai_retention`` - delete the texts of the assistant after their period (11.6, DEC-137), then
the key of every month whose texts are all gone (11.7).

For a systemd timer. Works while the assistant is off and needs no provider and no key to delete a text.
Runs batch by batch until nothing is left; a pass that was interrupted goes on where it stopped. Prints counts
only. Exit code 1 when a dead question could not be closed (the rest is deleted all the same, but no key is
destroyed), or when the key directory cannot be used.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Delete the texts of the assistant whose retention period has ended."

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.ai import retention
        from platform_core.ops.heartbeat import heartbeat

        with heartbeat("run_ai_retention") as beat:
            stats = retention.purge_all(on_step=beat)
        self.stdout.write(json.dumps(stats, sort_keys=True))
        if stats["failed"]:
            raise CommandError(f"questions not closed: {stats['failed']}", returncode=1)
        if stats["key_store_failed"]:
            raise CommandError("the key directory cannot be used: no key was destroyed", returncode=1)
