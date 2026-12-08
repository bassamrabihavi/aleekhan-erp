"""Shared machinery of the PHASE_03 endpoints (03.4) on top of the PHASE_01 / PHASE_02 helpers.

* Record scope (matrix v3.0, DEC-062): every PHASE_03 grant is GLOBAL scope, so a record is visible only via
  a GLOBAL-scope assignment of the action - object outside it 404, list empty (``Phase02View`` rules).
* Writes (:func:`write`): ``Idempotency-Key`` -> ``run_idempotent``; the engine use case runs
  inside that transaction (its unit of work nests as a savepoint), so the engine's audit + outbox rows, the
  write and the idempotency record commit together. A use case that finds nothing to change (same DXF bytes
  and name again, an existing extraction run, no new tracker suggestion) still leaves one audit row
  (:func:`audit_noop`): every accepted write is audited.
* Engine use cases that carry their own idempotency key (die-code reservation, fabrication request, receipt,
  movement, inspection) receive the HTTP ``Idempotency-Key`` (:func:`http_key`), like ``issueProductCode``.
* Lists (:func:`paginate_batch`): cursor pagination over a deterministic ordering ending in a unique key; the
  page is serialised in one batch (codes, projections and items are read once per page, never per row).
* Read models never invent a number: a figure owned by a later phase or blocked by an open decision is an
  explicit marker (:data:`AT_RISK_NOT_DECIDED`, ``unavailable`` sections), never 0.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from typing import Any, Final

from django.db import models
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse, parse_idempotency_key
from platform_core.engine.uow import UnitOfWork

from ..idempotent import idempotent_response
from ..pagination import AleekhanCursorPagination
from ..phase01.common import NO_STORE
from ..phase02.common import Phase02View
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_03 body specs

AT_RISK_NOT_DECIDED: Final = {"status": "RULE_NOT_APPROVED", "decision_id": "DEC-067"}


class Phase03View(Phase02View):
    """PHASE_03 endpoint: session + action permission of matrix v3.0 (+ MFA step-up) + GLOBAL record scope."""


Handler = Callable[[Caller, uuid.UUID, UnitOfWork], StoredResponse]


def write(view: Phase03View, handler: Handler) -> Response:
    """Run ``handler(caller, request_id, uow)`` once per ``Idempotency-Key`` (428 without, 422 on reuse with
    another body; a stored response is replayed with ``Idempotent-Replayed: true``)."""
    caller = view.caller()
    rid = view.rid()

    def run(uow: UnitOfWork) -> StoredResponse:
        return handler(caller, rid, uow)

    return idempotent_response(view.request, endpoint=view.request.path, handler=run, require_event=False)


def http_key(view: Phase03View) -> uuid.UUID:
    """The request's ``Idempotency-Key`` (already validated by ``Phase01View.initial``)."""
    key = parse_idempotency_key(view.request.headers.get("Idempotency-Key"))
    assert key is not None
    return key


def audit_noop(uow: UnitOfWork, *, action: str, resource_type: str, resource_id: Any) -> None:
    """One audit row for an accepted write the engine found nothing to change for (no outbox event: nothing
    changed for a consumer)."""
    if not uow.audit_events:
        uow.audit(
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            scope={"effect": "none"},
        )


def stored(status: int, body: Any, version: int | None = None) -> StoredResponse:
    headers = {"ETag": f'"{version}"'} if version is not None else {}
    return StoredResponse(status, body, headers)


def paginate_batch[M: models.Model](
    request: Request,
    view: Phase03View,
    qs: models.QuerySet[M],
    serialize: Callable[[Sequence[M]], list[dict[str, Any]]],
    *,
    ordering: tuple[str, ...],
) -> Response:
    """Cursor page over ``ordering`` (its last field must be unique); ``serialize`` gets the whole page."""
    paginator = AleekhanCursorPagination()
    paginator.ordering = ordering  # type: ignore[assignment]  # DRF accepts a tuple (position = first field)
    page = paginator.paginate_queryset(qs, request, view)
    assert page is not None
    response = paginator.get_paginated_response(serialize(page))
    for k, v in NO_STORE.items():
        response[k] = v
    return response


def query_bool(request: Request, name: str) -> bool | None:
    from platform_core.engine.errors import FieldError, ValidationFailed

    raw = request.query_params.get(name)
    if raw is None:
        return None
    if raw not in ("true", "false"):
        raise ValidationFailed(errors=[FieldError(name, "INVALID_CHOICE")])
    return raw == "true"
