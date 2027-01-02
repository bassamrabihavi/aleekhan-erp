"""The key of a month for the texts of the assistant (PHASE_11 / 11.7; DEC-137, employer 2026-12-24).

Every calendar month **in UTC** has its own key, named ``ai-YYYY-MM``. It is made when the first text of the
month is stored. A row keeps the key it was created with; an answer that comes in the next month too. The key
is destroyed when no text can need it any more (``ai/retention.destroy_keys``), and with it the texts in every
old backup. The files are in ``identity/key_store.py``; here is what a name means and when a new one is made.

No new key is made while a month that this database knows is not in the directory (:func:`absent`): then it is
not the directory of this database, for example because the volume is not mounted (REV-1222). That holds for
destroyed months too: their marker must be there (REV-1232). A key that is lost for good is declared lost
(``ai/retention.declare_lost``): its name is marked like a destroyed one, and new keys are made again.

There is no other key for these texts. A row that names something else (a data key of the server, from before
this change) does not open; it is shown as such and deleted after its period like every row.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Final

from django.db.models import Q, QuerySet

from platform_core.engine.context import db_now
from platform_core.identity import key_store
from platform_core.identity.key_store import KeyDamaged, KeyMissing, KeyStoreUnusable
from platform_core.models import AuditEvent

from .models import AI_TEXTS, AiActionProposal, AiConversation, AiRequest

__all__ = ["KeyDamaged", "KeyMissing", "KeyStoreUnusable", "current", "month_end", "months", "needed"]
__all__ += ["absent", "gone_for_good", "read", "ref_of", "used"]
RESOURCE: Final = "platform.ai_retention"
DESTROY: Final = f"{RESOURCE}.destroy_key"
LOST: Final = f"{RESOURCE}.declare_key_lost"
_REF: Final = re.compile(r"ai-(\d{4})-(0[1-9]|1[0-2])")


def ref_of(moment: datetime) -> str:
    return f"ai-{moment.astimezone(UTC):%Y-%m}"


def month_end(ref: str) -> datetime:
    """The first moment after the month."""
    found = _REF.fullmatch(ref)
    if found is None:
        raise KeyMissing("not a key of the assistant")
    year, month = int(found[1]), int(found[2])
    return datetime(year + month // 12, month % 12 + 1, 1, tzinfo=UTC)


def read(ref: str) -> bytes:
    month_end(ref)  # only names of this kind
    return key_store.read(ref)


def gone_for_good(ref: str) -> bool:
    """Destroyed or declared lost (both leave the marker), or never a key of these texts. A file that is only
    absent may come back with its volume, and a damaged one from the copy: these are not gone for good."""
    return _REF.fullmatch(ref) is None or key_store.destroyed(ref)


def current() -> tuple[str, bytes]:
    """Name and key of this month, made on first need."""
    ref = ref_of(db_now())
    try:
        return ref, key_store.read(ref)
    except KeyMissing:
        if key_store.destroyed(ref):
            raise
    if _named(ref):  # rows know this key: another process made it just now, or it was lost
        return ref, key_store.read(ref)
    if absent():
        raise KeyStoreUnusable("keys of earlier texts are not in the key directory: no new key is made")
    return ref, key_store.create(ref)


def _named(ref: str) -> bool:
    """A lost key is never replaced by another one of its name, also not when its texts are deleted."""
    return any(m._default_manager.filter(key_ref=ref).exists() for m in _MODELS)


_MODELS: Final = (AiConversation, AiRequest, AiActionProposal)


def _kept(using: str = "default") -> tuple[QuerySet[Any], ...]:
    """The rows that still have a text."""
    texts = Q()
    for column in AI_TEXTS:
        texts |= Q(**{f"{column}__isnull": False})
    return (
        AiRequest.objects.using(using).filter(texts),
        AiConversation.objects.using(using).filter(title_ciphertext__isnull=False),
        AiActionProposal.objects.using(using).filter(text_ciphertext__isnull=False),
    )


def used(ref: str) -> bool:
    """A text that is still kept needs this key."""
    return any(rows.filter(key_ref=ref).exists() for rows in _kept())


def absent(using: str = "default") -> list[str]:
    """Months that this database knows and whose name is not in the directory, oldest first: rows name them,
    deleted texts included, or their destruction or loss is recorded (the marker of such a month goes
    first and stays). Not empty = not the right directory, or a key or marker is lost. The answer ends when
    the file is back or the month is declared lost. A restored older database is no such case: the names
    stay."""
    named = {
        ref
        for m in _MODELS
        for ref in m._default_manager.using(using).order_by().values_list("key_ref", flat=True).distinct()
    }
    ended = AuditEvent.objects.using(using).filter(resource_type=RESOURCE, action__in=(DESTROY, LOST))
    known = named | set(ended.order_by().values_list("resource_id", flat=True).distinct())
    return sorted(ref for ref in known - set(key_store.names()) if _REF.fullmatch(ref))


def needed(using: str = "default") -> list[str]:
    """Every month that a kept text names, oldest first."""
    found = {
        ref for rows in _kept(using) for ref in rows.order_by().values_list("key_ref", flat=True).distinct()
    }
    return sorted(ref for ref in found if _REF.fullmatch(ref))


def months() -> list[str]:
    """Names in the store, oldest first, destroyed ones included."""
    return [n for n in key_store.names() if _REF.fullmatch(n)]
