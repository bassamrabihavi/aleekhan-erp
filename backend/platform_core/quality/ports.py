"""What Quality asks the finished-goods store (PHASE_09). PHASE_09 connects itself once at start-up
(``PlatformCoreConfig.ready``), like Quality at Production; Quality never imports ``dispatch``.

Both questions are asked while the caller holds the lock of the release record, so the answer stays true until
his transaction ends. **Not connected** (a branch without PHASE_09, or a test):

* :func:`blocked_pieces_gone` refuses (``UPSTREAM_PHASE_NOT_AVAILABLE``). Without the store nobody knows that
  pieces left, and nothing can have left it; the end of the decision would free pieces that still lie there.
* :func:`free_in_store` answers None and the decision stands on Quality's own count (``goods.in_store``), as
  before. A refusal would stop every decision on blocked goods, and no goods can leave without PHASE_09."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Protocol

from .refusals import R8, refuse


class StorePort(Protocol):
    def free_in_store(self, release_record_id: uuid.UUID) -> int:
        """Pieces in the good stock that are not picked and in no decision on blocked goods; the store knows
        every departure, also one without a permit."""
        ...

    def blocked_pieces_gone(self, blocked_goods_disposition_id: uuid.UUID) -> bool:
        """True when no piece of the release of this decision lies in the store any more, also none picked."""
        ...


_store: StorePort | None = None


def connect(store: StorePort) -> None:
    global _store
    _store = store


@contextmanager
def connected(store: StorePort | None) -> Iterator[None]:
    """Exactly ``store`` for the duration of the block (tests)."""
    global _store
    before, _store = _store, store
    try:
        yield
    finally:
        _store = before


def free_in_store(release_record_id: uuid.UUID) -> int | None:
    return None if _store is None else _store.free_in_store(release_record_id)


def blocked_pieces_gone(blocked_goods_disposition_id: uuid.UUID) -> bool:
    if _store is None:
        refuse(
            R8.UPSTREAM_PHASE_NOT_AVAILABLE,
            field="blocked_goods_disposition_id",
            detail="the store (PHASE_09) is not connected, so nobody can say that the pieces left",
        )
    return _store.blocked_pieces_gone(blocked_goods_disposition_id)
