"""Reads of the delivery side, in the style of :mod:`.reads`: returns, the closeout of a serial, the summary
of the shipments. Ids and quantities only, never a person's name."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from typing import Any, Final

from django.db.models import QuerySet

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.models import Serial

from .. import inputs
from ..delivery_models import CloseoutAction, DispatchReturn, DispatchReturnOutcome, DispatchSerialCloseout
from ..models import DispatchShipment, DispatchShipmentLine
from ..refusals import R9
from ..rules import ShipmentState
from ..stock_models import FgReceiptDiscrepancy
from .closeout import deliveries
from .goods import PLANS, judge
from .reads import _one, _page, _scoped, quantities_view
from .returns import WAITING, decided

MAX_HISTORY: Final = 100  # contract: maxItems of ``history``
OF_QUALITY: Final = frozenset(
    {R9.QC_HOLD_ACTIVE.value, R9.QC_RELEASE_NOT_ACTIVE.value, R9.GRADE_NOT_ELIGIBLE.value}
)


# ------------------------------------------------------------------------------------------- returns
def query_returns(caller: Caller, *, serial_id: Any = None) -> QuerySet[DispatchReturn]:
    rows = _scoped(caller, "listReturns", DispatchReturn).select_related("serial")
    if serial_id is not None:
        rows = rows.filter(serial=inputs.uid(serial_id, field="serial_id"))
    return rows.order_by("-created_at", "pk")


def return_views(returns: Iterable[DispatchReturn]) -> list[dict[str, Any]]:
    """``decided_parts``: what QC decided and the store has not posted yet; the close repeats it exactly."""
    given = list(returns)
    posted: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for o in DispatchReturnOutcome.objects.filter(goods_return__in=given).order_by("recorded_at", "pk"):
        posted[o.goods_return_id].append(
            {
                "disposition": o.disposition,
                "qty": o.qty,
                "new_qc_release_id": o.new_qc_release_id,
                "to_location_id": o.to_location_id,
            }
        )
    parts = decided(r.pk for r in given if r.state in WAITING)
    return [
        {
            "return_id": r.pk,
            "return_no": r.return_no,
            "shipment_line_id": r.shipment_line_id,
            "receipt_id": r.receipt_id,
            "graded_release_id": r.graded_release_id,
            "serial_id": r.serial_id,
            "serial_number": r.serial.serial_number,
            "origin": r.origin,
            "qty": r.qty,
            "counted_qty": r.counted_qty,
            "reason": r.reason,
            "state": r.state,
            "authorized_by": r.authorized_by_id,
            "received_by": r.received_by_id,
            "decided_parts": [
                {"disposition": p.disposition, "qty": p.qty, "new_qc_release_id": p.release}
                for p in parts.get(r.pk, [])
            ],
            "outcomes": posted[r.pk],
            "row_version": r.row_version,
        }
        for r in given
    ]


def list_returns(
    caller: Caller, *, serial_id: Any = None, limit: int = 25, offset: int = 0
) -> list[dict[str, Any]]:
    return return_views(_page(query_returns(caller, serial_id=serial_id), limit, offset))


def get_return(caller: Caller, return_id: Any) -> dict[str, Any]:
    return return_views([_one(caller, "getReturn", DispatchReturn, return_id, field="return_id")])[0]


# ------------------------------------------------------------------------------------------- closeout
def get_serial_closeout(caller: Caller, serial_id: Any) -> dict[str, Any]:
    """The quantities as they are now and why the serial closed or opened, newest last. ``serial_status`` is
    what PHASE_02 stores; it follows the quantities in the same transaction (09.6)."""
    serial = _one(caller, "getSerialCloseout", Serial, serial_id, field="serial_id")
    found = deliveries([serial.pk]).get(serial.pk)
    if found is None:  # no order line, so nothing was ever promised
        raise NotFound()
    newest = DispatchSerialCloseout.objects.filter(serial=serial).order_by("-seq")[:MAX_HISTORY]
    missing = FgReceiptDiscrepancy.objects.filter(qc_release__serial=serial, state="OPEN")
    return {
        "serial_id": serial.pk,
        "serial_number": serial.serial_number,
        "serial_status": serial.status,
        "quantities": quantities_view(found.quantities),
        "open_returns": found.open_returns,
        "open_discrepancies": missing.count(),
        "history": [
            {
                "seq": x.seq,
                "action": x.action,
                "cause": x.cause,
                "net_shipped_qty": x.in_transit_qty + x.delivered_qty,
                "triggered_by": x.triggered_by_id,
                "recorded_at": x.recorded_at,
            }
            for x in reversed(newest)
        ],
        "row_version": serial.row_version,
    }


# ------------------------------------------------------------------------------------------- summary
def get_dispatch_summary(caller: Caller) -> dict[str, Any]:
    """Open: not departed and not cancelled. Complete: departed, and every serial in it is closed now;
    partial: departed, and something of a serial in it is still owed or comes back. Blocked by quality: open
    plans whose goods are held, not released or of a too low grade."""
    rows = _scoped(caller, "getDispatchSummary", DispatchShipment)
    open_ones = list(rows.filter(state__in=PLANS))
    departed = rows.exclude(state__in=[*PLANS, ShipmentState.CANCELLED])
    lines = DispatchShipmentLine.objects.filter(shipment__in=departed)
    serials: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for shipment, serial in lines.values_list("shipment_id", "serial_id"):
        serials[shipment].add(serial)
    last = (
        DispatchSerialCloseout.objects.filter(serial__in=lines.values("serial_id"))
        .order_by("serial_id", "-seq")
        .distinct("serial_id")
    )
    closed = {x.serial_id for x in last if x.action == CloseoutAction.CLOSE}
    complete = sum(of <= closed for of in serials.values())
    judged = judge(open_ones).reasons
    of_line = dict(
        DispatchShipmentLine.objects.filter(shipment__in=open_ones).values_list("pk", "shipment_id")
    )
    blocked = {of_line[line] for line, why in judged.items() if OF_QUALITY & set(why)}
    return {
        "open_shipments": len(open_ones),
        "complete_shipments": complete,
        "partial_shipments": len(serials) - complete,
        "quality_blocked_shipments": len(blocked),
        "as_of": db_now(),
    }
