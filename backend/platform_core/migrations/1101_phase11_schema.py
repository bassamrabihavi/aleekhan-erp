"""PHASE_11 / 11.2 (preparatory; **temporary number**, renamed at integration): rule registry, AI gateway and trace,
form layouts, dynamic field values, monitoring samples - generated from ``platform_core/rules/models.py``,
``ai/models.py``, ``params/layout_models.py`` and ``ops/models.py``.

20 tables (docs/discovery/PHASE_11_DISCOVERY.md section 5; docs/db/PHASE_11_ERD.md) and two changed ones:
* ``platform_dynamic_field_definition``: ``ck_dynamic_field_draft_only`` is replaced by the DRAFT / PUBLISHED / RETIRED
  lifecycle; publication columns, enum values and reference scope are added. Existing drafts stay valid;
* ``platform_job_run``: ``retry_of`` (UNIQUE: one retry per run).

Every FK is PROTECT; every CHECK / UNIQUE / index of a new table is in its CreateModel ``options`` (no AddIndex /
AddConstraint), so the backward migration stays linear (the slow reverse fixed in 0039). Triggers and FK names
follow in 1102, the gateway row (OFF) and the rollback guard in 1103. No permission, role, rule, budget, tariff,
retention period, provider or limit is seeded.

Reverse: drops the tables and columns and restores the draft-only CHECK (1103 refuses first while they are used).
"""

import uuid

import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0059_phase06_profile_revision_decision_guard"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="dynamicfielddefinition",
            name="ck_dynamic_field_draft_only",
        ),
        migrations.AddField(
            model_name="dynamicfielddefinition",
            name="allowed_values",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dynamicfielddefinition",
            name="author_ids",
            field=models.JSONField(db_default=models.Value([], models.JSONField()), default=list),
        ),
        migrations.AddField(
            model_name="dynamicfielddefinition",
            name="published_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dynamicfielddefinition",
            name="published_by",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.user",
            ),
        ),
        migrations.AddField(
            model_name="dynamicfielddefinition",
            name="reference_scope",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="dynamicfielddefinition",
            name="retired_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dynamicfielddefinition",
            name="retired_by",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.user",
            ),
        ),
        migrations.AddField(
            model_name="jobrun",
            name="retry_of",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.jobrun",
            ),
        ),
        migrations.AlterField(
            model_name="dynamicfielddefinition",
            name="status",
            field=models.CharField(
                choices=[
                    ("DRAFT", "Draft"),
                    ("PUBLISHED", "Published (can be used in layouts and hold values)"),
                    ("RETIRED", "Retired (existing values stay readable)"),
                ],
                db_default="DRAFT",
                max_length=9,
            ),
        ),
        migrations.AddIndex(
            model_name="dynamicfielddefinition",
            index=models.Index(fields=["published_by"], name="ix_dynamic_field_published_by"),
        ),
        migrations.AddIndex(
            model_name="dynamicfielddefinition",
            index=models.Index(fields=["retired_by"], name="ix_dynamic_field_retired_by"),
        ),
        migrations.AddConstraint(
            model_name="dynamicfielddefinition",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["DRAFT", "PUBLISHED", "RETIRED"])),
                name="ck_dynamic_field_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="dynamicfielddefinition",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status", "DRAFT"), ("published_at__isnull", True), ("published_by__isnull", True)
                    ),
                    models.Q(
                        models.Q(("status", "DRAFT"), _negated=True),
                        ("created_by__isnull", False),
                        ("published_at__isnull", False),
                        ("published_by__isnull", False),
                        models.Q(("published_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_dynamic_field_published_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="dynamicfielddefinition",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("status", "RETIRED"), ("retired_at__isnull", False), ("retired_by__isnull", False)
                    ),
                    models.Q(
                        models.Q(("status", "RETIRED"), _negated=True),
                        ("retired_at__isnull", True),
                        ("retired_by__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_dynamic_field_retired",
            ),
        ),
        migrations.AddConstraint(
            model_name="dynamicfielddefinition",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("allowed_values__isnull", True), ("datatype", "ENUM"), _connector="OR"),
                    models.Q(
                        ("status", "DRAFT"),
                        models.Q(("datatype", "ENUM"), _negated=True),
                        ("allowed_values__isnull", False),
                        _connector="OR",
                    ),
                ),
                name="ck_dynamic_field_enum_values",
            ),
        ),
        migrations.AddConstraint(
            model_name="dynamicfielddefinition",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("reference_scope__isnull", True), ("datatype", "REFERENCE"), _connector="OR"),
                    models.Q(
                        ("status", "DRAFT"),
                        models.Q(("datatype", "REFERENCE"), _negated=True),
                        ("reference_scope__isnull", False),
                        _connector="OR",
                    ),
                ),
                name="ck_dynamic_field_reference_scope",
            ),
        ),
        migrations.AddConstraint(
            model_name="jobrun",
            constraint=models.UniqueConstraint(fields=("retry_of",), name="uq_job_run_retry_of"),
        ),
        migrations.AddConstraint(
            model_name="jobrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("retry_of", models.F("id")), _negated=True),
                name="ck_job_run_not_own_retry",
            ),
        ),
        migrations.CreateModel(
            name="AiConversation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                ("title_ciphertext", models.BinaryField(blank=True, null=True)),
                ("key_ref", models.CharField(blank=True, db_default="", max_length=64)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("ARCHIVED", "Archived")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
                ("text_deleted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_ai_conversation",
                "indexes": [models.Index(fields=["owner", "created_at"], name="ix_aiconv_owner")],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "ARCHIVED"])),
                        name="ck_ai_conversation_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("title_ciphertext__isnull", False),
                                ("text_deleted_at__isnull", True),
                                models.Q(("key_ref", ""), _negated=True),
                            ),
                            models.Q(("text_deleted_at__isnull", False), ("title_ciphertext__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_ai_conversation_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_ai_conversation_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiBudget",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("version_no", models.IntegerField()),
                ("period", models.CharField(choices=[("DAY", "Day"), ("MONTH", "Month")], max_length=5)),
                (
                    "month_calendar",
                    models.CharField(
                        blank=True,
                        choices=[("GREGORIAN", "Gregorian month"), ("JALALI", "Jalali month")],
                        max_length=9,
                        null=True,
                    ),
                ),
                ("ceiling_amount", models.DecimalField(decimal_places=6, max_digits=24)),
                ("currency", models.CharField(max_length=3)),
                ("input_price", models.DecimalField(decimal_places=6, max_digits=24)),
                ("output_price", models.DecimalField(decimal_places=6, max_digits=24)),
                ("tariff_unit_tokens", models.IntegerField()),
                (
                    "set_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("set_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("reason", models.CharField(max_length=500)),
            ],
            options={
                "db_table": "platform_ai_budget",
                "indexes": [models.Index(fields=["set_by"], name="ix_aibud_set_by")],
                "constraints": [
                    models.UniqueConstraint(fields=("version_no",), name="uq_ai_budget_version"),
                    models.CheckConstraint(
                        condition=models.Q(("version_no__gte", 1)), name="ck_ai_budget_version_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("period__in", ["DAY", "MONTH"])), name="ck_ai_budget_period"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("period", "DAY"), ("month_calendar__isnull", True)),
                            models.Q(
                                ("period", "MONTH"),
                                ("month_calendar__isnull", False),
                                ("month_calendar__in", ["GREGORIAN", "JALALI"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_budget_month_calendar",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("ceiling_amount__gt", 0)), name="ck_ai_budget_ceiling_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("currency__regex", "^[A-Z]{3}$")), name="ck_ai_budget_currency"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("input_price__gte", 0), ("output_price__gte", 0)),
                        name="ck_ai_budget_prices_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("tariff_unit_tokens__gte", 1)), name="ck_ai_budget_unit_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reason", ""), _negated=True),
                            ("reason", django.db.models.functions.text.Trim("reason")),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                        ),
                        name="ck_ai_budget_reason",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiUsage",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("day", models.DateField()),
                ("provider_key", models.CharField(max_length=64)),
                ("currency", models.CharField(max_length=3)),
                (
                    "budget",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.aibudget",
                    ),
                ),
                ("period_started_on", models.DateField()),
                ("request_count", models.IntegerField(db_default=0)),
                ("refused_count", models.IntegerField(db_default=0)),
                ("failed_count", models.IntegerField(db_default=0)),
                ("unreported_count", models.IntegerField(db_default=0)),
                ("input_tokens", models.BigIntegerField(db_default=0)),
                ("output_tokens", models.BigIntegerField(db_default=0)),
                ("reserved_amount", models.DecimalField(db_default=0, decimal_places=6, max_digits=24)),
                ("spent_amount", models.DecimalField(db_default=0, decimal_places=6, max_digits=24)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_ai_usage",
                "indexes": [models.Index(fields=["budget"], name="ix_aiuse_budget")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("day", "provider_key", "currency"), name="uq_ai_usage_day"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("provider_key__regex", "^[a-z][a-z0-9_]{2,63}$")),
                        name="ck_ai_usage_provider",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("currency__regex", "^[A-Z]{3}$")), name="ck_ai_usage_currency"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("period_started_on__lte", models.F("day"))),
                        name="ck_ai_usage_period_start",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("failed_count__gte", 0),
                            ("input_tokens__gte", 0),
                            ("output_tokens__gte", 0),
                            ("refused_count__gte", 0),
                            ("request_count__gte", 0),
                            ("reserved_amount__gte", 0),
                            ("spent_amount__gte", 0),
                            ("unreported_count__gte", 0),
                        ),
                        name="ck_ai_usage_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_ai_usage_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiRequest",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "conversation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.aiconversation",
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("NEEDS_CONFIRMATION", "The user must confirm the changed text"),
                            ("QUEUED", "Queued"),
                            ("RUNNING", "Running"),
                            ("ANSWERED", "Answered"),
                            ("REFUSED", "Refused"),
                            ("FAILED", "Failed (never sent again by itself)"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        max_length=20,
                    ),
                ),
                ("question_ciphertext", models.BinaryField(blank=True, null=True)),
                ("outbound_question_ciphertext", models.BinaryField(blank=True, null=True)),
                ("references_ciphertext", models.BinaryField(blank=True, null=True)),
                ("answer_ciphertext", models.BinaryField(blank=True, null=True)),
                ("key_ref", models.CharField(blank=True, db_default="", max_length=64)),
                (
                    "refusal_reason",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("PROVIDER_DISABLED", "Gateway is not on"),
                            ("TOOL_DENIED", "No right to the tool"),
                            ("DATA_CLASS_EXCLUDED", "Payroll, price, contact or other excluded data"),
                            ("INJECTION_SUSPECTED", "Injection suspected"),
                            ("NO_SOURCE", "No source for the answer"),
                            ("OUTPUT_BLOCKED", "Output blocked"),
                            ("QUOTA_EXCEEDED", "Too many questions"),
                            ("BUDGET_REACHED", "No budget or ceiling reached"),
                            ("PERSONAL_DATA_IN_QUESTION", "Personal data typed by the user"),
                            ("WRITE_NOT_SUPPORTED", "A change was asked for"),
                        ],
                        max_length=32,
                        null=True,
                    ),
                ),
                ("error_code", models.CharField(blank=True, max_length=64, null=True)),
                ("policy_version", models.CharField(max_length=64)),
                ("provider_key", models.CharField(blank=True, max_length=64, null=True)),
                ("model_ref", models.CharField(blank=True, max_length=120, null=True)),
                (
                    "usage",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.aiusage",
                    ),
                ),
                (
                    "reserved_amount",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                (
                    "charged_amount",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                ("input_tokens", models.BigIntegerField(blank=True, null=True)),
                ("output_tokens", models.BigIntegerField(blank=True, null=True)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("text_deleted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_ai_request",
                "indexes": [
                    models.Index(fields=["conversation", "created_at"], name="ix_aireq_conversation"),
                    models.Index(fields=["state", "created_at"], name="ix_aireq_state"),
                    models.Index(fields=["created_at"], name="ix_aireq_created_at"),
                    models.Index(fields=["usage"], name="ix_aireq_usage"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                [
                                    "NEEDS_CONFIRMATION",
                                    "QUEUED",
                                    "RUNNING",
                                    "ANSWERED",
                                    "REFUSED",
                                    "FAILED",
                                    "CANCELLED",
                                ],
                            )
                        ),
                        name="ck_ai_request_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "REFUSED"),
                                ("refusal_reason__isnull", False),
                                (
                                    "refusal_reason__in",
                                    [
                                        "PROVIDER_DISABLED",
                                        "TOOL_DENIED",
                                        "DATA_CLASS_EXCLUDED",
                                        "INJECTION_SUSPECTED",
                                        "NO_SOURCE",
                                        "OUTPUT_BLOCKED",
                                        "QUOTA_EXCEEDED",
                                        "BUDGET_REACHED",
                                        "PERSONAL_DATA_IN_QUESTION",
                                        "WRITE_NOT_SUPPORTED",
                                    ],
                                ),
                            ),
                            models.Q(
                                models.Q(("state", "REFUSED"), _negated=True),
                                ("refusal_reason__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_refusal_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "FAILED"),
                                ("error_code__isnull", False),
                                ("error_code__regex", "^[A-Z][A-Z0-9_]{2,63}$"),
                            ),
                            models.Q(
                                models.Q(("state", "FAILED"), _negated=True), ("error_code__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_error_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["ANSWERED", "REFUSED", "FAILED", "CANCELLED"]),
                                ("finished_at__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("state__in", ["ANSWERED", "REFUSED", "FAILED", "CANCELLED"]),
                                    _negated=True,
                                ),
                                ("finished_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_finished",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("policy_version", ""), _negated=True),
                            ("policy_version", django.db.models.functions.text.Trim("policy_version")),
                        ),
                        name="ck_ai_request_policy",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("provider_key__isnull", True),
                            ("provider_key__regex", "^[a-z][a-z0-9_]{2,63}$"),
                            _connector="OR",
                        ),
                        name="ck_ai_request_provider_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("model_ref__isnull", True),
                            (
                                "model_ref__regex",
                                "^(?!.*:[0-9]+$)[A-Za-z0-9][A-Za-z0-9_.-]{0,79}(:[A-Za-z0-9][A-Za-z0-9_.-]{0,38})?$",
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_model_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state__in", ["QUEUED", "RUNNING", "ANSWERED"]), _negated=True),
                            ("confirmed_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_ai_request_confirmed_first",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state__in", ["RUNNING", "ANSWERED"]), _negated=True),
                            models.Q(
                                ("provider_key__isnull", False),
                                ("reserved_amount__gt", 0),
                                ("reserved_amount__isnull", False),
                                ("started_at__isnull", False),
                                ("usage__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_started",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("text_deleted_at__isnull", False),
                            models.Q(
                                ("state__in", ["NEEDS_CONFIRMATION", "QUEUED", "RUNNING", "ANSWERED"]),
                                _negated=True,
                            ),
                            models.Q(
                                ("outbound_question_ciphertext__isnull", False),
                                ("question_ciphertext__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_question",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "ANSWERED"),
                                models.Q(
                                    ("answer_ciphertext__isnull", False),
                                    ("text_deleted_at__isnull", False),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                models.Q(("state", "ANSWERED"), _negated=True),
                                ("answer_ciphertext__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_answer",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("answer_ciphertext__isnull", True),
                                ("outbound_question_ciphertext__isnull", True),
                                ("question_ciphertext__isnull", True),
                                ("references_ciphertext__isnull", True),
                            ),
                            models.Q(("key_ref", ""), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_ai_request_key_ref",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("text_deleted_at__isnull", True),
                            models.Q(
                                ("answer_ciphertext__isnull", True),
                                ("outbound_question_ciphertext__isnull", True),
                                ("question_ciphertext__isnull", True),
                                ("references_ciphertext__isnull", True),
                                ("state__in", ["ANSWERED", "REFUSED", "FAILED", "CANCELLED"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_request_text_deleted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("reserved_amount__isnull", True),
                                ("reserved_amount__gte", 0),
                                _connector="OR",
                            ),
                            models.Q(
                                ("charged_amount__isnull", True), ("charged_amount__gte", 0), _connector="OR"
                            ),
                            models.Q(
                                ("input_tokens__isnull", True), ("input_tokens__gte", 0), _connector="OR"
                            ),
                            models.Q(
                                ("output_tokens__isnull", True), ("output_tokens__gte", 0), _connector="OR"
                            ),
                        ),
                        name="ck_ai_request_cost_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_ai_request_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiActionProposal",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.airequest",
                    ),
                ),
                ("text_ciphertext", models.BinaryField(blank=True, null=True)),
                ("key_ref", models.CharField(blank=True, db_default="", max_length=64)),
                ("target_page", models.SmallIntegerField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("OPEN", "Open"), ("DISMISSED", "Dismissed")],
                        db_default="OPEN",
                        max_length=9,
                    ),
                ),
                ("text_deleted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_ai_action_proposal",
                "indexes": [models.Index(fields=["request"], name="ix_aiprop_request")],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "DISMISSED"])),
                        name="ck_ai_action_proposal_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("target_page__isnull", True),
                            models.Q(("target_page__gte", 1), ("target_page__lte", 52)),
                            _connector="OR",
                        ),
                        name="ck_ai_action_proposal_page",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("text_ciphertext__isnull", False),
                                ("text_deleted_at__isnull", True),
                                models.Q(("key_ref", ""), _negated=True),
                            ),
                            models.Q(("text_ciphertext__isnull", True), ("text_deleted_at__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_ai_action_proposal_text",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_ai_action_proposal_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiGateway",
            fields=[
                ("id", models.SmallIntegerField(default=1, primary_key=True, serialize=False)),
                (
                    "state",
                    models.CharField(
                        choices=[("OFF", "Off (installed state)"), ("ON", "On"), ("SUSPENDED", "Stopped")],
                        db_default="OFF",
                        max_length=10,
                    ),
                ),
                (
                    "provider_kind",
                    models.CharField(
                        choices=[
                            ("NONE", "None"),
                            ("LOCAL", "Company server"),
                            ("EXTERNAL", "External cloud service (DEC-023)"),
                        ],
                        db_default="NONE",
                        max_length=8,
                    ),
                ),
                ("provider_key", models.CharField(blank=True, max_length=64, null=True)),
                ("provider_decision_id", models.CharField(blank=True, max_length=7, null=True)),
                ("retention_decision_id", models.CharField(blank=True, max_length=7, null=True)),
                ("text_retention_days", models.IntegerField(blank=True, null=True)),
                (
                    "enabled_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("enabled_at", models.DateTimeField(blank=True, null=True)),
                (
                    "suspended_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("suspended_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_ai_gateway",
                "indexes": [
                    models.Index(fields=["enabled_by"], name="ix_aigw_enabled_by"),
                    models.Index(fields=["suspended_by"], name="ix_aigw_suspended_by"),
                ],
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("id", 1)), name="ck_ai_gateway_singleton"),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["OFF", "ON", "SUSPENDED"])),
                        name="ck_ai_gateway_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("provider_kind__in", ["NONE", "LOCAL", "EXTERNAL"])),
                        name="ck_ai_gateway_provider_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("provider_key__isnull", True),
                            ("provider_key__regex", "^[a-z][a-z0-9_]{2,63}$"),
                            _connector="OR",
                        ),
                        name="ck_ai_gateway_provider_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("provider_kind", "NONE"), ("provider_key__isnull", True)),
                            models.Q(
                                models.Q(("provider_kind", "NONE"), _negated=True),
                                ("provider_key__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_gateway_provider_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("provider_decision_id__isnull", True),
                                ("provider_decision_id__regex", "^DEC-[0-9]{3}$"),
                                _connector="OR",
                            ),
                            models.Q(
                                ("retention_decision_id__isnull", True),
                                ("retention_decision_id__regex", "^DEC-[0-9]{3}$"),
                                _connector="OR",
                            ),
                        ),
                        name="ck_ai_gateway_decision_fmt",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("text_retention_days__isnull", True),
                            ("text_retention_days__gte", 0),
                            _connector="OR",
                        ),
                        name="ck_ai_gateway_retention_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "ON"), _negated=True),
                            models.Q(
                                ("enabled_at__isnull", False),
                                ("enabled_by__isnull", False),
                                ("provider_decision_id__isnull", False),
                                ("provider_key__isnull", False),
                                ("retention_decision_id__isnull", False),
                                ("text_retention_days__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_gateway_on_configured",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("enabled_at__isnull", True), ("enabled_by__isnull", True)),
                            models.Q(("enabled_at__isnull", False), ("enabled_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_ai_gateway_enabled_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("suspended_by__isnull", True),
                            ("suspended_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_ai_gateway_suspended_by",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "SUSPENDED"), _negated=True),
                            ("suspended_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_ai_gateway_suspended",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_ai_gateway_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiPseudonym",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.airequest",
                    ),
                ),
                ("placeholder", models.CharField(max_length=41)),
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
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "platform_ai_pseudonym",
                "indexes": [
                    models.Index(fields=["customer"], name="ix_aipsn_customer"),
                    models.Index(fields=["brand"], name="ix_aipsn_brand"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("request", "placeholder"), name="uq_ai_pseudonym_placeholder"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("customer__isnull", False)),
                        fields=("request", "customer"),
                        name="uq_ai_pseudonym_customer",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("brand__isnull", False)),
                        fields=("request", "brand"),
                        name="uq_ai_pseudonym_brand",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("placeholder__regex", "^(CUSTOMER|BRAND)_[A-Z0-9]{8,32}$")),
                        name="ck_ai_pseudonym_placeholder",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("brand__isnull", True),
                                ("customer__isnull", False),
                                ("placeholder__startswith", "CUSTOMER_"),
                            ),
                            models.Q(
                                ("brand__isnull", False),
                                ("customer__isnull", True),
                                ("placeholder__startswith", "BRAND_"),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_pseudonym_target",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiToolCall",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.airequest",
                    ),
                ),
                ("call_no", models.IntegerField()),
                (
                    "tool_key",
                    models.CharField(
                        choices=[
                            ("order_lookup", "Order"),
                            ("serial_lookup", "Serial"),
                            ("serial_tracking", "Serial tracking"),
                            ("commitment_status", "Commitments"),
                            ("planning_overview", "Planning overview"),
                            ("capacity_available", "Available capacity"),
                            ("machine_downtime", "Machine downtime"),
                            ("stock_availability", "Stock"),
                            ("material_gap_status", "GAP cases"),
                            ("production_status", "Production status"),
                        ],
                        max_length=32,
                    ),
                ),
                (
                    "outcome",
                    models.CharField(
                        choices=[
                            ("RETURNED", "Returned"),
                            ("DENIED", "Denied"),
                            ("INVALID_ARGUMENTS", "Invalid arguments"),
                            ("FAILED", "Failed"),
                            ("TIMEOUT", "Timeout"),
                        ],
                        max_length=20,
                    ),
                ),
                ("permission_checked", models.CharField(max_length=120)),
                ("record_count", models.IntegerField(db_default=0)),
                ("fields_sent", models.JSONField(default=list)),
                ("pseudonym_count", models.IntegerField(db_default=0)),
                ("fields_withheld", models.IntegerField(db_default=0)),
                ("started_at", models.DateTimeField()),
                ("duration_ms", models.IntegerField()),
            ],
            options={
                "db_table": "platform_ai_tool_call",
                "constraints": [
                    models.UniqueConstraint(fields=("request", "call_no"), name="uq_ai_tool_call_no"),
                    models.CheckConstraint(
                        condition=models.Q(("call_no__gte", 1)), name="ck_ai_tool_call_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "tool_key__in",
                                [
                                    "order_lookup",
                                    "serial_lookup",
                                    "serial_tracking",
                                    "commitment_status",
                                    "planning_overview",
                                    "capacity_available",
                                    "machine_downtime",
                                    "stock_availability",
                                    "material_gap_status",
                                    "production_status",
                                ],
                            )
                        ),
                        name="ck_ai_tool_call_tool_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("outcome__in", ["RETURNED", "DENIED", "INVALID_ARGUMENTS", "FAILED", "TIMEOUT"])
                        ),
                        name="ck_ai_tool_call_outcome",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("permission_checked__regex", "^[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_]*){1,4}$")
                        ),
                        name="ck_ai_tool_call_permission",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("fields_sent"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_ai_tool_call_fields_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("duration_ms__gte", 0),
                            ("fields_withheld__gte", 0),
                            ("pseudonym_count__gte", 0),
                            ("record_count__gte", 0),
                        ),
                        name="ck_ai_tool_call_counts_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("outcome", "RETURNED"),
                            models.Q(("fields_sent", []), ("pseudonym_count", 0), ("record_count", 0)),
                            _connector="OR",
                        ),
                        name="ck_ai_tool_call_nothing_sent",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiSourceReference",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.airequest",
                    ),
                ),
                ("source_no", models.IntegerField()),
                (
                    "tool_call",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.aitoolcall",
                    ),
                ),
                ("entity_type", models.CharField(max_length=64)),
                ("entity_id", models.UUIDField()),
                ("revision", models.CharField(blank=True, max_length=64, null=True)),
                ("as_of", models.DateTimeField()),
                ("stale", models.BooleanField()),
            ],
            options={
                "db_table": "platform_ai_source_reference",
                "indexes": [models.Index(fields=["tool_call"], name="ix_aisrc_tool_call")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("request", "source_no"), name="uq_ai_source_reference_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source_no__gte", 1)), name="ck_ai_source_reference_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "entity_type__regex",
                                "^(commercial|identity|material|planning|resource|warehouse)\\.[a-z][a-z0-9_]{0,48}$",
                            )
                        ),
                        name="ck_ai_source_reference_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("revision__isnull", True),
                            ("revision__regex", "^[1-9][0-9]{0,8}$"),
                            _connector="OR",
                        ),
                        name="ck_ai_source_reference_revision",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AiToolPermission",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "tool_key",
                    models.CharField(
                        choices=[
                            ("order_lookup", "Order"),
                            ("serial_lookup", "Serial"),
                            ("serial_tracking", "Serial tracking"),
                            ("commitment_status", "Commitments"),
                            ("planning_overview", "Planning overview"),
                            ("capacity_available", "Available capacity"),
                            ("machine_downtime", "Machine downtime"),
                            ("stock_availability", "Stock"),
                            ("material_gap_status", "GAP cases"),
                            ("production_status", "Production status"),
                        ],
                        max_length=32,
                    ),
                ),
                (
                    "role",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.role",
                    ),
                ),
                ("max_security_class", models.CharField(max_length=2)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("ACTIVE", "Active"),
                            ("REJECTED", "Rejected"),
                            ("REVOKED", "Revoked"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                (
                    "proposed_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("proposed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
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
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_ai_tool_permission",
                "indexes": [
                    models.Index(fields=["role"], name="ix_aitp_role"),
                    models.Index(fields=["proposed_by"], name="ix_aitp_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_aitp_decided_by"),
                    models.Index(fields=["revoked_by"], name="ix_aitp_revoked_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status", "ACTIVE")),
                        fields=("tool_key", "role"),
                        name="uq_ai_tool_permission_active",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "tool_key__in",
                                [
                                    "order_lookup",
                                    "serial_lookup",
                                    "serial_tracking",
                                    "commitment_status",
                                    "planning_overview",
                                    "capacity_available",
                                    "machine_downtime",
                                    "stock_availability",
                                    "material_gap_status",
                                    "production_status",
                                ],
                            )
                        ),
                        name="ck_ai_tool_permission_tool_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "ACTIVE", "REJECTED", "REVOKED"])),
                        name="ck_ai_tool_permission_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("max_security_class__in", ["S0", "S1", "S2"])),
                        name="ck_ai_tool_permission_max_security_class",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "ACTIVE"), _negated=True),
                            (
                                "tool_key__in",
                                [
                                    "order_lookup",
                                    "serial_lookup",
                                    "serial_tracking",
                                    "commitment_status",
                                    "planning_overview",
                                    "stock_availability",
                                ],
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_tool_permission_approved_data",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reason", ""), _negated=True),
                            ("reason", django.db.models.functions.text.Trim("reason")),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                        ),
                        name="ck_ai_tool_permission_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            models.Q(("decided_at__isnull", False), ("decided_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_ai_tool_permission_decided_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("revoked_at__isnull", True), ("revoked_by__isnull", True)),
                            models.Q(("revoked_at__isnull", False), ("revoked_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_ai_tool_permission_revoked_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "PROPOSED"), ("decided_at__isnull", True)),
                            models.Q(
                                models.Q(("status", "PROPOSED"), _negated=True),
                                ("decided_at__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_tool_permission_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REVOKED"), ("revoked_at__isnull", False)),
                            models.Q(
                                models.Q(("status", "REVOKED"), _negated=True), ("revoked_at__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_ai_tool_permission_revoked",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_ai_tool_permission_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="DynamicFieldValueSet",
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
                ("entity_scope", models.CharField(max_length=64)),
                ("entity_id", models.UUIDField()),
            ],
            options={
                "db_table": "platform_dynamic_field_value_set",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_dfvset_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dfvset_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("entity_scope", "entity_id"), name="uq_dynamic_field_value_set_entity"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dynamic_field_value_set_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="DynamicFieldValue",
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
                    "value_set",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dynamicfieldvalueset",
                    ),
                ),
                (
                    "field",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dynamicfielddefinition",
                    ),
                ),
                ("value", models.CharField(blank=True, max_length=2000, null=True)),
            ],
            options={
                "db_table": "platform_dynamic_field_value",
                "indexes": [
                    models.Index(fields=["field"], name="ix_dfval_field"),
                    models.Index(fields=["created_by"], name="ix_dfval_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dfval_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("value_set", "field"), name="uq_dynamic_field_value_field"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dynamic_field_value_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FormLayout",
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
                ("entity_scope", models.CharField(max_length=64)),
                ("label_fa", models.CharField(max_length=200)),
            ],
            options={
                "db_table": "platform_form_layout",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_flay_created_by"),
                    models.Index(fields=["updated_by"], name="ix_flay_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("entity_scope",), name="uq_form_layout_scope"),
                    models.CheckConstraint(
                        condition=models.Q(("entity_scope__regex", "^[a-z][a-z0-9_]{0,63}$")),
                        name="ck_form_layout_scope",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("label_fa", ""), _negated=True),
                            ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                        ),
                        name="ck_form_layout_label",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_form_layout_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FormLayoutRevision",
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
                ("revision_no", models.IntegerField()),
                ("effective_from", models.DateTimeField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("IN_REVIEW", "Waiting for the second person"),
                            ("APPROVED", "Approved, not yet published"),
                            ("PUBLISHED", "Published"),
                            ("SUPERSEDED", "Replaced by a later publication (stays readable and unchanged)"),
                            ("REJECTED", "Rejected"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                ("author_ids", models.JSONField(default=list)),
                (
                    "restored_from",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.formlayoutrevision",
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
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("superseded_at", models.DateTimeField(blank=True, null=True)),
                (
                    "layout",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.formlayout",
                    ),
                ),
                ("fields", models.JSONField(default=list)),
            ],
            options={
                "db_table": "platform_form_layout_revision",
                "indexes": [
                    models.Index(fields=["restored_from"], name="ix_flayrev_restored_from"),
                    models.Index(fields=["submitted_by"], name="ix_flayrev_submitted_by"),
                    models.Index(fields=["decided_by"], name="ix_flayrev_decided_by"),
                    models.Index(fields=["published_by"], name="ix_flayrev_published_by"),
                    models.Index(fields=["status"], name="ix_flayrev_status"),
                    models.Index(fields=["created_by"], name="ix_flayrev_created_by"),
                    models.Index(fields=["updated_by"], name="ix_flayrev_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("layout", "revision_no"), name="uq_form_layout_revision_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)), name="ck_form_layout_revision_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["DRAFT", "IN_REVIEW", "APPROVED", "PUBLISHED", "SUPERSEDED", "REJECTED"],
                            )
                        ),
                        name="ck_form_layout_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reason", ""), _negated=True),
                            ("reason", django.db.models.functions.text.Trim("reason")),
                        ),
                        name="ck_form_layout_revision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_form_layout_revision_author",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("author_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_form_layout_revision_author_ids",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("restored_from", models.F("id")), _negated=True),
                        name="ck_form_layout_revision_not_own_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("submitted_at__isnull", True), ("submitted_by__isnull", True)),
                            models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_submitted_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            models.Q(("decided_at__isnull", False), ("decided_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_decided_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("published_at__isnull", True), ("published_by__isnull", True)),
                            models.Q(("published_at__isnull", False), ("published_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_published_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "DRAFT"), _negated=True),
                            models.Q(
                                ("decided_at__isnull", True),
                                ("published_at__isnull", True),
                                ("restored_from__isnull", True),
                                ("submitted_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_draft_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status", "DRAFT"),
                            ("restored_from__isnull", False),
                            ("submitted_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "IN_REVIEW"), _negated=True),
                            models.Q(("decided_at__isnull", True), ("submitted_at__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_in_review",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED"]), _negated=True),
                            ("decided_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["PUBLISHED", "SUPERSEDED"]),
                                ("published_at__isnull", False),
                                models.Q(
                                    ("decided_at__isnull", False),
                                    ("restored_from__isnull", False),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                models.Q(("status__in", ["PUBLISHED", "SUPERSEDED"]), _negated=True),
                                ("published_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_published",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("published_at__isnull", True),
                            ("effective_from__gte", models.F("published_at")),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_not_backdated",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "SUPERSEDED"), ("superseded_at__isnull", False)),
                            models.Q(
                                models.Q(("status", "SUPERSEDED"), _negated=True),
                                ("superseded_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_form_layout_revision_superseded",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_form_layout_revision_row_version_pos",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "PUBLISHED")),
                        fields=("layout",),
                        name="uq_form_layout_revision_one_published",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("fields"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_form_layout_revision_fields_array",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="HealthSample",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("subsystem_key", models.CharField(max_length=64)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("UP", "Up"),
                            ("DEGRADED", "Degraded"),
                            ("DOWN", "Down"),
                            ("UNKNOWN", "Not measured"),
                        ],
                        max_length=8,
                    ),
                ),
                ("reason_codes", models.JSONField(default=list)),
                ("sampled_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "platform_health_sample",
                "indexes": [models.Index(fields=["sampled_at"], name="ix_hsamp_sampled_at")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("subsystem_key", "sampled_at"), name="uq_health_sample_moment"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("subsystem_key__regex", "^[a-z][a-z0-9_]{2,63}$")),
                        name="ck_health_sample_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["UP", "DEGRADED", "DOWN", "UNKNOWN"])),
                        name="ck_health_sample_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("reason_codes"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_health_sample_codes_array",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RuleDefinition",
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
                ("rule_key", models.CharField(max_length=64)),
                (
                    "group",
                    models.CharField(
                        choices=[
                            ("PLANNING", "Planning"),
                            ("QUALITY", "Quality"),
                            ("SUPPLY", "Supply"),
                            ("WAREHOUSE", "Warehouse"),
                            ("PRODUCTION", "Production"),
                            ("CODING", "Coding"),
                            ("COSTING", "Costing"),
                            ("PLATFORM", "Platform"),
                        ],
                        db_column="rule_group",
                        max_length=10,
                    ),
                ),
                ("label_fa", models.CharField(max_length=200)),
                ("owner_module", models.CharField(max_length=32)),
                ("decision_id", models.CharField(max_length=7)),
            ],
            options={
                "db_table": "platform_rule_definition",
                "indexes": [
                    models.Index(fields=["group", "rule_key"], name="ix_ruledef_group"),
                    models.Index(fields=["created_by"], name="ix_ruledef_created_by"),
                    models.Index(fields=["updated_by"], name="ix_ruledef_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("rule_key",), name="uq_rule_definition_key"),
                    models.CheckConstraint(
                        condition=models.Q(("rule_key__regex", "^[a-z][a-z0-9_]{2,63}$")),
                        name="ck_rule_definition_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "group__in",
                                [
                                    "PLANNING",
                                    "QUALITY",
                                    "SUPPLY",
                                    "WAREHOUSE",
                                    "PRODUCTION",
                                    "CODING",
                                    "COSTING",
                                    "PLATFORM",
                                ],
                            )
                        ),
                        name="ck_rule_definition_group",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("label_fa", ""), _negated=True),
                            ("label_fa", django.db.models.functions.text.Trim("label_fa")),
                        ),
                        name="ck_rule_definition_label",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("owner_module__regex", "^[a-z][a-z0-9_]{1,31}$")),
                        name="ck_rule_definition_module",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("decision_id__regex", "^DEC-[0-9]{3}$")),
                        name="ck_rule_definition_decision",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_rule_definition_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RuleRevision",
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
                ("revision_no", models.IntegerField()),
                ("effective_from", models.DateTimeField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("IN_REVIEW", "Waiting for the second person"),
                            ("APPROVED", "Approved, not yet published"),
                            ("PUBLISHED", "Published"),
                            ("SUPERSEDED", "Replaced by a later publication (stays readable and unchanged)"),
                            ("REJECTED", "Rejected"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                ("author_ids", models.JSONField(default=list)),
                (
                    "restored_from",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.rulerevision",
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
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("superseded_at", models.DateTimeField(blank=True, null=True)),
                (
                    "rule",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.ruledefinition",
                    ),
                ),
                (
                    "scope_level",
                    models.CharField(
                        choices=[
                            ("FACTORY", "Factory"),
                            ("UNIT", "Organisation unit"),
                            ("LINE", "Production line"),
                            ("PRODUCT", "Product"),
                            ("STYLE", "Style"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "scope_unit",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.orgunit",
                    ),
                ),
                (
                    "scope_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
                    ),
                ),
                (
                    "scope_product",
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
                    "scope_style",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.style",
                    ),
                ),
                ("inputs", models.JSONField(default=list)),
                ("expression", models.JSONField()),
                (
                    "result_type",
                    models.CharField(
                        choices=[
                            ("DECIMAL", "Decimal"),
                            ("INTEGER", "Integer"),
                            ("BOOLEAN", "Boolean"),
                            ("TEXT", "Text"),
                            ("ENUM", "Enum"),
                            ("DATE", "Date"),
                        ],
                        max_length=8,
                    ),
                ),
                ("result_uom", models.CharField(blank=True, max_length=32, null=True)),
                ("golden_checked_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "platform_rule_revision",
                "indexes": [
                    models.Index(fields=["scope_unit"], name="ix_rulerev_unit"),
                    models.Index(fields=["scope_line"], name="ix_rulerev_line"),
                    models.Index(fields=["scope_product"], name="ix_rulerev_product"),
                    models.Index(fields=["scope_style"], name="ix_rulerev_style"),
                    models.Index(fields=["restored_from"], name="ix_rulerev_restored_from"),
                    models.Index(fields=["submitted_by"], name="ix_rulerev_submitted_by"),
                    models.Index(fields=["decided_by"], name="ix_rulerev_decided_by"),
                    models.Index(fields=["published_by"], name="ix_rulerev_published_by"),
                    models.Index(fields=["status"], name="ix_rulerev_status"),
                    models.Index(fields=["created_by"], name="ix_rulerev_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rulerev_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("rule", "revision_no"), name="uq_rule_revision_no"),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)), name="ck_rule_revision_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["DRAFT", "IN_REVIEW", "APPROVED", "PUBLISHED", "SUPERSEDED", "REJECTED"],
                            )
                        ),
                        name="ck_rule_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reason", ""), _negated=True),
                            ("reason", django.db.models.functions.text.Trim("reason")),
                        ),
                        name="ck_rule_revision_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)), name="ck_rule_revision_author"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("author_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_rule_revision_author_ids",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("restored_from", models.F("id")), _negated=True),
                        name="ck_rule_revision_not_own_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("submitted_at__isnull", True), ("submitted_by__isnull", True)),
                            models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_submitted_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            models.Q(("decided_at__isnull", False), ("decided_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_decided_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("published_at__isnull", True), ("published_by__isnull", True)),
                            models.Q(("published_at__isnull", False), ("published_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_published_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "DRAFT"), _negated=True),
                            models.Q(
                                ("decided_at__isnull", True),
                                ("published_at__isnull", True),
                                ("restored_from__isnull", True),
                                ("submitted_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_draft_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status", "DRAFT"),
                            ("restored_from__isnull", False),
                            ("submitted_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "IN_REVIEW"), _negated=True),
                            models.Q(("decided_at__isnull", True), ("submitted_at__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_in_review",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED"]), _negated=True),
                            ("decided_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("created_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["PUBLISHED", "SUPERSEDED"]),
                                ("published_at__isnull", False),
                                models.Q(
                                    ("decided_at__isnull", False),
                                    ("restored_from__isnull", False),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                models.Q(("status__in", ["PUBLISHED", "SUPERSEDED"]), _negated=True),
                                ("published_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_published",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("published_at__isnull", True),
                            ("effective_from__gte", models.F("published_at")),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_not_backdated",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "SUPERSEDED"), ("superseded_at__isnull", False)),
                            models.Q(
                                models.Q(("status", "SUPERSEDED"), _negated=True),
                                ("superseded_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_superseded",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_rule_revision_row_version_pos"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "PUBLISHED")),
                        fields=(
                            "rule",
                            "scope_level",
                            "scope_unit",
                            "scope_line",
                            "scope_product",
                            "scope_style",
                        ),
                        name="uq_rule_revision_one_published",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("scope_level__in", ["FACTORY", "UNIT", "LINE", "PRODUCT", "STYLE"])
                        ),
                        name="ck_rule_revision_scope_level",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("scope_level", "FACTORY"),
                                ("scope_line__isnull", True),
                                ("scope_product__isnull", True),
                                ("scope_style__isnull", True),
                                ("scope_unit__isnull", True),
                            ),
                            models.Q(
                                ("scope_level", "UNIT"),
                                ("scope_line__isnull", True),
                                ("scope_product__isnull", True),
                                ("scope_style__isnull", True),
                                ("scope_unit__isnull", False),
                            ),
                            models.Q(
                                ("scope_level", "LINE"),
                                ("scope_line__isnull", False),
                                ("scope_product__isnull", True),
                                ("scope_style__isnull", True),
                                ("scope_unit__isnull", True),
                            ),
                            models.Q(
                                ("scope_level", "PRODUCT"),
                                ("scope_line__isnull", True),
                                ("scope_product__isnull", False),
                                ("scope_style__isnull", True),
                                ("scope_unit__isnull", True),
                            ),
                            models.Q(
                                ("scope_level", "STYLE"),
                                ("scope_line__isnull", True),
                                ("scope_product__isnull", True),
                                ("scope_style__isnull", False),
                                ("scope_unit__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_scope",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("inputs"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_rule_revision_inputs_array",
                    ),
                    models.CheckConstraint(
                        condition=django.db.models.lookups.Exact(
                            models.Func(
                                models.F("expression"),
                                function="jsonb_typeof",
                                output_field=models.CharField(),
                            ),
                            models.Value("object"),
                        ),
                        name="ck_rule_revision_expr_object",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("result_type__in", ["DECIMAL", "INTEGER", "BOOLEAN", "TEXT", "ENUM", "DATE"])
                        ),
                        name="ck_rule_revision_result_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("result_uom__isnull", True),
                            models.Q(
                                models.Q(("result_uom", ""), _negated=True),
                                ("result_uom", django.db.models.functions.text.Trim("result_uom")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_result_uom",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "DRAFT"), ("golden_checked_at__isnull", True)),
                            ("restored_from__isnull", False),
                            models.Q(
                                models.Q(("status", "DRAFT"), _negated=True),
                                ("golden_checked_at__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_rule_revision_golden_checked",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RuleGoldenCase",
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
                    "revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.rulerevision",
                    ),
                ),
                ("case_no", models.IntegerField()),
                ("inputs", models.JSONField(default=dict)),
                ("expected", models.CharField(blank=True, max_length=100)),
                ("source_ref", models.CharField(max_length=200)),
                ("author_ids", models.JSONField(default=list)),
            ],
            options={
                "db_table": "platform_rule_golden_case",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_rulegold_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rulegold_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("revision", "case_no"), name="uq_rule_golden_case_no"),
                    models.CheckConstraint(
                        condition=models.Q(("case_no__gte", 1)), name="ck_rule_golden_case_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=django.db.models.lookups.Exact(
                            models.Func(
                                models.F("inputs"), function="jsonb_typeof", output_field=models.CharField()
                            ),
                            models.Value("object"),
                        ),
                        name="ck_rule_golden_case_inputs_object",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("source_ref", ""), _negated=True),
                            ("source_ref", django.db.models.functions.text.Trim("source_ref")),
                        ),
                        name="ck_rule_golden_case_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)), name="ck_rule_golden_case_author"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("author_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            ),
                        ),
                        name="ck_rule_golden_case_author_ids",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_rule_golden_case_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RuleSimulation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.rulerevision",
                    ),
                ),
                ("revision_version", models.BigIntegerField(db_default=1)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("QUEUED", "Queued"),
                            ("RUNNING", "Running"),
                            ("SUCCEEDED", "Succeeded"),
                            ("FAILED", "Failed"),
                        ],
                        db_default="QUEUED",
                        max_length=10,
                    ),
                ),
                (
                    "started_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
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
                ("golden_passed", models.BooleanField(blank=True, null=True)),
                ("impacts", models.JSONField(default=list)),
                ("error_code", models.CharField(blank=True, db_default="", max_length=64)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_rule_simulation",
                "indexes": [
                    models.Index(fields=["revision", "created_at"], name="ix_rulesim_revision"),
                    models.Index(fields=["started_by"], name="ix_rulesim_started_by"),
                    models.Index(fields=["job_run"], name="ix_rulesim_job_run"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["QUEUED", "RUNNING", "SUCCEEDED", "FAILED"])),
                        name="ck_rule_simulation_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("impacts"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_rule_simulation_impacts_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["QUEUED", "RUNNING"]),
                                ("error_code", ""),
                                ("finished_at__isnull", True),
                                ("golden_passed__isnull", True),
                                ("impacts", []),
                            ),
                            models.Q(
                                ("state", "SUCCEEDED"),
                                ("error_code", ""),
                                ("finished_at__isnull", False),
                                ("golden_passed__isnull", False),
                            ),
                            models.Q(
                                ("state", "FAILED"),
                                ("error_code__regex", "^[A-Z][A-Z0-9_]{2,63}$"),
                                ("finished_at__isnull", False),
                                ("impacts", []),
                            ),
                            _connector="OR",
                        ),
                        name="ck_rule_simulation_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_rule_simulation_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RunnerHeartbeat",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("runner_key", models.CharField(max_length=64)),
                ("started_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("last_seen_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("stopped_at", models.DateTimeField(blank=True, null=True)),
                (
                    "current_job_run",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.jobrun",
                    ),
                ),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "platform_runner_heartbeat",
                "indexes": [
                    models.Index(fields=["runner_key", "last_seen_at"], name="ix_rhb_runner"),
                    models.Index(fields=["current_job_run"], name="ix_rhb_job_run"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("runner_key__regex", "^[a-z][a-z0-9_]{2,63}$")),
                        name="ck_runner_heartbeat_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("last_seen_at__gte", models.F("started_at"))),
                        name="ck_runner_heartbeat_seen_after_start",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("stopped_at__isnull", True),
                            models.Q(
                                ("current_job_run__isnull", True), ("stopped_at__gte", models.F("started_at"))
                            ),
                            _connector="OR",
                        ),
                        name="ck_runner_heartbeat_stopped",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_runner_heartbeat_row_version_pos",
                    ),
                ],
            },
        ),
    ]
