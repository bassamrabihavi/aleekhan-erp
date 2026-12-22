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
from collections.abc import Mapping, Sequence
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

from . import gates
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
    StockLedgerEntry,
    WarehouseLocation,
)
from .pure import ZERO, Balance, Book, Entry, ceil6, qty, text6
from .refusals import R6, refuse
from .w6common import (
    authorize,
    check_version,
    db_guard,
    doc_number,
    edge6,
    idempotency_lock,
    lock,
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


def guard_replay(scope: str, key: uuid.UUID | None, kinds: Sequence[str], expected: Any) -> None:
    if key is None:
        return
    idempotency_lock(scope, key)
    again = _replay(key, kinds, expected)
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


def _fingerprint(entries: Sequence[StockLedgerEntry]) -> list[tuple[str, str, str, str, str]]:
    return sorted(
        (e.kind, str(e.material_id), text6(e.qty) or "", str(e.from_location_id), str(e.to_location_id))
        for e in entries
    )


def _replay(
    key: uuid.UUID | None, kinds: Sequence[str], expected: list[tuple[str, str, str, str, str]] | None
) -> PostingResult | None:
    if key is None:
        return None
    entries = list(StockLedgerEntry.objects.filter(idempotency_key=key).order_by("recorded_at", "id"))
    if not entries:
        return None
    if any(e.kind not in kinds for e in entries) or (
        expected is not None and _fingerprint(entries) != expected
    ):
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
    """Pre-check every entry on ``book`` (in order), insert it (trigger re-checks), one transaction event."""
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
    expected = sorted(
        ("RECEIPT", str(ln.material.pk), text6(ln.qty) or "", "None", str(ln.to_location.pk)) for ln in parsed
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
        expected = [("MOVE", str(lt.material_id), text6(q) or "", str(frm), str(to.pk))]
        guard_replay("move", idempotency_key, ("MOVE",), expected)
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
            lt = lock(MaterialLot, uuid6(lot_id, field="lot_id"))
            if lt.lot_kind == LotKind.REMNANT:
                refuse(R6.INVALID, field="lot_id", detail="return against the issued (parent) lot")
            _same_unit(uom, lt.uom_id)
            to = _active_location(to_location_id, field="to_location_id")
            guard_replay(
                "return",
                idempotency_key,
                ("RETURN",),
                [("RETURN", str(lt.material_id), text6(q) or "", "None", str(to.pk))],
            )
            if q > _issued_to(ser, lt):
                refuse(R6.RETURN_EXCEEDS_ISSUE, field="qty")
            target = lt
            if as_remnant:
                usable = (
                    None
                    if remnant_usable_qty is None
                    else qty(remnant_usable_qty, field="remnant_usable_qty")
                )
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
            guard_replay(
                "reversal",
                idempotency_key,
                ("REVERSAL",),
                [
                    (
                        "REVERSAL",
                        str(orig.material_id),
                        text6(orig.qty) or "",
                        str(orig.to_location_id),
                        str(orig.from_location_id),
                    )
                ],
            )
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


def submit_count(
    caller: Caller, count_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> CycleCount:
    """Freezes the system figure of every line (expected / variance) and submits."""
    authorize(caller, COUNT_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(CycleCount, uuid6(count_id, field="count_id"))
        check_version(c, expected_version)
        edge6(COUNT, c.status, CycleCountStatus.SUBMITTED)
        lines = list(CycleCountLine.objects.select_for_update().filter(cycle_count=c))
        if not lines:
            refuse(R6.COUNT_EMPTY, field="lines")
        for ln in lines:
            exp = _system_qty(ln)
            CycleCountLine.objects.filter(pk=ln.pk).update(
                expected_qty=exp, variance_qty=ln.counted_qty - exp, updated_by_id=caller.user_id
            )
        CycleCount.objects.filter(pk=c.pk).update(
            status=CycleCountStatus.SUBMITTED,
            submitted_at=Now(),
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
    OPENING count posts nothing here (``post_opening_balance``)."""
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
def post_opening_balance(
    caller: Caller,
    *,
    method: Any,
    reason: Any,
    cycle_count_id: Any = None,
    source_snapshot_id: Any = None,
    idempotency_key: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> PostingResult:
    """DEC-095 (a) PHYSICAL_COUNT: the counted quantity of every lot line of an APPROVED OPENING count becomes
    one OPENING entry, posted by a person other than the count's approver; once per count and only for lots
    without any earlier entry (``OPENING_BALANCE_EXISTS``). SNAPSHOT_UNLOTTED (option b) stays gated."""
    authorize(caller, OPENING_POST)
    gates.require_operation("postOpeningBalance")
    if method == "SNAPSHOT_UNLOTTED":
        gates.require_condition("opening_snapshot_unlotted", field="method")
        refuse(R6.STATE_NOT_ALLOWED, field="method")  # pragma: no cover - not built while DEC-095 (b) is open
    if method != "PHYSICAL_COUNT":
        refuse(R6.INVALID, field="method")
    if source_snapshot_id is not None:
        refuse(R6.INVALID, field="source_snapshot_id", detail="a physical opening names its count only")
    why = reason6(reason)
    try:
        with unit_of_work(caller.context(request_id)) as uow:
            guard_replay("opening", idempotency_key, ("OPENING",), None)
            if cycle_count_id is None:
                refuse(R6.REQUIRED, field="cycle_count_id")
            c = lock(CycleCount, uuid6(cycle_count_id, field="cycle_count_id"))
            if c.kind != CycleCountKind.OPENING or c.status != CycleCountStatus.APPROVED:
                refuse(
                    R6.STATE_NOT_ALLOWED,
                    field="cycle_count_id",
                    detail="an APPROVED OPENING count is required",
                )
            not_same(caller, c.approved_by_id, R6.APPROVER_IS_MAKER, field="cycle_count_id")
            if StockLedgerEntry.objects.filter(cycle_count=c, kind=LedgerKind.OPENING).exists():
                refuse(R6.OPENING_BALANCE_EXISTS, field="cycle_count_id")
            lines = list(CycleCountLine.objects.filter(cycle_count=c, counted_qty__gt=0).order_by("id"))
            if any(ln.lot_id is None for ln in lines):
                refuse(R6.INVALID, field="cycle_count_id", detail="every opening line names its lot")
            lots = {ln.lot_id for ln in lines}
            if StockLedgerEntry.objects.filter(lot_id__in=lots).exists():
                refuse(
                    R6.OPENING_BALANCE_EXISTS,
                    field="cycle_count_id",
                    detail="a counted lot already has stock entries",
                )
            if not lines:
                refuse(R6.COUNT_EMPTY, field="cycle_count_id")
            rows = [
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
                for ln in lines
            ]
            tx = uuid.uuid4()
            entries = _post(
                uow,
                caller,
                Book(),
                rows,
                tx=tx,
                key=idempotency_key,
                event="opening_posted",
                kind_code="OPENING",
            )
            out_lots = list(
                MaterialLot.objects.filter(pk__in=[x for x in lots if x is not None]).order_by("lot_no")
            )
        return PostingResult(tx, entries, out_lots)
    except Replayed as r:
        return _opening_replay(r.result, cycle_count_id)


def _opening_replay(result: PostingResult, cycle_count_id: Any) -> PostingResult:
    if result.entries[0].cycle_count_id != uuid6(cycle_count_id, field="cycle_count_id"):
        refuse(R6.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
    return result
