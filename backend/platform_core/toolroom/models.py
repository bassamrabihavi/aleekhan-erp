"""Toolroom tables (Warehouse module, tools only; PHASE_03 / 03.2, DEC-064 APPROVED 2026-12-07).

* ``ToolroomLocation``: storage places of the toolroom (no seed: real places are entered on the server).
* ``ToolReceipt``: physical receipt (or opening count) of copies of one tool, optionally against a fabrication
  request; append-only, idempotent (UNIQUE ``idempotency_key``). At COMMIT the receipt has exactly
  ``received_quantity`` copies, ``quarantined_quantity`` of them QUARANTINED, each with its RECEIVE movement
  (deferred constraint trigger, migration 0031) - no double count. Receipts against one request never exceed
  its quantity (trigger).
* ``ToolInstance``: one physical copy, at one place at a time (single ``location`` column; ISSUED copies are
  at the line, linked to the serial). Every change of condition / location / serial is backed by a new
  movement row (``last_movement`` must point to a movement of this copy with the same "after" values). A copy
  leaves MISSING or QUARANTINED only through an inspection movement (DEC-064, DIE-05, ENG-05).
* ``ToolMovement``: append-only ledger per copy, contiguous ``seq``, idempotent; ``ToolInspection``:
  append-only.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import ToolRefColumns, tool_ref_constraints, tool_ref_indexes
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import in_values, min_length, trimmed_nonempty


def _fk(to: str, *, null: bool = False) -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        to, on_delete=models.PROTECT, null=null, blank=null, related_name="+", db_index=False
    )


class LocationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive (never deleted)"


class ToolroomLocation(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    name_fa = models.CharField(max_length=200)
    status = models.CharField(max_length=8, choices=LocationStatus.choices, db_default=LocationStatus.ACTIVE)

    class Meta:
        db_table = "toolroom_location"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_toolroom_location_code"),
            CheckConstraint(
                condition=Q(code__regex=r"^[A-Z0-9][A-Z0-9_-]{0,31}$"), name="ck_toolroom_location_code"
            ),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_toolroom_location_name"),
            CheckConstraint(
                condition=in_values("status", LocationStatus.values), name="ck_toolroom_location_status"
            ),
            CheckConstraint(condition=Q(row_version__gte=1), name="ck_toolroom_location_row_version_pos"),
        ]
        indexes = [
            models.Index(fields=["created_by"], name="ix_tloc_created_by"),
            models.Index(fields=["updated_by"], name="ix_tloc_updated_by"),
        ]

    def __str__(self) -> str:
        return self.code


class ToolCondition(models.TextChoices):
    QUARANTINED = "QUARANTINED", "Quarantined (not usable, not counted as ready, SUP-05)"
    AVAILABLE = "AVAILABLE", "Available"
    ISSUED = "ISSUED", "Issued to a serial"
    UNDER_REPAIR = "UNDER_REPAIR", "Under repair"
    MISSING = "MISSING", "Missing (back only by inspection)"
    SCRAPPED = "SCRAPPED", "Scrapped"


class ToolReceipt(ToolRefColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fabrication_request = _fk("platform_core.ToolFabricationRequest", null=True)  # NULL = opening count
    received_quantity = models.IntegerField()
    quarantined_quantity = models.IntegerField(db_default=0)
    location = _fk("platform_core.ToolroomLocation")
    note = models.TextField(blank=True, db_default="")
    idempotency_key = models.UUIDField()
    received_by = _fk("platform_core.User")
    received_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "toolroom_tool_receipt"
        constraints = [
            UniqueConstraint(fields=["idempotency_key"], name="uq_toolroom_receipt_key"),
            *tool_ref_constraints("toolroom_receipt"),
            CheckConstraint(
                condition=Q(received_quantity__gt=0, quarantined_quantity__gte=0)
                & Q(quarantined_quantity__lte=F("received_quantity")),
                name="ck_toolroom_receipt_quantities",
            ),
        ]
        indexes = [
            *tool_ref_indexes("trcp"),
            models.Index(fields=["fabrication_request"], name="ix_trcp_request"),
            models.Index(fields=["location"], name="ix_trcp_location"),
            models.Index(fields=["received_by"], name="ix_trcp_received_by"),
        ]

    def __str__(self) -> str:
        return f"receipt {self.id} x{self.received_quantity}"


class ToolInstance(ToolRefColumns, AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    receipt = _fk("platform_core.ToolReceipt")
    received_condition = models.CharField(max_length=12, choices=ToolCondition.choices)
    physical_tag = models.CharField(max_length=64, null=True, blank=True)
    condition = models.CharField(max_length=12, choices=ToolCondition.choices)
    location = _fk("platform_core.ToolroomLocation", null=True)
    issued_to_serial = _fk("platform_core.Serial", null=True)
    last_movement = _fk("platform_core.ToolMovement", null=True)
    fit_confirmed = models.BooleanField(db_default=False)  # set by the Engineering command (stage 6)
    fit_confirmed_by = _fk("platform_core.User", null=True)
    fit_confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "toolroom_tool_instance"
        constraints = [
            UniqueConstraint(
                fields=["tool_kind", "physical_tag"],
                condition=Q(physical_tag__isnull=False),
                name="uq_toolroom_instance_tag",
            ),
            *tool_ref_constraints("toolroom_instance"),
            CheckConstraint(
                condition=in_values("received_condition", ["AVAILABLE", "QUARANTINED"]),
                name="ck_toolroom_instance_received_condition",
            ),
            CheckConstraint(
                condition=in_values("condition", ToolCondition.values), name="ck_toolroom_instance_condition"
            ),
            # ENG-05: ISSUED <=> linked to a serial; one place at a time (a stored copy has a location, an
            # issued / missing / scrapped copy has none)
            CheckConstraint(
                condition=Q(condition="ISSUED", issued_to_serial__isnull=False, location__isnull=True)
                | Q(
                    condition__in=["AVAILABLE", "QUARANTINED", "UNDER_REPAIR"],
                    issued_to_serial__isnull=True,
                    location__isnull=False,
                )
                | Q(
                    condition__in=["MISSING", "SCRAPPED"],
                    issued_to_serial__isnull=True,
                    location__isnull=True,
                ),
                name="ck_toolroom_instance_one_place",
            ),
            CheckConstraint(
                condition=Q(physical_tag__isnull=True) | trimmed_nonempty("physical_tag"),
                name="ck_toolroom_instance_tag",
            ),
            CheckConstraint(
                condition=Q(fit_confirmed=False, fit_confirmed_by__isnull=True, fit_confirmed_at__isnull=True)
                | Q(fit_confirmed=True, fit_confirmed_by__isnull=False, fit_confirmed_at__isnull=False),
                name="ck_toolroom_instance_fit_pair",
            ),
            CheckConstraint(condition=Q(row_version__gte=1), name="ck_toolroom_instance_row_version_pos"),
        ]
        indexes = [
            *tool_ref_indexes("tins"),
            models.Index(fields=["receipt"], name="ix_tins_receipt"),
            models.Index(fields=["location"], name="ix_tins_location"),
            models.Index(fields=["issued_to_serial"], name="ix_tins_serial"),
            models.Index(fields=["last_movement"], name="ix_tins_last_movement"),
            models.Index(fields=["fit_confirmed_by"], name="ix_tins_fit_by"),
            models.Index(fields=["condition"], name="ix_tins_condition"),
            models.Index(fields=["created_by"], name="ix_tins_created_by"),
            models.Index(fields=["updated_by"], name="ix_tins_updated_by"),
        ]

    def __str__(self) -> str:
        return f"copy {self.id} [{self.condition}]"


class MovementKind(models.TextChoices):
    RECEIVE = "RECEIVE", "Received into the toolroom"
    MOVE = "MOVE", "Moved to another place"
    ISSUE = "ISSUE", "Issued to a serial"
    RETURN = "RETURN", "Returned from the line"
    CONDITION = "CONDITION", "Condition change (to repair / missing / scrapped)"
    INSPECTION = "INSPECTION", "Physical inspection (the only way out of MISSING / QUARANTINED)"


class ToolMovement(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    instance = _fk("platform_core.ToolInstance")
    seq = models.IntegerField()
    movement_kind = models.CharField(max_length=12, choices=MovementKind.choices)
    from_condition = models.CharField(max_length=12, choices=ToolCondition.choices, null=True, blank=True)
    to_condition = models.CharField(max_length=12, choices=ToolCondition.choices)
    from_location = _fk("platform_core.ToolroomLocation", null=True)
    to_location = _fk("platform_core.ToolroomLocation", null=True)
    serial = _fk("platform_core.Serial", null=True)
    inspection = _fk("platform_core.ToolInspection", null=True)
    reason = models.TextField(blank=True, db_default="")
    idempotency_key = models.UUIDField()
    recorded_by = _fk("platform_core.User")
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "toolroom_tool_movement"
        constraints = [
            UniqueConstraint(fields=["instance", "seq"], name="uq_toolroom_movement_seq"),
            UniqueConstraint(fields=["idempotency_key"], name="uq_toolroom_movement_key"),
            CheckConstraint(condition=Q(seq__gte=1), name="ck_toolroom_movement_seq_pos"),
            CheckConstraint(
                condition=in_values("movement_kind", MovementKind.values), name="ck_toolroom_movement_kind"
            ),
            CheckConstraint(
                condition=in_values("to_condition", ToolCondition.values)
                & (Q(from_condition__isnull=True) | in_values("from_condition", ToolCondition.values)),
                name="ck_toolroom_movement_conditions",
            ),
            CheckConstraint(
                condition=Q(
                    movement_kind="RECEIVE", seq=1, from_condition__isnull=True, from_location__isnull=True
                )
                | (~Q(movement_kind="RECEIVE") & Q(seq__gt=1, from_condition__isnull=False)),
                name="ck_toolroom_movement_receive_first",
            ),
            CheckConstraint(
                condition=~Q(movement_kind="ISSUE") | Q(serial__isnull=False, to_condition="ISSUED"),
                name="ck_toolroom_movement_issue_serial",
            ),
            CheckConstraint(
                condition=Q(movement_kind="INSPECTION", inspection__isnull=False)
                | Q(~Q(movement_kind="INSPECTION"), inspection__isnull=True),
                name="ck_toolroom_movement_inspection_ref",
            ),
            CheckConstraint(
                condition=~Q(movement_kind__in=["CONDITION", "INSPECTION"]) | Q(min_length("reason", 3)),
                name="ck_toolroom_movement_reason",
            ),
        ]
        indexes = [
            models.Index(fields=["from_location"], name="ix_tmov_from"),
            models.Index(fields=["to_location"], name="ix_tmov_to"),
            models.Index(fields=["serial"], name="ix_tmov_serial"),
            models.Index(fields=["inspection"], name="ix_tmov_inspection"),
            models.Index(fields=["recorded_by"], name="ix_tmov_recorded_by"),
        ]

    def __str__(self) -> str:
        return f"move {self.instance_id}#{self.seq} {self.movement_kind}"


class ToolInspection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    instance = _fk("platform_core.ToolInstance")
    result_condition = models.CharField(max_length=12, choices=ToolCondition.choices)
    location = _fk("platform_core.ToolroomLocation", null=True)
    reason = models.TextField()
    idempotency_key = models.UUIDField()
    inspected_by = _fk("platform_core.User")
    inspected_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "toolroom_tool_inspection"
        constraints = [
            UniqueConstraint(fields=["idempotency_key"], name="uq_toolroom_inspection_key"),
            CheckConstraint(
                condition=in_values("result_condition", ["AVAILABLE", "UNDER_REPAIR", "SCRAPPED", "MISSING"]),
                name="ck_toolroom_inspection_result",
            ),
            CheckConstraint(condition=Q(min_length("reason", 3)), name="ck_toolroom_inspection_reason"),
            CheckConstraint(
                condition=Q(result_condition__in=["AVAILABLE", "UNDER_REPAIR"], location__isnull=False)
                | Q(result_condition__in=["SCRAPPED", "MISSING"], location__isnull=True),
                name="ck_toolroom_inspection_location",
            ),
        ]
        indexes = [
            models.Index(fields=["instance", "inspected_at"], name="ix_tisp_instance"),
            models.Index(fields=["location"], name="ix_tisp_location"),
            models.Index(fields=["inspected_by"], name="ix_tisp_inspected_by"),
        ]

    def __str__(self) -> str:
        return f"inspection {self.instance_id} -> {self.result_condition}"
