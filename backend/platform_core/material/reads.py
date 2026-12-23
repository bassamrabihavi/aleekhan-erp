"""Read-only material lookup for callers outside the material pages (PHASE_11 / 11.3, D17a)."""

from __future__ import annotations

import uuid
from typing import Final

from platform_core.authz.policy import Caller
from platform_core.product_identity.usecase import authorize

from .models import MaterialItem

MASTER_READ: Final = "material.master.read"


def find_material(caller: Caller, code: str) -> uuid.UUID | None:
    """Exact code -> id, not the name or a prefix. Several records with this code are ambiguous: ``None``."""
    authorize(caller, MASTER_READ)
    found = list(MaterialItem.objects.filter(code=code).values_list("pk", flat=True)[:2])
    return found[0] if len(found) == 1 else None
