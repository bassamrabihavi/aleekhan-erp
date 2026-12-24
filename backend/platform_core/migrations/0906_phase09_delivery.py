"""PHASE_09 / 09.2 part B2 (WORK-AHEAD): the delivery tables of finished goods - generated from
``platform_core/dispatch/delivery_models.py`` and ``stock_models.py``.

TEMPORARY NAME, see ``0900_phase09_dispatch_core``. Five tables (docs/discovery/PHASE_09_DISCOVERY.md section 5): pick,
delivery proof, return with its outcomes, closeout history. The stock tables of 0903 get the return (``return_id`` on
ledger, balance and discrepancy), the pick and the outcome of an entry; ``dispatch_shipment`` gets
``late_entry_reason`` (REV-0979). Triggers and the FK names follow in 0907, the
rollback guard in 0908. Seeds nothing.

Reverse: drops the tables and columns (the 0908 reverse refuses first while anything uses them).
"""

import uuid

import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0905_phase09_fg_stock_rollback_guard"),
    ]

    operations = [
        migrations.CreateModel(
            name="DispatchPick",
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
                    "shipment_line",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dispatchshipmentline",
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
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.fglocation",
                    ),
                ),
                ("qty", models.IntegerField()),
                ("freed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "dispatch_pick",
                "indexes": [
                    models.Index(fields=["qc_release", "location"], name="ix_dpick_release_place"),
                    models.Index(fields=["shipment_line"], name="ix_dpick_shipment_line"),
                    models.Index(fields=["location"], name="ix_dpick_location"),
                    models.Index(fields=["created_by"], name="ix_dpick_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dpick_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("freed_at__isnull", True)),
                        fields=("shipment_line", "qc_release", "location"),
                        name="uq_dispatch_pick_place",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_dispatch_pick_creator_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_dispatch_pick_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_dispatch_pick_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="DispatchDeliveryProof",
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
                    "shipment",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dispatchshipment",
                    ),
                ),
                ("received_on", models.DateField()),
                (
                    "document_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.documentrevision",
                    ),
                ),
                ("receiver_name_masked", models.CharField(blank=True, max_length=100, null=True)),
                ("superseded_at", models.DateTimeField(blank=True, null=True)),
                ("correction_reason", models.CharField(blank=True, max_length=500, null=True)),
                ("results_when_superseded", models.JSONField(blank=True, null=True)),
            ],
            options={
                "db_table": "dispatch_delivery_proof",
                "indexes": [
                    models.Index(fields=["shipment"], name="ix_dproof_shipment"),
                    models.Index(fields=["document_revision"], name="ix_dproof_document_revision"),
                    models.Index(fields=["created_by"], name="ix_dproof_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dproof_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("superseded_at__isnull", True)),
                        fields=("shipment",),
                        name="uq_dispatch_delivery_proof_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_dispatch_delivery_proof_creator_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("receiver_name_masked__isnull", True),
                            models.Q(
                                models.Q(("receiver_name_masked", ""), _negated=True),
                                (
                                    "receiver_name_masked",
                                    django.db.models.functions.text.Trim("receiver_name_masked"),
                                ),
                                ("receiver_name_masked__contains", "*"),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_delivery_proof_receiver_masked",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("correction_reason__isnull", True),
                            models.Q(
                                models.Q(("correction_reason", ""), _negated=True),
                                (
                                    "correction_reason",
                                    django.db.models.functions.text.Trim("correction_reason"),
                                ),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("correction_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("correction_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_delivery_proof_correction_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dispatch_delivery_proof_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="DispatchReturn",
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
                ("return_no", models.CharField(max_length=32)),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("REFUSED", "Refused by the customer at the delivery"),
                            ("AFTER_ACCEPTANCE", "Sent back after the customer accepted it"),
                            ("DISPATCH_ENTRY_ERROR", "A departure recorded by mistake"),
                            ("RECEIPT_ENTRY_ERROR", "A receipt recorded by mistake (the whole receipt)"),
                            (
                                "GRADE_ERROR",
                                "Received rightly, graded wrongly (all goods of the release in the store)",
                            ),
                        ],
                        max_length=20,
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
                    "graded_release",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
                ("qty", models.IntegerField()),
                ("reason", models.CharField(max_length=500)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("AUTHORIZED", "Authorised, not counted yet"),
                            ("RECEIVED_IN_QUARANTINE", "Counted into quarantine, waits for QC"),
                            ("REINSPECTED", "Decided by QC, not posted yet"),
                            ("CLOSED", "Posted, or nothing was found"),
                            (
                                "CANCELLED",
                                "Did not come (after acceptance), or was not refused (corrected result)",
                            ),
                        ],
                        db_default="AUTHORIZED",
                        max_length=22,
                    ),
                ),
                (
                    "authorized_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                ("authorized_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("counted_qty", models.IntegerField(blank=True, null=True)),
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
                ("received_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.CharField(blank=True, max_length=500, null=True)),
            ],
            options={
                "db_table": "dispatch_return",
                "indexes": [
                    models.Index(fields=["serial", "state"], name="ix_dret_serial_state"),
                    models.Index(fields=["shipment_line", "origin"], name="ix_dret_line_origin"),
                    models.Index(fields=["receipt"], name="ix_dret_receipt"),
                    models.Index(fields=["graded_release"], name="ix_dret_graded_release"),
                    models.Index(fields=["authorized_by"], name="ix_dret_authorized_by"),
                    models.Index(fields=["received_by"], name="ix_dret_received_by"),
                    models.Index(fields=["created_by"], name="ix_dret_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dret_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("return_no",), name="uq_dispatch_return_no"),
                    models.UniqueConstraint(
                        condition=models.Q(("receipt__isnull", False)),
                        fields=("receipt",),
                        name="uq_dispatch_return_receipt_once",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("return_no", ""), _negated=True),
                            ("return_no", django.db.models.functions.text.Trim("return_no")),
                        ),
                        name="ck_dispatch_return_no",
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
                        name="ck_dispatch_return_origin",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                [
                                    "AUTHORIZED",
                                    "RECEIVED_IN_QUARANTINE",
                                    "REINSPECTED",
                                    "CLOSED",
                                    "CANCELLED",
                                ],
                            )
                        ),
                        name="ck_dispatch_return_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("origin__in", ["REFUSED", "AFTER_ACCEPTANCE", "DISPATCH_ENTRY_ERROR"]),
                                ("shipment_line__isnull", False),
                                ("graded_release__isnull", True),
                                ("receipt__isnull", True),
                            ),
                            models.Q(
                                ("origin", "RECEIPT_ENTRY_ERROR"),
                                ("receipt__isnull", False),
                                ("graded_release__isnull", True),
                                ("shipment_line__isnull", True),
                            ),
                            models.Q(
                                ("origin", "GRADE_ERROR"),
                                ("graded_release__isnull", False),
                                ("receipt__isnull", True),
                                ("shipment_line__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_origin_reference",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_dispatch_return_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("reason", ""), _negated=True),
                            ("reason", django.db.models.functions.text.Trim("reason")),
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 3
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("reason"), 500
                            ),
                        ),
                        name="ck_dispatch_return_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("created_by__isnull", False), ("created_by", models.F("authorized_by"))
                        ),
                        name="ck_dispatch_return_authorized_by_creator",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("state__in", ["RECEIVED_IN_QUARANTINE", "REINSPECTED", "CLOSED"]),
                                ("counted_qty__isnull", False),
                                ("received_at__isnull", False),
                                ("received_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    ("state__in", ["RECEIVED_IN_QUARANTINE", "REINSPECTED", "CLOSED"]),
                                    _negated=True,
                                ),
                                ("counted_qty__isnull", True),
                                ("received_at__isnull", True),
                                ("received_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_counted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("counted_qty__isnull", True),
                            models.Q(("counted_qty__gte", 0), ("counted_qty__lte", models.F("qty"))),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_counted_within_qty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("received_by__isnull", True),
                            ("origin__in", ["REFUSED", "AFTER_ACCEPTANCE", "DISPATCH_ENTRY_ERROR"]),
                            models.Q(("received_by", models.F("authorized_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_counted_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "CANCELLED"), _negated=True),
                            ("origin__in", ["AFTER_ACCEPTANCE", "REFUSED"]),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_cancel_origin",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("state", "CANCELLED"), ("cancel_reason__isnull", False)),
                            models.Q(
                                models.Q(("state", "CANCELLED"), _negated=True),
                                ("cancel_reason__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_cancelled",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("cancel_reason__isnull", True),
                            models.Q(
                                models.Q(("cancel_reason", ""), _negated=True),
                                ("cancel_reason", django.db.models.functions.text.Trim("cancel_reason")),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_dispatch_return_row_version_pos"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="DispatchReturnOutcome",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "goods_return",
                    models.ForeignKey(
                        db_column="return_id",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dispatchreturn",
                    ),
                ),
                (
                    "disposition",
                    models.CharField(
                        choices=[
                            ("RELEASED", "Good: into storage under the new QC release"),
                            ("REWORK", "Handed to rework"),
                            ("SCRAP", "Handed to scrap"),
                        ],
                        max_length=8,
                    ),
                ),
                ("qty", models.IntegerField()),
                (
                    "new_qc_release",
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
                "db_table": "dispatch_return_outcome",
                "indexes": [
                    models.Index(fields=["goods_return"], name="ix_dretout_goods_return"),
                    models.Index(fields=["new_qc_release"], name="ix_dretout_new_qc_release"),
                    models.Index(fields=["to_location"], name="ix_dretout_to_location"),
                    models.Index(fields=["recorded_by"], name="ix_dretout_recorded_by"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("disposition__in", ["RELEASED", "REWORK", "SCRAP"])),
                        name="ck_dispatch_return_outcome_disposition",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_dispatch_return_outcome_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("disposition", "RELEASED"),
                                ("new_qc_release__isnull", False),
                                ("to_location__isnull", False),
                            ),
                            models.Q(
                                models.Q(("disposition", "RELEASED"), _negated=True),
                                ("new_qc_release__isnull", True),
                                ("to_location__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_return_outcome_released",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="DispatchSerialCloseout",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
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
                ("seq", models.IntegerField()),
                (
                    "action",
                    models.CharField(
                        choices=[
                            ("CLOSE", "The full quantity has left and no return is open"),
                            ("REOPEN", "That is not so any more"),
                        ],
                        max_length=6,
                    ),
                ),
                (
                    "cause",
                    models.CharField(
                        choices=[
                            ("DISPATCHED", "Goods left"),
                            ("RETURN_OPENED", "A return was authorised"),
                            ("RETURN_CANCELLED", "A return was cancelled"),
                            ("RETURN_CLOSED", "A return was closed"),
                            ("GOODS_REFUSED", "The customer refused goods"),
                            ("GOODS_LOST", "Goods were lost"),
                            ("ORDER_QTY_CHANGED", "The ordered quantity changed"),
                            ("RESULT_CORRECTED", "A result of the delivery was corrected"),
                        ],
                        max_length=17,
                    ),
                ),
                ("ordered_qty", models.IntegerField()),
                ("in_transit_qty", models.IntegerField()),
                ("delivered_qty", models.IntegerField()),
                ("open_returns", models.IntegerField()),
                (
                    "triggered_by",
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
                "db_table": "dispatch_serial_closeout",
                "indexes": [models.Index(fields=["triggered_by"], name="ix_dclose_triggered_by")],
                "constraints": [
                    models.UniqueConstraint(fields=("serial", "seq"), name="uq_dispatch_serial_closeout_seq"),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("action", "CLOSE"),
                                (
                                    "cause__in",
                                    [
                                        "DISPATCHED",
                                        "RETURN_CANCELLED",
                                        "RETURN_CLOSED",
                                        "ORDER_QTY_CHANGED",
                                        "RESULT_CORRECTED",
                                    ],
                                ),
                            ),
                            models.Q(
                                ("action", "REOPEN"),
                                (
                                    "cause__in",
                                    ["RETURN_OPENED", "GOODS_REFUSED", "GOODS_LOST", "ORDER_QTY_CHANGED"],
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_serial_closeout_cause",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="dispatchshipment",
            name="late_entry_reason",
            field=models.CharField(blank=True, max_length=500, null=True),
        ),
        migrations.AddConstraint(
            model_name="dispatchshipment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("late_entry_reason__isnull", True),
                    models.Q(
                        models.Q(("late_entry_reason", ""), _negated=True),
                        ("late_entry_reason", django.db.models.functions.text.Trim("late_entry_reason")),
                        django.db.models.lookups.GreaterThanOrEqual(
                            django.db.models.functions.text.Length("late_entry_reason"), 3
                        ),
                        django.db.models.lookups.LessThanOrEqual(
                            django.db.models.functions.text.Length("late_entry_reason"), 500
                        ),
                        ("state__in", ["DISPATCHED", "CUSTOMER_RECEIVED", "RETURN_PENDING", "RECONCILED"]),
                    ),
                    _connector="OR",
                ),
                name="ck_dispatch_shipment_late_entry_reason",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="fgstockledgerentry",
            name="ck_fg_stock_ledger_kind_shape",
        ),
        migrations.RemoveConstraint(
            model_name="fgstockledgerentry",
            name="uq_fg_stock_ledger_receipt_once",
        ),
        migrations.AlterField(
            model_name="fgreceiptdiscrepancy",
            name="resolution",
            field=models.CharField(
                blank=True,
                choices=[
                    ("RECOUNTED", "Counted again"),
                    ("GOODS_FOUND", "The goods were found"),
                    ("CONFIRMED_MISSING", "Confirmed missing"),
                    ("SPOILED_AFTER_RELEASE", "Spoiled between the release and the store"),
                    ("RECEIPT_RETURNED", "The receipt was sent back (system only)"),
                ],
                max_length=21,
                null=True,
            ),
        ),
        # AlterField would create the foreign key again and lose the name that 0904 gave it
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="ALTER TABLE public.fg_stock_balance ALTER COLUMN qc_release_id DROP NOT NULL",
                    reverse_sql="ALTER TABLE public.fg_stock_balance ALTER COLUMN qc_release_id SET NOT NULL",
                ),
            ],
            state_operations=[
                migrations.AlterField(
                    model_name="fgstockbalance",
                    name="qc_release",
                    field=models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityreleaserecord",
                    ),
                ),
            ],
        ),
        migrations.AddField(
            model_name="fgstockledgerentry",
            name="pick",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dispatchpick",
            ),
        ),
        migrations.AddField(
            model_name="fgreceiptdiscrepancy",
            name="goods_return",
            field=models.ForeignKey(
                blank=True,
                db_column="return_id",
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dispatchreturn",
            ),
        ),
        migrations.AddField(
            model_name="fgstockbalance",
            name="goods_return",
            field=models.ForeignKey(
                blank=True,
                db_column="return_id",
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dispatchreturn",
            ),
        ),
        migrations.AddField(
            model_name="fgstockledgerentry",
            name="goods_return",
            field=models.ForeignKey(
                blank=True,
                db_column="return_id",
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dispatchreturn",
            ),
        ),
        migrations.AddIndex(
            model_name="fgreceiptdiscrepancy",
            index=models.Index(fields=["goods_return"], name="ix_fgdis_goods_return"),
        ),
        migrations.RemoveConstraint(
            model_name="fgreceiptdiscrepancy",
            name="uq_fg_receipt_discrepancy_one_open",
        ),
        migrations.AddConstraint(
            model_name="fgreceiptdiscrepancy",
            constraint=models.UniqueConstraint(
                condition=models.Q(("state", "OPEN"), ("goods_return__isnull", True)),
                fields=("qc_release",),
                name="uq_fg_receipt_discrepancy_one_open",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgreceiptdiscrepancy",
            constraint=models.UniqueConstraint(
                condition=models.Q(("goods_return__isnull", False)),
                fields=("goods_return",),
                name="uq_fg_receipt_discrepancy_return",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgstockbalance",
            constraint=models.UniqueConstraint(
                fields=("goods_return", "location"), name="uq_fg_stock_balance_return_place"
            ),
        ),
        migrations.AddConstraint(
            model_name="fgstockbalance",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("qc_release__isnull", False), ("goods_return__isnull", True)),
                    models.Q(
                        ("qc_release__isnull", True), ("goods_return__isnull", False), ("picked_qty", 0)
                    ),
                    _connector="OR",
                ),
                name="ck_fg_stock_balance_release_or_return",
            ),
        ),
        migrations.AddField(
            model_name="fgstockledgerentry",
            name="return_outcome",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.dispatchreturnoutcome",
            ),
        ),
        migrations.AddIndex(
            model_name="fgstockledgerentry",
            index=models.Index(fields=["pick"], name="ix_fgled_pick"),
        ),
        migrations.AddIndex(
            model_name="fgstockledgerentry",
            index=models.Index(fields=["goods_return"], name="ix_fgled_goods_return"),
        ),
        migrations.AddIndex(
            model_name="fgstockledgerentry",
            index=models.Index(fields=["return_outcome"], name="ix_fgled_return_outcome"),
        ),
        migrations.AddConstraint(
            model_name="fgstockledgerentry",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("kind", "RECEIPT"),
                        ("qc_release__isnull", False),
                        ("receipt__isnull", False),
                        ("to_location__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("from_location__isnull", True),
                        ("goods_return__isnull", True),
                        ("pick__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                    ),
                    models.Q(
                        ("kind", "MOVE"),
                        ("from_location__isnull", False),
                        ("qc_release__isnull", False),
                        ("to_location__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("goods_return__isnull", True),
                        ("pick__isnull", True),
                        ("receipt__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                    ),
                    models.Q(
                        ("kind", "COUNT_IN"),
                        ("count_line__isnull", False),
                        ("qc_release__isnull", False),
                        ("to_location__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("from_location__isnull", True),
                        ("goods_return__isnull", True),
                        ("pick__isnull", True),
                        ("receipt__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                    ),
                    models.Q(
                        ("kind", "COUNT_OUT"),
                        ("count_line__isnull", False),
                        ("from_location__isnull", False),
                        ("qc_release__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("goods_return__isnull", True),
                        ("pick__isnull", True),
                        ("receipt__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                        ("to_location__isnull", True),
                    ),
                    models.Q(
                        ("kind", "RECEIPT_RETURN"),
                        ("from_location__isnull", False),
                        ("goods_return__isnull", False),
                        ("qc_release__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("pick__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                        ("to_location__isnull", True),
                    ),
                    models.Q(
                        ("kind", "DISPATCH"),
                        ("from_location__isnull", False),
                        ("pick__isnull", False),
                        ("qc_release__isnull", False),
                        ("shipment_line__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("goods_return__isnull", True),
                        ("receipt__isnull", True),
                        ("return_outcome__isnull", True),
                        ("to_location__isnull", True),
                    ),
                    models.Q(
                        ("kind", "ISSUE_REWORK"),
                        ("blocked_disposition__isnull", False),
                        ("from_location__isnull", False),
                        ("qc_release__isnull", False),
                        ("count_line__isnull", True),
                        ("goods_return__isnull", True),
                        ("pick__isnull", True),
                        ("receipt__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                        ("to_location__isnull", True),
                    ),
                    models.Q(
                        ("kind", "ISSUE_SCRAP"),
                        ("blocked_disposition__isnull", False),
                        ("from_location__isnull", False),
                        ("qc_release__isnull", False),
                        ("count_line__isnull", True),
                        ("goods_return__isnull", True),
                        ("pick__isnull", True),
                        ("receipt__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                        ("to_location__isnull", True),
                    ),
                    models.Q(
                        ("kind", "RETURN_IN"),
                        ("goods_return__isnull", False),
                        ("to_location__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("from_location__isnull", True),
                        ("pick__isnull", True),
                        ("qc_release__isnull", True),
                        ("receipt__isnull", True),
                        ("return_outcome__isnull", True),
                        ("shipment_line__isnull", True),
                    ),
                    models.Q(
                        ("kind", "RETURN_RELEASED"),
                        ("from_location__isnull", False),
                        ("goods_return__isnull", False),
                        ("qc_release__isnull", False),
                        ("return_outcome__isnull", False),
                        ("to_location__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("pick__isnull", True),
                        ("receipt__isnull", True),
                        ("shipment_line__isnull", True),
                    ),
                    models.Q(
                        ("kind", "RETURN_REWORK"),
                        ("from_location__isnull", False),
                        ("goods_return__isnull", False),
                        ("return_outcome__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("pick__isnull", True),
                        ("qc_release__isnull", True),
                        ("receipt__isnull", True),
                        ("shipment_line__isnull", True),
                        ("to_location__isnull", True),
                    ),
                    models.Q(
                        ("kind", "RETURN_SCRAP"),
                        ("from_location__isnull", False),
                        ("goods_return__isnull", False),
                        ("return_outcome__isnull", False),
                        ("blocked_disposition__isnull", True),
                        ("count_line__isnull", True),
                        ("pick__isnull", True),
                        ("qc_release__isnull", True),
                        ("receipt__isnull", True),
                        ("shipment_line__isnull", True),
                        ("to_location__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="ck_fg_stock_ledger_kind_shape",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgstockledgerentry",
            constraint=models.UniqueConstraint(
                condition=models.Q(("kind", "RECEIPT")),
                fields=("receipt",),
                name="uq_fg_stock_ledger_receipt_once",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgstockledgerentry",
            constraint=models.UniqueConstraint(
                condition=models.Q(("kind", "RECEIPT_RETURN")),
                fields=("goods_return", "from_location"),
                name="uq_fg_stock_ledger_sent_back_once",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgstockledgerentry",
            constraint=models.UniqueConstraint(
                condition=models.Q(("kind", "RETURN_IN")),
                fields=("goods_return",),
                name="uq_fg_stock_ledger_return_in_once",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgstockledgerentry",
            constraint=models.UniqueConstraint(
                condition=models.Q(("pick__isnull", False)),
                fields=("shipment_line", "pick"),
                name="uq_fg_stock_ledger_pick_once",
            ),
        ),
        migrations.AddConstraint(
            model_name="fgstockledgerentry",
            constraint=models.UniqueConstraint(
                condition=models.Q(("return_outcome__isnull", False)),
                fields=("return_outcome",),
                name="uq_fg_stock_ledger_outcome_once",
            ),
        ),
    ]
