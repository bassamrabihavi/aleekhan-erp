"""Hold state for the start of production (agreed with PHASE_07, discovery 4.1).

A service call only, no HTTP operation. UNKNOWN blocks like ON_HOLD."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.product_identity.usecase import authorize
from platform_core.warehouse.models import LotQualityStatus, MaterialLot
from platform_core.warehouse.snapshots import STOCK_READ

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

    Lot: the quality status that PHASE_06 keeps, read with the permission of its own lot read.
    An unknown lot is UNKNOWN. Batch: always UNKNOWN until product holds and held units exist (PHASE_07), so
    nothing may start on this answer yet."""
    batch = inputs.optional_ident(work_batch_id, "work_batch_id")
    lot = inputs.optional_ident(material_lot_id, "material_lot_id")
    if (batch is None) == (lot is None):
        refuse(R8.INVALID, field="work_batch_id", detail="exactly one of batch and lot")
    if lot is None:
        return HoldState.UNKNOWN
    authorize(caller, STOCK_READ)
    status = MaterialLot.objects.filter(pk=lot).values_list("quality_status", flat=True).first()
    return _OF_LOT.get(status, HoldState.UNKNOWN) if status is not None else HoldState.UNKNOWN
