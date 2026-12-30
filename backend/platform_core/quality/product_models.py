"""Product inspection, QC decision, release and return tables (PHASE_08 / 08.2b; WORK-AHEAD: the phase is not
formally started). Design: docs/discovery/PHASE_08_DISCOVERY.md sections 4 - 6.

Tables and database rules only: no engine, no API, no connected port. The rules over several rows are the
triggers of the guard migration.

* PHASE_07 owns the batch and the QC submission (foreign keys). PHASE_09 has no tables yet: return, receipt
  and shipment line are plain ids. PHASE_09 will put foreign keys on :class:`QualityReleaseRecord`.
* A release record is one grade, one whole quantity and never changes. It carries work batch, submission and
  (except for goods that a customer sent back) the disposition, also after a recount or a correction.
* **Lock order** (P08-INV-27): work order, work batch, QC release record, deviation permit, stock balance;
  several rows of one kind in ascending id.
* The inspection of a material lot has its own tables (``lot_models``).
* The effect of an invalid calibration is N8-7 (open): the state is recorded truthfully and nothing
  is refused because of it.
"""

from __future__ import annotations

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.quality.common import (
    DOC_NO_MAX,
    GRADE_TEXT_MAX,
    UOM_TEXT_MAX,
    DefectSeverity,
    all_null,
    all_set,
    filled,
    set_exactly_when,
    states,
    text_len,
)
from platform_core.quality.models import EditedColumns, _uuid

UUID_09 = "id of PHASE_09, no foreign key until its table exists"


def _unit() -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        "platform_core.UnitOfMeasure",
        on_delete=models.PROTECT,
        related_name="+",
        db_column="uom_code",
        db_index=False,
    )


def _ix(short: str, *fields: str) -> list[models.Index]:
    return [models.Index(fields=[f], name=f"ix_{short}_{f}"[:30]) for f in fields]


def _pos(table: str, *fields: str) -> list[CheckConstraint]:
    return [
        CheckConstraint(condition=Q(**{f"{f}__isnull": True}) | Q(**{f"{f}__gte": 1}), name=f"ck_{table}_{f}")
        for f in fields
    ]


def _unit_check(table: str) -> CheckConstraint:
    return CheckConstraint(condition=Q(unit__in=["PIECE", "PAIR"]), name=f"ck_{table}_unit")


# ------------------------------------------------------------------------------------------- inspection
class InspectionKind(models.TextChoices):
    PRODUCT = "PRODUCT", "A QC submission of Production"
    RETURN = "RETURN", "Counted goods of a return"


class InspectionStatus(models.TextChoices):
    DRAFT = "DRAFT", "Being recorded"
    SUBMITTED = "SUBMITTED", "Finished by the inspector (content frozen)"
    DECIDED = "DECIDED", "Decided by another person"
    CANCELLED = "CANCELLED", "Cancelled with a reason"


class GradeMapping(models.TextChoices):
    EXACT_CODE = "EXACT_CODE", "The text of the order is an approved product grade"
    NOT_MAPPED = "NOT_MAPPED", "The text of the order is no approved product grade"
    NO_REQUIREMENT = "NO_REQUIREMENT", "The order names no grade"


OPEN_INSPECTION = [InspectionStatus.DRAFT, InspectionStatus.SUBMITTED]


class QualityInspection(EditedColumns):
    """One inspection of a submission or of a return. The standard, the sampling table and the required grade
    are pinned when it starts and never change (P08-INV-02); without a standard no grade is given (DEC-019
    Q3). ``open_quantity``: the pieces that were open when it was submitted (written by the database); the
    decision covers at most these."""

    id = _uuid()
    inspection_no = models.CharField(max_length=DOC_NO_MAX)
    kind = models.CharField(max_length=8, choices=InspectionKind.choices)
    status = models.CharField(
        max_length=10, choices=InspectionStatus.choices, db_default=InspectionStatus.DRAFT
    )
    qc_submission = _fk("platform_core.QcSubmission", null=True)
    return_reinspection = _fk("platform_core.QualityReturnReinspection", null=True)
    serial = _fk("platform_core.Serial")
    spec_revision = _fk("platform_core.QualitySpecRevision", null=True)
    sample_plan_revision = _fk("platform_core.QualitySamplePlanRevision", null=True)
    sample_size = models.IntegerField(null=True, blank=True)
    inspected_quantity = models.IntegerField(null=True, blank=True)
    open_quantity = models.IntegerField(null=True, blank=True)
    required_grade_text = models.CharField(max_length=GRADE_TEXT_MAX, null=True, blank=True)
    required_grade = _fk("platform_core.QualityGrade", null=True)
    required_grade_mapping = models.CharField(max_length=16, choices=GradeMapping.choices)
    required_order_version = models.IntegerField()
    required_captured_at = models.DateTimeField(db_default=Now())
    note = models.CharField(max_length=1000, null=True, blank=True)
    inspected_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = _user_fk()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_inspection"
        constraints = [
            UniqueConstraint(fields=["inspection_no"], name="uq_quality_inspection_no"),
            UniqueConstraint(
                fields=["qc_submission"],
                condition=Q(status__in=OPEN_INSPECTION),
                name="uq_quality_inspection_one_open_submission",
            ),
            UniqueConstraint(
                fields=["return_reinspection"],
                condition=Q(status__in=OPEN_INSPECTION),
                name="uq_quality_inspection_one_open_return",
            ),
            CheckConstraint(condition=filled("inspection_no"), name="ck_quality_inspection_no"),
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_quality_inspection_starter"),
            status_check("quality_inspection", "kind", InspectionKind.values),
            status_check("quality_inspection", "status", InspectionStatus.values),
            CheckConstraint(
                condition=(
                    Q(kind=InspectionKind.PRODUCT)
                    & all_set("qc_submission")
                    & all_null("return_reinspection")
                )
                | (
                    Q(kind=InspectionKind.RETURN) & all_set("return_reinspection") & all_null("qc_submission")
                ),
                name="ck_quality_inspection_subject",
            ),
            *_pos("quality_inspection", "sample_size", "inspected_quantity"),
            status_check("quality_inspection", "required_grade_mapping", GradeMapping.values),
            CheckConstraint(
                condition=(
                    Q(required_grade_mapping=GradeMapping.EXACT_CODE)
                    & all_set("required_grade_text", "required_grade")
                )
                | (
                    Q(required_grade_mapping=GradeMapping.NOT_MAPPED)
                    & all_set("required_grade_text")
                    & all_null("required_grade")
                )
                | (
                    Q(required_grade_mapping=GradeMapping.NO_REQUIREMENT)
                    & all_null("required_grade_text", "required_grade")
                ),
                name="ck_quality_inspection_required_grade",
            ),
            CheckConstraint(
                condition=Q(required_order_version__gte=0), name="ck_quality_inspection_order_version"
            ),
            CheckConstraint(condition=filled("note", null=True), name="ck_quality_inspection_note"),
            CheckConstraint(
                condition=(
                    states("status", [InspectionStatus.CANCELLED, InspectionStatus.DRAFT])
                    & all_null("inspected_by", "submitted_at", "open_quantity")
                )
                | (
                    ~Q(status=InspectionStatus.DRAFT)
                    & all_set("inspected_by", "submitted_at", "inspected_quantity", "open_quantity")
                ),
                name="ck_quality_inspection_submitted",
            ),
            set_exactly_when(
                "ck_quality_inspection_decided",
                Q(status=InspectionStatus.DECIDED),
                "decided_by",
                "decided_at",
            ),
            CheckConstraint(
                condition=Q(decided_by__isnull=True) | ~Q(decided_by=F("inspected_by")),
                name="ck_quality_inspection_decided_by_other",
            ),
            set_exactly_when(
                "ck_quality_inspection_cancelled",
                Q(status=InspectionStatus.CANCELLED),
                "cancelled_by",
                "cancelled_at",
                "cancel_reason",
            ),
            CheckConstraint(
                condition=text_len("cancel_reason", 3, 500, null=True),
                name="ck_quality_inspection_cancel_reason",
            ),
            _row_version("quality_inspection"),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="ix_qinsp_list"),
            *_ix(
                "qinsp",
                "qc_submission",
                "return_reinspection",
                "serial",
                "spec_revision",
                "sample_plan_revision",
                "required_grade",
                "inspected_by",
                "decided_by",
                "cancelled_by",
            ),
            *_audit_indexes("qinsp"),
        ]

    def __str__(self) -> str:
        return f"{self.inspection_no} [{self.kind}, {self.status}]"


class VisualResult(models.TextChoices):
    CONFORMING = "CONFORMING", "Conforming"
    NON_CONFORMING = "NON_CONFORMING", "Not conforming"


class InstrumentCalibration(models.TextChoices):
    """The first four are the states of the PHASE_07 register; the database compares them with it."""

    VALID = "VALID", "Valid"
    EXPIRED = "EXPIRED", "Expired"
    NEVER_CALIBRATED = "NEVER_CALIBRATED", "Never calibrated"
    FAILED = "FAILED", "Failed"
    NOT_VERIFIED = "NOT_VERIFIED", "Not checked"
    NOT_REQUIRED = "NOT_REQUIRED", "No instrument needed"


class MeasurementJudgement(models.TextChoices):
    WITHIN = "WITHIN", "Within the limits"
    OUTSIDE = "OUTSIDE", "Outside the limits"
    NOT_JUDGED = "NOT_JUDGED", "Not judged"


class QualityMeasurement(models.Model):
    """One measured value (append-only). A mistake is answered by a row that supersedes it."""

    id = _uuid()
    inspection = _fk("platform_core.QualityInspection")
    characteristic = _fk("platform_core.QualitySpecCharacteristic")
    sample_no = models.IntegerField()
    value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    visual_result = models.CharField(max_length=16, choices=VisualResult.choices, null=True, blank=True)
    uom = models.CharField(max_length=UOM_TEXT_MAX, null=True, blank=True)
    instrument = _fk("platform_core.MeasuringInstrument", null=True)
    instrument_calibration = models.CharField(max_length=16, choices=InstrumentCalibration.choices)
    judgement = models.CharField(max_length=12, choices=MeasurementJudgement.choices)
    supersedes = _fk("platform_core.QualityMeasurement", null=True)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_measurement"
        constraints = [
            UniqueConstraint(
                fields=["inspection", "characteristic", "sample_no"],
                condition=Q(supersedes__isnull=True),
                name="uq_quality_measurement_first",
            ),
            UniqueConstraint(fields=["supersedes"], name="uq_quality_measurement_one_successor"),
            *_pos("quality_measurement", "sample_no"),
            CheckConstraint(
                condition=(all_set("value") & all_null("visual_result"))
                | (all_null("value") & all_set("visual_result")),
                name="ck_quality_measurement_one_result",
            ),
            CheckConstraint(
                condition=Q(visual_result__isnull=True) | states("visual_result", VisualResult.values),
                name="ck_quality_measurement_visual_result",
            ),
            status_check("quality_measurement", "instrument_calibration", InstrumentCalibration.values),
            status_check("quality_measurement", "judgement", MeasurementJudgement.values),
            # P08-INV-14: a state of the register needs an instrument
            CheckConstraint(
                condition=Q(instrument_calibration=InstrumentCalibration.NOT_VERIFIED)
                | (Q(instrument_calibration=InstrumentCalibration.NOT_REQUIRED) & all_null("instrument"))
                | (~Q(instrument_calibration=InstrumentCalibration.NOT_REQUIRED) & all_set("instrument")),
                name="ck_quality_measurement_calibration_named",
            ),
            CheckConstraint(
                condition=Q(supersedes__isnull=True) | ~Q(supersedes=F("id")),
                name="ck_quality_measurement_not_itself",
            ),
        ]
        indexes = _ix("qmeas", "inspection", "characteristic", "instrument", "recorded_by")

    def __str__(self) -> str:
        return f"{self.inspection_id} #{self.sample_no}"


class QualityInspectionDefect(models.Model):
    """A defect found in an inspection (append-only); ``severity`` is the copy of the approved code."""

    id = _uuid()
    inspection = _fk("platform_core.QualityInspection")
    defect = _fk("platform_core.QualityDefect")
    severity = models.CharField(max_length=8, choices=DefectSeverity.choices)
    quantity = models.IntegerField()
    note = models.CharField(max_length=1000, null=True, blank=True)
    supersedes = _fk("platform_core.QualityInspectionDefect", null=True)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_inspection_defect"
        constraints = [
            UniqueConstraint(fields=["supersedes"], name="uq_quality_inspection_defect_one_successor"),
            status_check("quality_inspection_defect", "severity", DefectSeverity.values),
            *_pos("quality_inspection_defect", "quantity"),
            CheckConstraint(condition=filled("note", null=True), name="ck_quality_inspection_defect_note"),
            CheckConstraint(
                condition=Q(supersedes__isnull=True) | ~Q(supersedes=F("id")),
                name="ck_quality_inspection_defect_not_itself",
            ),
        ]
        indexes = _ix("qidef", "inspection", "defect", "recorded_by")

    def __str__(self) -> str:
        return f"{self.inspection_id}: {self.defect_id}"


class GradeStage(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed by an inspector"
    FINAL = "FINAL", "Decided by another person"


class QualityGradeResult(models.Model):
    """Actual grades of an inspection, in pieces per grade (append-only). A new proposal has the next number;
    FINAL rows are written with the decision."""

    id = _uuid()
    inspection = _fk("platform_core.QualityInspection")
    stage = models.CharField(max_length=8, choices=GradeStage.choices)
    proposal_no = models.IntegerField(db_default=1)
    grade = _fk("platform_core.QualityGrade")
    quantity = models.IntegerField()
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_grade_result"
        constraints = [
            UniqueConstraint(
                fields=["inspection", "stage", "proposal_no", "grade"], name="uq_quality_grade_result_grade"
            ),
            status_check("quality_grade_result", "stage", GradeStage.values),
            *_pos("quality_grade_result", "proposal_no", "quantity"),
            CheckConstraint(
                condition=Q(stage=GradeStage.PROPOSED) | Q(proposal_no=1),
                name="ck_quality_grade_result_one_final",
            ),
        ]
        indexes = _ix("qgres", "grade", "recorded_by")

    def __str__(self) -> str:
        return f"{self.inspection_id} {self.stage} {self.grade_id}"


# ------------------------------------------------------------------------------------------- disposition
class DispositionKind(models.TextChoices):
    RELEASED = "RELEASED", "Released"
    REWORK = "REWORK", "Rework"
    HOLD = "HOLD", "Held (not final)"
    SCRAP = "SCRAP", "Scrap"


class DispositionSource(models.TextChoices):
    UNDECIDED = "UNDECIDED", "From the undecided quantity"
    HELD = "HELD", "From the held quantity"


class QualityDisposition(models.Model):
    """The QC decision of one inspection (append-only), written whole in one transaction. ``id`` is the
    ``disposition_id`` that PHASE_07 stores."""

    id = _uuid()
    inspection = _fk("platform_core.QualityInspection")
    qc_submission = _fk("platform_core.QcSubmission")
    sequence_no = models.IntegerField()
    note = models.CharField(max_length=500)
    decided_by = _user_fk(null=False)
    decided_at = models.DateTimeField(db_default=Now())  # set by the database: start of the transaction

    class Meta:
        db_table = "quality_disposition"
        constraints = [
            UniqueConstraint(fields=["inspection"], name="uq_quality_disposition_inspection"),
            UniqueConstraint(fields=["qc_submission", "sequence_no"], name="uq_quality_disposition_sequence"),
            *_pos("quality_disposition", "sequence_no"),
            CheckConstraint(condition=text_len("note", 3, 500), name="ck_quality_disposition_note"),
        ]
        indexes = _ix("qdisp", "decided_by")

    def __str__(self) -> str:
        return f"{self.qc_submission_id} #{self.sequence_no}"


class QualityDispositionLine(models.Model):
    """One line of the decision (append-only). A RELEASED line of the final gate has one grade and becomes one
    release record; at another gate it has none."""

    id = _uuid()
    disposition = _fk("platform_core.QualityDisposition")
    line_no = models.IntegerField()
    kind = models.CharField(max_length=8, choices=DispositionKind.choices)
    source = models.CharField(max_length=10, choices=DispositionSource.choices)
    quantity = models.IntegerField()
    grade = _fk("platform_core.QualityGrade", null=True)
    deviation_permit = _fk("platform_core.QualityDeviationPermit", null=True)
    defect = _fk("platform_core.QualityDefect", null=True)
    ncr = _fk("platform_core.QualityNcr", null=True)
    note = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_disposition_line"
        constraints = [
            UniqueConstraint(fields=["disposition", "line_no"], name="uq_quality_disposition_line_no"),
            *_pos("quality_disposition_line", "line_no", "quantity"),
            status_check("quality_disposition_line", "kind", DispositionKind.values),
            status_check("quality_disposition_line", "source", DispositionSource.values),
            CheckConstraint(
                condition=~Q(kind=DispositionKind.HOLD, source=DispositionSource.HELD),
                name="ck_quality_disposition_line_hold_undecided",
            ),
            CheckConstraint(
                condition=Q(grade__isnull=True) | Q(kind=DispositionKind.RELEASED),
                name="ck_quality_disposition_line_grade_released",
            ),
            CheckConstraint(
                condition=Q(deviation_permit__isnull=True) | Q(grade__isnull=False),
                name="ck_quality_disposition_line_permit_grade",
            ),
            CheckConstraint(condition=filled("note", null=True), name="ck_quality_disposition_line_note"),
        ]
        indexes = _ix("qdln", "grade", "deviation_permit", "defect", "ncr")

    def __str__(self) -> str:
        return f"{self.disposition_id}/{self.line_no} {self.kind}"


class QualityDispositionReversal(models.Model):
    """A disposition is taken back once and whole (P08-INV-24). ``id`` is the ``reversal_id`` of PHASE_07."""

    id = _uuid()
    disposition = _fk("platform_core.QualityDisposition")
    reason = models.CharField(max_length=500)
    reversed_by = _user_fk(null=False)
    reversed_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_disposition_reversal"
        constraints = [
            UniqueConstraint(fields=["disposition"], name="uq_quality_disposition_reversal_once"),
            CheckConstraint(
                condition=text_len("reason", 3, 500), name="ck_quality_disposition_reversal_reason"
            ),
        ]
        indexes = _ix("qdrev", "reversed_by")

    def __str__(self) -> str:
        return f"reversal of {self.disposition_id}"


# ------------------------------------------------------------------------------------------- release record
class ReleaseOrigin(models.TextChoices):
    QC_DISPOSITION = "QC_DISPOSITION", "A RELEASED line of the final gate"
    CORRECTION = "CORRECTION", "Right grade of goods that are not received yet"
    CUSTOMER_RETURN = "CUSTOMER_RETURN", "A RELEASED part of a return"


class ReleaseState(models.TextChoices):
    ACTIVE = "ACTIVE", "May be received and shipped"
    ON_HOLD = "ON_HOLD", "Held (product hold)"
    WITHDRAWN = "WITHDRAWN", "Withdrawn (final)"


class QualityReleaseRecord(AuditColumns):
    """The released goods: one grade, one quantity, for ever. Only ``state``, the withdrawal and
    ``closed_for_receipt_quantity`` change.

    ``disposition`` is empty only for goods a customer sent back (and corrections of such a record); after a
    wrong receipt it is the original one: the good pieces are received again under it (discovery 4.2c no. 4).
    ``closed_for_receipt_quantity``: a wrong grade was found while a part was not received yet. That part is
    released again by CORRECTION records and is never received under this one; the received part comes back as
    a GRADE_ERROR return."""

    id = _uuid()
    origin = models.CharField(max_length=16, choices=ReleaseOrigin.choices)
    state = models.CharField(max_length=10, choices=ReleaseState.choices, db_default=ReleaseState.ACTIVE)
    work_batch = _fk("platform_core.WorkBatch")
    serial = _fk("platform_core.Serial")
    qc_submission = _fk("platform_core.QcSubmission")
    inspection = _fk("platform_core.QualityInspection")
    disposition = _fk("platform_core.QualityDisposition", null=True)
    disposition_line = _fk("platform_core.QualityDispositionLine", null=True)
    return_part = _fk("platform_core.QualityReturnDispositionPart", null=True)
    replaces = _fk("platform_core.QualityReleaseRecord", null=True)
    customer_return_id = models.UUIDField(null=True, blank=True, db_comment="Return " + UUID_09)
    grade = _fk("platform_core.QualityGrade")
    deviation_permit = _fk("platform_core.QualityDeviationPermit", null=True)
    quantity = models.IntegerField()
    unit = _unit()
    closed_for_receipt_quantity = models.IntegerField(db_default=0)
    released_by = _user_fk(null=False)
    released_at = models.DateTimeField(db_default=Now())
    withdrawn_by = _user_fk()
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdrawal_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_release_record"
        constraints = [
            UniqueConstraint(fields=["disposition_line"], name="uq_quality_release_record_line"),
            UniqueConstraint(fields=["return_part"], name="uq_quality_release_record_return_part"),
            status_check("quality_release_record", "origin", ReleaseOrigin.values),
            status_check("quality_release_record", "state", ReleaseState.values),
            CheckConstraint(
                condition=(
                    Q(origin=ReleaseOrigin.QC_DISPOSITION)
                    & all_set("disposition", "disposition_line")
                    & all_null("return_part", "replaces", "customer_return_id")
                )
                | (
                    Q(origin=ReleaseOrigin.CORRECTION)
                    & all_set("replaces")
                    & all_null("disposition_line", "return_part")
                    & (all_set("disposition") | all_set("customer_return_id"))
                )
                | (
                    Q(origin=ReleaseOrigin.CUSTOMER_RETURN)
                    & all_set("return_part", "customer_return_id")
                    & all_null("disposition_line", "replaces")
                ),
                name="ck_quality_release_record_origin_refs",
            ),
            CheckConstraint(
                condition=Q(replaces__isnull=True) | ~Q(replaces=F("id")),
                name="ck_quality_release_record_not_itself",
            ),
            *_pos("quality_release_record", "quantity"),
            _unit_check("quality_release_record"),
            CheckConstraint(
                condition=Q(closed_for_receipt_quantity=0)
                | (
                    Q(
                        closed_for_receipt_quantity__gte=1,
                        closed_for_receipt_quantity__lt=F("quantity"),
                    )
                    & ~Q(state=ReleaseState.WITHDRAWN)
                ),
                name="ck_quality_release_record_closed_part",
            ),
            set_exactly_when(
                "ck_quality_release_record_withdrawn",
                Q(state=ReleaseState.WITHDRAWN),
                "withdrawn_by",
                "withdrawn_at",
                "withdrawal_reason",
            ),
            CheckConstraint(
                condition=text_len("withdrawal_reason", 3, 500, null=True),
                name="ck_quality_release_record_reason",
            ),
            _row_version("quality_release_record"),
        ]
        indexes = [
            models.Index(fields=["serial", "grade", "state"], name="ix_qrel_serial_grade_state"),
            *_ix(
                "qrel",
                "work_batch",
                "qc_submission",
                "inspection",
                "disposition",
                "replaces",
                "customer_return_id",
                "grade",
                "deviation_permit",
                "unit",
                "released_by",
                "withdrawn_by",
            ),
            *_audit_indexes("qrel"),
        ]

    def __str__(self) -> str:
        return f"{self.quantity} of {self.grade_id} [{self.origin}, {self.state}]"


class ProductHoldStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RELEASED = "RELEASED", "Lifted by another person"
    RECORD_WITHDRAWN = "RECORD_WITHDRAWN", "Ended with its release record"


class QualityProductHold(AuditColumns):
    """Stops a whole release record; the record is ON_HOLD exactly while one is ACTIVE (at commit)."""

    id = _uuid()
    release_record = _fk("platform_core.QualityReleaseRecord")
    status = models.CharField(
        max_length=16, choices=ProductHoldStatus.choices, db_default=ProductHoldStatus.ACTIVE
    )
    ncr = _fk("platform_core.QualityNcr", null=True)
    reason = models.CharField(max_length=500)
    applied_by = _user_fk(null=False)
    applied_at = models.DateTimeField(db_default=Now())
    released_by = _user_fk()
    released_at = models.DateTimeField(null=True, blank=True)
    release_note = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_product_hold"
        constraints = [
            UniqueConstraint(
                fields=["release_record"],
                condition=Q(status=ProductHoldStatus.ACTIVE),
                name="uq_quality_product_hold_one_active",
            ),
            status_check("quality_product_hold", "status", ProductHoldStatus.values),
            CheckConstraint(
                condition=text_len("reason", 3, 500) & text_len("release_note", 3, 500, null=True),
                name="ck_quality_product_hold_texts",
            ),
            set_exactly_when(
                "ck_quality_product_hold_released",
                Q(status=ProductHoldStatus.RELEASED),
                "released_by",
                "released_at",
                "release_note",
            ),
            CheckConstraint(
                condition=Q(released_by__isnull=True) | ~Q(released_by=F("applied_by")),
                name="ck_quality_product_hold_released_by_other",
            ),
            _row_version("quality_product_hold"),
        ]
        indexes = [
            *_ix("qphold", "release_record", "ncr", "applied_by", "released_by"),
            *_audit_indexes("qphold"),
        ]

    def __str__(self) -> str:
        return f"hold of {self.release_record_id} [{self.status}]"


class PermitUseKind(models.TextChoices):
    USE = "USE", "Shipped under the permit"
    GIVE_BACK = "GIVE_BACK", "Counted pieces of a wrong entry"


class QualityDeviationPermitUse(models.Model):
    """Ledger of a permit (append-only): one USE per permit, release record and shipment line; one GIVE_BACK
    per release record and return, written with our decision on a wrong entry (discovery 4.2b)."""

    id = _uuid()
    permit = _fk("platform_core.QualityDeviationPermit")
    release_record = _fk("platform_core.QualityReleaseRecord")
    entry_kind = models.CharField(max_length=10, choices=PermitUseKind.choices)
    shipment_line_id = models.UUIDField(null=True, blank=True, db_comment="Shipment line " + UUID_09)
    return_reinspection = _fk("platform_core.QualityReturnReinspection", null=True)
    quantity = models.IntegerField()
    booked_by = _user_fk(null=False)
    booked_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_deviation_permit_use"
        constraints = [
            UniqueConstraint(
                fields=["permit", "release_record", "shipment_line_id"],
                condition=Q(entry_kind=PermitUseKind.USE),
                name="uq_quality_deviation_permit_use_line",
            ),
            UniqueConstraint(
                fields=["release_record", "return_reinspection"],
                condition=Q(entry_kind=PermitUseKind.GIVE_BACK),
                name="uq_quality_deviation_permit_use_return",
            ),
            status_check("quality_deviation_permit_use", "entry_kind", PermitUseKind.values),
            CheckConstraint(
                condition=(
                    Q(entry_kind=PermitUseKind.USE)
                    & all_set("shipment_line_id")
                    & all_null("return_reinspection")
                )
                | (
                    Q(entry_kind=PermitUseKind.GIVE_BACK)
                    & all_set("return_reinspection")
                    & all_null("shipment_line_id")
                ),
                name="ck_quality_deviation_permit_use_reference",
            ),
            *_pos("quality_deviation_permit_use", "quantity"),
        ]
        indexes = _ix(
            "qdpuse", "permit", "release_record", "shipment_line_id", "return_reinspection", "booked_by"
        )

    def __str__(self) -> str:
        return f"{self.permit_id} {self.entry_kind} {self.quantity}"


# ------------------------------------------------------------------------------------------- returns
class NoticeEnd(models.TextChoices):
    DECIDED = "DECIDED", "Our decision"
    COUNT_ZERO = "COUNT_ZERO", "Nothing was counted, so there is no request"


class QualityReturnNotice(AuditColumns):
    """PHASE_09 takes goods back. From here on none of the named release records is withdrawn, corrected or
    reversed, until the notice ends (P08-INV-23)."""

    id = _uuid()
    return_id = models.UUIDField(db_comment="Return " + UUID_09)
    receipt_id = models.UUIDField(null=True, blank=True, db_comment="Receipt " + UUID_09)
    serial = _fk("platform_core.Serial")
    received_quantity = models.IntegerField()
    unit = _unit()
    ended_at = models.DateTimeField(null=True, blank=True)
    end_kind = models.CharField(max_length=10, choices=NoticeEnd.choices, null=True, blank=True)

    class Meta:
        db_table = "quality_return_notice"
        constraints = [
            UniqueConstraint(fields=["return_id"], name="uq_quality_return_notice_return"),
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_quality_return_notice_person"),
            *_pos("quality_return_notice", "received_quantity"),
            _unit_check("quality_return_notice"),
            CheckConstraint(
                condition=all_null("ended_at", "end_kind")
                | (all_set("ended_at", "end_kind") & states("end_kind", NoticeEnd.values)),
                name="ck_quality_return_notice_ended",
            ),
            _row_version("quality_return_notice"),
        ]
        indexes = [*_ix("qrnot", "receipt_id", "serial", "unit"), *_audit_indexes("qrnot")]

    def __str__(self) -> str:
        return f"return {self.return_id}"


class QualityReturnNoticeRecord(models.Model):
    """The release records under which the goods left; also the original records of the request."""

    id = _uuid()
    notice = _fk("platform_core.QualityReturnNotice")
    release_record = _fk("platform_core.QualityReleaseRecord")

    class Meta:
        db_table = "quality_return_notice_record"
        constraints = [
            UniqueConstraint(
                fields=["notice", "release_record"], name="uq_quality_return_notice_record_once"
            ),
        ]
        indexes = _ix("qrnrec", "release_record")

    def __str__(self) -> str:
        return f"{self.notice_id}: {self.release_record_id}"


class ReturnOrigin(models.TextChoices):
    REFUSED = "REFUSED", "Refused by the customer"
    AFTER_ACCEPTANCE = "AFTER_ACCEPTANCE", "Sent back after acceptance"
    DISPATCH_ENTRY_ERROR = "DISPATCH_ENTRY_ERROR", "Dispatch entered by mistake"
    RECEIPT_ENTRY_ERROR = "RECEIPT_ENTRY_ERROR", "Receipt entered by mistake"
    GRADE_ERROR = "GRADE_ERROR", "Count right, grade wrong"


class ReinspectionState(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested"
    IN_INSPECTION = "IN_INSPECTION", "Being inspected"
    DECIDED = "DECIDED", "Decided"


class QualityReturnReinspection(AuditColumns):
    """The request of PHASE_09 after the count. Its content never changes."""

    id = _uuid()
    notice = _fk("platform_core.QualityReturnNotice")
    return_id = models.UUIDField(db_comment="Return " + UUID_09)
    origin = models.CharField(max_length=20, choices=ReturnOrigin.choices)
    state = models.CharField(
        max_length=16, choices=ReinspectionState.choices, db_default=ReinspectionState.REQUESTED
    )
    shipment_line_id = models.UUIDField(null=True, blank=True, db_comment="Shipment line " + UUID_09)
    receipt_id = models.UUIDField(null=True, blank=True, db_comment="Receipt " + UUID_09)
    graded_release_record = _fk("platform_core.QualityReleaseRecord", null=True)
    serial = _fk("platform_core.Serial")
    counted_quantity = models.IntegerField()
    # {release record id: pieces shipped under it}, exactly for goods that were shipped (PHASE_09 fixes it)
    shipped_quantities = models.JSONField(null=True, blank=True)
    unit = _unit()
    reason = models.CharField(max_length=500)
    received_at = models.DateTimeField()

    class Meta:
        db_table = "quality_return_reinspection"
        constraints = [
            UniqueConstraint(fields=["notice"], name="uq_quality_return_reinspection_notice"),
            UniqueConstraint(fields=["return_id"], name="uq_quality_return_reinspection_return"),
            # one receipt is corrected by one return (interim cautious choice, REV-1291)
            UniqueConstraint(
                fields=["receipt_id"],
                condition=Q(origin=ReturnOrigin.RECEIPT_ENTRY_ERROR),
                name="uq_quality_return_reinspection_receipt",
            ),
            CheckConstraint(
                condition=Q(created_by__isnull=False), name="ck_quality_return_reinspection_person"
            ),
            status_check("quality_return_reinspection", "origin", ReturnOrigin.values),
            status_check("quality_return_reinspection", "state", ReinspectionState.values),
            CheckConstraint(
                condition=(
                    Q(origin=ReturnOrigin.RECEIPT_ENTRY_ERROR)
                    & all_set("receipt_id")
                    & all_null("shipment_line_id", "graded_release_record", "shipped_quantities")
                )
                | (
                    Q(origin=ReturnOrigin.GRADE_ERROR)
                    & all_set("graded_release_record")
                    & all_null("shipment_line_id", "receipt_id", "shipped_quantities")
                )
                | (
                    ~states("origin", [ReturnOrigin.RECEIPT_ENTRY_ERROR, ReturnOrigin.GRADE_ERROR])
                    & all_set("shipment_line_id", "shipped_quantities")
                    & all_null("receipt_id", "graded_release_record")
                ),
                name="ck_quality_return_reinspection_reference",
            ),
            *_pos("quality_return_reinspection", "counted_quantity"),
            _unit_check("quality_return_reinspection"),
            CheckConstraint(
                condition=text_len("reason", 3, 500), name="ck_quality_return_reinspection_reason"
            ),
            _row_version("quality_return_reinspection"),
        ]
        indexes = [
            models.Index(fields=["state", "created_at"], name="ix_qrreq_list"),
            models.Index(fields=["shipment_line_id"], name="ix_qrreq_shipment_line_id"),
            *_ix("qrreq", "graded_release_record", "serial", "unit"),
            *_audit_indexes("qrreq"),
        ]

    def __str__(self) -> str:
        return f"return {self.return_id} [{self.origin}, {self.state}]"


class QualityReturnDisposition(models.Model):
    """Our one decision on a return (append-only), written whole in one transaction."""

    id = _uuid()
    return_reinspection = _fk("platform_core.QualityReturnReinspection")
    inspection = _fk("platform_core.QualityInspection")
    ncr = _fk("platform_core.QualityNcr", null=True)  # compulsory after a critical defect (DEC-153)
    note = models.CharField(max_length=500)
    decided_by = _user_fk(null=False)
    decided_at = models.DateTimeField(db_default=Now())  # set by the database: start of the transaction

    class Meta:
        db_table = "quality_return_disposition"
        constraints = [
            UniqueConstraint(
                fields=["return_reinspection"], name="uq_quality_return_disposition_reinspection"
            ),
            UniqueConstraint(fields=["inspection"], name="uq_quality_return_disposition_inspection"),
            CheckConstraint(condition=text_len("note", 3, 500), name="ck_quality_return_disposition_note"),
        ]
        indexes = _ix("qrdisp", "ncr", "decided_by")

    def __str__(self) -> str:
        return f"decision on {self.return_reinspection_id}"


class ReturnOutcome(models.TextChoices):
    RELEASED = "RELEASED", "Good: a new release record"
    REWORK = "REWORK", "Rework"
    SCRAP = "SCRAP", "Scrap"


class QualityReturnDispositionPart(models.Model):
    """A part of the counted goods (append-only). ``scrap_confirmed``: the person confirmed that scrap is
    final (PHASE_07 refuses scrap without it)."""

    id = _uuid()
    return_disposition = _fk("platform_core.QualityReturnDisposition")
    part_no = models.IntegerField()
    outcome = models.CharField(max_length=8, choices=ReturnOutcome.choices)
    quantity = models.IntegerField()
    original_release_record = _fk("platform_core.QualityReleaseRecord")
    grade = _fk("platform_core.QualityGrade", null=True)
    deviation_permit = _fk("platform_core.QualityDeviationPermit", null=True)
    defect = _fk("platform_core.QualityDefect", null=True)
    scrap_confirmed = models.BooleanField(db_default=False)
    note = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_return_disposition_part"
        constraints = [
            UniqueConstraint(
                fields=["return_disposition", "part_no"], name="uq_quality_return_disposition_part_no"
            ),
            *_pos("quality_return_disposition_part", "part_no", "quantity"),
            status_check("quality_return_disposition_part", "outcome", ReturnOutcome.values),
            set_exactly_when(
                "ck_quality_return_disposition_part_grade", Q(outcome=ReturnOutcome.RELEASED), "grade"
            ),
            CheckConstraint(
                condition=Q(deviation_permit__isnull=True) | Q(grade__isnull=False),
                name="ck_quality_return_disposition_part_permit",
            ),
            CheckConstraint(
                condition=Q(outcome=ReturnOutcome.SCRAP, scrap_confirmed=True)
                | (~Q(outcome=ReturnOutcome.SCRAP) & Q(scrap_confirmed=False)),
                name="ck_quality_return_disposition_part_scrap_confirmed",
            ),
            CheckConstraint(
                condition=filled("note", null=True), name="ck_quality_return_disposition_part_note"
            ),
        ]
        indexes = _ix("qrpart", "original_release_record", "grade", "deviation_permit", "defect")

    def __str__(self) -> str:
        return f"{self.return_disposition_id}/{self.part_no} {self.outcome}"


# ------------------------------------------------------------------------------------------- blocked goods
class BlockedGoodsKind(models.TextChoices):
    REWORK = "REWORK", "Rework"
    SCRAP = "SCRAP", "Scrap"


class BlockedGoodsState(models.TextChoices):
    OPEN = "OPEN", "Not (completely) posted out"
    ISSUED = "ISSUED", "Posted out completely"
    ENDED = "ENDED", "The rest cannot be posted out"


class QualityBlockedGoodsDisposition(AuditColumns):
    """Goods in the store under a held release leave it only on this decision (P08-INV-25).
    ``issued_quantity`` is a copy; the ledger of PHASE_09 is the truth. Pieces that are not there any more
    cannot be posted out: another person ends that part (REV-1341), and only the posted ones then count."""

    id = _uuid()
    release_record = _fk("platform_core.QualityReleaseRecord")
    product_hold = _fk("platform_core.QualityProductHold")
    kind = models.CharField(max_length=8, choices=BlockedGoodsKind.choices)
    quantity = models.IntegerField()
    issued_quantity = models.IntegerField(db_default=0)
    state = models.CharField(
        max_length=8, choices=BlockedGoodsState.choices, db_default=BlockedGoodsState.OPEN
    )
    defect = _fk("platform_core.QualityDefect", null=True)
    ncr = _fk("platform_core.QualityNcr", null=True)
    reason = models.CharField(max_length=500)
    scrap_confirmed = models.BooleanField(db_default=False)
    decided_by = _user_fk(null=False)
    decided_at = models.DateTimeField(db_default=Now())
    ended_by = _user_fk()
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_blocked_goods_disposition"
        constraints = [
            status_check("quality_blocked_goods_disposition", "kind", BlockedGoodsKind.values),
            status_check("quality_blocked_goods_disposition", "state", BlockedGoodsState.values),
            *_pos("quality_blocked_goods_disposition", "quantity"),
            CheckConstraint(
                condition=Q(issued_quantity__gte=0)
                & (
                    Q(
                        state__in=[BlockedGoodsState.OPEN, BlockedGoodsState.ENDED],
                        issued_quantity__lt=F("quantity"),
                    )
                    | Q(state=BlockedGoodsState.ISSUED, issued_quantity=F("quantity"))
                ),
                name="ck_quality_blocked_goods_disposition_issued",
            ),
            CheckConstraint(
                condition=Q(kind=BlockedGoodsKind.SCRAP, scrap_confirmed=True)
                | (~Q(kind=BlockedGoodsKind.SCRAP) & Q(scrap_confirmed=False)),
                name="ck_quality_blocked_goods_disposition_scrap_confirmed",
            ),
            CheckConstraint(
                condition=text_len("reason", 3, 500), name="ck_quality_blocked_goods_disposition_reason"
            ),
            CheckConstraint(
                condition=Q(
                    state=BlockedGoodsState.ENDED,
                    ended_by__isnull=False,
                    ended_at__isnull=False,
                    end_reason__isnull=False,
                )
                | (
                    ~Q(state=BlockedGoodsState.ENDED)
                    & Q(ended_by__isnull=True, ended_at__isnull=True, end_reason__isnull=True)
                ),
                name="ck_quality_blocked_goods_disposition_ended",
            ),
            CheckConstraint(
                condition=Q(ended_by__isnull=True) | ~Q(ended_by=F("decided_by")),
                name="ck_quality_blocked_goods_disposition_ended_by_other",
            ),
            CheckConstraint(
                condition=Q(end_reason__isnull=True) | text_len("end_reason", 3, 500),
                name="ck_quality_blocked_goods_disposition_end_reason",
            ),
            _row_version("quality_blocked_goods_disposition"),
        ]
        indexes = [
            *_ix("qblk", "release_record", "product_hold", "defect", "ncr", "decided_by", "ended_by"),
            *_audit_indexes("qblk"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.quantity} of {self.release_record_id} [{self.state}]"


# ------------------------------------------------------------------------------------------- evidence
class QualityProductEvidence(models.Model):
    """Files of the records above (append-only, CLEAN only; P08-INV-13); each row belongs to exactly one."""

    id = _uuid()
    inspection = _fk("platform_core.QualityInspection", null=True)
    inspection_defect = _fk("platform_core.QualityInspectionDefect", null=True)
    disposition_reversal = _fk("platform_core.QualityDispositionReversal", null=True)
    release_record = _fk("platform_core.QualityReleaseRecord", null=True)
    product_hold = _fk("platform_core.QualityProductHold", null=True)
    document_revision = _fk("platform_core.DocumentRevision")
    added_by = _user_fk(null=False)
    added_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_product_evidence"
        constraints = [
            UniqueConstraint(
                fields=[
                    "inspection",
                    "inspection_defect",
                    "disposition_reversal",
                    "release_record",
                    "product_hold",
                    "document_revision",
                ],
                nulls_distinct=False,
                name="uq_quality_product_evidence_document",
            ),
            CheckConstraint(
                condition=(
                    all_set("inspection")
                    & all_null("inspection_defect", "disposition_reversal", "release_record", "product_hold")
                )
                | (
                    all_set("inspection_defect")
                    & all_null("inspection", "disposition_reversal", "release_record", "product_hold")
                )
                | (
                    all_set("disposition_reversal")
                    & all_null("inspection", "inspection_defect", "release_record", "product_hold")
                )
                | (
                    all_set("release_record")
                    & all_null("inspection", "inspection_defect", "disposition_reversal", "product_hold")
                )
                | (
                    all_set("product_hold")
                    & all_null("inspection", "inspection_defect", "disposition_reversal", "release_record")
                ),
                name="ck_quality_product_evidence_one_owner",
            ),
        ]
        indexes = _ix(
            "qpev",
            "inspection_defect",
            "disposition_reversal",
            "release_record",
            "product_hold",
            "document_revision",
            "added_by",
        )

    def __str__(self) -> str:
        return f"evidence {self.document_revision_id}"
