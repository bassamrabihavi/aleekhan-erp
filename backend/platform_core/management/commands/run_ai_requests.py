"""``manage.py run_ai_requests`` - one pass of the question queue of the assistant (PHASE_11 / 11.3, D15).

For a systemd timer, like the other runners. While the assistant is off it sends nothing and only closes
waiting questions. Prints counts only. Exit code 1 when a question of this pass failed.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Run the queued questions of the assistant and delete texts after the retention period."

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.ai import policy, retention, runner
        from platform_core.ops.heartbeat import heartbeat

        with heartbeat("run_ai_requests") as beat:
            stats = runner.run_queued(on_step=beat)
            if policy.RETENTION_DAYS is not None:
                stats["texts_deleted"] = retention.purge_texts()["questions"]
        self.stdout.write(json.dumps(stats, sort_keys=True))
        if stats["failed"]:
            raise CommandError(f"failed questions: {stats['failed']}", returncode=1)
