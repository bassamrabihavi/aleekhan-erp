"""PHASE_08 / 08.2b (WORK-AHEAD, the phase is not formally started): product inspection, QC decision, release and
return tables - generated from ``platform_core/quality/product_models.py``. Temporary number, see
``0800_phase08_quality_core``.

17 tables (docs/discovery/PHASE_08_DISCOVERY.md sections 4 - 6) with every PK / FK (PROTECT) / UNIQUE / partial UNIQUE /
CHECK / index. Triggers and the FK naming follow in ``0805``, the rollback guard in ``0806``. Seeds nothing.

Reverse: drops the tables (the ``0806`` reverse refuses first while any of them holds a row).
"""

import uuid

import django.contrib.postgres.fields
import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0803_phase08_matrix_v80"),
    ]

    operations = [
        migrations.CreateModel(
            name="QualityReturnNotice",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "return_id",
                    models.UUIDField(
                        db_comment="Return id of PHASE_09, no foreign key until its table exists"
                    ),
                ),
                (
                    "receipt_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="Receipt id of PHASE_09, no foreign key until its table exists",
                        null=True,
                    ),
                ),
                ("received_quantity", models.IntegerField()),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                (
                    "end_kind",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("DECIDED", "Our decision"),
                            ("COUNT_ZERO", "Nothing was counted, so there is no request"),
                        ],
                        max_length=10,
                        null=True,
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
                    "serial",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "unit",
                    models.ForeignKey(
                        db_column="uom_code",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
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
                "db_table": "quality_return_notice",
                "indexes": [
                    models.Index(fields=["receipt_id"], name="ix_qrnot_receipt_id"),
                    models.Index(fields=["serial"], name="ix_qrnot_serial"),
                    models.Index(fields=["unit"], name="ix_qrnot_unit"),
                    models.Index(fields=["created_by"], name="ix_qrnot_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qrnot_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("return_id",), name="uq_quality_return_notice_return"),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_quality_return_notice_person",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("received_quantity__isnull", True),
                            ("received_quantity__gte", 1),
                            _connector="OR",
                        ),
                        name="ck_quality_return_notice_received_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("unit__in", ["PIECE", "PAIR"])),
                        name="ck_quality_return_notice_unit",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("end_kind__isnull", True), ("ended_at__isnull", True)),
                            models.Q(
                                ("end_kind__isnull", False),
                                ("ended_at__isnull", False),
                                ("end_kind__in", ["DECIDED", "COUNT_ZERO"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_return_notice_ended",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_return_notice_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityInspection",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "content_editors",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.UUIDField(),
                        db_default=models.Value(
                            [],
                            django.contrib.postgres.fields.ArrayField(
                                base_field=models.UUIDField(), size=None
                            ),
                        ),
                        size=None,
                    ),
                ),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("inspection_no", models.CharField(max_length=32)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("PRODUCT", "A QC submission of Production"),
                            ("RETURN", "Counted goods of a return"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Being recorded"),
                            ("SUBMITTED", "Finished by the inspector (content frozen)"),
                            ("DECIDED", "Decided by another person"),
                            ("CANCELLED", "Cancelled with a reason"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
                    ),
                ),
                ("sample_size", models.IntegerField(blank=True, null=True)),
                ("inspected_quantity", models.IntegerField(blank=True, null=True)),
                ("open_quantity", models.IntegerField(blank=True, null=True)),
                ("required_grade_text", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "required_grade_mapping",
                    models.CharField(
                        choices=[
                            ("EXACT_CODE", "The text of the order is an approved product grade"),
                            ("NOT_MAPPED", "The text of the order is no approved product grade"),
                            ("NO_REQUIREMENT", "The order names no grade"),
                        ],
                        max_length=16,
                    ),
                ),
                ("required_order_version", models.IntegerField()),
                (
                    "required_captured_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("note", models.CharField(blank=True, max_length=1000, null=True)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "cancelled_by",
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
                    "inspected_by",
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
                    "qc_submission",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qcsubmission",
                    ),
                ),
                (
                    "required_grade",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitygrade",
                    ),
                ),
                (
                    "sample_plan_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitysampleplanrevision",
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
                    "spec_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspecrevision",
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
                "db_table": "quality_inspection",
                "indexes": [
                    models.Index(fields=["status", "created_at"], name="ix_qinsp_list"),
                    models.Index(fields=["qc_submission"], name="ix_qinsp_qc_submission"),
                    models.Index(fields=["serial"], name="ix_qinsp_serial"),
                    models.Index(fields=["spec_revision"], name="ix_qinsp_spec_revision"),
                    models.Index(fields=["sample_plan_revision"], name="ix_qinsp_sample_plan_revision"),
                    models.Index(fields=["required_grade"], name="ix_qinsp_required_grade"),
                    models.Index(fields=["inspected_by"], name="ix_qinsp_inspected_by"),
                    models.Index(fields=["decided_by"], name="ix_qinsp_decided_by"),
                    models.Index(fields=["cancelled_by"], name="ix_qinsp_cancelled_by"),
                    models.Index(fields=["created_by"], name="ix_qinsp_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qinsp_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("inspection_no",), name="uq_quality_inspection_no"),
                    models.UniqueConstraint(
                        condition=models.Q(("status__in", ["DRAFT", "SUBMITTED"])),
                        fields=("qc_submission",),
                        name="uq_quality_inspection_one_open_submission",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("inspection_no", ""), _negated=True),
                            ("inspection_no", django.db.models.functions.text.Trim("inspection_no")),
                        ),
                        name="ck_quality_inspection_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_quality_inspection_starter",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["PRODUCT", "RETURN"])),
                        name="ck_quality_inspection_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["DRAFT", "SUBMITTED", "DECIDED", "CANCELLED"])),
                        name="ck_quality_inspection_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("sample_size__isnull", True), ("sample_size__gte", 1), _connector="OR"
                        ),
                        name="ck_quality_inspection_sample_size",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("inspected_quantity__isnull", True),
                            ("inspected_quantity__gte", 1),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_inspected_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("required_grade_mapping__in", ["EXACT_CODE", "NOT_MAPPED", "NO_REQUIREMENT"])
                        ),
                        name="ck_quality_inspection_required_grade_mapping",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("required_grade_mapping", "EXACT_CODE"),
                                ("required_grade__isnull", False),
                                ("required_grade_text__isnull", False),
                            ),
                            models.Q(
                                ("required_grade_mapping", "NOT_MAPPED"),
                                ("required_grade_text__isnull", False),
                                ("required_grade__isnull", True),
                            ),
                            models.Q(
                                ("required_grade_mapping", "NO_REQUIREMENT"),
                                ("required_grade__isnull", True),
                                ("required_grade_text__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_required_grade",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("required_order_version__gte", 0)),
                        name="ck_quality_inspection_order_version",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("note__isnull", True),
                            models.Q(
                                models.Q(("note", ""), _negated=True),
                                ("note", django.db.models.functions.text.Trim("note")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["CANCELLED", "DRAFT"]),
                                ("inspected_by__isnull", True),
                                ("open_quantity__isnull", True),
                                ("submitted_at__isnull", True),
                            ),
                            models.Q(
                                models.Q(("status", "DRAFT"), _negated=True),
                                ("inspected_by__isnull", False),
                                ("inspected_quantity__isnull", False),
                                ("open_quantity__isnull", False),
                                ("submitted_at__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "DECIDED"),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status", "DECIDED"), _negated=True),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("inspected_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "CANCELLED"),
                                ("cancel_reason__isnull", False),
                                ("cancelled_at__isnull", False),
                                ("cancelled_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status", "CANCELLED"), _negated=True),
                                ("cancel_reason__isnull", True),
                                ("cancelled_at__isnull", True),
                                ("cancelled_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_cancelled",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("cancel_reason__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_inspection_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDisposition",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("sequence_no", models.IntegerField()),
                ("note", models.CharField(max_length=500)),
                ("decided_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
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
                    "qc_submission",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qcsubmission",
                    ),
                ),
                (
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspection",
                    ),
                ),
            ],
            options={
                "db_table": "quality_disposition",
                "indexes": [models.Index(fields=["decided_by"], name="ix_qdisp_decided_by")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("qc_submission", "sequence_no"), name="uq_quality_disposition_sequence"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("sequence_no__isnull", True), ("sequence_no__gte", 1), _connector="OR"
                        ),
                        name="ck_quality_disposition_sequence_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("note"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("note"), 500
                            ),
                        ),
                        name="ck_quality_disposition_note",
                    ),
                    models.UniqueConstraint(fields=("inspection",), name="uq_quality_disposition_inspection"),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDispositionLine",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("line_no", models.IntegerField()),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("RELEASED", "Released"),
                            ("REWORK", "Rework"),
                            ("HOLD", "Held (not final)"),
                            ("SCRAP", "Scrap"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("UNDECIDED", "From the undecided quantity"),
                            ("HELD", "From the held quantity"),
                        ],
                        max_length=10,
                    ),
                ),
                ("quantity", models.IntegerField()),
                ("note", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "defect",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydefect",
                    ),
                ),
                (
                    "deviation_permit",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydeviationpermit",
                    ),
                ),
                (
                    "disposition",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydisposition",
                    ),
                ),
                (
                    "grade",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitygrade",
                    ),
                ),
                (
                    "ncr",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
                    ),
                ),
            ],
            options={
                "db_table": "quality_disposition_line",
                "indexes": [
                    models.Index(fields=["grade"], name="ix_qdln_grade"),
                    models.Index(fields=["deviation_permit"], name="ix_qdln_deviation_permit"),
                    models.Index(fields=["defect"], name="ix_qdln_defect"),
                    models.Index(fields=["ncr"], name="ix_qdln_ncr"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("disposition", "line_no"), name="uq_quality_disposition_line_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_no__isnull", True), ("line_no__gte", 1), _connector="OR"),
                        name="ck_quality_disposition_line_line_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__isnull", True), ("quantity__gte", 1), _connector="OR"),
                        name="ck_quality_disposition_line_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["RELEASED", "REWORK", "HOLD", "SCRAP"])),
                        name="ck_quality_disposition_line_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source__in", ["UNDECIDED", "HELD"])),
                        name="ck_quality_disposition_line_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind", "HOLD"), ("source", "HELD"), _negated=True),
                        name="ck_quality_disposition_line_hold_undecided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("grade__isnull", True), ("kind", "RELEASED"), _connector="OR"),
                        name="ck_quality_disposition_line_grade_released",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("deviation_permit__isnull", True), ("grade__isnull", False), _connector="OR"
                        ),
                        name="ck_quality_disposition_line_permit_grade",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("note__isnull", True),
                            models.Q(
                                models.Q(("note", ""), _negated=True),
                                ("note", django.db.models.functions.text.Trim("note")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_disposition_line_note",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDispositionReversal",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("reason", models.CharField(max_length=500)),
                ("reversed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "disposition",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydisposition",
                    ),
                ),
                (
                    "reversed_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
            ],
            options={
                "db_table": "quality_disposition_reversal",
                "indexes": [models.Index(fields=["reversed_by"], name="ix_qdrev_reversed_by")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("disposition",), name="uq_quality_disposition_reversal_once"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 500
                            ),
                        ),
                        name="ck_quality_disposition_reversal_reason",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityGradeResult",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "stage",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed by an inspector"),
                            ("FINAL", "Decided by another person"),
                        ],
                        max_length=8,
                    ),
                ),
                ("proposal_no", models.IntegerField(db_default=1)),
                ("quantity", models.IntegerField()),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "grade",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitygrade",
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
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspection",
                    ),
                ),
            ],
            options={
                "db_table": "quality_grade_result",
                "indexes": [
                    models.Index(fields=["grade"], name="ix_qgres_grade"),
                    models.Index(fields=["recorded_by"], name="ix_qgres_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("inspection", "stage", "proposal_no", "grade"),
                        name="uq_quality_grade_result_grade",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("stage__in", ["PROPOSED", "FINAL"])),
                        name="ck_quality_grade_result_stage",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("proposal_no__isnull", True), ("proposal_no__gte", 1), _connector="OR"
                        ),
                        name="ck_quality_grade_result_proposal_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__isnull", True), ("quantity__gte", 1), _connector="OR"),
                        name="ck_quality_grade_result_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("stage", "PROPOSED"), ("proposal_no", 1), _connector="OR"),
                        name="ck_quality_grade_result_one_final",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityInspectionDefect",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "severity",
                    models.CharField(
                        choices=[("CRITICAL", "Critical"), ("MAJOR", "Major"), ("MINOR", "Minor")],
                        max_length=8,
                    ),
                ),
                ("quantity", models.IntegerField()),
                ("note", models.CharField(blank=True, max_length=1000, null=True)),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "defect",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydefect",
                    ),
                ),
                (
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspection",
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
                    "supersedes",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspectiondefect",
                    ),
                ),
            ],
            options={
                "db_table": "quality_inspection_defect",
                "indexes": [
                    models.Index(fields=["inspection"], name="ix_qidef_inspection"),
                    models.Index(fields=["defect"], name="ix_qidef_defect"),
                    models.Index(fields=["recorded_by"], name="ix_qidef_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("supersedes",), name="uq_quality_inspection_defect_one_successor"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("severity__in", ["CRITICAL", "MAJOR", "MINOR"])),
                        name="ck_quality_inspection_defect_severity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__isnull", True), ("quantity__gte", 1), _connector="OR"),
                        name="ck_quality_inspection_defect_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("note__isnull", True),
                            models.Q(
                                models.Q(("note", ""), _negated=True),
                                ("note", django.db.models.functions.text.Trim("note")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_defect_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("supersedes__isnull", True),
                            models.Q(("supersedes", models.F("id")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_inspection_defect_not_itself",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityMeasurement",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("sample_no", models.IntegerField()),
                ("value", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                (
                    "visual_result",
                    models.CharField(
                        blank=True,
                        choices=[("CONFORMING", "Conforming"), ("NON_CONFORMING", "Not conforming")],
                        max_length=16,
                        null=True,
                    ),
                ),
                ("uom", models.CharField(blank=True, max_length=16, null=True)),
                (
                    "instrument_calibration",
                    models.CharField(
                        choices=[
                            ("VALID", "Valid"),
                            ("EXPIRED", "Expired"),
                            ("NEVER_CALIBRATED", "Never calibrated"),
                            ("FAILED", "Failed"),
                            ("NOT_VERIFIED", "Not checked"),
                            ("NOT_REQUIRED", "No instrument needed"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "judgement",
                    models.CharField(
                        choices=[
                            ("WITHIN", "Within the limits"),
                            ("OUTSIDE", "Outside the limits"),
                            ("NOT_JUDGED", "Not judged"),
                        ],
                        max_length=12,
                    ),
                ),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "characteristic",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspeccharacteristic",
                    ),
                ),
                (
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspection",
                    ),
                ),
                (
                    "instrument",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.measuringinstrument",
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
                    "supersedes",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitymeasurement",
                    ),
                ),
            ],
            options={
                "db_table": "quality_measurement",
                "indexes": [
                    models.Index(fields=["inspection"], name="ix_qmeas_inspection"),
                    models.Index(fields=["characteristic"], name="ix_qmeas_characteristic"),
                    models.Index(fields=["instrument"], name="ix_qmeas_instrument"),
                    models.Index(fields=["recorded_by"], name="ix_qmeas_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("supersedes__isnull", True)),
                        fields=("inspection", "characteristic", "sample_no"),
                        name="uq_quality_measurement_first",
                    ),
                    models.UniqueConstraint(
                        fields=("supersedes",), name="uq_quality_measurement_one_successor"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("sample_no__isnull", True), ("sample_no__gte", 1), _connector="OR"
                        ),
                        name="ck_quality_measurement_sample_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("value__isnull", False), ("visual_result__isnull", True)),
                            models.Q(("value__isnull", True), ("visual_result__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_quality_measurement_one_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("visual_result__isnull", True),
                            ("visual_result__in", ["CONFORMING", "NON_CONFORMING"]),
                            _connector="OR",
                        ),
                        name="ck_quality_measurement_visual_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "instrument_calibration__in",
                                [
                                    "VALID",
                                    "EXPIRED",
                                    "NEVER_CALIBRATED",
                                    "FAILED",
                                    "NOT_VERIFIED",
                                    "NOT_REQUIRED",
                                ],
                            )
                        ),
                        name="ck_quality_measurement_instrument_calibration",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("judgement__in", ["WITHIN", "OUTSIDE", "NOT_JUDGED"])),
                        name="ck_quality_measurement_judgement",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("instrument_calibration", "NOT_VERIFIED"),
                            models.Q(
                                ("instrument_calibration", "NOT_REQUIRED"), ("instrument__isnull", True)
                            ),
                            models.Q(
                                models.Q(("instrument_calibration", "NOT_REQUIRED"), _negated=True),
                                ("instrument__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_measurement_calibration_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("supersedes__isnull", True),
                            models.Q(("supersedes", models.F("id")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_measurement_not_itself",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityReleaseRecord",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("QC_DISPOSITION", "A RELEASED line of the final gate"),
                            ("CORRECTION", "Right grade of goods that are not received yet"),
                            ("CUSTOMER_RETURN", "A RELEASED part of a return"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("ACTIVE", "May be received and shipped"),
                            ("ON_HOLD", "Held (product hold)"),
                            ("WITHDRAWN", "Withdrawn (final)"),
                        ],
                        db_default="ACTIVE",
                        max_length=10,
                    ),
                ),
                (
                    "customer_return_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="Return id of PHASE_09, no foreign key until its table exists",
                        null=True,
                    ),
                ),
                ("quantity", models.IntegerField()),
                ("closed_for_receipt_quantity", models.IntegerField(db_default=0)),
                ("released_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("withdrawn_at", models.DateTimeField(blank=True, null=True)),
                ("withdrawal_reason", models.CharField(blank=True, max_length=500, null=True)),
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
                    "deviation_permit",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydeviationpermit",
                    ),
                ),
                (
                    "disposition",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydisposition",
                    ),
                ),
                (
                    "disposition_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydispositionline",
                    ),
                ),
                (
                    "grade",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitygrade",
                    ),
                ),
                (
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspection",
                    ),
                ),
                (
                    "qc_submission",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qcsubmission",
                    ),
                ),
                (
                    "released_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "replaces",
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
                    "serial",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.serial",
                    ),
                ),
                (
                    "unit",
                    models.ForeignKey(
                        db_column="uom_code",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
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
                    "withdrawn_by",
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
                "db_table": "quality_release_record",
                "indexes": [
                    models.Index(fields=["serial", "grade", "state"], name="ix_qrel_serial_grade_state"),
                    models.Index(fields=["work_batch"], name="ix_qrel_work_batch"),
                    models.Index(fields=["qc_submission"], name="ix_qrel_qc_submission"),
                    models.Index(fields=["inspection"], name="ix_qrel_inspection"),
                    models.Index(fields=["disposition"], name="ix_qrel_disposition"),
                    models.Index(fields=["replaces"], name="ix_qrel_replaces"),
                    models.Index(fields=["customer_return_id"], name="ix_qrel_customer_return_id"),
                    models.Index(fields=["grade"], name="ix_qrel_grade"),
                    models.Index(fields=["deviation_permit"], name="ix_qrel_deviation_permit"),
                    models.Index(fields=["unit"], name="ix_qrel_unit"),
                    models.Index(fields=["released_by"], name="ix_qrel_released_by"),
                    models.Index(fields=["withdrawn_by"], name="ix_qrel_withdrawn_by"),
                    models.Index(fields=["created_by"], name="ix_qrel_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qrel_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("disposition_line",), name="uq_quality_release_record_line"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("origin__in", ["QC_DISPOSITION", "CORRECTION", "CUSTOMER_RETURN"])
                        ),
                        name="ck_quality_release_record_origin",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["ACTIVE", "ON_HOLD", "WITHDRAWN"])),
                        name="ck_quality_release_record_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("replaces__isnull", True),
                            models.Q(("replaces", models.F("id")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_release_record_not_itself",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__isnull", True), ("quantity__gte", 1), _connector="OR"),
                        name="ck_quality_release_record_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("unit__in", ["PIECE", "PAIR"])),
                        name="ck_quality_release_record_unit",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("closed_for_receipt_quantity", 0),
                            models.Q(
                                ("closed_for_receipt_quantity__gte", 1),
                                ("closed_for_receipt_quantity__lt", models.F("quantity")),
                                models.Q(("state", "WITHDRAWN"), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_release_record_closed_part",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "WITHDRAWN"),
                                ("withdrawal_reason__isnull", False),
                                ("withdrawn_at__isnull", False),
                                ("withdrawn_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state", "WITHDRAWN"), _negated=True),
                                ("withdrawal_reason__isnull", True),
                                ("withdrawn_at__isnull", True),
                                ("withdrawn_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_release_record_withdrawn",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("withdrawal_reason__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("withdrawal_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("withdrawal_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_release_record_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_release_record_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityProductHold",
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
                            ("ACTIVE", "Active"),
                            ("RELEASED", "Lifted by another person"),
                            ("RECORD_WITHDRAWN", "Ended with its release record"),
                        ],
                        db_default="ACTIVE",
                        max_length=16,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                ("applied_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("released_at", models.DateTimeField(blank=True, null=True)),
                ("release_note", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "applied_by",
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
                    "ncr",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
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
                    "release_record",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
            ],
            options={
                "db_table": "quality_product_hold",
                "indexes": [
                    models.Index(fields=["release_record"], name="ix_qphold_release_record"),
                    models.Index(fields=["ncr"], name="ix_qphold_ncr"),
                    models.Index(fields=["applied_by"], name="ix_qphold_applied_by"),
                    models.Index(fields=["released_by"], name="ix_qphold_released_by"),
                    models.Index(fields=["created_by"], name="ix_qphold_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qphold_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status", "ACTIVE")),
                        fields=("release_record",),
                        name="uq_quality_product_hold_one_active",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "RELEASED", "RECORD_WITHDRAWN"])),
                        name="ck_quality_product_hold_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 500
                            ),
                            models.Q(
                                ("release_note__isnull", True),
                                models.Q(
                                    django.db.models.lookups.GreaterThanOrEqual(
                                        django.db.models.functions.text.Length("release_note"), 3
                                    ),
                                    django.db.models.lookups.LessThanOrEqual(
                                        django.db.models.functions.text.Length("release_note"), 500
                                    ),
                                ),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_product_hold_texts",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "RELEASED"),
                                ("release_note__isnull", False),
                                ("released_at__isnull", False),
                                ("released_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status", "RELEASED"), _negated=True),
                                ("release_note__isnull", True),
                                ("released_at__isnull", True),
                                ("released_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_product_hold_released",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("released_by__isnull", True),
                            models.Q(("released_by", models.F("applied_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_product_hold_released_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_product_hold_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityProductEvidence",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("added_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "added_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "disposition_reversal",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydispositionreversal",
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
                    "inspection",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspection",
                    ),
                ),
                (
                    "inspection_defect",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspectiondefect",
                    ),
                ),
                (
                    "product_hold",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityproducthold",
                    ),
                ),
                (
                    "release_record",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
            ],
            options={
                "db_table": "quality_product_evidence",
                "indexes": [
                    models.Index(fields=["inspection_defect"], name="ix_qpev_inspection_defect"),
                    models.Index(fields=["disposition_reversal"], name="ix_qpev_disposition_reversal"),
                    models.Index(fields=["release_record"], name="ix_qpev_release_record"),
                    models.Index(fields=["product_hold"], name="ix_qpev_product_hold"),
                    models.Index(fields=["document_revision"], name="ix_qpev_document_revision"),
                    models.Index(fields=["added_by"], name="ix_qpev_added_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=(
                            "inspection",
                            "inspection_defect",
                            "disposition_reversal",
                            "release_record",
                            "product_hold",
                            "document_revision",
                        ),
                        name="uq_quality_product_evidence_document",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("inspection__isnull", False),
                                ("disposition_reversal__isnull", True),
                                ("inspection_defect__isnull", True),
                                ("product_hold__isnull", True),
                                ("release_record__isnull", True),
                            ),
                            models.Q(
                                ("inspection_defect__isnull", False),
                                ("disposition_reversal__isnull", True),
                                ("inspection__isnull", True),
                                ("product_hold__isnull", True),
                                ("release_record__isnull", True),
                            ),
                            models.Q(
                                ("disposition_reversal__isnull", False),
                                ("inspection__isnull", True),
                                ("inspection_defect__isnull", True),
                                ("product_hold__isnull", True),
                                ("release_record__isnull", True),
                            ),
                            models.Q(
                                ("release_record__isnull", False),
                                ("disposition_reversal__isnull", True),
                                ("inspection__isnull", True),
                                ("inspection_defect__isnull", True),
                                ("product_hold__isnull", True),
                            ),
                            models.Q(
                                ("product_hold__isnull", False),
                                ("disposition_reversal__isnull", True),
                                ("inspection__isnull", True),
                                ("inspection_defect__isnull", True),
                                ("release_record__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_product_evidence_one_owner",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityBlockedGoodsDisposition",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("kind", models.CharField(choices=[("REWORK", "Rework"), ("SCRAP", "Scrap")], max_length=8)),
                ("quantity", models.IntegerField()),
                ("issued_quantity", models.IntegerField(db_default=0)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("OPEN", "Not (completely) posted out"),
                            ("ISSUED", "Posted out completely"),
                            ("ENDED", "The rest cannot be posted out"),
                        ],
                        db_default="OPEN",
                        max_length=8,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                ("scrap_confirmed", models.BooleanField(db_default=False)),
                ("decided_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                ("end_reason", models.CharField(blank=True, max_length=500, null=True)),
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
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "defect",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydefect",
                    ),
                ),
                (
                    "ended_by",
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
                    "ncr",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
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
                    "product_hold",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityproducthold",
                    ),
                ),
                (
                    "release_record",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
            ],
            options={
                "db_table": "quality_blocked_goods_disposition",
                "indexes": [
                    models.Index(fields=["release_record"], name="ix_qblk_release_record"),
                    models.Index(fields=["product_hold"], name="ix_qblk_product_hold"),
                    models.Index(fields=["defect"], name="ix_qblk_defect"),
                    models.Index(fields=["ncr"], name="ix_qblk_ncr"),
                    models.Index(fields=["decided_by"], name="ix_qblk_decided_by"),
                    models.Index(fields=["ended_by"], name="ix_qblk_ended_by"),
                    models.Index(fields=["created_by"], name="ix_qblk_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qblk_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["REWORK", "SCRAP"])),
                        name="ck_quality_blocked_goods_disposition_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["OPEN", "ISSUED", "ENDED"])),
                        name="ck_quality_blocked_goods_disposition_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__isnull", True), ("quantity__gte", 1), _connector="OR"),
                        name="ck_quality_blocked_goods_disposition_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("issued_quantity__gte", 0),
                            models.Q(
                                models.Q(
                                    ("issued_quantity__lt", models.F("quantity")),
                                    ("state__in", ["OPEN", "ENDED"]),
                                ),
                                models.Q(("issued_quantity", models.F("quantity")), ("state", "ISSUED")),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_blocked_goods_disposition_issued",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind", "SCRAP"), ("scrap_confirmed", True)),
                            models.Q(models.Q(("kind", "SCRAP"), _negated=True), ("scrap_confirmed", False)),
                            _connector="OR",
                        ),
                        name="ck_quality_blocked_goods_disposition_scrap_confirmed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 500
                            ),
                        ),
                        name="ck_quality_blocked_goods_disposition_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("end_reason__isnull", False),
                                ("ended_at__isnull", False),
                                ("ended_by__isnull", False),
                                ("state", "ENDED"),
                            ),
                            models.Q(
                                models.Q(("state", "ENDED"), _negated=True),
                                ("end_reason__isnull", True),
                                ("ended_at__isnull", True),
                                ("ended_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_blocked_goods_disposition_ended",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("ended_by__isnull", True),
                            models.Q(("ended_by", models.F("decided_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_blocked_goods_disposition_ended_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("end_reason__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("end_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("end_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_blocked_goods_disposition_end_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_blocked_goods_disposition_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityReturnNoticeRecord",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "notice",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreturnnotice",
                    ),
                ),
                (
                    "release_record",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
            ],
            options={
                "db_table": "quality_return_notice_record",
                "indexes": [models.Index(fields=["release_record"], name="ix_qrnrec_release_record")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("notice", "release_record"), name="uq_quality_return_notice_record_once"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityReturnReinspection",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "return_id",
                    models.UUIDField(
                        db_comment="Return id of PHASE_09, no foreign key until its table exists"
                    ),
                ),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("REFUSED", "Refused by the customer"),
                            ("AFTER_ACCEPTANCE", "Sent back after acceptance"),
                            ("DISPATCH_ENTRY_ERROR", "Dispatch entered by mistake"),
                            ("RECEIPT_ENTRY_ERROR", "Receipt entered by mistake"),
                            ("GRADE_ERROR", "Count right, grade wrong"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("REQUESTED", "Requested"),
                            ("IN_INSPECTION", "Being inspected"),
                            ("DECIDED", "Decided"),
                        ],
                        db_default="REQUESTED",
                        max_length=16,
                    ),
                ),
                (
                    "shipment_line_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="Shipment line id of PHASE_09, no foreign key until its table exists",
                        null=True,
                    ),
                ),
                (
                    "receipt_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="Receipt id of PHASE_09, no foreign key until its table exists",
                        null=True,
                    ),
                ),
                ("counted_quantity", models.IntegerField()),
                ("shipped_quantities", models.JSONField(blank=True, null=True)),
                ("reason", models.CharField(max_length=500)),
                ("received_at", models.DateTimeField()),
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
                    "graded_release_record",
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
                    "notice",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreturnnotice",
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
                    "unit",
                    models.ForeignKey(
                        db_column="uom_code",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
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
                "db_table": "quality_return_reinspection",
                "indexes": [
                    models.Index(fields=["state", "created_at"], name="ix_qrreq_list"),
                    models.Index(fields=["shipment_line_id"], name="ix_qrreq_shipment_line_id"),
                    models.Index(fields=["graded_release_record"], name="ix_qrreq_graded_release_record"),
                    models.Index(fields=["serial"], name="ix_qrreq_serial"),
                    models.Index(fields=["unit"], name="ix_qrreq_unit"),
                    models.Index(fields=["created_by"], name="ix_qrreq_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qrreq_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("notice",), name="uq_quality_return_reinspection_notice"),
                    models.UniqueConstraint(
                        fields=("return_id",), name="uq_quality_return_reinspection_return"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("origin", "RECEIPT_ENTRY_ERROR")),
                        fields=("receipt_id",),
                        name="uq_quality_return_reinspection_receipt",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_quality_return_reinspection_person",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "origin__in",
                                [
                                    "REFUSED",
                                    "AFTER_ACCEPTANCE",
                                    "DISPATCH_ENTRY_ERROR",
                                    "RECEIPT_ENTRY_ERROR",
                                    "GRADE_ERROR",
                                ],
                            )
                        ),
                        name="ck_quality_return_reinspection_origin",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["REQUESTED", "IN_INSPECTION", "DECIDED"])),
                        name="ck_quality_return_reinspection_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("origin", "RECEIPT_ENTRY_ERROR"),
                                ("receipt_id__isnull", False),
                                ("graded_release_record__isnull", True),
                                ("shipment_line_id__isnull", True),
                                ("shipped_quantities__isnull", True),
                            ),
                            models.Q(
                                ("origin", "GRADE_ERROR"),
                                ("graded_release_record__isnull", False),
                                ("receipt_id__isnull", True),
                                ("shipment_line_id__isnull", True),
                                ("shipped_quantities__isnull", True),
                            ),
                            models.Q(
                                models.Q(
                                    ("origin__in", ["RECEIPT_ENTRY_ERROR", "GRADE_ERROR"]),
                                    _negated=True,
                                ),
                                ("shipment_line_id__isnull", False),
                                ("shipped_quantities__isnull", False),
                                ("graded_release_record__isnull", True),
                                ("receipt_id__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_return_reinspection_reference",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("counted_quantity__isnull", True), ("counted_quantity__gte", 1), _connector="OR"
                        ),
                        name="ck_quality_return_reinspection_counted_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("unit__in", ["PIECE", "PAIR"])),
                        name="ck_quality_return_reinspection_unit",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 500
                            ),
                        ),
                        name="ck_quality_return_reinspection_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_return_reinspection_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityReturnDisposition",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("note", models.CharField(max_length=500)),
                ("decided_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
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
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityinspection",
                    ),
                ),
                (
                    "ncr",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
                    ),
                ),
                (
                    "return_reinspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreturnreinspection",
                    ),
                ),
            ],
            options={
                "db_table": "quality_return_disposition",
                "indexes": [
                    models.Index(fields=["ncr"], name="ix_qrdisp_ncr"),
                    models.Index(fields=["decided_by"], name="ix_qrdisp_decided_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("inspection",), name="uq_quality_return_disposition_inspection"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("note"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("note"), 500
                            ),
                        ),
                        name="ck_quality_return_disposition_note",
                    ),
                    models.UniqueConstraint(
                        fields=("return_reinspection",), name="uq_quality_return_disposition_reinspection"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityReturnDispositionPart",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("part_no", models.IntegerField()),
                (
                    "outcome",
                    models.CharField(
                        choices=[
                            ("RELEASED", "Good: a new release record"),
                            ("REWORK", "Rework"),
                            ("SCRAP", "Scrap"),
                        ],
                        max_length=8,
                    ),
                ),
                ("quantity", models.IntegerField()),
                ("scrap_confirmed", models.BooleanField(db_default=False)),
                ("note", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "defect",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydefect",
                    ),
                ),
                (
                    "deviation_permit",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydeviationpermit",
                    ),
                ),
                (
                    "grade",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitygrade",
                    ),
                ),
                (
                    "original_release_record",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
                (
                    "return_disposition",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreturndisposition",
                    ),
                ),
            ],
            options={
                "db_table": "quality_return_disposition_part",
                "indexes": [
                    models.Index(fields=["original_release_record"], name="ix_qrpart_original_release_rec"),
                    models.Index(fields=["grade"], name="ix_qrpart_grade"),
                    models.Index(fields=["deviation_permit"], name="ix_qrpart_deviation_permit"),
                    models.Index(fields=["defect"], name="ix_qrpart_defect"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("return_disposition", "part_no"), name="uq_quality_return_disposition_part_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("part_no__isnull", True), ("part_no__gte", 1), _connector="OR"),
                        name="ck_quality_return_disposition_part_part_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__isnull", True), ("quantity__gte", 1), _connector="OR"),
                        name="ck_quality_return_disposition_part_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("outcome__in", ["RELEASED", "REWORK", "SCRAP"])),
                        name="ck_quality_return_disposition_part_outcome",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("outcome", "RELEASED"), ("grade__isnull", False)),
                            models.Q(
                                models.Q(("outcome", "RELEASED"), _negated=True), ("grade__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_return_disposition_part_grade",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("deviation_permit__isnull", True), ("grade__isnull", False), _connector="OR"
                        ),
                        name="ck_quality_return_disposition_part_permit",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("outcome", "SCRAP"), ("scrap_confirmed", True)),
                            models.Q(
                                models.Q(("outcome", "SCRAP"), _negated=True), ("scrap_confirmed", False)
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_return_disposition_part_scrap_confirmed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("note__isnull", True),
                            models.Q(
                                models.Q(("note", ""), _negated=True),
                                ("note", django.db.models.functions.text.Trim("note")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_return_disposition_part_note",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDeviationPermitUse",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "entry_kind",
                    models.CharField(
                        choices=[
                            ("USE", "Shipped under the permit"),
                            ("GIVE_BACK", "Counted pieces of a wrong entry"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "shipment_line_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="Shipment line id of PHASE_09, no foreign key until its table exists",
                        null=True,
                    ),
                ),
                ("quantity", models.IntegerField()),
                ("booked_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "booked_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "permit",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydeviationpermit",
                    ),
                ),
                (
                    "release_record",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
                (
                    "return_reinspection",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreturnreinspection",
                    ),
                ),
            ],
            options={
                "db_table": "quality_deviation_permit_use",
                "indexes": [
                    models.Index(fields=["permit"], name="ix_qdpuse_permit"),
                    models.Index(fields=["release_record"], name="ix_qdpuse_release_record"),
                    models.Index(fields=["shipment_line_id"], name="ix_qdpuse_shipment_line_id"),
                    models.Index(fields=["return_reinspection"], name="ix_qdpuse_return_reinspection"),
                    models.Index(fields=["booked_by"], name="ix_qdpuse_booked_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("entry_kind", "USE")),
                        fields=("permit", "release_record", "shipment_line_id"),
                        name="uq_quality_deviation_permit_use_line",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("entry_kind", "GIVE_BACK")),
                        fields=("release_record", "return_reinspection"),
                        name="uq_quality_deviation_permit_use_return",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("entry_kind__in", ["USE", "GIVE_BACK"])),
                        name="ck_quality_deviation_permit_use_entry_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("entry_kind", "USE"),
                                ("shipment_line_id__isnull", False),
                                ("return_reinspection__isnull", True),
                            ),
                            models.Q(
                                ("entry_kind", "GIVE_BACK"),
                                ("return_reinspection__isnull", False),
                                ("shipment_line_id__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_use_reference",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__isnull", True), ("quantity__gte", 1), _connector="OR"),
                        name="ck_quality_deviation_permit_use_quantity",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="qualityreleaserecord",
            name="return_part",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.qualityreturndispositionpart",
            ),
        ),
        migrations.AddField(
            model_name="qualityinspection",
            name="return_reinspection",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.qualityreturnreinspection",
            ),
        ),
        migrations.AddConstraint(
            model_name="qualityreleaserecord",
            constraint=models.UniqueConstraint(
                fields=("return_part",), name="uq_quality_release_record_return_part"
            ),
        ),
        migrations.AddConstraint(
            model_name="qualityreleaserecord",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("origin", "QC_DISPOSITION"),
                        ("disposition__isnull", False),
                        ("disposition_line__isnull", False),
                        ("customer_return_id__isnull", True),
                        ("replaces__isnull", True),
                        ("return_part__isnull", True),
                    ),
                    models.Q(
                        ("origin", "CORRECTION"),
                        ("replaces__isnull", False),
                        ("disposition_line__isnull", True),
                        ("return_part__isnull", True),
                        models.Q(
                            ("disposition__isnull", False),
                            ("customer_return_id__isnull", False),
                            _connector="OR",
                        ),
                    ),
                    models.Q(
                        ("origin", "CUSTOMER_RETURN"),
                        ("customer_return_id__isnull", False),
                        ("return_part__isnull", False),
                        ("disposition_line__isnull", True),
                        ("replaces__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_quality_release_record_origin_refs",
            ),
        ),
        migrations.AddIndex(
            model_name="qualityinspection",
            index=models.Index(fields=["return_reinspection"], name="ix_qinsp_return_reinspection"),
        ),
        migrations.AddConstraint(
            model_name="qualityinspection",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status__in", ["DRAFT", "SUBMITTED"])),
                fields=("return_reinspection",),
                name="uq_quality_inspection_one_open_return",
            ),
        ),
        migrations.AddConstraint(
            model_name="qualityinspection",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("kind", "PRODUCT"),
                        ("qc_submission__isnull", False),
                        ("return_reinspection__isnull", True),
                    ),
                    models.Q(
                        ("kind", "RETURN"),
                        ("return_reinspection__isnull", False),
                        ("qc_submission__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_quality_inspection_subject",
            ),
        ),
    ]
