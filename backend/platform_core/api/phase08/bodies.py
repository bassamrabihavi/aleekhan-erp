"""PHASE_08 request bodies (``docs/api/planned/phase-08.yaml``, step 08.4) as field specs of the shared
validator. ``test_api_phase08_contract`` compares them with the request schemas. Limits and criteria are
factory text and decimal TEXT, never a JSON number; the engine checks every value again."""

from __future__ import annotations

from typing import Final

from platform_core.quality.common import DefectSeverity, SubjectKind
from platform_core.quality.models import (
    CapaKind,
    CharacteristicKind,
    DefectScope,
    DeviationCapacity,
    DeviationKind,
    EffectivenessResult,
    SampleMethod,
)

from ..phase01.common import BODIES, F

DECIMAL: Final = r"^-?[0-9]+(\.[0-9]+)?$"  # DecimalText
QTY: Final = r"^[0-9]{1,18}(\.[0-9]{1,6})?$"  # StockQuantityText
SUBJECTS: Final = tuple(SubjectKind.values)
SEVERITIES: Final = tuple(DefectSeverity.values)
NCR_SUBJECTS: Final = ("MATERIAL_LOT", "SERIAL", "WORK_BATCH", "QC_SUBMISSION")  # the last two: PHASE_07
NOTE: Final = F("str", required=True, min_len=3, max_len=500)
LONG_NOTE: Final = F("str", required=True, min_len=3, max_len=1000)
LIMIT: Final = F("str", required=True, nullable=True, max_len=32, pattern=DECIMAL)
ID: Final = F("uuid", required=True)
ID_NULL: Final = F("uuid", nullable=True)
TS_NULL: Final = F("ts", nullable=True)
FILES: Final = F("strlist", max_items=20)
FILES_REQ: Final = F("strlist", required=True, min_items=1, max_items=20)


def _req(kind: str, **limits: int) -> F:
    return F(kind, required=True, **limits)  # type: ignore[arg-type]


def _optional(fields: dict[str, F], *names: str) -> dict[str, F]:
    """The same fields for an edit: every one optional."""
    from dataclasses import replace

    return {k: replace(fields[k], required=False) for k in names}


_SPEC_REVISION: Final[dict[str, F]] = {
    "sample_plan_revision_id": ID_NULL,
    "characteristics": F("objlist", required=True, nested="QualityCharacteristic", max_items=200),
    "grade_criteria": F("objlist", required=True, nested="QualityGradeCriterion", max_items=200),
    "change_reason": NOTE,
    "source_document_revision_id": ID_NULL,
}
_SAMPLE_REVISION: Final[dict[str, F]] = {
    "method": F("str", required=True, choices=tuple(SampleMethod.values)),
    "rules": F("objlist", required=True, nested="SamplePlanRule", max_items=200),
    "source_reference_fa": _req("str", min_len=1, max_len=500),
    "change_reason": NOTE,
}
_DEFECT: Final[dict[str, F]] = {
    "code": _req("str", min_len=1, max_len=32),
    "name_fa": _req("str", min_len=1, max_len=200),
    "description_fa": F("str", nullable=True, min_len=1, max_len=1000),
    "applies_to": F("str", required=True, choices=tuple(DefectScope.values)),
    "severity": F("str", required=True, choices=SEVERITIES),
}
_NCR: Final[dict[str, F]] = {
    "severity": F("str", required=True, choices=SEVERITIES),
    "defect_ids": FILES,
    "title_fa": _req("str", min_len=3, max_len=200),
    "description_fa": _req("str", min_len=3, max_len=2000),
    "affected_quantity_text": F("str", nullable=True, max_len=32, pattern=QTY),
    "affected_uom": F("str", nullable=True, min_len=1, max_len=16),
}
_ACTION: Final[dict[str, F]] = {
    "kind": F("str", required=True, choices=tuple(CapaKind.values)),
    "description_fa": _req("str", min_len=3, max_len=2000),
    "owner_user_id": ID,
    "due_at": TS_NULL,
}
_PERMIT: Final[dict[str, F]] = {
    "spec_revision_id": ID_NULL,
    "technical_package_id": ID_NULL,
    "material_id": ID_NULL,
    "required_grade_id": ID_NULL,
    "accepted_grade_id": ID_NULL,
    "quantity": _req("int", minimum=1),
    "valid_from": F("ts", required=True),
    "valid_to": F("ts", required=True),
    "justification_fa": _req("str", min_len=3, max_len=2000),
    "customer_consent_document_revision_id": ID_NULL,
}

PHASE08_BODIES: Final[dict[str, dict[str, F]]] = {
    "QualityNoteRequest": {"note": NOTE},
    "RevisionApproveRequest": {"note": NOTE, "effective_from": TS_NULL},
    # ---------------------------------------------------------------------------- grades and standards
    "QualityGradeCreateRequest": {
        "code": _req("str", min_len=1, max_len=16),
        "name_fa": _req("str", min_len=1, max_len=100),
        "applies_to": F("str", required=True, choices=SUBJECTS),
        "rank": F("int", nullable=True, minimum=1),
    },
    "QualitySpecCreateRequest": {
        "code": _req("str", min_len=1, max_len=64),
        "title_fa": _req("str", min_len=1, max_len=200),
        "subject": F("str", required=True, choices=SUBJECTS),
        "customer_id": ID_NULL,  # PRODUCT: compulsory, MATERIAL: null; checked by the engine
        "product_class_id": ID_NULL,
        "material_id": ID_NULL,
    },
    "QualityCharacteristic": {
        "characteristic_no": _req("int", minimum=1),
        "name_fa": _req("str", min_len=1, max_len=200),
        "method_fa": F("str", required=True, nullable=True, min_len=1, max_len=500),
        "kind": F("str", required=True, choices=tuple(CharacteristicKind.values)),
        "target": LIMIT,
        "lower": LIMIT,
        "upper": LIMIT,
        "uom": F("str", required=True, nullable=True, min_len=1, max_len=16),
        "instrument_required": _req("bool"),
    },
    "QualityGradeCriterion": {
        "grade_id": ID,
        "characteristic_no": F("int", required=True, nullable=True, minimum=1),
        "criterion_fa": _req("str", min_len=1, max_len=1000),
    },
    "QualitySpecRevisionCreateRequest": _SPEC_REVISION,
    "QualitySpecRetireRequest": {"reason": NOTE, "effective_to": TS_NULL},
    "QualitySpecRevisionUpdateRequest": _optional(_SPEC_REVISION, *_SPEC_REVISION),
    # ---------------------------------------------------------------------------- sampling plans
    "SamplePlanCreateRequest": {
        "code": _req("str", min_len=1, max_len=64),
        "title_fa": _req("str", min_len=1, max_len=200),
    },
    "SamplePlanRule": {
        "rule_no": _req("int", minimum=1),
        "quantity_from": _req("int", minimum=1),
        "quantity_to": F("int", required=True, nullable=True, minimum=1),
        "sample_size": F("int", required=True, nullable=True, minimum=1),
        "severity": F("str", required=True, nullable=True, choices=SEVERITIES),
        "accept_max": F("int", required=True, nullable=True, minimum=0),
        "reject_min": F("int", required=True, nullable=True, minimum=1),
    },
    "SamplePlanRevisionCreateRequest": _SAMPLE_REVISION,
    "SamplePlanRevisionUpdateRequest": _optional(_SAMPLE_REVISION, *_SAMPLE_REVISION),
    # ---------------------------------------------------------------------------- defects
    "DefectCodeCreateRequest": _DEFECT,
    "DefectCodeUpdateRequest": _optional(_DEFECT, "name_fa", "description_fa", "applies_to", "severity"),
    "DefectReportCreateRequest": {
        "serial_id": ID_NULL,
        "work_batch_id": ID_NULL,  # PHASE_07
        "description_fa": _req("str", min_len=3, max_len=1000),
        "evidence_document_revision_ids": FILES,
    },
    "DefectReportTriageRequest": {
        "outcome": F("str", required=True, choices=("LINK_TO_NCR", "DISMISS")),
        "ncr_id": ID_NULL,
        "note": NOTE,
    },
    # ---------------------------------------------------------------------------- NCR and CAPA
    "NcrCreateRequest": {
        "subject_kind": F("str", required=True, choices=NCR_SUBJECTS),
        "material_lot_id": ID_NULL,
        "serial_id": ID_NULL,
        "work_batch_id": ID_NULL,  # PHASE_07
        "qc_submission_id": ID_NULL,  # PHASE_07
        "inspection_id": ID_NULL,  # inspections are not built yet
        **_NCR,
    },
    "NcrUpdateRequest": _optional(_NCR, *_NCR),
    "NcrContainRequest": {
        "containment_note": LONG_NOTE,
        "quality_hold_id": ID_NULL,
        "product_hold_id": ID_NULL,  # PHASE_07
        "no_hold_reason": F("str", nullable=True, min_len=3, max_len=500),
    },
    "NcrInvestigateRequest": {
        "root_cause_fa": _req("str", min_len=3, max_len=2000),
        "evidence_document_revision_ids": FILES,
    },
    "NcrVerifyRequest": {"note": LONG_NOTE, "evidence_document_revision_ids": FILES_REQ},
    "NcrCloseRequest": {
        "note": LONG_NOTE,
        "evidence_document_revision_ids": FILES_REQ,
        "verification_acknowledged": _req("bool"),
    },
    "CapaActionCreateRequest": {**_ACTION, "supersedes_action_id": ID_NULL},
    "CapaActionUpdateRequest": _optional(_ACTION, *_ACTION),
    "CapaCompleteRequest": {"note": LONG_NOTE, "evidence_document_revision_ids": FILES_REQ},
    "CapaEffectivenessRequest": {
        "result": F("str", required=True, choices=tuple(EffectivenessResult.values)),
        "note": LONG_NOTE,
        "evidence_document_revision_ids": FILES_REQ,
    },
    # ---------------------------------------------------------------------------- deviation permits
    "DeviationPermitCreateRequest": {
        "kind": F("str", required=True, choices=tuple(DeviationKind.values)),
        "serial_id": ID,
        **_PERMIT,
    },
    "DeviationPermitUpdateRequest": {
        **_optional(_PERMIT, *_PERMIT),
        "required_grade_id": F("uuid"),
        "accepted_grade_id": F("uuid"),
    },
    "DeviationApproveRequest": {
        "capacity": F("str", required=True, choices=tuple(DeviationCapacity.values)),
        "note": NOTE,
    },
}

BODIES.update(PHASE08_BODIES)
