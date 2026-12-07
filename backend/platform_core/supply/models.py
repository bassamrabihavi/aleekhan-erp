"""Supply module tables (PHASE_03 / 03.2): follow-ups and supplier promises of a tool fabrication request.

Both tables are append-only (SUP-02: every new promise keeps the earlier ones; migration 0031). Supply never
records a physical receipt (SUP-03, toolroom) and never edits a technical revision (SUP-06). The supplier is a
text reference until the PHASE_06 supplier master (DEC-033). No "at risk" column: DEC-067 is OPEN (computed
later).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.schema_common import in_values, min_length


def _fk(to: str, *, null: bool = False) -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        to, on_delete=models.PROTECT, null=null, blank=null, related_name="+", db_index=False
    )


class FollowUpKind(models.TextChoices):
    ACCEPTED = "ACCEPTED", "Accepted by Supply"
    FOLLOW_UP = "FOLLOW_UP", "Follow-up note"
    READY_ANNOUNCED = "READY_ANNOUNCED", "Supplier announced ready (not a receipt)"


class FabricationFollowUp(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fabrication_request = _fk("platform_core.ToolFabricationRequest")
    kind = models.CharField(max_length=16, choices=FollowUpKind.choices)
    note = models.TextField(blank=True, db_default="")
    recorded_by = _fk("platform_core.User")
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "supply_fabrication_follow_up"
        constraints = [
            CheckConstraint(
                condition=in_values("kind", FollowUpKind.values), name="ck_supply_follow_up_kind"
            ),
            CheckConstraint(
                condition=~Q(kind="FOLLOW_UP") | Q(min_length("note", 3)), name="ck_supply_follow_up_note"
            ),
        ]
        indexes = [
            models.Index(fields=["fabrication_request", "recorded_at"], name="ix_sfup_request"),
            models.Index(fields=["recorded_by"], name="ix_sfup_recorded_by"),
        ]

    def __str__(self) -> str:
        return f"follow-up {self.fabrication_request_id} {self.kind}"


class SupplierPromise(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fabrication_request = _fk("platform_core.ToolFabricationRequest")
    seq = models.IntegerField()  # 1, 2, ... per request (contiguous, trigger)
    promised_date = models.DateField()
    supplier_ref = models.CharField(max_length=200, blank=True, db_default="")
    note = models.TextField(blank=True, db_default="")
    recorded_by = _fk("platform_core.User")
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "supply_supplier_promise"
        constraints = [
            UniqueConstraint(fields=["fabrication_request", "seq"], name="uq_supply_promise_seq"),
            CheckConstraint(condition=Q(seq__gte=1), name="ck_supply_promise_seq_pos"),
        ]
        indexes = [models.Index(fields=["recorded_by"], name="ix_sspr_recorded_by")]

    def __str__(self) -> str:
        return f"promise {self.fabrication_request_id}#{self.seq}"
