"""Shared machinery of the PHASE_04 endpoints (04.4) on top of the PHASE_01 / 02 / 03 helpers.

* Permission per operation = matrix v4.0 (DEC-074, migration 0042; ``x-aleekhan-permission``), MFA step-up for
  the flagged permissions; every PHASE_04 grant is GLOBAL scope, so a record outside it is 404 and a list
  empty
  (``Phase02View`` rules). Maker != checker, SoD and the closed rules (DEC-010 / DEC-011 / DEC-031 (a)) are
  enforced
  by the engine and come back as problem+json with the stable ``errors[0].code`` (``phase04_refusals``).
* Writes: ``Idempotency-Key`` -> :func:`~platform_core.api.phase03.common.write` (one transaction with the
  engine's
  unit of work, audit + outbox; a replay answers the stored response with ``Idempotent-Replayed``). The
  observation / correction writes pass the HTTP key to the engine as its own idempotency key.
* Children of a BOM / OPC revision (nodes, lines, operations, dependencies, resource requirements) are
  versioned
  by their revision: a child update / removal takes the revision ``If-Match``; a child create locks the DRAFT
  revision (:func:`locked_version`); every child write answers the revision's new version in ``ETag``.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db import models

from platform_core.engine.errors import FieldError, NotFound, ValidationFailed

from ..phase01.common import UUID_RE
from ..phase03.common import Phase03View
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_04 body specs

NEWEST: Final = ("-created_at", "-id")
LIST_CAP: Final = 200  # non-paginated reference lists (units, roles): contract maxItems
CHILD_CAP: Final = 2000  # nodes / lines of one revision: contract maxItems


class Phase04View(Phase03View):
    """PHASE_04 endpoint: session + action permission of matrix v4.0 (+ MFA step-up) + GLOBAL record scope."""


def uuids(values: Any, field: str) -> list[uuid.UUID]:
    """A list of UUID strings of a body (the validator checked the list shape); 400 on a malformed item."""
    out: list[uuid.UUID] = []
    errors: list[FieldError] = []
    for i, raw in enumerate(values or []):
        if not isinstance(raw, str) or not UUID_RE.fullmatch(raw):
            errors.append(FieldError(f"{field}[{i}]", "INVALID_UUID"))
        else:
            out.append(uuid.UUID(raw))
    if errors:
        raise ValidationFailed(errors=errors[:100])
    return out


def locked_version(model: type[models.Model], pk: Any) -> int:
    """Inside the write transaction: lock the owning revision and return its version (404 when absent)."""
    row = (
        model._default_manager.select_for_update().filter(pk=pk).values_list("row_version", flat=True).first()
    )
    if row is None:
        raise NotFound()
    return int(row)


def version_of(model: type[models.Model], pk: Any) -> int:
    row = model._default_manager.filter(pk=pk).values_list("row_version", flat=True).first()
    if row is None:
        raise NotFound()
    return int(row)
