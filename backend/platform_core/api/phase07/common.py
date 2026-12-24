"""Shared machinery of the PHASE_07 endpoints (07.4) on top of the PHASE_01..05 helpers. The contract is still
the planned file ``docs/api/planned/phase-07.yaml`` (work ahead; ``openapi-draft.yaml`` is untouched).

* Permission per operation = matrix v7.0 (DEC-112 (a), migration 0703), fresh MFA for the flagged ones. The
  services check it again, with the record scope, before and behind their locks.
* Record scope: a record is visible through a GLOBAL grant or through the line it stands on (the org unit of
  the line). A batch stands on the lines of its operations, an order on those of its batches; work without a
  line is seen factory-wide only. Lists and single records use the same condition (:func:`on_line`,
  :func:`of_batch`, :func:`of_order`), so a list never shows what the record endpoint answers 404 for.
* Writes: ``Idempotency-Key`` -> :func:`write`. Commands on quantities pass the key on to the service, where
  it is kept for ever (P07-INV-05); the others take ``If-Match``, or refuse a second record of the same thing.
* Operations whose rule is not decided are routed and answer 409 ``RULE_NOT_APPROVED`` with the decision
  (:func:`undecided`), as in the earlier phases. The material operations have no service and are not routed.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from django.db import models
from django.db.models import Q
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz import policy as P
from platform_core.authz.policy import Caller
from platform_core.engine.errors import AccessDenied, IdempotencyKeyReused, NotFound
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.production.closed_keys import is_closed
from platform_core.production.models import BatchOperation
from platform_core.production.refusals import R7, refuse
from platform_core.production.waiting import not_decided_yet

from ..idempotent import idempotent_response
from ..permissions import ACCESS_POLICY, ScopedPermission, require_principal
from ..phase01.common import body_of, if_match, query_uuid, utc_req
from ..phase02.common import GLOBAL
from ..phase03.common import Handler, audit_noop, http_key, stored
from ..phase03.common import write as write_once
from ..phase04.common import uuids
from ..phase05.common import Phase05View, line_filter, query_date
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_07 body specs

LINE: Final = "line__org_unit_id"


class Phase07View(Phase05View):
    """PHASE_07 endpoint: session + action permission of matrix v7.0 (+ MFA step-up) + line scope."""


def write_permissions() -> tuple[str, ...]:
    """The permissions of all routed writes, read from the views, so a new write is never forgotten."""
    from .urls import urlpatterns  # the routes import the views

    found = set()
    for p in urlpatterns:
        view: Any = getattr(p.callback, "view_class", None)
        if view is None or ScopedPermission not in view.permission_classes:
            continue
        if any(hasattr(view, x) for x in ("post", "put", "patch", "delete")):
            found.add(view.write_action or view.required_action)
    return tuple(sorted(found))


def require_sender(view: Phase07View) -> None:
    """Whoever may send a write of PHASE_07 may also ask what became of his own one (``closeCommand``): any
    permission of a write is enough. No second factor: dropping an own request does nothing that needs one."""
    principal = require_principal(view.request)
    if not any(ACCESS_POLICY.allows_action(principal, a) for a in write_permissions()):
        raise AccessDenied()


type Command = Callable[..., Any]
type Show = Callable[[Any], Mapping[str, Any]]


# ------------------------------------------------------------------------------------------- scope
def everywhere(view: Phase07View) -> bool:
    return P.can(view.caller(), view.required_action, GLOBAL)


def _operations(view: Phase07View) -> models.QuerySet[BatchOperation]:
    return BatchOperation.objects.filter(line_filter(view, LINE))


def on_line(view: Phase07View, path: str = "line") -> Q:
    """``path``: the line of the record."""
    return line_filter(view, f"{path}__org_unit_id")


def of_batch(view: Phase07View, path: str = "work_batch") -> Q:
    if everywhere(view):
        return Q()
    return Q(**{f"{path}__in": _operations(view).values("work_batch_id")})


def of_order(view: Phase07View, path: str = "work_order") -> Q:
    if everywhere(view):
        return Q()
    return Q(**{f"{path}__in": _operations(view).values("work_batch__work_order_id")})


def one[M: models.Model](qs: models.QuerySet[M], pk: uuid.UUID) -> M:
    """The record, or 404; ``qs`` holds what the caller may see."""
    row = qs.filter(pk=pk).first()
    if row is None:
        raise NotFound()
    return row


# ------------------------------------------------------------------------------------------- queries
def by_ids[M: models.Model](
    request: Request, qs: models.QuerySet[M], fields: Mapping[str, str]
) -> models.QuerySet[M]:
    """Query parameter -> column, each an optional id."""
    for name, field in fields.items():
        value = query_uuid(request, name)
        if value is not None:
            qs = qs.filter(**{field: value})
    return qs


def dated(response: Response, now: dt.datetime) -> Response:
    """A page of a list with the clock of the server, for whatever the reader counts from today."""
    response.data["as_of"] = utc_req(now)
    return response


def optional_date(request: Request, name: str) -> dt.date | None:
    return query_date(request, name) if name in request.query_params else None


# ------------------------------------------------------------------------------------------- writes
def write(view: Phase05View, handler: Handler, *, file: Mapping[str, Any] | None = None) -> Response:
    """One write per key, also for the machine stops of PHASE_05 (REV-1163); a key its sender has closed is
    told apart from a key used for something else.
    ``file``: name, size and hash of an upload; they stand for the body, whose bytes are kept nowhere."""
    try:
        if file is None:
            return write_once(view, handler)
        caller, rid = view.caller(), view.rid()
        return idempotent_response(
            view.request,
            endpoint=view.request.path,
            handler=lambda uow: handler(caller, rid, uow),
            require_event=False,
            body=file,
        )
    except IdempotencyKeyReused:
        if is_closed(view.caller().user_id, http_key(view)):
            refuse(R7.COMMAND_CANCELLED, detail="the sender dropped this request before it arrived")
        raise


def command(
    view: Phase07View,
    act: Command,
    *args: Any,
    show: Show,
    status: int = 200,
    body: str | None = None,
    keyed: bool = False,
    versioned: bool = False,
    lists: tuple[str, ...] = (),
    **fixed: Any,
) -> Response:
    """One service call: the body (validated against the schema ``body``) becomes its keywords. ``keyed``: the
    ``Idempotency-Key`` goes on to the service; ``versioned``: ``If-Match`` does. ``lists``: id lists of the
    body. ``show`` serialises what the service returns; its ``row_version`` becomes the ETag.

    A service that finds nothing to do (the same content again, or a permanent key whose first call is older
    than the stored answers) writes nothing; the existing record is answered with the same status, and one
    audit row says that nothing changed (REV-1026)."""
    given = dict(fixed)
    if versioned:
        given["expected_version"] = if_match(view)
    if body is not None:
        given |= body_of(view.request, body)
    for name in lists:
        if given.get(name) is not None:
            given[name] = uuids(given[name], name)
    if keyed:
        given["idempotency_key"] = str(http_key(view))

    def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
        out = dict(show(act(caller, *args, request_id=rid, **given)))
        audit_noop(
            uow,
            action=f"production.{act.__name__.lstrip('_')}.no_change",
            resource_type="production.command",
            resource_id=next(iter(out.values())),  # the id of the record comes first
        )
        return stored(status, out, out.get("row_version"))

    return write(view, run)


# ------------------------------------------------------------------------------------------- not decided
def undecided(
    view: Phase07View, operation: str, *, body: str | None = None, versioned: bool = False
) -> Response:
    """An operation whose rule waits for the employer: key, version and body are checked as they will be, then
    409 with the number of the decision. Nothing is read of the record and nothing is written."""
    if view.request.method == "GET":
        not_decided_yet(view.caller(), operation)
    if versioned:
        if_match(view)
    if body is not None:
        body_of(view.request, body)

    def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
        not_decided_yet(caller, operation)

    return write(view, run)
