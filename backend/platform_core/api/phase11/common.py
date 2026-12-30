"""Shared machinery of the PHASE_11 endpoints (11.4) on top of the PHASE_01..06 helpers.

* **Permission.** ``required_action`` / ``write_action`` name the planned permissions. They are only strings:
  none of the new ones is in the permission catalogue before the matrix of DEC-134, and an action that is not
  in the catalogue is denied (``authz.policy``). So every new operation answers 403 as delivered; the
  existing ``platform.ops.health.read``, ``platform.ops.job.read`` and ``platform.config.field.*`` work for
  their holders. The engine checks permission, MFA, gate, owner and record scope again.
* **Writes** (:func:`write11`): ``Idempotency-Key`` -> ``run_idempotent``. Texts of the assistant and values
  of form fields must not outlive their own table: their answer holds ids only, and the request hash is keyed
  (``private=True``), so the idempotency row neither holds the text nor lets anybody test a guess.
* **Rate limits**: next to the general limit of a person, one for the assistant, a narrow one for sending
  text to it and one for costly operations (``api/throttling.py``). Stopping is never limited by them.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from enum import Enum
from typing import Any, Final

from django.db import models
from django.utils.crypto import salted_hmac
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz import policy as P
from platform_core.authz.policy import Caller
from platform_core.engine.errors import FieldError, ValidationFailed
from platform_core.engine.idempotency import StoredResponse, checked_request_hash
from platform_core.engine.uow import UnitOfWork
from platform_core.identity.models import User

from ..idempotent import idempotent_response
from ..pagination import MAX_CURSOR_LEN, AleekhanCursorPagination
from ..phase01.common import NO_STORE, body_of, etag_response, user_name, utc
from ..phase01.identity_views import USER_READ, global_q
from ..phase03.common import paginate_batch
from ..phase06.common import Phase06View
from ..throttling import (
    AnonIpThrottle,
    AssistantAskThrottle,
    AssistantThrottle,
    CostlyThrottle,
    PrincipalThrottle,
)
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_11 body specs

QUOTA_RETRY_AFTER: Final = "60"  # TECHNICAL DEFAULT: the engine's quota does not know when a question ends
# engine texts of a time -> the contract's UTC ``Z`` form
_TIMES: Final = frozenset({"effective_from", "published_at", "at", "occurred_at"})


class Phase11View(Phase06View):
    """PHASE_11 endpoint: session + planned permission (+ MFA step-up); scope and gates in the engine."""

    def handle_exception(self, exc: Exception) -> Response:
        response = super().handle_exception(exc)
        if response.status_code == 429 and "Retry-After" not in response:
            response["Retry-After"] = QUOTA_RETRY_AFTER
        return response


class CostlyView(Phase11View):
    throttle_classes = [AnonIpThrottle, PrincipalThrottle, CostlyThrottle]


class AssistantView(Phase11View):
    throttle_classes = [AnonIpThrottle, PrincipalThrottle, AssistantThrottle]


class AskView(AssistantView):
    """A path that also takes text for the assistant, or sends it: POST has the narrow limit as well."""

    def get_throttles(self) -> list[Any]:
        narrow = [AssistantAskThrottle()] if self.request.method == "POST" else []
        return [*super().get_throttles(), *narrow]


# ------------------------------------------------------------------------------------------------ output
def wire(value: Any, key: str = "") -> Any:
    """An engine view as JSON of the contract: times in UTC with ``Z``, ids and enums as text."""
    if isinstance(value, Mapping):
        return {k: wire(v, k) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [wire(v) for v in value]
    if isinstance(value, dt.datetime):
        return utc(value)
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if key in _TIMES and isinstance(value, str):
        return utc(dt.datetime.fromisoformat(value))
    return value


def plain(body: Any) -> Response:
    return Response(wire(body), headers=NO_STORE)


def versioned(body: Mapping[str, Any]) -> Response:
    return etag_response(wire(body), body["row_version"])


def page_of[M: models.Model](
    view: Phase11View,
    qs: models.QuerySet[M],
    serialize: Callable[[Sequence[M]], list[dict[str, Any]]],
    *ordering: str,
) -> Response:
    """``ordering`` as in the engine; the last field makes it unique."""
    return paginate_batch(view.request, view, qs, lambda rows: wire(serialize(rows)), ordering=ordering)


def rows_of[M](one: Callable[[M], dict[str, Any]]) -> Callable[[Sequence[M]], list[dict[str, Any]]]:
    return lambda rows: [one(r) for r in rows]


# the ids of a view that the pages show as people
RULE_PEOPLE: Final = ("created_by", "approved_by", "published_by")
LAYOUT_PEOPLE: Final = RULE_PEOPLE
RETIREMENT_PEOPLE: Final = ("requested_by", "decided_by")


def with_names(caller: Caller, views: Sequence[dict[str, Any]], *columns: str) -> list[dict[str, Any]]:
    """``<column>_name`` next to each id of a person, only for a reader of the user directory (the check of
    ``GET /admin/users``). For everybody else the views stay as they are, without the keys.

    Only for answers of GET: the answer of a write is stored for its ``Idempotency-Key`` and would show the
    name again to somebody who has lost the right since."""
    with P.request_cache():  # the grants are read once for both checks
        if not views or not P.can(caller, USER_READ, P.RecordScope()):
            return list(views)
        ids = {v[c] for v in views for c in columns if v[c] is not None}
        people = User.objects.filter(global_q(caller, USER_READ), pk__in=ids)
    names = {str(u.pk): user_name(u) for u in people.only("pk", "display_name")}
    return [{**v, **{f"{c}_name": names.get(v[c]) for c in columns}} for v in views]


def key_page(
    request: Request,
    load: Callable[[tuple[str, str] | None, int], tuple[list[dict[str, Any]], tuple[str, str] | None]],
) -> Response:
    """A page of a list that is not one table; the cursor holds the two-part key of its last row."""
    size = AleekhanCursorPagination().get_page_size(request)
    rows, last = load(_decode(request.query_params.get("cursor")), size)
    cursor = None
    if last is not None:
        cursor = base64.urlsafe_b64encode(json.dumps(last).encode()).decode().rstrip("=")
    return plain({"items": rows, "page": {"page_size": size, "next_cursor": cursor}})


def _decode(raw: str | None) -> tuple[str, str] | None:
    if raw is None:
        return None
    try:
        if len(raw) > MAX_CURSOR_LEN:
            raise ValueError
        value = json.loads(base64.b64decode(raw + "=" * (-len(raw) % 4), altchars=b"-_", validate=True))
        if not isinstance(value, list) or len(value) != 2 or not all(isinstance(v, str) for v in value):
            raise ValueError
        if "\x00" in "".join(value).encode().decode():  # half of a surrogate pair fails to encode
            raise ValueError
    except (ValueError, binascii.Error, RecursionError):
        raise ValidationFailed(
            "cursor is malformed or expired", errors=[FieldError("cursor", "INVALID_CURSOR")]
        ) from None
    return value[0], value[1]


# ------------------------------------------------------------------------------------------------ input
def body11(request: Request, schema: str) -> dict[str, Any]:
    """``body_of`` of a document that has a canonical form (:func:`_data_of`)."""
    _data_of(request)
    return body_of(request, schema)


def _data_of(request: Request) -> Any:
    """The parsed body. One that is nested deeper than the interpreter can follow, or holds a number or a
    character that JSON in UTF-8 cannot carry, is a wrong body and no crash."""
    try:
        data = request.data
    except RecursionError:
        raise ValidationFailed(errors=[FieldError("body", "TOO_DEEP")]) from None
    checked_request_hash("", "", data)
    return data


def value_map(rows: Sequence[Mapping[str, Any]]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for i, r in enumerate(rows):
        if r["field_key"] in out:
            raise ValidationFailed(errors=[FieldError(f"values[{i}].field_key", "DUPLICATE")])
        out[r["field_key"]] = r["value"]
    return out


Run = Callable[[Caller, uuid.UUID], Mapping[str, Any]]


def write11(view: Phase11View, run: Run, *, status: int = 200, private: bool = False) -> Response:
    """Run ``run(caller, request_id)`` once per ``Idempotency-Key``; its view is the stored answer."""
    caller, rid = view.caller(), view.rid()

    def handler(_uow: UnitOfWork) -> StoredResponse:
        body = wire(run(caller, rid))
        return StoredResponse(status, body, {"ETag": f'"{body["row_version"]}"'})

    data = _data_of(view.request)
    hashed = {"body": {"keyed": _keyed(data)}} if private else {}
    response = idempotent_response(
        view.request, endpoint=view.request.path, handler=handler, require_event=False, **hashed
    )
    response["Cache-Control"] = NO_STORE["Cache-Control"]
    return response


def _keyed(data: Any) -> str:
    text = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return salted_hmac("platform_core.api.phase11.idempotency", text, algorithm="sha256").hexdigest()
