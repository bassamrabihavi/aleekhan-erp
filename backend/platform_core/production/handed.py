"""What one line counted and accepted from another (REV-1003, REV-1017): how much of it the receiver may
still take in, that the sender keeps his hands off it, and how much of it may go back. The handover itself is
in ``transfers``."""

from __future__ import annotations

import uuid
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from typing import Any

from django.db.models import F, IntegerField, QuerySet
from django.db.models.functions import Coalesce

from .models import BatchLink, BatchOperation, BatchTransfer
from .refusals import R7, refuse
from .store import Store


def steps_to(s: Store, i: int, line_id: uuid.UUID, op: uuid.UUID | None = None) -> list[tuple[Any, Any]]:
    """Steps of the route that lead from another line to ``line_id`` (into ``op`` only, if given)."""
    rows = s.rows[i]
    return [
        (p, o)
        for p, o in s.book.batches[i].route.edges()
        if op in (None, o) and rows[o].line_id == line_id and rows[p].line_id not in (None, line_id)
    ]


def senders_of(s: Store, i: int, steps: list[tuple[Any, Any]]) -> set[uuid.UUID]:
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


def counted(batch_ids: Collection[uuid.UUID]) -> QuerySet[Any]:
    """What was counted and accepted of these batches: ``sets`` of each handover, without those sent back. The
    figure of one row may be negative (REV-1216); the sum between two lines never is."""
    rows = BatchTransfer.objects.filter(work_batch_id__in=batch_ids, status__in=("ACCEPTED", "SENT_BACK"))
    left = F("received_qty") - Coalesce(F("sent_back_qty"), 0)
    return rows.annotate(sets=Coalesce(left, 0, output_field=IntegerField()))


def _handed(s: Store, related: list[int], line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Sets of these batches that this line counted and accepted from ``sender``."""
    rows = counted([s.batches[b].pk for b in related]).filter(from_line_id=sender, to_line_id=line_id)
    return sum(rows.values_list("sets", flat=True))


def handed_left(s: Store, i: int, row: BatchOperation) -> int | None:
    """Units the operation may still take in from what was handed over; ``None``: nothing comes from another
    line."""
    line, o = row.line_id, row.opc_operation_id
    if line is None:
        return None
    senders = senders_of(s, i, steps_to(s, i, line, o))
    if not senders:
        return None
    related = _related(s, i)
    came = min(_handed(s, related, line, x) for x in senders)  # what one line did not send yet is missing
    used = sum(s.book.batches[b].intake(o) for b in related if s.rows[b][o].line_id == line)
    return came * s.book.batches[i].route.m[o] - used


def unused_sets(s: Store, i: int, line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Complete sets that ``line_id`` counted and accepted from ``sender`` and took into no operation yet. An
    operation that used more parts of a set than the others decides."""
    related = _related(s, i)
    left = came = _handed(s, related, line_id, sender)
    for o, m in {
        o: s.book.batches[b].route.m[o]
        for b in related
        for p, o in steps_to(s, b, line_id)
        if s.rows[b][p].line_id == sender
    }.items():
        used = sum(s.book.batches[b].intake(o) for b in related if s.rows[b][o].line_id == line_id)
        left = min(left, (came * m - used) // m)
    return max(left, 0)


def left_by_sent_back(s: Store, i: int, line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Sets that the counts sent back between the two lines left with the receiving line, because they were
    used then. None of these counts is sent back again, so the next one takes what became free of them."""
    rows = counted([s.batches[b].pk for b in _related(s, i)])
    rows = rows.filter(from_line_id=sender, to_line_id=line_id, status="SENT_BACK")
    return sum(rows.values_list("sets", flat=True))


def to_recount(s: Store, i: int, line_id: uuid.UUID, sender: uuid.UUID) -> BatchTransfer | None:
    """The oldest count between the two lines that was sent back and not counted again yet."""
    again = BatchTransfer.objects.filter(recount_of__isnull=False).exclude(
        status__in=("DISPUTED", "WITHDRAWN")
    )
    rows = BatchTransfer.objects.filter(
        work_batch_id__in=[s.batches[b].pk for b in _related(s, i)],
        from_line_id=sender,
        to_line_id=line_id,
        status="SENT_BACK",
    )
    return rows.exclude(pk__in=again.values("recount_of_id")).order_by("sent_back_at", "pk").first()


def _made(s: Store, b: int, line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Complete sets of batch ``b`` that ``sender`` made for ``line_id``, handed over or not. A set that the
    receiving line spoiled had come over and still counts, otherwise its replacement could never follow."""
    sent = [e for e in steps_to(s, b, line_id) if s.rows[b][e[0]].line_id == sender]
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


def free_sets(s: Store, i: int, line_id: uuid.UUID, sender: uuid.UUID) -> int:
    """Complete sets of the batch that ``sender`` made for ``line_id`` and did not hand over yet."""
    related = _related(s, i)
    made = sum(_made(s, b, line_id, sender) for b in related)
    return min(_made(s, i, line_id, sender), made - _handed(s, related, line_id, sender))


@contextmanager
def keeps_handed(s: Store, i: int, op: uuid.UUID) -> Iterator[None]:
    """Around an action on ``op`` that may take good units away: what another line counted and accepted from
    the line of ``op`` stays (REV-1003). A count that did not fall is never refused."""
    line, related = s.rows[i][op].line_id, _related(s, i)
    rows = counted([s.batches[b].pk for b in related]).filter(from_line_id=line, sets__gt=0)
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


def not_handed_over(s: Store, i: int, batch_operation_ids: Collection[uuid.UUID]) -> None:
    """Before these steps change their line: the count that one line accepted from another belongs to the two
    lines, so neither end of such a step moves away from it (REV-1017)."""
    rows, related = s.rows[i], _related(s, i)
    for p, o in s.book.batches[i].route.edges():
        ends, sender, receiver = {rows[p].pk, rows[o].pk}, rows[p].line_id, rows[o].line_id
        if sender is None or receiver is None or sender == receiver or not ends & set(batch_operation_ids):
            continue
        if _handed(s, related, receiver, sender) > 0:
            refuse(R7.UNITS_HANDED_OVER, detail="a line counted and accepted units between these steps")


def within_handed(s: Store, i: int, row: BatchOperation) -> None:
    """After the engine took units in: not more than the line received."""
    left = handed_left(s, i, row)
    if left is not None and left < 0:
        refuse(R7.TRANSFER_NOT_RECEIVED, field="qty", detail="more than this line counted and accepted")
