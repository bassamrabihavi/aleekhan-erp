"""Dry run of a staged legacy BOM workbook (PHASE_04 / 04.6; DEC-031 (a)).

    manage.py bom_import_dry_run <bom_import_id>

Reads the CLEAN document revision of a STAGED ``engineering_bom_import`` under a job run
(``bom_import_dry_run``), stages its rows (source ``legacy_bom_xlsx``), proposes a column map and moves
the import to VALIDATED. Nothing is applied: engineering confirms or rejects the map, ``applyBomImport``
stays RULE_NOT_APPROVED. Prints ids and counts only (no cell value). A second run returns the same map.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from platform_core.engine.errors import AleekhanError

from .import_planning_catalogue import command_error


class Command(BaseCommand):
    help = "Dry-run read of a staged legacy BOM workbook: staged rows + proposed column map (04.6, DEC-031)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("bom_import_id")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.engineering import bom_workbook_import as bw
        from platform_core.engineering import legacy_import as li
        from platform_core.ops.heartbeat import heartbeat

        try:
            imp_id = uuid.UUID(opts["bom_import_id"])
        except ValueError:
            raise CommandError("bom_import_id must be a uuid") from None
        try:
            with heartbeat("bom_import_dry_run"):
                r = bw.dry_run_bom_import(imp_id, password=li.password_from_env())
        except AleekhanError as exc:
            raise command_error(exc) from None
        body = {
            "bom_import_id": str(r.bom_import_id),
            "state": r.state,
            "column_map_id": str(r.column_map_id) if r.column_map_id else None,
            "batch_id": str(r.batch_id) if r.batch_id else None,
            "already": r.already,
            "failure_code": r.failure_code,
            "counts": dict(sorted(r.counts.items())),
        }
        self.stdout.write(json.dumps(body, ensure_ascii=False, indent=2))
