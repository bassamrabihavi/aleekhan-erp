"""Lock order of PHASE_07 (REV-0916). Every service takes its row locks in the order :func:`lock_order`
returns:

1. the work orders, then 2. **all** work batches it reads or changes, each group by ascending id, 3. the QC
release, 4. the stock balance (3 and 4 belong to PHASE_08 / 09, after the call into Production).

Two batches are taken by split and merge, and by ``open_returned_goods_rework``, which locks the **source**
batch although it posts nothing there: otherwise it could pass a receipt reversal or a second call
(P07-INV-17). The new batch of a split needs no lock, nobody else can see it. ``reverse_fg_receipt`` locks
the batch of the receipt.

The receipt row needs no lock of its own: a receipt belongs to one batch for ever, and receiving, reversing a
receipt, settling a reversed one (RECEIPT_REVERSED) and reversing the disposition all lock that batch first.

The work order row is taken for update by every posting: its state depends on all its batches.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Final

ORDER_TABLE: Final = "production_work_order"
BATCH_TABLE: Final = "production_work_batch"


def lock_order(
    *, work_order_ids: Iterable[uuid.UUID] = (), work_batch_ids: Iterable[uuid.UUID] = ()
) -> tuple[tuple[str, uuid.UUID], ...]:
    """``(table, id)`` in the order of locking, each row once. UUIDs compare as PostgreSQL sorts them."""
    orders = tuple((ORDER_TABLE, i) for i in sorted(set(work_order_ids)))
    return orders + tuple((BATCH_TABLE, i) for i in sorted(set(work_batch_ids)))
