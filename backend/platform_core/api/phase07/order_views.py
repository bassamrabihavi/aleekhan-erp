"""``/production/work-orders``, ``/production/batches``, ``/production/line-split-requests`` and bundles
(PHASE_07 / 07.4, pages 20 - 22). Cancelling a released order waits for DEC-123, labels for DEC-018."""

from __future__ import annotations

import re
import uuid
from functools import partial
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.engine.context import db_now
from platform_core.production import approvals, batches, bundles, orders
from platform_core.production import models as m
from platform_core.production.book import BatchKind
from platform_core.production.figures import one_moment
from platform_core.production.refusals import R7, refuse
from platform_core.production.routereport import route_report
from platform_core.production.status import BatchState, OrderState

from ..phase01.common import NO_STORE, etag_response, query_choice
from ..phase03.common import paginate_batch
from ..phase05.common import NEWEST
from . import serializers as S
from .common import Phase07View, by_ids, command, of_batch, of_order, one, undecided

BATCH_READ = "production.batch.read"
ORDERS = m.WorkOrder.objects.all()
BATCHES = m.WorkBatch.objects.select_related("work_order", "serial")


# =============================================================================================== orders
class WorkOrdersView(Phase07View):
    required_action = orders.READ
    write_action = orders.MANAGE

    def get(self, request: Request) -> Response:
        qs = by_ids(request, ORDERS.filter(of_order(self, "pk")), {"serial_id": "serial_id"})
        if status := query_choice(request, "status", OrderState):
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.work_orders, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        return command(
            self, orders.create_work_order, show=S.work_order, status=201, body="WorkOrderCreateRequest"
        )


class WorkOrderView(Phase07View):
    required_action = orders.READ

    def get(self, request: Request, work_order_id: uuid.UUID) -> Response:
        o = one(ORDERS.filter(of_order(self, "pk")), work_order_id)
        return etag_response(S.work_order(o), o.row_version)


class RouteCheckView(Phase07View):
    required_action = orders.READ

    def get(self, request: Request, work_order_id: uuid.UUID) -> Response:
        return Response(S.route_check(route_report(self.caller(), work_order_id)), headers=NO_STORE)


class ReleaseWorkOrderView(Phase07View):
    required_action = orders.RELEASE

    def post(self, request: Request, work_order_id: uuid.UUID) -> Response:
        return command(
            self,
            orders.release_work_order,
            work_order_id,
            show=S.work_order,
            body="WorkOrderReleaseRequest",
            versioned=True,
        )


class _ReasonedOrder(Phase07View):
    required_action = orders.MANAGE
    act: Any = None

    def post(self, request: Request, work_order_id: uuid.UUID) -> Response:
        act = type(self).act
        return command(self, act, work_order_id, show=S.work_order, body="ReasonRequest", versioned=True)


class HoldWorkOrderView(_ReasonedOrder):
    act = orders.hold_work_order


class ResumeWorkOrderView(_ReasonedOrder):
    act = orders.resume_work_order


class CloseWorkOrderView(_ReasonedOrder):
    act = orders.close_work_order


class CancelWorkOrderView(_ReasonedOrder):
    """409 ``RULE_NOT_APPROVED`` (DEC-123)."""

    required_action = orders.CANCEL
    act = orders.cancel_work_order


class ProgressView(Phase07View):
    required_action = orders.READ

    def get(self, request: Request, work_order_id: uuid.UUID) -> Response:
        with one_moment():
            o = one(ORDERS.filter(of_order(self, "pk")), work_order_id)
            return Response(S.progress(o, db_now()), headers=NO_STORE)


class GenealogyView(Phase07View):
    required_action = BATCH_READ

    def get(self, request: Request, work_order_id: uuid.UUID) -> Response:
        o = one(ORDERS.filter(of_order(self, "pk")), work_order_id)
        return Response(S.genealogy(o.pk), headers=NO_STORE)


# =============================================================================================== batches
class BatchesView(Phase07View):
    required_action = BATCH_READ

    def get(self, request: Request) -> Response:
        names = {"work_order_id": "work_order_id", "serial_id": "serial_id"}
        qs = by_ids(request, BATCHES.filter(of_batch(self, "pk")), names)
        for name, choices in (("batch_kind", BatchKind), ("status", BatchState)):
            if value := query_choice(request, name, choices):
                qs = qs.filter(**{name: value})
        if "line_id" in request.query_params:
            there = by_ids(request, m.BatchOperation.objects.all(), {"line_id": "line_id"})
            qs = qs.filter(pk__in=there.values("work_batch_id"))
        if (part := request.query_params.get("serial_number")) is not None:
            if not re.fullmatch(r"[0-9]{3,14}", part):
                refuse(R7.INVALID, field="serial_number", detail="3 to 14 digits")
            qs = qs.filter(serial__serial_number__contains=part)
        with one_moment():
            return paginate_batch(request, self, qs, partial(S.work_batches, self.caller()), ordering=NEWEST)


class OrderBatchesView(Phase07View):
    required_action = batches.MANAGE

    def post(self, request: Request, work_order_id: uuid.UUID) -> Response:
        return command(
            self,
            batches.create_batch,
            work_order_id,
            show=partial(S.work_batch, self.caller()),
            status=201,
            body="BatchCreateRequest",
            keyed=True,
        )


class BatchView(Phase07View):
    required_action = BATCH_READ

    def get(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        with one_moment():
            b = one(BATCHES.filter(of_batch(self, "pk")), work_batch_id)
            return etag_response(S.work_batch(self.caller(), b), b.row_version)


class AssignLineView(Phase07View):
    required_action = batches.MANAGE

    def post(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        return command(
            self,
            batches.assign_batch_line,
            work_batch_id,
            show=partial(S.work_batch, self.caller()),
            body="AssignBatchLineRequest",
            versioned=True,
            lists=("batch_operation_ids",),
        )


class SplitBatchView(Phase07View):
    """The answer is the new batch."""

    required_action = batches.MANAGE

    def post(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        return command(
            self,
            batches.split_batch,
            work_batch_id,
            show=partial(S.work_batch, self.caller()),
            body="SplitBatchRequest",
            versioned=True,
            keyed=True,
            lists=("completed_operation_ids",),
        )


class MergeBatchesView(Phase07View):
    required_action = batches.MANAGE

    def post(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        return command(
            self,
            batches.merge_batches,
            work_batch_id,
            show=partial(S.work_batch, self.caller()),
            body="MergeBatchesRequest",
            versioned=True,
            keyed=True,
            lists=("other_batch_ids",),
        )


class BatchOperationsView(Phase07View):
    required_action = BATCH_READ

    def get(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        with one_moment():
            b = one(BATCHES.filter(of_batch(self, "pk")), work_batch_id)
            rows = list(S.OPERATIONS.filter(work_batch=b).order_by("route_position"))
            items = S.batch_operations(self.caller(), rows)
        return Response({"items": items}, headers=NO_STORE)


class RouteDecisionView(Phase07View):
    required_action = batches.MANAGE

    def post(self, request: Request, batch_operation_id: uuid.UUID) -> Response:
        return command(
            self,
            batches.decide_route,
            batch_operation_id,
            show=lambda o: S.batch_operation(self.caller(), o.pk),
            body="RouteDecisionRequest",
            versioned=True,
        )


# =============================================================================================== two lines
class LineSplitsView(Phase07View):
    required_action = BATCH_READ

    def get(self, request: Request) -> Response:
        qs = m.LineSplitRequest.objects.filter(of_order(self))
        qs = by_ids(request, qs, {"work_order_id": "work_order_id"})
        if status := query_choice(request, "status", m.LineSplitState):
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.line_splits, ordering=NEWEST)


def _line_split(r: m.LineSplitRequest) -> S.Row:
    return S.line_splits([r])[0]


class RequestLineSplitView(Phase07View):
    required_action = approvals.SPLIT_ASK

    def post(self, request: Request, work_order_id: uuid.UUID) -> Response:
        return command(
            self,
            approvals.request_line_split,
            work_order_id,
            show=_line_split,
            status=201,
            body="LineSplitCreateRequest",
            keyed=True,
            lists=("opc_operation_ids",),
        )


class _DecideLineSplit(Phase07View):
    required_action = approvals.SPLIT_DECIDE
    approve = False

    def post(self, request: Request, line_split_request_id: uuid.UUID) -> Response:
        return command(
            self,
            approvals.decide_line_split,
            line_split_request_id,
            show=_line_split,
            body="ReasonRequest",
            versioned=True,
            approve=self.approve,
        )


class ApproveLineSplitView(_DecideLineSplit):
    approve = True


class RejectLineSplitView(_DecideLineSplit):
    approve = False


class WithdrawLineSplitView(Phase07View):
    required_action = approvals.SPLIT_ASK

    def post(self, request: Request, line_split_request_id: uuid.UUID) -> Response:
        return command(
            self,
            approvals.withdraw_line_split,
            line_split_request_id,
            show=_line_split,
            body="ReasonRequest",
            versioned=True,
        )


# =============================================================================================== bundles
def _bundle(b: m.Bundle) -> S.Row:
    return S.bundles([b])[0]


class BundlesView(Phase07View):
    required_action = BATCH_READ
    write_action = batches.MANAGE

    def get(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        b = one(BATCHES.filter(of_batch(self, "pk")), work_batch_id)
        qs = m.Bundle.objects.filter(work_batch=b)
        return paginate_batch(request, self, qs, S.bundles, ordering=NEWEST)

    def post(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        return command(
            self,
            bundles.create_bundle,
            work_batch_id,
            show=_bundle,
            status=201,
            body="BundleCreateRequest",
        )


class VoidBundleView(Phase07View):
    required_action = batches.MANAGE

    def post(self, request: Request, bundle_id: uuid.UUID) -> Response:
        return command(
            self, bundles.void_bundle, bundle_id, show=_bundle, body="ReasonRequest", versioned=True
        )


class IssueLabelView(Phase07View):
    required_action = "production.label.issue"

    def post(self, request: Request, bundle_id: uuid.UUID) -> Response:
        return undecided(self, "issueBundleLabel")


class LookUpLabelView(Phase07View):
    required_action = "production.activity.read"

    def get(self, request: Request, label: str) -> Response:
        return undecided(self, "lookUpBundleLabel")
