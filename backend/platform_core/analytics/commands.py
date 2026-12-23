"""Idempotent form of the metric writes (PHASE_10 / 10.3), as ``costing/commands``; the names are operation
ids of ``docs/api/phase10-planned.yaml``. Storing a snapshot is no operation."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.costing.p10engine import Command, run_command
from platform_core.engine.idempotency import IdempotentResult

from . import metrics, views

_COMMANDS: Final[Mapping[str, Command]] = MappingProxyType(
    {
        "proposeMetricRevision": (metrics.propose_metric, views.metric_revision, metrics.MANAGE),
        "decideMetricRevision": (metrics.decide_metric, views.metric_revision, metrics.APPROVE),
        "publishMetricRevision": (metrics.publish_metric, views.metric_revision, metrics.APPROVE),
        "retireMetricRevision": (metrics.retire_metric, views.metric_revision, metrics.APPROVE),
    }
)
OPERATIONS: Final = frozenset(_COMMANDS)


def run(
    caller: Caller,
    *,
    key: uuid.UUID | None,
    operation: str,
    body: Mapping[str, Any],
    target: uuid.UUID | None = None,
    expected_version: int | None = None,
    request_id: uuid.UUID | None = None,
) -> IdempotentResult:
    """Arguments as ``costing.commands.run``."""
    return run_command(
        _COMMANDS,
        "analytics",
        caller,
        key=key,
        operation=operation,
        body=body,
        target=target,
        expected_version=expected_version,
        request_id=request_id,
    )
