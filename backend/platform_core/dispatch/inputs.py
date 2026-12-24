"""Shape checks of the arguments of the dispatch commands. A wrong shape is 400 with the field, never a
500."""

from __future__ import annotations

import datetime as dt
import unicodedata
import uuid
from collections.abc import Mapping
from typing import Any, Final

from .refusals import R9, refuse

MAX_LINES: Final = 200  # contract: maxItems of ``lines``
MAX_NUMBER: Final = 1_000_000  # contract: maximum of line_no and qty


def storable(value: str) -> bool:
    """PostgreSQL takes neither NUL nor a lone surrogate."""
    return "\x00" not in value and not any("\ud800" <= c <= "\udfff" for c in value)


_BLANK: Final = "\u115f\u1160\u2800\u3164\uffa0"  # letters and symbols without ink (REV-0959)


def _visible(value: str) -> int:
    """How many characters a person can see: no space, no control or format character."""
    return sum(unicodedata.category(c)[0] not in "CZ" and c not in _BLANK for c in value)


def text(value: Any, *, field: str, max_len: int, min_len: int = 1, multiline: bool = False) -> str:
    """Stripped text. The half-space of Persian stays; control characters and text that nobody can see are
    refused (REV-0954)."""
    if value is None:
        refuse(R9.REQUIRED, field=field)
    if not isinstance(value, str) or not storable(value):
        refuse(R9.INVALID, field=field)
    out = value.strip()
    if len(out) < min_len:
        refuse(R9.REQUIRED, field=field, detail=f"at least {min_len} characters")
    if len(out) > max_len:
        refuse(R9.INVALID, field=field, detail=f"at most {max_len} characters")
    if any(unicodedata.category(c) == "Cc" and not (multiline and c in "\r\n\t") for c in out):
        refuse(R9.INVALID, field=field, detail="control characters are not allowed")
    if _visible(out) < min_len:
        refuse(R9.INVALID, field=field, detail=f"at least {min_len} visible characters")
    return out


def reason(value: Any) -> str:
    return text(value, field="reason", max_len=500, min_len=3, multiline=True)


def uid(value: Any, *, field: str) -> uuid.UUID:
    if value is None:
        refuse(R9.REQUIRED, field=field)
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except ValueError:
        refuse(R9.INVALID, field=field)


def number(value: Any, *, field: str, low: int = 1) -> int:
    """A whole number ``low`` .. MAX_NUMBER; ``True``, a float and a text are refused."""
    if value is None:
        refuse(R9.REQUIRED, field=field)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= MAX_NUMBER:
        refuse(R9.INVALID, field=field, detail="a whole number within the limits")
    return value


def flag(value: Any, *, field: str) -> bool:
    """``True`` or ``False``, never a guess from another value."""
    if value is None:
        refuse(R9.REQUIRED, field=field)
    if not isinstance(value, bool):
        refuse(R9.INVALID, field=field)
    return value


def date(value: Any, *, field: str) -> dt.date:
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    if isinstance(value, str) and len(value) == 10:
        try:
            return dt.date.fromisoformat(value)
        except ValueError:
            pass
    refuse(R9.INVALID, field=field, detail="a date YYYY-MM-DD")


def moment(value: Any, *, field: str) -> dt.datetime:
    """A point in time as ISO text with its offset; UTC."""
    if value is None:
        refuse(R9.REQUIRED, field=field)
    try:
        at = dt.datetime.fromisoformat(value) if isinstance(value, str) else None
        if at is not None and at.tzinfo is not None:
            return at.astimezone(dt.UTC)
    except (ValueError, OverflowError):
        pass
    refuse(R9.INVALID, field=field, detail="a time with its offset")


def choice(value: Any, allowed: list[str], *, field: str) -> str:
    if value is None:
        refuse(R9.REQUIRED, field=field)
    if not isinstance(value, str) or value not in allowed:
        refuse(R9.INVALID, field=field)
    return str(value)


def rows(
    value: Any,
    *,
    keys: tuple[str, ...],
    field: str = "lines",
    optional: tuple[str, ...] = (),
    high: int = MAX_LINES,
) -> list[Mapping[str, Any]]:
    """1 .. ``high`` objects with exactly these keys; an ``optional`` one may be missing or null."""
    if value is None or value == []:
        refuse(R9.REQUIRED, field=field)
    if not isinstance(value, list) or len(value) > high:
        refuse(R9.INVALID, field=field)
    for i, row in enumerate(value):
        if not isinstance(row, Mapping) or set(row) - {*keys, *optional}:
            refuse(R9.INVALID, field=f"{field}[{i}]")
        for key in keys:
            if row.get(key) is None:
                refuse(R9.REQUIRED, field=f"{field}[{i}].{key}")
    return value


def masked_name(value: Any, *, field: str) -> str:
    """A person's name as it is stored (C9-11): the first letter of each word. The full name stands only in
    the document; it is in no message and in no error."""
    words = text(value, field=field, max_len=100).split()
    return " ".join(f"{w[0]}***" for w in words)[:100].rstrip()
