"""DRF glue for idempotent writes (openapi-draft: ``Idempotency-Key`` on every mutating request).

``idempotent_response(request, endpoint=..., handler=...)``:

1. requires an authenticated principal (401) and a UUID ``Idempotency-Key`` (428 / 400);
2. runs ``engine.idempotency.run_idempotent`` with a :class:`RequestContext` carrying the actor and the
   request id (so audit/outbox rows are correlated);
3. turns the stored response into a DRF :class:`Response`; a replay carries ``Idempotent-Replayed: true``.

Deterministic client errors raised by the handler (e.g. 400, 404, 409 RULE_NOT_APPROVED, 412) are stored and
replayed for the same key + same request (REV-0012, docs/engine/README.md section 2). A replayed problem keeps
the ``request_id`` of the original request (it points to the original audit trail); the response header
``X-Request-ID`` is the id of the current request.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import NotFound
from platform_core.engine.idempotency import StoredResponse, parse_idempotency_key, run_idempotent
from platform_core.engine.uow import UnitOfWork
from platform_core.models import IdempotencyRecord

from .permissions import require_principal
from .request_id import request_id_of

REPLAY_HEADER = "Idempotent-Replayed"


_UNSET: Any = object()
_MAX_ENDPOINT = IdempotencyRecord._meta.get_field("endpoint").max_length or 0


def idempotent_response(
    request: Request,
    *,
    endpoint: str,
    handler: Callable[[UnitOfWork], StoredResponse],
    body: Any = _UNSET,
    require_event: bool = True,
) -> Response:
    """``body`` overrides the hashed request body (e.g. multipart uploads hash the file digest, never the
    bytes); ``require_event=False`` for writes whose effect is audited by the service without own event."""
    principal = require_principal(request)
    if request.method is None:  # pragma: no cover - DRF always sets the method
        raise ValueError("request without method")
    key = parse_idempotency_key(request.headers.get("Idempotency-Key"))
    if "\x00" in endpoint or len(endpoint) > _MAX_ENDPOINT:
        raise NotFound()  # a key in the path that no record can have
    caller = getattr(principal, "caller", None)
    if isinstance(caller, Caller) and caller.user_id == principal.actor_id:
        ctx = caller.context(request_id_of(request))  # session handle + network zone in audit rows
    else:
        ctx = RequestContext(Actor.user(principal.actor_id), request_id=request_id_of(request))
    result = run_idempotent(
        ctx,
        key=key,
        method=request.method.upper(),
        endpoint=endpoint,
        body=request.data if body is _UNSET else body,
        handler=handler,
        require_event=require_event,
    )
    stored = result.response
    headers = {k: v for k, v in stored.headers.items() if k.lower() != "content-type"}
    content_type = next((v for k, v in stored.headers.items() if k.lower() == "content-type"), None)
    if result.replayed:
        headers[REPLAY_HEADER] = "true"
    return Response(stored.body, status=stored.status, headers=headers, content_type=content_type)
