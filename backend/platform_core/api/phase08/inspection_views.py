"""``/quality/inspections`` and what starts one: ``/incoming-inspections`` (a material lot),
``/product-inspections`` and ``/return-inspections`` (PHASE_08 / 08.4).

Seven paths under an inspection serve both kinds; ``services.both_kinds`` finds the kind by the id. A
measurement and a defect are entries of the inspection: their answer carries **its** version as ETag.

``actual_grade_text`` of a lot answers 409 ``RULE_NOT_APPROVED``: the list of material grades is open (DEC-019
Q2). The release of a lot without an approved standard is DEC-156, APPROVED 2026-12-30."""

from __future__ import annotations

import uuid

from django.http import HttpResponse
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.quality.commands import Outcome
from platform_core.quality.product_models import InspectionKind, InspectionStatus
from platform_core.quality.refusals import R8
from platform_core.quality.services import both_kinds, inspections, lots, product_reads, uploads
from platform_core.quality.services.product_reads import INCOMING

from ..phase01.common import etag_response, query_choice, query_uuid
from . import product_serializers as P
from .common import (
    UPLOAD,
    Answer,
    Phase08View,
    command_as,
    file_content,
    file_page,
    file_upload,
    merged_page,
    one,
    page,
)

READ, RECORD = "quality.inspection.read", "quality.inspection.record"
RECORDED = ("recorded_at", "id")


class InspectionCommand(Phase08View):
    """The answer of a command on an inspection of either kind."""

    def stored_inspection(self, out: Outcome) -> Answer:
        return P.inspections([both_kinds.inspection(out)])[0], out.row_version


class InspectionsView(Phase08View):
    required_action = READ

    def get(self, request: Request) -> Response:
        kind = query_choice(request, "kind", (*InspectionKind.values, INCOMING))
        status = query_choice(request, "status", InspectionStatus.values)
        serial_id = query_uuid(request, "serial_id")
        material_lot_id = query_uuid(request, "material_lot_id")
        found = product_reads.inspections_of(
            self.caller(),
            kind=kind,
            status=status,
            serial_id=serial_id,
            material_lot_id=material_lot_id,
        )
        return merged_page(self, found, P.inspections)


class InspectionView(Phase08View):
    required_action = READ

    def get(self, request: Request, inspection_id: uuid.UUID) -> Response:
        kind = both_kinds.kind_of(self.caller(), inspection_id)
        return one(kind, self, inspection_id, P.inspections)


# ------------------------------------------------------------------------------------------- start
class StartIncomingInspectionView(InspectionCommand):
    required_action = RECORD

    def post(self, request: Request) -> Response:
        return command_as(
            self,
            lots.start_incoming_inspection,
            "IncomingInspectionCreateRequest",
            self.stored_inspection,
            versioned=False,
            status=201,
        )


class StartProductInspectionView(InspectionCommand):
    required_action = RECORD

    def post(self, request: Request) -> Response:
        return command_as(
            self,
            inspections.start_product_inspection,
            "ProductInspectionCreateRequest",
            self.stored_inspection,
            versioned=False,
            status=201,
        )


class StartReturnInspectionView(InspectionCommand):
    required_action = RECORD

    def post(self, request: Request) -> Response:
        return command_as(
            self,
            inspections.start_return_inspection,
            "ReturnInspectionCreateRequest",
            self.stored_inspection,
            versioned=False,
            status=201,
        )


# ------------------------------------------------------------------------------------------- content
class InspectionMeasurementsView(Phase08View):
    required_action = READ
    write_action = RECORD

    def get(self, request: Request, inspection_id: uuid.UUID) -> Response:
        rows = both_kinds.measurements(self.caller(), inspection_id)
        return page(self, rows, P.measurements, {}, ordering=RECORDED)

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        def answer(out: Outcome) -> Answer:
            return P.measurements([both_kinds.measurement(out)])[0], out.row_version

        return command_as(
            self,
            both_kinds.record_measurement,
            "InspectionMeasurementCreateRequest",
            answer,
            inspection_id,
            versioned=False,
            status=201,
        )


class InspectionDefectsView(Phase08View):
    required_action = READ
    write_action = RECORD

    def get(self, request: Request, inspection_id: uuid.UUID) -> Response:
        rows = both_kinds.defects_found(self.caller(), inspection_id)
        return page(self, rows, P.defect_entries, {}, ordering=RECORDED)

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        def answer(out: Outcome) -> Answer:
            return P.defect_entries([both_kinds.defect(out)])[0], out.row_version

        return command_as(
            self,
            both_kinds.record_defect,
            "InspectionDefectCreateRequest",
            answer,
            inspection_id,
            versioned=False,
            status=201,
        )


class AttachInspectionEvidenceView(InspectionCommand):
    required_action = RECORD

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        return command_as(
            self, both_kinds.attach_evidence, "EvidenceRequest", self.stored_inspection, inspection_id
        )


class InspectionFilesView(Phase08View):
    """The decider sees the evidence here; the quality roles have no right on ``/documents`` (REV-1280)."""

    required_action = READ
    write_action = UPLOAD
    parser_classes = [MultiPartParser]

    def get(self, request: Request, inspection_id: uuid.UUID) -> Response:
        return file_page(self, both_kinds.kind_of(self.caller(), inspection_id), inspection_id)

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        return file_upload(
            self,
            uploads.upload_inspection_file,
            both_kinds.kind_of(self.caller(), inspection_id),
            inspection_id,
        )


class InspectionFileContentView(Phase08View):
    required_action = READ

    def get(
        self, request: Request, inspection_id: uuid.UUID, document_revision_id: uuid.UUID
    ) -> HttpResponse:
        kind = both_kinds.kind_of(self.caller(), inspection_id)
        return file_content(self, kind, inspection_id, document_revision_id)


# ------------------------------------------------------------------------------------------- end
class SubmitInspectionView(InspectionCommand):
    required_action = RECORD

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        return command_as(
            self,
            both_kinds.submit_inspection,
            "InspectionSubmitRequest",
            self.stored_inspection,
            inspection_id,
        )


class CancelInspectionView(InspectionCommand):
    required_action = RECORD

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        return command_as(
            self, both_kinds.cancel_inspection, "ReasonRequest", self.stored_inspection, inspection_id
        )


class DecideIncomingInspectionView(InspectionCommand):
    required_action = "quality.incoming_inspection.decide"

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        return command_as(
            self,
            lots.decide_incoming_inspection,
            "IncomingInspectionDecisionRequest",
            self.stored_inspection,
            inspection_id,
            rename={"quality_hold_row_version": "quality_hold_version"},
            open_rules={"actual_grade_text": R8.GRADE_POLICY_NOT_DECIDED},
        )


# ------------------------------------------------------------------------------------------- products
class ActualGradesView(Phase08View):
    required_action = READ

    def get(self, request: Request, inspection_id: uuid.UUID) -> Response:
        sheet = product_reads.actual_grades(self.caller(), inspection_id)
        return etag_response(P.grade_sheet(sheet), sheet.row_version)


class ProposeActualGradesView(Phase08View):
    required_action = "quality.actual_grade.propose"

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        def answer(out: Outcome) -> Answer:
            sheet = product_reads.grade_sheet_after(out)
            return P.grade_sheet(sheet), sheet.row_version

        return command_as(
            self, inspections.propose_grades, "ActualGradeProposeRequest", answer, inspection_id
        )
