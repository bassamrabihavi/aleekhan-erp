"""The key of a month for the texts of the assistant (PHASE_11 / 11.7; DEC-137, employer 2026-12-24).

Every calendar month **in UTC** has its own key, named ``ai-YYYY-MM``. It is made when the first text of the
month is stored. A row keeps the key it was created with; an answer that comes in the next month too. The key
is destroyed when no text can need it any more (``ai/retention.destroy_keys``), and with it the texts in every
old backup. The files are in ``identity/key_store.py``; here is what a name means and when a new one is made.

There is no other key for these texts. A row that names something else (a data key of the server, from before
this change) does not open; it is shown as such and deleted after its period like every row.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Final

from django.db.models import Q

from platform_core.engine.context import db_now
from platform_core.identity import key_store
from platform_core.identity.key_store import KeyMissing, KeyStoreUnusable

from .models import AI_TEXTS, AiActionProposal, AiConversation, AiRequest

__all__ = ["KeyMissing", "KeyStoreUnusable", "current", "month_end", "months", "read", "ref_of", "used"]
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
    return ref, key_store.create(ref)


def _named(ref: str) -> bool:
    """A lost key is never replaced by another one of its name, also not when its texts are deleted."""
    return any(m._default_manager.filter(key_ref=ref).exists() for m in _MODELS)


_MODELS: Final = (AiConversation, AiRequest, AiActionProposal)


def used(ref: str) -> bool:
    """A text that is still kept needs this key."""
    texts = Q()
    for column in AI_TEXTS:
        texts |= Q(**{f"{column}__isnull": False})
    return (
        AiRequest.objects.filter(texts, key_ref=ref).exists()
        or AiConversation.objects.filter(key_ref=ref, title_ciphertext__isnull=False).exists()
        or AiActionProposal.objects.filter(key_ref=ref, text_ciphertext__isnull=False).exists()
    )


def months() -> list[str]:
    """Names in the store, oldest first, destroyed ones included."""
    return [n for n in key_store.names() if _REF.fullmatch(n)]
