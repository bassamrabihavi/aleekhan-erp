"""Read-only order functions for callers outside the order pages (PHASE_11 / 11.3, D17, D17a).

Unlike ``orders.get_order`` they check the record scope themselves, never write (no ``representative_read``
audit row) and never load the name of the representative or a free text of the order. No write function
lives in this module.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.product_identity.models import ProductCode, Serial
from platform_core.product_identity.usecase import authorize

from .models import CustomerOrder, CustomerOrderLine

ORDER_READ: Final = "commercial.order.read"


def find_order(caller: Caller, order_no: str) -> uuid.UUID | None:
    """Exact order number -> id. ``None`` when it does not exist (missing rights raise as usual)."""
    authorize(caller, ORDER_READ)
    return CustomerOrder.objects.filter(order_no=order_no).values_list("pk", flat=True).first()


def read_order(caller: Caller, order_id: uuid.UUID, *, max_lines: int) -> dict[str, Any]:
    authorize(caller, ORDER_READ)
    o = (
        CustomerOrder.objects.only(
            "id",
            "order_no",
            "customer_id",
            "brand_id",
            "order_type_id",
            "order_date",
            "requested_due_date",
            "status",
            "row_version",
        )
        .filter(pk=order_id)
        .first()
    )
    if o is None:
        raise NotFound()
    lines = list(CustomerOrderLine.objects.filter(order=o).order_by("line_no")[: max_lines + 1])
    codes = dict(
        ProductCode.objects.filter(pk__in=[x.product_code_id for x in lines]).values_list("pk", "code")
    )
    serials = dict(
        Serial.objects.filter(pk__in=[x.serial_id for x in lines]).values_list("pk", "serial_number")
    )
    return {
        "id": o.pk,
        "row_version": o.row_version,
        "order_no": o.order_no,
        "customer_id": o.customer_id,
        "brand_id": o.brand_id,
        "order_type": o.order_type_id,
        "order_date": o.order_date,
        "requested_due_date": o.requested_due_date,
        "status": o.status,
        "lines": [
            {
                "line_no": x.line_no,
                "product_code": codes.get(x.product_code_id) if x.product_code_id else None,
                "quantity": x.quantity,
                "uom": x.uom_id,
                "requested_due_date": x.requested_due_date,
                "status": x.status,
                "serial_id": x.serial_id,
                "serial_number": serials.get(x.serial_id) if x.serial_id else None,
            }
            for x in lines[:max_lines]
        ],
        "truncated": len(lines) > max_lines,
    }
