"""Deletion of the texts of the assistant after the retention period (PHASE_11 / 11.3; DEC-137).

The period is the one the owner entered when he turned the assistant on (90 days are approved,
``policy.RETENTION_DAYS``). Before that nothing can be asked, so there is nothing to delete. The row
stays as evidence without text: state, reason, tools, counts and cost.
Placeholders and notes go with the text (database trigger). A question that was never confirmed is cancelled
first."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from django.db.models import Exists, OuterRef
from django.db.models.functions import Now

from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.uow import NothingToDo, unit_of_work_or_nothing
from platform_core.rules import gates
from platform_core.rules.p11common import record11

from .models import (
    AI_REQUEST_TERMINAL,
    AiConversation,
    AiGateway,
    AiRequest,
    AiRequestState,
    ConversationStatus,
)

RESOURCE: Final = "platform.ai_retention"
BATCH: Final = 500  # TECHNICAL DEFAULT: questions of one pass


def entered_days() -> int | None:
    return AiGateway.objects.values_list("text_retention_days", flat=True).get() or None


def purge_texts() -> dict[str, int]:
    days = entered_days()
    if days is None:
        gates.refuse_ref("N11-6")
    before = db_now() - timedelta(days=days)
    stats = {"questions": 0, "conversations": 0}
    with unit_of_work_or_nothing(RequestContext(Actor.system())) as uow:
        AiRequest.objects.filter(state=AiRequestState.NEEDS_CONFIRMATION, created_at__lt=before).update(
            state=AiRequestState.CANCELLED, finished_at=Now()
        )
        old = AiRequest.objects.filter(
            state__in=AI_REQUEST_TERMINAL, text_deleted_at__isnull=True, created_at__lt=before
        )
        ids = list(old.order_by("created_at").values_list("pk", flat=True)[:BATCH])
        stats["questions"] = AiRequest.objects.filter(pk__in=ids).update(
            question_ciphertext=None,
            outbound_question_ciphertext=None,
            references_ciphertext=None,
            answer_ciphertext=None,
            text_deleted_at=Now(),
        )
        # a title lives as long as a text of its conversation
        kept = AiRequest.objects.filter(conversation=OuterRef("pk"), text_deleted_at__isnull=True)
        quiet = AiConversation.objects.filter(
            ~Exists(kept), text_deleted_at__isnull=True, created_at__lt=before
        )
        stats["conversations"] = AiConversation.objects.filter(
            pk__in=list(quiet.values_list("pk", flat=True)[:BATCH])
        ).update(title_ciphertext=None, text_deleted_at=Now(), status=ConversationStatus.ARCHIVED)
        if not any(stats.values()):
            raise NothingToDo()
        record11(
            uow,
            RESOURCE,
            "purge",
            "purged",
            AiGateway.objects.get(),
            {"question_count": stats["questions"], "conversation_count": stats["conversations"]},
        )
    return stats
