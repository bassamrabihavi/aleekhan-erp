"""What Production hears from the warehouse (07.2 part B): consumer ``production.material_receipts``.

An ISSUE becomes a PENDING delivery on the floor, a RETURN answers the open request it fits
(``production.materials``). Delivery is that of the framework: at least once, inbox per event, retries, dead
letter; the handlers find their own earlier result again, so a repetition changes nothing. Production writes
its own tables only.

An event that is lost (dead letter) hides nothing: a delivery without a receipt counts as not counted (the
balance reads the ledger of the warehouse itself), so no order closes on it until the event is replayed. The
same holds for issues posted before this consumer existed; ``manage.py take_over_material_issues`` gives those
their receipts (``material_takeover``), and ``job_status`` says how many there are.
"""

from __future__ import annotations

import uuid
from typing import Final

from platform_core.engine.consumers import EventHandler, HandlerContext
from platform_core.engine.outbox import EventEnvelope

from .materials import issued, returned

CONSUMER: Final = "production.material_receipts"
ISSUED: Final = "warehouse.stock_transaction.issued"
RETURNED: Final = "warehouse.stock_transaction.returned"


def handle(envelope: EventEnvelope, hctx: HandlerContext) -> None:
    transaction = uuid.UUID(str(envelope.payload["id"]))
    act = issued if envelope.event_type == ISSUED else returned
    act(hctx.request, transaction)


def compensate(envelope: EventEnvelope, failure_code: str, hctx: HandlerContext) -> None:
    """Nothing to repair: see the module text. The framework keeps its own record of the failure."""


HANDLER: Final = EventHandler(
    consumer=CONSUMER,
    event_types=frozenset({ISSUED, RETURNED}),
    handle=handle,
    compensate=compensate,
    compensation_doc=(
        "nothing is changed: a delivery whose event was lost counts as not counted (no material to start "
        "with and the order does not close), and a return whose event was lost leaves its request open, "
        "until the event is replayed."
    ),
)
