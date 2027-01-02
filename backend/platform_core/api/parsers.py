"""The one JSON request-body parser of every DRF view (``DEFAULT_PARSER_CLASSES``; 06.8 hardening, REV-0956).

DRF's ``JSONParser`` accepts three inputs that later fail as a 500 instead of a 400:

* a lone UTF-16 surrogate escape (``"\\ud800"``): valid JSON text, but Python then holds a ``str`` that
  cannot be encoded as UTF-8 (request hash, PostgreSQL, the JSON answer);
* a ``"\\u0000"`` escape: PostgreSQL ``text`` / ``jsonb`` cannot store NUL;
* very deep nesting (``[[[[...]]]]`` about 100,000 levels): ``json`` raises ``RecursionError``.

Each is refused here with 400 ``VALIDATION_FAILED`` before any view, serializer or engine
code sees the body. The depth limit is a technical default, not a business rule.

The refusal names a top-level field of this API (:func:`known_fields`) with ``INVALID``. Any other top-level
key is text of the sender and could hold a value; it gets ``body`` and ``UNKNOWN_FIELD``, the same as from the
checks of the bodies (``phase01/common._object``, REV-1431).
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from importlib import import_module
from typing import Any, Final

from rest_framework.parsers import JSONParser

from platform_core.engine.errors import FieldError, ValidationFailed

# TECH default (06.8, REV-0956): no contract request body nests deeper than a few levels; 64 leaves room.
MAX_JSON_DEPTH: Final = 64


@lru_cache(maxsize=1)
def known_fields() -> frozenset[str]:
    """Every field name of every JSON request body of the API. Read at the first refusal: the views import
    this module through the settings, so it cannot import them at the top."""
    import_module("platform_core.api.urls")  # every phase has registered its bodies
    from .phase01.common import BODIES
    from .phase10.bodies import PHASE10_BODIES

    specs = (*BODIES.values(), *PHASE10_BODIES.values())
    # resolveConflict reads its two fields without a spec
    return frozenset({"outcome", "note"}.union(*specs))


def storable(text: str) -> bool:
    """True if ``text`` encodes as UTF-8 (no lone surrogate) and has no NUL (PostgreSQL cannot store it)."""
    if "\x00" in text:
        return False
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _refused(detail: str, field: str = "body", code: str = "INVALID") -> ValidationFailed:
    return ValidationFailed(detail, errors=[FieldError(field=field, code=code)])


def _not_stored(what: str, field: str, *, named: bool) -> ValidationFailed:
    """``named`` = ``field`` is a top-level key as it was sent, not ``body`` itself."""
    detail = f"request body contains {what} that cannot be stored"
    if named and field not in known_fields():
        return _refused(detail, "body", "UNKNOWN_FIELD")
    return _refused(detail, field)


def _too_deep() -> ValidationFailed:
    return _refused(f"request body is nested deeper than {MAX_JSON_DEPTH} levels")


def check_body(data: Any) -> None:
    """Refuse unstorable text (values and keys) and nesting deeper than :data:`MAX_JSON_DEPTH` (iterative)."""
    todo: list[tuple[str, Any, int]] = [("body", data, 1)]
    top = isinstance(data, Mapping)
    while todo:
        field, value, depth = todo.pop()
        if isinstance(value, str):
            if not storable(value):
                raise _not_stored("text", field, named=top)
            continue
        if not isinstance(value, Mapping | list):
            continue
        if depth > MAX_JSON_DEPTH:
            raise _too_deep()
        if isinstance(value, Mapping):
            for key, item in value.items():
                if not storable(key):
                    raise _not_stored("a key", key if value is data else field, named=top)
                todo.append((key if value is data else field, item, depth + 1))
        else:
            todo.extend((field, item, depth + 1) for item in value)


class AleekhanJSONParser(JSONParser):
    """DRF ``JSONParser`` (strict: no NaN / Infinity) plus :func:`check_body`."""

    def parse(
        self,
        stream: Any,
        media_type: str | None = None,
        parser_context: Mapping[str, Any] | None = None,
    ) -> Any:
        try:
            data = super().parse(stream, media_type, parser_context)
        except RecursionError:
            raise _too_deep() from None
        check_body(data)
        return data
