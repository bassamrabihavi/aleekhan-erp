"""Stable refusal reasons of the PHASE_08 engine (08.3, independent part; WORK-AHEAD).

Same style as PHASE_06 (``warehouse/refusals.py``): the top-level ``code`` is one of the stable catalogue
codes of ``engine/errors.py`` (no new one), the precise reason is the machine code in ``errors[].code`` and
belongs to exactly one top-level code (golden ``tests/golden/phase08_refusals.golden.json``). Every reason is
listed in ``docs/api/planned/phase-08.yaml`` under the same code.

Rule gates (409 ``RULE_NOT_APPROVED``): one reason per open decision (:data:`GATE_REASON`, switch in
``gates.py``). A question of DEC-019 carries ``decision_id`` DEC-019 and names the question in ``detail``.
The proposals N8-x keep that name as their key (undecided ones have no DEC id) and ``Problem.decision_id``
accepts only ``DEC-###``, so they are named
in ``detail`` and leave ``decision_id`` empty (:class:`ProposalNotApproved`, as PHASE_07 does).

``detail`` texts are generic: never a person, a customer, a code or a quantity.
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
    FileNotReleased,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)


class R8(StrEnum):
    # --- input (400 VALIDATION_FAILED)
    REQUIRED = "REQUIRED"
    INVALID = "INVALID"
    CODE_ALREADY_EXISTS = "CODE_ALREADY_EXISTS"
    SPEC_SCOPE_ALREADY_EXISTS = "SPEC_SCOPE_ALREADY_EXISTS"  # per customer and scope, or per material
    SAMPLE_RANGES_OVERLAP = "SAMPLE_RANGES_OVERLAP"
    UNIT_MISMATCH = "UNIT_MISMATCH"
    LIMITS_NOT_ORDERED = "LIMITS_NOT_ORDERED"
    MATERIAL_GRADE_HAS_NO_RANK = "MATERIAL_GRADE_HAS_NO_RANK"
    SUBJECT_REFERENCE_MISMATCH = "SUBJECT_REFERENCE_MISMATCH"
    VALIDITY_WINDOW_INVALID = "VALIDITY_WINDOW_INVALID"
    DEVIATION_GRADES_MISSING = "DEVIATION_GRADES_MISSING"
    DEVIATION_GRADES_NOT_LOWER = "DEVIATION_GRADES_NOT_LOWER"  # Q1: a permit is for a LOWER grade only
    DEVIATION_REVISION_MISSING = "DEVIATION_REVISION_MISSING"
    ACTION_OWNER_CANNOT_COMPLETE = "ACTION_OWNER_CANNOT_COMPLETE"  # REV-1282
    QUANTITY_SUM_MISMATCH = "QUANTITY_SUM_MISMATCH"
    HELD_UNITS_ALREADY_HELD = "HELD_UNITS_ALREADY_HELD"
    RELEASE_NOT_OF_RETURN = "RELEASE_NOT_OF_RETURN"
    SCRAP_NOT_CONFIRMED = "SCRAP_NOT_CONFIRMED"  # scrap of returned or stored goods is final
    # --- state / conflict (409 STATE_TRANSITION_NOT_ALLOWED)
    STATE_NOT_ALLOWED = "STATE_NOT_ALLOWED"
    SPEC_REVISION_IMMUTABLE = "SPEC_REVISION_IMMUTABLE"
    SPEC_WITHOUT_CRITERIA = "SPEC_WITHOUT_CRITERIA"
    REVISION_OLDER_THAN_APPROVED = "REVISION_OLDER_THAN_APPROVED"
    SAMPLE_PLAN_EMPTY = "SAMPLE_PLAN_EMPTY"
    NO_APPROVED_SPEC = "NO_APPROVED_SPEC"
    SPEC_AMBIGUOUS = "SPEC_AMBIGUOUS"
    SPEC_LEVEL_CONFLICT = "SPEC_LEVEL_CONFLICT"
    SAMPLE_PLAN_NOT_APPROVED = "SAMPLE_PLAN_NOT_APPROVED"
    GRADE_NOT_APPROVED = "GRADE_NOT_APPROVED"
    GRADE_IS_DECIDED = "GRADE_IS_DECIDED"  # DEC-019 Q2: retiring one needs a new decision
    GRADE_IN_USE = "GRADE_IN_USE"
    DEFECT_CODE_NOT_APPROVED = "DEFECT_CODE_NOT_APPROVED"
    LOT_HOLD_NOT_ACTIVE = "LOT_HOLD_NOT_ACTIVE"
    REQUIRED_GRADE_NOT_MAPPED = "REQUIRED_GRADE_NOT_MAPPED"
    GRADE_NOT_RANKED = "GRADE_NOT_RANKED"
    QUALITY_GRADE_NOT_ELIGIBLE = "QUALITY_GRADE_NOT_ELIGIBLE"
    NCR_CONTAINMENT_MISSING = "NCR_CONTAINMENT_MISSING"
    NCR_EVIDENCE_MISSING = "NCR_EVIDENCE_MISSING"
    NCR_NOT_VERIFIED = "NCR_NOT_VERIFIED"
    NCR_HOLD_STILL_ACTIVE = "NCR_HOLD_STILL_ACTIVE"
    CAPA_ACTION_MISSING = "CAPA_ACTION_MISSING"
    CAPA_NOT_EFFECTIVE = "CAPA_NOT_EFFECTIVE"
    CAPA_ACTION_NOT_ANSWERED = "CAPA_ACTION_NOT_ANSWERED"
    CAPA_ALREADY_ANSWERED = "CAPA_ALREADY_ANSWERED"
    DEVIATION_NOT_VALID = "DEVIATION_NOT_VALID"
    DEVIATION_DOES_NOT_MATCH = "DEVIATION_DOES_NOT_MATCH"
    DEVIATION_PERMIT_NOT_NAMED = "DEVIATION_PERMIT_NOT_NAMED"
    DEVIATION_QUANTITY_EXCEEDED = "DEVIATION_QUANTITY_EXCEEDED"
    DEVIATION_APPROVAL_MISSING = "DEVIATION_APPROVAL_MISSING"
    DEVIATION_CONSENT_MISSING = "DEVIATION_CONSENT_MISSING"  # DEC-019 Q6
    # REV-1421: the order asks for another grade by now; the file is the consent of another customer
    DEVIATION_ORDER_GRADE_CHANGED = "DEVIATION_ORDER_GRADE_CHANGED"
    DEVIATION_CONSENT_OF_OTHER_CUSTOMER = "DEVIATION_CONSENT_OF_OTHER_CUSTOMER"
    UPSTREAM_PHASE_NOT_AVAILABLE = "UPSTREAM_PHASE_NOT_AVAILABLE"
    # product part (slice 1)
    INSPECTION_NOT_DRAFT = "INSPECTION_NOT_DRAFT"
    INSPECTION_NOT_SUBMITTED = "INSPECTION_NOT_SUBMITTED"
    INSPECTION_ALREADY_OPEN = "INSPECTION_ALREADY_OPEN"
    INSPECTED_QUANTITY_INVALID = "INSPECTED_QUANTITY_INVALID"  # N8-3: every piece without a sampling table
    SUBMISSION_NOTHING_OPEN = "SUBMISSION_NOTHING_OPEN"
    INSPECTION_OUTDATED = "INSPECTION_OUTDATED"  # INTERIM: a later hold or more stock in the lot
    MEASUREMENTS_INCOMPLETE = "MEASUREMENTS_INCOMPLETE"  # INTERIM (REV-1297)
    MEASUREMENT_OUTSIDE_LIMITS = "MEASUREMENT_OUTSIDE_LIMITS"  # INTERIM (REV-1297)
    CRITICAL_DEFECT_HOLDS_WORK = "CRITICAL_DEFECT_HOLDS_WORK"  # DEC-149
    NCR_REQUIRED = "NCR_REQUIRED"  # DEC-153: a critical defect needs an open case first
    QUALITY_GATE_NOT_FINAL = "QUALITY_GATE_NOT_FINAL"
    DISPOSITION_EXCEEDS_UNDECIDED = "DISPOSITION_EXCEEDS_UNDECIDED"
    DISPOSITION_EXCEEDS_HELD = "DISPOSITION_EXCEEDS_HELD"
    DISPOSITION_ALREADY_REVERSED = "DISPOSITION_ALREADY_REVERSED"
    DISPOSITION_IN_USE = "DISPOSITION_IN_USE"
    RELEASE_RECORD_WITHDRAWN = "RELEASE_RECORD_WITHDRAWN"
    RELEASE_RECORD_IN_USE = "RELEASE_RECORD_IN_USE"
    CORRECTION_GRADE_HIGHER = "CORRECTION_GRADE_HIGHER"  # INTERIM
    PRODUCT_ON_HOLD = "PRODUCT_ON_HOLD"
    RELEASE_NOT_ON_HOLD = "RELEASE_NOT_ON_HOLD"
    BLOCKED_GOODS_STILL_OPEN = "BLOCKED_GOODS_STILL_OPEN"
    BLOCKED_GOODS_QUANTITY_EXCEEDED = "BLOCKED_GOODS_QUANTITY_EXCEEDED"
    BLOCKED_GOODS_STILL_IN_STORE = "BLOCKED_GOODS_STILL_IN_STORE"  # endBlockedGoodsDisposition
    GRADED_RETURN_STILL_OPEN = "GRADED_RETURN_STILL_OPEN"  # releaseProductHold
    RETURN_ALREADY_DECIDED = "RETURN_ALREADY_DECIDED"
    RETURN_REQUEST_CONTENT_DIFFERS = "RETURN_REQUEST_CONTENT_DIFFERS"
    RETURN_QUANTITY_EXCEEDED = "RETURN_QUANTITY_EXCEEDED"  # INTERIM: never more than the notice says
    # --- file (409 FILE_NOT_RELEASED)
    EVIDENCE_NOT_CLEAN = "EVIDENCE_NOT_CLEAN"
    # --- maker-checker (403 SELF_APPROVAL_FORBIDDEN)
    APPROVER_IS_MAKER = "APPROVER_IS_MAKER"
    CANCELLER_IS_ACTION_OWNER = "CANCELLER_IS_ACTION_OWNER"
    VERIFIER_IS_ACTION_OWNER = "VERIFIER_IS_ACTION_OWNER"
    VERIFIER_WORKED_ON_CASE = "VERIFIER_WORKED_ON_CASE"  # REV-1281
    APPROVER_ALREADY_APPROVED = "APPROVER_ALREADY_APPROVED"  # one person, two capacities (open: refused)
    HOLD_RELEASED_BY_APPLIER = "HOLD_RELEASED_BY_APPLIER"
    # --- access (403 ACCESS_DENIED)
    DEVIATION_CAPACITY_NOT_HELD = "DEVIATION_CAPACITY_NOT_HELD"
    RECORD_NOT_YOURS = "RECORD_NOT_YOURS"  # DEC-169: files only for a record he works on or decides on
    # --- rule gates (409 RULE_NOT_APPROVED; one decision per reason)
    GRADE_POLICY_NOT_DECIDED = "GRADE_POLICY_NOT_DECIDED"  # DEC-019 Q2, material list
    PRODUCT_GRADE_NOT_DECIDED = "PRODUCT_GRADE_NOT_DECIDED"  # not one of the four decided codes; no switch
    DEVIATION_POLICY_NOT_DECIDED = "DEVIATION_POLICY_NOT_DECIDED"  # DEC-019 Q6 (decided: its gate is open)
    DEVIATION_KIND_NOT_DECIDED = "DEVIATION_KIND_NOT_DECIDED"  # N8-8
    DEFECT_MASTER_NOT_DECIDED = "DEFECT_MASTER_NOT_DECIDED"  # N8-2 = DEC-149 (decided; the gate is open)
    SAMPLING_NOT_DECIDED = "SAMPLING_NOT_DECIDED"  # N8-3 (decided; the gate is open)
    QC_HANDOVER_NOT_DECIDED = "QC_HANDOVER_NOT_DECIDED"  # N8-5 (decided; the gate is open)
    NCR_POLICY_NOT_DECIDED = "NCR_POLICY_NOT_DECIDED"  # N8-6 (decided; the gate is open)
    INCOMING_POLICY_NOT_DECIDED = "INCOMING_POLICY_NOT_DECIDED"  # N8-4 = DEC-151 (decided; the gate is open)


# gate id -> its reason; exactly the keys that ``gates.py`` can open
GATE_REASON: Final[Mapping[str, R8]] = MappingProxyType(
    {
        "DEC-019-Q2-MATERIAL": R8.GRADE_POLICY_NOT_DECIDED,
        "DEC-019-Q6": R8.DEVIATION_POLICY_NOT_DECIDED,
        "N8-2": R8.DEFECT_MASTER_NOT_DECIDED,
        "N8-3": R8.SAMPLING_NOT_DECIDED,
        "N8-4": R8.INCOMING_POLICY_NOT_DECIDED,
        "N8-5": R8.QC_HANDOVER_NOT_DECIDED,
        "N8-6": R8.NCR_POLICY_NOT_DECIDED,
        "N8-8": R8.DEVIATION_KIND_NOT_DECIDED,
    }
)
_RULE_DECISION: Final[Mapping[R8, str]] = MappingProxyType(
    {**{r: g for g, r in GATE_REASON.items()}, R8.PRODUCT_GRADE_NOT_DECIDED: "DEC-019-Q2"}
)
_VALIDATION: Final = (
    R8.REQUIRED,
    R8.INVALID,
    R8.CODE_ALREADY_EXISTS,
    R8.SPEC_SCOPE_ALREADY_EXISTS,
    R8.SAMPLE_RANGES_OVERLAP,
    R8.UNIT_MISMATCH,
    R8.LIMITS_NOT_ORDERED,
    R8.MATERIAL_GRADE_HAS_NO_RANK,
    R8.SUBJECT_REFERENCE_MISMATCH,
    R8.VALIDITY_WINDOW_INVALID,
    R8.DEVIATION_GRADES_MISSING,
    R8.DEVIATION_GRADES_NOT_LOWER,
    R8.DEVIATION_REVISION_MISSING,
    R8.ACTION_OWNER_CANNOT_COMPLETE,
    R8.QUANTITY_SUM_MISMATCH,
    R8.HELD_UNITS_ALREADY_HELD,
    R8.RELEASE_NOT_OF_RETURN,
    R8.SCRAP_NOT_CONFIRMED,
)
_MAKER_CHECKER: Final = (
    R8.APPROVER_IS_MAKER,
    R8.CANCELLER_IS_ACTION_OWNER,
    R8.VERIFIER_IS_ACTION_OWNER,
    R8.VERIFIER_WORKED_ON_CASE,
    R8.APPROVER_ALREADY_APPROVED,
    R8.HOLD_RELEASED_BY_APPLIER,
)
_OTHER: Final[dict[R8, ErrorCode]] = {
    **dict.fromkeys(_VALIDATION, ErrorCode.VALIDATION_FAILED),
    **dict.fromkeys(_MAKER_CHECKER, ErrorCode.SELF_APPROVAL_FORBIDDEN),
    **dict.fromkeys(_RULE_DECISION, ErrorCode.RULE_NOT_APPROVED),
    R8.DEVIATION_CAPACITY_NOT_HELD: ErrorCode.ACCESS_DENIED,
    R8.RECORD_NOT_YOURS: ErrorCode.ACCESS_DENIED,
    R8.EVIDENCE_NOT_CLEAN: ErrorCode.FILE_NOT_RELEASED,
}
# every reason not named above is a state conflict
REASON_CODE: Final[Mapping[R8, ErrorCode]] = MappingProxyType(
    {r: _OTHER.get(r, ErrorCode.STATE_TRANSITION_NOT_ALLOWED) for r in R8}
)


class ProposalNotApproved(ConflictError):
    """RULE_NOT_APPROVED of a proposal named N8-x (no ``decision_id``)."""

    code = ErrorCode.RULE_NOT_APPROVED


def error(reason: R8, *, field: str = "", detail: str = "") -> AleekhanError:
    errors = (FieldError(field, reason.value),)
    code = REASON_CODE[reason]
    if code == ErrorCode.VALIDATION_FAILED:
        return ValidationFailed(detail, errors=errors)
    if code == ErrorCode.SELF_APPROVAL_FORBIDDEN:
        return SelfApprovalForbidden(detail, errors=errors)
    if code == ErrorCode.ACCESS_DENIED:
        return AccessDenied(detail, errors=errors)
    if code == ErrorCode.FILE_NOT_RELEASED:
        return FileNotReleased(detail, errors=errors)
    if code == ErrorCode.RULE_NOT_APPROVED:
        decision = _RULE_DECISION[reason]
        text = f"blocked until {decision} is decided" + (f": {detail}" if detail else "")
        if not decision.startswith("DEC-"):
            return ProposalNotApproved(text, errors=errors)
        exc = RuleNotApproved(decision[:7], text)
        exc.errors = errors
        return exc
    return StateTransitionNotAllowed(detail, errors=errors)


def refuse(reason: R8, *, field: str = "", detail: str = "") -> NoReturn:
    raise error(reason, field=field, detail=detail)
