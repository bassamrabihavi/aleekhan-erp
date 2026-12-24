"""GAP cases - shortages of one material for one serial (PHASE_06 / 06.3; page 19; WH-04, INV-06-07,
STATE_TRANSITIONS 9.6). DEC-098 (a) APPROVED (06.8, card 2026-12-24 04:35 UTC):

* ``raise_gap`` (``warehouse.gap.manage``): in the material's stock unit; for a separation line never more
  than
  its uncovered rest minus the open GAPs already raised for it (``GAP_EXCEEDS_SHORTAGE``: a shortage is never
  counted twice).
* ``refer_gap`` (``warehouse.gap.manage``): OPEN -> REFERRED_TO_SUPPLY. Supply may announce a delivery
  (SUPPLY_ANNOUNCED, supply module) - that **never** lowers or closes a GAP.
* ``allocate_receipt`` (``warehouse.gap.manage``): part of a warehouse RECEIPT entry (same material, not
  reversed) lowers ``qty_open`` (0052 trigger under the GAP / lot locks; REV-0611). Only a real receipt does.
* ``close_gap`` (``warehouse.gap.close``): only at ``qty_open = 0`` (``GAP_UNCONFIRMED_RECEIPT``); terminal -
  a
  GAP is never re-opened (a receipt allocated to a GAP is never reversed, ``RECEIPT_ALLOCATED_TO_GAP``).
* ``cancel_gap`` (``warehouse.gap.cancel``, matrix v6.2 = 0061: the warehouse manager only, DEC-098 (a)) with
  a mandatory reason (``reason6``: 3..500 characters).

There is no manual close beside the receipt path: ``qty_open`` falls only through ``allocate_receipt`` (DB
trigger ``ck_warehouse_gap_case_qty_open_by_receipt``), and ``close_gap`` refuses while ``qty_open > 0``.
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
    SeparationLine,
    StockLedgerEntry,
)
from .pure import ZERO, qty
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


def allocate_receipt(
    caller: Caller,
    gap_id: Any,
    *,
    receipt_entry_id: Any,
    qty_: Any,
    request_id: uuid.UUID | None = None,
) -> GapReceiptAllocation:
    authorize(caller, MANAGE)
    q = qty(qty_)
    with unit_of_work(caller.context(request_id)) as uow:
        g = lock(GapCase, uuid6(gap_id, field="gap_id"))
        if g.state not in OPEN_STATES:
            refuse(R6.GAP_ALREADY_CLOSED, field="state")
        e = StockLedgerEntry.objects.filter(pk=uuid6(receipt_entry_id, field="receipt_entry_id")).first()
        if e is None:
            raise NotFound()
        if e.kind != LedgerKind.RECEIPT or e.material_id != g.material_id or e.receipt_id is None:
            refuse(
                R6.GAP_UNCONFIRMED_RECEIPT,
                field="receipt_entry_id",
                detail="only a warehouse RECEIPT of the material",
            )
        lock(MaterialLot, e.lot_id)  # REV-0611: serialises with a reversal of this entry
        if StockLedgerEntry.objects.filter(reverses_entry_id=e.pk).exists():
            refuse(R6.ENTRY_ALREADY_REVERSED, field="receipt_entry_id")
        used = GapReceiptAllocation.objects.filter(receipt_entry=e).aggregate(s=Sum("qty"))["s"] or ZERO
        if q > g.qty_open or used + q > e.qty:
            refuse(R6.GAP_ALLOCATION_EXCEEDS, field="qty")
        if GapReceiptAllocation.objects.filter(gap_case=g, receipt_entry=e).exists():
            refuse(
                R6.STATE_NOT_ALLOWED,
                field="receipt_entry_id",
                detail="this receipt entry is already allocated",
            )
        with db_guard(field="receipt_entry_id"):
            a = GapReceiptAllocation.objects.create(
                gap_case=g, receipt_id=e.receipt_id, receipt_entry=e, qty=q, allocated_by_id=caller.user_id
            )
        g.refresh_from_db()
        record6(
            uow,
            resource=GAP_RES,
            verb="allocate_receipt",
            event="receipt_allocated",
            obj=g,
            payload=_payload(g),
        )
    return a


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
        record6(uow, resource=GAP_RES, verb="close", event="closed", obj=g, payload=_payload(g), reason=memo)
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
