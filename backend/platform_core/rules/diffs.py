"""Difference of two revisions as the contract's ``FieldChange`` list (path, before, after as text)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Final

MAX_CHANGES: Final = 200  # contract RevisionDiff.changes
MAX_TEXT: Final = 2000
CUT: Final = " …"


def text_of(value: Any) -> str | None:
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - len(CUT)] + CUT


def changes(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[dict[str, str | None]]:
    """Leaf by leaf. More than 200 leaves (or a path too long to show): one line per top-level part instead,
    so nothing is left out silently."""
    out: list[dict[str, str | None]] = []
    _walk("", before, after, out)
    if len(out) > MAX_CHANGES or any(len(c["path"] or "") > 200 for c in out):
        out = [
            {"path": k, "before": text_of(before.get(k)), "after": text_of(after.get(k))}
            for k in sorted({*before, *after})
            if before.get(k) != after.get(k)
        ]
    return out


def _walk(path: str, a: Any, b: Any, out: list[dict[str, str | None]]) -> None:
    if a == b and type(a) is type(b):
        return
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        for k in sorted({*a, *b}):
            _walk(f"{path}.{k}" if path else str(k), a.get(k), b.get(k), out)
    elif isinstance(a, list) and isinstance(b, list):
        for i in range(max(len(a), len(b))):
            _walk(f"{path}[{i}]", a[i] if i < len(a) else None, b[i] if i < len(b) else None, out)
    else:
        out.append({"path": path, "before": text_of(a), "after": text_of(b)})
