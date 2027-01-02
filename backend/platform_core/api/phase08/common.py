"""Shared machinery of the PHASE_08 endpoints (08.4; WORK-AHEAD) on top of the helpers of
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

import base64
import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from django.db import models
from django.db.models import Q
from django.http import HttpResponse
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.documents import service as documents
from platform_core.engine.errors import FieldError, PayloadTooLarge, ValidationFailed
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.params.values import effective_int
from platform_core.quality.commands import Outcome
from platform_core.quality.refusals import R8, refuse
from platform_core.quality.services import files, reads, uploads

from ..idempotent import idempotent_response
from ..pagination import MAX_CURSOR_LEN, AleekhanCursorPagination
from ..phase01.common import NO_STORE, body_of, etag_response, if_match
from ..phase03.common import Phase03View, http_key, paginate_batch, stored, write
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_08 body specs
from . import serializers as S

UPLOAD: Final = uploads.RIGHT
NEWEST: Final = ("-created_at", "-id")
NEWEST_REVISION: Final = ("-revision_no", "-id")

Rows = Callable[[Sequence[Any]], list[dict[str, Any]]]
Answer = tuple[dict[str, Any], int]  # body, version for the ETag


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


def merged_page(view: Phase08View, parts: Sequence[models.QuerySet[Any]], rows: Rows) -> Response:
    """One page over several kinds of record, newest first by (``created_at``, id). The cursor is the last
    pair shown; every kind is asked for one page beyond it, so nothing is skipped or shown twice."""
    pager = AleekhanCursorPagination()
    size = pager.get_page_size(view.request)
    after = _decode(view.request.query_params.get("cursor"))
    found: list[Any] = []
    for qs in parts:
        if after is not None:
            at, pk = after
            qs = qs.filter(Q(created_at__lt=at) | Q(created_at=at, pk__lt=pk))
        found += qs.order_by(*NEWEST)[: size + 1]
    found.sort(key=lambda x: (x.created_at, x.pk), reverse=True)
    shown = found[:size]
    more = _encode(shown[-1]) if len(found) > size else None
    data = {"items": rows(shown), "page": {"page_size": size, "next_cursor": more}}
    return Response(data, headers=NO_STORE)


def _encode(obj: Any) -> str:
    text = f"m:{obj.created_at.astimezone(dt.UTC).isoformat()}|{obj.pk}"
    return base64.urlsafe_b64encode(text.encode("ascii")).decode("ascii").rstrip("=")


def _decode(raw: str | None) -> tuple[dt.datetime, uuid.UUID] | None:
    if raw is None:
        return None
    try:
        if len(raw) > MAX_CURSOR_LEN:
            raise ValueError
        text = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("ascii")
        at, pk = text.removeprefix("m:").split("|")
        when = dt.datetime.fromisoformat(at)
        if not text.startswith("m:") or when.tzinfo is None:
            raise ValueError
        return when.astimezone(dt.UTC), uuid.UUID(pk)
    except (ValueError, OverflowError, UnicodeError):
        raise ValidationFailed(
            "cursor is malformed or expired", errors=[FieldError(field="cursor", code="INVALID_CURSOR")]
        ) from None


def file_page(view: Phase08View, kind: str, record_id: uuid.UUID) -> Response:
    """The files of one record (``services.files``), with the permission and scope of the record."""
    found = files.listed(view.caller(), kind, record_id)
    rows = S.record_files(files.attached_ids(kind, record_id))
    return page(view, found, rows, {}, ordering=("-uploaded_at", "-id"))


def file_upload(view: Phase08View, fn: Callable[..., Outcome], kind: str, record_id: uuid.UUID) -> Response:
    """One file for one record (``services.uploads``, DEC-169), ``multipart/form-data`` with ``file`` only.
    The answer is its line in the list of files; ``scan_status`` says that the virus scan still runs."""
    caller = view.caller()
    reads.get_record(caller, kind, record_id)  # before any byte is read
    form: Any = view.request.data
    unknown = sorted((set(form.keys()) | set(view.request.FILES.keys())) - {"file"})
    if unknown:
        raise ValidationFailed(errors=[FieldError(str(k)[:64], "UNKNOWN_FIELD") for k in unknown])
    sent = view.request.FILES.get("file")
    if sent is None:
        raise ValidationFailed(errors=[FieldError("file", "REQUIRED")])
    if sent.size is None or sent.size > effective_int("document_upload_max_bytes"):
        raise PayloadTooLarge("the file exceeds document_upload_max_bytes (DEC-053)")
    data, name = sent.read(), str(sent.name or "upload")

    def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
        with documents.received_file(name, data) as file:
            out = fn(caller, record_id, file=file, idempotency_key=http_key(view), request_id=rid)
        rev = files.listed(caller, kind, record_id).get(pk=out.id)
        return stored(202, S.record_files(())([rev])[0])

    return idempotent_response(
        view.request,
        endpoint=view.request.path,
        handler=lambda uow: run(caller, view.rid(), uow),
        require_event=False,
        body={"filename": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)},
    )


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
    **options: Any,
) -> Response:
    """:func:`command_as` whose answer is the record itself, as stored, with its version as ETag."""

    def answer(out: Outcome) -> Answer:
        obj: Any = model._default_manager.get(pk=out.id)
        return rows([obj])[0], obj.row_version

    return command_as(view, fn, schema, answer, *ids, **options)


def command_as(
    view: Phase08View,
    fn: Callable[..., Outcome],
    schema: str,
    answer: Callable[[Outcome], Answer],
    *ids: uuid.UUID,
    versioned: bool = True,
    status: int = 200,
    edit: bool = False,
    rename: Mapping[str, str] | None = None,
    later: Sequence[str] = (),
    open_rules: Mapping[str, R8] | None = None,
) -> Response:
    """Run one engine command with the validated body; ``answer`` makes the body and the version for the
    ETag of what it stored. ``edit``: the body is the engine's ``changes``.
    ``rename``: contract field -> engine argument. ``later``: contract fields that need another phase; they
    are refused by name while they carry a value, never ignored. ``open_rules``: fields whose rule is an open
    decision, the same with its reason (409 ``RULE_NOT_APPROVED``)."""
    extra: dict[str, Any] = {"expected_version": if_match(view)} if versioned else {}
    _check_unicode(view.request)
    data = body_of(view.request, schema)
    for name in later:
        if data.pop(name, None) is not None:
            refuse(R8.UPSTREAM_PHASE_NOT_AVAILABLE, field=name, detail="waits for another phase")
    for name, reason in (open_rules or {}).items():
        if data.pop(name, None) is not None:
            refuse(reason, field=name, detail="the rule is not decided")
    names = rename or {}
    data = {names.get(k, k): v for k, v in data.items()}
    arguments = {"changes": data} if edit else data

    def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
        out = fn(caller, *ids, **arguments, **extra, idempotency_key=http_key(view), request_id=rid)
        body, version = answer(out)
        return stored(status, body, version)

    return write(view, run)
