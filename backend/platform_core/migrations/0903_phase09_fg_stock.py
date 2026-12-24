"""PHASE_09 / 09.2 part B1 (WORK-AHEAD): the stock tables of finished goods - generated from
``platform_core/dispatch/stock_models.py``.

TEMPORARY NAME, see ``0900_phase09_dispatch_core``. Six tables (docs/discovery/PHASE_09_DISCOVERY.md section 5):
receipt, receipt discrepancy, count with its lines, stock ledger, stock balance. Triggers and the FK names follow in
0904, the rollback guard in 0905. Seeds nothing.

Reverse: drops the tables (the 0905 reverse refuses first while any of them holds a row).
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
        ("platform_core", "0902_phase09_dispatch_core_rollback_guard"),
    ]

    operations = [
        migrations.CreateModel(
            name="FgCount",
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
                ("count_no", models.CharField(max_length=32)),
                ("blind", models.BooleanField(db_default=True)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            (
                                "OPEN",
                                "Being counted (the expected quantity is not stored yet: blind)",
                            ),
                            (
                                "SUBMITTED",
                                "Submitted (the database wrote the expected quantities)",
                            ),
                            (
                                "APPROVED",
                                "Approved by another person, the differences are posted",
                            ),
                            ("REJECTED", "Rejected, nothing posted"),
                        ],
                        db_default="OPEN",
                        max_length=9,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                (
                    "decision_reason",
                    models.CharField(blank=True, max_length=500, null=True),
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
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.fglocation",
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
                "db_table": "fg_count",
                "indexes": [
                    models.Index(fields=["location", "state"], name="ix_fgcnt_location_state"),
                    models.Index(fields=["submitted_by"], name="ix_fgcnt_submitted_by"),
                    models.Index(fields=["decided_by"], name="ix_fgcnt_decided_by"),
                    models.Index(fields=["created_by"], name="ix_fgcnt_created_by"),
                    models.Index(fields=["updated_by"], name="ix_fgcnt_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("count_no",), name="uq_fg_count_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("count_no", ""), _negated=True),
                            ("count_no", django.db.models.functions.text.Trim("count_no")),
                        ),
                        name="ck_fg_count_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_fg_count_creator_named",
                    ),
                    models.CheckConstraint(condition=models.Q(("blind", True)), name="ck_fg_count_blind"),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["OPEN", "SUBMITTED", "APPROVED", "REJECTED"])),
                        name="ck_fg_count_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("state", "OPEN"), _negated=True),
                                ("submitted_at__isnull", False),
                                ("submitted_by__isnull", False),
                            ),
                            models.Q(
                                ("state", "OPEN"),
                                ("submitted_at__isnull", True),
                                ("submitted_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_count_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["APPROVED", "REJECTED"]),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state__in", ["APPROVED", "REJECTED"]), _negated=True),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_count_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(
                                models.Q(("decided_by", models.F("created_by")), _negated=True),
                                models.Q(("decided_by", models.F("submitted_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_count_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("decision_reason__isnull", True),
                                models.Q(("state", "REJECTED"), _negated=True),
                            ),
                            models.Q(
                                ("decided_by__isnull", False),
                                ("decision_reason__isnull", False),
                                models.Q(("decision_reason", ""), _negated=True),
                                (
                                    "decision_reason",
                                    django.db.models.functions.text.Trim("decision_reason"),
                                ),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"),
                                    500,
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_count_decision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_fg_count_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FgCountLine",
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
                ("counted_qty", models.IntegerField()),
                ("expected_qty", models.IntegerField(blank=True, null=True)),
                ("variance_qty", models.IntegerField(blank=True, null=True)),
                (
                    "counted_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "count",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.fgcount",
                    ),
                ),
                (
                    "counted_by",
                    models.ForeignKey(
                        db_index=False,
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
                    "qc_release",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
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
                "db_table": "fg_count_line",
                "indexes": [
                    models.Index(fields=["qc_release"], name="ix_fgcln_qc_release"),
                    models.Index(fields=["serial"], name="ix_fgcln_serial"),
                    models.Index(fields=["counted_by"], name="ix_fgcln_counted_by"),
                    models.Index(fields=["created_by"], name="ix_fgcln_created_by"),
                    models.Index(fields=["updated_by"], name="ix_fgcln_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("count", "qc_release"), name="uq_fg_count_line_release"),
                    models.CheckConstraint(
                        condition=models.Q(("counted_qty__gte", 0)),
                        name="ck_fg_count_line_counted_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("expected_qty__isnull", True), ("variance_qty__isnull", True)),
                            models.Q(
                                ("expected_qty__isnull", False),
                                ("variance_qty__isnull", False),
                                ("expected_qty__gte", 0),
                                (
                                    "variance_qty",
                                    django.db.models.expressions.CombinedExpression(
                                        models.F("counted_qty"), "-", models.F("expected_qty")
                                    ),
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_count_line_variance",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("created_by__isnull", False),
                            ("created_by", models.F("counted_by")),
                        ),
                        name="ck_fg_count_line_counted_by_creator",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_fg_count_line_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FgReceipt",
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
                ("receipt_no", models.CharField(max_length=32)),
                ("counted_qty", models.IntegerField()),
                ("final_count", models.BooleanField()),
                (
                    "counted_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "erp_document_ref",
                    models.CharField(blank=True, max_length=64, null=True),
                ),
                ("erp_matched_at", models.DateTimeField(blank=True, null=True)),
                (
                    "counted_by",
                    models.ForeignKey(
                        db_index=False,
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
                    "erp_matched_by",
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
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.fglocation",
                    ),
                ),
                (
                    "qc_release",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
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
                    "work_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
            ],
            options={
                "db_table": "fg_receipt",
                "indexes": [
                    models.Index(fields=["qc_release"], name="ix_fgrec_qc_release"),
                    models.Index(fields=["serial"], name="ix_fgrec_serial"),
                    models.Index(fields=["work_batch"], name="ix_fgrec_work_batch"),
                    models.Index(fields=["location"], name="ix_fgrec_location"),
                    models.Index(fields=["counted_by"], name="ix_fgrec_counted_by"),
                    models.Index(fields=["erp_matched_by"], name="ix_fgrec_erp_matched_by"),
                    models.Index(fields=["erp_document_ref"], name="ix_fgrec_erp_document_ref"),
                    models.Index(fields=["created_by"], name="ix_fgrec_created_by"),
                    models.Index(fields=["updated_by"], name="ix_fgrec_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("receipt_no",), name="uq_fg_receipt_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("receipt_no", ""), _negated=True),
                            ("receipt_no", django.db.models.functions.text.Trim("receipt_no")),
                        ),
                        name="ck_fg_receipt_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("counted_qty__gt", 0)),
                        name="ck_fg_receipt_counted_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("created_by__isnull", False),
                            ("created_by", models.F("counted_by")),
                        ),
                        name="ck_fg_receipt_counted_by_creator",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("erp_document_ref__isnull", True),
                                ("erp_matched_at__isnull", True),
                                ("erp_matched_by__isnull", True),
                            ),
                            models.Q(
                                ("erp_document_ref__isnull", False),
                                ("erp_matched_at__isnull", False),
                                ("erp_matched_by__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_receipt_erp_whole",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("erp_document_ref__isnull", True),
                            models.Q(
                                models.Q(("erp_document_ref", ""), _negated=True),
                                (
                                    "erp_document_ref",
                                    django.db.models.functions.text.Trim("erp_document_ref"),
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_receipt_erp_document_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_fg_receipt_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FgReceiptDiscrepancy",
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
                ("released_qty", models.IntegerField()),
                ("counted_qty", models.IntegerField()),
                (
                    "state",
                    models.CharField(
                        choices=[("OPEN", "Open"), ("RESOLVED", "Resolved")],
                        db_default="OPEN",
                        max_length=8,
                    ),
                ),
                (
                    "resolution",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("RECOUNTED", "Counted again"),
                            ("GOODS_FOUND", "The goods were found"),
                            ("CONFIRMED_MISSING", "Confirmed missing"),
                            (
                                "SPOILED_AFTER_RELEASE",
                                "Spoiled between the release and the store",
                            ),
                            (
                                "RECEIPT_RETURNED",
                                "The receipt was sent back (system only, part B2)",
                            ),
                        ],
                        max_length=21,
                        null=True,
                    ),
                ),
                ("reason", models.CharField(blank=True, max_length=500, null=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "counted_by",
                    models.ForeignKey(
                        db_index=False,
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
                    "qc_release",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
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
                "db_table": "fg_receipt_discrepancy",
                "indexes": [
                    models.Index(fields=["qc_release"], name="ix_fgdis_qc_release"),
                    models.Index(fields=["state"], name="ix_fgdis_state"),
                    models.Index(fields=["counted_by"], name="ix_fgdis_counted_by"),
                    models.Index(fields=["resolved_by"], name="ix_fgdis_resolved_by"),
                    models.Index(fields=["created_by"], name="ix_fgdis_created_by"),
                    models.Index(fields=["updated_by"], name="ix_fgdis_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("state", "OPEN")),
                        fields=("qc_release",),
                        name="uq_fg_receipt_discrepancy_one_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["OPEN", "RESOLVED"])),
                        name="ck_fg_receipt_discrepancy_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("resolution__isnull", True),
                            (
                                "resolution__in",
                                [
                                    "RECOUNTED",
                                    "GOODS_FOUND",
                                    "CONFIRMED_MISSING",
                                    "SPOILED_AFTER_RELEASE",
                                    "RECEIPT_RETURNED",
                                ],
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_receipt_discrepancy_resolution",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("counted_qty__gte", 0),
                            ("released_qty__gt", models.F("counted_qty")),
                        ),
                        name="ck_fg_receipt_discrepancy_fewer_counted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("created_by__isnull", False),
                            ("created_by", models.F("counted_by")),
                        ),
                        name="ck_fg_receipt_discrepancy_counted_by_creator",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "RESOLVED"),
                                ("reason__isnull", False),
                                ("resolution__isnull", False),
                                ("resolved_at__isnull", False),
                                ("resolved_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state", "RESOLVED"), _negated=True),
                                ("reason__isnull", True),
                                ("resolution__isnull", True),
                                ("resolved_at__isnull", True),
                                ("resolved_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_receipt_discrepancy_resolved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("reason__isnull", True),
                            models.Q(
                                models.Q(("reason", ""), _negated=True),
                                ("reason", django.db.models.functions.text.Trim("reason")),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_receipt_discrepancy_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("resolved_by__isnull", True),
                            models.Q(("resolved_by", models.F("counted_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_fg_receipt_discrepancy_resolved_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_fg_receipt_discrepancy_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FgStockBalance",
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
                ("on_hand_qty", models.IntegerField()),
                ("picked_qty", models.IntegerField(db_default=0)),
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
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.fglocation",
                    ),
                ),
                (
                    "qc_release",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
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
                "db_table": "fg_stock_balance",
                "indexes": [
                    models.Index(fields=["serial"], name="ix_fgbal_serial"),
                    models.Index(fields=["location"], name="ix_fgbal_location"),
                    models.Index(fields=["created_by"], name="ix_fgbal_created_by"),
                    models.Index(fields=["updated_by"], name="ix_fgbal_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("qc_release", "location"), name="uq_fg_stock_balance_place"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("on_hand_qty__gte", 0)),
                        name="ck_fg_stock_balance_on_hand_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("picked_qty__gte", 0), ("picked_qty__lte", models.F("on_hand_qty"))
                        ),
                        name="ck_fg_stock_balance_picked_within_on_hand",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_fg_stock_balance_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FgStockLedgerEntry",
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
                ("transaction_id", models.UUIDField()),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("RECEIPT", "Counted goods of a QC release, into storage"),
                            ("MOVE", "From one location to another"),
                            ("COUNT_IN", "Surplus of an approved count"),
                            ("COUNT_OUT", "Shortage of an approved count"),
                            (
                                "RECEIPT_RETURN",
                                "Out of storage into a return: a wrong receipt or a wrong grade",
                            ),
                            ("DISPATCH", "Left the factory with a shipment"),
                            ("ISSUE_REWORK", "Blocked goods handed to rework"),
                            ("ISSUE_SCRAP", "Blocked goods handed to scrap"),
                            ("RETURN_IN", "Counted goods of a return, into quarantine"),
                            (
                                "RETURN_RELEASED",
                                "Out of quarantine into storage under the new QC release",
                            ),
                            ("RETURN_REWORK", "Out of quarantine to rework"),
                            ("RETURN_SCRAP", "Out of quarantine to scrap"),
                        ],
                        max_length=15,
                    ),
                ),
                ("qty", models.IntegerField()),
                ("reason", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "recorded_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "blocked_disposition",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityblockedgoodsdisposition",
                    ),
                ),
                (
                    "count_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.fgcountline",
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
                        to="platform_core.fglocation",
                    ),
                ),
                (
                    "qc_release",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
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
                        to="platform_core.fgreceipt",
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
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "shipment_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dispatchshipmentline",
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
                        to="platform_core.fglocation",
                    ),
                ),
            ],
            options={
                "db_table": "fg_stock_ledger",
                "indexes": [
                    models.Index(fields=["qc_release", "to_location"], name="ix_fgled_release_to"),
                    models.Index(fields=["qc_release", "from_location"], name="ix_fgled_release_from"),
                    models.Index(fields=["serial", "recorded_at"], name="ix_fgled_serial_time"),
                    models.Index(fields=["transaction_id"], name="ix_fgled_transaction_id"),
                    models.Index(fields=["from_location"], name="ix_fgled_from_location"),
                    models.Index(fields=["to_location"], name="ix_fgled_to_location"),
                    models.Index(fields=["receipt"], name="ix_fgled_receipt"),
                    models.Index(fields=["count_line"], name="ix_fgled_count_line"),
                    models.Index(fields=["shipment_line"], name="ix_fgled_shipment_line"),
                    models.Index(fields=["blocked_disposition"], name="ix_fgled_blocked_disposition"),
                    models.Index(fields=["recorded_by"], name="ix_fgled_recorded_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "RECEIPT",
                                    "MOVE",
                                    "COUNT_IN",
                                    "COUNT_OUT",
                                    "RECEIPT_RETURN",
                                    "DISPATCH",
                                    "ISSUE_REWORK",
                                    "ISSUE_SCRAP",
                                    "RETURN_IN",
                                    "RETURN_RELEASED",
                                    "RETURN_REWORK",
                                    "RETURN_SCRAP",
                                ],
                            )
                        ),
                        name="ck_fg_stock_ledger_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_fg_stock_ledger_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind", "RECEIPT"),
                                ("qc_release__isnull", False),
                                ("receipt__isnull", False),
                                ("to_location__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("from_location__isnull", True),
                                ("shipment_line__isnull", True),
                            ),
                            models.Q(
                                ("kind", "MOVE"),
                                ("from_location__isnull", False),
                                ("qc_release__isnull", False),
                                ("to_location__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                            ),
                            models.Q(
                                ("kind", "COUNT_IN"),
                                ("count_line__isnull", False),
                                ("qc_release__isnull", False),
                                ("to_location__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("from_location__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                            ),
                            models.Q(
                                ("kind", "COUNT_OUT"),
                                ("count_line__isnull", False),
                                ("from_location__isnull", False),
                                ("qc_release__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            models.Q(
                                ("kind", "RECEIPT_RETURN"),
                                ("from_location__isnull", False),
                                ("qc_release__isnull", False),
                                ("receipt__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("shipment_line__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            models.Q(
                                ("kind", "DISPATCH"),
                                ("from_location__isnull", False),
                                ("qc_release__isnull", False),
                                ("shipment_line__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("receipt__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            models.Q(
                                ("kind", "ISSUE_REWORK"),
                                ("blocked_disposition__isnull", False),
                                ("from_location__isnull", False),
                                ("qc_release__isnull", False),
                                ("count_line__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            models.Q(
                                ("kind", "ISSUE_SCRAP"),
                                ("blocked_disposition__isnull", False),
                                ("from_location__isnull", False),
                                ("qc_release__isnull", False),
                                ("count_line__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            models.Q(
                                ("kind", "RETURN_IN"),
                                ("to_location__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("from_location__isnull", True),
                                ("qc_release__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                            ),
                            models.Q(
                                ("kind", "RETURN_RELEASED"),
                                ("from_location__isnull", False),
                                ("qc_release__isnull", False),
                                ("to_location__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                            ),
                            models.Q(
                                ("kind", "RETURN_REWORK"),
                                ("from_location__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("qc_release__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            models.Q(
                                ("kind", "RETURN_SCRAP"),
                                ("from_location__isnull", False),
                                ("blocked_disposition__isnull", True),
                                ("count_line__isnull", True),
                                ("qc_release__isnull", True),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_stock_ledger_kind_shape",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("from_location__isnull", True),
                            ("to_location__isnull", True),
                            models.Q(("from_location", models.F("to_location")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_fg_stock_ledger_two_locations",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("reason__isnull", True),
                                models.Q(
                                    (
                                        "kind__in",
                                        ["MOVE", "COUNT_IN", "COUNT_OUT", "RECEIPT_RETURN"],
                                    ),
                                    _negated=True,
                                ),
                            ),
                            models.Q(
                                ("reason__isnull", False),
                                models.Q(("reason", ""), _negated=True),
                                ("reason", django.db.models.functions.text.Trim("reason")),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_fg_stock_ledger_reason",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("receipt__isnull", False)),
                        fields=("receipt", "kind"),
                        name="uq_fg_stock_ledger_receipt_once",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("count_line__isnull", False)),
                        fields=("count_line",),
                        name="uq_fg_stock_ledger_count_once",
                    ),
                ],
            },
        ),
    ]
