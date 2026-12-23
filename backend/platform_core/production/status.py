"""States that follow from the quantities (discovery section 8): batch, work order, closing, line rule.

Nothing here is stored by hand: the services write the derived state after every posting and check the change
against ``machines``. Attainable = what can still become finished; finished = what finished goods may receive.
"""

from __future__ import annotations

from collections.abc import Collection, Hashable
from enum import StrEnum

from .book import Batch, BatchKind, Bucket, OrderBook, RequestState, SourceKind
from .policy import Policy
from .refusals import R7, refuse
from .route import OpId


class BatchState(StrEnum):
    PLANNED = "PLANNED"
    MATERIAL_READY = "MATERIAL_READY"
    CUTTING = "CUTTING"
    WORK_IN_PROGRESS = "WORK_IN_PROGRESS"
    QC_PENDING = "QC_PENDING"
    QC_RELEASED = "QC_RELEASED"
    REWORK = "REWORK"
    HOLD = "HOLD"
    FG_RECEIVED = "FG_RECEIVED"
    SCRAPPED = "SCRAPPED"
    MERGED = "MERGED"
    CANCELLED = "CANCELLED"


class OrderState(StrEnum):
    DRAFT = "DRAFT"
    RELEASED = "RELEASED"
    IN_PROGRESS = "IN_PROGRESS"
    ON_HOLD = "ON_HOLD"
    COMPLETED = "COMPLETED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


def batch_state(
    book: OrderBook, batch: int, *, material_accepted: bool = False, cutting: Collection[OpId] = ()
) -> BatchState:
    """The state of a batch; ``cutting`` = its cutting operations. The most restrictive state at the final
    gate wins (HOLD, then REWORK). Units held at an earlier gate stop starts (``start``), not the state."""
    b = book.batch(batch)
    if b.merged_into is not None:
        return BatchState.MERGED
    gate, can = b.route.final, b.potential()
    if b.attainable == 0:
        return BatchState.SCRAPPED
    if b.out(gate) == can[gate]:  # everything that can still come was released
        gone = book.dealt_with(batch)
        return BatchState.FG_RECEIVED if gone == b.finished == b.attainable else BatchState.QC_RELEASED
    if b.qty(gate, Bucket.QC_HELD):
        return BatchState.HOLD
    if b.qty(gate, Bucket.REWORK):
        return BatchState.REWORK
    if b.intake(gate) - b.qty(gate, Bucket.SCRAP) == can[gate]:
        return BatchState.QC_PENDING
    used = {o for o in b.route.order if b.intake(o)}
    if used - set(cutting):
        return BatchState.WORK_IN_PROGRESS
    if used:
        return BatchState.CUTTING
    return BatchState.MATERIAL_READY if material_accepted else BatchState.PLANNED


def _standard(book: OrderBook) -> list[Batch]:
    return [b for b in book.batches if b.kind == BatchKind.STANDARD and b.merged_into is None]


def lost_after_receipt(book: OrderBook) -> int:
    """Units whose receipt was wrong and reversed and that ended as scrap (DEC-146 (a)): they were never
    delivered. Units still in rework there count as possible. The settlement must lead back to a STANDARD
    batch over reversed receipts only: goods of a customer return or of blocked stock *were* received."""

    def never_delivered(b: Batch) -> bool:
        while b.source_kind == SourceKind.RECEIPT_REVERSED and b.source_batch is not None:
            b = book.batches[b.source_batch]
        return b.kind == BatchKind.STANDARD

    settled = (b for b in book.batches if b.source_kind == SourceKind.RECEIPT_REVERSED)
    return sum(b.planned - b.attainable for b in settled if never_delivered(b))


def short_qty(book: OrderBook) -> int:
    """What the order can no longer deliver; quantity without a batch counts as short until it has one."""
    return book.quantity - sum(b.attainable for b in _standard(book)) + lost_after_receipt(book)


def is_complete(book: OrderBook) -> bool:
    """Every STANDARD batch finished all it can and no replacement waits for a decision. An order with
    quantity that was never put into a batch is not complete."""
    waiting = any(q.state == RequestState.REQUESTED for q in book.replacements)
    done = all(b.finished == b.attainable for b in _standard(book))
    return book.batched == book.quantity and done and not waiting


def order_state(book: OrderBook, stored: OrderState) -> OrderState:
    """The state after a posting. DRAFT, ON_HOLD and CANCELLED change only by their own command."""
    if stored in (OrderState.DRAFT, OrderState.ON_HOLD, OrderState.CANCELLED):
        return stored
    if book.closed:
        return OrderState.CLOSED
    if is_complete(book):
        return OrderState.COMPLETED
    started = any(book.batches[e.batch].kind == BatchKind.STANDARD for e in book.entries)
    return OrderState.IN_PROGRESS if started else OrderState.RELEASED


def close_order(
    book: OrderBook, stored: OrderState, *, open_material_returns: bool, short_reason: str = ""
) -> None:
    """``closeWorkOrder``: complete, every finished unit received or settled, nothing
    open; a shortage needs a reason, also one of goods lost after a wrong receipt (DEC-146 (a))."""
    if order_state(book, stored) != OrderState.COMPLETED:
        refuse(R7.WORK_ORDER_NOT_SETTLED, field="status")
    if open_material_returns or any(book.receivable(b.id) for b in _standard(book)):
        refuse(R7.WORK_ORDER_NOT_SETTLED)
    if short_qty(book) and not short_reason.strip():
        refuse(R7.REQUIRED, field="reason", detail="the order is short")
    book.closed = True


def check_line(
    policy: Policy, line: Hashable, lines_in_use: Collection[Hashable], *, split_approved: bool
) -> None:
    """P07-INV-07: one operation of a work order runs on a second line only under an approved line split.
    ``lines_in_use`` = lines of the same operation in the other live STANDARD batches of the order."""
    if set(lines_in_use) <= {line}:
        return
    policy.require("DEC-114")
    if not split_approved:
        refuse(R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL, field="line_id")
