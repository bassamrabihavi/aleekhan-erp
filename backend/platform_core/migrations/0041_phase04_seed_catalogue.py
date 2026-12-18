"""PHASE_04 / 04.2: non-sensitive seed - the seven material-role codes named by the handoff and two read-only
integration sources. Metadata only: no material, unit, colour, waste value, template, route or time.

* ``engineering_material_role``: exactly the codes of ``handoff/08_UI_AND_UX/DESIGN_CATALOG_52/05_06_prd_listgh/
  DATA_MODEL.md`` l.7 (MAIN_LEATHER, EXTRA_LEATHER, LINING, BACKING, HARDWARE, ADHESIVE, THREAD); roles are rows,
  «خرجکار n» / «آستر n» are display numbering from (role, display order) (BOM-01, C-105). Further roles (zip,
  packaging, ...) and the final list: DEC-031. Provenance ``MIGRATION_SEED``.
* ``legacy_bom_xlsx`` (EXCEL_FILE, DEC-031): legacy BOM workbooks read as data, never executed; applying needs the
  engineering-confirmed column map -> **disabled** until DEC-031 is decided.
* ``rahkaran_item_list_xlsx`` (EXCEL_FILE, DEC-076): Rahkaran item export for the minimal material master ->
  **disabled** until DEC-076 is decided (DEC-076 (a) recommended).
* ``staleness_threshold`` 30 days is a TECHNICAL DEFAULT (same as 0032), not a business rule.

PHASE_04 permissions / roles are NOT seeded here (DEC-074 OPEN; a separate later migration).
Reverse: refused (``PHASE04_ROLLBACK_REFUSED``) while any PHASE_04 row exists - the reverse of 0039 would drop
the tables with their rows; otherwise deletes the two sources (only while no batch / conflict uses them) and the
seeded roles.
Frozen data: this file must not import application code.
"""

from datetime import timedelta
from typing import Any

from django.db import migrations

ROLES = (
    ("MAIN_LEATHER", "چرم اصلی", "", 10),
    ("EXTRA_LEATHER", "خرجکار", "خرجکار", 20),
    ("LINING", "آستر", "آستر", 30),
    ("BACKING", "لایی", "", 40),
    ("HARDWARE", "یراق", "", 50),
    ("ADHESIVE", "چسب", "", 60),
    ("THREAD", "نخ", "", 70),
)

SOURCES = (
    {
        "code": "legacy_bom_xlsx",
        "name_fa": "فایل‌های BOM قدیمی — خواندن به‌عنوان داده (DEC-031)",
        "kind": "EXCEL_FILE",
        "policy_decision_id": "DEC-031",
        "staleness_threshold": timedelta(days=30),
    },
    {
        "code": "rahkaran_item_list_xlsx",
        "name_fa": "فهرست کالای راهکاران — مستر حداقلی مواد (DEC-076)",
        "kind": "EXCEL_FILE",
        "policy_decision_id": "DEC-076",
        "staleness_threshold": timedelta(days=30),
    },
)


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    role = apps.get_model("platform_core", "MaterialRole")
    for code, label, prefix, order in ROLES:
        role.objects.using(db).get_or_create(
            code=code,
            defaults={
                "label_fa": label,
                "display_prefix_fa": prefix,
                "sort_order": order,
                "provenance": "MIGRATION_SEED",
            },
        )
    source = apps.get_model("platform_core", "IntegrationSource")
    for row in SOURCES:
        source.objects.using(db).get_or_create(
            code=row["code"],
            defaults={
                **{k: v for k, v in row.items() if k != "code"},
                "direction": "READ_ONLY",
                "threshold_basis": "TECHNICAL_DEFAULT",
                "is_enabled": False,
            },
        )


# every PHASE_04 table except the seeded role catalogue (0040 PHASE04_TABLES, frozen copy)
DATA_TABLES = (
    "material_uom",
    "material_uom_conversion",
    "material_item",
    "material_alias",
    "engineering_colour",
    "engineering_finish",
    "engineering_print_type",
    "engineering_waste_rule",
    "engineering_waste_rule_revision",
    "engineering_bom_import",
    "engineering_bom_revision",
    "engineering_bom_node",
    "engineering_bom_line",
    "engineering_resource_class",
    "engineering_operation_template",
    "engineering_opc_revision",
    "engineering_opc_operation",
    "engineering_opc_dependency",
    "engineering_opc_resource_requirement",
    "engineering_time_policy",
    "engineering_time_study",
    "engineering_time_observation",
    "engineering_time_observation_correction",
    "engineering_time_standard",
    "engineering_production_sheet",
)


def unseed(apps: Any, schema_editor: Any) -> None:
    """The first step of a PHASE_04 rollback: refused while any PHASE_04 row exists (the reverse of 0039 would
    drop it - never a silent delete); the operator exports / decides first."""
    db = schema_editor.connection.alias
    with schema_editor.connection.cursor() as cur:
        used = []
        for table in DATA_TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                used.append(table)
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM public.engineering_material_role WHERE provenance <> 'MIGRATION_SEED')"
        )
        if cur.fetchone()[0]:
            used.append("engineering_material_role")
    if used:
        raise RuntimeError(
            "PHASE04_ROLLBACK_REFUSED: PHASE_04 rows exist in "
            + ", ".join(used)
            + " (reversing 0039 would drop them)"
        )
    source = apps.get_model("platform_core", "IntegrationSource")
    source.objects.using(db).filter(
        code__in=[r["code"] for r in SOURCES], batches__isnull=True, conflicts__isnull=True
    ).delete()
    # the no-delete trigger of the role catalogue is bypassed only for the seeded, unreferenced rows
    with schema_editor.connection.cursor() as cur:
        cur.execute(
            "ALTER TABLE public.engineering_material_role DISABLE TRIGGER trg_engineering_material_role_no_delete"
        )
        try:
            cur.execute(
                "DELETE FROM public.engineering_material_role r WHERE r.code = ANY(%s) AND r.provenance = 'MIGRATION_SEED'"
                " AND NOT EXISTS (SELECT 1 FROM public.engineering_bom_line l WHERE l.role_code = r.code)"
                " AND NOT EXISTS (SELECT 1 FROM public.engineering_waste_rule w WHERE w.role_code = r.code)",
                [[c for c, *_ in ROLES]],
            )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # no pending FK events before ENABLE TRIGGER
        finally:
            cur.execute(
                "ALTER TABLE public.engineering_material_role ENABLE TRIGGER trg_engineering_material_role_no_delete"
            )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0040_phase04_db_guards"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
