"""GAP cases - shortages of one material for one serial (PHASE_06 / 06.3; page 19; WH-04, INV-06-07,
STATE_TRANSITIONS 9.6). DEC-098 (a) APPROVED (06.8, card 2026-12-24 04:35 UTC):

* ``raise_gap`` (``warehouse.gap.manage``): in the material's stock unit; for a separation line never more
  than
  its uncovered rest minus the open GAPs already raised for it (``GAP_EXCEEDS_SHORTAGE``: a shortage is never
  counted twice).
* ``refer_gap`` (``warehouse.gap.manage``): OPEN -> REFERRED_TO_SUPPLY. Supply may announce a delivery
  (SUPPLY_ANNOUNCED, supply module) - that **never** lowers or closes a GAP.
* ``allocate_receipt`` (``warehouse.receipt.post``: allocating is part of receiving, WHO / WHM; route
  ``allocateGapReceipt``, 06.8 GAP allocation): part of a posted warehouse RECEIPT entry (same material and
  unit, not reversed, DEC-096 (a) exact grade / owner match) lowers ``qty_open`` (0052 trigger under the GAP /
  lot locks; REV-0611). Only a real receipt does. At ``qty_open = 0`` the GAP **closes automatically** in the
  same transaction (audit + ``warehouse.gap_case.closed`` naming the receipt).
* ``close_gap`` (``warehouse.gap.close``): kept for the contract, now redundant - a GAP whose receipts cover
  it is already CLOSED (``GAP_ALREADY_CLOSED``), an open one has ``qty_open > 0``
  (``GAP_UNCONFIRMED_RECEIPT``). Terminal - a GAP is never re-opened (a receipt allocated to a GAP is never
  reversed, ``RECEIPT_ALLOCATED_TO_GAP``). The page-19 UI no longer offers it.
* ``cancel_gap`` (``warehouse.gap.cancel``, matrix v6.2 = 0061: the warehouse manager only, DEC-098 (a)) with
  a mandatory reason (``reason6``: 3..500 characters).

There is no manual close beside the receipt path: ``qty_open`` falls only through ``allocate_receipt`` (DB
trigger ``ck_warehouse_gap_case_qty_open_by_receipt``).
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Final

from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.material.models import MaterialItem
from platform_core.product_identity.models import Serial

from . import gates
from .machines import GAP
from .models import (
    GapCase,
    GapReceiptAllocation,
    GapState,
    LedgerKind,
    MaterialLot,
    MaterialReceipt,
    SeparationLine,
    StockLedgerEntry,
)
from .pure import ZERO, LineFacts, LotFacts, lot_match_refusal, qty
from .refusals import R6, refuse
from .separations import _covered
from .w6common import (
    authorize,
    check_version,
    db_guard,
    doc_number,
    edge6,
    lock,
    reason6,
    record6,
    text6,
    uuid6,
)

MANAGE: Final = "warehouse.gap.manage"
CLOSE: Final = "warehouse.gap.close"
CANCEL: Final = "warehouse.gap.cancel"  # DEC-098 (a): warehouse manager only (matrix v6.2)
ALLOCATE: Final = "warehouse.receipt.post"  # DEC-098 (a) 06.8 GAP allocation: allocating is part of receiving
GAP_RES: Final = "warehouse.gap_case"
OPEN_STATES: Final = (GapState.OPEN, GapState.REFERRED_TO_SUPPLY, GapState.SUPPLY_ANNOUNCED)


def _payload(g: GapCase) -> dict[str, Any]:
    return {
        "id": str(g.pk),
        "serial_id": str(g.serial_id),
        "material_id": str(g.material_id),
        "state": g.state,
    }


def raise_gap(
    caller: Caller,
    *,
    serial_id: Any,
    material_id: Any,
    qty_: Any,
    uom: Any,
    separation_line_id: Any = None,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> GapCase:
    authorize(caller, MANAGE)
    q = qty(qty_)
    text6(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        ser = Serial.objects.filter(pk=uuid6(serial_id, field="serial_id")).first()
        m = MaterialItem.objects.filter(pk=uuid6(material_id, field="material_id")).first()
        if ser is None or m is None:
            raise NotFound()
        if text6(uom, field="uom", max_len=16, required=True) != m.base_uom_id:
            refuse(R6.UOM_MISMATCH, field="uom", detail="a GAP counts in the material's stock unit")
        line = None
        if separation_line_id is not None:
            line = lock(SeparationLine, uuid6(separation_line_id, field="separation_line_id"))
            if line.material_id != m.pk:
                refuse(R6.LOT_MATERIAL_MISMATCH, field="separation_line_id")
            covered, _issued = _covered(line)
            raised = (
                GapCase.objects.filter(separation_line=line, state__in=OPEN_STATES).aggregate(
                    s=Sum("qty_open")
                )["s"]
                or ZERO
            )
            if q > line.required_qty - covered - raised:
                refuse(R6.GAP_EXCEEDS_SHORTAGE, field="qty")
        with db_guard(field="separation_line_id"):
            g = GapCase.objects.create(
                gap_no=doc_number("gap"),
                serial=ser,
                material=m,
                separation_line=line,
                qty_original=q,
                qty_open=q,
                uom_id=m.base_uom_id,
                raised_by_id=caller.user_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        g.refresh_from_db()
        record6(uow, resource=GAP_RES, verb="raise", event="raised", obj=g, payload=_payload(g))
    return g


def _step(caller: Caller, gap_id: Any, expected_version: int, perm: str) -> GapCase:
    authorize(caller, perm)
    g = lock(GapCase, uuid6(gap_id, field="gap_id"))
    check_version(g, expected_version)
    if g.state in (GapState.CLOSED, GapState.CANCELLED):
        refuse(R6.GAP_ALREADY_CLOSED, field="state")
    return g


def refer_gap(
    caller: Caller, gap_id: Any, *, expected_version: int, note: Any = "", request_id: uuid.UUID | None = None
) -> GapCase:
    authorize(caller, MANAGE)
    memo = text6(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        g = _step(caller, gap_id, expected_version, MANAGE)
        edge6(GAP, g.state, GapState.REFERRED_TO_SUPPLY, field="state")
        GapCase.objects.filter(pk=g.pk).update(
            state=GapState.REFERRED_TO_SUPPLY, updated_by_id=caller.user_id, updated_at=Now()
        )
        g.refresh_from_db()
        record6(
            uow, resource=GAP_RES, verb="refer", event="referred", obj=g, payload=_payload(g), reason=memo
        )
    return g


def _match_line(g: GapCase) -> LineFacts:
    """What a receipt allocated to ``g`` must match (DEC-096 (a) exact match): the GAP's material, the grade
    its separation requires (none for a GAP without a separation line) and the serial's customer (a
    customer-supplied lot only for that customer)."""
    ser = Serial.objects.get(pk=g.serial_id)
    grade = None
    if g.separation_line_id is not None:
        grade = (
            SeparationLine.objects.filter(pk=g.separation_line_id)
            .values_list("separation__required_grade_text", flat=True)
            .first()
        )
    return LineFacts(g.material_id, grade, ser.customer_id)


def _lot_facts(lt: MaterialLot) -> LotFacts:
    return LotFacts(
        lt.pk,
        lt.material_id,
        lt.quality_status,
        lt.grade_text,
        lt.expiry_date,
        lt.owner_kind,
        lt.owner_customer_id,
        lt.created_at,
        lt.lot_kind,
    )


def allocate_receipt(
    caller: Caller,
    gap_id: Any,
    *,
    receipt_entry_id: Any,
    qty_: Any,
    uom: Any = None,
    expected_version: int | None = None,
    request_id: uuid.UUID | None = None,
) -> GapReceiptAllocation:
    """DEC-098 (a): part of a posted warehouse RECEIPT entry lowers the GAP's ``qty_open``; at 0 the GAP
    closes in the same transaction (``closed_by`` = the allocator, ``closed_at``, close reason naming the
    receipt). ``warehouse.receipt.post`` (allocating is part of receiving: WHO / WHM). Never more than the
    GAP's open quantity or the entry's unallocated rest (``GAP_ALLOCATION_EXCEEDS``); same material
    (``LOT_MATERIAL_MISMATCH``) and unit (``UOM_MISMATCH``); the lot must match the GAP's demand exactly
    (DEC-096 (a): grade / owner, ``LOT_GRADE_INELIGIBLE`` / ``LOT_OWNER_INELIGIBLE``); a reversed entry is
    refused (``ENTRY_ALREADY_REVERSED``). One audit row + one outbox event per change, both naming the
    receipt."""
    authorize(caller, ALLOCATE)
    gates.require_operation("allocateGapReceipt")
    q = qty(qty_)
    with unit_of_work(caller.context(request_id)) as uow:
        g = lock(GapCase, uuid6(gap_id, field="gap_id"))
        if expected_version is not None:
            check_version(g, expected_version)
        if g.state not in OPEN_STATES:
            refuse(R6.GAP_ALREADY_CLOSED, field="state")
        if uom is not None and text6(uom, field="uom", max_len=16, required=True) != g.uom_id:
            refuse(R6.UOM_MISMATCH, field="uom", detail="an allocation counts in the GAP's unit")
        e = StockLedgerEntry.objects.filter(pk=uuid6(receipt_entry_id, field="receipt_entry_id")).first()
        if e is None:
            raise NotFound()
        if e.kind != LedgerKind.RECEIPT or e.receipt_id is None:
            refuse(
                R6.GAP_UNCONFIRMED_RECEIPT,
                field="receipt_entry_id",
                detail="only a posted warehouse RECEIPT entry lowers a GAP",
            )
        if e.material_id != g.material_id:
            refuse(R6.LOT_MATERIAL_MISMATCH, field="receipt_entry_id")
        if e.uom_id != g.uom_id:
            refuse(R6.UOM_MISMATCH, field="receipt_entry_id")
        lt = lock(MaterialLot, e.lot_id)  # REV-0611: serialises with a reversal of this entry
        if StockLedgerEntry.objects.filter(reverses_entry_id=e.pk).exists():
            refuse(R6.ENTRY_ALREADY_REVERSED, field="receipt_entry_id")
        why = lot_match_refusal(_lot_facts(lt), _match_line(g))
        if why is not None:
            refuse(why, field="receipt_entry_id")
        used = GapReceiptAllocation.objects.filter(receipt_entry=e).aggregate(s=Sum("qty"))["s"] or ZERO
        if q > g.qty_open or used + q > e.qty:
            refuse(R6.GAP_ALLOCATION_EXCEEDS, field="qty")
        if GapReceiptAllocation.objects.filter(gap_case=g, receipt_entry=e).exists():
            refuse(
                R6.STATE_NOT_ALLOWED,
                field="receipt_entry_id",
                detail="this receipt entry is already allocated to this GAP",
            )
        with db_guard(field="receipt_entry_id"):
            a = GapReceiptAllocation.objects.create(
                gap_case=g, receipt_id=e.receipt_id, receipt_entry=e, qty=q, allocated_by_id=caller.user_id
            )
        g.refresh_from_db()
        ref = {"receipt_id": str(e.receipt_id), "receipt_entry_id": str(e.pk)}
        record6(
            uow,
            resource=GAP_RES,
            verb="allocate_receipt",
            event="receipt_allocated",
            obj=g,
            payload={**_payload(g), **ref},
            after={**ref, "qty": str(q), "qty_open": str(g.qty_open)},
        )
        if g.qty_open == Decimal(0):  # DEC-098 (a): the receipts covered the whole shortage
            receipt_no = MaterialReceipt.objects.filter(pk=e.receipt_id).values_list("receipt_no", flat=True)
            memo = f"بسته شد با رسید انبار {receipt_no.first()}"[:500]
            edge6(GAP, g.state, GapState.CLOSED, field="state")
            GapCase.objects.filter(pk=g.pk).update(
                state=GapState.CLOSED,
                closed_by_id=caller.user_id,
                closed_at=Now(),
                close_reason=memo,
                updated_by_id=caller.user_id,
                updated_at=Now(),
            )
            g.refresh_from_db()
            record6(
                uow,
                resource=GAP_RES,
                verb="close",
                event="closed",
                obj=g,
                payload={**_payload(g), "receipt_id": str(e.receipt_id)},
                after={**ref, "closed_by": "receipt_allocation"},
                reason=memo,
            )
    return a


def receipt_candidates(g: GapCase, *, limit: int = 100) -> list[dict[str, Any]]:
    """The posted RECEIPT entries that may still lower ``g`` (read only, for the page-19 allocation dialog):
    same material and unit, not reversed, an unallocated rest > 0, not yet allocated to ``g``; newest first.
    ``refusal`` names why the allocation would be refused (DEC-096 (a) grade / owner), ``None`` if it may."""
    if g.state not in OPEN_STATES:
        return []
    line = _match_line(g)
    used = {
        r["receipt_entry_id"]: r["s"]
        for r in GapReceiptAllocation.objects.filter(receipt_entry__material_id=g.material_id)
        .values("receipt_entry_id")
        .annotate(s=Sum("qty"))
    }
    mine = set(GapReceiptAllocation.objects.filter(gap_case=g).values_list("receipt_entry_id", flat=True))
    reversed_ = StockLedgerEntry.objects.filter(reverses_entry_id__isnull=False).values("reverses_entry_id")
    rows = (
        StockLedgerEntry.objects.filter(
            kind=LedgerKind.RECEIPT, material_id=g.material_id, uom_id=g.uom_id, receipt_id__isnull=False
        )
        .exclude(pk__in=reversed_)
        .exclude(pk__in=mine)
        .select_related("lot", "receipt")
        .order_by("-occurred_at", "-id")
    )
    out: list[dict[str, Any]] = []
    for e in rows.iterator(chunk_size=200):
        rest = e.qty - (used.get(e.pk) or ZERO)
        if rest <= 0:
            continue
        out.append(
            {
                "entry": e,
                "allocated": used.get(e.pk) or ZERO,
                "unallocated": rest,
                "refusal": lot_match_refusal(_lot_facts(e.lot), line),
            }
        )
        if len(out) >= limit:
            break
    return out


def close_gap(
    caller: Caller, gap_id: Any, *, expected_version: int, note: Any = "", request_id: uuid.UUID | None = None
) -> GapCase:
    authorize(caller, CLOSE)
    gates.require_operation("closeGapCase")  # DEC-098 (N6-5) (a) APPROVED: closes only at qty_open = 0
    memo = text6(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        g = _step(caller, gap_id, expected_version, CLOSE)
        if g.qty_open > Decimal(0):
            refuse(
                R6.GAP_UNCONFIRMED_RECEIPT, field="qty_open", detail="a GAP closes only by warehouse receipts"
            )
        edge6(GAP, g.state, GapState.CLOSED, field="state")
        GapCase.objects.filter(pk=g.pk).update(
            state=GapState.CLOSED,
            closed_by_id=caller.user_id,
            closed_at=Now(),
            close_reason=memo,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        g.refresh_from_db()
        record6(
            uow,
            resource=GAP_RES,
            verb="close",
            event="closed",
            obj=g,
            payload={**_payload(g), "receipt_id": None},
            reason=memo,
        )
    return g


def cancel_gap(
    caller: Caller, gap_id: Any, *, expected_version: int, reason: Any, request_id: uuid.UUID | None = None
) -> GapCase:
    authorize(caller, CANCEL)
    gates.require_operation("cancelGapCase")  # DEC-098 (N6-5) (a) APPROVED: manager cancels with a reason
    why = reason6(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        g = _step(caller, gap_id, expected_version, CANCEL)
        edge6(GAP, g.state, GapState.CANCELLED, field="state")
        GapCase.objects.filter(pk=g.pk).update(
            state=GapState.CANCELLED,
            closed_by_id=caller.user_id,
            closed_at=Now(),
            close_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        g.refresh_from_db()
        record6(
            uow, resource=GAP_RES, verb="cancel", event="cancelled", obj=g, payload=_payload(g), reason=why
        )
    return g
