"""PHASE_09 / 09.2 part B2 (WORK-AHEAD): rollback guard of the delivery side - **seeds nothing**.
TEMPORARY NAME, see ``0900_phase09_dispatch_core``.

Permissions, roles and grants wait for the matrix of PHASE_09, so every action stays denied.

Reverse: **refused** (``PHASE09_ROLLBACK_REFUSED``) while any delivery row exists or blocked goods were issued. A pick, a
departure and a return always have such a row, so nothing that 0905 does not know is left when the reverse goes on.
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

# every table of 0907 DELIVERY_TABLES (frozen copy)
DATA_TABLES = (
    "dispatch_pick",
    "dispatch_delivery_proof",
    "dispatch_return",
    "dispatch_return_outcome",
    "dispatch_serial_closeout",
)
# ledger entries that need a rule of 0907 but no row of the tables above
ISSUES = "fg_stock_ledger WHERE kind IN ('ISSUE_REWORK', 'ISSUE_SCRAP')"


def forward(apps: Any, schema_editor: Any) -> None:
    """Nothing to seed (see the module docstring)."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of a rollback: refused while any row exists."""
    used = []
    with schema_editor.connection.cursor() as cur:
        for source in (*DATA_TABLES, ISSUES):
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{source})")  # noqa: S608 - fixed texts
            if cur.fetchone()[0]:
                used.append(source.split(" ")[0])
    if used:
        raise RuntimeError(
            "PHASE09_ROLLBACK_REFUSED: delivery rows exist in "
            + ", ".join(used)
            + " (reversing the delivery side would drop them)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0907_phase09_delivery_guards"),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
