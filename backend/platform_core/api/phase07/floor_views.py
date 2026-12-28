"""Work at the stations, rework, Quality hand-over, ledger, replacement and handing over between lines
(PHASE_07 / 07.4, pages 22 - 25). Production writes no quality result; there is no operation for one."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import models
from django.db.models import Q
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz import policy as P
from platform_core.production import approvals, floor, startfor, transfers
from platform_core.production import models as m
from platform_core.production.book import ReworkState
from platform_core.production.figures import one_moment
from platform_core.production.offline import ActivityState

from ..phase01.common import NO_STORE, etag_response, query_choice, query_uuid
from ..phase03.common import paginate_batch
from ..phase05.common import NEWEST
from . import serializers as S
from .common import Phase07View, by_ids, command, of_batch, on_line, one

LEDGER_READ = "production.ledger.read"
QC_READ = "production.qc.read"
REWORK_READ = "production.rework.read"


# =============================================================================================== activities
def _activity(view: Phase07View) -> Any:
    def show(a: m.ProductionActivity) -> S.Row:
        return S.activities(view.caller(), [m.ProductionActivity.objects.get(pk=a.pk)])[0]

    return show


class ActivitiesView(Phase07View):
    """The work of the lines the caller sees, and his own work (grant mode OWN)."""

    required_action = S.ACTIVITY_READ

    def get(self, request: Request) -> Response:
        own = P.scope_q(
            self.caller(), self.required_action, unit_field=None, owner_fields=("member__user_id",)
        )
        mine = Q(pk__in=m.ActivityParticipant.objects.filter(own).values("activity_id"))
        qs = m.ProductionActivity.objects.filter(on_line(self, "batch_operation__line") | mine)
        qs = by_ids(request, qs, {"line_id": "batch_operation__line_id"})
        if state := query_choice(request, "state", ActivityState):
            qs = qs.filter(state=state)

        def many(rows: Any) -> list[S.Row]:
            return S.activities(self.caller(), rows)

        return paginate_batch(request, self, qs, many, ordering=NEWEST)


class StartOperationView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, batch_operation_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.start_operation,
            batch_operation_id,
            show=_activity(self),
            status=201,
            body="StartOperationRequest",
            keyed=True,
            lists=("member_ids",),
        )


class LineHelpersView(Phase07View):
    """Who of another line can help on this one, by a part of the name (``startfor``). The words of the search
    stand in the query, which the access log leaves out."""

    required_action = floor.RECORD

    def get(self, request: Request, line_id: uuid.UUID) -> Response:
        with one_moment():
            rows, more = startfor.helpers(self.caller(), line_id, request.query_params.get("q"))
        return Response({"items": [S.helper(h) for h in rows], "truncated": more}, headers=NO_STORE)


class StartNeedsView(Phase07View):
    """What the start of this operation will check of the people and the machine."""

    required_action = floor.RECORD

    def get(self, request: Request, batch_operation_id: uuid.UUID) -> Response:
        named = request.query_params.get("member_ids", "")
        with one_moment():
            needs = startfor.start_needs(
                self.caller(),
                batch_operation_id,
                member_ids=named.split(",") if named else [],
                rework_order_id=query_uuid(request, "rework_order_id"),
            )
        return Response(S.start_needs(needs), headers=NO_STORE)


class PauseActivityView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, activity_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.pause_activity,
            activity_id,
            show=_activity(self),
            body="PauseActivityRequest",
            versioned=True,
        )


class ResumeActivityView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, activity_id: uuid.UUID) -> Response:
        return command(self, floor.resume_activity, activity_id, show=_activity(self), versioned=True)


class CloseActivityView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, activity_id: uuid.UUID) -> Response:
        return command(self, floor.close_activity, activity_id, show=_activity(self), versioned=True)


# =============================================================================================== quantities
class RecordOutputView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, activity_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.record_output,
            activity_id,
            show=lambda e: S.posting_result(self.caller(), e),
            status=201,
            body="RecordOutputRequest",
            keyed=True,
        )


class RecordScrapView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, activity_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.record_scrap,
            activity_id,
            show=lambda e: S.posting_result(self.caller(), e),
            status=201,
            body="RecordScrapRequest",
            keyed=True,
            lists=("passed_operation_ids",),
        )


class ReverseEntryView(Phase07View):
    """``If-Match`` is the version of the batch operation."""

    required_action = floor.REVERSE

    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.reverse_entry,
            entry_id,
            show=lambda e: S.posting_result(self.caller(), e),
            body="ReasonRequest",
            versioned=True,
            keyed=True,
        )


class LedgerView(Phase07View):
    required_action = LEDGER_READ

    def get(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        b = one(m.WorkBatch.objects.filter(of_batch(self, "pk")), work_batch_id)
        qs = m.QuantityLedgerEntry.objects.filter(work_batch=b)

        def many(rows: Any) -> list[S.Row]:
            return S.ledger_entries(self.caller(), rows)

        return paginate_batch(request, self, qs, many, ordering=("-entry_no",))


# =============================================================================================== rework
REWORKS = m.ReworkOrder.objects.select_related("batch_operation")


def _rework(w: m.ReworkOrder) -> S.Row:
    return S.rework_orders([REWORKS.get(pk=w.pk)])[0]


class SendToReworkView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, activity_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.send_to_rework,
            activity_id,
            show=_rework,
            status=201,
            body="StationReworkRequest",
            keyed=True,
        )


class ReworkOrdersView(Phase07View):
    required_action = REWORK_READ

    def get(self, request: Request) -> Response:
        qs = REWORKS.filter(on_line(self, "batch_operation__line"))
        qs = by_ids(request, qs, {"work_batch_id": "batch_operation__work_batch_id"})
        if state := query_choice(request, "state", ReworkState):
            qs = qs.filter(state=state)
        return paginate_batch(request, self, qs, S.rework_orders, ordering=NEWEST)


class ReworkOrderView(Phase07View):
    required_action = REWORK_READ

    def get(self, request: Request, rework_order_id: uuid.UUID) -> Response:
        w = one(REWORKS.filter(on_line(self, "batch_operation__line")), rework_order_id)
        return etag_response(S.rework_orders([w])[0], w.row_version)


class PlanReworkView(Phase07View):
    required_action = floor.REWORK

    def post(self, request: Request, rework_order_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.plan_rework,
            rework_order_id,
            show=_rework,
            body="ReworkPlanRequest",
            versioned=True,
            lists=("work_operation_ids",),
        )


class StartReworkView(Phase07View):
    required_action = floor.RECORD

    def post(self, request: Request, rework_order_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.start_rework_activity,
            rework_order_id,
            show=_activity(self),
            status=201,
            body="StartOperationRequest",
            keyed=True,
            lists=("member_ids",),
        )


class CompleteReworkView(Phase07View):
    required_action = floor.REWORK

    def post(self, request: Request, rework_order_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.complete_rework,
            rework_order_id,
            show=_rework,
            body="ReworkCompleteRequest",
            versioned=True,
            keyed=True,
            lists=("passed_operation_ids",),
        )


# =============================================================================================== Quality
def _submission(s: m.QcSubmission) -> S.Row:
    return S.qc_submissions([s])[0]


class SubmitToQualityView(Phase07View):
    required_action = floor.SUBMIT

    def post(self, request: Request, batch_operation_id: uuid.UUID) -> Response:
        return command(
            self,
            floor.submit_to_quality,
            batch_operation_id,
            show=_submission,
            status=201,
            body="QcSubmissionRequest",
            keyed=True,
        )


class QcSubmissionsView(Phase07View):
    required_action = QC_READ

    def get(self, request: Request) -> Response:
        qs = m.QcSubmission.objects.filter(on_line(self, "batch_operation__line"))
        qs = by_ids(request, qs, {"work_batch_id": "work_batch_id"})
        with one_moment():
            return paginate_batch(request, self, qs, S.qc_submissions, ordering=("-submitted_at", "-id"))


class QcSubmissionView(Phase07View):
    required_action = QC_READ

    def get(self, request: Request, qc_submission_id: uuid.UUID) -> Response:
        with one_moment():
            s = one(m.QcSubmission.objects.filter(on_line(self, "batch_operation__line")), qc_submission_id)
            out = _submission(s)
        return etag_response(out, out["row_version"])


# =============================================================================================== replacement
REPLACEMENTS: models.QuerySet[m.ReplacementRequest] = m.ReplacementRequest.objects.select_related(
    "batch_operation"
)


def _replacement(r: m.ReplacementRequest) -> S.Row:
    return S.replacements([REPLACEMENTS.get(pk=r.pk)])[0]


class ReplacementsView(Phase07View):
    required_action = REWORK_READ

    def get(self, request: Request) -> Response:
        qs = REPLACEMENTS.filter(of_batch(self, "batch_operation__work_batch"))
        return paginate_batch(request, self, qs, S.replacements, ordering=NEWEST)


class RequestReplacementView(Phase07View):
    required_action = approvals.AGAIN_ASK

    def post(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        return command(
            self,
            approvals.request_replacement,
            work_batch_id,
            show=_replacement,
            status=201,
            body="ReplacementCreateRequest",
            keyed=True,
            lists=("scrap_entry_ids",),
        )


class _DecideReplacement(Phase07View):
    required_action = approvals.AGAIN_DECIDE
    act: Any = None

    def post(self, request: Request, replacement_request_id: uuid.UUID) -> Response:
        act = type(self).act
        return command(
            self, act, replacement_request_id, show=_replacement, body="ReasonRequest", versioned=True
        )


class ApproveReplacementView(_DecideReplacement):
    act = approvals.approve_replacement


class RejectReplacementView(_DecideReplacement):
    act = approvals.reject_replacement


class CancelReplacementView(_DecideReplacement):
    act = approvals.cancel_replacement


# =============================================================================================== transfers
def _transfer(t: m.BatchTransfer) -> S.Row:
    return S.transfers([t])[0]


class TransfersView(Phase07View):
    """Seen by the line that hands over and by the line that receives. ``line_id``: either end."""

    required_action = "production.batch.read"

    def get(self, request: Request) -> Response:
        qs = m.BatchTransfer.objects.filter(on_line(self, "from_line") | on_line(self, "to_line"))
        qs = by_ids(request, qs, {"work_batch_id": "work_batch_id"})
        line = query_uuid(request, "line_id")
        if line is not None:
            qs = qs.filter(Q(from_line=line) | Q(to_line=line))
        status = query_choice(request, "status", list(m.TransferState))
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(
            request,
            self,
            qs.select_related("work_batch__serial", "from_line", "to_line"),
            S.transfers,
            ordering=NEWEST,
        )


class ProposeTransferView(Phase07View):
    required_action = transfers.PROPOSE

    def post(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        return command(
            self,
            transfers.propose_transfer,
            work_batch_id,
            show=_transfer,
            status=201,
            body="BatchTransferCreateRequest",
            keyed=True,
        )


class ReceiveTransferView(Phase07View):
    required_action = transfers.RECEIVE

    def post(self, request: Request, batch_transfer_id: uuid.UUID) -> Response:
        return command(
            self,
            transfers.receive_transfer,
            batch_transfer_id,
            show=_transfer,
            body="TransferReceiveRequest",
            versioned=True,
        )


class WithdrawTransferView(Phase07View):
    required_action = transfers.PROPOSE

    def post(self, request: Request, batch_transfer_id: uuid.UUID) -> Response:
        return command(
            self,
            transfers.withdraw_transfer,
            batch_transfer_id,
            show=_transfer,
            body="ReasonRequest",
            versioned=True,
        )


class SendBackTransferView(Phase07View):
    required_action = transfers.CORRECT

    def post(self, request: Request, batch_transfer_id: uuid.UUID) -> Response:
        return command(
            self,
            transfers.send_back_transfer,
            batch_transfer_id,
            show=_transfer,
            body="ReasonRequest",
            versioned=True,
        )
