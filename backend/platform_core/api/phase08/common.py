"""Shared machinery of the PHASE_08 endpoints (08.4, independent part; WORK-AHEAD) on top of the helpers of
the earlier phases.

* Permission per operation = ``x-aleekhan-permission`` of ``docs/api/planned/phase-08.yaml``, with fresh MFA
  where the permission is flagged. Who holds it: the matrix migration of the quality core (N8-1; version
  and decision id are temporary labels). Rule gates, maker-checker and state rules live in the engine
  (``quality/``) and come back as problem+json with the reason in ``errors[0].code``.
* Reads go through ``quality.services.reads``: 403 without the permission, 404 for a record outside the
  scope, and a list shows exactly the records that the object read would return.
* Writes (:func:`command`): ``Idempotency-Key`` -> one transaction with the engine's unit of work (audit and
  outbox); the engine compares ``If-Match`` under the row lock (412). The answer is the record as stored.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from django.db import models
from django.http import HttpResponse
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.quality.commands import Outcome
from platform_core.quality.refusals import R8, refuse
from platform_core.quality.services import files, reads

from ..phase01.common import body_of, etag_response, if_match
from ..phase03.common import Phase03View, http_key, paginate_batch, stored, write
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_08 body specs
from . import serializers as S

NEWEST: Final = ("-created_at", "-id")
NEWEST_REVISION: Final = ("-revision_no", "-id")

Rows = Callable[[Sequence[Any]], list[dict[str, Any]]]


class Phase08View(Phase03View):
    """PHASE_08 endpoint: session + quality permission (+ MFA step-up); the engine checks the record scope."""


def one(kind: str, view: Phase08View, record_id: uuid.UUID, rows: Rows) -> Response:
    obj = reads.get_record(view.caller(), kind, record_id)
    return etag_response(rows([obj])[0], obj.row_version)


def page(
    view: Phase08View,
    qs: models.QuerySet[Any],
    rows: Rows,
    filters: Mapping[str, Any],
    *,
    ordering: tuple[str, ...] = NEWEST,
) -> Response:
    """One cursor page; a filter that was not given (None) is left out."""
    given = {k: v for k, v in filters.items() if v is not None}
    return paginate_batch(view.request, view, qs.filter(**given), rows, ordering=ordering)


def file_page(view: Phase08View, kind: str, record_id: uuid.UUID) -> Response:
    """The files of one record (``services.files``), with the permission and scope of the record."""
    found = files.files(view.caller(), kind, record_id)
    rows = S.record_files(files.attached_ids(kind, record_id))
    return page(view, found, rows, {}, ordering=("-uploaded_at", "-id"))


def file_content(view: Phase08View, kind: str, record_id: uuid.UUID, revision_id: uuid.UUID) -> HttpResponse:
    """The bytes of one of them, as the documents module sends them: attachment, never rendered, audited."""
    rev, file = files.download(view.caller(), kind, record_id, revision_id, request_id=view.rid())
    response = HttpResponse(file.data, content_type="application/octet-stream")
    for key, value in file.headers.items():
        response[key] = value
    response["ETag"] = f'"{rev.row_version}"'
    return response


def _check_unicode(request: Request) -> None:
    """A lone surrogate (value or field name) is 400. Checked on the whole body, before it is hashed for the
    ``Idempotency-Key`` and before a refusal could repeat it (REV-1242)."""
    try:
        json.dumps(request.data, ensure_ascii=False).encode()
    except UnicodeEncodeError:
        refuse(R8.INVALID, detail="the body holds text that is not valid Unicode")


def command(
    view: Phase08View,
    fn: Callable[..., Outcome],
    schema: str,
    model: type[models.Model],
    rows: Rows,
    *ids: uuid.UUID,
    versioned: bool = True,
    status: int = 200,
    edit: bool = False,
    rename: Mapping[str, str] | None = None,
    later: Sequence[str] = (),
) -> Response:
    """Run one engine command with the validated body. ``edit``: the body is the engine's ``changes``.
    ``rename``: contract field -> engine argument. ``later``: contract fields that need another phase; they
    are refused by name while they carry a value, never ignored."""
    extra: dict[str, Any] = {"expected_version": if_match(view)} if versioned else {}
    _check_unicode(view.request)
    data = body_of(view.request, schema)
    for name in later:
        if data.pop(name, None) is not None:
            refuse(R8.UPSTREAM_PHASE_NOT_AVAILABLE, field=name, detail="waits for another phase")
    names = rename or {}
    data = {names.get(k, k): v for k, v in data.items()}
    arguments = {"changes": data} if edit else data

    def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
        out = fn(caller, *ids, **arguments, **extra, idempotency_key=http_key(view), request_id=rid)
        obj: Any = model._default_manager.get(pk=out.id)
        return stored(status, rows([obj])[0], obj.row_version)

    return write(view, run)
