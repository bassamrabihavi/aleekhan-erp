"""Moving goods between locations and handing blocked goods over. The answer is the ``transaction_id`` of the
ledger entries (``stock_reads.get_posting``); a balance is never written here."""

from __future__ import annotations

import uuid
from typing import Any

from django.db.models import Sum

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.quality.product_models import QualityBlockedGoodsDisposition, QualityReleaseRecord

from .. import inputs, partners
from ..commands import Command, Outcome, run
from ..models import FgLocation, FgLocationKind, FgLocationStatus
from ..refusals import R9, refuse
from ..stock_models import FgStockBalance, FgStockLedgerEntry
from .receipts import release_state


def _there(release: QualityReleaseRecord, location: FgLocation, qty: int) -> None:
    """The place holds so many pieces of the release that nobody picked."""
    b = FgStockBalance.objects.filter(qc_release=release, location=location).first()
    if b is None or b.on_hand_qty - b.picked_qty < qty:
        refuse(R9.STOCK_NOT_AVAILABLE, field="qty", detail="fewer unpicked pieces lie there")


def _posted(entry: FgStockLedgerEntry) -> Outcome:
    return Outcome(entry.transaction_id, entry.kind, 1)


def _facts(e: FgStockLedgerEntry, **more: Any) -> tuple[str, dict[str, Any]]:
    ids = {"id": e.transaction_id, "qc_release_id": e.qc_release_id, "serial_id": e.serial_id}
    return "fg.stock", {**ids, "kind": e.kind, **more}


def move_stock(
    caller: Caller,
    *,
    serial_id: Any,
    qc_release_id: Any,
    from_location_id: Any,
    to_location_id: Any,
    qty: Any,
    reason: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Unpicked goods of one release. Out of QUARANTINE only while the release is ACTIVE. Goods under a return
    have no release, so they cannot be named here (INV-09-10)."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        n, why = inputs.number(qty, field="qty"), inputs.reason(reason)
        serial = inputs.uid(serial_id, field="serial_id")
        pk = inputs.uid(qc_release_id, field="qc_release_id")
        src = inputs.uid(from_location_id, field="from_location_id")
        dst = inputs.uid(to_location_id, field="to_location_id")
        if src == dst:
            refuse(R9.INVALID, field="to_location_id", detail="the same location")
        rel = cmd.lock_all(QualityReleaseRecord, [pk])[pk]
        if rel.serial_id != serial:
            refuse(R9.INVALID, field="serial_id", detail="not the serial of the release")
        places = cmd.lock_all(FgLocation, [src, dst])
        if rel.state != "ON_HOLD" or places[src].kind == FgLocationKind.QUARANTINE:
            release_state(rel)
        if places[dst].status != FgLocationStatus.ACTIVE:
            refuse(R9.STATE_NOT_ALLOWED, field="to_location_id", detail="the location is retired")
        _there(rel, places[src], n)
        entry = cmd.post(
            "MOVE",
            rel,
            n,
            transaction_id=uuid.uuid4(),
            from_location=places[src],
            to_location=places[dst],
            reason=why,
        )
        cmd.record(
            entry,
            "move",
            "moved",
            what=_facts(entry, from_location_id=src, to_location_id=dst),
            reason=why,
            new={"qty": n},
        )
        return _posted(entry)

    return run("moveFgStock", arguments, work)


def issue_blocked_stock(
    caller: Caller,
    *,
    qc_disposition_id: Any,
    location_id: Any,
    qty: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Blocked goods leave the store to rework or scrap, as QC decided and at most that many (INV-09-12).
    Quality hears the total and Production opens the batch, in this transaction."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        n = inputs.number(qty, field="qty")
        pk = inputs.uid(qc_disposition_id, field="qc_disposition_id")
        place = inputs.uid(location_id, field="location_id")
        of = QualityBlockedGoodsDisposition.objects.select_related("release_record").filter(pk=pk).first()
        if of is None:
            raise NotFound()
        cmd.goods(of.release_record.work_batch_id)
        rel = cmd.lock_all(QualityReleaseRecord, [of.release_record_id])[of.release_record_id]
        of.refresh_from_db()  # under the lock of the release, which every change of the decision takes
        if of.state in ("ISSUED", "ENDED"):
            refuse(R9.STATE_NOT_ALLOWED, field="qc_disposition_id", detail=f"the decision is {of.state}")
        entries = FgStockLedgerEntry.objects.filter(blocked_disposition=of)
        total = n + (entries.aggregate(s=Sum("qty"))["s"] or 0)
        if total > of.quantity:
            refuse(R9.DISPOSITION_QTY_EXCEEDED, field="qty", detail="more than QC decided")
        loc = cmd.lock_all(FgLocation, [place])[place]
        _there(rel, loc, n)
        entry = cmd.post(
            f"ISSUE_{of.kind}",
            rel,
            n,
            transaction_id=uuid.uuid4(),
            from_location=loc,
            blocked_disposition=of,
        )
        partners.hand_over(cmd, of.pk, total)
        cmd.record(
            entry,
            "issue_blocked",
            "issued_blocked",
            what=_facts(entry, qc_disposition_id=of.pk, from_location_id=place),
            new={"qty": n},
        )
        cmd.settle()
        return _posted(entry)

    return run("issueBlockedStock", arguments, work)
