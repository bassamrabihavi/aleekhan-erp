"""Shared machinery of the PHASE_05 endpoints (05.4) on top of the PHASE_01..04 helpers.

* Permission per operation = matrix v5.0 (DEC-084 (a) APPROVED, migration 0049; ``x-aleekhan-permission``),
  fresh MFA step-up for the eight approvals and ``planning.schedule.apply``. Maker != checker, SoD and the
  closed FastTrack approval (DEC-014) are enforced by the engine and come back as problem+json with the stable
  ``errors[0].code`` (``phase05_refusal_reasons``).
* Record scope: most PHASE_05 grants are GLOBAL (``Phase02View`` rules: object outside 404, list empty). The
  ``line_supervisor`` grants are LINE scope = an ORG_UNIT assignment of ``resource_line.org_unit_id``
  (matrix v5.0): the line-bound records (lines, roster entries, assignments, absences, machines, downtimes,
  scheduled operations, available capacity) are filtered / checked through the record's line
  (:func:`line_filter`, :func:`require_line`) - a list never shows what the object endpoint answers 404 for.
* Writes: ``Idempotency-Key`` -> :func:`~platform_core.api.phase03.common.write` (one transaction with the
  engine's unit of work, audit + outbox). ``startScenarioRun`` passes the HTTP key to the engine (its own
  idempotency key) and answers 202: the run is QUEUED as a ``capacity_solve`` job and executed by the worker
  (``manage.py run_capacity_solves``).
* Forecast lines are versioned by their program version (the version's ``row_version`` is the ``ETag`` /
  ``If-Match`` of a line write); calendar content by its revision.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Final

from django.db.models import Q
from rest_framework.request import Request

from platform_core.authz import policy as P
from platform_core.engine.errors import FieldError, NotFound, ValidationFailed, VersionConflict
from platform_core.planning.p5common import line_record

from ..phase01.common import parse_ts
from ..phase04.common import Phase04View, locked_version, uuids, version_of
from . import bodies as _bodies  # noqa: F401 - registers the PHASE_05 body specs

NEWEST: Final = ("-created_at", "-id")
MAX_WINDOW_DAYS: Final = 92  # TECHNICAL DEFAULT (response size) = planning.capacity.MAX_SPAN_DAYS


class Phase05View(Phase04View):
    """PHASE_05 endpoint: session + action permission of matrix v5.0 (+ MFA step-up) + record scope."""


def line_filter(view: Phase05View, field: str, action: str | None = None) -> Q:
    """``Q`` of the records whose line (``field`` = the path of the line's ``org_unit_id``) the caller may see
    for ``action`` (GLOBAL grant: everything; LINE grant: its org units; nothing else: matches nothing)."""
    return P.scope_q(view.caller(), action or view.required_action, unit_field=field, owner_fields=())


def require_line(view: Phase05View, line_id: uuid.UUID | None, action: str | None = None) -> None:
    """404 for a record whose line is outside the caller's grants of ``action`` (SEC-01)."""
    P.require_record(view.caller(), action or view.required_action, line_record(line_id))


def check_version(current: int, expected: int) -> None:
    if current != expected:
        raise VersionConflict("row_version does not match the current version")


def query_ts(request: Request, name: str, *, required: bool = True) -> dt.datetime | None:
    raw = request.query_params.get(name)
    if raw is None:
        if required:
            raise ValidationFailed(errors=[FieldError(name, "REQUIRED")])
        return None
    try:
        return parse_ts(raw, name)
    except ValidationFailed:
        raise ValidationFailed(errors=[FieldError(name, "INVALID_TIMESTAMP")]) from None


def query_window(request: Request) -> tuple[dt.datetime, dt.datetime]:
    """``from`` / ``to`` (UTC, half-open, at most :data:`MAX_WINDOW_DAYS`)."""
    lo, hi = query_ts(request, "from"), query_ts(request, "to")
    assert lo is not None and hi is not None
    if not lo < hi:
        raise ValidationFailed(errors=[FieldError("to", "INTERVAL_INVALID")])
    if hi - lo > dt.timedelta(days=MAX_WINDOW_DAYS):
        raise ValidationFailed(errors=[FieldError("to", "HORIZON_TOO_LONG")])
    return lo, hi


def query_date(request: Request, name: str) -> dt.date:
    raw = request.query_params.get(name)
    if raw is None:
        raise ValidationFailed(errors=[FieldError(name, "REQUIRED")])
    try:
        if len(raw) != 10:
            raise ValueError
        return dt.date.fromisoformat(raw)
    except ValueError:
        raise ValidationFailed(errors=[FieldError(name, "INVALID_DATE")]) from None


def clock(value: str) -> dt.time:
    """``HH:MM`` (pattern checked by the body validator) -> a naive local wall time."""
    hh, mm = value.split(":")
    return dt.time(int(hh), int(mm))


def must_exist[T](found: T | None) -> T:
    if found is None:
        raise NotFound()
    return found


__all__ = [
    "NEWEST",
    "Phase05View",
    "check_version",
    "clock",
    "line_filter",
    "locked_version",
    "must_exist",
    "query_date",
    "query_ts",
    "query_window",
    "require_line",
    "uuids",
    "version_of",
]
