"""Material on the floor (07.2 part B, DEC-122 (a), pages 21 and 22). Nothing here posts stock: the deliveries
come from the ISSUE entries of the warehouse, a return is only asked for and posted there.

Use and waste are measured for the named items of leather, lining and upper only. Every other item carries
``CALCULATED``: its quantity comes from the BOM and nobody measured it. The list of named items is empty until
the employer fills it, so no operation here changes it."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal

from django.db import models
from django.db.models import Q, Sum
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.engine.context import db_now
from platform_core.production import materials
from platform_core.production import models as m
from platform_core.production.figures import one_moment
from platform_core.production.shiftread import turns_of
from platform_core.warehouse.models import LotKind

from ..phase01.common import NO_STORE, query_choice, sid, utc, utc_req
from ..phase03.common import paginate_batch
from ..phase05.common import NEWEST
from .common import Phase07View, by_ids, command, everywhere, of_batch, of_order, one
from .serializers import Row, text

ZERO = Decimal(0)
RECEIPTS: models.QuerySet[m.ProductionMaterialReceipt] = m.ProductionMaterialReceipt.objects.select_related(
    "stock_ledger_entry__lot", "stock_ledger_entry__material", "serial"
)
RETURNS: models.QuerySet[m.MaterialReturnRequest] = m.MaterialReturnRequest.objects.select_related(
    "material_receipt__stock_ledger_entry__material",
    "material_receipt__stock_ledger_entry__lot",
    "material_receipt__serial",
)


def _of_serial(view: Phase07View, path: str) -> Q:
    """A delivery belongs to the order of its serial; one without an order is seen factory-wide only."""
    if everywhere(view):
        return Q()
    mine = m.WorkOrder.objects.filter(of_order(view, "pk")).exclude(status="CANCELLED")
    return Q(**{f"{path}__in": mine.values("serial_id")})


# =============================================================================================== rows
def receipts(rows: Sequence[m.ProductionMaterialReceipt]) -> list[Row]:
    pks = [r.pk for r in rows]
    batches: dict[uuid.UUID, list[str]] = defaultdict(list)
    named = m.MaterialReceiptBatch.objects.filter(material_receipt_id__in=pks)
    for receipt, batch in named.order_by("added_at", "pk").values_list(
        "material_receipt_id", "work_batch_id"
    ):
        batches[receipt].append(str(batch))
    used: dict[tuple[uuid.UUID, str], Decimal] = defaultdict(Decimal)
    entries = m.MaterialConsumption.objects.filter(material_receipt_id__in=pks)
    for receipt, kind, mirror, n in entries.values_list("material_receipt_id", "kind", "reverses_id", "qty"):
        used[receipt, kind] += n if mirror is None else -n
    asked: dict[tuple[uuid.UUID, str], Decimal] = defaultdict(Decimal)
    requests = m.MaterialReturnRequest.objects.filter(material_receipt_id__in=pks)
    in_force = requests.filter(
        Q(status="OPEN") | Q(status="POSTED") & materials.returns_in_force("posted_entry__")
    )
    for receipt, status, n in in_force.values_list("material_receipt_id", "status").annotate(n=Sum("qty")):
        asked[receipt, status] += n
    free = materials.left(pks)
    groups = materials.measured(r.stock_ledger_entry.material_id for r in rows)

    def row(r: m.ProductionMaterialReceipt) -> Row:
        e, rest = r.stock_ledger_entry, free.get(r.pk)
        group = groups.get(e.material_id)
        return {
            "material_receipt_id": str(r.pk),
            "stock_ledger_entry_id": str(e.pk),
            "serial_id": str(r.serial_id),
            "serial_number": r.serial.serial_number,
            "work_batch_ids": batches[r.pk],
            "material_id": str(e.material_id),
            "material_code": e.material.code,
            "material_name": e.material.canonical_name_fa,
            "material_lot_id": str(e.lot_id),
            "lot_traceable": e.lot.lot_kind != LotKind.UNLOTTED,
            "issued_at": utc_req(e.recorded_at),
            "issued_qty": text(e.qty),
            "accepted_qty": None if r.accepted_qty is None else text(r.accepted_qty),
            "consumed_qty": text(used[r.pk, "USED"] + used[r.pk, "WASTE"]),
            "waste_qty": text(used[r.pk, "WASTE"]),
            "return_open_qty": text(asked[r.pk, "OPEN"]),
            "returned_qty": text(asked[r.pk, "POSTED"]),
            "available_qty": None if rest is None else text(max(rest, ZERO)),
            "overdrawn_qty": None if rest is None else text(max(-rest, ZERO)),
            "uom": e.uom_id,
            "use_basis": materials.CALCULATED if group is None else materials.MEASURED,
            "material_group": group,
            "state": r.state,
            "difference_note": r.difference_note or None,
            "accepted_by": sid(r.accepted_by_id),
            "accepted_at": utc(r.accepted_at),
            "row_version": r.row_version,
        }

    return [row(r) for r in rows]


def return_requests(rows: Sequence[m.MaterialReturnRequest]) -> list[Row]:
    return [
        {
            "return_request_id": str(q.pk),
            "material_receipt_id": str(q.material_receipt_id),
            "serial_id": str(q.material_receipt.serial_id),
            "serial_number": q.material_receipt.serial.serial_number,
            "material_id": str(q.material_receipt.stock_ledger_entry.material_id),
            "material_code": q.material_receipt.stock_ledger_entry.material.code,
            "material_name": q.material_receipt.stock_ledger_entry.material.canonical_name_fa,
            "material_lot_id": str(q.material_receipt.stock_ledger_entry.lot_id),
            "qty": text(q.qty),
            "uom": q.material_receipt.stock_ledger_entry.uom_id,
            "as_remnant": q.as_remnant,
            "reason": q.reason,
            "status": q.status,
            "posted_entry_id": sid(q.posted_entry_id),
            "requested_at": utc_req(q.created_at),
            "row_version": q.row_version,
        }
        for q in rows
    ]


def batch_material_use(batch: m.WorkBatch) -> Row:
    """Every item once, with where its figure comes from, and the entries that were recorded."""
    rows, entries = materials.batch_use(batch)
    lines = dict(
        m.BatchOperation.objects.filter(pk__in={e.batch_operation_id for e in entries}).values_list(
            "pk", "line_id"
        )
    )
    turns = turns_of([(lines[e.batch_operation_id], e.recorded_at) for e in entries], db_now())

    def optional(n: Decimal | None) -> str | None:
        return None if n is None else text(n)

    return {
        "work_batch_id": str(batch.pk),
        "items": [
            {
                "material_id": str(x.material.pk),
                "material_code": x.material.code,
                "material_name": x.material.canonical_name_fa,
                "uom": x.uom_id,
                "use_basis": x.basis,
                "material_group": x.material_group,
                "calculated_qty": optional(x.calculated_qty),
                "used_qty": optional(x.used_qty),
                "waste_qty": optional(x.waste_qty),
            }
            for x in rows[:1000]
        ],
        "entries": [
            {
                "consumption_id": str(e.pk),
                "material_receipt_id": str(e.material_receipt_id),
                "material_id": str(e.material_receipt.stock_ledger_entry.material_id),
                "batch_operation_id": str(e.batch_operation_id),
                "kind": e.kind,
                "qty": text(e.qty),
                "uom": e.material_receipt.stock_ledger_entry.uom_id,
                "reason_code_id": sid(e.reason_code_id),
                "recorded_at": utc_req(e.recorded_at),
                "reversed": bool(e.taken_back),  # type: ignore[attr-defined]
                "corrected_by": turn.value,
            }
            for e, turn in list(zip(entries, turns, strict=True))[-1000:]
        ],
    }


# =============================================================================================== views
def _receipt(r: m.ProductionMaterialReceipt) -> Row:
    return receipts([RECEIPTS.get(pk=r.pk)])[0]


def _delivery_of(c: m.MaterialConsumption) -> Row:
    return receipts([RECEIPTS.get(pk=c.material_receipt_id)])[0]


def _request(q: m.MaterialReturnRequest) -> Row:
    return return_requests([RETURNS.get(pk=q.pk)])[0]


class MaterialReceiptsView(Phase07View):
    required_action = materials.READ

    def get(self, request: Request) -> Response:
        qs = by_ids(request, RECEIPTS.filter(_of_serial(self, "serial_id")), {"serial_id": "serial_id"})
        if "work_batch_id" in request.query_params:
            named = by_ids(request, m.MaterialReceiptBatch.objects.all(), {"work_batch_id": "work_batch_id"})
            qs = qs.filter(pk__in=named.values("material_receipt_id"))
        if state := query_choice(request, "state", m.MaterialReceiptState):
            qs = qs.filter(state=state)
        with one_moment():
            return paginate_batch(request, self, qs, receipts, ordering=NEWEST)


class AcceptMaterialView(Phase07View):
    required_action = materials.ACCEPT

    def post(self, request: Request, material_receipt_id: uuid.UUID) -> Response:
        return command(
            self,
            materials.accept_issued_material,
            material_receipt_id,
            show=_receipt,
            body="AcceptMaterialRequest",
            versioned=True,
            lists=("work_batch_ids",),
        )


class RecordConsumptionView(Phase07View):
    required_action = materials.CONSUME

    def post(self, request: Request, material_receipt_id: uuid.UUID) -> Response:
        return command(
            self,
            materials.record_material_consumption,
            material_receipt_id,
            show=_delivery_of,
            status=201,
            body="ConsumptionRequest",
            keyed=True,
        )


class ReverseConsumptionView(Phase07View):
    required_action = materials.CORRECT

    def post(self, request: Request, consumption_id: uuid.UUID) -> Response:
        return command(
            self,
            materials.reverse_material_consumption,
            consumption_id,
            show=_delivery_of,
            status=201,
            body="ReasonRequest",
            keyed=True,
        )


class RequestMaterialReturnView(Phase07View):
    required_action = materials.ACCEPT

    def post(self, request: Request, material_receipt_id: uuid.UUID) -> Response:
        return command(
            self,
            materials.request_material_return,
            material_receipt_id,
            show=_request,
            status=201,
            body="MaterialReturnRequestCreate",
            keyed=True,
        )


class MaterialReturnRequestsView(Phase07View):
    """The work list of the warehouse."""

    required_action = materials.READ

    def get(self, request: Request) -> Response:
        qs = RETURNS.filter(_of_serial(self, "material_receipt__serial_id"))
        if status := query_choice(request, "status", m.MaterialReturnState):
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, return_requests, ordering=NEWEST)


class CancelMaterialReturnView(Phase07View):
    required_action = materials.ACCEPT

    def post(self, request: Request, return_request_id: uuid.UUID) -> Response:
        return command(
            self,
            materials.cancel_material_return,
            return_request_id,
            show=_request,
            body="ReasonRequest",
            versioned=True,
        )


class BatchMaterialUseView(Phase07View):
    required_action = materials.READ

    def get(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        rows = m.WorkBatch.objects.filter(of_batch(self, "pk")).select_related("work_order")
        with one_moment():
            return Response(batch_material_use(one(rows, work_batch_id)), headers=NO_STORE)
