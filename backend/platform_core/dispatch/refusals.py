"""Refusal reasons of the PHASE_09 engine (09.3, work-ahead). Same style as ``warehouse/refusals.py``:
the top-level code is a stable one of ``engine/errors.py``, the reason is the machine code in
``errors[].code``.

Reasons of ``docs/api/planned/phase-09.yaml`` keep their name and code. The five under "repository" are used
by the other modules too. What Production or Quality refuses inside one of our commands keeps its own reason,
unless :mod:`.partners` translates it.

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
    QC_RELEASE_NOT_ACTIVE = "QC_RELEASE_NOT_ACTIVE"
    QC_HOLD_ACTIVE = "QC_HOLD_ACTIVE"
    RECEIPT_EXCEEDS_RELEASE = "RECEIPT_EXCEEDS_RELEASE"
    STOCK_NOT_AVAILABLE = "STOCK_NOT_AVAILABLE"
    LOCATION_IN_QUARANTINE = "LOCATION_IN_QUARANTINE"
    LOCATION_NOT_EMPTY = "LOCATION_NOT_EMPTY"
    DISPOSITION_QTY_EXCEEDED = "DISPOSITION_QTY_EXCEEDED"
    GOODS_NOT_RECEIVED = "GOODS_NOT_RECEIVED"  # GOODS_FOUND before the found goods are received
    COUNT_EMPTY = "COUNT_EMPTY"
    COUNT_STALE = "COUNT_STALE"
    COUNT_SURPLUS_NOT_RECEIVED = "COUNT_SURPLUS_NOT_RECEIVED"  # reject, receive the pieces, count again
    # of the delivery side
    GRADE_NOT_ELIGIBLE = "GRADE_NOT_ELIGIBLE"
    ORDER_ON_HOLD = "ORDER_ON_HOLD"
    PICK_INCOMPLETE = "PICK_INCOMPLETE"
    SHIPMENT_HAS_OPEN_RETURN = "SHIPMENT_HAS_OPEN_RETURN"
    RECEIPT_QTY_MISMATCH = "RECEIPT_QTY_MISMATCH"
    RETURN_EXCEEDS_DELIVERED = "RETURN_EXCEEDS_DELIVERED"
    RETURN_NOT_REINSPECTED = "RETURN_NOT_REINSPECTED"
    RECEIPT_ALREADY_RETURNED = "RECEIPT_ALREADY_RETURNED"
    QTY_BELOW_SHIPPED = "QTY_BELOW_SHIPPED"  # DEC-128: asked by Commercial, answered here
    # repository
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    CODE_ALREADY_EXISTS = "CODE_ALREADY_EXISTS"
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"


_EXCEPTION: Final[Mapping[R9, type[AleekhanError]]] = {
    R9.DOCUMENT_SERIAL_MISMATCH: ValidationFailed,
    R9.RECEIPT_EXCEEDS_RELEASE: ValidationFailed,
    R9.DISPOSITION_QTY_EXCEEDED: ValidationFailed,
    R9.PICK_INCOMPLETE: ValidationFailed,
    R9.RECEIPT_QTY_MISMATCH: ValidationFailed,
    R9.RETURN_EXCEEDS_DELIVERED: ValidationFailed,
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
