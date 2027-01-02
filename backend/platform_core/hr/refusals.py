"""Refusal reasons of the HR engine (discovery section 8) that ``costing.refusals.R10`` does not have. The
common ones (REQUIRED, INVALID, STATE_NOT_ALLOWED, APPROVER_IS_MAKER) come from there."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.costing.p10engine import refuse_as
from platform_core.engine.errors import ErrorCode


class H10(StrEnum):
    CERTIFICATE_DATES_INVALID = "CERTIFICATE_DATES_INVALID"
    PAY_REQUEST_STAGE_ORDER = "PAY_REQUEST_STAGE_ORDER"
    # 10.3 additions to the planned list
    PAY_START_NOT_AFTER_LATEST = "PAY_START_NOT_AFTER_LATEST"  # such a request could never take effect
    PAY_STAGE_ALREADY_DECIDED = "PAY_STAGE_ALREADY_DECIDED"  # the same person decided an earlier stage
    PAY_MEMBER_INACTIVE = "PAY_MEMBER_INACTIVE"  # P10-D12: no new pay for an inactive person
    PAY_CANCEL_TOO_LATE = "PAY_CANCEL_TOO_LATE"  # P10-D11: its start date has come, or it is in effect
    PAY_CANCEL_PENDING = "PAY_CANCEL_PENDING"  # a cancellation already waits for its decision
    OWN_RECORD = "OWN_RECORD"  # nobody writes or decides the own pay, skill, certificate or training
    SKILL_LEVEL_NOT_APPROVED = "SKILL_LEVEL_NOT_APPROVED"  # P10-D6
    # labour rate run: nothing is guessed, so missing data of one member refuses the run
    LABOUR_GROUP_EMPTY = "LABOUR_GROUP_EMPTY"
    LABOUR_PAY_MISSING = "LABOUR_PAY_MISSING"
    LABOUR_DATA_PENDING = "LABOUR_DATA_PENDING"  # a due pay change is not applied yet; the text says no more
    LABOUR_ASSIGNMENT_MISSING = "LABOUR_ASSIGNMENT_MISSING"
    LABOUR_CALENDAR_NOT_APPROVED = "LABOUR_CALENDAR_NOT_APPROVED"
    LABOUR_SHORT_DAY = "LABOUR_SHORT_DAY"
    LABOUR_NO_MINUTES = "LABOUR_NO_MINUTES"
    # these three say "again a moment later"; nothing is stored (REV-1336)
    LABOUR_RUN_BUSY = "LABOUR_RUN_BUSY"
    LABOUR_DATA_CHANGED = "LABOUR_DATA_CHANGED"
    LABOUR_RUN_TIME_LIMIT = "LABOUR_RUN_TIME_LIMIT"


REASON_CODE: Final[Mapping[H10, ErrorCode]] = MappingProxyType(
    {
        H10.CERTIFICATE_DATES_INVALID: ErrorCode.VALIDATION_FAILED,
        H10.PAY_START_NOT_AFTER_LATEST: ErrorCode.VALIDATION_FAILED,
        H10.PAY_REQUEST_STAGE_ORDER: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        H10.PAY_STAGE_ALREADY_DECIDED: ErrorCode.SELF_APPROVAL_FORBIDDEN,
        H10.PAY_MEMBER_INACTIVE: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        H10.PAY_CANCEL_TOO_LATE: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        H10.PAY_CANCEL_PENDING: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        H10.OWN_RECORD: ErrorCode.SELF_APPROVAL_FORBIDDEN,
        H10.SKILL_LEVEL_NOT_APPROVED: ErrorCode.RULE_NOT_APPROVED,
        H10.LABOUR_GROUP_EMPTY: ErrorCode.VALIDATION_FAILED,
        H10.LABOUR_PAY_MISSING: ErrorCode.VALIDATION_FAILED,
        H10.LABOUR_DATA_PENDING: ErrorCode.VALIDATION_FAILED,
        H10.LABOUR_ASSIGNMENT_MISSING: ErrorCode.VALIDATION_FAILED,
        H10.LABOUR_CALENDAR_NOT_APPROVED: ErrorCode.VALIDATION_FAILED,
        H10.LABOUR_SHORT_DAY: ErrorCode.VALIDATION_FAILED,
        H10.LABOUR_NO_MINUTES: ErrorCode.VALIDATION_FAILED,
        H10.LABOUR_RUN_BUSY: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        H10.LABOUR_DATA_CHANGED: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        H10.LABOUR_RUN_TIME_LIMIT: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
    }
)
TRANSIENT: Final = frozenset(
    {
        H10.LABOUR_DATA_PENDING,  # until the next pass of the pay job (REV-1359)
        H10.LABOUR_RUN_BUSY,
        H10.LABOUR_DATA_CHANGED,
        H10.LABOUR_RUN_TIME_LIMIT,
    }
)


def refuse(reason: H10, *, field: str = "", detail: str = "") -> NoReturn:
    refuse_as(REASON_CODE[reason], reason.value, field=field, detail=detail, transient=reason in TRANSIENT)
