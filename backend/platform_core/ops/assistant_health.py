"""State of the assistant and of its old texts for the monitoring (PHASE_11 / 11.6). Plain SELECTs.

Used by the health page (``ops/health``), ``manage.py job_status`` and ``manage.py outbox_status``. It says
who stopped the assistant: the owner (``PERSON``, his decision, no alarm) or the system after an impossible
cost report (``COST_REPORT``, reason ``AI_GATEWAY_COST_STOP``: only the owner turns it on again). No amount,
question, provider, person, key or path is shown. Nothing here sends a message: how the owner is told is
not decided.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from django.db.models import Max

from platform_core.engine.context import db_now
from platform_core.engine.errors import DependencyUnavailable

COST_STOP: Final = "AI_GATEWAY_COST_STOP"
TEXTS_OVERDUE: Final = "AI_TEXTS_OVERDUE"
KEYS_OVERDUE: Final = "AI_KEYS_OVERDUE"  # 11.7: a key of a month should be destroyed and is not
STORE_UNUSABLE: Final = "AI_KEY_STORE_UNUSABLE"  # no text can be stored, read or its key destroyed


@dataclass(frozen=True)
class AssistantHealth:
    state: str
    stopped_by: str | None
    stopped_at: datetime | None
    retention_days: int | None
    texts_overdue: int
    last_text_deleted_at: datetime | None
    keys_overdue: int = 0
    key_store: str = "NOT_NEEDED"  # OK, UNUSABLE; not needed: never turned on, and no directory named

    def as_dict(self) -> dict[str, Any]:
        def ts(v: datetime | None) -> str | None:
            return v.isoformat() if v is not None else None

        return {
            "state": self.state,
            "stopped_by": self.stopped_by,
            "stopped_at": ts(self.stopped_at),
            "retention_days": self.retention_days,
            "texts_overdue": self.texts_overdue,
            "last_text_deleted_at": ts(self.last_text_deleted_at),
            "keys_overdue": self.keys_overdue,
            "key_store": self.key_store,
        }


def assistant_health(*, using: str = "default", now: datetime | None = None) -> AssistantHealth:
    from platform_core.ai import gateway, retention
    from platform_core.ai.models import AiGateway, AiRequest, GatewayState

    g = AiGateway.objects.using(using).first() or AiGateway(state=GatewayState.OFF)  # 1103 creates the row
    by = gateway.stopped_by(g)
    at = now or db_now(using)
    store, keys_overdue = "NOT_NEEDED", 0
    if retention.store_needed(using=using):
        try:
            keys_overdue = retention.keys_overdue(now=at, using=using)
            retention.check_keys(using=using)
            store = "OK"
        except DependencyUnavailable:
            store = "UNUSABLE"
    return AssistantHealth(
        state=g.state,
        stopped_by=by,
        stopped_at=g.suspended_at if by else None,
        retention_days=g.text_retention_days,
        texts_overdue=retention.overdue(now=at, using=using),
        last_text_deleted_at=AiRequest.objects.using(using).aggregate(t=Max("text_deleted_at"))["t"],
        keys_overdue=keys_overdue,
        key_store=store,
    )


def assistant_verdict(h: AssistantHealth) -> list[str]:
    """All reasons are ``warn``. An assistant that is off or was stopped by the owner is no alarm."""
    reasons = [COST_STOP] if h.stopped_by == "COST_REPORT" else []
    return [*reasons, *retention_reasons(h)]


def retention_reasons(h: AssistantHealth) -> list[str]:
    found = {
        STORE_UNUSABLE: h.key_store == "UNUSABLE",
        TEXTS_OVERDUE: h.texts_overdue > 0,
        KEYS_OVERDUE: h.keys_overdue > 0,
    }
    return [reason for reason, there in found.items() if there]


def assistant_line(block: dict[str, Any]) -> str:
    """The text line of both commands."""
    return "assistant: " + " ".join(f"{k}={v}" for k, v in block.items())
