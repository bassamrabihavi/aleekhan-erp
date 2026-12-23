"""Public read-only warehouse facts for other modules (06.6, requested by the PHASE_08 thread).

Other modules must not read warehouse tables directly ("no direct change to another module"); reads go
through a named function so the warehouse can keep its schema private. Each function checks the caller's
permission itself and returns plain values, never a model instance.

``lot_quality_status``: the lot's QA status and whether an ACTIVE quality hold exists (incoming quarantine or
a quality hold). Permission ``qa.material_hold.read`` (matrix v6.0, granted; the same permission as the hold
list). It decides nothing and changes nothing: whether a held lot may be used stays with the caller's own
rules and gates.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound

from .models import MaterialLot, QualityHold, QualityHoldStatus
from .w6common import authorize, uuid6

HOLD_READ: Final = "qa.material_hold.read"


@dataclass(frozen=True, slots=True)
class LotQualityStatus:
    material_lot_id: uuid.UUID
    quality_status: str  # LotQualityStatus: QUARANTINE / RELEASED / ON_HOLD / REJECTED
    has_active_hold: bool
    active_hold_kinds: tuple[str, ...]  # sorted QualityHoldKind values of the ACTIVE holds


def lot_quality_status(caller: Caller, *, material_lot_id: Any) -> LotQualityStatus:
    """403 without ``qa.material_hold.read``; 400 for a malformed id; 404 for an unknown lot."""
    authorize(caller, HOLD_READ)
    lot_id = uuid6(material_lot_id, field="material_lot_id")
    status = MaterialLot.objects.filter(pk=lot_id).values_list("quality_status", flat=True).first()
    if status is None:
        raise NotFound()
    kinds = tuple(
        sorted(
            set(
                QualityHold.objects.filter(lot_id=lot_id, status=QualityHoldStatus.ACTIVE).values_list(
                    "kind", flat=True
                )
            )
        )
    )
    return LotQualityStatus(
        material_lot_id=lot_id, quality_status=status, has_active_hold=bool(kinds), active_hold_kinds=kinds
    )


__all__ = ["HOLD_READ", "LotQualityStatus", "lot_quality_status"]
