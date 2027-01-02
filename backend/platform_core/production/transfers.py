"""Handover of a batch to another line, and its count by the receiver (07.3 part B, discovery sections 8, 9).

The operations of the batch stand on their lines already (``batches.assign_batch_line``). A handover covers
the steps that lead from another line to the receiving one, in complete sets: the scarcest part limits. The
receiving line takes in only what its receiver counted and accepted (:func:`handed_left`), and the sending
line keeps what was accepted: no undo and no scrap of it there (:func:`keeps_handed`, REV-1003).

A count that both sides confirmed and that was wrong all the same (DEC-158 (a), provisional
by the two-hour rule, switched in ``policy.PROVISIONAL``): the receiving line sends back what it did not use
(:func:`send_back_transfer`), the sender counts and hands over again, the receiver counts anew. Both first
figures stay in their row; the new handover names it in ``recount_of``.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork

from . import ports
from .batches import active_line, find_batch
from .book import pieces
from .handed import free_sets, left_by_sent_back, senders_of, steps_to, to_recount, unused_sets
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
    policy_in_force,
    reason7,
    record7,
    text7,
    uuid7,
)
from .refusals import R7, SEND_BACK, refuse
from .shiftread import own_turn, shift_of, turn_of
from .start import Hold
from .store import Store

PROPOSE: Final = "production.transfer.propose"
RECEIVE: Final = "production.transfer.receive"
CORRECT: Final = "production.ledger.reverse"  # the right to correct (DEC-117 (a)); a count sent back is one
_TABLE: Final = "production_batch_transfer"


def not_on_hold(caller: Caller, work_batch_id: uuid.UUID) -> None:
    """A hold of Quality on the batch or on one of its material lots stops handing the batch on, to another
    line and to Quality; an unknown state stops it as well (discovery 8.1, REV-1004)."""
    material = ports.material_states([work_batch_id])[work_batch_id]
    batch, lots = ports.batch_hold(caller, work_batch_id), ports.lot_holds(caller, [material])(material)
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
        after={
            "status": t.status,
            "proposed_qty": t.proposed_qty,
            "received_qty": t.received_qty,
            "sent_back_qty": t.sent_back_qty,
            "recount_of": None if t.recount_of_id is None else str(t.recount_of_id),
        },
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
    send, it is the one the caller answers for. After a count was sent back, this is the new count: it names
    the oldest one between the two lines that waits for it."""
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
            recount_of=to_recount(s, i, to.pk, mine[0]),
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


def send_back_transfer(
    caller: Caller,
    batch_transfer_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> BatchTransfer:
    """The count both sides confirmed was wrong: every set the receiving line did not use yet goes back to the
    sender, who counts again. The server says how many, under the lock of the order, so nothing is used and
    sent back at once.

    A set that stayed because it was used, and whose entry the receiving line took back afterwards, goes with
    the next count that is sent back between the two lines (REV-1216); ``sent_back_qty`` may then be more
    than that count.

    It corrects a record, so the turn is that of every correction (DEC-117 (a), DEC-154), by the shift of the
    receiving line that holds the count. Like an undo it is allowed under a hold of Quality."""
    row, why = _find(caller, CORRECT, batch_transfer_id, "to_line_id"), reason7(reason)

    def may() -> None:
        authorize(caller, CORRECT, line_scope(row.to_line_id))

    with changing(caller, row.work_batch.work_order_id, may, request_id) as uow:
        policy_in_force().require(SEND_BACK)
        row.refresh_from_db()
        check_version(row, expected_version)
        edge7(_TABLE, row.status, "SENT_BACK")
        not_same(caller, row.proposed_by_id, R7.RECEIVER_IS_SENDER)
        assert row.decided_at is not None and row.received_qty is not None  # ck_..._received
        turn = turn_of(shift_of(row.to_line_id, row.decided_at), db_now())
        own_turn(caller, CORRECT, line_scope(row.to_line_id), turn)
        s = Store(row.work_batch.work_order_id)
        i = s.batch_no(row.work_batch_id)
        if s.book.closed and row.work_batch.kind == "STANDARD":
            refuse(R7.WORK_ORDER_CLOSED)
        lines = (row.to_line_id, row.from_line_id)
        back = min(row.received_qty + left_by_sent_back(s, i, *lines), unused_sets(s, i, *lines))
        if back < 1:
            refuse(R7.TRANSFER_UNITS_USED, detail="the receiving line used all of it already")
        BatchTransfer.objects.filter(pk=row.pk).update(
            status="SENT_BACK",
            sent_back_qty=back,
            sent_back_by_id=caller.user_id,
            sent_back_at=Now(),
            send_back_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _event(uow, row, "send_back", "sent_back", "ACCEPTED", reason=why)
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
