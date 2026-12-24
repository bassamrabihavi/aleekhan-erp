"""Deletion of the texts of the assistant after the retention period (PHASE_11 / 11.3, 11.6; DEC-137).

The period is the one the owner entered when he turned the assistant on (90 days are approved,
``policy.RETENTION_DAYS``). Before that nothing can be asked, so there is nothing to delete. The row
stays as evidence without text: state, reason, tools, counts and cost.
Placeholders and notes go with the text (database trigger). A question that was never confirmed is cancelled
first.

``manage.py run_ai_retention`` runs :func:`purge_all` from its own timer: it does not depend on the switch,
on a provider or on the question queue. **Resumable**: each batch is one transaction and what is left is
found again from the rows themselves, so a crash loses at most the open batch. **Monitored** by the result,
not by the run: :func:`overdue` counts texts that should be gone (reason ``AI_TEXTS_OVERDUE``).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Final

from django.db.models import Exists, OuterRef, QuerySet
from django.db.models.functions import Now

from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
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
from .policy import RETENTION_DAYS
from .runner import record_request, sweep_rows

RESOURCE: Final = "platform.ai_retention"
CONVERSATION: Final = "platform.ai_conversation"
BATCH: Final = 500  # TECHNICAL DEFAULT: questions of one transaction
OVERDUE_GRACE: Final = timedelta(hours=3)  # TECHNICAL DEFAULT: the timer runs every hour


def entered_days(*, using: str = "default") -> int | None:
    return AiGateway.objects.using(using).values_list("text_retention_days", flat=True).first() or None


def _questions(before: datetime, using: str = "default") -> QuerySet[AiRequest]:
    return AiRequest.objects.using(using).filter(text_deleted_at__isnull=True, created_at__lt=before)


def _conversations(before: datetime, using: str = "default") -> QuerySet[AiConversation]:
    """A title lives as long as a text of its conversation."""
    kept = AiRequest.objects.using(using).filter(conversation=OuterRef("pk"), text_deleted_at__isnull=True)
    old = AiConversation.objects.using(using).filter(text_deleted_at__isnull=True, created_at__lt=before)
    return old.filter(~Exists(kept))


def overdue(*, now: datetime | None = None, using: str = "default") -> int:
    """Texts whose period ended more than :data:`OVERDUE_GRACE` ago, whatever the state of the question."""
    days = entered_days(using=using) or RETENTION_DAYS
    before = (now or db_now(using)) - timedelta(days=days) - OVERDUE_GRACE
    return _questions(before, using).count() + _conversations(before, using).count()


def purge_all(*, on_step: Callable[[], None] = lambda: None) -> dict[str, int]:
    """Batches until nothing is left. A question of a dead runner is closed first, or its text would stay. One
    that cannot be closed is counted in ``failed``; the other texts are deleted (REV-1192)."""
    total = {"swept": 0, "questions": 0, "conversations": 0, "failed": 0}
    if entered_days() is None:
        return total
    total["swept"], total["failed"] = sweep_rows()
    while True:
        on_step()
        stats = purge_texts()
        if not any(stats.values()):
            return total
        for key, n in stats.items():
            total[key] += n


def purge_texts() -> dict[str, int]:
    """One batch, one transaction. A second runner waits for the first one and finds the rest."""
    days = entered_days()
    if days is None:
        gates.refuse_ref("N11-6")
    before = db_now() - timedelta(days=days)
    stats = {"questions": 0, "conversations": 0}
    with unit_of_work_or_nothing(RequestContext(Actor.system())) as uow:
        _cancel_unconfirmed(uow, before)
        old = _questions(before).filter(state__in=AI_REQUEST_TERMINAL)
        ids = list(old.order_by("created_at").values_list("pk", flat=True)[:BATCH])
        stats["questions"] = AiRequest.objects.filter(pk__in=ids).update(
            question_ciphertext=None,
            outbound_question_ciphertext=None,
            references_ciphertext=None,
            answer_ciphertext=None,
            text_deleted_at=Now(),
        )
        stats["conversations"] = _delete_titles(uow, before)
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


def _cancel_unconfirmed(uow: UnitOfWork, before: datetime) -> None:
    waiting = _questions(before).filter(state=AiRequestState.NEEDS_CONFIRMATION).select_for_update()
    for r in list(waiting.order_by("created_at", "id")[:BATCH]):
        AiRequest.objects.filter(pk=r.pk).update(state=AiRequestState.CANCELLED, finished_at=Now())
        r.refresh_from_db()
        record_request(uow, r, "cancel", "cancelled", before=AiRequestState.NEEDS_CONFIRMATION)


def _delete_titles(uow: UnitOfWork, before: datetime) -> int:
    quiet = list(_conversations(before).order_by("created_at", "id")[:BATCH])
    for c in quiet:
        AiConversation.objects.filter(pk=c.pk).update(
            title_ciphertext=None, text_deleted_at=Now(), status=ConversationStatus.ARCHIVED
        )
        if c.status == ConversationStatus.ACTIVE:
            c.refresh_from_db()
            record11(uow, CONVERSATION, "archive", "archived", c, {"id": str(c.pk), "status": c.status})
    return len(quiet)
