"""Shared helpers of the PHASE_07 services (07.3 part B); the service style of PHASE_05 / PHASE_06.

* Caller first: permission, record scope (another line = 404) and fresh MFA, then the open decisions, then the
  input. The record scope is checked again behind the locks, because the line of a batch may change.
* One unit of work per command (audit chain lock first), then the work order and all its batches in the order
  of ``locks.lock_order`` (REV-0916), then everything else.
* The rules are those of the engine (``book``, ``status``, ``start``); a service only loads, calls and stores.
* Commands on quantities carry a permanent key: :class:`~.models.ProductionPosting` (P07-INV-05). The same key
  with the same content by the same person returns the first result, anything else is refused. Commands that
  change one record take its ``expected_version`` instead (412), so a repetition never applies twice.
* :func:`db_guard` turns a refusal of the guards of 0701 into the reason it names; :func:`settle_constraints`
  makes the deferred ones speak inside the command, not at COMMIT.
"""

from __future__ import annotations

import datetime as dt
import re
import secrets
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Final, NoReturn

from django.db import DatabaseError, connection, transaction

from platform_core.authz import policy as authz
from platform_core.authz.policy import Caller, Grant, RecordScope
from platform_core.engine import rules
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
from platform_core.engineering.common import check_version, lock, record
from platform_core.engineering.phase04_common import sha256_of
from platform_core.product_identity.jalali import jalali_year_tehran
from platform_core.product_identity.models import Serial, SerialStatus
from platform_core.product_identity.usecase import authorize as _authorize
from platform_core.resources.models import LineInstance

from .locks import BATCH_TABLE, lock_order
from .machines import MACHINES
from .models import BatchOperation, ProductionPosting, ProductionReasonCode, WorkBatch, WorkOrder
from .policy import IN_FORCE, PROVISIONAL, Policy
from .refusals import GATE_REASON, R7, UNNUMBERED, error, refuse

__all__ = [
    "check_version",
    "lock",
]

MAX_KEY: Final = 128


# ------------------------------------------------------------------------------------------- decisions
def policy_in_force() -> Policy:
    """The options of ``policy.IN_FORCE`` whose decision is open in the approved-rule registry
    (``engine/rules``). DEC-018 is not in the registry: only its offline part is decided, and that is "no".
    A provisional rule is not in it either, nor an approved one without a DEC number, which the registry
    cannot name; ``policy`` alone switches those."""
    apart = {*PROVISIONAL, *UNNUMBERED}
    return Policy({d: o for d, o in IN_FORCE.options.items() if d in apart or rules.is_rule_approved(d)})


def undecided(decision: str) -> NoReturn:
    """An operation whose rule the employer has not decided: 409 ``RULE_NOT_APPROVED``."""
    refuse(GATE_REASON[decision])


# ------------------------------------------------------------------------------------------- access
def authorize(caller: Caller, action: str, scope: RecordScope | None = None) -> None:
    """403 without the action, 404 when ``scope`` is outside every grant, 401 without fresh MFA. No scope: the
    record belongs to no line, so a factory-wide grant is needed."""
    _authorize(caller, action, record=scope or RecordScope())


def has_action(caller: Caller, action: str) -> None:
    """403 only; for records whose line is known after they are read."""
    authz.require_permission(caller, action)


def units_of(line_ids: Iterable[uuid.UUID | None]) -> frozenset[uuid.UUID]:
    ids = {i for i in line_ids if i is not None}
    found = LineInstance.objects.filter(pk__in=ids, org_unit__isnull=False).values_list(
        "org_unit_id", flat=True
    )
    return frozenset(u for u in found if u is not None)


def line_scope(line_id: uuid.UUID | None, owners: Iterable[uuid.UUID] = ()) -> RecordScope:
    return RecordScope(units=units_of([line_id]), owners=frozenset(owners))


def batch_scope(work_batch_id: uuid.UUID) -> RecordScope:
    """Every line the batch stands on: a supervisor of one of them sees it."""
    return RecordScope(
        units=units_of(
            BatchOperation.objects.filter(work_batch_id=work_batch_id).values_list("line_id", flat=True)
        )
    )


def order_scope(work_order_id: uuid.UUID) -> RecordScope:
    rows = BatchOperation.objects.filter(work_batch__work_order_id=work_order_id)
    return RecordScope(units=units_of(rows.values_list("line_id", flat=True).distinct()))


def covers(caller: Caller, action: str) -> Callable[[RecordScope], bool]:
    """For lists: which records the caller may see (403 without the action at all)."""
    authz.require_permission(caller, action)
    grants = authz.effective_grants(caller.user_id, action)
    facts = authz._facts(caller.user_id, grants)
    return lambda scope: any(authz.grant_allows(g, scope, facts) for g in grants)


def visible_lines(
    caller: Caller, action: str, line_ids: Iterable[uuid.UUID | None]
) -> frozenset[uuid.UUID | None]:
    """The lines (None = no line yet) whose records the caller may see."""
    may = covers(caller, action)
    return frozenset(i for i in set(line_ids) if may(line_scope(i)))


def grants_on(caller: Caller, action: str, scope: RecordScope) -> list[Grant]:
    """Every grant of the caller that covers the record; none = 404 (403 without the action at all)."""
    authz.require_permission(caller, action)
    grants = authz.effective_grants(caller.user_id, action)
    facts = authz._facts(caller.user_id, grants)
    out = [g for g in grants if authz.grant_allows(g, scope, facts)]
    if not out:
        raise NotFound()
    return out


def not_same(caller: Caller, maker_id: uuid.UUID | None, reason: R7) -> None:
    if maker_id is None or maker_id == caller.user_id:
        refuse(reason, detail="the maker of a record never decides it (maker-checker)")


# ------------------------------------------------------------------------------------------- input
def text7(value: Any, *, field: str, max_len: int = 500, required: bool = False, min_len: int = 0) -> str:
    out = "" if value is None else value
    if not isinstance(out, str):
        refuse(R7.INVALID, field=field)
    out = out.strip()
    if required and len(out) < max(min_len, 1):
        refuse(R7.REQUIRED, field=field)
    if len(out) > max_len:
        refuse(R7.INVALID, field=field, detail=f"{field} is longer than {max_len} characters")
    return out


def yes_no(value: Any, *, field: str) -> bool:
    """A decision is a boolean; anything else is refused, never read as "no" (REV-1007)."""
    if not isinstance(value, bool):
        refuse(R7.INVALID, field=field, detail="true or false")
    return value


def reason7(value: Any, *, field: str = "reason", max_len: int = 500) -> str:
    return text7(value, field=field, max_len=max_len, required=True, min_len=3)


def uuid7(value: Any, *, field: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    if value is None or value == "":
        refuse(R7.REQUIRED, field=field)
    try:
        return uuid.UUID(str(value))
    except ValueError:
        refuse(R7.INVALID, field=field)


def uuids7(values: Any, *, field: str, required: bool = True) -> list[uuid.UUID]:
    """Each id once, in the order given."""
    if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
        refuse(R7.INVALID, field=field)
    out = [uuid7(v, field=field) for v in values]
    if len(set(out)) != len(out):
        refuse(R7.INVALID, field=field, detail="an id is listed twice")
    if required and not out:
        refuse(R7.REQUIRED, field=field)
    return out


def aware7(value: Any, *, field: str) -> dt.datetime:
    if not isinstance(value, dt.datetime) or value.tzinfo is None or value.utcoffset() is None:
        refuse(R7.INVALID, field=field, detail="an instant with a time zone is required")
    return value.astimezone(dt.UTC)


def active_reason(reason_code_id: Any, kind: str, *, field: str = "reason_code_id") -> ProductionReasonCode:
    """An ACTIVE reason of this kind. The list is empty until the factory gives it (DEC-119)."""
    wanted = uuid7(reason_code_id, field=field)
    row = ProductionReasonCode.objects.filter(pk=wanted, kind=kind).first()
    if row is None or row.status != "ACTIVE":
        refuse(R7.REASON_CODE_NOT_ACTIVE, field=field, detail=f"no approved reason of the kind {kind}")
    return row


def edge7(table: str, src: str, dst: str, *, field: str = "status") -> None:
    machine: StateMachine = MACHINES[table]
    if not machine.can(src, dst):
        refuse(R7.STATE_NOT_ALLOWED, field=field, detail=f"{src} -> {dst} is not allowed")


def doc_number(prefix: str) -> str:
    """``<prefix>-<Jalali year>-<10 hex>`` as in PHASE_06; unique by the table, no meaning, no counter."""
    return f"{prefix}-{jalali_year_tehran(db_now()):04d}-{secrets.token_hex(5).upper()}"


# ------------------------------------------------------------------------------------------- database
_NAMED: Final = re.compile(r"\b(?:ck|uq|fk)_[a-z0-9_]+: ([A-Z][A-Z0-9_]+) \(")
_UNIQUE: Final[Mapping[str, R7]] = {
    "uq_production_work_order_one_live": R7.WORK_ORDER_EXISTS,
    "uq_production_shift_instance": R7.SHIFT_ALREADY_OPEN,
    "uq_production_shift_handover_one": R7.HANDOVER_PENDING,
    "uq_production_batch_transfer_open": R7.STATE_NOT_ALLOWED,
    "uq_production_batch_transfer_recount": R7.STATE_NOT_ALLOWED,
    "uq_production_posting_key": R7.IDEMPOTENCY_PAYLOAD_MISMATCH,
    "uq_production_work_batch_opening_key": R7.IDEMPOTENCY_PAYLOAD_MISMATCH,
    "uq_production_fg_receipt_receipt": R7.RECEIPT_CONTENT_DIFFERS,
    "uq_production_fg_receipt_reversal": R7.RECEIPT_CONTENT_DIFFERS,
    "uq_production_qc_disposition_entry_line": R7.DISPOSITION_CONTENT_DIFFERS,
    "uq_production_qc_disposition_reversal_id": R7.DISPOSITION_CONTENT_DIFFERS,
    "uq_production_qc_disposition_reversed_once": R7.DISPOSITION_REVERSED,
    "uq_production_quantity_ledger_reverses_once": R7.ALREADY_REVERSED,
    "uq_production_reason_code": R7.CODE_ALREADY_USED,
    "uq_production_station_code": R7.CODE_ALREADY_USED,
    "uq_maintenance_instrument_no": R7.CODE_ALREADY_USED,
    "uq_maintenance_posting_key": R7.IDEMPOTENCY_PAYLOAD_MISMATCH,
}


@contextmanager
def db_guard() -> Iterator[None]:
    """Statements in a savepoint; a refusal of the database becomes the reason it names. An error without a
    known name is a defect and is raised as it is."""
    try:
        with transaction.atomic():
            yield
    except DatabaseError as exc:
        text = str(exc)
        named = _NAMED.search(text)
        reason = R7(named[1]) if named and named[1] in R7.__members__ else None
        reason = reason or next((r for name, r in _UNIQUE.items() if f'"{name}"' in text), None)
        if reason is None:
            raise
        raise error(reason, detail="refused by the database guard") from None


@lru_cache(maxsize=1)
def _deferred_rules() -> str:
    """The deferred rules of PHASE_07 only: the caller's own deferred rules are not judged early."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT string_agg(quote_ident(tgname), ', ' ORDER BY tgname) FROM pg_trigger "
            "WHERE tgdeferrable AND NOT tgisinternal AND tgname LIKE 'trg\\_production\\_%'"
        )
        return str(cur.fetchone()[0])


def settle_constraints() -> None:
    names = _deferred_rules()
    with connection.cursor() as cur:
        cur.execute(f"SET CONSTRAINTS {names} IMMEDIATE")
        cur.execute(f"SET CONSTRAINTS {names} DEFERRED")


def lock_rows(work_order_id: uuid.UUID, extra_batches: Iterable[uuid.UUID] = ()) -> WorkOrder:
    """The work order, then all its batches by ascending id (REV-0916). A batch that was added while this
    waited is seen as well: batches are only added under the lock of the order."""
    order: WorkOrder = lock(WorkOrder, work_order_id)
    batches = [*WorkBatch.objects.filter(work_order=order).values_list("pk", flat=True), *extra_batches]
    for table, pk in lock_order(work_batch_ids=batches):
        assert table == BATCH_TABLE
        lock(WorkBatch, pk)
    return order


# ------------------------------------------------------------------------------------------- commands
def key7(value: Any) -> str:
    return text7(value, field="idempotency_key", max_len=MAX_KEY, required=True)


def serial_live(serial_id: uuid.UUID) -> bool:
    """Behind the lock of the serial: Commercial cancels it with its order line until the first start, under
    the same lock (``cancel_serial``)."""
    return bool(lock(Serial, serial_id).status != SerialStatus.CANCELLED)


def live_serial(serial_id: uuid.UUID) -> None:
    """No new work for a cancelled customer order (REV-1016). What becomes of an order that was released
    before belongs to DEC-123."""
    if not serial_live(serial_id):
        refuse(
            R7.SERIAL_CANCELLED, field="serial_id", detail="the customer order of this serial is cancelled"
        )


def digest(caller: Caller, command: str, content: Mapping[str, Any]) -> str:
    """What the key stands for: command, person and content."""
    body = {"command": command, "user": str(caller.user_id), "content": dict(content)}
    return sha256_of(body)


def once[T](
    caller: Caller,
    *,
    command: str,
    order_id: uuid.UUID,
    key: Any,
    content: Mapping[str, Any],
    may: Callable[[], None],
    act: Callable[[UnitOfWork, ProductionPosting], T],
    again: Callable[[ProductionPosting], T],
    known: Callable[[], T | None] | None = None,
    request_id: uuid.UUID | None = None,
) -> T:
    """One effect per permanent key. ``may`` checks the caller, before and behind the locks. ``again`` reads
    the result of the first call from its rows. ``known``: for a command that is idempotent for ever on the
    id of its own record; it answers for a recorded id (or refuses other content) before the key is looked at.
    A repetition writes nothing and gives back its locks."""
    may()
    posting_key, wanted = key7(key), digest(caller, command, {"work_order_id": str(order_id), **content})
    result: list[T] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow, db_guard():
        order = lock_rows(order_id)
        may()
        recorded = None if known is None else known()
        if recorded is not None:
            result.append(recorded)
            raise NothingToDo
        first = ProductionPosting.objects.filter(posting_key=posting_key).first()
        if first is not None:
            if first.content_hash != wanted:
                refuse(R7.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
            result.append(again(first))
            raise NothingToDo
        posting = ProductionPosting.objects.create(
            work_order=order,
            posting_key=posting_key,
            command=command,
            content_hash=wanted,
            recorded_by_id=caller.user_id,
        )
        result.append(act(uow, posting))
        settle_constraints()
    return result[0]


@contextmanager
def changing(
    caller: Caller, order_id: uuid.UUID | None, may: Callable[[], None], request_id: uuid.UUID | None = None
) -> Iterator[UnitOfWork]:
    """A command without a posting: the version of its record guards against a repetition. ``order_id`` is
    None for records that belong to no work order."""
    may()
    with unit_of_work_or_nothing(caller.context(request_id)) as uow, db_guard():
        if order_id is not None:
            lock_rows(order_id)
        may()
        yield uow
        settle_constraints()


def record7(
    uow: UnitOfWork,
    resource: str,
    verb: str,
    event: str,
    obj: Any,
    payload: Mapping[str, Any],
    *,
    before: Mapping[str, Any] | None = None,
    after: Mapping[str, Any] | None = None,
    reason: str = "",
) -> None:
    """Audit ``<resource>.<verb>`` and outbox ``<resource>.<event>``."""
    record(
        uow,
        action=f"{resource}.{verb}",
        resource_type=resource,
        obj=obj,
        event=f"{resource}.{event}",
        payload={k: str(v) if isinstance(v, uuid.UUID) else v for k, v in payload.items()},
        before=before,
        after=after,
        reason=reason,
    )


def ids(values: Sequence[uuid.UUID]) -> list[str]:
    return [str(v) for v in values]
