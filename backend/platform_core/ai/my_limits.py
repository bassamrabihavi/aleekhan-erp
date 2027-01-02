"""The limits that apply to one user of the assistant (PHASE_11 / 11.8, page 45).

Only values that the program enforces: ``policy.LIMITS``, the period of the texts, what this person has used.
Nothing about the provider, a price, an amount or another person. Whether the cost ceiling has room is told
only to a person who may see the gateway (``ai.gateway.read``); for others ``budget_state`` is ``None``.
"""

from __future__ import annotations

from typing import Any

from platform_core.authz.policy import Caller, RecordScope, can
from platform_core.rules.p11common import authorize

from . import budget, conversations, gateway, retention
from .policy import LIMITS, RETENTION_DAYS, USE


def mine(caller: Caller) -> dict[str, Any]:
    authorize(caller, USE)
    recent, waiting = conversations.used(caller)
    return {
        **gateway.user_status(),
        "questions_per_hour": {"max": LIMITS.questions_per_hour, "used": recent},
        "open_questions": {"max": LIMITS.open_questions, "used": waiting},
        "max_question_chars": LIMITS.max_question_chars,
        "max_answer_chars": LIMITS.max_answer_chars,
        "max_note_chars": LIMITS.max_note_chars,
        "max_rows_per_read": LIMITS.max_rows,
        "max_steps": LIMITS.max_provider_calls,
        "question_timeout_seconds": int(LIMITS.question_timeout_s),
        "queue_timeout_seconds": int(LIMITS.queue_timeout.total_seconds()),
        "text_retention_days": retention.entered_days() or RETENTION_DAYS,
        "budget_state": budget.state() if can(caller, gateway.READ, RecordScope()) else None,
    }
