"""Engineering's tool location read model, rebuilt by an outbox consumer (PHASE_03 / 03.6; REV-0337, ENG-05).

``engineering_tool_location_projection`` (copies per tool by condition + places) is owned by Engineering and
written ONLY here, by the consumer ``engineering.tool_location_projection`` of the toolroom events
``toolroom.receipt.posted`` and ``toolroom.instance.moved`` (the interim same-transaction write in
``toolroom.services`` of 03.3 is gone: the toolroom no longer writes an Engineering table).

* Idempotent and order-independent: the handler recomputes the whole row of the tool from the toolroom copies
  as they are when the event is processed (a state rebuild, not an increment), so an event delivered twice,
  late or out of order gives the same row; the framework also dedupes per (consumer, event) in the inbox.
* ``source_event_id`` / ``as_of`` = the last event applied and the database time of the rebuild: the pages
  show how fresh the numbers are. Between the toolroom commit and the dispatcher pass the projection can lag
  (eventual consistency, documented in docs/integration/README.md); toolroom pages read the copies directly.
* Compensation: none needed - a dead-lettered event only leaves the read model stale; the next event of the
  same tool (or ``rebuild_all``, run by ``run_outbox_dispatcher --rebuild-projection``) repairs it from the
  copies. The dead letter itself is recorded by the framework (MANUAL_REQUIRED) for the operator.
"""

from __future__ import annotations

import uuid
from collections import Counter
from typing import Final

from django.db.models.functions import Now

from platform_core.engine.consumers import EventHandler, HandlerContext
from platform_core.engine.context import db_now
from platform_core.engine.outbox import EventEnvelope

from .models import ToolKind, ToolLocationProjection

CONSUMER: Final = "engineering.tool_location_projection"
EVENTS: Final = frozenset({"toolroom.receipt.posted", "toolroom.instance.moved"})


def rebuild(
    tool_kind: str, tool_id: uuid.UUID, *, source_event_id: uuid.UUID | None = None
) -> ToolLocationProjection:
    """Recompute the projection row of one tool from the toolroom copies (read model; no audit of its own)."""
    from platform_core.toolroom.models import ToolCondition, ToolInstance, ToolroomLocation

    if tool_kind not in ToolKind.values:
        raise ValueError("unknown tool kind")
    rows = list(
        ToolInstance.objects.filter(tool_kind=tool_kind, tool_id=tool_id).values("condition", "location_id")
    )
    by = Counter(r["condition"] for r in rows)
    places = Counter(str(r["location_id"]) for r in rows if r["location_id"] is not None)
    codes = dict(ToolroomLocation.objects.filter(pk__in=list(places)).values_list("pk", "code"))
    locations = [
        {"location_id": loc, "code": codes.get(uuid.UUID(loc), ""), "copies": n}
        for loc, n in sorted(places.items())
    ]
    counts = {
        "copies_total": len(rows),
        "copies_available": by[ToolCondition.AVAILABLE],
        "copies_quarantined": by[ToolCondition.QUARANTINED],
        "copies_issued": by[ToolCondition.ISSUED],
        "copies_under_repair": by[ToolCondition.UNDER_REPAIR],
        "copies_missing": by[ToolCondition.MISSING],
        "copies_scrapped": by[ToolCondition.SCRAPPED],
        "locations": locations,
        "as_of": db_now(),
        "source_event_id": source_event_id,
    }
    proj, created = ToolLocationProjection.objects.select_for_update().get_or_create(
        tool_kind=tool_kind, tool_id=tool_id, defaults=counts
    )
    if not created:
        ToolLocationProjection.objects.filter(pk=proj.pk).update(updated_at=Now(), **counts)
        proj.refresh_from_db()
    return proj


def handle(envelope: EventEnvelope, _hctx: HandlerContext) -> None:
    payload = envelope.payload
    rebuild(str(payload["tool_kind"]), uuid.UUID(str(payload["tool_id"])), source_event_id=envelope.event_id)


def rebuild_all() -> int:
    """Repair every projection row from the copies (operator command after a dead letter)."""
    from platform_core.toolroom.models import ToolInstance

    tools = (
        ToolInstance.objects.values_list("tool_kind", "tool_id").distinct().order_by("tool_kind", "tool_id")
    )
    n = 0
    for kind, tool_id in tools:
        rebuild(kind, tool_id)
        n += 1
    return n


HANDLER: Final = EventHandler(
    consumer=CONSUMER,
    event_types=EVENTS,
    handle=handle,
    compensation_doc=(
        "none needed: the projection is a read model rebuilt from the toolroom copies; a dead-lettered event "
        "leaves it stale until the next event of the tool or `run_outbox_dispatcher --rebuild-projection`."
    ),
)
