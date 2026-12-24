"""Goods that come back, and goods that leave the good stock because an entry was wrong (DISCOVERY s.7.3;
order of the writes: PHASE_09 notes section 28).

Every return is counted into quarantine and decided by QC; only then goods are good again, go to rework or
become scrap. While they wait they belong to the return and to no QC release (INV-09-10)."""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.quality.product_models import (
    QualityReleaseRecord,
    QualityReturnDisposition,
    QualityReturnDispositionPart,
    QualityReturnNotice,
)

from .. import inputs, partners
from ..commands import DISCREPANCY, RETURN, Command, Outcome, edge, run
from ..delivery_models import (
    LINE_ORIGINS,
    CloseoutCause,
    DispatchReturn,
    DispatchReturnDisposition,
    DispatchReturnOrigin,
    DispatchReturnOutcome,
    DispatchReturnState,
)
from ..models import (
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
    FgLocationKind,
    FgLocationStatus,
)
from ..refusals import R9, refuse
from ..rules import ShipmentState
from ..stock_models import (
    DiscrepancyResolution,
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from .closeout import follow
from .deliveries import move_to
from .receipts import _facts, document_number, release_state

MAX_OUTCOMES: Final = 20  # contract: maxItems of ``outcomes``
_O, _S = DispatchReturnOrigin, DispatchReturnState
AUTHORIZED_ORIGINS: Final = [_O.AFTER_ACCEPTANCE.value, _O.DISPATCH_ENTRY_ERROR.value]
DEPARTED: Final = (
    ShipmentState.DISPATCHED,
    ShipmentState.CUSTOMER_RECEIVED,
    ShipmentState.RETURN_PENDING,
    ShipmentState.RECONCILED,
)
WAITING: Final = [_S.RECEIVED_IN_QUARANTINE.value, _S.REINSPECTED.value]


def _open(
    cmd: Command, origin: str, qty: int, why: str, serial_id: uuid.UUID, **source: Any
) -> DispatchReturn:
    """The row of a new return and its record."""
    r = cmd.create(
        DispatchReturn,
        return_no=document_number("RT"),
        origin=origin,
        serial_id=serial_id,
        qty=qty,
        reason=why,
        authorized_by_id=cmd.by,
        **source,
    )
    cmd.record(r, "authorize", "authorized", reason=why, new={"return_no": r.return_no, "qty": qty})
    return r


def _serials_of(shipment_id: uuid.UUID) -> list[uuid.UUID]:
    rows = DispatchShipmentLine.objects.filter(shipment=shipment_id)
    return list(rows.values_list("serial_id", flat=True))


def _lock(cmd: Command, return_id: Any, expected: int | None) -> tuple[DispatchReturn, uuid.UUID | None]:
    """The shipment of the return first, then the return; the answer names the shipment."""
    pk = inputs.uid(return_id, field="return_id")
    found = DispatchReturn.objects.select_related("shipment_line").filter(pk=pk).first()
    if found is None:
        raise NotFound()
    shipment = found.shipment_line.shipment_id if found.shipment_line else None
    if shipment is not None:
        cmd.lock_all(DispatchShipment, [shipment])
    return cmd.versioned(DispatchReturn, pk, expected, field="return_id"), shipment


# ------------------------------------------------------------------------------------------- shipped goods
def _can_come_back(sl: DispatchShipmentLine, origin: str) -> int:
    """Pieces of the line that no return of this origin uses yet; counted wrong departures left the transit
    with their count."""
    rows = DispatchReturn.objects.filter(shipment_line=sl, origin=origin).exclude(state=_S.CANCELLED)
    if origin == _O.AFTER_ACCEPTANCE:
        used = sum(r.qty if r.counted_qty is None else r.counted_qty for r in rows)
        return sl.received_qty - used
    waiting = sum(r.qty for r in rows if r.state == _S.AUTHORIZED)
    return sl.qty - sl.received_qty - sl.refused_qty - sl.lost_qty - waiting


def authorize_return(
    caller: Caller,
    *,
    shipment_line_id: Any,
    origin: Any,
    qty: Any,
    reason: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Accepted goods come back, or a departure was recorded by mistake (DEC-129). The serial opens again at
    once; its quantities change only with the count."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        kind = inputs.choice(origin, AUTHORIZED_ORIGINS, field="origin")
        n, why = inputs.number(qty, field="qty"), inputs.reason(reason)
        pk = inputs.uid(shipment_line_id, field="shipment_line_id")
        shipment = DispatchShipmentLine.objects.filter(pk=pk).values_list("shipment_id", flat=True).first()
        if shipment is None:
            raise NotFound()
        sh = cmd.lock_all(DispatchShipment, [shipment])[shipment]
        if sh.state not in DEPARTED:
            refuse(R9.STATE_NOT_ALLOWED, field="shipment_line_id", detail="the goods have not left")
        cmd.order_lines_of(sh.pk)
        sl = DispatchShipmentLine.objects.get(pk=pk)
        if n > _can_come_back(sl, kind):
            refuse(R9.RETURN_EXCEEDS_DELIVERED, field="qty")
        r = _open(cmd, kind, n, why, sl.serial_id, shipment_line=sl)
        if sh.state != ShipmentState.RECONCILED:
            move_to(cmd, sh, ShipmentState.RETURN_PENDING)
        follow(cmd, _serials_of(sh.pk), reopen=CloseoutCause.RETURN_OPENED, of=[r.serial_id])
        cmd.settle()
        return Outcome.of(r)

    return run("authorizeReturn", arguments, work)


def cancel_return(
    caller: Caller,
    return_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Accepted goods that the customer did not send back after all. All other goods must be counted; a wrong
    refusal is taken back by the correction of the delivery result."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        r, shipment = _lock(cmd, return_id, expected_version)
        edge(RETURN, r.state, _S.CANCELLED)
        if r.origin != _O.AFTER_ACCEPTANCE or shipment is None:
            refuse(R9.STATE_NOT_ALLOWED, field="origin", detail="these goods must be counted")
        cmd.order_lines_of(shipment)
        before = r.state
        cmd.step(RETURN, r, _S.CANCELLED, cancel_reason=why)
        cmd.record(r, "cancel", "cancelled", before=before, reason=why)
        follow(cmd, _serials_of(shipment), close=CloseoutCause.RETURN_CANCELLED, of=[r.serial_id])
        cmd.settle()
        return Outcome.of(r)

    return run("cancelReturn", arguments, work)


# ------------------------------------------------------------------------------------------- store
def _out_of_store(
    cmd: Command, r: DispatchReturn, rel: QualityReleaseRecord, balances: Iterable[Any]
) -> None:
    """RECEIPT_RETURN entries in the order of the places until the quantity is reached; a place gives only
    what nobody picked."""
    left, transaction_id = r.qty, uuid.uuid4()
    for b in balances:
        qty = min(left, b.on_hand_qty - b.picked_qty)
        if qty > 0:
            cmd.post(
                "RECEIPT_RETURN",
                rel,
                qty,
                transaction_id=transaction_id,
                from_location=b.location,
                goods_return=r,
                receipt=r.receipt,
                reason=r.reason,
            )
            left -= qty


def _places(cmd: Command, release: uuid.UUID) -> list[FgStockBalance]:
    """The balances of a release in id order of their places, which are locked."""
    rows = FgStockBalance.objects.filter(qc_release=release, on_hand_qty__gt=0)
    cmd.lock_all(FgLocation, rows.values_list("location_id", flat=True))
    return list(rows.select_related("location").order_by("location_id"))


def return_receipt(
    caller: Caller,
    receipt_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """A receipt recorded by mistake goes back whole (DEC-129): Production takes it back first, the goods
    leave the good stock, are counted by somebody else and inspected again. The answer is the return."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        pk = inputs.uid(receipt_id, field="receipt_id")
        found = FgReceipt.objects.filter(pk=pk).values_list("qc_release_id", "work_batch_id").first()
        if found is None:
            raise NotFound()
        release, batch = found
        cmd.goods(batch)
        rel = cmd.lock_all(QualityReleaseRecord, [release])[release]
        rec = cmd.versioned(FgReceipt, pk, expected_version, field="receipt_id")
        if DispatchReturn.objects.filter(receipt=rec).exists():
            refuse(R9.RECEIPT_ALREADY_RETURNED, field="receipt_id")
        if rec.counted_by_id == cmd.by:
            refuse(R9.APPROVER_IS_MAKER, field="receipt_id", detail="who counted does not send back")
        _pieces_are_here(rel, rec.counted_qty)
        opened = _discrepancy_of(rec)
        cmd.lock_all(FgReceiptDiscrepancy, [opened] if opened else [])
        places = _places(cmd, release)

        rid = uuid.uuid4()
        partners.take_receipt_back(cmd, rec.pk, rid, why)
        r = _open(cmd, _O.RECEIPT_ENTRY_ERROR, rec.counted_qty, why, rec.serial_id, id=rid, receipt=rec)
        _out_of_store(cmd, r, rel, places)
        partners.announce(cmd, r, [release], r.qty)
        cmd.record(rec, "return", "reversed", what=_facts(rec), reason=why, new={"return_id": str(rid)})
        if opened:
            _resolve_with(cmd, FgReceiptDiscrepancy.objects.get(pk=opened), why)
        cmd.settle()
        return Outcome.of(r)

    return run("returnFgReceipt", arguments, work)


def _pieces_are_here(rel: QualityReleaseRecord, qty: int) -> None:
    """Pieces of a release cannot be told apart, so a receipt is judged by quantity: enough goods that nobody
    picked, none in an open decision of QC, none in a counted return."""
    if partners.in_open_decision(rel.pk):
        refuse(R9.STOCK_NOT_AVAILABLE, field="receipt_id", detail="goods wait for rework or scrap")
    waiting = DispatchReturn.objects.filter(
        state__in=WAITING, shipment_line__in=_shipped_lines(rel.pk)
    ).exists()
    if waiting:
        refuse(R9.STOCK_NOT_AVAILABLE, field="receipt_id", detail="goods wait in a counted return")
    if partners.free_in_store(rel.pk) < qty:
        refuse(R9.STOCK_NOT_AVAILABLE, field="receipt_id", detail="not all goods are in the store, unpicked")


def _shipped_lines(release: uuid.UUID) -> Any:
    return FgStockLedgerEntry.objects.filter(kind="DISPATCH", qc_release=release).values("shipment_line_id")


def _discrepancy_of(rec: FgReceipt) -> uuid.UUID | None:
    """The open discrepancy that goes away with this receipt: its final count opened it, and no other final
    receipt of the same person stands."""
    if not rec.final_count:
        return None
    others = FgReceipt.objects.filter(
        qc_release=rec.qc_release_id, counted_by=rec.counted_by_id, final_count=True
    ).exclude(pk=rec.pk)
    sent_back = DispatchReturn.objects.filter(receipt__isnull=False).values("receipt_id")
    if others.exclude(pk__in=sent_back).exists():
        return None
    rows = FgReceiptDiscrepancy.objects.filter(
        qc_release=rec.qc_release_id, state="OPEN", goods_return=None, counted_by=rec.counted_by_id
    )
    return rows.values_list("pk", flat=True).first()


def _resolve_with(cmd: Command, d: FgReceiptDiscrepancy, why: str) -> None:
    answer, before = DiscrepancyResolution.RECEIPT_RETURNED, d.state
    cmd.step(
        DISCREPANCY,
        d,
        "RESOLVED",
        resolution=answer,
        reason=why,
        resolved_by_id=cmd.by,
        resolved_at=Now(),
    )
    cmd.record(d, "resolve", "resolved", before=before, reason=why, new={"resolution": answer.value})


def return_wrongly_graded_stock(
    caller: Caller,
    *,
    qc_release_id: Any,
    reason: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """All goods of a held release that are in the store go through quarantine and QC again (INV-09-14). The
    receipts and what was shipped stay as they are."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        pk = inputs.uid(qc_release_id, field="qc_release_id")
        batch = QualityReleaseRecord.objects.filter(pk=pk).values_list("work_batch_id", flat=True).first()
        if batch is None:
            raise NotFound()
        cmd.goods(batch)
        rel = cmd.lock_all(QualityReleaseRecord, [pk])[pk]
        if rel.state != "ON_HOLD":
            refuse(R9.STATE_NOT_ALLOWED, field="qc_release_id", detail="QC holds a wrongly graded release")
        if FgReceipt.objects.filter(qc_release=rel, counted_by=cmd.by).exists():
            refuse(R9.APPROVER_IS_MAKER, field="qc_release_id", detail="who counted does not send back")
        places = _places(cmd, pk)
        store = sum(b.on_hand_qty for b in places)
        if not store or partners.free_in_store(pk) != store:
            refuse(
                R9.STOCK_NOT_AVAILABLE,
                field="qc_release_id",
                detail="nothing is here, or goods are picked or wait for rework or scrap",
            )
        r = _open(cmd, _O.GRADE_ERROR, store, why, rel.serial_id, graded_release=rel)
        _out_of_store(cmd, r, rel, places)
        partners.announce(cmd, r, [pk], store)
        cmd.settle()
        return Outcome.of(r)

    return run("returnWronglyGradedStock", arguments, work)


# ------------------------------------------------------------------------------------------- count
def _releases(r: DispatchReturn) -> list[uuid.UUID]:
    """The releases that the goods left with."""
    if r.shipment_line_id is not None:
        return list(partners.shipped_with(r.shipment_line_id))
    release = r.receipt.qc_release_id if r.receipt else r.graded_release_id
    assert release is not None
    return [release]


def receive_return(
    caller: Caller,
    return_id: Any,
    *,
    counted_qty: Any,
    location_id: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """What was found goes into quarantine and to QC; nothing found closes the return. A smaller count is
    final: the rest can be authorised again."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        n = inputs.number(counted_qty, field="counted_qty", low=0)
        place = inputs.uid(location_id, field="location_id")
        r, shipment = _lock(cmd, return_id, expected_version)
        edge(RETURN, r.state, _S.RECEIVED_IN_QUARANTINE)
        if n > r.qty:
            refuse(R9.RETURN_EXCEEDS_DELIVERED, field="counted_qty", detail="more than the return expects")
        if r.origin not in LINE_ORIGINS and r.authorized_by_id == cmd.by:
            refuse(R9.APPROVER_IS_MAKER, field="return_id", detail="who sent back does not count")
        if shipment is not None:
            cmd.order_lines_of(shipment)
        if r.origin == _O.DISPATCH_ENTRY_ERROR and r.shipment_line and r.shipment_line.document_line_id:
            cmd.lock_all(DispatchSalesDocumentLine, [r.shipment_line.document_line_id])  # gets pieces back
        releases = _releases(r)
        batches = QualityReleaseRecord.objects.filter(pk__in=releases)
        cmd.goods(*batches.values_list("work_batch_id", flat=True))
        # goods that left the store have a notice since then; Quality locks it before the release, so do we
        notice = QualityReturnNotice.objects.filter(return_id=r.pk)
        cmd.lock_all(QualityReturnNotice, notice.values_list("pk", flat=True))
        cmd.lock_all(QualityReleaseRecord, releases)
        loc = cmd.lock_all(FgLocation, [place])[place]
        if loc.kind != FgLocationKind.QUARANTINE:
            refuse(R9.INVALID, field="location_id", detail="a location of kind QUARANTINE")
        if loc.status != FgLocationStatus.ACTIVE:
            refuse(R9.STATE_NOT_ALLOWED, field="location_id", detail="the location is retired")

        before = r.state
        cmd.step(
            RETURN,
            r,
            _S.RECEIVED_IN_QUARANTINE,
            counted_qty=n,
            received_by_id=cmd.by,
            received_at=Now(),
        )
        cmd.record(r, "receive", "received", before=before, new={"counted_qty": n, "location_id": str(place)})
        if n:
            cmd.post(
                "RETURN_IN",
                None,
                n,
                serial_id=r.serial_id,
                transaction_id=uuid.uuid4(),
                to_location=loc,
                goods_return=r,
            )
            if shipment is not None:
                partners.announce(cmd, r, releases, n)
            partners.ask_reinspection(cmd, r)
            cmd.record(r, "request_reinspection", "reinspection_requested")
        else:
            if shipment is None:
                partners.nothing_arrived(cmd, r)
            _close(cmd, r)
        if r.origin == _O.GRADE_ERROR and n < r.qty:
            _shortfall(cmd, r, releases[0])
        if shipment is not None:
            follow(cmd, _serials_of(shipment), close=CloseoutCause.RETURN_CLOSED, of=[r.serial_id])
        cmd.settle()
        return Outcome.of(r)

    return run("receiveReturn", arguments, work)


def _shortfall(cmd: Command, r: DispatchReturn, release: uuid.UUID) -> None:
    """Fewer pieces than the books said: a discrepancy of the return (INV-09-14)."""
    d = cmd.create(
        FgReceiptDiscrepancy,
        qc_release_id=release,
        goods_return=r,
        released_qty=r.qty,
        counted_qty=r.counted_qty,
        counted_by_id=cmd.by,
    )
    cmd.record(d, "open", "opened", new={"released_qty": d.released_qty, "counted_qty": d.counted_qty})


def _close(cmd: Command, r: DispatchReturn, outcomes: Any = None) -> None:
    before = r.state
    cmd.step(RETURN, r, _S.CLOSED)
    cmd.record(r, "close", "closed", before=before, new={"outcomes": outcomes or []})


# ------------------------------------------------------------------------------------------- close
@dataclass(frozen=True)
class _Outcome:
    disposition: str
    qty: int
    release: uuid.UUID | None
    location: uuid.UUID | None


def _outcomes(value: Any) -> list[_Outcome]:
    out = []
    places = ("new_qc_release_id", "to_location_id")
    rows = inputs.rows(
        value, keys=("disposition", "qty"), optional=places, field="outcomes", high=MAX_OUTCOMES
    )
    for i, row in enumerate(rows):
        at = f"outcomes[{i}]"
        kind = inputs.choice(row["disposition"], DispatchReturnDisposition.values, field=f"{at}.disposition")
        n = inputs.number(row["qty"], field=f"{at}.qty")
        if kind == DispatchReturnDisposition.RELEASED:
            release, location = (inputs.uid(row.get(k), field=f"{at}.{k}") for k in places)
            out.append(_Outcome(kind, n, release, location))
            continue
        if any(row.get(k) is not None for k in places):
            refuse(R9.INVALID, field=at, detail="only released goods have a release and a location")
        out.append(_Outcome(kind, n, None, None))
    return out


def decided(return_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[_Outcome]]:
    """What QC decided on these returns, part by part; a return without a decision is not in the answer."""
    of_return = "return_disposition__return_reinspection__return_id"
    parts = list(
        QualityReturnDispositionPart.objects.filter(**{f"{of_return}__in": list(return_ids)})
        .order_by("part_no")
        .values_list("pk", of_return, "outcome", "quantity")
    )
    new = QualityReleaseRecord.objects.filter(return_part__in=[p[0] for p in parts])
    release_of = dict(new.values_list("return_part_id", "pk"))
    out: dict[uuid.UUID, list[_Outcome]] = {}
    for pk, back, kind, n in parts:
        out.setdefault(back, []).append(_Outcome(kind, n, release_of.get(pk), None))
    return out


def _sum(parts: Iterable[_Outcome]) -> Counter[tuple[str, uuid.UUID | None]]:
    out: Counter[tuple[str, uuid.UUID | None]] = Counter()
    for p in parts:
        out[p.disposition, p.release] += p.qty
    return out


def close_return(
    caller: Caller,
    return_id: Any,
    *,
    outcomes: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Post what QC decided, part by part: good goods into the store under their new release, the others to
    rework or scrap, which Production took over with the decision. The good part of a wrong receipt is booked
    as a receipt again, so Production asks its person for the right to receive."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        given = _outcomes(outcomes)
        r, shipment = _lock(cmd, return_id, expected_version)
        if r.state not in WAITING:
            refuse(R9.STATE_NOT_ALLOWED, field="state", detail="no counted goods wait for QC")
        if not QualityReturnDisposition.objects.filter(return_reinspection__return_id=r.pk).exists():
            refuse(R9.RETURN_NOT_REINSPECTED, field="return_id")
        if _sum(given) != _sum(decided([r.pk]).get(r.pk, [])):
            refuse(R9.DISPOSITION_QTY_EXCEEDED, field="outcomes", detail="exactly the parts that QC decided")
        good = {o.release for o in given if o.release is not None}
        book_again = r.origin == _O.RECEIPT_ENTRY_ERROR and bool(good)
        if shipment is not None:
            cmd.order_lines_of(shipment)
        if book_again:
            batches = QualityReleaseRecord.objects.filter(pk__in=good)
            cmd.goods(*batches.values_list("work_batch_id", flat=True))
        releases = cmd.lock_all(QualityReleaseRecord, good)
        for rel in releases.values():
            release_state(rel, field="outcomes")
        waiting = FgStockBalance.objects.get(goods_return=r, on_hand_qty__gt=0).location_id
        places = cmd.lock_all(FgLocation, {waiting, *(o.location for o in given if o.location)})
        for i, o in enumerate(given):
            if o.location is not None:
                _storage(places[o.location], field=f"outcomes[{i}].to_location_id")

        if r.state != _S.REINSPECTED:
            cmd.step(RETURN, r, _S.REINSPECTED)
        rows = [(uuid.uuid4(), o) for o in given]
        for pk, o in rows:
            if book_again and o.release is not None:
                partners.book_receipt(cmd, releases[o.release], pk, o.qty)
        for pk, o in rows:
            cmd.add(
                DispatchReturnOutcome,
                id=pk,
                goods_return=r,
                disposition=o.disposition,
                qty=o.qty,
                new_qc_release_id=o.release,
                to_location_id=o.location,
                recorded_by_id=cmd.by,
            )
        _close(cmd, r, [{"disposition": o.disposition, "qty": o.qty} for o in given])
        transaction_id = uuid.uuid4()
        for pk, o in rows:
            cmd.post(
                f"RETURN_{o.disposition}",
                releases[o.release] if o.release else None,
                o.qty,
                serial_id=r.serial_id,
                transaction_id=transaction_id,
                from_location_id=waiting,
                to_location_id=o.location,
                goods_return=r,
                return_outcome_id=pk,
            )
        if shipment is not None:
            follow(cmd, _serials_of(shipment), close=CloseoutCause.RETURN_CLOSED, of=[r.serial_id])
        cmd.settle()
        return Outcome.of(r)

    return run("closeReturn", arguments, work)


def _storage(loc: FgLocation, *, field: str) -> None:
    if loc.kind != FgLocationKind.STORAGE:
        refuse(R9.LOCATION_IN_QUARANTINE, field=field)
    if loc.status != FgLocationStatus.ACTIVE:
        refuse(R9.STATE_NOT_ALLOWED, field=field, detail="the location is retired")
