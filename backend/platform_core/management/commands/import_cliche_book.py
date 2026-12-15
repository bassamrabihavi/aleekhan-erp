"""Server console import of the legacy cliche workbook (03.6; DEC-009 A, ENG-04).

    manage.py import_cliche_book <path-outside-the-repo> --expected-sha256 <intake hash> [--dry-run]

Same guards as ``import_die_tracker`` (path outside the repo, hash, password only from the environment, no
macro). Every row with a valid code becomes an IMPORTED_UNVERIFIED cliche; a code on rows with different
dimensions / labels becomes DISPUTED variants + one cliche conflict (resolved on page 11 by an engineering
approver). Never overwrites: rows already imported are ``unchanged``. Prints counts only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from platform_core.engine.errors import AleekhanError

from .import_die_tracker import report_json
from .import_planning_catalogue import command_error


class Command(BaseCommand):
    help = "Import the legacy cliche workbook read-only; conflicting rows go to the cliche conflict queue."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("path")
        parser.add_argument("--expected-sha256", required=True)
        parser.add_argument("--dry-run", action="store_true", help="preview counts; nothing is applied")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.engineering import cliche_import as ci
        from platform_core.engineering import legacy_import as li

        try:
            report = ci.import_cliche_workbook(
                Path(opts["path"]),
                expected_sha256=opts["expected_sha256"],
                password=li.password_from_env(),
                dry_run=opts["dry_run"],
            )
        except AleekhanError as exc:
            raise command_error(exc) from None
        self.stdout.write(json.dumps(report_json(report), ensure_ascii=False, indent=2))
