"""The production outbox dispatcher wiring (PHASE_03 / 03.6): registered consumers + one dispatch pass.

PHASE_00 / 01.6 built the mechanism (``engine.outbox``: claim, backoff, lease, dead letter;
``engine.consumers``: inbox dedupe, compensation records). This module wires the consumers that exist (03.6:
Engineering's tool location projection, REV-0337; 05.6: Planning's input consumer
``planning.input_freshness``; 06.6: Warehouse's input consumer ``warehouse.material_inputs``; 07.2 part B:
Production's ``production.material_receipts``) and runs passes
for ``manage.py run_outbox_dispatcher`` (a systemd timer / loop on the app host until the Celery worker of
ADR-001 is wired):

* each pass first recovers DISPATCHED rows whose lease expired (``recover_stale``), then claims and publishes
  a batch with ``INTEGRATION_POLICY`` (retries with exponential backoff + jitter; DEAD_LETTER after the last
  attempt -> a compensation record per consumer that never processed the event, ``on_dead_letter``);
* events no consumer subscribes to are acknowledged (``RegistryPublisher``): the outbox is a delivery queue,
  the audit trail stays in ``platform_audit_event``;
* :func:`drain` repeats passes until nothing is due (tests, the E2E seed and the operator's ``--drain``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Final

from platform_core.engine.consumers import HandlerRegistry, RegistryPublisher
from platform_core.engine.outbox import (
    INTEGRATION_POLICY,
    DispatchStats,
    OutboxPolicy,
    dispatch_once,
    recover_stale,
)

MAX_DRAIN_PASSES: Final = 100


def build_registry() -> HandlerRegistry:
    """Every in-process consumer of the platform (one place; each module owns its handler)."""
    from platform_core.engineering.projection import HANDLER as TOOL_PROJECTION
    from platform_core.planning.integration import HANDLER as PLANNING_INPUTS
    from platform_core.production.integration import HANDLER as PRODUCTION_MATERIAL
    from platform_core.warehouse.integration import HANDLER as WAREHOUSE_INPUTS

    registry = HandlerRegistry()
    registry.register(TOOL_PROJECTION)
    registry.register(PLANNING_INPUTS)  # 05.6: planning input signals + repair needs
    registry.register(WAREHOUSE_INPUTS)  # 06.6: warehouse input signals + input needs
    registry.register(PRODUCTION_MATERIAL)  # 07.2 part B: deliveries to the floor, returns
    return registry


def run_pass(
    *, policy: OutboxPolicy = INTEGRATION_POLICY, using: str = "default", now: datetime | None = None
) -> DispatchStats:
    publisher = RegistryPublisher(build_registry(), using=using)
    recover_stale(policy, using=using, now=now, on_dead_letter=publisher.on_dead_letter)
    return dispatch_once(publisher, policy, using=using, now=now, on_dead_letter=publisher.on_dead_letter)


def drain(
    *, policy: OutboxPolicy = INTEGRATION_POLICY, using: str = "default", max_passes: int = MAX_DRAIN_PASSES
) -> DispatchStats:
    """Passes until a pass claims nothing (or ``max_passes``); the summed stats."""
    total = DispatchStats()
    for _ in range(max_passes):
        stats = run_pass(policy=policy, using=using)
        total.claimed += stats.claimed
        total.delivered += stats.delivered
        total.failed += stats.failed
        total.dead_lettered += stats.dead_lettered
        total.lost += stats.lost
        total.compensation_errors += stats.compensation_errors
        total.errors.extend(stats.errors)
        if stats.claimed == 0:
            break
    return total
