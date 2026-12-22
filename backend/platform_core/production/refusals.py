"""Stable refusal reasons of the PHASE_07 engine (07.3 part A, work ahead).

Same style as PHASE_06 (``warehouse/refusals.py``): the top-level ``code`` is one of the stable catalogue
codes of ``engine/errors.py`` (no new one), the precise reason is the machine code in ``errors[].code``, and
every reason belongs to exactly one top-level code (golden ``tests/golden/phase07_refusals.golden.json``).
The reasons of ``docs/api/planned/phase-07.yaml`` keep their name and code; :data:`ENGINE_ONLY` holds the
generic ones that the contract does not list (as in earlier phases) and the rule gates.

Rule gates (409 ``RULE_NOT_APPROVED``): the PHASE_07 proposals carry temporary ids (N7-x) until they get DEC
ids at integration. ``Problem.decision_id`` accepts only ``DEC-###``, so a refusal of an N7 proposal names
the proposal in ``detail`` and leaves ``decision_id`` empty (:class:`ProposalNotApproved`). ``detail`` texts
are generic: never a person, a customer, a serial or a number of a source.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.engine.errors import (
    AccessDenied,
    AleekhanError,
    ConflictError,
    ErrorCode,
    FieldError,
    IdempotencyKeyReused,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)


class R7(StrEnum):
    # --- input (400 VALIDATION_FAILED)
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    QUANTITY_NOT_INTEGER = "QUANTITY_NOT_INTEGER"
    UOM_MISMATCH = "UOM_MISMATCH"
    TOO_MANY_PERSONS = "TOO_MANY_PERSONS"
    # --- state / conflict (409 STATE_TRANSITION_NOT_ALLOWED)
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"
    OUTPUT_EXCEEDS_INPUT = "OUTPUT_EXCEEDS_INPUT"
    BATCH_QTY_EXCEEDS_ORDER = "BATCH_QTY_EXCEEDS_ORDER"
    NODE_QUANTITY_NOT_COUNTABLE = "NODE_QUANTITY_NOT_COUNTABLE"
    CUT_QTY_MISMATCH = "CUT_QTY_MISMATCH"
    PACKAGE_NOT_RELEASED = "PACKAGE_NOT_RELEASED"
    SERIAL_NOT_RELEASED = "SERIAL_NOT_RELEASED"
    WORK_ORDER_EXISTS = "WORK_ORDER_EXISTS"
    WORK_ORDER_ON_HOLD = "WORK_ORDER_ON_HOLD"
    MATERIAL_NOT_ACCEPTED = "MATERIAL_NOT_ACCEPTED"
    TRANSFER_NOT_RECEIVED = "TRANSFER_NOT_RECEIVED"
    MACHINE_DOWN = "MACHINE_DOWN"
    TOOL_NOT_READY = "TOOL_NOT_READY"
    BATCH_ON_QUALITY_HOLD = "BATCH_ON_QUALITY_HOLD"
    LOT_ON_QUALITY_HOLD = "LOT_ON_QUALITY_HOLD"
    SKILL_NOT_APPROVED = "SKILL_NOT_APPROVED"
    SKILL_NOT_VALID = "SKILL_NOT_VALID"
    WORK_ORDER_NOT_SETTLED = "WORK_ORDER_NOT_SETTLED"
    SCRAP_USED_BY_REPLACEMENT = "SCRAP_USED_BY_REPLACEMENT"
    REPLACEMENT_ALREADY_USED = "REPLACEMENT_ALREADY_USED"
    DISPOSITION_GOODS_RECEIVED = "DISPOSITION_GOODS_RECEIVED"
    DISPOSITION_REWORK_STARTED = "DISPOSITION_REWORK_STARTED"
    DISPOSITION_UNITS_MOVED = "DISPOSITION_UNITS_MOVED"
    DISPOSITION_REVERSED = "DISPOSITION_REVERSED"
    QUALITY_ENTRY_NOT_REVERSIBLE = "QUALITY_ENTRY_NOT_REVERSIBLE"
    WORK_ORDER_CLOSED = "WORK_ORDER_CLOSED"
    FINAL_GATE_UNCLEAR = "FINAL_GATE_UNCLEAR"
    RETURN_EXCEEDS_RETURNED_QTY = "RETURN_EXCEEDS_RETURNED_QTY"
    RETURN_BATCH_NOT_ALLOWED = "RETURN_BATCH_NOT_ALLOWED"
    RECEIPT_EXCEEDS_FINISHED = "RECEIPT_EXCEEDS_FINISHED"
    RECEIPT_EXCEEDS_RELEASED = "RECEIPT_EXCEEDS_RELEASED"
    RECEIPT_CONTENT_DIFFERS = "RECEIPT_CONTENT_DIFFERS"
    RECEIPT_REVERSED = "RECEIPT_REVERSED"
    QC_RELEASE_UNKNOWN = "QC_RELEASE_UNKNOWN"
    RECEIPT_GOODS_SENT_BACK = "RECEIPT_GOODS_SENT_BACK"
    GOODS_ALREADY_RECEIVED = "GOODS_ALREADY_RECEIVED"
    SPLIT_UNITS_NOT_FREE = "SPLIT_UNITS_NOT_FREE"
    SPLIT_TAKES_WHOLE_BATCH = "SPLIT_TAKES_WHOLE_BATCH"
    MERGE_BATCH_NOT_FREE = "MERGE_BATCH_NOT_FREE"
    ENTRY_NOT_REVERSIBLE = "ENTRY_NOT_REVERSIBLE"
    QUALITY_HOLD_UNKNOWN = "QUALITY_HOLD_UNKNOWN"
    PARALLEL_LINE_NEEDS_SPLIT_APPROVAL = "PARALLEL_LINE_NEEDS_SPLIT_APPROVAL"
    SPLIT_POINT_NOT_UNIFORM = "SPLIT_POINT_NOT_UNIFORM"
    BATCH_HAS_OPEN_WORK = "BATCH_HAS_OPEN_WORK"
    OPERATION_NOT_OPTIONAL = "OPERATION_NOT_OPTIONAL"
    ALREADY_REVERSED = "ALREADY_REVERSED"
    REVERSAL_BREAKS_NEXT_OPERATION = "REVERSAL_BREAKS_NEXT_OPERATION"
    REVERSAL_WINDOW_CLOSED = "REVERSAL_WINDOW_CLOSED"
    SUBMISSION_EXCEEDS_READY = "SUBMISSION_EXCEEDS_READY"
    DISPOSITION_EXCEEDS_UNDECIDED = "DISPOSITION_EXCEEDS_UNDECIDED"
    DISPOSITION_CONTENT_DIFFERS = "DISPOSITION_CONTENT_DIFFERS"
    REWORK_EXCEEDS_OPEN = "REWORK_EXCEEDS_OPEN"
    REPLACEMENT_EXCEEDS_SCRAP = "REPLACEMENT_EXCEEDS_SCRAP"
    ISSUE_ALREADY_ACCEPTED = "ISSUE_ALREADY_ACCEPTED"
    CONSUMPTION_EXCEEDS_ACCEPTED = "CONSUMPTION_EXCEEDS_ACCEPTED"
    COMPLETE_SETS_EXCEEDED = "COMPLETE_SETS_EXCEEDED"
    CALENDAR_NOT_APPROVED = "CALENDAR_NOT_APPROVED"
    SHIFT_ALREADY_OPEN = "SHIFT_ALREADY_OPEN"
    SHIFT_CLOSED = "SHIFT_CLOSED"
    HANDOVER_PENDING = "HANDOVER_PENDING"
    REASON_CODE_NOT_ACTIVE = "REASON_CODE_NOT_ACTIVE"
    MACHINE_DOWNTIME_REQUIRED = "MACHINE_DOWNTIME_REQUIRED"
    WIP_NOT_DISPOSED = "WIP_NOT_DISPOSED"
    LABEL_VOID = "LABEL_VOID"
    DEVICE_REVOKED = "DEVICE_REVOKED"
    OFFLINE_TIME_IMPLAUSIBLE = "OFFLINE_TIME_IMPLAUSIBLE"
    OFFLINE_ACTIVITY_CHANGED = "OFFLINE_ACTIVITY_CHANGED"
    # added by 07.3
    # parallel work on one unit in a shape that cannot be counted (REV-0915)
    SHARED_UNIT_ROUTE_NOT_SUPPORTED = "SHARED_UNIT_ROUTE_NOT_SUPPORTED"
    # two parallel operations, not known whether they work on the same unit
    OPERATION_UNIT_UNCLEAR = "OPERATION_UNIT_UNCLEAR"
    # work on one of several pieces already built into the unit
    OPERATION_ON_BUILT_IN_PART = "OPERATION_ON_BUILT_IN_PART"
    # neither operation is a whole multiple of the other
    PART_RATIO_NOT_WHOLE = "PART_RATIO_NOT_WHOLE"
    # the route ends in more than one operation
    LAST_OPERATION_UNCLEAR = "LAST_OPERATION_UNCLEAR"
    # scrap in a shared section: which parallel operations had the unit passed
    UNIT_POSITION_UNCLEAR = "UNIT_POSITION_UNCLEAR"
    # exactly one operation of an alternative group
    ALTERNATIVE_NOT_CHOSEN = "ALTERNATIVE_NOT_CHOSEN"
    # no committed plan: warning or block (N7-5)
    PLAN_NOT_COMMITTED = "PLAN_NOT_COMMITTED"
    # DEC-018 option (a): nothing is recorded offline
    OFFLINE_NOT_ALLOWED = "OFFLINE_NOT_ALLOWED"
    # clock / age limit not given (F-4): everything to the queue
    OFFLINE_LIMITS_NOT_SET = "OFFLINE_LIMITS_NOT_SET"
    # an older device number arrives after a newer one
    OFFLINE_OUT_OF_ORDER = "OFFLINE_OUT_OF_ORDER"
    # an earlier event of the same activity waits in the queue
    OFFLINE_EARLIER_CONFLICT = "OFFLINE_EARLIER_CONFLICT"
    # --- maker-checker (403 SELF_APPROVAL_FORBIDDEN)
    APPROVER_IS_REQUESTER = "APPROVER_IS_REQUESTER"
    RECEIVER_IS_SENDER = "RECEIVER_IS_SENDER"
    RESOLVER_IS_AUTHOR = "RESOLVER_IS_AUTHOR"
    CANCELLER_IS_RELEASER = "CANCELLER_IS_RELEASER"
    # --- access (403 ACCESS_DENIED)
    OFFLINE_ACTOR_MISMATCH = "OFFLINE_ACTOR_MISMATCH"
    # --- rule gates (409 RULE_NOT_APPROVED; one decision per reason)
    CREDIT_RULE_NOT_APPROVED = "CREDIT_RULE_NOT_APPROVED"  # N7-2 SWU scale and rework / setup credit
    LINE_SPLIT_RULE_NOT_APPROVED = "LINE_SPLIT_RULE_NOT_APPROVED"  # N7-3 one order on two lines
    SCRAP_RULE_NOT_APPROVED = "SCRAP_RULE_NOT_APPROVED"  # N7-4 scrap and replacement
    START_RULE_NOT_APPROVED = "START_RULE_NOT_APPROVED"  # N7-5 missing skill record / committed plan
    REVERSAL_RULE_NOT_APPROVED = "REVERSAL_RULE_NOT_APPROVED"  # N7-6 undo
    CANCEL_RULE_NOT_APPROVED = "CANCEL_RULE_NOT_APPROVED"  # N7-12 cancelling a released order
    OFFLINE_RULE_NOT_APPROVED = "OFFLINE_RULE_NOT_APPROVED"  # DEC-018 offline work
    # --- idempotency (422 IDEMPOTENCY_KEY_REUSED)
    IDEMPOTENCY_PAYLOAD_MISMATCH = "IDEMPOTENCY_PAYLOAD_MISMATCH"


GATE_REASON: Final[Mapping[str, R7]] = MappingProxyType(
    {
        "N7-2": R7.CREDIT_RULE_NOT_APPROVED,
        "N7-3": R7.LINE_SPLIT_RULE_NOT_APPROVED,
        "N7-4": R7.SCRAP_RULE_NOT_APPROVED,
        "N7-5": R7.START_RULE_NOT_APPROVED,
        "N7-6": R7.REVERSAL_RULE_NOT_APPROVED,
        "N7-12": R7.CANCEL_RULE_NOT_APPROVED,
        "DEC-018": R7.OFFLINE_RULE_NOT_APPROVED,
    }
)
REASON_DECISION: Final[Mapping[R7, str]] = MappingProxyType({r: d for d, r in GATE_REASON.items()})

_OTHER: Final[dict[R7, ErrorCode]] = {
    R7.REQUIRED: ErrorCode.VALIDATION_FAILED,
    R7.INVALID: ErrorCode.VALIDATION_FAILED,
    R7.IDEMPOTENCY_PAYLOAD_MISMATCH: ErrorCode.IDEMPOTENCY_KEY_REUSED,
    R7.QUANTITY_NOT_INTEGER: ErrorCode.VALIDATION_FAILED,
    R7.UOM_MISMATCH: ErrorCode.VALIDATION_FAILED,
    R7.TOO_MANY_PERSONS: ErrorCode.VALIDATION_FAILED,
    R7.APPROVER_IS_REQUESTER: ErrorCode.SELF_APPROVAL_FORBIDDEN,
    R7.RECEIVER_IS_SENDER: ErrorCode.SELF_APPROVAL_FORBIDDEN,
    R7.RESOLVER_IS_AUTHOR: ErrorCode.SELF_APPROVAL_FORBIDDEN,
    R7.CANCELLER_IS_RELEASER: ErrorCode.SELF_APPROVAL_FORBIDDEN,
    R7.OFFLINE_ACTOR_MISMATCH: ErrorCode.ACCESS_DENIED,
    **{r: ErrorCode.RULE_NOT_APPROVED for r in GATE_REASON.values()},
}
# every reason not named above is a state conflict
REASON_CODE: Final[Mapping[R7, ErrorCode]] = MappingProxyType(
    {r: _OTHER.get(r, ErrorCode.STATE_TRANSITION_NOT_ALLOWED) for r in R7}
)
ENGINE_ONLY: Final = frozenset(
    {
        R7.REQUIRED,
        R7.INVALID,
        R7.STATE_NOT_ALLOWED,
        R7.IDEMPOTENCY_PAYLOAD_MISMATCH,
        *GATE_REASON.values(),
    }
)


class ProposalNotApproved(ConflictError):
    """RULE_NOT_APPROVED of a proposal that has no DEC id yet (N7-x)."""

    code = ErrorCode.RULE_NOT_APPROVED


def error(
    reason: R7, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()
) -> AleekhanError:
    errors = (FieldError(field, reason.value), *extra)
    code = REASON_CODE[reason]
    if code == ErrorCode.VALIDATION_FAILED:
        return ValidationFailed(detail, errors=errors)
    if code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED:
        return StateTransitionNotAllowed(detail, errors=errors)
    if code == ErrorCode.SELF_APPROVAL_FORBIDDEN:
        return SelfApprovalForbidden(detail, errors=errors)
    if code == ErrorCode.ACCESS_DENIED:
        return AccessDenied(detail, errors=errors)
    if code == ErrorCode.IDEMPOTENCY_KEY_REUSED:
        return IdempotencyKeyReused(detail, errors=errors)
    decision = REASON_DECISION[reason]
    if not decision.startswith("DEC-"):
        return ProposalNotApproved(detail or f"waits for proposal {decision}", errors=errors)
    exc = RuleNotApproved(decision, detail)
    exc.errors = errors
    return exc


def refuse(reason: R7, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()) -> NoReturn:
    raise error(reason, field=field, detail=detail, extra=extra)


def reason_of(exc: AleekhanError) -> str:
    """The precise reason of a refusal (first ``errors[].code``), else its top-level code."""
    return exc.errors[0].code if exc.errors else str(exc.code)
