"""Stable refusal reasons of the PHASE_05 engine (05.3): programs / forecast consumption, calendars and the
capacity read model, scenarios, solver runs, apply (schedule versions, commitments), transfers, estimates,
FastTrack and schedule repair.

Same style as PHASE_04 (``engineering/phase04_refusals.py``): the top-level ``code`` is one of the stable
catalogue codes of ``engine/errors.py`` (no new top-level code, the OpenAPI ``ErrorCode`` enum is unchanged);
the precise reason is the machine code in ``errors[].code``. Every reason is bound to exactly one top-level
code and every ``RULE_NOT_APPROVED`` reason to exactly one decision id (golden:
``tests/golden/phase05_refusals.golden.json``). The names follow STATE_TRANSITIONS section 8 and
DATA_TABLE INV-05-* (``SCENARIO_NOT_COMMITTABLE``, ``INPUT_SNAPSHOT_STALE``, ``RUN_ALREADY_ACTIVE``,
``TRANSFER_EFFECT_NOT_COMPUTED``, ``CONSUMPTION_PREVIEW_STALE``, ``FROZEN_OPERATION_MOVED``,
``CALENDAR_NOT_APPROVED``, ``FASTTRACK_RULE_NOT_APPROVED``); reasons added by 05.3 are marked ``# 05.3``.

``detail`` texts are generic: never a person, a customer, a product name or a number of a source.

:class:`Violation` codes (``planning_constraint_violation.code``) are a separate vocabulary: diagnostics of a
run (HARD / SOFT / WARNING, owner module), not refusals.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from platform_core.engine.errors import (
    AleekhanError,
    ErrorCode,
    FieldError,
    IdempotencyKeyReused,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)


class R5(StrEnum):
    # --- input (400 VALIDATION_FAILED)
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    QUANTITY_FORMAT = "QUANTITY_FORMAT"  # decimal as text, > 0, bounded scale (never a float)
    INTERVAL_INVALID = "INTERVAL_INVALID"  # 05.3: start < end, timezone-aware
    HORIZON_TOO_LONG = "HORIZON_TOO_LONG"  # 05.3: TECHNICAL DEFAULT bound of a solver horizon
    OUTSIDE_HORIZON = "OUTSIDE_HORIZON"  # 05.3: a transfer lies inside its scenario horizon
    TIME_LIMIT_OUT_OF_RANGE = "TIME_LIMIT_OUT_OF_RANGE"  # 05.3: solver time limit (TECHNICAL DEFAULT range)
    PERIOD_OUTSIDE_PROGRAM = "PERIOD_OUTSIDE_PROGRAM"  # forecast line period inside the program period
    UNIT_MISMATCH = "UNIT_MISMATCH"  # INV-05-12 / DEC-058: pieces are never pairs
    FORECAST_LINE_OVERLAP = "FORECAST_LINE_OVERLAP"  # 05.3 REV-0531: one forecast line per order (DEC-089)
    # --- state / conflict (409 STATE_TRANSITION_NOT_ALLOWED)
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"
    OPEN_VERSION_EXISTS = "OPEN_VERSION_EXISTS"  # 05.3: one DRAFT / SUBMITTED version of a program
    PROGRAM_VERSION_EMPTY = "PROGRAM_VERSION_EMPTY"  # submit needs at least one forecast line
    CONSUMPTION_PREVIEW_STALE = "CONSUMPTION_PREVIEW_STALE"  # DEC-089: apply = the previewed hash
    CALENDAR_REVISION_EMPTY = "CALENDAR_REVISION_EMPTY"  # submit needs a shift + week pattern / rotation
    CALENDAR_NOT_APPROVED = "CALENDAR_NOT_APPROVED"  # DEC-013 (a): apply only on APPROVED calendars
    SCENARIO_NOT_DRAFT = "SCENARIO_NOT_DRAFT"  # 05.3: runs / scope / transfers only on a DRAFT scenario
    SCENARIO_NOT_COMMITTABLE = "SCENARIO_NOT_COMMITTABLE"  # INV-05-03: WHAT_IF never becomes a schedule
    RUN_ALREADY_ACTIVE = "RUN_ALREADY_ACTIVE"  # INV-05-16: one active run per scenario
    RUN_NOT_FINISHED = "RUN_NOT_FINISHED"  # 05.3: decide / effects only on a SUCCEEDED run
    RUN_HAS_NO_PLAN = "RUN_HAS_NO_PLAN"  # 05.3: INFEASIBLE / UNKNOWN is never approved or applied
    RUN_NOT_APPROVED = "RUN_NOT_APPROVED"  # 05.3: apply needs an APPROVED run
    WARNINGS_NOT_ACKNOWLEDGED = "WARNINGS_NOT_ACKNOWLEDGED"  # approve: listed warnings acknowledged
    INPUT_SNAPSHOT_STALE = "INPUT_SNAPSHOT_STALE"  # INV-05-15: inputs changed since the run was queued
    FROZEN_OPERATION_MOVED = "FROZEN_OPERATION_MOVED"  # INV-05-04 / -17: frozen operations carried unchanged
    NO_COMMITTED_SCHEDULE = "NO_COMMITTED_SCHEDULE"  # 05.3: a repair starts from the COMMITTED version
    APPLY_SCOPE_INCOMPLETE = "APPLY_SCOPE_INCOMPLETE"  # 05.3 REV-0532: a scoped apply never drops commitments
    TRANSFER_EFFECT_NOT_COMPUTED = "TRANSFER_EFFECT_NOT_COMPUTED"  # DEC-091 (a) / INV-05-09
    TRANSFER_MEMBER_NOT_ON_DONOR_LINE = "TRANSFER_MEMBER_NOT_ON_DONOR_LINE"  # 05.3 (05.2 gap)
    TRANSFER_MACHINE_NOT_ON_DONOR_LINE = "TRANSFER_MACHINE_NOT_ON_DONOR_LINE"  # 05.3 (05.2 gap)
    TRANSFER_EMPTY = "TRANSFER_EMPTY"  # 05.3: a transfer moves at least one person or machine
    ESTIMATE_SCENARIO_NOT_UNVERIFIED = "ESTIMATE_SCENARIO_NOT_UNVERIFIED"  # INV-05-03
    FASTTRACK_ALREADY_OPEN = "FASTTRACK_ALREADY_OPEN"  # PLAN-04: one open request per serial
    FASTTRACK_SERIAL_NOT_IN_DEMAND = "FASTTRACK_SERIAL_NOT_IN_DEMAND"  # 05.3: serial of a released order line
    FASTTRACK_IMPACT_RUN_INVALID = "FASTTRACK_IMPACT_RUN_INVALID"  # 05.3: a SUCCEEDED WHAT_IF run with it
    MACHINE_IN_COMMITTED_SCHEDULE = (
        "MACHINE_IN_COMMITTED_SCHEDULE"  # 05.4: retire / slot cut vs. the schedule
    )
    PERIOD_OVERLAP = "PERIOD_OVERLAP"  # 05.4: overlapping absence / approved skill / active shift assignment
    # --- maker-checker (403 SELF_APPROVAL_FORBIDDEN)
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"
    DECIDER_IS_PROPOSER = "DECIDER_IS_PROPOSER"
    APPROVER_IS_SCENARIO_CREATOR = "APPROVER_IS_SCENARIO_CREATOR"  # INV-05-13
    # --- rule gate (409 RULE_NOT_APPROVED, decision_id per reason)
    FASTTRACK_RULE_NOT_APPROVED = "FASTTRACK_RULE_NOT_APPROVED"  # DEC-014 (a): cap / ageing / freeze values
    # --- idempotency (422 IDEMPOTENCY_KEY_REUSED)
    IDEMPOTENCY_PAYLOAD_MISMATCH = "IDEMPOTENCY_PAYLOAD_MISMATCH"


_V, _S, _SA, _R, _I = (
    ErrorCode.VALIDATION_FAILED,
    ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
    ErrorCode.SELF_APPROVAL_FORBIDDEN,
    ErrorCode.RULE_NOT_APPROVED,
    ErrorCode.IDEMPOTENCY_KEY_REUSED,
)
_BY_CODE: dict[ErrorCode, tuple[R5, ...]] = {
    _V: (
        R5.REQUIRED,
        R5.INVALID,
        R5.QUANTITY_FORMAT,
        R5.INTERVAL_INVALID,
        R5.HORIZON_TOO_LONG,
        R5.OUTSIDE_HORIZON,
        R5.TIME_LIMIT_OUT_OF_RANGE,
        R5.PERIOD_OUTSIDE_PROGRAM,
        R5.UNIT_MISMATCH,
        R5.FORECAST_LINE_OVERLAP,
    ),
    _S: (
        R5.STATE_NOT_ALLOWED,
        R5.OPEN_VERSION_EXISTS,
        R5.PROGRAM_VERSION_EMPTY,
        R5.CONSUMPTION_PREVIEW_STALE,
        R5.CALENDAR_REVISION_EMPTY,
        R5.CALENDAR_NOT_APPROVED,
        R5.SCENARIO_NOT_DRAFT,
        R5.SCENARIO_NOT_COMMITTABLE,
        R5.RUN_ALREADY_ACTIVE,
        R5.RUN_NOT_FINISHED,
        R5.RUN_HAS_NO_PLAN,
        R5.RUN_NOT_APPROVED,
        R5.WARNINGS_NOT_ACKNOWLEDGED,
        R5.INPUT_SNAPSHOT_STALE,
        R5.FROZEN_OPERATION_MOVED,
        R5.NO_COMMITTED_SCHEDULE,
        R5.APPLY_SCOPE_INCOMPLETE,
        R5.TRANSFER_EFFECT_NOT_COMPUTED,
        R5.TRANSFER_MEMBER_NOT_ON_DONOR_LINE,
        R5.TRANSFER_MACHINE_NOT_ON_DONOR_LINE,
        R5.TRANSFER_EMPTY,
        R5.ESTIMATE_SCENARIO_NOT_UNVERIFIED,
        R5.FASTTRACK_ALREADY_OPEN,
        R5.FASTTRACK_SERIAL_NOT_IN_DEMAND,
        R5.FASTTRACK_IMPACT_RUN_INVALID,
        R5.MACHINE_IN_COMMITTED_SCHEDULE,
        R5.PERIOD_OVERLAP,
    ),
    _SA: (R5.APPROVER_IS_MAKER, R5.DECIDER_IS_PROPOSER, R5.APPROVER_IS_SCENARIO_CREATOR),
    _R: (R5.FASTTRACK_RULE_NOT_APPROVED,),
    _I: (R5.IDEMPOTENCY_PAYLOAD_MISMATCH,),
}
REASON_CODE: Final[Mapping[R5, ErrorCode]] = MappingProxyType(
    {reason: code for code, reasons in _BY_CODE.items() for reason in reasons}
)
REASON_DECISION: Final[Mapping[R5, str]] = MappingProxyType({R5.FASTTRACK_RULE_NOT_APPROVED: "DEC-014"})


def error(
    reason: R5, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()
) -> AleekhanError:
    errors = (FieldError(field, reason.value), *extra)
    code = REASON_CODE[reason]
    if code == ErrorCode.VALIDATION_FAILED:
        return ValidationFailed(detail, errors=errors)
    if code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED:
        return StateTransitionNotAllowed(detail, errors=errors)
    if code == ErrorCode.SELF_APPROVAL_FORBIDDEN:
        return SelfApprovalForbidden(detail, errors=errors)
    if code == ErrorCode.IDEMPOTENCY_KEY_REUSED:
        return IdempotencyKeyReused(detail, errors=errors)
    exc = RuleNotApproved(REASON_DECISION[reason], detail)
    exc.errors = errors
    return exc


def refuse(reason: R5, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()) -> NoReturn:
    raise error(reason, field=field, detail=detail, extra=extra)


class Violation(StrEnum):
    """Diagnostics of a run (``planning_constraint_violation.code``); severity and owner module per code."""

    NO_APPROVED_STANDARD = "NO_APPROVED_STANDARD"  # TIME-01: no PUBLISHED standard / approved estimate
    OPC_NOT_RELEASED = "OPC_NOT_RELEASED"  # INV-05-18: no RELEASED package for the serial's style revision
    NO_ELIGIBLE_LINE = "NO_ELIGIBLE_LINE"  # no ACTIVE line makes the product type
    NO_CALENDAR = "NO_CALENDAR"  # the line has no calendar
    CALENDAR_NOT_APPROVED = "CALENDAR_NOT_APPROVED"  # DEC-013: committable runs use APPROVED calendars only
    CALENDAR_UNAPPROVED_USED = "CALENDAR_UNAPPROVED_USED"  # WHAT_IF on a DRAFT / SUBMITTED calendar (label)
    CALENDAR_SHORT_DAY_UNSPECIFIED = "CALENDAR_SHORT_DAY_UNSPECIFIED"  # SHORT_DAY semantics open -> excluded
    OPERATION_WITHOUT_RESOURCE = "OPERATION_WITHOUT_RESOURCE"  # a non-WAIT operation needs a person / machine
    SKILL_NOT_AVAILABLE = "SKILL_NOT_AVAILABLE"  # INV-05-10: nobody with an APPROVED TRAINED validity
    MACHINE_NOT_AVAILABLE = "MACHINE_NOT_AVAILABLE"  # no machine of the class on / shared with the line
    TOOL_CAPACITY_NOT_MODELLED = "TOOL_CAPACITY_NOT_MODELLED"  # INV-05-19: TOOL_PROMISE stays unverified
    CAPACITY_INSUFFICIENT = "CAPACITY_INSUFFICIENT"  # the serial did not fit in the horizon
    LATE_AGAINST_DUE_DATE = "LATE_AGAINST_DUE_DATE"  # planned end after the requested due date
    RULE_SET_TECHNICAL_DEFAULT = "RULE_SET_TECHNICAL_DEFAULT"  # DEC-088 (a): never a firm commitment
    PLANNING_ESTIMATE_USED = "PLANNING_ESTIMATE_USED"  # WHAT_IF_UNVERIFIED: estimate, not a standard
    FASTTRACK_RULE_NOT_APPROVED = "FASTTRACK_RULE_NOT_APPROVED"  # DEC-014 (a): FastTrack only in WHAT_IF
    FASTTRACK_SIMULATED = "FASTTRACK_SIMULATED"  # WHAT_IF: the serial was given FastTrack priority
    TIME_STANDARD_IS_ESTIMATE = "TIME_STANDARD_IS_ESTIMATE"  # DEC-011 item 7: «تخمین», never FIRM
    TIME_STANDARD_RESTUDY_REQUIRED = "TIME_STANDARD_RESTUDY_REQUIRED"  # DEC-011 item 8: flagged, never FIRM


VIOLATION_OWNER: Final[Mapping[Violation, str]] = MappingProxyType(
    {
        Violation.NO_APPROVED_STANDARD: "engineering",
        Violation.OPC_NOT_RELEASED: "engineering",
        Violation.NO_ELIGIBLE_LINE: "resources",
        Violation.NO_CALENDAR: "resources",
        Violation.CALENDAR_NOT_APPROVED: "resources",
        Violation.CALENDAR_UNAPPROVED_USED: "resources",
        Violation.CALENDAR_SHORT_DAY_UNSPECIFIED: "resources",
        Violation.OPERATION_WITHOUT_RESOURCE: "engineering",
        Violation.SKILL_NOT_AVAILABLE: "workforce",
        Violation.MACHINE_NOT_AVAILABLE: "maintenance",
        Violation.TOOL_CAPACITY_NOT_MODELLED: "toolroom",
        Violation.CAPACITY_INSUFFICIENT: "planning",
        Violation.LATE_AGAINST_DUE_DATE: "planning",
        Violation.RULE_SET_TECHNICAL_DEFAULT: "planning",
        Violation.PLANNING_ESTIMATE_USED: "planning",
        Violation.FASTTRACK_RULE_NOT_APPROVED: "planning",
        Violation.FASTTRACK_SIMULATED: "planning",
        Violation.TIME_STANDARD_IS_ESTIMATE: "engineering",
        Violation.TIME_STANDARD_RESTUDY_REQUIRED: "engineering",
    }
)
# Persian texts shown on pages 31 / 32 (generic: no name, no number of a source)
VIOLATION_FA: Final[Mapping[Violation, str]] = MappingProxyType(
    {
        Violation.NO_APPROVED_STANDARD: "زمان استاندارد منتشرشده برای این عملیات وجود ندارد",
        Violation.OPC_NOT_RELEASED: "بسته فنی آزادشده برای این سریال وجود ندارد",
        Violation.NO_ELIGIBLE_LINE: "هیچ خط فعالی این نوع محصول را نمی‌سازد",
        Violation.NO_CALENDAR: "خط تقویم کاری ندارد",
        Violation.CALENDAR_NOT_APPROVED: "تقویم کاری تأییدشده برای این بازه وجود ندارد",
        Violation.CALENDAR_UNAPPROVED_USED: "تقویم تأییدنشده فقط در سناریوی فرضی به کار رفت",
        Violation.CALENDAR_SHORT_DAY_UNSPECIFIED: "قاعده روز کوتاه مشخص نیست؛ آن شیفت ظرفیت ندارد",
        Violation.OPERATION_WITHOUT_RESOURCE: "عملیات بدون نفر یا ماشین قابل زمان‌بندی نیست",
        Violation.SKILL_NOT_AVAILABLE: "نفری با مهارت تأییدشده در دسترس نیست",
        Violation.MACHINE_NOT_AVAILABLE: "ماشین مناسب در دسترس نیست",
        Violation.TOOL_CAPACITY_NOT_MODELLED: "ظرفیت ابزار در این فاز بررسی نمی‌شود",
        Violation.CAPACITY_INSUFFICIENT: "این سریال در افق برنامه جا نشد",
        Violation.LATE_AGAINST_DUE_DATE: "پایان برنامه‌ریزی‌شده بعد از تاریخ درخواستی است",
        Violation.RULE_SET_TECHNICAL_DEFAULT: "مجموعه قواعد حل‌کننده پیش‌فرض فنی است؛ تعهد قطعی ساخته نمی‌شود",
        Violation.PLANNING_ESTIMATE_USED: "برآورد برنامه‌ریزی به جای استاندارد به کار رفت",
        Violation.FASTTRACK_RULE_NOT_APPROVED: "مسیر سریع فقط در سناریوی فرضی اثر دارد",
        Violation.FASTTRACK_SIMULATED: "مسیر سریع در این سناریوی فرضی شبیه‌سازی شد",
        Violation.TIME_STANDARD_IS_ESTIMATE: "زمان این عملیات «تخمین» است؛ تعهد تحویل قطعی ساخته نمی‌شود",
        Violation.TIME_STANDARD_RESTUDY_REQUIRED: (
            "زمان این عملیات باید دوباره مطالعه شود؛ تعهد قطعی ساخته نمی‌شود"
        ),
    }
)
