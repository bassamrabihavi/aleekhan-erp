"""PHASE_09 / 09.2 part A (WORK-AHEAD): rollback guard of the dispatch core - **seeds nothing**.
TEMPORARY NAME, see ``0900_phase09_dispatch_core``.

Locations are factory data. Permissions, roles and grants wait for the matrix of PHASE_09, so every action stays denied.

Reverse: **refused** (``PHASE09_ROLLBACK_REFUSED``) while any row exists; the reverse of 0900 would drop it.
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

# every table of 0901 PHASE09_TABLES (frozen copy)
DATA_TABLES = (
    "fg_location",
    "dispatch_sales_document",
    "dispatch_sales_document_line",
    "dispatch_shipment",
    "dispatch_shipment_line",
)


def forward(apps: Any, schema_editor: Any) -> None:
    """Nothing to seed (see the module docstring)."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of a rollback: refused while any row exists."""
    used = []
    with schema_editor.connection.cursor() as cur:
        for table in DATA_TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                used.append(table)
    if used:
        raise RuntimeError(
            "PHASE09_ROLLBACK_REFUSED: dispatch rows exist in "
            + ", ".join(used)
            + " (reversing the dispatch core would drop them)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0901_phase09_dispatch_core_guards"),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
