"""Material on the floor (07.2 part B, DEC-122 (a), pages 21 and 22). Nothing here posts stock: the deliveries
come from the ISSUE entries of the warehouse, a return is only asked for and posted there.

Use and waste are measured for the named items of leather, lining and upper only. Every other item carries
``CALCULATED``: its quantity comes from the BOM and nobody measured it. The list of named items is empty until
the factory fills it."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from django.db import models
from django.db.models import CharField, F, Func, Q, Sum
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.engine.context import db_now
from platform_core.production import material_counts, materials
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
COUNT_STATUS: Final = ("WAITS", "COUNTED", "ORDER_CLOSED", "WENT_BACK")
RECEIPTS: models.QuerySet[m.ProductionMaterialReceipt] = m.ProductionMaterialReceipt.objects.select_related(
    "stock_ledger_entry__lot", "stock_ledger_entry__material", "serial"
)
RETURNS: models.QuerySet[m.MaterialReturnRequest] = m.MaterialReturnRequest.objects.select_related(
    "material_receipt__stock_ledger_entry__material",
    "material_receipt__stock_ledger_entry__lot",
    "material_receipt__serial",
)


MEASURED: models.QuerySet[m.MeasuredMaterial] = m.MeasuredMaterial.objects.select_related("material")


def _of_serial(view: Phase07View, path: str) -> Q:
    """A delivery belongs to the order of its serial; one without an order is seen factory-wide only."""
    if everywhere(view):
        return Q()
    mine = m.WorkOrder.objects.filter(of_order(view, "pk")).exclude(status="CANCELLED")
    return Q(**{f"{path}__in": mine.values("serial_id")})


def _count_status() -> Func:
    """Is there something to count (0701)?"""
    return Func(F("pk"), function="phase07_material_count_status", output_field=CharField())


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
    corrections: dict[uuid.UUID, list[m.MaterialCountCorrection]] = defaultdict(list)
    for c in m.MaterialCountCorrection.objects.filter(material_receipt_id__in=pks).order_by("correction_no"):
        corrections[c.material_receipt_id].append(c)
    turns = material_counts.corrected_by(rows)
    status = dict(
        m.ProductionMaterialReceipt.objects.filter(pk__in=pks)
        .annotate(count_status=_count_status())
        .values_list("pk", "count_status")
    )
    here = {r.stock_ledger_entry.material_id for r in rows}
    recorded = {
        r.stock_ledger_entry.material_id for r in rows if (r.pk, "USED") in used or (r.pk, "WASTE") in used
    }
    groups = materials.measured_once(recorded) | materials.measured(here)

    def correction(c: m.MaterialCountCorrection) -> Row:
        return {
            "qty_before": text(c.qty_before),
            "note_before": c.note_before or None,
            "qty_after": text(c.qty_after),
            "reason": c.reason,
            "corrected_by_user_id": str(c.corrected_by_id),
            "corrected_at": utc_req(c.corrected_at),
        }

    def row(r: m.ProductionMaterialReceipt) -> Row:
        e, rest = r.stock_ledger_entry, free.get(r.pk)
        real, turn, before = e.material_id in groups, turns[r.pk], corrections[r.pk]
        first = before[0].qty_before if before else r.accepted_qty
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
            "first_accepted_qty": None if first is None else text(first),
            "count_status": status[r.pk],
            "count_corrected_by": None if turn is None else turn.value,
            "count_corrections": [correction(c) for c in before[-100:]],
            "consumed_qty": text(used[r.pk, "USED"] + used[r.pk, "WASTE"]) if real else None,
            "waste_qty": text(used[r.pk, "WASTE"]) if real else None,
            "return_open_qty": text(asked[r.pk, "OPEN"]),
            "returned_qty": text(asked[r.pk, "POSTED"]),
            "available_qty": None if rest is None else text(max(rest, ZERO)),
            "overdrawn_qty": None if rest is None else text(max(-rest, ZERO)),
            "uom": e.uom_id,
            "use_basis": materials.MEASURED if real else materials.CALCULATED,
            "material_group": groups.get(e.material_id) or None,
            "state": r.state,
            "difference_note": r.difference_note or None,
            "accepted_by": sid(r.accepted_by_id),
            "accepted_at": utc(r.accepted_at),
            "row_version": r.row_version,
        }

    return [row(r) for r in rows]


def return_requests(rows: Sequence[m.MaterialReturnRequest]) -> list[Row]:
    there = materials.unanswered(rows)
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
            "unanswered_return_entry_id": sid(there.get(q.pk)),
            "requested_at": utc_req(q.created_at),
            "row_version": q.row_version,
        }
        for q in rows
    ]


def measured_materials(rows: Sequence[m.MeasuredMaterial]) -> list[Row]:
    return [
        {
            "measured_material_id": str(x.pk),
            "material_id": str(x.material_id),
            "material_code": x.material.code,
            "material_name": x.material.canonical_name_fa,
            "material_group": x.material_group,
            "reason": x.reason,
            "status": x.status,
            "named_at": utc_req(x.created_at),
            "row_version": x.row_version,
        }
        for x in rows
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
        if wanted := query_choice(request, "count_status", COUNT_STATUS):
            qs = qs.filter(
                pk__in=qs.annotate(count_status=_count_status()).filter(count_status=wanted).values("pk")
            )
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


class CorrectCountView(Phase07View):
    required_action = materials.CORRECT

    def post(self, request: Request, material_receipt_id: uuid.UUID) -> Response:
        return command(
            self,
            material_counts.correct_material_count,
            material_receipt_id,
            show=_receipt,
            body="CorrectMaterialCountRequest",
            versioned=True,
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


class JoinMaterialReturnView(Phase07View):
    required_action = materials.ACCEPT

    def post(self, request: Request, return_request_id: uuid.UUID) -> Response:
        return command(
            self,
            materials.join_material_return,
            return_request_id,
            show=_request,
            body="JoinMaterialReturnRequest",
            versioned=True,
        )


def _measured(x: m.MeasuredMaterial) -> Row:
    return measured_materials([MEASURED.get(pk=x.pk)])[0]


class MeasuredMaterialsView(Phase07View):
    """The items of leather, lining and upper. The factory names them; who of it does was not asked yet, so
    only the production manager can for now."""

    required_action = materials.READ
    write_action = materials.NAME

    def get(self, request: Request) -> Response:
        qs = MEASURED.all()
        if status := query_choice(request, "status", ("ACTIVE", "RETIRED")):
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, measured_materials, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        return command(
            self,
            materials.name_measured_material,
            show=_measured,
            status=201,
            body="MeasuredMaterialCreateRequest",
        )


class RetireMeasuredMaterialView(Phase07View):
    required_action = materials.NAME

    def post(self, request: Request, measured_material_id: uuid.UUID) -> Response:
        return command(
            self,
            materials.retire_measured_material,
            measured_material_id,
            show=_measured,
            body="ReasonRequest",
            versioned=True,
        )


class BatchMaterialUseView(Phase07View):
    required_action = materials.READ

    def get(self, request: Request, work_batch_id: uuid.UUID) -> Response:
        rows = m.WorkBatch.objects.filter(of_batch(self, "pk")).select_related("work_order")
        with one_moment():
            return Response(batch_material_use(one(rows, work_batch_id)), headers=NO_STORE)
