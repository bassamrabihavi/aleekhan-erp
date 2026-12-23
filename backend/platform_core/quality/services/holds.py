"""Hold state for the start of production (agreed with PHASE_07, discovery 4.1).

A service call only, no HTTP operation. UNKNOWN blocks like ON_HOLD."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.warehouse.models import LotQualityStatus
from platform_core.warehouse.reads import lot_quality_status

from .. import inputs
from ..refusals import R8, refuse


class HoldState(StrEnum):
    CLEAR = "CLEAR"
    ON_HOLD = "ON_HOLD"
    UNKNOWN = "UNKNOWN"


_OF_LOT: Final[Mapping[str, HoldState]] = {
    LotQualityStatus.RELEASED: HoldState.CLEAR,
    LotQualityStatus.QUARANTINE: HoldState.ON_HOLD,
    LotQualityStatus.ON_HOLD: HoldState.ON_HOLD,
    LotQualityStatus.REJECTED: HoldState.ON_HOLD,
}


def quality_hold_state(
    caller: Caller, *, work_batch_id: Any = None, material_lot_id: Any = None
) -> HoldState:
    """CLEAR, ON_HOLD or UNKNOWN for exactly one batch or lot; never a reason text.

    Lot: the public read of PHASE_06 (``warehouse.reads``), with its permission ``qa.material_hold.read``.
    An active hold wins over a status that says released. An unknown lot is UNKNOWN.
    Batch: always UNKNOWN until product holds and held units exist, so nothing may start on it yet."""
    batch = inputs.optional_ident(work_batch_id, "work_batch_id")
    lot = inputs.optional_ident(material_lot_id, "material_lot_id")
    if (batch is None) == (lot is None):
        refuse(R8.INVALID, field="work_batch_id", detail="exactly one of batch and lot")
    if lot is None:
        return HoldState.UNKNOWN
    try:
        facts = lot_quality_status(caller, material_lot_id=lot)
    except NotFound:
        return HoldState.UNKNOWN
    if facts.has_active_hold:
        return HoldState.ON_HOLD
    return _OF_LOT.get(facts.quality_status, HoldState.UNKNOWN)
