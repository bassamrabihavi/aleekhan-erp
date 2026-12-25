"""Shared machinery of the PHASE_09 endpoints (09.4, work-ahead), on top of the PHASE_01..03 helpers.

* The permission of an operation is ``dispatch.commands.ACTION``. **None is seeded**, so the product
  answers 403 everywhere until the permission matrix has them.
* Order of the refusals: rate limit (429), session (401), permission (403), fresh second factor where the
  permission asks for it (401), ``Idempotency-Key`` (428 / 400), record scope (404), ``If-Match`` (428 / 400 /
  412 for a weak tag), body (400), then the engine.
* :func:`command` runs an engine command inside the shared idempotent write, so record, audit, event and
  stored answer commit together. As everywhere in this API, a refusal of the **engine** (4xx) is also the
  stored answer of its key. A refusal before the engine (headers, scope, shape of the body) does not use the
  key. A client that sends a new key after every refusal is always right.
* An answer is the read view of the engine. Only a count is cut (:func:`..stock_views.count_views`).
* An answer with one versioned record has its row version as ``ETag``, for the next ``If-Match``. No answer is
  ever 304: values that are derived (what a document has given, the state of a receipt) change without a new
  version.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Final

from django.db.models import Model, QuerySet
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.dispatch.commands import Outcome
from platform_core.dispatch.inputs import storable
from platform_core.dispatch.refusals import R9, error, refuse
from platform_core.dispatch.services.documents import CONFLICT_DETAIL
from platform_core.engine.errors import ClientError
from platform_core.engine.idempotency import StoredResponse, stored_problem
from platform_core.engine.uow import UnitOfWork

from ..phase01.common import body_of, if_match, utc
from ..phase03.common import Phase03View, audit_noop, http_key, paginate_batch, stored, write
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_09 body specs

NEWEST: Final = ("-created_at", "id")  # the order of the engine's query_*
Views = Callable[[Iterable[Any]], list[dict[str, Any]]]
Answer = Callable[[Caller, Outcome], dict[str, Any]]


class Phase09View(Phase03View):
    """Session, action permission, GLOBAL record scope (a grant for one org unit sees nothing)."""


def plain(value: Any) -> Any:
    """An engine view as JSON: ids as text, UTC times with ``Z``, calendar dates as ISO text."""
    if isinstance(value, Mapping):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, dt.datetime):
        return utc(value)
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value) if isinstance(value, uuid.UUID) else value


def _refuse_unstorable_text(data: Any) -> None:
    """NUL and lone surrogates are 400 here: the request hash and the answer could not encode them."""
    todo = [("body", data)]
    while todo:
        field, value = todo.pop()
        if isinstance(value, str) and not storable(value):
            refuse(R9.INVALID, field=field)
        if isinstance(value, Mapping):
            if not all(storable(k) for k in value):
                refuse(R9.INVALID, field="body")
            todo += [(k[:64] if value is data else field, v) for k, v in value.items()]
        elif isinstance(value, list):
            todo += [(field, v) for v in value]


def body(request: Request, schema: str) -> dict[str, Any]:
    _refuse_unstorable_text(request.data)
    return body_of(request, schema)


def record_of(model: type[Model], views: Views) -> Answer:
    """The record that the command names, also for a caller without the permission to read."""
    return lambda _caller, out: views([model._default_manager.get(pk=out.id)])[0]


def command(
    view: Phase09View,
    service: Callable[..., Outcome],
    *pk: uuid.UUID,
    schema: str,
    answer: Answer,
    resource: str,
    status: int = 200,
    with_warnings: bool = False,
) -> Response:
    """Run one engine command and give its ``answer``. With ``pk`` it changes an existing record, so
    ``If-Match`` is needed. Times and ids reach the engine as text, which is what it checks. An unchanged
    repeat (``enterSalesDocument``) answers 200 instead of ``status``."""
    view.in_scope()
    arguments: dict[str, Any] = {"expected_version": if_match(view)} if pk else {}
    arguments |= plain(body(view.request, schema))

    def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
        out = service(caller, *pk, **arguments, idempotency_key=http_key(view), request_id=rid)
        if out.refusal is not None:  # refused, but its own write stays (DEC-148): stored, never raised
            problem = error(out.refusal, field="document_no", detail=CONFLICT_DETAIL)
            assert isinstance(problem, ClientError)
            return stored_problem(problem, caller.context(rid))
        audit_noop(uow, action=f"{resource}.repeat", resource_type=resource, resource_id=out.id)
        done = plain(answer(caller, out))
        if with_warnings:
            done["warnings"] = list(out.warnings)
        return stored(200 if out.unchanged else status, done, done.get("row_version"))

    return write(view, run)


def listing[M: Model](
    view: Phase09View, rows: QuerySet[M], views: Views, *, ordering: tuple[str, ...] = NEWEST
) -> Response:
    """One cursor page of ``query_*``; the views of the page are built in one batch."""
    return paginate_batch(view.request, view, rows, lambda page: plain(views(page)), ordering=ordering)
