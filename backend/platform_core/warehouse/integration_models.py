"""Warehouse integration tables (PHASE_06 / 06.6): the input-signal staging of the warehouse consumer and the
input-need queue (conflict queue) of the warehouse's open work.

* ``warehouse_input_signal`` - one row per upstream event the consumer ``warehouse.material_inputs`` received
  (``delivery`` PROCESSED) or lost to a dead letter (``delivery`` DEAD_LETTERED, written by the compensation
  hook). Append-only staging owned by Warehouse: it records *that* an input of the warehouse changed (kind,
  affected serials) - never a copy of another module's data, never a write to another
  module's table. The freshness read model is derived from it (``warehouse.integration.input_freshness``).
  UNIQUE (source event, delivery): a redelivery never adds a second row (the inbox dedupes first).
* ``warehouse_input_need`` - conflict queue: an upstream change that makes an OPEN separation or a not-closed
  GAP case questionable (serial / order cancelled, order changed, package superseded by a release with another
  BOM, unit conversion retired, input lost to a dead letter) opens ONE need per (reason, target) - partial
  UNIQUE while OPEN, NULLS NOT DISTINCT. Nothing is repaired automatically (compensation = a need): a
  warehouse user cancels / re-creates the separation or handles the GAP with the existing commands and then
  resolves or dismisses the need with a reason. OPEN -> RESOLVED | DISMISSED (terminal; triggers in 0058).

No quantity / price / name column (INV-06-12): ids, codes and times only.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _fk, _json_array, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.schema_common import min_length

EVENT_TYPE_PATTERN = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_-]*)+$"


class WhSignalDelivery(models.TextChoices):
    PROCESSED = "PROCESSED", "Processed by the warehouse consumer"
    DEAD_LETTERED = "DEAD_LETTERED", "Lost to a dead letter (compensation hook)"


class WhSignalKind(models.TextChoices):
    ORDER_RELEASED = "ORDER_RELEASED", "Order released to planning (new demand)"
    ORDER_CHANGED = "ORDER_CHANGED", "Approved order change applied / serial snapshot added"
    ORDER_CANCELLED = "ORDER_CANCELLED", "Order cancelled"
    SERIAL_CANCELLED = "SERIAL_CANCELLED", "Serial cancelled with its line"
    PACKAGE_RELEASED = "PACKAGE_RELEASED", "Technical package released (BOM of a style revision)"
    PACKAGE_SUPERSEDED = "PACKAGE_SUPERSEDED", "Released technical package superseded"
    CONVERSION_APPROVED = "CONVERSION_APPROVED", "Unit conversion factor approved"
    CONVERSION_RETIRED = "CONVERSION_RETIRED", "Unit conversion factor retired"
    MATERIAL_STATUS = "MATERIAL_STATUS", "Material master item lifecycle step"
    SCHEDULE_COMMITTED = "SCHEDULE_COMMITTED", "A schedule version was committed (planning)"
    PROGRAM_VERSION = "PROGRAM_VERSION", "Planning program version approved / superseded (forecast demand)"


class WhSignalScope(models.TextChoices):
    SERIALS = "SERIALS", "Named serials"
    GLOBAL = "GLOBAL", "Not serial-specific"


class WarehouseInputSignal(models.Model):
    """Append-only (trigger 0058). ``serial_ids`` = the serials Warehouse found affected (read-only reads)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_event_id = models.UUIDField()
    delivery = models.CharField(max_length=14, choices=WhSignalDelivery.choices)
    event_type = models.CharField(max_length=150)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.CharField(max_length=64)
    kind = models.CharField(max_length=24, choices=WhSignalKind.choices)
    scope = models.CharField(max_length=8, choices=WhSignalScope.choices)
    serial_ids = models.JSONField(default=list)
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "warehouse_input_signal"
        constraints = [
            UniqueConstraint(fields=["source_event_id", "delivery"], name="uq_warehouse_input_signal_event"),
            status_check("warehouse_input_signal", "delivery", WhSignalDelivery.values),
            status_check("warehouse_input_signal", "kind", WhSignalKind.values),
            status_check("warehouse_input_signal", "scope", WhSignalScope.values),
            CheckConstraint(
                condition=Q(event_type__regex=EVENT_TYPE_PATTERN),
                name="ck_warehouse_input_signal_event_type",
            ),
            CheckConstraint(condition=_json_array("serial_ids"), name="ck_warehouse_input_signal_serials"),
            CheckConstraint(
                condition=~Q(scope=WhSignalScope.GLOBAL) | Q(serial_ids=[]),
                name="ck_warehouse_input_signal_global_no_serial",
            ),
        ]
        indexes = [
            models.Index(fields=["received_at"], name="ix_whisg_received"),
            models.Index(fields=["kind", "received_at"], name="ix_whisg_kind"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.source_event_id} [{self.delivery}]"


class InputNeedReason(models.TextChoices):
    SERIAL_CANCELLED = "SERIAL_CANCELLED", "Serial cancelled"
    ORDER_CANCELLED = "ORDER_CANCELLED", "Order cancelled"
    ORDER_CHANGED = "ORDER_CHANGED", "Order changed"
    PACKAGE_SUPERSEDED = "PACKAGE_SUPERSEDED", "Technical package superseded by a release with another BOM"
    CONVERSION_RETIRED = "CONVERSION_RETIRED", "Unit conversion used by an open line retired"
    INPUT_DELIVERY_FAILED = "INPUT_DELIVERY_FAILED", "An input event was lost to a dead letter"


class InputNeedTarget(models.TextChoices):
    SEPARATION = "SEPARATION", "An OPEN separation"
    GAP_CASE = "GAP_CASE", "A not-closed GAP case"
    GLOBAL = "GLOBAL", "No single record (lost input)"


class InputNeedStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    RESOLVED = "RESOLVED", "Resolved"
    DISMISSED = "DISMISSED", "Dismissed"


class WarehouseInputNeed(models.Model):
    """Conflict queue item of the warehouse (compensation = a need, never an automatic change)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    signal = _fk("platform_core.WarehouseInputSignal")
    reason = models.CharField(max_length=24, choices=InputNeedReason.choices)
    target_type = models.CharField(max_length=12, choices=InputNeedTarget.choices)
    separation = _fk("platform_core.Separation", null=True)
    gap_case = _fk("platform_core.GapCase", null=True)
    serial = _fk("platform_core.Serial", null=True)
    status = models.CharField(max_length=10, choices=InputNeedStatus.choices, db_default=InputNeedStatus.OPEN)
    resolution_note = models.TextField(blank=True, db_default="")
    resolved_by = _user_fk()
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "warehouse_input_need"
        constraints = [
            UniqueConstraint(
                fields=["reason", "target_type", "separation", "gap_case"],
                condition=Q(status=InputNeedStatus.OPEN),
                nulls_distinct=False,
                name="uq_warehouse_input_need_open",
            ),
            status_check("warehouse_input_need", "reason", InputNeedReason.values),
            status_check("warehouse_input_need", "target_type", InputNeedTarget.values),
            status_check("warehouse_input_need", "status", InputNeedStatus.values),
            # the target names exactly its record; a GLOBAL need is only a lost input
            CheckConstraint(
                condition=(
                    Q(target_type=InputNeedTarget.SEPARATION)
                    & Q(separation__isnull=False, gap_case__isnull=True)
                )
                | (
                    Q(target_type=InputNeedTarget.GAP_CASE)
                    & Q(gap_case__isnull=False, separation__isnull=True)
                )
                | (
                    Q(target_type=InputNeedTarget.GLOBAL)
                    & Q(separation__isnull=True, gap_case__isnull=True, serial__isnull=True)
                    & Q(reason=InputNeedReason.INPUT_DELIVERY_FAILED)
                ),
                name="ck_warehouse_input_need_target",
            ),
            # OPEN carries no decision; a closed need names the person, the time and a reason
            CheckConstraint(
                condition=(
                    Q(status=InputNeedStatus.OPEN)
                    & Q(resolved_at__isnull=True, resolved_by__isnull=True)
                    & Q(resolution_note="")
                )
                | (
                    ~Q(status=InputNeedStatus.OPEN)
                    & Q(resolved_at__isnull=False, resolved_by__isnull=False)
                    & Q(min_length("resolution_note", 3))
                ),
                name="ck_warehouse_input_need_closed",
            ),
            _row_version("warehouse_input_need"),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="ix_whind_status"),
            models.Index(fields=["signal"], name="ix_whind_signal"),
            models.Index(fields=["separation"], name="ix_whind_separation"),
            models.Index(fields=["gap_case"], name="ix_whind_gap_case"),
            models.Index(fields=["serial"], name="ix_whind_serial"),
            models.Index(fields=["resolved_by"], name="ix_whind_resolved_by"),
        ]

    def __str__(self) -> str:
        return f"{self.reason} {self.target_type} [{self.status}]"
