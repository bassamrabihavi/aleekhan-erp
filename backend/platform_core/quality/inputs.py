"""Input checks of the PHASE_08 services: a wrong value is 400 with the field name, never a database error."""

from __future__ import annotations

import datetime as dt
import secrets
import uuid
from collections.abc import Collection, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any, Final, NoReturn

from django.db import models

from platform_core.authz import policy
from platform_core.documents.models import DocumentRevision
from platform_core.documents.service import revision_scope
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.product_identity.jalali import jalali_year_tehran

from .refusals import R8, refuse

MAX_ROWS: Final = 200  # rows of one standard or table (contract maxItems)
MAX_FILES: Final = 20
# owner entity type of a document that was registered for a quality record (services/files.py)
CASE: Final = "quality_ncr"
PERMIT: Final = "quality_deviation_permit"
Owner = tuple[str, uuid.UUID]
INT_MAX: Final = 2**31 - 1
# technical bounds against typing errors and values that the database refuses; no rule of the factory
MOMENT_MIN: Final = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)
MOMENT_MAX: Final = dt.datetime(2200, 1, 1, tzinfo=dt.UTC)
_DECIMAL_MAX: Final = Decimal(10) ** 18  # numeric(24,6)


def _bad(field: str, detail: str = "") -> NoReturn:
    refuse(R8.INVALID, field=field, detail=detail)


def encodable(value: str) -> bool:
    """False for a lone surrogate, which neither UTF-8 nor the database can hold."""
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return True


def text(value: Any, field: str, high: int, *, low: int = 1) -> str:
    """Trimmed text of ``low`` .. ``high`` characters."""
    if value is None or (isinstance(value, str) and not value.strip()):
        refuse(R8.REQUIRED, field=field)
    if not isinstance(value, str) or "\x00" in value or not encodable(value):
        _bad(field)
    out = value.strip()
    if not low <= len(out) <= high:
        _bad(field, f"{field} has {low} to {high} characters")
    return out


def optional_text(value: Any, field: str, high: int, *, low: int = 1) -> str | None:
    return None if value is None else text(value, field, high, low=low)


def reason(value: Any, field: str = "reason") -> str:
    return text(value, field, 500, low=3)


def note(value: Any, high: int = 500) -> str:
    return text(value, "note", high, low=3)


def ident(value: Any, field: str) -> uuid.UUID:
    if value is None:
        refuse(R8.REQUIRED, field=field)
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(value)
    except (TypeError, ValueError, AttributeError):
        _bad(field)


def optional_ident(value: Any, field: str) -> uuid.UUID | None:
    return None if value is None else ident(value, field)


def choice(value: Any, field: str, allowed: Collection[str]) -> str:
    if value is None:
        refuse(R8.REQUIRED, field=field)
    if not isinstance(value, str) or value not in allowed:
        _bad(field)
    return str(value)


def integer(value: Any, field: str, *, low: int = 1) -> int:
    if value is None:
        refuse(R8.REQUIRED, field=field)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= INT_MAX:
        _bad(field, f"{field} is a whole number from {low}")
    return value


def optional_integer(value: Any, field: str, *, low: int = 1) -> int | None:
    return None if value is None else integer(value, field, low=low)


def boolean(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        _bad(field)
    return value


def decimal(value: Any, field: str) -> Decimal | None:
    """Decimal text, at most 18 + 6 digits, may be negative; never a float."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, str | int | Decimal):
        _bad(field, "a decimal number is given as text")
    try:
        d = Decimal(value.strip() if isinstance(value, str) else value)
    except InvalidOperation:
        _bad(field)
    if not d.is_finite() or abs(d) >= _DECIMAL_MAX or d != d.quantize(Decimal("0.000001")):
        _bad(field, "at most 18 digits before and 6 after the point")
    return d


def moment(value: Any, field: str) -> dt.datetime:
    """A point in time with a time zone."""
    if value is None:
        refuse(R8.REQUIRED, field=field)
    if isinstance(value, str):
        try:
            value = dt.datetime.fromisoformat(value)
        except ValueError:
            _bad(field)
    if not isinstance(value, dt.datetime) or value.tzinfo is None:
        _bad(field, "a time with its time zone")
    try:
        at: dt.datetime = value.astimezone(dt.UTC)
    except OverflowError:
        _bad(field, "the time is out of range")
    if not MOMENT_MIN <= at < MOMENT_MAX:
        _bad(field, "the time is out of range")
    return at


def optional_moment(value: Any, field: str) -> dt.datetime | None:
    return None if value is None else moment(value, field)


def rows(value: Any, field: str, allowed: Collection[str]) -> list[Mapping[str, Any]]:
    """A list of objects without unknown keys."""
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) > MAX_ROWS:
        _bad(field)
    for row in value:
        if not isinstance(row, Mapping) or not set(row) <= set(allowed):
            _bad(field, "unknown or missing keys")
    return list(value)


def changes(value: Any, allowed: Collection[str]) -> Mapping[str, Any]:
    """The fields of an edit: at least one, no unknown one."""
    if not isinstance(value, Mapping) or not value:
        refuse(R8.REQUIRED, field="changes")
    unknown = set(value) - set(allowed)
    if unknown:
        _bad("changes", "a field that cannot be changed")
    return value


def exists[M: models.Model](model: type[M], pk: uuid.UUID) -> M:
    """A referenced record; 404 when it does not exist."""
    obj = model._default_manager.filter(pk=pk).first()
    if obj is None:
        raise NotFound()
    return obj


def _declared(rev: DocumentRevision, owner: Owner | None) -> bool:
    """The document was registered for this very record, and its level is one that quality roles may open."""
    doc = rev.document
    return (
        owner is not None
        and (doc.owner_entity_type, doc.owner_entity_id) == (owner[0], str(owner[1]))
        and doc.sensitivity in ("S1", "S2")
    )


def file_of(caller: policy.Caller, value: Any, field: str, *, owner: Owner | None = None) -> DocumentRevision:
    """A file that passed the scan (P08-INV-13) and that the caller uploaded, or that was registered for the
    record ``owner`` it is attached to (REV-1280), or that he may read in the documents module; otherwise 404,
    so nobody attaches (or probes for) a file he cannot see."""
    rev = DocumentRevision.objects.select_related("document").filter(pk=ident(value, field)).first()
    if rev is None or not (
        rev.uploaded_by_id == caller.user_id
        or _declared(rev, owner)
        or policy.can(caller, "platform.document.read", revision_scope(rev))
    ):
        raise NotFound()
    if rev.scan_status != "CLEAN":
        refuse(R8.EVIDENCE_NOT_CLEAN, field=field, detail="the file has not passed the security scan")
    return rev


def files_of(
    caller: policy.Caller, value: Any, *, required: bool, owner: Owner | None = None
) -> list[DocumentRevision]:
    field = "evidence_document_revision_ids"
    if value is None:
        value = []
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) > MAX_FILES:
        _bad(field)
    ids = [ident(v, field) for v in value]
    if len(set(ids)) != len(ids):
        _bad(field, "the same file twice")
    if required and not ids:
        refuse(R8.NCR_EVIDENCE_MISSING, field=field, detail="this step needs at least one file as evidence")
    return [file_of(caller, v, field, owner=owner) for v in ids]


def document_number(prefix: str) -> str:
    """``<prefix>-<Jalali year>-<10 hex>``. INTERIM: the N8-6 answer does not name a number format; this
    is only unique text, not a running number and never parsed (as PHASE_06 does)."""
    return f"{prefix}-{jalali_year_tehran(db_now()):04d}-{secrets.token_hex(5).upper()}"
