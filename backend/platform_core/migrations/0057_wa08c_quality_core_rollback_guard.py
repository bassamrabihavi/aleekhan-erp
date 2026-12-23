"""PHASE_08 / 08.2 (WORK-AHEAD), part c: rollback guard of the quality core - **seeds nothing**.
TEMPORARY NAME, see ``0057_wa08a_quality_core``.

* Grades: A+ > A > B > C are decided for products (DEC-019 Q2), but the codes are typed in and approved by a second
  person in the system. A migration would record an approval nobody gave, so no row is written.
* Defect codes (N8-2), sampling numbers (N8-3), criteria and limits (DEC-019 Q3), the material grade list (rest of
  Q2): factory data, never defaulted. Permissions, roles and grants: N8-1 (open), so every action stays denied.

Reverse: **refused** (``PHASE08_ROLLBACK_REFUSED``) while any row exists; the reverse of part a would drop it.
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

# every table of part b PHASE08_TABLES (frozen copy)
DATA_TABLES = (
    "quality_grade",
    "quality_defect",
    "quality_sample_plan",
    "quality_sample_plan_revision",
    "quality_sample_plan_rule",
    "quality_spec",
    "quality_spec_revision",
    "quality_spec_characteristic",
    "quality_spec_grade_criterion",
    "quality_ncr",
    "quality_ncr_defect",
    "quality_ncr_transition",
    "quality_ncr_evidence",
    "quality_capa_action",
    "quality_capa_check",
    "quality_defect_report",
    "quality_defect_report_evidence",
    "quality_deviation_permit",
    "quality_deviation_permit_approval",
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
            "PHASE08_ROLLBACK_REFUSED: quality rows exist in "
            + ", ".join(used)
            + " (reversing the quality core would drop them)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0057_wa08b_quality_core_guards"),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
