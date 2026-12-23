"""Encryption of the texts of the assistant (question, sent question, references, answer, title, note).

AES-256-GCM with the data keys of the server (``identity/crypto.py``). The row and the column are part of the
associated data, so a text copied to another row or column does not open. The texts already hold placeholders
instead of customer names when they arrive here."""

from __future__ import annotations

import uuid

from platform_core.identity import crypto


def _aad(row: uuid.UUID, column: str) -> bytes:
    return b"ai:" + column.encode() + b":" + row.bytes


def seal(text: str, row: uuid.UUID, column: str, key_ref: str = "") -> tuple[str, bytes]:
    return crypto.encrypt(text.encode(), aad=_aad(row, column), key_ref=key_ref)


def reveal(blob: bytes | memoryview | None, row: uuid.UUID, column: str, key_ref: str) -> str | None:
    if blob is None:
        return None
    return crypto.decrypt(bytes(blob), key_ref=key_ref, aad=_aad(row, column)).decode()
