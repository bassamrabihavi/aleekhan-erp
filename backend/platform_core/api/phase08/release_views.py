"""Decisions on products, release records, product holds, returned and blocked goods, permit uses (PHASE_08 /
08.4).

* A decision answers with the decision, but its ETag is the version of the **inspection**: that is what
  ``If-Match`` of the next command compares. The answer of ``decide-return`` carries the version of the
  return, the answer of a blocked-goods decision its own.
* What Warehouse and Sales (PHASE_09) do in their own transaction has no route: the notice of a return, the
  request to inspect one, "nothing arrived", the issue of blocked goods and the booking of a permit use."""

from __future__ import annotations

import uuid
from functools import partial

from django.http import HttpResponse
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.quality.commands import Outcome
from platform_core.quality.product_models import (
    ProductHoldStatus,
    QualityBlockedGoodsDisposition,
    QualityProductHold,
    QualityReleaseRecord,
    ReinspectionState,
    ReleaseState,
)
from platform_core.quality.services import (
    blocked,
    both_kinds,
    dispositions,
    holds,
    product_reads,
    reads,
    records,
    uploads,
)

from ..phase01.common import NO_STORE, etag_response, query_choice, query_uuid
from ..phase03.common import query_bool
from . import product_serializers as P
from .common import (
    UPLOAD,
    Answer,
    Phase08View,
    command,
    command_as,
    file_content,
    file_page,
    file_upload,
    one,
    page,
)

READ, RELEASE_READ = "quality.inspection.read", "quality.release_status.read"
DECIDE = "quality.qc_disposition.decide"


# ------------------------------------------------------------------------------------------- decisions
class SubmissionsView(Phase08View):
    """The oldest first: what waits longest is inspected first."""

    required_action = READ

    def get(self, request: Request) -> Response:
        filters = {"work_batch__serial_id": query_uuid(request, "serial_id")}
        found = product_reads.submissions(self.caller(), open_only=bool(query_bool(request, "open_only")))
        rows = partial(P.submissions, numbers=product_reads.sees_numbers(self.caller()))
        return page(self, found, rows, filters, ordering=("submitted_at", "id"))


class DispositionCommand(Phase08View):
    def stored_decision(self, out: Outcome) -> Answer:
        made = product_reads.decision_made(out.related["disposition_id"])
        return P.disposition(made), out.row_version


class DispositionView(Phase08View):
    required_action = READ

    def get(self, request: Request, inspection_id: uuid.UUID) -> Response:
        found = product_reads.decision_on(self.caller(), inspection_id)
        return etag_response(P.disposition(found), found.disposition.inspection.row_version)


class DecideDispositionView(DispositionCommand):
    required_action = DECIDE

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        return command_as(
            self, dispositions.decide, "QcDispositionRequest", self.stored_decision, inspection_id
        )


class ReverseDispositionView(DispositionCommand):
    required_action = "quality.qc_disposition.reverse"

    def post(self, request: Request, qc_disposition_id: uuid.UUID) -> Response:
        return command_as(
            self, dispositions.reverse, "DispositionReverseRequest", self.stored_decision, qc_disposition_id
        )


class DispositionFilesView(Phase08View):
    """Of its reversal: a decision itself has no files, those of the goods are with the inspection."""

    required_action = READ
    write_action = UPLOAD
    parser_classes = [MultiPartParser]

    def get(self, request: Request, qc_disposition_id: uuid.UUID) -> Response:
        return file_page(self, "disposition", qc_disposition_id)

    def post(self, request: Request, qc_disposition_id: uuid.UUID) -> Response:
        return file_upload(self, uploads.upload_disposition_file, "disposition", qc_disposition_id)


class DispositionFileContentView(Phase08View):
    required_action = READ

    def get(
        self, request: Request, qc_disposition_id: uuid.UUID, document_revision_id: uuid.UUID
    ) -> HttpResponse:
        return file_content(self, "disposition", qc_disposition_id, document_revision_id)


# ------------------------------------------------------------------------------------------- release records
class ReleaseRecordsView(Phase08View):
    required_action = RELEASE_READ

    def get(self, request: Request) -> Response:
        filters = {
            "serial_id": query_uuid(request, "serial_id"),
            "work_batch_id": query_uuid(request, "work_batch_id"),
            "grade_id": query_uuid(request, "grade_id"),
            "state": query_choice(request, "state", ReleaseState.values),
        }
        waiting = query_bool(request, "awaiting_correction")
        found = product_reads.release_records(self.caller(), awaiting_correction=waiting)
        return page(self, found, P.release_records, filters)


class ReleaseRecordView(Phase08View):
    required_action = RELEASE_READ

    def get(self, request: Request, release_record_id: uuid.UUID) -> Response:
        return one("release_record", self, release_record_id, P.release_records)


class ReleaseRecordFilesView(Phase08View):
    """Of its withdrawal and of its correction."""

    required_action = RELEASE_READ
    write_action = UPLOAD
    parser_classes = [MultiPartParser]

    def get(self, request: Request, release_record_id: uuid.UUID) -> Response:
        return file_page(self, "release_record", release_record_id)

    def post(self, request: Request, release_record_id: uuid.UUID) -> Response:
        return file_upload(self, uploads.upload_release_file, "release_record", release_record_id)


class ReleaseRecordFileContentView(Phase08View):
    required_action = RELEASE_READ

    def get(
        self, request: Request, release_record_id: uuid.UUID, document_revision_id: uuid.UUID
    ) -> HttpResponse:
        return file_content(self, "release_record", release_record_id, document_revision_id)


class WithdrawReleaseRecordView(Phase08View):
    required_action = "quality.release_record.withdraw"

    def post(self, request: Request, release_record_id: uuid.UUID) -> Response:
        return command(
            self,
            records.withdraw,
            "ReleaseRecordWithdrawRequest",
            QualityReleaseRecord,
            P.release_records,
            release_record_id,
        )


class CorrectReleaseRecordView(Phase08View):
    required_action = "quality.release_record.correct"

    def post(self, request: Request, release_record_id: uuid.UUID) -> Response:
        def answer(out: Outcome) -> Answer:
            old, *new = P.release_records(product_reads.corrected(out))
            return {"withdrawn": old, "replacements": new}, out.row_version

        return command_as(self, records.correct, "ReleaseRecordCorrectRequest", answer, release_record_id)


class ReleaseStatusView(Phase08View):
    required_action = RELEASE_READ

    def get(self, request: Request) -> Response:
        serial_id = query_uuid(request, "serial_id")
        return Response(
            P.release_status(product_reads.release_status(self.caller(), serial_id)), headers=NO_STORE
        )


class GradeAllowanceView(Phase08View):
    required_action = RELEASE_READ

    def get(self, request: Request) -> Response:
        serial_id, grade_id = query_uuid(request, "serial_id"), query_uuid(request, "grade_id")
        return Response(
            P.allowance(product_reads.grade_allowance(self.caller(), serial_id, grade_id)), headers=NO_STORE
        )


# ------------------------------------------------------------------------------------------- product holds
class ProductHoldsView(Phase08View):
    required_action = "quality.product_hold.read"
    write_action = "quality.product_hold.apply"

    def get(self, request: Request) -> Response:
        filters = {
            "status": query_choice(request, "status", ProductHoldStatus.values),
            "release_record_id": query_uuid(request, "release_record_id"),
            "release_record__serial_id": query_uuid(request, "serial_id"),
        }
        return page(self, reads.visible(self.caller(), "product_hold"), P.product_holds, filters)

    def post(self, request: Request) -> Response:
        return command(
            self,
            holds.apply_hold,
            "ProductHoldCreateRequest",
            QualityProductHold,
            P.product_holds,
            versioned=False,
            status=201,
        )


class ProductHoldView(Phase08View):
    required_action = "quality.product_hold.read"

    def get(self, request: Request, product_hold_id: uuid.UUID) -> Response:
        return one("product_hold", self, product_hold_id, P.product_holds)


class ProductHoldFilesView(Phase08View):
    """Of the release of the hold."""

    required_action = "quality.product_hold.read"
    write_action = UPLOAD
    parser_classes = [MultiPartParser]

    def get(self, request: Request, product_hold_id: uuid.UUID) -> Response:
        return file_page(self, "product_hold", product_hold_id)

    def post(self, request: Request, product_hold_id: uuid.UUID) -> Response:
        return file_upload(self, uploads.upload_hold_file, "product_hold", product_hold_id)


class ProductHoldFileContentView(Phase08View):
    required_action = "quality.product_hold.read"

    def get(
        self, request: Request, product_hold_id: uuid.UUID, document_revision_id: uuid.UUID
    ) -> HttpResponse:
        return file_content(self, "product_hold", product_hold_id, document_revision_id)


class ReleaseProductHoldView(Phase08View):
    required_action = "quality.product_hold.release"

    def post(self, request: Request, product_hold_id: uuid.UUID) -> Response:
        return command(
            self,
            holds.release_hold,
            "ProductHoldReleaseRequest",
            QualityProductHold,
            P.product_holds,
            product_hold_id,
        )


# ------------------------------------------------------------------------------------------- returned goods
class ReturnReinspectionsView(Phase08View):
    required_action = READ

    def get(self, request: Request) -> Response:
        filters = {
            "state": query_choice(request, "state", ReinspectionState.values),
            "serial_id": query_uuid(request, "serial_id"),
            "return_id": query_uuid(request, "return_id"),
        }
        return page(
            self, reads.visible(self.caller(), "return_reinspection"), P.return_reinspections, filters
        )


class ReturnReinspectionView(Phase08View):
    required_action = READ

    def get(self, request: Request, return_reinspection_id: uuid.UUID) -> Response:
        return one("return_reinspection", self, return_reinspection_id, P.return_reinspections)


class DecideReturnView(Phase08View):
    """``If-Match`` is the version of the return, ``inspection_row_version`` that of its inspection."""

    required_action = DECIDE

    def post(self, request: Request, inspection_id: uuid.UUID) -> Response:
        def answer(out: Outcome) -> Answer:
            return P.return_dispositions([product_reads.return_decided(out)])[0], out.row_version

        return command_as(
            self,
            both_kinds.decide_return,
            "ReturnDispositionRequest",
            answer,
            inspection_id,
            rename={"inspection_row_version": "inspection_version"},
        )


# ------------------------------------------------------------------------------------------- blocked goods
class RecordBlockedGoodsView(Phase08View):
    """``If-Match`` of the decision is the version of the product hold."""

    required_action = RELEASE_READ
    write_action = DECIDE

    def get(self, request: Request, release_record_id: uuid.UUID) -> Response:
        return page(self, product_reads.blocked_goods(self.caller(), release_record_id), P.blocked_goods, {})

    def post(self, request: Request, release_record_id: uuid.UUID) -> Response:
        return command(
            self,
            partial(blocked.decide_blocked, release_record_id=release_record_id),
            "BlockedGoodsDecisionRequest",
            QualityBlockedGoodsDisposition,
            P.blocked_goods,
            status=201,
        )


class BlockedGoodsView(Phase08View):
    required_action = RELEASE_READ

    def get(self, request: Request, blocked_goods_disposition_id: uuid.UUID) -> Response:
        return one("blocked_goods", self, blocked_goods_disposition_id, P.blocked_goods)


class EndBlockedGoodsView(Phase08View):
    required_action = DECIDE

    def post(self, request: Request, blocked_goods_disposition_id: uuid.UUID) -> Response:
        return command(
            self,
            blocked.end_blocked,
            "BlockedGoodsEndRequest",
            QualityBlockedGoodsDisposition,
            P.blocked_goods,
            blocked_goods_disposition_id,
        )


# ------------------------------------------------------------------------------------------- permit uses
class PermitUsesView(Phase08View):
    required_action = "quality.deviation.read"

    def get(self, request: Request, deviation_permit_id: uuid.UUID) -> Response:
        found = product_reads.permit_uses(self.caller(), deviation_permit_id)
        return page(self, found, P.permit_uses, {}, ordering=("booked_at", "id"))
