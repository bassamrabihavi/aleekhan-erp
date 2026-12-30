"""Stable refusal reasons of the PHASE_04 engine (04.3): material master, BOM, OPC, time study, release guard
and production sheet.

Same style as PHASE_03 (``engineering/refusals.py``): the top-level ``code`` is one of the stable catalogue
codes of ``engine/errors.py`` (no new top-level code, the OpenAPI ``ErrorCode`` enum is unchanged); the
precise reason is the machine code in ``errors[].code``. Every reason is bound to exactly one top-level code
and every ``RULE_NOT_APPROVED`` reason to exactly one decision id (golden:
``tests/golden/phase04_refusals.golden.json``). The names follow the planned list of the contract
(openapi-draft 0.11.0 ``x-aleekhan-conventions.planned_phase04 .refusal_reasons``); reasons added by 04.3 are
marked ``# 04.3``. A few generic reasons of PHASE_03 (REQUIRED, INVALID, STATE_NOT_ALLOWED, APPROVER_IS_MAKER,
IDEMPOTENCY_PAYLOAD_MISMATCH) are repeated here with the same code so the PHASE_04 modules use one enum.

``detail`` texts are generic: never a material name, a code, a person or a number of a source.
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


class R4(StrEnum):
    # --- input (400 VALIDATION_FAILED)
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    QUANTITY_FORMAT = "QUANTITY_FORMAT"  # 04.3: decimal as text, >= 0 (or > 0), bounded scale
    BOM_TREE_INVALID = "BOM_TREE_INVALID"
    UOM_GROUP_MISMATCH = "UOM_GROUP_MISMATCH"
    OPC_EDGE_OUTSIDE_REVISION = "OPC_EDGE_OUTSIDE_REVISION"
    OBSERVATION_INVALID_INTERVAL = "OBSERVATION_INVALID_INTERVAL"
    OBSERVATION_QUANTITY_INCONSISTENT = "OBSERVATION_QUANTITY_INCONSISTENT"
    OBSERVATION_IDENTITY_FORBIDDEN = "OBSERVATION_IDENTITY_FORBIDDEN"  # 04.3, DEC-080: no operator identity
    WAIT_HAS_PERSONS = "WAIT_HAS_PERSONS"  # 04.3: a WAIT operation needs no person (13_20 QA l.16)
    RATING_NOT_ALLOWED = "RATING_NOT_ALLOWED"  # DEC-011 item 3: times are unrated (no rating factor)
    MATERIAL_CHANGE_NEEDS_NO_RESTUDY = (
        "MATERIAL_CHANGE_NEEDS_NO_RESTUDY"  # DEC-011 item 8: a material change alone is no re-study cause
    )
    # --- state / conflict (409 STATE_TRANSITION_NOT_ALLOWED)
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"
    BOM_MATERIAL_CODE_NAME_CONFLICT = "BOM_MATERIAL_CODE_NAME_CONFLICT"
    BOM_LINE_UNRESOLVED = "BOM_LINE_UNRESOLVED"
    BOM_QUANTITY_UNKNOWN = "BOM_QUANTITY_UNKNOWN"
    WASTE_SOURCE_UNKNOWN = "WASTE_SOURCE_UNKNOWN"
    WASTE_VALUE_NOT_APPROVED = "WASTE_VALUE_NOT_APPROVED"  # 04.3: RULE value != its approved rule revision
    BOM_EMPTY = "BOM_EMPTY"  # 04.3: no line at all
    PART_DIE_NOT_USABLE = "PART_DIE_NOT_USABLE"  # a PART names a die revision that is not APPROVED
    UOM_CONVERSION_NOT_APPROVED = "UOM_CONVERSION_NOT_APPROVED"
    REVISION_IMMUTABLE = "REVISION_IMMUTABLE"
    OPEN_REVISION_EXISTS = "OPEN_REVISION_EXISTS"  # 04.3: one DRAFT / SUBMITTED revision per style revision
    MATERIAL_NOT_LIVE = "MATERIAL_NOT_LIVE"  # 04.3: DISPUTED / RETIRED material
    ALIAS_TAKEN = "ALIAS_TAKEN"  # 04.3: the folded text already means another material
    OPC_DEPENDENCY_CYCLE = "OPC_DEPENDENCY_CYCLE"
    OPC_EMPTY = "OPC_EMPTY"  # 04.3
    SHOE_ROUTE_NOT_CONFIRMED = "SHOE_ROUTE_NOT_CONFIRMED"
    STUDY_NOT_COLLECTING = "STUDY_NOT_COLLECTING"
    STUDY_NOT_CLOSED = "STUDY_NOT_CLOSED"
    STUDY_CLOSED = "STUDY_CLOSED"  # 04.3 (REV-0422): no exclusion request / decision after the study closed
    STUDY_HAS_NO_SAMPLE = "STUDY_HAS_NO_SAMPLE"  # 04.3: no included observation to draft a standard from
    OBSERVATION_IMMUTABLE = "OBSERVATION_IMMUTABLE"
    NO_APPROVED_STANDARD = "NO_APPROVED_STANDARD"
    STANDARD_SAMPLE_STALE = "STANDARD_SAMPLE_STALE"  # 04.3 (REV-0422): included set changed after the draft
    SAMPLE_RULE_NOT_MET = "SAMPLE_RULE_NOT_MET"  # DEC-011 item 1: < 3 measurements or < 3 operators
    ESTIMATE_CANNOT_REPLACE_MEASURED = (
        "ESTIMATE_CANNOT_REPLACE_MEASURED"  # DEC-011 item 7: an estimate never supersedes a measured standard
    )
    TIME_POLICY_NOT_APPROVED = "TIME_POLICY_NOT_APPROVED"  # 04.3: standard approval needs an APPROVED policy
    OPC_NOT_APPROVED = "OPC_NOT_APPROVED"  # 04.3: publication needs the operation's OPC revision APPROVED
    RELEASE_HAS_PROBLEMS = "RELEASE_HAS_PROBLEMS"  # 04.3: the N-2 checks found problems (listed)
    PACKAGE_NOT_RELEASED = "PACKAGE_NOT_RELEASED"
    OUTPUT_UNIT_MISMATCH = "OUTPUT_UNIT_MISMATCH"  # 04.3, DEC-058: pieces are never pairs
    # --- maker-checker (403 SELF_APPROVAL_FORBIDDEN)
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"
    PUBLISHER_IS_APPROVER = "PUBLISHER_IS_APPROVER"
    DECIDER_IS_PROPOSER = "DECIDER_IS_PROPOSER"
    DECIDER_IS_OBSERVER = "DECIDER_IS_OBSERVER"
    # --- object scope (403 ACCESS_DENIED)
    OBSERVER_NOT_OF_STUDY = "OBSERVER_NOT_OF_STUDY"
    # --- rule gate (409 RULE_NOT_APPROVED, decision_id per reason)
    TEMPLATE_APPROVAL_CLOSED = "TEMPLATE_APPROVAL_CLOSED"  # 04.3: DEC-010 (a) approves no template
    TIME_METHOD_NOT_APPROVED = "TIME_METHOD_NOT_APPROVED"  # DEC-011: method differs from the signed sheet
    WASTE_RULE_NOT_APPROVED = "WASTE_RULE_NOT_APPROVED"  # DEC-031 (a): no waste-rule library yet
    BOM_IMPORT_MAPPING_NOT_APPROVED = "BOM_IMPORT_MAPPING_NOT_APPROVED"  # DEC-031: column map not confirmed
    RECONCILIATION_RULE_NOT_DECIDED = (
        "RECONCILIATION_RULE_NOT_DECIDED"  # DEC-077 (a) APPROVED: outside release until golden samples exist
    )
    # --- idempotency (422 IDEMPOTENCY_KEY_REUSED)
    IDEMPOTENCY_PAYLOAD_MISMATCH = "IDEMPOTENCY_PAYLOAD_MISMATCH"


_V, _S, _SA, _AD, _R, _I = (
    ErrorCode.VALIDATION_FAILED,
    ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
    ErrorCode.SELF_APPROVAL_FORBIDDEN,
    ErrorCode.ACCESS_DENIED,
    ErrorCode.RULE_NOT_APPROVED,
    ErrorCode.IDEMPOTENCY_KEY_REUSED,
)
_BY_CODE: dict[ErrorCode, tuple[R4, ...]] = {
    _V: (
        R4.REQUIRED,
        R4.INVALID,
        R4.QUANTITY_FORMAT,
        R4.BOM_TREE_INVALID,
        R4.UOM_GROUP_MISMATCH,
        R4.OPC_EDGE_OUTSIDE_REVISION,
        R4.OBSERVATION_INVALID_INTERVAL,
        R4.OBSERVATION_QUANTITY_INCONSISTENT,
        R4.OBSERVATION_IDENTITY_FORBIDDEN,
        R4.WAIT_HAS_PERSONS,
        R4.RATING_NOT_ALLOWED,
        R4.MATERIAL_CHANGE_NEEDS_NO_RESTUDY,
    ),
    _S: (
        R4.STATE_NOT_ALLOWED,
        R4.BOM_MATERIAL_CODE_NAME_CONFLICT,
        R4.BOM_LINE_UNRESOLVED,
        R4.BOM_QUANTITY_UNKNOWN,
        R4.WASTE_SOURCE_UNKNOWN,
        R4.WASTE_VALUE_NOT_APPROVED,
        R4.BOM_EMPTY,
        R4.PART_DIE_NOT_USABLE,
        R4.UOM_CONVERSION_NOT_APPROVED,
        R4.REVISION_IMMUTABLE,
        R4.OPEN_REVISION_EXISTS,
        R4.MATERIAL_NOT_LIVE,
        R4.ALIAS_TAKEN,
        R4.OPC_DEPENDENCY_CYCLE,
        R4.OPC_EMPTY,
        R4.SHOE_ROUTE_NOT_CONFIRMED,
        R4.STUDY_NOT_COLLECTING,
        R4.STUDY_NOT_CLOSED,
        R4.STUDY_CLOSED,
        R4.STUDY_HAS_NO_SAMPLE,
        R4.OBSERVATION_IMMUTABLE,
        R4.NO_APPROVED_STANDARD,
        R4.STANDARD_SAMPLE_STALE,
        R4.SAMPLE_RULE_NOT_MET,
        R4.ESTIMATE_CANNOT_REPLACE_MEASURED,
        R4.TIME_POLICY_NOT_APPROVED,
        R4.OPC_NOT_APPROVED,
        R4.RELEASE_HAS_PROBLEMS,
        R4.PACKAGE_NOT_RELEASED,
        R4.OUTPUT_UNIT_MISMATCH,
    ),
    _SA: (
        R4.APPROVER_IS_MAKER,
        R4.PUBLISHER_IS_APPROVER,
        R4.DECIDER_IS_PROPOSER,
        R4.DECIDER_IS_OBSERVER,
    ),
    _AD: (R4.OBSERVER_NOT_OF_STUDY,),
    _R: (
        R4.TEMPLATE_APPROVAL_CLOSED,
        R4.TIME_METHOD_NOT_APPROVED,
        R4.WASTE_RULE_NOT_APPROVED,
        R4.BOM_IMPORT_MAPPING_NOT_APPROVED,
        R4.RECONCILIATION_RULE_NOT_DECIDED,
    ),
    _I: (R4.IDEMPOTENCY_PAYLOAD_MISMATCH,),
}
REASON_CODE: Final[Mapping[R4, ErrorCode]] = MappingProxyType(
    {reason: code for code, reasons in _BY_CODE.items() for reason in reasons}
)
REASON_DECISION: Final[Mapping[R4, str]] = MappingProxyType(
    {
        R4.TEMPLATE_APPROVAL_CLOSED: "DEC-010",
        R4.TIME_METHOD_NOT_APPROVED: "DEC-011",
        R4.WASTE_RULE_NOT_APPROVED: "DEC-031",
        R4.BOM_IMPORT_MAPPING_NOT_APPROVED: "DEC-031",
        R4.RECONCILIATION_RULE_NOT_DECIDED: "DEC-077",
    }
)


def error(
    reason: R4, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()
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


def refuse(reason: R4, *, field: str = "", detail: str = "", extra: tuple[FieldError, ...] = ()) -> NoReturn:
    raise error(reason, field=field, detail=detail, extra=extra)
