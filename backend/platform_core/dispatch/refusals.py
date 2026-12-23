"""Refusal reasons of the PHASE_09 engine, part A (09.3, work-ahead). Same style as ``warehouse/refusals.py``:
the top-level code is a stable one of ``engine/errors.py``, the reason is the machine code in
``errors[].code``.

Reasons of ``docs/api/planned/phase-09.yaml`` keep their name and code. The five under "repository" are used
by the other modules too and are not in that list yet. Reasons of part B are added with the commands that need
them.

``detail`` texts are generic: never a person, a customer, a document number or a quantity.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.engine.errors import (
    AleekhanError,
    ErrorCode,
    FieldError,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)


class R9(StrEnum):
    # contract
    ERP_DOCUMENT_REQUIRED = "ERP_DOCUMENT_REQUIRED"
    ERP_DOCUMENT_CONFLICT = "ERP_DOCUMENT_CONFLICT"
    DOCUMENT_QTY_EXCEEDED = "DOCUMENT_QTY_EXCEEDED"
    DOCUMENT_SERIAL_MISMATCH = "DOCUMENT_SERIAL_MISMATCH"
    SHIP_EXCEEDS_ORDER = "SHIP_EXCEEDS_ORDER"
    SERIAL_NOT_SHIPPABLE = "SERIAL_NOT_SHIPPABLE"
    SALES_DOCUMENT_NOT_VALID = "SALES_DOCUMENT_NOT_VALID"
    SALES_DOCUMENT_IN_USE = "SALES_DOCUMENT_IN_USE"
    # repository
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    CODE_ALREADY_EXISTS = "CODE_ALREADY_EXISTS"
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"


_EXCEPTION: Final[Mapping[R9, type[AleekhanError]]] = {
    R9.DOCUMENT_SERIAL_MISMATCH: ValidationFailed,
    R9.REQUIRED: ValidationFailed,
    R9.INVALID: ValidationFailed,
    R9.CODE_ALREADY_EXISTS: ValidationFailed,
    R9.APPROVER_IS_MAKER: SelfApprovalForbidden,
}
# every reason not named above is a state conflict
REASON_CODE: Final[Mapping[R9, ErrorCode]] = MappingProxyType(
    {r: _EXCEPTION.get(r, StateTransitionNotAllowed).code for r in R9}
)


def error(reason: R9, *, field: str = "", detail: str = "") -> AleekhanError:
    cls = _EXCEPTION.get(reason, StateTransitionNotAllowed)
    return cls(detail, errors=(FieldError(field, reason.value),))


def refuse(reason: R9, *, field: str = "", detail: str = "") -> NoReturn:
    raise error(reason, field=field, detail=detail)


def refuse_conflicts(reasons: Iterable[str], *, field: str = "") -> None:
    """Raise all given state conflicts together (the pure rules return a tuple of reasons)."""
    errors = tuple(FieldError(field, R9(r).value) for r in reasons)
    if errors:
        raise StateTransitionNotAllowed(errors=errors)
