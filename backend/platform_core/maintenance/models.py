"""Maintenance tables (PHASE_05 / 05.2): machine register and downtime.

Design: docs/discovery/DATA_TABLE.md "PHASE_05 / 05.1 additions" section 4, STATE_TRANSITIONS.md 8.3,
docs/db/ERD.md section 10. DEC-087 (= N5-4 (a), PROVISIONAL): a ``maintenance_officer`` registers machines and
proposes parallel slots; the slot count is used only when approved by a different person (CHECK). No machine,
slot
count or downtime is seeded. A machine of a committed future allocation cannot be RETIRED
(``MACHINE_IN_COMMITTED_SCHEDULE``, trigger 0047). Downtime changes are announced by the engine through the
outbox
(``MachineUnavailable`` / ``MachineReleasedToProduction``); Planning never edits these rows (C-195).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import CODE_PATTERN, status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import min_length, trimmed_nonempty


class MachineStatus(models.TextChoices):
    IN_SERVICE = "IN_SERVICE", "In service"
    DOWN = "DOWN", "Down (an OPEN downtime covers now)"
    RETIRED = "RETIRED", "Retired"


class Machine(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    title_fa = models.CharField(max_length=200)
    resource_class = _fk("platform_core.ResourceClass")  # kind MACHINE_CLASS (trigger 0047)
    home_line = _fk("platform_core.LineInstance", null=True)
    shared = models.BooleanField(db_default=False)
    slots_proposed = models.SmallIntegerField(null=True, blank=True)
    slots_proposed_by = _user_fk()
    slots_approved = models.SmallIntegerField(null=True, blank=True)
    slots_approved_by = _user_fk()
    slots_approved_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=MachineStatus.choices, db_default=MachineStatus.IN_SERVICE
    )

    class Meta:
        db_table = "maintenance_machine"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_maintenance_machine_code"),
            CheckConstraint(condition=Q(code__regex=CODE_PATTERN), name="ck_maintenance_machine_code"),
            CheckConstraint(condition=trimmed_nonempty("title_fa"), name="ck_maintenance_machine_title"),
            status_check("maintenance_machine", "status", MachineStatus.values),
            CheckConstraint(
                condition=(Q(slots_proposed__isnull=True) & Q(slots_proposed_by__isnull=True))
                | (Q(slots_proposed__gte=1) & Q(slots_proposed_by__isnull=False)),
                name="ck_maintenance_machine_slots_proposed",
            ),
            # DEC-087 / INV-05-13: an approved slot count names its approver, who is not the proposer
            CheckConstraint(
                condition=Q(
                    slots_approved__isnull=True,
                    slots_approved_by__isnull=True,
                    slots_approved_at__isnull=True,
                )
                | (
                    Q(slots_approved__gte=1, slots_approved_by__isnull=False, slots_approved_at__isnull=False)
                    & Q(slots_proposed_by__isnull=False)
                    & ~Q(slots_approved_by=F("slots_proposed_by"))
                ),
                name="ck_maintenance_machine_slots_approved_by_other",
            ),
            _row_version("maintenance_machine"),
        ]
        indexes = [
            models.Index(fields=["resource_class"], name="ix_mmac_class"),
            models.Index(fields=["home_line"], name="ix_mmac_home_line"),
            models.Index(fields=["slots_proposed_by"], name="ix_mmac_slots_proposed_by"),
            models.Index(fields=["slots_approved_by"], name="ix_mmac_slots_approved_by"),
            *_audit_indexes("mmac"),
        ]

    def __str__(self) -> str:
        return self.code


class DowntimeKind(models.TextChoices):
    PLANNED_SERVICE = "PLANNED_SERVICE", "Planned service"
    BREAKDOWN = "BREAKDOWN", "Breakdown"
    CLEANING = "CLEANING", "Cleaning"
    RESERVED = "RESERVED", "Reserved capacity"


class DowntimeStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    RELEASED = "RELEASED", "Released to production"
    CANCELLED = "CANCELLED", "Cancelled"


class Downtime(AuditColumns):
    """``estimated_recovery_at`` NULL = open-ended: blocks to the end of the horizon (INV-05-11)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    machine = _fk("platform_core.Machine")
    kind = models.CharField(max_length=16, choices=DowntimeKind.choices)
    reason_text = models.CharField(max_length=500)
    reported_at = models.DateTimeField(db_default=Now())
    start_at = models.DateTimeField()
    estimated_recovery_at = models.DateTimeField(null=True, blank=True)
    actual_recovery_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=DowntimeStatus.choices, db_default=DowntimeStatus.OPEN)
    recorded_by = _user_fk(null=False)
    released_by = _user_fk()
    cancel_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "maintenance_downtime"
        constraints = [
            status_check("maintenance_downtime", "kind", DowntimeKind.values),
            status_check("maintenance_downtime", "status", DowntimeStatus.values),
            CheckConstraint(condition=Q(min_length("reason_text", 3)), name="ck_maintenance_downtime_reason"),
            CheckConstraint(
                condition=Q(estimated_recovery_at__isnull=True) | Q(estimated_recovery_at__gt=F("start_at")),
                name="ck_maintenance_downtime_estimate_after_start",
            ),
            CheckConstraint(
                condition=Q(actual_recovery_at__isnull=True) | Q(actual_recovery_at__gte=F("start_at")),
                name="ck_maintenance_downtime_recovery_after_start",
            ),
            CheckConstraint(
                condition=(
                    Q(status=DowntimeStatus.RELEASED)
                    & Q(actual_recovery_at__isnull=False, released_by__isnull=False)
                )
                | (
                    ~Q(status=DowntimeStatus.RELEASED)
                    & Q(actual_recovery_at__isnull=True, released_by__isnull=True)
                ),
                name="ck_maintenance_downtime_released_pair",
            ),
            CheckConstraint(
                condition=~Q(status=DowntimeStatus.CANCELLED) | Q(min_length("cancel_reason", 3)),
                name="ck_maintenance_downtime_cancel_reason",
            ),
            _row_version("maintenance_downtime"),
        ]
        indexes = [
            models.Index(fields=["machine", "start_at"], name="ix_mdwn_machine"),
            models.Index(fields=["status", "start_at"], name="ix_mdwn_status"),
            models.Index(fields=["recorded_by"], name="ix_mdwn_recorded_by"),
            models.Index(fields=["released_by"], name="ix_mdwn_released_by"),
            *_audit_indexes("mdwn"),
        ]
