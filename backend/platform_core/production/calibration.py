"""State of a measuring instrument from its calibration records (page 51, read by PHASE_08). Only VALID may
be used for a measurement.

**PASS and FAIL on one day (REV-0920):** the records carry a date, not a time, so their order is not known.
The safe answer is used: FAILED until a PASS of a *later* day. The order in which records were typed in does
not matter. Two PASS on one day: the shorter validity counts. A record dated after ``today`` says nothing
about today."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from .refusals import R7, refuse


class CalibrationState(StrEnum):
    VALID = "VALID"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"
    NEVER_CALIBRATED = "NEVER_CALIBRATED"


@dataclass(frozen=True)
class Calibration:
    calibrated_on: dt.date
    passed: bool
    valid_until: dt.date | None  # given exactly for a PASS; the last day of validity

    def __post_init__(self) -> None:
        if self.passed != (self.valid_until is not None):
            refuse(R7.INVALID, field="valid_until", detail="given for a PASS, empty for a FAIL")
        if self.valid_until is not None and self.valid_until < self.calibrated_on:
            refuse(R7.INVALID, field="valid_until", detail="before the calibration")


def calibration_state(records: Iterable[Calibration], today: dt.date) -> CalibrationState:
    past = [r for r in records if r.calibrated_on <= today]
    if not past:
        return CalibrationState.NEVER_CALIBRATED
    day = max(r.calibrated_on for r in past)
    until = [r.valid_until for r in past if r.calibrated_on == day]
    if None in until:
        return CalibrationState.FAILED
    end = min(u for u in until if u is not None)
    return CalibrationState.VALID if today <= end else CalibrationState.EXPIRED
