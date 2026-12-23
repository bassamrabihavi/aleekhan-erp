"""Handover of a batch to another line, and its count by the receiver (07.3 part B, discovery sections 8, 9).

The operations of the batch stand on their lines already (``batches.assign_batch_line``). A handover covers
the steps that lead from another line to the receiving one, in complete sets: the scarcest part limits. The
receiving line takes in only what its receiver counted and accepted (:func:`handed_left`), and the sending
line keeps what was accepted: no undo and no scrap of it there (:func:`keeps_handed`, REV-1003).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork

from . import ports
from .batches import active_line, find_batch
from .book import pieces
from .models import BatchLink, BatchOperation, BatchTransfer, ProductionPosting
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


# --------------------------------------------------------------------------------------- what was handed over
def _steps(s: Store, i: int, line_id: uuid.UUID, op: uuid.UUID | None = None) -> list[tuple[Any, Any]]:
    """Steps of the route that lead from another line to ``line_id`` (into ``op`` only, if given)."""
    rows = s.rows[i]
    return [
        (p, o)
        for p, o in s.book.batches[i].route.edges()
        if op in (None, o) and rows[o].line_id == line_id and rows[p].line_id not in (None, line_id)
    ]


def _senders(s: Store, i: int, steps: list[tuple[Any, Any]]) -> set[uuid.UUID]:
    return {line for p, _ in steps if (line := s.rows[i][p].line_id) is not None}


def _related(s: Store, i: int) -> list[int]:
    """The batch and every batch it was split from, split into or merged with. A handover is counted before a
    split or a merge, so the count belongs to all of them together."""
    pairs = BatchLink.objects.filter(work_order_id=s.order.pk, kind__in=("SPLIT", "MERGE"))
    links = [set(p) for p in pairs.values_list("source_batch_id", "target_batch_id")]
    found, before = {s.batches[i].pk}, 0
    while len(found) > before:
        before = len(found)
        for link in links:
            if link & found:
                found |= link
    return [n for n, b in enumerate(s.batches) if b.pk in found]


def _handed(s: Store, related: list[int], line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Sets of these batches that this line counted and accepted from ``sender``."""
    rows = BatchTransfer.objects.filter(
        work_batch_id__in=[s.batches[b].pk for b in related],
        from_line_id=sender,
        to_line_id=line_id,
        status="ACCEPTED",
    )
    return sum(q or 0 for q in rows.values_list("received_qty", flat=True))


def handed_left(s: Store, i: int, row: BatchOperation) -> int | None:
    """Units the operation may still take in from what was handed over; ``None``: nothing comes from another
    line."""
    line, o = row.line_id, row.opc_operation_id
    if line is None:
        return None
    senders = _senders(s, i, _steps(s, i, line, o))
    if not senders:
        return None
    related = _related(s, i)
    came = min(_handed(s, related, line, x) for x in senders)  # what one line did not send yet is missing
    used = sum(s.book.batches[b].intake(o) for b in related if s.rows[b][o].line_id == line)
    return came * s.book.batches[i].route.m[o] - used


def _made(s: Store, b: int, line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Complete sets of batch ``b`` that ``sender`` made for ``line_id``, handed over or not. A set that the
    receiving line spoiled had come over and still counts, otherwise its replacement could never follow."""
    sent = [e for e in _steps(s, b, line_id) if s.rows[b][e[0]].line_id == sender]
    if not sent:
        return 0
    book, batch = s.book, s.book.batches[b]
    lost = dict.fromkeys(sent, 0)
    for e in book.entries:
        if e.withdrawn and e.reverses is None and e.id not in book.reversed and book.current(e.batch).id == b:
            for edge in set(e.withdrawn) & set(sent):
                lost[edge] += e.qty if s.rows[b][e.op].line_id == line_id else 0
    out, m = batch.out, batch.route.m
    return min((out(p) - batch.withdrawn[(p, o)] + lost[(p, o)]) // m[p] for p, o in sent)


def _free_sets(s: Store, i: int, line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Complete sets of the batch that ``sender`` made for ``line_id`` and did not hand over yet."""
    related = _related(s, i)
    made = sum(_made(s, b, line_id, sender) for b in related)
    return min(_made(s, i, line_id, sender), made - _handed(s, related, line_id, sender))


@contextmanager
def keeps_handed(s: Store, i: int, op: uuid.UUID) -> Iterator[None]:
    """Around an action on ``op`` that may take good units away: what another line counted and accepted from
    the line of ``op`` stays (REV-1003). A count that did not fall is never refused."""
    line, related = s.rows[i][op].line_id, _related(s, i)
    rows = BatchTransfer.objects.filter(
        work_batch_id__in=[s.batches[b].pk for b in related], from_line_id=line, status="ACCEPTED"
    )
    lines = list(rows.order_by("to_line_id").values_list("to_line_id", flat=True).distinct())
    if line is None or not lines:
        yield
        return
    before = [sum(_made(s, b, to, line) for b in related) for to in lines]
    yield
    for to, old in zip(lines, before, strict=True):
        new = sum(_made(s, b, to, line) for b in related)
        if new < old and new < _handed(s, related, to, line):
            refuse(R7.UNITS_HANDED_OVER, detail="another line counted and accepted these units")


def within_handed(s: Store, i: int, row: BatchOperation) -> None:
    """After the engine took units in: not more than the line received."""
    left = handed_left(s, i, row)
    if left is not None and left < 0:
        refuse(R7.TRANSFER_NOT_RECEIVED, field="qty", detail="more than this line counted and accepted")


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
        lines = _senders(s, i, _steps(s, i, to.pk))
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
        free = _free_sets(s, i, to.pk, mine[0])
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
            if counted > _free_sets(s, i, row.to_line_id, row.from_line_id):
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
