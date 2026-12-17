"""Material item lifecycle (PHASE_04 / 04.3; STATE_TRANSITIONS 7.4, C-107, C-127; DEC-076 (a) APPROVED).

The material master is a minimal, read-only copy of the Rahkaran item list, written only by the import (the
``rahkaran_item_list_xlsx`` source stays **disabled** until the import step 04.6 and the source owner enable
it). There is no user permission that edits an item; the import calls these functions as a SYSTEM actor:

* :func:`classify_item_row` - pure: how one source row relates to the live master. Same code + same folded
  name -> ``UNCHANGED``; unknown code -> ``NEW`` (created IMPORTED_UNVERIFIED); same code + another name ->
  ``NAME_CONFLICT``: the new row is created DISPUTED and the live one moves to DISPUTED too - the two are
  never merged and a person (steward) settles it (C-127). Codes are text in the ``rahkaran_item`` namespace; a
  code is never parsed as a number or a Code14.
* :func:`transition_material_item` - one lifecycle step (the 0040 edges, ``MATERIAL_ITEM`` machine) with audit
  + outbox; the reason is mandatory. A DISPUTED / RETIRED material can no longer be chosen on a BOM line (0040
  trigger) and an existing line shows ``MATERIAL_NOT_LIVE`` on validation.
"""

from __future__ import annotations

import uuid
from typing import Final

from platform_core.engine.context import RequestContext
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.common import lock
from platform_core.engineering.phase04_common import edge4, reason4, record4
from platform_core.engineering.phase04_machines import MATERIAL_ITEM

from .aliases import fold
from .models import MaterialItem, MaterialStatus

RESOURCE: Final = "material.item"
NEW: Final = "NEW"
UNCHANGED: Final = "UNCHANGED"
NAME_CONFLICT: Final = "NAME_CONFLICT"
LIVE: Final = (MaterialStatus.IMPORTED_UNVERIFIED, MaterialStatus.ACTIVE)


def classify_item_row(live: dict[str, str], code: str, name: str) -> str:
    """``live`` = code -> canonical name of the live (IMPORTED_UNVERIFIED / ACTIVE) items."""
    key = (code or "").strip()
    if key not in live:
        return NEW
    return UNCHANGED if fold(live[key]) == fold(name) else NAME_CONFLICT


def transition_material_item(
    ctx: RequestContext, item_id: uuid.UUID, *, target: str, reason: str
) -> MaterialItem:
    """One lifecycle step by the import (SYSTEM actor) or a reviewed operator command."""
    note = reason4(reason)
    with unit_of_work(ctx) as uow:
        m = lock(MaterialItem, item_id)
        before = m.status
        edge4(MATERIAL_ITEM, before, target)
        MaterialItem.objects.filter(pk=m.pk).update(status=target)
        m.refresh_from_db()
        record4(
            uow,
            resource=RESOURCE,
            verb="status_change",
            event="status_changed",
            obj=m,
            payload={"id": str(m.pk), "status": m.status},
            before={"status": before},
            after={"status": m.status},
            reason=note,
        )
    return m
