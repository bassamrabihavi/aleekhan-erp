"""PHASE_03 / 03.2: Engineering, Supply, toolroom (Warehouse, tools only) and the Commercial cliche artwork
approval - generated from ``platform_core/engineering/models.py``, ``supply/models.py``, ``toolroom/models.py`` and
``commercial/models.py`` (``ClicheArtworkApproval``).

33 tables, every PK / FK (PROTECT) / UNIQUE / partial UNIQUE / CHECK / index named in the models (DATA_TABLE.md
"PHASE_03 / 03.2 result", ERD.md section 8, decisions DEC-007/008/009/029/062/063/064 of 2026-12-07;
DEC-065/066/067 OPEN: nullable F label / thickness only, no watched folder, no at-risk column).
Triggers, deferred constraint triggers and the FK renaming follow in 0031; the non-sensitive seed (two read-only
integration sources) in 0032; the permission matrix v3.0 in 0033. Nothing real is seeded: no die-code prefix P,
no product-type segment T, no die, cliche, tracker row or location.

Reverse: drops the tables (only while empty: PROTECT FKs and the 0031/0032/0033 reverses refuse used rows).
"""

import uuid

import django.db.models.deletion
import django.db.models.expressions
import django.db.models.functions.comparison
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models

import platform_core.code14


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0029_dec059_cr_open_expiry"),
    ]

    operations = [
        migrations.CreateModel(
            name="Cliche",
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
                ("source_sheet", models.CharField(blank=True, db_default="", max_length=100)),
                ("source_cell_ref", models.CharField(blank=True, db_default="", max_length=32)),
                ("source_raw_value", models.TextField(blank=True, null=True)),
                ("source_formula", models.TextField(blank=True, null=True)),
                ("transform_rule_version", models.CharField(blank=True, db_default="", max_length=64)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("cliche_code", models.CharField(max_length=32)),
                ("brand_label", models.CharField(blank=True, db_default="", max_length=200)),
                ("abbreviation", models.CharField(blank=True, db_default="", max_length=32)),
                ("model_label", models.CharField(blank=True, db_default="", max_length=200)),
                ("size_label", models.CharField(blank=True, db_default="", max_length=64)),
                ("source_count", models.IntegerField(blank=True, null=True)),
                ("length_mm", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
                ("width_mm", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
                (
                    "source_dim_unit",
                    models.CharField(
                        blank=True,
                        choices=[("CM", "Centimetre (cliche workbook)"), ("MM", "Millimetre")],
                        max_length=2,
                        null=True,
                    ),
                ),
                (
                    "source_length",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True),
                ),
                ("source_width", models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("IMPORTED_UNVERIFIED", "Imported, not verified"),
                            ("DISPUTED", "Disputed (same code, different data) - not usable"),
                            ("DRAFT", "Draft (created in the system)"),
                            ("ACTIVE", "Active (unique code)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="DRAFT",
                        max_length=20,
                    ),
                ),
                (
                    "brand",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customerbrand",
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
                "db_table": "engineering_cliche",
            },
        ),
        migrations.CreateModel(
            name="ClicheConflict",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("cliche_code", models.CharField(max_length=32)),
                ("kind", models.CharField(db_default="DUPLICATE_CODE", max_length=20)),
                ("differences", models.JSONField(default=list)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open (cliche codes not usable)"),
                            ("RESOLVED", "Resolved"),
                            ("DISMISSED", "Dismissed"),
                        ],
                        db_default="OPEN",
                        max_length=10,
                    ),
                ),
                ("raised_by_system", models.BooleanField(db_default=True)),
                (
                    "resolution",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("KEEP_AS_SEPARATE", "Both exist: the second gets a new distinct code (DEC-009)"),
                            ("ONE_IS_CORRECT", "One row is correct, the others are retired"),
                            ("DATA_ERROR", "Source data error, corrected by re-import"),
                        ],
                        max_length=20,
                        null=True,
                    ),
                ),
                ("resolution_note", models.TextField(blank=True, db_default="")),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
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
                    "resolved_by",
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
                "db_table": "engineering_cliche_conflict",
            },
        ),
        migrations.CreateModel(
            name="ClicheConflictVariant",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "cliche",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.cliche",
                    ),
                ),
                (
                    "conflict",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.clicheconflict",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_cliche_conflict_variant",
            },
        ),
        migrations.CreateModel(
            name="ClicheRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                ("placement_note", models.TextField(blank=True, db_default="")),
                ("print_colour_ref", models.CharField(blank=True, db_default="", max_length=100)),
                ("length_mm", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
                ("width_mm", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
                (
                    "customer_approval",
                    models.CharField(
                        choices=[
                            ("NOT_REQUESTED", "Not requested"),
                            ("PENDING", "Waiting for Commercial"),
                            ("APPROVED", "Approved by Commercial (C-88)"),
                            ("REJECTED", "Rejected by Commercial"),
                        ],
                        db_default="NOT_REQUESTED",
                        max_length=14,
                    ),
                ),
                (
                    "artwork_document_revision",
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
                    "cliche",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.cliche",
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
                    "parent_revision",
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
                "db_table": "engineering_cliche_revision",
            },
        ),
        migrations.CreateModel(
            name="ClicheArtworkApproval",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "decision",
                    models.CharField(
                        choices=[
                            ("APPROVED", "Customer artwork approved"),
                            ("REJECTED", "Customer artwork rejected"),
                        ],
                        max_length=8,
                    ),
                ),
                ("note", models.TextField(blank=True, db_default="")),
                ("decided_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "customer_evidence_document_revision",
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
                    "decided_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "cliche_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.clicherevision",
                    ),
                ),
            ],
            options={
                "db_table": "commercial_cliche_artwork_approval",
            },
        ),
        migrations.AddField(
            model_name="cliche",
            name="current_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.clicherevision",
            ),
        ),
        migrations.CreateModel(
            name="Die",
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
                ("source_sheet", models.CharField(blank=True, db_default="", max_length=100)),
                ("source_cell_ref", models.CharField(blank=True, db_default="", max_length=32)),
                ("source_raw_value", models.TextField(blank=True, null=True)),
                ("source_formula", models.TextField(blank=True, null=True)),
                ("transform_rule_version", models.CharField(blank=True, db_default="", max_length=64)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("die_name", models.CharField(max_length=200)),
                (
                    "material",
                    models.CharField(
                        blank=True,
                        choices=[("WOOD", "Wood (code segment 01)"), ("METAL", "Metal (code segment 02)")],
                        max_length=8,
                        null=True,
                    ),
                ),
                ("product_ref_raw", models.CharField(blank=True, db_default="", max_length=64)),
                ("description_fa", models.TextField(blank=True, db_default="")),
                ("description_original", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("ACTIVE", "Active"),
                            ("RETIRED", "Retired (never deleted)"),
                            ("DISPUTED", "Disputed (conflicting legacy rows)"),
                        ],
                        db_default="DRAFT",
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
                    "product",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.product",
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
                "db_table": "engineering_die",
            },
        ),
        migrations.CreateModel(
            name="DieCodeRuleRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code_namespace", models.CharField(db_default="die_code", max_length=16)),
                ("revision_no", models.IntegerField()),
                ("prefix_segment", models.CharField(max_length=4)),
                ("rule_spec", models.JSONField(default=dict)),
                ("source_workbook_sha256", models.CharField(max_length=64)),
                ("golden_total", models.IntegerField(db_default=0)),
                ("golden_matched", models.IntegerField(db_default=0)),
                ("golden_checked_at", models.DateTimeField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft (rule data loaded on the server)"),
                            ("ACTIVE", "Active (codes are proposed under it)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="DRAFT",
                        max_length=8,
                    ),
                ),
                ("decision_id", models.CharField(db_default="DEC-008", max_length=7)),
                ("activated_at", models.DateTimeField(blank=True, null=True)),
                ("retired_at", models.DateTimeField(blank=True, null=True)),
                (
                    "activated_by",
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
                "db_table": "engineering_die_code_rule_revision",
            },
        ),
        migrations.CreateModel(
            name="DieCode",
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
                ("source_sheet", models.CharField(blank=True, db_default="", max_length=100)),
                ("source_cell_ref", models.CharField(blank=True, db_default="", max_length=32)),
                ("source_raw_value", models.TextField(blank=True, null=True)),
                ("source_formula", models.TextField(blank=True, null=True)),
                ("transform_rule_version", models.CharField(blank=True, db_default="", max_length=64)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", platform_core.code14.Code14Field()),
                ("code_namespace", models.CharField(db_default="die_code", max_length=16)),
                (
                    "material",
                    models.CharField(
                        blank=True,
                        choices=[("WOOD", "Wood (code segment 01)"), ("METAL", "Metal (code segment 02)")],
                        max_length=8,
                        null=True,
                    ),
                ),
                ("name_key", models.CharField(blank=True, max_length=200, null=True)),
                ("prefix_segment", models.CharField(blank=True, max_length=4, null=True)),
                ("type_segment", models.CharField(blank=True, max_length=2, null=True)),
                ("product_segment", models.CharField(blank=True, max_length=4, null=True)),
                ("material_segment", models.CharField(blank=True, max_length=2, null=True)),
                ("seq_segment", models.CharField(blank=True, max_length=2, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("RESERVED", "Proposed and reserved by the system (DEC-008)"),
                            ("CONFIRMED", "Confirmed by engineering after the item exists in Rahkaran"),
                            ("CANCELLED", "Reservation cancelled (the code is never re-used)"),
                            ("LEGACY", "Legacy code from the tracker (evidence, read-only)"),
                            ("DISPUTED", "Legacy code with conflicting rows (review queue)"),
                        ],
                        max_length=10,
                    ),
                ),
                ("legacy_exception", models.BooleanField(db_default=False)),
                (
                    "legacy_exception_reason",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("TYPE_SEGMENT_00", "Material segment 00"),
                            ("PRODUCT_MISMATCH", "Product digits differ from the product column"),
                            ("OTHER_PREFIX", "Another fixed prefix"),
                            ("TYPE_SEGMENT_UNMAPPED", "Product-type segment not in the current table"),
                            ("SEQUENCE_IRREGULAR", "Sequence with gaps / not starting at 01"),
                            ("OTHER", "Other deviation (see the note)"),
                        ],
                        max_length=24,
                        null=True,
                    ),
                ),
                ("legacy_exception_note", models.TextField(blank=True, db_default="")),
                ("issue_idempotency_key", models.UUIDField(blank=True, null=True)),
                ("issued_at", models.DateTimeField(blank=True, null=True)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.TextField(blank=True, db_default="")),
                (
                    "confirmed_by",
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
                    "die",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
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
                    "issued_by",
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
                    "product",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.product",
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
                    "rule_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.diecoderulerevision",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_die_code",
            },
        ),
        migrations.CreateModel(
            name="DieCodeTypeSegment",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("type_segment", models.CharField(max_length=2)),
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
                    "product_type",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productclass",
                    ),
                ),
                (
                    "rule_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.diecoderulerevision",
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
                "db_table": "engineering_die_code_type_segment",
            },
        ),
        migrations.CreateModel(
            name="DieCompatibility",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("WITHDRAWN", "Withdrawn"),
                        ],
                        db_default="PROPOSED",
                        max_length=10,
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
                    "die",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
                    ),
                ),
                (
                    "product",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.product",
                    ),
                ),
                (
                    "style",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.style",
                    ),
                ),
                (
                    "style_revision",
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
                "db_table": "engineering_die_compatibility",
            },
        ),
        migrations.CreateModel(
            name="DieRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                ("geometry_fingerprint", models.CharField(blank=True, db_default="", max_length=64)),
                ("length_mm", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
                ("width_mm", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
                ("tolerance_mm", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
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
                    "die",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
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
                        to="platform_core.dierevision",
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
                "db_table": "engineering_die_revision",
            },
        ),
        migrations.AddField(
            model_name="die",
            name="current_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dierevision",
            ),
        ),
        migrations.CreateModel(
            name="DieTrackerEntry",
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
                ("source_sheet", models.CharField(blank=True, db_default="", max_length=100)),
                ("source_cell_ref", models.CharField(blank=True, db_default="", max_length=32)),
                ("source_raw_value", models.TextField(blank=True, null=True)),
                ("source_formula", models.TextField(blank=True, null=True)),
                ("transform_rule_version", models.CharField(blank=True, db_default="", max_length=64)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "source_kind",
                    models.CharField(
                        choices=[
                            ("SUPPLY_LOG", "Sheet1 - supply log (send / receive)"),
                            ("CODE_REGISTER", "Sheet3 - code register"),
                            ("RAHKARAN_EXPORT", "Pasted Rahkaran export sheet (evidence only)"),
                        ],
                        max_length=16,
                    ),
                ),
                ("code_namespace", models.CharField(db_default="die_code", max_length=16)),
                ("die_code", platform_core.code14.Code14Field(blank=True, null=True)),  # type: ignore[misc]
                ("die_code_raw", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "code_validation",
                    models.CharField(
                        choices=[
                            ("VALID", "14 ASCII digits"),
                            ("EMPTY", "No code in the row"),
                            ("WRONG_LENGTH", "Digits, but not 14 (e.g. lost leading zero)"),
                            ("NOT_DIGITS", "Contains other characters"),
                        ],
                        max_length=14,
                    ),
                ),
                ("legacy_exception", models.BooleanField(db_default=False)),
                (
                    "legacy_exception_reason",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("TYPE_SEGMENT_00", "Material segment 00"),
                            ("PRODUCT_MISMATCH", "Product digits differ from the product column"),
                            ("OTHER_PREFIX", "Another fixed prefix"),
                            ("TYPE_SEGMENT_UNMAPPED", "Product-type segment not in the current table"),
                            ("SEQUENCE_IRREGULAR", "Sequence with gaps / not starting at 01"),
                            ("OTHER", "Other deviation (see the note)"),
                        ],
                        max_length=24,
                        null=True,
                    ),
                ),
                ("product_ref_raw", models.CharField(blank=True, db_default="", max_length=64)),
                ("product_type_raw", models.CharField(blank=True, db_default="", max_length=100)),
                ("die_name_raw", models.CharField(blank=True, db_default="", max_length=255)),
                ("die_type_raw", models.CharField(blank=True, db_default="", max_length=64)),
                ("file_name_raw", models.CharField(blank=True, db_default="", max_length=255)),
                ("sent_on_raw", models.CharField(blank=True, db_default="", max_length=64)),
                ("received_on_raw", models.CharField(blank=True, db_default="", max_length=64)),
                ("supplier_raw", models.CharField(blank=True, db_default="", max_length=200)),
                ("status_raw", models.CharField(blank=True, db_default="", max_length=100)),
                ("aleekhan_description", models.TextField(blank=True, db_default="")),
                ("rahkaran_description", models.TextField(blank=True, db_default="")),
                ("is_duplicate_code", models.BooleanField(db_default=False)),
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
                "db_table": "engineering_die_tracker_entry",
            },
        ),
        migrations.CreateModel(
            name="DieTrackerLink",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "basis",
                    models.CharField(
                        choices=[
                            ("CODE_EXACT", "Same 14-digit code"),
                            ("NAME_PRODUCT", "Same die name + product"),
                            ("FILE_NAME", "Same file name / date"),
                            ("MANUAL", "Manual choice"),
                        ],
                        max_length=14,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("SUGGESTED", "Suggested (system or user)"),
                            ("CONFIRMED", "Confirmed by engineering"),
                            ("REJECTED", "Rejected"),
                            ("REVOKED", "Confirmed, later revoked (reason)"),
                        ],
                        db_default="SUGGESTED",
                        max_length=10,
                    ),
                ),
                ("suggested_by_system", models.BooleanField(db_default=False)),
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
                    "die",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
                    ),
                ),
                (
                    "tracker_entry",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dietrackerentry",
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
                "db_table": "engineering_die_tracker_link",
            },
        ),
        migrations.CreateModel(
            name="DxfArtifact",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("sha256", models.CharField(max_length=64)),
                ("original_name", models.CharField(max_length=255)),
                ("aliases", models.JSONField(default=list)),
                (
                    "purpose",
                    models.CharField(
                        choices=[
                            ("PATTERN", "Pattern (الگو)"),
                            ("DIE", "Die layout"),
                            ("JIG", "Jig (مقر)"),
                            ("SKIVING", "Skiving (لیویس)"),
                            ("CLICHE_PLACEMENT", "Cliche placement"),
                            ("OTHER", "Other / not classified yet"),
                        ],
                        db_default="OTHER",
                        max_length=20,
                    ),
                ),
                ("filename_version_hint", models.CharField(blank=True, db_default="", max_length=64)),
                ("dxf_version", models.CharField(blank=True, db_default="", max_length=16)),
                ("insunits_code", models.SmallIntegerField(blank=True, null=True)),
                (
                    "source_unit",
                    models.CharField(
                        choices=[
                            ("UNITLESS", "Unitless (INSUNITS 0)"),
                            ("INCH", "Inch (INSUNITS 1)"),
                            ("FOOT", "Foot (INSUNITS 2)"),
                            ("MM", "Millimetre (INSUNITS 4)"),
                            ("CM", "Centimetre (INSUNITS 5)"),
                            ("M", "Metre (INSUNITS 6)"),
                            ("UNKNOWN", "Header missing or another code (warning UNITS_UNKNOWN)"),
                        ],
                        db_default="UNKNOWN",
                        max_length=8,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("REGISTERED", "Registered"),
                            ("CURRENT_APPROVED", "Current approved revision (DEC-029)"),
                            ("SUPERSEDED", "Superseded by a newer approved file"),
                            ("REJECTED", "Rejected"),
                        ],
                        db_default="REGISTERED",
                        max_length=16,
                    ),
                ),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("superseded_at", models.DateTimeField(blank=True, null=True)),
                ("rejected_reason", models.TextField(blank=True, db_default="")),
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
                    "style_revision",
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
                "db_table": "engineering_dxf_artifact",
            },
        ),
        migrations.AddField(
            model_name="dierevision",
            name="dxf_artifact",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dxfartifact",
            ),
        ),
        migrations.AddField(
            model_name="clicherevision",
            name="placement_dxf_artifact",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dxfartifact",
            ),
        ),
        migrations.CreateModel(
            name="DxfExtractionRun",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("source_sha256", models.CharField(max_length=64)),
                ("rule_version", models.CharField(max_length=32)),
                ("parser_version", models.CharField(max_length=32)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("QUEUED", "Queued"),
                            ("RUNNING", "Running"),
                            ("SUCCEEDED", "Succeeded"),
                            ("FAILED", "Failed"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="QUEUED",
                        max_length=12,
                    ),
                ),
                ("entity_count", models.IntegerField(blank=True, null=True)),
                ("candidate_count", models.IntegerField(blank=True, null=True)),
                ("warnings", models.JSONField(default=list)),
                ("coverage_note", models.TextField(blank=True, db_default="")),
                ("error_code", models.CharField(blank=True, db_default="", max_length=64)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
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
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dxfartifact",
                    ),
                ),
                (
                    "job_run",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.jobrun",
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
                "db_table": "engineering_dxf_extraction_run",
            },
        ),
        migrations.CreateModel(
            name="DieCandidate",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("group_index", models.IntegerField()),
                ("source_entity_handles", models.JSONField(default=list)),
                ("source_aci_color", models.SmallIntegerField(blank=True, null=True)),
                ("source_layer", models.CharField(blank=True, db_default="", max_length=255)),
                ("geometry_types", models.JSONField(default=list)),
                ("member_count", models.IntegerField()),
                ("bbox_min_x", models.DecimalField(decimal_places=6, max_digits=18)),
                ("bbox_min_y", models.DecimalField(decimal_places=6, max_digits=18)),
                ("bbox_max_x", models.DecimalField(decimal_places=6, max_digits=18)),
                ("bbox_max_y", models.DecimalField(decimal_places=6, max_digits=18)),
                (
                    "bbox_unit",
                    models.CharField(
                        choices=[
                            ("UNITLESS", "Unitless (INSUNITS 0)"),
                            ("INCH", "Inch (INSUNITS 1)"),
                            ("FOOT", "Foot (INSUNITS 2)"),
                            ("MM", "Millimetre (INSUNITS 4)"),
                            ("CM", "Centimetre (INSUNITS 5)"),
                            ("M", "Metre (INSUNITS 6)"),
                            ("UNKNOWN", "Header missing or another code (warning UNITS_UNKNOWN)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("extracted_text_raw", models.JSONField(default=list)),
                ("candidate_name_normalized", models.CharField(blank=True, db_default="", max_length=255)),
                ("warnings", models.JSONField(default=list)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("EXTRACTED", "Extracted"),
                            ("NEEDS_INFO", "Needs information"),
                            ("REJECTED", "Rejected"),
                            ("TRIAGED", "Triaged (matched or proposed)"),
                            ("LINKED_TO_TRACKER", "Registered in the die register (DEC-007 C)"),
                            ("CODE_PENDING", "Code reserved, waiting for Rahkaran"),
                            ("ERP_MATCHED", "Code confirmed in Rahkaran"),
                            ("ENGINEERING_APPROVED", "Die revision approved"),
                            ("TOOL_READY", "First copy available with fit confirmed"),
                        ],
                        db_default="EXTRACTED",
                        max_length=20,
                    ),
                ),
                (
                    "triage_decision",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("REJECT", "Reject"),
                            ("NEEDS_INFO", "Needs information"),
                            ("MATCH_EXISTING", "Matches an existing die"),
                            ("PROPOSE_NEW", "Propose a new die"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_reason", models.TextField(blank=True, db_default="")),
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
                    "linked_die",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
                    ),
                ),
                (
                    "reviewed_by",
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
                    "extraction_run",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dxfextractionrun",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_die_candidate",
            },
        ),
        migrations.CreateModel(
            name="EngineeringChangeRequest",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("change_no", models.CharField(max_length=32)),
                (
                    "target_kind",
                    models.CharField(
                        choices=[
                            ("DIE_REVISION", "Die revision"),
                            ("CLICHE_REVISION", "Cliche revision"),
                            ("JIG_REVISION", "Jig revision"),
                            ("SKIVING_REVISION", "Skiving revision"),
                            ("TECHNICAL_PACKAGE", "Technical package"),
                            ("DXF_ARTIFACT", "Current DXF artifact"),
                        ],
                        max_length=20,
                    ),
                ),
                ("target_id", models.UUIDField()),
                ("reason", models.TextField()),
                ("proposed_effectivity", models.TextField(blank=True, db_default="")),
                ("impact", models.JSONField(default=dict)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("WITHDRAWN", "Withdrawn"),
                            ("IMPLEMENTED", "Implemented by a new revision"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("implemented_ref_id", models.UUIDField(blank=True, null=True)),
                ("implemented_at", models.DateTimeField(blank=True, null=True)),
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
            ],
            options={
                "db_table": "engineering_change_request",
            },
        ),
        migrations.CreateModel(
            name="Jig",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("jig_type", models.CharField(max_length=64)),
                ("name_fa", models.CharField(max_length=200)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("ACTIVE", "Active"),
                            ("REVIEW_REQUIRED", "Review required (current pattern changed)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="DRAFT",
                        max_length=16,
                    ),
                ),
                ("review_reason", models.TextField(blank=True, db_default="")),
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
                "db_table": "engineering_jig",
            },
        ),
        migrations.CreateModel(
            name="JigRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                    "jig",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.jig",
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
                        to="platform_core.jigrevision",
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
                "db_table": "engineering_jig_revision",
            },
        ),
        migrations.AddField(
            model_name="jig",
            name="current_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.jigrevision",
            ),
        ),
        migrations.CreateModel(
            name="SkivingPlan",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("piece_label", models.CharField(max_length=100)),
                ("material_ref", models.CharField(blank=True, db_default="", max_length=100)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("ACTIVE", "Active"),
                            ("REVIEW_REQUIRED", "Review required (current pattern changed)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="DRAFT",
                        max_length=16,
                    ),
                ),
                ("review_reason", models.TextField(blank=True, db_default="")),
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
                "db_table": "engineering_skiving_plan",
            },
        ),
        migrations.CreateModel(
            name="SkivingRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.skivingrevision",
                    ),
                ),
                (
                    "skiving_plan",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.skivingplan",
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
                "db_table": "engineering_skiving_revision",
            },
        ),
        migrations.CreateModel(
            name="SkivingRegion",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("seq", models.IntegerField()),
                ("region_label", models.CharField(blank=True, db_default="", max_length=100)),
                ("edge_ref", models.CharField(blank=True, db_default="", max_length=100)),
                ("skiving_kind", models.CharField(blank=True, db_default="", max_length=64)),
                ("target_f_label", models.CharField(blank=True, max_length=16, null=True)),
                (
                    "target_thickness_mm",
                    models.DecimalField(blank=True, decimal_places=3, max_digits=8, null=True),
                ),
                ("width_mm", models.DecimalField(decimal_places=3, max_digits=8)),
                ("machine_ref", models.CharField(blank=True, db_default="", max_length=100)),
                ("direction", models.CharField(blank=True, db_default="", max_length=64)),
                ("reason", models.TextField(blank=True, db_default="")),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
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
                    "revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.skivingrevision",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_skiving_region",
            },
        ),
        migrations.AddField(
            model_name="skivingplan",
            name="current_revision",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.skivingrevision",
            ),
        ),
        migrations.CreateModel(
            name="TechnicalPackage",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("package_no", models.CharField(max_length=32)),
                ("revision_no", models.IntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("UNDER_REVIEW", "Under review"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("RELEASED", "Released (BLOCKED until PHASE_04, DEC-063)"),
                            ("SUPERSEDED", "Superseded"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("released_at", models.DateTimeField(blank=True, null=True)),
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
                    "parent_package",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.technicalpackage",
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
                "db_table": "engineering_technical_package",
            },
        ),
        migrations.CreateModel(
            name="PackageItem",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "item_kind",
                    models.CharField(
                        choices=[
                            ("PATTERN_DXF", "Pattern DXF (current approved)"),
                            ("DIE_REVISION", "Die revision"),
                            ("CLICHE_REVISION", "Cliche revision"),
                            ("JIG_REVISION", "Jig revision"),
                            ("SKIVING_REVISION", "Skiving revision"),
                            ("BOM", "BOM (PHASE_04)"),
                            ("OPC", "Operation card (PHASE_04)"),
                            ("QUALITY_SPEC", "Quality spec (later phase)"),
                            ("SAMPLE_APPROVAL", "Sample approval (later phase)"),
                        ],
                        max_length=20,
                    ),
                ),
                ("ref_id", models.UUIDField(blank=True, null=True)),
                (
                    "availability",
                    models.CharField(
                        choices=[
                            ("REFERENCED", "References a revision"),
                            ("NOT_AVAILABLE_IN_PHASE_03", "Not available before its phase (C-92)"),
                        ],
                        max_length=28,
                    ),
                ),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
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
                    "skiving_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.skivingrevision",
                    ),
                ),
                (
                    "package",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.technicalpackage",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_package_item",
            },
        ),
        migrations.CreateModel(
            name="ToolFabricationRequest",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "tool_kind",
                    models.CharField(
                        choices=[
                            ("DIE", "Die (تیغه)"),
                            ("CLICHE", "Cliche (کلیشه)"),
                            ("JIG", "Jig (مقر)"),
                            ("SKIVING", "Skiving plan (لیویس)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("tool_id", models.UUIDField()),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("request_no", models.CharField(max_length=32)),
                (
                    "need_type",
                    models.CharField(
                        choices=[
                            ("NEW", "New tool"),
                            ("ADDITIONAL_COPY", "Additional copy"),
                            ("REPAIR", "Repair"),
                        ],
                        max_length=16,
                    ),
                ),
                ("quantity", models.IntegerField()),
                ("needed_by", models.DateField(blank=True, null=True)),
                ("similar_check_note", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("NEED_DRAFT", "Need drafted (Engineering)"),
                            ("NEED_APPROVED", "Need approved (Engineering approver)"),
                            ("IN_SUPPLY", "Accepted by Supply"),
                            ("IN_FABRICATION", "In fabrication (Supply follow-up)"),
                            ("READY_ANNOUNCED", "Ready announced (not a receipt, SUP-03)"),
                            ("PARTIALLY_RECEIVED", "Partially received (toolroom)"),
                            ("RECEIVED", "Received (toolroom)"),
                            ("READY_FOR_USE", "Fit confirmed, ready for use"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="NEED_DRAFT",
                        max_length=20,
                    ),
                ),
                ("supplier_ref", models.CharField(blank=True, db_default="", max_length=200)),
                ("received_quantity", models.IntegerField(db_default=0)),
                ("quarantined_quantity", models.IntegerField(db_default=0)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.TextField(blank=True, db_default="")),
                ("create_idempotency_key", models.UUIDField()),
                (
                    "accepted_by",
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
                (
                    "cliche",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.cliche",
                    ),
                ),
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
                    "die",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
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
                    "jig",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.jig",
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
                    "skiving_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.skivingrevision",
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
                "db_table": "engineering_tool_fabrication_request",
            },
        ),
        migrations.CreateModel(
            name="SupplierPromise",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("seq", models.IntegerField()),
                ("promised_date", models.DateField()),
                ("supplier_ref", models.CharField(blank=True, db_default="", max_length=200)),
                ("note", models.TextField(blank=True, db_default="")),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "fabrication_request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.toolfabricationrequest",
                    ),
                ),
            ],
            options={
                "db_table": "supply_supplier_promise",
            },
        ),
        migrations.CreateModel(
            name="FabricationFollowUp",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("ACCEPTED", "Accepted by Supply"),
                            ("FOLLOW_UP", "Follow-up note"),
                            ("READY_ANNOUNCED", "Supplier announced ready (not a receipt)"),
                        ],
                        max_length=16,
                    ),
                ),
                ("note", models.TextField(blank=True, db_default="")),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "fabrication_request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.toolfabricationrequest",
                    ),
                ),
            ],
            options={
                "db_table": "supply_fabrication_follow_up",
            },
        ),
        migrations.CreateModel(
            name="ToolInstance",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "tool_kind",
                    models.CharField(
                        choices=[
                            ("DIE", "Die (تیغه)"),
                            ("CLICHE", "Cliche (کلیشه)"),
                            ("JIG", "Jig (مقر)"),
                            ("SKIVING", "Skiving plan (لیویس)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("tool_id", models.UUIDField()),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "received_condition",
                    models.CharField(
                        choices=[
                            ("QUARANTINED", "Quarantined (not usable, not counted as ready, SUP-05)"),
                            ("AVAILABLE", "Available"),
                            ("ISSUED", "Issued to a serial"),
                            ("UNDER_REPAIR", "Under repair"),
                            ("MISSING", "Missing (back only by inspection)"),
                            ("SCRAPPED", "Scrapped"),
                        ],
                        max_length=12,
                    ),
                ),
                ("physical_tag", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "condition",
                    models.CharField(
                        choices=[
                            ("QUARANTINED", "Quarantined (not usable, not counted as ready, SUP-05)"),
                            ("AVAILABLE", "Available"),
                            ("ISSUED", "Issued to a serial"),
                            ("UNDER_REPAIR", "Under repair"),
                            ("MISSING", "Missing (back only by inspection)"),
                            ("SCRAPPED", "Scrapped"),
                        ],
                        max_length=12,
                    ),
                ),
                ("fit_confirmed", models.BooleanField(db_default=False)),
                ("fit_confirmed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "cliche",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.cliche",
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
                    "die",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
                    ),
                ),
                (
                    "fit_confirmed_by",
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
                    "issued_to_serial",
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
                    "jig",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.jig",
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
            ],
            options={
                "db_table": "toolroom_tool_instance",
            },
        ),
        migrations.CreateModel(
            name="ToolInspection",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "result_condition",
                    models.CharField(
                        choices=[
                            ("QUARANTINED", "Quarantined (not usable, not counted as ready, SUP-05)"),
                            ("AVAILABLE", "Available"),
                            ("ISSUED", "Issued to a serial"),
                            ("UNDER_REPAIR", "Under repair"),
                            ("MISSING", "Missing (back only by inspection)"),
                            ("SCRAPPED", "Scrapped"),
                        ],
                        max_length=12,
                    ),
                ),
                ("reason", models.TextField()),
                ("idempotency_key", models.UUIDField()),
                ("inspected_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "inspected_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "instance",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.toolinstance",
                    ),
                ),
            ],
            options={
                "db_table": "toolroom_tool_inspection",
            },
        ),
        migrations.CreateModel(
            name="ToolLocationProjection",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "tool_kind",
                    models.CharField(
                        choices=[
                            ("DIE", "Die (تیغه)"),
                            ("CLICHE", "Cliche (کلیشه)"),
                            ("JIG", "Jig (مقر)"),
                            ("SKIVING", "Skiving plan (لیویس)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("tool_id", models.UUIDField()),
                ("copies_total", models.IntegerField(db_default=0)),
                ("copies_available", models.IntegerField(db_default=0)),
                ("copies_quarantined", models.IntegerField(db_default=0)),
                ("copies_issued", models.IntegerField(db_default=0)),
                ("copies_under_repair", models.IntegerField(db_default=0)),
                ("copies_missing", models.IntegerField(db_default=0)),
                ("copies_scrapped", models.IntegerField(db_default=0)),
                ("locations", models.JSONField(default=list)),
                ("as_of", models.DateTimeField()),
                ("source_event_id", models.UUIDField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "engineering_tool_location_projection",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("tool_kind", "tool_id"), name="uq_engineering_tool_projection_tool"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("tool_kind__in", ["DIE", "CLICHE", "JIG", "SKIVING"])),
                        name="ck_engineering_tool_projection_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("copies_available__gte", 0),
                            ("copies_issued__gte", 0),
                            ("copies_missing__gte", 0),
                            ("copies_quarantined__gte", 0),
                            ("copies_scrapped__gte", 0),
                            ("copies_under_repair__gte", 0),
                            (
                                "copies_total",
                                django.db.models.expressions.CombinedExpression(
                                    django.db.models.expressions.CombinedExpression(
                                        django.db.models.expressions.CombinedExpression(
                                            django.db.models.expressions.CombinedExpression(
                                                django.db.models.expressions.CombinedExpression(
                                                    models.F("copies_available"),
                                                    "+",
                                                    models.F("copies_quarantined"),
                                                ),
                                                "+",
                                                models.F("copies_issued"),
                                            ),
                                            "+",
                                            models.F("copies_under_repair"),
                                        ),
                                        "+",
                                        models.F("copies_missing"),
                                    ),
                                    "+",
                                    models.F("copies_scrapped"),
                                ),
                            ),
                        ),
                        name="ck_engineering_tool_projection_counts",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("locations"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_engineering_tool_projection_locations_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_engineering_tool_projection_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ToolMovement",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("seq", models.IntegerField()),
                (
                    "movement_kind",
                    models.CharField(
                        choices=[
                            ("RECEIVE", "Received into the toolroom"),
                            ("MOVE", "Moved to another place"),
                            ("ISSUE", "Issued to a serial"),
                            ("RETURN", "Returned from the line"),
                            ("CONDITION", "Condition change (to repair / missing / scrapped)"),
                            ("INSPECTION", "Physical inspection (the only way out of MISSING / QUARANTINED)"),
                        ],
                        max_length=12,
                    ),
                ),
                (
                    "from_condition",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("QUARANTINED", "Quarantined (not usable, not counted as ready, SUP-05)"),
                            ("AVAILABLE", "Available"),
                            ("ISSUED", "Issued to a serial"),
                            ("UNDER_REPAIR", "Under repair"),
                            ("MISSING", "Missing (back only by inspection)"),
                            ("SCRAPPED", "Scrapped"),
                        ],
                        max_length=12,
                        null=True,
                    ),
                ),
                (
                    "to_condition",
                    models.CharField(
                        choices=[
                            ("QUARANTINED", "Quarantined (not usable, not counted as ready, SUP-05)"),
                            ("AVAILABLE", "Available"),
                            ("ISSUED", "Issued to a serial"),
                            ("UNDER_REPAIR", "Under repair"),
                            ("MISSING", "Missing (back only by inspection)"),
                            ("SCRAPPED", "Scrapped"),
                        ],
                        max_length=12,
                    ),
                ),
                ("reason", models.TextField(blank=True, db_default="")),
                ("idempotency_key", models.UUIDField()),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "inspection",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.toolinspection",
                    ),
                ),
                (
                    "instance",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.toolinstance",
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
            ],
            options={
                "db_table": "toolroom_tool_movement",
            },
        ),
        migrations.AddField(
            model_name="toolinstance",
            name="last_movement",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.toolmovement",
            ),
        ),
        migrations.CreateModel(
            name="ToolReceipt",
            fields=[
                (
                    "tool_kind",
                    models.CharField(
                        choices=[
                            ("DIE", "Die (تیغه)"),
                            ("CLICHE", "Cliche (کلیشه)"),
                            ("JIG", "Jig (مقر)"),
                            ("SKIVING", "Skiving plan (لیویس)"),
                        ],
                        max_length=8,
                    ),
                ),
                ("tool_id", models.UUIDField()),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("received_quantity", models.IntegerField()),
                ("quarantined_quantity", models.IntegerField(db_default=0)),
                ("note", models.TextField(blank=True, db_default="")),
                ("idempotency_key", models.UUIDField()),
                ("received_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "cliche",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.cliche",
                    ),
                ),
                (
                    "die",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.die",
                    ),
                ),
                (
                    "fabrication_request",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.toolfabricationrequest",
                    ),
                ),
                (
                    "jig",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.jig",
                    ),
                ),
                (
                    "received_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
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
            ],
            options={
                "db_table": "toolroom_tool_receipt",
            },
        ),
        migrations.AddField(
            model_name="toolinstance",
            name="receipt",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.toolreceipt",
            ),
        ),
        migrations.CreateModel(
            name="ToolroomLocation",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("name_fa", models.CharField(max_length=200)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("INACTIVE", "Inactive (never deleted)")],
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
                "db_table": "toolroom_location",
            },
        ),
        migrations.AddField(
            model_name="toolreceipt",
            name="location",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.toolroomlocation",
            ),
        ),
        migrations.AddField(
            model_name="toolmovement",
            name="from_location",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.toolroomlocation",
            ),
        ),
        migrations.AddField(
            model_name="toolmovement",
            name="to_location",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.toolroomlocation",
            ),
        ),
        migrations.AddField(
            model_name="toolinstance",
            name="location",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.toolroomlocation",
            ),
        ),
        migrations.AddField(
            model_name="toolinspection",
            name="location",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.toolroomlocation",
            ),
        ),
        migrations.AddIndex(
            model_name="clicheconflict",
            index=models.Index(fields=["cliche_code"], name="ix_eclc_code"),
        ),
        migrations.AddIndex(
            model_name="clicheconflict",
            index=models.Index(fields=["import_batch"], name="ix_eclc_batch"),
        ),
        migrations.AddIndex(
            model_name="clicheconflict",
            index=models.Index(fields=["resolved_by"], name="ix_eclc_resolved_by"),
        ),
        migrations.AddIndex(
            model_name="clicheconflict",
            index=models.Index(fields=["created_by"], name="ix_eclc_created_by"),
        ),
        migrations.AddIndex(
            model_name="clicheconflict",
            index=models.Index(fields=["updated_by"], name="ix_eclc_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "OPEN")),
                fields=("cliche_code", "kind"),
                name="uq_engineering_cliche_conflict_open",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("cliche_code", ""), _negated=True),
                    ("cliche_code", django.db.models.functions.text.Trim("cliche_code")),
                ),
                name="ck_engineering_cliche_conflict_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind", "DUPLICATE_CODE")), name="ck_engineering_cliche_conflict_kind"
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("differences"), function="jsonb_typeof", output_field=models.CharField()
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_cliche_conflict_diff_array",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["OPEN", "RESOLVED", "DISMISSED"])),
                name="ck_engineering_cliche_conflict_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("resolution__isnull", True),
                    ("resolution__in", ["KEEP_AS_SEPARATE", "ONE_IS_CORRECT", "DATA_ERROR"]),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_conflict_resolution",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("resolution__isnull", True), ("resolved_by__isnull", True), ("status", "OPEN")),
                    models.Q(
                        ("resolution__isnull", False),
                        ("resolved_at__isnull", False),
                        ("resolved_by__isnull", False),
                        ("status", "RESOLVED"),
                    ),
                    models.Q(
                        ("resolved_at__isnull", False),
                        ("resolved_by__isnull", False),
                        ("status", "DISMISSED"),
                        django.db.models.lookups.GreaterThanOrEqual(
                            django.db.models.functions.text.Length("resolution_note"), 3
                        ),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_conflict_closed",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("resolved_by__isnull", True),
                    ("created_by__isnull", True),
                    models.Q(("resolved_by", models.F("created_by")), _negated=True),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_conflict_resolver_not_raiser",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("raised_by_system", True), ("created_by__isnull", False), _connector="OR"
                ),
                name="ck_engineering_cliche_conflict_raiser",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheconflict",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_cliche_conflict_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="clicheconflictvariant",
            index=models.Index(fields=["cliche"], name="ix_eclv_cliche"),
        ),
        migrations.AddConstraint(
            model_name="clicheconflictvariant",
            constraint=models.UniqueConstraint(
                fields=("conflict", "cliche"), name="uq_engineering_cliche_variant"
            ),
        ),
        migrations.AddIndex(
            model_name="clicheartworkapproval",
            index=models.Index(fields=["cliche_revision", "decided_at"], name="ix_ccaa_revision"),
        ),
        migrations.AddIndex(
            model_name="clicheartworkapproval",
            index=models.Index(fields=["customer_evidence_document_revision"], name="ix_ccaa_evidence"),
        ),
        migrations.AddIndex(
            model_name="clicheartworkapproval",
            index=models.Index(fields=["decided_by"], name="ix_ccaa_decided_by"),
        ),
        migrations.AddConstraint(
            model_name="clicheartworkapproval",
            constraint=models.UniqueConstraint(
                condition=models.Q(("decision", "APPROVED")),
                fields=("cliche_revision",),
                name="uq_commercial_artwork_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheartworkapproval",
            constraint=models.CheckConstraint(
                condition=models.Q(("decision__in", ["APPROVED", "REJECTED"])),
                name="ck_commercial_artwork_decision",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicheartworkapproval",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("decision", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("note"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_commercial_artwork_reason",
            ),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["cliche_code"], name="ix_ecli_code"),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["brand"], name="ix_ecli_brand"),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["current_revision"], name="ix_ecli_current_rev"),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["status"], name="ix_ecli_status"),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["import_batch"], name="ix_ecli_prov_batch"),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["staging_row"], name="ix_ecli_prov_row"),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["created_by"], name="ix_ecli_created_by"),
        ),
        migrations.AddIndex(
            model_name="cliche",
            index=models.Index(fields=["updated_by"], name="ix_ecli_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "ACTIVE")),
                fields=("cliche_code",),
                name="uq_engineering_cliche_active_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("cliche_code", ""), _negated=True),
                    ("cliche_code", django.db.models.functions.text.Trim("cliche_code")),
                ),
                name="ck_engineering_cliche_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["IMPORTED_UNVERIFIED", "DISPUTED", "DRAFT", "ACTIVE", "RETIRED"])
                ),
                name="ck_engineering_cliche_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("length_mm__isnull", True), ("length_mm__gt", 0), _connector="OR"),
                    models.Q(("width_mm__isnull", True), ("width_mm__gt", 0), _connector="OR"),
                ),
                name="ck_engineering_cliche_dims_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(("source_count__isnull", True), ("source_count__gte", 0), _connector="OR"),
                name="ck_engineering_cliche_count_nonneg",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("source_dim_unit__isnull", True),
                        ("source_length__isnull", True),
                        ("source_width__isnull", True),
                    ),
                    models.Q(
                        ("source_length__isnull", False),
                        ("source_width__isnull", False),
                        ("length_mm__isnull", False),
                        ("width_mm__isnull", False),
                        models.Q(
                            models.Q(
                                (
                                    "length_mm",
                                    django.db.models.expressions.CombinedExpression(
                                        models.F("source_length"), "*", models.Value(10)
                                    ),
                                ),
                                ("source_dim_unit", "CM"),
                                (
                                    "width_mm",
                                    django.db.models.expressions.CombinedExpression(
                                        models.F("source_width"), "*", models.Value(10)
                                    ),
                                ),
                            ),
                            models.Q(
                                ("length_mm", models.F("source_length")),
                                ("source_dim_unit", "MM"),
                                ("width_mm", models.F("source_width")),
                            ),
                            _connector="OR",
                        ),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_mm_from_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "ACTIVE"), _negated=True),
                    ("current_revision__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_active_has_revision",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["IMPORTED_UNVERIFIED", "DISPUTED"]), _negated=True),
                    ("provenance_kind__in", ["IMP", "LEG"]),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_imported_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_kind__in", ["SYS", "IMP", "LEG", "EXT"])),
                name="ck_engineering_cliche_prov_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind__in", ["IMP", "LEG"]), _negated=True),
                    models.Q(("import_batch__isnull", False), ("staging_row__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_prov_imp_has_row",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    models.Q(("import_batch__isnull", True), ("staging_row__isnull", True)),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_prov_sys_no_batch",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_raw_value__isnull", True),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length("source_raw_value"), 4000
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_prov_raw_len",
            ),
        ),
        migrations.AddConstraint(
            model_name="cliche",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_cliche_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="diecoderulerevision",
            index=models.Index(fields=["activated_by"], name="ix_edcr_activated_by"),
        ),
        migrations.AddIndex(
            model_name="diecoderulerevision",
            index=models.Index(fields=["created_by"], name="ix_edcr_created_by"),
        ),
        migrations.AddIndex(
            model_name="diecoderulerevision",
            index=models.Index(fields=["updated_by"], name="ix_edcr_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.UniqueConstraint(
                fields=("code_namespace", "revision_no"), name="uq_engineering_die_rule_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "ACTIVE")),
                fields=("code_namespace",),
                name="uq_engineering_die_rule_one_active",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("code_namespace", "die_code")), name="ck_engineering_die_rule_namespace"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)), name="ck_engineering_die_rule_no_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("prefix_segment__regex", "^[0-9]{4}$")),
                name="ck_engineering_die_rule_prefix",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(
                        models.F("rule_spec"), function="jsonb_typeof", output_field=models.CharField()
                    ),
                    models.Value("object"),
                ),
                name="ck_engineering_die_rule_spec_object",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("source_workbook_sha256__regex", "^[0-9a-f]{64}$")),
                name="ck_engineering_die_rule_sha256",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("golden_matched__gte", 0),
                    ("golden_matched__lte", models.F("golden_total")),
                    ("golden_total__gte", 0),
                ),
                name="ck_engineering_die_rule_golden_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["DRAFT", "ACTIVE", "RETIRED"])),
                name="ck_engineering_die_rule_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("decision_id__regex", "^DEC-[0-9]{3}$")),
                name="ck_engineering_die_rule_decision",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["ACTIVE", "RETIRED"]), _negated=True),
                    models.Q(("activated_at__isnull", True), ("status", "RETIRED")),
                    models.Q(
                        ("activated_at__isnull", False),
                        ("activated_by__isnull", False),
                        ("created_by__isnull", False),
                        ("golden_checked_at__isnull", False),
                        ("golden_matched", models.F("golden_total")),
                        ("golden_total__gt", 0),
                        models.Q(("activated_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_rule_activation",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "RETIRED"), _negated=True),
                    ("retired_at__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_die_rule_retired_ts",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecoderulerevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_die_rule_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["rule_revision"], name="ix_edco_rule"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["product", "material"], name="ix_edco_product"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["issued_by"], name="ix_edco_issued_by"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["confirmed_by"], name="ix_edco_confirmed_by"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["status"], name="ix_edco_status"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["import_batch"], name="ix_edco_prov_batch"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["staging_row"], name="ix_edco_prov_row"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["created_by"], name="ix_edco_created_by"),
        ),
        migrations.AddIndex(
            model_name="diecode",
            index=models.Index(fields=["updated_by"], name="ix_edco_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.UniqueConstraint(
                fields=("code_namespace", "code"), name="uq_engineering_die_code_ns_code"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.UniqueConstraint(
                fields=("issue_idempotency_key",), name="uq_engineering_die_code_issue_key"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["RESERVED", "CONFIRMED"])),
                fields=("product", "material", "name_key"),
                name="uq_engineering_die_code_reuse_key",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["RESERVED", "CONFIRMED"])),
                fields=("die",),
                name="uq_engineering_die_code_one_live_per_die",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__regex", "^[0-9]{14}$")), name="ck_engineering_die_code_fmt"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(("code_namespace", "die_code")), name="ck_engineering_die_code_namespace"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["RESERVED", "CONFIRMED", "CANCELLED", "LEGACY", "DISPUTED"])
                ),
                name="ck_engineering_die_code_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("material__isnull", True), ("material__in", ["WOOD", "METAL"]), _connector="OR"
                ),
                name="ck_engineering_die_code_material",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    models.Q(
                        ("issue_idempotency_key__isnull", False),
                        ("issued_at__isnull", False),
                        ("issued_by__isnull", False),
                        ("legacy_exception", False),
                        ("material__isnull", False),
                        ("material_segment__isnull", False),
                        ("name_key__isnull", False),
                        ("prefix_segment__isnull", False),
                        ("prefix_segment__regex", "^[0-9]{4}$"),
                        ("product__isnull", False),
                        ("product_segment__isnull", False),
                        ("product_segment__regex", "^[0-9]{4}$"),
                        ("rule_revision__isnull", False),
                        ("seq_segment__isnull", False),
                        ("seq_segment__regex", "^[0-9]{2}$"),
                        ("status__in", ["RESERVED", "CONFIRMED", "CANCELLED"]),
                        ("type_segment__isnull", False),
                        ("type_segment__regex", "^[0-9]{2}$"),
                        models.Q(("seq_segment", "00"), _negated=True),
                        models.Q(
                            models.Q(("material", "WOOD"), ("material_segment", "01")),
                            models.Q(("material", "METAL"), ("material_segment", "02")),
                            _connector="OR",
                        ),
                        (
                            "code",
                            django.db.models.functions.text.Concat(
                                models.F("prefix_segment"),
                                models.F("type_segment"),
                                models.F("product_segment"),
                                models.F("material_segment"),
                                models.F("seq_segment"),
                                output_field=models.CharField(),
                            ),
                        ),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_sys_issued",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind__in", ["IMP", "LEG"]), _negated=True),
                    models.Q(
                        ("issue_idempotency_key__isnull", True),
                        ("issued_by__isnull", True),
                        ("status__in", ["LEGACY", "DISPUTED"]),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_legacy_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("legacy_exception", False), ("legacy_exception_reason__isnull", True)),
                    models.Q(
                        ("legacy_exception", True),
                        ("legacy_exception_reason__isnull", False),
                        ("provenance_kind__in", ["IMP", "LEG"]),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_legacy_exception",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("legacy_exception_reason__isnull", True),
                    (
                        "legacy_exception_reason__in",
                        [
                            "TYPE_SEGMENT_00",
                            "PRODUCT_MISMATCH",
                            "OTHER_PREFIX",
                            "TYPE_SEGMENT_UNMAPPED",
                            "SEQUENCE_IRREGULAR",
                            "OTHER",
                        ],
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_exception_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "CONFIRMED"), _negated=True),
                    models.Q(("confirmed_at__isnull", False), ("confirmed_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_confirmed_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "CANCELLED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("cancel_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_cancel_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_kind__in", ["SYS", "IMP", "LEG", "EXT"])),
                name="ck_engineering_die_code_prov_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind__in", ["IMP", "LEG"]), _negated=True),
                    models.Q(("import_batch__isnull", False), ("staging_row__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_prov_imp_has_row",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    models.Q(("import_batch__isnull", True), ("staging_row__isnull", True)),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_prov_sys_no_batch",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_raw_value__isnull", True),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length("source_raw_value"), 4000
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_code_prov_raw_len",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecode",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_die_code_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="diecodetypesegment",
            index=models.Index(fields=["product_type"], name="ix_edts_product_type"),
        ),
        migrations.AddIndex(
            model_name="diecodetypesegment",
            index=models.Index(fields=["created_by"], name="ix_edts_created_by"),
        ),
        migrations.AddIndex(
            model_name="diecodetypesegment",
            index=models.Index(fields=["updated_by"], name="ix_edts_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="diecodetypesegment",
            constraint=models.UniqueConstraint(
                fields=("rule_revision", "product_type"), name="uq_engineering_die_type_seg_type"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecodetypesegment",
            constraint=models.CheckConstraint(
                condition=models.Q(("type_segment__regex", "^[0-9]{2}$")),
                name="ck_engineering_die_type_seg_fmt",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecodetypesegment",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_die_type_seg_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="diecompatibility",
            index=models.Index(fields=["product"], name="ix_edcm_product"),
        ),
        migrations.AddIndex(
            model_name="diecompatibility",
            index=models.Index(fields=["style"], name="ix_edcm_style"),
        ),
        migrations.AddIndex(
            model_name="diecompatibility",
            index=models.Index(fields=["style_revision"], name="ix_edcm_style_rev"),
        ),
        migrations.AddIndex(
            model_name="diecompatibility",
            index=models.Index(fields=["decided_by"], name="ix_edcm_decided_by"),
        ),
        migrations.AddIndex(
            model_name="diecompatibility",
            index=models.Index(fields=["created_by"], name="ix_edcm_created_by"),
        ),
        migrations.AddIndex(
            model_name="diecompatibility",
            index=models.Index(fields=["updated_by"], name="ix_edcm_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="diecompatibility",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["PROPOSED", "APPROVED"])),
                fields=("die", "product", "style", "style_revision"),
                name="uq_engineering_die_compat_live",
                nulls_distinct=False,
            ),
        ),
        migrations.AddConstraint(
            model_name="diecompatibility",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "REJECTED", "WITHDRAWN"])),
                name="ck_engineering_die_compat_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecompatibility",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["APPROVED", "REJECTED"]), _negated=True),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_compat_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecompatibility",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_die_compat_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="die",
            index=models.Index(fields=["product", "material"], name="ix_edie_product"),
        ),
        migrations.AddIndex(
            model_name="die",
            index=models.Index(fields=["current_revision"], name="ix_edie_current_rev"),
        ),
        migrations.AddIndex(
            model_name="die",
            index=models.Index(fields=["status"], name="ix_edie_status"),
        ),
        migrations.AddIndex(
            model_name="die",
            index=models.Index(fields=["import_batch"], name="ix_edie_prov_batch"),
        ),
        migrations.AddIndex(
            model_name="die",
            index=models.Index(fields=["staging_row"], name="ix_edie_prov_row"),
        ),
        migrations.AddIndex(
            model_name="die",
            index=models.Index(fields=["created_by"], name="ix_edie_created_by"),
        ),
        migrations.AddIndex(
            model_name="die",
            index=models.Index(fields=["updated_by"], name="ix_edie_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("die_name", ""), _negated=True),
                    ("die_name", django.db.models.functions.text.Trim("die_name")),
                ),
                name="ck_engineering_die_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("material__isnull", True), ("material__in", ["WOOD", "METAL"]), _connector="OR"
                ),
                name="ck_engineering_die_material",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["DRAFT", "ACTIVE", "RETIRED", "DISPUTED"])),
                name="ck_engineering_die_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "ACTIVE"), _negated=True),
                    ("current_revision__isnull", False),
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    _connector="OR",
                ),
                name="ck_engineering_die_active_has_revision",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    ("material__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_die_sys_material",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_kind__in", ["SYS", "IMP", "LEG", "EXT"])),
                name="ck_engineering_die_prov_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind__in", ["IMP", "LEG"]), _negated=True),
                    models.Q(("import_batch__isnull", False), ("staging_row__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_die_prov_imp_has_row",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    models.Q(("import_batch__isnull", True), ("staging_row__isnull", True)),
                    _connector="OR",
                ),
                name="ck_engineering_die_prov_sys_no_batch",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_raw_value__isnull", True),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length("source_raw_value"), 4000
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_prov_raw_len",
            ),
        ),
        migrations.AddConstraint(
            model_name="die",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_die_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="dietrackerentry",
            index=models.Index(fields=["code_namespace", "die_code"], name="ix_edte_code"),
        ),
        migrations.AddIndex(
            model_name="dietrackerentry",
            index=models.Index(fields=["source_kind", "code_validation"], name="ix_edte_kind"),
        ),
        migrations.AddIndex(
            model_name="dietrackerentry",
            index=models.Index(fields=["import_batch"], name="ix_edte_prov_batch"),
        ),
        migrations.AddIndex(
            model_name="dietrackerentry",
            index=models.Index(fields=["created_by"], name="ix_edte_created_by"),
        ),
        migrations.AddIndex(
            model_name="dietrackerentry",
            index=models.Index(fields=["updated_by"], name="ix_edte_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.UniqueConstraint(
                fields=("staging_row",), name="uq_engineering_tracker_staging_row"
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_kind", "LEG")), name="ck_engineering_tracker_is_legacy"
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(("source_kind__in", ["SUPPLY_LOG", "CODE_REGISTER", "RAHKARAN_EXPORT"])),
                name="ck_engineering_tracker_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(("code_namespace", "die_code")), name="ck_engineering_tracker_namespace"
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(("die_code__regex", "^[0-9]{14}$")), name="ck_engineering_tracker_code_fmt"
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("code_validation", "VALID"),
                        ("die_code__isnull", False),
                        ("die_code_raw__isnull", False),
                    ),
                    models.Q(
                        ("code_validation", "EMPTY"),
                        ("die_code__isnull", True),
                        models.Q(("die_code_raw__isnull", True), ("die_code_raw", ""), _connector="OR"),
                    ),
                    models.Q(
                        ("code_validation__in", ["WRONG_LENGTH", "NOT_DIGITS"]),
                        ("die_code__isnull", True),
                        ("die_code_raw__isnull", False),
                        models.Q(("die_code_raw", ""), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_code_validation",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("legacy_exception", False), ("legacy_exception_reason__isnull", True)),
                    models.Q(("legacy_exception", True), ("legacy_exception_reason__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_exception_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("legacy_exception_reason__isnull", True),
                    (
                        "legacy_exception_reason__in",
                        [
                            "TYPE_SEGMENT_00",
                            "PRODUCT_MISMATCH",
                            "OTHER_PREFIX",
                            "TYPE_SEGMENT_UNMAPPED",
                            "SEQUENCE_IRREGULAR",
                            "OTHER",
                        ],
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_exception_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(("provenance_kind__in", ["SYS", "IMP", "LEG", "EXT"])),
                name="ck_engineering_tracker_prov_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind__in", ["IMP", "LEG"]), _negated=True),
                    models.Q(("import_batch__isnull", False), ("staging_row__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_prov_imp_has_row",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("provenance_kind", "SYS"), _negated=True),
                    models.Q(("import_batch__isnull", True), ("staging_row__isnull", True)),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_prov_sys_no_batch",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_raw_value__isnull", True),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length("source_raw_value"), 4000
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_prov_raw_len",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_tracker_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="dietrackerlink",
            index=models.Index(fields=["die"], name="ix_edtl_die"),
        ),
        migrations.AddIndex(
            model_name="dietrackerlink",
            index=models.Index(fields=["decided_by"], name="ix_edtl_decided_by"),
        ),
        migrations.AddIndex(
            model_name="dietrackerlink",
            index=models.Index(fields=["created_by"], name="ix_edtl_created_by"),
        ),
        migrations.AddIndex(
            model_name="dietrackerlink",
            index=models.Index(fields=["updated_by"], name="ix_edtl_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "CONFIRMED")),
                fields=("tracker_entry",),
                name="uq_engineering_tracker_link_one",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["SUGGESTED", "CONFIRMED"])),
                fields=("tracker_entry", "die"),
                name="uq_engineering_tracker_link_live_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.CheckConstraint(
                condition=models.Q(("basis__in", ["CODE_EXACT", "NAME_PRODUCT", "FILE_NAME", "MANUAL"])),
                name="ck_engineering_tracker_link_basis",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["SUGGESTED", "CONFIRMED", "REJECTED", "REVOKED"])),
                name="ck_engineering_tracker_link_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "SUGGESTED"),
                    models.Q(("decided_at__isnull", False), ("decided_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_link_decided_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["REJECTED", "REVOKED"]), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_tracker_link_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("suggested_by_system", True), ("created_by__isnull", False), _connector="OR"
                ),
                name="ck_engineering_tracker_link_suggester",
            ),
        ),
        migrations.AddConstraint(
            model_name="dietrackerlink",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_tracker_link_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="dxfartifact",
            index=models.Index(fields=["document_revision"], name="ix_edxa_doc_revision"),
        ),
        migrations.AddIndex(
            model_name="dxfartifact",
            index=models.Index(fields=["style_revision", "purpose"], name="ix_edxa_style_purpose"),
        ),
        migrations.AddIndex(
            model_name="dxfartifact",
            index=models.Index(fields=["approved_by"], name="ix_edxa_approved_by"),
        ),
        migrations.AddIndex(
            model_name="dxfartifact",
            index=models.Index(fields=["created_by"], name="ix_edxa_created_by"),
        ),
        migrations.AddIndex(
            model_name="dxfartifact",
            index=models.Index(fields=["updated_by"], name="ix_edxa_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.UniqueConstraint(fields=("sha256",), name="uq_engineering_dxf_artifact_sha256"),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "CURRENT_APPROVED")),
                fields=("style_revision", "purpose"),
                name="uq_engineering_dxf_artifact_one_current",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(("sha256__regex", "^[0-9a-f]{64}$")), name="ck_engineering_dxf_sha256_fmt"
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("original_name", ""), _negated=True),
                    ("original_name", django.db.models.functions.text.Trim("original_name")),
                ),
                name="ck_engineering_dxf_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("aliases"), function="jsonb_typeof", output_field=models.CharField()
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_dxf_aliases_array",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("purpose__in", ["PATTERN", "DIE", "JIG", "SKIVING", "CLICHE_PLACEMENT", "OTHER"])
                ),
                name="ck_engineering_dxf_purpose",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_unit__in", ["UNITLESS", "INCH", "FOOT", "MM", "CM", "M", "UNKNOWN"])
                ),
                name="ck_engineering_dxf_unit",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("insunits_code__isnull", False),
                        models.Q(
                            models.Q(("insunits_code", 0), ("source_unit", "UNITLESS")),
                            models.Q(("insunits_code", 1), ("source_unit", "INCH")),
                            models.Q(("insunits_code", 2), ("source_unit", "FOOT")),
                            models.Q(("insunits_code", 4), ("source_unit", "MM")),
                            models.Q(("insunits_code", 5), ("source_unit", "CM")),
                            models.Q(("insunits_code", 6), ("source_unit", "M")),
                            models.Q(
                                ("source_unit", "UNKNOWN"),
                                models.Q(("insunits_code__in", [0, 1, 2, 4, 5, 6]), _negated=True),
                            ),
                            _connector="OR",
                        ),
                    ),
                    models.Q(("insunits_code__isnull", True), ("source_unit", "UNKNOWN")),
                    _connector="OR",
                ),
                name="ck_engineering_dxf_unit_matches_insunits",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["REGISTERED", "CURRENT_APPROVED", "SUPERSEDED", "REJECTED"])
                ),
                name="ck_engineering_dxf_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["CURRENT_APPROVED", "SUPERSEDED"]), _negated=True),
                    models.Q(
                        ("approved_at__isnull", False),
                        ("approved_by__isnull", False),
                        ("purpose__in", ["PATTERN", "DIE", "JIG", "SKIVING"]),
                        ("style_revision__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_dxf_approved_scope",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "SUPERSEDED"), _negated=True),
                    ("superseded_at__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_dxf_superseded_ts",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("rejected_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_dxf_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfartifact",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_dxf_artifact_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="dierevision",
            index=models.Index(fields=["dxf_artifact"], name="ix_edrv_dxf"),
        ),
        migrations.AddIndex(
            model_name="dierevision",
            index=models.Index(fields=["parent_revision"], name="ix_edrv_parent"),
        ),
        migrations.AddIndex(
            model_name="dierevision",
            index=models.Index(fields=["submitted_by"], name="ix_edrv_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="dierevision",
            index=models.Index(fields=["decided_by"], name="ix_edrv_decided_by"),
        ),
        migrations.AddIndex(
            model_name="dierevision",
            index=models.Index(fields=["created_by"], name="ix_edrv_created_by"),
        ),
        migrations.AddIndex(
            model_name="dierevision",
            index=models.Index(fields=["updated_by"], name="ix_edrv_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.UniqueConstraint(
                fields=("die", "revision_no"), name="uq_engineering_die_revision_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("die",),
                name="uq_engineering_die_revision_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)), name="ck_engineering_die_revision_no_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"])
                ),
                name="ck_engineering_die_revision_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_die_revision_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_revision_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_die_revision_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]), _negated=True),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_revision_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_die_revision_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_die_revision_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("status", "DRAFT"), ("dxf_artifact__isnull", False), _connector="OR"),
                name="ck_engineering_die_revision_submit_has_dxf",
            ),
        ),
        migrations.AddConstraint(
            model_name="dierevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("length_mm__isnull", True), ("length_mm__gt", 0), _connector="OR"),
                    models.Q(("width_mm__isnull", True), ("width_mm__gt", 0), _connector="OR"),
                    models.Q(("tolerance_mm__isnull", True), ("tolerance_mm__gte", 0), _connector="OR"),
                ),
                name="ck_engineering_die_revision_dims",
            ),
        ),
        migrations.AddIndex(
            model_name="clicherevision",
            index=models.Index(fields=["artwork_document_revision"], name="ix_eclr_artwork"),
        ),
        migrations.AddIndex(
            model_name="clicherevision",
            index=models.Index(fields=["placement_dxf_artifact"], name="ix_eclr_placement"),
        ),
        migrations.AddIndex(
            model_name="clicherevision",
            index=models.Index(fields=["parent_revision"], name="ix_eclr_parent"),
        ),
        migrations.AddIndex(
            model_name="clicherevision",
            index=models.Index(fields=["submitted_by"], name="ix_eclr_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="clicherevision",
            index=models.Index(fields=["decided_by"], name="ix_eclr_decided_by"),
        ),
        migrations.AddIndex(
            model_name="clicherevision",
            index=models.Index(fields=["created_by"], name="ix_eclr_created_by"),
        ),
        migrations.AddIndex(
            model_name="clicherevision",
            index=models.Index(fields=["updated_by"], name="ix_eclr_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.UniqueConstraint(
                fields=("cliche", "revision_no"), name="uq_engineering_cliche_revision_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("cliche",),
                name="uq_engineering_cliche_revision_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)), name="ck_engineering_cliche_revision_no_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"])
                ),
                name="ck_engineering_cliche_revision_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_cliche_revision_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_revision_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_revision_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]), _negated=True),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_revision_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_revision_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_cliche_revision_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("customer_approval__in", ["NOT_REQUESTED", "PENDING", "APPROVED", "REJECTED"])
                ),
                name="ck_engineering_cliche_revision_customer",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("customer_approval", "NOT_REQUESTED"),
                    ("status__in", ["APPROVED", "SUPERSEDED"]),
                    _connector="OR",
                ),
                name="ck_engineering_cliche_revision_customer_after_eng",
            ),
        ),
        migrations.AddConstraint(
            model_name="clicherevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("length_mm__isnull", True), ("length_mm__gt", 0), _connector="OR"),
                    models.Q(("width_mm__isnull", True), ("width_mm__gt", 0), _connector="OR"),
                ),
                name="ck_engineering_cliche_revision_dims",
            ),
        ),
        migrations.AddIndex(
            model_name="dxfextractionrun",
            index=models.Index(fields=["job_run"], name="ix_edxr_job_run"),
        ),
        migrations.AddIndex(
            model_name="dxfextractionrun",
            index=models.Index(fields=["state", "created_at"], name="ix_edxr_state"),
        ),
        migrations.AddIndex(
            model_name="dxfextractionrun",
            index=models.Index(fields=["created_by"], name="ix_edxr_created_by"),
        ),
        migrations.AddIndex(
            model_name="dxfextractionrun",
            index=models.Index(fields=["updated_by"], name="ix_edxr_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.UniqueConstraint(
                fields=("dxf_artifact", "rule_version", "parser_version"), name="uq_engineering_dxf_run_input"
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("source_sha256__regex", "^[0-9a-f]{64}$")),
                name="ck_engineering_dxf_run_sha256_fmt",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("rule_version__regex", "^[A-Z][A-Z0-9_]{2,31}$")),
                name="ck_engineering_dxf_run_rule_fmt",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("parser_version", ""), _negated=True),
                    ("parser_version", django.db.models.functions.text.Trim("parser_version")),
                ),
                name="ck_engineering_dxf_run_parser",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("state__in", ["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"])),
                name="ck_engineering_dxf_run_state",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("entity_count__isnull", True), ("entity_count__gte", 0), _connector="OR"),
                    models.Q(("candidate_count__isnull", True), ("candidate_count__gte", 0), _connector="OR"),
                ),
                name="ck_engineering_dxf_run_counts_nonneg",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("warnings"), function="jsonb_typeof", output_field=models.CharField()
                        ),
                        models.Value("array"),
                    )
                ),
                name="ck_engineering_dxf_run_warnings_array",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("state", "SUCCEEDED"), _negated=True),
                    models.Q(
                        ("candidate_count__isnull", False),
                        ("entity_count__isnull", False),
                        ("finished_at__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_dxf_run_succeeded_counts",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("state", "FAILED"), _negated=True),
                    models.Q(("finished_at__isnull", False), models.Q(("error_code", ""), _negated=True)),
                    _connector="OR",
                ),
                name="ck_engineering_dxf_run_failed_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("error_code", ""), ("error_code__regex", "^[A-Z][A-Z0-9_]{2,63}$"), _connector="OR"
                ),
                name="ck_engineering_dxf_run_error_fmt",
            ),
        ),
        migrations.AddConstraint(
            model_name="dxfextractionrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_dxf_run_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="diecandidate",
            index=models.Index(fields=["linked_die"], name="ix_edca_linked_die"),
        ),
        migrations.AddIndex(
            model_name="diecandidate",
            index=models.Index(fields=["reviewed_by"], name="ix_edca_reviewed_by"),
        ),
        migrations.AddIndex(
            model_name="diecandidate",
            index=models.Index(fields=["status"], name="ix_edca_status"),
        ),
        migrations.AddIndex(
            model_name="diecandidate",
            index=models.Index(fields=["created_by"], name="ix_edca_created_by"),
        ),
        migrations.AddIndex(
            model_name="diecandidate",
            index=models.Index(fields=["updated_by"], name="ix_edca_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.UniqueConstraint(
                fields=("extraction_run", "group_index"), name="uq_engineering_candidate_group"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(("group_index__gte", 0)), name="ck_engineering_candidate_group_nonneg"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(("member_count__gte", 1)), name="ck_engineering_candidate_members_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("source_entity_handles"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    ),
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("geometry_types"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    ),
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("extracted_text_raw"),
                            function="jsonb_typeof",
                            output_field=models.CharField(),
                        ),
                        models.Value("array"),
                    ),
                    django.db.models.lookups.Exact(
                        models.Func(
                            models.F("warnings"), function="jsonb_typeof", output_field=models.CharField()
                        ),
                        models.Value("array"),
                    ),
                ),
                name="ck_engineering_candidate_arrays",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("bbox_min_x__lte", models.F("bbox_max_x")), ("bbox_min_y__lte", models.F("bbox_max_y"))
                ),
                name="ck_engineering_candidate_bbox_order",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("bbox_unit__in", ["UNITLESS", "INCH", "FOOT", "MM", "CM", "M", "UNKNOWN"])
                ),
                name="ck_engineering_candidate_unit",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("source_aci_color__isnull", True),
                    models.Q(("source_aci_color__gte", 0), ("source_aci_color__lte", 257)),
                    _connector="OR",
                ),
                name="ck_engineering_candidate_aci_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        [
                            "EXTRACTED",
                            "NEEDS_INFO",
                            "REJECTED",
                            "TRIAGED",
                            "LINKED_TO_TRACKER",
                            "CODE_PENDING",
                            "ERP_MATCHED",
                            "ENGINEERING_APPROVED",
                            "TOOL_READY",
                        ],
                    )
                ),
                name="ck_engineering_candidate_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("triage_decision__isnull", True),
                    ("triage_decision__in", ["REJECT", "NEEDS_INFO", "MATCH_EXISTING", "PROPOSE_NEW"]),
                    _connector="OR",
                ),
                name="ck_engineering_candidate_triage",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "EXTRACTED"), ("triage_decision__isnull", True)),
                    models.Q(
                        models.Q(("status", "EXTRACTED"), _negated=True), ("triage_decision__isnull", False)
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_candidate_triaged_has_decision",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("triage_decision__in", ["MATCH_EXISTING", "PROPOSE_NEW"]), _negated=True),
                    ("linked_die__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_candidate_match_has_die",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("triage_decision__isnull", True),
                    models.Q(("reviewed_at__isnull", False), ("reviewed_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_candidate_reviewed_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("triage_decision__in", ["REJECT", "NEEDS_INFO"]), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("review_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_candidate_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="diecandidate",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_candidate_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="engineeringchangerequest",
            index=models.Index(fields=["target_kind", "target_id"], name="ix_eecr_target"),
        ),
        migrations.AddIndex(
            model_name="engineeringchangerequest",
            index=models.Index(fields=["decided_by"], name="ix_eecr_decided_by"),
        ),
        migrations.AddIndex(
            model_name="engineeringchangerequest",
            index=models.Index(fields=["created_by"], name="ix_eecr_created_by"),
        ),
        migrations.AddIndex(
            model_name="engineeringchangerequest",
            index=models.Index(fields=["updated_by"], name="ix_eecr_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.UniqueConstraint(fields=("change_no",), name="uq_engineering_ecr_no"),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["DRAFT", "SUBMITTED", "APPROVED"])),
                fields=("target_kind", "target_id"),
                name="uq_engineering_ecr_one_open_per_target",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("change_no", ""), _negated=True),
                    ("change_no", django.db.models.functions.text.Trim("change_no")),
                ),
                name="ck_engineering_ecr_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "target_kind__in",
                        [
                            "DIE_REVISION",
                            "CLICHE_REVISION",
                            "JIG_REVISION",
                            "SKIVING_REVISION",
                            "TECHNICAL_PACKAGE",
                            "DXF_ARTIFACT",
                        ],
                    )
                ),
                name="ck_engineering_ecr_target_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("reason"), 3
                    )
                ),
                name="ck_engineering_ecr_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=django.db.models.lookups.Exact(
                    models.Func(models.F("impact"), function="jsonb_typeof", output_field=models.CharField()),
                    models.Value("object"),
                ),
                name="ck_engineering_ecr_impact_object",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "WITHDRAWN", "IMPLEMENTED"])
                ),
                name="ck_engineering_ecr_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "WITHDRAWN"]), ("submitted_at__isnull", False), _connector="OR"
                ),
                name="ck_engineering_ecr_submitted_ts",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["APPROVED", "REJECTED", "IMPLEMENTED"]), _negated=True),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_ecr_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "IMPLEMENTED"), _negated=True),
                    models.Q(("implemented_at__isnull", False), ("implemented_ref_id__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_ecr_implemented_ref",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["REJECTED", "WITHDRAWN"]), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_ecr_closed_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="engineeringchangerequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_ecr_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="jigrevision",
            index=models.Index(fields=["dxf_artifact"], name="ix_ejgr_dxf"),
        ),
        migrations.AddIndex(
            model_name="jigrevision",
            index=models.Index(fields=["pattern_dxf_artifact"], name="ix_ejgr_pattern"),
        ),
        migrations.AddIndex(
            model_name="jigrevision",
            index=models.Index(fields=["parent_revision"], name="ix_ejgr_parent"),
        ),
        migrations.AddIndex(
            model_name="jigrevision",
            index=models.Index(fields=["submitted_by"], name="ix_ejgr_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="jigrevision",
            index=models.Index(fields=["decided_by"], name="ix_ejgr_decided_by"),
        ),
        migrations.AddIndex(
            model_name="jigrevision",
            index=models.Index(fields=["created_by"], name="ix_ejgr_created_by"),
        ),
        migrations.AddIndex(
            model_name="jigrevision",
            index=models.Index(fields=["updated_by"], name="ix_ejgr_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.UniqueConstraint(
                fields=("jig", "revision_no"), name="uq_engineering_jig_revision_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("jig",),
                name="uq_engineering_jig_revision_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)), name="ck_engineering_jig_revision_no_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"])
                ),
                name="ck_engineering_jig_revision_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_jig_revision_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_jig_revision_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_jig_revision_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]), _negated=True),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_jig_revision_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_jig_revision_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_jig_revision_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="jigrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("dxf_artifact__isnull", False), ("pattern_dxf_artifact__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_jig_revision_submit_has_dxf",
            ),
        ),
        migrations.AddIndex(
            model_name="jig",
            index=models.Index(fields=["style_revision"], name="ix_ejig_style_rev"),
        ),
        migrations.AddIndex(
            model_name="jig",
            index=models.Index(fields=["current_revision"], name="ix_ejig_current_rev"),
        ),
        migrations.AddIndex(
            model_name="jig",
            index=models.Index(fields=["created_by"], name="ix_ejig_created_by"),
        ),
        migrations.AddIndex(
            model_name="jig",
            index=models.Index(fields=["updated_by"], name="ix_ejig_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="jig",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("jig_type", ""), _negated=True),
                    ("jig_type", django.db.models.functions.text.Trim("jig_type")),
                ),
                name="ck_engineering_jig_type",
            ),
        ),
        migrations.AddConstraint(
            model_name="jig",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("name_fa", ""), _negated=True),
                    ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                ),
                name="ck_engineering_jig_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="jig",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["DRAFT", "ACTIVE", "REVIEW_REQUIRED", "RETIRED"])),
                name="ck_engineering_jig_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="jig",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["ACTIVE", "REVIEW_REQUIRED"]), _negated=True),
                    ("current_revision__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_jig_active_has_revision",
            ),
        ),
        migrations.AddConstraint(
            model_name="jig",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_jig_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="skivingrevision",
            index=models.Index(fields=["dxf_artifact"], name="ix_eskr_dxf"),
        ),
        migrations.AddIndex(
            model_name="skivingrevision",
            index=models.Index(fields=["parent_revision"], name="ix_eskr_parent"),
        ),
        migrations.AddIndex(
            model_name="skivingrevision",
            index=models.Index(fields=["submitted_by"], name="ix_eskr_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="skivingrevision",
            index=models.Index(fields=["decided_by"], name="ix_eskr_decided_by"),
        ),
        migrations.AddIndex(
            model_name="skivingrevision",
            index=models.Index(fields=["created_by"], name="ix_eskr_created_by"),
        ),
        migrations.AddIndex(
            model_name="skivingrevision",
            index=models.Index(fields=["updated_by"], name="ix_eskr_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.UniqueConstraint(
                fields=("skiving_plan", "revision_no"), name="uq_engineering_skiving_revision_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("skiving_plan",),
                name="uq_engineering_skiving_revision_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)), name="ck_engineering_skiving_revision_no_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"])
                ),
                name="ck_engineering_skiving_revision_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_skiving_revision_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_skiving_revision_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_skiving_revision_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]), _negated=True),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_skiving_revision_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_skiving_revision_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingrevision",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_skiving_revision_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="skivingregion",
            index=models.Index(fields=["created_by"], name="ix_eskg_created_by"),
        ),
        migrations.AddConstraint(
            model_name="skivingregion",
            constraint=models.UniqueConstraint(
                fields=("revision", "seq"), name="uq_engineering_skiving_region_seq"
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingregion",
            constraint=models.CheckConstraint(
                condition=models.Q(("seq__gte", 1)), name="ck_engineering_skiving_region_seq_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingregion",
            constraint=models.CheckConstraint(
                condition=models.Q(("width_mm__gt", 0)), name="ck_engineering_skiving_region_width_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingregion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("target_thickness_mm__isnull", True), ("target_thickness_mm__gt", 0), _connector="OR"
                ),
                name="ck_engineering_skiving_region_thickness_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingregion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("target_f_label__isnull", True),
                    models.Q(
                        models.Q(("target_f_label", ""), _negated=True),
                        ("target_f_label", django.db.models.functions.text.Trim("target_f_label")),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_skiving_region_f_label",
            ),
        ),
        migrations.AddIndex(
            model_name="skivingplan",
            index=models.Index(fields=["current_revision"], name="ix_eskp_current_rev"),
        ),
        migrations.AddIndex(
            model_name="skivingplan",
            index=models.Index(fields=["created_by"], name="ix_eskp_created_by"),
        ),
        migrations.AddIndex(
            model_name="skivingplan",
            index=models.Index(fields=["updated_by"], name="ix_eskp_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="skivingplan",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "RETIRED"), _negated=True),
                fields=("style_revision", "piece_label"),
                name="uq_engineering_skiving_plan_piece",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingplan",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("piece_label", ""), _negated=True),
                    ("piece_label", django.db.models.functions.text.Trim("piece_label")),
                ),
                name="ck_engineering_skiving_piece",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingplan",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["DRAFT", "ACTIVE", "REVIEW_REQUIRED", "RETIRED"])),
                name="ck_engineering_skiving_plan_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingplan",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["ACTIVE", "REVIEW_REQUIRED"]), _negated=True),
                    ("current_revision__isnull", False),
                    _connector="OR",
                ),
                name="ck_engineering_skiving_plan_active_has_revision",
            ),
        ),
        migrations.AddConstraint(
            model_name="skivingplan",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_skiving_plan_row_version_pos",
            ),
        ),
        migrations.AddIndex(
            model_name="technicalpackage",
            index=models.Index(fields=["parent_package"], name="ix_etpk_parent"),
        ),
        migrations.AddIndex(
            model_name="technicalpackage",
            index=models.Index(fields=["decided_by"], name="ix_etpk_decided_by"),
        ),
        migrations.AddIndex(
            model_name="technicalpackage",
            index=models.Index(fields=["released_by"], name="ix_etpk_released_by"),
        ),
        migrations.AddIndex(
            model_name="technicalpackage",
            index=models.Index(fields=["created_by"], name="ix_etpk_created_by"),
        ),
        migrations.AddIndex(
            model_name="technicalpackage",
            index=models.Index(fields=["updated_by"], name="ix_etpk_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.UniqueConstraint(fields=("package_no",), name="uq_engineering_package_no"),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.UniqueConstraint(
                fields=("style_revision", "revision_no"), name="uq_engineering_package_revision"
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "RELEASED")),
                fields=("style_revision",),
                name="uq_engineering_package_one_released",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("package_no", ""), _negated=True),
                    ("package_no", django.db.models.functions.text.Trim("package_no")),
                ),
                name="ck_engineering_package_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)), name="ck_engineering_package_revision_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["DRAFT", "UNDER_REVIEW", "APPROVED", "REJECTED", "RELEASED", "SUPERSEDED"],
                    )
                ),
                name="ck_engineering_package_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_package", models.F("id")), _negated=True),
                name="ck_engineering_package_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(("status", "DRAFT"), ("submitted_at__isnull", False), _connector="OR"),
                name="ck_engineering_package_submitted_ts",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status__in", ["APPROVED", "REJECTED", "RELEASED", "SUPERSEDED"]), _negated=True
                    ),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_package_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_package_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("released_at__isnull", True), ("released_by__isnull", True)),
                    models.Q(("released_at__isnull", False), ("released_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_package_released_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="technicalpackage",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_package_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="packageitem",
            index=models.Index(fields=["dxf_artifact"], name="ix_etpi_dxf"),
        ),
        migrations.AddIndex(
            model_name="packageitem",
            index=models.Index(fields=["die_revision"], name="ix_etpi_die_rev"),
        ),
        migrations.AddIndex(
            model_name="packageitem",
            index=models.Index(fields=["cliche_revision"], name="ix_etpi_cliche_rev"),
        ),
        migrations.AddIndex(
            model_name="packageitem",
            index=models.Index(fields=["jig_revision"], name="ix_etpi_jig_rev"),
        ),
        migrations.AddIndex(
            model_name="packageitem",
            index=models.Index(fields=["skiving_revision"], name="ix_etpi_skiving_rev"),
        ),
        migrations.AddIndex(
            model_name="packageitem",
            index=models.Index(fields=["created_by"], name="ix_etpi_created_by"),
        ),
        migrations.AddConstraint(
            model_name="packageitem",
            constraint=models.UniqueConstraint(
                fields=("package", "item_kind", "ref_id"),
                name="uq_engineering_package_item",
                nulls_distinct=False,
            ),
        ),
        migrations.AddConstraint(
            model_name="packageitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "item_kind__in",
                        [
                            "PATTERN_DXF",
                            "DIE_REVISION",
                            "CLICHE_REVISION",
                            "JIG_REVISION",
                            "SKIVING_REVISION",
                            "BOM",
                            "OPC",
                            "QUALITY_SPEC",
                            "SAMPLE_APPROVAL",
                        ],
                    )
                ),
                name="ck_engineering_package_item_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="packageitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("availability__in", ["REFERENCED", "NOT_AVAILABLE_IN_PHASE_03"])),
                name="ck_engineering_package_item_availability",
            ),
        ),
        migrations.AddConstraint(
            model_name="packageitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "ref_id",
                        django.db.models.functions.comparison.Coalesce(
                            "dxf_artifact",
                            "die_revision",
                            "cliche_revision",
                            "jig_revision",
                            "skiving_revision",
                        ),
                    ),
                    models.Q(
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                        ("dxf_artifact__isnull", True),
                        ("jig_revision__isnull", True),
                        ("ref_id__isnull", True),
                        ("skiving_revision__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_package_item_ref_id",
            ),
        ),
        migrations.AddConstraint(
            model_name="packageitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("availability", "NOT_AVAILABLE_IN_PHASE_03"),
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                        ("dxf_artifact__isnull", True),
                        ("item_kind__in", ["BOM", "OPC", "QUALITY_SPEC", "SAMPLE_APPROVAL"]),
                        ("jig_revision__isnull", True),
                        ("ref_id__isnull", True),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("availability", "REFERENCED"),
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                        ("dxf_artifact__isnull", False),
                        ("item_kind", "PATTERN_DXF"),
                        ("jig_revision__isnull", True),
                        ("ref_id__isnull", False),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("availability", "REFERENCED"),
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", False),
                        ("dxf_artifact__isnull", True),
                        ("item_kind", "DIE_REVISION"),
                        ("jig_revision__isnull", True),
                        ("ref_id__isnull", False),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("availability", "REFERENCED"),
                        ("cliche_revision__isnull", False),
                        ("die_revision__isnull", True),
                        ("dxf_artifact__isnull", True),
                        ("item_kind", "CLICHE_REVISION"),
                        ("jig_revision__isnull", True),
                        ("ref_id__isnull", False),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("availability", "REFERENCED"),
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                        ("dxf_artifact__isnull", True),
                        ("item_kind", "JIG_REVISION"),
                        ("jig_revision__isnull", False),
                        ("ref_id__isnull", False),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("availability", "REFERENCED"),
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                        ("dxf_artifact__isnull", True),
                        ("item_kind", "SKIVING_REVISION"),
                        ("jig_revision__isnull", True),
                        ("ref_id__isnull", False),
                        ("skiving_revision__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_package_item_ref_by_kind",
            ),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["die"], name="ix_etfr_die"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["cliche"], name="ix_etfr_cliche"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["jig"], name="ix_etfr_jig"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["skiving_plan"], name="ix_etfr_skiving"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["tool_kind", "tool_id"], name="ix_etfr_tool"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["die_revision"], name="ix_etfr_die_rev"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["cliche_revision"], name="ix_etfr_cliche_rev"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["jig_revision"], name="ix_etfr_jig_rev"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["skiving_revision"], name="ix_etfr_skiving_rev"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["status"], name="ix_etfr_status"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["approved_by"], name="ix_etfr_approved_by"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["accepted_by"], name="ix_etfr_accepted_by"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["created_by"], name="ix_etfr_created_by"),
        ),
        migrations.AddIndex(
            model_name="toolfabricationrequest",
            index=models.Index(fields=["updated_by"], name="ix_etfr_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.UniqueConstraint(fields=("request_no",), name="uq_engineering_fab_request_no"),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.UniqueConstraint(
                fields=("create_idempotency_key",), name="uq_engineering_fab_request_key"
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["READY_FOR_USE", "CANCELLED"]), _negated=True),
                fields=("tool_kind", "tool_id", "need_type"),
                name="uq_engineering_fab_request_one_open",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("tool_kind__in", ["DIE", "CLICHE", "JIG", "SKIVING"])),
                name="ck_engineering_fab_request_tool_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", False),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "DIE"),
                        ("tool_id", models.F("die")),
                    ),
                    models.Q(
                        ("cliche__isnull", False),
                        ("die__isnull", True),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "CLICHE"),
                        ("tool_id", models.F("cliche")),
                    ),
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", True),
                        ("jig__isnull", False),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "JIG"),
                        ("tool_id", models.F("jig")),
                    ),
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", True),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", False),
                        ("tool_kind", "SKIVING"),
                        ("tool_id", models.F("skiving_plan")),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_fab_request_tool_ref",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("die_revision__isnull", False),
                        ("tool_kind", "DIE"),
                        ("cliche_revision__isnull", True),
                        ("jig_revision__isnull", True),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("cliche_revision__isnull", False),
                        ("tool_kind", "CLICHE"),
                        ("die_revision__isnull", True),
                        ("jig_revision__isnull", True),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("jig_revision__isnull", False),
                        ("tool_kind", "JIG"),
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                        ("skiving_revision__isnull", True),
                    ),
                    models.Q(
                        ("skiving_revision__isnull", False),
                        ("tool_kind", "SKIVING"),
                        ("cliche_revision__isnull", True),
                        ("die_revision__isnull", True),
                        ("jig_revision__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_fab_request_revision_ref",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("request_no", ""), _negated=True),
                    ("request_no", django.db.models.functions.text.Trim("request_no")),
                ),
                name="ck_engineering_fab_request_no",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("need_type__in", ["NEW", "ADDITIONAL_COPY", "REPAIR"])),
                name="ck_engineering_fab_request_need",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("quantity__gt", 0)), name="ck_engineering_fab_request_qty_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        [
                            "NEED_DRAFT",
                            "NEED_APPROVED",
                            "IN_SUPPLY",
                            "IN_FABRICATION",
                            "READY_ANNOUNCED",
                            "PARTIALLY_RECEIVED",
                            "RECEIVED",
                            "READY_FOR_USE",
                            "CANCELLED",
                        ],
                    )
                ),
                name="ck_engineering_fab_request_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("quarantined_quantity__gte", 0),
                    ("received_quantity__gte", 0),
                    (
                        "quantity__gte",
                        django.db.models.expressions.CombinedExpression(
                            models.F("received_quantity"), "+", models.F("quarantined_quantity")
                        ),
                    ),
                ),
                name="ck_engineering_fab_request_received_le_qty",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["NEED_DRAFT", "CANCELLED"]),
                    models.Q(
                        ("approved_at__isnull", False),
                        ("approved_by__isnull", False),
                        ("created_by__isnull", False),
                        models.Q(("approved_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_fab_request_approved_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["NEED_DRAFT", "NEED_APPROVED", "CANCELLED"]),
                    models.Q(("accepted_at__isnull", False), ("accepted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_fab_request_accepted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "CANCELLED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("cancel_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_fab_request_cancel_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolfabricationrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_engineering_fab_request_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="supplierpromise",
            index=models.Index(fields=["recorded_by"], name="ix_sspr_recorded_by"),
        ),
        migrations.AddConstraint(
            model_name="supplierpromise",
            constraint=models.UniqueConstraint(
                fields=("fabrication_request", "seq"), name="uq_supply_promise_seq"
            ),
        ),
        migrations.AddConstraint(
            model_name="supplierpromise",
            constraint=models.CheckConstraint(
                condition=models.Q(("seq__gte", 1)), name="ck_supply_promise_seq_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="fabricationfollowup",
            index=models.Index(fields=["fabrication_request", "recorded_at"], name="ix_sfup_request"),
        ),
        migrations.AddIndex(
            model_name="fabricationfollowup",
            index=models.Index(fields=["recorded_by"], name="ix_sfup_recorded_by"),
        ),
        migrations.AddConstraint(
            model_name="fabricationfollowup",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind__in", ["ACCEPTED", "FOLLOW_UP", "READY_ANNOUNCED"])),
                name="ck_supply_follow_up_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="fabricationfollowup",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("kind", "FOLLOW_UP"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("note"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_supply_follow_up_note",
            ),
        ),
        migrations.AddIndex(
            model_name="toolroomlocation",
            index=models.Index(fields=["created_by"], name="ix_tloc_created_by"),
        ),
        migrations.AddIndex(
            model_name="toolroomlocation",
            index=models.Index(fields=["updated_by"], name="ix_tloc_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="toolroomlocation",
            constraint=models.UniqueConstraint(fields=("code",), name="uq_toolroom_location_code"),
        ),
        migrations.AddConstraint(
            model_name="toolroomlocation",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__regex", "^[A-Z0-9][A-Z0-9_-]{0,31}$")),
                name="ck_toolroom_location_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolroomlocation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("name_fa", ""), _negated=True),
                    ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                ),
                name="ck_toolroom_location_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolroomlocation",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "INACTIVE"])), name="ck_toolroom_location_status"
            ),
        ),
        migrations.AddConstraint(
            model_name="toolroomlocation",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_toolroom_location_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["die"], name="ix_trcp_die"),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["cliche"], name="ix_trcp_cliche"),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["jig"], name="ix_trcp_jig"),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["skiving_plan"], name="ix_trcp_skiving"),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["tool_kind", "tool_id"], name="ix_trcp_tool"),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["fabrication_request"], name="ix_trcp_request"),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["location"], name="ix_trcp_location"),
        ),
        migrations.AddIndex(
            model_name="toolreceipt",
            index=models.Index(fields=["received_by"], name="ix_trcp_received_by"),
        ),
        migrations.AddConstraint(
            model_name="toolreceipt",
            constraint=models.UniqueConstraint(fields=("idempotency_key",), name="uq_toolroom_receipt_key"),
        ),
        migrations.AddConstraint(
            model_name="toolreceipt",
            constraint=models.CheckConstraint(
                condition=models.Q(("tool_kind__in", ["DIE", "CLICHE", "JIG", "SKIVING"])),
                name="ck_toolroom_receipt_tool_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolreceipt",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", False),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "DIE"),
                        ("tool_id", models.F("die")),
                    ),
                    models.Q(
                        ("cliche__isnull", False),
                        ("die__isnull", True),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "CLICHE"),
                        ("tool_id", models.F("cliche")),
                    ),
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", True),
                        ("jig__isnull", False),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "JIG"),
                        ("tool_id", models.F("jig")),
                    ),
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", True),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", False),
                        ("tool_kind", "SKIVING"),
                        ("tool_id", models.F("skiving_plan")),
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_receipt_tool_ref",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolreceipt",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("quarantined_quantity__gte", 0),
                    ("received_quantity__gt", 0),
                    ("quarantined_quantity__lte", models.F("received_quantity")),
                ),
                name="ck_toolroom_receipt_quantities",
            ),
        ),
        migrations.AddIndex(
            model_name="toolmovement",
            index=models.Index(fields=["from_location"], name="ix_tmov_from"),
        ),
        migrations.AddIndex(
            model_name="toolmovement",
            index=models.Index(fields=["to_location"], name="ix_tmov_to"),
        ),
        migrations.AddIndex(
            model_name="toolmovement",
            index=models.Index(fields=["serial"], name="ix_tmov_serial"),
        ),
        migrations.AddIndex(
            model_name="toolmovement",
            index=models.Index(fields=["inspection"], name="ix_tmov_inspection"),
        ),
        migrations.AddIndex(
            model_name="toolmovement",
            index=models.Index(fields=["recorded_by"], name="ix_tmov_recorded_by"),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.UniqueConstraint(fields=("instance", "seq"), name="uq_toolroom_movement_seq"),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.UniqueConstraint(fields=("idempotency_key",), name="uq_toolroom_movement_key"),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(("seq__gte", 1)), name="ck_toolroom_movement_seq_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("movement_kind__in", ["RECEIVE", "MOVE", "ISSUE", "RETURN", "CONDITION", "INSPECTION"])
                ),
                name="ck_toolroom_movement_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "to_condition__in",
                        ["QUARANTINED", "AVAILABLE", "ISSUED", "UNDER_REPAIR", "MISSING", "SCRAPPED"],
                    ),
                    models.Q(
                        ("from_condition__isnull", True),
                        (
                            "from_condition__in",
                            ["QUARANTINED", "AVAILABLE", "ISSUED", "UNDER_REPAIR", "MISSING", "SCRAPPED"],
                        ),
                        _connector="OR",
                    ),
                ),
                name="ck_toolroom_movement_conditions",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("from_condition__isnull", True),
                        ("from_location__isnull", True),
                        ("movement_kind", "RECEIVE"),
                        ("seq", 1),
                    ),
                    models.Q(
                        models.Q(("movement_kind", "RECEIVE"), _negated=True),
                        ("from_condition__isnull", False),
                        ("seq__gt", 1),
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_movement_receive_first",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("movement_kind", "ISSUE"), _negated=True),
                    models.Q(("serial__isnull", False), ("to_condition", "ISSUED")),
                    _connector="OR",
                ),
                name="ck_toolroom_movement_issue_serial",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("inspection__isnull", False), ("movement_kind", "INSPECTION")),
                    models.Q(
                        models.Q(("movement_kind", "INSPECTION"), _negated=True), ("inspection__isnull", True)
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_movement_inspection_ref",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("movement_kind__in", ["CONDITION", "INSPECTION"]), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_movement_reason",
            ),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["die"], name="ix_tins_die"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["cliche"], name="ix_tins_cliche"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["jig"], name="ix_tins_jig"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["skiving_plan"], name="ix_tins_skiving"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["tool_kind", "tool_id"], name="ix_tins_tool"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["receipt"], name="ix_tins_receipt"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["location"], name="ix_tins_location"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["issued_to_serial"], name="ix_tins_serial"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["last_movement"], name="ix_tins_last_movement"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["fit_confirmed_by"], name="ix_tins_fit_by"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["condition"], name="ix_tins_condition"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["created_by"], name="ix_tins_created_by"),
        ),
        migrations.AddIndex(
            model_name="toolinstance",
            index=models.Index(fields=["updated_by"], name="ix_tins_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.UniqueConstraint(
                condition=models.Q(("physical_tag__isnull", False)),
                fields=("tool_kind", "physical_tag"),
                name="uq_toolroom_instance_tag",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(("tool_kind__in", ["DIE", "CLICHE", "JIG", "SKIVING"])),
                name="ck_toolroom_instance_tool_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", False),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "DIE"),
                        ("tool_id", models.F("die")),
                    ),
                    models.Q(
                        ("cliche__isnull", False),
                        ("die__isnull", True),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "CLICHE"),
                        ("tool_id", models.F("cliche")),
                    ),
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", True),
                        ("jig__isnull", False),
                        ("skiving_plan__isnull", True),
                        ("tool_kind", "JIG"),
                        ("tool_id", models.F("jig")),
                    ),
                    models.Q(
                        ("cliche__isnull", True),
                        ("die__isnull", True),
                        ("jig__isnull", True),
                        ("skiving_plan__isnull", False),
                        ("tool_kind", "SKIVING"),
                        ("tool_id", models.F("skiving_plan")),
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_instance_tool_ref",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(("received_condition__in", ["AVAILABLE", "QUARANTINED"])),
                name="ck_toolroom_instance_received_condition",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "condition__in",
                        ["QUARANTINED", "AVAILABLE", "ISSUED", "UNDER_REPAIR", "MISSING", "SCRAPPED"],
                    )
                ),
                name="ck_toolroom_instance_condition",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("condition", "ISSUED"),
                        ("issued_to_serial__isnull", False),
                        ("location__isnull", True),
                    ),
                    models.Q(
                        ("condition__in", ["AVAILABLE", "QUARANTINED", "UNDER_REPAIR"]),
                        ("issued_to_serial__isnull", True),
                        ("location__isnull", False),
                    ),
                    models.Q(
                        ("condition__in", ["MISSING", "SCRAPPED"]),
                        ("issued_to_serial__isnull", True),
                        ("location__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_instance_one_place",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("physical_tag__isnull", True),
                    models.Q(
                        models.Q(("physical_tag", ""), _negated=True),
                        ("physical_tag", django.db.models.functions.text.Trim("physical_tag")),
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_instance_tag",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("fit_confirmed", False),
                        ("fit_confirmed_at__isnull", True),
                        ("fit_confirmed_by__isnull", True),
                    ),
                    models.Q(
                        ("fit_confirmed", True),
                        ("fit_confirmed_at__isnull", False),
                        ("fit_confirmed_by__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="ck_toolroom_instance_fit_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinstance",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)), name="ck_toolroom_instance_row_version_pos"
            ),
        ),
        migrations.AddIndex(
            model_name="toolinspection",
            index=models.Index(fields=["instance", "inspected_at"], name="ix_tisp_instance"),
        ),
        migrations.AddIndex(
            model_name="toolinspection",
            index=models.Index(fields=["location"], name="ix_tisp_location"),
        ),
        migrations.AddIndex(
            model_name="toolinspection",
            index=models.Index(fields=["inspected_by"], name="ix_tisp_inspected_by"),
        ),
        migrations.AddConstraint(
            model_name="toolinspection",
            constraint=models.UniqueConstraint(
                fields=("idempotency_key",), name="uq_toolroom_inspection_key"
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinspection",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("result_condition__in", ["AVAILABLE", "UNDER_REPAIR", "SCRAPPED", "MISSING"])
                ),
                name="ck_toolroom_inspection_result",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinspection",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("reason"), 3
                    )
                ),
                name="ck_toolroom_inspection_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="toolinspection",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("location__isnull", False), ("result_condition__in", ["AVAILABLE", "UNDER_REPAIR"])
                    ),
                    models.Q(("location__isnull", True), ("result_condition__in", ["SCRAPPED", "MISSING"])),
                    _connector="OR",
                ),
                name="ck_toolroom_inspection_location",
            ),
        ),
    ]
