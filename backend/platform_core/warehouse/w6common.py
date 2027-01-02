"""Shared helpers of the PHASE_06 use cases (06.3), PHASE_05 service style (``planning/p5common.py``).

* Every write: one unit of work (audit chain lock first, then the business row locks), audit
  ``<resource>.<verb>`` + catalogued outbox ``<resource>.<event>`` (ids / codes / counts only, S1 - never a
  quantity, a lot / item code, a name or a price).
* The caller's permission is checked first (403 / 404 / 401 fresh MFA for the matrix v6.0 flags, DEC-094
  APPROVED), then the rule gates (``gates.py``), then the input.
* State changes take the caller's ``expected_version`` (412 on a stale version).
* Isolation: READ COMMITTED (project default) - the 0052 lock design (REV-0611) relies on every statement
  after a lock wait seeing the newest committed rows. Nothing in PHASE_06 raises the isolation level.
* Stock postings are idempotent by ``idempotency_key``: :func:`idempotency_lock` serialises two requests with
  the same key (transaction advisory lock), the second finds the first one's entries and replays them.
* :func:`db_guard` maps the rule names of the 0052 triggers to refusal reasons (a guard firing under a race
  becomes a clean 409, never a 500); unknown database errors are re-raised.
"""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Final

from django.db import DatabaseError, IntegrityError, connection, transaction

from platform_core.authz.policy import Caller, Decision
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering.common import authorize as _authorize
from platform_core.engineering.common import check_version, lock, record
from platform_core.product_identity.jalali import jalali_year_tehran

from .refusals import R6, error, refuse

__all__ = [
    "authorize",
    "check_version",
    "db_guard",
    "doc_number",
    "edge6",
    "idempotency_lock",
    "lock",
    "not_same",
    "optional_text",
    "reason6",
    "record6",
    "text6",
    "uuid6",
]

DOC_PREFIX: Final = {
    "receipt": "RC",
    "separation": "SP",
    "gap": "GP",
    "count": "CC",
}


def authorize(caller: Caller, action: str, *, sod_reason: R6 | None = None) -> Decision:
    """403 / 404 / 401; ``sod_reason`` names the separation-of-duty reason on a 403 (Gate d)."""
    try:
        return _authorize(caller, action)
    except AccessDenied as exc:
        if sod_reason is None:
            raise
        raise error(sod_reason, field="permission", detail=f"requires {action}") from exc


def text6(value: Any, *, field: str, max_len: int, required: bool = False, min_len: int = 0) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        refuse(R6.INVALID, field=field)
    out = value.strip()
    if required and len(out) < max(min_len, 1):
        refuse(R6.REQUIRED, field=field)
    if len(out) > max_len:
        refuse(R6.INVALID, field=field, detail=f"{field} is longer than {max_len} characters")
    return out


def reason6(value: Any, *, field: str = "reason", max_len: int = 500) -> str:
    return text6(value, field=field, max_len=max_len, required=True, min_len=3)


def optional_text(value: Any, *, field: str, max_len: int) -> str | None:
    out = text6(value, field=field, max_len=max_len)
    return out or None


def uuid6(value: Any, *, field: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        refuse(R6.INVALID, field=field)


def edge6(machine: StateMachine, src: str, dst: str, *, field: str = "status") -> None:
    if not machine.can(src, dst):
        refuse(R6.STATE_NOT_ALLOWED, field=field, detail=f"{machine.name}: {src} -> {dst} is not allowed")


def not_same(caller: Caller, maker_id: uuid.UUID | None, reason: R6, *, field: str = "") -> None:
    if maker_id is None or maker_id == caller.user_id:
        refuse(reason, field=field, detail="the maker of a record never decides it (maker-checker)")


def record6(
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


def doc_number(kind: str) -> str:
    """``<prefix>-<Jalali year>-<10 hex>`` (unique by the table's UNIQUE; engineering choice, no counter
    migration in 06.3). Text, never a number."""
    year = jalali_year_tehran(db_now())
    return f"{DOC_PREFIX[kind]}-{year:04d}-{secrets.token_hex(5).upper()}"


def idempotency_lock(scope: str, key: uuid.UUID) -> None:
    """Serialise requests with the same idempotency key inside the current transaction."""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 6))", [f"phase06:{scope}:{key}"])


MATERIAL_LOCK_SPACE: Final = 60641  # pg_advisory_xact_lock(int, int) key space of the stock lock (REV-0641)
MATERIAL_LOCK_STRIPES: Final = 256


def lock_materials(material_ids: Iterable[Any]) -> None:
    """REV-0641: the per-material stock lock - a transaction advisory lock on the material's stripe
    (``uuid % 256``), stripes taken in ascending order. Every ledger posting takes it for the materials it
    posts (``postings._post``), before its first entry; the DEC-095 (c) wave takes it for its whole material
    group when the count is submitted (the count's entry mark) and when the group is replaced (the staleness
    check). Under READ COMMITTED the statements after the wait see every posting that held the lock first,
    including one whose lots or balance rows did not exist yet (no phantom).

    Why an advisory lock and not ``MaterialItem FOR UPDATE``: every lot / ledger insert takes FOR KEY SHARE
    on its material row, so a row lock on the material would wait on (and could deadlock with) in-flight
    receipts and would block PHASE_04 master-data edits. Why stripes: one transaction (the unlotted opening of
    a whole snapshot) may post thousands of materials; at most 256 locks keep it inside the shared lock table.
    Two materials on one stripe only make one wait for the other. The audit chain lock that every unit of
    work takes first already serialises writers today; this lock keeps the stock invariant local to the stock
    code even if that chain lock is narrowed. Lock order: chain lock, document rows (count, separation,
    reservation), stock lock, then the lot / balance rows the entries touch."""
    stripes = sorted({uuid.UUID(str(m)).int % MATERIAL_LOCK_STRIPES for m in material_ids})
    if not stripes:
        return
    with connection.cursor() as cur:
        for k in stripes:
            cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", [MATERIAL_LOCK_SPACE, k])


# 0052 rule name fragments -> refusal reason (first match wins)
_DB_RULES: Final[tuple[tuple[str, R6], ...]] = (
    ("NEGATIVE_STOCK_REFUSED", R6.NEGATIVE_STOCK_REFUSED),
    ("RESERVED_STOCK_NOT_FREE", R6.RESERVED_STOCK_NOT_FREE),
    ("RESERVATION_EXCEEDS_FREE_STOCK", R6.INSUFFICIENT_AVAILABLE_STOCK),
    ("RESERVATION_EXCEEDS_REQUIREMENT", R6.RESERVATION_EXCEEDS_REQUIREMENT),
    ("ISSUE_EXCEEDS_RESERVATION", R6.ISSUE_EXCEEDS_RESERVATION),
    ("RECEIPT_ALLOCATED_TO_GAP", R6.RECEIPT_ALLOCATED_TO_GAP),
    ("SNAPSHOT_OLDER_THAN_CURRENT", R6.SNAPSHOT_OLDER_THAN_CURRENT),
    ("ck_warehouse_reservation_lot_released", R6.LOT_ON_QUALITY_HOLD),
    ("ck_warehouse_stock_ledger_issue_lot_released", R6.LOT_ON_QUALITY_HOLD),
    ("ck_warehouse_stock_ledger_issue_reservation_active", R6.RESERVATION_SUSPENDED),
    ("ck_warehouse_material_lot_hold_suspends_reservations", R6.STATE_NOT_ALLOWED),
    ("ck_warehouse_gap_receipt_allocation_within", R6.GAP_ALLOCATION_EXCEEDS),
    ("ck_warehouse_gap_receipt_allocation_entry", R6.ENTRY_ALREADY_REVERSED),
    ("uq_warehouse_stock_ledger_one_reversal", R6.ENTRY_ALREADY_REVERSED),
    ("uq_warehouse_separation_one_open", R6.SEPARATION_ALREADY_OPEN),
    ("uq_warehouse_source_snapshot_one_current", R6.SNAPSHOT_ALREADY_ACCOUNTED),
    ("ck_warehouse_source_snapshot_accounted_not_uploader", R6.APPROVER_IS_MAKER),
    ("ck_warehouse_cycle_count_approver_not_counter", R6.COUNT_APPROVER_IS_COUNTER),
    ("ck_warehouse_stock_ledger_to_location_active", R6.LOCATION_NOT_ACTIVE),
    # 0056 (DEC-095 (c)): one unlotted lot per material, opened once
    ("uq_warehouse_material_lot_one_unlotted", R6.OPENING_BALANCE_EXISTS),
    ("ck_warehouse_stock_ledger_unlotted_opening_once", R6.OPENING_BALANCE_EXISTS),
    ("ck_warehouse_stock_ledger_unlotted", R6.STATE_NOT_ALLOWED),
    # 0807 (DEC-151)
    ("ck_warehouse_quality_hold_inspected", R6.LOT_INSPECTION_REQUIRED),
    ("ck_warehouse_quality_hold_inspection_waits", R6.LOT_INSPECTION_REQUIRED),
    ("ck_warehouse_quality_hold_rejected_by_other", R6.APPROVER_IS_MAKER),
    ("ck_warehouse_material_lot_rejected_hold", R6.LOT_REJECTED),
    ("ck_warehouse_material_lot_inspected", R6.LOT_INSPECTION_REQUIRED),
    ("ck_warehouse_stock_ledger_count_raise_held", R6.LOT_INSPECTION_REQUIRED),  # 0809 (DEC-162)
    ("ck_warehouse_material_lot_remnants_stopped", R6.LOT_INSPECTION_REQUIRED),  # 0810 (DEC-170)
    ("ck_warehouse_stock_ledger_remnant_stopped", R6.LOT_ON_QUALITY_HOLD),
    ("ck_warehouse_material_lot_remnant_of_released", R6.LOT_INSPECTION_REQUIRED),
)


@contextmanager
def db_guard(*, field: str = "") -> Iterator[None]:
    """Run a statement in a savepoint; a 0052 guard refusal becomes its refusal reason."""
    try:
        with transaction.atomic():
            yield
    except (IntegrityError, DatabaseError) as exc:
        text = str(exc)
        for token, reason in _DB_RULES:
            if token in text:
                raise error(reason, field=field, detail="refused by the database guard") from None
        raise
