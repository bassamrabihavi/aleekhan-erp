"""Shared machinery of the PHASE_06 endpoints (06.4) on top of the PHASE_01..05 helpers.

* Permission per operation = matrix v6.0 (DEC-094 APPROVED, migration 0054; ``x-aleekhan-permission``), fresh
  MFA step-up for the flagged permissions (approvals, postings with business approval, QA decisions).
  Maker != checker, separation of duty (receipt only by Warehouse, QA release only by QA) and the rule gates
  (``warehouse/gates.py``: 409 ``RULE_NOT_APPROVED`` naming the decision) are enforced by the engine and come
  back as problem+json with the stable ``errors[0].code`` (``phase06_refusal_reasons``).
* Record scope: every PHASE_06 grant is GLOBAL scope (matrix v6.0, section 14: one material warehouse), so a
  record is visible only through a GLOBAL grant of the action - object outside it 404 (BOLA), list empty.
* Writes: ``Idempotency-Key`` -> :func:`~platform_core.api.phase03.common.write` (one transaction with the
  engine's unit of work, audit + outbox). Stock postings (receipt, move, return, opening, issue) pass the HTTP
  key to the engine as its own idempotency key (same key + same payload = the first result; another payload
  = 422 ``IDEMPOTENCY_PAYLOAD_MISMATCH``). ``If-Match`` on every action on an existing record: the engine
  checks the row version where it takes one; otherwise :func:`expect_version` locks the record inside the
  write transaction (after the audit chain lock of the outer unit of work) and answers 412 on a stale version.
* Rahkaran stays read only: no endpoint writes to Rahkaran (ADR-001); reconciliation creates findings only.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db import models
from rest_framework.request import Request

from platform_core.authz import policy as P
from platform_core.engine.errors import FieldError, NotFound, ValidationFailed, VersionConflict

from ..phase02.common import GLOBAL
from ..phase05.common import Phase05View
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_06 body specs

NEWEST: Final = ("-created_at", "-id")


class Phase06View(Phase05View):
    """PHASE_06 endpoint: session + action permission of matrix v6.0 (+ MFA step-up) + GLOBAL record scope."""


def can(view: Phase06View, action: str) -> bool:
    return P.can(view.caller(), action, GLOBAL)


def expect_version(model: type[models.Model], pk: Any, expected: int) -> None:
    """Inside the write transaction: lock the record and compare its ``row_version`` (404 / 412)."""
    row = (
        model._default_manager.select_for_update().filter(pk=pk).values_list("row_version", flat=True).first()
    )
    if row is None:
        raise NotFound()
    if int(row) != expected:
        raise VersionConflict("row_version does not match the current version")


def query_int(request: Request, name: str, default: int) -> int:
    """An integer query parameter (400 ``INVALID`` when it is not an integer; the engine checks the range)."""
    raw = request.query_params.get(name)
    if raw is None:
        return default
    if not raw.lstrip("-").isdigit() or len(raw) > 9:
        raise ValidationFailed(errors=[FieldError(name, "INVALID")])
    return int(raw)


def key_of(view: Phase06View) -> uuid.UUID:
    from ..phase03.common import http_key

    return http_key(view)
