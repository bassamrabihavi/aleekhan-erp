"""``manage.py run_ai_retention`` - delete the texts of the assistant after their period (11.6, DEC-137).

For a systemd timer. Works while the assistant is off and needs no provider and no data key. Runs batch by
batch until nothing is left; a pass that was interrupted goes on where it stopped. Prints counts only.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Delete the texts of the assistant whose retention period has ended."

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.ai import retention
        from platform_core.ops.heartbeat import heartbeat

        with heartbeat("run_ai_retention") as beat:
            stats = retention.purge_all(on_step=beat)
        self.stdout.write(json.dumps(stats, sort_keys=True))
