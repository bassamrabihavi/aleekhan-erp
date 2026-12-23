"""PHASE_08 / 08.2b (WORK-AHEAD): rollback guard of the product quality tables - **seeds nothing**.
Temporary number, see ``0800_phase08_quality_core``.

Reverse: **refused** (``PHASE08_PRODUCT_ROLLBACK_REFUSED``) while any row exists; the reverse of 0804 would drop it.
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

# every table of 0805 PRODUCT_TABLES (frozen copy)
DATA_TABLES = (
    "quality_inspection",
    "quality_release_record",
    "quality_product_hold",
    "quality_return_notice",
    "quality_return_reinspection",
    "quality_blocked_goods_disposition",
    "quality_measurement",
    "quality_inspection_defect",
    "quality_grade_result",
    "quality_disposition",
    "quality_disposition_line",
    "quality_disposition_reversal",
    "quality_deviation_permit_use",
    "quality_return_notice_record",
    "quality_return_disposition",
    "quality_return_disposition_part",
    "quality_product_evidence",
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
            "PHASE08_PRODUCT_ROLLBACK_REFUSED: quality rows exist in "
            + ", ".join(used)
            + " (reversing the product quality tables would drop them)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0805_phase08_product_quality_guards"),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
