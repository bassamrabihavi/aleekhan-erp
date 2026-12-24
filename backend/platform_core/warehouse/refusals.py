"""Stable refusal reasons of the PHASE_06 engine (06.3): stock ledger postings, counts, quality holds,
separations / reservations / issues, GAP cases, the Rahkaran snapshot import and accounting, reconciliation
and the net requirement.

Same style as PHASE_05 (``planning/refusals.py``): the top-level ``code`` is one of the stable catalogue codes
of ``engine/errors.py`` (no new top-level code, the OpenAPI ``ErrorCode`` enum is unchanged); the precise
reason is the machine code in ``errors[].code``. Every reason is bound to exactly one top-level code
(golden ``tests/golden/phase06_refusals.golden.json``). The 30 reasons of
``x-aleekhan-conventions.planned_phase06.refusal_reasons`` (openapi 0.16.0-draft) keep their name and code;
reasons added by 06.3 are marked ``# 06.3`` (additive).

Rule gates (409 ``RULE_NOT_APPROVED``): every reason of :data:`GATE_REASON` names exactly one decision; the
switch that opens a gate is the reviewed approved-rule registry of ``engine/rules.py`` (one line per
decision, no engine change) - see ``warehouse/gates.py``.

``detail`` texts are generic: never a person, a customer, a lot / item code or a number of a source.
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
    IdempotencyKeyReused,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)


class R6(StrEnum):
    # --- input (400 VALIDATION_FAILED)
    REQUIRED = "REQUIRED"  # 06.3
    INVALID = "INVALID"  # 06.3
    QUANTITY_FORMAT = "QUANTITY_FORMAT"  # 06.3: decimal text, > 0, at most 18 + 6 digits (never a float)
    UOM_MISMATCH = "UOM_MISMATCH"
    HEADER_NOT_MAPPED = "HEADER_NOT_MAPPED"
    SHEET_NOT_FOUND = "SHEET_NOT_FOUND"  # 06.3: the approved profile's sheet is not in the workbook
    WORKBOOK_UNREADABLE = "WORKBOOK_UNREADABLE"  # 06.3: not an .xlsx (zip) workbook / unreadable
    MAPPING_INVALID = "MAPPING_INVALID"  # 06.3: a profile revision maps a target twice / unknown target
    # --- state / conflict (409 STATE_TRANSITION_NOT_ALLOWED)
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"  # 06.3
    INSUFFICIENT_AVAILABLE_STOCK = "INSUFFICIENT_AVAILABLE_STOCK"
    NEGATIVE_STOCK_REFUSED = "NEGATIVE_STOCK_REFUSED"
    RESERVED_STOCK_NOT_FREE = "RESERVED_STOCK_NOT_FREE"  # 06.3 (DB rule name of 0052)
    LOT_IN_QUARANTINE = "LOT_IN_QUARANTINE"
    LOT_ON_QUALITY_HOLD = "LOT_ON_QUALITY_HOLD"
    LOT_REJECTED = "LOT_REJECTED"
    LOT_GRADE_INELIGIBLE = "LOT_GRADE_INELIGIBLE"
    LOT_OWNER_INELIGIBLE = "LOT_OWNER_INELIGIBLE"
    LOT_EXPIRED = "LOT_EXPIRED"
    LOT_MATERIAL_MISMATCH = "LOT_MATERIAL_MISMATCH"  # 06.3: the lot is not of the line's material
    RESERVATION_EXCEEDS_REQUIREMENT = "RESERVATION_EXCEEDS_REQUIREMENT"
    RESERVATION_SUSPENDED = "RESERVATION_SUSPENDED"  # 06.3: a hold suspended it (INV-06-05)
    ISSUE_EXCEEDS_RESERVATION = "ISSUE_EXCEEDS_RESERVATION"
    UOM_CONVERSION_MISSING = "UOM_CONVERSION_MISSING"
    PACKAGE_NOT_RELEASED = "PACKAGE_NOT_RELEASED"
    BOM_INCOMPLETE = "BOM_INCOMPLETE"  # 06.3: a line of the released BOM has no quantity / material
    SERIAL_NOT_IN_DEMAND = "SERIAL_NOT_IN_DEMAND"  # 06.3: the serial has no released / confirmed order line
    SEPARATION_ALREADY_OPEN = "SEPARATION_ALREADY_OPEN"
    GAP_UNCONFIRMED_RECEIPT = "GAP_UNCONFIRMED_RECEIPT"
    GAP_ALREADY_CLOSED = "GAP_ALREADY_CLOSED"
    GAP_ALLOCATION_EXCEEDS = "GAP_ALLOCATION_EXCEEDS"  # 06.3: > open quantity or > the receipt entry
    RECEIPT_ALLOCATED_TO_GAP = "RECEIPT_ALLOCATED_TO_GAP"  # 06.3 (REV-0611 DB rule name)
    ENTRY_ALREADY_REVERSED = "ENTRY_ALREADY_REVERSED"  # 06.3
    SNAPSHOT_ALREADY_ACCOUNTED = "SNAPSHOT_ALREADY_ACCOUNTED"
    SNAPSHOT_OLDER_THAN_CURRENT = "SNAPSHOT_OLDER_THAN_CURRENT"
    SNAPSHOT_AS_OF_MISSING = "SNAPSHOT_AS_OF_MISSING"
    SNAPSHOT_CONTROL_TOTALS_FAILED = "SNAPSHOT_CONTROL_TOTALS_FAILED"
    BATCH_NOT_VALIDATED = "BATCH_NOT_VALIDATED"  # 06.3: a snapshot needs a VALIDATED Rahkaran batch
    PROFILE_NOT_APPROVED = "PROFILE_NOT_APPROVED"  # 06.3: import only against an APPROVED revision
    OPENING_BALANCE_EXISTS = "OPENING_BALANCE_EXISTS"
    COUNT_NOT_SUBMITTED = "COUNT_NOT_SUBMITTED"
    COUNT_EMPTY = "COUNT_EMPTY"  # 06.3: submit needs at least one line
    COUNT_STALE = "COUNT_STALE"  # 06.3: stock changed between submit and approval (count again)
    RETURN_EXCEEDS_ISSUE = "RETURN_EXCEEDS_ISSUE"  # 06.3: more back than was issued to the serial
    GAP_EXCEEDS_SHORTAGE = "GAP_EXCEEDS_SHORTAGE"  # 06.3: a line's GAPs never exceed its uncovered rest
    LOCATION_NOT_EMPTY = "LOCATION_NOT_EMPTY"
    LOCATION_NOT_ACTIVE = "LOCATION_NOT_ACTIVE"  # 06.3
    FINDINGS_STILL_OPEN = "FINDINGS_STILL_OPEN"
    LOT_INSPECTION_REQUIRED = "LOT_INSPECTION_REQUIRED"  # 08.3c: DEC-151, recorded inspection before release
    # --- maker-checker (403 SELF_APPROVAL_FORBIDDEN)
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"
    SIGNER_IS_CREATOR = "SIGNER_IS_CREATOR"
    COUNT_APPROVER_IS_COUNTER = "COUNT_APPROVER_IS_COUNTER"
    # --- separation of duty by permission (403 ACCESS_DENIED)
    QA_RELEASE_NOT_BY_WAREHOUSE = "QA_RELEASE_NOT_BY_WAREHOUSE"
    RECEIPT_NOT_BY_SUPPLY = "RECEIPT_NOT_BY_SUPPLY"
    # --- rule gates (409 RULE_NOT_APPROVED; one decision per reason)  # 06.3
    STOCK_RULE_NOT_APPROVED = "STOCK_RULE_NOT_APPROVED"  # DEC-015 meaning of free / reserved / negative
    SNAPSHOT_RULE_NOT_APPROVED = "SNAPSHOT_RULE_NOT_APPROVED"  # DEC-016 snapshot validity / re-import
    UOM_RULE_NOT_APPROVED = "UOM_RULE_NOT_APPROVED"  # DEC-017 unit conversion table
    OPENING_RULE_NOT_APPROVED = "OPENING_RULE_NOT_APPROVED"  # DEC-095 (N6-2) opening method
    GRADE_RULE_NOT_APPROVED = "GRADE_RULE_NOT_APPROVED"  # DEC-096 (N6-3) grade / owner eligibility
    REQUIREMENT_RULE_NOT_APPROVED = "REQUIREMENT_RULE_NOT_APPROVED"  # DEC-106 (N6-13) net requirement
    RESERVATION_RULE_NOT_APPROVED = "RESERVATION_RULE_NOT_APPROVED"  # 06.3 R1: DEC-097 (N6-4) reserving
    GAP_RULE_NOT_APPROVED = "GAP_RULE_NOT_APPROVED"  # 06.3 R1: DEC-098 (N6-5) closing / cancelling a GAP
    RAW_CELL_RULE_NOT_APPROVED = "RAW_CELL_RULE_NOT_APPROVED"  # 06.3 R1: DEC-101 (N6-8) showing raw cells
    # --- idempotency (422 IDEMPOTENCY_KEY_REUSED)
    IDEMPOTENCY_PAYLOAD_MISMATCH = "IDEMPOTENCY_PAYLOAD_MISMATCH"  # 06.3


_V, _S, _SA, _AD, _R, _I = (
    ErrorCode.VALIDATION_FAILED,
    ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
    ErrorCode.SELF_APPROVAL_FORBIDDEN,
    ErrorCode.ACCESS_DENIED,
    ErrorCode.RULE_NOT_APPROVED,
    ErrorCode.IDEMPOTENCY_KEY_REUSED,
)
_BY_CODE: dict[ErrorCode, tuple[R6, ...]] = {
    _V: (
        R6.REQUIRED,
        R6.INVALID,
        R6.QUANTITY_FORMAT,
        R6.UOM_MISMATCH,
        R6.HEADER_NOT_MAPPED,
        R6.SHEET_NOT_FOUND,
        R6.WORKBOOK_UNREADABLE,
        R6.MAPPING_INVALID,
    ),
    _S: (
        R6.STATE_NOT_ALLOWED,
        R6.INSUFFICIENT_AVAILABLE_STOCK,
        R6.NEGATIVE_STOCK_REFUSED,
        R6.RESERVED_STOCK_NOT_FREE,
        R6.LOT_IN_QUARANTINE,
        R6.LOT_ON_QUALITY_HOLD,
        R6.LOT_REJECTED,
        R6.LOT_GRADE_INELIGIBLE,
        R6.LOT_OWNER_INELIGIBLE,
        R6.LOT_EXPIRED,
        R6.LOT_MATERIAL_MISMATCH,
        R6.RESERVATION_EXCEEDS_REQUIREMENT,
        R6.RESERVATION_SUSPENDED,
        R6.ISSUE_EXCEEDS_RESERVATION,
        R6.UOM_CONVERSION_MISSING,
        R6.PACKAGE_NOT_RELEASED,
        R6.BOM_INCOMPLETE,
        R6.SERIAL_NOT_IN_DEMAND,
        R6.SEPARATION_ALREADY_OPEN,
        R6.GAP_UNCONFIRMED_RECEIPT,
        R6.GAP_ALREADY_CLOSED,
        R6.GAP_ALLOCATION_EXCEEDS,
        R6.RECEIPT_ALLOCATED_TO_GAP,
        R6.ENTRY_ALREADY_REVERSED,
        R6.SNAPSHOT_ALREADY_ACCOUNTED,
        R6.SNAPSHOT_OLDER_THAN_CURRENT,
        R6.SNAPSHOT_AS_OF_MISSING,
        R6.SNAPSHOT_CONTROL_TOTALS_FAILED,
        R6.BATCH_NOT_VALIDATED,
        R6.PROFILE_NOT_APPROVED,
        R6.OPENING_BALANCE_EXISTS,
        R6.COUNT_NOT_SUBMITTED,
        R6.COUNT_EMPTY,
        R6.COUNT_STALE,
        R6.RETURN_EXCEEDS_ISSUE,
        R6.GAP_EXCEEDS_SHORTAGE,
        R6.LOCATION_NOT_EMPTY,
        R6.LOCATION_NOT_ACTIVE,
        R6.FINDINGS_STILL_OPEN,
        R6.LOT_INSPECTION_REQUIRED,
    ),
    _SA: (R6.APPROVER_IS_MAKER, R6.SIGNER_IS_CREATOR, R6.COUNT_APPROVER_IS_COUNTER),
    _AD: (R6.QA_RELEASE_NOT_BY_WAREHOUSE, R6.RECEIPT_NOT_BY_SUPPLY),
    _R: (
        R6.STOCK_RULE_NOT_APPROVED,
        R6.SNAPSHOT_RULE_NOT_APPROVED,
        R6.UOM_RULE_NOT_APPROVED,
        R6.OPENING_RULE_NOT_APPROVED,
        R6.GRADE_RULE_NOT_APPROVED,
        R6.REQUIREMENT_RULE_NOT_APPROVED,
        R6.RESERVATION_RULE_NOT_APPROVED,
        R6.GAP_RULE_NOT_APPROVED,
        R6.RAW_CELL_RULE_NOT_APPROVED,
    ),
    _I: (R6.IDEMPOTENCY_PAYLOAD_MISMATCH,),
}
REASON_CODE: Final[Mapping[R6, ErrorCode]] = MappingProxyType(
    {reason: code for code, reasons in _BY_CODE.items() for reason in reasons}
)
# rule-gate reason -> its decision (every P0 decision of the DEC-094 packet that blocks an engine operation)
GATE_REASON: Final[Mapping[str, R6]] = MappingProxyType(
    {
        "DEC-015": R6.STOCK_RULE_NOT_APPROVED,
        "DEC-016": R6.SNAPSHOT_RULE_NOT_APPROVED,
        "DEC-017": R6.UOM_RULE_NOT_APPROVED,
        "DEC-095": R6.OPENING_RULE_NOT_APPROVED,
        "DEC-096": R6.GRADE_RULE_NOT_APPROVED,
        "DEC-097": R6.RESERVATION_RULE_NOT_APPROVED,
        "DEC-098": R6.GAP_RULE_NOT_APPROVED,
        "DEC-101": R6.RAW_CELL_RULE_NOT_APPROVED,
        "DEC-106": R6.REQUIREMENT_RULE_NOT_APPROVED,
    }
)
REASON_DECISION: Final[Mapping[R6, str]] = MappingProxyType({r: d for d, r in GATE_REASON.items()})
# the contract's refusal reasons (openapi planned_phase06.refusal_reasons) - pinned by the golden test
CONTRACT_REASONS: Final = frozenset(
    {
        "INSUFFICIENT_AVAILABLE_STOCK",
        "NEGATIVE_STOCK_REFUSED",
        "LOT_IN_QUARANTINE",
        "LOT_ON_QUALITY_HOLD",
        "LOT_REJECTED",
        "LOT_GRADE_INELIGIBLE",
        "LOT_OWNER_INELIGIBLE",
        "LOT_EXPIRED",
        "RESERVATION_EXCEEDS_REQUIREMENT",
        "ISSUE_EXCEEDS_RESERVATION",
        "UOM_CONVERSION_MISSING",
        "UOM_MISMATCH",
        "PACKAGE_NOT_RELEASED",
        "SEPARATION_ALREADY_OPEN",
        "GAP_UNCONFIRMED_RECEIPT",
        "GAP_ALREADY_CLOSED",
        "SNAPSHOT_ALREADY_ACCOUNTED",
        "SNAPSHOT_OLDER_THAN_CURRENT",
        "SNAPSHOT_AS_OF_MISSING",
        "SNAPSHOT_CONTROL_TOTALS_FAILED",
        "OPENING_BALANCE_EXISTS",
        "COUNT_NOT_SUBMITTED",
        "LOCATION_NOT_EMPTY",
        "FINDINGS_STILL_OPEN",
        "HEADER_NOT_MAPPED",
        "APPROVER_IS_MAKER",
        "SIGNER_IS_CREATOR",
        "COUNT_APPROVER_IS_COUNTER",
        "QA_RELEASE_NOT_BY_WAREHOUSE",
        "RECEIPT_NOT_BY_SUPPLY",
    }
)


def error(
    reason: R6, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()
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
    exc = RuleNotApproved(REASON_DECISION[reason], detail)
    exc.errors = errors
    return exc


def refuse(reason: R6, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()) -> NoReturn:
    raise error(reason, field=field, detail=detail, extra=extra)
