"""HR tables (PHASE_10 / 10.2): skill levels, certificates, training, the confidential pay tables and the
labour rate runs.

Design: docs/discovery/PHASE_10_DISCOVERY.md sections 5 to 7, docs/db/PHASE_10_TABLES.md. The PHASE_05 roster
(``workforce_member``, ``workforce_skill_validity``) stays unchanged and is the only thing scheduling reads: a
level never makes a LEARNER schedulable (P10-C4, C5).

Pay (S4, INV-10-07 / -08): a pay value exists only as ciphertext in ``salary_value_encrypted`` /
``proposed_salary_value_encrypted`` with the reference of its key (format of ``identity.crypto``, checked in
1002) and with one fixed length, because AES-GCM keeps the length of the value (docs/db/PHASE_10_TABLES.md,
"Pay"). The pay record carries the very ciphertext that was approved, so the associated data of the encryption
must name the **request**, not the row. ``reason`` and ``note`` are plain text: they must not quote a value.
Pay requests emit no outbox event. Nobody is given access here (DEC-022 names people later).

A pay record is strictly append-only, so it has no ``effective_to``: a period ends where the member's next
record starts (view ``hr_pay_record_period_v``) and periods cannot overlap by construction.

A labour rate run (DEC-021 (c), INV-10-16) names the pay records a group rate was computed from. It stores no
value. Pay is the full cost to the employer per Jalali year (P10-D9, ``policy.PAY_PERIOD``), divided by the
attendance minutes of the working calendar in the Jalali year of ``pay_as_of``. The size of a small group
is P10-D8 (fewer than 3 members, ``costing.policy.SMALL_GROUP_BELOW``).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.costing.common import (
    CreatedColumns,
    last_day_check,
    not_by,
    quantity,
    set_exactly_in,
    text_required_in,
    undecided_is_empty,
)
from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import decided_by_other, status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import SHA256_PATTERN, min_length, trimmed_nonempty


# ---------------------------------------------------------------------------------------- skills
class AssessmentStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    SUPERSEDED = "SUPERSEDED", "Superseded"


ASSESSMENT_DECIDED = [AssessmentStatus.APPROVED, AssessmentStatus.REJECTED, AssessmentStatus.SUPERSEDED]


class SkillAssessment(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    skill_validity = _fk("platform_core.SkillValidity")
    level = models.SmallIntegerField()
    assessed_on = models.DateField()
    review_due = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=AssessmentStatus.choices, db_default=AssessmentStatus.PROPOSED
    )
    proposed_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "hr_skill_assessment"
        constraints = [
            UniqueConstraint(
                fields=["skill_validity"],
                condition=Q(status=AssessmentStatus.APPROVED),
                name="uq_hr_skill_assessment_one_approved",
            ),
            CheckConstraint(condition=Q(level__gte=1, level__lte=5), name="ck_hr_skill_assessment_level"),
            last_day_check("hr_skill_assessment", "assessed_on", "review_due"),
            status_check("hr_skill_assessment", "status", AssessmentStatus.values),
            decided_by_other("hr_skill_assessment", ASSESSMENT_DECIDED, maker="proposed_by"),
            not_by("hr_skill_assessment", "decided_by", "created_by"),
            undecided_is_empty("hr_skill_assessment", [AssessmentStatus.PROPOSED]),
            text_required_in("hr_skill_assessment", "decision_note", ASSESSMENT_DECIDED, "decision_note"),
            _row_version("hr_skill_assessment"),
        ]
        indexes = [
            models.Index(fields=["skill_validity", "status"], name="ix_hrskl_validity"),
            models.Index(fields=["proposed_by"], name="ix_hrskl_proposed_by"),
            models.Index(fields=["decided_by"], name="ix_hrskl_decided_by"),
            *_audit_indexes("hrskl"),
        ]


class CertificateStatus(models.TextChoices):
    VALID = "VALID", "Valid"
    EXPIRED = "EXPIRED", "Expired"
    REVOKED = "REVOKED", "Revoked"


class Certificate(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = _fk("platform_core.WorkforceMember")
    resource_class = _fk("platform_core.ResourceClass")
    title = models.CharField(max_length=128)
    issued_on = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    document = _fk("platform_core.Document", null=True)
    status = models.CharField(
        max_length=8, choices=CertificateStatus.choices, db_default=CertificateStatus.VALID
    )
    revoked_by = _user_fk()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "hr_certificate"
        constraints = [
            CheckConstraint(condition=trimmed_nonempty("title"), name="ck_hr_certificate_title"),
            last_day_check("hr_certificate", "issued_on", "valid_until"),
            status_check("hr_certificate", "status", CertificateStatus.values),
            CheckConstraint(
                condition=~Q(status=CertificateStatus.EXPIRED) | Q(valid_until__isnull=False),
                name="ck_hr_certificate_expired_has_date",
            ),
            set_exactly_in(
                "hr_certificate", "revoked_pair", [CertificateStatus.REVOKED], "revoked_by", "revoked_at"
            ),
            text_required_in("hr_certificate", "revoke_reason", [CertificateStatus.REVOKED], "revoke_reason"),
            _row_version("hr_certificate"),
        ]
        indexes = [
            models.Index(fields=["member", "status"], name="ix_hrcert_member"),
            models.Index(fields=["resource_class"], name="ix_hrcert_class"),
            models.Index(fields=["document"], name="ix_hrcert_document"),
            models.Index(fields=["revoked_by"], name="ix_hrcert_revoked_by"),
            *_audit_indexes("hrcert"),
        ]


class TrainingResult(models.TextChoices):
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    PASSED = "PASSED", "Passed"
    NOT_PASSED = "NOT_PASSED", "Not passed"


class TrainingRecord(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = _fk("platform_core.WorkforceMember")
    title = models.CharField(max_length=128)
    started_on = models.DateField()
    ended_on = models.DateField(null=True, blank=True)
    result = models.CharField(max_length=12, choices=TrainingResult.choices)
    document = _fk("platform_core.Document", null=True)

    class Meta:
        db_table = "hr_training_record"
        constraints = [
            CheckConstraint(condition=trimmed_nonempty("title"), name="ck_hr_training_record_title"),
            last_day_check("hr_training_record", "started_on", "ended_on"),
            status_check("hr_training_record", "result", TrainingResult.values),
            _row_version("hr_training_record"),
        ]
        indexes = [
            models.Index(fields=["member", "started_on"], name="ix_hrtrn_member"),
            models.Index(fields=["document"], name="ix_hrtrn_document"),
            *_audit_indexes("hrtrn"),
        ]


# ---------------------------------------------------------------------------------------- pay (S4)
# as settings.py, but the key name starts with a letter: a value typed here would be pay in clear
KEY_REF_PATTERN = r"^[A-Za-z][A-Za-z0-9_-]{0,63}$"


class PayStage(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    PERFORMANCE_REVIEW = "PERFORMANCE_REVIEW", "Line manager's performance review"
    HR_REVIEW = "HR_REVIEW", "HR review"
    MANAGEMENT_APPROVAL = "MANAGEMENT_APPROVAL", "Management approval"
    APPROVED = "APPROVED", "Approved, not effective yet"
    EFFECTIVE = "EFFECTIVE", "Effective (pay record written)"
    REJECTED = "REJECTED", "Rejected"
    WITHDRAWN = "WITHDRAWN", "Withdrawn by the requester"
    CANCELLED = "CANCELLED", "Approved, then cancelled before its start date"


DECISION_STAGES = [PayStage.PERFORMANCE_REVIEW, PayStage.HR_REVIEW, PayStage.MANAGEMENT_APPROVAL]


class PayChangeRequest(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_no = models.CharField(max_length=32)
    member = _fk("platform_core.WorkforceMember")
    proposed_salary_value_encrypted = models.BinaryField()
    proposed_salary_value_key_ref = models.CharField(max_length=64)
    effective_from = models.DateField()
    reason = models.TextField()
    stage = models.CharField(max_length=20, choices=PayStage.choices, db_default=PayStage.DRAFT)
    requested_by = _user_fk(null=False)

    class Meta:
        db_table = "hr_pay_change_request"
        constraints = [
            UniqueConstraint(fields=["request_no"], name="uq_hr_pay_change_request_no"),
            CheckConstraint(condition=trimmed_nonempty("request_no"), name="ck_hr_pay_change_request_no"),
            CheckConstraint(
                condition=Q(proposed_salary_value_key_ref__regex=KEY_REF_PATTERN),
                name="ck_hr_pay_change_request_key_ref",
            ),
            CheckConstraint(condition=Q(min_length("reason", 1)), name="ck_hr_pay_change_request_reason"),
            status_check("hr_pay_change_request", "stage", PayStage.values),
            _row_version("hr_pay_change_request"),
        ]
        indexes = [
            models.Index(fields=["member", "stage"], name="ix_hrpreq_member"),
            models.Index(fields=["stage"], name="ix_hrpreq_stage"),
            models.Index(fields=["requested_by"], name="ix_hrpreq_requested_by"),
            *_audit_indexes("hrpreq"),
        ]


class PayDecision(models.TextChoices):
    APPROVE = "APPROVE", "Approve"
    REJECT = "REJECT", "Reject"


class PayChangeDecision(models.Model):
    """Append-only. Inserting a decision moves the request to its next stage (1002); nothing else can."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = _fk("platform_core.PayChangeRequest")
    stage = models.CharField(max_length=20, choices=PayStage.choices)
    decision = models.CharField(max_length=8, choices=PayDecision.choices)
    decided_by = _user_fk(null=False)
    decided_at = models.DateTimeField(db_default=Now())
    note = models.TextField()

    class Meta:
        db_table = "hr_pay_change_decision"
        constraints = [
            UniqueConstraint(fields=["request", "stage"], name="uq_hr_pay_change_decision_stage"),
            UniqueConstraint(fields=["request", "decided_by"], name="uq_hr_pay_change_decision_once"),
            status_check("hr_pay_change_decision", "stage", DECISION_STAGES),
            status_check("hr_pay_change_decision", "decision", PayDecision.values),
            CheckConstraint(condition=Q(min_length("note", 1)), name="ck_hr_pay_change_decision_note"),
        ]
        indexes = [models.Index(fields=["decided_by"], name="ix_hrpdec_decided_by")]

    def __str__(self) -> str:
        return f"{self.request_id} {self.stage}"


class CancellationStatus(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested, waits for the management approval"
    APPROVED = "APPROVED", "Approved: the change is cancelled"
    REJECTED = "REJECTED", "Rejected: the change stays approved"
    LAPSED = "LAPSED", "Not decided before the change took effect"


CANCELLATION_DECIDED = [CancellationStatus.APPROVED, CancellationStatus.REJECTED]


class PayChangeCancellation(AuditColumns):
    """P10-D11 (1012): the cancellation of an APPROVED change before its start date. Approving it moves the
    change to CANCELLED in the database, and nothing else can. ``reason`` and ``decision_note`` are texts of
    pay: they stay here."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = _fk("platform_core.PayChangeRequest")
    reason = models.TextField()
    status = models.CharField(
        max_length=10, choices=CancellationStatus.choices, db_default=CancellationStatus.REQUESTED
    )
    requested_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "hr_pay_change_cancellation"
        constraints = [
            UniqueConstraint(
                fields=["request"],
                condition=Q(status=CancellationStatus.REQUESTED),
                name="uq_hr_pay_change_cancellation_one_open",
            ),
            CheckConstraint(
                condition=Q(min_length("reason", 1)), name="ck_hr_pay_change_cancellation_reason"
            ),
            status_check("hr_pay_change_cancellation", "status", CancellationStatus.values),
            set_exactly_in(
                "hr_pay_change_cancellation", "decided_pair", CANCELLATION_DECIDED, "decided_by", "decided_at"
            ),
            not_by("hr_pay_change_cancellation", "decided_by", "requested_by"),
            not_by("hr_pay_change_cancellation", "decided_by", "created_by"),
            text_required_in(
                "hr_pay_change_cancellation", "decision_note", CANCELLATION_DECIDED, "decision_note"
            ),
            _row_version("hr_pay_change_cancellation"),
        ]
        indexes = [
            models.Index(fields=["request", "status"], name="ix_hrpcan_request"),
            models.Index(fields=["requested_by"], name="ix_hrpcan_requested_by"),
            models.Index(fields=["decided_by"], name="ix_hrpcan_decided_by"),
            *_audit_indexes("hrpcan"),
        ]


class PayRecord(CreatedColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = _fk("platform_core.WorkforceMember")
    salary_value_encrypted = models.BinaryField()
    salary_value_key_ref = models.CharField(max_length=64)
    effective_from = models.DateField()
    source_request = _fk("platform_core.PayChangeRequest")

    class Meta:
        db_table = "hr_pay_record"
        constraints = [
            UniqueConstraint(fields=["member", "effective_from"], name="uq_hr_pay_record_start"),
            UniqueConstraint(fields=["source_request"], name="uq_hr_pay_record_request"),
            CheckConstraint(
                condition=Q(salary_value_key_ref__regex=KEY_REF_PATTERN), name="ck_hr_pay_record_key_ref"
            ),
        ]
        indexes = [models.Index(fields=["created_by"], name="ix_hrprec_created_by")]


class PayAccessLog(models.Model):
    """One row per read of individual pay, written in the transaction of the read (INV-10-08)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = _user_fk(null=False)
    member = _fk("platform_core.WorkforceMember")
    pay_change_request = _fk("platform_core.PayChangeRequest", null=True)  # NULL = the pay history was read
    purpose = models.TextField()
    accessed_at = models.DateTimeField(db_default=Now())
    request_id = models.UUIDField(null=True, blank=True)  # HTTP request id, as in the audit event

    class Meta:
        db_table = "hr_pay_access_log"
        constraints = [
            CheckConstraint(condition=Q(min_length("purpose", 1)), name="ck_hr_pay_access_log_purpose")
        ]
        indexes = [
            models.Index(fields=["actor", "accessed_at"], name="ix_hrplog_actor"),
            models.Index(fields=["member", "accessed_at"], name="ix_hrplog_member"),
            models.Index(fields=["pay_change_request"], name="ix_hrplog_request"),
        ]

    def __str__(self) -> str:
        return f"pay access {self.pk}"


# -------------------------------------------------------------------------------------- labour rate runs (S4)
class LabourRateRun(CreatedColumns):
    """Immutable. ``input_hash`` covers record ids, minutes and the rule, never a pay value: the hash of one
    value could be found by trying. ``small_group`` is always true for one member; above that the engine sets
    it from the owner's parameter. ``reveals_pay``: with the runs that were visible when this one was made,
    its rate would give away the pay of fewer persons than that parameter (``hr/disclosure.py``); true for a
    small group too. Either flag hides the rate."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource_class = _fk("platform_core.ResourceClass")  # kind SKILL (trigger 1002)
    pay_as_of = models.DateField()
    member_count = models.IntegerField()
    total_minutes = quantity()
    rule_version = models.CharField(max_length=64)
    input_hash = models.CharField(max_length=64)
    small_group = models.BooleanField()
    reveals_pay = models.BooleanField()

    class Meta:
        db_table = "hr_labour_rate_run"
        constraints = [
            CheckConstraint(condition=Q(member_count__gte=1), name="ck_hr_labour_rate_run_member_count"),
            CheckConstraint(condition=Q(total_minutes__gt=0), name="ck_hr_labour_rate_run_minutes_pos"),
            CheckConstraint(
                condition=trimmed_nonempty("rule_version"), name="ck_hr_labour_rate_run_rule_version"
            ),
            CheckConstraint(
                condition=Q(input_hash__regex=SHA256_PATTERN), name="ck_hr_labour_rate_run_input_hash"
            ),
            # P10-C3: the rate of one member is that person's pay
            CheckConstraint(
                condition=Q(member_count__gt=1) | Q(small_group=True),
                name="ck_hr_labour_rate_run_small_group",
            ),
            CheckConstraint(
                condition=Q(small_group=False) | Q(reveals_pay=True), name="ck_hr_labour_rate_run_reveals_pay"
            ),
        ]
        indexes = [
            models.Index(fields=["resource_class", "pay_as_of"], name="ix_hrlrun_class"),
            models.Index(fields=["created_by"], name="ix_hrlrun_created_by"),
        ]


class LabourRateRunInput(models.Model):
    """Immutable; ``seq`` runs from 1 to the ``member_count`` of the run, so the set is closed at commit."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = _fk("platform_core.LabourRateRun")
    seq = models.IntegerField()
    member = _fk("platform_core.WorkforceMember")
    pay_record = _fk("platform_core.PayRecord")
    minutes = quantity()

    class Meta:
        db_table = "hr_labour_rate_run_input"
        constraints = [
            UniqueConstraint(fields=["run", "seq"], name="uq_hr_labour_rate_run_input_seq"),
            UniqueConstraint(fields=["run", "member"], name="uq_hr_labour_rate_run_input_member"),
            CheckConstraint(condition=Q(seq__gte=1), name="ck_hr_labour_rate_run_input_seq_pos"),
            CheckConstraint(condition=Q(minutes__gt=0), name="ck_hr_labour_rate_run_input_minutes_pos"),
        ]
        indexes = [
            models.Index(fields=["member"], name="ix_hrlrin_member"),
            models.Index(fields=["pay_record"], name="ix_hrlrin_pay_record"),
        ]

    def __str__(self) -> str:
        return f"{self.run_id} #{self.seq}"
