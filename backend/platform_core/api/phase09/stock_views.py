"""The store of finished goods (PHASE_09 / 09.4, part B): receipts, discrepancies, stock, moves, counts, the
hand-over of blocked goods and the figures of page 26, over ``dispatch/services``."""

from __future__ import annotations

import functools
import re
import uuid
from collections.abc import Iterable
from typing import Any, Final

from django.db.models import (
    BigIntegerField,
    Case,
    ExpressionWrapper,
    F,
    Func,
    QuerySet,
    Value,
    When,
)
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz import policy as P
from platform_core.authz.policy import Caller
from platform_core.dispatch.commands import ACTION, Outcome
from platform_core.dispatch.services import counts, receipts, returns, stock, stock_reads
from platform_core.dispatch.stock_models import (
    FgCount,
    FgCountState,
    FgReceipt,
    FgReceiptDiscrepancy,
)
from platform_core.engine.errors import FieldError, NotFound, ValidationFailed
from platform_core.product_identity.models import SERIAL_NUMBER_PATTERN

from ..phase01.common import NO_STORE, etag_response, query_choice, query_uuid
from ..phase02.common import GLOBAL
from . import blind
from .bodies import NO_BODY
from .common import Answer, Phase09View, command, listing, plain, record_of
from .delivery_views import on_return


def _receipt_answer(caller: Caller, out: Outcome) -> dict[str, Any]:
    # the state of a receipt is derived in the query
    rows = stock_reads._with_state(FgReceipt.objects.filter(pk=out.id))
    return blind.receipts(caller, stock_reads.receipt_views(rows))[0]


def count_views(caller: Caller, rows: Iterable[FgCount]) -> list[dict[str, Any]]:
    """What the books say is for the person who decides (``fg.count.approve``) and never for one who started,
    counted or submitted, also after the decision: a rejected location is counted again. As in PHASE_06.
    Who has a hand in an open count of the same location is a counter as well (REV-1914)."""
    given = list(rows)
    decides = P.can(caller, ACTION["approveFgCount"], GLOBAL)
    out = stock_reads.count_views(given)
    counting = blind.Counting(caller)
    for c, view in zip(given, out, strict=True):
        makers = {c.created_by_id, c.submitted_by_id, *view["counted_by"]}
        if not decides or caller.user_id in makers or c.location_id in counting.places:
            view["lines"] = [{**line, "expected_qty": None} for line in view["lines"]]
    return blind.counts(counting, out)


def _count_answer(caller: Caller, out: Outcome) -> dict[str, Any]:
    return count_views(caller, [FgCount.objects.get(pk=out.id)])[0]


def _posting(operation: str) -> Answer:
    return lambda caller, out: blind.posting(caller, stock_reads.get_posting(caller, operation, out.id))


_receipt: Final = functools.partial(command, answer=_receipt_answer, resource="fg.receipt")
_count: Final = functools.partial(command, answer=_count_answer, resource="fg.count")


# ------------------------------------------------------------------------------------------------ receipts
class ReceivableReleasesView(Phase09View):
    required_action = ACTION["listReceivableReleases"]

    def get(self, request: Request) -> Response:
        rows = stock_reads.query_receivable_releases(
            self.caller(), serial_id=query_uuid(request, "serial_id")
        )
        return listing(
            self,
            rows,
            stock_reads.receivable_release_views,
            cut=blind.releases,
            ordering=("released_at", "id"),
        )


class ReceiptsView(Phase09View):
    required_action = ACTION["listFgReceipts"]
    write_action = ACTION["postFgReceipt"]

    def get(self, request: Request) -> Response:
        rows = stock_reads.query_receipts(
            self.caller(),
            serial_id=query_uuid(request, "serial_id"),
            state=query_choice(request, "state", stock_reads.RECEIPT_STATES),
        )
        return listing(
            self, rows, stock_reads.receipt_views, cut=blind.receipts, ordering=("-counted_at", "id")
        )

    def post(self, request: Request) -> Response:
        return _receipt(self, receipts.post_receipt, schema="FgReceiptCreateRequest", status=201)


class ReceiptView(Phase09View):
    required_action = ACTION["getFgReceipt"]

    def get(self, request: Request, receipt_id: uuid.UUID) -> Response:
        caller = self.caller()
        out = plain(blind.receipts(caller, [stock_reads.get_receipt(caller, receipt_id)])[0])
        return etag_response(out, out["row_version"])


class MatchReceiptDocumentView(Phase09View):
    required_action = ACTION["matchReceiptDocument"]

    def post(self, request: Request, receipt_id: uuid.UUID) -> Response:
        return _receipt(
            self, receipts.match_receipt_document, receipt_id, schema="ReceiptDocumentMatchRequest"
        )


class ReturnReceiptView(Phase09View):
    """``If-Match`` is the version of the receipt; the answer and its ``ETag`` are the new return."""

    required_action = ACTION["returnFgReceipt"]

    def post(self, request: Request, receipt_id: uuid.UUID) -> Response:
        return on_return(self, returns.return_receipt, receipt_id, schema="FgReasonRequest")


class GradeReturnsView(Phase09View):
    required_action = ACTION["returnWronglyGradedStock"]

    def post(self, request: Request) -> Response:
        return on_return(self, returns.return_wrongly_graded_stock, schema="FgGradeReturnRequest", status=201)


# ------------------------------------------------------------------------------------------- discrepancies
def _open_first(rows: QuerySet[FgReceiptDiscrepancy]) -> QuerySet[Any]:
    """The order of the engine (open ones first, then the newest) as one number. The cursor holds the first
    sort value only, and it does not page through more than 1000 rows with the same one."""
    age = Func(
        F("created_at"),
        template="(extract(epoch FROM %(expressions)s) * 1000000)::bigint",
        output_field=BigIntegerField(),
    )
    later = Case(When(state="OPEN", then=Value(0)), default=Value(10**17), output_field=BigIntegerField())
    out: QuerySet[Any] = rows.annotate(place=ExpressionWrapper(later - age, output_field=BigIntegerField()))
    return out


class DiscrepanciesView(Phase09View):
    required_action = ACTION["listFgDiscrepancies"]

    def get(self, request: Request) -> Response:
        rows = stock_reads.query_discrepancies(self.caller(), serial_id=query_uuid(request, "serial_id"))
        return listing(
            self,
            _open_first(rows),
            stock_reads.discrepancy_views,
            cut=blind.discrepancies,
            ordering=("place", "id"),
        )


class ResolveDiscrepancyView(Phase09View):
    required_action = ACTION["resolveFgDiscrepancy"]

    def post(self, request: Request, discrepancy_id: uuid.UUID) -> Response:
        return command(
            self,
            receipts.resolve_discrepancy,
            discrepancy_id,
            schema="DiscrepancyResolveRequest",
            answer=record_of(FgReceiptDiscrepancy, stock_reads.discrepancy_views, blind.discrepancies),
            resource="fg.discrepancy",
        )


# ------------------------------------------------------------------------------------------- stock and ledger
class StockView(Phase09View):
    required_action = ACTION["listFgStock"]

    def get(self, request: Request) -> Response:
        rows = stock_reads.query_stock(
            self.caller(),
            serial_id=query_uuid(request, "serial_id"),
            location_id=query_uuid(request, "location_id"),
        ).annotate(serial_number=F("serial__serial_number"))  # the cursor reads its value from the row
        return listing(self, rows, stock_reads.stock_views, cut=blind.stock, ordering=("serial_number", "id"))


class LedgerView(Phase09View):
    required_action = ACTION["listFgLedger"]

    def get(self, request: Request) -> Response:
        rows = stock_reads.query_ledger(self.caller(), serial_id=query_uuid(request, "serial_id"))
        return listing(
            self, rows, stock_reads.ledger_views, cut=blind.ledger, ordering=("-recorded_at", "id")
        )


class StockMovesView(Phase09View):
    required_action = ACTION["moveFgStock"]

    def post(self, request: Request) -> Response:
        return command(
            self,
            stock.move_stock,
            schema="FgMoveRequest",
            answer=_posting("moveFgStock"),
            resource="fg.stock",
            status=201,
        )


class BlockedStockIssuesView(Phase09View):
    """Quality and Production book in the same transaction with a right of their own (403)."""

    required_action = ACTION["issueBlockedStock"]

    def post(self, request: Request) -> Response:
        return command(
            self,
            stock.issue_blocked_stock,
            schema="FgBlockedIssueRequest",
            answer=_posting("issueBlockedStock"),
            resource="fg.stock",
            status=201,
        )


# ------------------------------------------------------------------------------------------------ counts
class CountsView(Phase09View):
    required_action = ACTION["listFgCounts"]
    write_action = ACTION["startFgCount"]

    def get(self, request: Request) -> Response:
        caller = self.caller()
        rows = stock_reads.query_counts(caller, state=query_choice(request, "state", FgCountState.values))
        return listing(self, rows, functools.partial(count_views, caller))

    def post(self, request: Request) -> Response:
        return _count(self, counts.start_count, schema="FgCountCreateRequest", status=201)


class CountView(Phase09View):
    required_action = ACTION["getFgCount"]

    def get(self, request: Request, count_id: uuid.UUID) -> Response:
        caller = self.in_scope()
        row = stock_reads.query_counts(caller).filter(pk=count_id).first()
        if row is None:
            raise NotFound()
        out = plain(count_views(caller, [row])[0])
        return etag_response(out, out["row_version"])


class CountGoodsView(Phase09View):
    """What to look for, for the counter; it never has a quantity."""

    required_action = ACTION["listFgCountGoods"]

    def get(self, request: Request, count_id: uuid.UUID) -> Response:
        number = request.query_params.get("serial_number")
        if number is not None and not re.fullmatch(SERIAL_NUMBER_PATTERN, number):
            raise ValidationFailed(errors=[FieldError("serial_number", "INVALID")])
        rows = stock_reads.query_count_goods(self.in_scope(), count_id, serial_number=number)
        rows = rows.annotate(serial_number=F("serial__serial_number"))  # for the cursor
        return listing(self, rows, stock_reads.count_goods_views, ordering=("serial_number", "id"))


class CountLinesView(Phase09View):
    required_action = ACTION["recordFgCountLine"]

    def post(self, request: Request, count_id: uuid.UUID) -> Response:
        return _count(self, counts.record_count_line, count_id, schema="FgCountLineRequest")


class SubmitCountView(Phase09View):
    """Goods that nobody counted are in ``uncounted_release_ids``."""

    required_action = ACTION["submitFgCount"]

    def post(self, request: Request, count_id: uuid.UUID) -> Response:
        return _count(self, counts.submit_count, count_id, schema=NO_BODY)


class CancelCountView(Phase09View):
    required_action = ACTION["cancelFgCount"]

    def post(self, request: Request, count_id: uuid.UUID) -> Response:
        return _count(self, counts.cancel_count, count_id, schema="FgReasonRequest")


class ApproveCountView(Phase09View):
    required_action = ACTION["approveFgCount"]

    def post(self, request: Request, count_id: uuid.UUID) -> Response:
        return _count(self, counts.approve_count, count_id, schema="FgCountApproveRequest")


class RejectCountView(Phase09View):
    required_action = ACTION["rejectFgCount"]

    def post(self, request: Request, count_id: uuid.UUID) -> Response:
        return _count(self, counts.reject_count, count_id, schema="FgReasonRequest")


# ------------------------------------------------------------------------------------------------ summary
class FgSummaryView(Phase09View):
    required_action = ACTION["getFgSummary"]

    def get(self, request: Request) -> Response:
        caller = self.caller()
        return Response(plain(blind.summary(caller, stock_reads.get_summary(caller))), headers=NO_STORE)
