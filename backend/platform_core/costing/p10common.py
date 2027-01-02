"""Shared helpers of the PHASE_10 costing use cases (10.3), PHASE_06 service style (``warehouse/w6common``).

* Every write: permission first (403 / 404 / 401 fresh MFA), then one unit of work (audit chain lock, then row
  locks), the caller's ``expected_version`` (412), maker != checker, the state machine, the write, one audit
  row and one catalogued outbox event. Reads that feed a decision happen inside the unit of work, so all
  PHASE_10 writes are serialised by the chain lock and see the newest committed rows (READ COMMITTED).
* Who holds which permission: matrix v10.4 (1004, 1005, 1007, 1010, 1013; P10-D1 (a)); without a role every
  use case answers 403.
* Audit and event values hold ids, revision numbers and states. A typed reason, note or margin basis may
  quote an amount: it is stored in its own column and never copied into the audit row (P10-C16).
* :func:`db_guard` maps the rule names of migration 1002 to refusal reasons; other database errors are
  re-raised.
"""

from __future__ import annotations

import datetime as dt
import re
import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Final

from django.db import DatabaseError, models, transaction

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import EngineContractError
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering.common import authorize, check_version, lock, record
from platform_core.product_identity.jalali import TEHRAN, jalali_year_tehran

from .refusals import R10, error, refuse

__all__ = [
    "authorize",
    "check_version",
    "day",
    "db_guard",
    "decimal_in",
    "document_no",
    "edge",
    "lock",
    "not_maker",
    "one",
    "outermost",
    "ref",
    "text",
    "today",
    "write",
]

NOTE_MAX: Final = 2000
# PostgreSQL text takes neither NUL nor a lone surrogate
_UNSTORABLE: Final = re.compile(r"[\x00\ud800-\udfff]")


def text(value: Any, *, field: str, max_len: int = NOTE_MAX) -> str:
    """Required text without surrounding spaces."""
    if value is None or (isinstance(value, str) and not value.strip()):
        refuse(R10.REQUIRED, field=field)
    if not isinstance(value, str) or len(value.strip()) > max_len:
        refuse(R10.INVALID, field=field, detail=f"{field} is text of at most {max_len} characters")
    if _UNSTORABLE.search(value):
        refuse(R10.INVALID, field=field, detail=f"{field} holds a character that cannot be stored")
    return value.strip()


def _too_long(value: int | Decimal) -> bool:
    """Checked before the number is written out: that fails or fills the memory for a huge one."""
    if isinstance(value, int):
        return value.bit_length() > 64
    return not value.is_finite() or len(value.as_tuple().digits) > 100 or not -100 < value.adjusted() < 100


def decimal_in(value: Any, *, field: str, places: int, at_most: Decimal | None = None) -> Decimal:
    """Non-negative decimal given as text, int or Decimal; at most 18 integer digits; never a float.
    ``at_most`` = a technical limit of the caller."""
    if value is None or value == "":
        refuse(R10.REQUIRED, field=field)
    if isinstance(value, (float, bool)) or not isinstance(value, (str, int, Decimal)):
        refuse(R10.INVALID, field=field, detail="decimal text, never a float")
    too_long = not isinstance(value, str) and _too_long(value)
    raw = "" if too_long else format(value, "f") if isinstance(value, Decimal) else str(value)
    if not re.fullmatch(rf"[0-9]{{1,18}}(\.[0-9]{{1,{places}}})?", raw, re.ASCII):
        refuse(R10.INVALID, field=field, detail=f"non-negative decimal, at most 18 + {places} digits")
    if at_most is not None and Decimal(raw) > at_most:
        refuse(R10.INVALID, field=field, detail=f"at most {at_most:f}")
    return Decimal(raw)


def day(value: Any, *, field: str) -> dt.date:
    if value is None or value == "":
        refuse(R10.REQUIRED, field=field)
    if isinstance(value, str):
        try:
            value = dt.date.fromisoformat(value)
        except ValueError:
            refuse(R10.INVALID, field=field, detail="an ISO date")
    if not isinstance(value, dt.date) or isinstance(value, dt.datetime):
        refuse(R10.INVALID, field=field, detail="an ISO date")
    return value


def today() -> dt.date:
    """The current date in Tehran by the clock of the database, as in migration 1002."""
    return db_now().astimezone(TEHRAN).date()


def ref(value: Any, *, field: str) -> uuid.UUID:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except ValueError:
        refuse(R10.INVALID, field=field)


def one[M: models.Model](qs: models.QuerySet[M], pk: Any, *, field: str) -> M:
    """A row named in the request body; an unknown one is an invalid field, not a 404 of the resource."""
    found = qs.filter(pk=ref(pk, field=field)).first()
    if found is None:
        refuse(R10.INVALID, field=field, detail="unknown or not usable")
    return found


def edge(machine: StateMachine, src: str, dst: str) -> None:
    if not machine.can(src, dst):
        refuse(R10.STATE_NOT_ALLOWED, field="status", detail=f"{machine.name}: {src} -> {dst} is not allowed")


def not_maker(caller: Caller, *makers: uuid.UUID | None) -> None:
    """The maker never decides, whether proposer or writer of the row; an unknown maker proves nothing:
    refused."""
    if None in makers or caller.user_id in makers:
        refuse(R10.APPROVER_IS_MAKER, detail="the maker of a record never decides it (maker-checker)")


def outermost() -> None:
    """Call before a read or a refusal that must leave a log or audit row: inside an outer transaction the row
    could still disappear after the answer was given (REV-1068)."""
    try:
        with transaction.atomic(durable=True):
            pass
    except RuntimeError:
        raise EngineContractError(
            "a logged read or refusal is not done inside an outer transaction"
        ) from None


def document_no(prefix: str) -> str:
    """``<prefix>-<Jalali year>-<10 hex>``: a technical number, unique by the UNIQUE of its table."""
    return f"{prefix}-{jalali_year_tehran(db_now()):04d}-{secrets.token_hex(5).upper()}"


def write(uow: UnitOfWork, resource: str, verb: str, event: str, obj: Any, **payload: Any) -> None:
    """One audit row and one event ``<resource>.<event>``; ``payload`` = ids and revision numbers."""
    before = payload.pop("before", None)
    ids = {
        "id": str(obj.pk),
        **{k: v if v is None or isinstance(v, int) else str(v) for k, v in payload.items()},
    }
    status = getattr(obj, "status", None)
    record(
        uow,
        action=f"{resource}.{verb}",
        resource_type=resource,
        obj=obj,
        event=f"{resource}.{event}",
        payload=ids,
        before={"status": before} if before else None,
        after={**ids, **({"status": status} if status else {})},
    )


_DB_RULES: Final[tuple[tuple[str, R10], ...]] = (
    ("ex_costing_rate_revision_period", R10.RATE_PERIOD_OVERLAP),
    ("ex_costing_material_price_revision_period", R10.PRICE_PERIOD_OVERLAP),
    ("_backdated", R10.PERIOD_ALREADY_USED),
    ("uq_costing_rate_card_code", R10.CARD_ALREADY_EXISTS),
    ("uq_costing_rate_card_class", R10.CARD_ALREADY_EXISTS),
    ("uq_costing_rate_card_driver", R10.CARD_ALREADY_EXISTS),
)


@contextmanager
def db_guard(*, field: str = "") -> Iterator[None]:
    try:
        with transaction.atomic():
            yield
    except DatabaseError as exc:
        for token, reason in _DB_RULES:
            if token in str(exc):
                raise error(reason, field=field, detail="refused by the database guard") from None
        raise
