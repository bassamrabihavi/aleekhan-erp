"""PHASE_07 / 07.2 part A: rollback guard of the PHASE_07 schema - **seeds nothing**.

THE NUMBERS 0700 - 0703 ARE TEMPORARY (see ``phase07_schema``): renumbering = rename + ``dependencies``.

Stations, reasons, devices, instruments, limits and numbers are entered by the factory. No job type and no number
counter: ``*_no`` values are made as in PHASE_06. The rights follow in ``phase07_matrix_v70``.

Reverse: **refused** (``PHASE07_ROLLBACK_REFUSED``) while any PHASE_07 table has a row; a used schema needs an export
or a compensation plan, never a silent delete. Frozen data: this file must not import application code.
"""

from importlib import import_module
from typing import Any

from django.db import migrations

DEPENDENCY = "0701_phase07_db_guards"
DATA_TABLES: tuple[str, ...] = import_module(f"platform_core.migrations.{DEPENDENCY}").PHASE07_TABLES


def forward(apps: Any, schema_editor: Any) -> None:
    """Nothing to seed (see the module docstring)."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    used = []
    with schema_editor.connection.cursor() as cur:
        for table in DATA_TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                used.append(table)
    if used:
        raise RuntimeError(
            "PHASE07_ROLLBACK_REFUSED: PHASE_07 rows exist in "
            + ", ".join(sorted(used))
            + " (reversing the schema would drop them)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", DEPENDENCY),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
