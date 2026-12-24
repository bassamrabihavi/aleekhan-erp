"""Public read-only warehouse facts for other modules (06.6, requested by the PHASE_08 thread).

Other modules must not read warehouse tables directly ("no direct change to another module"); reads go
through a named function so the warehouse can keep its schema private. Each function checks the caller's
permission itself and returns plain values, never a model instance.

``lot_quality_status``: the lot's QA status and whether an ACTIVE quality hold exists (incoming quarantine or
a quality hold). Permission ``qa.material_hold.read`` (matrix v6.0, granted; the same permission as the hold
list). It decides nothing and changes nothing: whether a held lot may be used stays with the caller's own
rules and gates.

``lock_lot`` / ``lock_hold`` (PHASE_08 / 08.3c, DEC-151; same permission): the same facts under the row locks
of the running transaction, always the hold before its lot, as ``release_quality_hold`` does. For the
inspection of a lot and the decision on it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound

from .models import MaterialLot, QualityHold, QualityHoldStatus
from .w6common import authorize, check_version, lock, uuid6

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


@dataclass(frozen=True, slots=True)
class LockedLot:
    material_lot_id: uuid.UUID
    material_id: uuid.UUID
    quality_status: str
    active_hold_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True, slots=True)
class LockedHold:
    quality_hold_id: uuid.UUID
    row_version: int
    lot: LockedLot


def lock_lot(caller: Caller, *, material_lot_id: Any) -> LockedLot:
    authorize(caller, HOLD_READ)
    lt = lock(MaterialLot, uuid6(material_lot_id, field="material_lot_id"))
    holds = QualityHold.objects.filter(lot=lt, status=QualityHoldStatus.ACTIVE).order_by("pk")
    return LockedLot(lt.pk, lt.material_id, lt.quality_status, tuple(holds.values_list("pk", flat=True)))


def lock_hold(caller: Caller, *, quality_hold_id: Any, expected_version: int) -> LockedHold:
    """412 when the hold is not the one that the caller saw."""
    authorize(caller, HOLD_READ)
    h = lock(QualityHold, uuid6(quality_hold_id, field="quality_hold_id"))
    check_version(h, expected_version)
    return LockedHold(h.pk, h.row_version, lock_lot(caller, material_lot_id=h.lot_id))


__all__ = [
    "HOLD_READ",
    "LockedHold",
    "LockedLot",
    "LotQualityStatus",
    "lock_hold",
    "lock_lot",
    "lot_quality_status",
]
