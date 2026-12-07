"""PHASE_03 / 03.2: non-sensitive seed of TWO read-only sources - the legacy die tracker workbook (DEC-007 C) and the
cliche workbook (DEC-009 A). Metadata only: no file, no value, no hash, no die-code prefix, no brand.

* ``legacy_die_tracker_xlsx`` (EXCEL_FILE, ``policy_decision_id`` DEC-007): the tracker is imported read-only as
  evidence (``engineering_die_tracker_entry``, provenance LEG); its review queue is ``platform_conflict_item`` with
  this source. Nothing is ever written back to the workbook.
* ``legacy_cliche_xlsx`` (EXCEL_FILE, DEC-009): every cliche row is imported; duplicate codes become DISPUTED
  variants + one ``engineering_cliche_conflict``.
* ``staleness_threshold`` 30 days is a TECHNICAL DEFAULT (``threshold_basis = TECHNICAL_DEFAULT``): both files are
  historical evidence, re-imported rarely; not a business rule.
* The DEC-037 baseline hashes are NOT stored here (``control/SOURCE_INTAKE.csv`` on the private machine; the
  operator passes the expected hash to the import command in 03.6).

Reverse: deletes the rows only while no batch or conflict references them (PROTECT FKs otherwise - intended).
Frozen data: this file must not import application code.
"""

from datetime import timedelta
from typing import Any

from django.db import migrations

SOURCES = (
    {
        "code": "legacy_die_tracker_xlsx",
        "name_fa": "جدول پیگیری تیغه — سابقه فقط‌خواندنی (DEC-007)",
        "kind": "EXCEL_FILE",
        "policy_decision_id": "DEC-007",
        "staleness_threshold": timedelta(days=30),
    },
    {
        "code": "legacy_cliche_xlsx",
        "name_fa": "جدول کلیشه — ثبت اولیه فقط‌خواندنی (DEC-009)",
        "kind": "EXCEL_FILE",
        "policy_decision_id": "DEC-009",
        "staleness_threshold": timedelta(days=30),
    },
)


def seed(apps: Any, schema_editor: Any) -> None:
    source = apps.get_model("platform_core", "IntegrationSource")
    for row in SOURCES:
        source.objects.using(schema_editor.connection.alias).get_or_create(
            code=row["code"],
            defaults={
                **{k: v for k, v in row.items() if k != "code"},
                "direction": "READ_ONLY",
                "threshold_basis": "TECHNICAL_DEFAULT",
                "is_enabled": True,
            },
        )


def unseed(apps: Any, schema_editor: Any) -> None:
    source = apps.get_model("platform_core", "IntegrationSource")
    source.objects.using(schema_editor.connection.alias).filter(
        code__in=[r["code"] for r in SOURCES], batches__isnull=True, conflicts__isnull=True
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0031_phase03_db_guards"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
