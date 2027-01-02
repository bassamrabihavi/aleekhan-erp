"""Refusal reasons of the PHASE_10 costing engine (discovery section 8), PHASE_06 style
(``warehouse/refusals``): the top-level ``code`` is an existing :class:`ErrorCode`, the precise reason is
``errors[].code``. Reasons marked ``# 10.3`` are additions to the planned contract list. ``detail`` never
holds an amount, a name or a person.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.engine.errors import (
    AccessDenied,
    AleekhanError,
    ErrorCode,
    FieldError,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)

from .policy import DEC_021


class R10(StrEnum):
    # --- 400 VALIDATION_FAILED
    REQUIRED = "REQUIRED"  # 10.3
    INVALID = "INVALID"  # 10.3
    RATE_PERIOD_OVERLAP = "RATE_PERIOD_OVERLAP"
    PRICE_PERIOD_OVERLAP = "PRICE_PERIOD_OVERLAP"
    RATE_CLASS_MISMATCH = "RATE_CLASS_MISMATCH"
    # --- 409 STATE_TRANSITION_NOT_ALLOWED
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"  # 10.3
    CARD_ALREADY_EXISTS = "CARD_ALREADY_EXISTS"  # 10.3: the code, the class or the overhead has a card
    PERIOD_ALREADY_USED = "PERIOD_ALREADY_USED"  # 10.3: an estimate uses the old revision after the new start
    ESTIMATE_INCOMPLETE = "ESTIMATE_INCOMPLETE"
    ESTIMATE_NOT_REVIEWED = "ESTIMATE_NOT_REVIEWED"
    ESTIMATE_OUTDATED = "ESTIMATE_OUTDATED"  # 10.3d (P10-D13): one error per kind, see ``outdated``
    MASTER_NOT_ACTIVE = "MASTER_NOT_ACTIVE"  # 10.3d: the customer; same name as for orders
    QUOTE_EXPIRED = "QUOTE_EXPIRED"
    QUOTE_RENEWAL_USED = "QUOTE_RENEWAL_USED"  # 10.3r (DEC-176): see ``quotes._renewal``
    QUOTE_ISSUED_IMMUTABLE = "QUOTE_ISSUED_IMMUTABLE"
    # --- 409 RULE_NOT_APPROVED (DEC-021 follow-ups)
    COSTING_METHOD_NOT_APPROVED = "COSTING_METHOD_NOT_APPROVED"
    # --- 403 ACCESS_DENIED: the caller may review, but not this estimate (P10-D16)
    ESTIMATE_REVIEW_BY_OWNER = "ESTIMATE_REVIEW_BY_OWNER"  # 10.3h
    ESTIMATE_REVIEW_BY_FINANCE = "ESTIMATE_REVIEW_BY_FINANCE"  # 10.3h
    # --- 403 SELF_APPROVAL_FORBIDDEN
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"  # 10.3: same name as PHASE_04 .. 06


_BY_CODE: Final[dict[ErrorCode, tuple[R10, ...]]] = {
    ErrorCode.VALIDATION_FAILED: (
        R10.REQUIRED,
        R10.INVALID,
        R10.RATE_PERIOD_OVERLAP,
        R10.PRICE_PERIOD_OVERLAP,
        R10.RATE_CLASS_MISMATCH,
    ),
    ErrorCode.STATE_TRANSITION_NOT_ALLOWED: (
        R10.STATE_NOT_ALLOWED,
        R10.CARD_ALREADY_EXISTS,
        R10.PERIOD_ALREADY_USED,
        R10.ESTIMATE_INCOMPLETE,
        R10.ESTIMATE_NOT_REVIEWED,
        R10.ESTIMATE_OUTDATED,
        R10.MASTER_NOT_ACTIVE,
        R10.QUOTE_EXPIRED,
        R10.QUOTE_RENEWAL_USED,
        R10.QUOTE_ISSUED_IMMUTABLE,
    ),
    ErrorCode.RULE_NOT_APPROVED: (R10.COSTING_METHOD_NOT_APPROVED,),
    ErrorCode.ACCESS_DENIED: (R10.ESTIMATE_REVIEW_BY_OWNER, R10.ESTIMATE_REVIEW_BY_FINANCE),
    ErrorCode.SELF_APPROVAL_FORBIDDEN: (R10.APPROVER_IS_MAKER,),
}
REASON_CODE: Final[Mapping[R10, ErrorCode]] = MappingProxyType(
    {reason: code for code, reasons in _BY_CODE.items() for reason in reasons}
)


def error(reason: R10, *, field: str = "", detail: str = "") -> AleekhanError:
    errors = (FieldError(field, reason.value),)
    code = REASON_CODE[reason]
    if code == ErrorCode.VALIDATION_FAILED:
        return ValidationFailed(detail, errors=errors)
    if code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED:
        return StateTransitionNotAllowed(detail, errors=errors)
    if code == ErrorCode.ACCESS_DENIED:
        return AccessDenied(detail, errors=errors)
    if code == ErrorCode.SELF_APPROVAL_FORBIDDEN:
        return SelfApprovalForbidden(detail, errors=errors)
    exc = RuleNotApproved(DEC_021, detail)
    exc.errors = errors
    return exc


def refuse(reason: R10, *, field: str = "", detail: str = "") -> NoReturn:
    raise error(reason, field=field, detail=detail)
