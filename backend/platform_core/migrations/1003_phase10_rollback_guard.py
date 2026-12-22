"""PHASE_10 / 10.2: rollback guard of the PHASE_10 schema - **seeds nothing**. TEMPORARY NUMBER, see 1001.

No rate, price, metric, person, role or permission is written: they are factory data or wait for a decision
(DEC-022, P10-D1 .. D9), and users are created only by the owner (DEC-003).

Reverse: **refused** (``PHASE10_ROLLBACK_REFUSED``) while any PHASE_10 row exists (the reverse of 1001 would
drop it; a used schema needs an export / compensation plan, never a silent delete).
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

# every PHASE_10 table (1002 PHASE10_TABLES, frozen copy)
DATA_TABLES = (
    "costing_rate_card",
    "costing_rate_revision",
    "costing_material_price_revision",
    "costing_estimate",
    "costing_estimate_line",
    "costing_quote",
    "costing_quote_revision",
    "hr_skill_assessment",
    "hr_certificate",
    "hr_training_record",
    "hr_pay_change_request",
    "hr_pay_change_decision",
    "hr_pay_record",
    "hr_pay_access_log",
    "hr_labour_rate_run",
    "hr_labour_rate_run_input",
    "analytics_metric",
    "analytics_metric_revision",
    "analytics_metric_snapshot",
    "analytics_metric_lineage",
)


def forward(apps: Any, schema_editor: Any) -> None:
    """Nothing to seed (see the module docstring)."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of a PHASE_10 rollback: refused while any PHASE_10 row exists."""
    used = []
    with schema_editor.connection.cursor() as cur:
        for table in DATA_TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                used.append(table)
    if used:
        raise RuntimeError(
            "PHASE10_ROLLBACK_REFUSED: PHASE_10 rows exist in "
            + ", ".join(used)
            + " (reversing 1001 would drop them)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "1002_phase10_db_guards"),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
