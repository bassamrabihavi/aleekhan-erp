"""Inspection of a material lot (PHASE_08 / 08.3c; N8-4 = DEC-151 APPROVED, employer card 2026-12-24
08:13 UTC: every material needs a recorded inspection before it is released). WORK-AHEAD: the phase is not
formally started.

Tables of their own: ``quality_inspection`` (0804) counts whole pieces and always names a serial, an order
version and the grade of a customer; a lot has a decimal quantity in the unit of its material and none of
these.

``covered_holds`` are the ACTIVE holds of the lot at the moment of the submission, written by the database: an
inspection says nothing about a hold that came after it. ``lot_quantity`` is what lay in the lot then.
``written_result`` takes the place of the values when the material has no approved standard, and
``without_standard_reason`` is why such a lot was released all the same (DEC-156, PROVISIONAL). The mark
"without standard" is not stored: the database derives it (``phase08_lot_without_standard``), so it goes away
by itself.
No grade: the list of material grades is open (DEC-019 Q2)."""

from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import status_check

from .common import (
    DOC_NO_MAX,
    UOM_TEXT_MAX,
    DefectSeverity,
    all_null,
    all_set,
    filled,
    set_exactly_when,
    states,
    text_len,
)
from .models import EditedColumns, _uuid
from .product_models import (
    OPEN_INSPECTION,
    InspectionStatus,
    InstrumentCalibration,
    MeasurementJudgement,
    VisualResult,
    _ix,
)

WRITTEN_RESULT_MAX = 2000


class LotDisposition(models.TextChoices):
    RELEASE = "RELEASE", "Released"
    KEEP_ON_HOLD = "KEEP_ON_HOLD", "Stays on hold"
    REJECT_LOT = "REJECT_LOT", "Rejected"


def _quantity(*, null: bool = False) -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=24, decimal_places=6, null=null, blank=null)


class QualityLotInspection(EditedColumns):
    id = _uuid()
    inspection_no = models.CharField(max_length=DOC_NO_MAX)
    material_lot = _fk("platform_core.MaterialLot")
    sequence_no = models.IntegerField()  # 1, 2, ... per lot, without a gap
    status = models.CharField(
        max_length=10, choices=InspectionStatus.choices, db_default=InspectionStatus.DRAFT
    )
    spec_revision = _fk("platform_core.QualitySpecRevision", null=True)
    inspected_quantity = _quantity(null=True)
    lot_quantity = _quantity(null=True)
    covered_holds = ArrayField(models.UUIDField(), null=True, blank=True)
    note = models.CharField(max_length=1000, null=True, blank=True)
    written_result = models.CharField(max_length=WRITTEN_RESULT_MAX, null=True, blank=True)
    inspected_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    disposition = models.CharField(max_length=12, choices=LotDisposition.choices, null=True, blank=True)
    quality_hold = _fk("platform_core.QualityHold", null=True)  # the hold that the decision names
    ncr = _fk("platform_core.QualityNcr", null=True)  # compulsory after a critical defect (DEC-153)
    decision_note = models.CharField(max_length=500, null=True, blank=True)
    without_standard_reason = models.CharField(max_length=500, null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = _user_fk()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "quality_lot_inspection"
        constraints = [
            UniqueConstraint(fields=["inspection_no"], name="uq_quality_lot_inspection_no"),
            UniqueConstraint(
                fields=["material_lot", "sequence_no"], name="uq_quality_lot_inspection_sequence"
            ),
            UniqueConstraint(
                fields=["material_lot"],
                condition=Q(status__in=OPEN_INSPECTION),
                name="uq_quality_lot_inspection_one_open",
            ),
            CheckConstraint(condition=filled("inspection_no"), name="ck_quality_lot_inspection_no"),
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_quality_lot_inspection_starter"),
            CheckConstraint(condition=Q(sequence_no__gte=1), name="ck_quality_lot_inspection_sequence_no"),
            status_check("quality_lot_inspection", "status", InspectionStatus.values),
            CheckConstraint(
                condition=Q(inspected_quantity__isnull=True) | Q(inspected_quantity__gt=0),
                name="ck_quality_lot_inspection_inspected_quantity",
            ),
            CheckConstraint(condition=filled("note", null=True), name="ck_quality_lot_inspection_note"),
            CheckConstraint(
                condition=(
                    states("status", [InspectionStatus.CANCELLED, InspectionStatus.DRAFT])
                    & all_null("inspected_by", "submitted_at", "lot_quantity", "covered_holds")
                )
                | (
                    states("status", [InspectionStatus.SUBMITTED, InspectionStatus.DECIDED])
                    & all_set(
                        "inspected_by", "submitted_at", "inspected_quantity", "lot_quantity", "covered_holds"
                    )
                ),
                name="ck_quality_lot_inspection_submitted",
            ),
            CheckConstraint(
                condition=(
                    all_set("spec_revision")
                    | states("status", [InspectionStatus.DRAFT, InspectionStatus.CANCELLED])
                )
                & all_null("written_result")
                | (
                    all_null("spec_revision")
                    & states("status", [InspectionStatus.SUBMITTED, InspectionStatus.DECIDED])
                    & all_set("written_result")
                ),
                name="ck_quality_lot_inspection_written_result",
            ),
            CheckConstraint(
                condition=text_len("written_result", 3, WRITTEN_RESULT_MAX, null=True),
                name="ck_quality_lot_inspection_written_result_text",
            ),
            CheckConstraint(
                condition=(
                    all_null("spec_revision")
                    & all_set("disposition", "without_standard_reason")
                    & Q(disposition=LotDisposition.RELEASE)
                )
                | (
                    all_null("without_standard_reason")
                    & (
                        all_set("spec_revision")
                        | all_null("disposition")
                        | ~Q(disposition=LotDisposition.RELEASE)
                    )
                ),
                name="ck_quality_lot_inspection_without_standard",
            ),
            CheckConstraint(
                condition=text_len("without_standard_reason", 3, 500, null=True),
                name="ck_quality_lot_inspection_without_standard_reason",
            ),
            set_exactly_when(
                "ck_quality_lot_inspection_decided",
                Q(status=InspectionStatus.DECIDED),
                "disposition",
                "quality_hold",
                "decision_note",
                "decided_by",
                "decided_at",
            ),
            CheckConstraint(
                condition=Q(disposition__isnull=True) | states("disposition", LotDisposition.values),
                name="ck_quality_lot_inspection_disposition",
            ),
            CheckConstraint(
                condition=Q(ncr__isnull=True) | Q(status=InspectionStatus.DECIDED),
                name="ck_quality_lot_inspection_ncr",
            ),
            CheckConstraint(
                condition=text_len("decision_note", 3, 500, null=True),
                name="ck_quality_lot_inspection_decision_note",
            ),
            CheckConstraint(
                condition=Q(decided_by__isnull=True) | ~Q(decided_by=F("inspected_by")),
                name="ck_quality_lot_inspection_decided_by_other",
            ),
            set_exactly_when(
                "ck_quality_lot_inspection_cancelled",
                Q(status=InspectionStatus.CANCELLED),
                "cancelled_by",
                "cancelled_at",
                "cancel_reason",
            ),
            CheckConstraint(
                condition=text_len("cancel_reason", 3, 500, null=True),
                name="ck_quality_lot_inspection_cancel_reason",
            ),
            _row_version("quality_lot_inspection"),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="ix_qlins_list"),
            *_ix("qlins", "spec_revision", "quality_hold", "ncr"),
            *_ix("qlins", "inspected_by", "decided_by", "cancelled_by"),
            *_audit_indexes("qlins"),
        ]

    def __str__(self) -> str:
        return f"{self.inspection_no} [{self.status}]"


class QualityLotMeasurement(models.Model):
    """One measured value (append-only), as :class:`~.product_models.QualityMeasurement`."""

    id = _uuid()
    inspection = _fk("platform_core.QualityLotInspection")
    characteristic = _fk("platform_core.QualitySpecCharacteristic")
    sample_no = models.IntegerField()
    value = _quantity(null=True)
    visual_result = models.CharField(max_length=16, choices=VisualResult.choices, null=True, blank=True)
    uom = models.CharField(max_length=UOM_TEXT_MAX, null=True, blank=True)
    instrument = _fk("platform_core.MeasuringInstrument", null=True)
    instrument_calibration = models.CharField(max_length=16, choices=InstrumentCalibration.choices)
    judgement = models.CharField(max_length=12, choices=MeasurementJudgement.choices)
    supersedes = _fk("platform_core.QualityLotMeasurement", null=True)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_lot_measurement"
        constraints = [
            UniqueConstraint(
                fields=["inspection", "characteristic", "sample_no"],
                condition=Q(supersedes__isnull=True),
                name="uq_quality_lot_measurement_first",
            ),
            UniqueConstraint(fields=["supersedes"], name="uq_quality_lot_measurement_one_successor"),
            CheckConstraint(condition=Q(sample_no__gte=1), name="ck_quality_lot_measurement_sample_no"),
            CheckConstraint(
                condition=(all_set("value") & all_null("visual_result"))
                | (all_null("value") & all_set("visual_result")),
                name="ck_quality_lot_measurement_one_result",
            ),
            CheckConstraint(
                condition=Q(visual_result__isnull=True) | states("visual_result", VisualResult.values),
                name="ck_quality_lot_measurement_visual_result",
            ),
            status_check("quality_lot_measurement", "instrument_calibration", InstrumentCalibration.values),
            status_check("quality_lot_measurement", "judgement", MeasurementJudgement.values),
            CheckConstraint(
                condition=Q(instrument_calibration=InstrumentCalibration.NOT_VERIFIED)
                | (Q(instrument_calibration=InstrumentCalibration.NOT_REQUIRED) & all_null("instrument"))
                | (~Q(instrument_calibration=InstrumentCalibration.NOT_REQUIRED) & all_set("instrument")),
                name="ck_quality_lot_measurement_calibration_named",
            ),
            CheckConstraint(
                condition=Q(supersedes__isnull=True) | ~Q(supersedes=F("id")),
                name="ck_quality_lot_measurement_not_itself",
            ),
        ]
        indexes = _ix("qlmea", "characteristic", "instrument", "recorded_by")

    def __str__(self) -> str:
        return f"{self.inspection_id} #{self.sample_no}"


class QualityLotDefect(models.Model):
    """A defect found in a lot (append-only); ``severity`` is the copy of the approved code (DEC-149)."""

    id = _uuid()
    inspection = _fk("platform_core.QualityLotInspection")
    defect = _fk("platform_core.QualityDefect")
    severity = models.CharField(max_length=8, choices=DefectSeverity.choices)
    quantity = _quantity()  # in the unit of the lot
    note = models.CharField(max_length=1000, null=True, blank=True)
    supersedes = _fk("platform_core.QualityLotDefect", null=True)
    recorded_by = _user_fk(null=False)
    recorded_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_lot_defect"
        constraints = [
            UniqueConstraint(fields=["supersedes"], name="uq_quality_lot_defect_one_successor"),
            status_check("quality_lot_defect", "severity", DefectSeverity.values),
            CheckConstraint(condition=Q(quantity__gt=0), name="ck_quality_lot_defect_quantity"),
            CheckConstraint(condition=filled("note", null=True), name="ck_quality_lot_defect_note"),
            CheckConstraint(
                condition=Q(supersedes__isnull=True) | ~Q(supersedes=F("id")),
                name="ck_quality_lot_defect_not_itself",
            ),
        ]
        indexes = _ix("qldef", "inspection", "defect", "recorded_by")

    def __str__(self) -> str:
        return f"{self.inspection_id}: {self.defect_id}"


class QualityLotEvidence(models.Model):
    """A CLEAN file of the inspection, or of one defect found in it (append-only)."""

    id = _uuid()
    inspection = _fk("platform_core.QualityLotInspection")
    lot_defect = _fk("platform_core.QualityLotDefect", null=True)
    document_revision = _fk("platform_core.DocumentRevision")
    added_by = _user_fk(null=False)
    added_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "quality_lot_evidence"
        constraints = [
            UniqueConstraint(
                fields=["inspection", "lot_defect", "document_revision"],
                nulls_distinct=False,
                name="uq_quality_lot_evidence_document",
            )
        ]
        indexes = _ix("qlevi", "lot_defect", "document_revision", "added_by")

    def __str__(self) -> str:
        return f"{self.inspection_id}: {self.document_revision_id}"
