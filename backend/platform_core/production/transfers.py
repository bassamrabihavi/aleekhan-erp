"""Handover of a batch to another line, and its count by the receiver (07.3 part B, discovery sections 8, 9).

The operations of the batch stand on their lines already (``batches.assign_batch_line``). A handover covers
the steps that lead from another line to the receiving one, in complete sets: the scarcest part limits. The
receiving line takes in only what its receiver counted and accepted (:func:`handed_left`), and the sending
line keeps what was accepted: no undo and no scrap of it there (:func:`keeps_handed`, REV-1003).
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork

from . import ports
from .batches import active_line, find_batch
from .book import pieces
from .handed import free_sets, senders_of, steps_to
from .models import BatchTransfer, ProductionPosting
from .p7common import (
    authorize,
    batch_scope,
    changing,
    check_version,
    edge7,
    grants_on,
    has_action,
    line_scope,
    not_same,
    once,
    reason7,
    record7,
    text7,
    uuid7,
)
from .refusals import R7, refuse
from .start import Hold
from .store import Store

PROPOSE: Final = "production.transfer.propose"
RECEIVE: Final = "production.transfer.receive"
_TABLE: Final = "production_batch_transfer"


def not_on_hold(caller: Caller, work_batch_id: uuid.UUID) -> None:
    """A hold of Quality on the batch or on one of its material lots stops handing the batch on, to another
    line and to Quality; an unknown state stops it as well (discovery 8.1, REV-1004)."""
    batch, lots = ports.batch_hold(caller, work_batch_id), ports.lot_holds(caller, work_batch_id)
    if batch == Hold.ON_HOLD:
        refuse(R7.BATCH_ON_QUALITY_HOLD)
    if Hold.ON_HOLD in lots:
        refuse(R7.LOT_ON_QUALITY_HOLD)
    if any(h != Hold.CLEAR for h in (batch, *lots)):
        refuse(R7.QUALITY_HOLD_UNKNOWN)


# ------------------------------------------------------------------------------------------- commands
def _event(
    uow: UnitOfWork, t: BatchTransfer, verb: str, event: str, before: str = "", reason: str = ""
) -> None:
    t.refresh_from_db()
    record7(
        uow,
        "production.transfer",
        verb,
        event,
        t,
        {"batch_transfer_id": t.pk, "work_batch_id": t.work_batch_id, "status": t.status},
        before={"status": before} if before else None,
        after={"status": t.status, "proposed_qty": t.proposed_qty, "received_qty": t.received_qty},
        reason=reason,
    )


def propose_transfer(
    caller: Caller,
    work_batch_id: Any,
    *,
    to_line_id: Any,
    qty: Any,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> BatchTransfer:
    """``qty`` complete sets go to ``to_line_id``. The sending line follows from the route; when several lines
    send, it is the one the caller answers for."""
    batch = find_batch(caller, PROPOSE, work_batch_id)
    to = active_line(to_line_id, field="to_line_id")

    def act(uow: UnitOfWork, posting: ProductionPosting) -> BatchTransfer:
        s = Store(batch.work_order_id)
        i = s.batch_no(batch.pk)
        s.book._live(i)
        lines = senders_of(s, i, steps_to(s, i, to.pk))
        if not lines:
            refuse(
                R7.INVALID, field="to_line_id", detail="no work of this batch goes from another line to it"
            )
        mine = []
        for line in lines:
            try:
                grants_on(caller, PROPOSE, line_scope(line))
            except NotFound:
                continue
            mine.append(line)
        if not mine:
            raise NotFound()
        if len(mine) > 1:
            refuse(
                R7.INVALID, field="to_line_id", detail="several lines send; the supervisor of one hands over"
            )
        free = free_sets(s, i, to.pk, mine[0])
        if pieces(qty) > free:
            refuse(R7.COMPLETE_SETS_EXCEEDED, field="qty")
        not_on_hold(caller, batch.pk)
        row = BatchTransfer.objects.create(
            pk=posting.pk,
            work_batch=batch,
            from_line_id=mine[0],
            to_line=to,
            proposed_qty=qty,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
        )
        _event(uow, row, "propose", "proposed")
        return row

    return once(
        caller,
        command="proposeBatchTransfer",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={"work_batch_id": str(batch.pk), "to_line_id": str(to.pk), "qty": qty},
        may=lambda: authorize(caller, PROPOSE, batch_scope(batch.pk)),
        act=act,
        again=lambda posting: BatchTransfer.objects.get(pk=posting.pk),
        request_id=request_id,
    )


def _find(caller: Caller, action: str, batch_transfer_id: Any, line: str) -> BatchTransfer:
    has_action(caller, action)
    rows = BatchTransfer.objects.select_related("work_batch")
    row = rows.filter(pk=uuid7(batch_transfer_id, field="batch_transfer_id")).first()
    if row is None:
        raise NotFound()
    authorize(caller, action, line_scope(getattr(row, line)))
    return row


def receive_transfer(
    caller: Caller,
    batch_transfer_id: Any,
    *,
    received_qty: Any,
    expected_version: int,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> BatchTransfer:
    """The receiver counts. The same number accepts; another one is a dispute, and nothing was handed over
    until the count of the sender is corrected and handed over again. What the sender took back meanwhile,
    or what no longer goes to this line, is not accepted: he withdraws the handover (REV-1003)."""
    row = _find(caller, RECEIVE, batch_transfer_id, "to_line_id")
    counted, text = pieces(received_qty, field="received_qty", minimum=0), text7(note, field="note")

    def may() -> None:
        authorize(caller, RECEIVE, line_scope(row.to_line_id))

    with changing(caller, row.work_batch.work_order_id, may, request_id) as uow:
        row.refresh_from_db()
        check_version(row, expected_version)
        new = "ACCEPTED" if counted == row.proposed_qty else "DISPUTED"
        edge7(_TABLE, row.status, new)
        not_same(caller, row.proposed_by_id, R7.RECEIVER_IS_SENDER)
        not_on_hold(caller, row.work_batch_id)
        if new == "ACCEPTED":
            s = Store(row.work_batch.work_order_id)
            i = s.batch_no(row.work_batch_id)
            s.book._live(i)
            if counted > free_sets(s, i, row.to_line_id, row.from_line_id):
                refuse(
                    R7.COMPLETE_SETS_EXCEEDED,
                    field="received_qty",
                    detail="these units are not there any more",
                )
        BatchTransfer.objects.filter(pk=row.pk).update(
            status=new,
            received_qty=counted,
            received_by_id=caller.user_id,
            decided_at=Now(),
            note=text,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _event(uow, row, "receive", "received", "PROPOSED")
    return row


def withdraw_transfer(
    caller: Caller,
    batch_transfer_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> BatchTransfer:
    row = _find(caller, PROPOSE, batch_transfer_id, "from_line_id")
    why = reason7(reason)

    def may() -> None:
        authorize(caller, PROPOSE, line_scope(row.from_line_id))

    with changing(caller, row.work_batch.work_order_id, may, request_id) as uow:
        row.refresh_from_db()
        check_version(row, expected_version)
        edge7(_TABLE, row.status, "WITHDRAWN")
        BatchTransfer.objects.filter(pk=row.pk).update(
            status="WITHDRAWN", updated_by_id=caller.user_id, updated_at=Now()
        )
        _event(uow, row, "withdraw", "withdrawn", "PROPOSED", reason=why)
    return row
