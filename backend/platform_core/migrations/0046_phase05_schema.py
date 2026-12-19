"""PHASE_05 / 05.2: planning, resource, workforce and maintenance tables - generated from
``platform_core/planning/models.py``, ``resources/models.py``, ``workforce/models.py`` and
``maintenance/models.py``.

33 tables (DATA_TABLE.md INV-05-01..20, ERD / STATE_TRANSITIONS section 8; decisions DEC-084..093 = N5-1..N5-10
option (a), DEC-013/014/034 (a), DEC-012 (b), all PROVISIONAL (DEC-068 default) and reversible). Every PK / FK
(PROTECT) / UNIQUE / partial UNIQUE / CHECK / index is declared in the CreateModel ``options`` (no separate
AddIndex / AddConstraint, so the backward migration stays linear). Only the two circular FKs
``capacityscenario.base_schedule_version`` and ``scenariorun.applied_schedule_version`` are separate AddFields,
followed by the index and CHECK that use them. Triggers, exclusion constraints, the demand view and the FK
renaming follow in 0047; the solver job type in 0048; matrix v5.0 (DEC-084) in 0049. No factory number is
seeded: no shift time, headcount, machine, calendar, skill or SWU value.

Reverse: drops the tables (the 0048 reverse refuses first while any PHASE_05 row exists).
"""

import uuid

import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0045_phase04_integration"),
    ]

    operations = [
        migrations.CreateModel(
            name="ResourceCalendar",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "scope_kind",
                    models.CharField(
                        choices=[("FACTORY", "Factory"), ("LINE", "Line"), ("CREW", "Crew")], max_length=8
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
                "db_table": "resource_calendar",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_rcal_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rcal_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_resource_calendar_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_-]{1,31}$")),
                        name="ck_resource_calendar_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_resource_calendar_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("scope_kind__in", ["FACTORY", "LINE", "CREW"])),
                        name="ck_resource_calendar_scope_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_resource_calendar_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalendarRevision",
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
                ("time_zone", models.CharField(db_default="Asia/Tehran", max_length=32)),
                ("valid_from", models.DateField()),
                ("valid_to", models.DateField(blank=True, null=True)),
                ("rotation_cycle_days", models.SmallIntegerField(blank=True, null=True)),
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
                        to="platform_core.calendarrevision",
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
                    "calendar",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourcecalendar",
                    ),
                ),
            ],
            options={
                "db_table": "resource_calendar_revision",
                "indexes": [
                    models.Index(fields=["calendar", "status"], name="ix_rcrev_calendar"),
                    models.Index(fields=["parent_revision"], name="ix_rcrev_parent"),
                    models.Index(fields=["submitted_by"], name="ix_rcrev_submitted_by"),
                    models.Index(fields=["decided_by"], name="ix_rcrev_decided_by"),
                    models.Index(fields=["created_by"], name="ix_rcrev_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rcrev_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("calendar", "revision_no"), name="uq_resource_calendar_revision_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)),
                        name="ck_resource_calendar_revision_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"])
                        ),
                        name="ck_resource_calendar_revision_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                        name="ck_resource_calendar_revision_not_own_parent",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("revision_no", 1),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("change_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_revision_change_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status", "DRAFT"),
                            models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_revision_submitted_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("created_by__isnull", False),
                                models.Q(("decided_by", models.F("created_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_revision_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_revision_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("time_zone", "Asia/Tehran")),
                        name="ck_resource_calendar_revision_time_zone",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("valid_to__isnull", True),
                            ("valid_from__lt", models.F("valid_to")),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_revision_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("rotation_cycle_days__isnull", True),
                            models.Q(("rotation_cycle_days__gte", 1), ("rotation_cycle_days__lte", 366)),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_revision_cycle",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_resource_calendar_revision_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalendarShift",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("shift_code", models.CharField(max_length=16)),
                ("title_fa", models.CharField(max_length=100)),
                ("start_local", models.TimeField()),
                ("end_local", models.TimeField()),
                ("crosses_midnight", models.BooleanField(db_default=False)),
                (
                    "calendar_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarrevision",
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
                "db_table": "resource_calendar_shift",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_rcsh_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rcsh_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("calendar_revision", "shift_code"), name="uq_resource_calendar_shift_code"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("shift_code__regex", "^[A-Z][A-Z0-9_]{0,15}$")),
                        name="ck_resource_calendar_shift_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_resource_calendar_shift_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("crosses_midnight", False), ("start_local__lt", models.F("end_local"))),
                            models.Q(("crosses_midnight", True), ("end_local__lt", models.F("start_local"))),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_shift_window",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_resource_calendar_shift_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalendarRotationDay",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("crew_code", models.CharField(max_length=16)),
                ("cycle_day", models.SmallIntegerField()),
                (
                    "calendar_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarrevision",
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
                    "shift",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarshift",
                    ),
                ),
            ],
            options={
                "db_table": "resource_calendar_rotation_day",
                "indexes": [
                    models.Index(fields=["shift"], name="ix_rcrot_shift"),
                    models.Index(fields=["created_by"], name="ix_rcrot_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rcrot_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("calendar_revision", "crew_code", "cycle_day"),
                        name="uq_resource_calendar_rotation_day",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("crew_code__regex", "^[A-Z][A-Z0-9_]{0,15}$")),
                        name="ck_resource_calendar_rotation_crew",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("cycle_day__gte", 1), ("cycle_day__lte", 366)),
                        name="ck_resource_calendar_rotation_day_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_resource_calendar_rotation_day_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalendarException",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("exception_date", models.DateField()),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("HOLIDAY", "Holiday"),
                            ("CLOSURE", "Closure"),
                            ("SHORT_DAY", "Short day"),
                            ("EXTRA_DAY", "Extra working day"),
                        ],
                        max_length=10,
                    ),
                ),
                ("note", models.CharField(blank=True, db_default="", max_length=500)),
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
                    "calendar_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarrevision",
                    ),
                ),
                (
                    "shift",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarshift",
                    ),
                ),
            ],
            options={
                "db_table": "resource_calendar_exception",
                "indexes": [
                    models.Index(fields=["shift"], name="ix_rcexc_shift"),
                    models.Index(fields=["created_by"], name="ix_rcexc_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rcexc_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("calendar_revision", "exception_date", "shift"),
                        name="uq_resource_calendar_exception_day",
                        nulls_distinct=False,
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["HOLIDAY", "CLOSURE", "SHORT_DAY", "EXTRA_DAY"])),
                        name="ck_resource_calendar_exception_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind", "EXTRA_DAY"), _negated=True),
                            ("shift__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_resource_calendar_exception_extra_shift",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_resource_calendar_exception_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalendarBreak",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("start_local", models.TimeField()),
                ("end_local", models.TimeField()),
                ("counts_as_work", models.BooleanField(blank=True, null=True)),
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
                    "calendar_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarrevision",
                    ),
                ),
                (
                    "shift",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarshift",
                    ),
                ),
            ],
            options={
                "db_table": "resource_calendar_break",
                "indexes": [
                    models.Index(fields=["calendar_revision"], name="ix_rcbr_revision"),
                    models.Index(fields=["created_by"], name="ix_rcbr_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rcbr_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("shift", "start_local"), name="uq_resource_calendar_break_start"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("start_local", models.F("end_local")), _negated=True),
                        name="ck_resource_calendar_break_not_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_resource_calendar_break_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalendarWeekDay",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("iso_weekday", models.SmallIntegerField()),
                (
                    "calendar_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarrevision",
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
                    "shift",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calendarshift",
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
                "db_table": "resource_calendar_week_day",
                "indexes": [
                    models.Index(fields=["shift"], name="ix_rcwd_shift"),
                    models.Index(fields=["created_by"], name="ix_rcwd_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rcwd_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("calendar_revision", "iso_weekday", "shift"),
                        name="uq_resource_calendar_week_day",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("iso_weekday__gte", 1), ("iso_weekday__lte", 7)),
                        name="ck_resource_calendar_week_day_iso",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_resource_calendar_week_day_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="PlanningProgram",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("SEASON", "Season"),
                            ("MONTH", "Month"),
                            ("WEEK", "Week"),
                            ("CAMPAIGN", "Campaign"),
                        ],
                        max_length=8,
                    ),
                ),
                ("code", models.CharField(max_length=16)),
                ("title_fa", models.CharField(max_length=200)),
                ("period_start", models.DateField()),
                ("period_end", models.DateField()),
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
                    "parent_program",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.planningprogram",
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
                "db_table": "planning_program",
                "indexes": [
                    models.Index(fields=["parent_program"], name="ix_pprg_parent"),
                    models.Index(fields=["kind", "period_start"], name="ix_pprg_kind_period"),
                    models.Index(fields=["created_by"], name="ix_pprg_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pprg_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_planning_program_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^PG-[0-9]{4}-[0-9]{1,4}$")),
                        name="ck_planning_program_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_planning_program_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["SEASON", "MONTH", "WEEK", "CAMPAIGN"])),
                        name="ck_planning_program_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("period_start__lte", models.F("period_end"))),
                        name="ck_planning_program_period",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("parent_program", models.F("id")), _negated=True),
                        name="ck_planning_program_not_own_parent",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_program_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ProgramVersion",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("version_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded"),
                            ("CLOSED", "Closed (period ended)"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                (
                    "based_on_version",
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
                    "program",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.planningprogram",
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
                "db_table": "planning_program_version",
                "indexes": [
                    models.Index(fields=["based_on_version"], name="ix_ppv_based_on"),
                    models.Index(fields=["submitted_by"], name="ix_ppv_submitted_by"),
                    models.Index(fields=["decided_by"], name="ix_ppv_decided_by"),
                    models.Index(fields=["created_by"], name="ix_ppv_created_by"),
                    models.Index(fields=["updated_by"], name="ix_ppv_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("program", "version_no"), name="uq_planning_program_version_no"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "APPROVED")),
                        fields=("program",),
                        name="uq_planning_program_version_one_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("version_no__gte", 1)), name="ck_planning_program_version_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED", "CLOSED"],
                            )
                        ),
                        name="ck_planning_program_version_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("based_on_version", models.F("id")), _negated=True),
                        name="ck_planning_program_version_not_own_base",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("version_no", 1),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("change_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_program_version_change_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status", "DRAFT"),
                            models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_planning_program_version_submitted_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "SUPERSEDED", "CLOSED"]),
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
                        name="ck_planning_program_version_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_program_version_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_program_version_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CapacityScenario",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("WHAT_IF", "What-if (never committed)"),
                            ("WHAT_IF_UNVERIFIED", "What-if with planning estimates (never committed)"),
                            ("COMMIT_CANDIDATE", "Commit candidate"),
                            ("REPAIR", "Repair of the committed schedule"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("DRAFT", "Draft"), ("ARCHIVED", "Archived")],
                        db_default="DRAFT",
                        max_length=8,
                    ),
                ),
                ("horizon_from", models.DateTimeField()),
                ("horizon_to", models.DateTimeField()),
                (
                    "repair_trigger_kind",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("DOWNTIME", "Downtime"),
                            ("ABSENCE", "Absence"),
                            ("CALENDAR_CHANGE", "Calendar change"),
                            ("MANUAL", "Manual"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                ("repair_trigger_ref", models.UUIDField(blank=True, null=True)),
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
            ],
            options={
                "db_table": "planning_capacity_scenario",
                "indexes": [
                    models.Index(fields=["kind", "status"], name="ix_pscn_kind"),
                    models.Index(fields=["program_version"], name="ix_pscn_program_version"),
                    models.Index(fields=["created_by"], name="ix_pscn_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pscn_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_planning_capacity_scenario_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_-]{1,31}$")),
                        name="ck_planning_capacity_scenario_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_planning_capacity_scenario_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("kind__in", ["WHAT_IF", "WHAT_IF_UNVERIFIED", "COMMIT_CANDIDATE", "REPAIR"])
                        ),
                        name="ck_planning_capacity_scenario_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["DRAFT", "ARCHIVED"])),
                        name="ck_planning_capacity_scenario_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("horizon_from__lt", models.F("horizon_to"))),
                        name="ck_planning_capacity_scenario_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("repair_trigger_kind__isnull", True),
                            ("repair_trigger_kind__in", ["DOWNTIME", "ABSENCE", "CALENDAR_CHANGE", "MANUAL"]),
                            _connector="OR",
                        ),
                        name="ck_planning_capacity_scenario_repair_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_capacity_scenario_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LineInstance",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("INACTIVE", "Inactive")],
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
                    "org_unit",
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
                    "calendar",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourcecalendar",
                    ),
                ),
            ],
            options={
                "db_table": "resource_line",
                "indexes": [
                    models.Index(fields=["calendar"], name="ix_rlin_calendar"),
                    models.Index(fields=["org_unit"], name="ix_rlin_org_unit"),
                    models.Index(fields=["created_by"], name="ix_rlin_created_by"),
                    models.Index(fields=["updated_by"], name="ix_rlin_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_resource_line_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_-]{1,31}$")),
                        name="ck_resource_line_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_resource_line_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "INACTIVE"])),
                        name="ck_resource_line_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_resource_line_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LineProductType",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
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
                    "line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
                    ),
                ),
                (
                    "product_class",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productclass",
                    ),
                ),
            ],
            options={
                "db_table": "resource_line_product_type",
                "indexes": [
                    models.Index(fields=["product_class"], name="ix_rlpt_product_class"),
                    models.Index(fields=["created_by"], name="ix_rlpt_created_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("line", "product_class"), name="uq_resource_line_product_type"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="Machine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("title_fa", models.CharField(max_length=200)),
                ("shared", models.BooleanField(db_default=False)),
                ("slots_proposed", models.SmallIntegerField(blank=True, null=True)),
                ("slots_approved", models.SmallIntegerField(blank=True, null=True)),
                ("slots_approved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("IN_SERVICE", "In service"),
                            ("DOWN", "Down (an OPEN downtime covers now)"),
                            ("RETIRED", "Retired"),
                        ],
                        db_default="IN_SERVICE",
                        max_length=10,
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
                    "home_line",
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
                    "resource_class",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourceclass",
                    ),
                ),
                (
                    "slots_approved_by",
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
                    "slots_proposed_by",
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
                "db_table": "maintenance_machine",
                "indexes": [
                    models.Index(fields=["resource_class"], name="ix_mmac_class"),
                    models.Index(fields=["home_line"], name="ix_mmac_home_line"),
                    models.Index(fields=["slots_proposed_by"], name="ix_mmac_slots_proposed_by"),
                    models.Index(fields=["slots_approved_by"], name="ix_mmac_slots_approved_by"),
                    models.Index(fields=["created_by"], name="ix_mmac_created_by"),
                    models.Index(fields=["updated_by"], name="ix_mmac_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_maintenance_machine_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_-]{1,31}$")),
                        name="ck_maintenance_machine_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_maintenance_machine_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["IN_SERVICE", "DOWN", "RETIRED"])),
                        name="ck_maintenance_machine_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("slots_proposed__isnull", True), ("slots_proposed_by__isnull", True)),
                            models.Q(("slots_proposed__gte", 1), ("slots_proposed_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_maintenance_machine_slots_proposed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("slots_approved__isnull", True),
                                ("slots_approved_at__isnull", True),
                                ("slots_approved_by__isnull", True),
                            ),
                            models.Q(
                                ("slots_approved__gte", 1),
                                ("slots_approved_at__isnull", False),
                                ("slots_approved_by__isnull", False),
                                ("slots_proposed_by__isnull", False),
                                models.Q(("slots_approved_by", models.F("slots_proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_maintenance_machine_slots_approved_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_maintenance_machine_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Downtime",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("PLANNED_SERVICE", "Planned service"),
                            ("BREAKDOWN", "Breakdown"),
                            ("CLEANING", "Cleaning"),
                            ("RESERVED", "Reserved capacity"),
                        ],
                        max_length=16,
                    ),
                ),
                ("reason_text", models.CharField(max_length=500)),
                ("reported_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("start_at", models.DateTimeField()),
                ("estimated_recovery_at", models.DateTimeField(blank=True, null=True)),
                ("actual_recovery_at", models.DateTimeField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "Open"),
                            ("RELEASED", "Released to production"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="OPEN",
                        max_length=10,
                    ),
                ),
                ("cancel_reason", models.CharField(blank=True, db_default="", max_length=500)),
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
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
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
                    "machine",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.machine",
                    ),
                ),
            ],
            options={
                "db_table": "maintenance_downtime",
                "indexes": [
                    models.Index(fields=["machine", "start_at"], name="ix_mdwn_machine"),
                    models.Index(fields=["status", "start_at"], name="ix_mdwn_status"),
                    models.Index(fields=["recorded_by"], name="ix_mdwn_recorded_by"),
                    models.Index(fields=["released_by"], name="ix_mdwn_released_by"),
                    models.Index(fields=["created_by"], name="ix_mdwn_created_by"),
                    models.Index(fields=["updated_by"], name="ix_mdwn_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("kind__in", ["PLANNED_SERVICE", "BREAKDOWN", "CLEANING", "RESERVED"])
                        ),
                        name="ck_maintenance_downtime_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "RELEASED", "CANCELLED"])),
                        name="ck_maintenance_downtime_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason_text"), 3
                            )
                        ),
                        name="ck_maintenance_downtime_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("estimated_recovery_at__isnull", True),
                            ("estimated_recovery_at__gt", models.F("start_at")),
                            _connector="OR",
                        ),
                        name="ck_maintenance_downtime_estimate_after_start",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("actual_recovery_at__isnull", True),
                            ("actual_recovery_at__gte", models.F("start_at")),
                            _connector="OR",
                        ),
                        name="ck_maintenance_downtime_recovery_after_start",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "RELEASED"),
                                ("actual_recovery_at__isnull", False),
                                ("released_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status", "RELEASED"), _negated=True),
                                ("actual_recovery_at__isnull", True),
                                ("released_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_maintenance_downtime_released_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "CANCELLED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("cancel_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_maintenance_downtime_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_maintenance_downtime_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="PlanningEstimate",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "person_min_per_unit",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True),
                ),
                (
                    "machine_min_per_unit",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True),
                ),
                (
                    "setup_person_min_per_batch",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True),
                ),
                (
                    "setup_machine_min_per_batch",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True),
                ),
                (
                    "wait_calendar_min",
                    models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True),
                ),
                (
                    "confidence",
                    models.CharField(
                        choices=[("LOW", "Low"), ("MEDIUM", "Medium"), ("HIGH", "High")], max_length=8
                    ),
                ),
                ("basis_text", models.CharField(max_length=1000)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved (scenario only)"),
                            ("REJECTED", "Rejected"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
                    ),
                ),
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
                    "opc_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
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
                    "scenario",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.capacityscenario",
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
                "db_table": "planning_estimate",
                "indexes": [
                    models.Index(fields=["opc_operation"], name="ix_pest_operation"),
                    models.Index(fields=["style_revision"], name="ix_pest_style_rev"),
                    models.Index(fields=["proposed_by"], name="ix_pest_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_pest_decided_by"),
                    models.Index(fields=["created_by"], name="ix_pest_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pest_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("scenario", "opc_operation", "style_revision"),
                        name="uq_planning_estimate_scope",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("person_min_per_unit__isnull", True),
                                ("person_min_per_unit__gte", 0),
                                _connector="OR",
                            ),
                            models.Q(
                                ("machine_min_per_unit__isnull", True),
                                ("machine_min_per_unit__gte", 0),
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
                        name="ck_planning_estimate_durations",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("confidence__in", ["LOW", "MEDIUM", "HIGH"])),
                        name="ck_planning_estimate_confidence",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "REJECTED"])),
                        name="ck_planning_estimate_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("basis_text"), 3
                            )
                        ),
                        name="ck_planning_estimate_basis",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED"]), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("proposed_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_estimate_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_estimate_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_estimate_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ForecastLine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("quantity", models.DecimalField(decimal_places=6, max_digits=18)),
                ("period_start", models.DateField()),
                ("period_end", models.DateField()),
                ("note", models.CharField(blank=True, db_default="", max_length=500)),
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
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customer",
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
                    "uom",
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
                    "program_version",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.programversion",
                    ),
                ),
            ],
            options={
                "db_table": "planning_forecast_line",
                "indexes": [
                    models.Index(
                        fields=["program_version", "product", "period_start"], name="ix_pfl_version"
                    ),
                    models.Index(fields=["customer"], name="ix_pfl_customer"),
                    models.Index(fields=["product"], name="ix_pfl_product"),
                    models.Index(fields=["style"], name="ix_pfl_style"),
                    models.Index(fields=["uom"], name="ix_pfl_uom"),
                    models.Index(fields=["created_by"], name="ix_pfl_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pfl_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gt", 0)), name="ck_planning_forecast_line_quantity_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("uom__in", ["PIECE", "PAIR"])),
                        name="ck_planning_forecast_line_uom",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("period_start__lte", models.F("period_end"))),
                        name="ck_planning_forecast_line_period",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_forecast_line_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ForecastConsumption",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("consumed_qty", models.DecimalField(decimal_places=6, max_digits=18)),
                ("rule_version", models.CharField(max_length=32)),
                ("preview_hash", models.CharField(max_length=64)),
                ("consumed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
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
                    "order_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customerorderline",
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
                    "uom",
                    models.ForeignKey(
                        db_column="uom_code",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                (
                    "forecast_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.forecastline",
                    ),
                ),
                (
                    "program_version",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.programversion",
                    ),
                ),
            ],
            options={
                "db_table": "planning_forecast_consumption",
                "indexes": [
                    models.Index(fields=["forecast_line"], name="ix_pfc_forecast_line"),
                    models.Index(fields=["order_line"], name="ix_pfc_order_line"),
                    models.Index(fields=["serial"], name="ix_pfc_serial"),
                    models.Index(fields=["uom"], name="ix_pfc_uom"),
                    models.Index(fields=["created_by"], name="ix_pfc_created_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("program_version", "order_line"), name="uq_planning_forecast_consumption_once"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("consumed_qty__gt", 0)),
                        name="ck_planning_forecast_consumption_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("uom__in", ["PIECE", "PAIR"])),
                        name="ck_planning_forecast_consumption_uom",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("rule_version", ""), _negated=True),
                            ("rule_version", django.db.models.functions.text.Trim("rule_version")),
                        ),
                        name="ck_planning_forecast_consumption_rule",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("preview_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_planning_forecast_consumption_hash",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ScenarioRun",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "scenario_kind",
                    models.CharField(
                        choices=[
                            ("WHAT_IF", "What-if (never committed)"),
                            ("WHAT_IF_UNVERIFIED", "What-if with planning estimates (never committed)"),
                            ("COMMIT_CANDIDATE", "Commit candidate"),
                            ("REPAIR", "Repair of the committed schedule"),
                        ],
                        max_length=20,
                    ),
                ),
                ("idempotency_key", models.UUIDField()),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("QUEUED", "Queued"),
                            ("RUNNING", "Running"),
                            ("CANCEL_REQUESTED", "Cancel requested"),
                            ("CANCELLED", "Cancelled"),
                            ("SUCCEEDED", "Succeeded"),
                            ("FAILED", "Failed"),
                        ],
                        db_default="QUEUED",
                        max_length=16,
                    ),
                ),
                (
                    "solver_status",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("OPTIMAL", "Optimal (proven)"),
                            ("FEASIBLE", "Feasible (gap shown)"),
                            ("INFEASIBLE", "Infeasible"),
                            ("UNKNOWN", "Unknown (no solution within the limit)"),
                            ("MODEL_INVALID", "Model invalid"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                (
                    "stop_reason",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("COMPLETED", "Completed"),
                            ("TIME_LIMIT", "Time limit reached"),
                            ("CANCELLED", "Cancelled"),
                            ("ERROR", "Error"),
                        ],
                        max_length=12,
                        null=True,
                    ),
                ),
                (
                    "objective_value",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                ("best_bound", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("relative_gap", models.DecimalField(blank=True, decimal_places=8, max_digits=12, null=True)),
                ("time_limit_seconds", models.IntegerField()),
                ("input_hash", models.CharField(max_length=64)),
                ("input_snapshot", models.JSONField()),
                ("rule_set_version", models.CharField(max_length=32)),
                (
                    "rule_set_status",
                    models.CharField(
                        choices=[
                            ("APPROVED", "Owner-approved rule set"),
                            ("TECHNICAL_DEFAULT", "Technical default (never committable, DEC-088)"),
                        ],
                        max_length=20,
                    ),
                ),
                ("calendar_revision_ids", models.JSONField(default=list)),
                (
                    "approval_status",
                    models.CharField(
                        choices=[("NONE", "Not decided"), ("APPROVED", "Approved"), ("REJECTED", "Rejected")],
                        db_default="NONE",
                        max_length=8,
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("firm_commit_eligible", models.BooleanField(db_default=False)),
                ("firm_commit_blockers", models.JSONField(default=list)),
                ("error_code", models.CharField(blank=True, db_default="", max_length=64)),
                ("queued_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_requested_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.CharField(blank=True, db_default="", max_length=500)),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "cancel_requested_by",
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
                    "scenario",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.capacityscenario",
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
                "db_table": "planning_scenario_run",
                "indexes": [
                    models.Index(fields=["scenario", "queued_at"], name="ix_prun_scenario"),
                    models.Index(fields=["state"], name="ix_prun_state"),
                    models.Index(fields=["job_run"], name="ix_prun_job_run"),
                    models.Index(fields=["decided_by"], name="ix_prun_decided_by"),
                    models.Index(fields=["cancel_requested_by"], name="ix_prun_cancel_by"),
                    models.Index(fields=["created_by"], name="ix_prun_created_by"),
                    models.Index(fields=["updated_by"], name="ix_prun_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("idempotency_key",), name="uq_planning_scenario_run_key"),
                    models.UniqueConstraint(
                        condition=models.Q(("state__in", ["QUEUED", "RUNNING", "CANCEL_REQUESTED"])),
                        fields=("scenario",),
                        name="uq_planning_scenario_run_one_active",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "scenario_kind__in",
                                ["WHAT_IF", "WHAT_IF_UNVERIFIED", "COMMIT_CANDIDATE", "REPAIR"],
                            )
                        ),
                        name="ck_planning_scenario_run_scenario_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                ["QUEUED", "RUNNING", "CANCEL_REQUESTED", "CANCELLED", "SUCCEEDED", "FAILED"],
                            )
                        ),
                        name="ck_planning_scenario_run_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("solver_status__isnull", True),
                            (
                                "solver_status__in",
                                ["OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN", "MODEL_INVALID"],
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_solver_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("stop_reason__isnull", True),
                            ("stop_reason__in", ["COMPLETED", "TIME_LIMIT", "CANCELLED", "ERROR"]),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_stop_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("rule_set_status__in", ["APPROVED", "TECHNICAL_DEFAULT"])),
                        name="ck_planning_scenario_run_rule_set_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("approval_status__in", ["NONE", "APPROVED", "REJECTED"])),
                        name="ck_planning_scenario_run_approval_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("time_limit_seconds__gt", 0)),
                        name="ck_planning_scenario_run_time_limit",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("input_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_planning_scenario_run_hash",
                    ),
                    models.CheckConstraint(
                        condition=django.db.models.lookups.Exact(
                            models.Func(
                                models.F("input_snapshot"),
                                function="jsonb_typeof",
                                output_field=models.CharField(),
                            ),
                            models.Value("object"),
                        ),
                        name="ck_planning_scenario_run_snapshot",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("rule_set_version", ""), _negated=True),
                            ("rule_set_version", django.db.models.functions.text.Trim("rule_set_version")),
                        ),
                        name="ck_planning_scenario_run_rule_set",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("calendar_revision_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_planning_scenario_run_calendars",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("firm_commit_blockers"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_planning_scenario_run_blockers",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("relative_gap__isnull", True), ("relative_gap__gte", 0), _connector="OR"
                        ),
                        name="ck_planning_scenario_run_gap",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("error_code", ""),
                            ("error_code__regex", "^[A-Z][A-Z0-9_]{2,63}$"),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_error_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("solver_status", "OPTIMAL"), _negated=True),
                            ("stop_reason", "COMPLETED"),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_optimal_completed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("solver_status", "FEASIBLE"), ("stop_reason", "TIME_LIMIT"), _negated=True
                            ),
                            ("relative_gap__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_time_limit_gap",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state__in", ["QUEUED", "RUNNING", "CANCEL_REQUESTED"]), _negated=True),
                            models.Q(
                                ("finished_at__isnull", True),
                                ("solver_status__isnull", True),
                                ("stop_reason__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_active_no_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "SUCCEEDED"), _negated=True),
                            models.Q(
                                ("finished_at__isnull", False),
                                ("solver_status__isnull", False),
                                ("started_at__isnull", False),
                                ("stop_reason__in", ["COMPLETED", "TIME_LIMIT"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_succeeded_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "CANCELLED"), _negated=True),
                            models.Q(("finished_at__isnull", False), ("stop_reason", "CANCELLED")),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_cancelled_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "FAILED"), _negated=True),
                            models.Q(
                                ("finished_at__isnull", False),
                                ("stop_reason", "ERROR"),
                                models.Q(("error_code", ""), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_failed_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state__in", ["CANCEL_REQUESTED", "CANCELLED"]), _negated=True),
                            models.Q(
                                ("cancel_requested_at__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("approval_status", "APPROVED"), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("solver_status__in", ["OPTIMAL", "FEASIBLE"]),
                                ("state", "SUCCEEDED"),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_approved_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("approval_status", "REJECTED"), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("decision_reason"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("approval_status", "NONE"), _negated=True),
                            models.Q(("decided_at__isnull", True), ("decided_by__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_undecided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("firm_commit_eligible", False),
                            models.Q(
                                ("firm_commit_blockers", []),
                                ("rule_set_status", "APPROVED"),
                                ("scenario_kind__in", ["COMMIT_CANDIDATE", "REPAIR"]),
                                ("solver_status__in", ["OPTIMAL", "FEASIBLE"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_scenario_run_firm_eligible",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_scenario_run_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ResourceTransfer",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("start_at", models.DateTimeField()),
                ("end_at", models.DateTimeField()),
                ("reason", models.CharField(max_length=500)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved (affects only its scenario)"),
                            ("REJECTED", "Rejected"),
                            ("REMOVED", "Removed"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
                    ),
                ),
                ("donor_effect", models.JSONField(blank=True, null=True)),
                ("receiver_effect", models.JSONField(blank=True, null=True)),
                ("net_effect", models.JSONField(blank=True, null=True)),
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
                    "from_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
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
                    "scenario",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.capacityscenario",
                    ),
                ),
                (
                    "to_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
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
                    "computed_by_run",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scenariorun",
                    ),
                ),
            ],
            options={
                "db_table": "planning_resource_transfer",
                "indexes": [
                    models.Index(fields=["scenario", "status"], name="ix_ptr_scenario"),
                    models.Index(fields=["from_line"], name="ix_ptr_from_line"),
                    models.Index(fields=["to_line"], name="ix_ptr_to_line"),
                    models.Index(fields=["computed_by_run"], name="ix_ptr_run"),
                    models.Index(fields=["proposed_by"], name="ix_ptr_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_ptr_decided_by"),
                    models.Index(fields=["created_by"], name="ix_ptr_created_by"),
                    models.Index(fields=["updated_by"], name="ix_ptr_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("from_line", models.F("to_line")), _negated=True),
                        name="ck_planning_resource_transfer_lines",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("start_at__lt", models.F("end_at"))),
                        name="ck_planning_resource_transfer_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_planning_resource_transfer_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "APPROVED", "REJECTED", "REMOVED"])),
                        name="ck_planning_resource_transfer_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED"]), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("proposed_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_resource_transfer_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "APPROVED"), _negated=True),
                            models.Q(
                                ("computed_by_run__isnull", False),
                                ("donor_effect__isnull", False),
                                ("net_effect__isnull", False),
                                ("receiver_effect__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_resource_transfer_effects",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_resource_transfer_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_resource_transfer_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ResourceTransferMachine",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "machine",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.machine",
                    ),
                ),
                (
                    "transfer",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourcetransfer",
                    ),
                ),
            ],
            options={
                "db_table": "planning_resource_transfer_machine",
                "indexes": [models.Index(fields=["machine"], name="ix_ptrx_machine")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("transfer", "machine"), name="uq_planning_resource_transfer_machine"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ScenarioOrderLine",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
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
                    "order_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customerorderline",
                    ),
                ),
                (
                    "scenario",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.capacityscenario",
                    ),
                ),
            ],
            options={
                "db_table": "planning_scenario_order_line",
                "indexes": [
                    models.Index(fields=["order_line"], name="ix_psol_order_line"),
                    models.Index(fields=["created_by"], name="ix_psol_created_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("scenario", "order_line"), name="uq_planning_scenario_order_line"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ResourceAllocation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "resource_kind",
                    models.CharField(
                        choices=[
                            ("PERSON", "Person (roster entry)"),
                            ("MACHINE", "Machine (slot)"),
                            ("TOOL", "Tool copy"),
                            ("RACK", "Rack place"),
                        ],
                        max_length=8,
                    ),
                ),
                ("resource_id", models.UUIDField()),
                ("slot_no", models.SmallIntegerField(db_default=1)),
                ("start_at", models.DateTimeField()),
                ("end_at", models.DateTimeField()),
                ("person_min", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                ("machine_min", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                (
                    "time_source",
                    models.CharField(
                        choices=[
                            ("PUBLISHED_STANDARD", "Published standard"),
                            ("PLANNING_ESTIMATE", "Planning estimate (WHAT_IF_UNVERIFIED only)"),
                        ],
                        max_length=20,
                    ),
                ),
                ("fast_track", models.BooleanField(db_default=False)),
                (
                    "line",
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
                    "opc_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "order_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customerorderline",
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
                    "run",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scenariorun",
                    ),
                ),
            ],
            options={
                "db_table": "planning_resource_allocation",
                "indexes": [
                    models.Index(fields=["run", "serial"], name="ix_palc_run"),
                    models.Index(fields=["order_line"], name="ix_palc_order_line"),
                    models.Index(fields=["serial"], name="ix_palc_serial"),
                    models.Index(fields=["opc_operation"], name="ix_palc_operation"),
                    models.Index(fields=["line"], name="ix_palc_line"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("resource_kind__in", ["PERSON", "MACHINE", "TOOL", "RACK"])),
                        name="ck_planning_resource_allocation_resource_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("slot_no__gte", 1)), name="ck_planning_resource_allocation_slot"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("resource_kind", "PERSON"), _negated=True),
                            ("slot_no", 1),
                            _connector="OR",
                        ),
                        name="ck_planning_resource_allocation_person_one_slot",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("start_at__lt", models.F("end_at"))),
                        name="ck_planning_resource_allocation_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("person_min__isnull", True), ("person_min__gte", 0), _connector="OR"),
                            models.Q(("machine_min__isnull", True), ("machine_min__gte", 0), _connector="OR"),
                        ),
                        name="ck_planning_resource_allocation_minutes",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("time_source__in", ["PUBLISHED_STANDARD", "PLANNING_ESTIMATE"])),
                        name="ck_planning_resource_allocation_time_source",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FastTrackRequest",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("reason", models.CharField(max_length=500)),
                ("valid_until", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("REQUESTED", "Requested"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("WITHDRAWN", "Withdrawn"),
                            ("EXPIRED", "Expired"),
                        ],
                        db_default="REQUESTED",
                        max_length=10,
                    ),
                ),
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
                    "order_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customerorderline",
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
                    "donor_impact_run",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scenariorun",
                    ),
                ),
            ],
            options={
                "db_table": "planning_fasttrack_request",
                "indexes": [
                    models.Index(fields=["serial", "status"], name="ix_pftr_serial"),
                    models.Index(fields=["order_line"], name="ix_pftr_order_line"),
                    models.Index(fields=["donor_impact_run"], name="ix_pftr_impact_run"),
                    models.Index(fields=["requested_by"], name="ix_pftr_requested_by"),
                    models.Index(fields=["decided_by"], name="ix_pftr_decided_by"),
                    models.Index(fields=["created_by"], name="ix_pftr_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pftr_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status__in", ["REQUESTED", "APPROVED"])),
                        fields=("serial",),
                        name="uq_planning_fasttrack_request_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_planning_fasttrack_request_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["REQUESTED", "APPROVED", "REJECTED", "WITHDRAWN", "EXPIRED"])
                        ),
                        name="ck_planning_fasttrack_request_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "REJECTED", "EXPIRED"]), _negated=True),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("requested_by__isnull", False),
                                models.Q(("decided_by", models.F("requested_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_fasttrack_request_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["APPROVED", "EXPIRED"]), _negated=True),
                            ("donor_impact_run__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_planning_fasttrack_request_impact_run",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["REJECTED", "WITHDRAWN"]), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_fasttrack_request_closed_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_fasttrack_request_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ConstraintViolation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=64)),
                (
                    "severity",
                    models.CharField(
                        choices=[("HARD", "Hard"), ("SOFT", "Soft"), ("WARNING", "Warning")], max_length=8
                    ),
                ),
                ("ref_kind", models.CharField(blank=True, max_length=64, null=True)),
                ("ref_id", models.CharField(blank=True, max_length=64, null=True)),
                ("message_fa", models.CharField(max_length=500)),
                ("owner_module", models.CharField(blank=True, max_length=32, null=True)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "run",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scenariorun",
                    ),
                ),
            ],
            options={
                "db_table": "planning_constraint_violation",
                "indexes": [models.Index(fields=["run", "severity"], name="ix_pcv_run")],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_]{2,63}$")),
                        name="ck_planning_constraint_violation_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("severity__in", ["HARD", "SOFT", "WARNING"])),
                        name="ck_planning_constraint_violation_severity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("message_fa", ""), _negated=True),
                            ("message_fa", django.db.models.functions.text.Trim("message_fa")),
                        ),
                        name="ck_planning_constraint_violation_message",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("owner_module__isnull", True),
                            ("owner_module__regex", "^[a-z][a-z0-9_]{1,31}$"),
                            _connector="OR",
                        ),
                        name="ck_planning_constraint_violation_owner",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ScheduleVersion",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("version_no", models.IntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[("COMMITTED", "Committed"), ("SUPERSEDED", "Superseded")],
                        db_default="COMMITTED",
                        max_length=10,
                    ),
                ),
                (
                    "solver_status",
                    models.CharField(
                        choices=[
                            ("OPTIMAL", "Optimal (proven)"),
                            ("FEASIBLE", "Feasible (gap shown)"),
                            ("INFEASIBLE", "Infeasible"),
                            ("UNKNOWN", "Unknown (no solution within the limit)"),
                            ("MODEL_INVALID", "Model invalid"),
                        ],
                        max_length=16,
                    ),
                ),
                ("relative_gap", models.DecimalField(blank=True, decimal_places=8, max_digits=12, null=True)),
                ("horizon_from", models.DateTimeField()),
                ("horizon_to", models.DateTimeField()),
                ("input_hash", models.CharField(max_length=64)),
                ("unverified_constraints", models.JSONField(default=list)),
                ("committed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("sealed", models.BooleanField(db_default=False)),
                ("superseded_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "approved_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "committed_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "source_run",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scenariorun",
                    ),
                ),
            ],
            options={
                "db_table": "planning_schedule_version",
                "indexes": [
                    models.Index(fields=["approved_by"], name="ix_psv_approved_by"),
                    models.Index(fields=["committed_by"], name="ix_psv_committed_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("version_no",), name="uq_planning_schedule_version_no"),
                    models.UniqueConstraint(fields=("source_run",), name="uq_planning_schedule_version_run"),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "COMMITTED")),
                        fields=("status",),
                        name="uq_planning_schedule_version_one_committed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("version_no__gte", 1)), name="ck_planning_schedule_version_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["COMMITTED", "SUPERSEDED"])),
                        name="ck_planning_schedule_version_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("solver_status__in", ["OPTIMAL", "FEASIBLE"])),
                        name="ck_planning_schedule_version_solver_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("horizon_from__lt", models.F("horizon_to"))),
                        name="ck_planning_schedule_version_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("input_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_planning_schedule_version_hash",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("unverified_constraints"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_planning_schedule_version_unverified_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "unverified_constraints__contained_by",
                                ["MATERIAL", "QUALITY_HOLD", "WIP_PROGRESS", "TOOL_PROMISE"],
                            )
                        ),
                        name="ck_planning_schedule_version_unverified_known",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "COMMITTED"), ("superseded_at__isnull", True)),
                            models.Q(
                                ("status", "SUPERSEDED"), ("sealed", True), ("superseded_at__isnull", False)
                            ),
                            _connector="OR",
                        ),
                        name="ck_planning_schedule_version_superseded",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_schedule_version_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="OperationInstance",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("quantity", models.DecimalField(decimal_places=6, max_digits=18)),
                ("start_at", models.DateTimeField()),
                ("end_at", models.DateTimeField()),
                ("frozen", models.BooleanField(db_default=False)),
                (
                    "priority_mode",
                    models.CharField(
                        choices=[("NORMAL", "Normal"), ("FAST_TRACK", "FastTrack")],
                        db_default="NORMAL",
                        max_length=10,
                    ),
                ),
                (
                    "line",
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
                    "opc_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "order_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customerorderline",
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
                    "time_standard",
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
                    "uom",
                    models.ForeignKey(
                        db_column="uom_code",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                (
                    "schedule_version",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scheduleversion",
                    ),
                ),
            ],
            options={
                "db_table": "planning_operation_instance",
                "indexes": [
                    models.Index(fields=["order_line"], name="ix_popi_order_line"),
                    models.Index(fields=["serial"], name="ix_popi_serial"),
                    models.Index(fields=["opc_operation"], name="ix_popi_operation"),
                    models.Index(fields=["uom"], name="ix_popi_uom"),
                    models.Index(fields=["time_standard"], name="ix_popi_standard"),
                    models.Index(fields=["line"], name="ix_popi_line"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("schedule_version", "serial", "opc_operation"),
                        name="uq_planning_operation_instance_op",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gt", 0)), name="ck_planning_operation_instance_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("uom__in", ["PIECE", "PAIR"])),
                        name="ck_planning_operation_instance_uom",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("start_at__lt", models.F("end_at"))),
                        name="ck_planning_operation_instance_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("priority_mode__in", ["NORMAL", "FAST_TRACK"])),
                        name="ck_planning_operation_instance_priority_mode",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CommittedAllocation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "resource_kind",
                    models.CharField(
                        choices=[
                            ("PERSON", "Person (roster entry)"),
                            ("MACHINE", "Machine (slot)"),
                            ("TOOL", "Tool copy"),
                            ("RACK", "Rack place"),
                        ],
                        max_length=8,
                    ),
                ),
                ("resource_id", models.UUIDField()),
                ("slot_no", models.SmallIntegerField(db_default=1)),
                ("start_at", models.DateTimeField()),
                ("end_at", models.DateTimeField()),
                ("person_min", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                ("machine_min", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                (
                    "line",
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
                    "operation_instance",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.operationinstance",
                    ),
                ),
                (
                    "schedule_version",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scheduleversion",
                    ),
                ),
            ],
            options={
                "db_table": "planning_committed_allocation",
                "indexes": [
                    models.Index(fields=["operation_instance"], name="ix_pcal_instance"),
                    models.Index(
                        fields=["resource_kind", "resource_id", "start_at"], name="ix_pcal_resource"
                    ),
                    models.Index(fields=["line"], name="ix_pcal_line"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("resource_kind__in", ["PERSON", "MACHINE", "TOOL", "RACK"])),
                        name="ck_planning_committed_allocation_resource_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("slot_no__gte", 1)), name="ck_planning_committed_allocation_slot"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("resource_kind", "PERSON"), _negated=True),
                            ("slot_no", 1),
                            _connector="OR",
                        ),
                        name="ck_planning_committed_allocation_person_one_slot",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("start_at__lt", models.F("end_at"))),
                        name="ck_planning_committed_allocation_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("person_min__isnull", True), ("person_min__gte", 0), _connector="OR"),
                            models.Q(("machine_min__isnull", True), ("machine_min__gte", 0), _connector="OR"),
                        ),
                        name="ck_planning_committed_allocation_minutes",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Commitment",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("version_no", models.IntegerField()),
                ("committed_date", models.DateField()),
                ("requested_due_date", models.DateField(blank=True, null=True)),
                (
                    "firmness",
                    models.CharField(
                        choices=[("FIRM", "Firm"), ("TENTATIVE", "Tentative (never shown as firm)")],
                        max_length=10,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("ON_TRACK", "On track"),
                            ("AT_RISK", "At risk"),
                            ("LATE", "Late"),
                            ("SUPERSEDED", "Superseded"),
                        ],
                        db_default="ON_TRACK",
                        max_length=10,
                    ),
                ),
                ("unverified_constraints", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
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
                    "order_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.customerorderline",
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
                    "schedule_version",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scheduleversion",
                    ),
                ),
            ],
            options={
                "db_table": "planning_commitment",
                "indexes": [
                    models.Index(fields=["order_line"], name="ix_pcmt_order_line"),
                    models.Index(fields=["schedule_version"], name="ix_pcmt_schedule"),
                    models.Index(fields=["created_by"], name="ix_pcmt_created_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("serial", "version_no"), name="uq_planning_commitment_version"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "SUPERSEDED"), _negated=True),
                        fields=("serial",),
                        name="uq_planning_commitment_one_current",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("version_no__gte", 1)), name="ck_planning_commitment_version_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("firmness__in", ["FIRM", "TENTATIVE"])),
                        name="ck_planning_commitment_firmness",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ON_TRACK", "AT_RISK", "LATE", "SUPERSEDED"])),
                        name="ck_planning_commitment_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("unverified_constraints"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_planning_commitment_unverified_array",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "unverified_constraints__contained_by",
                                ["MATERIAL", "QUALITY_HOLD", "WIP_PROGRESS", "TOOL_PROMISE"],
                            )
                        ),
                        name="ck_planning_commitment_unverified_known",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("unverified_constraints__contains", ["MATERIAL", "QUALITY_HOLD", "WIP_PROGRESS"])
                        ),
                        name="ck_planning_commitment_unverified_listed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_planning_commitment_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="WorkforceMember",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("display_label", models.CharField(max_length=64)),
                ("crew_code", models.CharField(blank=True, max_length=16, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("INACTIVE", "Inactive")],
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
                    "home_line",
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
                    "user",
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
                "db_table": "workforce_member",
                "indexes": [
                    models.Index(fields=["home_line", "status"], name="ix_wmem_home_line"),
                    models.Index(fields=["created_by"], name="ix_wmem_created_by"),
                    models.Index(fields=["updated_by"], name="ix_wmem_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("user__isnull", False)),
                        fields=("user",),
                        name="uq_workforce_member_user",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("display_label", ""), _negated=True),
                            ("display_label", django.db.models.functions.text.Trim("display_label")),
                        ),
                        name="ck_workforce_member_label",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("crew_code__isnull", True),
                            ("crew_code__regex", "^[A-Z][A-Z0-9_]{0,15}$"),
                            _connector="OR",
                        ),
                        name="ck_workforce_member_crew",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "INACTIVE"])),
                        name="ck_workforce_member_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_workforce_member_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SkillValidity",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "skill_status",
                    models.CharField(
                        choices=[("TRAINED", "Trained"), ("LEARNER", "Learner (never a TRAINED substitute)")],
                        max_length=8,
                    ),
                ),
                ("valid_from", models.DateField()),
                ("valid_to", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "Proposed"),
                            ("APPROVED", "Approved"),
                            ("REJECTED", "Rejected"),
                            ("REVOKED", "Revoked"),
                            ("EXPIRED", "Expired (valid_to reached)"),
                        ],
                        db_default="PROPOSED",
                        max_length=8,
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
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
                (
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
                    ),
                ),
            ],
            options={
                "db_table": "workforce_skill_validity",
                "indexes": [
                    models.Index(fields=["member", "status"], name="ix_wskl_member"),
                    models.Index(fields=["resource_class"], name="ix_wskl_class"),
                    models.Index(fields=["proposed_by"], name="ix_wskl_proposed_by"),
                    models.Index(fields=["decided_by"], name="ix_wskl_decided_by"),
                    models.Index(fields=["revoked_by"], name="ix_wskl_revoked_by"),
                    models.Index(fields=["created_by"], name="ix_wskl_created_by"),
                    models.Index(fields=["updated_by"], name="ix_wskl_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("skill_status__in", ["TRAINED", "LEARNER"])),
                        name="ck_workforce_skill_validity_skill_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["PROPOSED", "APPROVED", "REJECTED", "REVOKED", "EXPIRED"])
                        ),
                        name="ck_workforce_skill_validity_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("valid_to__isnull", True),
                            ("valid_from__lt", models.F("valid_to")),
                            _connector="OR",
                        ),
                        name="ck_workforce_skill_validity_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["APPROVED", "REJECTED", "REVOKED", "EXPIRED"]), _negated=True
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("proposed_by__isnull", False),
                                models.Q(("decided_by", models.F("proposed_by")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_workforce_skill_validity_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_workforce_skill_validity_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "REVOKED"),
                                ("revoked_at__isnull", False),
                                ("revoked_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status", "REVOKED"), _negated=True),
                                ("revoked_at__isnull", True),
                                ("revoked_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_workforce_skill_validity_revoked_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_workforce_skill_validity_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ShiftAssignment",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("crew_code", models.CharField(blank=True, max_length=16, null=True)),
                ("valid_from", models.DateField()),
                ("valid_to", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("ENDED", "Ended")], db_default="ACTIVE", max_length=8
                    ),
                ),
                (
                    "calendar",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourcecalendar",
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
                    "line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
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
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
                    ),
                ),
            ],
            options={
                "db_table": "workforce_shift_assignment",
                "indexes": [
                    models.Index(fields=["member", "valid_from"], name="ix_wsha_member"),
                    models.Index(fields=["line", "status"], name="ix_wsha_line"),
                    models.Index(fields=["calendar"], name="ix_wsha_calendar"),
                    models.Index(fields=["created_by"], name="ix_wsha_created_by"),
                    models.Index(fields=["updated_by"], name="ix_wsha_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("valid_to__isnull", True),
                            ("valid_from__lt", models.F("valid_to")),
                            _connector="OR",
                        ),
                        name="ck_workforce_shift_assignment_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("crew_code__isnull", True),
                            ("crew_code__regex", "^[A-Z][A-Z0-9_]{0,15}$"),
                            _connector="OR",
                        ),
                        name="ck_workforce_shift_assignment_crew",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "ENDED"])),
                        name="ck_workforce_shift_assignment_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "ENDED"), _negated=True),
                            ("valid_to__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_workforce_shift_assignment_ended_has_end",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_workforce_shift_assignment_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ResourceTransferMember",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "transfer",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.resourcetransfer",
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
            ],
            options={
                "db_table": "planning_resource_transfer_member",
                "indexes": [models.Index(fields=["member"], name="ix_ptrm_member")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("transfer", "member"), name="uq_planning_resource_transfer_member"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="PlannedAbsence",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("start_at", models.DateTimeField()),
                ("end_at", models.DateTimeField()),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("PLANNED_LEAVE", "Planned leave"),
                            ("TRAINING", "Training"),
                            ("OTHER", "Other"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("RECORDED", "Recorded"), ("CANCELLED", "Cancelled")],
                        db_default="RECORDED",
                        max_length=10,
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
                    "member",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workforcemember",
                    ),
                ),
            ],
            options={
                "db_table": "workforce_planned_absence",
                "indexes": [
                    models.Index(fields=["member", "start_at"], name="ix_wabs_member"),
                    models.Index(fields=["created_by"], name="ix_wabs_created_by"),
                    models.Index(fields=["updated_by"], name="ix_wabs_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("start_at__lt", models.F("end_at"))),
                        name="ck_workforce_planned_absence_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["PLANNED_LEAVE", "TRAINING", "OTHER"])),
                        name="ck_workforce_planned_absence_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["RECORDED", "CANCELLED"])),
                        name="ck_workforce_planned_absence_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_workforce_planned_absence_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="scenariorun",
            name="applied_schedule_version",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.scheduleversion",
            ),
        ),
        migrations.AddField(
            model_name="capacityscenario",
            name="base_schedule_version",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.scheduleversion",
            ),
        ),
        migrations.AddIndex(
            model_name="scenariorun",
            index=models.Index(fields=["applied_schedule_version"], name="ix_prun_applied_version"),
        ),
        migrations.AddConstraint(
            model_name="scenariorun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("applied_schedule_version__isnull", True),
                    models.Q(
                        ("approval_status", "APPROVED"), ("scenario_kind__in", ["COMMIT_CANDIDATE", "REPAIR"])
                    ),
                    _connector="OR",
                ),
                name="ck_planning_scenario_run_applied_committable",
            ),
        ),
        migrations.AddIndex(
            model_name="capacityscenario",
            index=models.Index(fields=["base_schedule_version"], name="ix_pscn_base_version"),
        ),
        migrations.AddConstraint(
            model_name="capacityscenario",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("kind", "REPAIR"),
                        ("base_schedule_version__isnull", False),
                        ("repair_trigger_kind__isnull", False),
                    ),
                    models.Q(
                        models.Q(("kind", "REPAIR"), _negated=True),
                        ("repair_trigger_kind__isnull", True),
                        ("repair_trigger_ref__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_planning_capacity_scenario_repair",
            ),
        ),
    ]
