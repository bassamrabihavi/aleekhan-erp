"""PHASE_06 / 06.2: rollback guard of the PHASE_06 schema - **seeds nothing**.

Non-sensitive seed review (06.2): every PHASE_06 catalogue is either factory data or waits for a decision, so no row
is written here -
* permissions / roles / grants of matrix v6.0 (docs/security/PERMISSION_MATRIX_DRAFT.md section 14): not here -
  they follow in 0054 (DEC-094 = N6-1 (a), APPROVED 2026-12-22); the 0054 reverse runs first on a rollback;
* locations, suppliers, lots, opening balances, unit conversions, grades, import profiles (header titles, sheet
  names, unit labels): factory data entered by their owners (DEC-095 / DEC-017 / DEC-096 / DEC-100 open);
* the integration sources ``rahkaran_excel`` (DEC-016) and ``legacy_wh_xlsm`` (DEC-025) already exist (0006) and
  stay READ_ONLY and unchanged; the freshness threshold stays the labelled TECHNICAL DEFAULT;
* no job type: a requirement run is synchronous and immutable (DEC-106 open).

Reverse: **refused** (``PHASE06_ROLLBACK_REFUSED``) while any PHASE_06 row exists (the reverse of 0051 would drop
it; a used schema needs an export / compensation plan, never a silent delete).
Frozen data: this file must not import application code.
"""

from typing import Any

from django.db import migrations

# every PHASE_06 table (0052 PHASE06_TABLES, frozen copy)
DATA_TABLES = (
    "integration_import_profile",
    "integration_import_profile_revision",
    "integration_source_cell",
    "integration_reconciliation",
    "integration_reconciliation_finding",
    "warehouse_location",
    "warehouse_receipt",
    "warehouse_material_lot",
    "warehouse_lot_balance",
    "warehouse_quality_hold",
    "warehouse_separation",
    "warehouse_separation_line",
    "warehouse_reservation",
    "warehouse_cycle_count",
    "warehouse_cycle_count_line",
    "warehouse_source_snapshot",
    "warehouse_source_snapshot_line",
    "warehouse_stock_ledger",
    "warehouse_gap_case",
    "warehouse_gap_receipt_allocation",
    "supply_supplier",
    "supply_purchase_requisition",
    "supply_order",
    "supply_order_line",
    "supply_eta_revision",
    "supply_requirement_run",
    "supply_requirement_row",
)


def forward(apps: Any, schema_editor: Any) -> None:
    """Nothing to seed (see the module docstring)."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of a PHASE_06 rollback: refused while any PHASE_06 row exists."""
    used = []
    with schema_editor.connection.cursor() as cur:
        for table in DATA_TABLES:
            cur.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})")  # noqa: S608 - fixed table names
            if cur.fetchone()[0]:
                used.append(table)
    if used:
        raise RuntimeError(
            "PHASE06_ROLLBACK_REFUSED: PHASE_06 rows exist in "
            + ", ".join(used)
            + " (reversing 0051 would drop them)"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0052_phase06_db_guards"),
    ]

    operations = [
        migrations.RunPython(forward, refuse_while_used),
    ]
