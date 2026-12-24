"""Synthetic PHASE_09 builders (09.2 parts A and B1, work-ahead). Every value here is SYNTHETIC and labelled
«محیط آزمایشی — داده ساختگی»: no real customer, serial, sales document or location;
numbers start with ``SYN``.

The builders write rows directly (use cases, permissions, audit and outbox are the 09.3 engine). Every step is
one UPDATE that names its person. :func:`seed_dispatch_core` and :func:`seed_fg_stock` run the whole path once
(also as the app role, ``ops/db/roles_check.sh``)."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Sequence
from typing import Any

from django.db import transaction
from django.db.models import Sum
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
from platform_core.dispatch.stock_models import (
    FgCount,
    FgCountLine,
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from platform_core.engineering.models import TechnicalPackage
from platform_core.identity.models import User
from platform_core.product_identity.models import Customer
from platform_core.quality.models import QualityGrade
from platform_core.quality.product_models import QualityReleaseRecord
from platform_core.quality.services.releases import release_facts

from . import phase05_factories as f5
from . import phase08_product_factories as p8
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


# ------------------------------------------------------------------------------------------- stock (part B1)
# A receipt needs a real QC release: the goods come from the PHASE_07 / 08 builders (``Goods``). The order of
# a receipt is the one that the 09.3 engine must keep: Production first, then ours, then the ledger entry.
def book_production(goods: p8.Goods, rec: QualityReleaseRecord, qty: int) -> uuid.UUID:
    """Production's receipt under the release; returns the receipt id. Inside the caller's transaction."""
    return goods.receive(rec, qty)


def receipt_row(rec: QualityReleaseRecord, rid: uuid.UUID, qty: int, **over: Any) -> FgReceipt:
    """Only ``fg_receipt``: without the rows around it, it does not survive a commit."""
    by = over.pop("by", None) or user()
    data: dict[str, Any] = {
        "id": rid,
        "receipt_no": f"SYN-FR-{_n()}",
        "qc_release": rec,
        "serial": rec.serial,
        "work_batch": rec.work_batch,
        "counted_qty": qty,
        "final_count": False,
        "counted_by": by,
        "created_by": by,
    }
    data.update(over)
    data["location"] = data.get("location") or location()
    return FgReceipt.objects.create(**data)


def entry(kind: str, rec: QualityReleaseRecord | None, qty: int, **over: Any) -> FgStockLedgerEntry:
    data: dict[str, Any] = {
        "transaction_id": uuid.uuid4(),
        "kind": kind,
        "qc_release": rec,
        "serial": rec.serial if rec else None,
        "qty": qty,
    }
    data.update(over)
    data.setdefault("recorded_by", user())
    return FgStockLedgerEntry.objects.create(**data)


def receipt_entry(r: FgReceipt, **over: Any) -> FgStockLedgerEntry:
    given = {"to_location": r.location, "receipt": r, "recorded_by": r.counted_by, **over}
    return entry("RECEIPT", r.qc_release, given.pop("qty", r.counted_qty), **given)


def discrepancy(rec: QualityReleaseRecord, by: User, **over: Any) -> FgReceiptDiscrepancy:
    counted = FgReceipt.objects.filter(qc_release=rec).aggregate(s=Sum("counted_qty"))["s"] or 0
    data: dict[str, Any] = {
        "qc_release": rec,
        "released_qty": rec.quantity - rec.closed_for_receipt_quantity,
        "counted_qty": counted,
        "counted_by": by,
        "created_by": by,
    }
    data.update(over)
    return FgReceiptDiscrepancy.objects.create(**data)


def receive(goods: p8.Goods, rec: QualityReleaseRecord, qty: int, **over: Any) -> FgReceipt:
    """The whole receipt; ``final_count=True`` with fewer pieces than released also opens the discrepancy."""
    with transaction.atomic():
        r = receipt_row(rec, book_production(goods, rec, qty), qty, **over)
        receipt_entry(r)
        if r.final_count and release_facts(rec.pk).receivable_quantity:  # type: ignore[union-attr]
            if not FgReceiptDiscrepancy.objects.filter(qc_release=rec, state="OPEN").exists():
                discrepancy(rec, r.counted_by)
        p8.settle()
    return r


def resolve(d: FgReceiptDiscrepancy, by: User | None = None, **over: Any) -> FgReceiptDiscrepancy:
    by = by or user()
    cols = {"resolution": "CONFIRMED_MISSING", "reason": REASON, "resolved_by": by, "resolved_at": Now()}
    return step(d, by, "RESOLVED", **{**cols, **over})  # type: ignore[no-any-return]


def move(rec: QualityReleaseRecord, qty: int, src: FgLocation, dst: FgLocation, **over: Any) -> Any:
    return entry("MOVE", rec, qty, **{"from_location": src, "to_location": dst, "reason": REASON, **over})


def count(loc: FgLocation, **over: Any) -> FgCount:
    data: dict[str, Any] = {"count_no": f"SYN-FC-{_n()}", "location": loc, "created_by": user()}
    data.update(over)
    return FgCount.objects.create(**data)


def count_line(c: FgCount, rec: QualityReleaseRecord, qty: int, **over: Any) -> FgCountLine:
    by = over.pop("by", None) or user()
    data: dict[str, Any] = {
        "count": c,
        "qc_release": rec,
        "serial": rec.serial,
        "counted_qty": qty,
        "counted_by": by,
        "created_by": by,
    }
    data.update(over)
    return FgCountLine.objects.create(**data)


def submit_count(c: FgCount, by: User | None = None) -> FgCount:
    by = by or user()
    return step(c, by, "SUBMITTED", submitted_by=by, submitted_at=Now())  # type: ignore[no-any-return]


def decide_count(c: FgCount, state: str = "APPROVED", by: User | None = None, **over: Any) -> FgCount:
    """Only the decision; :func:`approve_count` also posts."""
    by = by or user()
    cols = {"decided_by": by, "decided_at": Now(), "decision_reason": REASON, **over}
    return step(c, by, state, **cols)  # type: ignore[no-any-return]


def difference(ln: FgCountLine, **over: Any) -> FgStockLedgerEntry:
    """The entry of one counted difference."""
    c, diff = ln.count, ln.variance_qty or 0
    place = {"to_location": c.location} if diff > 0 else {"from_location": c.location}
    given = {**place, "count_line": ln, "reason": REASON, "recorded_by": c.decided_by, **over}
    kind = given.pop("kind", "COUNT_IN" if diff > 0 else "COUNT_OUT")
    return entry(kind, given.pop("qc_release", ln.qc_release), given.pop("qty", abs(diff)), **given)


def approve_count(c: FgCount, by: User | None = None) -> FgCount:
    with transaction.atomic():
        decide_count(c, by=by)
        for ln in FgCountLine.objects.filter(count=c).order_by("qc_release_id"):
            if ln.variance_qty:
                difference(ln)
        p8.settle()
    return c


def counted(loc: FgLocation, rec: QualityReleaseRecord, qty: int) -> FgCount:
    """A submitted count of one line."""
    c = count(loc)
    count_line(c, rec, qty)
    return submit_count(c)


def on_hand(rec: QualityReleaseRecord, loc: FgLocation) -> int:
    b = FgStockBalance.objects.filter(qc_release=rec, location=loc).first()
    return b.on_hand_qty if b else 0


def seed_fg_stock(
    grades: dict[str, QualityGrade] | None = None,
    ordered: tuple[CustomerOrderLine, TechnicalPackage] | None = None,
) -> dict[str, int]:
    """The path of part B1 once: 10 released, 6 and (final) 3 received with a discrepancy, 2 moved, a count
    that misses one piece, one that finds it again, the Rahkaran number, the emptied place retired."""
    g = p8.Goods(grades=grades, ordered=ordered)
    rec = g.released(10)
    a, b = location(), location()
    first = receive(g, rec, 6, location=a)
    receive(g, rec, 3, location=a, final_count=True)
    resolve(FgReceiptDiscrepancy.objects.get(qc_release=rec))
    move(rec, 2, a, b)
    approve_count(counted(a, rec, 6))
    missed = on_hand(rec, a)
    approve_count(counted(a, rec, 7))
    by = user()
    FgReceipt.objects.filter(pk=first.pk).update(
        erp_document_ref="SYN-1", erp_matched_by=by, erp_matched_at=Now(), updated_by=by
    )
    move(rec, 2, b, a)
    step(b, by, "RETIRED")
    return {"missed": missed, "a": on_hand(rec, a), "b": on_hand(rec, b)}
