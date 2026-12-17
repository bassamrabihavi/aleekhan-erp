"""PHASE_04 / 04.2: BOM, OPC, time study and production-sheet tables (Engineering) and the minimal material
master (Warehouse / master data) - generated from ``platform_core/engineering/bom_models.py``, ``opc_models.py``,
``time_models.py``, ``sheet_models.py`` and ``platform_core/material/models.py``.

26 tables, every PK / FK (PROTECT) / UNIQUE / partial UNIQUE (incl. NULLS NOT DISTINCT) / deferrable UNIQUE /
CHECK / index named in the models (DATA_TABLE.md "PHASE_04 / 04.1 additions", ERD.md section 9; decision
recommendations DEC-011 (a), DEC-031 (a), DEC-076 (a), DEC-078, DEC-079, DEC-080, all OPEN and reversible).
Triggers and the FK renaming follow in 0040; the non-sensitive seed (seven handoff role codes, two disabled
read-only sources) in 0041. Nothing real is seeded: no unit, material, colour, waste value, template, route,
policy or time. No PHASE_04 permission or role (DEC-074 OPEN).

Reverse: drops the tables (the 0041 reverse refuses first while any PHASE_04 row exists).
"""

import uuid

import django.db.models.constraints
import django.db.models.deletion
import django.db.models.expressions
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0038_dec073_dxf_run_retry"),
    ]

    operations = [
        migrations.CreateModel(
            name="BomImport",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("source_sha256", models.CharField(max_length=64)),
                ("layout_version", models.CharField(max_length=32)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("STAGED", "Staged"),
                            ("VALIDATED", "Validated (dry run)"),
                            ("APPLIED", "Applied as a DRAFT BOM revision"),
                            ("FAILED", "Failed"),
                        ],
                        db_default="STAGED",
                        max_length=10,
                    ),
                ),
                ("rows_total", models.IntegerField(db_default=0)),
                ("rows_mapped", models.IntegerField(db_default=0)),
                ("rows_unmapped", models.IntegerField(db_default=0)),
                ("conflicts", models.IntegerField(db_default=0)),
                ("unmapped_cells", models.JSONField(default=list)),
                (
                    "failure_code",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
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
                    "document_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.documentrevision",
                    ),
                ),
                (
                    "import_batch",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.importbatch",
                    ),
                ),
                (
                    "target_style_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stylerevision",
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
            ],
            options={
                "db_table": "engineering_bom_import",
            },
        ),
        migrations.CreateModel(
            name="BomRevision",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("bom_no", models.CharField(max_length=32)),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("MANUAL", "Entered in the platform"),
                            (
                                "COPY",
                                "Copied from another BOM revision (product base, DEC-078)",
                            ),
                            (
                                "LEGACY_IMPORT",
                                "Applied legacy import (DEC-031 column map)",
                            ),
                        ],
                        db_default="MANUAL",
                        max_length=16,
                    ),
                ),
                ("note", models.TextField(blank=True, db_default="")),
                (
                    "bom_import",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomimport",
                    ),
                ),
                (
                    "change_request",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.engineeringchangerequest",
                    ),
                ),
                (
                    "copied_from_bom_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomrevision",
                    ),
                ),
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
                (
                    "output_uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                (
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomrevision",
                    ),
                ),
                (
                    "style_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stylerevision",
                    ),
                ),
                (
                    "submitted_by",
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
            ],
            options={
                "db_table": "engineering_bom_revision",
            },
        ),
        migrations.AddField(
            model_name="bomimport",
            name="applied_bom_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.bomrevision",
            ),
        ),
        migrations.CreateModel(
            name="Colour",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("label_fa", models.CharField(max_length=100)),
                ("label_folded", models.CharField(max_length=100)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
                ("legacy_texts", models.JSONField(default=list)),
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
            ],
            options={
                "db_table": "engineering_colour",
            },
        ),
        migrations.CreateModel(
            name="Finish",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("label_fa", models.CharField(max_length=100)),
                ("label_folded", models.CharField(max_length=100)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
                ("legacy_texts", models.JSONField(default=list)),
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
            ],
            options={
                "db_table": "engineering_finish",
            },
        ),
        migrations.CreateModel(
            name="MaterialItem",
            fields=[
                (
                    "provenance_kind",
                    models.CharField(
                        choices=[
                            ("SYS", "Created in the platform"),
                            ("IMP", "Applied from an import batch"),
                            ("LEG", "Read-only legacy evidence (historical)"),
                            ("EXT", "External reference only"),
                        ],
                        db_default="SYS",
                        max_length=8,
                    ),
                ),
                (
                    "source_sheet",
                    models.CharField(blank=True, db_default="", max_length=100),
                ),
                (
                    "source_cell_ref",
                    models.CharField(blank=True, db_default="", max_length=32),
                ),
                ("source_raw_value", models.TextField(blank=True, null=True)),
                ("source_formula", models.TextField(blank=True, null=True)),
                (
                    "transform_rule_version",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "code_namespace",
                    models.CharField(db_default="rahkaran_item", max_length=32),
                ),
                ("code", models.CharField(max_length=32)),
                ("canonical_name_fa", models.CharField(max_length=200)),
                (
                    "material_kind",
                    models.CharField(
                        choices=[
                            ("LEATHER", "Leather"),
                            ("LINING", "Lining"),
                            ("HARDWARE", "Hardware"),
                            ("ADHESIVE", "Adhesive"),
                            ("THREAD", "Thread"),
                            ("PACKAGING", "Packaging"),
                            ("OTHER", "Other"),
                        ],
                        max_length=12,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("IMPORTED_UNVERIFIED", "Imported, not verified"),
                            ("ACTIVE", "Active"),
                            (
                                "DISPUTED",
                                "Disputed (same code, different name; never merged, C-127)",
                            ),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="IMPORTED_UNVERIFIED",
                        max_length=20,
                    ),
                ),
                ("as_of", models.DateTimeField(blank=True, null=True)),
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
                    "import_batch",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.importbatch",
                    ),
                ),
                (
                    "staging_row",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stagingrow",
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
            ],
            options={
                "db_table": "material_item",
            },
        ),
        migrations.CreateModel(
            name="MaterialAlias",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("alias_text_raw", models.CharField(max_length=200)),
                ("alias_folded", models.CharField(max_length=200)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved by the steward"),
                            ("REJECTED", "Rejected"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("reason", models.TextField(blank=True, db_default="")),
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
                (
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
            ],
            options={
                "db_table": "material_alias",
            },
        ),
        migrations.CreateModel(
            name="MaterialRole",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "code",
                    models.CharField(max_length=32, primary_key=True, serialize=False),
                ),
                ("label_fa", models.CharField(max_length=60)),
                (
                    "display_prefix_fa",
                    models.CharField(blank=True, db_default="", max_length=30),
                ),
                ("sort_order", models.IntegerField(db_default=0)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
                (
                    "provenance",
                    models.CharField(
                        choices=[
                            ("SYS", "Created in the platform"),
                            (
                                "MIGRATION_SEED",
                                "Seeded by a reviewed migration (non-sensitive catalogue)",
                            ),
                            (
                                "SEED_SYNTHETIC",
                                "Synthetic dev/test data (never production)",
                            ),
                        ],
                        db_default="SYS",
                        max_length=16,
                    ),
                ),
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
            ],
            options={
                "db_table": "engineering_material_role",
            },
        ),
        migrations.CreateModel(
            name="MaterialUom",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "code",
                    models.CharField(max_length=16, primary_key=True, serialize=False),
                ),
                ("label_fa", models.CharField(max_length=60)),
                (
                    "unit_group",
                    models.CharField(
                        choices=[
                            ("COUNT", "Count (عدد / جفت)"),
                            ("LENGTH", "Length"),
                            ("AREA", "Area"),
                            ("WEIGHT", "Weight"),
                            ("VOLUME", "Volume"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
                (
                    "provenance",
                    models.CharField(
                        choices=[
                            ("SYS", "Created in the platform"),
                            (
                                "MIGRATION_SEED",
                                "Seeded by a reviewed migration (non-sensitive catalogue)",
                            ),
                            (
                                "SEED_SYNTHETIC",
                                "Synthetic dev/test data (never production)",
                            ),
                        ],
                        db_default="SYS",
                        max_length=16,
                    ),
                ),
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
            ],
            options={
                "db_table": "material_uom",
            },
        ),
        migrations.AddField(
            model_name="materialitem",
            name="base_uom",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.materialuom",
            ),
        ),
        migrations.CreateModel(
            name="BomNode",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "node_kind",
                    models.CharField(
                        choices=[
                            ("PRODUCT", "Product (root, 1 output unit)"),
                            ("ASSEMBLY", "Assembly"),
                            ("PART", "Part (cut piece)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("name_fa", models.CharField(max_length=200)),
                (
                    "qty_per_parent",
                    models.DecimalField(decimal_places=6, max_digits=18),
                ),
                ("sort_order", models.IntegerField(db_default=0)),
                ("cut_qty_per_unit", models.IntegerField(blank=True, null=True)),
                (
                    "mirror",
                    models.CharField(
                        choices=[
                            ("NONE", "No mirror"),
                            ("PAIR_LEFT_RIGHT", "Left / right pair"),
                        ],
                        db_default="NONE",
                        max_length=16,
                    ),
                ),
                (
                    "crop_direction",
                    models.CharField(blank=True, db_default="", max_length=60),
                ),
                (
                    "cut_mix_label",
                    models.CharField(blank=True, db_default="", max_length=60),
                ),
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
                    "die_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dierevision",
                    ),
                ),
                (
                    "parent_node",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomnode",
                    ),
                ),
                (
                    "pattern_dxf_artifact",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dxfartifact",
                    ),
                ),
                (
                    "skiving_plan",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.skivingplan",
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
                (
                    "bom_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomrevision",
                    ),
                ),
                (
                    "qty_uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_bom_node",
            },
        ),
        migrations.CreateModel(
            name="MaterialUomConversion",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("from_group", models.CharField(db_default="", max_length=8)),
                ("to_group", models.CharField(db_default="", max_length=8)),
                ("factor", models.DecimalField(decimal_places=12, max_digits=24)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved by the steward"),
                            ("RETIRED", "Retired (a new factor is a new row)"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
                    ),
                ),
                ("basis_note", models.TextField()),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("retired_at", models.DateTimeField(blank=True, null=True)),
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
                (
                    "from_uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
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
                (
                    "to_uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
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
            ],
            options={
                "db_table": "material_uom_conversion",
            },
        ),
        migrations.CreateModel(
            name="OpcRevision",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("opc_no", models.CharField(max_length=32)),
                ("note", models.TextField(blank=True, db_default="")),
                (
                    "change_request",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.engineeringchangerequest",
                    ),
                ),
                (
                    "copied_from_opc_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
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
                (
                    "output_uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                (
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
                (
                    "style_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stylerevision",
                    ),
                ),
                (
                    "submitted_by",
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
            ],
            options={
                "db_table": "engineering_opc_revision",
            },
        ),
        migrations.CreateModel(
            name="OpcOperation",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("seq_label", models.CharField(max_length=16)),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "op_kind",
                    models.CharField(
                        choices=[
                            ("MANUAL", "Manual (person time)"),
                            ("MACHINE", "Machine"),
                            ("WAIT", "Wait / cure (calendar time, no person)"),
                            ("QC", "Quality check"),
                            ("SETUP", "Setup (per batch)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("optional", models.BooleanField(db_default=False)),
                (
                    "alternative_group",
                    models.CharField(blank=True, db_default="", max_length=32),
                ),
                ("min_persons", models.SmallIntegerField(db_default=0)),
                ("max_persons", models.SmallIntegerField(db_default=0)),
                ("quality_gate", models.BooleanField(db_default=False)),
                (
                    "bom_node",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomnode",
                    ),
                ),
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
                    "output_uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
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
                (
                    "opc_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_opc_operation",
            },
        ),
        migrations.CreateModel(
            name="OpcDependency",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[("FINISH_START", "Finish to start (other kinds: DEC-010)")],
                        db_default="FINISH_START",
                        max_length=16,
                    ),
                ),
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
                (
                    "predecessor",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "successor",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "opc_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_opc_dependency",
            },
        ),
        migrations.CreateModel(
            name="OperationTemplate",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("operation_code", models.CharField(max_length=16)),
                (
                    "family",
                    models.CharField(
                        choices=[
                            ("BAG", "Bag"),
                            ("SHOE", "Shoe (route is a proposal, DEC-010)"),
                            ("BELT", "Belt"),
                            ("POCKET", "Pocket item"),
                        ],
                        max_length=8,
                    ),
                ),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "route_stage",
                    models.CharField(blank=True, db_default="", max_length=60),
                ),
                (
                    "op_kind",
                    models.CharField(
                        choices=[
                            ("MANUAL", "Manual (person time)"),
                            ("MACHINE", "Machine"),
                            ("WAIT", "Wait / cure (calendar time, no person)"),
                            ("QC", "Quality check"),
                            ("SETUP", "Setup (per batch)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("optional", models.BooleanField(db_default=False)),
                (
                    "provenance_tag",
                    models.CharField(
                        choices=[
                            ("LEGACY_ROUTE", "Legacy route"),
                            ("CONDITIONAL", "Conditional"),
                            ("PROPOSED", "Proposed (not approved)"),
                        ],
                        max_length=16,
                    ),
                ),
                ("legacy_aliases", models.JSONField(default=list)),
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
                (
                    "output_uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.operationtemplate",
                    ),
                ),
                (
                    "submitted_by",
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
            ],
            options={
                "db_table": "engineering_operation_template",
            },
        ),
        migrations.AddField(
            model_name="opcoperation",
            name="template",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.operationtemplate",
            ),
        ),
        migrations.CreateModel(
            name="PrintType",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("label_fa", models.CharField(max_length=100)),
                ("label_folded", models.CharField(max_length=100)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
                ("legacy_texts", models.JSONField(default=list)),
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
            ],
            options={
                "db_table": "engineering_print_type",
            },
        ),
        migrations.AddField(
            model_name="bomnode",
            name="print_type",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.printtype",
            ),
        ),
        migrations.CreateModel(
            name="ProductionSheet",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("sheet_no", models.CharField(max_length=32)),
                ("sheet_revision", models.IntegerField()),
                ("form_code", models.CharField(max_length=32)),
                ("header", models.JSONField()),
                ("material_rows", models.JSONField()),
                ("cut_rows", models.JSONField()),
                ("aggregate", models.JSONField()),
                ("content_sha256", models.CharField(max_length=64)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("ISSUED", "Issued (immutable snapshot)"),
                            ("SUPERSEDED", "Superseded by a newer issue"),
                        ],
                        db_default="ISSUED",
                        max_length=12,
                    ),
                ),
                (
                    "issued_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("superseded_at", models.DateTimeField(blank=True, null=True)),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "bom_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomrevision",
                    ),
                ),
                (
                    "issued_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "opc_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
                (
                    "pdf_document_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.documentrevision",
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
                    "serial_snapshot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serialsnapshot",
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
            ],
            options={
                "db_table": "engineering_production_sheet",
            },
        ),
        migrations.CreateModel(
            name="ResourceClass",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("SKILL", "Skill class"),
                            ("MACHINE_CLASS", "Machine class"),
                            ("TOOL_KIND", "Tool kind"),
                            ("RACK", "Rack / dryer"),
                        ],
                        max_length=16,
                    ),
                ),
                ("code", models.CharField(max_length=32)),
                ("label_fa", models.CharField(max_length=100)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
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
            ],
            options={
                "db_table": "engineering_resource_class",
            },
        ),
        migrations.CreateModel(
            name="OpcResourceRequirement",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("quantity", models.IntegerField(db_default=1)),
                ("concurrent", models.BooleanField(db_default=False)),
                (
                    "cliche_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.clicherevision",
                    ),
                ),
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
                    "die_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dierevision",
                    ),
                ),
                (
                    "jig_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.jigrevision",
                    ),
                ),
                (
                    "operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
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
                (
                    "opc_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
                (
                    "resource_class",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourceclass",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_opc_resource_requirement",
            },
        ),
        migrations.CreateModel(
            name="TimeObservation",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "observation_kind",
                    models.CharField(
                        choices=[
                            ("REPETITIVE_UNIT", "Repetitive unit"),
                            ("BATCH", "Batch"),
                            ("SETUP", "Setup"),
                            ("MANUAL", "Manual"),
                            ("MACHINE_ACTIVE", "Machine active"),
                            ("WAIT", "Wait"),
                            ("REWORK", "Rework (reason code)"),
                            ("SCRAP", "Scrap (reason code)"),
                            ("DOWNTIME", "Downtime (reason code)"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "reason_code",
                    models.CharField(blank=True, db_default="", max_length=32),
                ),
                ("start_utc", models.DateTimeField()),
                ("end_utc", models.DateTimeField()),
                (
                    "elapsed_seconds",
                    models.DecimalField(decimal_places=3, max_digits=12),
                ),
                (
                    "quantity_input",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=18, null=True),
                ),
                (
                    "quantity_good",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=18, null=True),
                ),
                (
                    "quantity_scrap",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=18, null=True),
                ),
                ("person_active_seconds", models.JSONField(default=list)),
                ("operator_count", models.SmallIntegerField()),
                (
                    "skill_status",
                    models.CharField(
                        choices=[
                            ("UNKNOWN", "Unknown"),
                            ("TRAINED", "Trained"),
                            ("LEARNER", "Learner"),
                        ],
                        db_default="UNKNOWN",
                        max_length=8,
                    ),
                ),
                (
                    "machine_busy_seconds",
                    models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True),
                ),
                (
                    "waiting_seconds",
                    models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True),
                ),
                (
                    "setup_seconds",
                    models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True),
                ),
                (
                    "batch_ref",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
                (
                    "batch_size",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=18, null=True),
                ),
                (
                    "machine_ref",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
                ("condition_note", models.TextField(blank=True, db_default="")),
                (
                    "recorded_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "source_hash",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
                ("idempotency_key", models.UUIDField()),
                ("anomaly_flag", models.BooleanField(db_default=False)),
                ("anomaly_reason", models.TextField(blank=True, db_default="")),
                (
                    "exclusion",
                    models.CharField(
                        choices=[
                            ("NONE", "Included"),
                            ("REQUESTED", "Exclusion requested"),
                            ("APPROVED", "Excluded (stays stored)"),
                            ("REJECTED", "Exclusion rejected"),
                        ],
                        db_default="NONE",
                        max_length=10,
                    ),
                ),
                ("exclusion_requested_at", models.DateTimeField(blank=True, null=True)),
                ("exclusion_decided_at", models.DateTimeField(blank=True, null=True)),
                ("exclusion_reason", models.TextField(blank=True, db_default="")),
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
                    "exclusion_decided_by",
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
                    "exclusion_requested_by",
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
                    "observer",
                    models.ForeignKey(
                        db_index=False,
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
            ],
            options={
                "db_table": "engineering_time_observation",
            },
        ),
        migrations.CreateModel(
            name="TimeObservationCorrection",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("sequence_no", models.IntegerField()),
                ("corrected_payload", models.JSONField()),
                ("reason", models.TextField()),
                ("idempotency_key", models.UUIDField()),
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "observation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.timeobservation",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_time_observation_correction",
            },
        ),
        migrations.CreateModel(
            name="TimePolicy",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                (
                    "policy_code",
                    models.CharField(db_default="TIME_STUDY", max_length=32),
                ),
                (
                    "decision_id",
                    models.CharField(blank=True, db_default="", max_length=7),
                ),
                ("sampling_rule", models.JSONField(default=dict)),
                (
                    "centre_method",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("MEDIAN", "Median"),
                            ("TRIMMED_MEAN", "Trimmed mean"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                (
                    "rating_method",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
                (
                    "allowance_basis",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("PCT_OF_BASIC", "% of basic time"),
                            ("PCT_OF_STANDARD", "% of standard time"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                ("allowance_rows", models.JSONField(default=list)),
                ("impact_rules", models.JSONField(default=dict)),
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
                (
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.timepolicy",
                    ),
                ),
                (
                    "submitted_by",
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
            ],
            options={
                "db_table": "engineering_time_policy",
            },
        ),
        migrations.CreateModel(
            name="TimeStudy",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("study_no", models.CharField(max_length=32)),
                ("purpose", models.TextField()),
                (
                    "observation_type",
                    models.CharField(
                        choices=[
                            ("REPETITIVE_UNIT", "Repetitive unit"),
                            ("BATCH", "Batch"),
                            ("SETUP", "Setup"),
                            ("MANUAL", "Manual"),
                            ("MACHINE_ACTIVE", "Machine active"),
                            ("WAIT", "Wait"),
                        ],
                        max_length=16,
                    ),
                ),
                ("method_text", models.TextField(blank=True, db_default="")),
                ("resource_config", models.JSONField(default=dict)),
                ("planned_sample_note", models.TextField(blank=True, db_default="")),
                ("observer_ids", models.JSONField(default=list)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("STUDY_PLANNED", "Planned"),
                            ("COLLECTING", "Collecting"),
                            ("CLOSED", "Closed"),
                            ("CANCELLED", "Cancelled (observations kept)"),
                        ],
                        db_default="STUDY_PLANNED",
                        max_length=16,
                    ),
                ),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.TextField(blank=True, db_default="")),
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
                    "opc_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "opc_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
                (
                    "output_uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "owner",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "style_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stylerevision",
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
            ],
            options={
                "db_table": "engineering_time_study",
            },
        ),
        migrations.CreateModel(
            name="TimeStandard",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft (never shown as approved)"),
                            ("UNDER_REVIEW", "Under review"),
                            ("APPROVED", "Approved (DEC-011)"),
                            ("PUBLISHED", "Published (= ACTIVE of STATE_EVENT)"),
                            ("SUPERSEDED", "Superseded"),
                            ("REJECTED", "Rejected"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("standard_no", models.CharField(max_length=32)),
                ("method_key", models.CharField(max_length=64)),
                ("resource_config_hash", models.CharField(max_length=64)),
                ("equivalence_scope", models.JSONField(blank=True, null=True)),
                (
                    "std_person_min_per_unit",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True),
                ),
                (
                    "std_machine_min_per_unit",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True),
                ),
                (
                    "setup_person_min_per_batch",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True),
                ),
                (
                    "setup_machine_min_per_batch",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True),
                ),
                (
                    "wait_calendar_min",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True),
                ),
                (
                    "sample_set_hash",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
                ("sample_count", models.IntegerField(db_default=0)),
                ("statistics", models.JSONField(default=dict)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("effective_from_utc", models.DateTimeField(blank=True, null=True)),
                ("revalidation_required", models.BooleanField(db_default=False)),
                ("revalidation_reason", models.TextField(blank=True, db_default="")),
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
                (
                    "opc_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "output_uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.timestandard",
                    ),
                ),
                (
                    "policy_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.timepolicy",
                    ),
                ),
                (
                    "published_by",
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
                    "style_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stylerevision",
                    ),
                ),
                (
                    "submitted_by",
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
                (
                    "study",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.timestudy",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_time_standard",
            },
        ),
        migrations.AddField(
            model_name="timeobservation",
            name="time_study",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.timestudy",
            ),
        ),
        migrations.CreateModel(
            name="WasteRule",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "scope_kind",
                    models.CharField(
                        choices=[
                            ("ROLE", "Material role"),
                            ("MATERIAL_KIND", "Material kind"),
                            ("MATERIAL", "One material"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "material_kind",
                    models.CharField(blank=True, max_length=12, null=True),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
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
                (
                    "role",
                    models.ForeignKey(
                        blank=True,
                        db_column="role_code",
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialrole",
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
            ],
            options={
                "db_table": "engineering_waste_rule",
            },
        ),
        migrations.CreateModel(
            name="WasteRuleRevision",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("waste_rate", models.DecimalField(decimal_places=6, max_digits=9)),
                (
                    "basis",
                    models.CharField(
                        choices=[("FRACTION_OF_NET", "Fraction of the net quantity")],
                        db_default="FRACTION_OF_NET",
                        max_length=16,
                    ),
                ),
                ("reason", models.TextField()),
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
                (
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.wasterulerevision",
                    ),
                ),
                (
                    "submitted_by",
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
                (
                    "waste_rule",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.wasterule",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_waste_rule_revision",
            },
        ),
        migrations.CreateModel(
            name="BomLine",
            fields=[
                (
                    "provenance_kind",
                    models.CharField(
                        choices=[
                            ("SYS", "Created in the platform"),
                            ("IMP", "Applied from an import batch"),
                            ("LEG", "Read-only legacy evidence (historical)"),
                            ("EXT", "External reference only"),
                        ],
                        db_default="SYS",
                        max_length=8,
                    ),
                ),
                (
                    "source_sheet",
                    models.CharField(blank=True, db_default="", max_length=100),
                ),
                (
                    "source_cell_ref",
                    models.CharField(blank=True, db_default="", max_length=32),
                ),
                ("source_raw_value", models.TextField(blank=True, null=True)),
                ("source_formula", models.TextField(blank=True, null=True)),
                (
                    "transform_rule_version",
                    models.CharField(blank=True, db_default="", max_length=64),
                ),
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("display_order", models.IntegerField()),
                (
                    "material_text_raw",
                    models.CharField(blank=True, db_default="", max_length=300),
                ),
                (
                    "material_code_snapshot",
                    models.CharField(blank=True, db_default="", max_length=32),
                ),
                (
                    "net_qty",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=18, null=True),
                ),
                (
                    "waste_rate",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
                ),
                (
                    "waste_source",
                    models.CharField(
                        choices=[
                            ("RULE", "Approved waste-rule revision (value copied)"),
                            ("LINE", "Engineer's value with a reason"),
                            ("UNKNOWN", "Unknown (blocks submission)"),
                        ],
                        db_default="UNKNOWN",
                        max_length=8,
                    ),
                ),
                ("waste_reason", models.TextField(blank=True, db_default="")),
                (
                    "usage_location",
                    models.CharField(blank=True, db_default="", max_length=200),
                ),
                (
                    "required_grade_text",
                    models.CharField(blank=True, db_default="", max_length=100),
                ),
                (
                    "alternative_set_label",
                    models.CharField(blank=True, db_default="", max_length=60),
                ),
                (
                    "resolution",
                    models.CharField(
                        choices=[
                            ("RESOLVED", "Material resolved"),
                            ("UNRESOLVED", "Raw text only (blocks approval)"),
                            (
                                "CONFLICT",
                                "Code / name conflict (BOM_MATERIAL_CODE_NAME_CONFLICT)",
                            ),
                        ],
                        db_default="UNRESOLVED",
                        max_length=10,
                    ),
                ),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("MANUAL", "Entered by engineering"),
                            ("PROPOSED_IMPORT", "Proposed by a legacy import"),
                            ("PROPOSED_DXF", "Proposed from a DXF"),
                        ],
                        db_default="MANUAL",
                        max_length=16,
                    ),
                ),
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
                    "dxf_artifact",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dxfartifact",
                    ),
                ),
                (
                    "import_batch",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.importbatch",
                    ),
                ),
                (
                    "staging_row",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stagingrow",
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
                (
                    "node",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bomnode",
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
                (
                    "role",
                    models.ForeignKey(
                        db_column="role_code",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialrole",
                    ),
                ),
                (
                    "qty_uom",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialuom",
                    ),
                ),
                (
                    "print_type",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.printtype",
                    ),
                ),
                (
                    "waste_rule_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.wasterulerevision",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_bom_line",
            },
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["style_revision", "status"], name="ix_ebrev_style_status"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["output_uom"], name="ix_ebrev_output_uom"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["copied_from_bom_revision"], name="ix_ebrev_copied_from"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["bom_import"], name="ix_ebrev_import"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["change_request"], name="ix_ebrev_ecr"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["parent_revision"], name="ix_ebrev_parent"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["submitted_by"], name="ix_ebrev_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["decided_by"], name="ix_ebrev_decided_by"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["created_by"], name="ix_ebrev_created_by"),
        ),
        migrations.AddIndex(
            model_name="bomrevision",
            index=models.Index(fields=["updated_by"], name="ix_ebrev_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.UniqueConstraint(
                fields=("style_revision", "revision_no"),
                name="uq_engineering_bom_revision_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("style_revision",),
                name="uq_engineering_bom_revision_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)),
                name="ck_engineering_bom_revision_no_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"],
                    )
                ),
                name="ck_engineering_bom_revision_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_bom_revision_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_revision_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_bom_revision_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]),
                        _negated=True,
                    ),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_revision_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_revision_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_bom_revision_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.UniqueConstraint(fields=("bom_no",), name="uq_engineering_bom_revision_bom_no"),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("bom_no", ""), _negated=True),
                    ("bom_no", django.db.models.functions.text.Trim("bom_no")),
                ),
                name="ck_engineering_bom_revision_bom_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("origin__in", ["MANUAL", "COPY", "LEGACY_IMPORT"])),
                name="ck_engineering_bom_revision_origin",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("origin", "COPY"), ("copied_from_bom_revision__isnull", False)),
                    models.Q(
                        models.Q(("origin", "COPY"), _negated=True),
                        ("copied_from_bom_revision__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_revision_copy_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("origin", "LEGACY_IMPORT"), ("bom_import__isnull", False)),
                    models.Q(
                        models.Q(("origin", "LEGACY_IMPORT"), _negated=True),
                        ("bom_import__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_revision_import_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("copied_from_bom_revision", models.F("id")), _negated=True),
                name="ck_engineering_bom_revision_not_own_copy",
            ),
        ),
        migrations.AddIndex(
            model_name="bomimport",
            index=models.Index(fields=["document_revision"], name="ix_ebimp_document"),
        ),
        migrations.AddIndex(
            model_name="bomimport",
            index=models.Index(fields=["import_batch"], name="ix_ebimp_batch"),
        ),
        migrations.AddIndex(
            model_name="bomimport",
            index=models.Index(fields=["target_style_revision"], name="ix_ebimp_style_rev"),
        ),
        migrations.AddIndex(
            model_name="bomimport",
            index=models.Index(fields=["applied_bom_revision"], name="ix_ebimp_applied"),
        ),
        migrations.AddIndex(
            model_name="bomimport",
            index=models.Index(fields=["created_by"], name="ix_ebimp_created_by"),
        ),
        migrations.AddIndex(
            model_name="bomimport",
            index=models.Index(fields=["updated_by"], name="ix_ebimp_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.UniqueConstraint(
                fields=("source_sha256", "layout_version"),
                name="uq_engineering_bom_import_file_layout",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(("source_sha256__regex", "^[0-9a-f]{64}$")),
                name="ck_engineering_bom_import_sha256",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("layout_version", ""), _negated=True),
                    (
                        "layout_version",
                        django.db.models.functions.text.Trim("layout_version"),
                    ),
                ),
                name="ck_engineering_bom_import_layout",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(("state__in", ["STAGED", "VALIDATED", "APPLIED", "FAILED"])),
                name="ck_engineering_bom_import_state",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("conflicts__gte", 0),
                    ("rows_mapped__gte", 0),
                    ("rows_total__gte", 0),
                    ("rows_unmapped__gte", 0),
                    (
                        "rows_total__gte",
                        django.db.models.expressions.CombinedExpression(
                            models.F("rows_mapped"), "+", models.F("rows_unmapped")
                        ),
                    ),
                ),
                name="ck_engineering_bom_import_counts",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("unmapped_cells"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_bom_import_unmapped",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("state", "APPLIED"), ("applied_bom_revision__isnull", False)),
                    models.Q(
                        models.Q(("state", "APPLIED"), _negated=True),
                        ("applied_bom_revision__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_import_applied",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("state", "FAILED"), _negated=True),
                    models.Q(("failure_code", ""), _negated=True),
                    _connector="OR",
                ),
                name="ck_engineering_bom_import_failure_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomimport",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_bom_import_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="colour",
            index=models.Index(fields=["created_by"], name="ix_ecolour_created_by"),
        ),
        migrations.AddIndex(
            model_name="colour",
            index=models.Index(fields=["updated_by"], name="ix_ecolour_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="colour",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "ACTIVE")),
                fields=("label_folded",),
                name="uq_engineering_colour_label_active",
            ),
        ),
        migrations.AddConstraint(
            model_name="colour",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_fa", ""), _negated=True),
                    ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                ),
                name="ck_engineering_colour_label",
            ),
        ),
        migrations.AddConstraint(
            model_name="colour",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_folded", ""), _negated=True),
                    (
                        "label_folded",
                        django.db.models.functions.text.Trim("label_folded"),
                    ),
                ),
                name="ck_engineering_colour_folded",
            ),
        ),
        migrations.AddConstraint(
            model_name="colour",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                name="ck_engineering_colour_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="colour",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("legacy_texts"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_colour_legacy_array",
            ),
        ),
        migrations.AddConstraint(
            model_name="colour",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_colour_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="finish",
            index=models.Index(fields=["created_by"], name="ix_efinish_created_by"),
        ),
        migrations.AddIndex(
            model_name="finish",
            index=models.Index(fields=["updated_by"], name="ix_efinish_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="finish",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "ACTIVE")),
                fields=("label_folded",),
                name="uq_engineering_finish_label_active",
            ),
        ),
        migrations.AddConstraint(
            model_name="finish",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_fa", ""), _negated=True),
                    ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                ),
                name="ck_engineering_finish_label",
            ),
        ),
        migrations.AddConstraint(
            model_name="finish",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_folded", ""), _negated=True),
                    (
                        "label_folded",
                        django.db.models.functions.text.Trim("label_folded"),
                    ),
                ),
                name="ck_engineering_finish_folded",
            ),
        ),
        migrations.AddConstraint(
            model_name="finish",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                name="ck_engineering_finish_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="finish",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("legacy_texts"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_finish_legacy_array",
            ),
        ),
        migrations.AddConstraint(
            model_name="finish",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_finish_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="materialalias",
            index=models.Index(fields=["material"], name="ix_material_alias_material"),
        ),
        migrations.AddIndex(
            model_name="materialalias",
            index=models.Index(fields=["alias_folded"], name="ix_material_alias_folded"),
        ),
        migrations.AddIndex(
            model_name="materialalias",
            index=models.Index(fields=["decided_by"], name="ix_material_alias_decided_by"),
        ),
        migrations.AddIndex(
            model_name="materialalias",
            index=models.Index(fields=["created_by"], name="ix_mtalias_created_by"),
        ),
        migrations.AddIndex(
            model_name="materialalias",
            index=models.Index(fields=["updated_by"], name="ix_mtalias_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("alias_folded",),
                name="uq_material_alias_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "PROPOSED")),
                fields=("alias_folded", "material"),
                name="uq_material_alias_one_proposed",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.CheckConstraint(
                condition=models.Q(("alias_text_raw", ""), _negated=True),
                name="ck_material_alias_raw",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("alias_folded", ""), _negated=True),
                    (
                        "alias_folded",
                        django.db.models.functions.text.Trim("alias_folded"),
                    ),
                ),
                name="ck_material_alias_folded",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "REJECTED"])),
                name="ck_material_alias_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "PROPOSED"),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_material_alias_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_material_alias_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_material_alias_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="materialrole",
            index=models.Index(fields=["created_by"], name="ix_emrole_created_by"),
        ),
        migrations.AddIndex(
            model_name="materialrole",
            index=models.Index(fields=["updated_by"], name="ix_emrole_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="materialrole",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_]{1,31}$")),
                name="ck_engineering_material_role_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialrole",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_fa", ""), _negated=True),
                    ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                ),
                name="ck_engineering_material_role_label",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialrole",
            constraint=models.CheckConstraint(
                condition=models.Q(("sort_order__gte", 0)),
                name="ck_engineering_material_role_sort",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialrole",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                name="ck_engineering_material_role_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialrole",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance__in", ["SYS", "MIGRATION_SEED", "SEED_SYNTHETIC"])),
                name="ck_engineering_material_role_prov",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialrole",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_material_role_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="materialuom",
            index=models.Index(fields=["created_by"], name="ix_mtuom_created_by"),
        ),
        migrations.AddIndex(
            model_name="materialuom",
            index=models.Index(fields=["updated_by"], name="ix_mtuom_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="materialuom",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_]{0,15}$")),
                name="ck_material_uom_code_fmt",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuom",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_fa", ""), _negated=True),
                    ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                ),
                name="ck_material_uom_label",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuom",
            constraint=models.CheckConstraint(
                condition=models.Q(("unit_group__in", ["COUNT", "LENGTH", "AREA", "WEIGHT", "VOLUME"])),
                name="ck_material_uom_group",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuom",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                name="ck_material_uom_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuom",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance__in", ["SYS", "MIGRATION_SEED", "SEED_SYNTHETIC"])),
                name="ck_material_uom_provenance",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuom",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_material_uom_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="materialitem",
            index=models.Index(fields=["base_uom"], name="ix_material_item_base_uom"),
        ),
        migrations.AddIndex(
            model_name="materialitem",
            index=models.Index(fields=["code_namespace", "code"], name="ix_material_item_code"),
        ),
        migrations.AddIndex(
            model_name="materialitem",
            index=models.Index(fields=["created_by"], name="ix_mtitem_created_by"),
        ),
        migrations.AddIndex(
            model_name="materialitem",
            index=models.Index(fields=["updated_by"], name="ix_mtitem_updated_by"),
        ),
        migrations.AddIndex(
            model_name="materialitem",
            index=models.Index(fields=["import_batch"], name="ix_material_item_prov_batch"),
        ),
        migrations.AddIndex(
            model_name="materialitem",
            index=models.Index(fields=["staging_row"], name="ix_material_item_prov_row"),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["IMPORTED_UNVERIFIED", "ACTIVE"])),
                fields=("code_namespace", "code"),
                name="uq_material_item_code_live",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("code_namespace", "rahkaran_item")),
                name="ck_material_item_namespace",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("code", ""), _negated=True),
                    ("code", django.db.models.functions.text.Trim("code")),
                ),
                name="ck_material_item_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("canonical_name_fa", ""), _negated=True),
                    (
                        "canonical_name_fa",
                        django.db.models.functions.text.Trim("canonical_name_fa"),
                    ),
                ),
                name="ck_material_item_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "material_kind__in",
                        [
                            "LEATHER",
                            "LINING",
                            "HARDWARE",
                            "ADHESIVE",
                            "THREAD",
                            "PACKAGING",
                            "OTHER",
                        ],
                    )
                ),
                name="ck_material_item_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["IMPORTED_UNVERIFIED", "ACTIVE", "DISPUTED", "RETIRED"],
                    )
                ),
                name="ck_material_item_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_kind__in", ["SYS", "IMP", "LEG", "EXT"])),
                name="ck_material_item_prov_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind__in", ["IMP", "LEG"]), _negated=True),
                    models.Q(("import_batch__isnull", False), ("staging_row__isnull", False)),
                    _connector="OR",
                ),
                name="ck_material_item_prov_imp_has_row",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    models.Q(("import_batch__isnull", True), ("staging_row__isnull", True)),
                    _connector="OR",
                ),
                name="ck_material_item_prov_sys_no_batch",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_raw_value__isnull", True),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length("source_raw_value"), 4000
                    ),
                    _connector="OR",
                ),
                name="ck_material_item_prov_raw_len",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_material_item_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="materialuomconversion",
            index=models.Index(fields=["from_uom"], name="ix_material_uom_conv_from"),
        ),
        migrations.AddIndex(
            model_name="materialuomconversion",
            index=models.Index(fields=["to_uom"], name="ix_material_uom_conv_to"),
        ),
        migrations.AddIndex(
            model_name="materialuomconversion",
            index=models.Index(fields=["material"], name="ix_material_uom_conv_material"),
        ),
        migrations.AddIndex(
            model_name="materialuomconversion",
            index=models.Index(fields=["decided_by"], name="ix_mtconv_decided_by"),
        ),
        migrations.AddIndex(
            model_name="materialuomconversion",
            index=models.Index(fields=["created_by"], name="ix_mtconv_created_by"),
        ),
        migrations.AddIndex(
            model_name="materialuomconversion",
            index=models.Index(fields=["updated_by"], name="ix_mtconv_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("from_uom", "to_uom", "material"),
                name="uq_material_uom_conversion_one_approved",
                nulls_distinct=False,
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("from_uom", models.F("to_uom")), _negated=True),
                name="ck_material_uom_conversion_distinct",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("factor__gt", 0)),
                name="ck_material_uom_conversion_factor_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("from_group__in", ["COUNT", "LENGTH", "AREA", "WEIGHT", "VOLUME"]),
                    ("to_group__in", ["COUNT", "LENGTH", "AREA", "WEIGHT", "VOLUME"]),
                ),
                name="ck_material_uom_conversion_groups",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("from_group", models.F("to_group")),
                    ("material__isnull", False),
                    _connector="OR",
                ),
                name="ck_material_uom_conversion_cross_group_material",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "RETIRED"])),
                name="ck_material_uom_conversion_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.GreaterThanOrEqual(
                    django.db.models.functions.text.Length("basis_note"), 3
                ),
                name="ck_material_uom_conversion_basis",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "PROPOSED"),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_material_uom_conversion_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "RETIRED"), _negated=True),
                    ("retired_at__isnull", False),
                    _connector="OR",
                ),
                name="ck_material_uom_conversion_retired_at",
            ),
        ),
        migrations.AddConstraint(
            model_name="materialuomconversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_material_uom_conversion_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["style_revision", "status"], name="ix_eopc_style_status"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["output_uom"], name="ix_eopc_output_uom"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["copied_from_opc_revision"], name="ix_eopc_copied_from"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["change_request"], name="ix_eopc_ecr"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["parent_revision"], name="ix_eopc_parent"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["submitted_by"], name="ix_eopc_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["decided_by"], name="ix_eopc_decided_by"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["created_by"], name="ix_eopc_created_by"),
        ),
        migrations.AddIndex(
            model_name="opcrevision",
            index=models.Index(fields=["updated_by"], name="ix_eopc_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.UniqueConstraint(
                fields=("style_revision", "revision_no"),
                name="uq_engineering_opc_revision_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("style_revision",),
                name="uq_engineering_opc_revision_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)),
                name="ck_engineering_opc_revision_no_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"],
                    )
                ),
                name="ck_engineering_opc_revision_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_opc_revision_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_opc_revision_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_opc_revision_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]),
                        _negated=True,
                    ),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_opc_revision_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_opc_revision_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_opc_revision_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.UniqueConstraint(fields=("opc_no",), name="uq_engineering_opc_revision_opc_no"),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("opc_no", ""), _negated=True),
                    ("opc_no", django.db.models.functions.text.Trim("opc_no")),
                ),
                name="ck_engineering_opc_revision_opc_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("copied_from_opc_revision", models.F("id")), _negated=True),
                name="ck_engineering_opc_revision_not_own_copy",
            ),
        ),
        migrations.AddIndex(
            model_name="opcdependency",
            index=models.Index(fields=["opc_revision"], name="ix_eopdep_revision"),
        ),
        migrations.AddIndex(
            model_name="opcdependency",
            index=models.Index(fields=["successor"], name="ix_eopdep_successor"),
        ),
        migrations.AddIndex(
            model_name="opcdependency",
            index=models.Index(fields=["created_by"], name="ix_eopdep_created_by"),
        ),
        migrations.AddIndex(
            model_name="opcdependency",
            index=models.Index(fields=["updated_by"], name="ix_eopdep_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="opcdependency",
            constraint=models.UniqueConstraint(
                fields=("predecessor", "successor"),
                name="uq_engineering_opc_dependency_edge",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcdependency",
            constraint=models.CheckConstraint(
                condition=models.Q(("predecessor", models.F("successor")), _negated=True),
                name="ck_engineering_opc_dependency_no_self",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcdependency",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind__in", ["FINISH_START"])),
                name="ck_engineering_opc_dependency_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcdependency",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_opc_dependency_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="operationtemplate",
            index=models.Index(fields=["family", "operation_code"], name="ix_eoptpl_family"),
        ),
        migrations.AddIndex(
            model_name="operationtemplate",
            index=models.Index(fields=["output_uom"], name="ix_eoptpl_uom"),
        ),
        migrations.AddIndex(
            model_name="operationtemplate",
            index=models.Index(fields=["parent_revision"], name="ix_eoptpl_parent"),
        ),
        migrations.AddIndex(
            model_name="operationtemplate",
            index=models.Index(fields=["submitted_by"], name="ix_eoptpl_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="operationtemplate",
            index=models.Index(fields=["decided_by"], name="ix_eoptpl_decided_by"),
        ),
        migrations.AddIndex(
            model_name="operationtemplate",
            index=models.Index(fields=["created_by"], name="ix_eoptpl_created_by"),
        ),
        migrations.AddIndex(
            model_name="operationtemplate",
            index=models.Index(fields=["updated_by"], name="ix_eoptpl_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.UniqueConstraint(
                fields=("operation_code", "revision_no"),
                name="uq_engineering_operation_template_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("operation_code",),
                name="uq_engineering_operation_template_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)),
                name="ck_engineering_operation_template_no_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"],
                    )
                ),
                name="ck_engineering_operation_template_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_operation_template_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_operation_template_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_operation_template_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]),
                        _negated=True,
                    ),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_operation_template_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_operation_template_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_operation_template_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(("operation_code__regex", "^[A-Z]{2,5}-[0-9]{3}$")),
                name="ck_engineering_operation_template_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(("family__in", ["BAG", "SHOE", "BELT", "POCKET"])),
                name="ck_engineering_operation_template_family",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("title_fa", ""), _negated=True),
                    ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                ),
                name="ck_engineering_operation_template_title",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(("op_kind__in", ["MANUAL", "MACHINE", "WAIT", "QC", "SETUP"])),
                name="ck_engineering_operation_template_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_tag__in", ["LEGACY_ROUTE", "CONDITIONAL", "PROPOSED"])),
                name="ck_engineering_operation_template_provenance",
            ),
        ),
        migrations.AddConstraint(
            model_name="operationtemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("legacy_aliases"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_operation_template_aliases",
            ),
        ),
        migrations.AddIndex(
            model_name="opcoperation",
            index=models.Index(fields=["template"], name="ix_eopop_template"),
        ),
        migrations.AddIndex(
            model_name="opcoperation",
            index=models.Index(fields=["output_uom"], name="ix_eopop_uom"),
        ),
        migrations.AddIndex(
            model_name="opcoperation",
            index=models.Index(fields=["bom_node"], name="ix_eopop_bom_node"),
        ),
        migrations.AddIndex(
            model_name="opcoperation",
            index=models.Index(fields=["created_by"], name="ix_eopop_created_by"),
        ),
        migrations.AddIndex(
            model_name="opcoperation",
            index=models.Index(fields=["updated_by"], name="ix_eopop_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="opcoperation",
            constraint=models.UniqueConstraint(
                fields=("opc_revision", "seq_label"),
                name="uq_engineering_opc_operation_seq",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcoperation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("seq_label", ""), _negated=True),
                    ("seq_label", django.db.models.functions.text.Trim("seq_label")),
                ),
                name="ck_engineering_opc_operation_seq",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcoperation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("title_fa", ""), _negated=True),
                    ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                ),
                name="ck_engineering_opc_operation_title",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcoperation",
            constraint=models.CheckConstraint(
                condition=models.Q(("op_kind__in", ["MANUAL", "MACHINE", "WAIT", "QC", "SETUP"])),
                name="ck_engineering_opc_operation_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcoperation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("min_persons__gte", 0),
                    ("max_persons__gte", models.F("min_persons")),
                ),
                name="ck_engineering_opc_operation_persons",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcoperation",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_opc_operation_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="printtype",
            index=models.Index(fields=["created_by"], name="ix_eprint_created_by"),
        ),
        migrations.AddIndex(
            model_name="printtype",
            index=models.Index(fields=["updated_by"], name="ix_eprint_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="printtype",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "ACTIVE")),
                fields=("label_folded",),
                name="uq_engineering_print_type_label_active",
            ),
        ),
        migrations.AddConstraint(
            model_name="printtype",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_fa", ""), _negated=True),
                    ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                ),
                name="ck_engineering_print_type_label",
            ),
        ),
        migrations.AddConstraint(
            model_name="printtype",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_folded", ""), _negated=True),
                    (
                        "label_folded",
                        django.db.models.functions.text.Trim("label_folded"),
                    ),
                ),
                name="ck_engineering_print_type_folded",
            ),
        ),
        migrations.AddConstraint(
            model_name="printtype",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                name="ck_engineering_print_type_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="printtype",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("legacy_texts"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_print_type_legacy_array",
            ),
        ),
        migrations.AddConstraint(
            model_name="printtype",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_print_type_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["bom_revision", "parent_node"], name="ix_ebnode_tree"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["parent_node"], name="ix_ebnode_parent"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["qty_uom"], name="ix_ebnode_uom"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["pattern_dxf_artifact"], name="ix_ebnode_dxf"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["die_revision"], name="ix_ebnode_die_rev"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["skiving_plan"], name="ix_ebnode_skiving"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["print_type"], name="ix_ebnode_print"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["created_by"], name="ix_ebnode_created_by"),
        ),
        migrations.AddIndex(
            model_name="bomnode",
            index=models.Index(fields=["updated_by"], name="ix_ebnode_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.UniqueConstraint(
                condition=models.Q(("parent_node__isnull", True)),
                fields=("bom_revision",),
                name="uq_engineering_bom_node_one_root",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.UniqueConstraint(
                fields=("bom_revision", "parent_node", "name_fa"),
                name="uq_engineering_bom_node_sibling_name",
                nulls_distinct=False,
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(("node_kind__in", ["PRODUCT", "ASSEMBLY", "PART"])),
                name="ck_engineering_bom_node_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("name_fa", ""), _negated=True),
                    ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                ),
                name="ck_engineering_bom_node_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("node_kind", "PRODUCT"),
                        ("parent_node__isnull", True),
                        ("qty_per_parent", 1),
                    ),
                    models.Q(
                        models.Q(("node_kind", "PRODUCT"), _negated=True),
                        ("parent_node__isnull", False),
                        ("qty_uom__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_node_root",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_node", models.F("id")), _negated=True),
                name="ck_engineering_bom_node_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(("qty_per_parent__gt", 0)),
                name="ck_engineering_bom_node_qty_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(("sort_order__gte", 0)),
                name="ck_engineering_bom_node_sort",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(("mirror__in", ["NONE", "PAIR_LEFT_RIGHT"])),
                name="ck_engineering_bom_node_mirror",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("node_kind", "PART"),
                    models.Q(
                        ("crop_direction", ""),
                        ("cut_mix_label", ""),
                        ("cut_qty_per_unit__isnull", True),
                        ("die_revision__isnull", True),
                        ("mirror", "NONE"),
                        ("pattern_dxf_artifact__isnull", True),
                        ("print_type__isnull", True),
                        ("skiving_plan__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_node_part_fields",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("cut_qty_per_unit__isnull", True),
                    ("cut_qty_per_unit__gte", 1),
                    _connector="OR",
                ),
                name="ck_engineering_bom_node_cut_qty",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomnode",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_bom_node_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="productionsheet",
            index=models.Index(fields=["technical_package"], name="ix_epsheet_package"),
        ),
        migrations.AddIndex(
            model_name="productionsheet",
            index=models.Index(fields=["bom_revision"], name="ix_epsheet_bom_rev"),
        ),
        migrations.AddIndex(
            model_name="productionsheet",
            index=models.Index(fields=["opc_revision"], name="ix_epsheet_opc_rev"),
        ),
        migrations.AddIndex(
            model_name="productionsheet",
            index=models.Index(fields=["serial_snapshot"], name="ix_epsheet_snapshot"),
        ),
        migrations.AddIndex(
            model_name="productionsheet",
            index=models.Index(fields=["pdf_document_revision"], name="ix_epsheet_pdf"),
        ),
        migrations.AddIndex(
            model_name="productionsheet",
            index=models.Index(fields=["issued_by"], name="ix_epsheet_issued_by"),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.UniqueConstraint(
                fields=("sheet_no",), name="uq_engineering_production_sheet_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.UniqueConstraint(
                fields=("serial", "sheet_revision"),
                name="uq_engineering_production_sheet_revision",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "ISSUED")),
                fields=("serial",),
                name="uq_engineering_production_sheet_one_issued",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("sheet_no", ""), _negated=True),
                    ("sheet_no", django.db.models.functions.text.Trim("sheet_no")),
                ),
                name="ck_engineering_production_sheet_sheet_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(("sheet_revision__gte", 1)),
                name="ck_engineering_production_sheet_rev_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("form_code", ""), _negated=True),
                    ("form_code", django.db.models.functions.text.Trim("form_code")),
                ),
                name="ck_engineering_production_sheet_form",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("header"),
                        function="jsonb_typeof",
                        output_field=models.CharField(),
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_production_sheet_header",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("material_rows"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_production_sheet_materials",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("cut_rows"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_production_sheet_cuts",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("aggregate"),
                        function="jsonb_typeof",
                        output_field=models.CharField(),
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_production_sheet_aggregate",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(("content_sha256__regex", "^[0-9a-f]{64}$")),
                name="ck_engineering_production_sheet_sha256",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ISSUED", "SUPERSEDED"])),
                name="ck_engineering_production_sheet_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "SUPERSEDED"), ("superseded_at__isnull", False)),
                    models.Q(("status", "ISSUED"), ("superseded_at__isnull", True)),
                    _connector="OR",
                ),
                name="ck_engineering_production_sheet_superseded_at",
            ),
        ),
        migrations.AddConstraint(
            model_name="productionsheet",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_production_sheet_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="resourceclass",
            index=models.Index(fields=["created_by"], name="ix_erescl_created_by"),
        ),
        migrations.AddIndex(
            model_name="resourceclass",
            index=models.Index(fields=["updated_by"], name="ix_erescl_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="resourceclass",
            constraint=models.UniqueConstraint(
                fields=("kind", "code"), name="uq_engineering_resource_class_code"
            ),
        ),
        migrations.AddConstraint(
            model_name="resourceclass",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind__in", ["SKILL", "MACHINE_CLASS", "TOOL_KIND", "RACK"])),
                name="ck_engineering_resource_class_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="resourceclass",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_]{1,31}$")),
                name="ck_engineering_resource_class_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="resourceclass",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("label_fa", ""), _negated=True),
                    ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                ),
                name="ck_engineering_resource_class_label",
            ),
        ),
        migrations.AddConstraint(
            model_name="resourceclass",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                name="ck_engineering_resource_class_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="resourceclass",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_resource_class_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="opcresourcerequirement",
            index=models.Index(fields=["opc_revision"], name="ix_eopreq_revision"),
        ),
        migrations.AddIndex(
            model_name="opcresourcerequirement",
            index=models.Index(fields=["resource_class"], name="ix_eopreq_class"),
        ),
        migrations.AddIndex(
            model_name="opcresourcerequirement",
            index=models.Index(fields=["die_revision"], name="ix_eopreq_die_rev"),
        ),
        migrations.AddIndex(
            model_name="opcresourcerequirement",
            index=models.Index(fields=["jig_revision"], name="ix_eopreq_jig_rev"),
        ),
        migrations.AddIndex(
            model_name="opcresourcerequirement",
            index=models.Index(fields=["cliche_revision"], name="ix_eopreq_cliche_rev"),
        ),
        migrations.AddIndex(
            model_name="opcresourcerequirement",
            index=models.Index(fields=["created_by"], name="ix_eopreq_created_by"),
        ),
        migrations.AddIndex(
            model_name="opcresourcerequirement",
            index=models.Index(fields=["updated_by"], name="ix_eopreq_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="opcresourcerequirement",
            constraint=models.UniqueConstraint(
                fields=(
                    "operation",
                    "resource_class",
                    "die_revision",
                    "jig_revision",
                    "cliche_revision",
                ),
                name="uq_engineering_opc_resource_requirement_need",
                nulls_distinct=False,
            ),
        ),
        migrations.AddConstraint(
            model_name="opcresourcerequirement",
            constraint=models.CheckConstraint(
                condition=models.Q(("quantity__gte", 1)),
                name="ck_engineering_opc_resource_requirement_qty",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcresourcerequirement",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("die_revision__isnull", True), ("jig_revision__isnull", True)),
                    models.Q(
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                    ),
                    models.Q(
                        ("cliche_revision__isnull", True),
                        ("jig_revision__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_opc_resource_requirement_one_tool",
            ),
        ),
        migrations.AddConstraint(
            model_name="opcresourcerequirement",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_opc_resource_requirement_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="timeobservationcorrection",
            index=models.Index(fields=["created_by"], name="ix_etcorr_created_by"),
        ),
        migrations.AddConstraint(
            model_name="timeobservationcorrection",
            constraint=models.UniqueConstraint(
                fields=("observation", "sequence_no"),
                name="uq_engineering_time_obs_correction_seq",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservationcorrection",
            constraint=models.UniqueConstraint(
                fields=("observation", "idempotency_key"),
                name="uq_engineering_time_obs_correction_key",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservationcorrection",
            constraint=models.CheckConstraint(
                condition=models.Q(("sequence_no__gte", 1)),
                name="ck_engineering_time_obs_correction_seq",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservationcorrection",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("corrected_payload"),
                        function="jsonb_typeof",
                        output_field=models.CharField(),
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_time_obs_correction_payload",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservationcorrection",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.GreaterThanOrEqual(
                    django.db.models.functions.text.Length("reason"), 3
                ),
                name="ck_engineering_time_obs_correction_reason",
            ),
        ),
        migrations.AddIndex(
            model_name="timepolicy",
            index=models.Index(fields=["parent_revision"], name="ix_etpol_parent"),
        ),
        migrations.AddIndex(
            model_name="timepolicy",
            index=models.Index(fields=["submitted_by"], name="ix_etpol_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="timepolicy",
            index=models.Index(fields=["decided_by"], name="ix_etpol_decided_by"),
        ),
        migrations.AddIndex(
            model_name="timepolicy",
            index=models.Index(fields=["created_by"], name="ix_etpol_created_by"),
        ),
        migrations.AddIndex(
            model_name="timepolicy",
            index=models.Index(fields=["updated_by"], name="ix_etpol_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.UniqueConstraint(
                fields=("policy_code", "revision_no"),
                name="uq_engineering_time_policy_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("policy_code",),
                name="uq_engineering_time_policy_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)),
                name="ck_engineering_time_policy_no_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"],
                    )
                ),
                name="ck_engineering_time_policy_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_time_policy_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_policy_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_time_policy_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]),
                        _negated=True,
                    ),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_policy_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_policy_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_time_policy_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(("policy_code", "TIME_STUDY")),
                name="ck_engineering_time_policy_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("centre_method__isnull", True),
                    ("centre_method__in", ["MEDIAN", "TRIMMED_MEAN"]),
                    _connector="OR",
                ),
                name="ck_engineering_time_policy_centre",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("allowance_basis__isnull", True),
                    ("allowance_basis__in", ["PCT_OF_BASIC", "PCT_OF_STANDARD"]),
                    _connector="OR",
                ),
                name="ck_engineering_time_policy_basis",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("sampling_rule"),
                        function="jsonb_typeof",
                        output_field=models.CharField(),
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_time_policy_sampling",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("allowance_rows"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_time_policy_allowance",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("impact_rules"),
                        function="jsonb_typeof",
                        output_field=models.CharField(),
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_time_policy_impact",
            ),
        ),
        migrations.AddConstraint(
            model_name="timepolicy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(
                        ("decision_id__regex", "^DEC-[0-9]{3}$"),
                        ("allowance_basis__isnull", False),
                        ("centre_method__isnull", False),
                        models.Q(
                            models.Q(("rating_method", ""), _negated=True),
                            (
                                "rating_method",
                                django.db.models.functions.text.Trim("rating_method"),
                            ),
                        ),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_policy_complete",
            ),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["opc_operation"], name="ix_etstudy_operation"),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["opc_revision"], name="ix_etstudy_opc_rev"),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["style_revision"], name="ix_etstudy_style_rev"),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["output_uom"], name="ix_etstudy_uom"),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["owner"], name="ix_etstudy_owner"),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["status"], name="ix_etstudy_status"),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["created_by"], name="ix_etstudy_created_by"),
        ),
        migrations.AddIndex(
            model_name="timestudy",
            index=models.Index(fields=["updated_by"], name="ix_etstudy_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.UniqueConstraint(fields=("study_no",), name="uq_engineering_time_study_no"),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("study_no", ""), _negated=True),
                    ("study_no", django.db.models.functions.text.Trim("study_no")),
                ),
                name="ck_engineering_time_study_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.GreaterThanOrEqual(
                    django.db.models.functions.text.Length("purpose"), 3
                ),
                name="ck_engineering_time_study_purpose",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "observation_type__in",
                        [
                            "REPETITIVE_UNIT",
                            "BATCH",
                            "SETUP",
                            "MANUAL",
                            "MACHINE_ACTIVE",
                            "WAIT",
                        ],
                    )
                ),
                name="ck_engineering_time_study_type",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("resource_config"),
                        function="jsonb_typeof",
                        output_field=models.CharField(),
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_time_study_config",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("observer_ids"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_time_study_observers",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["STUDY_PLANNED", "COLLECTING", "CLOSED", "CANCELLED"],
                    )
                ),
                name="ck_engineering_time_study_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "CLOSED"), _negated=True),
                    ("closed_at__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_time_study_closed_at",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "CANCELLED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("cancel_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_study_cancel_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestudy",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_time_study_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["opc_operation", "status"], name="ix_etstd_operation"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["style_revision"], name="ix_etstd_style_rev"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["output_uom"], name="ix_etstd_uom"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["policy_revision"], name="ix_etstd_policy"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["study"], name="ix_etstd_study"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["published_by"], name="ix_etstd_published_by"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["parent_revision"], name="ix_etstd_parent"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["submitted_by"], name="ix_etstd_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["decided_by"], name="ix_etstd_decided_by"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["created_by"], name="ix_etstd_created_by"),
        ),
        migrations.AddIndex(
            model_name="timestandard",
            index=models.Index(fields=["updated_by"], name="ix_etstd_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.UniqueConstraint(
                fields=(
                    "style_revision",
                    "opc_operation",
                    "method_key",
                    "resource_config_hash",
                    "revision_no",
                ),
                name="uq_engineering_time_standard_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "PUBLISHED")),
                fields=(
                    "style_revision",
                    "opc_operation",
                    "method_key",
                    "resource_config_hash",
                ),
                name="uq_engineering_time_standard_one_published",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.UniqueConstraint(
                fields=("standard_no",), name="uq_engineering_time_standard_standard_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("standard_no", ""), _negated=True),
                    (
                        "standard_no",
                        django.db.models.functions.text.Trim("standard_no"),
                    ),
                ),
                name="ck_engineering_time_standard_standard_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)),
                name="ck_engineering_time_standard_no_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        [
                            "DRAFT",
                            "UNDER_REVIEW",
                            "APPROVED",
                            "PUBLISHED",
                            "SUPERSEDED",
                            "REJECTED",
                        ],
                    )
                ),
                name="ck_engineering_time_standard_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_time_standard_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("method_key", ""), _negated=True),
                    ("method_key", django.db.models.functions.text.Trim("method_key")),
                ),
                name="ck_engineering_time_standard_method",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(("resource_config_hash__regex", "^[0-9a-f]{64}$")),
                name="ck_engineering_time_standard_config_hash",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("sample_set_hash", ""),
                    ("sample_set_hash__regex", "^[0-9a-f]{64}$"),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_sample_hash",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("std_person_min_per_unit__isnull", True),
                        ("std_person_min_per_unit__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("std_machine_min_per_unit__isnull", True),
                        ("std_machine_min_per_unit__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("setup_person_min_per_batch__isnull", True),
                        ("setup_person_min_per_batch__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("setup_machine_min_per_batch__isnull", True),
                        ("setup_machine_min_per_batch__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("wait_calendar_min__isnull", True),
                        ("wait_calendar_min__gte", 0),
                        _connector="OR",
                    ),
                ),
                name="ck_engineering_time_standard_durations",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(("sample_count__gte", 0)),
                name="ck_engineering_time_standard_sample_count",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("statistics"),
                        function="jsonb_typeof",
                        output_field=models.CharField(),
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_time_standard_statistics",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("equivalence_scope__isnull", True),
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("equivalence_scope"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_equivalence",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        (
                            "status__in",
                            ["APPROVED", "PUBLISHED", "SUPERSEDED", "REJECTED"],
                        ),
                        _negated=True,
                    ),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["PUBLISHED", "SUPERSEDED"]),
                        ("effective_from_utc__isnull", False),
                        ("published_at__isnull", False),
                        ("published_by__isnull", False),
                        models.Q(("published_by", models.F("decided_by")), _negated=True),
                        models.Q(("published_by", models.F("created_by")), _negated=True),
                    ),
                    models.Q(
                        models.Q(("status__in", ["PUBLISHED", "SUPERSEDED"]), _negated=True),
                        ("published_at__isnull", True),
                        ("published_by__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_published_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["APPROVED", "PUBLISHED", "SUPERSEDED"]),
                        _negated=True,
                    ),
                    ("policy_revision__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_policy",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revalidation_required", False),
                    models.Q(
                        ("status__in", ["PUBLISHED", "SUPERSEDED"]),
                        django.db.models.lookups.GreaterThanOrEqual(
                            django.db.models.functions.text.Length("revalidation_reason"),
                            3,
                        ),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_standard_revalidation",
            ),
        ),
        migrations.AddConstraint(
            model_name="timestandard",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_time_standard_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="timeobservation",
            index=models.Index(fields=["time_study", "start_utc"], name="ix_etobs_study"),
        ),
        migrations.AddIndex(
            model_name="timeobservation",
            index=models.Index(fields=["observer"], name="ix_etobs_observer"),
        ),
        migrations.AddIndex(
            model_name="timeobservation",
            index=models.Index(fields=["exclusion_requested_by"], name="ix_etobs_excl_req_by"),
        ),
        migrations.AddIndex(
            model_name="timeobservation",
            index=models.Index(fields=["exclusion_decided_by"], name="ix_etobs_excl_dec_by"),
        ),
        migrations.AddIndex(
            model_name="timeobservation",
            index=models.Index(fields=["created_by"], name="ix_etobs_created_by"),
        ),
        migrations.AddIndex(
            model_name="timeobservation",
            index=models.Index(fields=["updated_by"], name="ix_etobs_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.UniqueConstraint(
                fields=("time_study", "idempotency_key"),
                name="uq_engineering_time_observation_key",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "observation_kind__in",
                        [
                            "REPETITIVE_UNIT",
                            "BATCH",
                            "SETUP",
                            "MANUAL",
                            "MACHINE_ACTIVE",
                            "WAIT",
                            "REWORK",
                            "SCRAP",
                            "DOWNTIME",
                        ],
                    )
                ),
                name="ck_engineering_time_observation_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("observation_kind__in", ["REWORK", "SCRAP", "DOWNTIME"]),
                        _negated=True,
                    ),
                    models.Q(
                        models.Q(("reason_code", ""), _negated=True),
                        (
                            "reason_code",
                            django.db.models.functions.text.Trim("reason_code"),
                        ),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_observation_reason_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("end_utc__gt", models.F("start_utc"))),
                name="ck_engineering_time_observation_end_after_start",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("elapsed_seconds__gte", 0),
                    models.Q(
                        ("machine_busy_seconds__isnull", True),
                        ("machine_busy_seconds__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("waiting_seconds__isnull", True),
                        ("waiting_seconds__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("setup_seconds__isnull", True),
                        ("setup_seconds__gte", 0),
                        _connector="OR",
                    ),
                ),
                name="ck_engineering_time_observation_seconds",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("quantity_input__isnull", True),
                        ("quantity_input__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("quantity_good__isnull", True),
                        ("quantity_good__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("quantity_scrap__isnull", True),
                        ("quantity_scrap__gte", 0),
                        _connector="OR",
                    ),
                    models.Q(
                        ("quantity_input__isnull", True),
                        ("quantity_good__isnull", True),
                        ("quantity_scrap__isnull", True),
                        (
                            "quantity_input__gte",
                            django.db.models.expressions.CombinedExpression(
                                models.F("quantity_good"),
                                "+",
                                models.F("quantity_scrap"),
                            ),
                        ),
                        _connector="OR",
                    ),
                ),
                name="ck_engineering_time_observation_quantities",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("batch_size__isnull", True), ("batch_size__gt", 0), _connector="OR"),
                name="ck_engineering_time_observation_batch_size",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("person_active_seconds"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    ),
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("person_active_seconds"),
                            models.Value('$[*] ? (@.type() != "number" || @ < 0)'),
                            function="jsonb_path_exists",
                            output_field=models.BooleanField(),
                        ),
                        False,
                    ),
                ),
                name="ck_engineering_time_observation_person_seconds",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("operator_count__gte", 0),
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("person_active_seconds"),
                            function="jsonb_array_length",
                            output_field=models.IntegerField(),
                        ),
                        models.F("operator_count"),
                    ),
                ),
                name="ck_engineering_time_observation_operator_count",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("skill_status__in", ["UNKNOWN", "TRAINED", "LEARNER"])),
                name="ck_engineering_time_observation_skill",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_hash", ""),
                    ("source_hash__regex", "^[0-9a-f]{64}$"),
                    _connector="OR",
                ),
                name="ck_engineering_time_observation_source_hash",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("anomaly_flag", True), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("anomaly_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_observation_anomaly_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("exclusion__in", ["NONE", "REQUESTED", "APPROVED", "REJECTED"])),
                name="ck_engineering_time_observation_exclusion",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("exclusion", "NONE"),
                    models.Q(
                        ("anomaly_flag", True),
                        ("exclusion_requested_at__isnull", False),
                        ("exclusion_requested_by__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_observation_exclusion_requested",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("exclusion__in", ["APPROVED", "REJECTED"]), _negated=True),
                    models.Q(
                        ("exclusion_decided_at__isnull", False),
                        ("exclusion_decided_by__isnull", False),
                        models.Q(
                            ("exclusion_decided_by", models.F("observer")),
                            _negated=True,
                        ),
                        models.Q(
                            (
                                "exclusion_decided_by",
                                models.F("exclusion_requested_by"),
                            ),
                            _negated=True,
                        ),
                        django.db.models.lookups.GreaterThanOrEqual(
                            django.db.models.functions.text.Length("exclusion_reason"),
                            3,
                        ),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_time_observation_exclusion_decided",
            ),
        ),
        migrations.AddConstraint(
            model_name="timeobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_time_observation_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="wasterule",
            index=models.Index(fields=["role"], name="ix_ewrule_role"),
        ),
        migrations.AddIndex(
            model_name="wasterule",
            index=models.Index(fields=["material"], name="ix_ewrule_material"),
        ),
        migrations.AddIndex(
            model_name="wasterule",
            index=models.Index(fields=["created_by"], name="ix_ewrule_created_by"),
        ),
        migrations.AddIndex(
            model_name="wasterule",
            index=models.Index(fields=["updated_by"], name="ix_ewrule_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="wasterule",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "ACTIVE")),
                fields=("scope_kind", "role", "material_kind", "material"),
                name="uq_engineering_waste_rule_scope_active",
                nulls_distinct=False,
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterule",
            constraint=models.CheckConstraint(
                condition=models.Q(("scope_kind__in", ["ROLE", "MATERIAL_KIND", "MATERIAL"])),
                name="ck_engineering_waste_rule_scope",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterule",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("material__isnull", True),
                        ("material_kind__isnull", True),
                        ("role__isnull", False),
                        ("scope_kind", "ROLE"),
                    ),
                    models.Q(
                        ("material__isnull", True),
                        ("material_kind__isnull", False),
                        ("role__isnull", True),
                        ("scope_kind", "MATERIAL_KIND"),
                    ),
                    models.Q(
                        ("material__isnull", False),
                        ("material_kind__isnull", True),
                        ("role__isnull", True),
                        ("scope_kind", "MATERIAL"),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_waste_rule_scope_ref",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterule",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("material_kind__isnull", True),
                    (
                        "material_kind__in",
                        [
                            "LEATHER",
                            "LINING",
                            "HARDWARE",
                            "ADHESIVE",
                            "THREAD",
                            "PACKAGING",
                            "OTHER",
                        ],
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_waste_rule_material_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterule",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                name="ck_engineering_waste_rule_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterule",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_waste_rule_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="wasterulerevision",
            index=models.Index(fields=["waste_rule"], name="ix_ewrrev_rule"),
        ),
        migrations.AddIndex(
            model_name="wasterulerevision",
            index=models.Index(fields=["parent_revision"], name="ix_ewrrev_parent"),
        ),
        migrations.AddIndex(
            model_name="wasterulerevision",
            index=models.Index(fields=["submitted_by"], name="ix_ewrrev_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="wasterulerevision",
            index=models.Index(fields=["decided_by"], name="ix_ewrrev_decided_by"),
        ),
        migrations.AddIndex(
            model_name="wasterulerevision",
            index=models.Index(fields=["created_by"], name="ix_ewrrev_created_by"),
        ),
        migrations.AddIndex(
            model_name="wasterulerevision",
            index=models.Index(fields=["updated_by"], name="ix_ewrrev_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.UniqueConstraint(
                fields=("waste_rule", "revision_no"),
                name="uq_engineering_waste_rule_revision_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("waste_rule",),
                name="uq_engineering_waste_rule_revision_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)),
                name="ck_engineering_waste_rule_revision_no_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"],
                    )
                ),
                name="ck_engineering_waste_rule_revision_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_waste_rule_revision_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_waste_rule_revision_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_waste_rule_revision_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]),
                        _negated=True,
                    ),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_waste_rule_revision_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_waste_rule_revision_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_waste_rule_revision_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("waste_rate__gte", 0)),
                name="ck_engineering_waste_rule_revision_rate",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("basis__in", ["FRACTION_OF_NET"])),
                name="ck_engineering_waste_rule_revision_basis",
            ),
        ),
        migrations.AddConstraint(
            model_name="wasterulerevision",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.GreaterThanOrEqual(
                    django.db.models.functions.text.Length("reason"), 3
                ),
                name="ck_engineering_waste_rule_revision_reason",
            ),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(
                fields=["bom_revision", "role", "display_order"],
                name="ix_ebline_rev_role",
            ),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["node"], name="ix_ebline_node"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["role"], name="ix_ebline_role"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["material"], name="ix_ebline_material"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["colour"], name="ix_ebline_colour"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["finish"], name="ix_ebline_finish"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["print_type"], name="ix_ebline_print"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["qty_uom"], name="ix_ebline_uom"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["waste_rule_revision"], name="ix_ebline_waste_rule"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["dxf_artifact"], name="ix_ebline_dxf"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["import_batch"], name="ix_ebline_prov_batch"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["staging_row"], name="ix_ebline_prov_row"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["created_by"], name="ix_ebline_created_by"),
        ),
        migrations.AddIndex(
            model_name="bomline",
            index=models.Index(fields=["updated_by"], name="ix_ebline_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.UniqueConstraint(
                deferrable=django.db.models.constraints.Deferrable["DEFERRED"],
                fields=("bom_revision", "node", "role", "display_order"),
                name="uq_engineering_bom_line_slot",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(("display_order__gte", 1)),
                name="ck_engineering_bom_line_display_order",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(("net_qty__isnull", True), ("net_qty__gte", 0), _connector="OR"),
                name="ck_engineering_bom_line_net_qty_nonneg",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("net_qty__isnull", True),
                    ("qty_uom__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_qty_unit",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("waste_rate__isnull", True),
                    ("waste_rate__gte", 0),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_waste_nonneg",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(("waste_source__in", ["RULE", "LINE", "UNKNOWN"])),
                name="ck_engineering_bom_line_waste_source_enum",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("waste_rate__isnull", False),
                        ("waste_rule_revision__isnull", False),
                        ("waste_source", "RULE"),
                    ),
                    models.Q(
                        ("waste_rate__isnull", False),
                        ("waste_rule_revision__isnull", True),
                        ("waste_source", "LINE"),
                        django.db.models.lookups.GreaterThanOrEqual(
                            django.db.models.functions.text.Length("waste_reason"), 3
                        ),
                    ),
                    models.Q(
                        ("waste_rate__isnull", True),
                        ("waste_rule_revision__isnull", True),
                        ("waste_source", "UNKNOWN"),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_waste_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(("resolution__in", ["RESOLVED", "UNRESOLVED", "CONFLICT"])),
                name="ck_engineering_bom_line_resolution_enum",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("resolution", "RESOLVED"), ("material__isnull", False)),
                    models.Q(
                        models.Q(("resolution", "RESOLVED"), _negated=True),
                        ("material__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_resolution_material",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("material__isnull", False),
                    models.Q(("material_text_raw", ""), _negated=True),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_material_evidence",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(("origin__in", ["MANUAL", "PROPOSED_IMPORT", "PROPOSED_DXF"])),
                name="ck_engineering_bom_line_origin",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("origin", "PROPOSED_DXF"), ("dxf_artifact__isnull", False)),
                    models.Q(
                        models.Q(("origin", "PROPOSED_DXF"), _negated=True),
                        ("dxf_artifact__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_dxf_origin",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("origin", "PROPOSED_IMPORT"), _negated=True),
                    ("provenance_kind", "IMP"),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_import_origin",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_kind__in", ["SYS", "IMP", "LEG", "EXT"])),
                name="ck_engineering_bom_line_prov_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind__in", ["IMP", "LEG"]), _negated=True),
                    models.Q(("import_batch__isnull", False), ("staging_row__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_prov_imp_has_row",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    models.Q(("import_batch__isnull", True), ("staging_row__isnull", True)),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_prov_sys_no_batch",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_raw_value__isnull", True),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length("source_raw_value"), 4000
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_bom_line_prov_raw_len",
            ),
        ),
        migrations.AddConstraint(
            model_name="bomline",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_bom_line_row_version_pos",
            ),
        ),
    ]
