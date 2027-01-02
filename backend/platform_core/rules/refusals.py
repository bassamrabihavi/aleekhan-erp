"""Stable refusal reasons of the PHASE_11 engine (rules, dynamic fields, form layouts, jobs, assistant).

Same style as ``warehouse/refusals.py``: the top-level ``code`` is one of the catalogue codes of
``engine/errors.py`` (none is added), the precise reason is the machine code in ``errors[].code``. The reasons
of ``x-aleekhan-conventions.refusal_reasons`` in ``docs/api/planned/phase-11.yaml`` keep their name and code;
the others are additive. Golden: ``tests/golden/phase11_refusals.golden.json``.

A closed gate names the decision number in ``decision_id``. One that waits for a condition without a
decision number (``N11-x``) raises :class:`ProposalNotDecided`:
``RULE_NOT_APPROVED`` **without** ``decision_id``, the proposal is named in ``errors[]``
(``{"field": "pending_proposal", "code": "PHASE_06_GATE"}``). No DEC number is invented.

``detail`` texts are generic: never a person, a customer, a field value or an expression.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.engine.errors import (
    AleekhanError,
    ConflictError,
    ErrorCode,
    FieldError,
    JobProtected,
    RateLimited,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)


class R11(StrEnum):
    # --- input (400 VALIDATION_FAILED)
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    NO_CHANGE = "NO_CHANGE"
    RULE_EXPRESSION_INVALID = "RULE_EXPRESSION_INVALID"  # contract
    RULE_EXPRESSION_CYCLE = "RULE_EXPRESSION_CYCLE"  # contract
    RULE_UOM_MISMATCH = "RULE_UOM_MISMATCH"  # contract
    RULE_TYPE_MISMATCH = "RULE_TYPE_MISMATCH"
    RULE_EFFECTIVE_IN_PAST = "RULE_EFFECTIVE_IN_PAST"  # contract
    RULE_INPUT_INVALID = "RULE_INPUT_INVALID"  # missing, unknown or not canonical
    RULE_SCOPE_INVALID = "RULE_SCOPE_INVALID"
    RULE_KEY_USED_AS_INPUT = "RULE_KEY_USED_AS_INPUT"  # the new key would change the meaning of a rule
    LAYOUT_FIELD_NOT_PUBLISHED = "LAYOUT_FIELD_NOT_PUBLISHED"  # contract
    LAYOUT_ACCESS_WIDENED = "LAYOUT_ACCESS_WIDENED"  # contract
    LAYOUT_REQUIRED_HIDDEN = "LAYOUT_REQUIRED_HIDDEN"
    LAYOUT_MANDATORY_MISSING = "LAYOUT_MANDATORY_MISSING"  # a field the owning module demands
    LAYOUT_CONDITION_INVALID = "LAYOUT_CONDITION_INVALID"
    LAYOUT_EFFECTIVE_IN_PAST = "LAYOUT_EFFECTIVE_IN_PAST"
    FORM_NOT_SUPPORTED = "FORM_NOT_SUPPORTED"  # not customer / product / style / order / serial (D9)
    FIELD_KEY_IS_BUILTIN = "FIELD_KEY_IS_BUILTIN"
    FIELD_OPTIONS_INVALID = "FIELD_OPTIONS_INVALID"  # enum list / reference form missing or not allowed
    FIELD_CLASS_NOT_ALLOWED = "FIELD_CLASS_NOT_ALLOWED"  # S3
    FIELD_NOT_EDITABLE = "FIELD_NOT_EDITABLE"  # also: unknown or not visible (same answer)
    FIELD_VALUE_INVALID = "FIELD_VALUE_INVALID"
    FIELD_REQUIRED = "FIELD_REQUIRED"
    AI_PROVIDER_UNKNOWN = "AI_PROVIDER_UNKNOWN"  # not in the reviewed list of providers (it is empty)
    # --- state (409 STATE_TRANSITION_NOT_ALLOWED)
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"
    RULE_GOLDEN_FAILED = "RULE_GOLDEN_FAILED"  # contract
    RULE_GOLDEN_MISSING = "RULE_GOLDEN_MISSING"
    RULE_OWNED_BY_MODULE = "RULE_OWNED_BY_MODULE"  # contract
    REVISION_OUTDATED = "REVISION_OUTDATED"  # a later revision of the same scope was already released
    NOTHING_TO_RESTORE = "NOTHING_TO_RESTORE"  # target never released, or already in force
    RULE_DIVISION_BY_ZERO = "RULE_DIVISION_BY_ZERO"
    RULE_RESULT_OUT_OF_RANGE = "RULE_RESULT_OUT_OF_RANGE"
    FIELD_MANDATORY_IN_USE = "FIELD_MANDATORY_IN_USE"
    FIELD_CONDITION_IN_USE = "FIELD_CONDITION_IN_USE"  # a condition of a layout in use reads the field
    RECORD_NOT_EDITABLE = "RECORD_NOT_EDITABLE"  # the owning module does not edit the record directly now
    JOB_NOT_RETRYABLE = "JOB_NOT_RETRYABLE"  # contract
    JOB_FORCE_CANCEL_NOT_AVAILABLE = "JOB_FORCE_CANCEL_NOT_AVAILABLE"  # contract; for good (DEC-024: no)
    JOB_OWNED_BY_MODULE = "JOB_OWNED_BY_MODULE"  # contract; DEC-073: only its module repeats it
    AI_GATEWAY_SUSPENDED = "AI_GATEWAY_SUSPENDED"  # contract
    AI_BUDGET_NOT_SET = "AI_BUDGET_NOT_SET"  # contract
    AI_BUDGET_REACHED = "AI_BUDGET_REACHED"  # contract
    # --- job protection (409 JOB_PROTECTED), quota (429 RATE_LIMITED)
    JOB_FORCE_CANCEL_PROTECTED = "JOB_FORCE_CANCEL_PROTECTED"  # contract
    AI_QUOTA_EXCEEDED = "AI_QUOTA_EXCEEDED"  # contract
    # --- maker-checker (403 SELF_APPROVAL_FORBIDDEN)
    APPROVER_IS_AUTHOR = "APPROVER_IS_AUTHOR"
    PUBLISHER_IS_AUTHOR = "PUBLISHER_IS_AUTHOR"
    # --- rule gates (409 RULE_NOT_APPROVED)
    RULE_DECISION_NOT_APPROVED = "RULE_DECISION_NOT_APPROVED"  # contract; the decision the rule names
    RULE_NOT_IN_FORCE = "RULE_NOT_IN_FORCE"  # no published revision: the consumer stops, no default
    GOVERNANCE_NOT_OPEN = "GOVERNANCE_NOT_OPEN"  # a logged decision is not in the reviewed registry yet
    PROPOSAL_NOT_DECIDED = "PROPOSAL_NOT_DECIDED"  # N11-x without a decision number
    AI_GATEWAY_OFF = "AI_GATEWAY_OFF"  # contract
    AI_DATA_NOT_APPROVED = "AI_DATA_NOT_APPROVED"  # contract; the card did not name this data (DEC-110)


_STATE = (
    R11.STATE_NOT_ALLOWED,
    R11.RULE_GOLDEN_FAILED,
    R11.RULE_GOLDEN_MISSING,
    R11.RULE_OWNED_BY_MODULE,
    R11.REVISION_OUTDATED,
    R11.NOTHING_TO_RESTORE,
    R11.RULE_DIVISION_BY_ZERO,
    R11.RULE_RESULT_OUT_OF_RANGE,
    R11.FIELD_MANDATORY_IN_USE,
    R11.FIELD_CONDITION_IN_USE,
    R11.RECORD_NOT_EDITABLE,
    R11.JOB_NOT_RETRYABLE,
    R11.JOB_FORCE_CANCEL_NOT_AVAILABLE,
    R11.JOB_OWNED_BY_MODULE,
    R11.AI_GATEWAY_SUSPENDED,
    R11.AI_BUDGET_NOT_SET,
    R11.AI_BUDGET_REACHED,
)
_SELF = (R11.APPROVER_IS_AUTHOR, R11.PUBLISHER_IS_AUTHOR)
_GATE = (
    R11.RULE_DECISION_NOT_APPROVED,
    R11.RULE_NOT_IN_FORCE,
    R11.GOVERNANCE_NOT_OPEN,
    R11.PROPOSAL_NOT_DECIDED,
    R11.AI_GATEWAY_OFF,
    R11.AI_DATA_NOT_APPROVED,
)


def _code(reason: R11) -> ErrorCode:
    if reason in _STATE:
        return ErrorCode.STATE_TRANSITION_NOT_ALLOWED
    if reason in _SELF:
        return ErrorCode.SELF_APPROVAL_FORBIDDEN
    if reason in _GATE:
        return ErrorCode.RULE_NOT_APPROVED
    if reason == R11.JOB_FORCE_CANCEL_PROTECTED:
        return ErrorCode.JOB_PROTECTED
    if reason == R11.AI_QUOTA_EXCEEDED:
        return ErrorCode.RATE_LIMITED
    return ErrorCode.VALIDATION_FAILED


REASON_CODE: Final[Mapping[R11, ErrorCode]] = MappingProxyType({r: _code(r) for r in R11})


class NotApprovedWithoutNumber(RuleNotApproved):
    """``RULE_NOT_APPROVED`` where no decision number is known; none is invented."""

    def __init__(self, detail: str, errors: tuple[FieldError, ...]) -> None:
        ConflictError.__init__(self, detail, errors=errors)


class ProposalNotDecided(RuleNotApproved):
    """``RULE_NOT_APPROVED`` for an open proposal ``N11-x`` that has no decision number yet."""

    def __init__(self, proposal_id: str, detail: str = "") -> None:
        ConflictError.__init__(
            self,
            detail or f"blocked until proposal {proposal_id} is decided",
            errors=[
                FieldError("", R11.PROPOSAL_NOT_DECIDED.value),
                FieldError("pending_proposal", proposal_id),
            ],
        )
        self.proposal_id = proposal_id


def error(
    reason: R11,
    *,
    field: str = "",
    detail: str = "",
    extra: tuple[FieldError, ...] = (),
    decision_id: str = "",
) -> AleekhanError:
    errors = (FieldError(field, reason.value), *extra)
    code = REASON_CODE[reason]
    if code == ErrorCode.VALIDATION_FAILED:
        return ValidationFailed(detail, errors=errors)
    if code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED:
        return StateTransitionNotAllowed(detail, errors=errors)
    if code == ErrorCode.SELF_APPROVAL_FORBIDDEN:
        return SelfApprovalForbidden(detail, errors=errors)
    if code == ErrorCode.JOB_PROTECTED:
        return JobProtected(detail, errors=errors)
    if code == ErrorCode.RATE_LIMITED:
        return RateLimited(detail, errors=errors)
    if not decision_id:
        return NotApprovedWithoutNumber(detail, errors)
    exc = RuleNotApproved(decision_id, detail)
    exc.errors = errors
    return exc


def refuse(
    reason: R11,
    *,
    field: str = "",
    detail: str = "",
    extra: tuple[FieldError, ...] = (),
    decision_id: str = "",
) -> NoReturn:
    raise error(reason, field=field, detail=detail, extra=extra, decision_id=decision_id)


def reasons_of(exc: AleekhanError) -> list[str]:
    return [e.code for e in exc.errors]
