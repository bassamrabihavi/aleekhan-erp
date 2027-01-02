"""PHASE_07 / 07.2: production tables - generated from ``platform_core/production/models.py``.

THE NUMBERS 0700 - 0703 ARE TEMPORARY: PHASE_07 is work ahead and is renumbered when PHASE_06 is accepted. That is a
rename of the files plus the ``dependencies`` of each; no other file names them (tests and fixtures look a migration up by
the part after the number, ``platform_core.devtools.phase07_factories.migration``).
Until then the four files are also edited in place: a database that applied them is recreated, or goes back with
its own files to the migration they were built on, 0063 until 2027-01-02, 0064 since (REV-0971; today only scratch databases did).

51 tables (docs/discovery/PHASE_07_DISCOVERY.md section 6, docs/db/PHASE_07_ERD.md). Six of them are part B, added here
once PHASE_06 was accepted: ``production_material_receipt`` with its batches and count corrections, ``production_material_consumption``,
``production_material_return_request`` and ``production_measured_material``, the (empty) list of the items whose use is
measured (DEC-122). They point to the ledger of the warehouse and never change it. Ids of PHASE_08 / PHASE_09 are UUID columns
without a foreign key; their comment says so.

Every key, foreign key (PROTECT), CHECK and index stands in the ``CreateModel`` options, so the way back is linear.
Triggers, composite foreign keys and the naming of the foreign keys follow in ``phase07_db_guards``, the rollback guard in
``phase07_rollback_guard``, the rights in ``phase07_matrix_v70``. Nothing about the factory is seeded here: no station,
device, instrument, line, quantity, limit or number (the six decided reasons of a line stop: ``phase07_rollback_guard``).

One table of PHASE_01 changes, additive: ``platform_user.account_kind`` gets DISPLAY, the account of the hall screen
(DEC-121, employer 2026-12-24 08:28:33 UTC, the exception to one account per person of DEC-052).

The 54 steps are one operation (:class:`InOneStep`): the statements and their order are those of the single operations, but
Django builds its historical models once, not once per step. Going back to 0061 (then the head of PHASE_06) took 43 s before and takes a few now.

Reverse: drops the tables (``phase07_rollback_guard`` refuses first while one of them has a row).
"""

import uuid
from collections.abc import Sequence
from typing import Any

import django.db.models.deletion
import django.db.models.expressions
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models
from django.db.migrations.operations.base import Operation


class InOneStep(Operation):
    """``steps`` one after the other, each between the state before all of them and the state after all of them.

    That is exact only for steps that do not build on one another's change of the same table, as here: every table is created
    complete, after those it refers to, and what changes on ``platform_user`` is one column and constraints of their own."""

    def __init__(self, steps: Sequence[Operation]) -> None:
        self.steps = list(steps)

    def state_forwards(self, app_label: str, state: Any) -> None:
        state.__dict__.pop("apps", None)  # else every step builds the models of the whole application again
        for step in self.steps:
            step.state_forwards(app_label, state)

    def database_forwards(self, app_label: str, schema_editor: Any, from_state: Any, to_state: Any) -> None:
        for step in self.steps:
            step.database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label: str, schema_editor: Any, from_state: Any, to_state: Any) -> None:
        for step in reversed(self.steps):
            step.database_backwards(app_label, schema_editor, from_state, to_state)

    def describe(self) -> str:
        return "; ".join(step.describe() for step in self.steps)


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0064_dec011_style_time_groups"),
    ]

    operations = [
        migrations.CreateModel(
            name="WorkOrder",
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
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.technicalpackage",
                    ),
                ),
                (
                    "bom_revision",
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
                    "opc_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
                ("quantity", models.IntegerField()),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                (
                    "schedule_version",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.scheduleversion",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "DRAFT"),
                            ("RELEASED", "RELEASED"),
                            ("IN_PROGRESS", "IN_PROGRESS"),
                            ("ON_HOLD", "ON_HOLD"),
                            ("COMPLETED", "COMPLETED"),
                            ("CLOSED", "CLOSED"),
                            ("CANCELLED", "CANCELLED"),
                        ],
                        db_default="DRAFT",
                        max_length=20,
                    ),
                ),
                ("note", models.CharField(blank=True, db_default="", max_length=500)),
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
                ("hold_reason", models.CharField(blank=True, db_default="", max_length=500)),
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
                ("cancel_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "production_work_order",
                "indexes": [
                    models.Index(fields=["serial"], name="ix_pwo_serial"),
                    models.Index(fields=["technical_package"], name="ix_pwo_technical_package"),
                    models.Index(fields=["bom_revision"], name="ix_pwo_bom_revision"),
                    models.Index(fields=["opc_revision"], name="ix_pwo_opc_revision"),
                    models.Index(fields=["uom"], name="ix_pwo_uom"),
                    models.Index(fields=["schedule_version"], name="ix_pwo_schedule_version"),
                    models.Index(fields=["released_by"], name="ix_pwo_released_by"),
                    models.Index(fields=["closed_by"], name="ix_pwo_closed_by"),
                    models.Index(fields=["cancelled_by"], name="ix_pwo_cancelled_by"),
                    models.Index(fields=["status"], name="ix_pwo_status"),
                    models.Index(fields=["created_by"], name="ix_pwo_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pwo_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("order_no",), name="uq_production_work_order_no"),
                    models.UniqueConstraint(
                        condition=models.Q(("status__in", ["CLOSED", "CANCELLED"]), _negated=True),
                        fields=("serial",),
                        name="uq_production_work_order_one_live",
                    ),
                    models.UniqueConstraint(
                        fields=("id", "serial", "opc_revision"), name="uq_production_work_order_pins"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("order_no", ""), _negated=True),
                            ("order_no", django.db.models.functions.text.Trim("order_no")),
                        ),
                        name="ck_production_work_order_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gte", 1)), name="ck_production_work_order_quantity_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                [
                                    "DRAFT",
                                    "RELEASED",
                                    "IN_PROGRESS",
                                    "ON_HOLD",
                                    "COMPLETED",
                                    "CLOSED",
                                    "CANCELLED",
                                ],
                            )
                        ),
                        name="ck_production_work_order_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["DRAFT", "CANCELLED"]),
                            models.Q(
                                ("bom_revision__isnull", False),
                                ("opc_revision__isnull", False),
                                ("released_at__isnull", False),
                                ("released_by__isnull", False),
                                ("technical_package__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_released_pins",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("released_at__isnull", True), ("released_by__isnull", True)),
                            models.Q(("released_at__isnull", False), ("released_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_released_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "DRAFT"), _negated=True),
                            ("released_at__isnull", True),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_draft_not_released",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "ON_HOLD"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("hold_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_hold_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("closed_at__isnull", True), ("closed_by__isnull", True)),
                            models.Q(("closed_at__isnull", False), ("closed_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_closed_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "CLOSED"), _negated=True),
                            ("closed_at__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_closed_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("cancelled_at__isnull", True), ("cancelled_by__isnull", True)),
                            models.Q(("cancelled_at__isnull", False), ("cancelled_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_cancelled_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "CANCELLED"), ("cancelled_at__isnull", False)),
                                models.Q(
                                    models.Q(("status", "CANCELLED"), _negated=True),
                                    ("cancelled_at__isnull", True),
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                models.Q(("status", "CANCELLED"), _negated=True),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 3
                                ),
                                _connector="OR",
                            ),
                        ),
                        name="ck_production_work_order_cancelled_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("cancelled_by__isnull", True),
                            models.Q(("cancelled_by", models.F("released_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_work_order_canceller_not_releaser",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_work_order_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="WorkOrderSeparatePair",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "work_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workorder",
                    ),
                ),
                (
                    "first_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "second_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcoperation",
                    ),
                ),
                (
                    "confirmed_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("confirmed_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "production_work_order_separate_pair",
                "indexes": [
                    models.Index(fields=["first_operation"], name="ix_pwosp_first_operation"),
                    models.Index(fields=["second_operation"], name="ix_pwosp_second_operation"),
                    models.Index(fields=["confirmed_by"], name="ix_pwosp_confirmed_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("work_order", "first_operation", "second_operation"),
                        name="uq_production_work_order_separate_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("first_operation__lt", models.F("second_operation"))),
                        name="ck_production_work_order_separate_pair_ordered",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ProductionPosting",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "work_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workorder",
                    ),
                ),
                ("posting_key", models.CharField(max_length=128)),
                ("command", models.CharField(max_length=64)),
                ("content_hash", models.CharField(max_length=64)),
                ("captured_offline", models.BooleanField(db_default=False)),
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
                ("xact_id", models.BigIntegerField(db_default=0, editable=False)),
            ],
            options={
                "db_table": "production_posting",
                "indexes": [
                    models.Index(fields=["work_order", "recorded_at"], name="ix_ppost_order_time"),
                    models.Index(fields=["recorded_by"], name="ix_ppost_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("posting_key",), name="uq_production_posting_key"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("posting_key", ""), _negated=True),
                            ("posting_key", django.db.models.functions.text.Trim("posting_key")),
                        ),
                        name="ck_production_posting_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("command__regex", "^[A-Za-z][A-Za-z0-9_]{1,63}$")),
                        name="ck_production_posting_command",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("content_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_production_posting_content_hash",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="WorkBatch",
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
                ("batch_no", models.CharField(max_length=32)),
                (
                    "batch_kind",
                    models.CharField(
                        choices=[("STANDARD", "STANDARD"), ("RETURNED_GOODS", "RETURNED_GOODS")],
                        max_length=20,
                    ),
                ),
                (
                    "work_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workorder",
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
                    "opc_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.opcrevision",
                    ),
                ),
                ("planned_qty", models.IntegerField()),
                ("initial_qty", models.IntegerField(db_default=1, editable=False)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PLANNED", "PLANNED"),
                            ("MATERIAL_READY", "MATERIAL_READY"),
                            ("CUTTING", "CUTTING"),
                            ("WORK_IN_PROGRESS", "WORK_IN_PROGRESS"),
                            ("QC_PENDING", "QC_PENDING"),
                            ("QC_RELEASED", "QC_RELEASED"),
                            ("REWORK", "REWORK"),
                            ("HOLD", "HOLD"),
                            ("FG_RECEIVED", "FG_RECEIVED"),
                            ("SCRAPPED", "SCRAPPED"),
                            ("MERGED", "MERGED"),
                            ("CANCELLED", "CANCELLED"),
                        ],
                        db_default="PLANNED",
                        max_length=20,
                    ),
                ),
                ("route_frozen", models.BooleanField(db_default=False)),
                (
                    "merged_into",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
                (
                    "source_kind",
                    models.CharField(
                        choices=[
                            ("ORDER", "ORDER"),
                            ("CUSTOMER_RETURN", "CUSTOMER_RETURN"),
                            ("STORE_BLOCKED", "STORE_BLOCKED"),
                            ("RECEIPT_REVERSED", "RECEIPT_REVERSED"),
                        ],
                        db_default="ORDER",
                        max_length=20,
                    ),
                ),
                (
                    "source_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="CUSTOMER_RETURN: return id; STORE_BLOCKED: blocked-goods disposition id; RECEIPT_REVERSED: disposition id of the quarantined goods. PHASE_08 id; no table yet, so no foreign key",
                        null=True,
                    ),
                ),
                ("returned_qty", models.IntegerField(blank=True, null=True)),
                (
                    "source_work_batch",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
                (
                    "source_receipt_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="RECEIPT_REVERSED: the reversed receipt, receipt_id in production_fg_receipt (composite foreign key with the source batch).",
                        null=True,
                    ),
                ),
                ("opening_key", models.CharField(blank=True, max_length=128, null=True)),
            ],
            options={
                "db_table": "production_work_batch",
                "indexes": [
                    models.Index(fields=["work_order", "status"], name="ix_pwb_order_status"),
                    models.Index(fields=["source_kind", "source_id"], name="ix_pwb_source"),
                    models.Index(fields=["serial"], name="ix_pwb_serial"),
                    models.Index(fields=["opc_revision"], name="ix_pwb_opc_revision"),
                    models.Index(fields=["merged_into"], name="ix_pwb_merged_into"),
                    models.Index(fields=["source_work_batch"], name="ix_pwb_source_work_batch"),
                    models.Index(fields=["source_receipt_id"], name="ix_pwb_source_receipt_id"),
                    models.Index(fields=["created_by"], name="ix_pwb_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pwb_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("batch_no",), name="uq_production_work_batch_no"),
                    models.UniqueConstraint(
                        fields=("opening_key",), name="uq_production_work_batch_opening_key"
                    ),
                    models.UniqueConstraint(
                        fields=("id", "work_order"), name="uq_production_work_batch_order"
                    ),
                    models.UniqueConstraint(
                        fields=("id", "source_kind"), name="uq_production_work_batch_source_kind"
                    ),
                    models.UniqueConstraint(
                        fields=("id", "source_kind", "source_id"), name="uq_production_work_batch_source"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("batch_no", ""), _negated=True),
                            ("batch_no", django.db.models.functions.text.Trim("batch_no")),
                        ),
                        name="ck_production_work_batch_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("batch_kind__in", ["STANDARD", "RETURNED_GOODS"])),
                        name="ck_production_work_batch_batch_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                [
                                    "PLANNED",
                                    "MATERIAL_READY",
                                    "CUTTING",
                                    "WORK_IN_PROGRESS",
                                    "QC_PENDING",
                                    "QC_RELEASED",
                                    "REWORK",
                                    "HOLD",
                                    "FG_RECEIVED",
                                    "SCRAPPED",
                                    "MERGED",
                                    "CANCELLED",
                                ],
                            )
                        ),
                        name="ck_production_work_batch_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "source_kind__in",
                                ["ORDER", "CUSTOMER_RETURN", "STORE_BLOCKED", "RECEIPT_REVERSED"],
                            )
                        ),
                        name="ck_production_work_batch_source_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("planned_qty__gte", 0)),
                        name="ck_production_work_batch_planned_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("initial_qty__gte", 1)),
                        name="ck_production_work_batch_initial_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("batch_kind", "STANDARD"),
                                ("opening_key__isnull", True),
                                ("returned_qty__isnull", True),
                                ("source_id__isnull", True),
                                ("source_kind", "ORDER"),
                                ("source_work_batch__isnull", True),
                            ),
                            models.Q(
                                ("batch_kind", "RETURNED_GOODS"),
                                ("opening_key__isnull", False),
                                ("returned_qty__gte", models.F("initial_qty")),
                                ("returned_qty__isnull", False),
                                ("source_id__isnull", False),
                                ("source_work_batch__isnull", False),
                                models.Q(("source_kind", "ORDER"), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_work_batch_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("source_kind", "RECEIPT_REVERSED"), ("source_receipt_id__isnull", False)
                            ),
                            models.Q(
                                models.Q(("source_kind", "RECEIPT_REVERSED"), _negated=True),
                                ("source_receipt_id__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_work_batch_source_receipt",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source_work_batch", models.F("id")), _negated=True),
                        name="ck_production_work_batch_not_own_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("merged_into", models.F("id")), _negated=True),
                        name="ck_production_work_batch_not_into_itself",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "MERGED"), ("merged_into__isnull", False)),
                            models.Q(
                                models.Q(("status", "MERGED"), _negated=True), ("merged_into__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_work_batch_merged_into",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "MERGED"), _negated=True), ("planned_qty", 0), _connector="OR"
                        ),
                        name="ck_production_work_batch_merged_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status", "MERGED"), ("planned_qty__gte", 1), _connector="OR"),
                        name="ck_production_work_batch_not_empty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("batch_kind", "STANDARD"),
                            models.Q(("status__in", ["MERGED", "CANCELLED"]), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_work_batch_returned_never_merged",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_work_batch_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LineSplitRequest",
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
                    "work_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workorder",
                    ),
                ),
                (
                    "source_batch",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("REQUESTED", "REQUESTED"),
                            ("APPROVED", "APPROVED"),
                            ("REJECTED", "REJECTED"),
                            ("WITHDRAWN", "WITHDRAWN"),
                        ],
                        db_default="REQUESTED",
                        max_length=20,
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
                "db_table": "production_line_split_request",
                "indexes": [
                    models.Index(fields=["work_order", "status"], name="ix_pls_order_status"),
                    models.Index(fields=["source_batch"], name="ix_pls_source_batch"),
                    models.Index(fields=["requested_by"], name="ix_pls_requested_by"),
                    models.Index(fields=["decided_by"], name="ix_pls_decided_by"),
                    models.Index(fields=["created_by"], name="ix_pls_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pls_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["REQUESTED", "APPROVED", "REJECTED", "WITHDRAWN"])
                        ),
                        name="ck_production_line_split_request_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_production_line_split_request_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                                ("status__in", ["REQUESTED", "WITHDRAWN"]),
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("status__in", ["APPROVED", "REJECTED"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_line_split_request_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("requested_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_line_split_request_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_line_split_request_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_line_split_request_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="BatchLink",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("SPLIT", "SPLIT"),
                            ("MERGE", "MERGE"),
                            ("RETURNED_GOODS", "RETURNED_GOODS"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "work_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workorder",
                    ),
                ),
                (
                    "source_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
                (
                    "target_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
                ("qty", models.IntegerField()),
                (
                    "transaction",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
                (
                    "line_split_request",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.linesplitrequest",
                    ),
                ),
                ("reason", models.CharField(blank=True, db_default="", max_length=500)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "production_batch_link",
                "indexes": [
                    models.Index(fields=["work_order"], name="ix_pbl_work_order"),
                    models.Index(fields=["source_batch"], name="ix_pbl_source_batch"),
                    models.Index(fields=["target_batch"], name="ix_pbl_target_batch"),
                    models.Index(fields=["line_split_request"], name="ix_pbl_line_split_request"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("transaction", "source_batch", "target_batch"),
                        name="uq_production_batch_link",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("kind", "SPLIT")),
                        fields=("transaction",),
                        name="uq_production_batch_link_one_split",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("kind", "MERGE"), _negated=True),
                        fields=("target_batch",),
                        name="uq_production_batch_link_one_origin",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("kind", "MERGE")),
                        fields=("source_batch",),
                        name="uq_production_batch_link_one_merge",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["SPLIT", "MERGE", "RETURNED_GOODS"])),
                        name="ck_production_batch_link_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)), name="ck_production_batch_link_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source_batch", models.F("target_batch")), _negated=True),
                        name="ck_production_batch_link_two_batches",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("line_split_request__isnull", True), ("kind", "SPLIT"), _connector="OR"
                        ),
                        name="ck_production_batch_link_line_split",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LineSplitShare",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "line_split_request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.linesplitrequest",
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
                ("qty", models.IntegerField()),
            ],
            options={
                "db_table": "production_line_split_request_share",
                "indexes": [models.Index(fields=["line"], name="ix_plss_line")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("line_split_request", "line"), name="uq_production_line_split_request_share"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)),
                        name="ck_production_line_split_request_share_qty_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LineSplitOperation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "line_split_request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.linesplitrequest",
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
            ],
            options={
                "db_table": "production_line_split_request_operation",
                "indexes": [models.Index(fields=["opc_operation"], name="ix_plso_opc_operation")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("line_split_request", "opc_operation"),
                        name="uq_production_line_split_request_operation",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="Bundle",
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
                ("bundle_no", models.CharField(max_length=32)),
                (
                    "work_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
                ("qty", models.IntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "ACTIVE"), ("VOID", "VOID")], db_default="ACTIVE", max_length=20
                    ),
                ),
                ("void_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "production_bundle",
                "indexes": [
                    models.Index(fields=["work_batch"], name="ix_pbd_work_batch"),
                    models.Index(fields=["created_by"], name="ix_pbd_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pbd_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("bundle_no",), name="uq_production_bundle_no"),
                    models.UniqueConstraint(fields=("id", "work_batch"), name="uq_production_bundle_batch"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("bundle_no", ""), _negated=True),
                            ("bundle_no", django.db.models.functions.text.Trim("bundle_no")),
                        ),
                        name="ck_production_bundle_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)), name="ck_production_bundle_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "VOID"])),
                        name="ck_production_bundle_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "VOID"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("void_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_bundle_void_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_bundle_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="BundleLabel",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "bundle",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bundle",
                    ),
                ),
                ("revision", models.IntegerField()),
                ("label_no", models.CharField(max_length=16)),
                ("label_code_hash", models.CharField(max_length=64)),
                (
                    "issued_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("issued_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("voided_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "production_bundle_label",
                "indexes": [models.Index(fields=["issued_by"], name="ix_pbdl_issued_by")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("bundle", "revision"), name="uq_production_bundle_label_revision"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("voided_at__isnull", True)),
                        fields=("bundle",),
                        name="uq_production_bundle_label_valid",
                    ),
                    models.UniqueConstraint(fields=("label_no",), name="uq_production_bundle_label_no"),
                    models.UniqueConstraint(
                        fields=("label_code_hash",), name="uq_production_bundle_label_hash"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("label_no", ""), _negated=True),
                            ("label_no", django.db.models.functions.text.Trim("label_no")),
                        ),
                        name="ck_production_bundle_label_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("label_code_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_production_bundle_label_hash",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision__gte", 1)),
                        name="ck_production_bundle_label_revision_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("voided_at__isnull", True),
                            ("voided_at__gte", models.F("issued_at")),
                            _connector="OR",
                        ),
                        name="ck_production_bundle_label_voided_after",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="BatchTransfer",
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
                    "work_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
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
                    "to_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
                    ),
                ),
                ("proposed_qty", models.IntegerField()),
                ("received_qty", models.IntegerField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PROPOSED", "PROPOSED"),
                            ("ACCEPTED", "ACCEPTED"),
                            ("DISPUTED", "DISPUTED"),
                            ("WITHDRAWN", "WITHDRAWN"),
                            ("SENT_BACK", "SENT_BACK"),
                        ],
                        db_default="PROPOSED",
                        max_length=20,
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
                    "received_by",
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
                ("note", models.CharField(blank=True, db_default="", max_length=500)),
                ("sent_back_qty", models.IntegerField(blank=True, null=True)),
                (
                    "sent_back_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("sent_back_at", models.DateTimeField(blank=True, null=True)),
                ("send_back_reason", models.CharField(blank=True, db_default="", max_length=500)),
                (
                    "recount_of",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchtransfer",
                    ),
                ),
            ],
            options={
                "db_table": "production_batch_transfer",
                "indexes": [
                    models.Index(fields=["work_batch"], name="ix_pbt_work_batch"),
                    models.Index(fields=["from_line"], name="ix_pbt_from_line"),
                    models.Index(fields=["to_line"], name="ix_pbt_to_line"),
                    models.Index(fields=["proposed_by"], name="ix_pbt_proposed_by"),
                    models.Index(fields=["received_by"], name="ix_pbt_received_by"),
                    models.Index(fields=["sent_back_by"], name="ix_pbt_sent_back_by"),
                    models.Index(fields=["recount_of"], name="ix_pbt_recount_of"),
                    models.Index(fields=["created_by"], name="ix_pbt_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pbt_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status__in", ["DISPUTED", "WITHDRAWN"]), _negated=True),
                        fields=("recount_of",),
                        name="uq_production_batch_transfer_recount",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "PROPOSED")),
                        fields=("work_batch",),
                        name="uq_production_batch_transfer_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["PROPOSED", "ACCEPTED", "DISPUTED", "WITHDRAWN", "SENT_BACK"])
                        ),
                        name="ck_production_batch_transfer_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("proposed_qty__gte", 1)),
                        name="ck_production_batch_transfer_proposed_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("from_line", models.F("to_line")), _negated=True),
                        name="ck_production_batch_transfer_two_lines",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("received_by__isnull", True),
                            models.Q(("received_by", models.F("proposed_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_batch_transfer_received_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("sent_back_by__isnull", True),
                            models.Q(("sent_back_by", models.F("proposed_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_batch_transfer_sent_back_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("recount_of__isnull", True),
                            models.Q(("recount_of", models.F("id")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_batch_transfer_recount_of_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("send_back_reason"), 3
                                ),
                                ("sent_back_at__isnull", False),
                                ("sent_back_by__isnull", False),
                                ("sent_back_qty__gte", 1),
                                ("sent_back_qty__isnull", False),
                                ("status", "SENT_BACK"),
                            ),
                            models.Q(
                                models.Q(("status", "SENT_BACK"), _negated=True),
                                ("send_back_reason", ""),
                                ("sent_back_at__isnull", True),
                                ("sent_back_by__isnull", True),
                                ("sent_back_qty__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_batch_transfer_sent_back",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("received_by__isnull", True),
                                ("received_qty__isnull", True),
                                ("status__in", ["PROPOSED", "WITHDRAWN"]),
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("received_by__isnull", False),
                                ("received_qty__gte", 0),
                                ("received_qty__isnull", False),
                                ("status__in", ["ACCEPTED", "DISPUTED", "SENT_BACK"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_batch_transfer_received",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["ACCEPTED", "SENT_BACK"]), _negated=True),
                            ("received_qty", models.F("proposed_qty")),
                            _connector="OR",
                        ),
                        name="ck_production_batch_transfer_accepted_whole",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_batch_transfer_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ShiftInstance",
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
                    "line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
                    ),
                ),
                ("business_date", models.DateField()),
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
                ("planned_start_at", models.DateTimeField()),
                ("planned_end_at", models.DateTimeField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "OPEN"),
                            ("HANDOVER_PENDING", "HANDOVER_PENDING"),
                            ("CLOSED", "CLOSED"),
                            ("WITHDRAWN", "WITHDRAWN"),
                        ],
                        db_default="OPEN",
                        max_length=20,
                    ),
                ),
                (
                    "supervisor",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "replaced_supervisor",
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
                    "supervisor_replaced_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("supervisor_replaced_at", models.DateTimeField(blank=True, null=True)),
                ("supervisor_replace_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "production_shift_instance",
                "indexes": [
                    models.Index(fields=["line"], name="ix_psi_line"),
                    models.Index(fields=["calendar_revision"], name="ix_psi_calendar_revision"),
                    models.Index(fields=["shift"], name="ix_psi_shift"),
                    models.Index(fields=["supervisor"], name="ix_psi_supervisor"),
                    models.Index(fields=["replaced_supervisor"], name="ix_psi_replaced_supervisor"),
                    models.Index(fields=["supervisor_replaced_by"], name="ix_psi_supervisor_replaced_by"),
                    models.Index(fields=["created_by"], name="ix_psi_created_by"),
                    models.Index(fields=["updated_by"], name="ix_psi_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("line", "business_date", "shift"),
                        condition=models.Q(("status", "WITHDRAWN"), _negated=True),
                        name="uq_production_shift_instance",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["OPEN", "HANDOVER_PENDING", "CLOSED", "WITHDRAWN"])
                        ),
                        name="ck_production_shift_instance_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("planned_start_at__lt", models.F("planned_end_at"))),
                        name="ck_production_shift_instance_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("replaced_supervisor__isnull", True),
                                ("supervisor_replace_reason", ""),
                                ("supervisor_replaced_at__isnull", True),
                                ("supervisor_replaced_by__isnull", True),
                            ),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("supervisor_replace_reason"), 3
                                ),
                                ("replaced_supervisor__isnull", False),
                                ("supervisor_replaced_at__isnull", False),
                                ("supervisor_replaced_by__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_shift_instance_replaced",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("replaced_supervisor__isnull", True),
                                models.Q(("replaced_supervisor", models.F("supervisor")), _negated=True),
                                _connector="OR",
                            ),
                            models.Q(
                                ("supervisor_replaced_by__isnull", True),
                                models.Q(("supervisor_replaced_by", models.F("supervisor")), _negated=True),
                                _connector="OR",
                            ),
                        ),
                        name="ck_production_shift_instance_replaced_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_shift_instance_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ShiftTargetRevision",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "shift_instance",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.shiftinstance",
                    ),
                ),
                ("revision_no", models.IntegerField()),
                ("target_person_min", models.DecimalField(decimal_places=4, max_digits=14)),
                (
                    "source",
                    models.CharField(choices=[("PLAN", "PLAN"), ("ADJUSTED", "ADJUSTED")], max_length=8),
                ),
                ("reason", models.CharField(blank=True, max_length=500, null=True)),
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
                "db_table": "production_shift_target_revision",
                "indexes": [models.Index(fields=["created_by"], name="ix_pst_created_by")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("shift_instance", "revision_no"),
                        name="uq_production_shift_target_revision_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("revision_no__gte", 1)),
                        name="ck_production_shift_target_revision_revision_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("target_person_min__gte", 0)),
                        name="ck_production_shift_target_revision_target_person_min_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source__in", ["PLAN", "ADJUSTED"])),
                        name="ck_production_shift_target_revision_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("source", "ADJUSTED"), _negated=True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("reason"), 3
                                ),
                                ("created_by__isnull", False),
                                ("reason__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_shift_target_revision_adjusted",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ShiftPresence",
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
                    "shift_instance",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.shiftinstance",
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
                ("present", models.BooleanField()),
            ],
            options={
                "db_table": "production_shift_presence",
                "indexes": [
                    models.Index(fields=["member"], name="ix_psp_member"),
                    models.Index(fields=["created_by"], name="ix_psp_created_by"),
                    models.Index(fields=["updated_by"], name="ix_psp_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("shift_instance", "member"), name="uq_production_shift_presence_member"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_shift_presence_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ShiftHandover",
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
                    "shift_instance",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.shiftinstance",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("SUBMITTED", "SUBMITTED"),
                            ("ACCEPTED", "ACCEPTED"),
                            ("DISPUTED", "DISPUTED"),
                        ],
                        db_default="SUBMITTED",
                        max_length=20,
                    ),
                ),
                ("open_downtime_ids", models.JSONField(db_default=[], default=list)),
                ("open_activity_ids", models.JSONField(db_default=[], default=list)),
                ("open_offline_conflict_count", models.IntegerField(db_default=0)),
                ("line_count", models.IntegerField(db_default=0)),
                ("note", models.CharField(blank=True, db_default="", max_length=1000)),
                (
                    "given_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("submitted_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "received_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("same_person", models.BooleanField(db_default=False)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.CharField(blank=True, db_default="", max_length=1000)),
            ],
            options={
                "db_table": "production_shift_handover",
                "indexes": [
                    models.Index(fields=["given_by"], name="ix_psh_given_by"),
                    models.Index(fields=["received_by"], name="ix_psh_received_by"),
                    models.Index(fields=["created_by"], name="ix_psh_created_by"),
                    models.Index(fields=["updated_by"], name="ix_psh_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("shift_instance",), name="uq_production_shift_handover_one"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["SUBMITTED", "ACCEPTED", "DISPUTED"])),
                        name="ck_production_shift_handover_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("open_offline_conflict_count__gte", 0)),
                        name="ck_production_shift_handover_open_offline_conflict_count_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_count__gte", 0)),
                        name="ck_production_shift_handover_line_count_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("open_downtime_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            ),
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("open_activity_ids"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            ),
                        ),
                        name="ck_production_shift_handover_lists",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("decided_at__isnull", True),
                                ("received_by__isnull", True),
                                ("status", "SUBMITTED"),
                            ),
                            models.Q(
                                models.Q(("status", "SUBMITTED"), _negated=True),
                                ("decided_at__isnull", False),
                                ("received_by__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_shift_handover_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("received_by__isnull", True), ("same_person", False)),
                            models.Q(("received_by", models.F("given_by")), ("same_person", True)),
                            models.Q(
                                models.Q(("received_by", models.F("given_by")), _negated=True),
                                ("received_by__isnull", False),
                                ("same_person", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_shift_handover_same_person",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_shift_handover_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ProductionReasonCode",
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
                    "kind",
                    models.CharField(
                        choices=[
                            ("LINE_STOP", "LINE_STOP"),
                            ("PAUSE", "PAUSE"),
                            ("SCRAP", "SCRAP"),
                            ("REWORK", "REWORK"),
                            ("MATERIAL_WASTE", "MATERIAL_WASTE"),
                        ],
                        max_length=20,
                    ),
                ),
                ("code", models.CharField(max_length=40)),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "outside_operator_control",
                    models.BooleanField(
                        blank=True,
                        db_comment="NULL: not decided yet (only a row that comes from a decision).",
                        null=True,
                    ),
                ),
                ("needs_machine", models.BooleanField()),
                (
                    "status",
                    models.CharField(
                        choices=[("PROPOSED", "PROPOSED"), ("ACTIVE", "ACTIVE"), ("RETIRED", "RETIRED")],
                        db_default="PROPOSED",
                        max_length=20,
                    ),
                ),
                ("decision_id", models.CharField(blank=True, db_default="", max_length=16)),
                (
                    "proposed_by",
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
                ("approved_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "production_reason_code",
                "indexes": [
                    models.Index(fields=["proposed_by"], name="ix_prc_proposed_by"),
                    models.Index(fields=["approved_by"], name="ix_prc_approved_by"),
                    models.Index(fields=["created_by"], name="ix_prc_created_by"),
                    models.Index(fields=["updated_by"], name="ix_prc_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("kind", "code"), name="uq_production_reason_code"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_-]{1,39}$")),
                        name="ck_production_reason_code_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_production_reason_code_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("kind__in", ["LINE_STOP", "PAUSE", "SCRAP", "REWORK", "MATERIAL_WASTE"])
                        ),
                        name="ck_production_reason_code_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["PROPOSED", "ACTIVE", "RETIRED"])),
                        name="ck_production_reason_code_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("needs_machine", False), ("kind", "LINE_STOP"), _connector="OR"),
                        name="ck_production_reason_code_machine_stop",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("approved_at__isnull", True),
                                ("approved_by__isnull", True),
                                ("status", "PROPOSED"),
                            ),
                            models.Q(
                                models.Q(("status", "PROPOSED"), _negated=True),
                                ("approved_at__isnull", False),
                                models.Q(
                                    ("approved_by__isnull", False),
                                    models.Q(("decision_id", ""), _negated=True),
                                    _connector="OR",
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_reason_code_approved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("decision_id", ""),
                                ("outside_operator_control__isnull", False),
                                ("proposed_by__isnull", False),
                            ),
                            models.Q(
                                ("approved_by__isnull", True),
                                ("decision_id__regex", "^DEC-[0-9]{3}$"),
                                ("proposed_by__isnull", True),
                                models.Q(("status", "PROPOSED"), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_reason_code_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("approved_by__isnull", True),
                            models.Q(("approved_by", models.F("proposed_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_reason_code_approved_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_reason_code_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ProductionStation",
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
                    "line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
                    ),
                ),
                ("code", models.CharField(max_length=40)),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "ACTIVE"), ("INACTIVE", "INACTIVE")],
                        db_default="ACTIVE",
                        max_length=20,
                    ),
                ),
            ],
            options={
                "db_table": "production_station",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_pstn_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pstn_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("line", "code"), name="uq_production_station_code"),
                    models.UniqueConstraint(fields=("id", "line"), name="uq_production_station_line"),
                    models.CheckConstraint(
                        condition=models.Q(("code__regex", "^[A-Z][A-Z0-9_-]{1,39}$")),
                        name="ck_production_station_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_production_station_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "INACTIVE"])),
                        name="ck_production_station_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_station_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="BatchOperation",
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
                    "work_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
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
                ("route_position", models.IntegerField()),
                ("units_per_output", models.IntegerField(db_default=1)),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                ("is_counted", models.BooleanField(db_default=True)),
                ("is_quality_gate", models.BooleanField(db_default=False)),
                ("is_final_gate", models.BooleanField(db_default=False)),
                (
                    "section_fork",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                ("section_branch", models.SmallIntegerField(blank=True, null=True)),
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
                    "station",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionstation",
                    ),
                ),
                (
                    "route_decision",
                    models.CharField(
                        blank=True,
                        choices=[("EXECUTE", "EXECUTE"), ("SKIP", "SKIP")],
                        max_length=8,
                        null=True,
                    ),
                ),
                ("route_decision_reason", models.CharField(blank=True, db_default="", max_length=500)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("OPEN", "OPEN"),
                            ("IN_PROGRESS", "IN_PROGRESS"),
                            ("DONE", "DONE"),
                            ("SKIPPED", "SKIPPED"),
                        ],
                        db_default="OPEN",
                        max_length=20,
                    ),
                ),
                ("replaced_qty", models.IntegerField(db_default=0, editable=False)),
                ("replacement_qty", models.IntegerField(db_default=0, editable=False)),
            ],
            options={
                "db_table": "production_batch_operation",
                "indexes": [
                    models.Index(fields=["opc_operation"], name="ix_pbo_opc_operation"),
                    models.Index(fields=["uom"], name="ix_pbo_uom"),
                    models.Index(fields=["section_fork"], name="ix_pbo_section_fork"),
                    models.Index(fields=["station"], name="ix_pbo_station"),
                    models.Index(fields=["line", "state"], name="ix_pbo_line_state"),
                    models.Index(fields=["created_by"], name="ix_pbo_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pbo_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("work_batch", "opc_operation"), name="uq_production_batch_operation_operation"
                    ),
                    models.UniqueConstraint(
                        fields=("work_batch", "route_position"), name="uq_production_batch_operation_position"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("is_final_gate", True)),
                        fields=("work_batch",),
                        name="uq_production_batch_operation_one_final_gate",
                    ),
                    models.UniqueConstraint(
                        fields=("id", "work_batch"), name="uq_production_batch_operation_batch"
                    ),
                    models.UniqueConstraint(fields=("id", "uom"), name="uq_production_batch_operation_uom"),
                    models.UniqueConstraint(
                        fields=("id", "work_batch", "is_final_gate"),
                        name="uq_production_batch_operation_gate",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("route_position__gte", 0)),
                        name="ck_production_batch_operation_route_position_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("units_per_output__gte", 1)),
                        name="ck_production_batch_operation_units_per_output_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("replaced_qty__gte", 0)),
                        name="ck_production_batch_operation_replaced_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("replacement_qty__gte", 0)),
                        name="ck_production_batch_operation_replacement_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["OPEN", "IN_PROGRESS", "DONE", "SKIPPED"])),
                        name="ck_production_batch_operation_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("is_final_gate", False),
                            models.Q(
                                ("is_counted", True),
                                ("is_quality_gate", True),
                                ("units_per_output", 1),
                                models.Q(("state", "SKIPPED"), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_batch_operation_final_gate",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("is_quality_gate", False), ("is_counted", True), _connector="OR"),
                        name="ck_production_batch_operation_gate_counted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("section_branch__isnull", True), ("section_fork__isnull", True)),
                            models.Q(("section_branch__isnull", False), ("section_fork__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_batch_operation_section_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("section_fork__isnull", True),
                            models.Q(
                                ("is_counted", True),
                                ("is_quality_gate", False),
                                ("section_branch__gte", 0),
                                models.Q(("state", "SKIPPED"), _negated=True),
                                models.Q(("section_fork", models.F("id")), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_batch_operation_section_station",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("route_decision__isnull", True),
                            models.Q(
                                ("route_decision", "EXECUTE"), models.Q(("state", "SKIPPED"), _negated=True)
                            ),
                            models.Q(("route_decision", "SKIP"), ("state", "SKIPPED")),
                            _connector="OR",
                        ),
                        name="ck_production_batch_operation_decision",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_batch_operation_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="BatchRouteEdge",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                (
                    "predecessor",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                (
                    "successor",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                (
                    "section_fork",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                ("section_branch", models.SmallIntegerField(blank=True, null=True)),
                ("withdrawn_qty", models.IntegerField(db_default=0, editable=False)),
                ("replaced_withdrawn_qty", models.IntegerField(db_default=0, editable=False)),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "production_batch_route_edge",
                "indexes": [
                    models.Index(fields=["work_batch"], name="ix_pbe_work_batch"),
                    models.Index(fields=["successor"], name="ix_pbe_successor"),
                    models.Index(fields=["section_fork"], name="ix_pbe_section_fork"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("predecessor", "successor"), name="uq_production_batch_route_edge"
                    ),
                    models.UniqueConstraint(
                        fields=("id", "section_branch"), name="uq_production_batch_route_edge_branch"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("predecessor", models.F("successor")), _negated=True),
                        name="ck_production_batch_route_edge_not_self",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("section_branch__isnull", True), ("section_fork__isnull", True)),
                            models.Q(("section_branch__isnull", False), ("section_fork__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_batch_route_edge_section_pair",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("replaced_withdrawn_qty__gte", 0),
                            ("withdrawn_qty__gte", models.F("replaced_withdrawn_qty")),
                        ),
                        name="ck_production_batch_route_edge_withdrawn",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("withdrawn_qty", 0), ("section_fork__isnull", False), _connector="OR"
                        ),
                        name="ck_production_batch_route_edge_withdrawn_in_section",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="WipBalance",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                (
                    "bucket",
                    models.CharField(
                        choices=[
                            ("GOOD", "GOOD"),
                            ("REWORK", "REWORK"),
                            ("SCRAP", "SCRAP"),
                            ("QC_UNDECIDED", "QC_UNDECIDED"),
                            ("QC_HELD", "QC_HELD"),
                            ("QC_RELEASED", "QC_RELEASED"),
                        ],
                        max_length=16,
                    ),
                ),
                ("qty", models.IntegerField()),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
            ],
            options={
                "db_table": "production_wip_balance",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("batch_operation", "bucket"), name="uq_production_wip_balance_bucket"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "bucket__in",
                                ["GOOD", "REWORK", "SCRAP", "QC_UNDECIDED", "QC_HELD", "QC_RELEASED"],
                            )
                        ),
                        name="ck_production_wip_balance_bucket",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 0)), name="ck_production_wip_balance_qty_nonneg"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_wip_balance_row_version_pos",
                    ),
                ],
                "indexes": [],
            },
        ),
        migrations.CreateModel(
            name="QcSubmission",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                (
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                ("is_final_gate", models.BooleanField()),
                ("submission_no", models.IntegerField()),
                ("submitted_qty", models.IntegerField()),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                (
                    "origin",
                    models.CharField(choices=[("FIRST", "FIRST"), ("REWORK", "REWORK")], max_length=8),
                ),
                (
                    "parent_submission",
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
                    "source_kind",
                    models.CharField(
                        choices=[
                            ("ORDER", "ORDER"),
                            ("CUSTOMER_RETURN", "CUSTOMER_RETURN"),
                            ("STORE_BLOCKED", "STORE_BLOCKED"),
                            ("RECEIPT_REVERSED", "RECEIPT_REVERSED"),
                        ],
                        db_default="ORDER",
                        max_length=20,
                    ),
                ),
                (
                    "source_id",
                    models.UUIDField(
                        blank=True,
                        db_comment="Copy of the batch. PHASE_08 id; no table yet, so no foreign key",
                        null=True,
                    ),
                ),
                (
                    "transaction",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
                ("submitted_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "production_qc_submission",
                "indexes": [
                    models.Index(fields=["work_batch"], name="ix_pqs_work_batch"),
                    models.Index(fields=["uom"], name="ix_pqs_uom"),
                    models.Index(fields=["parent_submission"], name="ix_pqs_parent_submission"),
                    models.Index(fields=["transaction"], name="ix_pqs_transaction"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("batch_operation", "submission_no"), name="uq_production_qc_submission_no"
                    ),
                    models.UniqueConstraint(
                        fields=("id", "batch_operation"), name="uq_production_qc_submission_operation"
                    ),
                    models.UniqueConstraint(
                        fields=("id", "work_batch"), name="uq_production_qc_submission_batch"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("submission_no__gte", 1)),
                        name="ck_production_qc_submission_submission_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("submitted_qty__gte", 1)),
                        name="ck_production_qc_submission_submitted_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("origin__in", ["FIRST", "REWORK"])),
                        name="ck_production_qc_submission_origin",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("origin", "FIRST"),
                                ("parent_submission__isnull", True),
                                ("source_kind", "ORDER"),
                            ),
                            models.Q(("origin", "REWORK"), ("parent_submission__isnull", False)),
                            models.Q(
                                ("origin", "REWORK"),
                                ("parent_submission__isnull", True),
                                models.Q(("source_kind", "ORDER"), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_qc_submission_parent",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("parent_submission", models.F("id")), _negated=True),
                        name="ck_production_qc_submission_not_own_parent",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("source_kind", "ORDER"), _negated=True),
                                ("source_id__isnull", False),
                            ),
                            models.Q(("source_kind", "ORDER"), ("source_id__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_production_qc_submission_source",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QcDispositionReversal",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("reversal_id", models.UUIDField(db_comment="PHASE_08 id; no table yet, so no foreign key")),
                (
                    "disposition_id",
                    models.UUIDField(db_comment="PHASE_08 id; no table yet, so no foreign key"),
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
                ("reason", models.CharField(max_length=500)),
                (
                    "transaction",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
            ],
            options={
                "db_table": "production_qc_disposition_reversal",
                "indexes": [
                    models.Index(fields=["qc_submission"], name="ix_pqr_qc_submission"),
                    models.Index(fields=["transaction"], name="ix_pqr_transaction"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("reversal_id",), name="uq_production_qc_disposition_reversal_id"
                    ),
                    models.UniqueConstraint(
                        fields=("disposition_id",), name="uq_production_qc_disposition_reversed_once"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_production_qc_disposition_reversal_reason",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ReworkOrder",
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
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("STATION", "STATION"),
                            ("QUALITY", "QUALITY"),
                            ("RETURNED_GOODS", "RETURNED_GOODS"),
                        ],
                        max_length=20,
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
                    "disposition_id",
                    models.UUIDField(
                        blank=True, db_comment="PHASE_08 id; no table yet, so no foreign key", null=True
                    ),
                ),
                ("qty", models.IntegerField()),
                ("returned_qty", models.IntegerField(db_default=0, editable=False)),
                ("scrapped_qty", models.IntegerField(db_default=0, editable=False)),
                ("work_started", models.BooleanField(db_default=False, editable=False)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("OPEN", "OPEN"),
                            ("IN_PROGRESS", "IN_PROGRESS"),
                            ("DONE", "DONE"),
                            ("CANCELLED", "CANCELLED"),
                        ],
                        db_default="OPEN",
                        max_length=20,
                    ),
                ),
            ],
            options={
                "db_table": "production_rework_order",
                "indexes": [
                    models.Index(fields=["batch_operation", "state"], name="ix_prw_operation_state"),
                    models.Index(fields=["qc_submission"], name="ix_prw_qc_submission"),
                    models.Index(fields=["disposition_id"], name="ix_prw_disposition_id"),
                    models.Index(fields=["created_by"], name="ix_prw_created_by"),
                    models.Index(fields=["updated_by"], name="ix_prw_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("id", "batch_operation"), name="uq_production_rework_order_operation"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)), name="ck_production_rework_order_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("returned_qty__gte", 0)),
                        name="ck_production_rework_order_returned_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("scrapped_qty__gte", 0)),
                        name="ck_production_rework_order_scrapped_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "qty__gte",
                                django.db.models.expressions.CombinedExpression(
                                    models.F("returned_qty"), "+", models.F("scrapped_qty")
                                ),
                            )
                        ),
                        name="ck_production_rework_order_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("origin__in", ["STATION", "QUALITY", "RETURNED_GOODS"])),
                        name="ck_production_rework_order_origin",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["OPEN", "IN_PROGRESS", "DONE", "CANCELLED"])),
                        name="ck_production_rework_order_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("disposition_id__isnull", False),
                                ("origin", "QUALITY"),
                                ("qc_submission__isnull", False),
                            ),
                            models.Q(
                                models.Q(("origin", "QUALITY"), _negated=True),
                                ("disposition_id__isnull", True),
                                ("qc_submission__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_rework_order_quality",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                (
                                    "qty",
                                    django.db.models.expressions.CombinedExpression(
                                        models.F("returned_qty"), "+", models.F("scrapped_qty")
                                    ),
                                ),
                                ("state", "DONE"),
                            ),
                            models.Q(
                                models.Q(("state", "DONE"), _negated=True),
                                (
                                    "qty__gt",
                                    django.db.models.expressions.CombinedExpression(
                                        models.F("returned_qty"), "+", models.F("scrapped_qty")
                                    ),
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_rework_order_done",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state__in", ["OPEN", "CANCELLED"]), _negated=True),
                            models.Q(("returned_qty", 0), ("scrapped_qty", 0), ("work_started", False)),
                            _connector="OR",
                        ),
                        name="ck_production_rework_order_untouched",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_rework_order_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ProductionActivity",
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
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                (
                    "pass_kind",
                    models.CharField(choices=[("FIRST", "FIRST"), ("REWORK", "REWORK")], max_length=8),
                ),
                (
                    "rework_order",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.reworkorder",
                    ),
                ),
                (
                    "station",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionstation",
                    ),
                ),
                (
                    "machine",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.machine",
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[("RUNNING", "RUNNING"), ("PAUSED", "PAUSED"), ("CLOSED", "CLOSED")],
                        db_default="RUNNING",
                        max_length=20,
                    ),
                ),
                ("started_at", models.DateTimeField()),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "pause_reason_code",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionreasoncode",
                    ),
                ),
                ("pause_note", models.CharField(blank=True, db_default="", max_length=500)),
                ("overlap_flag", models.BooleanField(db_default=False)),
                ("warnings", models.JSONField(db_default=[], default=list)),
            ],
            options={
                "db_table": "production_activity",
                "indexes": [
                    models.Index(fields=["batch_operation", "state"], name="ix_pact_operation_state"),
                    models.Index(fields=["rework_order"], name="ix_pact_rework_order"),
                    models.Index(fields=["station"], name="ix_pact_station"),
                    models.Index(fields=["machine"], name="ix_pact_machine"),
                    models.Index(fields=["pause_reason_code"], name="ix_pact_pause_reason_code"),
                    models.Index(fields=["created_by"], name="ix_pact_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pact_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("id", "batch_operation"), name="uq_production_activity_operation"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("pass_kind__in", ["FIRST", "REWORK"])),
                        name="ck_production_activity_pass_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["RUNNING", "PAUSED", "CLOSED"])),
                        name="ck_production_activity_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("pass_kind", "REWORK"), ("rework_order__isnull", False)),
                            models.Q(
                                models.Q(("pass_kind", "REWORK"), _negated=True),
                                ("rework_order__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_activity_rework",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "CLOSED"), ("closed_at__isnull", False)),
                            models.Q(
                                models.Q(("state", "CLOSED"), _negated=True), ("closed_at__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_activity_closed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("closed_at__isnull", True),
                            ("closed_at__gte", models.F("started_at")),
                            _connector="OR",
                        ),
                        name="ck_production_activity_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.Exact(
                                models.Func(
                                    models.F("warnings"),
                                    function="jsonb_typeof",
                                    output_field=models.CharField(),
                                ),
                                models.Value("array"),
                            )
                        ),
                        name="ck_production_activity_warnings",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_activity_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QuantityLedgerEntry",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "transaction",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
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
                (
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                ("entry_no", models.BigIntegerField(db_default=0, editable=False)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("OUTPUT", "OUTPUT"),
                            ("SCRAP", "SCRAP"),
                            ("REWORK_OPEN", "REWORK_OPEN"),
                            ("REWORK_RETURN", "REWORK_RETURN"),
                            ("REWORK_SCRAP", "REWORK_SCRAP"),
                            ("SPLIT_OUT", "SPLIT_OUT"),
                            ("SPLIT_IN", "SPLIT_IN"),
                            ("MERGE_OUT", "MERGE_OUT"),
                            ("MERGE_IN", "MERGE_IN"),
                            ("RETURN_IN", "RETURN_IN"),
                            ("QC_SUBMIT", "QC_SUBMIT"),
                            ("QC_RELEASE", "QC_RELEASE"),
                            ("QC_REWORK", "QC_REWORK"),
                            ("QC_SCRAP", "QC_SCRAP"),
                            ("QC_HOLD", "QC_HOLD"),
                            ("REVERSAL", "REVERSAL"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "pass_kind",
                    models.CharField(choices=[("FIRST", "FIRST"), ("REWORK", "REWORK")], max_length=8),
                ),
                ("qty", models.IntegerField()),
                (
                    "uom",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.unitofmeasure",
                    ),
                ),
                (
                    "from_bucket",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("GOOD", "GOOD"),
                            ("REWORK", "REWORK"),
                            ("SCRAP", "SCRAP"),
                            ("QC_UNDECIDED", "QC_UNDECIDED"),
                            ("QC_HELD", "QC_HELD"),
                            ("QC_RELEASED", "QC_RELEASED"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                (
                    "to_bucket",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("GOOD", "GOOD"),
                            ("REWORK", "REWORK"),
                            ("SCRAP", "SCRAP"),
                            ("QC_UNDECIDED", "QC_UNDECIDED"),
                            ("QC_HELD", "QC_HELD"),
                            ("QC_RELEASED", "QC_RELEASED"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                (
                    "activity",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionactivity",
                    ),
                ),
                (
                    "bundle",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.bundle",
                    ),
                ),
                (
                    "rework_order",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.reworkorder",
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
                    "reason_code",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionreasoncode",
                    ),
                ),
                ("defect_code", models.CharField(blank=True, max_length=40, null=True)),
                ("note", models.CharField(blank=True, db_default="", max_length=500)),
                (
                    "reverses_entry",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.quantityledgerentry",
                    ),
                ),
                ("occurred_at", models.DateTimeField()),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("outside_shift", models.BooleanField(db_default=False)),
                ("captured_offline", models.BooleanField(db_default=False)),
                (
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
            ],
            options={
                "db_table": "production_quantity_ledger",
                "indexes": [
                    models.Index(fields=["batch_operation", "recorded_at"], name="ix_pql_operation_time"),
                    models.Index(fields=["transaction"], name="ix_pql_transaction"),
                    models.Index(fields=["uom"], name="ix_pql_uom"),
                    models.Index(fields=["activity"], name="ix_pql_activity"),
                    models.Index(fields=["bundle"], name="ix_pql_bundle"),
                    models.Index(fields=["rework_order"], name="ix_pql_rework_order"),
                    models.Index(fields=["qc_submission"], name="ix_pql_qc_submission"),
                    models.Index(fields=["reason_code"], name="ix_pql_reason_code"),
                    models.Index(fields=["recorded_by"], name="ix_pql_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("work_batch", "entry_no"), name="uq_production_quantity_ledger_no"
                    ),
                    models.UniqueConstraint(
                        fields=("reverses_entry",), name="uq_production_quantity_ledger_reverses_once"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("kind__in", ["REWORK_OPEN", "QC_REWORK", "RETURN_IN"])),
                        fields=("rework_order",),
                        name="uq_production_quantity_ledger_rework_opened_once",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("kind", "RETURN_IN")),
                        fields=("work_batch",),
                        name="uq_production_quantity_ledger_returned_once",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("kind__in", ["QC_SUBMIT", "REWORK_RETURN"])),
                        fields=("qc_submission",),
                        name="uq_production_quantity_ledger_submitted_once",
                    ),
                    models.UniqueConstraint(
                        fields=("id", "qc_submission"), name="uq_production_quantity_ledger_submission"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "OUTPUT",
                                    "SCRAP",
                                    "REWORK_OPEN",
                                    "REWORK_RETURN",
                                    "REWORK_SCRAP",
                                    "SPLIT_OUT",
                                    "SPLIT_IN",
                                    "MERGE_OUT",
                                    "MERGE_IN",
                                    "RETURN_IN",
                                    "QC_SUBMIT",
                                    "QC_RELEASE",
                                    "QC_REWORK",
                                    "QC_SCRAP",
                                    "QC_HOLD",
                                    "REVERSAL",
                                ],
                            )
                        ),
                        name="ck_production_quantity_ledger_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("pass_kind__in", ["FIRST", "REWORK"])),
                        name="ck_production_quantity_ledger_pass_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)), name="ck_production_quantity_ledger_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("entry_no__gte", 1)),
                        name="ck_production_quantity_ledger_entry_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind__in", ["OUTPUT"]),
                                ("from_bucket__isnull", True),
                                ("to_bucket", "GOOD"),
                                ("to_bucket__isnull", False),
                            ),
                            models.Q(
                                ("kind__in", ["SCRAP"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "GOOD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "SCRAP"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "SCRAP"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["REWORK_OPEN"]),
                                ("from_bucket__isnull", True),
                                ("to_bucket", "REWORK"),
                                ("to_bucket__isnull", False),
                            ),
                            models.Q(
                                ("kind__in", ["REWORK_RETURN"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "REWORK"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "GOOD"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "REWORK"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_UNDECIDED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["REWORK_SCRAP"]),
                                ("from_bucket", "REWORK"),
                                ("from_bucket__isnull", False),
                                ("to_bucket", "SCRAP"),
                                ("to_bucket__isnull", False),
                            ),
                            models.Q(
                                ("kind__in", ["SPLIT_OUT"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "GOOD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_RELEASED"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["SPLIT_IN"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "GOOD"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "QC_RELEASED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["MERGE_OUT"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "GOOD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_RELEASED"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    models.Q(
                                        ("from_bucket", "SCRAP"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["MERGE_IN"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "GOOD"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "QC_RELEASED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "SCRAP"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["RETURN_IN"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "REWORK"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket__isnull", True),
                                        ("to_bucket", "SCRAP"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["QC_SUBMIT"]),
                                ("from_bucket__isnull", True),
                                ("to_bucket", "QC_UNDECIDED"),
                                ("to_bucket__isnull", False),
                            ),
                            models.Q(
                                ("kind__in", ["QC_RELEASE"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "QC_HELD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_RELEASED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_UNDECIDED"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_RELEASED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["QC_REWORK"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "QC_HELD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "REWORK"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_UNDECIDED"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "REWORK"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["QC_SCRAP"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "QC_HELD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "SCRAP"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_UNDECIDED"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "SCRAP"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            models.Q(
                                ("kind__in", ["QC_HOLD"]),
                                ("from_bucket", "QC_UNDECIDED"),
                                ("from_bucket__isnull", False),
                                ("to_bucket", "QC_HELD"),
                                ("to_bucket__isnull", False),
                            ),
                            models.Q(
                                ("kind__in", ["REVERSAL"]),
                                models.Q(
                                    models.Q(
                                        ("from_bucket", "GOOD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "REWORK"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "GOOD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_HELD"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_UNDECIDED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_RELEASED"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_HELD"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "QC_RELEASED"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_UNDECIDED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "REWORK"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_HELD"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "REWORK"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_UNDECIDED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "REWORK"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    models.Q(
                                        ("from_bucket", "SCRAP"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "GOOD"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "SCRAP"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_HELD"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "SCRAP"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "QC_UNDECIDED"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "SCRAP"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket", "REWORK"),
                                        ("to_bucket__isnull", False),
                                    ),
                                    models.Q(
                                        ("from_bucket", "SCRAP"),
                                        ("from_bucket__isnull", False),
                                        ("to_bucket__isnull", True),
                                    ),
                                    _connector="OR",
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_quantity_ledger_move",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind", "REVERSAL"), ("reverses_entry__isnull", False)),
                            models.Q(
                                models.Q(("kind", "REVERSAL"), _negated=True),
                                ("reverses_entry__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_quantity_ledger_reversal",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("reverses_entry", models.F("id")), _negated=True),
                        name="ck_production_quantity_ledger_not_own_reversal",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("kind", "REVERSAL"),
                            models.Q(
                                ("kind__in", ["REWORK_OPEN", "REWORK_RETURN", "REWORK_SCRAP", "QC_REWORK"]),
                                ("rework_order__isnull", False),
                            ),
                            models.Q(
                                ("kind", "RETURN_IN"),
                                ("rework_order__isnull", False),
                                ("to_bucket", "REWORK"),
                            ),
                            models.Q(
                                ("kind", "RETURN_IN"), ("rework_order__isnull", True), ("to_bucket", "SCRAP")
                            ),
                            models.Q(
                                models.Q(
                                    (
                                        "kind__in",
                                        [
                                            "REWORK_OPEN",
                                            "REWORK_RETURN",
                                            "REWORK_SCRAP",
                                            "QC_REWORK",
                                            "RETURN_IN",
                                        ],
                                    ),
                                    _negated=True,
                                ),
                                ("rework_order__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_quantity_ledger_rework",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("kind", "REVERSAL"),
                            models.Q(
                                ("kind__in", ["QC_SUBMIT", "QC_RELEASE", "QC_REWORK", "QC_SCRAP", "QC_HOLD"]),
                                ("qc_submission__isnull", False),
                            ),
                            models.Q(
                                ("kind", "REWORK_RETURN"),
                                ("qc_submission__isnull", False),
                                ("to_bucket", "QC_UNDECIDED"),
                            ),
                            models.Q(
                                ("kind", "REWORK_RETURN"),
                                ("qc_submission__isnull", True),
                                ("to_bucket", "GOOD"),
                            ),
                            models.Q(
                                models.Q(
                                    (
                                        "kind__in",
                                        [
                                            "QC_SUBMIT",
                                            "QC_RELEASE",
                                            "QC_REWORK",
                                            "QC_SCRAP",
                                            "QC_HOLD",
                                            "REWORK_RETURN",
                                        ],
                                    ),
                                    _negated=True,
                                ),
                                ("qc_submission__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_quantity_ledger_submission",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind__in", ["OUTPUT", "REWORK_RETURN", "REWORK_SCRAP"]), _negated=True
                            ),
                            models.Q(("kind", "OUTPUT"), ("pass_kind", "FIRST")),
                            models.Q(
                                ("kind__in", ["REWORK_RETURN", "REWORK_SCRAP"]), ("pass_kind", "REWORK")
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_quantity_ledger_pass",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind__in", ["SCRAP", "REWORK_OPEN"]), _negated=True),
                            ("reason_code__isnull", False),
                            _connector="OR",
                        ),
                        name="ck_production_quantity_ledger_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("defect_code__isnull", True),
                            models.Q(
                                models.Q(("defect_code", ""), _negated=True),
                                ("defect_code", django.db.models.functions.text.Trim("defect_code")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_quantity_ledger_defect_code",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LedgerWithdrawal",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "ledger_entry",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.quantityledgerentry",
                    ),
                ),
                (
                    "route_edge",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchrouteedge",
                    ),
                ),
                ("section_branch", models.SmallIntegerField()),
            ],
            options={
                "db_table": "production_quantity_ledger_withdrawal",
                "indexes": [models.Index(fields=["route_edge"], name="ix_pqw_route_edge")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("ledger_entry", "section_branch"),
                        name="uq_production_quantity_ledger_withdrawal",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ActivityParticipant",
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
                    "activity",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionactivity",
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
                ("from_at", models.DateTimeField()),
                ("to_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "production_activity_participant",
                "indexes": [
                    models.Index(fields=["member", "from_at"], name="ix_pactp_member_from"),
                    models.Index(fields=["activity"], name="ix_pactp_activity"),
                    models.Index(fields=["created_by"], name="ix_pactp_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pactp_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("to_at__isnull", True)),
                        fields=("activity", "member"),
                        name="uq_production_activity_participant_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("to_at__isnull", True), ("to_at__gt", models.F("from_at")), _connector="OR"
                        ),
                        name="ck_production_activity_participant_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_activity_participant_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QcDispositionEntry",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                    "disposition_id",
                    models.UUIDField(db_comment="PHASE_08 id; no table yet, so no foreign key"),
                ),
                ("line_no", models.IntegerField()),
                (
                    "outcome",
                    models.CharField(
                        choices=[
                            ("RELEASED", "RELEASED"),
                            ("REWORK", "REWORK"),
                            ("SCRAP", "SCRAP"),
                            ("HOLD", "HOLD"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "source",
                    models.CharField(choices=[("UNDECIDED", "UNDECIDED"), ("HELD", "HELD")], max_length=16),
                ),
                ("qty", models.IntegerField()),
                ("defect_code", models.CharField(blank=True, max_length=40, null=True)),
                (
                    "ledger_entry",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.quantityledgerentry",
                    ),
                ),
            ],
            options={
                "db_table": "production_qc_disposition_entry",
                "indexes": [models.Index(fields=["qc_submission"], name="ix_pqd_qc_submission")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("disposition_id", "line_no"), name="uq_production_qc_disposition_entry_line"
                    ),
                    models.UniqueConstraint(
                        fields=("ledger_entry",), name="uq_production_qc_disposition_entry_ledger"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_no__gte", 1)),
                        name="ck_production_qc_disposition_entry_line_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)), name="ck_production_qc_disposition_entry_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("outcome__in", ["RELEASED", "REWORK", "SCRAP", "HOLD"])),
                        name="ck_production_qc_disposition_entry_outcome",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source__in", ["UNDECIDED", "HELD"])),
                        name="ck_production_qc_disposition_entry_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("outcome", "HOLD"), ("source", "HELD"), _negated=True),
                        name="ck_production_qc_disposition_entry_hold",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ReworkOperation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "rework_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.reworkorder",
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
            ],
            options={
                "db_table": "production_rework_order_operation",
                "indexes": [models.Index(fields=["opc_operation"], name="ix_prwo_opc_operation")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("rework_order", "opc_operation"),
                        name="uq_production_rework_order_operation_once",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ReplacementRequest",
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
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                ("qty", models.IntegerField()),
                ("needs_material", models.BooleanField()),
                ("reason", models.CharField(blank=True, db_default="", max_length=500)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("REQUESTED", "REQUESTED"),
                            ("APPROVED", "APPROVED"),
                            ("REJECTED", "REJECTED"),
                            ("CANCELLED", "CANCELLED"),
                        ],
                        db_default="REQUESTED",
                        max_length=20,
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
            ],
            options={
                "db_table": "production_replacement_request",
                "indexes": [
                    models.Index(fields=["batch_operation", "status"], name="ix_prr_operation_status"),
                    models.Index(fields=["requested_by"], name="ix_prr_requested_by"),
                    models.Index(fields=["decided_by"], name="ix_prr_decided_by"),
                    models.Index(fields=["cancelled_by"], name="ix_prr_cancelled_by"),
                    models.Index(fields=["created_by"], name="ix_prr_created_by"),
                    models.Index(fields=["updated_by"], name="ix_prr_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)), name="ck_production_replacement_request_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["REQUESTED", "APPROVED", "REJECTED", "CANCELLED"])
                        ),
                        name="ck_production_replacement_request_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                                ("status__in", ["REQUESTED"]),
                            ),
                            models.Q(
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("status__in", ["APPROVED", "REJECTED", "CANCELLED"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_replacement_request_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("requested_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_production_replacement_request_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "REJECTED"), _negated=True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("decision_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_replacement_request_rejected_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "CANCELLED"), ("cancelled_at__isnull", False)),
                                models.Q(
                                    models.Q(("status", "CANCELLED"), _negated=True),
                                    ("cancelled_at__isnull", True),
                                ),
                                _connector="OR",
                            ),
                            models.Q(
                                models.Q(("cancelled_at__isnull", True), ("cancelled_by__isnull", True)),
                                models.Q(("cancelled_at__isnull", False), ("cancelled_by__isnull", False)),
                                _connector="OR",
                            ),
                        ),
                        name="ck_production_replacement_request_cancelled",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_replacement_request_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ReplacementScrap",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "replacement_request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.replacementrequest",
                    ),
                ),
                (
                    "ledger_entry",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.quantityledgerentry",
                    ),
                ),
                ("qty", models.IntegerField()),
            ],
            options={
                "db_table": "production_replacement_request_scrap",
                "indexes": [models.Index(fields=["ledger_entry"], name="ix_prrs_ledger_entry")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("replacement_request", "ledger_entry"),
                        name="uq_production_replacement_request_scrap",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)),
                        name="ck_production_replacement_request_scrap_qty_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ReplacementAllowance",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "replacement_request",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.replacementrequest",
                    ),
                ),
                (
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                ("qty", models.IntegerField()),
            ],
            options={
                "db_table": "production_replacement_request_allowance",
                "indexes": [models.Index(fields=["batch_operation"], name="ix_prra_batch_operation")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("replacement_request", "batch_operation"),
                        name="uq_production_replacement_request_allowance",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)),
                        name="ck_production_replacement_request_allowance_qty_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="FgReceiptMirror",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("receipt_id", models.UUIDField(db_comment="PHASE_09 id; no table yet, so no foreign key")),
                (
                    "work_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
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
                    "qc_release_id",
                    models.UUIDField(db_comment="PHASE_08 id; no table yet, so no foreign key"),
                ),
                (
                    "disposition_id",
                    models.UUIDField(db_comment="PHASE_08 id; no table yet, so no foreign key"),
                ),
                ("qty", models.IntegerField()),
                (
                    "transaction",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
                ("received_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "reversal_id",
                    models.UUIDField(
                        blank=True, db_comment="PHASE_09 id; no table yet, so no foreign key", null=True
                    ),
                ),
                ("reversal_reason", models.CharField(blank=True, max_length=500, null=True)),
                (
                    "reversal_transaction",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
                ("reversed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "production_fg_receipt",
                "indexes": [
                    models.Index(fields=["work_batch"], name="ix_pfg_work_batch"),
                    models.Index(fields=["qc_submission"], name="ix_pfg_qc_submission"),
                    models.Index(fields=["disposition_id"], name="ix_pfg_disposition_id"),
                    models.Index(fields=["transaction"], name="ix_pfg_transaction"),
                    models.Index(fields=["reversal_transaction"], name="ix_pfg_reversal_transaction"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("receipt_id",), name="uq_production_fg_receipt_receipt"),
                    models.UniqueConstraint(
                        fields=("receipt_id", "work_batch"), name="uq_production_fg_receipt_batch"
                    ),
                    models.UniqueConstraint(
                        fields=("reversal_id",), name="uq_production_fg_receipt_reversal"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gte", 1)), name="ck_production_fg_receipt_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("reversal_id__isnull", True),
                                ("reversal_reason__isnull", True),
                                ("reversal_transaction__isnull", True),
                                ("reversed_at__isnull", True),
                            ),
                            models.Q(
                                ("reversal_id__isnull", False),
                                ("reversal_reason__isnull", False),
                                ("reversal_transaction__isnull", False),
                                ("reversed_at__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_fg_receipt_reversal_whole",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("reversal_reason__isnull", True),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reversal_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_fg_receipt_reversal_reason",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ShiftHandoverLine",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "handover",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.shifthandover",
                    ),
                ),
                (
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                ("ready_qty", models.IntegerField()),
                ("rework_open_qty", models.IntegerField()),
                ("qc_undecided_qty", models.IntegerField()),
                ("counted_qty", models.IntegerField(blank=True, null=True)),
            ],
            options={
                "db_table": "production_shift_handover_line",
                "indexes": [models.Index(fields=["batch_operation"], name="ix_pshl_batch_operation")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("handover", "batch_operation"),
                        name="uq_production_shift_handover_line_operation",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("qc_undecided_qty__gte", 0), ("ready_qty__gte", 0), ("rework_open_qty__gte", 0)
                        ),
                        name="ck_production_shift_handover_line_figures",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("counted_qty__isnull", True), ("counted_qty__gte", 0), _connector="OR"
                        ),
                        name="ck_production_shift_handover_line_counted",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ProductionDowntime",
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
                    "line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.lineinstance",
                    ),
                ),
                (
                    "station",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionstation",
                    ),
                ),
                (
                    "activity",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionactivity",
                    ),
                ),
                (
                    "reason_code",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionreasoncode",
                    ),
                ),
                (
                    "machine_downtime",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.downtime",
                    ),
                ),
                ("started_at", models.DateTimeField()),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("OPEN", "OPEN"),
                            ("RESOLVED", "RESOLVED"),
                            ("CANCELLED", "CANCELLED"),
                            ("VOIDED", "VOIDED"),
                        ],
                        db_default="OPEN",
                        max_length=20,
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
                ("note", models.CharField(blank=True, db_default="", max_length=500)),
                ("late_reason", models.CharField(blank=True, db_default="", max_length=500)),
                (
                    "voided_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("voided_at", models.DateTimeField(blank=True, null=True)),
                ("void_reason", models.CharField(blank=True, db_default="", max_length=500)),
            ],
            options={
                "db_table": "production_downtime",
                "indexes": [
                    models.Index(fields=["line", "status"], name="ix_pdt_line_status"),
                    models.Index(fields=["station"], name="ix_pdt_station"),
                    models.Index(fields=["activity"], name="ix_pdt_activity"),
                    models.Index(fields=["reason_code"], name="ix_pdt_reason_code"),
                    models.Index(fields=["machine_downtime"], name="ix_pdt_machine_downtime"),
                    models.Index(fields=["recorded_by"], name="ix_pdt_recorded_by"),
                    models.Index(fields=["voided_by"], name="ix_pdt_voided_by"),
                    models.Index(fields=["created_by"], name="ix_pdt_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pdt_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "RESOLVED", "CANCELLED", "VOIDED"])),
                        name="ck_production_downtime_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("ended_at__isnull", True),
                            ("ended_at__gt", models.F("started_at")),
                            _connector="OR",
                        ),
                        name="ck_production_downtime_interval",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status__in", ["RESOLVED", "VOIDED"]), ("ended_at__isnull", False)),
                            models.Q(
                                models.Q(("status__in", ["RESOLVED", "VOIDED"]), _negated=True),
                                ("ended_at__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_downtime_ended",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("late_reason", ""),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("late_reason"), 3
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_downtime_late",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(("status", "VOIDED"), _negated=True),
                                ("void_reason", ""),
                                ("voided_at__isnull", True),
                                ("voided_by__isnull", True),
                            ),
                            models.Q(
                                ("status", "VOIDED"),
                                ("voided_at__isnull", False),
                                ("voided_by__isnull", False),
                                models.Q(("late_reason", ""), _negated=True),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("void_reason"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_downtime_voided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_downtime_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="StationOperation",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "station",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionstation",
                    ),
                ),
                (
                    "operation_template",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.operationtemplate",
                    ),
                ),
            ],
            options={
                "db_table": "production_station_operation",
                "indexes": [models.Index(fields=["operation_template"], name="ix_pstno_operation_template")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("station", "operation_template"), name="uq_production_station_operation"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="TerminalDevice",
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
                ("device_no", models.CharField(max_length=32)),
                ("title_fa", models.CharField(max_length=200)),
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
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "ACTIVE"), ("REVOKED", "REVOKED")],
                        db_default="ACTIVE",
                        max_length=20,
                    ),
                ),
                ("last_seen_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "production_terminal_device",
                "indexes": [
                    models.Index(fields=["line"], name="ix_ptd_line"),
                    models.Index(fields=["created_by"], name="ix_ptd_created_by"),
                    models.Index(fields=["updated_by"], name="ix_ptd_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("device_no",), name="uq_production_terminal_device_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("device_no", ""), _negated=True),
                            ("device_no", django.db.models.functions.text.Trim("device_no")),
                        ),
                        name="ck_production_terminal_device_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_production_terminal_device_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "REVOKED"])),
                        name="ck_production_terminal_device_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_terminal_device_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="OfflineEvent",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("device_event_id", models.UUIDField()),
                (
                    "device",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.terminaldevice",
                    ),
                ),
                ("device_seq", models.BigIntegerField()),
                (
                    "captured_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("OUTPUT", "OUTPUT"),
                            ("SCRAP", "SCRAP"),
                            ("PAUSE", "PAUSE"),
                            ("RESUME", "RESUME"),
                            ("CLOSE", "CLOSE"),
                        ],
                        max_length=8,
                    ),
                ),
                (
                    "activity",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionactivity",
                    ),
                ),
                ("payload", models.JSONField()),
                ("payload_hash", models.CharField(max_length=64)),
                ("device_time", models.DateTimeField()),
                ("clock_offset_seconds", models.IntegerField()),
                ("corrected_time", models.DateTimeField()),
                ("received_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "result",
                    models.CharField(
                        choices=[("APPLIED", "APPLIED"), ("CONFLICT", "CONFLICT")], max_length=8
                    ),
                ),
                ("reason", models.CharField(blank=True, max_length=40, null=True)),
                (
                    "transaction",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
            ],
            options={
                "db_table": "production_offline_event",
                "indexes": [
                    models.Index(fields=["device", "device_seq"], name="ix_poe_device_seq"),
                    models.Index(fields=["captured_by"], name="ix_poe_captured_by"),
                    models.Index(fields=["activity"], name="ix_poe_activity"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("device_event_id",), name="uq_production_offline_event_id"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("result", "APPLIED")),
                        fields=("device", "device_seq"),
                        name="uq_production_offline_event_seq",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("device_seq__gte", 1)),
                        name="ck_production_offline_event_device_seq_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["OUTPUT", "SCRAP", "PAUSE", "RESUME", "CLOSE"])),
                        name="ck_production_offline_event_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("result__in", ["APPLIED", "CONFLICT"])),
                        name="ck_production_offline_event_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("payload_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_production_offline_event_payload_hash",
                    ),
                    models.UniqueConstraint(
                        fields=("transaction",), name="uq_production_offline_event_posting"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("kind__in", ["OUTPUT", "SCRAP"]),
                                ("result", "APPLIED"),
                                ("transaction__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("kind__in", ["OUTPUT", "SCRAP"]), ("result", "APPLIED"), _negated=True
                                ),
                                ("transaction__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_offline_event_posted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reason__isnull", True), ("result", "APPLIED")),
                            models.Q(
                                ("reason__isnull", False),
                                ("reason__regex", "^[A-Z][A-Z0-9_-]{1,39}$"),
                                ("result", "CONFLICT"),
                                ("transaction__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_offline_event_conflict",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="OfflineConflict",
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
                    "offline_event",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.offlineevent",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("OPEN", "OPEN"), ("APPLIED", "APPLIED"), ("DISCARDED", "DISCARDED")],
                        db_default="OPEN",
                        max_length=20,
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
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("resolution_reason", models.CharField(blank=True, max_length=500, null=True)),
                ("applied_qty", models.IntegerField(blank=True, null=True)),
                (
                    "transaction",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
            ],
            options={
                "db_table": "production_offline_conflict",
                "indexes": [
                    models.Index(
                        condition=models.Q(("status", "OPEN")), fields=["offline_event"], name="ix_poc_open"
                    ),
                    models.Index(fields=["resolved_by"], name="ix_poc_resolved_by"),
                    models.Index(fields=["created_by"], name="ix_poc_created_by"),
                    models.Index(fields=["updated_by"], name="ix_poc_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("offline_event",), name="uq_production_offline_conflict_event"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "APPLIED", "DISCARDED"])),
                        name="ck_production_offline_conflict_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("resolved_at__isnull", True),
                                ("resolved_by__isnull", True),
                                ("status", "OPEN"),
                            ),
                            models.Q(
                                models.Q(("status", "OPEN"), _negated=True),
                                ("resolution_reason__isnull", False),
                                ("resolved_at__isnull", False),
                                ("resolved_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("resolution_reason"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_offline_conflict_resolved",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status", "APPLIED"),
                            models.Q(("applied_qty__isnull", True), ("transaction__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_production_offline_conflict_applied",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("applied_qty__isnull", True), ("transaction__isnull", True)),
                            models.Q(("applied_qty__isnull", False), ("transaction__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_offline_conflict_posted",
                    ),
                    models.UniqueConstraint(
                        fields=("transaction",), name="uq_production_offline_conflict_posting"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("applied_qty__isnull", True), ("applied_qty__gte", 1), _connector="OR"
                        ),
                        name="ck_production_offline_conflict_qty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_offline_conflict_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaintenanceOrder",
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
                    "machine",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.machine",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[("REPAIR", "REPAIR"), ("PLANNED_SERVICE", "PLANNED_SERVICE")], max_length=20
                    ),
                ),
                (
                    "machine_downtime",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.downtime",
                    ),
                ),
                ("due_on", models.DateField(blank=True, null=True)),
                ("description", models.CharField(max_length=1000)),
                (
                    "status",
                    models.CharField(
                        choices=[("OPEN", "OPEN"), ("DONE", "DONE"), ("CANCELLED", "CANCELLED")],
                        db_default="OPEN",
                        max_length=20,
                    ),
                ),
                (
                    "opened_by",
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
                ("result_note", models.CharField(blank=True, db_default="", max_length=1000)),
            ],
            options={
                "db_table": "maintenance_order",
                "indexes": [
                    models.Index(fields=["machine", "status"], name="ix_mord_machine_status"),
                    models.Index(fields=["machine_downtime"], name="ix_mord_machine_downtime"),
                    models.Index(fields=["opened_by"], name="ix_mord_opened_by"),
                    models.Index(fields=["closed_by"], name="ix_mord_closed_by"),
                    models.Index(fields=["created_by"], name="ix_mord_created_by"),
                    models.Index(fields=["updated_by"], name="ix_mord_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("order_no",), name="uq_maintenance_order_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("order_no", ""), _negated=True),
                            ("order_no", django.db.models.functions.text.Trim("order_no")),
                        ),
                        name="ck_maintenance_order_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("description"), 3
                            )
                        ),
                        name="ck_maintenance_order_description",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["REPAIR", "PLANNED_SERVICE"])),
                        name="ck_maintenance_order_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "DONE", "CANCELLED"])),
                        name="ck_maintenance_order_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("closed_at__isnull", True), ("closed_by__isnull", True), ("status", "OPEN")
                            ),
                            models.Q(
                                models.Q(("status", "OPEN"), _negated=True),
                                ("closed_at__isnull", False),
                                ("closed_by__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("result_note"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_maintenance_order_closed",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("closed_at__isnull", True),
                            ("closed_at__gte", models.F("created_at")),
                            _connector="OR",
                        ),
                        name="ck_maintenance_order_closed_after_opened",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_maintenance_order_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SparePartNeed",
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
                    "maintenance_order",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.maintenanceorder",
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
                ("description", models.CharField(max_length=300)),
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
                ("supply_reference", models.CharField(blank=True, max_length=64, null=True)),
            ],
            options={
                "db_table": "maintenance_spare_part_need",
                "indexes": [
                    models.Index(fields=["maintenance_order"], name="ix_mspn_maintenance_order"),
                    models.Index(fields=["material"], name="ix_mspn_material"),
                    models.Index(fields=["uom"], name="ix_mspn_uom"),
                    models.Index(fields=["created_by"], name="ix_mspn_created_by"),
                    models.Index(fields=["updated_by"], name="ix_mspn_updated_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_maintenance_spare_part_need_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("description", ""), _negated=True),
                            ("description", django.db.models.functions.text.Trim("description")),
                        ),
                        name="ck_maintenance_spare_part_need_description",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_maintenance_spare_part_need_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MeasuringInstrument",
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
                ("instrument_no", models.CharField(max_length=32)),
                ("title_fa", models.CharField(max_length=200)),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "ACTIVE"), ("RETIRED", "RETIRED")],
                        db_default="ACTIVE",
                        max_length=20,
                    ),
                ),
            ],
            options={
                "db_table": "maintenance_instrument",
                "indexes": [
                    models.Index(fields=["created_by"], name="ix_mins_created_by"),
                    models.Index(fields=["updated_by"], name="ix_mins_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("instrument_no",), name="uq_maintenance_instrument_no"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("instrument_no", ""), _negated=True),
                            ("instrument_no", django.db.models.functions.text.Trim("instrument_no")),
                        ),
                        name="ck_maintenance_instrument_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("title_fa", ""), _negated=True),
                            ("title_fa", django.db.models.functions.text.Trim("title_fa")),
                        ),
                        name="ck_maintenance_instrument_title",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                        name="ck_maintenance_instrument_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_maintenance_instrument_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalibrationRecord",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "instrument",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.measuringinstrument",
                    ),
                ),
                ("calibrated_on", models.DateField()),
                ("valid_until", models.DateField(blank=True, null=True)),
                (
                    "certificate_document_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.documentrevision",
                    ),
                ),
                ("result", models.CharField(choices=[("PASS", "PASS"), ("FAIL", "FAIL")], max_length=8)),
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
                "db_table": "maintenance_calibration_record",
                "indexes": [
                    models.Index(fields=["instrument", "calibrated_on"], name="ix_mcal_instrument_day"),
                    models.Index(
                        fields=["certificate_document_revision"], name="ix_mcal_certificate_document_r"
                    ),
                    models.Index(fields=["recorded_by"], name="ix_mcal_recorded_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("result__in", ["PASS", "FAIL"])),
                        name="ck_maintenance_calibration_record_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("result", "PASS"),
                                ("valid_until__gte", models.F("calibrated_on")),
                                ("valid_until__isnull", False),
                            ),
                            models.Q(("result", "FAIL"), ("valid_until__isnull", True)),
                            _connector="OR",
                        ),
                        name="ck_maintenance_calibration_record_validity",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="CalibrationCertificate",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "calibration_record",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.calibrationrecord",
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
                    "attached_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("attached_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
            ],
            options={
                "db_table": "maintenance_calibration_certificate",
                "indexes": [
                    models.Index(fields=["calibration_record"], name="ix_mcert_calibration_record"),
                    models.Index(fields=["attached_by"], name="ix_mcert_attached_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("document_revision",), name="uq_maintenance_calibration_certificate_document"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaintenancePosting",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("posting_key", models.CharField(max_length=128)),
                (
                    "command",
                    models.CharField(
                        choices=[
                            ("OPEN_ORDER", "OPEN_ORDER"),
                            ("ADD_SPARE_PART_NEED", "ADD_SPARE_PART_NEED"),
                            ("REGISTER_INSTRUMENT", "REGISTER_INSTRUMENT"),
                            ("RECORD_CALIBRATION", "RECORD_CALIBRATION"),
                            ("ATTACH_CERTIFICATE", "ATTACH_CERTIFICATE"),
                        ],
                        max_length=32,
                    ),
                ),
                ("content_hash", models.CharField(max_length=64)),
                (
                    "record_id",
                    models.UUIDField(
                        db_comment="The row the command added, by command: maintenance_order, maintenance_spare_part_need, maintenance_instrument, maintenance_calibration_record or maintenance_calibration_certificate (checked by a trigger)."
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
                "db_table": "maintenance_posting",
                "indexes": [
                    models.Index(fields=["recorded_by"], name="ix_mpost_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("posting_key",), name="uq_maintenance_posting_key"),
                    models.UniqueConstraint(fields=("record_id",), name="uq_maintenance_posting_record"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("posting_key", ""), _negated=True),
                            ("posting_key", django.db.models.functions.text.Trim("posting_key")),
                        ),
                        name="ck_maintenance_posting_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "command__in",
                                [
                                    "OPEN_ORDER",
                                    "ADD_SPARE_PART_NEED",
                                    "REGISTER_INSTRUMENT",
                                    "RECORD_CALIBRATION",
                                    "ATTACH_CERTIFICATE",
                                ],
                            )
                        ),
                        name="ck_maintenance_posting_command",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("content_hash__regex", "^[0-9a-f]{64}$")),
                        name="ck_maintenance_posting_content_hash",
                    ),
                ],
            },
        ),
        # part B: material on the floor, linked to the ledger of the warehouse
        migrations.CreateModel(
            name="ProductionMaterialReceipt",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[("PENDING", "PENDING"), ("ACCEPTED", "ACCEPTED"), ("DISPUTED", "DISPUTED")],
                        db_default="PENDING",
                        max_length=12,
                    ),
                ),
                ("accepted_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                ("difference_note", models.CharField(blank=True, db_default="", max_length=500)),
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
                    "stock_ledger_entry",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stockledgerentry",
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
                "db_table": "production_material_receipt",
                "indexes": [
                    models.Index(fields=["serial", "state"], name="ix_pmr_serial_state"),
                    models.Index(fields=["accepted_by"], name="ix_pmr_accepted_by"),
                    models.Index(fields=["created_by"], name="ix_pmr_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pmr_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("stock_ledger_entry",), name="uq_production_material_receipt_issue"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["PENDING", "ACCEPTED", "DISPUTED"])),
                        name="ck_production_material_receipt_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state", "PENDING"),
                                ("accepted_by__isnull", True),
                                ("accepted_qty__isnull", True),
                            ),
                            models.Q(
                                models.Q(("state", "PENDING"), _negated=True),
                                ("accepted_by__isnull", False),
                                ("accepted_qty__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_material_receipt_counted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("accepted_at__isnull", True), ("accepted_by__isnull", True)),
                            models.Q(("accepted_at__isnull", False), ("accepted_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_material_receipt_counted_at",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("accepted_qty__isnull", True), ("accepted_qty__gte", 0), _connector="OR"
                        ),
                        name="ck_production_material_receipt_accepted_qty_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("difference_note", ""), ("state", "DISPUTED"), _connector="OR"),
                        name="ck_production_material_receipt_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_material_receipt_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialReturnRequest",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("as_remnant", models.BooleanField()),
                ("reason", models.CharField(max_length=500)),
                (
                    "status",
                    models.CharField(
                        choices=[("OPEN", "OPEN"), ("POSTED", "POSTED"), ("CANCELLED", "CANCELLED")],
                        db_default="OPEN",
                        max_length=12,
                    ),
                ),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.CharField(blank=True, db_default="", max_length=500)),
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
                    "posted_entry",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.stockledgerentry",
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
                    "transaction",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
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
                    "material_receipt",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionmaterialreceipt",
                    ),
                ),
            ],
            options={
                "db_table": "production_material_return_request",
                "indexes": [
                    models.Index(fields=["material_receipt", "status"], name="ix_pmrr_receipt_status"),
                    models.Index(fields=["requested_by"], name="ix_pmrr_requested_by"),
                    models.Index(fields=["cancelled_by"], name="ix_pmrr_cancelled_by"),
                    models.Index(fields=["created_by"], name="ix_pmrr_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pmrr_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("transaction",), name="uq_production_material_return_request_posting"
                    ),
                    models.UniqueConstraint(
                        fields=("posted_entry",), name="uq_production_material_return_request_entry"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["OPEN", "POSTED", "CANCELLED"])),
                        name="ck_production_material_return_request_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)),
                        name="ck_production_material_return_request_qty_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_production_material_return_request_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "POSTED"), ("posted_entry__isnull", False)),
                            models.Q(
                                models.Q(("status", "POSTED"), _negated=True), ("posted_entry__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_material_return_request_posted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "CANCELLED"), ("cancelled_by__isnull", False)),
                            models.Q(
                                models.Q(("status", "CANCELLED"), _negated=True),
                                ("cancelled_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_material_return_request_cancelled",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("cancelled_at__isnull", True), ("cancelled_by__isnull", True)),
                            models.Q(("cancelled_at__isnull", False), ("cancelled_by__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_production_material_return_request_cancelled_at",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "CANCELLED"),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 3
                                ),
                            ),
                            models.Q(models.Q(("status", "CANCELLED"), _negated=True), ("cancel_reason", "")),
                            _connector="OR",
                        ),
                        name="ck_production_material_return_request_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_material_return_request_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialReceiptBatch",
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
                    "work_batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.workbatch",
                    ),
                ),
                (
                    "material_receipt",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionmaterialreceipt",
                    ),
                ),
            ],
            options={
                "db_table": "production_material_receipt_batch",
                "indexes": [
                    models.Index(fields=["work_batch"], name="ix_pmrb_work_batch"),
                    models.Index(fields=["added_by"], name="ix_pmrb_added_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("material_receipt", "work_batch"), name="uq_production_material_receipt_batch"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialConsumption",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("kind", models.CharField(choices=[("USED", "USED"), ("WASTE", "WASTE")], max_length=8)),
                ("qty", models.DecimalField(decimal_places=6, max_digits=24)),
                ("reason", models.CharField(blank=True, db_default="", max_length=500)),
                ("recorded_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "batch_operation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.batchoperation",
                    ),
                ),
                (
                    "reason_code",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionreasoncode",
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
                    "reverses",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialconsumption",
                    ),
                ),
                (
                    "transaction",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionposting",
                    ),
                ),
                (
                    "material_receipt",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionmaterialreceipt",
                    ),
                ),
            ],
            options={
                "db_table": "production_material_consumption",
                "indexes": [
                    models.Index(fields=["material_receipt"], name="ix_pmc_material_receipt"),
                    models.Index(fields=["batch_operation"], name="ix_pmc_batch_operation"),
                    models.Index(fields=["reason_code"], name="ix_pmc_reason_code"),
                    models.Index(fields=["reverses"], name="ix_pmc_reverses"),
                    models.Index(fields=["recorded_by"], name="ix_pmc_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("transaction",), name="uq_production_material_consumption_posting"
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("reverses__isnull", False)),
                        fields=("reverses",),
                        name="uq_production_material_consumption_reverses_once",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["USED", "WASTE"])),
                        name="ck_production_material_consumption_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_production_material_consumption_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind", "WASTE"), ("reason_code__isnull", False)),
                            models.Q(
                                models.Q(("kind", "WASTE"), _negated=True), ("reason_code__isnull", True)
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_material_consumption_waste",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reverses__isnull", True), ("reason", "")),
                            models.Q(
                                ("reverses__isnull", False),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("reason"), 3
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_production_material_consumption_reversal_reason",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MeasuredMaterial",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "material_group",
                    models.CharField(
                        choices=[("LEATHER", "LEATHER"), ("LINING", "LINING"), ("UPPER", "UPPER")],
                        max_length=8,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "ACTIVE"), ("RETIRED", "RETIRED")],
                        db_default="ACTIVE",
                        max_length=8,
                    ),
                ),
                ("reason", models.CharField(max_length=500)),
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
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materialitem",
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
                "db_table": "production_measured_material",
                "indexes": [
                    models.Index(fields=["material"], name="ix_pmm_material"),
                    models.Index(fields=["created_by"], name="ix_pmm_created_by"),
                    models.Index(fields=["updated_by"], name="ix_pmm_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status", "ACTIVE")),
                        fields=("material",),
                        name="uq_production_measured_material_once",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("material_group__in", ["LEATHER", "LINING", "UPPER"])),
                        name="ck_production_measured_material_material_group",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                        name="ck_production_measured_material_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_production_measured_material_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_production_measured_material_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MaterialCountCorrection",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("correction_no", models.IntegerField()),
                ("qty_before", models.DecimalField(decimal_places=6, max_digits=24)),
                ("note_before", models.CharField(blank=True, db_default="", max_length=500)),
                ("qty_after", models.DecimalField(decimal_places=6, max_digits=24)),
                ("reason", models.CharField(max_length=500)),
                ("corrected_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "corrected_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "material_receipt",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.productionmaterialreceipt",
                    ),
                ),
            ],
            options={
                "db_table": "production_material_count_correction",
                "indexes": [models.Index(fields=["corrected_by"], name="ix_pmcc_corrected_by")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("material_receipt", "correction_no"),
                        name="uq_production_material_count_correction_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("correction_no__gte", 1)),
                        name="ck_production_material_count_correction_correction_no_pos",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("qty_after__gte", 0),
                            ("qty_before__gte", 0),
                            models.Q(("qty_before", models.F("qty_after")), _negated=True),
                        ),
                        name="ck_production_material_count_correction_qty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            )
                        ),
                        name="ck_production_material_count_correction_reason",
                    ),
                ],
            },
        ),
        # the hall screen, DEC-121: no rewrite of a row, the two CHECKs are read once
        migrations.AlterField(
            model_name="user",
            name="account_kind",
            field=models.CharField(
                choices=[
                    ("PERSON", "Personal account"),
                    ("OPERATOR", "Personal shop-floor operator account (internal network only, DEC-052)"),
                    ("DISPLAY", "Hall screen, not a person: one board, internal network only (DEC-121)"),
                ],
                max_length=16,
            ),
        ),
        migrations.RemoveConstraint(model_name="user", name="ck_user_account_kind"),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(("account_kind__in", ["PERSON", "OPERATOR", "DISPLAY"])),
                name="ck_user_account_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("account_kind", "DISPLAY"), _negated=True),
                    ("network_policy", "INTERNAL_ONLY"),
                    _connector="OR",
                ),
                name="ck_user_display_internal_only",
            ),
        ),
    ]
    operations = [InOneStep(operations)]
