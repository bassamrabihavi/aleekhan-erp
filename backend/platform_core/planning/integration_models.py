"""Planning integration tables (PHASE_05 / 05.6): the input-signal staging of the planning consumer and the
repair-need queue of the committed schedule.

* ``planning_input_signal`` - one row per upstream event the consumer ``planning.input_freshness`` received
  (``delivery`` PROCESSED) or lost to a dead letter (``delivery`` DEAD_LETTERED, written by the compensation
  hook). Append-only staging owned by Planning: it records *that* an input of planning changed (kind, affected
  serials, the COMMITTED version at receipt, whether that version is affected) - never a copy of another
  module's data, never a write to another module's table. Freshness of a run / of the committed schedule is
  derived from it (``planning.integration.input_freshness``). UNIQUE (source event, delivery): a redelivery
  never adds a second row (the inbox dedupes first).
* ``planning_repair_need`` - conflict queue of the committed schedule: an upstream change that makes the
  COMMITTED version invalid for a serial (serial / order cancelled, order changed, package or standard
  superseded, standard flagged for revalidation, input lost to a dead letter) opens ONE need per (version,
  reason, serial) - partial UNIQUE while OPEN, NULLS NOT DISTINCT. The schedule is never repaired
  automatically (compensation = raise a need): a planner starts a REPAIR scenario or dismisses the need with a
  reason; when a new version is committed every OPEN need of the superseded version is closed
  (``VERSION_SUPERSEDED``) and, if it still applies to the new version, carried over to a new row
  (``carried_from``). OPEN -> RESOLVED | DISMISSED (terminal; triggers in 0050).

No SWU / cost / quantity / name column (INV-05-14): ids, codes and times only.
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


class SignalDelivery(models.TextChoices):
    PROCESSED = "PROCESSED", "Processed by the planning consumer"
    DEAD_LETTERED = "DEAD_LETTERED", "Lost to a dead letter (compensation hook)"


class SignalKind(models.TextChoices):
    ORDER_RELEASED = "ORDER_RELEASED", "Order released to planning (new firm demand)"
    ORDER_CHANGED = "ORDER_CHANGED", "Approved order change applied / serial snapshot added"
    ORDER_CANCELLED = "ORDER_CANCELLED", "Order cancelled"
    SERIAL_CANCELLED = "SERIAL_CANCELLED", "Serial cancelled with its line"
    PACKAGE_RELEASED = "PACKAGE_RELEASED", "Technical package released"
    PACKAGE_SUPERSEDED = "PACKAGE_SUPERSEDED", "Released technical package superseded"
    STANDARD_PUBLISHED = "STANDARD_PUBLISHED", "Time standard published"
    STANDARD_SUPERSEDED = "STANDARD_SUPERSEDED", "Published time standard superseded"
    STANDARD_REVALIDATION = "STANDARD_REVALIDATION", "Time standard flagged for revalidation"
    TOOL_AVAILABILITY = "TOOL_AVAILABILITY", "Tool copy received / moved (toolroom)"
    TOOL_REVISION = "TOOL_REVISION", "Die / jig / cliche revision approved or superseded"
    TOOL_PROMISE = "TOOL_PROMISE", "Supplier promise for a tool in fabrication"


class SignalScope(models.TextChoices):
    SERIALS = "SERIALS", "Named serials"
    GLOBAL = "GLOBAL", "Any run may be affected (not serial-specific)"


class PlanningInputSignal(models.Model):
    """Append-only (trigger 0050). ``serial_ids`` = the serials Planning found affected (read-only reads)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_event_id = models.UUIDField()
    delivery = models.CharField(max_length=14, choices=SignalDelivery.choices)
    event_type = models.CharField(max_length=150)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.CharField(max_length=64)
    kind = models.CharField(max_length=24, choices=SignalKind.choices)
    scope = models.CharField(max_length=8, choices=SignalScope.choices)
    serial_ids = models.JSONField(default=list)
    schedule_version = _fk("platform_core.ScheduleVersion", null=True)
    committed_impact = models.BooleanField(db_default=False)
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "planning_input_signal"
        constraints = [
            UniqueConstraint(fields=["source_event_id", "delivery"], name="uq_planning_input_signal_event"),
            status_check("planning_input_signal", "delivery", SignalDelivery.values),
            status_check("planning_input_signal", "kind", SignalKind.values),
            status_check("planning_input_signal", "scope", SignalScope.values),
            CheckConstraint(
                condition=Q(event_type__regex=EVENT_TYPE_PATTERN), name="ck_planning_input_signal_event_type"
            ),
            CheckConstraint(condition=_json_array("serial_ids"), name="ck_planning_input_signal_serials"),
            # a GLOBAL signal names no serial; a committed impact needs the version it hit
            CheckConstraint(
                condition=~Q(scope=SignalScope.GLOBAL) | Q(serial_ids=[]),
                name="ck_planning_input_signal_global_no_serial",
            ),
            CheckConstraint(
                condition=Q(committed_impact=False) | Q(schedule_version__isnull=False),
                name="ck_planning_input_signal_impact_version",
            ),
        ]
        indexes = [
            models.Index(fields=["received_at"], name="ix_pisg_received"),
            models.Index(fields=["schedule_version", "received_at"], name="ix_pisg_schedule"),
            models.Index(fields=["kind", "received_at"], name="ix_pisg_kind"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.source_event_id} [{self.delivery}]"


class RepairReason(models.TextChoices):
    SERIAL_CANCELLED = "SERIAL_CANCELLED", "Serial cancelled"
    ORDER_CANCELLED = "ORDER_CANCELLED", "Order cancelled"
    ORDER_CHANGED = "ORDER_CHANGED", "Order changed"
    PACKAGE_SUPERSEDED = "PACKAGE_SUPERSEDED", "Technical package superseded"
    STANDARD_SUPERSEDED = "STANDARD_SUPERSEDED", "Time standard superseded"
    STANDARD_REVALIDATION = "STANDARD_REVALIDATION", "Time standard flagged for revalidation"
    INPUT_DELIVERY_FAILED = "INPUT_DELIVERY_FAILED", "An input event was lost to a dead letter"


class RepairNeedStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    RESOLVED = "RESOLVED", "Resolved"
    DISMISSED = "DISMISSED", "Dismissed"


class RepairResolution(models.TextChoices):
    DECIDED = "DECIDED", "Resolved by a planner (reason recorded)"
    VERSION_SUPERSEDED = (
        "VERSION_SUPERSEDED",
        "Its schedule version was superseded (carried over if it applies)",
    )


class PlanningRepairNeed(models.Model):
    """Conflict queue item of the committed schedule (compensation = a need, never an automatic repair)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule_version = _fk("platform_core.ScheduleVersion")
    signal = _fk("platform_core.PlanningInputSignal")
    serial = _fk("platform_core.Serial", null=True)
    reason = models.CharField(max_length=24, choices=RepairReason.choices)
    status = models.CharField(
        max_length=10, choices=RepairNeedStatus.choices, db_default=RepairNeedStatus.OPEN
    )
    resolution = models.CharField(max_length=20, choices=RepairResolution.choices, null=True, blank=True)
    resolution_note = models.TextField(blank=True, db_default="")
    carried_from = _fk("platform_core.PlanningRepairNeed", null=True)
    resolved_by = _user_fk()
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "planning_repair_need"
        constraints = [
            UniqueConstraint(
                fields=["schedule_version", "reason", "serial"],
                condition=Q(status=RepairNeedStatus.OPEN),
                nulls_distinct=False,
                name="uq_planning_repair_need_open",
            ),
            status_check("planning_repair_need", "reason", RepairReason.values),
            status_check("planning_repair_need", "status", RepairNeedStatus.values),
            CheckConstraint(
                condition=Q(resolution__isnull=True) | Q(resolution__in=RepairResolution.values),
                name="ck_planning_repair_need_resolution_kind",
            ),
            # OPEN carries no decision; a closed need says how and when
            CheckConstraint(
                condition=(
                    Q(status=RepairNeedStatus.OPEN)
                    & Q(resolution__isnull=True, resolved_at__isnull=True, resolved_by__isnull=True)
                    & Q(resolution_note="")
                )
                | (~Q(status=RepairNeedStatus.OPEN) & Q(resolution__isnull=False, resolved_at__isnull=False)),
                name="ck_planning_repair_need_closed",
            ),
            # a planner's decision names the person and a reason; DISMISSED is always a planner's decision;
            # the system close (version superseded) names nobody
            CheckConstraint(
                condition=~Q(resolution=RepairResolution.DECIDED)
                | Q(resolved_by__isnull=False) & Q(min_length("resolution_note", 3)),
                name="ck_planning_repair_need_decided",
            ),
            CheckConstraint(
                condition=~Q(status=RepairNeedStatus.DISMISSED) | Q(resolution=RepairResolution.DECIDED),
                name="ck_planning_repair_need_dismissed",
            ),
            CheckConstraint(
                condition=~Q(resolution=RepairResolution.VERSION_SUPERSEDED)
                | Q(status=RepairNeedStatus.RESOLVED, resolved_by__isnull=True),
                name="ck_planning_repair_need_superseded",
            ),
            CheckConstraint(
                condition=Q(carried_from__isnull=True) | ~Q(carried_from=models.F("id")),
                name="ck_planning_repair_need_not_self",
            ),
            _row_version("planning_repair_need"),
        ]
        indexes = [
            models.Index(fields=["schedule_version", "status"], name="ix_prpn_schedule"),
            models.Index(fields=["signal"], name="ix_prpn_signal"),
            models.Index(fields=["serial"], name="ix_prpn_serial"),
            models.Index(fields=["carried_from"], name="ix_prpn_carried_from"),
            models.Index(fields=["resolved_by"], name="ix_prpn_resolved_by"),
            models.Index(fields=["status", "created_at"], name="ix_prpn_status"),
        ]

    def __str__(self) -> str:
        return f"{self.reason} {self.serial_id} [{self.status}]"
