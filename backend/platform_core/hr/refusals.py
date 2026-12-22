"""Refusal reasons of the HR engine (discovery section 8) that ``costing.refusals.R10`` does not have. The
common ones (REQUIRED, INVALID, STATE_NOT_ALLOWED, APPROVER_IS_MAKER) and the closed labour rate
(COSTING_METHOD_NOT_APPROVED) come from there."""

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
    OWN_RECORD = "OWN_RECORD"  # nobody writes or decides the own pay, skill, certificate or training
    SKILL_LEVEL_NOT_APPROVED = "SKILL_LEVEL_NOT_APPROVED"  # P10-D6


REASON_CODE: Final[Mapping[H10, ErrorCode]] = MappingProxyType(
    {
        H10.CERTIFICATE_DATES_INVALID: ErrorCode.VALIDATION_FAILED,
        H10.PAY_START_NOT_AFTER_LATEST: ErrorCode.VALIDATION_FAILED,
        H10.PAY_REQUEST_STAGE_ORDER: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        H10.PAY_STAGE_ALREADY_DECIDED: ErrorCode.SELF_APPROVAL_FORBIDDEN,
        H10.OWN_RECORD: ErrorCode.SELF_APPROVAL_FORBIDDEN,
        H10.SKILL_LEVEL_NOT_APPROVED: ErrorCode.RULE_NOT_APPROVED,
    }
)


def refuse(reason: H10, *, field: str = "", detail: str = "") -> NoReturn:
    refuse_as(REASON_CODE[reason], reason.value, field=field, detail=detail)
