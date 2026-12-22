"""PHASE_06 / 06.2: warehouse, material purchasing follow-up (supply) and integration tables - generated from
``platform_core/warehouse/models.py``, ``supply/material_models.py`` and ``integration/phase06_models.py``.

27 tables (docs/discovery/PHASE_06_DISCOVERY.md section 7, INV-06-01..14; docs/db/ERD.md section 11). Every PHASE_06
decision is OPEN (DEC-015 / 016 / 017 / 033, DEC-094..106 = N6-1..N6-13): the schema supports the recommended option
of each, and nothing decides a business rule here. Every PK / FK (PROTECT) / UNIQUE / partial UNIQUE / CHECK / index
is declared in the CreateModel ``options`` (no separate AddIndex / AddConstraint, so the backward migration stays
linear). Only the circular FK ``importprofile.current_revision`` is a separate AddField, followed by the index and CHECK that
uses it. Triggers (ledger -> balances, reservations, holds, GAP allocations, snapshot, append-only), the derived
received-quantity view and the FK renaming follow in 0052; the rollback guard in 0053. No permission, role, grant,
location, lot, quantity, unit, conversion, grade, supplier, profile or snapshot is seeded here (the matrix v6.0 of
DEC-094 follows in 0054).

Reverse: drops the tables (the 0053 reverse refuses first while any PHASE_06 row exists).
"""

import uuid

import django.db.models.deletion
import django.db.models.expressions
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0050_phase05_integration"),
    ]

    operations = [
        migrations.CreateModel(
            name="ImportProfile",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=64)),
                ("name_fa", models.CharField(max_length=200)),
                (
                    "source",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.integrationsource",
                    ),
                ),
                (
                    "target",
                    models.CharField(
                        choices=[
                            ("RAHKARAN_STOCK_SNAPSHOT", "Rahkaran stock snapshot (DEC-016 open)"),
                            ("RAHKARAN_ITEM_LIST", "Rahkaran item list (PHASE_04, DEC-076)"),
                            ("LEGACY_WH_RAW", "WH-.xlsm raw cells only (history is DEC-025 / PHASE_12)"),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("ACTIVE", "Active (an APPROVED current revision)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="DRAFT",
                        max_length=8,
                    ),
                ),
            ],
            options={
                "db_table": "integration_import_profile",
                "indexes": [
                    models.Index(fields=["source"], name="ix_iiprf_source"),
                    models.Index(fields=["created_by"], name="ix_iiprf_created_by"),
                    models.Index(fields=["updated_by"], name="ix_iiprf_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_integration_import_profile_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[a-z][a-z0-9_]{2,63}$")),
                        name="ck_integration_import_profile_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_integration_import_profile_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("target__in", ["RAHKARAN_STOCK_SNAPSHOT", "RAHKARAN_ITEM_LIST", "LEGACY_WH_RAW"])
                        ),
                        name="ck_integration_import_profile_target",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["DRAFT", "ACTIVE", "RETIRED"])),
                        name="ck_integration_import_profile_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_integration_import_profile_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ImportProfileRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "profile",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.importprofile",
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("sheet_name", models.CharField(max_length=100)),
                ("header_row", models.IntegerField()),
                ("header_mappings", models.JSONField(blank=True, default=list)),
                ("unit_declarations", models.JSONField(blank=True, default=list)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved by a second person"),
                            ("REJECTED", "Rejected"),
                            ("RETIRED", "Retired (a newer revision was approved)"),
                        ],
                        db_default="PROPOSED",
                        max_length=10,
                    ),
                ),
                ("change_reason", models.CharField(max_length=500)),
                (
                    "proposed_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "integration_import_profile_revision",
                "indexes": [
                    models.Index(fields=["proposed_by"], name="ix_iiprv_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_iiprv_decided_by"),
                    models.Index(fields=["created_by"], name="ix_iiprv_created_by"),
                    models.Index(fields=["updated_by"], name="ix_iiprv_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("profile", "revision_no"), name="uq_integration_profile_revision_no"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "APPROVED")),
                        fields=("profile",),
                        name="uq_integration_profile_revision_one_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)),
                        name="ck_integration_profile_revision_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("header_row__gte", 1)),
                        name="ck_integration_profile_revision_header_row",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("sheet_name", ""), _negated=True),
                            ("sheet_name", django.db.models.functions.text.Trim("sheet_name")),
                        ),
                        name="ck_integration_profile_revision_sheet",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("header_mappings"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_integration_profile_revision_mappings_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("unit_declarations"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_integration_profile_revision_units_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "REJECTED", "RETIRED"])),
                        name="ck_integration_import_profile_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("change_reason"), 3
                            )
                        ),
                        name="ck_integration_profile_revision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "PROPOSED"),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                            ),
                            models.Q(
                                models.Q(("status", "PROPOSED"), _negated=True),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_integration_profile_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_integration_import_profile_revision_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Separation",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("separation_no", models.CharField(max_length=32)),
                (
                    "serial",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "technical_package",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.technicalpackage",
                    ),
                ),
                (
                    "bom_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomrevision",
                    ),
                ),
                ("required_grade_text", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("OPEN", "Open"), ("CLOSED", "Closed"), ("CANCELLED", "Cancelled")],
                        db_default="OPEN",
                        max_length=10,
                    ),
                ),
                (
                    "requested_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("cancel_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "warehouse_separation",
                "indexes": [
                    models.Index(fields=["serial", "status"], name="ix_whsep_serial"),
                    models.Index(fields=["technical_package"], name="ix_whsep_package"),
                    models.Index(fields=["bom_revision"], name="ix_whsep_bom_revision"),
                    models.Index(fields=["requested_by"], name="ix_whsep_requested_by"),
                    models.Index(fields=["created_by"], name="ix_whsep_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whsep_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("separation_no",), name="uq_warehouse_separation_no"),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "OPEN")),
                        fields=("serial",),
                        name="uq_warehouse_separation_one_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("separation_no", ""), _negated=True),
                            ("separation_no", django.db.models.functions.text.Trim("separation_no")),
                        ),
                        name="ck_warehouse_separation_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "CLOSED", "CANCELLED"])),
                        name="ck_warehouse_separation_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("required_grade_text__isnull", True),
                            models.Q(
                                models.Q(("required_grade_text", ""), _negated=True),
                                (
                                    "required_grade_text",
                                    django.db.models.functions.text.Trim("required_grade_text"),
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_separation_grade_text",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "CANCELLED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("cancel_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_separation_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_separation_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SeparationLine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "separation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.separation",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                (
                    "material_role",
                    models.ForeignKey(
                        db_column="material_role_code",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialrole",
                    ),
                ),
                (
                    "colour",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.colour",
                    ),
                ),
                (
                    "finish",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.finish",
                    ),
                ),
                ("required_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                ("bom_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "bom_uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "conversion",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuomconversion",
                    ),
                ),
                (
                    "conversion_check",
                    models.CharField(
                        choices=[
                            ("NOT_NEEDED", "BOM unit = stock unit"),
                            ("APPROVED", "APPROVED conversion used"),
                            ("MISSING", "No APPROVED conversion (not reservable, UOM_CONVERSION_MISSING)"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("REQUESTED", "Requested"),
                            ("RESERVED", "Fully reserved"),
                            ("SHORTAGE", "Partly or not covered"),
                            ("PARTIALLY_ISSUED", "Partially issued"),
                            ("ISSUED", "Issued"),
                            ("CLOSED", "Closed"),
                            ("RELEASED", "Released / cancelled"),
                        ],
                        db_default="REQUESTED",
                        max_length=16,
                    ),
                ),
            ],
            options={
                "db_table": "warehouse_separation_line",
                "indexes": [
                    models.Index(fields=["material"], name="ix_whsln_material"),
                    models.Index(fields=["material_role"], name="ix_whsln_role"),
                    models.Index(fields=["colour"], name="ix_whsln_colour"),
                    models.Index(fields=["finish"], name="ix_whsln_finish"),
                    models.Index(fields=["uom"], name="ix_whsln_uom"),
                    models.Index(fields=["bom_uom"], name="ix_whsln_bom_uom"),
                    models.Index(fields=["conversion"], name="ix_whsln_conversion"),
                    models.Index(fields=["created_by"], name="ix_whsln_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whsln_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("separation", "material", "material_role", "colour", "finish"),
                        name="uq_warehouse_separation_line_key",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("required_qty__gt", 0)),
                        name="ck_warehouse_separation_line_required_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("bom_qty__gt", 0)),
                        name="ck_warehouse_separation_line_bom_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("conversion_check__in", ["NOT_NEEDED", "APPROVED", "MISSING"])),
                        name="ck_warehouse_separation_line_conversion_check",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                [
                                    "REQUESTED",
                                    "RESERVED",
                                    "SHORTAGE",
                                    "PARTIALLY_ISSUED",
                                    "ISSUED",
                                    "CLOSED",
                                    "RELEASED",
                                ],
                            )
                        ),
                        name="ck_warehouse_separation_line_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("conversion_check", "NOT_NEEDED"),
                                ("conversion__isnull", True),
                                ("required_qty", models.F("bom_qty")),
                                ("uom", models.F("bom_uom")),
                            ),
                            models.Q(
                                ("conversion_check", "APPROVED"),
                                models.Q(("uom", models.F("bom_uom")), _negated=True),
                                ("conversion__isnull", False),
                            ),
                            models.Q(
                                ("conversion_check", "MISSING"),
                                models.Q(("uom", models.F("bom_uom")), _negated=True),
                                ("conversion__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_separation_line_conversion",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_separation_line_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SourceCell",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                (
                    "batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.importbatch",
                    ),
                ),
                ("sheet_name", models.CharField(max_length=100)),
                ("cell_ref", models.CharField(max_length=10)),
                (
                    "cell_type",
                    models.CharField(
                        choices=[
                            ("STRING", "Text"),
                            ("NUMBER", "Number"),
                            ("BOOLEAN", "Boolean"),
                            ("DATE", "Date"),
                            ("ERROR", "Excel error value"),
                            ("FORMULA", "Formula (text kept, never evaluated; cached value beside it)"),
                            ("EMPTY", "Empty"),
                        ],
                        max_length=8,
                    ),
                ),
                ("raw_value", models.TextField(blank=True, null=True)),
                ("formula_text", models.TextField(blank=True, null=True)),
                ("cached_value", models.TextField(blank=True, null=True)),
                ("normalized_value", models.TextField(blank=True, null=True)),
                ("transform_rule_version", models.CharField(max_length=64)),
                ("error_code", models.CharField(blank=True, max_length=64, null=True)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "integration_source_cell",
                "indexes": [models.Index(fields=["batch", "sheet_name"], name="ix_iscel_batch_sheet")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("batch", "sheet_name", "cell_ref"), name="uq_integration_source_cell_ref"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("cell_ref__regex", "^[A-Z]{1,3}[1-9][0-9]{0,6}$")),
                        name="ck_integration_source_cell_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "cell_type__in",
                                ["STRING", "NUMBER", "BOOLEAN", "DATE", "ERROR", "FORMULA", "EMPTY"],
                            )
                        ),
                        name="ck_integration_source_cell_cell_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("cell_type", "FORMULA"),
                                ("formula_text__isnull", False),
                                models.Q(("formula_text", ""), _negated=True),
                            ),
                            models.Q(
                                models.Q(("cell_type", "FORMULA"), _negated=True),
                                ("formula_text__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_integration_source_cell_formula",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("cell_type", "EMPTY"), _negated=True),
                            models.Q(("cached_value__isnull", True), ("raw_value__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_integration_source_cell_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("raw_value__isnull", True),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("raw_value"), 32767
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                ("formula_text__isnull", True),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("formula_text"), 32767
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                ("cached_value__isnull", True),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("cached_value"), 32767
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                ("normalized_value__isnull", True),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("normalized_value"), 32767
                                ),
                                _connector="OR",
                            ),
                        ),
                        name="ck_integration_source_cell_len",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("transform_rule_version", ""), _negated=True),
                            (
                                "transform_rule_version",
                                django.db.models.functions.text.Trim("transform_rule_version"),
                            ),
                        ),
                        name="ck_integration_source_cell_rule",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("error_code__isnull", True),
                            ("error_code__regex", "^[A-Z][A-Z0-9_]{2,63}$"),
                            _connector="OR",
                        ),
                        name="ck_integration_source_cell_error_code",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SourceSnapshot",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "import_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.importbatch",
                    ),
                ),
                (
                    "source",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.integrationsource",
                    ),
                ),
                ("as_of", models.DateTimeField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("STAGED", "Staged"),
                            ("ACCOUNTED", "Accounted (current official dated total, DEC-016 open)"),
                            ("SUPERSEDED", "Superseded by a newer as_of"),
                            ("REJECTED", "Rejected"),
                        ],
                        db_default="STAGED",
                        max_length=10,
                    ),
                ),
                ("line_count", models.IntegerField(db_default=0)),
                ("unmatched_line_count", models.IntegerField(db_default=0)),
                ("balance_mismatch_count", models.IntegerField(db_default=0)),
                ("control_totals", models.JSONField(blank=True, default=list)),
                (
                    "accounted_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("accounted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "superseded_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.sourcesnapshot",
                    ),
                ),
                ("reject_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "warehouse_source_snapshot",
                "indexes": [
                    models.Index(fields=["source", "as_of"], name="ix_whsnp_source_as_of"),
                    models.Index(fields=["superseded_by"], name="ix_whsnp_superseded_by"),
                    models.Index(fields=["accounted_by"], name="ix_whsnp_accounted_by"),
                    models.Index(fields=["created_by"], name="ix_whsnp_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whsnp_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("import_batch",), name="uq_warehouse_source_snapshot_batch"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "ACCOUNTED")),
                        fields=("source",),
                        name="uq_warehouse_source_snapshot_one_current",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["STAGED", "ACCOUNTED", "SUPERSEDED", "REJECTED"])),
                        name="ck_warehouse_source_snapshot_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_count__gte", 0)),
                        name="ck_warehouse_source_snapshot_line_count_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("unmatched_line_count__gte", 0)),
                        name="ck_warehouse_source_snapshot_unmatched_line_count_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("balance_mismatch_count__gte", 0)),
                        name="ck_warehouse_source_snapshot_balance_mismatch_count_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("unmatched_line_count__lte", models.F("line_count")),
                            ("balance_mismatch_count__lte", models.F("line_count")),
                        ),
                        name="ck_warehouse_source_snapshot_counts_le_lines",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("control_totals"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_warehouse_source_snapshot_control_totals_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["ACCOUNTED", "SUPERSEDED"]), _negated=True),
                            models.Q(
                                ("accounted_at__isnull", False),
                                ("accounted_by__isnull", False),
                                ("as_of__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_source_snapshot_accounted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "SUPERSEDED"), ("superseded_by__isnull", False)),
                            models.Q(
                                models.Q(("status", "SUPERSEDED"), _negated=True),
                                ("superseded_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_source_snapshot_superseded_by",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("superseded_by", models.F("id")), _negated=True),
                        name="ck_warehouse_source_snapshot_not_own_successor",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reject_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_source_snapshot_reject_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_source_snapshot_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SourceSnapshotLine",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "snapshot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.sourcesnapshot",
                    ),
                ),
                (
                    "staging_row",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stagingrow",
                    ),
                ),
                ("source_cell_ref", models.CharField(max_length=32)),
                (
                    "material",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                ("item_code_text", models.CharField(max_length=64)),
                ("uom_label", models.CharField(max_length=64)),
                (
                    "uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                ("store_code_text", models.CharField(blank=True, db_default="", max_length=64)),
                ("opening_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("inbound_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("outbound_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("closing_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                (
                    "balance_check",
                    models.CharField(
                        choices=[
                            ("OK", "opening + inbound - outbound = closing"),
                            ("MISMATCH", "Balance equation fails"),
                            ("INCOMPLETE", "A figure is missing"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "match_status",
                    models.CharField(
                        choices=[
                            ("MATCHED", "Matched to a material"),
                            (
                                "UNMATCHED",
                                "Item code not in the material master (never creates a material, C-209)",
                            ),
                            ("DISPUTED", "Matched material is DISPUTED"),
                        ],
                        max_length=10,
                    ),
                ),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "warehouse_source_snapshot_line",
                "indexes": [
                    models.Index(fields=["snapshot", "material"], name="ix_whsnl_snapshot_material"),
                    models.Index(fields=["staging_row"], name="ix_whsnl_staging_row"),
                    models.Index(fields=["material"], name="ix_whsnl_material"),
                    models.Index(fields=["uom"], name="ix_whsnl_uom"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("snapshot", "staging_row"), name="uq_warehouse_source_snapshot_line_row"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("item_code_text", ""), _negated=True),
                            ("item_code_text", django.db.models.functions.text.Trim("item_code_text")),
                        ),
                        name="ck_warehouse_snapshot_line_item_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source_cell_ref", ""), _negated=True),
                        name="ck_warehouse_snapshot_line_cell_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("balance_check__in", ["OK", "MISMATCH", "INCOMPLETE"])),
                        name="ck_warehouse_source_snapshot_line_balance_check",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("match_status__in", ["MATCHED", "UNMATCHED", "DISPUTED"])),
                        name="ck_warehouse_source_snapshot_line_match_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("match_status", "UNMATCHED"), ("material__isnull", True)),
                            models.Q(
                                models.Q(("match_status", "UNMATCHED"), _negated=True),
                                ("material__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_snapshot_line_match_material",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("balance_check", "INCOMPLETE"),
                                models.Q(
                                    ("opening_qty__isnull", True),
                                    ("inbound_qty__isnull", True),
                                    ("outbound_qty__isnull", True),
                                    ("closing_qty__isnull", True),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("balance_check", "OK"),
                                (
                                    "closing_qty",
                                    django.db.models.expressions.CombinedExpression(
                                        django.db.models.expressions.CombinedExpression(
                                            models.F("opening_qty"), "+", models.F("inbound_qty")
                                        ),
                                        "-",
                                        models.F("outbound_qty"),
                                    ),
                                ),
                            ),
                            models.Q(
                                ("balance_check", "MISMATCH"),
                                models.Q(
                                    (
                                        "closing_qty",
                                        django.db.models.expressions.CombinedExpression(
                                            django.db.models.expressions.CombinedExpression(
                                                models.F("opening_qty"), "+", models.F("inbound_qty")
                                            ),
                                            "-",
                                            models.F("outbound_qty"),
                                        ),
                                    ),
                                    _negated=True,
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_snapshot_line_balance_check",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Supplier",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("name_fa", models.CharField(max_length=200)),
                ("rahkaran_party_ref", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("INACTIVE", "Inactive")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
            ],
            options={
                "db_table": "supply_supplier",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_sppl_created_by"),
                    models.Index(fields=["updated_by"], name="ix_sppl_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_supply_supplier_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z0-9][A-Z0-9-]{0,31}$")),
                        name="ck_supply_supplier_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_supply_supplier_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("rahkaran_party_ref__isnull", True),
                            models.Q(
                                models.Q(("rahkaran_party_ref", ""), _negated=True),
                                (
                                    "rahkaran_party_ref",
                                    django.db.models.functions.text.Trim("rahkaran_party_ref"),
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_supply_supplier_party_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "INACTIVE"])),
                        name="ck_supply_supplier_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_supply_supplier_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SupplyOrder",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("order_no", models.CharField(max_length=32)),
                (
                    "supplier",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.supplier",
                    ),
                ),
                ("rahkaran_po_ref", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("PARTIALLY_RECEIVED", "Partially received (warehouse receipts)"),
                            ("RECEIVED", "Received (warehouse receipts)"),
                            ("CANCELLED", "Cancelled"),
                            ("CLOSED", "Closed"),
                        ],
                        db_default="OPEN",
                        max_length=20,
                    ),
                ),
                ("cancel_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "supply_order",
                "indexes": [
                    models.Index(fields=["supplier", "status"], name="ix_spord_supplier"),
                    models.Index(fields=["created_by"], name="ix_spord_created_by"),
                    models.Index(fields=["updated_by"], name="ix_spord_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("order_no",), name="uq_supply_order_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("order_no", ""), _negated=True),
                            ("order_no", django.db.models.functions.text.Trim("order_no")),
                        ),
                        name="ck_supply_order_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("rahkaran_po_ref__isnull", True),
                            models.Q(
                                models.Q(("rahkaran_po_ref", ""), _negated=True),
                                ("rahkaran_po_ref", django.db.models.functions.text.Trim("rahkaran_po_ref")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_supply_order_po_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["OPEN", "PARTIALLY_RECEIVED", "RECEIVED", "CANCELLED", "CLOSED"])
                        ),
                        name="ck_supply_order_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "CANCELLED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("cancel_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_supply_order_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_supply_order_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="WarehouseLocation",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("name_fa", models.CharField(max_length=200)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("WAREHOUSE", "Warehouse"),
                            ("ZONE", "Zone"),
                            ("RACK", "Rack"),
                            ("BIN", "Bin"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "parent",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouselocation",
                    ),
                ),
                ("is_quarantine_area", models.BooleanField(db_default=False)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired (no stock left, trigger)")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
            ],
            options={
                "db_table": "warehouse_location",
                "indexes": [
                    models.Index(fields=["parent"], name="ix_whloc_parent"),
                    models.Index(fields=["kind", "status"], name="ix_whloc_kind_status"),
                    models.Index(fields=["created_by"], name="ix_whloc_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whloc_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_warehouse_location_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z0-9][A-Z0-9-]{0,31}$")),
                        name="ck_warehouse_location_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_warehouse_location_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["WAREHOUSE", "ZONE", "RACK", "BIN"])),
                        name="ck_warehouse_location_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                        name="ck_warehouse_location_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind", "WAREHOUSE"), ("parent__isnull", True)),
                            models.Q(
                                models.Q(("kind", "WAREHOUSE"), _negated=True), ("parent__isnull", False)
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_location_root_is_warehouse",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("parent", models.F("id")), _negated=True),
                        name="ck_warehouse_location_not_own_parent",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_location_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CycleCount",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("count_no", models.CharField(max_length=32)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("OPENING", "Opening count (DEC-095 open)"),
                            ("CYCLE", "Cycle count"),
                            ("AD_HOC", "Ad-hoc count"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (variances posted, DEC-102 open)"),
                            ("REJECTED", "Rejected"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="OPEN",
                        max_length=10,
                    ),
                ),
                ("blind", models.BooleanField(db_default=True)),
                (
                    "scope_location",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouselocation",
                    ),
                ),
                ("scope_material_ids", models.JSONField(blank=True, default=list)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "approved_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "warehouse_cycle_count",
                "indexes": [
                    models.Index(fields=["status", "kind"], name="ix_whcnt_status"),
                    models.Index(fields=["scope_location"], name="ix_whcnt_scope_location"),
                    models.Index(fields=["approved_by"], name="ix_whcnt_approved_by"),
                    models.Index(fields=["created_by"], name="ix_whcnt_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whcnt_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("count_no",), name="uq_warehouse_cycle_count_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("count_no", ""), _negated=True),
                            ("count_no", django.db.models.functions.text.Trim("count_no")),
                        ),
                        name="ck_warehouse_cycle_count_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["OPENING", "CYCLE", "AD_HOC"])),
                        name="ck_warehouse_cycle_count_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["OPEN", "SUBMITTED", "APPROVED", "REJECTED", "CANCELLED"])
                        ),
                        name="ck_warehouse_cycle_count_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("scope_material_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_warehouse_cycle_count_scope_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["SUBMITTED", "APPROVED", "REJECTED"]), _negated=True),
                            ("submitted_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_warehouse_cycle_count_submitted_at",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED"]),
                                ("approved_at__isnull", False),
                                ("approved_by__isnull", False),
                                ("created_by__isnull", False),
                                models.Q(("approved_by", models.F("created_by")), _negated=True),
                            ),
                            models.Q(
                                models.Q(("status__in", ["APPROVED", "REJECTED"]), _negated=True),
                                ("approved_at__isnull", True),
                                ("approved_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_cycle_count_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["REJECTED", "CANCELLED"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_cycle_count_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_cycle_count_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ErpReconciliation",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "source_snapshot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.sourcesnapshot",
                    ),
                ),
                ("operational_as_of", models.DateTimeField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("SIGNED_OFF", "Signed off by the unit owner (DEC-102 open)"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="OPEN",
                        max_length=10,
                    ),
                ),
                ("control_totals", models.JSONField(blank=True, default=list)),
                (
                    "signed_off_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("signed_off_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "integration_reconciliation",
                "indexes": [
                    models.Index(fields=["source_snapshot", "status"], name="ix_irecn_snapshot"),
                    models.Index(fields=["signed_off_by"], name="ix_irecn_signed_off_by"),
                    models.Index(fields=["created_by"], name="ix_irecn_created_by"),
                    models.Index(fields=["updated_by"], name="ix_irecn_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "SIGNED_OFF", "CANCELLED"])),
                        name="ck_integration_reconciliation_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("control_totals"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_integration_reconciliation_totals_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "SIGNED_OFF"),
                                ("created_by__isnull", False),
                                ("signed_off_at__isnull", False),
                                ("signed_off_by__isnull", False),
                                models.Q(("signed_off_by", models.F("created_by")), _negated=True),
                            ),
                            models.Q(
                                models.Q(("status", "SIGNED_OFF"), _negated=True),
                                ("signed_off_at__isnull", True),
                                ("signed_off_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_integration_reconciliation_signed_off_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "CANCELLED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("cancel_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_integration_reconciliation_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_integration_reconciliation_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="GapCase",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("gap_no", models.CharField(max_length=32)),
                (
                    "serial",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                (
                    "separation_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.separationline",
                    ),
                ),
                ("qty_original", models.DecimalField(decimal_places=6, max_digits=24)),
                ("qty_open", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("REFERRED_TO_SUPPLY", "Referred to supply"),
                            ("SUPPLY_ANNOUNCED", "Supply announced a delivery (never closes, WH-04)"),
                            ("CLOSED", "Closed (qty_open = 0 by warehouse receipts)"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="OPEN",
                        max_length=20,
                    ),
                ),
                (
                    "raised_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "closed_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("close_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "warehouse_gap_case",
                "indexes": [
                    models.Index(fields=["serial"], name="ix_whgap_serial"),
                    models.Index(fields=["material", "state"], name="ix_whgap_material_state"),
                    models.Index(fields=["separation_line"], name="ix_whgap_separation_line"),
                    models.Index(fields=["uom"], name="ix_whgap_uom"),
                    models.Index(fields=["raised_by"], name="ix_whgap_raised_by"),
                    models.Index(fields=["closed_by"], name="ix_whgap_closed_by"),
                    models.Index(fields=["created_by"], name="ix_whgap_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whgap_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("gap_no",), name="uq_warehouse_gap_case_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("gap_no", ""), _negated=True),
                            ("gap_no", django.db.models.functions.text.Trim("gap_no")),
                        ),
                        name="ck_warehouse_gap_case_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty_original__gt", 0)),
                        name="ck_warehouse_gap_case_qty_original_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty_open__gte", 0)), name="ck_warehouse_gap_case_qty_open_nonneg"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty_open__lte", models.F("qty_original"))),
                        name="ck_warehouse_gap_case_open_le_original",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                ["OPEN", "REFERRED_TO_SUPPLY", "SUPPLY_ANNOUNCED", "CLOSED", "CANCELLED"],
                            )
                        ),
                        name="ck_warehouse_gap_case_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "CLOSED"), _negated=True), ("qty_open", 0), _connector="OR"
                        ),
                        name="ck_warehouse_gap_case_closed_zero",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["CLOSED", "CANCELLED"]),
                                ("closed_at__isnull", False),
                                ("closed_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state__in", ["CLOSED", "CANCELLED"]), _negated=True),
                                ("closed_at__isnull", True),
                                ("closed_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_gap_case_closed_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "CANCELLED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("close_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_gap_case_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_gap_case_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialReceipt",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("receipt_no", models.CharField(max_length=32)),
                (
                    "supply_order",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.supplyorder",
                    ),
                ),
                ("external_ref", models.CharField(blank=True, max_length=64, null=True)),
                ("received_at", models.DateTimeField()),
                ("note", models.CharField(blank=True, db_default="", max_length=500)),
                (
                    "posted_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("posted_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "warehouse_receipt",
                "indexes": [
                    models.Index(fields=["supply_order"], name="ix_whrcp_supply_order"),
                    models.Index(fields=["received_at"], name="ix_whrcp_received_at"),
                    models.Index(fields=["posted_by"], name="ix_whrcp_posted_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("receipt_no",), name="uq_warehouse_receipt_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("receipt_no", ""), _negated=True),
                            ("receipt_no", django.db.models.functions.text.Trim("receipt_no")),
                        ),
                        name="ck_warehouse_receipt_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("external_ref__isnull", True),
                            models.Q(
                                models.Q(("external_ref", ""), _negated=True),
                                ("external_ref", django.db.models.functions.text.Trim("external_ref")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_receipt_external_ref",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ReconciliationFinding",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "reconciliation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.erpreconciliation",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                ("entity_reference", models.CharField(max_length=200)),
                ("erp_value", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                (
                    "operational_value",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                (
                    "uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                ("difference", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("OPEN", "Open"), ("DECIDED", "Decided")], db_default="OPEN", max_length=8
                    ),
                ),
                (
                    "resolution_type",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("EXPLAINED", "Explained"),
                            ("COUNT_REQUESTED", "Count requested"),
                            ("ERP_ADJUSTMENT_REQUESTED", "ERP adjustment requested (work task, C-218)"),
                            ("OPERATIONAL_CORRECTION_REQUESTED", "Operational correction requested"),
                            ("DUPLICATE_SOURCE_ROW", "Duplicate source row"),
                        ],
                        max_length=32,
                        null=True,
                    ),
                ),
                (
                    "evidence_document",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.document",
                    ),
                ),
                (
                    "task",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.worktask",
                    ),
                ),
                (
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("note", models.CharField(blank=True, db_default="", max_length=1000)),
            ],
            options={
                "db_table": "integration_reconciliation_finding",
                "indexes": [
                    models.Index(fields=["reconciliation", "status"], name="ix_irfnd_reconciliation"),
                    models.Index(fields=["material"], name="ix_irfnd_material"),
                    models.Index(fields=["uom"], name="ix_irfnd_uom"),
                    models.Index(fields=["evidence_document"], name="ix_irfnd_document"),
                    models.Index(fields=["task"], name="ix_irfnd_task"),
                    models.Index(fields=["decided_by"], name="ix_irfnd_decided_by"),
                    models.Index(fields=["created_by"], name="ix_irfnd_created_by"),
                    models.Index(fields=["updated_by"], name="ix_irfnd_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("entity_reference", ""), _negated=True),
                            ("entity_reference", django.db.models.functions.text.Trim("entity_reference")),
                        ),
                        name="ck_integration_finding_entity_reference",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "DECIDED"])),
                        name="ck_integration_reconciliation_finding_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("resolution_type__isnull", True),
                            (
                                "resolution_type__in",
                                [
                                    "EXPLAINED",
                                    "COUNT_REQUESTED",
                                    "ERP_ADJUSTMENT_REQUESTED",
                                    "OPERATIONAL_CORRECTION_REQUESTED",
                                    "DUPLICATE_SOURCE_ROW",
                                ],
                            ),
                            _connector="OR",
                        ),
                        name="ck_integration_finding_resolution_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("difference__isnull", True),
                            ("erp_value__isnull", True),
                            ("operational_value__isnull", True),
                            (
                                "difference",
                                django.db.models.expressions.CombinedExpression(
                                    models.F("erp_value"), "-", models.F("operational_value")
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_integration_finding_difference",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "DECIDED"),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("resolution_type__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("note"), 3
                                ),
                            ),
                            models.Q(
                                ("status", "OPEN"),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                                ("resolution_type__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_integration_finding_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("resolution_type", "ERP_ADJUSTMENT_REQUESTED"), _negated=True),
                            ("task__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_integration_finding_erp_adjustment_task",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_integration_reconciliation_finding_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RequirementRun",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "program_version",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.programversion",
                    ),
                ),
                (
                    "source_snapshot",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.sourcesnapshot",
                    ),
                ),
                ("computed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "computed_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("demand_as_of", models.DateTimeField()),
                ("stock_as_of", models.DateTimeField()),
                ("snapshot_as_of", models.DateTimeField(blank=True, null=True)),
                ("rule_version", models.CharField(max_length=64)),
                ("uncovered", models.JSONField(blank=True, default=list)),
            ],
            options={
                "db_table": "supply_requirement_run",
                "indexes": [
                    models.Index(fields=["program_version", "computed_at"], name="ix_sprun_version"),
                    models.Index(fields=["source_snapshot"], name="ix_sprun_snapshot"),
                    models.Index(fields=["computed_by"], name="ix_sprun_computed_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("rule_version", ""), _negated=True),
                            ("rule_version", django.db.models.functions.text.Trim("rule_version")),
                        ),
                        name="ck_supply_requirement_run_rule",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("uncovered"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_supply_requirement_run_uncovered",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("source_snapshot__isnull", True),
                            ("snapshot_as_of__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_supply_requirement_run_snapshot_as_of",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="PurchaseRequisition",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("requisition_no", models.CharField(max_length=32)),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                ("qty", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                ("need_by_date", models.DateField(blank=True, null=True)),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("GAP", "From a GAP case"),
                            ("REQUIREMENT_RUN", "From a requirement run"),
                            ("MANUAL", "Manual"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "gap_case",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.gapcase",
                    ),
                ),
                (
                    "requirement_run",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.requirementrun",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (DEC-104 open)"),
                            ("REJECTED", "Rejected"),
                            ("CANCELLED", "Cancelled"),
                            ("ORDERED", "Linked to a supply order"),
                        ],
                        db_default="SUBMITTED",
                        max_length=10,
                    ),
                ),
                (
                    "requested_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "approved_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "supply_purchase_requisition",
                "indexes": [
                    models.Index(fields=["material", "status"], name="ix_spreq_material"),
                    models.Index(fields=["uom"], name="ix_spreq_uom"),
                    models.Index(fields=["gap_case"], name="ix_spreq_gap"),
                    models.Index(fields=["requirement_run"], name="ix_spreq_run"),
                    models.Index(fields=["requested_by"], name="ix_spreq_requested_by"),
                    models.Index(fields=["approved_by"], name="ix_spreq_approved_by"),
                    models.Index(fields=["created_by"], name="ix_spreq_created_by"),
                    models.Index(fields=["updated_by"], name="ix_spreq_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("requisition_no",), name="uq_supply_purchase_requisition_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("requisition_no", ""), _negated=True),
                            ("requisition_no", django.db.models.functions.text.Trim("requisition_no")),
                        ),
                        name="ck_supply_requisition_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_supply_purchase_requisition_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("origin__in", ["GAP", "REQUIREMENT_RUN", "MANUAL"])),
                        name="ck_supply_purchase_requisition_origin",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["SUBMITTED", "APPROVED", "REJECTED", "CANCELLED", "ORDERED"])
                        ),
                        name="ck_supply_purchase_requisition_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("origin", "GAP"),
                                ("gap_case__isnull", False),
                                ("requirement_run__isnull", True),
                            ),
                            models.Q(
                                ("origin", "REQUIREMENT_RUN"),
                                ("gap_case__isnull", True),
                                ("requirement_run__isnull", False),
                            ),
                            models.Q(
                                ("origin", "MANUAL"),
                                ("gap_case__isnull", True),
                                ("requirement_run__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_supply_requisition_origin_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "ORDERED"]),
                                ("approved_at__isnull", False),
                                ("approved_by__isnull", False),
                                models.Q(("approved_by", models.F("requested_by")), _negated=True),
                            ),
                            models.Q(
                                ("status", "SUBMITTED"),
                                ("approved_at__isnull", True),
                                ("approved_by__isnull", True),
                            ),
                            ("status", "CANCELLED"),
                            _connector="OR",
                        ),
                        name="ck_supply_requisition_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["REJECTED", "CANCELLED"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_supply_requisition_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_supply_purchase_requisition_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RequirementRow",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "run",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.requirementrun",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                ("required_grade_text", models.CharField(blank=True, max_length=64, null=True)),
                ("gross_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("forecast_consumed_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("eligible_stock_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("reserved_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("open_supply_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("net_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "coverage",
                    models.CharField(
                        choices=[
                            ("COMPLETE", "Complete"),
                            ("PARTIAL_BOM", "Some demand has no released BOM"),
                            ("NO_BOM", "No BOM"),
                            ("UOM_MISSING", "Unit conversion missing"),
                        ],
                        max_length=12,
                    ),
                ),
                ("problems", models.JSONField(blank=True, default=list)),
            ],
            options={
                "db_table": "supply_requirement_row",
                "indexes": [
                    models.Index(fields=["material"], name="ix_sprow_material"),
                    models.Index(fields=["uom"], name="ix_sprow_uom"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("run", "material", "uom", "required_grade_text"),
                        name="uq_supply_requirement_row_key",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("gross_qty__gte", 0)),
                        name="ck_supply_requirement_row_gross_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("forecast_consumed_qty__gte", 0)),
                        name="ck_supply_requirement_row_forecast_consumed_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("eligible_stock_qty__gte", 0)),
                        name="ck_supply_requirement_row_eligible_stock_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("reserved_qty__gte", 0)),
                        name="ck_supply_requirement_row_reserved_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("open_supply_qty__gte", 0)),
                        name="ck_supply_requirement_row_open_supply_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("net_qty__gte", 0)),
                        name="ck_supply_requirement_row_net_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("required_grade_text__isnull", True),
                            models.Q(
                                models.Q(("required_grade_text", ""), _negated=True),
                                (
                                    "required_grade_text",
                                    django.db.models.functions.text.Trim("required_grade_text"),
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_supply_requirement_row_grade_text",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("coverage__in", ["COMPLETE", "PARTIAL_BOM", "NO_BOM", "UOM_MISSING"])
                        ),
                        name="ck_supply_requirement_row_coverage",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("problems"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_supply_requirement_row_problems",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SupplyOrderLine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "supply_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.supplyorder",
                    ),
                ),
                ("line_no", models.IntegerField()),
                (
                    "purchase_requisition",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.purchaserequisition",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                ("ordered_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "announced_qty",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
            ],
            options={
                "db_table": "supply_order_line",
                "indexes": [
                    models.Index(fields=["purchase_requisition"], name="ix_spoln_requisition"),
                    models.Index(fields=["material"], name="ix_spoln_material"),
                    models.Index(fields=["uom"], name="ix_spoln_uom"),
                    models.Index(fields=["created_by"], name="ix_spoln_created_by"),
                    models.Index(fields=["updated_by"], name="ix_spoln_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("supply_order", "line_no"), name="uq_supply_order_line_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_no__gte", 1)), name="ck_supply_order_line_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("ordered_qty__gt", 0)),
                        name="ck_supply_order_line_ordered_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("announced_qty__isnull", True), ("announced_qty__gte", 0), _connector="OR"
                        ),
                        name="ck_supply_order_line_announced_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_supply_order_line_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="EtaRevision",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "supply_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.supplyorder",
                    ),
                ),
                (
                    "supply_order_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.supplyorderline",
                    ),
                ),
                ("seq", models.IntegerField()),
                ("eta", models.DateField()),
                (
                    "basis",
                    models.CharField(
                        choices=[
                            ("SUPPLIER_CONFIRMED", "Confirmed by the supplier"),
                            ("SUPPLY_ESTIMATE", "Estimate of Supply"),
                        ],
                        max_length=20,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                (
                    "supersedes",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.etarevision",
                    ),
                ),
                (
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "supply_eta_revision",
                "indexes": [
                    models.Index(fields=["supply_order_line"], name="ix_speta_line"),
                    models.Index(fields=["supersedes"], name="ix_speta_supersedes"),
                    models.Index(fields=["recorded_by"], name="ix_speta_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("supply_order", "supply_order_line", "seq"),
                        name="uq_supply_eta_revision_seq",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("seq__gte", 1)), name="ck_supply_eta_revision_seq_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("basis__in", ["SUPPLIER_CONFIRMED", "SUPPLY_ESTIMATE"])),
                        name="ck_supply_eta_revision_basis",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_supply_eta_revision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("seq", 1), ("supersedes__isnull", True)),
                            models.Q(("seq__gt", 1), ("supersedes__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_supply_eta_revision_supersedes",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialLot",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                ("lot_no", models.CharField(max_length=64)),
                (
                    "lot_kind",
                    models.CharField(
                        choices=[
                            ("LOT", "Lot / batch"),
                            ("ROLL", "Roll (own measured quantity, never a unit factor, C-228)"),
                            ("REMNANT", "Remnant of a parent lot (DEC-105 open)"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "parent_lot",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materiallot",
                    ),
                ),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "quality_status",
                    models.CharField(
                        choices=[
                            ("QUARANTINE", "Incoming quarantine"),
                            ("RELEASED", "Released by QA"),
                            ("ON_HOLD", "Quality hold"),
                            ("REJECTED", "Rejected by QA"),
                        ],
                        max_length=10,
                    ),
                ),
                ("grade_text", models.CharField(blank=True, max_length=64, null=True)),
                ("expiry_date", models.DateField(blank=True, null=True)),
                (
                    "owner_kind",
                    models.CharField(
                        choices=[
                            ("COMPANY", "Company stock"),
                            ("CUSTOMER_SUPPLIED", "Customer-supplied (only for that customer, DEC-096 open)"),
                        ],
                        db_default="COMPANY",
                        max_length=20,
                    ),
                ),
                (
                    "owner_customer",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customer",
                    ),
                ),
                ("nominal_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("usable_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("physical_tag", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "receipt",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialreceipt",
                    ),
                ),
                (
                    "supply_order_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.supplyorderline",
                    ),
                ),
            ],
            options={
                "db_table": "warehouse_material_lot",
                "indexes": [
                    models.Index(fields=["material", "quality_status"], name="ix_whlot_material_status"),
                    models.Index(fields=["parent_lot"], name="ix_whlot_parent"),
                    models.Index(fields=["uom"], name="ix_whlot_uom"),
                    models.Index(fields=["owner_customer"], name="ix_whlot_owner_customer"),
                    models.Index(fields=["receipt"], name="ix_whlot_receipt"),
                    models.Index(fields=["supply_order_line"], name="ix_whlot_supply_order_line"),
                    models.Index(fields=["expiry_date"], name="ix_whlot_expiry"),
                    models.Index(fields=["created_by"], name="ix_whlot_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whlot_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("material", "lot_no", "lot_kind"), name="uq_warehouse_material_lot_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("lot_no", ""), _negated=True),
                            ("lot_no", django.db.models.functions.text.Trim("lot_no")),
                        ),
                        name="ck_warehouse_material_lot_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("lot_kind__in", ["LOT", "ROLL", "REMNANT"])),
                        name="ck_warehouse_material_lot_lot_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("quality_status__in", ["QUARANTINE", "RELEASED", "ON_HOLD", "REJECTED"])
                        ),
                        name="ck_warehouse_material_lot_quality_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("owner_kind__in", ["COMPANY", "CUSTOMER_SUPPLIED"])),
                        name="ck_warehouse_material_lot_owner_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("owner_kind", "CUSTOMER_SUPPLIED"), ("owner_customer__isnull", False)),
                            models.Q(("owner_kind", "COMPANY"), ("owner_customer__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_warehouse_material_lot_owner_customer",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("lot_kind", "REMNANT"), ("parent_lot__isnull", False)),
                            models.Q(
                                models.Q(("lot_kind", "REMNANT"), _negated=True), ("parent_lot__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_material_lot_remnant_parent",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("parent_lot", models.F("id")), _negated=True),
                        name="ck_warehouse_material_lot_not_own_parent",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("grade_text__isnull", True),
                            models.Q(
                                models.Q(("grade_text", ""), _negated=True),
                                ("grade_text", django.db.models.functions.text.Trim("grade_text")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_material_lot_grade_text",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("physical_tag__isnull", True),
                            models.Q(
                                models.Q(("physical_tag", ""), _negated=True),
                                ("physical_tag", django.db.models.functions.text.Trim("physical_tag")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_material_lot_physical_tag",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("nominal_qty__isnull", True), ("nominal_qty__gte", 0), _connector="OR"
                        ),
                        name="ck_warehouse_material_lot_nominal_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("usable_qty__isnull", True), ("usable_qty__gte", 0), _connector="OR"
                        ),
                        name="ck_warehouse_material_lot_usable_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("supply_order_line__isnull", True), ("receipt__isnull", False), _connector="OR"
                        ),
                        name="ck_warehouse_material_lot_order_line_needs_receipt",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_material_lot_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityHold",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "lot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materiallot",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("INCOMING_QUARANTINE", "Incoming quarantine (DEC-099 open)"),
                            ("QUALITY_HOLD", "Quality hold"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("ACTIVE", "Active"),
                            ("RELEASED", "Released by QA"),
                            ("LOT_REJECTED", "Lot rejected by QA"),
                        ],
                        db_default="ACTIVE",
                        max_length=12,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                (
                    "applied_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("applied_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "released_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                ("release_note", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "warehouse_quality_hold",
                "indexes": [
                    models.Index(fields=["lot", "status"], name="ix_whhold_lot_status"),
                    models.Index(fields=["applied_by"], name="ix_whhold_applied_by"),
                    models.Index(fields=["released_by"], name="ix_whhold_released_by"),
                    models.Index(fields=["created_by"], name="ix_whhold_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whhold_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status", "ACTIVE")),
                        fields=("lot", "kind"),
                        name="uq_warehouse_quality_hold_one_active",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["INCOMING_QUARANTINE", "QUALITY_HOLD"])),
                        name="ck_warehouse_quality_hold_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "RELEASED", "LOT_REJECTED"])),
                        name="ck_warehouse_quality_hold_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_warehouse_quality_hold_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "ACTIVE"),
                                ("released_at__isnull", True),
                                ("released_by__isnull", True),
                            ),
                            models.Q(
                                models.Q(("status", "ACTIVE"), _negated=True),
                                ("released_at__isnull", False),
                                ("released_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("release_note"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_quality_hold_released_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_quality_hold_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CycleCountLine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "cycle_count",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.cyclecount",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                (
                    "lot",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materiallot",
                    ),
                ),
                (
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouselocation",
                    ),
                ),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                ("counted_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("expected_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("variance_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                (
                    "counted_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("counted_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "warehouse_cycle_count_line",
                "indexes": [
                    models.Index(fields=["material"], name="ix_whcln_material"),
                    models.Index(fields=["lot"], name="ix_whcln_lot"),
                    models.Index(fields=["location"], name="ix_whcln_location"),
                    models.Index(fields=["uom"], name="ix_whcln_uom"),
                    models.Index(fields=["counted_by"], name="ix_whcln_counted_by"),
                    models.Index(fields=["created_by"], name="ix_whcln_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whcln_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("cycle_count", "material", "lot", "location"),
                        name="uq_warehouse_cycle_count_line_key",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("counted_qty__gte", 0)),
                        name="ck_warehouse_cycle_count_line_counted_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("expected_qty__isnull", True), ("expected_qty__gte", 0), _connector="OR"
                        ),
                        name="ck_warehouse_cycle_count_line_expected_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("expected_qty__isnull", True), ("variance_qty__isnull", True)),
                            models.Q(
                                ("expected_qty__isnull", False),
                                (
                                    "variance_qty",
                                    django.db.models.expressions.CombinedExpression(
                                        models.F("counted_qty"), "-", models.F("expected_qty")
                                    ),
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_cycle_count_line_variance",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_cycle_count_line_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LotBalance",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "lot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materiallot",
                    ),
                ),
                (
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouselocation",
                    ),
                ),
                ("on_hand_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("reserved_qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "warehouse_lot_balance",
                "indexes": [models.Index(fields=["location"], name="ix_whbal_location")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("lot", "location"), name="uq_warehouse_lot_balance_lot_location"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("on_hand_qty__gte", 0)),
                        name="ck_warehouse_lot_balance_on_hand_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("reserved_qty__gte", 0)),
                        name="ck_warehouse_lot_balance_reserved_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("reserved_qty__lte", models.F("on_hand_qty"))),
                        name="ck_warehouse_lot_balance_reserved_covered",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_lot_balance_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialReservation",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "separation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.separation",
                    ),
                ),
                (
                    "separation_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.separationline",
                    ),
                ),
                (
                    "serial",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                (
                    "lot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materiallot",
                    ),
                ),
                (
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouselocation",
                    ),
                ),
                ("qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("issued_qty", models.DecimalField(db_default=0, decimal_places=6, max_digits=24)),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("RESERVED", "Reserved (counts in reserved_qty)"),
                            ("PARTIALLY_ISSUED", "Partially issued (the rest counts in reserved_qty)"),
                            ("ISSUED", "Fully issued"),
                            ("RELEASED", "Released before any issue"),
                            ("CLOSED", "Closed after a partial issue (the rest released)"),
                        ],
                        db_default="RESERVED",
                        max_length=16,
                    ),
                ),
                (
                    "reserved_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("reserved_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("suspended_at", models.DateTimeField(blank=True, null=True)),
                (
                    "suspended_by_hold",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityhold",
                    ),
                ),
                (
                    "released_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                ("release_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "warehouse_reservation",
                "indexes": [
                    models.Index(fields=["lot", "location", "state"], name="ix_whres_lot_location"),
                    models.Index(fields=["separation"], name="ix_whres_separation"),
                    models.Index(fields=["separation_line", "state"], name="ix_whres_line"),
                    models.Index(fields=["serial"], name="ix_whres_serial"),
                    models.Index(fields=["material"], name="ix_whres_material"),
                    models.Index(fields=["location"], name="ix_whres_location"),
                    models.Index(fields=["uom"], name="ix_whres_uom"),
                    models.Index(fields=["suspended_by_hold"], name="ix_whres_hold"),
                    models.Index(fields=["reserved_by"], name="ix_whres_reserved_by"),
                    models.Index(fields=["released_by"], name="ix_whres_released_by"),
                    models.Index(fields=["created_by"], name="ix_whres_created_by"),
                    models.Index(fields=["updated_by"], name="ix_whres_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_warehouse_reservation_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("issued_qty__gte", 0)),
                        name="ck_warehouse_reservation_issued_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("issued_qty__lte", models.F("qty"))),
                        name="ck_warehouse_reservation_issued_le_qty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("state__in", ["RESERVED", "PARTIALLY_ISSUED", "ISSUED", "RELEASED", "CLOSED"])
                        ),
                        name="ck_warehouse_reservation_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "RESERVED"), ("issued_qty", 0)),
                            models.Q(
                                ("state", "PARTIALLY_ISSUED"),
                                ("issued_qty__gt", 0),
                                ("issued_qty__lt", models.F("qty")),
                            ),
                            models.Q(("state", "ISSUED"), ("issued_qty", models.F("qty"))),
                            models.Q(("state", "RELEASED"), ("issued_qty", 0)),
                            models.Q(
                                ("state", "CLOSED"),
                                ("issued_qty__gt", 0),
                                ("issued_qty__lt", models.F("qty")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_reservation_state_issued",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["RELEASED", "CLOSED"]),
                                ("released_at__isnull", False),
                                ("released_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("release_reason"), 3
                                ),
                            ),
                            models.Q(
                                models.Q(("state__in", ["RELEASED", "CLOSED"]), _negated=True),
                                ("released_at__isnull", True),
                                ("released_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_reservation_released_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("suspended_at__isnull", True), ("suspended_by_hold__isnull", True)),
                            models.Q(("suspended_at__isnull", False), ("suspended_by_hold__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_warehouse_reservation_suspended_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("suspended_at__isnull", True),
                            ("state__in", ["RESERVED", "PARTIALLY_ISSUED"]),
                            _connector="OR",
                        ),
                        name="ck_warehouse_reservation_suspended_active_only",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_warehouse_reservation_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="StockLedgerEntry",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("transaction_id", models.UUIDField()),
                ("idempotency_key", models.UUIDField(blank=True, null=True)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("OPENING", "Opening balance (DEC-095 open)"),
                            ("RECEIPT", "Physical receipt"),
                            ("ISSUE", "Issue to production out of a reservation"),
                            ("RETURN", "Return from production"),
                            ("MOVE", "Move between locations"),
                            ("COUNT_ADJUSTMENT_IN", "Approved count variance (+)"),
                            ("COUNT_ADJUSTMENT_OUT", "Approved count variance (-)"),
                            (
                                "REMNANT_SPLIT",
                                "Remnant split: out of the parent / into the remnant (DEC-105 open)",
                            ),
                            ("REVERSAL", "Reversal of one earlier entry"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
                (
                    "lot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materiallot",
                    ),
                ),
                ("qty", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "from_location",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouselocation",
                    ),
                ),
                (
                    "to_location",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.warehouselocation",
                    ),
                ),
                (
                    "serial",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "separation",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.separation",
                    ),
                ),
                (
                    "reservation",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialreservation",
                    ),
                ),
                (
                    "receipt",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialreceipt",
                    ),
                ),
                (
                    "cycle_count",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.cyclecount",
                    ),
                ),
                (
                    "source_snapshot",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.sourcesnapshot",
                    ),
                ),
                ("external_ref", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "reverses_entry",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stockledgerentry",
                    ),
                ),
                ("reason", models.CharField(blank=True, db_default="", max_length=500)),
                ("occurred_at", models.DateTimeField()),
                (
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "warehouse_stock_ledger",
                "indexes": [
                    models.Index(fields=["lot", "occurred_at"], name="ix_whled_lot"),
                    models.Index(fields=["material", "occurred_at"], name="ix_whled_material"),
                    models.Index(fields=["serial"], name="ix_whled_serial"),
                    models.Index(fields=["transaction_id"], name="ix_whled_transaction"),
                    models.Index(fields=["uom"], name="ix_whled_uom"),
                    models.Index(fields=["from_location"], name="ix_whled_from"),
                    models.Index(fields=["to_location"], name="ix_whled_to"),
                    models.Index(fields=["separation"], name="ix_whled_separation"),
                    models.Index(fields=["reservation"], name="ix_whled_reservation"),
                    models.Index(fields=["receipt"], name="ix_whled_receipt"),
                    models.Index(fields=["cycle_count"], name="ix_whled_cycle_count"),
                    models.Index(fields=["source_snapshot"], name="ix_whled_snapshot"),
                    models.Index(fields=["recorded_by"], name="ix_whled_recorded_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_warehouse_stock_ledger_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "OPENING",
                                    "RECEIPT",
                                    "ISSUE",
                                    "RETURN",
                                    "MOVE",
                                    "COUNT_ADJUSTMENT_IN",
                                    "COUNT_ADJUSTMENT_OUT",
                                    "REMNANT_SPLIT",
                                    "REVERSAL",
                                ],
                            )
                        ),
                        name="ck_warehouse_stock_ledger_kind",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("reverses_entry__isnull", False)),
                        fields=("reverses_entry",),
                        name="uq_warehouse_stock_ledger_one_reversal",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("from_location", models.F("to_location")), _negated=True),
                        name="ck_warehouse_stock_ledger_from_ne_to",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind", "OPENING"),
                                ("from_location__isnull", True),
                                ("to_location__isnull", False),
                                models.Q(
                                    ("cycle_count__isnull", False),
                                    ("source_snapshot__isnull", False),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind", "RECEIPT"),
                                ("from_location__isnull", True),
                                ("to_location__isnull", False),
                                ("receipt__isnull", False),
                            ),
                            models.Q(
                                ("kind", "ISSUE"),
                                ("from_location__isnull", False),
                                ("to_location__isnull", True),
                                ("reservation__isnull", False),
                                ("serial__isnull", False),
                            ),
                            models.Q(
                                ("kind", "RETURN"),
                                ("from_location__isnull", True),
                                ("to_location__isnull", False),
                            ),
                            models.Q(
                                ("kind", "MOVE"),
                                ("from_location__isnull", False),
                                ("to_location__isnull", False),
                            ),
                            models.Q(
                                ("kind", "COUNT_ADJUSTMENT_IN"),
                                ("from_location__isnull", True),
                                ("to_location__isnull", False),
                                ("cycle_count__isnull", False),
                            ),
                            models.Q(
                                ("kind", "COUNT_ADJUSTMENT_OUT"),
                                ("from_location__isnull", False),
                                ("to_location__isnull", True),
                                ("cycle_count__isnull", False),
                            ),
                            models.Q(
                                ("kind", "REMNANT_SPLIT"),
                                models.Q(
                                    models.Q(("from_location__isnull", True), ("to_location__isnull", False)),
                                    models.Q(("from_location__isnull", False), ("to_location__isnull", True)),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind", "REVERSAL"),
                                ("reverses_entry__isnull", False),
                                models.Q(
                                    models.Q(("from_location__isnull", True), ("to_location__isnull", False)),
                                    models.Q(("from_location__isnull", False), ("to_location__isnull", True)),
                                    models.Q(
                                        ("from_location__isnull", False), ("to_location__isnull", False)
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_stock_ledger_kind_shape",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("kind", "REVERSAL"), ("reverses_entry__isnull", True), _connector="OR"
                        ),
                        name="ck_warehouse_stock_ledger_reverses_only_reversal",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind__in", ["MOVE", "REVERSAL", "REMNANT_SPLIT"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_stock_ledger_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("external_ref__isnull", True),
                            models.Q(
                                models.Q(("external_ref", ""), _negated=True),
                                ("external_ref", django.db.models.functions.text.Trim("external_ref")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_warehouse_stock_ledger_external_ref",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="GapReceiptAllocation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "gap_case",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.gapcase",
                    ),
                ),
                (
                    "receipt",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialreceipt",
                    ),
                ),
                (
                    "receipt_entry",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stockledgerentry",
                    ),
                ),
                ("qty", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "allocated_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("allocated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "warehouse_gap_receipt_allocation",
                "indexes": [
                    models.Index(fields=["receipt"], name="ix_whgal_receipt"),
                    models.Index(fields=["receipt_entry"], name="ix_whgal_entry"),
                    models.Index(fields=["allocated_by"], name="ix_whgal_allocated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("gap_case", "receipt_entry"), name="uq_warehouse_gap_allocation_entry"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_warehouse_gap_receipt_allocation_qty_pos"
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="importprofile",
            name="current_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.importprofilerevision",
            ),
        ),
        migrations.AddIndex(
            model_name="importprofile",
            index=models.Index(fields=["current_revision"], name="ix_iiprf_current_revision"),
        ),
        migrations.AddConstraint(
            model_name="importprofile",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "ACTIVE"), _negated=True),
                    ("current_revision__isnull", False),
                    _connector="OR",
                ),
                name="ck_integration_import_profile_active_has_revision",
            ),
        ),
    ]
