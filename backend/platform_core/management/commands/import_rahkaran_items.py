"""Server console import of the Rahkaran item list into the minimal material master (PHASE_04 / 04.6; DEC-076
(a)).

    manage.py import_rahkaran_items <export.xlsx outside the repo> --expected-sha256 <intake hash>
        --layout <layout.json outside the repo> [--dry-run]

* Read-only (ADR-001): nothing is written to Rahkaran; the export is read with the legacy file guards
  (path outside the repository, SHA-256 checked while streaming, ``keep_vba=False``, cached values; an
  encrypted file needs ``ALEEKHAN_SRC_PASSWORD`` in the environment - never an argument, never printed).
* ``--layout``: the operator-confirmed layout (sheet, header row, header titles of code / name / unit [/
  kind], declared units, kind labels) - see docs/integration/README.md section 12. There is no default
  layout.
* ``--dry-run``: receive + stage + validate, then the applier runs in a rolled-back transaction (preview
  counts); a later run without ``--dry-run`` applies the same batch. The same file again = "already
  applied".
* Prints the batch id and **counts only**. Conflicts go to the conflict queue (source
  ``rahkaran_item_list_xlsx``).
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
    help = "Import the Rahkaran item list (Excel export) read-only into the material master (04.6, DEC-076)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("path")
        parser.add_argument("--expected-sha256", required=True)
        parser.add_argument("--layout", required=True, help="layout JSON outside the repository")
        parser.add_argument("--dry-run", action="store_true", help="preview counts; nothing is applied")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.engineering import legacy_import as li
        from platform_core.material import rahkaran_import as ri

        try:
            layout = ri.load_layout(Path(opts["layout"]))
            report = ri.import_item_list(
                Path(opts["path"]),
                expected_sha256=opts["expected_sha256"],
                layout=layout,
                password=li.password_from_env(),
                dry_run=opts["dry_run"],
            )
        except AleekhanError as exc:
            raise command_error(exc) from None
        self.stdout.write(json.dumps(report_json(report), ensure_ascii=False, indent=2))
