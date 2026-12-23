"""PHASE_08 / 08.2 (WORK-AHEAD, the phase is not formally started), part a: the quality core tables - generated
from ``platform_core/quality/models.py``.

THE NUMBERS 08xx ARE TEMPORARY, as 0700 - 0703 of PHASE_07: renumbering = rename + ``dependencies``
(docs/discovery/PHASE_08_INTEGRATION_NOTES.md section 2). The name keeps the ``NNNN_name`` form because
``ck_outbox_event_schema_migration_fmt`` refuses anything else.

19 tables (docs/discovery/PHASE_08_DISCOVERY.md section 5, the part that is independent of PHASE_07 / PHASE_09 and of
any PHASE_06 change): grade codes, defect master, sampling plans, quality standards, non-conformity cases with CAPA,
checks and evidence, defect reports, deviation permits. Every PK / FK (PROTECT) / UNIQUE / partial UNIQUE / CHECK /
index is declared in the CreateModel ``options``. Triggers, the exclusion constraint and the FK naming follow in
``0801``, the rollback guard in ``0802``. Seeds nothing: no grade, criterion, defect, sample size, limit,
permission, role or grant.

Reverse: drops the tables (the ``0802`` reverse refuses first while any of them holds a row).
"""

import uuid

import django.contrib.postgres.fields
import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    # THE ONLY PLACE that names the migration before PHASE_08 (tests and scripts read it from here); the number is
    # temporary, PHASE_07 depends on 0059_phase06_profile_revision_decision_guard in the same way
    dependencies = [
        ("platform_core", "0703_phase07_matrix_v70"),
    ]

    operations = [
        migrations.CreateModel(
            name="QualityDefect",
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
                ("code", models.CharField(max_length=32)),
                ("name_fa", models.CharField(max_length=200)),
                ("description_fa", models.CharField(blank=True, max_length=1000, null=True)),
                (
                    "applies_to",
                    models.CharField(
                        choices=[("MATERIAL", "Material"), ("PRODUCT", "Product"), ("BOTH", "Both")],
                        max_length=8,
                    ),
                ),
                (
                    "severity",
                    models.CharField(
                        choices=[("CRITICAL", "Critical"), ("MAJOR", "Major"), ("MINOR", "Minor")],
                        max_length=8,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed (has no effect)"),
                            ("APPROVED", "Approved by a second person (content frozen)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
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
            ],
            options={
                "db_table": "quality_defect",
                "indexes": [
                    models.Index(fields=["status", "applies_to", "severity"], name="ix_qdefect_list"),
                    models.Index(fields=["approved_by"], name="ix_qdefect_approved_by"),
                    models.Index(fields=["created_by"], name="ix_qdefect_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qdefect_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "PROPOSED"), _negated=True),
                                ("approved_at__isnull", False),
                                ("approved_by__isnull", False),
                            ),
                            models.Q(
                                ("status", "PROPOSED"),
                                ("approved_at__isnull", True),
                                ("approved_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_defect_approved",
                    ),
                    models.UniqueConstraint(fields=("code",), name="uq_quality_defect_code"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("code", ""), _negated=True),
                            ("code", django.db.models.functions.text.Trim("code")),
                        ),
                        name="ck_quality_defect_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_quality_defect_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("description_fa__isnull", True),
                            models.Q(
                                models.Q(("description_fa", ""), _negated=True),
                                ("description_fa", django.db.models.functions.text.Trim("description_fa")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_defect_description",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("applies_to__in", ["MATERIAL", "PRODUCT", "BOTH"])),
                        name="ck_quality_defect_applies_to",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("severity__in", ["CRITICAL", "MAJOR", "MINOR"])),
                        name="ck_quality_defect_severity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "RETIRED"])),
                        name="ck_quality_defect_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "RETIRED"]), _negated=True),
                            models.Q(
                                ("approved_at__isnull", False),
                                ("approved_by__isnull", False),
                                ("created_by__isnull", False),
                                models.Q(("approved_by", models.F("created_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_defect_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_quality_defect_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityGrade",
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
                ("code", models.CharField(max_length=16)),
                ("name_fa", models.CharField(max_length=100)),
                (
                    "applies_to",
                    models.CharField(
                        choices=[("MATERIAL", "Material"), ("PRODUCT", "Product")], max_length=8
                    ),
                ),
                ("rank", models.IntegerField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed (has no effect)"),
                            ("APPROVED", "Approved by a second person (content frozen)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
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
            ],
            options={
                "db_table": "quality_grade",
                "indexes": [
                    models.Index(fields=["applies_to", "status", "rank"], name="ix_qgrade_list"),
                    models.Index(fields=["approved_by"], name="ix_qgrade_approved_by"),
                    models.Index(fields=["created_by"], name="ix_qgrade_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qgrade_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "PROPOSED"), _negated=True),
                                ("approved_at__isnull", False),
                                ("approved_by__isnull", False),
                            ),
                            models.Q(
                                ("status", "PROPOSED"),
                                ("approved_at__isnull", True),
                                ("approved_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_grade_approved",
                    ),
                    models.UniqueConstraint(fields=("applies_to", "code"), name="uq_quality_grade_code"),
                    models.UniqueConstraint(
                        condition=models.Q(("applies_to", "PRODUCT"), ("status", "APPROVED")),
                        fields=("rank",),
                        name="uq_quality_grade_approved_product_rank",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("code", ""), _negated=True),
                            ("code", django.db.models.functions.text.Trim("code")),
                        ),
                        name="ck_quality_grade_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_quality_grade_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("applies_to__in", ["MATERIAL", "PRODUCT"])),
                        name="ck_quality_grade_applies_to",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "RETIRED"])),
                        name="ck_quality_grade_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("rank__isnull", True),
                            models.Q(("applies_to", "PRODUCT"), ("rank__gte", 1)),
                            _connector="OR",
                        ),
                        name="ck_quality_grade_rank_product_only",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("applies_to", "PRODUCT"), ("status", "APPROVED"), _negated=True),
                            ("rank__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_quality_grade_approved_product_ranked",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "RETIRED"]), _negated=True),
                            models.Q(
                                ("approved_at__isnull", False),
                                ("approved_by__isnull", False),
                                ("created_by__isnull", False),
                                models.Q(("approved_by", models.F("created_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_grade_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_quality_grade_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityNcr",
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
                ("ncr_no", models.CharField(max_length=32)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("CONTAINED", "Contained"),
                            ("INVESTIGATED", "Root cause known"),
                            ("ACTION_APPROVED", "Action plan approved"),
                            ("VERIFIED", "Effectiveness verified"),
                            ("CLOSED", "Closed with evidence"),
                        ],
                        db_default="OPEN",
                        max_length=16,
                    ),
                ),
                (
                    "subject_kind",
                    models.CharField(
                        choices=[("MATERIAL_LOT", "Material lot"), ("SERIAL", "Serial")], max_length=16
                    ),
                ),
                (
                    "material_lot",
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
                ("required_grade_text", models.CharField(blank=True, max_length=64, null=True)),
                (
                    "severity",
                    models.CharField(
                        choices=[("CRITICAL", "Critical"), ("MAJOR", "Major"), ("MINOR", "Minor")],
                        max_length=8,
                    ),
                ),
                ("title_fa", models.CharField(max_length=200)),
                ("description_fa", models.CharField(max_length=2000)),
                (
                    "affected_quantity",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                ("affected_uom", models.CharField(blank=True, max_length=16, null=True)),
                ("containment_note", models.CharField(blank=True, max_length=1000, null=True)),
                (
                    "quality_hold",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityhold",
                    ),
                ),
                ("no_hold_reason", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "contained_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("contained_at", models.DateTimeField(blank=True, null=True)),
                ("root_cause_fa", models.CharField(blank=True, max_length=2000, null=True)),
                (
                    "investigated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("investigated_at", models.DateTimeField(blank=True, null=True)),
                (
                    "action_plan_approved_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("action_plan_approved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "verified_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("verification_note", models.CharField(blank=True, max_length=1000, null=True)),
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
                ("closure_note", models.CharField(blank=True, max_length=1000, null=True)),
            ],
            options={
                "db_table": "quality_ncr",
                "indexes": [
                    models.Index(fields=["state", "severity", "created_at"], name="ix_qncr_list"),
                    models.Index(fields=["material_lot"], name="ix_qncr_material_lot"),
                    models.Index(fields=["serial"], name="ix_qncr_serial"),
                    models.Index(fields=["quality_hold"], name="ix_qncr_quality_hold"),
                    models.Index(fields=["contained_by"], name="ix_qncr_contained_by"),
                    models.Index(fields=["investigated_by"], name="ix_qncr_investigated_by"),
                    models.Index(fields=["action_plan_approved_by"], name="ix_qncr_plan_approved_by"),
                    models.Index(fields=["verified_by"], name="ix_qncr_verified_by"),
                    models.Index(fields=["closed_by"], name="ix_qncr_closed_by"),
                    models.Index(fields=["created_by"], name="ix_qncr_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qncr_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("ncr_no",), name="uq_quality_ncr_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("ncr_no", ""), _negated=True),
                            ("ncr_no", django.db.models.functions.text.Trim("ncr_no")),
                        ),
                        name="ck_quality_ncr_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)), name="ck_quality_ncr_author"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                [
                                    "OPEN",
                                    "CONTAINED",
                                    "INVESTIGATED",
                                    "ACTION_APPROVED",
                                    "VERIFIED",
                                    "CLOSED",
                                ],
                            )
                        ),
                        name="ck_quality_ncr_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("subject_kind__in", ["MATERIAL_LOT", "SERIAL"])),
                        name="ck_quality_ncr_subject_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("severity__in", ["CRITICAL", "MAJOR", "MINOR"])),
                        name="ck_quality_ncr_severity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("subject_kind", "MATERIAL_LOT"),
                                ("material_lot__isnull", False),
                                ("serial__isnull", True),
                            ),
                            models.Q(
                                ("subject_kind", "SERIAL"),
                                ("serial__isnull", False),
                                ("material_lot__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_one_subject",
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
                        name="ck_quality_ncr_required_grade_text",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("title_fa"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("title_fa"), 200
                            ),
                        ),
                        name="ck_quality_ncr_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("description_fa"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("description_fa"), 2000
                            ),
                        ),
                        name="ck_quality_ncr_description",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("affected_quantity__isnull", True), ("affected_uom__isnull", True)),
                            models.Q(
                                ("affected_quantity__gte", 0),
                                ("affected_uom__isnull", False),
                                models.Q(("affected_uom", ""), _negated=True),
                                ("affected_uom", django.db.models.functions.text.Trim("affected_uom")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_affected_quantity_uom",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                (
                                    "state__in",
                                    ["CONTAINED", "INVESTIGATED", "ACTION_APPROVED", "VERIFIED", "CLOSED"],
                                ),
                                ("contained_at__isnull", False),
                                ("contained_by__isnull", False),
                                ("containment_note__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    (
                                        "state__in",
                                        [
                                            "CONTAINED",
                                            "INVESTIGATED",
                                            "ACTION_APPROVED",
                                            "VERIFIED",
                                            "CLOSED",
                                        ],
                                    ),
                                    _negated=True,
                                ),
                                ("contained_at__isnull", True),
                                ("contained_by__isnull", True),
                                ("containment_note__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_contained",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("containment_note__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("containment_note"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("containment_note"), 1000
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_containment_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "OPEN"),
                                ("no_hold_reason__isnull", True),
                                ("quality_hold__isnull", True),
                            ),
                            models.Q(
                                models.Q(("state", "OPEN"), _negated=True),
                                ("quality_hold__isnull", False),
                                ("no_hold_reason__isnull", True),
                            ),
                            models.Q(
                                models.Q(("state", "OPEN"), _negated=True),
                                ("quality_hold__isnull", True),
                                ("no_hold_reason__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_hold_or_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("no_hold_reason__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("no_hold_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("no_hold_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_no_hold_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("quality_hold__isnull", True), ("subject_kind", "MATERIAL_LOT"), _connector="OR"
                        ),
                        name="ck_quality_ncr_hold_lot_only",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["INVESTIGATED", "ACTION_APPROVED", "VERIFIED", "CLOSED"]),
                                ("investigated_at__isnull", False),
                                ("investigated_by__isnull", False),
                                ("root_cause_fa__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("state__in", ["INVESTIGATED", "ACTION_APPROVED", "VERIFIED", "CLOSED"]),
                                    _negated=True,
                                ),
                                ("investigated_at__isnull", True),
                                ("investigated_by__isnull", True),
                                ("root_cause_fa__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_investigated",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("root_cause_fa__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("root_cause_fa"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("root_cause_fa"), 2000
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_root_cause",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["ACTION_APPROVED", "VERIFIED", "CLOSED"]),
                                ("action_plan_approved_at__isnull", False),
                                ("action_plan_approved_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("state__in", ["ACTION_APPROVED", "VERIFIED", "CLOSED"]), _negated=True
                                ),
                                ("action_plan_approved_at__isnull", True),
                                ("action_plan_approved_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_plan_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["VERIFIED", "CLOSED"]),
                                ("verification_note__isnull", False),
                                ("verified_at__isnull", False),
                                ("verified_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state__in", ["VERIFIED", "CLOSED"]), _negated=True),
                                ("verification_note__isnull", True),
                                ("verified_at__isnull", True),
                                ("verified_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_verified",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("verification_note__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("verification_note"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("verification_note"), 1000
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_verification_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "CLOSED"),
                                ("closed_at__isnull", False),
                                ("closed_by__isnull", False),
                                ("closure_note__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state", "CLOSED"), _negated=True),
                                ("closed_at__isnull", True),
                                ("closed_by__isnull", True),
                                ("closure_note__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_closed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("closure_note__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("closure_note"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("closure_note"), 1000
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_closure_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_quality_ncr_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityCapaAction",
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
                (
                    "ncr",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
                    ),
                ),
                ("action_no", models.IntegerField()),
                (
                    "kind",
                    models.CharField(
                        choices=[("CORRECTIVE", "Corrective"), ("PREVENTIVE", "Preventive")], max_length=10
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("PLANNED", "Planned"),
                            ("APPROVED", "Approved"),
                            ("DONE", "Done, effect not checked"),
                            ("EFFECTIVE", "Effective"),
                            ("NOT_EFFECTIVE", "Not effective (answered by a new action)"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="PLANNED",
                        max_length=16,
                    ),
                ),
                ("description_fa", models.CharField(max_length=2000)),
                (
                    "owner",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("due_at", models.DateTimeField(blank=True, null=True)),
                (
                    "supersedes",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitycapaaction",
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
                (
                    "completed_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("completion_note", models.CharField(blank=True, max_length=1000, null=True)),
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
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.CharField(blank=True, max_length=500, null=True)),
            ],
            options={
                "db_table": "quality_capa_action",
                "indexes": [
                    models.Index(fields=["ncr", "state"], name="ix_qcapa_ncr_state"),
                    models.Index(fields=["owner", "state", "due_at"], name="ix_qcapa_owner_open"),
                    models.Index(fields=["supersedes"], name="ix_qcapa_supersedes"),
                    models.Index(fields=["approved_by"], name="ix_qcapa_approved_by"),
                    models.Index(fields=["completed_by"], name="ix_qcapa_completed_by"),
                    models.Index(fields=["cancelled_by"], name="ix_qcapa_cancelled_by"),
                    models.Index(fields=["created_by"], name="ix_qcapa_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qcapa_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("ncr", "action_no"), name="uq_quality_capa_action_no"),
                    models.UniqueConstraint(
                        condition=models.Q(("state", "CANCELLED"), _negated=True),
                        fields=("supersedes",),
                        name="uq_quality_capa_action_one_live_answer",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("action_no__gte", 1)), name="ck_quality_capa_action_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_quality_capa_action_planner",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["CORRECTIVE", "PREVENTIVE"])),
                        name="ck_quality_capa_action_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                ["PLANNED", "APPROVED", "DONE", "EFFECTIVE", "NOT_EFFECTIVE", "CANCELLED"],
                            )
                        ),
                        name="ck_quality_capa_action_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("description_fa"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("description_fa"), 2000
                            ),
                        ),
                        name="ck_quality_capa_action_description",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("supersedes", models.F("id")), _negated=True),
                        name="ck_quality_capa_action_not_own_answer",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "PLANNED"),
                                ("approved_at__isnull", True),
                                ("approved_by__isnull", True),
                            ),
                            models.Q(
                                ("state__in", ["APPROVED", "DONE", "EFFECTIVE", "NOT_EFFECTIVE"]),
                                ("approved_at__isnull", False),
                                ("approved_by__isnull", False),
                            ),
                            models.Q(
                                ("state", "CANCELLED"),
                                models.Q(
                                    models.Q(("approved_at__isnull", False), ("approved_by__isnull", False)),
                                    models.Q(("approved_at__isnull", True), ("approved_by__isnull", True)),
                                    _connector="OR",
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_capa_action_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("approved_by__isnull", True),
                            models.Q(
                                models.Q(("approved_by", models.F("owner")), _negated=True),
                                models.Q(("approved_by", models.F("created_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_capa_action_approved_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["DONE", "EFFECTIVE", "NOT_EFFECTIVE"]),
                                ("completed_at__isnull", False),
                                ("completed_by__isnull", False),
                                ("completion_note__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("state__in", ["DONE", "EFFECTIVE", "NOT_EFFECTIVE"]), _negated=True
                                ),
                                ("completed_at__isnull", True),
                                ("completed_by__isnull", True),
                                ("completion_note__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_capa_action_completed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("completion_note__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("completion_note"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("completion_note"), 1000
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_capa_action_completion_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "CANCELLED"),
                                ("cancel_reason__isnull", False),
                                ("cancelled_at__isnull", False),
                                ("cancelled_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state", "CANCELLED"), _negated=True),
                                ("cancel_reason__isnull", True),
                                ("cancelled_at__isnull", True),
                                ("cancelled_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_capa_action_cancelled",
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
                        name="ck_quality_capa_action_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("cancelled_by__isnull", True),
                            ("approved_by__isnull", True),
                            models.Q(
                                models.Q(("cancelled_by", models.F("owner")), _negated=True),
                                models.Q(("cancelled_by", models.F("created_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_capa_action_cancelled_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_capa_action_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityCapaCheck",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "capa_action",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitycapaaction",
                    ),
                ),
                (
                    "result",
                    models.CharField(
                        choices=[("EFFECTIVE", "Effective"), ("NOT_EFFECTIVE", "Not effective")],
                        max_length=16,
                    ),
                ),
                ("note", models.CharField(max_length=1000)),
                (
                    "checked_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("checked_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "quality_capa_check",
                "indexes": [models.Index(fields=["checked_by"], name="ix_qcapachk_checked_by")],
                "constraints": [
                    models.UniqueConstraint(fields=("capa_action",), name="uq_quality_capa_check_action"),
                    models.CheckConstraint(
                        condition=models.Q(("result__in", ["EFFECTIVE", "NOT_EFFECTIVE"])),
                        name="ck_quality_capa_check_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("note"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("note"), 1000
                            ),
                        ),
                        name="ck_quality_capa_check_note",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDefectReport",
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
                ("description_fa", models.CharField(max_length=1000)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("REPORTED", "Reported"),
                            ("LINKED_TO_NCR", "Linked to a case"),
                            ("DISMISSED", "Dismissed with a note"),
                        ],
                        db_default="REPORTED",
                        max_length=16,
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
                ("triage_note", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "triaged_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("triaged_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "quality_defect_report",
                "indexes": [
                    models.Index(fields=["status", "created_at"], name="ix_qdefrep_list"),
                    models.Index(fields=["serial"], name="ix_qdefrep_serial"),
                    models.Index(fields=["ncr"], name="ix_qdefrep_ncr"),
                    models.Index(fields=["triaged_by"], name="ix_qdefrep_triaged_by"),
                    models.Index(fields=["created_by"], name="ix_qdefrep_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qdefrep_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_quality_defect_report_reporter",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["REPORTED", "LINKED_TO_NCR", "DISMISSED"])),
                        name="ck_quality_defect_report_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("description_fa"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("description_fa"), 1000
                            ),
                        ),
                        name="ck_quality_defect_report_description",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "LINKED_TO_NCR"), ("ncr__isnull", False)),
                            models.Q(
                                models.Q(("status", "LINKED_TO_NCR"), _negated=True), ("ncr__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_defect_report_linked",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "REPORTED"), _negated=True),
                                ("triage_note__isnull", False),
                                ("triaged_at__isnull", False),
                                ("triaged_by__isnull", False),
                            ),
                            models.Q(
                                ("status", "REPORTED"),
                                ("triage_note__isnull", True),
                                ("triaged_at__isnull", True),
                                ("triaged_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_defect_report_triaged",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("triage_note__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("triage_note"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("triage_note"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_defect_report_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_defect_report_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDefectReportEvidence",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "defect_report",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydefectreport",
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
                    "added_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("added_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "quality_defect_report_evidence",
                "indexes": [
                    models.Index(fields=["document_revision"], name="ix_qdefrepev_document"),
                    models.Index(fields=["added_by"], name="ix_qdefrepev_added_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("defect_report", "document_revision"),
                        name="uq_quality_defect_report_evidence_document",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityNcrDefect",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "ncr",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
                    ),
                ),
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
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "quality_ncr_defect",
                "indexes": [
                    models.Index(fields=["defect"], name="ix_qncrdef_defect"),
                    models.Index(fields=["created_by"], name="ix_qncrdef_created_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("ncr", "defect"), name="uq_quality_ncr_defect")
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityNcrEvidence",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "ncr",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
                    ),
                ),
                (
                    "stage",
                    models.CharField(
                        choices=[
                            ("GENERAL", "Added to the case"),
                            ("INVESTIGATION", "Root cause analysis"),
                            ("ACTION_COMPLETION", "An action was done"),
                            ("EFFECTIVENESS", "Effectiveness check of an action"),
                            ("VERIFICATION", "Verification of the case"),
                            ("CLOSURE", "Closure of the case"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "capa_action",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitycapaaction",
                    ),
                ),
                (
                    "capa_check",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitycapacheck",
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
                ("note", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "added_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("added_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "quality_ncr_evidence",
                "indexes": [
                    models.Index(fields=["capa_action"], name="ix_qncrev_capa_action"),
                    models.Index(fields=["capa_check"], name="ix_qncrev_capa_check"),
                    models.Index(fields=["document_revision"], name="ix_qncrev_document"),
                    models.Index(fields=["added_by"], name="ix_qncrev_added_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("ncr", "stage", "capa_action", "capa_check", "document_revision"),
                        name="uq_quality_ncr_evidence_document",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "stage__in",
                                [
                                    "GENERAL",
                                    "INVESTIGATION",
                                    "ACTION_COMPLETION",
                                    "EFFECTIVENESS",
                                    "VERIFICATION",
                                    "CLOSURE",
                                ],
                            )
                        ),
                        name="ck_quality_ncr_evidence_stage",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("stage", "ACTION_COMPLETION"),
                                ("capa_action__isnull", False),
                                ("capa_check__isnull", True),
                            ),
                            models.Q(
                                ("stage", "EFFECTIVENESS"),
                                ("capa_check__isnull", False),
                                ("capa_action__isnull", True),
                            ),
                            models.Q(
                                models.Q(
                                    ("stage__in", ["ACTION_COMPLETION", "EFFECTIVENESS"]), _negated=True
                                ),
                                ("capa_action__isnull", True),
                                ("capa_check__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_evidence_stage_reference",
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
                        name="ck_quality_ncr_evidence_note",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityNcrTransition",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                (
                    "ncr",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
                    ),
                ),
                (
                    "from_state",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("OPEN", "Open"),
                            ("CONTAINED", "Contained"),
                            ("INVESTIGATED", "Root cause known"),
                            ("ACTION_APPROVED", "Action plan approved"),
                            ("VERIFIED", "Effectiveness verified"),
                            ("CLOSED", "Closed with evidence"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                (
                    "to_state",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("CONTAINED", "Contained"),
                            ("INVESTIGATED", "Root cause known"),
                            ("ACTION_APPROVED", "Action plan approved"),
                            ("VERIFIED", "Effectiveness verified"),
                            ("CLOSED", "Closed with evidence"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "actor",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "quality_ncr_transition",
                "indexes": [
                    models.Index(fields=["ncr", "id"], name="ix_qncrtr_ncr"),
                    models.Index(fields=["actor"], name="ix_qncrtr_actor"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("from_state__isnull", True), ("to_state", "OPEN")),
                            models.Q(("from_state", "OPEN"), ("to_state", "CONTAINED")),
                            models.Q(("from_state", "CONTAINED"), ("to_state", "INVESTIGATED")),
                            models.Q(("from_state", "INVESTIGATED"), ("to_state", "ACTION_APPROVED")),
                            models.Q(("from_state", "ACTION_APPROVED"), ("to_state", "INVESTIGATED")),
                            models.Q(("from_state", "ACTION_APPROVED"), ("to_state", "VERIFIED")),
                            models.Q(("from_state", "VERIFIED"), ("to_state", "CLOSED")),
                            _connector="OR",
                        ),
                        name="ck_quality_ncr_transition_legal",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="QualitySamplePlan",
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
                ("title_fa", models.CharField(max_length=200)),
            ],
            options={
                "db_table": "quality_sample_plan",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_qsplan_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qsplan_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_quality_sample_plan_code"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("code", ""), _negated=True),
                            ("code", django.db.models.functions.text.Trim("code")),
                        ),
                        name="ck_quality_sample_plan_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_quality_sample_plan_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_sample_plan_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualitySamplePlanRevision",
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
                (
                    "sample_plan",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitysampleplan",
                    ),
                ),
                ("revision_no", models.IntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("IN_REVIEW", "In review (content frozen)"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
                    ),
                ),
                (
                    "method",
                    models.CharField(
                        choices=[
                            ("FULL_INSPECTION", "Every unit"),
                            ("TABLE", "Factory table (quantity range -> sample size)"),
                        ],
                        max_length=16,
                    ),
                ),
                ("source_reference_fa", models.CharField(max_length=500)),
                ("change_reason", models.CharField(max_length=500)),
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
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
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
                "db_table": "quality_sample_plan_revision",
                "indexes": [
                    models.Index(fields=["sample_plan", "status"], name="ix_qsprev_plan_status"),
                    models.Index(fields=["submitted_by"], name="ix_qsprev_submitted_by"),
                    models.Index(fields=["decided_by"], name="ix_qsprev_decided_by"),
                    models.Index(fields=["created_by"], name="ix_qsprev_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qsprev_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("sample_plan", "revision_no"), name="uq_quality_sample_plan_revision_no"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "APPROVED")),
                        fields=("sample_plan",),
                        name="uq_quality_sample_plan_revision_one_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("method__in", ["FULL_INSPECTION", "TABLE"])),
                        name="ck_quality_sample_plan_revision_method",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("source_reference_fa", ""), _negated=True),
                            (
                                "source_reference_fa",
                                django.db.models.functions.text.Trim("source_reference_fa"),
                            ),
                        ),
                        name="ck_quality_sample_plan_revision_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)),
                        name="ck_quality_sample_plan_revision_revision_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["DRAFT", "IN_REVIEW", "APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"],
                            )
                        ),
                        name="ck_quality_sample_plan_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("change_reason"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("change_reason"), 500
                            ),
                        ),
                        name="ck_quality_sample_plan_revision_change_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "DRAFT"), _negated=True),
                                ("submitted_at__isnull", False),
                                ("submitted_by__isnull", False),
                            ),
                            models.Q(
                                ("status", "DRAFT"),
                                ("submitted_at__isnull", True),
                                ("submitted_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_sample_plan_revision_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"]),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("status__in", ["APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"]),
                                    _negated=True,
                                ),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_sample_plan_revision_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"]),
                                _negated=True,
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("created_by__isnull", False),
                                models.Q(("decided_by", models.F("created_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_sample_plan_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("submitted_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_sample_plan_revision_decided_not_submitter",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_sample_plan_revision_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_sample_plan_revision_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualitySamplePlanRule",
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
                    "sample_plan_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitysampleplanrevision",
                    ),
                ),
                ("rule_no", models.IntegerField()),
                ("quantity_from", models.IntegerField()),
                ("quantity_to", models.IntegerField(blank=True, null=True)),
                ("sample_size", models.IntegerField(blank=True, null=True)),
                (
                    "severity",
                    models.CharField(
                        blank=True,
                        choices=[("CRITICAL", "Critical"), ("MAJOR", "Major"), ("MINOR", "Minor")],
                        max_length=8,
                        null=True,
                    ),
                ),
                ("accept_max", models.IntegerField(blank=True, null=True)),
                ("reject_min", models.IntegerField(blank=True, null=True)),
            ],
            options={
                "db_table": "quality_sample_plan_rule",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_qsprule_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qsprule_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("sample_plan_revision", "rule_no"), name="uq_quality_sample_plan_rule_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("rule_no__gte", 1)), name="ck_quality_sample_plan_rule_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("quantity_from__gte", 1),
                            models.Q(
                                ("quantity_to__isnull", True),
                                ("quantity_to__gte", models.F("quantity_from")),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_sample_plan_rule_range",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("sample_size__isnull", True), ("sample_size__gte", 1), _connector="OR"
                        ),
                        name="ck_quality_sample_plan_rule_sample_size_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("severity__isnull", True),
                            ("severity__in", ["CRITICAL", "MAJOR", "MINOR"]),
                            _connector="OR",
                        ),
                        name="ck_quality_sample_plan_rule_severity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("accept_max__isnull", True), ("accept_max__gte", 0), _connector="OR"),
                            models.Q(("reject_min__isnull", True), ("reject_min__gte", 1), _connector="OR"),
                            models.Q(
                                ("accept_max__isnull", True),
                                ("reject_min__isnull", True),
                                ("reject_min__gt", models.F("accept_max")),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_sample_plan_rule_accept_reject",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_sample_plan_rule_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualitySpec",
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
                ("title_fa", models.CharField(max_length=200)),
                (
                    "subject",
                    models.CharField(
                        choices=[("MATERIAL", "Material"), ("PRODUCT", "Product")], max_length=8
                    ),
                ),
                (
                    "customer",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customer",
                    ),
                ),
                (
                    "product_class",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productclass",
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
            ],
            options={
                "db_table": "quality_spec",
                "indexes": [
                    models.Index(fields=["customer", "product_class"], name="ix_qspec_customer_class"),
                    models.Index(fields=["product_class"], name="ix_qspec_product_class"),
                    models.Index(fields=["material"], name="ix_qspec_material"),
                    models.Index(fields=["created_by"], name="ix_qspec_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qspec_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_quality_spec_code"),
                    models.UniqueConstraint(
                        condition=models.Q(("subject", "PRODUCT")),
                        fields=("customer", "product_class"),
                        name="uq_quality_spec_product_scope",
                        nulls_distinct=False,
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("subject", "MATERIAL")),
                        fields=("material",),
                        name="uq_quality_spec_material_scope",
                    ),
                    # MATERIAL has no customer (DECIDED: employer, card 2026-12-23 04:32 UTC)
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("subject", "PRODUCT"), ("customer__isnull", False)),
                            models.Q(("subject", "MATERIAL"), ("customer__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_customer_by_subject",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("code", ""), _negated=True),
                            ("code", django.db.models.functions.text.Trim("code")),
                        ),
                        name="ck_quality_spec_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_quality_spec_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("subject__in", ["MATERIAL", "PRODUCT"])),
                        name="ck_quality_spec_subject",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("subject", "PRODUCT"), ("material__isnull", True)),
                            models.Q(
                                ("subject", "MATERIAL"),
                                ("material__isnull", False),
                                ("product_class__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_scope_fits_subject",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_quality_spec_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualitySpecRevision",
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
                (
                    "spec",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspec",
                    ),
                ),
                ("revision_no", models.IntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("IN_REVIEW", "In review (content frozen)"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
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
                    "source_document_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.documentrevision",
                    ),
                ),
                ("change_reason", models.CharField(max_length=500)),
                ("effective_from", models.DateTimeField(blank=True, null=True)),
                ("effective_to", models.DateTimeField(blank=True, null=True)),
                ("planned_effective_to", models.DateTimeField(blank=True, null=True)),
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
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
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
                "db_table": "quality_spec_revision",
                "indexes": [
                    models.Index(fields=["spec", "status"], name="ix_qsrev_spec_status"),
                    models.Index(fields=["sample_plan_revision"], name="ix_qsrev_sample_plan_rev"),
                    models.Index(fields=["source_document_revision"], name="ix_qsrev_source_document"),
                    models.Index(fields=["submitted_by"], name="ix_qsrev_submitted_by"),
                    models.Index(fields=["decided_by"], name="ix_qsrev_decided_by"),
                    models.Index(fields=["created_by"], name="ix_qsrev_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qsrev_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "SUPERSEDED", "RETIRED"]),
                                ("effective_from__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("status__in", ["APPROVED", "SUPERSEDED", "RETIRED"]), _negated=True
                                ),
                                ("effective_from__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_effective_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("effective_to__isnull", True),
                                models.Q(("status__in", ["SUPERSEDED", "RETIRED"]), _negated=True),
                            ),
                            models.Q(
                                ("effective_from__isnull", False),
                                ("effective_to__isnull", False),
                                ("effective_to__gte", models.F("effective_from")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_effective_window",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("planned_effective_to__isnull", True),
                            models.Q(
                                ("effective_to__isnull", False),
                                ("effective_to__lte", models.F("planned_effective_to")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_planned_end",
                    ),
                    models.UniqueConstraint(
                        fields=("spec", "revision_no"), name="uq_quality_spec_revision_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)),
                        name="ck_quality_spec_revision_revision_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["DRAFT", "IN_REVIEW", "APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"],
                            )
                        ),
                        name="ck_quality_spec_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("change_reason"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("change_reason"), 500
                            ),
                        ),
                        name="ck_quality_spec_revision_change_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "DRAFT"), _negated=True),
                                ("submitted_at__isnull", False),
                                ("submitted_by__isnull", False),
                            ),
                            models.Q(
                                ("status", "DRAFT"),
                                ("submitted_at__isnull", True),
                                ("submitted_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"]),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("status__in", ["APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"]),
                                    _negated=True,
                                ),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "SUPERSEDED", "RETIRED"]),
                                _negated=True,
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("created_by__isnull", False),
                                models.Q(("decided_by", models.F("created_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("submitted_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_decided_not_submitter",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_revision_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_spec_revision_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDeviationPermit",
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
                ("permit_no", models.CharField(max_length=32)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("GRADE_DIFFERENCE", "Lower grade than required (DEC-019 Q1)"),
                            ("MATERIAL_SUBSTITUTION", "Material substitution"),
                            ("APPEARANCE_CHANGE", "Appearance change"),
                            ("PROCESS_CHANGE", "Process change"),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted (content frozen)"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("EXPIRED", "Window over"),
                            ("REVOKED", "Revoked"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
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
                    "technical_package",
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
                    "accepted_grade",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitygrade",
                    ),
                ),
                ("quantity", models.IntegerField()),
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
                ("valid_from", models.DateTimeField()),
                ("valid_to", models.DateTimeField()),
                ("justification_fa", models.CharField(max_length=2000)),
                (
                    "customer_consent_document_revision",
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
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "rejected_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("rejected_at", models.DateTimeField(blank=True, null=True)),
                ("reject_reason", models.CharField(blank=True, max_length=500, null=True)),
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
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("revoke_reason", models.CharField(blank=True, max_length=500, null=True)),
            ],
            options={
                "db_table": "quality_deviation_permit",
                "indexes": [
                    models.Index(fields=["serial", "state"], name="ix_qdevp_serial_state"),
                    models.Index(fields=["state", "valid_to"], name="ix_qdevp_state_valid_to"),
                    models.Index(fields=["spec_revision"], name="ix_qdevp_spec_revision"),
                    models.Index(fields=["technical_package"], name="ix_qdevp_package"),
                    models.Index(fields=["material"], name="ix_qdevp_material"),
                    models.Index(fields=["required_grade"], name="ix_qdevp_required_grade"),
                    models.Index(fields=["accepted_grade"], name="ix_qdevp_accepted_grade"),
                    models.Index(fields=["unit"], name="ix_qdevp_unit"),
                    models.Index(fields=["customer_consent_document_revision"], name="ix_qdevp_consent"),
                    models.Index(fields=["submitted_by"], name="ix_qdevp_submitted_by"),
                    models.Index(fields=["rejected_by"], name="ix_qdevp_rejected_by"),
                    models.Index(fields=["revoked_by"], name="ix_qdevp_revoked_by"),
                    models.Index(fields=["created_by"], name="ix_qdevp_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qdevp_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("permit_no",), name="uq_quality_deviation_permit_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("permit_no", ""), _negated=True),
                            ("permit_no", django.db.models.functions.text.Trim("permit_no")),
                        ),
                        name="ck_quality_deviation_permit_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_quality_deviation_permit_requester",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "GRADE_DIFFERENCE",
                                    "MATERIAL_SUBSTITUTION",
                                    "APPEARANCE_CHANGE",
                                    "PROCESS_CHANGE",
                                ],
                            )
                        ),
                        name="ck_quality_deviation_permit_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "EXPIRED", "REVOKED"],
                            )
                        ),
                        name="ck_quality_deviation_permit_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind", "GRADE_DIFFERENCE"),
                                ("accepted_grade__isnull", False),
                                ("required_grade__isnull", False),
                            ),
                            models.Q(
                                models.Q(("kind", "GRADE_DIFFERENCE"), _negated=True),
                                ("accepted_grade__isnull", True),
                                ("required_grade__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_grades_by_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("required_grade__isnull", True),
                            models.Q(("required_grade", models.F("accepted_grade")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_grades_differ",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("spec_revision__isnull", False),
                            ("technical_package__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_names_revision",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gt", 0)),
                        name="ck_quality_deviation_permit_quantity_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("unit__in", ["PIECE", "PAIR"])),
                        name="ck_quality_deviation_permit_unit",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("valid_from__lt", models.F("valid_to"))),
                        name="ck_quality_deviation_permit_window",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("justification_fa"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("justification_fa"), 2000
                            ),
                        ),
                        name="ck_quality_deviation_permit_justification",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("state", "DRAFT"), _negated=True),
                                ("submitted_at__isnull", False),
                                ("submitted_by__isnull", False),
                            ),
                            models.Q(
                                ("state", "DRAFT"),
                                ("submitted_at__isnull", True),
                                ("submitted_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("state__in", ["DRAFT", "SUBMITTED", "REJECTED"]), _negated=True),
                                ("approved_at__isnull", False),
                            ),
                            models.Q(
                                ("state__in", ["DRAFT", "SUBMITTED", "REJECTED"]),
                                ("approved_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "REJECTED"),
                                ("reject_reason__isnull", False),
                                ("rejected_at__isnull", False),
                                ("rejected_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state", "REJECTED"), _negated=True),
                                ("reject_reason__isnull", True),
                                ("rejected_at__isnull", True),
                                ("rejected_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_rejected",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "REVOKED"),
                                ("revoke_reason__isnull", False),
                                ("revoked_at__isnull", False),
                                ("revoked_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("state", "REVOKED"), _negated=True),
                                ("revoke_reason__isnull", True),
                                ("revoked_at__isnull", True),
                                ("revoked_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_deviation_permit_revoked",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("reject_reason__isnull", True),
                                models.Q(
                                    django.db.models.lookups.GreaterThanOrEqual(
                                        django.db.models.functions.text.Length("reject_reason"), 3
                                    ),
                                    django.db.models.lookups.LessThanOrEqual(
                                        django.db.models.functions.text.Length("reject_reason"), 500
                                    ),
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                ("revoke_reason__isnull", True),
                                models.Q(
                                    django.db.models.lookups.GreaterThanOrEqual(
                                        django.db.models.functions.text.Length("revoke_reason"), 3
                                    ),
                                    django.db.models.lookups.LessThanOrEqual(
                                        django.db.models.functions.text.Length("revoke_reason"), 500
                                    ),
                                ),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_deviation_permit_end_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("rejected_by__isnull", True),
                                models.Q(
                                    models.Q(("rejected_by", models.F("created_by")), _negated=True),
                                    models.Q(("rejected_by", models.F("submitted_by")), _negated=True),
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                ("revoked_by__isnull", True),
                                models.Q(
                                    models.Q(("revoked_by", models.F("created_by")), _negated=True),
                                    models.Q(("revoked_by", models.F("submitted_by")), _negated=True),
                                ),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_deviation_permit_ended_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_deviation_permit_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityDeviationPermitApproval",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                    "capacity",
                    models.CharField(
                        choices=[
                            ("QA", "Quality"),
                            ("ENGINEERING", "Engineering"),
                            ("PLANNING", "Planning"),
                            ("COMMERCIAL", "Commercial (customer consent)"),
                        ],
                        max_length=12,
                    ),
                ),
                ("note", models.CharField(max_length=500)),
                (
                    "approved_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("approved_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "quality_deviation_permit_approval",
                "indexes": [models.Index(fields=["approved_by"], name="ix_qdevpapp_approved_by")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("permit", "capacity"), name="uq_quality_deviation_permit_approval_capacity"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("capacity__in", ["QA", "ENGINEERING", "PLANNING", "COMMERCIAL"])),
                        name="ck_quality_deviation_permit_approval_capacity",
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
                        name="ck_quality_deviation_permit_approval_note",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualitySpecCharacteristic",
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
                    "spec_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspecrevision",
                    ),
                ),
                ("characteristic_no", models.IntegerField()),
                ("name_fa", models.CharField(max_length=200)),
                ("method_fa", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "kind",
                    models.CharField(choices=[("MEASURED", "Measured"), ("VISUAL", "Visual")], max_length=8),
                ),
                ("target", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("lower", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("upper", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("uom", models.CharField(blank=True, max_length=16, null=True)),
                ("instrument_required", models.BooleanField(db_default=False)),
            ],
            options={
                "db_table": "quality_spec_characteristic",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_qschar_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qschar_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("spec_revision", "characteristic_no"),
                        name="uq_quality_spec_characteristic_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("characteristic_no__gte", 1)),
                        name="ck_quality_spec_characteristic_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_quality_spec_characteristic_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("method_fa__isnull", True),
                            models.Q(
                                models.Q(("method_fa", ""), _negated=True),
                                ("method_fa", django.db.models.functions.text.Trim("method_fa")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_spec_characteristic_method",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["MEASURED", "VISUAL"])),
                        name="ck_quality_spec_characteristic_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("lower__isnull", True),
                                ("target__isnull", True),
                                ("lower__lte", models.F("target")),
                                _connector="OR",
                            ),
                            models.Q(
                                ("target__isnull", True),
                                ("upper__isnull", True),
                                ("target__lte", models.F("upper")),
                                _connector="OR",
                            ),
                            models.Q(
                                ("lower__isnull", True),
                                ("upper__isnull", True),
                                ("lower__lte", models.F("upper")),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_spec_characteristic_limit_order",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("uom__isnull", True),
                                models.Q(
                                    models.Q(("uom", ""), _negated=True),
                                    ("uom", django.db.models.functions.text.Trim("uom")),
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                models.Q(
                                    ("lower__isnull", True), ("target__isnull", True), ("upper__isnull", True)
                                ),
                                ("uom__isnull", False),
                                _connector="OR",
                            ),
                        ),
                        name="ck_quality_spec_characteristic_limit_has_uom",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_spec_characteristic_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualitySpecGradeCriterion",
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
                    "spec_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspecrevision",
                    ),
                ),
                ("criterion_no", models.IntegerField()),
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
                    "characteristic",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspeccharacteristic",
                    ),
                ),
                ("criterion_fa", models.CharField(max_length=1000)),
            ],
            options={
                "db_table": "quality_spec_grade_criterion",
                "indexes": [
                    models.Index(fields=["grade"], name="ix_qscrit_grade"),
                    models.Index(fields=["characteristic"], name="ix_qscrit_characteristic"),
                    models.Index(fields=["created_by"], name="ix_qscrit_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qscrit_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("spec_revision", "criterion_no"), name="uq_quality_spec_grade_criterion_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("criterion_no__gte", 1)),
                        name="ck_quality_spec_grade_criterion_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("criterion_fa", ""), _negated=True),
                            ("criterion_fa", django.db.models.functions.text.Trim("criterion_fa")),
                        ),
                        name="ck_quality_spec_grade_criterion_text",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_spec_grade_criterion_row_version_pos",
                    ),
                ],
            },
        ),
    ]
