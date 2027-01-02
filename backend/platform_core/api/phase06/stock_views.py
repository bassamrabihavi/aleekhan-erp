"""``/warehouse/locations``, lots, the stock ledger, availability, receipts, moves, returns, the opening
balance and cycle counts (PHASE_06 / 06.4, page 49) over the 06.3 engine (``warehouse/postings.py``).

* Gates (``warehouse/gates.py``, 409 ``RULE_NOT_APPROVED`` naming the decision): DEC-015 (meaning of stock) is
  APPROVED (a) and its gate is open; a receipt also needs DEC-017 (units, APPROVED (b), open, 06.8), the
  opening balance follows DEC-095 (c) APPROVED (unlotted opening, then counts in waves). ``moveStock`` is not
  gated (it changes no lot quantity).
* Every posting is one ledger transaction, idempotent by the HTTP ``Idempotency-Key`` (engine key: same key +
  same payload = the first result, another payload = 422). No posting ever makes a balance negative or
  uncovers a reservation (pure pre-check + the 0052 triggers).
* Separation of duty (Gate d): only Warehouse posts a physical receipt (``RECEIPT_NOT_BY_SUPPLY``).
* Counts: blind for the counters (expected / variance hidden unless the caller holds
  ``warehouse.count.approve``); the approval (fresh MFA, not a counter, DEC-102 (a)) posts the variances.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Final

from django.db.models import DateField, Q, Value
from django.db.models.functions import Coalesce
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.warehouse import postings as post
from platform_core.warehouse import snapshots as snap
from platform_core.warehouse.models import (
    CycleCount,
    CycleCountStatus,
    LedgerKind,
    LocationKind,
    LotBalance,
    LotKind,
    LotQualityStatus,
    MaterialLot,
    MaterialReceipt,
    StockLedgerEntry,
    WarehouseLocation,
)

from ..phase01.common import body_of, etag_response, if_match, query_choice, query_pattern, query_uuid
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from ..phase05.common import query_ts
from . import serializers as S
from .common import NEWEST, Phase06View, can, key_of

STOCK_READ: Final = post.STOCK_READ
LOCATION_MANAGE: Final = post.LOCATION_MANAGE
RECEIPT_POST: Final = post.RECEIPT_POST
MOVE: Final = post.MOVE
ISSUE_POST: Final = post.ISSUE_POST
OPENING_POST: Final = post.OPENING_POST
COUNT_MANAGE: Final = post.COUNT_MANAGE
COUNT_APPROVE: Final = post.COUNT_APPROVE
HELD_STATUSES: Final = (LotQualityStatus.ON_HOLD, LotQualityStatus.QUARANTINE)  # REV-0655: outside free stock
NO_EXPIRY: Final = dt.date(9999, 12, 31)  # sort key of a lot without an expiry (last)


def _posting(res: post.PostingResult) -> dict[str, Any]:
    return S.posting(res.transaction_id, res.entries, res.lots)


# =============================================================================================== locations
class LocationsView(Phase06View):
    required_action = STOCK_READ
    write_action = LOCATION_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, WarehouseLocation.objects.all())
        parent = query_uuid(request, "parent_id")
        if parent is not None:
            qs = qs.filter(parent_id=parent)
        kind = query_choice(request, "kind", LocationKind.values)
        if kind:
            qs = qs.filter(kind=kind)
        return paginate_batch(request, self, qs, S.rows_of(S.location), ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "WarehouseLocationCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            loc = post.create_location(
                caller,
                code=data["code"],
                name_fa=data["name_fa"],
                kind=data["kind"],
                parent_id=data.get("parent_id"),
                is_quarantine_area=data.get("is_quarantine_area", False),
                request_id=rid,
            )
            return stored(201, S.location(loc), loc.row_version)

        return write(self, run)


# ============================================================================================ lots / ledger
class LotsView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, MaterialLot.objects.all())
        material = query_uuid(request, "material_id")
        if material is not None:
            qs = qs.filter(material_id=material)
        status = query_choice(request, "quality_status", LotQualityStatus.values)
        if status:
            qs = qs.filter(quality_status=status)
        kind = query_choice(request, "lot_kind", LotKind.values)
        if kind:
            qs = qs.filter(lot_kind=kind)
        location = query_uuid(request, "location_id")
        if location is not None:
            qs = qs.filter(
                pk__in=LotBalance.objects.filter(location_id=location, on_hand_qty__gt=0).values("lot_id")
            )
        lot_no = query_pattern(request, "lot_no", r"^.{1,64}$", max_len=64)
        if lot_no:
            qs = qs.filter(lot_no=lot_no)
        # REV-0655 (06.6): the page 49 «Hold» filter and the «نزدیک انقضا» order act on the whole list on the
        # server, never on one page: held = ON_HOLD or QUARANTINE (both outside free stock); has_expiry; sort
        # expiry = nearest expiry first (lots without an expiry last), then the lot id (stable cursor)
        held = query_choice(request, "held", ("true", "false"))
        if held is not None:
            q_held = Q(quality_status__in=HELD_STATUSES)
            qs = qs.filter(q_held) if held == "true" else qs.exclude(q_held)
        has_expiry = query_choice(request, "has_expiry", ("true", "false"))
        if has_expiry is not None:
            qs = qs.filter(expiry_date__isnull=has_expiry == "false")
        if query_choice(request, "sort", ("newest", "expiry")) == "expiry":
            qs = qs.annotate(expiry_key=Coalesce("expiry_date", Value(NO_EXPIRY), output_field=DateField()))
            return paginate_batch(request, self, qs, S.lots, ordering=("expiry_key", "id"))
        return paginate_batch(request, self, qs, S.lots, ordering=NEWEST)


class LotView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request, material_lot_id: uuid.UUID) -> Response:
        lt = object_or_404(self, MaterialLot.objects.all(), material_lot_id)
        return etag_response(S.lot(lt), lt.row_version)


class LotLedgerView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request, material_lot_id: uuid.UUID) -> Response:
        lt = object_or_404(self, MaterialLot.objects.all(), material_lot_id)
        qs = StockLedgerEntry.objects.filter(lot=lt)
        return paginate_batch(request, self, qs, S.rows_of(S.entry), ordering=("-recorded_at", "-id"))


class StockLedgerView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, StockLedgerEntry.objects.all())
        material = query_uuid(request, "material_id")
        if material is not None:
            qs = qs.filter(material_id=material)
        serial = query_uuid(request, "serial_id")
        if serial is not None:
            qs = qs.filter(serial_id=serial)
        kind = query_choice(request, "kind", LedgerKind.values)
        if kind:
            qs = qs.filter(kind=kind)
        lo = query_ts(request, "occurred_from", required=False)
        if lo is not None:
            qs = qs.filter(occurred_at__gte=lo)
        hi = query_ts(request, "occurred_to", required=False)
        if hi is not None:
            qs = qs.filter(occurred_at__lt=hi)
        return paginate_batch(request, self, qs, S.rows_of(S.entry), ordering=("-recorded_at", "-id"))


class AvailabilityView(Phase06View):
    """Free = RELEASED on hand - reserved per lot and location (DEC-015 (a), APPROVED), next to the
    Rahkaran snapshot banner (as_of + freshness; never available-to-promise)."""

    required_action = STOCK_READ

    def get(self, request: Request) -> Response:
        caller = self.in_scope()
        raw = request.query_params.get("material_id")
        out = snap.stock_availability(caller, raw)
        out["snapshot"] = S.banner(out["snapshot"])
        return Response(out, headers={"Cache-Control": "no-store"})


# =============================================================================================== receipts
class ReceiptsView(Phase06View):
    required_action = STOCK_READ
    write_action = RECEIPT_POST

    def get(self, request: Request) -> Response:
        qs = scoped(self, MaterialReceipt.objects.all())
        order = query_uuid(request, "supply_order_id")
        if order is not None:
            qs = qs.filter(supply_order_id=order)
        return paginate_batch(request, self, qs, S.receipts, ordering=("-posted_at", "-id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "MaterialReceiptCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rc, _res = post.post_receipt(
                caller,
                received_at=data["received_at"],
                lines=data["lines"],
                supply_order_id=data.get("supply_order_id"),
                external_ref=data.get("external_ref"),
                note=data.get("note", ""),
                idempotency_key=key_of(self),
                request_id=rid,
            )
            return stored(201, S.receipt(MaterialReceipt.objects.get(pk=rc.pk)))

        return write(self, run)


class MovesView(Phase06View):
    required_action = MOVE

    def post(self, request: Request) -> Response:
        data = body_of(request, "StockMoveRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            res = post.move_stock(
                caller,
                lot_id=data["material_lot_id"],
                qty_=data["qty"],
                uom=data["uom"],
                from_location_id=data["from_location_id"],
                to_location_id=data["to_location_id"],
                reason=data["reason"],
                idempotency_key=key_of(self),
                request_id=rid,
            )
            return stored(201, _posting(res))

        return write(self, run)


class ReturnsView(Phase06View):
    required_action = ISSUE_POST

    def post(self, request: Request) -> Response:
        data = body_of(request, "MaterialReturnRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            res = post.post_return(
                caller,
                lot_id=data["material_lot_id"],
                serial_id=data["serial_id"],
                qty_=data["qty"],
                uom=data["uom"],
                to_location_id=data["to_location_id"],
                as_remnant=data["as_remnant"],
                remnant_usable_qty=data.get("remnant_usable_qty"),
                reason=data["reason"],
                idempotency_key=key_of(self),
                request_id=rid,
            )
            return stored(201, _posting(res))

        return write(self, run)


class OpeningBalancesView(Phase06View):
    required_action = OPENING_POST

    def post(self, request: Request) -> Response:
        data = body_of(request, "OpeningBalanceRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            res = post.post_opening_balance(
                caller,
                method=data["method"],
                reason=data["reason"],
                cycle_count_id=data.get("cycle_count_id"),
                source_snapshot_id=data.get("source_snapshot_id"),
                location_id=data.get("location_id"),
                idempotency_key=key_of(self),
                request_id=rid,
            )
            return stored(201, _posting(res))

        return write(self, run)


# =============================================================================================== cycle counts
def _count_body(view: Phase06View, c: CycleCount) -> dict[str, Any]:
    return S.cycle_count(c, show_expected=can(view, COUNT_APPROVE))


class CycleCountsView(Phase06View):
    required_action = STOCK_READ
    write_action = COUNT_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, CycleCount.objects.all())
        status = query_choice(request, "status", CycleCountStatus.values)
        if status:
            qs = qs.filter(status=status)
        show = can(self, COUNT_APPROVE)
        return paginate_batch(
            request,
            self,
            qs,
            lambda page: [S.cycle_count(c, show_expected=show) for c in page],
            ordering=NEWEST,
        )

    def post(self, request: Request) -> Response:
        data = body_of(request, "CycleCountCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = post.start_count(
                caller,
                kind=data["kind"],
                scope_location_id=data.get("scope_location_id"),
                scope_material_ids=data.get("scope_material_ids", []),
                blind=data.get("blind", True),
                note=data.get("note", ""),
                request_id=rid,
            )
            return stored(201, _count_body(self, c), c.row_version)

        return write(self, run)


class CycleCountView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request, cycle_count_id: uuid.UUID) -> Response:
        c = object_or_404(self, CycleCount.objects.all(), cycle_count_id)
        return etag_response(_count_body(self, c), c.row_version)


class CountLinesView(Phase06View):
    required_action = COUNT_MANAGE

    def post(self, request: Request, cycle_count_id: uuid.UUID) -> Response:
        data = body_of(request, "CountLineRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            post.record_count_line(
                caller,
                cycle_count_id,
                material_id=data["material_id"],
                location_id=data["location_id"],
                counted_qty=data["counted_qty"],
                uom=data["uom"],
                lot_id=data.get("material_lot_id"),
                request_id=rid,
            )
            c = CycleCount.objects.get(pk=cycle_count_id)
            return stored(201, _count_body(self, c), c.row_version)

        return write(self, run)


class SubmitCycleCountView(Phase06View):
    required_action = COUNT_MANAGE

    def post(self, request: Request, cycle_count_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = post.submit_count(caller, cycle_count_id, expected_version=expected, request_id=rid)
            return stored(200, _count_body(self, c), c.row_version)

        return write(self, run)


class ApproveCycleCountView(Phase06View):
    required_action = COUNT_APPROVE

    def post(self, request: Request, cycle_count_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OptionalNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c, _res = post.approve_count(
                caller, cycle_count_id, expected_version=expected, note=data.get("note", ""), request_id=rid
            )
            c.refresh_from_db()
            return stored(200, _count_body(self, c), c.row_version)

        return write(self, run)


class RejectCycleCountView(Phase06View):
    required_action = COUNT_APPROVE

    def post(self, request: Request, cycle_count_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = post.reject_count(
                caller, cycle_count_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            return stored(200, _count_body(self, c), c.row_version)

        return write(self, run)
