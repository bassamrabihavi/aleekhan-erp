"""Refusal reasons of the metrics engine (discovery section 8) that ``costing.refusals.R10`` does not have."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.costing.p10engine import refuse_as
from platform_core.engine.errors import ErrorCode


class M10(StrEnum):
    METRIC_DIMENSION_NOT_ALLOWED = "METRIC_DIMENSION_NOT_ALLOWED"
    # 10.3 additions to the planned list
    METRIC_SOURCE_NOT_ALLOWED = "METRIC_SOURCE_NOT_ALLOWED"  # a pay, rate, estimate or quote table
    METRIC_NOT_PUBLISHED = "METRIC_NOT_PUBLISHED"
    METRIC_DIMENSION_NOT_LISTED = "METRIC_DIMENSION_NOT_LISTED"  # P10-D5: it might single out a person
    METRIC_SOURCE_NOT_LISTED = "METRIC_SOURCE_NOT_LISTED"  # P10-D7: not known to be harmless


REASON_CODE: Final[Mapping[M10, ErrorCode]] = MappingProxyType(
    {
        M10.METRIC_DIMENSION_NOT_ALLOWED: ErrorCode.VALIDATION_FAILED,
        M10.METRIC_SOURCE_NOT_ALLOWED: ErrorCode.VALIDATION_FAILED,
        M10.METRIC_NOT_PUBLISHED: ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
        M10.METRIC_DIMENSION_NOT_LISTED: ErrorCode.RULE_NOT_APPROVED,
        M10.METRIC_SOURCE_NOT_LISTED: ErrorCode.RULE_NOT_APPROVED,
    }
)


def refuse(reason: M10, *, field: str = "", detail: str = "") -> NoReturn:
    refuse_as(REASON_CODE[reason], reason.value, field=field, detail=detail)
