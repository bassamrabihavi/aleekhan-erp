"""PHASE_09 / 09.2 part A (WORK-AHEAD, the phase is not formally started): the dispatch core tables - generated
from ``platform_core/dispatch/models.py``.

TEMPORARY NAME: the three ``0900``-``0902`` files get the next free numbers when the phases before are accepted
(docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 2).

Five tables (docs/discovery/PHASE_09_DISCOVERY.md section 5, build order part A): finished goods locations, sales
documents with their lines (evidence only, FG-02), shipments with their lines. They need PHASE_02 only. Triggers and
the FK names follow in 0901, the rollback guard in 0902. Seeds nothing: no location, permission, role or grant.

Reverse: drops the tables (the 0902 reverse refuses first while any of them holds a row).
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
        ("platform_core", "0059_phase06_profile_revision_decision_guard"),
    ]

    operations = [
        migrations.CreateModel(
            name="DispatchSalesDocument",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[("MANUAL", "Typed in"), ("RAHKARAN_IMPORT", "Imported from Rahkaran")],
                        max_length=15,
                    ),
                ),
                ("fiscal_year", models.CharField(max_length=4)),
                ("document_no", models.CharField(max_length=64)),
                ("document_no_raw", models.CharField(max_length=64)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("ENTERED", "Entered (its author can still correct it)"),
                            ("MATCHED", "Matched to a shipment by a second person (content frozen for good)"),
                            ("CONFLICT", "The same number arrived with other content: not usable"),
                            ("CANCELLED", "Cancelled"),
                        ],
                        db_default="ENTERED",
                        max_length=9,
                    ),
                ),
                ("matched_at", models.DateTimeField(blank=True, null=True)),
                ("cancel_reason", models.CharField(blank=True, max_length=500, null=True)),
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
                    "entered_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "matched_by",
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
                "db_table": "dispatch_sales_document",
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("state", "CANCELLED"), _negated=True),
                        fields=("fiscal_year", "document_no"),
                        name="uq_dispatch_sales_document_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source__in", ["MANUAL", "RAHKARAN_IMPORT"])),
                        name="ck_dispatch_sales_document_source",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("state__in", ["ENTERED", "MATCHED", "CONFLICT", "CANCELLED"])),
                        name="ck_dispatch_sales_document_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("fiscal_year__regex", "^[0-9]{4}$")),
                        name="ck_dispatch_sales_document_year",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("document_no", ""), _negated=True),
                            models.Q(
                                (
                                    "document_no__regex",
                                    "[a-z\\s\\u001C-\\u001F\\u0085\\u00A0\\u1680\\u2000-\\u200F\\u2028-\\u202F\\u205F\\u2066-\\u2069\\u3000\\uFEFF\\u0660-\\u0669\\u06F0-\\u06F9\\u0643\\u0649\\u064A]",
                                ),
                                _negated=True,
                            ),
                        ),
                        name="ck_dispatch_sales_document_no_normalised",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("document_no_raw", ""), _negated=True),
                            ("document_no_raw", django.db.models.functions.text.Trim("document_no_raw")),
                        ),
                        name="ck_dispatch_sales_document_no_raw",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("created_by__isnull", False), ("created_by", models.F("entered_by"))
                        ),
                        name="ck_dispatch_sales_document_entered_by_creator",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("matched_by__isnull", True),
                            models.Q(("matched_by", models.F("entered_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_dispatch_sales_document_matched_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("matched_at__isnull", True),
                                ("matched_by__isnull", True),
                                models.Q(("state", "MATCHED"), _negated=True),
                            ),
                            models.Q(
                                ("matched_at__isnull", False),
                                ("matched_by__isnull", False),
                                models.Q(("state", "ENTERED"), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_sales_document_matched",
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
                        name="ck_dispatch_sales_document_cancelled",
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
                        name="ck_dispatch_sales_document_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dispatch_sales_document_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["customer", "state"], name="ix_dsdoc_customer_state"),
                    models.Index(fields=["entered_by"], name="ix_dsdoc_entered_by"),
                    models.Index(fields=["matched_by"], name="ix_dsdoc_matched_by"),
                    models.Index(fields=["created_by"], name="ix_dsdoc_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dsdoc_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="DispatchSalesDocumentLine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("line_no", models.IntegerField()),
                ("qty", models.IntegerField()),
                ("drawn_qty", models.IntegerField(db_default=0)),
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
                    "sales_document",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dispatchsalesdocument",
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
                "db_table": "dispatch_sales_document_line",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("sales_document", "line_no"), name="uq_dispatch_sales_document_line_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_no__gte", 1)), name="ck_dispatch_sales_document_line_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_dispatch_sales_document_line_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("drawn_qty__gte", 0), ("drawn_qty__lte", models.F("qty"))),
                        name="ck_dispatch_sales_document_line_drawn_within_qty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dispatch_sales_document_line_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["serial"], name="ix_dsdocl_serial"),
                    models.Index(fields=["created_by"], name="ix_dsdocl_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dsdocl_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="DispatchShipment",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("shipment_no", models.CharField(max_length=32)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("DRAFT", "DRAFT"),
                            ("DOCUMENT_MATCHED", "DOCUMENT_MATCHED"),
                            ("PICKED", "PICKED"),
                            ("DISPATCHED", "DISPATCHED"),
                            ("CUSTOMER_RECEIVED", "CUSTOMER_RECEIVED"),
                            ("RETURN_PENDING", "RETURN_PENDING"),
                            ("RECONCILED", "RECONCILED"),
                            ("CANCELLED", "CANCELLED"),
                        ],
                        db_default="DRAFT",
                        max_length=17,
                    ),
                ),
                ("planned_date", models.DateField(blank=True, null=True)),
                ("document_matched_at", models.DateTimeField(blank=True, null=True)),
                ("reopen_reason", models.CharField(blank=True, max_length=500, null=True)),
                ("cancel_reason", models.CharField(blank=True, max_length=500, null=True)),
                ("dispatched_at", models.DateTimeField(blank=True, null=True)),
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
                    "dispatched_by",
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
                    "document_matched_by",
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
                "db_table": "dispatch_shipment",
                "constraints": [
                    models.UniqueConstraint(fields=("shipment_no",), name="uq_dispatch_shipment_no"),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_dispatch_shipment_creator_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("shipment_no", ""), _negated=True),
                            ("shipment_no", django.db.models.functions.text.Trim("shipment_no")),
                        ),
                        name="ck_dispatch_shipment_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                [
                                    "DRAFT",
                                    "DOCUMENT_MATCHED",
                                    "PICKED",
                                    "DISPATCHED",
                                    "CUSTOMER_RECEIVED",
                                    "RETURN_PENDING",
                                    "RECONCILED",
                                    "CANCELLED",
                                ],
                            )
                        ),
                        name="ck_dispatch_shipment_state",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("document_matched_at__isnull", True),
                                ("document_matched_by__isnull", True),
                                ("state__in", ["DRAFT", "CANCELLED"]),
                            ),
                            models.Q(
                                ("document_matched_at__isnull", False),
                                ("document_matched_by__isnull", False),
                                models.Q(("state", "DRAFT"), _negated=True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_shipment_document_matched",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                (
                                    "state__in",
                                    ["DISPATCHED", "CUSTOMER_RECEIVED", "RETURN_PENDING", "RECONCILED"],
                                ),
                                ("dispatched_at__isnull", False),
                                ("dispatched_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(
                                    (
                                        "state__in",
                                        ["DISPATCHED", "CUSTOMER_RECEIVED", "RETURN_PENDING", "RECONCILED"],
                                    ),
                                    _negated=True,
                                ),
                                ("dispatched_at__isnull", True),
                                ("dispatched_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_shipment_dispatched",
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
                        name="ck_dispatch_shipment_cancelled",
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
                        name="ck_dispatch_shipment_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("reopen_reason__isnull", True),
                            models.Q(
                                models.Q(("reopen_reason", ""), _negated=True),
                                ("reopen_reason", django.db.models.functions.text.Trim("reopen_reason")),
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("reopen_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("reopen_reason"), 500
                                ),
                                ("state__in", ["DRAFT", "CANCELLED"]),
                            ),
                            _connector="OR",
                        ),
                        name="ck_dispatch_shipment_reopen_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dispatch_shipment_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["customer", "state"], name="ix_dship_customer_state"),
                    models.Index(fields=["state", "planned_date"], name="ix_dship_state_date"),
                    models.Index(fields=["document_matched_by"], name="ix_dship_matched_by"),
                    models.Index(fields=["dispatched_by"], name="ix_dship_dispatched_by"),
                    models.Index(fields=["created_by"], name="ix_dship_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dship_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="DispatchShipmentLine",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("line_no", models.IntegerField()),
                ("qty", models.IntegerField()),
                ("received_qty", models.IntegerField(db_default=0)),
                ("refused_qty", models.IntegerField(db_default=0)),
                ("lost_qty", models.IntegerField(db_default=0)),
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
                    "document_line",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dispatchsalesdocumentline",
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
                    "shipment",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.dispatchshipment",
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
                "db_table": "dispatch_shipment_line",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("shipment", "line_no"), name="uq_dispatch_shipment_line_no"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_dispatch_shipment_line_creator_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("line_no__gte", 1)), name="ck_dispatch_shipment_line_no_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="ck_dispatch_shipment_line_qty_pos"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("received_qty__gte", 0), ("refused_qty__gte", 0), ("lost_qty__gte", 0)
                        ),
                        name="ck_dispatch_shipment_line_results_nonneg",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "qty__gte",
                                django.db.models.expressions.CombinedExpression(
                                    django.db.models.expressions.CombinedExpression(
                                        models.F("received_qty"), "+", models.F("refused_qty")
                                    ),
                                    "+",
                                    models.F("lost_qty"),
                                ),
                            )
                        ),
                        name="ck_dispatch_shipment_line_results_within_qty",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_dispatch_shipment_line_row_version_pos",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["serial"], name="ix_dshipl_serial"),
                    models.Index(fields=["order_line"], name="ix_dshipl_order_line"),
                    models.Index(fields=["document_line"], name="ix_dshipl_document_line"),
                    models.Index(fields=["created_by"], name="ix_dshipl_created_by"),
                    models.Index(fields=["updated_by"], name="ix_dshipl_updated_by"),
                ],
            },
        ),
        migrations.CreateModel(
            name="FgLocation",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("code", models.CharField(max_length=32)),
                ("name_fa", models.CharField(max_length=100)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("STORAGE", "Storage"),
                            ("QUARANTINE", "Quarantine (goods here are never picked)"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Active"), ("RETIRED", "Retired (never deleted)")],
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
                "db_table": "fg_location",
                "constraints": [
                    models.UniqueConstraint(fields=("code",), name="uq_fg_location_code"),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)), name="ck_fg_location_creator_named"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("code", ""), _negated=True),
                            ("code", django.db.models.functions.text.Trim("code")),
                        ),
                        name="ck_fg_location_code",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("name_fa", ""), _negated=True),
                            ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                        ),
                        name="ck_fg_location_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["STORAGE", "QUARANTINE"])),
                        name="ck_fg_location_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["ACTIVE", "RETIRED"])),
                        name="ck_fg_location_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)), name="ck_fg_location_row_version_pos"
                    ),
                ],
                "indexes": [
                    models.Index(fields=["kind", "status"], name="ix_fgloc_kind_status"),
                    models.Index(fields=["created_by"], name="ix_fgloc_created_by"),
                    models.Index(fields=["updated_by"], name="ix_fgloc_updated_by"),
                ],
            },
        ),
    ]
