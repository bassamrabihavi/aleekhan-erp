"""Shared helpers of the PHASE_05 use cases (05.3).

Same service style as PHASE_03 / PHASE_04: every write runs in one unit of work (write + audit + catalogued
outbox event), opened **before** the business row lock; the caller's permission is checked first (403 / 404
/ 401 fresh MFA for the matrix v5.0 flags, DEC-084 (a) PROVISIONAL); a state change needs the caller's
``expected_version`` (412 on a stale version - a replay can never apply twice); maker != checker (DEC-032,
INV-05-13). Creates without a natural key use a domain rule (one open version per program, one open
FastTrack per serial, one active run per scenario, the run's idempotency key) so a replay is refused or
returns the same row instead of creating a duplicate.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from platform_core.authz.policy import Caller, Decision, RecordScope
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering.common import authorize as _authorize
from platform_core.engineering.common import check_version, lock, record
from platform_core.engineering.phase04_common import canonical_json, dec_text, sha256_of
from platform_core.product_identity.usecase import authorize as _authorize_record

from .refusals import R5, refuse

__all__ = [
    "authorize",
    "authorize_line",
    "aware",
    "canonical_json",
    "check_version",
    "dec_text",
    "decimal_text",
    "edge5",
    "interval",
    "line_record",
    "lock",
    "not_same",
    "reason5",
    "record5",
    "sha256_of",
    "text5",
    "uuid5_of",
]

_MAX_QTY: Final = Decimal("999999999999")


def authorize(caller: Caller, action: str) -> Decision:
    return _authorize(caller, action)


def line_record(line_id: uuid.UUID | None) -> RecordScope:
    """05.4: record scope of a line-bound record (matrix v5.0: the ``line_supervisor`` LINE scope is an
    ORG_UNIT assignment of ``resource_line.org_unit_id``). No line / no org unit = a GLOBAL grant is
    needed."""
    from platform_core.resources.models import LineInstance

    unit = (
        LineInstance.objects.filter(pk=line_id).values_list("org_unit_id", flat=True).first()
        if line_id is not None
        else None
    )
    return RecordScope(units=frozenset({unit})) if unit is not None else RecordScope()


def authorize_line(caller: Caller, action: str, line_id: uuid.UUID | None) -> Decision:
    """403 without the action, 404 when the line is outside every grant, 401 without fresh MFA (flagged)."""
    return _authorize_record(caller, action, record=line_record(line_id))


def decimal_text(value: Any, *, field: str, scale: int = 6, positive: bool = True) -> Decimal:
    """A quantity given as text / int / Decimal (never a float or a bool), with at most ``scale`` decimals."""
    if value is None or value == "":
        refuse(R5.REQUIRED, field=field)
    if isinstance(value, (float, bool)) or not isinstance(value, (str, int, Decimal)):
        refuse(R5.QUANTITY_FORMAT, field=field)
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        refuse(R5.QUANTITY_FORMAT, field=field)
    exponent = d.as_tuple().exponent
    if (
        not d.is_finite()
        or d < 0
        or (positive and d == 0)
        or d > _MAX_QTY
        or (isinstance(exponent, int) and exponent < -scale)
    ):
        refuse(R5.QUANTITY_FORMAT, field=field)
    return d


def text5(value: Any, *, field: str, max_len: int, required: bool = False, min_len: int = 0) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        refuse(R5.INVALID, field=field)
    out = value.strip()
    if required and len(out) < max(min_len, 1):
        refuse(R5.REQUIRED, field=field)
    if len(out) > max_len:
        refuse(R5.INVALID, field=field, detail=f"{field} is longer than {max_len} characters")
    return out


def reason5(value: Any, *, field: str = "reason", max_len: int = 500) -> str:
    return text5(value, field=field, max_len=max_len, required=True, min_len=3)


def uuid5_of(value: Any, *, field: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        refuse(R5.INVALID, field=field)


def aware(value: Any, *, field: str) -> dt.datetime:
    """A timezone-aware instant (stored UTC; the UI shows Jalali / Asia/Tehran)."""
    if not isinstance(value, dt.datetime) or value.tzinfo is None or value.utcoffset() is None:
        refuse(R5.INTERVAL_INVALID, field=field, detail="an instant with a time zone is required")
    return value.astimezone(dt.UTC)


def interval(start: Any, end: Any, *, field: str = "start_at") -> tuple[dt.datetime, dt.datetime]:
    s, e = aware(start, field=field), aware(end, field=field)
    if not s < e:
        refuse(
            R5.INTERVAL_INVALID, field=field, detail="the interval is half-open [start, end) with start < end"
        )
    return s, e


def edge5(machine: StateMachine, src: str, dst: str, *, field: str = "status") -> None:
    if not machine.can(src, dst):
        refuse(R5.STATE_NOT_ALLOWED, field=field, detail=f"{machine.name}: {src} -> {dst} is not allowed")


def not_same(caller: Caller, maker_id: uuid.UUID | None, reason: R5, *, field: str = "") -> None:
    if maker_id is None or maker_id == caller.user_id:
        refuse(reason, field=field, detail="the maker of a record never decides it (maker-checker)")


def record5(
    uow: UnitOfWork,
    *,
    resource: str,
    verb: str,
    event: str,
    obj: Any,
    payload: Mapping[str, Any],
    before: Mapping[str, Any] | None = None,
    after: Mapping[str, Any] | None = None,
    reason: str = "",
    scope: Mapping[str, Any] | None = None,
) -> None:
    """Audit ``<resource>.<verb>`` + outbox ``<resource>.<event>`` (aggregate = ``resource``)."""
    record(
        uow,
        action=f"{resource}.{verb}",
        resource_type=resource,
        obj=obj,
        event=f"{resource}.{event}",
        payload=payload,
        before=before,
        after=after,
        reason=reason,
        scope=scope,
    )
