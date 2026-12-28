"""Operational stock ledger postings (PHASE_06 / 06.3): locations, receipts, moves, returns, reversals,
cycle counts and the opening balance. INV-06-01 .. -04 / -14, WH-02, Gate (c) / (d).

Every posting is one unit of work: the entries of one command share a ``transaction_id`` and the caller's
``idempotency_key``; a replay with the same key returns the first result without a second entry (a different
payload under the same key -> ``IDEMPOTENCY_PAYLOAD_MISMATCH``). The engine pre-checks every entry against
the locked book (``pure.Book``: never negative, never uncovering a reservation) and the 0052 trigger
re-checks it underneath; a trigger refusal under a race becomes the same refusal reason (``db_guard``).

Gates (``gates.py``): receipt / return / reversal / opening / count approval answer 409 RULE_NOT_APPROVED
(DEC-015) until the employer approves the meaning of stock; DEC-017 additionally gates a receipt line in a
unit other than the lot's base unit (converted only with an APPROVED PHASE_04 factor). ``moveStock`` is not
gated (PHASE_06_DISCOVERY section 10: it changes no lot quantity; no location may go negative).

PROVISIONAL (report section 6): DEC-099 (a) every received lot starts in QUARANTINE with an
INCOMING_QUARANTINE hold applied by the poster; DEC-105 (a) a remnant return creates a REMNANT lot; DEC-095
(a)
opening = an APPROVED OPENING count; DEC-102 (a) count variances post only after approval by a person who
counted no line, and only while the counted stock is unchanged since submit (``COUNT_STALE``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from django.db.models import Q, Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.material.models import MaterialItem, MaterialStatus
from platform_core.material.units import Unit, approved_factors, find_factor

from . import gates, holds
from .machines import COUNT, LOCATION
from .models import (
    CycleCount,
    CycleCountKind,
    CycleCountLine,
    CycleCountStatus,
    LedgerKind,
    LocationKind,
    LocationStatus,
    LotBalance,
    LotKind,
    LotOwnerKind,
    LotQualityStatus,
    MaterialLot,
    MaterialReceipt,
    QualityHold,
    QualityHoldKind,
    SourceSnapshot,
    SourceSnapshotLine,
    SourceSnapshotStatus,
    StockLedgerEntry,
    WarehouseLocation,
)
from .pure import (
    ZERO,
    Balance,
    Book,
    Entry,
    SnapshotTotalLine,
    UnlottedExclusion,
    ceil6,
    qty,
    replacement_plan,
    text6,
    unlotted_totals,
)
from .refusals import R6, refuse
from .w6common import (
    authorize,
    check_version,
    db_guard,
    doc_number,
    edge6,
    idempotency_lock,
    lock,
    lock_materials,
    not_same,
    optional_text,
    reason6,
    record6,
    uuid6,
)
from .w6common import (
    text6 as text,
)

STOCK_READ: Final = "warehouse.stock.read"
LOCATION_MANAGE: Final = "warehouse.location.manage"
RECEIPT_POST: Final = "warehouse.receipt.post"
MOVE: Final = "warehouse.stock.move"
ISSUE_POST: Final = "warehouse.issue.post"
OPENING_POST: Final = "warehouse.opening.post"
COUNT_MANAGE: Final = "warehouse.count.manage"
COUNT_APPROVE: Final = "warehouse.count.approve"
LOC_RES: Final = "warehouse.location"
RCP_RES: Final = "warehouse.receipt"
TX_RES: Final = "warehouse.stock_transaction"
CNT_RES: Final = "warehouse.cycle_count"
_PARENT_KIND: Final = {
    LocationKind.ZONE: LocationKind.WAREHOUSE,
    LocationKind.RACK: LocationKind.ZONE,
    LocationKind.BIN: LocationKind.RACK,
}


# ------------------------------------------------------------------------------------------- book access
def book_for(lot_ids: Sequence[uuid.UUID]) -> Book:
    """The current balances of ``lot_ids`` (inside the unit of work: the chain lock serialises writers)."""
    book = Book()
    for b in LotBalance.objects.filter(lot_id__in=list(lot_ids)):
        book.balances[(b.lot_id, b.location_id)] = Balance(b.on_hand_qty, b.reserved_qty)
    return book


class Replayed(Exception):
    """Raised inside the unit of work when the idempotency key was already used: the transaction rolls back
    (nothing written, no audit) and the first result is returned."""

    def __init__(self, result: Any) -> None:
        super().__init__("replay")
        self.result = result


def guard_replay(
    scope: str, key: uuid.UUID | None, kinds: Sequence[str], expected: Mapping[str, Any]
) -> None:
    """``expected`` = the canonical request of ``scope`` (``*_doc``); compared field by field on a replay."""
    if key is None:
        return
    idempotency_lock(scope, key)
    again = _replay(scope, key, kinds, expected)
    if again is not None:
        raise Replayed(again)


def _active_location(location_id: Any, *, field: str) -> WarehouseLocation:
    loc = WarehouseLocation.objects.filter(pk=uuid6(location_id, field=field)).first()
    if loc is None:
        raise NotFound()
    if loc.status != LocationStatus.ACTIVE:
        refuse(R6.LOCATION_NOT_ACTIVE, field=field)
    return loc


def _material(material_id: Any, *, field: str = "material_id") -> MaterialItem:
    m = MaterialItem.objects.filter(pk=uuid6(material_id, field=field)).first()
    if m is None:
        raise NotFound()
    if m.status not in (MaterialStatus.ACTIVE, MaterialStatus.IMPORTED_UNVERIFIED):
        refuse(R6.STATE_NOT_ALLOWED, field=field, detail="a DISPUTED / RETIRED material takes no stock")
    return m


def _same_unit(given: Any, expected: str, *, field: str = "uom") -> None:
    if text(given, field=field, max_len=16, required=True) != expected:
        refuse(R6.UOM_MISMATCH, field=field, detail="the quantity is in the lot's unit")


@dataclass(frozen=True)
class PostingResult:
    transaction_id: uuid.UUID
    entries: list[StockLedgerEntry]
    lots: list[MaterialLot]
    replayed: bool = False


# ------------------------------------------------------------------------------------------- idempotency
# REV-0632 (06.3 R1): a replay compares the FULL canonical request of its scope, rebuilt from what the first
# request stored (receipt + lots + entries); any differing field under the same key -> 422
# IDEMPOTENCY_PAYLOAD_MISMATCH, nothing written. Quantities are compared in the stock unit (normalised
# decimal text), instants in UTC, ids as text.
REPLAY_SCOPES: Final = ("receipt", "move", "return", "reversal", "opening", "issue")


def canon(v: Any) -> Any:
    """Canonical text of one request value (None stays None)."""
    if v is None:
        return None
    if isinstance(v, Decimal):
        return text6(v)
    if isinstance(v, dt.datetime):
        return v.astimezone(dt.UTC).isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    return str(v)


def receipt_line_doc(
    *,
    material_id: Any,
    lot_no: Any,
    lot_kind: Any,
    qty_: Any,
    to_location_id: Any,
    expiry_date: Any,
    owner_kind: Any,
    owner_customer_id: Any,
    nominal_qty: Any,
    usable_qty: Any,
    physical_tag: Any,
    supply_order_line_id: Any,
) -> tuple[Any, ...]:
    return tuple(
        canon(v)
        for v in (
            material_id,
            lot_no,
            lot_kind,
            qty_,
            to_location_id,
            expiry_date,
            owner_kind,
            owner_customer_id,
            nominal_qty,
            usable_qty,
            physical_tag,
            supply_order_line_id,
        )
    )


def receipt_doc(
    received_at: Any, supply_order_id: Any, external_ref: Any, note: Any, lines: Sequence[tuple[Any, ...]]
) -> dict[str, Any]:
    return {
        "received_at": canon(received_at),
        "supply_order_id": canon(supply_order_id),
        "external_ref": canon(external_ref or None),
        "note": canon(note or ""),
        "lines": sorted(lines, key=repr),
    }


def move_doc(lot_id: Any, q: Any, frm: Any, to: Any, reason: Any) -> dict[str, Any]:
    return {
        "lot_id": canon(lot_id),
        "qty": canon(q),
        "from": canon(frm),
        "to": canon(to),
        "reason": canon(reason),
    }


def return_doc(
    lot_id: Any, serial_id: Any, q: Any, to: Any, as_remnant: bool, remnant_usable: Any, reason: Any
) -> dict[str, Any]:
    return {
        "lot_id": canon(lot_id),
        "serial_id": canon(serial_id),
        "qty": canon(q),
        "to": canon(to),
        "as_remnant": bool(as_remnant),
        "remnant_usable_qty": canon(remnant_usable) if as_remnant else None,
        "reason": canon(reason),
    }


def reversal_doc(entry_id: Any, reason: Any) -> dict[str, Any]:
    return {"entry_id": canon(entry_id), "reason": canon(reason)}


def opening_doc(
    method: Any, cycle_count_id: Any, reason: Any, source_snapshot_id: Any = None, location_id: Any = None
) -> dict[str, Any]:
    return {
        "method": canon(method),
        "cycle_count_id": canon(cycle_count_id),
        "reason": canon(reason),
        "source_snapshot_id": canon(source_snapshot_id),
        "location_id": canon(location_id),
    }


def issue_doc(separation_id: Any, items: Sequence[tuple[Any, Any]], note: Any) -> dict[str, Any]:
    return {
        "separation_id": canon(separation_id),
        "items": sorted((canon(r), canon(q)) for r, q in items),
        "note": canon(note or ""),
    }


def stored_doc(scope: str, entries: Sequence[StockLedgerEntry]) -> dict[str, Any]:
    """The canonical request of ``scope`` rebuilt from the entries (and lots / receipt) it stored."""
    e0 = entries[0]
    if scope == "receipt":
        if e0.receipt_id is None:  # pragma: no cover - a RECEIPT entry always names its receipt (0052)
            return {}
        rc = MaterialReceipt.objects.get(pk=e0.receipt_id)
        lots = {lt.pk: lt for lt in MaterialLot.objects.filter(pk__in=[e.lot_id for e in entries])}
        return receipt_doc(
            rc.received_at,
            rc.supply_order_id,
            rc.external_ref,
            rc.note,
            [
                receipt_line_doc(
                    material_id=e.material_id,
                    lot_no=lots[e.lot_id].lot_no,
                    lot_kind=lots[e.lot_id].lot_kind,
                    qty_=e.qty,
                    to_location_id=e.to_location_id,
                    expiry_date=lots[e.lot_id].expiry_date,
                    owner_kind=lots[e.lot_id].owner_kind,
                    owner_customer_id=lots[e.lot_id].owner_customer_id,
                    nominal_qty=lots[e.lot_id].nominal_qty,
                    usable_qty=lots[e.lot_id].usable_qty,
                    physical_tag=lots[e.lot_id].physical_tag,
                    supply_order_line_id=lots[e.lot_id].supply_order_line_id,
                )
                for e in entries
            ],
        )
    if scope == "move":
        return move_doc(e0.lot_id, e0.qty, e0.from_location_id, e0.to_location_id, e0.reason)
    if scope == "return":
        lt = MaterialLot.objects.get(pk=e0.lot_id)
        remnant = lt.lot_kind == LotKind.REMNANT
        return return_doc(
            lt.parent_lot_id if remnant else lt.pk,
            e0.serial_id,
            e0.qty,
            e0.to_location_id,
            remnant,
            lt.usable_qty if remnant else None,
            e0.reason,
        )
    if scope == "reversal":
        return reversal_doc(e0.reverses_entry_id, e0.reason)
    if scope == "opening":
        if e0.source_snapshot_id is not None:  # DEC-095 (c) SNAPSHOT_UNLOTTED
            return opening_doc("SNAPSHOT_UNLOTTED", None, e0.reason, e0.source_snapshot_id, e0.to_location_id)
        return opening_doc("PHYSICAL_COUNT", e0.cycle_count_id, e0.reason)
    if scope == "issue":
        return issue_doc(e0.separation_id, [(e.reservation_id, e.qty) for e in entries], e0.reason)
    raise ValueError(f"unknown replay scope {scope!r}")  # pragma: no cover - programming error


def _replay(
    scope: str, key: uuid.UUID | None, kinds: Sequence[str], expected: Mapping[str, Any]
) -> PostingResult | None:
    if key is None:
        return None
    entries = list(StockLedgerEntry.objects.filter(idempotency_key=key).order_by("recorded_at", "id"))
    if not entries:
        return None
    if any(e.kind not in kinds for e in entries) or stored_doc(scope, entries) != dict(expected):
        refuse(R6.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
    lots = list(MaterialLot.objects.filter(pk__in={e.lot_id for e in entries}).order_by("lot_no"))
    return PostingResult(entries[0].transaction_id, entries, lots, replayed=True)


def _post(
    uow: UnitOfWork,
    caller: Caller,
    book: Book,
    rows: Sequence[dict[str, Any]],
    *,
    tx: uuid.UUID,
    key: uuid.UUID | None,
    event: str,
    kind_code: str,
) -> list[StockLedgerEntry]:
    """Pre-check every entry on ``book`` (in order), insert it (trigger re-checks), one transaction event.
    Every ledger entry is written here: the per-material stock lock of its materials is taken first
    (``lock_materials``, REV-0641), so a DEC-095 (c) wave of the same material waits for it, or it for the
    wave."""
    lock_materials(r["material_id"] for r in rows)
    out: list[StockLedgerEntry] = []
    for raw in rows:
        r = dict(raw)
        at = r.pop("occurred_at", None) or db_now()
        e = Entry(r["lot_id"], r["qty"], r.get("from_location_id"), r.get("to_location_id"))
        reason = book.check(e)
        if reason is not None:
            refuse(reason, field="qty")
        book.post(e)
        with db_guard(field="qty"):
            out.append(
                StockLedgerEntry.objects.create(
                    transaction_id=tx, idempotency_key=key, recorded_by_id=caller.user_id, occurred_at=at, **r
                )
            )
    uow.audit(
        action=f"{TX_RES}.post",
        resource_type=TX_RES,
        resource_id=str(tx),
        resource_version=1,
        after={"kind": kind_code, "entry_count": len(out)},
    )
    uow.emit(
        event_type=f"{TX_RES}.{event}",
        aggregate_type=TX_RES,
        aggregate_id=str(tx),
        aggregate_version=1,
        payload={
            "id": str(tx),
            "kind": kind_code,
            "entry_count": len(out),
            "lot_count": len({e.lot_id for e in out}),
        },
    )
    return out


# ------------------------------------------------------------------------------------------- locations
def create_location(
    caller: Caller,
    *,
    code: Any,
    name_fa: Any,
    kind: Any,
    parent_id: Any = None,
    is_quarantine_area: bool = False,
    request_id: uuid.UUID | None = None,
) -> WarehouseLocation:
    authorize(caller, LOCATION_MANAGE)
    code_ = text(code, field="code", max_len=32, required=True).upper()
    name = text(name_fa, field="name_fa", max_len=200, required=True)
    if kind not in LocationKind.values:
        refuse(R6.INVALID, field="kind")
    with unit_of_work(caller.context(request_id)) as uow:
        parent = None
        if kind != LocationKind.WAREHOUSE:
            if parent_id is None:
                refuse(R6.REQUIRED, field="parent_id")
            parent = lock(WarehouseLocation, uuid6(parent_id, field="parent_id"))
            if parent.kind != _PARENT_KIND[LocationKind(kind)] or parent.status != LocationStatus.ACTIVE:
                refuse(
                    R6.INVALID,
                    field="parent_id",
                    detail="a location sits under an ACTIVE parent of the level above",
                )
        elif parent_id is not None:
            refuse(R6.INVALID, field="parent_id", detail="a WAREHOUSE is a root")
        if WarehouseLocation.objects.filter(code=code_).exists():
            refuse(R6.INVALID, field="code", detail="the location code is already used")
        with db_guard(field="code"):
            loc = WarehouseLocation.objects.create(
                code=code_,
                name_fa=name,
                kind=kind,
                parent=parent,
                is_quarantine_area=bool(is_quarantine_area),
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        loc.refresh_from_db()
        record6(
            uow,
            resource=LOC_RES,
            verb="create",
            event="created",
            obj=loc,
            payload={"id": str(loc.pk), "kind": loc.kind, "status": loc.status},
        )
    return loc


def retire_location(
    caller: Caller, location_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> WarehouseLocation:
    authorize(caller, LOCATION_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        loc = lock(WarehouseLocation, uuid6(location_id, field="location_id"))
        check_version(loc, expected_version)
        edge6(LOCATION, loc.status, LocationStatus.RETIRED)
        if LotBalance.objects.filter(location=loc, on_hand_qty__gt=0).exists():
            refuse(R6.LOCATION_NOT_EMPTY, field="location_id")
        if WarehouseLocation.objects.filter(parent=loc, status=LocationStatus.ACTIVE).exists():
            refuse(R6.LOCATION_NOT_EMPTY, field="location_id", detail="the location has ACTIVE children")
        WarehouseLocation.objects.filter(pk=loc.pk).update(
            status=LocationStatus.RETIRED, updated_by_id=caller.user_id, updated_at=Now()
        )
        loc.refresh_from_db()
        record6(
            uow,
            resource=LOC_RES,
            verb="retire",
            event="retired",
            obj=loc,
            payload={"id": str(loc.pk), "kind": loc.kind, "status": loc.status},
        )
    return loc


# ------------------------------------------------------------------------------------------- receipts
@dataclass(frozen=True)
class _ReceiptLine:
    material: MaterialItem
    lot_no: str
    lot_kind: str
    qty: Decimal  # in the material's base unit
    to_location: WarehouseLocation
    expiry_date: dt.date | None
    owner_kind: str
    owner_customer_id: uuid.UUID | None
    nominal_qty: Decimal | None
    usable_qty: Decimal | None
    physical_tag: str | None
    supply_order_line_id: uuid.UUID | None


def _to_base(q: Decimal, unit_code: str, m: MaterialItem, *, field: str) -> Decimal:
    """DEC-017: a line in another unit converts only with an APPROVED factor (gate first)."""
    base = m.base_uom_id
    if unit_code == base:
        return q
    gates.require_condition("unit_conversion_used", field=field)
    from platform_core.material.models import MaterialUom

    groups = dict(MaterialUom.objects.filter(code__in=[unit_code, base]).values_list("code", "unit_group"))
    if unit_code not in groups:
        refuse(R6.INVALID, field=field, detail="unknown unit")
    f = find_factor(
        Unit(unit_code, groups[unit_code]), Unit(base, groups[base]), approved_factors(m.pk), material_id=m.pk
    )
    if f is None:
        refuse(R6.UOM_CONVERSION_MISSING, field=field, detail="no APPROVED conversion to the stock unit")
    return ceil6(q * f.factor)


def _receipt_line(raw: Mapping[str, Any], i: int) -> _ReceiptLine:
    p = f"lines[{i}]"
    m = _material(raw.get("material_id"), field=f"{p}.material_id")
    lot_kind = raw.get("lot_kind")
    if lot_kind not in (LotKind.LOT, LotKind.ROLL):
        refuse(
            R6.INVALID, field=f"{p}.lot_kind", detail="a receipt creates LOT / ROLL lots (remnants by return)"
        )
    unit = text(raw.get("uom"), field=f"{p}.uom", max_len=16, required=True)
    q = _to_base(qty(raw.get("qty"), field=f"{p}.qty"), unit, m, field=f"{p}.uom")
    owner = raw.get("owner_kind", LotOwnerKind.COMPANY)
    if owner not in LotOwnerKind.values:
        refuse(R6.INVALID, field=f"{p}.owner_kind")
    customer = raw.get("owner_customer_id")
    if (owner == LotOwnerKind.CUSTOMER_SUPPLIED) != (customer is not None):
        refuse(
            R6.INVALID, field=f"{p}.owner_customer_id", detail="customer-supplied lots name their customer"
        )
    expiry = raw.get("expiry_date")
    if expiry is not None and not isinstance(expiry, dt.date):
        refuse(R6.INVALID, field=f"{p}.expiry_date")

    def opt(name: str) -> Decimal | None:
        v = raw.get(name)
        return (
            None
            if v is None
            else _to_base(qty(v, field=f"{p}.{name}", positive=False), unit, m, field=f"{p}.uom")
        )

    sol = raw.get("supply_order_line_id")
    return _ReceiptLine(
        material=m,
        lot_no=text(raw.get("lot_no"), field=f"{p}.lot_no", max_len=64, required=True),
        lot_kind=str(lot_kind),
        qty=q,
        to_location=_active_location(raw.get("to_location_id"), field=f"{p}.to_location_id"),
        expiry_date=expiry,
        owner_kind=str(owner),
        owner_customer_id=uuid6(customer, field=f"{p}.owner_customer_id") if customer is not None else None,
        nominal_qty=opt("nominal_qty"),
        usable_qty=opt("usable_qty"),
        physical_tag=optional_text(raw.get("physical_tag"), field=f"{p}.physical_tag", max_len=64),
        supply_order_line_id=uuid6(sol, field=f"{p}.supply_order_line_id") if sol is not None else None,
    )


def post_receipt(
    caller: Caller,
    *,
    received_at: dt.datetime,
    lines: Sequence[Mapping[str, Any]],
    supply_order_id: Any = None,
    external_ref: Any = None,
    note: Any = "",
    idempotency_key: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> tuple[MaterialReceipt, PostingResult]:
    """Gate (d): only ``warehouse.receipt.post`` (Warehouse roles) creates a receipt, its lots and RECEIPT
    entries; Supply gets 403 ``RECEIPT_NOT_BY_SUPPLY``."""
    authorize(caller, RECEIPT_POST, sod_reason=R6.RECEIPT_NOT_BY_SUPPLY)
    gates.require_operation("postMaterialReceipt")
    if not isinstance(received_at, dt.datetime) or received_at.tzinfo is None:
        refuse(R6.INVALID, field="received_at", detail="an instant with a time zone is required")
    if not lines or len(lines) > 200:
        refuse(R6.REQUIRED, field="lines")
    parsed = [_receipt_line(raw, i) for i, raw in enumerate(lines)]
    ref = optional_text(external_ref, field="external_ref", max_len=64)
    memo = text(note, field="note", max_len=500)
    expected = receipt_doc(
        received_at,
        uuid6(supply_order_id, field="supply_order_id") if supply_order_id else None,
        ref,
        memo,
        [
            receipt_line_doc(
                material_id=ln.material.pk,
                lot_no=ln.lot_no,
                lot_kind=ln.lot_kind,
                qty_=ln.qty,
                to_location_id=ln.to_location.pk,
                expiry_date=ln.expiry_date,
                owner_kind=ln.owner_kind,
                owner_customer_id=ln.owner_customer_id,
                nominal_qty=ln.nominal_qty,
                usable_qty=ln.usable_qty,
                physical_tag=ln.physical_tag,
                supply_order_line_id=ln.supply_order_line_id,
            )
            for ln in parsed
        ],
    )
    try:
        return _post_receipt(
            caller, parsed, received_at, supply_order_id, ref, memo, expected, idempotency_key, request_id
        )
    except Replayed as r:
        return MaterialReceipt.objects.get(pk=r.result.entries[0].receipt_id), r.result


def _post_receipt(
    caller: Caller,
    parsed: list[_ReceiptLine],
    received_at: dt.datetime,
    supply_order_id: Any,
    ref: str | None,
    memo: str,
    expected: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None,
) -> tuple[MaterialReceipt, PostingResult]:
    with unit_of_work(caller.context(request_id)) as uow:
        guard_replay("receipt", idempotency_key, ("RECEIPT",), expected)
        keys = {(ln.material.pk, ln.lot_no, ln.lot_kind) for ln in parsed}
        if len(keys) != len(parsed) or any(
            MaterialLot.objects.filter(material=m, lot_no=n, lot_kind=k).exists() for m, n, k in keys
        ):
            refuse(R6.INVALID, field="lines", detail="a lot number is used once per material and kind")
        with db_guard(field="supply_order_id"):
            rc = MaterialReceipt.objects.create(
                receipt_no=doc_number("receipt"),
                supply_order_id=uuid6(supply_order_id, field="supply_order_id") if supply_order_id else None,
                external_ref=ref,
                received_at=received_at,
                note=memo,
                posted_by_id=caller.user_id,
            )
        tx = uuid.uuid4()
        lots: list[MaterialLot] = []
        rows: list[dict[str, Any]] = []
        for ln in parsed:
            with db_guard(field="lines"):
                lt = MaterialLot.objects.create(
                    material=ln.material,
                    lot_no=ln.lot_no,
                    lot_kind=ln.lot_kind,
                    uom_id=ln.material.base_uom_id,
                    quality_status=LotQualityStatus.QUARANTINE,  # DEC-099 (a) PROVISIONAL
                    expiry_date=ln.expiry_date,
                    owner_kind=ln.owner_kind,
                    owner_customer_id=ln.owner_customer_id,
                    nominal_qty=ln.nominal_qty,
                    usable_qty=ln.usable_qty,
                    physical_tag=ln.physical_tag,
                    receipt=rc,
                    supply_order_line_id=ln.supply_order_line_id,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
            QualityHold.objects.create(
                lot=lt,
                kind=QualityHoldKind.INCOMING_QUARANTINE,
                reason="ورود مواد؛ در قرنطینه تا آزادسازی کنترل کیفیت",
                applied_by_id=caller.user_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            lots.append(lt)
            rows.append(
                {
                    "kind": LedgerKind.RECEIPT,
                    "material_id": ln.material.pk,
                    "lot_id": lt.pk,
                    "qty": ln.qty,
                    "uom_id": ln.material.base_uom_id,
                    "to_location_id": ln.to_location.pk,
                    "receipt_id": rc.pk,
                    "external_ref": ref,
                    "occurred_at": received_at,
                }
            )
        entries = _post(
            uow, caller, Book(), rows, tx=tx, key=idempotency_key, event="received", kind_code="RECEIPT"
        )
        uow.audit(
            action=f"{RCP_RES}.post",
            resource_type=RCP_RES,
            resource_id=str(rc.pk),
            resource_version=1,
            after={"line_count": len(parsed), "quality_status": LotQualityStatus.QUARANTINE},
        )
        uow.emit(
            event_type=f"{RCP_RES}.posted",
            aggregate_type=RCP_RES,
            aggregate_id=str(rc.pk),
            aggregate_version=1,
            payload={"id": str(rc.pk), "receipt_no": rc.receipt_no, "transaction_id": str(tx)},
        )
    return rc, PostingResult(tx, entries, lots)


# ------------------------------------------------------------------------------------------- move
def move_stock(
    caller: Caller,
    *,
    lot_id: Any,
    qty_: Any,
    uom: Any,
    from_location_id: Any,
    to_location_id: Any,
    reason: Any,
    idempotency_key: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> PostingResult:
    """A move never makes a location negative and never takes reserved stock (not gated: no lot quantity
    changes, PHASE_06_DISCOVERY section 10)."""
    authorize(caller, MOVE)
    q = qty(qty_)
    why = reason6(reason)
    try:
        return _move(
            caller, lot_id, q, uom, from_location_id, to_location_id, why, idempotency_key, request_id
        )
    except Replayed as r:
        return r.result  # type: ignore[no-any-return]


def _move(
    caller: Caller,
    lot_id: Any,
    q: Decimal,
    uom: Any,
    from_location_id: Any,
    to_location_id: Any,
    why: str,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None,
) -> PostingResult:
    with unit_of_work(caller.context(request_id)) as uow:
        lt = MaterialLot.objects.filter(pk=uuid6(lot_id, field="lot_id")).first()
        if lt is None:
            raise NotFound()
        _same_unit(uom, lt.uom_id)
        frm = uuid6(from_location_id, field="from_location_id")
        to = _active_location(to_location_id, field="to_location_id")
        if frm == to.pk:
            refuse(R6.INVALID, field="to_location_id", detail="a move changes the location")
        guard_replay("move", idempotency_key, ("MOVE",), move_doc(lt.pk, q, frm, to.pk, why))
        tx = uuid.uuid4()
        row = {
            "kind": LedgerKind.MOVE,
            "material_id": lt.material_id,
            "lot_id": lt.pk,
            "qty": q,
            "uom_id": lt.uom_id,
            "from_location_id": frm,
            "to_location_id": to.pk,
            "reason": why,
        }
        entries = _post(
            uow, caller, book_for([lt.pk]), [row], tx=tx, key=idempotency_key, event="moved", kind_code="MOVE"
        )
    return PostingResult(tx, entries, [lt])


# ------------------------------------------------------------------------------------------- return
def _issued_to(serial_id: uuid.UUID, lot: MaterialLot) -> Decimal:
    family = Q(lot_id=lot.pk) | Q(lot__parent_lot_id=lot.pk)
    issued = (
        StockLedgerEntry.objects.filter(kind=LedgerKind.ISSUE, serial_id=serial_id, lot_id=lot.pk).aggregate(
            s=Sum("qty")
        )["s"]
        or ZERO
    )
    returned = (
        StockLedgerEntry.objects.filter(family, kind=LedgerKind.RETURN, serial_id=serial_id).aggregate(
            s=Sum("qty")
        )["s"]
        or ZERO
    )
    return issued - returned


def post_return(
    caller: Caller,
    *,
    lot_id: Any,
    serial_id: Any,
    qty_: Any,
    uom: Any,
    to_location_id: Any,
    as_remnant: bool,
    reason: Any,
    remnant_usable_qty: Any = None,
    idempotency_key: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> PostingResult:
    """A return from production never exceeds what was issued from the lot to the serial minus what came
    back (``RETURN_EXCEEDS_ISSUE``). DEC-105 (a): ``as_remnant`` books it into a new REMNANT lot."""
    authorize(caller, ISSUE_POST)
    gates.require_operation("postMaterialReturn")
    q = qty(qty_)
    why = reason6(reason)
    ser = uuid6(serial_id, field="serial_id")
    try:
        with unit_of_work(caller.context(request_id)) as uow:
            lid = uuid6(lot_id, field="lot_id")
            # REV-0641: material lock before the lot lock (one order); an unknown lot is a 404 below
            lock_materials(MaterialLot.objects.filter(pk=lid).values_list("material_id", flat=True))
            lt = lock(MaterialLot, lid)
            if lt.lot_kind == LotKind.REMNANT:
                refuse(R6.INVALID, field="lot_id", detail="return against the issued (parent) lot")
            _same_unit(uom, lt.uom_id)
            to = _active_location(to_location_id, field="to_location_id")
            usable = (
                None
                if not as_remnant or remnant_usable_qty is None
                else qty(remnant_usable_qty, field="remnant_usable_qty")
            )
            guard_replay(
                "return",
                idempotency_key,
                ("RETURN",),
                return_doc(lt.pk, ser, q, to.pk, bool(as_remnant), usable, why),
            )
            if q > _issued_to(ser, lt):
                refuse(R6.RETURN_EXCEEDS_ISSUE, field="qty")
            target = lt
            if as_remnant:
                released = lt.quality_status == LotQualityStatus.RELEASED
                target = MaterialLot.objects.create(
                    material_id=lt.material_id,
                    lot_no=f"{lt.lot_no[:50]}-R{uuid.uuid4().hex[:6].upper()}",
                    lot_kind=LotKind.REMNANT,
                    parent_lot=lt,
                    uom_id=lt.uom_id,
                    quality_status=LotQualityStatus.RELEASED if released else LotQualityStatus.QUARANTINE,
                    grade_text=lt.grade_text,
                    expiry_date=lt.expiry_date,
                    owner_kind=lt.owner_kind,
                    owner_customer_id=lt.owner_customer_id,
                    usable_qty=usable,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
                if not released:
                    QualityHold.objects.create(
                        lot=target,
                        kind=QualityHoldKind.INCOMING_QUARANTINE,
                        reason="باقیمانده از لات غیرآزاد؛ تا آزادسازی کنترل کیفیت",
                        applied_by_id=caller.user_id,
                        created_by_id=caller.user_id,
                        updated_by_id=caller.user_id,
                    )
            tx = uuid.uuid4()
            row = {
                "kind": LedgerKind.RETURN,
                "material_id": lt.material_id,
                "lot_id": target.pk,
                "qty": q,
                "uom_id": lt.uom_id,
                "to_location_id": to.pk,
                "serial_id": ser,
                "reason": why,
            }
            entries = _post(
                uow, caller, Book(), [row], tx=tx, key=idempotency_key, event="returned", kind_code="RETURN"
            )
        return PostingResult(tx, entries, [target])
    except Replayed as r:
        return r.result  # type: ignore[no-any-return]


# ------------------------------------------------------------------------------------------- reversal
_REVERSAL_PERMISSION: Final = {
    LedgerKind.RECEIPT: RECEIPT_POST,
    LedgerKind.MOVE: MOVE,
    LedgerKind.RETURN: ISSUE_POST,
    LedgerKind.OPENING: OPENING_POST,
    LedgerKind.COUNT_ADJUSTMENT_IN: COUNT_APPROVE,
    LedgerKind.COUNT_ADJUSTMENT_OUT: COUNT_APPROVE,
    LedgerKind.REMNANT_SPLIT: ISSUE_POST,
}


def reverse_entry(
    caller: Caller,
    entry_id: Any,
    *,
    reason: Any,
    idempotency_key: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> PostingResult:
    """A wrong entry is corrected by its mirror (never edited). ISSUE -> RETURN instead; a REVERSAL is final;
    a RECEIPT allocated to a GAP is never reversed (REV-0611, DEC-098: no re-open)."""
    eid = uuid6(entry_id, field="entry_id")
    orig = StockLedgerEntry.objects.filter(pk=eid).first()
    if orig is None:
        raise NotFound()
    perm = _REVERSAL_PERMISSION.get(LedgerKind(orig.kind))
    if perm is None:
        authorize(caller, ISSUE_POST)
        refuse(
            R6.STATE_NOT_ALLOWED,
            field="entry_id",
            detail="an ISSUE is corrected by a RETURN, a REVERSAL is final",
        )
    authorize(caller, perm)
    gates.require_operation("reverseEntry")
    why = reason6(reason)
    try:
        with unit_of_work(caller.context(request_id)) as uow:
            guard_replay("reversal", idempotency_key, ("REVERSAL",), reversal_doc(eid, why))
            lock_materials([orig.material_id])  # REV-0641: material lock before the lot lock (one order)
            lock(MaterialLot, orig.lot_id)  # REV-0611: same lot lock as the GAP allocation guard
            if StockLedgerEntry.objects.filter(reverses_entry_id=eid).exists():
                refuse(R6.ENTRY_ALREADY_REVERSED, field="entry_id")
            from .models import GapReceiptAllocation

            if (
                orig.kind == LedgerKind.RECEIPT
                and GapReceiptAllocation.objects.filter(receipt_entry_id=eid).exists()
            ):
                refuse(R6.RECEIPT_ALLOCATED_TO_GAP, field="entry_id")
            tx = uuid.uuid4()
            row = {
                "kind": LedgerKind.REVERSAL,
                "material_id": orig.material_id,
                "lot_id": orig.lot_id,
                "qty": orig.qty,
                "uom_id": orig.uom_id,
                "from_location_id": orig.to_location_id,
                "to_location_id": orig.from_location_id,
                "reverses_entry_id": orig.pk,
                "serial_id": orig.serial_id,
                "reason": why,
            }
            entries = _post(
                uow,
                caller,
                book_for([orig.lot_id]),
                [row],
                tx=tx,
                key=idempotency_key,
                event="reversed",
                kind_code="REVERSAL",
            )
            lt = MaterialLot.objects.get(pk=orig.lot_id)
        return PostingResult(tx, entries, [lt])
    except Replayed as r:
        return r.result  # type: ignore[no-any-return]


# ------------------------------------------------------------------------------------------- counts


def _count_payload(c: CycleCount) -> dict[str, Any]:
    return {"id": str(c.pk), "kind": c.kind, "status": c.status}


def start_count(
    caller: Caller,
    *,
    kind: Any,
    scope_location_id: Any = None,
    scope_material_ids: Sequence[Any] = (),
    blind: bool = True,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> CycleCount:
    authorize(caller, COUNT_MANAGE)
    if kind not in CycleCountKind.values:
        refuse(R6.INVALID, field="kind")
    text(note, field="note", max_len=500)
    mats = sorted({str(uuid6(m, field="scope_material_ids")) for m in scope_material_ids})
    with unit_of_work(caller.context(request_id)) as uow:
        loc = (
            _active_location(scope_location_id, field="scope_location_id").pk
            if scope_location_id is not None
            else None
        )
        c = CycleCount.objects.create(
            count_no=doc_number("count"),
            kind=kind,
            blind=bool(blind),
            scope_location_id=loc,
            scope_material_ids=mats,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        c.refresh_from_db()
        record6(uow, resource=CNT_RES, verb="start", event="started", obj=c, payload=_count_payload(c))
    return c


def register_count_lot(
    caller: Caller,
    count_id: Any,
    *,
    material_id: Any,
    lot_no: Any,
    lot_kind: Any,
    expiry_date: dt.date | None = None,
    owner_kind: str = LotOwnerKind.COMPANY,
    owner_customer_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> MaterialLot:
    """DEC-095 (a): a roll found by the OPENING count becomes a lot (QUARANTINE + hold, DEC-099 (a)); its
    quantity comes only from the approved count (``post_opening_balance``)."""
    authorize(caller, COUNT_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(CycleCount, uuid6(count_id, field="count_id"))
        if c.kind != CycleCountKind.OPENING or c.status != CycleCountStatus.OPEN:
            refuse(
                R6.STATE_NOT_ALLOWED,
                field="count_id",
                detail="lots are registered during an OPEN OPENING count",
            )
        m = _material(material_id)
        if lot_kind not in (LotKind.LOT, LotKind.ROLL):
            refuse(R6.INVALID, field="lot_kind")
        no = text(lot_no, field="lot_no", max_len=64, required=True)
        if MaterialLot.objects.filter(material=m, lot_no=no, lot_kind=lot_kind).exists():
            refuse(R6.INVALID, field="lot_no", detail="a lot number is used once per material and kind")
        if (owner_kind == LotOwnerKind.CUSTOMER_SUPPLIED) != (owner_customer_id is not None):
            refuse(R6.INVALID, field="owner_customer_id")
        lt = MaterialLot.objects.create(
            material=m,
            lot_no=no,
            lot_kind=lot_kind,
            uom_id=m.base_uom_id,
            quality_status=LotQualityStatus.QUARANTINE,
            expiry_date=expiry_date,
            owner_kind=owner_kind,
            owner_customer_id=uuid6(owner_customer_id, field="owner_customer_id")
            if owner_customer_id
            else None,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        QualityHold.objects.create(
            lot=lt,
            kind=QualityHoldKind.INCOMING_QUARANTINE,
            reason="لات شمارش افتتاحیه؛ در قرنطینه تا آزادسازی کنترل کیفیت",
            applied_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        record6(
            uow,
            resource=CNT_RES,
            verb="register_lot",
            event="lot_registered",
            obj=c,
            payload=_count_payload(c),
        )
    return lt


def record_count_line(
    caller: Caller,
    count_id: Any,
    *,
    material_id: Any,
    location_id: Any,
    counted_qty: Any,
    uom: Any,
    lot_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> CycleCountLine:
    """Records (or re-records while OPEN) the counted quantity; the expected figure is not read here
    (blind)."""
    authorize(caller, COUNT_MANAGE)
    q = qty(counted_qty, field="counted_qty", positive=False)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(CycleCount, uuid6(count_id, field="count_id"))
        if c.status != CycleCountStatus.OPEN:
            refuse(
                R6.STATE_NOT_ALLOWED, field="count_id", detail="lines are recorded while the count is OPEN"
            )
        m = _material(material_id)
        _same_unit(uom, m.base_uom_id)
        loc = _active_location(location_id, field="location_id")
        if c.scope_location_id is not None and loc.pk != c.scope_location_id:
            refuse(R6.INVALID, field="location_id", detail="outside the count's scope")
        if c.scope_material_ids and str(m.pk) not in c.scope_material_ids:
            refuse(R6.INVALID, field="material_id", detail="outside the count's scope")
        lot = uuid6(lot_id, field="lot_id") if lot_id is not None else None
        if lot is not None and not MaterialLot.objects.filter(pk=lot, material=m).exists():
            refuse(R6.LOT_MATERIAL_MISMATCH, field="lot_id")
        if lot is not None and MaterialLot.objects.filter(pk=lot, lot_kind=LotKind.UNLOTTED).exists():
            # DEC-095 (c): the unlotted opening is replaced by counting the rolls, never counted itself
            refuse(R6.INVALID, field="lot_id", detail="the unlotted lot is not counted; count its rolls")
        existing = CycleCountLine.objects.filter(cycle_count=c, material=m, lot_id=lot, location=loc).first()
        if existing is None:
            ln = CycleCountLine.objects.create(
                cycle_count=c,
                material=m,
                lot_id=lot,
                location=loc,
                uom_id=m.base_uom_id,
                counted_qty=q,
                counted_by_id=caller.user_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        else:
            CycleCountLine.objects.filter(pk=existing.pk).update(
                counted_qty=q, counted_by_id=caller.user_id, counted_at=Now(), updated_by_id=caller.user_id
            )
            ln = CycleCountLine.objects.get(pk=existing.pk)
        record6(
            uow, resource=CNT_RES, verb="record_line", event="line_recorded", obj=c, payload=_count_payload(c)
        )
    return ln


def _system_qty(ln: CycleCountLine) -> Decimal:
    qs = LotBalance.objects.filter(location_id=ln.location_id)
    qs = qs.filter(lot_id=ln.lot_id) if ln.lot_id else qs.filter(lot__material_id=ln.material_id)
    return qs.aggregate(s=Sum("on_hand_qty"))["s"] or ZERO


def _is_group_wave(c: CycleCount) -> bool:
    """DEC-095 (c): an OPENING count naming its material group and no single place."""
    return c.kind == CycleCountKind.OPENING and bool(c.scope_material_ids) and c.scope_location_id is None


def _group(c: CycleCount) -> list[uuid.UUID]:
    return sorted({uuid.UUID(str(m)) for m in c.scope_material_ids}, key=str)


def _group_entry_mark(group: Sequence[uuid.UUID]) -> int:
    """The number of ledger entries of ``group`` (append-only ledger: it only grows, with every posting)."""
    return StockLedgerEntry.objects.filter(material_id__in=list(group)).count()


def submit_count(
    caller: Caller, count_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> CycleCount:
    """Freezes the system figure of every line (expected / variance) and submits. A material-group OPENING
    count (DEC-095 (c) wave) also stores its group's ledger entry mark (``scope_entry_mark``, REV-0641)."""
    authorize(caller, COUNT_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(CycleCount, uuid6(count_id, field="count_id"))
        check_version(c, expected_version)
        edge6(COUNT, c.status, CycleCountStatus.SUBMITTED)
        lines = list(CycleCountLine.objects.select_for_update().filter(cycle_count=c))
        if not lines:
            refuse(R6.COUNT_EMPTY, field="lines")
        mark = None
        if _is_group_wave(c):  # REV-0641: the wave's snapshot point, under the group's stock lock
            group = _group(c)
            lock_materials(group)
            mark = _group_entry_mark(group)
        for ln in lines:
            exp = _system_qty(ln)
            CycleCountLine.objects.filter(pk=ln.pk).update(
                expected_qty=exp, variance_qty=ln.counted_qty - exp, updated_by_id=caller.user_id
            )
        CycleCount.objects.filter(pk=c.pk).update(
            status=CycleCountStatus.SUBMITTED,
            submitted_at=Now(),
            scope_entry_mark=mark,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        c.refresh_from_db()
        record6(uow, resource=CNT_RES, verb="submit", event="submitted", obj=c, payload=_count_payload(c))
    return c


def _decide_count(caller: Caller, c: CycleCount) -> None:
    if c.status != CycleCountStatus.SUBMITTED:
        refuse(R6.COUNT_NOT_SUBMITTED, field="status")
    not_same(caller, c.created_by_id, R6.APPROVER_IS_MAKER, field="count")
    if CycleCountLine.objects.filter(cycle_count=c, counted_by_id=caller.user_id).exists():
        refuse(R6.COUNT_APPROVER_IS_COUNTER, field="count")


def approve_count(
    caller: Caller,
    count_id: Any,
    *,
    expected_version: int,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> tuple[CycleCount, PostingResult | None]:
    """DEC-102 (a): variances become COUNT_ADJUSTMENT entries only by this approval (never automatic). An
    OPENING count posts nothing here (``post_opening_balance``). A released lot that got more is put on hold
    until a new inspection (REV-1351, PROVISIONAL by DEC-068; ``holds.hold_raised_lots``)."""
    authorize(caller, COUNT_APPROVE)
    gates.require_operation("approveCountAdjustment")
    memo = text(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(CycleCount, uuid6(count_id, field="count_id"))
        check_version(c, expected_version)
        _decide_count(caller, c)
        lines = list(CycleCountLine.objects.filter(cycle_count=c).order_by("id"))
        rows: list[dict[str, Any]] = []
        if c.kind != CycleCountKind.OPENING:
            for ln in lines:
                if ln.expected_qty is None or ln.variance_qty is None:
                    refuse(R6.COUNT_NOT_SUBMITTED, field="lines")
                if _system_qty(ln) != ln.expected_qty:
                    refuse(R6.COUNT_STALE, field="lines", detail="stock changed since submit; count again")
                if ln.variance_qty == 0:
                    continue
                if ln.lot_id is None:
                    refuse(R6.INVALID, field="lines", detail="a line with a difference names its lot")
                v = ln.variance_qty
                rows.append(
                    {
                        "kind": LedgerKind.COUNT_ADJUSTMENT_IN if v > 0 else LedgerKind.COUNT_ADJUSTMENT_OUT,
                        "material_id": ln.material_id,
                        "lot_id": ln.lot_id,
                        "qty": abs(v),
                        "uom_id": ln.uom_id,
                        ("to_location_id" if v > 0 else "from_location_id"): ln.location_id,
                        "cycle_count_id": c.pk,
                        "reason": memo,
                    }
                )
        with db_guard(field="count"):
            CycleCount.objects.filter(pk=c.pk).update(
                status=CycleCountStatus.APPROVED,
                approved_by_id=caller.user_id,
                approved_at=Now(),
                decision_reason=memo,
                updated_by_id=caller.user_id,
                updated_at=Now(),
            )
        c.refresh_from_db()
        result = None
        if rows:
            tx = uuid.uuid4()
            entries = _post(
                uow,
                caller,
                book_for([r["lot_id"] for r in rows]),
                rows,
                tx=tx,
                key=None,
                event="count_adjusted",
                kind_code="COUNT_ADJUSTMENT",
            )
            result = PostingResult(tx, entries, [])
            holds.hold_raised_lots(uow, caller, c.pk)
        record6(
            uow,
            resource=CNT_RES,
            verb="approve",
            event="approved",
            obj=c,
            payload=_count_payload(c),
            reason=memo,
        )
    return c, result


def reject_count(
    caller: Caller, count_id: Any, *, expected_version: int, reason: Any, request_id: uuid.UUID | None = None
) -> CycleCount:
    authorize(caller, COUNT_APPROVE)
    why = reason6(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(CycleCount, uuid6(count_id, field="count_id"))
        check_version(c, expected_version)
        _decide_count(caller, c)
        CycleCount.objects.filter(pk=c.pk).update(
            status=CycleCountStatus.REJECTED,
            approved_by_id=caller.user_id,
            approved_at=Now(),
            decision_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        c.refresh_from_db()
        record6(
            uow,
            resource=CNT_RES,
            verb="reject",
            event="rejected",
            obj=c,
            payload=_count_payload(c),
            reason=why,
        )
    return c


def cancel_count(
    caller: Caller, count_id: Any, *, expected_version: int, reason: Any, request_id: uuid.UUID | None = None
) -> CycleCount:
    authorize(caller, COUNT_MANAGE)
    why = reason6(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(CycleCount, uuid6(count_id, field="count_id"))
        check_version(c, expected_version)
        edge6(COUNT, c.status, CycleCountStatus.CANCELLED)
        CycleCount.objects.filter(pk=c.pk).update(
            status=CycleCountStatus.CANCELLED,
            decision_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        c.refresh_from_db()
        record6(
            uow,
            resource=CNT_RES,
            verb="cancel",
            event="cancelled",
            obj=c,
            payload=_count_payload(c),
            reason=why,
        )
    return c


# ------------------------------------------------------------------------------------------- opening
OPENING_KINDS: Final = ("OPENING", "COUNT_ADJUSTMENT_IN", "COUNT_ADJUSTMENT_OUT")
UNLOTTED_LOT_NO: Final = "UNLOTTED"  # one per material (uq_warehouse_material_lot_one_unlotted, 0056)


def post_opening_balance(
    caller: Caller,
    *,
    method: Any,
    reason: Any,
    cycle_count_id: Any = None,
    source_snapshot_id: Any = None,
    location_id: Any = None,
    idempotency_key: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> PostingResult:
    """DEC-095 option (c) APPROVED (employer 2026-12-22 13:33 UTC): "(b) now, (a) in waves".

    * ``SNAPSHOT_UNLOTTED`` - the closing totals of the ACCOUNTED Rahkaran snapshot become one UNLOTTED lot
      per material (:func:`_post_unlotted_opening`), once.
    * ``PHYSICAL_COUNT`` - the counted quantity of an APPROVED OPENING count, posted by a person other than
      the count's approver, once per count. A count naming its material group (``scope_material_ids``) and no
      single place replaces the group (:func:`_replace_group`): its unlotted lot is closed out and every lot
      of the group ends at its counted quantity - only while nothing moved in the group since the count was
      submitted (``COUNT_STALE``, REV-0641). Any other opening count posts only lots registered by it
      (``OPENING_BALANCE_EXISTS`` for a lot with earlier entries) and is refused while a counted material
      still has unlotted stock (it must be replaced as a group).

    Gated by DEC-015 (PROVISIONAL) and DEC-095 (APPROVED, registry line open); accounting the snapshot stays
    behind DEC-016. Engineering choices PENDING the employer (REPORT 06.4 section 8, not part of the DEC-095
    (c) approval): waves by material group only; unlotted lots start in QUARANTINE (DEC-099 (a)); the group
    count is the truth for every lot of the group (REV-0642); the unlotted opening runs once for the whole
    system, so a material left out of it enters only by a physical count (REV-0643)."""
    authorize(caller, OPENING_POST)
    gates.require_operation("postOpeningBalance")
    if method not in ("PHYSICAL_COUNT", "SNAPSHOT_UNLOTTED"):
        refuse(R6.INVALID, field="method")
    why = reason6(reason)
    try:
        if method == "SNAPSHOT_UNLOTTED":
            gates.require_condition("opening_snapshot_unlotted", field="method")
            if cycle_count_id is not None:
                refuse(
                    R6.INVALID, field="cycle_count_id", detail="a snapshot opening names its snapshot only"
                )
            return _post_unlotted_opening(
                caller, why, source_snapshot_id, location_id, idempotency_key, request_id
            )
        if source_snapshot_id is not None:
            refuse(R6.INVALID, field="source_snapshot_id", detail="a physical opening names its count only")
        if location_id is not None:
            refuse(R6.INVALID, field="location_id", detail="a physical opening posts at the counted places")
        return _post_physical_opening(caller, why, cycle_count_id, idempotency_key, request_id)
    except Replayed as r:
        return r.result  # type: ignore[no-any-return]


def _post_unlotted_opening(
    caller: Caller,
    why: str,
    source_snapshot_id: Any,
    location_id: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None,
) -> PostingResult:
    """One UNLOTTED lot per material of the ACCOUNTED snapshot: the sum of the closing figures of its MATCHED,
    balanced lines in its base unit (``pure.unlotted_totals``; a material with any unusable line, a total
    <= 0 or earlier ledger entries is excluded as a whole and named in the audit record). The lots start in
    QUARANTINE with an INCOMING_QUARANTINE hold like every opening lot (DEC-099 (a)); they sit at a
    WAREHOUSE-level location (no place inside the warehouse) and never serve a graded line. Posted by a
    person other than the snapshot's accountant; once for the system (``OPENING_BALANCE_EXISTS``) - an
    engineering choice PENDING the employer (REV-0643): a material left out (unusable line, other unit, zero
    total, earlier entries) or created later never gets an unlotted opening and enters only by a physical
    count (the alternative, per material while it has no ledger entry, needs its own rule)."""
    with unit_of_work(caller.context(request_id)) as uow:
        snap_id = uuid6(source_snapshot_id, field="source_snapshot_id") if source_snapshot_id else None
        loc_id = uuid6(location_id, field="location_id") if location_id is not None else None
        doc = opening_doc("SNAPSHOT_UNLOTTED", None, why, snap_id, loc_id)
        guard_replay("opening", idempotency_key, OPENING_KINDS, doc)
        if snap_id is None:
            refuse(R6.REQUIRED, field="source_snapshot_id")
        if loc_id is None:
            refuse(R6.REQUIRED, field="location_id")
        idempotency_lock("opening_unlotted", uuid.UUID(int=0))  # one unlotted opening at a time
        snap = lock(SourceSnapshot, snap_id)
        if snap.status != SourceSnapshotStatus.ACCOUNTED:
            refuse(
                R6.STATE_NOT_ALLOWED,
                field="source_snapshot_id",
                detail="the opening starts from the current ACCOUNTED snapshot",
            )
        not_same(caller, snap.accounted_by_id, R6.APPROVER_IS_MAKER, field="source_snapshot_id")
        loc = _active_location(loc_id, field="location_id")
        if loc.kind != LocationKind.WAREHOUSE:
            refuse(
                R6.INVALID,
                field="location_id",
                detail="unlotted stock has no place inside the warehouse: name a WAREHOUSE-level location",
            )
        if MaterialLot.objects.filter(lot_kind=LotKind.UNLOTTED).exists():
            refuse(
                R6.OPENING_BALANCE_EXISTS, field="source_snapshot_id", detail="the unlotted opening is done"
            )
        lines = [
            SnapshotTotalLine(ln.material_id, ln.match_status, ln.balance_check, ln.uom_id, ln.closing_qty)
            for ln in SourceSnapshotLine.objects.filter(snapshot=snap).order_by("id")
        ]
        mats: dict[Any, MaterialItem] = {
            m.pk: m
            for m in MaterialItem.objects.filter(pk__in={ln.material_id for ln in lines if ln.material_id})
        }
        usable = [
            pk
            for pk, m in mats.items()
            if m.status in (MaterialStatus.ACTIVE, MaterialStatus.IMPORTED_UNVERIFIED)
        ]
        totals, excluded = unlotted_totals(lines, {pk: m.base_uom_id for pk, m in mats.items()}, usable)
        stocked = set(
            StockLedgerEntry.objects.filter(material_id__in=list(totals)).values_list(
                "material_id", flat=True
            )
        )
        for stocked_id in stocked:
            totals.pop(stocked_id, None)
            excluded[stocked_id] = UnlottedExclusion.HAS_STOCK_ENTRIES
        if not totals:
            refuse(R6.COUNT_EMPTY, field="source_snapshot_id", detail="no material of the snapshot can open")
        rows: list[dict[str, Any]] = []
        lots: list[MaterialLot] = []
        for m_id in sorted(totals, key=str):
            m = mats[m_id]
            with db_guard(field="source_snapshot_id"):
                lt = MaterialLot.objects.create(
                    material=m,
                    lot_no=UNLOTTED_LOT_NO,
                    lot_kind=LotKind.UNLOTTED,
                    uom_id=m.base_uom_id,
                    quality_status=LotQualityStatus.QUARANTINE,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
            QualityHold.objects.create(
                lot=lt,
                kind=QualityHoldKind.INCOMING_QUARANTINE,
                reason="لات بدون شماره افتتاحیه از مانده راهکاران؛ در قرنطینه تا آزادسازی کنترل کیفیت",
                applied_by_id=caller.user_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            lots.append(lt)
            rows.append(
                {
                    "kind": LedgerKind.OPENING,
                    "material_id": m.pk,
                    "lot_id": lt.pk,
                    "qty": totals[m_id],
                    "uom_id": m.base_uom_id,
                    "to_location_id": loc.pk,
                    "source_snapshot_id": snap.pk,
                    "reason": why,
                }
            )
        tx = uuid.uuid4()
        entries = _post(
            uow, caller, Book(), rows, tx=tx, key=idempotency_key, event="opening_posted", kind_code="OPENING"
        )
        causes: dict[str, int] = {}
        for c in excluded.values():
            causes[c.value] = causes.get(c.value, 0) + 1
        uow.audit(
            action=f"{TX_RES}.unlotted_opening",
            resource_type=TX_RES,
            resource_id=str(tx),
            resource_version=1,
            after={
                "method": "SNAPSHOT_UNLOTTED",
                "source_snapshot_id": str(snap.pk),
                "location_id": str(loc.pk),
                "lot_count": len(lots),
                "excluded_by_cause": causes,
                "excluded_material_ids": sorted(str(m) for m in excluded),
            },
        )
    return PostingResult(tx, entries, sorted(lots, key=lambda x: (x.lot_no, str(x.pk))))


def _post_physical_opening(
    caller: Caller,
    why: str,
    cycle_count_id: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None,
) -> PostingResult:
    with unit_of_work(caller.context(request_id)) as uow:
        cc_id = uuid6(cycle_count_id, field="cycle_count_id") if cycle_count_id is not None else None
        guard_replay("opening", idempotency_key, OPENING_KINDS, opening_doc("PHYSICAL_COUNT", cc_id, why))
        if cc_id is None:
            refuse(R6.REQUIRED, field="cycle_count_id")
        c = lock(CycleCount, cc_id)
        if c.kind != CycleCountKind.OPENING or c.status != CycleCountStatus.APPROVED:
            refuse(
                R6.STATE_NOT_ALLOWED,
                field="cycle_count_id",
                detail="an APPROVED OPENING count is required",
            )
        not_same(caller, c.approved_by_id, R6.APPROVER_IS_MAKER, field="cycle_count_id")
        if StockLedgerEntry.objects.filter(cycle_count=c).exists():
            refuse(R6.OPENING_BALANCE_EXISTS, field="cycle_count_id")
        lines = list(CycleCountLine.objects.filter(cycle_count=c).order_by("id"))
        if any(ln.lot_id is None for ln in lines if ln.counted_qty > 0):
            refuse(R6.INVALID, field="cycle_count_id", detail="every opening line names its lot")
        if _is_group_wave(c):
            rows = _replace_group(c, lines, why)
        else:
            rows = _count_only_rows(c, lines, why)
        if not rows:
            refuse(R6.COUNT_EMPTY, field="cycle_count_id")
        tx = uuid.uuid4()
        entries = _post(
            uow,
            caller,
            book_for(sorted({r["lot_id"] for r in rows}, key=str)),
            rows,
            tx=tx,
            key=idempotency_key,
            event="opening_posted",
            kind_code="OPENING",
        )
        holds.hold_raised_lots(uow, caller, c.pk)
        out_lots = list(
            MaterialLot.objects.filter(pk__in={r["lot_id"] for r in rows}).order_by("lot_no", "id")
        )
    return PostingResult(tx, entries, out_lots)


def _count_only_rows(c: CycleCount, lines: Sequence[CycleCountLine], why: str) -> list[dict[str, Any]]:
    """DEC-095 (a) part: every counted lot is new (no earlier entry); refused while a counted material still
    holds unlotted stock (only a material-group count replaces it, never unlotted + counted)."""
    counted = [ln for ln in lines if ln.counted_qty > 0]
    lots = {ln.lot_id for ln in counted}
    if StockLedgerEntry.objects.filter(lot_id__in=lots).exists():
        refuse(
            R6.OPENING_BALANCE_EXISTS,
            field="cycle_count_id",
            detail="a counted lot already has stock entries",
        )
    mats = {ln.material_id for ln in counted}
    if LotBalance.objects.filter(
        lot__material_id__in=mats, lot__lot_kind=LotKind.UNLOTTED, on_hand_qty__gt=0
    ).exists():
        refuse(
            R6.STATE_NOT_ALLOWED,
            field="cycle_count_id",
            detail="a counted material holds unlotted stock: count its whole material group "
            "(scope_material_ids, no single place) to replace it",
        )
    return [
        {
            "kind": LedgerKind.OPENING,
            "material_id": ln.material_id,
            "lot_id": ln.lot_id,
            "qty": ln.counted_qty,
            "uom_id": ln.uom_id,
            "to_location_id": ln.location_id,
            "cycle_count_id": c.pk,
            "reason": why,
        }
        for ln in counted
    ]


def _replace_group(c: CycleCount, lines: Sequence[CycleCountLine], why: str) -> list[dict[str, Any]]:
    """DEC-095 (c) wave: the count of a material group (no single place) is the group's whole stock **as it
    was when the count was submitted**.

    * The per-material stock lock of the whole group is taken first (``lock_materials``); every ledger
      posting takes the same lock (``_post``), so a receipt / issue / return / move / reversal of a group
      material in flight finishes first and is seen by the statements below (READ COMMITTED), and a later
      one waits for this replacement and stays (it is posted on top of the counted stock).
    * ``COUNT_STALE`` (nothing written) when any ledger entry of a group material was recorded after the
      count was submitted: the group's entry count differs from ``scope_entry_mark`` (REV-0641; the same rule
      the normal count approval applies line by line). Count again. A count without a mark (submitted
      before 0057) is stale as well.
    * Then the current balances of every lot of the group are read under row locks and
      ``pure.replacement_plan`` makes every (lot, location) end at its counted quantity: lots registered by
      the count open, other lots of the group move by their difference, the UNLOTTED lot is closed out
      (COUNT_ADJUSTMENT_OUT, never deleted). Reserved stock is never uncovered (RESERVED_STOCK_NOT_FREE).

    Engineering choice PENDING the employer (REV-0642, not part of the DEC-095 (c) approval): the group count
    is the truth for every lot of the group - an already-received lot is corrected to its counted quantity
    and every (lot, place) of the group that was not counted ends at 0 (COUNT_ADJUSTMENT_OUT with the count
    id; reversible by the count's entries)."""
    group = _group(c)
    lock_materials(group)
    if c.scope_entry_mark is None or _group_entry_mark(group) != c.scope_entry_mark:
        refuse(
            R6.COUNT_STALE,
            field="cycle_count_id",
            detail="stock of the material group moved after the count was submitted; count again",
        )
    balances = list(
        LotBalance.objects.select_for_update()
        .filter(lot__material_id__in=group)
        .order_by("location_id", "lot_id")
    )
    lot_rows: dict[Any, MaterialLot] = {lt.pk: lt for lt in MaterialLot.objects.filter(material_id__in=group)}
    with_entries = set(
        StockLedgerEntry.objects.filter(material_id__in=group).values_list("lot_id", flat=True).distinct()
    )
    new_lots = [pk for pk in lot_rows if pk not in with_entries]
    unlotted = [pk for pk, lt in lot_rows.items() if lt.lot_kind == LotKind.UNLOTTED]
    on_hand: dict[tuple[Hashable, Hashable], Decimal] = {
        (b.lot_id, b.location_id): b.on_hand_qty for b in balances if b.on_hand_qty != 0
    }
    counted: dict[tuple[Hashable, Hashable], Decimal] = {}
    for ln in lines:
        if ln.lot_id is not None:
            counted[(ln.lot_id, ln.location_id)] = (
                counted.get((ln.lot_id, ln.location_id), ZERO) + ln.counted_qty
            )
    plan = replacement_plan(on_hand, counted, new_lots, unlotted)
    rows: list[dict[str, Any]] = []
    for pe in plan:
        lt = lot_rows[pe.lot]
        direction = "from_location_id" if pe.kind == "COUNT_ADJUSTMENT_OUT" else "to_location_id"
        rows.append(
            {
                "kind": LedgerKind(pe.kind),
                "material_id": lt.material_id,
                "lot_id": lt.pk,
                "qty": pe.qty,
                "uom_id": lt.uom_id,
                direction: pe.location,
                "cycle_count_id": c.pk,
                "reason": why,
            }
        )
    return rows
