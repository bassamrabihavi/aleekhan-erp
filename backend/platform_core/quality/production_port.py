"""The answers of Quality to Production (``production.ports.QualityPort``), connected once at start-up by
``PlatformCoreConfig.ready``. A thin adapter: the rules are in :mod:`.services`.

Lock order: ``qc_release`` locks the release record. Production calls it after the work order and all batches,
so the order P08-INV-27 holds, and the receivable quantity is read under that lock."""

from __future__ import annotations

import uuid
from typing import Final

from platform_core.authz.policy import Caller
from platform_core.production import ports
from platform_core.production.start import Hold

from .services import holds, releases, returns

RIGHTS: Final = ports.QualityRights(
    decide="quality.qc_disposition.decide",
    reverse="quality.qc_disposition.reverse",
    hand_over="quality.blocked_goods.hand_over",  # proposed only: neither seeded nor granted
)


class QualityOfProduction:
    @property
    def rights(self) -> ports.QualityRights:
        return RIGHTS

    def qc_release(self, qc_release_id: uuid.UUID) -> ports.QcRelease | None:
        return releases.qc_release(qc_release_id)

    def goods_decision(self, disposition_id: uuid.UUID) -> tuple[ports.GoodsDecision, ...]:
        return returns.goods_decision(disposition_id)

    def quality_hold_state(
        self,
        caller: Caller,
        *,
        work_batch_id: uuid.UUID | None = None,
        material_lot_id: uuid.UUID | None = None,
    ) -> Hold:
        state = holds.quality_hold_state(caller, work_batch_id=work_batch_id, material_lot_id=material_lot_id)
        return Hold(state.value)


def connect() -> None:
    ports.connect(quality=QualityOfProduction())
