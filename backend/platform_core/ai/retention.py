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

**Keys** (employer, 2026-12-24): after the texts, :func:`destroy_keys` destroys the key of a month that no
text can need any more, so the texts in older backups stay closed. Never when a text could not be deleted.
A title lives as long as its conversation, so before that :func:`_reseal_titles` seals the living titles of
the month again with the key of today. A title that does not open keeps the key: it is counted
(``titles_closed``), the key too (``keys_in_use``), and the key becomes ``AI_KEYS_OVERDUE``.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Final

from django.db.models import Exists, OuterRef, QuerySet
from django.db.models.functions import Now

from platform_core.authz.policy import IT_OPS_ROLE, OWNER_ROLE, console_user
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
from platform_core.identity import key_store
from platform_core.models import AuditEvent
from platform_core.rules import gates
from platform_core.rules.p11common import record11

from . import text_keys, texts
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
from .text_keys import DESTROY, LOST, RESOURCE

CONVERSATION: Final = "platform.ai_conversation"
BATCH: Final = 500  # TECHNICAL DEFAULT: questions of one transaction
KEY_STATS: Final = ("titles_resealed", "titles_closed", "keys_destroyed", "keys_in_use", "key_store_failed")
LOST_ROLES: Final = (OWNER_ROLE, IT_OPS_ROLE)  # as for a replay of a dead letter (REV-0133, REV-1234)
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
    total |= dict.fromkeys(KEY_STATS, 0)
    if entered_days() is None:  # nothing was asked here, but a restored database may be older than its keys
        return total | destroy_keys(on_step=on_step)
    total["swept"], total["failed"] = sweep_rows()
    while True:
        on_step()
        stats = purge_texts()
        if not any(stats.values()):
            break
        for key, n in stats.items():
            total[key] += n
    if not total["failed"]:
        total |= destroy_keys(on_step=on_step)
    return total


def _key_due(ref: str, using: str = "default") -> datetime:
    """When the last text of the month has reached its period. Never before the approved period: a restored
    database may hold an older entry, or none because it is older than the first use (REV-1225)."""
    days = entered_days(using=using) or 0
    return text_keys.month_end(ref) + timedelta(days=max(days, RETENTION_DAYS))


def store_needed(*, using: str = "default") -> bool:
    """Before the owner has turned the assistant on, a server without a key directory is in order."""
    return entered_days(using=using) is not None or key_store.configured()


def check_keys(*, using: str = "default") -> None:
    """Raises when the store cannot be used, or when it is not the store of this database: a month it knows is
    not there, or the key of a kept text is damaged (REV-1222). A destroyed name is no fault: the directory
    knows it, the page names its texts, and ``AI_TEXTS_OVERDUE`` says when they should be gone."""
    if text_keys.absent(using):
        raise text_keys.KeyMissing("keys of this database are not in the directory")
    for ref in text_keys.needed(using):
        if not key_store.destroyed(ref):
            text_keys.read(ref)


def keys_overdue(*, now: datetime | None = None, using: str = "default") -> int:
    """Keys that should be destroyed since more than :data:`OVERDUE_GRACE`, whatever holds them."""
    before = (now or db_now(using)) - OVERDUE_GRACE
    return sum(1 for ref in text_keys.months() if _key_due(ref, using) < before and key_store.holds(ref))


def destroy_keys(*, on_step: Callable[[], None] = lambda: None) -> dict[str, int]:
    """Destroy every key that is due. Time decides first, so a restored database that lacks newer rows
    destroys nothing early; then the rows decide, under the lock every writer takes. A month whose files or
    titles make trouble is counted in ``key_store_failed`` and does not stop the others (REV-1221, 1224)."""
    stats = dict.fromkeys(KEY_STATS, 0)
    if not store_needed():
        return stats
    try:
        months = text_keys.months()
    except text_keys.KeyStoreUnusable:
        return stats | {"key_store_failed": 1}
    for ref in months:
        failed = False
        try:
            if db_now() <= _key_due(ref) or _finished(ref):
                continue
            try:
                _reseal_titles(ref, stats, on_step)
            except (text_keys.KeyMissing, text_keys.KeyStoreUnusable):  # the old key, or the one of today
                failed = True
            done = _destroy_key(ref)  # asks the rows: a title that kept the old key keeps the file
            if done is not None:
                stats["keys_destroyed" if done else "keys_in_use"] += 1
        except text_keys.KeyStoreUnusable:
            failed = True
        stats["key_store_failed"] += failed
    return stats


def declare_lost(ref: str, *, username: str, reason: str) -> bool:
    """IT or the owner says that a key will never come back: disk and copy are gone, or its file is
    damaged and there is no good copy. The name is marked as destroyed: its texts stay closed, their rows go
    after their period, and new keys are made again. Refused for a key that can be read and for a month this
    database does not miss. ``False`` when there was nothing left to do.

    The marker decides, not the record (REV-1233): it goes first, so a marker without any record is a crash of
    this function, and the call records it; a record without the marker was made on another directory (the
    volume was not mounted), and the call acts again."""
    if not reason.strip():
        raise ValueError("a reason is required")
    text_keys.month_end(ref)
    user = console_user(username, LOST_ROLES, "declaring a key lost")
    ctx = RequestContext(Actor.user(user.pk), request_id=uuid.uuid4(), network_zone="INTERNAL")
    with unit_of_work_or_nothing(ctx, require_event=False) as uow:
        if key_store.destroyed(ref):
            key_store.destroy(ref)  # a crash before the files were gone
            if AuditEvent.objects.filter(
                resource_type=RESOURCE, resource_id=ref, action__in=(DESTROY, LOST)
            ).exists():
                raise NothingToDo()
        else:
            missing = text_keys.absent()
            if ref not in {*missing, *text_keys.needed()}:
                raise ValueError(f"this database does not miss this key; it misses: {missing or 'none'}")
            try:
                text_keys.read(ref)
            except (text_keys.KeyMissing, text_keys.KeyDamaged):
                key_store.destroy(ref)
            else:
                raise ValueError("this key can be read: it is not lost")
        uow.audit(
            action=LOST,
            resource_type=RESOURCE,
            resource_id=ref,
            after={"key_ref": ref},
            reason=reason.strip(),
        )
        return True
    return False


def _records(ref: str) -> QuerySet[AuditEvent]:
    return AuditEvent.objects.filter(resource_type=RESOURCE, resource_id=ref, action=DESTROY)


def _finished(ref: str) -> bool:
    return not key_store.holds(ref) and _records(ref).exists()


def _reseal_titles(ref: str, stats: dict[str, int], on_step: Callable[[], None]) -> None:
    """Living titles of a finished month under the key of today, batch by batch (after the purge every title
    that is left is alive). The rows are locked, so an archive or a deletion waits or was seen; a crash loses
    the open batch only. One audit row per batch, counts and names of keys only. No event: nothing that
    anybody reads has changed."""
    living = AiConversation.objects.filter(key_ref=ref, title_ciphertext__isnull=False).order_by("id")
    if not living.exists():  # the key is read only when somebody needs it: a damaged one goes like the others
        return
    try:
        text_keys.read(ref)
    except text_keys.KeyMissing:  # an older backup beside the present keys: these stay closed
        stats["titles_closed"] += living.count()
        return
    last, batch = uuid.UUID(int=0), [AiConversation()]
    while batch:
        on_step()
        done = 0
        with unit_of_work_or_nothing(RequestContext(Actor.system()), require_event=False) as uow:
            batch = list(living.filter(id__gt=last).select_for_update()[:BATCH])
            if not batch:
                raise NothingToDo()
            last = batch[-1].pk
            new, _key = text_keys.current()
            done = sum(_reseal(c, new) for c in batch)
            stats["titles_closed"] += len(batch) - done
            if not done:
                raise NothingToDo()
            uow.audit(
                action=f"{RESOURCE}.reseal_titles",
                resource_type=RESOURCE,
                resource_id=ref,
                after={"key_ref": ref, "new_key_ref": new, "title_count": done},
            )
        stats["titles_resealed"] += done


def _reseal(c: AiConversation, new: str) -> bool:
    try:
        title = texts.reveal(c.title_ciphertext, c.pk, "title", c.key_ref)
    except texts.DOES_NOT_OPEN as exc:  # this one keeps its key; the others go on
        texts.note_closed(exc)
        return False
    _ref, blob = texts.seal(title or "", c.pk, "title", new)
    AiConversation.objects.filter(pk=c.pk).update(title_ciphertext=blob, key_ref=new)
    return True


def _destroy_key(ref: str) -> bool | None:
    """``True`` destroyed, ``False`` still needed, ``None`` nothing left to do.

    The file goes first, the record commits after it: a record never claims a destruction that did not happen.
    After a crash in between, the next pass finds the name without a record and writes it (``late``). The same
    happens in a restored database that is older than the destruction."""
    if text_keys.used(ref):  # the usual answer, without holding up every writer for it
        return False
    needed = False
    with unit_of_work_or_nothing(RequestContext(Actor.system())) as uow:
        if text_keys.used(ref):  # again under the lock: a writer may have been faster
            needed = True
            raise NothingToDo()
        removed = key_store.destroy(ref)
        version = _records(ref).count() + 1  # more than one: a copy had brought the file back
        if not removed and version > 1:  # another pass was faster
            raise NothingToDo()
        fields = {"key_ref": ref, "late": not removed}
        uow.audit(
            action=DESTROY,
            resource_type=RESOURCE,
            resource_id=ref,
            resource_version=version,
            after=fields,
        )
        uow.emit(
            event_type=f"{RESOURCE}.key_destroyed",
            aggregate_type=RESOURCE,
            aggregate_id=ref,
            aggregate_version=version,
            payload=fields,
        )
        return True
    return False if needed else None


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
