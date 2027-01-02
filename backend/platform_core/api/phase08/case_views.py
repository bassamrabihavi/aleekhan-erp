"""``/quality/defect-reports``, ``/ncrs``, ``/capa-actions`` and ``/deviation-permits`` (PHASE_08 / 08.4).

Closed until decided (409 ``RULE_NOT_APPROVED``): the approval of a permit that is not about a grade (N8-8).
Closing a case is decided (N8-6): a corrective action that was done, evidence, and the quality manager who did
not carry it out. A permit for a lower grade is approved by quality and commercial (DEC-019 Q6, decided).
The engine keeps no batch, submission, inspection or product hold on a report or a case: these fields of the
contract are refused by name while they carry a value. (A decision or a hold names its case instead.)
``/deviation-permits/{id}/uses`` is in :mod:`.release_views`."""

from __future__ import annotations

import uuid
from typing import Any

from django.db.models import Q, QuerySet
from django.http import HttpResponse
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.quality.common import DefectSeverity
from platform_core.quality.models import (
    CapaState,
    DefectReportStatus,
    DeviationState,
    NcrState,
    QualityCapaAction,
    QualityDefectReport,
    QualityDeviationPermit,
    QualityNcr,
)
from platform_core.quality.services import capa, defects, ncr, permits, reads, uploads

from ..phase01.common import query_choice, query_uuid
from ..phase02.common import apply_search
from ..phase03.common import query_bool
from . import serializers as S
from .common import UPLOAD, Phase08View, command, file_content, file_page, file_upload, one, page

AFFECTED = {"affected_quantity_text": "affected_quantity"}  # contract field -> engine argument
LATER_SUBJECT = ("work_batch_id", "qc_submission_id", "inspection_id")


def _asked(view: Phase08View, kind: str) -> QuerySet[Any]:
    """``open_only``: what still waits for somebody. ``q``: part of a number (``reads.searched_fields``)."""
    found = reads.visible(view.caller(), kind)
    if query_bool(view.request, "open_only"):
        found = found.filter(state__in=reads.WAITING[kind])
    return apply_search(view.request, found, *reads.searched_fields(view.caller(), kind))


# ------------------------------------------------------------------------------------------- defect reports
class DefectReportsView(Phase08View):
    required_action = "quality.defect_report.read"
    write_action = "quality.defect_report.create"

    def get(self, request: Request) -> Response:
        filters = {
            "status": query_choice(request, "status", DefectReportStatus.values),
        }
        return page(self, reads.visible(self.caller(), "defect_report"), S.defect_reports, filters)

    def post(self, request: Request) -> Response:
        return command(
            self,
            defects.create_defect_report,
            "DefectReportCreateRequest",
            QualityDefectReport,
            S.defect_reports,
            later=("work_batch_id",),
            versioned=False,
            status=201,
        )


class TriageDefectReportView(Phase08View):
    required_action = "quality.defect_report.triage"

    def post(self, request: Request, defect_report_id: uuid.UUID) -> Response:
        return command(
            self,
            defects.triage_defect_report,
            "DefectReportTriageRequest",
            QualityDefectReport,
            S.defect_reports,
            defect_report_id,
        )


# ------------------------------------------------------------------------------------------- cases
class NcrsView(Phase08View):
    required_action = "quality.ncr.read"
    write_action = "quality.ncr.create"

    def get(self, request: Request) -> Response:
        filters = {
            "state": query_choice(request, "state", NcrState.values),
            "severity": query_choice(request, "severity", DefectSeverity.values),
            "serial_id": query_uuid(request, "serial_id"),
            "material_lot_id": query_uuid(request, "material_lot_id"),
        }
        return page(self, _asked(self, "ncr"), S.ncrs, filters)

    def post(self, request: Request) -> Response:
        return command(
            self,
            ncr.create_ncr,
            "NcrCreateRequest",
            QualityNcr,
            S.ncrs,
            rename=AFFECTED,
            later=LATER_SUBJECT,
            versioned=False,
            status=201,
        )


class NcrView(Phase08View):
    required_action = "quality.ncr.read"
    write_action = "quality.ncr.manage"

    def get(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return one("ncr", self, ncr_id, S.ncrs)

    def patch(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return command(
            self, ncr.update_ncr, "NcrUpdateRequest", QualityNcr, S.ncrs, ncr_id, edit=True, rename=AFFECTED
        )


class NcrFilesView(Phase08View):
    """Only what belongs to this record; the quality roles have no right on ``/documents`` (REV-1280)."""

    required_action = "quality.ncr.read"
    write_action = UPLOAD
    parser_classes = [MultiPartParser]

    def get(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return file_page(self, "ncr", ncr_id)

    def post(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return file_upload(self, uploads.upload_ncr_file, "ncr", ncr_id)


class NcrFileContentView(Phase08View):
    required_action = "quality.ncr.read"

    def get(self, request: Request, ncr_id: uuid.UUID, document_revision_id: uuid.UUID) -> HttpResponse:
        return file_content(self, "ncr", ncr_id, document_revision_id)


class ContainNcrView(Phase08View):
    required_action = "quality.ncr.manage"

    def post(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return command(
            self, ncr.contain_ncr, "NcrContainRequest", QualityNcr, S.ncrs, ncr_id, later=("product_hold_id",)
        )


class InvestigateNcrView(Phase08View):
    required_action = "quality.ncr.manage"

    def post(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return command(self, ncr.investigate_ncr, "NcrInvestigateRequest", QualityNcr, S.ncrs, ncr_id)


class ApproveActionNcrView(Phase08View):
    required_action = "quality.ncr.approve_action"

    def post(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return command(self, ncr.approve_action_plan, "QualityNoteRequest", QualityNcr, S.ncrs, ncr_id)


class VerifyNcrView(Phase08View):
    required_action = "quality.ncr.verify"

    def post(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return command(self, ncr.verify_ncr, "NcrVerifyRequest", QualityNcr, S.ncrs, ncr_id)


class CloseNcrView(Phase08View):
    required_action = "quality.ncr.close"

    def post(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return command(self, ncr.close_ncr, "NcrCloseRequest", QualityNcr, S.ncrs, ncr_id)


# ------------------------------------------------------------------------------------------- actions
class CapaActionsView(Phase08View):
    required_action = "quality.ncr.read"

    def get(self, request: Request) -> Response:
        filters = {
            "ncr_id": query_uuid(request, "ncr_id"),
            "state": query_choice(request, "state", CapaState.values),
        }
        found = reads.visible(self.caller(), "capa_action")
        mine = query_bool(request, "mine")
        if mine is not None:
            own = Q(owner_id=self.caller().user_id)
            found = found.filter(own if mine else ~own)
        return page(self, found, S.capa_actions, filters)


class NcrCapaActionsView(Phase08View):
    required_action = "quality.capa.manage"

    def post(self, request: Request, ncr_id: uuid.UUID) -> Response:
        return command(
            self,
            capa.create_action,
            "CapaActionCreateRequest",
            QualityCapaAction,
            S.capa_actions,
            ncr_id,
            versioned=False,
            status=201,
        )


class CapaActionView(Phase08View):
    required_action = "quality.ncr.read"
    write_action = "quality.capa.manage"

    def get(self, request: Request, capa_action_id: uuid.UUID) -> Response:
        return one("capa_action", self, capa_action_id, S.capa_actions)

    def patch(self, request: Request, capa_action_id: uuid.UUID) -> Response:
        return command(
            self,
            capa.update_action,
            "CapaActionUpdateRequest",
            QualityCapaAction,
            S.capa_actions,
            capa_action_id,
            edit=True,
        )


class CancelCapaActionView(Phase08View):
    required_action = "quality.capa.manage"

    def post(self, request: Request, capa_action_id: uuid.UUID) -> Response:
        return command(
            self, capa.cancel_action, "ReasonRequest", QualityCapaAction, S.capa_actions, capa_action_id
        )


class CancelApprovedCapaActionView(Phase08View):
    required_action = "quality.ncr.approve_action"

    def post(self, request: Request, capa_action_id: uuid.UUID) -> Response:
        return command(
            self,
            capa.cancel_approved_action,
            "ReasonRequest",
            QualityCapaAction,
            S.capa_actions,
            capa_action_id,
        )


class CompleteCapaActionView(Phase08View):
    required_action = "quality.capa.complete"

    def post(self, request: Request, capa_action_id: uuid.UUID) -> Response:
        return command(
            self,
            capa.complete_action,
            "CapaCompleteRequest",
            QualityCapaAction,
            S.capa_actions,
            capa_action_id,
        )


class CheckCapaActionView(Phase08View):
    required_action = "quality.capa.verify_effectiveness"

    def post(self, request: Request, capa_action_id: uuid.UUID) -> Response:
        return command(
            self,
            capa.check_effectiveness,
            "CapaEffectivenessRequest",
            QualityCapaAction,
            S.capa_actions,
            capa_action_id,
        )


# ------------------------------------------------------------------------------------------ deviation permits
class PermitsView(Phase08View):
    required_action = "quality.deviation.read"
    write_action = "quality.deviation.request"

    def get(self, request: Request) -> Response:
        filters = {
            "state": query_choice(request, "state", DeviationState.values),
            "serial_id": query_uuid(request, "serial_id"),
        }
        return page(self, _asked(self, "deviation_permit"), S.permits, filters)

    def post(self, request: Request) -> Response:
        return command(
            self,
            permits.create_permit,
            "DeviationPermitCreateRequest",
            QualityDeviationPermit,
            S.permits,
            versioned=False,
            status=201,
        )


class PermitView(Phase08View):
    required_action = "quality.deviation.read"
    write_action = "quality.deviation.request"

    def get(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return one("deviation_permit", self, deviation_permit_id, S.permits)

    def patch(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return command(
            self,
            permits.update_permit,
            "DeviationPermitUpdateRequest",
            QualityDeviationPermit,
            S.permits,
            deviation_permit_id,
            edit=True,
        )


class PermitFilesView(Phase08View):
    """Only what belongs to this record; the quality roles have no right on ``/documents`` (REV-1280)."""

    required_action = "quality.deviation.read"
    write_action = UPLOAD
    parser_classes = [MultiPartParser]

    def get(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return file_page(self, "deviation_permit", deviation_permit_id)

    def post(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return file_upload(self, uploads.upload_permit_file, "deviation_permit", deviation_permit_id)


class PermitFileContentView(Phase08View):
    required_action = "quality.deviation.read"

    def get(
        self, request: Request, deviation_permit_id: uuid.UUID, document_revision_id: uuid.UUID
    ) -> HttpResponse:
        return file_content(self, "deviation_permit", deviation_permit_id, document_revision_id)


class SubmitPermitView(Phase08View):
    required_action = "quality.deviation.request"

    def post(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return command(
            self,
            permits.submit_permit,
            "QualityNoteRequest",
            QualityDeviationPermit,
            S.permits,
            deviation_permit_id,
        )


class ApprovePermitView(Phase08View):
    required_action = "quality.deviation.approve"

    def post(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return command(
            self,
            permits.approve_permit,
            "DeviationApproveRequest",
            QualityDeviationPermit,
            S.permits,
            deviation_permit_id,
        )


class RejectPermitView(Phase08View):
    required_action = "quality.deviation.approve"

    def post(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return command(
            self,
            permits.reject_permit,
            "ReasonRequest",
            QualityDeviationPermit,
            S.permits,
            deviation_permit_id,
        )


class RevokePermitView(Phase08View):
    required_action = "quality.deviation.revoke"

    def post(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        return command(
            self,
            permits.revoke_permit,
            "ReasonRequest",
            QualityDeviationPermit,
            S.permits,
            deviation_permit_id,
        )
