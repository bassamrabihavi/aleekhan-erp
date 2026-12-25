"""Reads of dispatch: locations, sales documents, shipments, what is owed, and whether a shipment may leave.
Views carry the field names of the contract schemas.

``query_*`` gives the permitted, filtered, ordered records (09.4 puts its cursor on them), ``*_views`` the
views of a page. ``list_*`` is both with ``limit`` / ``offset``. A record outside the caller's scope is not in
a list and is 404 by id. Views have ids, never a name of a person or a customer."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from typing import Any, Final

from django.db.models import Exists, Model, OuterRef, Q, QuerySet, Subquery

from platform_core.authz import policy
from platform_core.authz.policy import Caller, require_permission, scope_q
from platform_core.commercial.models import CustomerOrderLine, LineStatus
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.models import SerialStatus
from platform_core.product_identity.usecase import authorize

from .. import inputs
from ..commands import ACTION
from ..delivery_models import CloseoutAction, DispatchDeliveryProof, DispatchSerialCloseout
from ..models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
)
from ..refusals import R9, refuse
from ..rules import SerialQuantities, ShipmentState
from .closeout import deliveries
from .documents import look_alikes
from .goods import judge, living_picks, shelves, without_rahkaran_receipt
from .shipments import planned

MAX_LIMIT: Final = 100
MAX_LOOK_ALIKES: Final = 20  # contract: maxItems of similar_document_ids


def _scoped[M: Model](caller: Caller, operation: str, model: type[M]) -> QuerySet[M]:
    action = ACTION[operation]
    require_permission(caller, action)
    return model._default_manager.filter(scope_q(caller, action, unit_field=None, owner_fields=()))


def _one[M: Model](caller: Caller, operation: str, model: type[M], pk: Any, field: str) -> M:
    authorize(caller, ACTION[operation])
    obj = model._default_manager.filter(pk=inputs.uid(pk, field=field)).first()
    if obj is None:
        raise NotFound()
    return obj


def _page[M: Model](rows: QuerySet[M], limit: Any, offset: Any) -> list[M]:
    for name, value, low, high in (("limit", limit, 1, MAX_LIMIT), ("offset", offset, 0, 2**31)):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            refuse(R9.INVALID, field=name)
    return list(rows[offset : offset + limit])


# ------------------------------------------------------------------------------------------- locations
def query_locations(caller: Caller) -> QuerySet[FgLocation]:
    return _scoped(caller, "listFgLocations", FgLocation).order_by("code", "pk")


def location_view(loc: FgLocation) -> dict[str, Any]:
    return {
        "location_id": loc.pk,
        "code": loc.code,
        "name_fa": loc.name_fa,
        "kind": loc.kind,
        "status": loc.status,
        "row_version": loc.row_version,
    }


def list_locations(caller: Caller, *, limit: int = 25, offset: int = 0) -> list[dict[str, Any]]:
    return [location_view(loc) for loc in _page(query_locations(caller), limit, offset)]


# ------------------------------------------------------------------------------------------- sales documents
def query_sales_documents(caller: Caller, *, serial_id: Any = None) -> QuerySet[DispatchSalesDocument]:
    rows = _scoped(caller, "listSalesDocuments", DispatchSalesDocument)
    if serial_id is not None:
        serial = inputs.uid(serial_id, field="serial_id")
        rows = rows.filter(
            Exists(DispatchSalesDocumentLine.objects.filter(sales_document=OuterRef("pk"), serial=serial))
        )
    return rows.order_by("-created_at", "pk")


def sales_document_views(docs: Iterable[DispatchSalesDocument]) -> list[dict[str, Any]]:
    given = list(docs)
    lines: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for dl in DispatchSalesDocumentLine.objects.filter(sales_document__in=given).order_by("line_no"):
        lines[dl.sales_document_id].append(
            {
                "document_line_id": dl.pk,
                "line_no": dl.line_no,
                "serial_id": dl.serial_id,
                "qty": dl.qty,
                "drawn_qty": dl.drawn_qty,
            }
        )
    alike = look_alikes(given)
    return [
        {
            "sales_document_id": d.pk,
            "source": d.source,
            "fiscal_year": d.fiscal_year,
            "document_no": d.document_no,
            "document_no_raw": d.document_no_raw,
            "similar_document_ids": list(alike.get(d.pk, {}))[:MAX_LOOK_ALIKES],
            "customer_id": d.customer_id,
            "state": d.state,
            "lines": lines[d.pk],
            "entered_by": d.entered_by_id,
            "matched_by": d.matched_by_id,
            "row_version": d.row_version,
        }
        for d in given
    ]


def list_sales_documents(
    caller: Caller, *, serial_id: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    return sales_document_views(_page(query_sales_documents(caller, serial_id=serial_id), limit, offset))


def get_sales_document(caller: Caller, sales_document_id: Any) -> dict[str, Any]:
    doc = _one(
        caller, "getSalesDocument", DispatchSalesDocument, sales_document_id, field="sales_document_id"
    )
    return sales_document_views([doc])[0]


# ------------------------------------------------------------------------------------------- shipments
def query_shipments(
    caller: Caller, *, serial_id: Any = None, customer_id: Any = None, state: Any = None
) -> QuerySet[DispatchShipment]:
    rows = _scoped(caller, "listShipments", DispatchShipment)
    if serial_id is not None:
        serial = inputs.uid(serial_id, field="serial_id")
        rows = rows.filter(
            Exists(DispatchShipmentLine.objects.filter(shipment=OuterRef("pk"), serial=serial))
        )
    if customer_id is not None:
        rows = rows.filter(customer=inputs.uid(customer_id, field="customer_id"))
    if state is not None:
        rows = rows.filter(state=inputs.choice(state, [s.value for s in ShipmentState], field="state"))
    return rows.order_by("-created_at", "pk")


def _delivery(shipments: list[DispatchShipment], *, named: bool) -> dict[uuid.UUID, dict[str, Any]]:
    """What stands under the valid proof."""
    rows = DispatchDeliveryProof.objects.filter(shipment__in=shipments, superseded_at=None)
    return {
        p.shipment_id: {
            "received_on": p.received_on,
            "document_revision_id": p.document_revision_id,
            "receiver_name_masked": p.receiver_name_masked if named else None,
            "corrected": p.correction_reason is not None,
        }
        for p in rows
    }


def shipment_views(shipments: Iterable[DispatchShipment], *, named: bool = False) -> list[dict[str, Any]]:
    """``picks`` are the goods that wait or left with the line, ``actual_grades`` their grades. The masked
    name of the receiver is personal data (C9-11): only :func:`get_shipment` gives it."""
    given = list(shipments)
    picks: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    grades: dict[uuid.UUID, dict[str, None]] = defaultdict(dict)
    for p in living_picks(given):
        picks[p.shipment_line_id].append(
            {"qc_release_id": p.qc_release_id, "location_id": p.location_id, "qty": p.qty}
        )
        grades[p.shipment_line_id][p.qc_release.grade.code] = None
    lines: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for sl in (
        DispatchShipmentLine.objects.filter(shipment__in=given)
        .select_related("serial", "document_line__sales_document")
        .order_by("line_no")
    ):
        dl = sl.document_line
        lines[sl.shipment_id].append(
            {
                "shipment_line_id": sl.pk,
                "line_no": sl.line_no,
                "serial_id": sl.serial_id,
                "serial_number": sl.serial.serial_number,
                "order_line_id": sl.order_line_id,
                "document_line_id": sl.document_line_id,
                # a matched document can be stopped later (DEC-148): the shipment has to show it
                "document_state": dl.sales_document.state if dl else None,
                "qty": sl.qty,
                "actual_grades": sorted(grades[sl.pk]),
                "received_qty": sl.received_qty,
                "refused_qty": sl.refused_qty,
                "lost_qty": sl.lost_qty,
                "picks": picks[sl.pk],
            }
        )
    delivery = _delivery(given, named=named)
    return [
        {
            "shipment_id": s.pk,
            "shipment_no": s.shipment_no,
            "customer_id": s.customer_id,
            "state": s.state,
            "planned_date": s.planned_date,
            "dispatched_at": s.dispatched_at,
            "dispatched_by": s.dispatched_by_id,
            "late_entry_reason": s.late_entry_reason,
            "delivery": delivery.get(s.pk),
            "lines": lines[s.pk],
            "row_version": s.row_version,
        }
        for s in given
    ]


def list_shipments(
    caller: Caller,
    *,
    serial_id: Any = None,
    customer_id: Any = None,
    state: Any = None,
    limit: int = 25,
    offset: int = 0,
) -> list[dict[str, Any]]:
    rows = query_shipments(caller, serial_id=serial_id, customer_id=customer_id, state=state)
    return shipment_views(_page(rows, limit, offset))


def get_shipment(caller: Caller, shipment_id: Any) -> dict[str, Any]:
    sh = _one(caller, "getShipment", DispatchShipment, shipment_id, field="shipment_id")
    everywhere = policy.RecordScope()  # a right for one org unit cannot record this delivery either
    recorders = (ACTION["confirmCustomerReceipt"], ACTION["correctCustomerReceipt"])
    named = any(policy.can(caller, action, everywhere) for action in recorders)
    return shipment_views([sh], named=named)[0]


# ------------------------------------------------------------------------------------------- commitments
def query_open_commitments(
    caller: Caller, *, serial_id: Any = None, customer_id: Any = None
) -> QuerySet[CustomerOrderLine]:
    """Confirmed order lines that are not done: the serial is not cancelled, and its delivery is not closed.
    The closing history says so before PHASE_02 stores it; after a changed quantity it is open again."""
    rows = _scoped(caller, "listOpenCommitments", CustomerOrderLine).filter(
        status=LineStatus.CONFIRMED, serial__isnull=False
    )
    if serial_id is not None:
        rows = rows.filter(serial=inputs.uid(serial_id, field="serial_id"))
    if customer_id is not None:
        rows = rows.filter(order__customer=inputs.uid(customer_id, field="customer_id"))
    last = DispatchSerialCloseout.objects.filter(serial=OuterRef("serial")).order_by("-seq")
    # the status counts only for a serial that was delivered before this history began
    history = DispatchSerialCloseout.objects.filter(serial=OuterRef("serial"))
    before = Q(serial__status__in=(SerialStatus.DELIVERED, SerialStatus.CLOSED)) & ~Exists(history)
    done = DispatchSerialCloseout.objects.filter(
        pk=Subquery(last.values("pk")[:1]), action=CloseoutAction.CLOSE, ordered_qty=OuterRef("quantity")
    )
    return (
        rows.exclude(serial__status=SerialStatus.CANCELLED)
        .exclude(Exists(done) | before)
        .select_related("order", "serial")
        .order_by("-created_at", "pk")
    )


def quantities_view(q: SerialQuantities) -> dict[str, int]:
    """DISCOVERY s.6.2. An order that was lowered below what has left owes nothing."""
    return {
        "ordered_qty": q.ordered,
        "in_transit_qty": q.in_transit,
        "delivered_qty": q.delivered,
        "net_shipped_qty": q.net_shipped,
        "outstanding_qty": max(q.outstanding, 0),
    }


def commitment_views(order_lines: Iterable[CustomerOrderLine]) -> list[dict[str, Any]]:
    """What is ordered, planned, gone and still owed, and what the store could give now."""
    rows = [(ln, ln.serial) for ln in order_lines if ln.serial is not None]
    ids = [serial.pk for _ln, serial in rows]
    plan, gone, store = planned(ids), deliveries(ids), shelves(ids)
    return [
        {
            "serial_id": serial.pk,
            "serial_number": serial.serial_number,
            "order_id": ln.order_id,
            "order_line_id": ln.pk,
            "customer_id": ln.order.customer_id,
            "required_grade": ln.order.required_quality_requirement,  # free text of the order (DEC-058)
            "requested_due_date": ln.requested_due_date or ln.order.requested_due_date,
            "ordered_qty": ln.quantity,
            "planned_qty": plan[serial.pk],
            "quantities": quantities_view(gone[serial.pk].quantities),
            "dispatchable_qty": store[serial.pk].qty,
        }
        for ln, serial in rows
    ]


def list_open_commitments(
    caller: Caller, *, serial_id: Any = None, customer_id: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    rows = query_open_commitments(caller, serial_id=serial_id, customer_id=customer_id)
    return commitment_views(_page(rows, limit, offset))


# ------------------------------------------------------------------------------------------- eligibility
def check_shipment_eligibility(caller: Caller, shipment_id: Any) -> dict[str, Any]:
    """Information only: pick and departure check again under their locks. A picked shipment is judged by its
    goods, an earlier plan by what the store could give now. A missing Rahkaran receipt only warns
    (DEC-107)."""
    sh = _one(caller, "checkShipmentEligibility", DispatchShipment, shipment_id, field="shipment_id")
    rows = DispatchShipmentLine.objects.filter(shipment=sh).order_by("line_no")
    lines = list(rows.values_list("pk", "serial_id"))
    found = judge([sh], planned([serial for _pk, serial in lines]))
    no_receipt = without_rahkaran_receipt(pk for used in found.releases.values() for pk in used)
    findings = [{"shipment_line_id": pk, "reason": why} for pk, _serial in lines for why in found.reasons[pk]]
    return {
        "shipment_id": sh.pk,
        "eligible": bool(lines) and not findings,
        "checked_at": db_now(),
        "findings": findings,
        "warnings": [
            {"shipment_line_id": pk, "warning": "RAHKARAN_RECEIPT_MISSING"}
            for pk, _serial in lines
            if found.releases.get(pk, set()) & no_receipt
        ],
        "not_checked": [],
    }
