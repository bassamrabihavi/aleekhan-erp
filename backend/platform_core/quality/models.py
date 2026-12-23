"""Quality tables (PHASE_08 / 08.2, independent part; WORK-AHEAD: the phase is not formally started).

Design: docs/discovery/PHASE_08_DISCOVERY.md sections 5 / 6 / 11. Built here: only what needs no PHASE_07 or
PHASE_09 table and no change of PHASE_06. Not built: inspections, submissions, dispositions, release records,
product holds, returns, the use ledger of a permit, permissions, audit / outbox event types.

* **Nothing is seeded**: no grade, criterion, defect, sample size, severity rule or limit. The product grades
  A+ > A > B > C are decided (DEC-019 Q2), but they are still typed in and approved by a second person.
* DEC-019 Q3 is DECIDED (employer, card 2026-12-22 19:55 UTC): a product standard belongs to one customer.
  There is no general or family standard and no fallback: a customer without an APPROVED one is not graded. A
  material standard belongs to the factory, one per material (DECIDED, see :class:`QualitySpec`). The
  optional product type only divides one customer's standard (our proposal), see :class:`QualitySpec`.
* Rules that one row can show are CHECKs here; rules over several rows, life cycles and immutability are the
  triggers of the guard migration. N8-6 is decided, N8-8 is open: the engine keeps that command closed.
"""

from __future__ import annotations

import uuid

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint, Value
from django.db.models.functions import Now

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import decided_by_other, status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.quality.common import (
    DECIDED_REVISION,
    DOC_NO_MAX,
    GRADE_TEXT_MAX,
    UOM_TEXT_MAX,
    CatalogueStatus,
    DefectSeverity,
    QualityRevisionStatus,
    SubjectKind,
    all_null,
    all_set,
    filled,
    set_exactly_when,
    states,
    text_len,
)


def _uuid() -> models.UUIDField:  # type: ignore[type-arg]
    return models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)


def _limit() -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)


class EditedColumns(AuditColumns):
    """``content_editors``: everybody who wrote the content of the row or of its child rows, in order of the
    first edit. Written only by the database (triggers of the guard migration, REV-1220). Nobody in this list
    approves the content."""

    content_editors = ArrayField(models.UUIDField(), db_default=Value([], ArrayField(models.UUIDField())))

    class Meta:
        abstract = True


# ------------------------------------------------------------------------------------------- catalogues
class QualityGrade(EditedColumns):
    """A grade code. PRODUCT grades have a rank (1 = highest), frozen by the approval; MATERIAL grades have
    none (DEC-096). An unknown, unapproved or unranked grade always means "refuse" (P08-INV-04)."""

    id = _uuid()
    code = models.CharField(max_length=16)
    name_fa = models.CharField(max_length=100)
    applies_to = models.CharField(max_length=8, choices=SubjectKind.choices)
    rank = models.IntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=8, choices=CatalogueStatus.choices, db_default=CatalogueStatus.PROPOSED
    )
    approved_by = _user_fk()
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "quality_grade"
        constraints = [
            UniqueConstraint(fields=["applies_to", "code"], name="uq_quality_grade_code"),
            UniqueConstraint(
                fields=["rank"],
                condition=Q(status=CatalogueStatus.APPROVED, applies_to=SubjectKind.PRODUCT),
                name="uq_quality_grade_approved_product_rank",
            ),
            CheckConstraint(condition=filled("code"), name="ck_quality_grade_code"),
            CheckConstraint(condition=filled("name_fa"), name="ck_quality_grade_name"),
            status_check("quality_grade", "applies_to", SubjectKind.values),
            status_check("quality_grade", "status", CatalogueStatus.values),
            CheckConstraint(
                condition=Q(rank__isnull=True) | Q(rank__gte=1, applies_to=SubjectKind.PRODUCT),
                name="ck_quality_grade_rank_product_only",
            ),
            CheckConstraint(
                condition=~Q(status=CatalogueStatus.APPROVED, applies_to=SubjectKind.PRODUCT)
                | Q(rank__isnull=False),
                name="ck_quality_grade_approved_product_ranked",
            ),
            # a PROPOSED row carries no approver: nobody fills in a name in advance (REV-1223)
            set_exactly_when(
                "ck_quality_grade_approved",
                ~Q(status=CatalogueStatus.PROPOSED),
                "approved_by",
                "approved_at",
            ),
            decided_by_other(
                "quality_grade", [CatalogueStatus.APPROVED, CatalogueStatus.RETIRED], decider="approved_by"
            ),
            _row_version("quality_grade"),
        ]
        indexes = [
            models.Index(fields=["applies_to", "status", "rank"], name="ix_qgrade_list"),
            models.Index(fields=["approved_by"], name="ix_qgrade_approved_by"),
            *_audit_indexes("qgrade"),
        ]

    def __str__(self) -> str:
        return f"{self.applies_to} {self.code} [{self.status}]"


class DefectScope(models.TextChoices):
    MATERIAL = "MATERIAL", "Material"
    PRODUCT = "PRODUCT", "Product"
    BOTH = "BOTH", "Both"


class QualityDefect(EditedColumns):
    """Defect master; the list and the meaning of the classes come from the factory (N8-2, open)."""

    id = _uuid()
    code = models.CharField(max_length=32)
    name_fa = models.CharField(max_length=200)
    description_fa = models.CharField(max_length=1000, null=True, blank=True)
    applies_to = models.CharField(max_length=8, choices=DefectScope.choices)
    severity = models.CharField(max_length=8, choices=DefectSeverity.choices)
    status = models.CharField(
        max_length=8, choices=CatalogueStatus.choices, db_default=CatalogueStatus.PROPOSED
    )
    approved_by = _user_fk()
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "quality_defect"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_quality_defect_code"),
            CheckConstraint(condition=filled("code"), name="ck_quality_defect_code"),
            CheckConstraint(condition=filled("name_fa"), name="ck_quality_defect_name"),
            CheckConstraint(
                condition=filled("description_fa", null=True), name="ck_quality_defect_description"
            ),
            status_check("quality_defect", "applies_to", DefectScope.values),
            status_check("quality_defect", "severity", DefectSeverity.values),
            status_check("quality_defect", "status", CatalogueStatus.values),
            # a PROPOSED row carries no approver: nobody fills in a name in advance (REV-1223)
            set_exactly_when(
                "ck_quality_defect_approved",
                ~Q(status=CatalogueStatus.PROPOSED),
                "approved_by",
                "approved_at",
            ),
            decided_by_other(
                "quality_defect", [CatalogueStatus.APPROVED, CatalogueStatus.RETIRED], decider="approved_by"
            ),
            _row_version("quality_defect"),
        ]
        indexes = [
            models.Index(fields=["status", "applies_to", "severity"], name="ix_qdefect_list"),
            models.Index(fields=["approved_by"], name="ix_qdefect_approved_by"),
            *_audit_indexes("qdefect"),
        ]

    def __str__(self) -> str:
        return f"{self.code} [{self.severity}, {self.status}]"


# ------------------------------------------------------------------------------------------- sampling plan
class QualitySamplePlan(AuditColumns):
    id = _uuid()
    code = models.CharField(max_length=64)
    title_fa = models.CharField(max_length=200)

    class Meta:
        db_table = "quality_sample_plan"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_quality_sample_plan_code"),
            CheckConstraint(condition=filled("code"), name="ck_quality_sample_plan_code"),
            CheckConstraint(condition=filled("title_fa"), name="ck_quality_sample_plan_title"),
            _row_version("quality_sample_plan"),
        ]
        indexes = _audit_indexes("qsplan")

    def __str__(self) -> str:
        return self.code


class SampleMethod(models.TextChoices):
    FULL_INSPECTION = "FULL_INSPECTION", "Every unit"
    TABLE = "TABLE", "Factory table (quantity range -> sample size)"


def _revision_constraints(stem: str) -> list[CheckConstraint]:
    """Rules shared by the revisions of a standard and of a sampling plan (6.1)."""
    return [
        CheckConstraint(condition=Q(revision_no__gte=1), name=f"ck_{stem}_revision_no_pos"),
        status_check(stem, "status", QualityRevisionStatus.values),
        CheckConstraint(condition=text_len("change_reason", 3, 500), name=f"ck_{stem}_change_reason"),
        set_exactly_when(
            f"ck_{stem}_submitted", ~Q(status=QualityRevisionStatus.DRAFT), "submitted_by", "submitted_at"
        ),
        set_exactly_when(
            f"ck_{stem}_decided", states("status", DECIDED_REVISION), "decided_by", "decided_at"
        ),
        decided_by_other(stem, DECIDED_REVISION),
        CheckConstraint(
            condition=Q(decided_by__isnull=True) | ~Q(decided_by=F("submitted_by")),
            name=f"ck_{stem}_decided_not_submitter",
        ),
        CheckConstraint(
            condition=~Q(status=QualityRevisionStatus.REJECTED) | text_len("decision_reason", 3, 500),
            name=f"ck_{stem}_rejected_reason",
        ),
        _row_version(stem),
    ]


class QualitySamplePlanRevision(EditedColumns):
    id = _uuid()
    sample_plan = _fk("platform_core.QualitySamplePlan")
    revision_no = models.IntegerField()
    status = models.CharField(
        max_length=10, choices=QualityRevisionStatus.choices, db_default=QualityRevisionStatus.DRAFT
    )
    method = models.CharField(max_length=16, choices=SampleMethod.choices)
    source_reference_fa = models.CharField(max_length=500)  # where the factory took the numbers from
    change_reason = models.CharField(max_length=500)
    submitted_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "quality_sample_plan_revision"
        constraints = [
            UniqueConstraint(
                fields=["sample_plan", "revision_no"], name="uq_quality_sample_plan_revision_no"
            ),
            UniqueConstraint(
                fields=["sample_plan"],
                condition=Q(status=QualityRevisionStatus.APPROVED),
                name="uq_quality_sample_plan_revision_one_approved",
            ),
            status_check("quality_sample_plan_revision", "method", SampleMethod.values),
            CheckConstraint(
                condition=filled("source_reference_fa"), name="ck_quality_sample_plan_revision_source"
            ),
            *_revision_constraints("quality_sample_plan_revision"),
        ]
        indexes = [
            models.Index(fields=["sample_plan", "status"], name="ix_qsprev_plan_status"),
            models.Index(fields=["submitted_by"], name="ix_qsprev_submitted_by"),
            models.Index(fields=["decided_by"], name="ix_qsprev_decided_by"),
            *_audit_indexes("qsprev"),
        ]

    def __str__(self) -> str:
        return f"{self.sample_plan_id} r{self.revision_no} [{self.status}]"


class QualitySamplePlanRule(AuditColumns):
    """One row of the factory table. ``severity`` NULL = the row holds for every class. Quantity ranges of one
    class never overlap (exclusion constraint of the guard migration)."""

    id = _uuid()
    sample_plan_revision = _fk("platform_core.QualitySamplePlanRevision")
    rule_no = models.IntegerField()
    quantity_from = models.IntegerField()
    quantity_to = models.IntegerField(null=True, blank=True)  # NULL = no upper end
    sample_size = models.IntegerField(null=True, blank=True)
    severity = models.CharField(max_length=8, choices=DefectSeverity.choices, null=True, blank=True)
    accept_max = models.IntegerField(null=True, blank=True)
    reject_min = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "quality_sample_plan_rule"
        constraints = [
            UniqueConstraint(
                fields=["sample_plan_revision", "rule_no"], name="uq_quality_sample_plan_rule_no"
            ),
            CheckConstraint(condition=Q(rule_no__gte=1), name="ck_quality_sample_plan_rule_no_pos"),
            CheckConstraint(
                condition=Q(quantity_from__gte=1)
                & (Q(quantity_to__isnull=True) | Q(quantity_to__gte=F("quantity_from"))),
                name="ck_quality_sample_plan_rule_range",
            ),
            CheckConstraint(
                condition=Q(sample_size__isnull=True) | Q(sample_size__gte=1),
                name="ck_quality_sample_plan_rule_sample_size_pos",
            ),
            CheckConstraint(
                condition=Q(severity__isnull=True) | states("severity", DefectSeverity.values),
                name="ck_quality_sample_plan_rule_severity",
            ),
            CheckConstraint(
                condition=(Q(accept_max__isnull=True) | Q(accept_max__gte=0))
                & (Q(reject_min__isnull=True) | Q(reject_min__gte=1))
                & (
                    Q(accept_max__isnull=True)
                    | Q(reject_min__isnull=True)
                    | Q(reject_min__gt=F("accept_max"))
                ),
                name="ck_quality_sample_plan_rule_accept_reject",
            ),
            _row_version("quality_sample_plan_rule"),
        ]
        indexes = _audit_indexes("qsprule")

    def __str__(self) -> str:
        return f"rule {self.rule_no} of {self.sample_plan_revision_id}"


# ------------------------------------------------------------------------------------------- standard
class QualitySpec(AuditColumns):
    """A quality standard. PRODUCT: of one customer, always (DEC-019 Q3, DECIDED: per customer only).
    MATERIAL: one standard of the factory per material, the same for all customers, never with a customer
    (DECIDED: employer, card 2026-12-23 04:32 UTC).

    ``product_class`` (a product type) is an optional narrowing inside this customer's standard, our proposal.
    NULL = all his products. It is never a fallback: a customer has APPROVED revisions either on the
    standard for all products or on standards per product type, never on both (trigger)."""

    id = _uuid()
    code = models.CharField(max_length=64)
    title_fa = models.CharField(max_length=200)
    subject = models.CharField(max_length=8, choices=SubjectKind.choices)
    customer = _fk("platform_core.Customer", null=True)  # NULL exactly for MATERIAL
    product_class = _fk("platform_core.ProductClass", null=True)
    material = _fk("platform_core.MaterialItem", null=True)

    class Meta:
        db_table = "quality_spec"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_quality_spec_code"),
            UniqueConstraint(
                fields=["customer", "product_class"],
                condition=Q(subject=SubjectKind.PRODUCT),
                nulls_distinct=False,
                name="uq_quality_spec_product_scope",
            ),
            UniqueConstraint(
                fields=["material"],
                condition=Q(subject=SubjectKind.MATERIAL),
                name="uq_quality_spec_material_scope",
            ),
            CheckConstraint(
                condition=(Q(subject=SubjectKind.PRODUCT) & all_set("customer"))
                | (Q(subject=SubjectKind.MATERIAL) & all_null("customer")),
                name="ck_quality_spec_customer_by_subject",
            ),
            CheckConstraint(condition=filled("code"), name="ck_quality_spec_code"),
            CheckConstraint(condition=filled("title_fa"), name="ck_quality_spec_title"),
            status_check("quality_spec", "subject", SubjectKind.values),
            CheckConstraint(
                condition=(Q(subject=SubjectKind.PRODUCT) & all_null("material"))
                | (Q(subject=SubjectKind.MATERIAL) & all_set("material") & all_null("product_class")),
                name="ck_quality_spec_scope_fits_subject",
            ),
            _row_version("quality_spec"),
        ]
        indexes = [
            models.Index(fields=["customer", "product_class"], name="ix_qspec_customer_class"),
            models.Index(fields=["product_class"], name="ix_qspec_product_class"),
            models.Index(fields=["material"], name="ix_qspec_material"),
            *_audit_indexes("qspec"),
        ]

    def __str__(self) -> str:
        return self.code


_ENDED = [QualityRevisionStatus.SUPERSEDED, QualityRevisionStatus.RETIRED]
_IN_FORCE = [QualityRevisionStatus.APPROVED, *_ENDED]


class QualitySpecRevision(EditedColumns):
    """A version of a standard: frozen when it leaves DRAFT, never applied backwards (P08-INV-02).

    In force = APPROVED and ``effective_from`` <= now < ``effective_to``. The windows of one standard never
    overlap (exclusion constraint of the guard migration). A successor with a later start only sets the end of
    the revision before it, which stays APPROVED and in force until then: no gap."""

    id = _uuid()
    spec = _fk("platform_core.QualitySpec")
    revision_no = models.IntegerField()
    status = models.CharField(
        max_length=10, choices=QualityRevisionStatus.choices, db_default=QualityRevisionStatus.DRAFT
    )
    sample_plan_revision = _fk("platform_core.QualitySamplePlanRevision", null=True)
    source_document_revision = _fk("platform_core.DocumentRevision", null=True)  # scan CLEAN (trigger)
    change_reason = models.CharField(max_length=500)
    effective_from = models.DateTimeField(null=True, blank=True)  # given with the approval
    effective_to = models.DateTimeField(null=True, blank=True)  # NULL = no end; equal to the start = never
    # the end a person gave; ``effective_to`` may be earlier because of a successor and goes back to this one
    # when the successor is retired before it starts (REV-1260)
    planned_effective_to = models.DateTimeField(null=True, blank=True)
    submitted_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "quality_spec_revision"
        constraints = [
            UniqueConstraint(fields=["spec", "revision_no"], name="uq_quality_spec_revision_no"),
            # the approval says from when; only approved revisions have a window (REV-1225)
            set_exactly_when(
                "ck_quality_spec_revision_effective_approved", states("status", _IN_FORCE), "effective_from"
            ),
            CheckConstraint(
                condition=(Q(effective_to__isnull=True) & ~states("status", _ENDED))
                | (all_set("effective_from", "effective_to") & Q(effective_to__gte=F("effective_from"))),
                name="ck_quality_spec_revision_effective_window",
            ),
            CheckConstraint(
                condition=Q(planned_effective_to__isnull=True)
                | (Q(effective_to__isnull=False) & Q(effective_to__lte=F("planned_effective_to"))),
                name="ck_quality_spec_revision_planned_end",
            ),
            *_revision_constraints("quality_spec_revision"),
        ]
        indexes = [
            models.Index(fields=["spec", "status"], name="ix_qsrev_spec_status"),
            models.Index(fields=["sample_plan_revision"], name="ix_qsrev_sample_plan_rev"),
            models.Index(fields=["source_document_revision"], name="ix_qsrev_source_document"),
            models.Index(fields=["submitted_by"], name="ix_qsrev_submitted_by"),
            models.Index(fields=["decided_by"], name="ix_qsrev_decided_by"),
            *_audit_indexes("qsrev"),
        ]

    def __str__(self) -> str:
        return f"{self.spec_id} r{self.revision_no} [{self.status}]"


class CharacteristicKind(models.TextChoices):
    MEASURED = "MEASURED", "Measured"
    VISUAL = "VISUAL", "Visual"


class QualitySpecCharacteristic(AuditColumns):
    """Target / Lower / Upper / UOM of one characteristic; every value is typed in by the factory."""

    id = _uuid()
    spec_revision = _fk("platform_core.QualitySpecRevision")
    characteristic_no = models.IntegerField()
    name_fa = models.CharField(max_length=200)
    method_fa = models.CharField(max_length=500, null=True, blank=True)
    kind = models.CharField(max_length=8, choices=CharacteristicKind.choices)
    target = _limit()
    lower = _limit()
    upper = _limit()
    uom = models.CharField(max_length=UOM_TEXT_MAX, null=True, blank=True)
    instrument_required = models.BooleanField(db_default=False)

    class Meta:
        db_table = "quality_spec_characteristic"
        constraints = [
            UniqueConstraint(
                fields=["spec_revision", "characteristic_no"], name="uq_quality_spec_characteristic_no"
            ),
            CheckConstraint(
                condition=Q(characteristic_no__gte=1), name="ck_quality_spec_characteristic_no_pos"
            ),
            CheckConstraint(condition=filled("name_fa"), name="ck_quality_spec_characteristic_name"),
            CheckConstraint(
                condition=filled("method_fa", null=True), name="ck_quality_spec_characteristic_method"
            ),
            status_check("quality_spec_characteristic", "kind", CharacteristicKind.values),
            CheckConstraint(
                condition=(Q(lower__isnull=True) | Q(target__isnull=True) | Q(lower__lte=F("target")))
                & (Q(target__isnull=True) | Q(upper__isnull=True) | Q(target__lte=F("upper")))
                & (Q(lower__isnull=True) | Q(upper__isnull=True) | Q(lower__lte=F("upper"))),
                name="ck_quality_spec_characteristic_limit_order",
            ),
            CheckConstraint(
                condition=filled("uom", null=True) & (all_null("target", "lower", "upper") | all_set("uom")),
                name="ck_quality_spec_characteristic_limit_has_uom",
            ),
            _row_version("quality_spec_characteristic"),
        ]
        indexes = _audit_indexes("qschar")

    def __str__(self) -> str:
        return f"{self.characteristic_no} of {self.spec_revision_id}"


class QualitySpecGradeCriterion(AuditColumns):
    """Factory text of what a grade requires (optionally for one characteristic); never interpreted."""

    id = _uuid()
    spec_revision = _fk("platform_core.QualitySpecRevision")
    criterion_no = models.IntegerField()
    grade = _fk("platform_core.QualityGrade")
    characteristic = _fk("platform_core.QualitySpecCharacteristic", null=True)
    criterion_fa = models.CharField(max_length=1000)

    class Meta:
        db_table = "quality_spec_grade_criterion"
        constraints = [
            UniqueConstraint(
                fields=["spec_revision", "criterion_no"], name="uq_quality_spec_grade_criterion_no"
            ),
            CheckConstraint(condition=Q(criterion_no__gte=1), name="ck_quality_spec_grade_criterion_no_pos"),
            CheckConstraint(condition=filled("criterion_fa"), name="ck_quality_spec_grade_criterion_text"),
            _row_version("quality_spec_grade_criterion"),
        ]
        indexes = [
            models.Index(fields=["grade"], name="ix_qscrit_grade"),
            models.Index(fields=["characteristic"], name="ix_qscrit_characteristic"),
            *_audit_indexes("qscrit"),
        ]

    def __str__(self) -> str:
        return f"criterion {self.criterion_no} of {self.spec_revision_id}"


# ------------------------------------------------------------------------------------------- NCR
class NcrState(models.TextChoices):
    OPEN = "OPEN", "Open"
    CONTAINED = "CONTAINED", "Contained"
    INVESTIGATED = "INVESTIGATED", "Root cause known"
    ACTION_APPROVED = "ACTION_APPROVED", "Action plan approved"
    VERIFIED = "VERIFIED", "Effectiveness verified"
    CLOSED = "CLOSED", "Closed with evidence"


class NcrSubjectKind(models.TextChoices):
    """WORK_BATCH and QC_SUBMISSION follow with PHASE_07."""

    MATERIAL_LOT = "MATERIAL_LOT", "Material lot"
    SERIAL = "SERIAL", "Serial"


_AFTER_OPEN = [s for s in NcrState.values if s != NcrState.OPEN]
_ANALYSED = [NcrState.INVESTIGATED, NcrState.ACTION_APPROVED, NcrState.VERIFIED, NcrState.CLOSED]
_PLAN_APPROVED = [NcrState.ACTION_APPROVED, NcrState.VERIFIED, NcrState.CLOSED]
_VERIFIED = [NcrState.VERIFIED, NcrState.CLOSED]


class QualityNcr(EditedColumns):
    """A non-conformity case. CLOSED only from VERIFIED, with evidence (QC-03, P08-INV-10); never deleted."""

    id = _uuid()
    ncr_no = models.CharField(max_length=DOC_NO_MAX)
    state = models.CharField(max_length=16, choices=NcrState.choices, db_default=NcrState.OPEN)
    subject_kind = models.CharField(max_length=16, choices=NcrSubjectKind.choices)
    material_lot = _fk("platform_core.MaterialLot", null=True)
    serial = _fk("platform_core.Serial", null=True)
    required_grade_text = models.CharField(max_length=GRADE_TEXT_MAX, null=True, blank=True)  # snapshot
    severity = models.CharField(max_length=8, choices=DefectSeverity.choices)
    title_fa = models.CharField(max_length=200)
    description_fa = models.CharField(max_length=2000)
    affected_quantity = _limit()
    affected_uom = models.CharField(max_length=UOM_TEXT_MAX, null=True, blank=True)
    containment_note = models.CharField(max_length=1000, null=True, blank=True)
    quality_hold = _fk("platform_core.QualityHold", null=True)  # existing PHASE_06 hold of the lot
    no_hold_reason = models.CharField(max_length=500, null=True, blank=True)
    contained_by = _user_fk()
    contained_at = models.DateTimeField(null=True, blank=True)
    root_cause_fa = models.CharField(max_length=2000, null=True, blank=True)
    investigated_by = _user_fk()
    investigated_at = models.DateTimeField(null=True, blank=True)
    action_plan_approved_by = _user_fk()
    action_plan_approved_at = models.DateTimeField(null=True, blank=True)
    verified_by = _user_fk()
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_note = models.CharField(max_length=1000, null=True, blank=True)
    closed_by = _user_fk()
    closed_at = models.DateTimeField(null=True, blank=True)
    closure_note = models.CharField(max_length=1000, null=True, blank=True)

    class Meta:
        db_table = "quality_ncr"
        constraints = [
            UniqueConstraint(fields=["ncr_no"], name="uq_quality_ncr_no"),
            CheckConstraint(condition=filled("ncr_no"), name="ck_quality_ncr_no"),
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_quality_ncr_author"),
            status_check("quality_ncr", "state", NcrState.values),
            status_check("quality_ncr", "subject_kind", NcrSubjectKind.values),
            status_check("quality_ncr", "severity", DefectSeverity.values),
            CheckConstraint(
                condition=(Q(subject_kind=NcrSubjectKind.MATERIAL_LOT) & all_set("material_lot"))
                & all_null("serial")
                | (Q(subject_kind=NcrSubjectKind.SERIAL) & all_set("serial") & all_null("material_lot")),
                name="ck_quality_ncr_one_subject",
            ),
            CheckConstraint(
                condition=filled("required_grade_text", null=True), name="ck_quality_ncr_required_grade_text"
            ),
            CheckConstraint(condition=text_len("title_fa", 3, 200), name="ck_quality_ncr_title"),
            CheckConstraint(condition=text_len("description_fa", 3, 2000), name="ck_quality_ncr_description"),
            CheckConstraint(
                condition=all_null("affected_quantity", "affected_uom")
                | (Q(affected_quantity__gte=0) & all_set("affected_uom") & filled("affected_uom")),
                name="ck_quality_ncr_affected_quantity_uom",
            ),
            set_exactly_when(
                "ck_quality_ncr_contained",
                states("state", _AFTER_OPEN),
                "containment_note",
                "contained_by",
                "contained_at",
            ),
            CheckConstraint(
                condition=text_len("containment_note", 3, 1000, null=True),
                name="ck_quality_ncr_containment_note",
            ),
            # an existing hold of the lot, or the reason why none is needed - exactly one of them
            CheckConstraint(
                condition=(Q(state=NcrState.OPEN) & all_null("quality_hold", "no_hold_reason"))
                | (~Q(state=NcrState.OPEN) & all_set("quality_hold") & all_null("no_hold_reason"))
                | (~Q(state=NcrState.OPEN) & all_null("quality_hold") & all_set("no_hold_reason")),
                name="ck_quality_ncr_hold_or_reason",
            ),
            CheckConstraint(
                condition=text_len("no_hold_reason", 3, 500, null=True), name="ck_quality_ncr_no_hold_reason"
            ),
            CheckConstraint(
                condition=all_null("quality_hold") | Q(subject_kind=NcrSubjectKind.MATERIAL_LOT),
                name="ck_quality_ncr_hold_lot_only",
            ),
            set_exactly_when(
                "ck_quality_ncr_investigated",
                states("state", _ANALYSED),
                "root_cause_fa",
                "investigated_by",
                "investigated_at",
            ),
            CheckConstraint(
                condition=text_len("root_cause_fa", 3, 2000, null=True), name="ck_quality_ncr_root_cause"
            ),
            # the way back to INVESTIGATED clears the approval: the new plan needs a new one (6.6)
            set_exactly_when(
                "ck_quality_ncr_plan_approved",
                states("state", _PLAN_APPROVED),
                "action_plan_approved_by",
                "action_plan_approved_at",
            ),
            set_exactly_when(
                "ck_quality_ncr_verified",
                states("state", _VERIFIED),
                "verified_by",
                "verified_at",
                "verification_note",
            ),
            CheckConstraint(
                condition=text_len("verification_note", 3, 1000, null=True),
                name="ck_quality_ncr_verification_note",
            ),
            set_exactly_when(
                "ck_quality_ncr_closed", Q(state=NcrState.CLOSED), "closed_by", "closed_at", "closure_note"
            ),
            CheckConstraint(
                condition=text_len("closure_note", 3, 1000, null=True), name="ck_quality_ncr_closure_note"
            ),
            _row_version("quality_ncr"),
        ]
        indexes = [
            models.Index(fields=["state", "severity", "created_at"], name="ix_qncr_list"),
            models.Index(fields=["material_lot"], name="ix_qncr_material_lot"),
            models.Index(fields=["serial"], name="ix_qncr_serial"),
            models.Index(fields=["quality_hold"], name="ix_qncr_quality_hold"),
            models.Index(fields=["contained_by"], name="ix_qncr_contained_by"),
            models.Index(fields=["investigated_by"], name="ix_qncr_investigated_by"),
            models.Index(fields=["action_plan_approved_by"], name="ix_qncr_plan_approved_by"),
            models.Index(fields=["verified_by"], name="ix_qncr_verified_by"),
            models.Index(fields=["closed_by"], name="ix_qncr_closed_by"),
            *_audit_indexes("qncr"),
        ]

    def __str__(self) -> str:
        return f"{self.ncr_no} [{self.state}]"


class QualityNcrDefect(models.Model):
    """Defects of a case; the set changes only while the case is OPEN (rows are added / removed only)."""

    id = _uuid()
    ncr = _fk("platform_core.QualityNcr")
    defect = _fk("platform_core.QualityDefect")  # APPROVED (trigger)
    created_by = _user_fk()
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_ncr_defect"
        constraints = [UniqueConstraint(fields=["ncr", "defect"], name="uq_quality_ncr_defect")]
        indexes = [
            models.Index(fields=["defect"], name="ix_qncrdef_defect"),
            models.Index(fields=["created_by"], name="ix_qncrdef_created_by"),
        ]

    def __str__(self) -> str:
        return f"{self.ncr_id}: {self.defect_id}"


class QualityNcrTransition(models.Model):
    """Append-only history of a case, written only by the database (trigger on ``quality_ncr``)."""

    id = models.BigAutoField(primary_key=True)  # order of the history; internal surrogate
    ncr = _fk("platform_core.QualityNcr")
    from_state = models.CharField(max_length=16, choices=NcrState.choices, null=True, blank=True)
    to_state = models.CharField(max_length=16, choices=NcrState.choices)
    actor = _user_fk(null=False)
    at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_ncr_transition"
        constraints = [
            CheckConstraint(
                condition=Q(from_state__isnull=True, to_state=NcrState.OPEN)
                | Q(from_state=NcrState.OPEN, to_state=NcrState.CONTAINED)
                | Q(from_state=NcrState.CONTAINED, to_state=NcrState.INVESTIGATED)
                | Q(from_state=NcrState.INVESTIGATED, to_state=NcrState.ACTION_APPROVED)
                | Q(from_state=NcrState.ACTION_APPROVED, to_state=NcrState.INVESTIGATED)
                | Q(from_state=NcrState.ACTION_APPROVED, to_state=NcrState.VERIFIED)
                | Q(from_state=NcrState.VERIFIED, to_state=NcrState.CLOSED),
                name="ck_quality_ncr_transition_legal",
            )
        ]
        indexes = [
            models.Index(fields=["ncr", "id"], name="ix_qncrtr_ncr"),
            models.Index(fields=["actor"], name="ix_qncrtr_actor"),
        ]

    def __str__(self) -> str:
        return f"{self.ncr_id}: {self.from_state} -> {self.to_state}"


# ------------------------------------------------------------------------------------------- CAPA
class CapaState(models.TextChoices):
    PLANNED = "PLANNED", "Planned"
    APPROVED = "APPROVED", "Approved"
    DONE = "DONE", "Done, effect not checked"
    EFFECTIVE = "EFFECTIVE", "Effective"
    NOT_EFFECTIVE = "NOT_EFFECTIVE", "Not effective (answered by a new action)"
    CANCELLED = "CANCELLED", "Cancelled"


class CapaKind(models.TextChoices):
    CORRECTIVE = "CORRECTIVE", "Corrective"
    PREVENTIVE = "PREVENTIVE", "Preventive"


_CAPA_DONE = [CapaState.DONE, CapaState.EFFECTIVE, CapaState.NOT_EFFECTIVE]


class QualityCapaAction(EditedColumns):
    """A corrective / preventive action of a case. A NOT_EFFECTIVE action stays and is answered by a new one
    that names it (``supersedes``); at most one live answer per action."""

    id = _uuid()
    ncr = _fk("platform_core.QualityNcr")
    action_no = models.IntegerField()
    kind = models.CharField(max_length=10, choices=CapaKind.choices)
    state = models.CharField(max_length=16, choices=CapaState.choices, db_default=CapaState.PLANNED)
    description_fa = models.CharField(max_length=2000)
    owner = _user_fk(null=False)
    due_at = models.DateTimeField(null=True, blank=True)
    supersedes = _fk("platform_core.QualityCapaAction", null=True)
    approved_by = _user_fk()
    approved_at = models.DateTimeField(null=True, blank=True)
    completed_by = _user_fk()
    completed_at = models.DateTimeField(null=True, blank=True)
    completion_note = models.CharField(max_length=1000, null=True, blank=True)
    cancelled_by = _user_fk()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_capa_action"
        constraints = [
            UniqueConstraint(fields=["ncr", "action_no"], name="uq_quality_capa_action_no"),
            UniqueConstraint(
                fields=["supersedes"],
                condition=~Q(state=CapaState.CANCELLED),
                name="uq_quality_capa_action_one_live_answer",
            ),
            CheckConstraint(condition=Q(action_no__gte=1), name="ck_quality_capa_action_no_pos"),
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_quality_capa_action_planner"),
            status_check("quality_capa_action", "kind", CapaKind.values),
            status_check("quality_capa_action", "state", CapaState.values),
            CheckConstraint(
                condition=text_len("description_fa", 3, 2000), name="ck_quality_capa_action_description"
            ),
            CheckConstraint(condition=~Q(supersedes=F("id")), name="ck_quality_capa_action_not_own_answer"),
            # CANCELLED keeps the approval, if there was one: "cancelled after approval" stays visible
            CheckConstraint(
                condition=(Q(state=CapaState.PLANNED) & all_null("approved_by", "approved_at"))
                | (states("state", [CapaState.APPROVED, *_CAPA_DONE]) & all_set("approved_by", "approved_at"))
                | (
                    Q(state=CapaState.CANCELLED)
                    & (all_set("approved_by", "approved_at") | all_null("approved_by", "approved_at"))
                ),
                name="ck_quality_capa_action_approved",
            ),
            CheckConstraint(
                condition=Q(approved_by__isnull=True)
                | (~Q(approved_by=F("owner")) & ~Q(approved_by=F("created_by"))),
                name="ck_quality_capa_action_approved_by_other",
            ),
            set_exactly_when(
                "ck_quality_capa_action_completed",
                states("state", _CAPA_DONE),
                "completed_by",
                "completed_at",
                "completion_note",
            ),
            CheckConstraint(
                condition=text_len("completion_note", 3, 1000, null=True),
                name="ck_quality_capa_action_completion_note",
            ),
            set_exactly_when(
                "ck_quality_capa_action_cancelled",
                Q(state=CapaState.CANCELLED),
                "cancelled_by",
                "cancelled_at",
                "cancel_reason",
            ),
            CheckConstraint(
                condition=text_len("cancel_reason", 3, 500, null=True),
                name="ck_quality_capa_action_cancel_reason",
            ),
            # an APPROVED action is cancelled by neither its owner nor its planner (6.7)
            CheckConstraint(
                condition=Q(cancelled_by__isnull=True)
                | Q(approved_by__isnull=True)
                | (~Q(cancelled_by=F("owner")) & ~Q(cancelled_by=F("created_by"))),
                name="ck_quality_capa_action_cancelled_by_other",
            ),
            _row_version("quality_capa_action"),
        ]
        indexes = [
            models.Index(fields=["ncr", "state"], name="ix_qcapa_ncr_state"),
            models.Index(fields=["owner", "state", "due_at"], name="ix_qcapa_owner_open"),
            models.Index(fields=["supersedes"], name="ix_qcapa_supersedes"),
            models.Index(fields=["approved_by"], name="ix_qcapa_approved_by"),
            models.Index(fields=["completed_by"], name="ix_qcapa_completed_by"),
            models.Index(fields=["cancelled_by"], name="ix_qcapa_cancelled_by"),
            *_audit_indexes("qcapa"),
        ]

    def __str__(self) -> str:
        return f"action {self.action_no} of {self.ncr_id} [{self.state}]"


class EffectivenessResult(models.TextChoices):
    EFFECTIVE = "EFFECTIVE", "Effective"
    NOT_EFFECTIVE = "NOT_EFFECTIVE", "Not effective"


class QualityCapaCheck(models.Model):
    """The effectiveness check of a DONE action (append-only). Both results end the action, so it has one
    check; the checker is neither the owner nor the person who did it (trigger)."""

    id = _uuid()
    capa_action = _fk("platform_core.QualityCapaAction")
    result = models.CharField(max_length=16, choices=EffectivenessResult.choices)
    note = models.CharField(max_length=1000)
    checked_by = _user_fk(null=False)
    checked_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_capa_check"
        constraints = [
            UniqueConstraint(fields=["capa_action"], name="uq_quality_capa_check_action"),
            status_check("quality_capa_check", "result", EffectivenessResult.values),
            CheckConstraint(condition=text_len("note", 3, 1000), name="ck_quality_capa_check_note"),
        ]
        indexes = [models.Index(fields=["checked_by"], name="ix_qcapachk_checked_by")]

    def __str__(self) -> str:
        return f"{self.capa_action_id}: {self.result}"


# ------------------------------------------------------------------------------------------- evidence
class EvidenceStage(models.TextChoices):
    GENERAL = "GENERAL", "Added to the case"
    INVESTIGATION = "INVESTIGATION", "Root cause analysis"
    ACTION_COMPLETION = "ACTION_COMPLETION", "An action was done"
    EFFECTIVENESS = "EFFECTIVENESS", "Effectiveness check of an action"
    VERIFICATION = "VERIFICATION", "Verification of the case"
    CLOSURE = "CLOSURE", "Closure of the case"


class QualityNcrEvidence(models.Model):
    """Evidence files of a case (append-only): CLEAN document revisions only (P08-INV-13, trigger). The stage
    says what the file proves; an action or check stage names its action or check."""

    id = _uuid()
    ncr = _fk("platform_core.QualityNcr")
    stage = models.CharField(max_length=20, choices=EvidenceStage.choices)
    capa_action = _fk("platform_core.QualityCapaAction", null=True)
    capa_check = _fk("platform_core.QualityCapaCheck", null=True)
    document_revision = _fk("platform_core.DocumentRevision")
    note = models.CharField(max_length=500, null=True, blank=True)
    added_by = _user_fk(null=False)
    added_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_ncr_evidence"
        constraints = [
            UniqueConstraint(
                fields=["ncr", "stage", "capa_action", "capa_check", "document_revision"],
                nulls_distinct=False,
                name="uq_quality_ncr_evidence_document",
            ),
            status_check("quality_ncr_evidence", "stage", EvidenceStage.values),
            CheckConstraint(
                condition=(Q(stage=EvidenceStage.ACTION_COMPLETION) & all_set("capa_action"))
                & all_null("capa_check")
                | (Q(stage=EvidenceStage.EFFECTIVENESS) & all_set("capa_check") & all_null("capa_action"))
                | (
                    ~states("stage", [EvidenceStage.ACTION_COMPLETION, EvidenceStage.EFFECTIVENESS])
                    & all_null("capa_action", "capa_check")
                ),
                name="ck_quality_ncr_evidence_stage_reference",
            ),
            CheckConstraint(condition=filled("note", null=True), name="ck_quality_ncr_evidence_note"),
        ]
        indexes = [
            models.Index(fields=["capa_action"], name="ix_qncrev_capa_action"),
            models.Index(fields=["capa_check"], name="ix_qncrev_capa_check"),
            models.Index(fields=["document_revision"], name="ix_qncrev_document"),
            models.Index(fields=["added_by"], name="ix_qncrev_added_by"),
        ]

    def __str__(self) -> str:
        return f"{self.ncr_id} {self.stage}"


# ------------------------------------------------------------------------------------------- defect report
class DefectReportStatus(models.TextChoices):
    REPORTED = "REPORTED", "Reported"
    LINKED_TO_NCR = "LINKED_TO_NCR", "Linked to a case"
    DISMISSED = "DISMISSED", "Dismissed with a note"


class QualityDefectReport(AuditColumns):
    """Raw report from the shop floor; not a QC result, changes no quantity. The batch reference follows with
    PHASE_07 (a report may therefore name no serial)."""

    id = _uuid()
    serial = _fk("platform_core.Serial", null=True)
    description_fa = models.CharField(max_length=1000)
    status = models.CharField(
        max_length=16, choices=DefectReportStatus.choices, db_default=DefectReportStatus.REPORTED
    )
    ncr = _fk("platform_core.QualityNcr", null=True)
    triage_note = models.CharField(max_length=500, null=True, blank=True)
    triaged_by = _user_fk()
    triaged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "quality_defect_report"
        constraints = [
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_quality_defect_report_reporter"),
            status_check("quality_defect_report", "status", DefectReportStatus.values),
            CheckConstraint(
                condition=text_len("description_fa", 3, 1000), name="ck_quality_defect_report_description"
            ),
            set_exactly_when(
                "ck_quality_defect_report_linked", Q(status=DefectReportStatus.LINKED_TO_NCR), "ncr"
            ),
            set_exactly_when(
                "ck_quality_defect_report_triaged",
                ~Q(status=DefectReportStatus.REPORTED),
                "triage_note",
                "triaged_by",
                "triaged_at",
            ),
            CheckConstraint(
                condition=text_len("triage_note", 3, 500, null=True), name="ck_quality_defect_report_note"
            ),
            _row_version("quality_defect_report"),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="ix_qdefrep_list"),
            models.Index(fields=["serial"], name="ix_qdefrep_serial"),
            models.Index(fields=["ncr"], name="ix_qdefrep_ncr"),
            models.Index(fields=["triaged_by"], name="ix_qdefrep_triaged_by"),
            *_audit_indexes("qdefrep"),
        ]

    def __str__(self) -> str:
        return f"defect report {self.id} [{self.status}]"


class QualityDefectReportEvidence(models.Model):
    """Photos / files of a defect report (append-only, CLEAN only)."""

    id = _uuid()
    defect_report = _fk("platform_core.QualityDefectReport")
    document_revision = _fk("platform_core.DocumentRevision")
    added_by = _user_fk(null=False)
    added_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_defect_report_evidence"
        constraints = [
            UniqueConstraint(
                fields=["defect_report", "document_revision"],
                name="uq_quality_defect_report_evidence_document",
            )
        ]
        indexes = [
            models.Index(fields=["document_revision"], name="ix_qdefrepev_document"),
            models.Index(fields=["added_by"], name="ix_qdefrepev_added_by"),
        ]

    def __str__(self) -> str:
        return f"{self.defect_report_id}: {self.document_revision_id}"


# ------------------------------------------------------------------------------------------- deviation permit
class DeviationKind(models.TextChoices):
    GRADE_DIFFERENCE = "GRADE_DIFFERENCE", "Lower grade than required (DEC-019 Q1)"
    MATERIAL_SUBSTITUTION = "MATERIAL_SUBSTITUTION", "Material substitution"
    APPEARANCE_CHANGE = "APPEARANCE_CHANGE", "Appearance change"
    PROCESS_CHANGE = "PROCESS_CHANGE", "Process change"


class DeviationState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted (content frozen)"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    EXPIRED = "EXPIRED", "Window over"
    REVOKED = "REVOKED", "Revoked"


class DeviationCapacity(models.TextChoices):
    """A lower grade needs QA and COMMERCIAL (DEC-019 Q6, decided); other kinds: N8-8 (open)."""

    QA = "QA", "Quality"
    ENGINEERING = "ENGINEERING", "Engineering"
    PLANNING = "PLANNING", "Planning"
    COMMERCIAL = "COMMERCIAL", "Commercial (customer consent)"


class QualityDeviationPermit(EditedColumns):
    """Permit limited to one serial, a quantity, a revision and a time window. It covers exactly its accepted
    grade (P08-INV-12); a permit of another kind names no grade.

    "Used up" is no state (REV-1208): remaining = ``quantity`` - the quantity of the release records that name
    this permit and are not withdrawn (REV-1209). Dispatch moves use inside that reservation and changes
    nothing here. Release record and use ledger need PHASE_07 / 09, so nothing can use a permit yet."""

    id = _uuid()
    permit_no = models.CharField(max_length=DOC_NO_MAX)
    kind = models.CharField(max_length=24, choices=DeviationKind.choices)
    state = models.CharField(max_length=10, choices=DeviationState.choices, db_default=DeviationState.DRAFT)
    serial = _fk("platform_core.Serial")
    spec_revision = _fk("platform_core.QualitySpecRevision", null=True)
    technical_package = _fk("platform_core.TechnicalPackage", null=True)
    material = _fk("platform_core.MaterialItem", null=True)
    required_grade = _fk("platform_core.QualityGrade", null=True)
    accepted_grade = _fk("platform_core.QualityGrade", null=True)
    quantity = models.IntegerField()
    unit = models.ForeignKey(
        "platform_core.UnitOfMeasure",
        on_delete=models.PROTECT,
        related_name="+",
        db_column="uom_code",
        db_index=False,
    )
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    justification_fa = models.CharField(max_length=2000)
    customer_consent_document_revision = _fk("platform_core.DocumentRevision", null=True)
    submitted_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)  # when the last needed approval was given
    rejected_by = _user_fk()
    rejected_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=500, null=True, blank=True)
    revoked_by = _user_fk()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_deviation_permit"
        constraints = [
            UniqueConstraint(fields=["permit_no"], name="uq_quality_deviation_permit_no"),
            CheckConstraint(condition=filled("permit_no"), name="ck_quality_deviation_permit_no"),
            CheckConstraint(
                condition=Q(created_by__isnull=False), name="ck_quality_deviation_permit_requester"
            ),
            status_check("quality_deviation_permit", "kind", DeviationKind.values),
            status_check("quality_deviation_permit", "state", DeviationState.values),
            CheckConstraint(
                condition=(
                    Q(kind=DeviationKind.GRADE_DIFFERENCE) & all_set("required_grade", "accepted_grade")
                )
                | (~Q(kind=DeviationKind.GRADE_DIFFERENCE) & all_null("required_grade", "accepted_grade")),
                name="ck_quality_deviation_permit_grades_by_kind",
            ),
            CheckConstraint(
                condition=Q(required_grade__isnull=True) | ~Q(required_grade=F("accepted_grade")),
                name="ck_quality_deviation_permit_grades_differ",
            ),
            CheckConstraint(
                condition=Q(spec_revision__isnull=False) | Q(technical_package__isnull=False),
                name="ck_quality_deviation_permit_names_revision",
            ),
            CheckConstraint(condition=Q(quantity__gt=0), name="ck_quality_deviation_permit_quantity_pos"),
            CheckConstraint(condition=Q(unit__in=["PIECE", "PAIR"]), name="ck_quality_deviation_permit_unit"),
            CheckConstraint(
                condition=Q(valid_from__lt=F("valid_to")), name="ck_quality_deviation_permit_window"
            ),
            CheckConstraint(
                condition=text_len("justification_fa", 3, 2000),
                name="ck_quality_deviation_permit_justification",
            ),
            set_exactly_when(
                "ck_quality_deviation_permit_submitted",
                ~Q(state=DeviationState.DRAFT),
                "submitted_by",
                "submitted_at",
            ),
            set_exactly_when(
                "ck_quality_deviation_permit_approved",
                ~states("state", [DeviationState.DRAFT, DeviationState.SUBMITTED, DeviationState.REJECTED]),
                "approved_at",
            ),
            set_exactly_when(
                "ck_quality_deviation_permit_rejected",
                Q(state=DeviationState.REJECTED),
                "rejected_by",
                "rejected_at",
                "reject_reason",
            ),
            set_exactly_when(
                "ck_quality_deviation_permit_revoked",
                Q(state=DeviationState.REVOKED),
                "revoked_by",
                "revoked_at",
                "revoke_reason",
            ),
            CheckConstraint(
                condition=text_len("reject_reason", 3, 500, null=True)
                & text_len("revoke_reason", 3, 500, null=True),
                name="ck_quality_deviation_permit_end_reason",
            ),
            CheckConstraint(
                condition=(
                    Q(rejected_by__isnull=True)
                    | (~Q(rejected_by=F("created_by")) & ~Q(rejected_by=F("submitted_by")))
                )
                & (
                    Q(revoked_by__isnull=True)
                    | (~Q(revoked_by=F("created_by")) & ~Q(revoked_by=F("submitted_by")))
                ),
                name="ck_quality_deviation_permit_ended_by_other",
            ),
            _row_version("quality_deviation_permit"),
        ]
        indexes = [
            models.Index(fields=["serial", "state"], name="ix_qdevp_serial_state"),
            models.Index(fields=["state", "valid_to"], name="ix_qdevp_state_valid_to"),
            models.Index(fields=["spec_revision"], name="ix_qdevp_spec_revision"),
            models.Index(fields=["technical_package"], name="ix_qdevp_package"),
            models.Index(fields=["material"], name="ix_qdevp_material"),
            models.Index(fields=["required_grade"], name="ix_qdevp_required_grade"),
            models.Index(fields=["accepted_grade"], name="ix_qdevp_accepted_grade"),
            models.Index(fields=["unit"], name="ix_qdevp_unit"),
            models.Index(fields=["customer_consent_document_revision"], name="ix_qdevp_consent"),
            models.Index(fields=["submitted_by"], name="ix_qdevp_submitted_by"),
            models.Index(fields=["rejected_by"], name="ix_qdevp_rejected_by"),
            models.Index(fields=["revoked_by"], name="ix_qdevp_revoked_by"),
            *_audit_indexes("qdevp"),
        ]

    def __str__(self) -> str:
        return f"{self.permit_no} [{self.kind}, {self.state}]"


class QualityDeviationPermitApproval(models.Model):
    """One approval per capacity (append-only); never by the person who asked for the permit (trigger)."""

    id = _uuid()
    permit = _fk("platform_core.QualityDeviationPermit")
    capacity = models.CharField(max_length=12, choices=DeviationCapacity.choices)
    note = models.CharField(max_length=500)
    approved_by = _user_fk(null=False)
    approved_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_deviation_permit_approval"
        constraints = [
            UniqueConstraint(
                fields=["permit", "capacity"], name="uq_quality_deviation_permit_approval_capacity"
            ),
            status_check("quality_deviation_permit_approval", "capacity", DeviationCapacity.values),
            CheckConstraint(
                condition=text_len("note", 3, 500), name="ck_quality_deviation_permit_approval_note"
            ),
        ]
        indexes = [models.Index(fields=["approved_by"], name="ix_qdevpapp_approved_by")]

    def __str__(self) -> str:
        return f"{self.permit_id}: {self.capacity}"
