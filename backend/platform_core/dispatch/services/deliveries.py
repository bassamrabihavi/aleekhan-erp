"""Pick, departure, what the customer says, its correction, and the end of a shipment (DISCOVERY s.7.1; order
of the writes: PHASE_09 notes section 28).

Goods leave the store with :func:`dispatch_shipment` and nowhere else. The serial closes with the last piece
that leaves, not with the customer's answer (DEC-020)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final
from zoneinfo import ZoneInfo

from django.db.models.functions import Now

from platform_core.authz import policy
from platform_core.authz.policy import Caller
from platform_core.documents.models import DocumentRevision
from platform_core.documents.service import revision_scope
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.quality.models import QualityDeviationPermit
from platform_core.quality.product_models import QualityReleaseRecord

from .. import inputs, partners
from ..commands import CORRECTED_SHIPMENT, RETURN, Command, Outcome, edge, run
from ..delivery_models import (
    CloseoutCause,
    DispatchDeliveryProof,
    DispatchPick,
    DispatchReturn,
    DispatchReturnOrigin,
    DispatchReturnState,
)
from ..models import DispatchShipment, DispatchShipmentLine, FgLocation, FgLocationKind
from ..refusals import R9, refuse, refuse_conflicts
from ..rules import SHIPMENT_MACHINE, ShipmentState
from ..stock_models import FgStockBalance
from .closeout import follow
from .goods import Taken, judge, living_picks, store_goods, without_rahkaran_receipt
from .receipts import document_number

TEHRAN: Final = ZoneInfo("Asia/Tehran")
MAX_PICKS: Final = 50  # contract: maxItems of ``picks``
REFUSED_BY_CUSTOMER: Final = "REFUSED_BY_CUSTOMER"  # the reason of a return that the system opens itself
RESULTS: Final = ("received_qty", "refused_qty", "lost_qty")
_O, _S = DispatchReturnOrigin, DispatchReturnState


def lines_of(sh: DispatchShipment) -> list[DispatchShipmentLine]:
    return list(DispatchShipmentLine.objects.filter(shipment=sh).order_by("line_no"))


def _lock_goods(cmd: Command, release_ids: Iterable[uuid.UUID]) -> dict[Any, QualityReleaseRecord]:
    """The QC releases, then the deviation permits they name."""
    releases = cmd.lock_all(QualityReleaseRecord, release_ids)
    permits = {r.deviation_permit_id for r in releases.values() if r.deviation_permit_id}
    cmd.lock_all(QualityDeviationPermit, permits)
    return releases


def _refuse_goods(sh: DispatchShipment, chosen: Mapping[uuid.UUID, list[Taken]] | None = None) -> None:
    """INV-09-04 and -05 under the locks: every reason at once."""
    found = judge([sh], chosen=chosen).reasons.values()
    refuse_conflicts(dict.fromkeys(why for line in found for why in line), field="lines")


# ------------------------------------------------------------------------------------------- pick
@dataclass(frozen=True)
class _Pick:
    line: uuid.UUID
    release: uuid.UUID
    location: uuid.UUID
    qty: int


def _picks(value: Any) -> list[_Pick]:
    out: list[_Pick] = []
    for i, row in enumerate(inputs.rows(value, keys=("shipment_line_id", "picks"))):
        at = f"lines[{i}]"
        line = inputs.uid(row["shipment_line_id"], field=f"{at}.shipment_line_id")
        if any(p.line == line for p in out):
            refuse(R9.INVALID, field=at, detail="a shipment line is named twice")
        places = set()
        keys = ("qc_release_id", "location_id", "qty")
        for j, p in enumerate(inputs.rows(row["picks"], keys=keys, field=f"{at}.picks", high=MAX_PICKS)):
            here = f"{at}.picks[{j}]"
            pick = _Pick(
                line,
                inputs.uid(p["qc_release_id"], field=f"{here}.qc_release_id"),
                inputs.uid(p["location_id"], field=f"{here}.location_id"),
                inputs.number(p["qty"], field=f"{here}.qty"),
            )
            if (pick.release, pick.location) in places:
                refuse(R9.INVALID, field=here, detail="a place is named twice")
            places.add((pick.release, pick.location))
            out.append(pick)
    return out


def pick_shipment(
    caller: Caller,
    shipment_id: Any,
    *,
    lines: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """DOCUMENT_MATCHED -> PICKED: exactly the quantity of every line. The goods stay in the store, but nobody
    else can have them."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        asked = _picks(lines)
        sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
        edge(SHIPMENT_MACHINE, sh.state, ShipmentState.PICKED)
        own = {sl.pk: sl for sl in lines_of(sh)}
        wanted: Counter[uuid.UUID] = Counter()
        for p in asked:
            wanted[p.line] += p.qty
        if set(wanted) - set(own):
            refuse(R9.INVALID, field="lines", detail="a line of another shipment")
        if any(wanted[pk] != sl.qty for pk, sl in own.items()):
            refuse(R9.PICK_INCOMPLETE, field="lines", detail="the picks of a line are exactly its quantity")
        cmd.facts_of(sh.pk)
        releases = _lock_goods(cmd, (p.release for p in asked))
        if any(releases[p.release].serial_id != own[p.line].serial_id for p in asked):
            refuse(R9.INVALID, field="lines", detail="goods made for another serial")
        places = cmd.lock_all(FgLocation, (p.location for p in asked))
        chosen: dict[uuid.UUID, list[Taken]] = defaultdict(list)
        for p in asked:
            quarantine = places[p.location].kind == FgLocationKind.QUARANTINE
            chosen[p.line].append(Taken(p.release, quarantine))
        _refuse_goods(sh, chosen)
        _in_stock(asked)
        for p in sorted(asked, key=lambda p: (p.release, p.location, p.line)):
            cmd.create(
                DispatchPick,
                shipment_line_id=p.line,
                qc_release_id=p.release,
                location_id=p.location,
                qty=p.qty,
            )
        before = sh.state
        cmd.step(SHIPMENT_MACHINE, sh, ShipmentState.PICKED)
        cmd.record(sh, "pick", "picked", before=before, new={"picks": pick_trace(sh)})
        cmd.settle()
        return Outcome.of(sh)

    return run("pickShipment", arguments, work)


def _in_stock(asked: Sequence[_Pick]) -> None:
    """Enough unpicked goods in every place, and enough that QC did not send to rework or scrap."""
    per_place: Counter[tuple[uuid.UUID, uuid.UUID]] = Counter()
    per_release: Counter[uuid.UUID] = Counter()
    for p in asked:
        per_place[p.release, p.location] += p.qty
        per_release[p.release] += p.qty
    there = {
        (b.qc_release_id, b.location_id): b.on_hand_qty - b.picked_qty
        for b in FgStockBalance.objects.filter(qc_release__in=per_release)
    }
    free = {pk: g.free for pk, g in store_goods(per_release).items()}
    if any(there.get(at, 0) < n for at, n in per_place.items()) or any(
        free[pk] < n for pk, n in per_release.items()
    ):
        refuse(R9.STOCK_NOT_AVAILABLE, field="lines", detail="fewer free pieces lie there")


def pick_trace(sh: DispatchShipment) -> list[dict[str, Any]]:
    """The living picks for the audit row."""
    return [
        {
            "shipment_line_id": str(p.shipment_line_id),
            "qc_release_id": str(p.qc_release_id),
            "location_id": str(p.location_id),
            "qty": p.qty,
        }
        for p in living_picks([sh])
    ]


# ------------------------------------------------------------------------------------------- departure
def _departure_time(sh: DispatchShipment, at: dt.datetime, late: str | None) -> None:
    """The real time is kept; an entry on another day of Tehran says why (REV-0974, REV-0979)."""
    now = db_now()
    if at > now:
        refuse(R9.INVALID, field="left_at", detail="a departure is recorded once it happened")
    if sh.document_matched_at is None or at < sh.document_matched_at:
        refuse(R9.INVALID, field="left_at", detail="goods leave after the match of the sales document")
    if late is None and at.astimezone(TEHRAN).date() != now.astimezone(TEHRAN).date():
        refuse(R9.REQUIRED, field="late_entry_reason", detail="the departure was on another day")


def dispatch_shipment(
    caller: Caller,
    shipment_id: Any,
    *,
    left_at: Any,
    late_entry_reason: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """PICKED -> DISPATCHED: exactly the picked goods leave the stock. Everything that was true at the pick is
    asked again. A second message about the same departure finds the shipment DISPATCHED and posts nothing."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        at = inputs.moment(left_at, field="left_at")
        late = None
        if late_entry_reason is not None:
            late = inputs.text(
                late_entry_reason, field="late_entry_reason", max_len=500, min_len=3, multiline=True
            )
        sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
        edge(SHIPMENT_MACHINE, sh.state, ShipmentState.DISPATCHED)
        _departure_time(sh, at, late)
        cmd.facts_of(sh.pk)
        picks = living_picks([sh])
        releases = _lock_goods(cmd, (p.qc_release_id for p in picks))
        cmd.lock_all(FgLocation, (p.location_id for p in picks))
        _refuse_goods(sh)

        before = sh.state
        cmd.step(
            SHIPMENT_MACHINE,
            sh,
            ShipmentState.DISPATCHED,
            dispatched_by_id=cmd.by,
            dispatched_at=at,
            late_entry_reason=late,
        )
        transaction_id = uuid.uuid4()
        for p in picks:
            cmd.post(
                "DISPATCH",
                releases[p.qc_release_id],
                p.qty,
                transaction_id=transaction_id,
                from_location=p.location,
                shipment_line_id=p.shipment_line_id,
                pick=p,
            )
        used: Counter[tuple[uuid.UUID, uuid.UUID]] = Counter()
        for p in picks:
            if releases[p.qc_release_id].deviation_permit_id is not None:
                used[p.shipment_line_id, p.qc_release_id] += p.qty
        if used:
            partners.book_permit_use(
                cmd,
                [
                    {"shipment_line_id": line, "release_record_id": release, "quantity": n}
                    for (line, release), n in sorted(used.items())
                ],
            )
        cmd.record(
            sh,
            "dispatch",
            "dispatched",
            before=before,
            reason=late or "",
            new={"dispatched_at": at.isoformat(), "transaction_id": str(transaction_id)},
        )
        follow(cmd, (sl.serial_id for sl in lines_of(sh)), close=CloseoutCause.DISPATCHED)
        cmd.settle()
        missing = without_rahkaran_receipt(releases)
        return Outcome.of(sh, warnings=["RAHKARAN_RECEIPT_MISSING"] if missing else [])

    return run("dispatchShipment", arguments, work)


# ------------------------------------------------------------------------------------------- customer receipt
def _proof_file(caller: Caller, value: Any) -> uuid.UUID | None:
    """A clean file that is kept as personal data and that the caller uploaded or may read."""
    if value is None:
        return None
    field = "proof_document_revision_id"
    pk = inputs.uid(value, field=field)
    rev = DocumentRevision.objects.select_related("document").filter(pk=pk).first()
    if rev is None or not (
        rev.uploaded_by_id == caller.user_id
        or policy.can(caller, "platform.document.read", revision_scope(rev))
    ):
        raise NotFound()
    if rev.scan_status != "CLEAN" or rev.document.sensitivity == "S1":
        refuse(R9.INVALID, field=field, detail="a file that is scanned clean and kept as S2 or higher")
    return pk


@dataclass
class _Line:
    """New totals of one line. ``refused`` is what the customer refused; the pieces of a departure that was
    recorded by mistake and counted are in ``refused_qty`` too, and the database keeps them there."""

    row: DispatchShipmentLine
    received: int
    refused: int
    lost: int
    wrong: int
    returns: list[DispatchReturn]

    @property
    def refusals(self) -> list[DispatchReturn]:
        return [r for r in self.returns if r.origin == _O.REFUSED]

    @property
    def refused_before(self) -> int:
        return self.row.refused_qty - self.wrong


def _totals(value: Any) -> dict[uuid.UUID, tuple[int, int, int]]:
    out: dict[uuid.UUID, tuple[int, int, int]] = {}
    for i, row in enumerate(inputs.rows(value, keys=("shipment_line_id", *RESULTS))):
        pk = inputs.uid(row["shipment_line_id"], field=f"lines[{i}].shipment_line_id")
        if pk in out:
            refuse(R9.INVALID, field=f"lines[{i}]", detail="a shipment line is named twice")
        received, refused, lost = (inputs.number(row[k], field=f"lines[{i}].{k}", low=0) for k in RESULTS)
        out[pk] = (received, refused, lost)
    return out


def _judged(
    asked: Mapping[uuid.UUID, tuple[int, int, int]],
    own: Mapping[uuid.UUID, DispatchShipmentLine],
    returns: Iterable[DispatchReturn],
    *,
    correcting: bool,
) -> list[_Line]:
    """Compare the new totals with the line and its returns."""
    if set(asked) - set(own):
        refuse(R9.INVALID, field="lines", detail="a line of another shipment")
    of: dict[uuid.UUID, list[DispatchReturn]] = defaultdict(list)
    for r in returns:
        if r.shipment_line_id is not None and r.state != _S.CANCELLED:
            of[r.shipment_line_id].append(r)
    out = []
    for i, (pk, (received, refused, lost)) in enumerate(asked.items()):
        sl, at = own[pk], f"lines[{i}]"
        wrong_entries = [r for r in of[pk] if r.origin == _O.DISPATCH_ENTRY_ERROR]
        wrong = sum(r.counted_qty or 0 for r in wrong_entries)
        waiting = sum(r.qty for r in wrong_entries if r.state == _S.AUTHORIZED)
        ln = _Line(sl, received, refused - wrong, lost, wrong, of[pk])
        total = received + refused + lost
        lower = received < sl.received_qty or refused < sl.refused_qty or lost < sl.lost_qty
        if total > sl.qty or ln.refused < 0 or (lower and not correcting):
            refuse(
                R9.RECEIPT_QTY_MISMATCH, field=at, detail="totals so far, together at most what was shipped"
            )
        if sl.qty - total < waiting:
            refuse(
                R9.SHIPMENT_HAS_OPEN_RETURN,
                field=at,
                detail="pieces of a departure recorded by mistake are counted first",
            )
        sent_back = [r for r in of[pk] if r.origin == _O.AFTER_ACCEPTANCE]
        counted = sum(r.qty for r in ln.refusals if r.state != _S.AUTHORIZED)
        used = sum(r.qty if r.counted_qty is None else r.counted_qty for r in sent_back)
        if received < used or ln.refused < counted:
            refuse(R9.RETURN_EXCEEDS_DELIVERED, field=at, detail="less than the returns of the line use")
        out.append(ln)
    return out


def _results(sl: DispatchShipmentLine) -> dict[str, Any]:
    return {"shipment_line_id": str(sl.pk), **{k: getattr(sl, k) for k in RESULTS}}


def _take_refusals_back(cmd: Command, ln: _Line, why: str) -> None:
    """A corrected number of refused pieces: refusals that nobody counted yet did not happen that way."""
    for r in ln.refusals:
        if r.state == _S.AUTHORIZED:
            cmd.step(RETURN, r, _S.CANCELLED, cancel_reason=why)
            cmd.record(r, "cancel", "cancelled", before=_S.AUTHORIZED.value, reason=why)


def _refuse_more(cmd: Command, ln: _Line) -> bool:
    """The refused pieces that no return expects yet open one."""
    more = ln.refused - sum(r.qty for r in ln.refusals if r.state != _S.CANCELLED)
    if more <= 0:
        return False
    r = cmd.create(
        DispatchReturn,
        return_no=document_number("RT"),
        origin=_O.REFUSED,
        serial_id=ln.row.serial_id,
        shipment_line=ln.row,
        qty=more,
        reason=REFUSED_BY_CUSTOMER,
        authorized_by_id=cmd.by,
    )
    cmd.record(r, "authorize", "authorized", new={"return_no": r.return_no, "qty": more})
    return True


def _state_now(sh: DispatchShipment, *, correcting: bool) -> str:
    """What the results and the returns make of the shipment. Only a correction goes back."""
    rows = lines_of(sh)
    live = DispatchReturn.objects.filter(shipment_line__shipment=sh).exclude(state=_S.CANCELLED)
    if any(sl.lost_qty for sl in rows) or live.exists():
        return ShipmentState.RETURN_PENDING
    if sh.state == ShipmentState.RETURN_PENDING and not correcting:
        return sh.state
    all_received = all(sl.received_qty == sl.qty for sl in rows)
    return ShipmentState.CUSTOMER_RECEIVED if all_received else ShipmentState.DISPATCHED


_STATE_EVENT: Final = {
    ShipmentState.CUSTOMER_RECEIVED: "customer_received",
    ShipmentState.RETURN_PENDING: "return_pending",
}


def move_to(cmd: Command, sh: DispatchShipment, state: str, *, correcting: bool = False) -> None:
    """One step of a departed shipment and its event."""
    if sh.state == state:
        return
    before = sh.state
    cmd.step(CORRECTED_SHIPMENT if correcting else SHIPMENT_MACHINE, sh, state)
    event = _STATE_EVENT.get(ShipmentState(state))
    if event is not None:
        cmd.record(sh, event, event, before=before)


def _deliver(
    cmd: Command,
    shipment_id: Any,
    *,
    received_on: Any,
    lines: Any,
    proof_document_revision_id: Any,
    receiver_name: Any,
    expected_version: int | None,
    correction: str | None,
) -> Outcome:
    correcting = correction is not None
    if received_on is None:
        refuse(R9.REQUIRED, field="received_on")
    day = inputs.date(received_on, field="received_on")
    asked = _totals(lines)
    name = None if receiver_name is None else inputs.masked_name(receiver_name, field="receiver_name")
    file = _proof_file(cmd.caller, proof_document_revision_id)
    sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
    allowed = {ShipmentState.DISPATCHED, ShipmentState.RETURN_PENDING}
    if correcting:
        allowed.add(ShipmentState.CUSTOMER_RECEIVED)
    old = DispatchDeliveryProof.objects.filter(shipment=sh, superseded_at=None).first()
    if sh.state not in allowed or (correcting and old is None):
        refuse(R9.STATE_NOT_ALLOWED, field="state", detail="no delivery result is recorded in this state")
    assert sh.dispatched_at is not None
    if not sh.dispatched_at.astimezone(TEHRAN).date() <= day <= db_now().astimezone(TEHRAN).date():
        refuse(R9.INVALID, field="received_on", detail="a day between the departure and today")
    mine = DispatchReturn.objects.filter(shipment_line__shipment=sh).values_list("pk", flat=True)
    returns = cmd.lock_all(DispatchReturn, mine)
    cmd.order_lines_of(sh.pk)
    own = {sl.pk: sl for sl in lines_of(sh)}
    judged = _judged(asked, own, returns.values(), correcting=correcting)

    before = [_results(ln.row) for ln in judged]
    lost_more = {ln.row.serial_id for ln in judged if ln.lost > ln.row.lost_qty}
    if old is not None:
        cmd.update(old, superseded_at=Now())
    cmd.create(
        DispatchDeliveryProof,
        shipment=sh,
        received_on=day,
        document_revision_id=file,
        receiver_name_masked=name,
        correction_reason=correction,
    )
    for ln in judged:
        if correction is not None and ln.refused != ln.refused_before:
            _take_refusals_back(cmd, ln, correction)
    # the database judges line by line whether the pieces were replaced: what is owed more comes first
    for ln in sorted(judged, key=lambda x: x.row.refused_qty + x.row.lost_qty - x.refused - x.wrong - x.lost):
        cmd.update(ln.row, received_qty=ln.received, refused_qty=ln.refused + ln.wrong, lost_qty=ln.lost)
    refused_more = {ln.row.serial_id for ln in judged if _refuse_more(cmd, ln)}
    verb = ("correct_delivery", "delivery_corrected") if correcting else ("confirm", "delivery_recorded")
    cmd.update(sh)  # always written: it raises the version, so nobody answers over an answer he has not seen
    cmd.record(
        sh,
        *verb,
        before=sh.state,
        reason=correction or "",
        old={"lines": before},
        new={"received_on": day.isoformat(), "lines": [_results(ln.row) for ln in judged]},
    )
    move_to(cmd, sh, _state_now(sh, correcting=correcting), correcting=correcting)
    answered = {ln.row.serial_id for ln in judged}
    for serial_id in sorted({sl.serial_id for sl in own.values()}):
        reopen = None
        if serial_id in refused_more:
            reopen = CloseoutCause.GOODS_REFUSED
        elif serial_id in lost_more:
            reopen = CloseoutCause.GOODS_LOST
        close = CloseoutCause.RESULT_CORRECTED if correcting and serial_id in answered else None
        follow(cmd, [serial_id], close=close, reopen=reopen)
    cmd.settle()
    return Outcome.of(sh)


def confirm_customer_receipt(
    caller: Caller,
    shipment_id: Any,
    *,
    received_on: Any,
    lines: Any,
    proof_document_revision_id: Any = None,
    receiver_name: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """What the customer received, refused or never got: totals per line so far, for some lines or all, as
    often as needed. Refused pieces open their return at once. The name is stored masked."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        return _deliver(
            cmd,
            shipment_id,
            received_on=received_on,
            lines=lines,
            proof_document_revision_id=proof_document_revision_id,
            receiver_name=receiver_name,
            expected_version=expected_version,
            correction=None,
        )

    return run("confirmCustomerReceipt", arguments, work)


def correct_customer_receipt(
    caller: Caller,
    shipment_id: Any,
    *,
    received_on: Any,
    lines: Any,
    reason: Any,
    proof_document_revision_id: Any = None,
    receiver_name: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """PROVISIONAL (N9-14): the warehouse manager alone replaces a recorded result, also by lower totals, with
    a reason. Not after RECONCILED, and not below what counted returns or replacements use already."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        return _deliver(
            cmd,
            shipment_id,
            received_on=received_on,
            lines=lines,
            proof_document_revision_id=proof_document_revision_id,
            receiver_name=receiver_name,
            expected_version=expected_version,
            correction=inputs.reason(reason),
        )

    return run("correctCustomerReceipt", arguments, work)


# ------------------------------------------------------------------------------------------- reconcile
def reconcile_shipment(
    caller: Caller,
    shipment_id: Any,
    *,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Every piece is received, refused or lost, and no return is open."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        sh = cmd.versioned(DispatchShipment, shipment_id, expected_version, field="shipment_id")
        edge(SHIPMENT_MACHINE, sh.state, ShipmentState.RECONCILED)
        mine = DispatchReturn.objects.filter(shipment_line__shipment=sh)
        if mine.exclude(state__in=[_S.CLOSED, _S.CANCELLED]).exists():
            refuse(R9.SHIPMENT_HAS_OPEN_RETURN, field="state")
        cmd.order_lines_of(sh.pk)
        rows = lines_of(sh)
        if any(sl.received_qty + sl.refused_qty + sl.lost_qty != sl.qty for sl in rows):
            refuse(R9.RECEIPT_QTY_MISMATCH, field="lines", detail="pieces are still on the way")
        before = sh.state
        cmd.step(SHIPMENT_MACHINE, sh, ShipmentState.RECONCILED)
        cmd.record(sh, "reconcile", "reconciled", before=before)
        follow(cmd, (sl.serial_id for sl in rows))
        cmd.settle()
        return Outcome.of(sh)

    return run("reconcileShipment", arguments, work)
