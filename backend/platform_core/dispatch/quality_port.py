"""The answers of the store to Quality (``quality.ports.StorePort``). ``PlatformCoreConfig.ready`` connects
them.

Quality asks while it holds the release record. Every pick, departure, move, count and issue of these pieces
takes that same record (0904, 0907), so the answer stays true until Quality commits. Nothing is locked here:
Quality locks the order, its batches, the release and the hold, we lock the balances after the release, and a
balance taken by Quality would only add a second way to wait for each other."""

from __future__ import annotations

import uuid

from platform_core.quality import ports

from . import partners


class StoreOfQuality:
    def free_in_store(self, release_record_id: uuid.UUID) -> int:
        return partners.free_in_store(release_record_id)

    def blocked_pieces_gone(self, blocked_goods_disposition_id: uuid.UUID) -> bool:
        return partners.blocked_pieces_gone(blocked_goods_disposition_id)


def connect() -> None:
    ports.connect(StoreOfQuality())
