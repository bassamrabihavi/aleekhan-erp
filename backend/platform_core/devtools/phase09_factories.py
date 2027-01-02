"""Synthetic PHASE_09 builders (09.2 parts A, B1 and B2, work-ahead). Every value here is SYNTHETIC and
labelled «محیط آزمایشی — داده ساختگی»: no real customer, serial, sales document or location;
numbers start with ``SYN``.

The builders write rows directly (use cases, permissions, audit and outbox are the 09.3 engine). Every step is
one UPDATE that names its person. :func:`seed_dispatch_core`, :func:`seed_fg_stock` and
:func:`seed_fg_delivery` run the whole path once (also as the app role, ``ops/db/roles_check.sh``);
:func:`seed_phase09` is all of it for the backup drill."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Sequence
from typing import Any
from zoneinfo import ZoneInfo

from django.db import connection, transaction
from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.dispatch.delivery_models import (
    DispatchDeliveryProof,
    DispatchPick,
    DispatchReturn,
    DispatchReturnOutcome,
    DispatchSerialCloseout,
)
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
from platform_core.product_identity.models import Customer, Serial
from platform_core.product_identity.serials import DELIVERY_STEPS
from platform_core.production import models as m
from platform_core.production import store
from platform_core.production.book import Outcome, SourceKind
from platform_core.production.p7common import lock_rows
from platform_core.quality.models import QualityGrade
from platform_core.quality.product_models import (
    QualityBlockedGoodsDisposition,
    QualityReleaseRecord,
    QualityReturnDispositionPart,
    QualityReturnNotice,
    QualityReturnNoticeRecord,
    QualityReturnReinspection,
)
from platform_core.quality.services.releases import release_facts

from . import phase05_factories as f5
from . import phase07_factories as f7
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
            still_open = FgReceiptDiscrepancy.objects.filter(qc_release=rec, state="OPEN", goods_return=None)
            if not still_open.exists():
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


def cancel_count(c: FgCount, by: User | None = None, **over: Any) -> FgCount:
    """By the person who started it, unless told otherwise."""
    by = by or c.created_by
    cols = {"cancelled_by": by, "cancelled_at": Now(), "cancel_reason": REASON, **over}
    return step(c, by, "CANCELLED", **cols)  # type: ignore[no-any-return]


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


# ----------------------------------------------------------------------------------------- delivery (part B2)
# The order inside each transaction is the one that the 09.3 engine must keep (notes section 28).
# Only the last statement asks for the checks of the commit; ``p8.notice`` would ask too early.
def shippable(goods: p8.Goods) -> p8.Goods:
    """The order is released to planning and Production has started: goods of its serial may leave."""
    CustomerOrder.objects.filter(pk=goods.line.order_id, status="CONFIRMED").update(
        status="RELEASED_TO_PLAN", released_by=user(), released_at=Now()
    )
    if Serial.objects.get(pk=goods.serial.pk).status == "ALLOCATED":
        op = m.BatchOperation.objects.filter(work_batch=goods.batch).order_by("pk")[0]
        m.ProductionActivity.objects.create(
            batch_operation=op, pass_kind="FIRST", started_at=Now(), created_by=user()
        )
        Serial.objects.filter(pk=goods.serial.pk).update(status="IN_PRODUCTION")
    return goods


def in_store(
    goods: p8.Goods, rec: QualityReleaseRecord, qty: int | None = None, **over: Any
) -> tuple[QualityReleaseRecord, FgLocation]:
    """Goods of a release that wait for a shipment, in a new place."""
    loc = over.pop("location", None) or location()
    receive(shippable(goods), rec, qty or rec.quantity, location=loc, **over)
    return rec, loc


def seed_shippable(
    grades: dict[str, QualityGrade], ordered: tuple[CustomerOrderLine, TechnicalPackage]
) -> dict[str, str]:
    """A serial in production whose goods wait in the store and never leave (``ops/db/roles_check.sh``)."""
    g = p8.Goods(grades=grades, ordered=ordered)
    in_store(g, g.released(10))
    order = CustomerOrder.objects.get(pk=g.line.order_id)
    return {"serial": Serial.objects.get(pk=g.serial.pk).status, "order": order.status}


def matched_shipment(ln: CustomerOrderLine, qty: int, dl: DispatchSalesDocumentLine) -> DispatchShipment:
    return match(shipment_for(ln, qty), [dl])


Pick = tuple[DispatchShipmentLine, QualityReleaseRecord, FgLocation, int]


def pick_row(sl: DispatchShipmentLine, rec: QualityReleaseRecord, loc: FgLocation, qty: int) -> DispatchPick:
    return DispatchPick.objects.create(
        shipment_line=sl, qc_release=rec, location=loc, qty=qty, created_by=user()
    )


def pick(sh: DispatchShipment, picks: Sequence[Pick], by: User | None = None) -> DispatchShipment:
    with transaction.atomic():
        for p in picks:
            pick_row(*p)
        step(sh, by or user(), "PICKED")
        p8.settle()
    return sh


def pick_all(sh: DispatchShipment, rec: QualityReleaseRecord, loc: FgLocation) -> DispatchShipment:
    """Every line from one place."""
    return pick(sh, [(sl, rec, loc, sl.qty) for sl in sh_lines(sh)])


def living_picks(sh: DispatchShipment) -> list[DispatchPick]:
    rows = DispatchPick.objects.filter(shipment_line__shipment=sh, freed_at=None)
    return list(rows.select_related("qc_release", "location", "shipment_line").order_by("qc_release", "pk"))


def dispatch_entry(p: DispatchPick, by: User, **over: Any) -> FgStockLedgerEntry:
    given = {"from_location": p.location, "shipment_line": p.shipment_line, "pick": p, **over}
    return entry("DISPATCH", p.qc_release, given.pop("qty", p.qty), recorded_by=by, **given)


def facts(serial: Serial) -> dict[str, Any]:
    """The quantities of DISCOVERY 6.2 as the database sees them."""
    with connection.cursor() as cur:
        cur.execute("SELECT * FROM public.phase09_serial_facts(%s)", [serial.pk])
        names = [c.name for c in cur.description]
        return dict(zip(names, cur.fetchone(), strict=True))


def closeout(serial: Serial, action: str, cause: str, by: User, **over: Any) -> DispatchSerialCloseout:
    f = facts(serial)
    last = DispatchSerialCloseout.objects.filter(serial=serial).order_by("-seq").first()
    data: dict[str, Any] = {
        "seq": last.seq + 1 if last else 1,
        "ordered_qty": f["ordered"],
        "in_transit_qty": f["in_transit"],
        "delivered_qty": f["delivered"],
        "open_returns": f["open_returns"],
        **over,
    }
    return DispatchSerialCloseout.objects.create(
        serial=serial, action=action, cause=cause, triggered_by=by, **data
    )


def follow(serial: Serial, cause: str, by: User) -> DispatchSerialCloseout | None:
    """CLOSE or REOPEN when the quantities ask for it (INV-09-07); the serial and its order follow (09.6)."""
    f = facts(serial)
    done = f["ever_shipped"] and f["ordered"] == f["in_transit"] + f["delivered"] and not f["open_returns"]
    last = DispatchSerialCloseout.objects.filter(serial=serial).order_by("-seq").first()
    row = None
    if done != bool(last and last.action == "CLOSE"):
        row = closeout(serial, "CLOSE" if done else "REOPEN", cause, by)
    if f["ever_shipped"]:
        follow_status(serial, by)
    return row


def follow_status(serial: Serial, by: User) -> None:
    """The steps of ``commercial.fulfilment.set_delivery_status`` as plain rows."""
    with connection.cursor() as cur:
        cur.execute("SELECT public.phase09_delivery_status(%s)", [serial.pk])
        target = cur.fetchone()[0]
    now = Serial.objects.get(pk=serial.pk).status
    for status in DELIVERY_STEPS.get((now, target), ()):
        Serial.objects.filter(pk=serial.pk).update(status=status)
    order = CustomerOrderLine.objects.select_related("order").get(serial=serial).order
    with connection.cursor() as cur:
        cur.execute("SELECT public.phase09_order_delivery(%s)", [order.pk])
        target = cur.fetchone()[0]
    if target not in (None, order.status) and order.status != "ON_HOLD":
        CustomerOrder.objects.filter(pk=order.pk).update(status=target, updated_by=by)


def depart(sh: DispatchShipment, by: User | None = None) -> DispatchShipment:
    """The step, one ledger entry per pick, the permit, the closeout."""
    by = by or user()
    with transaction.atomic():
        step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=Now())
        for p in living_picks(sh):
            dispatch_entry(p, by)
            if p.qc_release.deviation_permit_id:
                p8.permit_entry(p.qc_release, p.qty, shipment_line_id=p.shipment_line_id, booked_by=by)
        for serial in {sl.serial for sl in sh_lines(sh)}:
            follow(serial, "DISPATCHED", by)
        p8.settle()
    return sh


def shipped(
    goods: p8.Goods, rec: QualityReleaseRecord, loc: FgLocation, qty: int, dl: DispatchSalesDocumentLine
) -> DispatchShipment:
    """A shipment of one line, from DRAFT to the departure."""
    return depart(pick_all(matched_shipment(goods.line, qty, dl), rec, loc))


def proof(sh: DispatchShipment, by: User | None = None, **over: Any) -> DispatchDeliveryProof:
    """A new proof; the one before it is superseded."""
    by = by or user()
    DispatchDeliveryProof.objects.filter(shipment=sh, superseded_at=None).update(
        superseded_at=Now(), updated_by=by
    )
    left = sh.dispatched_at.astimezone(ZoneInfo("Asia/Tehran")).date() if sh.dispatched_at else None
    data: dict[str, Any] = {"received_on": left, **over}
    return DispatchDeliveryProof.objects.create(shipment=sh, created_by=by, **data)


def goods_return(origin: str, qty: int, by: User, **over: Any) -> DispatchReturn:
    """Only the row."""
    data: dict[str, Any] = {
        "return_no": f"SYN-RT-{_n()}",
        "origin": origin,
        "qty": qty,
        "reason": REASON,
        "authorized_by": by,
        "created_by": by,
    }
    data.update(over)
    if "serial" not in data:
        source = data.get("shipment_line") or data.get("receipt") or data["graded_release"]
        data["serial"] = source.serial
    return DispatchReturn.objects.create(**data)


def deliver(
    sh: DispatchShipment, received: int = 0, refused: int = 0, lost: int = 0, by: User | None = None
) -> DispatchReturn | None:
    """What the customer said of a shipment of one line (more pieces, on top of the earlier answers); refused
    pieces open their return at once."""
    by = by or user()
    (sl,) = sh_lines(sh)
    sh.refresh_from_db()
    back = None
    with transaction.atomic():
        DispatchShipment.objects.select_for_update().get(pk=sh.pk)
        proof(sh, by)
        DispatchShipmentLine.objects.filter(pk=sl.pk).update(
            received_qty=sl.received_qty + received,
            refused_qty=sl.refused_qty + refused,
            lost_qty=sl.lost_qty + lost,
            updated_by=by,
        )
        if refused:
            back = goods_return("REFUSED", refused, by, shipment_line=sl)
        if (refused or lost) and sh.state != "RETURN_PENDING":
            step(sh, by, "RETURN_PENDING")
        elif sl.received_qty + received == sl.qty and sh.state == "DISPATCHED":
            step(sh, by, "CUSTOMER_RECEIVED")
        follow(sl.serial, "GOODS_LOST" if lost and not refused else "GOODS_REFUSED", by)
        p8.settle()
    return back


def correct(
    sh: DispatchShipment, received: int = 0, refused: int = 0, lost: int = 0, by: User | None = None
) -> DispatchReturn | None:
    """New **totals** of a shipment of one line, also lower ones (N9-14): a proof with a reason, then the
    uncounted refusals are cancelled, the line, a new refusal, the state, the closeout. ``refused`` is without
    counted wrong departures."""
    by = by or user()
    (sl,) = sh_lines(sh)
    sh.refresh_from_db()
    back = None
    with transaction.atomic():
        proof(sh, by, correction_reason=REASON)
        of_line = DispatchReturn.objects.filter(shipment_line=sl)
        old = of_line.filter(origin="REFUSED").exclude(state="CANCELLED")
        wrong = of_line.filter(origin="DISPATCH_ENTRY_ERROR").aggregate(s=Sum("counted_qty"))["s"] or 0
        if refused != (old.aggregate(s=Sum("qty"))["s"] or 0):
            for r in old.filter(state="AUTHORIZED"):
                step(r, by, "CANCELLED", cancel_reason=REASON)
        refused_before = old.aggregate(s=Sum("qty"))["s"] or 0
        DispatchShipmentLine.objects.filter(pk=sl.pk).update(
            received_qty=received, refused_qty=refused + wrong, lost_qty=lost, updated_by=by
        )
        if refused > refused_before:
            back = goods_return("REFUSED", refused - refused_before, by, shipment_line=sl)
        if lost or of_line.exclude(state="CANCELLED").exists():
            state = "RETURN_PENDING"
        else:
            state = "CUSTOMER_RECEIVED" if received == sl.qty else "DISPATCHED"
        if sh.state != state:
            step(sh, by, state)
        f = facts(sl.serial)
        closes = f["ordered"] == f["in_transit"] + f["delivered"] and not f["open_returns"]
        follow(sl.serial, "RESULT_CORRECTED" if closes else "GOODS_LOST" if lost else "GOODS_REFUSED", by)
        p8.settle()
    return back


def reconcile(sh: DispatchShipment, by: User | None = None) -> DispatchShipment:
    return step(sh, by or user(), "RECONCILED")  # type: ignore[no-any-return]


def authorize(origin: str, sl: DispatchShipmentLine, qty: int, by: User | None = None) -> DispatchReturn:
    """AFTER_ACCEPTANCE or DISPATCH_ENTRY_ERROR."""
    by = by or user()
    sh = sl.shipment
    sh.refresh_from_db()
    with transaction.atomic():
        r = goods_return(origin, qty, by, shipment_line=sl)
        if sh.state in ("DISPATCHED", "CUSTOMER_RECEIVED"):
            step(sh, by, "RETURN_PENDING")
        follow(sl.serial, "RETURN_OPENED", by)
        p8.settle()
    return r


def noticed(
    r: DispatchReturn, records: Sequence[QualityReleaseRecord], by: User, **over: Any
) -> QualityReturnNotice:
    """QC learns that goods are back or out of the store."""
    data = {
        "return_id": r.pk,
        "serial": r.serial,
        "receipt_id": r.receipt_id,
        "received_quantity": r.qty,
        "unit_id": "PIECE",
        "created_by": by,
        **over,
    }
    n = QualityReturnNotice.objects.create(**data)
    for rec in records:
        QualityReturnNoticeRecord.objects.create(notice=n, release_record=rec)
    return n


def out_of_store(r: DispatchReturn, rec: QualityReleaseRecord, by: User) -> None:
    """RECEIPT_RETURN entries until the quantity is reached, in the order of the places."""
    left = r.qty
    for b in FgStockBalance.objects.filter(qc_release=rec).order_by("location_id"):
        qty = min(left, b.on_hand_qty - b.picked_qty)
        if qty:
            given = {"from_location": b.location, "goods_return": r, "receipt": r.receipt, "reason": REASON}
            entry("RECEIPT_RETURN", rec, qty, recorded_by=by, **given)
            left -= qty


def unreceived(goods: p8.Goods, receipt_id: uuid.UUID) -> None:
    """Production takes a receipt back; the return that the commit asks for follows in the same
    transaction."""
    lock_rows(goods.order.pk)
    posting, s = f7.posting(goods.order), store.Store(goods.order.pk)
    s.book.reverse_receipt(receipt_id, uuid.uuid4(), "synthetic")
    s.save(posting, store.Info())


def unreceived_alone(goods: p8.Goods, receipt_id: uuid.UUID) -> None:
    """TEST-ONLY: what ``ck_dispatch_return_follows_reversal`` refuses at the commit. The guards behind it
    must hold on their own."""
    rule = "TRIGGER trg_dispatch_return_follows_reversal"
    with transaction.atomic(), connection.cursor() as cur:
        p8.settle()
        cur.execute(f"ALTER TABLE public.production_fg_receipt DISABLE {rule}")
        goods.unreceive(receipt_id)
        cur.execute(f"ALTER TABLE public.production_fg_receipt ENABLE {rule}")


def send_receipt_back(goods: p8.Goods, receipt: FgReceipt, by: User | None = None) -> DispatchReturn:
    """A receipt recorded by mistake: Production takes it back first."""
    by = by or user()
    rec = receipt.qc_release
    with transaction.atomic():
        unreceived(goods, receipt.pk)
        r = goods_return("RECEIPT_ENTRY_ERROR", receipt.counted_qty, by, receipt=receipt)
        out_of_store(r, rec, by)
        noticed(r, [rec], by)
        opened = FgReceiptDiscrepancy.objects.filter(
            qc_release=rec, state="OPEN", counted_by=receipt.counted_by, goods_return=None
        ).first()
        if opened and receipt.final_count:
            resolve(opened, by, resolution="RECEIPT_RETURNED")
        p8.settle()
    return r


def send_grade_back(rec: QualityReleaseRecord, by: User | None = None) -> DispatchReturn:
    """Wrong grade: all goods of the held release that are in the store."""
    by = by or user()
    qty = FgStockBalance.objects.filter(qc_release=rec).aggregate(s=Sum("on_hand_qty"))["s"]
    with transaction.atomic():
        r = goods_return("GRADE_ERROR", qty, by, graded_release=rec)
        out_of_store(r, rec, by)
        noticed(r, [rec], by)
        p8.settle()
    return r


def releases_of(r: DispatchReturn) -> list[QualityReleaseRecord]:
    """The releases that the returned goods left with."""
    if r.receipt is not None:
        return [r.receipt.qc_release]
    if r.graded_release is not None:
        return [r.graded_release]
    used = FgStockLedgerEntry.objects.filter(kind="DISPATCH", shipment_line=r.shipment_line)
    return list(QualityReleaseRecord.objects.filter(pk__in=used.values("qc_release")).order_by("pk"))


def requested(
    r: DispatchReturn, n: QualityReturnNotice, qty: int, by: User, **over: Any
) -> QualityReturnReinspection:
    """``shipped_quantities`` stays the default of PHASE_08, every piece of each release, so the guards of
    0907 are proved on their own. The engine sends the true numbers."""
    given = {"shipment_line_id": r.shipment_line_id} if r.shipment_line_id else {}
    return p8.request(n, qty, r.origin, **{**given, "serial": r.serial, "created_by": by, **over})


def count_back(
    r: DispatchReturn, qty: int, place: FgLocation | None = None, by: User | None = None
) -> DispatchReturn:
    """The store counts what came back: into quarantine and to QC; nothing found closes the return."""
    by = by or user()
    place = place or location(kind="QUARANTINE")
    with transaction.atomic():
        if r.shipment_line_id:
            assert r.shipment_line is not None
            DispatchShipment.objects.select_for_update().get(pk=r.shipment_line.shipment_id)
        step(r, by, "RECEIVED_IN_QUARANTINE", counted_qty=qty, received_by=by, received_at=Now())
        n = QualityReturnNotice.objects.filter(return_id=r.pk).first()
        if qty:
            entry("RETURN_IN", None, qty, serial=r.serial, to_location=place, goods_return=r, recorded_by=by)
            n = n or noticed(r, releases_of(r), by, received_quantity=qty)
            requested(r, n, qty, by)
        else:
            if n:
                p8.end_notice(n, "COUNT_ZERO", by)
            step(r, by, "CLOSED")
        if r.origin == "GRADE_ERROR" and qty < r.qty and r.graded_release:
            short = {"goods_return": r, "released_qty": r.qty, "counted_qty": qty}
            discrepancy(r.graded_release, by, **short)
        follow(r.serial, "RETURN_CLOSED", by)
        p8.settle()
    return r


Decided = tuple[str, int, QualityReleaseRecord, str | None]


def reinspect(goods: p8.Goods, r: DispatchReturn, parts: Sequence[Decided]) -> DispatchReturn:
    """QC decides (outcome, quantity, release it left with, grade); then our step."""
    req = QualityReturnReinspection.objects.get(return_id=r.pk)
    insp = goods.inspected(req, r.counted_qty or 0)
    goods.decide_return(
        insp, [(o, q, rec, g, rec.deviation_permit if o == "RELEASED" else None) for o, q, rec, g in parts]
    )
    return step(r, user(), "REINSPECTED")  # type: ignore[no-any-return]


def to_production(goods: p8.Goods, r: DispatchReturn, kind: str, qty: int, booked: int | None = None) -> None:
    """Production takes the rework or scrap part over (``open_returned_goods_rework``)."""
    wrong = r.origin == "RECEIPT_ENTRY_ERROR"
    source = SourceKind.RECEIPT_REVERSED if wrong else SourceKind.CUSTOMER_RETURN
    key = f"syn-{uuid.uuid4()}"

    def act(b: Any) -> None:
        b.open_returned_goods(
            source,
            r.pk,
            0,
            Outcome(kind),
            returned_qty=r.counted_qty or 0,
            qty=booked or qty,
            key=key,
            source_receipt=r.receipt_id if wrong else None,
        )

    why = {"reason_code_id": f7.reason("SCRAP").pk} if kind == "SCRAP" else {}
    goods.book(act, opening_key=key, **why)


def outcome(r: DispatchReturn, kind: str, qty: int, by: User, **over: Any) -> DispatchReturnOutcome:
    """Only the row."""
    return DispatchReturnOutcome.objects.create(
        goods_return=r, disposition=kind, qty=qty, recorded_by=by, **over
    )


def outcome_entry(o: DispatchReturnOutcome, **over: Any) -> FgStockLedgerEntry:
    r = o.goods_return
    place = FgStockBalance.objects.get(goods_return=r).location
    given = {"serial": r.serial, "from_location": place, "to_location": o.to_location, **over}
    given = {"goods_return": r, "return_outcome": o, "recorded_by": o.recorded_by, **given}
    kind = given.pop("kind", f"RETURN_{o.disposition}")
    return entry(kind, o.new_qc_release, given.pop("qty", o.qty), **given)


def close_return(
    goods: p8.Goods, r: DispatchReturn, place: FgLocation | None = None, by: User | None = None
) -> list[DispatchReturnOutcome]:
    """Production first, then the outcomes, the step, the ledger and the closeout."""
    by = by or user()
    parts = QualityReturnDispositionPart.objects.filter(
        return_disposition__return_reinspection__return_id=r.pk
    ).order_by("part_no")
    rows: list[tuple[str, int, dict[str, Any]]] = []
    with transaction.atomic():
        for p in parts:
            given: dict[str, Any] = {"id": uuid.uuid4()}
            if p.outcome == "RELEASED":
                new = QualityReleaseRecord.objects.get(return_part=p)
                given |= {"new_qc_release": new, "to_location": place or location()}
                if r.origin == "RECEIPT_ENTRY_ERROR":
                    receive_again(goods, new, given["id"], p.quantity)
            else:
                to_production(goods, r, p.outcome, p.quantity)
            rows.append((p.outcome, p.quantity, given))
        out = [outcome(r, kind, qty, by, **given) for kind, qty, given in rows]
        step(r, by, "CLOSED")
        for o in out:
            outcome_entry(o)
        follow(r.serial, "RETURN_CLOSED", by)
        p8.settle()
    return out


def receive_again(goods: p8.Goods, new: QualityReleaseRecord, rid: uuid.UUID, qty: int) -> None:
    """Production books the good part of a wrong receipt again, under the id of the outcome."""

    def act(b: Any) -> None:
        at = store.Store(goods.order.pk).submissions.index(new.qc_submission_id)
        b.receive(rid, 0, at, new.disposition_id, new.pk, qty)

    goods.book(act)


def cancel_return(r: DispatchReturn, by: User | None = None) -> DispatchReturn:
    by = by or user()
    with transaction.atomic():
        step(r, by, "CANCELLED", cancel_reason=REASON)
        follow(r.serial, "RETURN_CANCELLED", by)
        p8.settle()
    return r


def issue_blocked(
    b: QualityBlockedGoodsDisposition, loc: FgLocation, qty: int, **over: Any
) -> FgStockLedgerEntry:
    """Blocked goods leave the storage (INV-09-12)."""
    kind = over.pop("kind", f"ISSUE_{b.kind}")
    return entry(kind, b.release_record, qty, **{"from_location": loc, "blocked_disposition": b, **over})


def seed_fg_delivery(
    grades: dict[str, QualityGrade] | None = None,
    ordered: tuple[CustomerOrderLine, TechnicalPackage] | None = None,
) -> dict[str, Any]:
    """The path of part B2 once. 10 ordered: 3 leave, then 7 = closed. Of the 3 one is refused, of the 7
    two come back after the customer had accepted them; what is good again leaves once more, the scrapped
    piece is made again."""
    g = p8.Goods(grades=grades, ordered=ordered)
    rec, loc = in_store(g, g.released(10))
    dl = document_for(g.line, 10)
    three = shipped(g, rec, loc, 3, dl)
    open_after_three = facts(g.serial)["ordered"] - facts(g.serial)["in_transit"]
    seven = shipped(g, rec, loc, 7, dl)
    refused = deliver(three, received=2, refused=1)
    assert refused is not None
    count_back(refused, 1)
    reinspect(g, refused, [("RELEASED", 1, rec, "A+")])
    (again,) = close_return(g, refused, loc)
    reconcile(three)
    deliver(seven, received=7)
    back = authorize("AFTER_ACCEPTANCE", sh_lines(seven)[0], 2)
    count_back(back, 2)
    reinspect(g, back, [("RELEASED", 1, rec, "A+"), ("SCRAP", 1, rec, None)])
    good, _scrap = close_return(g, back, loc)
    reconcile(seven)
    more = document_for(g.line, 3)
    for o in (again, good):
        assert o.new_qc_release is not None
        shipped(g, o.new_qc_release, loc, 1, more)
    made_again, place = in_store(g, g.released(1))
    shipped(g, made_again, place, 1, more)
    rows = DispatchSerialCloseout.objects.filter(serial=g.serial).order_by("seq")
    return {"open_after_three": open_after_three, "closeouts": [x.action for x in rows], **facts(g.serial)}


def seed_phase09(*, delivery: bool = True) -> dict[str, int]:
    """Rows for ``ops/backup/drill_seed.py`` (09.7): the documents, the stock path and, with ``delivery``, the
    whole delivery path of one serial plus a serial in the middle: 3 pieces at the customer, with the masked
    name of the receiver, and 2 picked that wait for the truck. Counts only."""
    seed_dispatch_core()
    seed_fg_stock()
    grades = {g.code: g for g in QualityGrade.objects.filter(applies_to="PRODUCT", status="APPROVED")}
    if delivery:
        seed_fg_delivery(grades)
        g = p8.Goods(grades=grades)
        rec, loc = in_store(g, g.released(10))
        dl = document_for(g.line, 10)
        sh = shipped(g, rec, loc, 3, dl)
        deliver(sh, received=3)
        with transaction.atomic():
            proof(sh, receiver_name_masked="S*** S***")
        pick_all(matched_shipment(g.line, 2, dl), rec, loc)
    return {
        "ledger_entries": FgStockLedgerEntry.objects.count(),
        "shipments": DispatchShipment.objects.count(),
        "proofs": DispatchDeliveryProof.objects.count(),
        "returns": DispatchReturn.objects.count(),
    }
