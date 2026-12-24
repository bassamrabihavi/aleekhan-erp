"""State of the assistant and of its old texts for the monitoring (PHASE_11 / 11.6). Plain SELECTs.

Used by the health page (``ops/health``), ``manage.py job_status`` and ``manage.py outbox_status``. It says
who stopped the assistant: the owner (``PERSON``, his decision, no alarm) or the system after an impossible
cost report (``COST_REPORT``, reason ``AI_GATEWAY_COST_STOP``: only the owner turns it on again). No amount,
question, provider or person is shown. Nothing here sends a message: how the owner is told is not decided.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from django.db.models import Max

from platform_core.engine.context import db_now

COST_STOP: Final = "AI_GATEWAY_COST_STOP"
TEXTS_OVERDUE: Final = "AI_TEXTS_OVERDUE"


@dataclass(frozen=True)
class AssistantHealth:
    state: str
    stopped_by: str | None
    stopped_at: datetime | None
    retention_days: int | None
    texts_overdue: int
    last_text_deleted_at: datetime | None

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
        }


def assistant_health(*, using: str = "default", now: datetime | None = None) -> AssistantHealth:
    from platform_core.ai import gateway, retention
    from platform_core.ai.models import AiGateway, AiRequest, GatewayState

    g = AiGateway.objects.using(using).first() or AiGateway(state=GatewayState.OFF)  # 1103 creates the row
    by = gateway.stopped_by(g)
    return AssistantHealth(
        state=g.state,
        stopped_by=by,
        stopped_at=g.suspended_at if by else None,
        retention_days=g.text_retention_days,
        texts_overdue=retention.overdue(now=now or db_now(using), using=using),
        last_text_deleted_at=AiRequest.objects.using(using).aggregate(t=Max("text_deleted_at"))["t"],
    )


def assistant_verdict(h: AssistantHealth) -> list[str]:
    """Both reasons are ``warn``. An assistant that is off or was stopped by the owner is no alarm."""
    reasons = [COST_STOP] if h.stopped_by == "COST_REPORT" else []
    return [*reasons, TEXTS_OVERDUE] if h.texts_overdue else reasons


def assistant_line(block: dict[str, Any]) -> str:
    """The text line of both commands."""
    return "assistant: " + " ".join(f"{k}={v}" for k, v in block.items())
