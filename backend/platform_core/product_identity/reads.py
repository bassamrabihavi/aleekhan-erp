"""Read-only serial functions for callers outside the serial pages (PHASE_11 / 11.3, D17, D17a).

The same data and the same section rights as ``getSerial`` and ``getSerialTracking`` (REV-0242), without ids
of people or audit rows. No write function lives in this module.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from platform_core.authz.policy import Caller, RecordScope, can
from platform_core.engine.errors import NotFound

from .models import Serial
from .usecase import authorize

SERIAL_READ: Final = "identity.serial.read"
ORDER_READ: Final = "commercial.order.read"
CHANGE_READ: Final = "commercial.change.read"
# audit action -> kind, as ``TRACKING_KINDS`` of getSerialTracking (compared by a test)
TRACKING_KINDS: Final = {
    "commercial.order.create": "ORDER_DRAFTED",
    "commercial.order.validate": "ORDER_VALIDATED",
    "commercial.order.confirm": "ORDER_CONFIRMED",
    "identity.serial.allocate": "SERIAL_ALLOCATED",
    "commercial.order.release": "ORDER_RELEASED_TO_PLAN",
    "commercial.change_request.create": "CHANGE_REQUESTED",
    "commercial.change_request.decide": "CHANGE_DECIDED",
    "commercial.change_request.planning_approve": "CHANGE_DECIDED",
    "commercial.change_request.planning_reject": "CHANGE_DECIDED",
    "commercial.change_request.apply": "CHANGE_APPLIED",
    "commercial.order.cancel": "ORDER_CANCELLED",
    "identity.serial.cancel": "SERIAL_CANCELLED",
}


def find_serial(caller: Caller, serial_number: str) -> uuid.UUID | None:
    """Exact serial number -> id. A number that exists in two namespaces is ambiguous: ``None``."""
    authorize(caller, SERIAL_READ)
    found = list(Serial.objects.filter(serial_number=serial_number).values_list("pk", flat=True)[:2])
    return found[0] if len(found) == 1 else None


def _serial(serial_id: uuid.UUID) -> Serial:
    s = Serial.objects.select_related("product_code").filter(pk=serial_id).first()
    if s is None:
        raise NotFound()
    return s


def _view(s: Serial) -> dict[str, Any]:
    return {
        "serial_id": s.pk,
        "row_version": s.row_version,
        "serial_number": s.serial_number,
        "product_code": s.product_code.code if s.product_code else None,
        "status": s.status,
    }


def read_serial(caller: Caller, serial_id: uuid.UUID) -> dict[str, Any]:
    from platform_core.commercial.models import CustomerOrderLine

    authorize(caller, SERIAL_READ)
    s = _serial(serial_id)
    line_no = CustomerOrderLine.objects.filter(serial_id=s.pk).values_list("line_no", flat=True).first()
    return {**_view(s), "line_no": line_no, "customer_id": s.customer_id, "allocated_at": s.allocated_at}


def read_serial_tracking(caller: Caller, serial_id: uuid.UUID, *, max_rows: int) -> dict[str, Any]:
    """Order versions and order events need ``commercial.order.read``, change events
    ``commercial.change.read``."""
    from platform_core.commercial.models import CustomerOrderLine, CustomerOrderVersion, OrderChangeRequest
    from platform_core.models import AuditEvent

    authorize(caller, SERIAL_READ)
    s = _serial(serial_id)
    orders, changes = can(caller, ORDER_READ, RecordScope()), can(caller, CHANGE_READ, RecordScope())
    order_id = CustomerOrderLine.objects.filter(serial_id=s.pk).values_list("order_id", flat=True).first()
    ids = [str(s.pk)]
    versions: list[dict[str, Any]] = []
    if order_id is not None and orders:
        ids.append(str(order_id))
        rows = CustomerOrderVersion.objects.filter(order_id=order_id).order_by("-version")
        versions = [dict(v) for v in rows.values("version", "reason", "created_at")[: max_rows + 1]]
    if order_id is not None and changes:
        requests = OrderChangeRequest.objects.filter(order_id=order_id).values_list("pk", flat=True)
        ids += [str(x) for x in requests]
    events = list(
        AuditEvent.objects.filter(resource_id__in=ids, action__in=list(TRACKING_KINDS))
        .order_by("-occurred_at")
        .values("occurred_at", "action")[: max_rows + 1]
    )
    return {
        "serial": _view(s),
        "order_versions": versions[:max_rows],
        "events": [
            {"occurred_at": e["occurred_at"], "kind": TRACKING_KINDS[e["action"]]} for e in events[:max_rows]
        ],
        "truncated": len(versions) > max_rows or len(events) > max_rows,
    }
