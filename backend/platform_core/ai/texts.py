"""Encryption of the texts of the assistant (question, sent question, references, answer, title, note).

AES-256-GCM with the key of the month (``ai/text_keys.py``), never with a data key of the server. The row and
the column are part of the associated data, so a text copied to another row or column does not open. Questions,
answers and titles already hold placeholders instead of customer names when they arrive here. A note does
not: it is never sent, so it is kept as the person wrote it (``ai/proposals.py``)."""

from __future__ import annotations

import logging
import uuid
from typing import Final

from platform_core.engine.errors import EngineContractError
from platform_core.identity import crypto

from . import text_keys

logger = logging.getLogger(__name__)
# key gone; its file damaged (named by the monitoring, may come back from the copy); or it is not the key
DOES_NOT_OPEN: Final = (text_keys.KeyMissing, text_keys.KeyDamaged, EngineContractError)


CLOSED: Final = "متن باز نمی‌شود: کلید آن دیگر وجود ندارد"
# REV-1245: this one can come back, so it is not called lost
CLOSED_FOR_NOW: Final = "متن فعلاً باز نمی‌شود: فایل کلید آن خراب است"


def _aad(row: uuid.UUID, column: str) -> bytes:
    return b"ai:" + column.encode() + b":" + row.bytes


def seal(text: str, row: uuid.UUID, column: str, key_ref: str = "") -> tuple[str, bytes]:
    """``key_ref``: the key the row already has. Without it the key of this month. Call :func:`hold` in the
    transaction that stores a new row."""
    ref, key = (key_ref, text_keys.read(key_ref)) if key_ref else text_keys.current()
    return ref, crypto.seal_with(key, text.encode(), aad=_aad(row, column))


def hold(key_ref: str) -> None:
    """In the unit of work that stores or confirms a text: its key is still there. The destruction works under
    the same lock (every unit of work takes the audit chain lock first), so it either sees the row or has
    already removed the key, and then nothing is stored."""
    if key_ref:
        text_keys.read(key_ref)


def reveal(blob: bytes | memoryview | None, row: uuid.UUID, column: str, key_ref: str) -> str | None:
    if blob is None:
        return None
    return crypto.open_with(text_keys.read(key_ref), bytes(blob), aad=_aad(row, column)).decode()


def shown(blob: bytes | memoryview | None, row: uuid.UUID, column: str, key_ref: str, *, deleted: str) -> str:
    """For a list: one text that does not open is named as such and does not stop the others. A store that
    cannot be used at all is still an error."""
    try:
        text = reveal(blob, row, column, key_ref)
    except DOES_NOT_OPEN as exc:
        note_closed(exc)
        return CLOSED_FOR_NOW if isinstance(exc, text_keys.KeyDamaged) else CLOSED
    return deleted if text is None else text


def note_closed(exc: Exception) -> None:
    if isinstance(exc, EngineContractError):  # the key is there and does not fit: somebody should look
        logger.warning("a text of the assistant does not open", extra={"component": "ai_texts"})
