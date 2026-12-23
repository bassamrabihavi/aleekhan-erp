"""PHASE_10 / 10.2: costing, HR (with the confidential pay tables) and analytics tables - generated from
``platform_core/costing/models.py``, ``hr/models.py`` and ``analytics/models.py``.

TEMPORARY NUMBER (P10-R5): PHASE_10 is prepared ahead of its formal start while other phases add 0057 and up;
1001 .. 1004 are renumbered (and their first dependency moved to the then newest migration) before the merge.

20 new tables, no change to an existing table. Every FK (PROTECT) / UNIQUE / CHECK / index is declared in the
CreateModel ``options``; triggers, exclusion constraints, the ciphertext CHECKs and the FK renaming follow in
1002, the rollback guard in 1003. Nothing is seeded: no rate, price, metric or person; permissions and
roles follow in 1004.

Reverse: drops the tables (the 1003 reverse refuses first while any PHASE_10 row exists).
"""

import uuid

import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0057_phase06_count_entry_mark"),
    ]

    operations = [
        migrations.CreateModel(
            name="Estimate",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("estimate_no", models.CharField(max_length=32)),
                ("quantity", models.DecimalField(decimal_places=6, max_digits=24)),
                ("as_of", models.DateField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft (lines being written)"),
                            ("CALCULATED", "Calculated (immutable)"),
                            ("REVIEWED", "Reviewed"),
                            ("SUPERSEDED", "Superseded"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
                    ),
                ),
                (
                    "completeness",
                    models.CharField(
                        choices=[
                            ("COMPLETE", "Every input known"),
                            ("INCOMPLETE", "At least one input missing (no total)"),
                        ],
                        db_default="INCOMPLETE",
                        max_length=10,
                    ),
                ),
                ("input_hash", models.CharField(blank=True, max_length=64, null=True)),
                ("rule_version", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "total_amount_rial",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=24, null=True),
                ),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.TextField(blank=True, db_default="")),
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
                    "opc_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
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
                "db_table": "costing_estimate",
                "constraints": [
                    models.UniqueConstraint(fields=("estimate_no",), name="uq_costing_estimate_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("estimate_no", ""), _negated=True),
                            ("estimate_no", django.db.models.functions.text.Trim("estimate_no")),
                        ),
                        name="ck_costing_estimate_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gt", 0)), name="ck_costing_estimate_quantity_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["DRAFT", "CALCULATED", "REVIEWED", "SUPERSEDED"])),
                        name="ck_costing_estimate_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("completeness__in", ["COMPLETE", "INCOMPLETE"])),
                        name="ck_costing_estimate_completeness",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("completeness", "INCOMPLETE"), ("total_amount_rial__isnull", True)),
                            models.Q(("completeness", "COMPLETE"), ("total_amount_rial__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_total_iff_complete",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("total_amount_rial__isnull", True),
                            ("total_amount_rial__gte", 0),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_total_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "DRAFT"), _negated=True),
                            ("completeness", "INCOMPLETE"),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_draft_incomplete",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["CALCULATED", "REVIEWED", "SUPERSEDED"]),
                                ("input_hash__isnull", False),
                                ("rule_version__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("status__in", ["CALCULATED", "REVIEWED", "SUPERSEDED"]), _negated=True
                                ),
                                ("input_hash__isnull", True),
                                ("rule_version__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_calculated_inputs",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("input_hash__isnull", True),
                            ("input_hash__regex", "^[0-9a-f]{64}$"),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_input_hash",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("rule_version__isnull", True),
                            models.Q(
                                models.Q(("rule_version", ""), _negated=True),
                                ("rule_version", django.db.models.functions.text.Trim("rule_version")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_rule_version",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["REVIEWED", "SUPERSEDED"]), _negated=True),
                            ("completeness", "COMPLETE"),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_reviewed_complete",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["REVIEWED", "SUPERSEDED"]),
                                ("reviewed_at__isnull", False),
                                ("reviewed_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status__in", ["REVIEWED", "SUPERSEDED"]), _negated=True),
                                ("reviewed_at__isnull", True),
                                ("reviewed_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_reviewed_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("reviewed_by__isnull", True),
                            ("created_by__isnull", True),
                            models.Q(("reviewed_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_reviewed_by_not_created",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["REVIEWED", "SUPERSEDED"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("review_note"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_review_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_costing_estimate_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["style_revision", "as_of"], name="ix_cstest_style"),
                    models.Index(fields=["bom_revision"], name="ix_cstest_bom"),
                    models.Index(fields=["opc_revision"], name="ix_cstest_opc"),
                    models.Index(fields=["reviewed_by"], name="ix_cstest_reviewed_by"),
                    models.Index(fields=["created_by"], name="ix_cstest_created_by"),
                    models.Index(fields=["updated_by"], name="ix_cstest_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="LabourRateRun",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("pay_as_of", models.DateField()),
                ("member_count", models.IntegerField()),
                ("total_minutes", models.DecimalField(decimal_places=6, max_digits=24)),
                ("rule_version", models.CharField(max_length=64)),
                ("input_hash", models.CharField(max_length=64)),
                ("small_group", models.BooleanField()),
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
                "db_table": "hr_labour_rate_run",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("member_count__gte", 1)),
                        name="ck_hr_labour_rate_run_member_count",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("total_minutes__gt", 0)), name="ck_hr_labour_rate_run_minutes_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("rule_version", ""), _negated=True),
                            ("rule_version", django.db.models.functions.text.Trim("rule_version")),
                        ),
                        name="ck_hr_labour_rate_run_rule_version",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("input_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_hr_labour_rate_run_input_hash",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("member_count__gt", 1), ("small_group", True), _connector="OR"),
                        name="ck_hr_labour_rate_run_small_group",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["resource_class", "pay_as_of"], name="ix_hrlrun_class"),
                    models.Index(fields=["created_by"], name="ix_hrlrun_created_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialPriceRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("revision_no", models.IntegerField()),
                ("amount_rial", models.DecimalField(decimal_places=4, max_digits=24)),
                ("effective_from", models.DateField()),
                ("effective_to", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded (ended by the next approved revision)"),
                        ],
                        db_default="PROPOSED",
                        max_length=10,
                    ),
                ),
                ("reason", models.TextField()),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.TextField(blank=True, db_default="")),
                (
                    "basis",
                    models.CharField(
                        choices=[
                            ("LAST_PURCHASE", "Last purchase"),
                            ("SUPPLIER_QUOTATION", "Supplier quotation"),
                            ("AGREED_STANDARD", "Agreed standard"),
                        ],
                        max_length=20,
                    ),
                ),
                ("valid_until", models.DateField(blank=True, null=True)),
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
                    "material",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
                    ),
                ),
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
                    "supplier",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.supplier",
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
                "db_table": "costing_material_price_revision",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("material", "uom", "basis", "revision_no"),
                        name="uq_costing_material_price_revision_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("basis__in", ["LAST_PURCHASE", "SUPPLIER_QUOTATION", "AGREED_STANDARD"])
                        ),
                        name="ck_costing_material_price_revision_basis",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("valid_until__isnull", True),
                            ("valid_until__gte", models.F("effective_from")),
                            _connector="OR",
                        ),
                        name="ck_costing_material_price_revision_valid_until",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)),
                        name="ck_costing_material_price_revision_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount_rial__gte", 0)),
                        name="ck_costing_material_price_revision_amount_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("effective_to__isnull", True),
                            ("effective_from__lt", models.F("effective_to")),
                            _connector="OR",
                        ),
                        name="ck_costing_material_price_revision_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["PROPOSED", "APPROVED", "REJECTED", "SUPERSEDED"])
                        ),
                        name="ck_costing_material_price_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 1
                            )
                        ),
                        name="ck_costing_material_price_revision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED", "SUPERSEDED"]), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("proposed_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_material_price_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            ("created_by__isnull", True),
                            models.Q(("decided_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_costing_material_price_revision_decided_by_not_created",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["PROPOSED"]), _negated=True),
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_costing_material_price_revision_undecided_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED", "SUPERSEDED"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_note"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_material_price_revision_decision_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["SUPERSEDED"]), ("effective_to__isnull", False)),
                            models.Q(
                                models.Q(("status__in", ["SUPERSEDED"]), _negated=True),
                                ("effective_to__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_material_price_revision_ended_superseded",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_costing_material_price_revision_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["uom"], name="ix_cstprice_uom"),
                    models.Index(fields=["supplier"], name="ix_cstprice_supplier"),
                    models.Index(fields=["proposed_by"], name="ix_cstprice_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_cstprice_decided_by"),
                    models.Index(fields=["created_by"], name="ix_cstprice_created_by"),
                    models.Index(fields=["updated_by"], name="ix_cstprice_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Metric",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=64)),
                (
                    "created_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
            ],
            options={
                "db_table": "analytics_metric",
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_analytics_metric_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[a-z][a-z0-9_]{2,63}$")),
                        name="ck_analytics_metric_code",
                    ),
                ],
                "indexes": [models.Index(fields=["created_by"], name="ix_anmet_created_by")],
            },
        ),
        migrations.CreateModel(
            name="MetricRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("revision_no", models.IntegerField()),
                ("name_fa", models.CharField(max_length=128)),
                ("formula_key", models.CharField(max_length=64)),
                ("formula_text", models.TextField()),
                ("unit", models.CharField(max_length=64)),
                ("required_sources", models.JSONField(default=list)),
                ("allowed_dimensions", models.JSONField(default=list)),
                ("owner_unit", models.CharField(max_length=128)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("PUBLISHED", "Published"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="PROPOSED",
                        max_length=10,
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.TextField(blank=True, db_default="")),
                ("published_at", models.DateTimeField(blank=True, null=True)),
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
                    "metric",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.metric",
                    ),
                ),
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
                    "retired_by",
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
                "db_table": "analytics_metric_revision",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("metric", "revision_no"), name="uq_analytics_metric_revision_no"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "PUBLISHED")),
                        fields=("metric",),
                        name="uq_analytics_metric_revision_one_published",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)),
                        name="ck_analytics_metric_revision_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                            models.Q(("formula_text", ""), _negated=True),
                            ("formula_text", django.db.models.functions.text.Trim("formula_text")),
                            models.Q(("unit", ""), _negated=True),
                            ("unit", django.db.models.functions.text.Trim("unit")),
                            models.Q(("owner_unit", ""), _negated=True),
                            ("owner_unit", django.db.models.functions.text.Trim("owner_unit")),
                        ),
                        name="ck_analytics_metric_revision_texts",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("formula_key__regex", "^[a-z][a-z0-9_]{2,63}$")),
                        name="ck_analytics_metric_revision_formula_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("required_sources"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            ),
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("allowed_dimensions"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            ),
                        ),
                        name="ck_analytics_metric_revision_arrays",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["PROPOSED", "APPROVED", "REJECTED", "PUBLISHED", "RETIRED"])
                        ),
                        name="ck_analytics_metric_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "PUBLISHED", "RETIRED"]),
                                _negated=True,
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("proposed_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            ("created_by__isnull", True),
                            models.Q(("decided_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_revision_decided_by_not_created",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["PROPOSED"]), _negated=True),
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_revision_undecided_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "PUBLISHED", "RETIRED"]),
                                _negated=True,
                            ),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_note"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_revision_decision_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["PUBLISHED", "RETIRED"]),
                                ("published_at__isnull", False),
                                ("published_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status__in", ["PUBLISHED", "RETIRED"]), _negated=True),
                                ("published_at__isnull", True),
                                ("published_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_revision_published_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["RETIRED"]),
                                ("retired_at__isnull", False),
                                ("retired_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status__in", ["RETIRED"]), _negated=True),
                                ("retired_at__isnull", True),
                                ("retired_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_revision_retired_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_analytics_metric_revision_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["proposed_by"], name="ix_anrev_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_anrev_decided_by"),
                    models.Index(fields=["published_by"], name="ix_anrev_published_by"),
                    models.Index(fields=["retired_by"], name="ix_anrev_retired_by"),
                    models.Index(fields=["created_by"], name="ix_anrev_created_by"),
                    models.Index(fields=["updated_by"], name="ix_anrev_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="MetricSnapshot",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("dimensions", models.JSONField(default=dict)),
                ("period_from", models.DateField()),
                ("period_to", models.DateField()),
                ("value", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("OK", "Known and fresh"),
                            ("STALE", "A source is stale"),
                            ("UNAVAILABLE", "No source"),
                            ("NOT_APPROVED", "A needed rule is not approved"),
                        ],
                        max_length=12,
                    ),
                ),
                ("coverage_known", models.IntegerField()),
                ("coverage_total", models.IntegerField()),
                ("source_watermarks", models.JSONField(default=list)),
                ("input_hash", models.CharField(max_length=64)),
                ("lineage_count", models.IntegerField()),
                ("computed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "metric_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.metricrevision",
                    ),
                ),
            ],
            options={
                "db_table": "analytics_metric_snapshot",
                "constraints": [
                    models.CheckConstraint(
                        condition=django.db.models.lookups.Exact(
                            models.Func(
                                models.F("dimensions"),
                                function="jsonb_typeof",
                                output_field=models.CharField(),
                            ),
                            models.Value("object"),
                        ),
                        name="ck_analytics_metric_snapshot_dimensions",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("period_to__gte", models.F("period_from"))),
                        name="ck_analytics_metric_snapshot_period",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["OK", "STALE", "UNAVAILABLE", "NOT_APPROVED"])),
                        name="ck_analytics_metric_snapshot_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "OK"), ("value__isnull", False)),
                            models.Q(("value__isnull", True), models.Q(("state", "OK"), _negated=True)),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_snapshot_value_iff_ok",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("coverage_known__gte", 0), ("coverage_total__gte", models.F("coverage_known"))
                        ),
                        name="ck_analytics_metric_snapshot_coverage",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("source_watermarks"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_analytics_metric_snapshot_watermarks",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("input_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_analytics_metric_snapshot_input_hash",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("lineage_count__gte", 0)),
                        name="ck_analytics_metric_snapshot_lineage_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "OK"), _negated=True),
                            ("lineage_count__gte", 1),
                            _connector="OR",
                        ),
                        name="ck_analytics_metric_snapshot_ok_has_lineage",
                    ),
                ],
                "indexes": [
                    models.Index(
                        fields=["metric_revision", "period_from", "period_to", "computed_at"],
                        name="ix_ansnap_period",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="MetricLineage",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("seq", models.IntegerField()),
                ("source_type", models.CharField(max_length=64)),
                ("source_id", models.UUIDField()),
                ("contribution", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "snapshot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.metricsnapshot",
                    ),
                ),
            ],
            options={
                "db_table": "analytics_metric_lineage",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("snapshot", "seq"), name="uq_analytics_metric_lineage_seq"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("seq__gte", 1)), name="ck_analytics_metric_lineage_seq_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source_type__regex", "^[a-z][a-z0-9_]{0,63}$")),
                        name="ck_analytics_metric_lineage_source_type",
                    ),
                ],
                "indexes": [models.Index(fields=["source_type", "source_id"], name="ix_anlin_source")],
            },
        ),
        migrations.CreateModel(
            name="PayChangeRequest",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("request_no", models.CharField(max_length=32)),
                ("proposed_salary_value_encrypted", models.BinaryField()),
                ("proposed_salary_value_key_ref", models.CharField(max_length=64)),
                ("effective_from", models.DateField()),
                ("reason", models.TextField()),
                (
                    "stage",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("PERFORMANCE_REVIEW", "Line manager's performance review"),
                            ("HR_REVIEW", "HR review"),
                            ("MANAGEMENT_APPROVAL", "Management approval"),
                            ("APPROVED", "Approved, not effective yet"),
                            ("EFFECTIVE", "Effective (pay record written)"),
                            ("REJECTED", "Rejected"),
                            ("WITHDRAWN", "Withdrawn by the requester"),
                        ],
                        db_default="DRAFT",
                        max_length=20,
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
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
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
                "db_table": "hr_pay_change_request",
                "constraints": [
                    models.UniqueConstraint(fields=("request_no",), name="uq_hr_pay_change_request_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("request_no", ""), _negated=True),
                            ("request_no", django.db.models.functions.text.Trim("request_no")),
                        ),
                        name="ck_hr_pay_change_request_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("proposed_salary_value_key_ref__regex", "^[A-Za-z][A-Za-z0-9_-]{0,63}$")
                        ),
                        name="ck_hr_pay_change_request_key_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 1
                            )
                        ),
                        name="ck_hr_pay_change_request_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "stage__in",
                                [
                                    "DRAFT",
                                    "PERFORMANCE_REVIEW",
                                    "HR_REVIEW",
                                    "MANAGEMENT_APPROVAL",
                                    "APPROVED",
                                    "EFFECTIVE",
                                    "REJECTED",
                                    "WITHDRAWN",
                                ],
                            )
                        ),
                        name="ck_hr_pay_change_request_stage",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_hr_pay_change_request_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["member", "stage"], name="ix_hrpreq_member"),
                    models.Index(fields=["stage"], name="ix_hrpreq_stage"),
                    models.Index(fields=["requested_by"], name="ix_hrpreq_requested_by"),
                    models.Index(fields=["created_by"], name="ix_hrpreq_created_by"),
                    models.Index(fields=["updated_by"], name="ix_hrpreq_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="PayChangeDecision",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "stage",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("PERFORMANCE_REVIEW", "Line manager's performance review"),
                            ("HR_REVIEW", "HR review"),
                            ("MANAGEMENT_APPROVAL", "Management approval"),
                            ("APPROVED", "Approved, not effective yet"),
                            ("EFFECTIVE", "Effective (pay record written)"),
                            ("REJECTED", "Rejected"),
                            ("WITHDRAWN", "Withdrawn by the requester"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "decision",
                    models.CharField(choices=[("APPROVE", "Approve"), ("REJECT", "Reject")], max_length=8),
                ),
                ("decided_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("note", models.TextField()),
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
                    "request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.paychangerequest",
                    ),
                ),
            ],
            options={
                "db_table": "hr_pay_change_decision",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("request", "stage"), name="uq_hr_pay_change_decision_stage"
                    ),
                    models.UniqueConstraint(
                        fields=("request", "decided_by"), name="uq_hr_pay_change_decision_once"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("stage__in", ["PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL"])
                        ),
                        name="ck_hr_pay_change_decision_stage",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("decision__in", ["APPROVE", "REJECT"])),
                        name="ck_hr_pay_change_decision_decision",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("note"), 1
                            )
                        ),
                        name="ck_hr_pay_change_decision_note",
                    ),
                ],
                "indexes": [models.Index(fields=["decided_by"], name="ix_hrpdec_decided_by")],
            },
        ),
        migrations.CreateModel(
            name="PayAccessLog",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("purpose", models.TextField()),
                ("accessed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("request_id", models.UUIDField(blank=True, null=True)),
                (
                    "actor",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
                    ),
                ),
                (
                    "pay_change_request",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.paychangerequest",
                    ),
                ),
            ],
            options={
                "db_table": "hr_pay_access_log",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("purpose"), 1
                            )
                        ),
                        name="ck_hr_pay_access_log_purpose",
                    )
                ],
                "indexes": [
                    models.Index(fields=["actor", "accessed_at"], name="ix_hrplog_actor"),
                    models.Index(fields=["member", "accessed_at"], name="ix_hrplog_member"),
                    models.Index(fields=["pay_change_request"], name="ix_hrplog_request"),
                ],
            },
        ),
        migrations.CreateModel(
            name="PayRecord",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("salary_value_encrypted", models.BinaryField()),
                ("salary_value_key_ref", models.CharField(max_length=64)),
                ("effective_from", models.DateField()),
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
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
                    ),
                ),
                (
                    "source_request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.paychangerequest",
                    ),
                ),
            ],
            options={
                "db_table": "hr_pay_record",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("member", "effective_from"), name="uq_hr_pay_record_start"
                    ),
                    models.UniqueConstraint(fields=("source_request",), name="uq_hr_pay_record_request"),
                    models.CheckConstraint(
                        condition=models.Q(("salary_value_key_ref__regex", "^[A-Za-z][A-Za-z0-9_-]{0,63}$")),
                        name="ck_hr_pay_record_key_ref",
                    ),
                ],
                "indexes": [models.Index(fields=["created_by"], name="ix_hrprec_created_by")],
            },
        ),
        migrations.CreateModel(
            name="LabourRateRunInput",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("seq", models.IntegerField()),
                ("minutes", models.DecimalField(decimal_places=6, max_digits=24)),
                (
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
                    ),
                ),
                (
                    "run",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.labourraterun",
                    ),
                ),
                (
                    "pay_record",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.payrecord",
                    ),
                ),
            ],
            options={
                "db_table": "hr_labour_rate_run_input",
                "constraints": [
                    models.UniqueConstraint(fields=("run", "seq"), name="uq_hr_labour_rate_run_input_seq"),
                    models.UniqueConstraint(
                        fields=("run", "member"), name="uq_hr_labour_rate_run_input_member"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("seq__gte", 1)), name="ck_hr_labour_rate_run_input_seq_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("minutes__gt", 0)), name="ck_hr_labour_rate_run_input_minutes_pos"
                    ),
                ],
                "indexes": [
                    models.Index(fields=["member"], name="ix_hrlrin_member"),
                    models.Index(fields=["pay_record"], name="ix_hrlrin_pay_record"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Quote",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("quote_no", models.CharField(max_length=32)),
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
                    "customer",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customer",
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
                "db_table": "costing_quote",
                "constraints": [
                    models.UniqueConstraint(fields=("quote_no",), name="uq_costing_quote_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("quote_no", ""), _negated=True),
                            ("quote_no", django.db.models.functions.text.Trim("quote_no")),
                        ),
                        name="ck_costing_quote_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_costing_quote_row_version_pos"
                    ),
                ],
                "indexes": [
                    models.Index(fields=["customer"], name="ix_cstquote_customer"),
                    models.Index(fields=["created_by"], name="ix_cstquote_created_by"),
                    models.Index(fields=["updated_by"], name="ix_cstquote_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="QuoteRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("revision_no", models.IntegerField()),
                ("unit_price_rial", models.DecimalField(decimal_places=4, max_digits=24)),
                (
                    "margin_amount_rial",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=24, null=True),
                ),
                ("margin_basis", models.TextField()),
                ("valid_until", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("REVIEWED", "Reviewed"),
                            ("ISSUED", "Issued (immutable)"),
                            ("EXPIRED", "Expired"),
                            ("REVISED", "Replaced by a newer issued revision"),
                            ("WITHDRAWN", "Withdrawn"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
                    ),
                ),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.TextField(blank=True, db_default="")),
                ("issued_at", models.DateTimeField(blank=True, null=True)),
                ("issue_note", models.TextField(blank=True, db_default="")),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("close_reason", models.TextField(blank=True, db_default="")),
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
                    "estimate",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.estimate",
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
                    "quote",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.quote",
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
            ],
            options={
                "db_table": "costing_quote_revision",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("quote", "revision_no"), name="uq_costing_quote_revision_no"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "ISSUED")),
                        fields=("quote",),
                        name="uq_costing_quote_revision_one_issued",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)), name="ck_costing_quote_revision_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("unit_price_rial__gte", 0)),
                        name="ck_costing_quote_revision_price_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("margin_basis"), 1
                            )
                        ),
                        name="ck_costing_quote_revision_margin_basis",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["DRAFT", "REVIEWED", "ISSUED", "EXPIRED", "REVISED", "WITHDRAWN"])
                        ),
                        name="ck_costing_quote_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status", "DRAFT"), ("margin_amount_rial__isnull", False), _connector="OR"
                        ),
                        name="ck_costing_quote_revision_margin_known",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["ISSUED", "EXPIRED", "REVISED", "WITHDRAWN"]), _negated=True
                            ),
                            ("valid_until__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_validity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["REVIEWED", "ISSUED", "EXPIRED", "REVISED", "WITHDRAWN"]),
                                ("reviewed_at__isnull", False),
                                ("reviewed_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("status__in", ["REVIEWED", "ISSUED", "EXPIRED", "REVISED", "WITHDRAWN"]),
                                    _negated=True,
                                ),
                                ("reviewed_at__isnull", True),
                                ("reviewed_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_reviewed_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["ISSUED", "EXPIRED", "REVISED", "WITHDRAWN"]),
                                ("issued_at__isnull", False),
                                ("issued_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("status__in", ["ISSUED", "EXPIRED", "REVISED", "WITHDRAWN"]),
                                    _negated=True,
                                ),
                                ("issued_at__isnull", True),
                                ("issued_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_issued_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["EXPIRED", "REVISED", "WITHDRAWN"]),
                                ("closed_at__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status__in", ["EXPIRED", "REVISED", "WITHDRAWN"]), _negated=True),
                                ("closed_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_closed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("reviewed_by__isnull", True),
                            ("created_by__isnull", True),
                            models.Q(("reviewed_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_reviewed_by_not_created",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("issued_by__isnull", True),
                            models.Q(("issued_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_issued_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["ISSUED", "EXPIRED", "REVISED", "WITHDRAWN"]), _negated=True
                            ),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("issue_note"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_issue_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["WITHDRAWN"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("close_reason"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_quote_revision_withdraw_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_costing_quote_revision_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["estimate"], name="ix_cstqrev_estimate"),
                    models.Index(fields=["reviewed_by"], name="ix_cstqrev_reviewed_by"),
                    models.Index(fields=["issued_by"], name="ix_cstqrev_issued_by"),
                    models.Index(fields=["created_by"], name="ix_cstqrev_created_by"),
                    models.Index(fields=["updated_by"], name="ix_cstqrev_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="RateCard",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("name_fa", models.CharField(max_length=128)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("LABOUR", "Labour (SKILL class, person-minute)"),
                            ("MACHINE", "Machine (MACHINE_CLASS, machine-minute)"),
                            ("OVERHEAD", "Overhead (named driver)"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "rate_unit",
                    models.CharField(
                        choices=[
                            ("PER_PERSON_MINUTE", "Per person-minute"),
                            ("PER_MACHINE_MINUTE", "Per machine-minute"),
                            ("PER_OVERHEAD_DRIVER_UNIT", "Per unit of the overhead driver"),
                        ],
                        max_length=24,
                    ),
                ),
                ("overhead_driver", models.CharField(blank=True, max_length=128, null=True)),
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
                    "resource_class",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourceclass",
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
                "db_table": "costing_rate_card",
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_costing_rate_card_code"),
                    models.UniqueConstraint(
                        condition=models.Q(("resource_class__isnull", False)),
                        fields=("resource_class",),
                        name="uq_costing_rate_card_class",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_-]{1,31}$")),
                        name="ck_costing_rate_card_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_costing_rate_card_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["LABOUR", "MACHINE", "OVERHEAD"])),
                        name="ck_costing_rate_card_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind", "LABOUR"),
                                ("overhead_driver__isnull", True),
                                ("rate_unit", "PER_PERSON_MINUTE"),
                                ("resource_class__isnull", False),
                            ),
                            models.Q(
                                ("kind", "MACHINE"),
                                ("overhead_driver__isnull", True),
                                ("rate_unit", "PER_MACHINE_MINUTE"),
                                ("resource_class__isnull", False),
                            ),
                            models.Q(
                                ("kind", "OVERHEAD"),
                                ("overhead_driver__isnull", False),
                                ("rate_unit", "PER_OVERHEAD_DRIVER_UNIT"),
                                ("resource_class__isnull", True),
                                models.Q(("overhead_driver", ""), _negated=True),
                                ("overhead_driver", django.db.models.functions.text.Trim("overhead_driver")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_rate_card_kind_shape",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_costing_rate_card_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_cstcard_created_by"),
                    models.Index(fields=["updated_by"], name="ix_cstcard_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="RateRevision",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("revision_no", models.IntegerField()),
                ("amount_rial", models.DecimalField(decimal_places=4, max_digits=24)),
                ("effective_from", models.DateField()),
                ("effective_to", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded (ended by the next approved revision)"),
                        ],
                        db_default="PROPOSED",
                        max_length=10,
                    ),
                ),
                ("reason", models.TextField()),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.TextField(blank=True, db_default="")),
                (
                    "card",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.ratecard",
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
                    "labour_rate_run",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.labourraterun",
                    ),
                ),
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
                "db_table": "costing_rate_revision",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("card", "revision_no"), name="uq_costing_rate_revision_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)), name="ck_costing_rate_revision_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount_rial__gte", 0)),
                        name="ck_costing_rate_revision_amount_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("effective_to__isnull", True),
                            ("effective_from__lt", models.F("effective_to")),
                            _connector="OR",
                        ),
                        name="ck_costing_rate_revision_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["PROPOSED", "APPROVED", "REJECTED", "SUPERSEDED"])
                        ),
                        name="ck_costing_rate_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 1
                            )
                        ),
                        name="ck_costing_rate_revision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED", "SUPERSEDED"]), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("proposed_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_rate_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            ("created_by__isnull", True),
                            models.Q(("decided_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_costing_rate_revision_decided_by_not_created",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["PROPOSED"]), _negated=True),
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_costing_rate_revision_undecided_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED", "SUPERSEDED"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_note"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_rate_revision_decision_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["SUPERSEDED"]), ("effective_to__isnull", False)),
                            models.Q(
                                models.Q(("status__in", ["SUPERSEDED"]), _negated=True),
                                ("effective_to__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_rate_revision_ended_superseded",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_costing_rate_revision_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["labour_rate_run"], name="ix_cstrate_labour_run"),
                    models.Index(fields=["proposed_by"], name="ix_cstrate_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_cstrate_decided_by"),
                    models.Index(fields=["created_by"], name="ix_cstrate_created_by"),
                    models.Index(fields=["updated_by"], name="ix_cstrate_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="EstimateLine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("line_no", models.IntegerField()),
                (
                    "component",
                    models.CharField(
                        choices=[
                            ("MATERIAL", "Material (gross BOM consumption)"),
                            ("LABOUR", "Labour"),
                            ("MACHINE", "Machine"),
                            ("SETUP_LABOUR", "Set-up labour"),
                            ("SETUP_MACHINE", "Set-up machine"),
                            ("TOOLING", "Tooling"),
                            ("PACKAGING", "Packaging outside the BOM"),
                            ("FIXED_ORDER", "Fixed cost of the order"),
                            ("OVERHEAD", "Overhead"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "source_kind",
                    models.CharField(
                        choices=[
                            ("BOM_LINE", "BOM line"),
                            ("TIME_STANDARD", "Published time standard"),
                            ("OVERHEAD_DRIVER", "Overhead driver"),
                            ("COMPONENT_POLICY", "Component policy (DEC-021)"),
                        ],
                        max_length=16,
                    ),
                ),
                ("source_id", models.UUIDField(blank=True, null=True)),
                ("source_revision_no", models.IntegerField(blank=True, null=True)),
                ("input_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("input_unit", models.CharField(max_length=32)),
                ("amount_rial", models.DecimalField(blank=True, decimal_places=4, max_digits=24, null=True)),
                (
                    "problem",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("MATERIAL_PRICE_MISSING", "No approved material price"),
                            ("MATERIAL_PRICE_EXPIRED", "Material price expired"),
                            ("RATE_MISSING", "No approved rate"),
                            ("UOM_CONVERSION_MISSING", "No approved unit conversion"),
                            ("TIME_STANDARD_MISSING", "No published time standard"),
                            ("BOM_INCOMPLETE", "BOM incomplete"),
                            ("COMPONENT_POLICY_MISSING", "No approved policy for the component"),
                        ],
                        max_length=24,
                        null=True,
                    ),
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
                    "estimate",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.estimate",
                    ),
                ),
                (
                    "price_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialpricerevision",
                    ),
                ),
                (
                    "rate_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.raterevision",
                    ),
                ),
            ],
            options={
                "db_table": "costing_estimate_line",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("estimate", "line_no"), name="uq_costing_estimate_line_no"
                    ),
                    models.UniqueConstraint(
                        fields=("estimate", "component", "source_kind", "source_id"),
                        name="uq_costing_estimate_line_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_no__gte", 1)), name="ck_costing_estimate_line_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "component__in",
                                [
                                    "MATERIAL",
                                    "LABOUR",
                                    "MACHINE",
                                    "SETUP_LABOUR",
                                    "SETUP_MACHINE",
                                    "TOOLING",
                                    "PACKAGING",
                                    "FIXED_ORDER",
                                    "OVERHEAD",
                                ],
                            )
                        ),
                        name="ck_costing_estimate_line_component",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "source_kind__in",
                                ["BOM_LINE", "TIME_STANDARD", "OVERHEAD_DRIVER", "COMPONENT_POLICY"],
                            )
                        ),
                        name="ck_costing_estimate_line_source_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("problem__isnull", True),
                            (
                                "problem__in",
                                [
                                    "MATERIAL_PRICE_MISSING",
                                    "MATERIAL_PRICE_EXPIRED",
                                    "RATE_MISSING",
                                    "UOM_CONVERSION_MISSING",
                                    "TIME_STANDARD_MISSING",
                                    "BOM_INCOMPLETE",
                                    "COMPONENT_POLICY_MISSING",
                                ],
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_line_problem",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("amount_rial__isnull", True), ("problem__isnull", False)),
                            models.Q(("amount_rial__isnull", False), ("problem__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_line_amount_iff_no_problem",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("amount_rial__isnull", True), ("amount_rial__gte", 0), _connector="OR"
                        ),
                        name="ck_costing_estimate_line_amount_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("source_id__isnull", False),
                                ("source_revision_no__gte", 1),
                                ("source_revision_no__isnull", False),
                            ),
                            models.Q(
                                (
                                    "problem__in",
                                    ["TIME_STANDARD_MISSING", "COMPONENT_POLICY_MISSING", "BOM_INCOMPLETE"],
                                ),
                                ("problem__isnull", False),
                                ("source_id__isnull", True),
                                ("source_revision_no__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_line_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("input_qty__isnull", True), ("input_qty__gte", 0), _connector="OR"
                        ),
                        name="ck_costing_estimate_line_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("input_unit", ""), _negated=True),
                            ("input_unit", django.db.models.functions.text.Trim("input_unit")),
                        ),
                        name="ck_costing_estimate_line_input_unit",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("amount_rial__isnull", True),
                            models.Q(
                                ("input_qty__isnull", False),
                                ("price_revision__isnull", True),
                                ("rate_revision__isnull", False),
                            ),
                            models.Q(
                                ("input_qty__isnull", False),
                                ("price_revision__isnull", False),
                                ("rate_revision__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_line_amount_inputs",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("component", "MATERIAL"), _negated=True),
                                ("rate_revision__isnull", True),
                                _connector="OR",
                            ),
                            models.Q(
                                models.Q(
                                    (
                                        "component__in",
                                        ["LABOUR", "MACHINE", "SETUP_LABOUR", "SETUP_MACHINE", "OVERHEAD"],
                                    ),
                                    _negated=True,
                                ),
                                ("price_revision__isnull", True),
                                _connector="OR",
                            ),
                        ),
                        name="ck_costing_estimate_line_component_input",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("component", "MATERIAL"), _negated=True),
                                ("source_kind", "BOM_LINE"),
                                _connector="OR",
                            ),
                            models.Q(
                                models.Q(
                                    ("component__in", ["LABOUR", "MACHINE", "SETUP_LABOUR", "SETUP_MACHINE"]),
                                    _negated=True,
                                ),
                                ("source_kind", "TIME_STANDARD"),
                                _connector="OR",
                            ),
                            models.Q(
                                models.Q(("component", "OVERHEAD"), _negated=True),
                                ("source_kind", "OVERHEAD_DRIVER"),
                                _connector="OR",
                            ),
                        ),
                        name="ck_costing_estimate_line_component_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("problem__isnull", True),
                            models.Q(
                                models.Q(
                                    models.Q(("problem", "RATE_MISSING"), _negated=True),
                                    ("rate_revision__isnull", True),
                                    _connector="OR",
                                ),
                                models.Q(
                                    models.Q(("problem", "MATERIAL_PRICE_MISSING"), _negated=True),
                                    ("price_revision__isnull", True),
                                    _connector="OR",
                                ),
                                models.Q(
                                    models.Q(("problem", "MATERIAL_PRICE_EXPIRED"), _negated=True),
                                    ("price_revision__isnull", False),
                                    _connector="OR",
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_costing_estimate_line_problem_input",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["rate_revision"], name="ix_cstline_rate"),
                    models.Index(fields=["price_revision"], name="ix_cstline_price"),
                    models.Index(fields=["source_kind", "source_id"], name="ix_cstline_source"),
                    models.Index(fields=["created_by"], name="ix_cstline_created_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="SkillAssessment",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("level", models.SmallIntegerField()),
                ("assessed_on", models.DateField()),
                ("review_due", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded"),
                        ],
                        db_default="PROPOSED",
                        max_length=10,
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.TextField(blank=True, db_default="")),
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
                    "proposed_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "skill_validity",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.skillvalidity",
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
                "db_table": "hr_skill_assessment",
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status", "APPROVED")),
                        fields=("skill_validity",),
                        name="uq_hr_skill_assessment_one_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("level__gte", 1), ("level__lte", 5)),
                        name="ck_hr_skill_assessment_level",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("review_due__isnull", True),
                            ("review_due__gte", models.F("assessed_on")),
                            _connector="OR",
                        ),
                        name="ck_hr_skill_assessment_review_due",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["PROPOSED", "APPROVED", "REJECTED", "SUPERSEDED"])
                        ),
                        name="ck_hr_skill_assessment_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED", "SUPERSEDED"]), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("proposed_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_hr_skill_assessment_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            ("created_by__isnull", True),
                            models.Q(("decided_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_hr_skill_assessment_decided_by_not_created",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["PROPOSED"]), _negated=True),
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_hr_skill_assessment_undecided_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED", "SUPERSEDED"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_note"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_hr_skill_assessment_decision_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_hr_skill_assessment_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["skill_validity", "status"], name="ix_hrskl_validity"),
                    models.Index(fields=["proposed_by"], name="ix_hrskl_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_hrskl_decided_by"),
                    models.Index(fields=["created_by"], name="ix_hrskl_created_by"),
                    models.Index(fields=["updated_by"], name="ix_hrskl_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="TrainingRecord",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("title", models.CharField(max_length=128)),
                ("started_on", models.DateField()),
                ("ended_on", models.DateField(blank=True, null=True)),
                (
                    "result",
                    models.CharField(
                        choices=[
                            ("IN_PROGRESS", "In progress"),
                            ("PASSED", "Passed"),
                            ("NOT_PASSED", "Not passed"),
                        ],
                        max_length=12,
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
                    "document",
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
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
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
                "db_table": "hr_training_record",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title", ""), _negated=True),
                            ("title", django.db.models.functions.text.Trim("title")),
                        ),
                        name="ck_hr_training_record_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("ended_on__isnull", True),
                            ("ended_on__gte", models.F("started_on")),
                            _connector="OR",
                        ),
                        name="ck_hr_training_record_ended_on",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("result__in", ["IN_PROGRESS", "PASSED", "NOT_PASSED"])),
                        name="ck_hr_training_record_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_hr_training_record_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["member", "started_on"], name="ix_hrtrn_member"),
                    models.Index(fields=["document"], name="ix_hrtrn_document"),
                    models.Index(fields=["created_by"], name="ix_hrtrn_created_by"),
                    models.Index(fields=["updated_by"], name="ix_hrtrn_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Certificate",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("title", models.CharField(max_length=128)),
                ("issued_on", models.DateField()),
                ("valid_until", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("VALID", "Valid"), ("EXPIRED", "Expired"), ("REVOKED", "Revoked")],
                        db_default="VALID",
                        max_length=8,
                    ),
                ),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("revoke_reason", models.TextField(blank=True, db_default="")),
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
                    "document",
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
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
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
                (
                    "revoked_by",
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
                "db_table": "hr_certificate",
                "indexes": [
                    models.Index(fields=["member", "status"], name="ix_hrcert_member"),
                    models.Index(fields=["resource_class"], name="ix_hrcert_class"),
                    models.Index(fields=["document"], name="ix_hrcert_document"),
                    models.Index(fields=["revoked_by"], name="ix_hrcert_revoked_by"),
                    models.Index(fields=["created_by"], name="ix_hrcert_created_by"),
                    models.Index(fields=["updated_by"], name="ix_hrcert_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title", ""), _negated=True),
                            ("title", django.db.models.functions.text.Trim("title")),
                        ),
                        name="ck_hr_certificate_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("valid_until__isnull", True),
                            ("valid_until__gte", models.F("issued_on")),
                            _connector="OR",
                        ),
                        name="ck_hr_certificate_valid_until",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["VALID", "EXPIRED", "REVOKED"])),
                        name="ck_hr_certificate_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "EXPIRED"), _negated=True),
                            ("valid_until__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_hr_certificate_expired_has_date",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["REVOKED"]),
                                ("revoked_at__isnull", False),
                                ("revoked_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status__in", ["REVOKED"]), _negated=True),
                                ("revoked_at__isnull", True),
                                ("revoked_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_hr_certificate_revoked_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["REVOKED"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("revoke_reason"), 1
                            ),
                            _connector="OR",
                        ),
                        name="ck_hr_certificate_revoke_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_hr_certificate_row_version_pos"
                    ),
                ],
            },
        ),
    ]
