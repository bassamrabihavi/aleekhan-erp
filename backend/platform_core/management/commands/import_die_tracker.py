"""Server console import of the legacy die tracker (03.6; DEC-007 C, DEC-008 B; REV-0334 / REV-0336).

    manage.py import_die_tracker <path-outside-the-repo> --expected-sha256 <intake hash> [--dry-run]

* Refuses a path inside the repository and a file whose SHA-256 is not ``--expected-sha256`` (DEC-037).
* An encrypted workbook needs ``ALEEKHAN_SRC_PASSWORD`` in the environment (never an argument, never printed).
  Macros / formulas are never run: cached values are read, and only the presence of a formula in ``Sheet3!M``.
* ``--dry-run``: receive + stage + validate, then the applier runs in a rolled-back transaction (preview
  counts); the batch stays VALIDATED and a later run without ``--dry-run`` applies it.
* Prints the batch id and **counts only**. Conflicts go to the conflict queue (source
  ``legacy_die_tracker_xlsx``). The same file again is a no-op ("already applied"). The batch id is what an
  engineering approver gives to the rule golden run
(``POST /api/v1/engineering/die-code-rules/{id}/golden-run``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from platform_core.engine.errors import AleekhanError

from .import_planning_catalogue import command_error


class Command(BaseCommand):
    help = "Import the legacy die tracker workbook (register, supply log, Rahkaran export) read-only (03.6)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("path")
        parser.add_argument("--expected-sha256", required=True)
        parser.add_argument("--dry-run", action="store_true", help="preview counts; nothing is applied")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.engineering import legacy_import as li
        from platform_core.engineering import tracker_import as ti

        try:
            report = ti.import_tracker_workbook(
                Path(opts["path"]),
                expected_sha256=opts["expected_sha256"],
                password=li.password_from_env(),
                dry_run=opts["dry_run"],
            )
        except AleekhanError as exc:
            raise command_error(exc) from None
        self.stdout.write(json.dumps(report_json(report), ensure_ascii=False, indent=2))


def report_json(report: Any) -> dict[str, Any]:
    return {
        "batch_id": str(report.batch_id),
        "status": report.status,
        "already_applied": report.already_applied,
        "dry_run": report.dry_run,
        "attempts": report.attempts,
        "counts": dict(sorted(report.counts.items())),
    }
