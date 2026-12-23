"""Reads of dispatch, part A. Views carry the field names of the contract schemas. What only stock, QC or a
departure can answer is **left out and named in** ``not_available``: never a zero, an empty list or an OK.

``query_*`` gives the permitted, filtered, ordered records (09.4 puts its cursor on them), ``*_views`` the
views of a page. ``list_*`` is both with ``limit`` / ``offset``. A record outside the caller's scope is not in
a list and is 404 by id. Views have ids, never a name of a person or a customer."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from typing import Any, Final

from django.db.models import Exists, Model, OuterRef, QuerySet

from platform_core.authz.policy import Caller, require_permission, scope_q
from platform_core.commercial.models import CustomerOrderLine, LineStatus
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.models import SerialStatus
from platform_core.product_identity.usecase import authorize

from .. import inputs
from ..commands import PERMISSION
from ..models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
)
from ..refusals import R9, refuse
from ..rules import DispatchFacts, Refusal, ShipmentState, dispatch_refusals
from .documents import look_alikes
from .shipments import planned

MAX_LIMIT: Final = 100
MAX_LOOK_ALIKES: Final = 20  # contract: maxItems of similar_document_ids
# contract fields that part A cannot answer
SHIPMENT_LINE_NOT_AVAILABLE: Final = ("actual_grades", "picks", "received_qty", "refused_qty", "lost_qty")
COMMITMENT_NOT_AVAILABLE: Final = (
    "in_transit_qty",
    "delivered_qty",
    "net_shipped_qty",
    "outstanding_qty",
    "dispatchable_qty",
)
# conditions of a departure that nothing in the system can prove yet (INV-09-04, DEC-019)
ELIGIBILITY_NOT_CHECKED: Final = (
    "QC_RELEASE",
    "GRADE",
    "STOCK",
    "LOCATION",
    "NET_SHIPPED",
    "RAHKARAN_RECEIPT",
)
DONE_SERIALS: Final = (SerialStatus.CANCELLED, SerialStatus.DELIVERED, SerialStatus.CLOSED)


def _scoped[M: Model](caller: Caller, operation: str, model: type[M]) -> QuerySet[M]:
    action = PERMISSION[operation]
    require_permission(caller, action)
    return model._default_manager.filter(scope_q(caller, action, unit_field=None, owner_fields=()))


def _one[M: Model](caller: Caller, operation: str, model: type[M], pk: Any, field: str) -> M:
    authorize(caller, PERMISSION[operation])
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


def shipment_views(shipments: Iterable[DispatchShipment]) -> list[dict[str, Any]]:
    given = list(shipments)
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
                "not_available": list(SHIPMENT_LINE_NOT_AVAILABLE),
            }
        )
    return [
        {
            "shipment_id": s.pk,
            "shipment_no": s.shipment_no,
            "customer_id": s.customer_id,
            "state": s.state,
            "planned_date": s.planned_date,
            "dispatched_at": s.dispatched_at,
            "dispatched_by": s.dispatched_by_id,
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
    return shipment_views([_one(caller, "getShipment", DispatchShipment, shipment_id, field="shipment_id")])[
        0
    ]


# ------------------------------------------------------------------------------------------- commitments
def query_open_commitments(
    caller: Caller, *, serial_id: Any = None, customer_id: Any = None
) -> QuerySet[CustomerOrderLine]:
    """Confirmed order lines whose serial is not cancelled, delivered or closed."""
    rows = _scoped(caller, "listOpenCommitments", CustomerOrderLine).filter(
        status=LineStatus.CONFIRMED, serial__isnull=False
    )
    if serial_id is not None:
        rows = rows.filter(serial=inputs.uid(serial_id, field="serial_id"))
    if customer_id is not None:
        rows = rows.filter(order__customer=inputs.uid(customer_id, field="customer_id"))
    return (
        rows.exclude(serial__status__in=DONE_SERIALS)
        .select_related("order", "serial")
        .order_by("-created_at", "pk")
    )


def commitment_views(order_lines: Iterable[CustomerOrderLine]) -> list[dict[str, Any]]:
    """What is ordered and what is planned. What has left, and so what is still owed, waits for part B."""
    rows = [(ln, ln.serial) for ln in order_lines if ln.serial is not None]
    plan = planned([serial.pk for _ln, serial in rows])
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
            "not_available": list(COMMITMENT_NOT_AVAILABLE),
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
    """Information only. Part A never answers "eligible": ``not_checked`` names what cannot be proved yet, and
    the findings are only those that the order, the serial and the sales document show today."""
    sh = _one(caller, "checkShipmentEligibility", DispatchShipment, shipment_id, field="shipment_id")
    lines = list(
        DispatchShipmentLine.objects.filter(shipment=sh)
        .select_related("serial", "order_line__order", "document_line__sales_document")
        .order_by("line_no")
    )
    plan = planned([sl.serial_id for sl in lines])
    findings = []
    for sl in lines:
        dl = sl.document_line
        reasons = list(
            dispatch_refusals(
                DispatchFacts(
                    # these three are named in ``not_checked``; the values only keep them out of the findings
                    release_state="ACTIVE",
                    grade_eligible=True,
                    location_in_quarantine=False,
                    serial_status=sl.serial.status,
                    order_status=sl.order_line.order.status,
                    sales_document_state=dl.sales_document.state if dl else None,
                    sales_document_fits=dl is not None
                    and dl.serial_id == sl.serial_id
                    and dl.sales_document.customer_id == sh.customer_id,
                )
            )
        )
        if sl.order_line.status != LineStatus.CONFIRMED and Refusal.SERIAL_NOT_SHIPPABLE not in reasons:
            reasons.append(Refusal.SERIAL_NOT_SHIPPABLE)
        if sh.state != ShipmentState.CANCELLED and plan[sl.serial_id] > sl.order_line.quantity:
            reasons.append(Refusal.SHIP_EXCEEDS_ORDER)  # the order was lowered after the plan (C9-8)
        # order and serial can give the same reason
        findings += [{"shipment_line_id": sl.pk, "reason": r.value} for r in dict.fromkeys(reasons)]
    return {
        "shipment_id": sh.pk,
        "eligible": False,
        "checked_at": db_now(),
        "findings": findings,
        "warnings": [],
        "not_checked": list(ELIGIBILITY_NOT_CHECKED),
    }
