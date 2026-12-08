"""Shared helpers of the PHASE_03 use cases (engineering, supply, toolroom; 03.3), PHASE_02 service style.

* :func:`authorize` - action permission (403), GLOBAL record scope (404 outside it) and fresh MFA (401) for
  permissions flagged ``mfa_step_up`` (DEC-062 matrix v3.0; every PHASE_03 grant is GLOBAL / SCOPE).
* :func:`lock` / :func:`check_version` - ``SELECT ... FOR UPDATE`` inside the unit of work (opened first: the
  audit chain lock is always taken before a business row lock), then the optimistic version (412).
* :func:`edge` - a state-machine step or 409 ``STATE_NOT_ALLOWED``.
* :func:`record` - one audit row + one outbox event (catalogued, ids / codes / counts only).
* :func:`next_number` - ``EC-`` / ``TP-`` / ``TF-`` + Jalali year + at least 6 digits (migration 0034), from
the
  PHASE_02 counter (race-safe, forward only, gaps allowed).
* :func:`not_maker` - maker != checker (DEC-032, INV-03-09), checked before the state machine.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from django.db import connections

from platform_core.authz.policy import Caller, Decision
from platform_core.engine.context import db_now
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import UnitOfWork
from platform_core.product_identity.jalali import jalali_year_tehran
from platform_core.product_identity.usecase import authorize as _authorize
from platform_core.product_identity.usecase import check_version, lock

from .refusals import Reason, refuse

__all__ = [
    "authorize",
    "check_version",
    "dimension",
    "edge",
    "lock",
    "next_number",
    "not_maker",
    "optional_text",
    "reason_text",
    "record",
    "uuid_of",
    "via_role",
]

NUMBER_PREFIXES: Final = {"eng_change": "EC", "tech_package": "TP", "fab_request": "TF"}
NUMBER_PATTERN: Final = r"^(EC|TP|TF)-[0-9]{4}-[0-9]{6,}$"
_NEXT_NUMBER_SQL: Final = (
    "INSERT INTO public.platform_number_counter AS c (kind, jalali_year, last_value) VALUES (%s, %s, 1) "
    "ON CONFLICT (kind, jalali_year) DO UPDATE SET last_value = c.last_value + 1, updated_at = now() "
    "RETURNING c.last_value"
)
_MAX_MM: Final = Decimal("999999999.999")


def authorize(caller: Caller, action: str) -> Decision:
    return _authorize(caller, action)


def via_role(decision: Decision) -> dict[str, str]:
    return {"via_role": decision.grant.role_code if decision.grant else ""}


def edge(machine: StateMachine, src: str, dst: str, *, field: str = "status") -> None:
    if not machine.can(src, dst):
        refuse(Reason.STATE_NOT_ALLOWED, field=field, detail=f"{machine.name}: {src} -> {dst} is not allowed")


def not_maker(caller: Caller, maker_id: uuid.UUID | None, reason: Reason, *, field: str = "") -> None:
    if maker_id is not None and maker_id == caller.user_id:
        refuse(reason, field=field, detail="the maker of a record never decides it (maker-checker)")


def reason_text(text: str | None, *, field: str = "reason") -> str:
    value = (text or "").strip()
    if len(value) < 3:
        refuse(Reason.REQUIRED, field=field, detail="a reason of at least 3 characters is required")
    return value[:1000]


def optional_text(value: str | None, *, max_len: int, field: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        refuse(Reason.INVALID, field=field)
    text = value.strip()
    if len(text) > max_len:
        refuse(Reason.INVALID, field=field, detail=f"{field} is longer than {max_len} characters")
    return text


def uuid_of(value: Any, *, field: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        refuse(Reason.INVALID, field=field)


def dimension(value: Any, *, field: str) -> Decimal | None:
    """A positive decimal with at most 3 decimals, given as text (never a float); ``None`` stays ``None``."""
    if value is None or value == "":
        return None
    if isinstance(value, (float, bool)) or not isinstance(value, (str, int, Decimal)):
        refuse(Reason.DIMENSION_FORMAT, field=field)
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        refuse(Reason.DIMENSION_FORMAT, field=field)
    exponent = d.as_tuple().exponent
    if not d.is_finite() or d <= 0 or d > _MAX_MM or (isinstance(exponent, int) and exponent < -3):
        refuse(Reason.DIMENSION_FORMAT, field=field)
    return d


def next_number(kind: str, *, using: str = "default") -> str:
    """``<prefix>-<jalali year>-<n, at least 6 digits>``; call inside the creating unit of work."""
    prefix = NUMBER_PREFIXES[kind]
    year = jalali_year_tehran(db_now(using))
    with connections[using].cursor() as cur:
        cur.execute(_NEXT_NUMBER_SQL, [kind, year])
        row = cur.fetchone()
    assert row is not None
    return f"{prefix}-{year:04d}-{int(row[0]):06d}"


def record(
    uow: UnitOfWork,
    *,
    action: str,
    resource_type: str,
    obj: Any,
    event: str,
    payload: Mapping[str, Any],
    before: Mapping[str, Any] | None = None,
    after: Mapping[str, Any] | None = None,
    reason: str = "",
    scope: Mapping[str, Any] | None = None,
) -> None:
    """One audit row and one outbox event for a state change of ``obj`` (``row_version`` when it has one)."""
    version = int(getattr(obj, "row_version", 1) or 1)
    uow.audit(
        action=action,
        resource_type=resource_type,
        resource_id=str(obj.pk),
        resource_version=version,
        before=before,
        after=after,
        reason=reason,
        scope=scope,
    )
    uow.emit(
        event_type=event,
        aggregate_type=resource_type,
        aggregate_id=str(obj.pk),
        aggregate_version=version,
        payload=dict(payload),
    )
