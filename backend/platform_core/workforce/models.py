"""Planning roster tables (PHASE_05 / 05.2): roster entries, skill validities, planned absences, shift
assignments.

Design: docs/discovery/DATA_TABLE.md "PHASE_05 / 05.1 additions" section 3, STATE_TRANSITIONS.md 8.3,
docs/db/ERD.md section 10. DEC-086 (= N5-3 (a), PROVISIONAL): a roster entry carries a display label (may be a
pseudonym), an optional link to a platform user, home line and crew - **no** salary, contract, contact,
performance or other HR column (INV-05-14). Planned absences store the kind and interval only, never a reason
text
(S3 minimisation). Skills name a PHASE_04 resource class of kind SKILL (trigger 0047) and are approved by a
second
person (CHECK). Overlaps are refused by exclusion constraints (0047): one APPROVED validity per member, class
and
date; no overlapping RECORDED absences of one member; one ACTIVE shift assignment per member at a time.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import CREW_PATTERN, decided_by_other, interval_check, status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import min_length, trimmed_nonempty


class MemberStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"


class WorkforceMember(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    display_label = models.CharField(max_length=64)
    user = _fk("platform_core.User", null=True)
    home_line = _fk("platform_core.LineInstance", null=True)
    crew_code = models.CharField(max_length=16, null=True, blank=True)
    status = models.CharField(max_length=8, choices=MemberStatus.choices, db_default=MemberStatus.ACTIVE)

    class Meta:
        db_table = "workforce_member"
        constraints = [
            UniqueConstraint(
                fields=["user"], condition=Q(user__isnull=False), name="uq_workforce_member_user"
            ),
            CheckConstraint(condition=trimmed_nonempty("display_label"), name="ck_workforce_member_label"),
            CheckConstraint(
                condition=Q(crew_code__isnull=True) | Q(crew_code__regex=CREW_PATTERN),
                name="ck_workforce_member_crew",
            ),
            status_check("workforce_member", "status", MemberStatus.values),
            _row_version("workforce_member"),
        ]
        indexes = [
            models.Index(fields=["home_line", "status"], name="ix_wmem_home_line"),
            *_audit_indexes("wmem"),
        ]

    def __str__(self) -> str:
        return self.display_label


class SkillLevel(models.TextChoices):
    TRAINED = "TRAINED", "Trained"
    LEARNER = "LEARNER", "Learner (never a TRAINED substitute)"


class SkillStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    REVOKED = "REVOKED", "Revoked"
    EXPIRED = "EXPIRED", "Expired (valid_to reached)"


SKILL_DECIDED = [SkillStatus.APPROVED, SkillStatus.REJECTED, SkillStatus.REVOKED, SkillStatus.EXPIRED]


class SkillValidity(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = _fk("platform_core.WorkforceMember")
    resource_class = _fk("platform_core.ResourceClass")  # kind SKILL (trigger 0047)
    skill_status = models.CharField(max_length=8, choices=SkillLevel.choices)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=8, choices=SkillStatus.choices, db_default=SkillStatus.PROPOSED)
    proposed_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")
    revoked_by = _user_fk()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "workforce_skill_validity"
        constraints = [
            status_check("workforce_skill_validity", "skill_status", SkillLevel.values),
            status_check("workforce_skill_validity", "status", SkillStatus.values),
            interval_check("workforce_skill_validity", "valid_from", "valid_to", end_nullable=True),
            decided_by_other("workforce_skill_validity", SKILL_DECIDED, maker="proposed_by"),
            CheckConstraint(
                condition=~Q(status=SkillStatus.REJECTED) | Q(min_length("decision_reason", 3)),
                name="ck_workforce_skill_validity_rejected_reason",
            ),
            CheckConstraint(
                condition=(
                    Q(status=SkillStatus.REVOKED) & Q(revoked_by__isnull=False, revoked_at__isnull=False)
                )
                | (~Q(status=SkillStatus.REVOKED) & Q(revoked_by__isnull=True, revoked_at__isnull=True)),
                name="ck_workforce_skill_validity_revoked_pair",
            ),
            _row_version("workforce_skill_validity"),
        ]
        indexes = [
            models.Index(fields=["member", "status"], name="ix_wskl_member"),
            models.Index(fields=["resource_class"], name="ix_wskl_class"),
            models.Index(fields=["proposed_by"], name="ix_wskl_proposed_by"),
            models.Index(fields=["decided_by"], name="ix_wskl_decided_by"),
            models.Index(fields=["revoked_by"], name="ix_wskl_revoked_by"),
            *_audit_indexes("wskl"),
        ]


class AbsenceKind(models.TextChoices):
    PLANNED_LEAVE = "PLANNED_LEAVE", "Planned leave"
    TRAINING = "TRAINING", "Training"
    OTHER = "OTHER", "Other"


class AbsenceStatus(models.TextChoices):
    RECORDED = "RECORDED", "Recorded"
    CANCELLED = "CANCELLED", "Cancelled"


class PlannedAbsence(AuditColumns):
    """S3: kind and interval only (no reason text column, INV-05-14)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = _fk("platform_core.WorkforceMember")
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    kind = models.CharField(max_length=16, choices=AbsenceKind.choices)
    status = models.CharField(max_length=10, choices=AbsenceStatus.choices, db_default=AbsenceStatus.RECORDED)

    class Meta:
        db_table = "workforce_planned_absence"
        constraints = [
            interval_check("workforce_planned_absence"),
            status_check("workforce_planned_absence", "kind", AbsenceKind.values),
            status_check("workforce_planned_absence", "status", AbsenceStatus.values),
            _row_version("workforce_planned_absence"),
        ]
        indexes = [
            models.Index(fields=["member", "start_at"], name="ix_wabs_member"),
            *_audit_indexes("wabs"),
        ]


class AssignmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    ENDED = "ENDED", "Ended"


class ShiftAssignment(AuditColumns):
    """A member works on one line / calendar / crew on ``[valid_from, valid_to)``; moves between lines inside
    a
    plan are scenario transfers, not assignments."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = _fk("platform_core.WorkforceMember")
    line = _fk("platform_core.LineInstance")
    calendar = _fk("platform_core.ResourceCalendar")
    crew_code = models.CharField(max_length=16, null=True, blank=True)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=8, choices=AssignmentStatus.choices, db_default=AssignmentStatus.ACTIVE
    )

    class Meta:
        db_table = "workforce_shift_assignment"
        constraints = [
            interval_check("workforce_shift_assignment", "valid_from", "valid_to", end_nullable=True),
            CheckConstraint(
                condition=Q(crew_code__isnull=True) | Q(crew_code__regex=CREW_PATTERN),
                name="ck_workforce_shift_assignment_crew",
            ),
            status_check("workforce_shift_assignment", "status", AssignmentStatus.values),
            CheckConstraint(
                condition=~Q(status=AssignmentStatus.ENDED) | Q(valid_to__isnull=False),
                name="ck_workforce_shift_assignment_ended_has_end",
            ),
            _row_version("workforce_shift_assignment"),
        ]
        indexes = [
            models.Index(fields=["member", "valid_from"], name="ix_wsha_member"),
            models.Index(fields=["line", "status"], name="ix_wsha_line"),
            models.Index(fields=["calendar"], name="ix_wsha_calendar"),
            *_audit_indexes("wsha"),
        ]
