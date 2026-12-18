"""Shared helpers of the PHASE_04 use cases (04.3; material master, BOM, OPC, time study, release, sheet).

Same service style as PHASE_03 (``engineering/common.py``): every write runs in one unit of work (write +
audit + outbox), opened **before** the business row lock; the caller's permission is checked first (403 / 404
/ 401 fresh MFA, ``authorize``); a state change needs the caller's ``expected_version`` (412 on a stale
version - a replayed request can never apply twice); a child edit bumps its revision's ``row_version`` (the
revision is the optimistic-lock unit of its children). Creates that have no natural key use the parent's
version or a domain rule ("one open revision per style revision") so a replay is refused instead of creating a
duplicate; observations and corrections carry their own idempotency key (04.2 columns). The HTTP
``Idempotency-Key`` (platform store, replay of the stored response) is added by 04.4.

* :func:`decimal_text` - a quantity given as text / int / Decimal (never a float), with a bounded scale.
* :func:`next_number4` - ``BM-`` / ``OP-`` / ``TS-`` / ``ST-`` / ``PS-`` + Jalali year + >= 6 digits (0043).
* :func:`record4` - audit + catalogued outbox event (ids / codes / counts only).
* :func:`edge4` - a state-machine step or 409 ``STATE_NOT_ALLOWED``.
* :func:`not_same` - maker != checker (DEC-032, INV-04-13).
* :func:`bump` - touch a revision row so its ``row_version`` moves (child edits).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from django.db import connections, models

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import UnitOfWork
from platform_core.product_identity.jalali import jalali_year_tehran

from .common import record
from .phase04_refusals import R4, refuse

NUMBER_PREFIXES4: Final = {
    "bom_revision": "BM",
    "opc_revision": "OP",
    "time_study": "TS",
    "time_standard": "ST",
    "prod_sheet": "PS",
}
NUMBER_PATTERN4: Final = r"^(BM|OP|TS|ST|PS)-[0-9]{4}-[0-9]{6,}$"
_NEXT_NUMBER_SQL: Final = (
    "INSERT INTO public.platform_number_counter AS c (kind, jalali_year, last_value) VALUES (%s, %s, 1) "
    "ON CONFLICT (kind, jalali_year) DO UPDATE SET last_value = c.last_value + 1, updated_at = now() "
    "RETURNING c.last_value"
)
_MAX_QTY: Final = Decimal("999999999999")


def decimal_text(
    value: Any,
    *,
    field: str,
    scale: int = 6,
    positive: bool = False,
    nullable: bool = True,
    max_value: Decimal = _MAX_QTY,
) -> Decimal | None:
    """``None`` / ``""`` = unknown (only if ``nullable``); 0 is a real value unless ``positive``.

    Floats and booleans are refused (a quantity is never a binary float); at most ``scale`` decimals."""
    if value is None or value == "":
        if nullable:
            return None
        refuse(R4.REQUIRED, field=field)
    if isinstance(value, (float, bool)) or not isinstance(value, (str, int, Decimal)):
        refuse(R4.QUANTITY_FORMAT, field=field)
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        refuse(R4.QUANTITY_FORMAT, field=field)
    exponent = d.as_tuple().exponent
    if (
        not d.is_finite()
        or d < 0
        or (positive and d == 0)
        or d > max_value
        or (isinstance(exponent, int) and exponent < -scale)
    ):
        refuse(R4.QUANTITY_FORMAT, field=field)
    return d


def text(value: Any, *, field: str, max_len: int, required: bool = False, min_len: int = 0) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        refuse(R4.INVALID, field=field)
    out = value.strip()
    if required and len(out) < max(min_len, 1):
        refuse(R4.REQUIRED, field=field)
    if len(out) > max_len:
        refuse(R4.INVALID, field=field, detail=f"{field} is longer than {max_len} characters")
    return out


def reason4(value: Any, *, field: str = "reason") -> str:
    return text(value, field=field, max_len=1000, required=True, min_len=3)


def uuid4_of(value: Any, *, field: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        refuse(R4.INVALID, field=field)


def next_number4(kind: str, *, using: str = "default") -> str:
    """``<prefix>-<Jalali year>-<n, at least 6 digits>``; call inside the creating unit of work."""
    prefix = NUMBER_PREFIXES4[kind]
    year = jalali_year_tehran(db_now(using))
    with connections[using].cursor() as cur:
        cur.execute(_NEXT_NUMBER_SQL, [kind, year])
        row = cur.fetchone()
    assert row is not None
    return f"{prefix}-{year:04d}-{int(row[0]):06d}"


def edge4(machine: StateMachine, src: str, dst: str, *, field: str = "status") -> None:
    if not machine.can(src, dst):
        refuse(R4.STATE_NOT_ALLOWED, field=field, detail=f"{machine.name}: {src} -> {dst} is not allowed")


def not_same(caller: Caller, maker_id: uuid.UUID | None, reason: R4, *, field: str = "") -> None:
    if maker_id is not None and maker_id == caller.user_id:
        refuse(reason, field=field, detail="the maker of a record never decides it (maker-checker)")


def bump(model: type[models.Model], pk: Any, caller: Caller) -> None:
    """Touch the row (``updated_by``): the DB trigger moves ``row_version`` by one."""
    model._default_manager.filter(pk=pk).update(updated_by_id=caller.user_id)


def record4(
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


def canonical_json(value: Any) -> str:
    """Deterministic JSON (sorted keys, no spaces, Decimal as text) - the input of a content hash."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def sha256_of(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def dec_text(value: Decimal | None) -> str | None:
    """A Decimal as normalised text (``1.500000`` -> ``1.5``); ``None`` stays ``None``."""
    if value is None:
        return None
    if value == 0:
        return "0"
    out = format(value.normalize(), "f")
    return out
