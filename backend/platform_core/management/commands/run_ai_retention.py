"""``manage.py run_ai_retention`` - delete the texts of the assistant after their period (11.6, DEC-137), then
the key of every month whose texts are all gone (11.7).

For a systemd timer. Works while the assistant is off and needs no provider and no key to delete a text.
Runs batch by batch until nothing is left; a pass that was interrupted goes on where it stopped. Prints counts
only. Exit code 1 when a dead question could not be closed (the rest is deleted all the same, but no key is
destroyed), or when the key directory or a key in it cannot be used (``key_store_failed``; the others go on).

``--key-lost ai-YYYY-MM --user <username> --reason "..."`` does only this: it records, as this person, that a
key is lost for good, so the assistant can store new texts again. The person needs an active ``owner_admin``
or ``it_ops`` role (as ``outbox_dead_letter replay``). Read ``docs/ops/BACKUP_RESTORE.md`` section 12 first:
this is final.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser


class Command(BaseCommand):
    help = "Delete the texts of the assistant whose retention period has ended."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--key-lost", metavar="ai-YYYY-MM", help="this key will never come back")
        parser.add_argument("--user", default="", help="with --key-lost: who says so (owner_admin or it_ops)")
        parser.add_argument("--reason", default="", help="why, for the audit (no name, no path)")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.ai import retention
        from platform_core.engine.errors import AccessDenied, DependencyUnavailable
        from platform_core.ops.heartbeat import heartbeat

        if opts["key_lost"]:
            try:
                new = retention.declare_lost(opts["key_lost"], username=opts["user"], reason=opts["reason"])
            except (ValueError, AccessDenied, DependencyUnavailable) as exc:
                raise CommandError(f"nothing was changed: {exc}", returncode=1) from None
            self.stdout.write(json.dumps({"key_ref": opts["key_lost"], "recorded_now": new}))
            return
        with heartbeat("run_ai_retention") as beat:
            stats = retention.purge_all(on_step=beat)
        self.stdout.write(json.dumps(stats, sort_keys=True))
        if stats["failed"]:
            raise CommandError(f"questions not closed: {stats['failed']}", returncode=1)
        if stats["key_store_failed"]:
            raise CommandError(
                f"the key directory, or keys in it, cannot be used: {stats['key_store_failed']}", returncode=1
            )
