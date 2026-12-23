"""Synthetic PHASE_09 builders (09.2 part A, work-ahead). Every value here is SYNTHETIC and labelled «محیط
آزمایشی — داده ساختگی»: no real customer, serial, sales document or location; numbers start with ``SYN``.

The builders write rows directly (use cases, permissions, audit and outbox are the 09.3 engine). Every step is
one UPDATE that names its person. :func:`seed_dispatch_core` runs the whole path once (also as the app role,
``ops/db/roles_check.sh``)."""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from typing import Any

from django.db import transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrderLine
from platform_core.dispatch.models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
)
from platform_core.dispatch.rules import DocumentKey
from platform_core.identity.models import User
from platform_core.product_identity.models import Customer

from . import phase05_factories as f5
from .phase01_factories import SYN, user

REASON = f"دلیل ساختگی {SYN}"
YEAR = "1300"  # synthetic year, never a real document


def _n() -> str:
    return secrets.token_hex(4)


def step(obj: Any, by: User | None, state: str, **cols: Any) -> Any:
    """One transition as a single UPDATE (``state`` or ``status`` column, ``updated_by`` = the actor)."""
    model = type(obj)
    col = "state" if any(f.name == "state" for f in model._meta.fields) else "status"
    model.objects.filter(pk=obj.pk).update(**{col: state, "updated_by": by, **cols})
    obj.refresh_from_db()
    return obj


def location(**over: Any) -> FgLocation:
    data: dict[str, Any] = {
        "code": f"SYN-FG-{_n()}",
        "name_fa": f"محل ساختگی {SYN}",
        "kind": "STORAGE",
        "created_by": user(),
    }
    data.update(over)
    return FgLocation.objects.create(**data)


def order_lines(n: int = 1) -> list[CustomerOrderLine]:
    """``n`` CONFIRMED lines of 10 with serials, all of one new customer."""
    lines, _style = f5.confirmed_lines(n)
    return list(CustomerOrderLine.objects.filter(pk__in=[ln.pk for ln in lines]).order_by("line_no"))


# ------------------------------------------------------------------------------------------- documents
def document(cust: Customer | None = None, *, by: User | None = None, **over: Any) -> DispatchSalesDocument:
    by = by or user()
    raw = f"syn-{_n()}"
    data: dict[str, Any] = {
        "source": "MANUAL",
        "fiscal_year": YEAR,
        "document_no": DocumentKey.of(YEAR, raw).document_no,
        "document_no_raw": raw,
        "entered_by": by,
        "created_by": by,
    }
    data.update(over)
    data["customer"] = cust or order_lines()[0].order.customer
    return DispatchSalesDocument.objects.create(**data)


def document_line(
    doc: DispatchSalesDocument, ln: CustomerOrderLine, qty: int = 10, no: int = 1, **over: Any
) -> DispatchSalesDocumentLine:
    data: dict[str, Any] = {
        "sales_document": doc,
        "line_no": no,
        "serial_id": ln.serial_id,
        "qty": qty,
        "created_by": doc.entered_by,
    }
    data.update(over)
    return DispatchSalesDocumentLine.objects.create(**data)


def document_for(
    ln: CustomerOrderLine, qty: int = 10, *, by: User | None = None
) -> DispatchSalesDocumentLine:
    """A document of one line; returns the line."""
    return document_line(document(ln.order.customer, by=by), ln, qty)


# ------------------------------------------------------------------------------------------- shipments
def shipment(cust: Customer, **over: Any) -> DispatchShipment:
    data: dict[str, Any] = {"shipment_no": f"SYN-SH-{_n()}", "customer": cust, "created_by": user()}
    data.update(over)
    return DispatchShipment.objects.create(**data)


def shipment_line(
    sh: DispatchShipment, ln: CustomerOrderLine, qty: int = 1, no: int = 1, **over: Any
) -> DispatchShipmentLine:
    data: dict[str, Any] = {
        "shipment": sh,
        "line_no": no,
        "serial_id": ln.serial_id,
        "order_line": ln,
        "qty": qty,
        "created_by": sh.created_by,
    }
    data.update(over)
    return DispatchShipmentLine.objects.create(**data)


def shipment_for(ln: CustomerOrderLine, qty: int = 1) -> DispatchShipment:
    """A DRAFT with one line."""
    sh = shipment(ln.order.customer)
    shipment_line(sh, ln, qty)
    return sh


def match(
    sh: DispatchShipment,
    docs: Sequence[DispatchSalesDocumentLine | None],
    by: User | None = None,
    **over: Any,
) -> DispatchShipment:
    """Name one document line per shipment line (in ``line_no`` order; None = none) and take the step."""
    by = by or user()
    with transaction.atomic():
        DispatchShipment.objects.select_for_update().get(pk=sh.pk)
        for sl, dl in zip(sh_lines(sh), docs, strict=True):
            DispatchShipmentLine.objects.filter(pk=sl.pk).update(document_line=dl, updated_by=by)
        cols: dict[str, Any] = {"document_matched_by": by, "document_matched_at": Now(), **over}
        return step(sh, by, "DOCUMENT_MATCHED", **cols)  # type: ignore[no-any-return]


def reopen(sh: DispatchShipment, by: User | None = None) -> DispatchShipment:
    return step(sh, by or user(), "DRAFT", reopen_reason=REASON)  # type: ignore[no-any-return]


def cancel(obj: Any, by: User | None = None) -> Any:
    """A shipment or a sales document."""
    return step(obj, by or user(), "CANCELLED", cancel_reason=REASON)


def sh_lines(sh: DispatchShipment) -> list[DispatchShipmentLine]:
    return list(DispatchShipmentLine.objects.filter(shipment=sh).order_by("line_no"))


def drawn(dl: DispatchSalesDocumentLine) -> int:
    return DispatchSalesDocumentLine.objects.get(pk=dl.pk).drawn_qty


def seed_dispatch_core() -> dict[str, int]:
    """The Gate shape of FG-01 on documents: one document of 10, shipments of 7 and 3. The 3 go back to DRAFT,
    the 7 are cancelled, then the unused document is cancelled. Returns counts only."""
    location()
    (ln,) = order_lines()
    dl = document_for(ln, 10)
    seven, three = shipment_for(ln, 7), shipment_for(ln, 3)
    match(seven, [dl])
    match(three, [dl])
    out = {"drawn_after_match": drawn(dl)}
    reopen(three)
    out["drawn_after_reopen"] = drawn(dl)
    cancel(seven)
    out["drawn_after_cancel"] = drawn(dl)
    DispatchShipmentLine.objects.filter(shipment=three).delete()
    cancel(three)
    cancel(dl.sales_document)
    return out
