"""``manage.py take_over_material_issues`` - deliveries issued before Production listened to the warehouse
(PHASE_07).

    manage.py take_over_material_issues [--json]                                     # dry run: only counts
    manage.py take_over_material_issues --apply --user <username> --reason "<why>"

Repeatable: what has its receipt is left alone. No stock is posted and nothing is counted; the supervisor
counts each delivery afterwards on page 21. ``--apply`` needs an ACTIVE ``owner_admin`` or ``it_ops`` holder
and is audited as that user. Prints numbers only. See docs/ops/JOB_MONITORING.md section "07.2".
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from platform_core.engine.errors import AleekhanError


class Command(BaseCommand):
    help = "Take over material issues Production has no delivery for (dry run unless --apply)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--apply", action="store_true", help="do it; without this only the counts are shown"
        )
        parser.add_argument("--user", default="", help="username of the acting user (owner_admin or it_ops)")
        parser.add_argument("--reason", default="")
        parser.add_argument("--json", action="store_true", help="print one JSON object")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.production import material_takeover

        if not opts["apply"]:
            done = material_takeover.look()
        else:
            if not opts["user"].strip():
                raise CommandError("--user is required")
            if len(opts["reason"].strip()) < 3:
                raise CommandError("--reason is required (at least 3 characters)")
            try:
                done = material_takeover.take_over(username=opts["user"], reason=opts["reason"])
            except AleekhanError as exc:
                raise CommandError(exc.code.value) from None
        body: dict[str, Any] = {"dry_run": not opts["apply"], **done.as_dict()}
        if opts["json"]:
            self.stdout.write(json.dumps(body, sort_keys=True))
        else:
            self.stdout.write(" ".join(f"{k}={v}" for k, v in body.items()))
