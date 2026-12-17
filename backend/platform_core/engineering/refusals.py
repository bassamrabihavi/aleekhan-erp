"""Stable refusal reasons of the PHASE_03 engine (03.3): engineering, supply and toolroom use cases.

Same style as PHASE_02 (``product_identity/refusals.py``, docs/engine/ERROR_CODES.md "PHASE_03 refusal
reasons"):
the top-level ``code`` is one of the stable catalogue codes of ``engine/errors.py`` (no new top-level code,
the
OpenAPI ``ErrorCode`` enum is unchanged); the precise reason is the machine code in ``errors[].code``. Every
reason
is bound to exactly one top-level code, and every ``RULE_NOT_APPROVED`` reason to exactly one decision id
(golden: ``tests/golden/phase03_refusals.golden.json``). Clients branch on ``code`` first, then on
``errors[].code``; Persian texts may change, the codes may not.

``detail`` texts are generic: never a die code, a prefix / type segment, a cliche code, a brand, a file name
or a
person.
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

# «در دست ساخت — فاز ۴»: the release lock text of DEC-063 (shown next to the release action)
PHASE_04_LOCK_FA: Final = "در دست ساخت — فاز ۴"


class Reason(StrEnum):
    # --- input (400 VALIDATION_FAILED)
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    QUANTITY_NOT_POSITIVE = "QUANTITY_NOT_POSITIVE"
    QUARANTINED_EXCEEDS_RECEIVED = "QUARANTINED_EXCEEDS_RECEIVED"
    PHYSICAL_TAGS_MISMATCH = "PHYSICAL_TAGS_MISMATCH"  # tags given, but not one per received copy / duplicate
    DIMENSION_FORMAT = "DIMENSION_FORMAT"  # not a positive decimal with at most 3 decimals
    CLICHE_CODE_FORMAT = "CLICHE_CODE_FORMAT"  # letters / digits / hyphen, 1..32 characters
    DIE_CODE_FORMAT = "DIE_CODE_FORMAT"  # not 14 ASCII digits as text
    SEGMENT_FORMAT = "SEGMENT_FORMAT"  # prefix (4) / type (2) segment not ASCII digits as text
    RULE_VERSION_UNKNOWN = "RULE_VERSION_UNKNOWN"  # extraction rule this engine does not implement
    PURPOSE_NOT_APPROVABLE = "PURPOSE_NOT_APPROVABLE"  # DEC-029: CURRENT_APPROVED only for 4 purposes
    DXF_PURPOSE_MISMATCH = "DXF_PURPOSE_MISMATCH"  # a revision references a DXF of another purpose
    DOCUMENT_NOT_DXF = "DOCUMENT_NOT_DXF"  # the document revision is not of the DXF upload type
    SERIAL_REQUIRED = "SERIAL_REQUIRED"  # ISSUE without a serial
    MOVEMENT_KIND_INVALID = "MOVEMENT_KIND_INVALID"
    CONDITION_INVALID = "CONDITION_INVALID"
    LOCATION_REQUIRED = "LOCATION_REQUIRED"
    LOCATION_NOT_ALLOWED = "LOCATION_NOT_ALLOWED"  # MISSING / SCRAPPED have no place
    DUPLICATE_ITEM = "DUPLICATE_ITEM"
    ITEM_KIND_INVALID = "ITEM_KIND_INVALID"
    # --- state / conflict (409 STATE_TRANSITION_NOT_ALLOWED)
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"  # generic: the record is not in a state that allows it
    DOCUMENT_NOT_CLEAN = "DOCUMENT_NOT_CLEAN"  # SEC-03: only a CLEAN document revision is registered
    STYLE_REVISION_REQUIRED = "STYLE_REVISION_REQUIRED"  # DEC-029: current per (style revision, purpose)
    ARTIFACT_NOT_CURRENT = "ARTIFACT_NOT_CURRENT"  # a pattern item must be the CURRENT_APPROVED file
    DIE_NOT_LINKED = "DIE_NOT_LINKED"  # candidate without a die (triage first)
    DIE_NOT_USABLE = "DIE_NOT_USABLE"  # RETIRED / DISPUTED die
    DIE_PRODUCT_REQUIRED = "DIE_PRODUCT_REQUIRED"  # a die code needs the die's product (DEC-008)
    DIE_MATERIAL_REQUIRED = "DIE_MATERIAL_REQUIRED"  # a die code needs wood / metal (DEC-008)
    TRACKER_ENTRY_ALREADY_LINKED = "TRACKER_ENTRY_ALREADY_LINKED"  # one CONFIRMED link per tracker row
    LINK_EXISTS = "LINK_EXISTS"  # a live link of the same row and die exists
    DIE_CODE_ALREADY_ISSUED = "DIE_CODE_ALREADY_ISSUED"  # the die has a live (RESERVED / CONFIRMED) code
    DIE_CODE_OF_OTHER_DIE = "DIE_CODE_OF_OTHER_DIE"  # the reuse key's code belongs to another die
    DIE_CODE_IN_REGISTRY = "DIE_CODE_IN_REGISTRY"  # the proposed code exists (legacy / gap): a person decides
    DIE_CODE_SEQUENCE_EXHAUSTED = "DIE_CODE_SEQUENCE_EXHAUSTED"  # sequence would exceed 99
    # DEC-008 amendment 2026-12-08 (REV-0335): explicit re-issue of a cancelled reservation
    DIE_CODE_NOT_CANCELLED = "DIE_CODE_NOT_CANCELLED"  # only a CANCELLED engine-issued code is re-issued
    DIE_CODE_ALREADY_REISSUED = "DIE_CODE_ALREADY_REISSUED"  # one re-issue per cancelled code
    REISSUE_CODE_CHANGED = (
        "REISSUE_CODE_CHANGED"  # the die's key / the live formula no longer gives that code
    )
    GOLDEN_RUN_INCOMPLETE = "GOLDEN_RUN_INCOMPLETE"  # DEC-008: activation needs every formula code reproduced
    RULE_HAS_NO_TYPE_SEGMENT = "RULE_HAS_NO_TYPE_SEGMENT"  # a rule revision without any type -> T mapping
    # 03.6 (REV-0334): the golden run comes only from an APPLIED tracker batch of the rule's workbook hash
    GOLDEN_SOURCE_MISMATCH = "GOLDEN_SOURCE_MISMATCH"  # batch hash != rule source hash / no server golden run
    GOLDEN_BATCH_NOT_APPLIED = "GOLDEN_BATCH_NOT_APPLIED"  # not an APPLIED legacy_die_tracker_xlsx batch
    # 03.6, DEC-073 (a) PROVISIONAL: re-queue of a FAILED DXF extraction run (new attempt, max 3)
    RUN_NOT_FAILED = "RUN_NOT_FAILED"  # only a FAILED run is re-queued
    RUN_ALREADY_RETRIED = "RUN_ALREADY_RETRIED"  # one re-queue per failed run (re-queue the newest)
    EXTRACTION_ATTEMPTS_EXHAUSTED = "EXTRACTION_ATTEMPTS_EXHAUSTED"  # the failed run was the last attempt
    RETRY_PARSER_CHANGED = "RETRY_PARSER_CHANGED"  # parser version changed: start a new run instead
    CLICHE_CODE_CONFLICT = "CLICHE_CODE_CONFLICT"  # DEC-009: a system code equal to an existing one
    CLICHE_DISPUTED = "CLICHE_DISPUTED"  # DEC-009: not usable until engineering resolves it
    CLICHE_CUSTOMER_NOT_APPROVED = (
        "CLICHE_CUSTOMER_NOT_APPROVED"  # C-88: Commercial approves the artwork first
    )
    CLICHE_CONFLICT_CODES_REQUIRED = "CLICHE_CONFLICT_CODES_REQUIRED"  # a new distinct code per other variant
    TOOL_REVISION_NOT_APPROVED = "TOOL_REVISION_NOT_APPROVED"  # fabrication / package needs APPROVED
    TOOL_NOT_ACTIVE = "TOOL_NOT_ACTIVE"
    OPEN_FABRICATION_REQUEST_EXISTS = "OPEN_FABRICATION_REQUEST_EXISTS"  # SUP-01
    RECEIPT_EXCEEDS_REQUEST = "RECEIPT_EXCEEDS_REQUEST"  # SUP-04 / INV-03-08: no double count
    TOOL_OF_OTHER_REQUEST = "TOOL_OF_OTHER_REQUEST"  # a receipt for another tool than requested
    LOCATION_INACTIVE = "LOCATION_INACTIVE"
    FIT_NOT_POSSIBLE = "FIT_NOT_POSSIBLE"  # fit only for an AVAILABLE copy of the request's tool
    OPEN_CHANGE_EXISTS = "OPEN_CHANGE_EXISTS"  # one open ECR per target
    CHANGE_TARGET_NOT_APPROVED = "CHANGE_TARGET_NOT_APPROVED"  # ECR target = APPROVED revision / current DXF
    CHANGE_REQUIRED = "CHANGE_REQUIRED"  # a revision referenced by a RELEASED package changes only by an ECR
    PACKAGE_HAS_PROBLEMS = "PACKAGE_HAS_PROBLEMS"  # checkTechnicalPackage found a blocking problem
    STALE_PARENT = "STALE_PARENT"  # the revision's parent is no longer the current APPROVED revision
    # --- maker-checker (403 SELF_APPROVAL_FORBIDDEN)
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"  # DEC-032 / INV-03-09 (revisions, packages, fabrication need)
    DECIDER_IS_REQUESTER = "DECIDER_IS_REQUESTER"  # ECR, compatibility
    ACTIVATOR_IS_MAKER = "ACTIVATOR_IS_MAKER"  # DEC-008: die-code rule revision
    CONFIRMER_IS_ISSUER = "CONFIRMER_IS_ISSUER"  # engineering.die_code.issue carries SoD (DEC-062)
    RESOLVER_IS_RAISER = "RESOLVER_IS_RAISER"  # cliche conflict
    ARTWORK_DECIDER_IS_ENGINEERING_APPROVER = "ARTWORK_DECIDER_IS_ENGINEERING_APPROVER"  # C-88
    # --- rule gate (409 RULE_NOT_APPROVED, decision_id per reason)
    NO_ACTIVE_DIE_CODE_RULE = "NO_ACTIVE_DIE_CODE_RULE"  # DEC-008
    TYPE_SEGMENT_NOT_MAPPED = "TYPE_SEGMENT_NOT_MAPPED"  # DEC-008: engineering has not given the type's T
    RULE_SPEC_NOT_IMPLEMENTED = "RULE_SPEC_NOT_IMPLEMENTED"  # DEC-008: ACTIVE revision spec unknown here
    PACKAGE_RELEASE_BLOCKED = "PACKAGE_RELEASE_BLOCKED"  # DEC-063 REJECTED: release waits for PHASE_04
    CLICHE_RESOLUTION_NOT_DECIDED = "CLICHE_RESOLUTION_NOT_DECIDED"  # DEC-009 decided KEEP_AS_SEPARATE only
    SKIVING_F_CONVERSION_NOT_DECIDED = "SKIVING_F_CONVERSION_NOT_DECIDED"  # DEC-065 OPEN
    WATCHED_FOLDER_NOT_DECIDED = "WATCHED_FOLDER_NOT_DECIDED"  # DEC-066 OPEN
    AT_RISK_NOT_DECIDED = "AT_RISK_NOT_DECIDED"  # DEC-067 OPEN
    # --- idempotency (422 IDEMPOTENCY_KEY_REUSED)
    IDEMPOTENCY_PAYLOAD_MISMATCH = "IDEMPOTENCY_PAYLOAD_MISMATCH"


_V, _S, _SA, _R, _I = (
    ErrorCode.VALIDATION_FAILED,
    ErrorCode.STATE_TRANSITION_NOT_ALLOWED,
    ErrorCode.SELF_APPROVAL_FORBIDDEN,
    ErrorCode.RULE_NOT_APPROVED,
    ErrorCode.IDEMPOTENCY_KEY_REUSED,
)
_BY_CODE: dict[ErrorCode, tuple[Reason, ...]] = {
    _V: (
        Reason.REQUIRED,
        Reason.INVALID,
        Reason.QUANTITY_NOT_POSITIVE,
        Reason.QUARANTINED_EXCEEDS_RECEIVED,
        Reason.PHYSICAL_TAGS_MISMATCH,
        Reason.DIMENSION_FORMAT,
        Reason.CLICHE_CODE_FORMAT,
        Reason.DIE_CODE_FORMAT,
        Reason.SEGMENT_FORMAT,
        Reason.RULE_VERSION_UNKNOWN,
        Reason.PURPOSE_NOT_APPROVABLE,
        Reason.DXF_PURPOSE_MISMATCH,
        Reason.DOCUMENT_NOT_DXF,
        Reason.SERIAL_REQUIRED,
        Reason.MOVEMENT_KIND_INVALID,
        Reason.CONDITION_INVALID,
        Reason.LOCATION_REQUIRED,
        Reason.LOCATION_NOT_ALLOWED,
        Reason.DUPLICATE_ITEM,
        Reason.ITEM_KIND_INVALID,
    ),
    _S: (
        Reason.STATE_NOT_ALLOWED,
        Reason.DOCUMENT_NOT_CLEAN,
        Reason.STYLE_REVISION_REQUIRED,
        Reason.ARTIFACT_NOT_CURRENT,
        Reason.DIE_NOT_LINKED,
        Reason.DIE_NOT_USABLE,
        Reason.DIE_PRODUCT_REQUIRED,
        Reason.DIE_MATERIAL_REQUIRED,
        Reason.TRACKER_ENTRY_ALREADY_LINKED,
        Reason.LINK_EXISTS,
        Reason.DIE_CODE_ALREADY_ISSUED,
        Reason.DIE_CODE_OF_OTHER_DIE,
        Reason.DIE_CODE_IN_REGISTRY,
        Reason.DIE_CODE_SEQUENCE_EXHAUSTED,
        Reason.DIE_CODE_NOT_CANCELLED,
        Reason.DIE_CODE_ALREADY_REISSUED,
        Reason.REISSUE_CODE_CHANGED,
        Reason.GOLDEN_RUN_INCOMPLETE,
        Reason.RULE_HAS_NO_TYPE_SEGMENT,
        Reason.GOLDEN_SOURCE_MISMATCH,
        Reason.GOLDEN_BATCH_NOT_APPLIED,
        Reason.RUN_NOT_FAILED,
        Reason.RUN_ALREADY_RETRIED,
        Reason.EXTRACTION_ATTEMPTS_EXHAUSTED,
        Reason.RETRY_PARSER_CHANGED,
        Reason.CLICHE_CODE_CONFLICT,
        Reason.CLICHE_DISPUTED,
        Reason.CLICHE_CUSTOMER_NOT_APPROVED,
        Reason.CLICHE_CONFLICT_CODES_REQUIRED,
        Reason.TOOL_REVISION_NOT_APPROVED,
        Reason.TOOL_NOT_ACTIVE,
        Reason.OPEN_FABRICATION_REQUEST_EXISTS,
        Reason.RECEIPT_EXCEEDS_REQUEST,
        Reason.TOOL_OF_OTHER_REQUEST,
        Reason.LOCATION_INACTIVE,
        Reason.FIT_NOT_POSSIBLE,
        Reason.OPEN_CHANGE_EXISTS,
        Reason.CHANGE_TARGET_NOT_APPROVED,
        Reason.CHANGE_REQUIRED,
        Reason.PACKAGE_HAS_PROBLEMS,
        Reason.STALE_PARENT,
    ),
    _SA: (
        Reason.APPROVER_IS_MAKER,
        Reason.DECIDER_IS_REQUESTER,
        Reason.ACTIVATOR_IS_MAKER,
        Reason.CONFIRMER_IS_ISSUER,
        Reason.RESOLVER_IS_RAISER,
        Reason.ARTWORK_DECIDER_IS_ENGINEERING_APPROVER,
    ),
    _R: (
        Reason.NO_ACTIVE_DIE_CODE_RULE,
        Reason.TYPE_SEGMENT_NOT_MAPPED,
        Reason.RULE_SPEC_NOT_IMPLEMENTED,
        Reason.PACKAGE_RELEASE_BLOCKED,
        Reason.CLICHE_RESOLUTION_NOT_DECIDED,
        Reason.SKIVING_F_CONVERSION_NOT_DECIDED,
        Reason.WATCHED_FOLDER_NOT_DECIDED,
        Reason.AT_RISK_NOT_DECIDED,
    ),
    _I: (Reason.IDEMPOTENCY_PAYLOAD_MISMATCH,),
}
REASON_CODE: Final[Mapping[Reason, ErrorCode]] = MappingProxyType(
    {reason: code for code, reasons in _BY_CODE.items() for reason in reasons}
)
# RULE_NOT_APPROVED reason -> the decision that blocks (or, for DEC-063 / DEC-009, limits) the rule
REASON_DECISION: Final[Mapping[Reason, str]] = MappingProxyType(
    {
        Reason.NO_ACTIVE_DIE_CODE_RULE: "DEC-008",
        Reason.TYPE_SEGMENT_NOT_MAPPED: "DEC-008",
        Reason.RULE_SPEC_NOT_IMPLEMENTED: "DEC-008",
        Reason.PACKAGE_RELEASE_BLOCKED: "DEC-063",
        Reason.CLICHE_RESOLUTION_NOT_DECIDED: "DEC-009",
        Reason.SKIVING_F_CONVERSION_NOT_DECIDED: "DEC-065",
        Reason.WATCHED_FOLDER_NOT_DECIDED: "DEC-066",
        Reason.AT_RISK_NOT_DECIDED: "DEC-067",
    }
)


def error(
    reason: Reason,
    *,
    field: str = "",
    detail: str = "",
    message_fa: str = "",
    extra: tuple[FieldError, ...] = (),
) -> AleekhanError:
    """The exception for ``reason`` (top-level code from :data:`REASON_CODE`)."""
    errors = (FieldError(field, reason.value, message_fa), *extra)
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


def refuse(
    reason: Reason,
    *,
    field: str = "",
    detail: str = "",
    message_fa: str = "",
    extra: tuple[FieldError, ...] = (),
) -> NoReturn:
    raise error(reason, field=field, detail=detail, message_fa=message_fa, extra=extra)
