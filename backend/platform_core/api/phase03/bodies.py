"""PHASE_03 request bodies (contract 0.10.0-draft, step 03.4) as field specs of the shared validator.

They mirror the OpenAPI request schemas (``additionalProperties: false``; ``test_api_phase03_contract``
compares field names, required sets and constraints with docs/api/openapi-draft.yaml). Dimensions are decimal
TEXT (``^[0-9]{1,9}(\\.[0-9]{1,3})?$``), never a JSON number (no float rounding of a millimetre); the engine
checks them again (``DIMENSION_FORMAT``).
"""

from __future__ import annotations

from typing import Final

from ..phase01.common import BODIES, REASON, F

DECIMAL_TEXT: Final = r"^[0-9]{1,9}(\.[0-9]{1,3})?$"
CLICHE_CODE: Final = r"^[A-Za-z0-9][A-Za-z0-9-]{0,31}$"
TOOL_KINDS: Final = ("DIE", "CLICHE", "JIG", "SKIVING")
PURPOSES: Final = ("PATTERN", "DIE", "JIG", "SKIVING", "CLICHE_PLACEMENT", "OTHER")
APPROVABLE_PURPOSES: Final = ("PATTERN", "DIE", "JIG", "SKIVING")
MATERIALS: Final = ("WOOD", "METAL")
DECISIONS: Final = ("APPROVE", "REJECT")
NOTE: Final = F("str", max_len=1000)
DIM: Final = F("str", nullable=True, pattern=DECIMAL_TEXT)
UUID_NULL: Final = F("uuid", nullable=True)
CHANGE_REASON: Final = F("str", max_len=1000)
ITEM_KINDS: Final = ("PATTERN_DXF", "DIE_REVISION", "CLICHE_REVISION", "JIG_REVISION", "SKIVING_REVISION")
ECR_TARGETS: Final = (
    "DIE_REVISION",
    "CLICHE_REVISION",
    "JIG_REVISION",
    "SKIVING_REVISION",
    "TECHNICAL_PACKAGE",
    "DXF_ARTIFACT",
)

PHASE03_BODIES: Final[dict[str, dict[str, F]]] = {
    "EmptyRequest": {},
    "OptionalDecisionNoteRequest": {"note": NOTE},
    # ------------------------------------------------------------------------------------------- DXF
    "DxfArtifactCreateRequest": {
        "document_revision_id": F("uuid", required=True),
        "purpose": F("str", choices=PURPOSES),
        "style_revision_id": UUID_NULL,
    },
    "DxfApproveRequest": {
        "purpose": F("str", choices=APPROVABLE_PURPOSES),
        "style_revision_id": F("uuid"),
    },
    "ExtractionRunCreateRequest": {"rule_version": F("str", min_len=1, max_len=32)},
    # ------------------------------------------------------------------------------------- candidates
    "NewDieProposal": {
        "die_name": F("str", min_len=1, max_len=200),
        "material": F("str", required=True, choices=MATERIALS),
        "product_id": UUID_NULL,
        "description_fa": F("str", max_len=2000),
    },
    "DieCandidateTriageRequest": {
        "decision": F(
            "str", required=True, choices=("REJECT", "NEEDS_INFO", "MATCH_EXISTING", "PROPOSE_NEW")
        ),
        "die_id": UUID_NULL,
        "new_die": F("obj", nested="NewDieProposal", nullable=True),
        "reason": NOTE,
    },
    "TrackerLinkCreateRequest": {"die_id": F("uuid", required=True)},
    "TrackerLinkDecisionRequest": {
        "decision": F("str", required=True, choices=("CONFIRMED", "REJECTED", "REVOKED")),
        "reason": NOTE,
    },
    # ------------------------------------------------------------------------------------------- dies
    "DieCreateRequest": {
        "die_name": F("str", required=True, min_len=1, max_len=200),
        "material": F("str", required=True, choices=MATERIALS),
        "product_id": UUID_NULL,
        "description_fa": F("str", max_len=2000),
    },
    "DieRevisionCreateRequest": {
        "change_reason": CHANGE_REASON,
        "dxf_artifact_id": UUID_NULL,
        "length_mm": DIM,
        "width_mm": DIM,
        "tolerance_mm": DIM,
        "geometry_fingerprint": F("str", max_len=64),
    },
    "DieCompatibilityCreateRequest": {
        "product_id": F("uuid", required=True),
        "style_id": UUID_NULL,
        "style_revision_id": UUID_NULL,
        "note": NOTE,
    },
    "DieCodeValidateRequest": {"code": F("str", required=True, min_len=1, max_len=64)},
    # ------------------------------------------ die-code rule (DEC-071 (b) PROVISIONAL: MFA API, no page)
    "DieCodeTypeSegmentInput": {
        "product_type_id": F("uuid", required=True),
        "type_segment": F("str", required=True, pattern=r"^[0-9]{2}$"),
    },
    "DieCodeRuleCreateRequest": {
        "prefix_segment": F("str", required=True, pattern=r"^[0-9]{4}$"),
        "seq_scope": F("str", required=True, choices=("PRODUCT",)),
        "type_segments": F(
            "objlist", required=True, nested="DieCodeTypeSegmentInput", min_items=1, max_items=100
        ),
        "source_workbook_sha256": F("str", required=True, pattern=r"^[0-9a-f]{64}$"),
    },
    "DieCodeRuleGoldenRunRequest": {"import_batch_id": F("uuid", required=True)},
    # ---------------------------------------------------------------------------------------- cliches
    "ClicheCreateRequest": {
        "cliche_code": F("str", required=True, pattern=CLICHE_CODE),
        "brand_label": F("str", required=True, min_len=1, max_len=200),
        "brand_id": UUID_NULL,
        "abbreviation": F("str", max_len=32),
        "model_label": F("str", max_len=200),
        "size_label": F("str", max_len=64),
        "length_cm": DIM,
        "width_cm": DIM,
    },
    "ClicheRevisionCreateRequest": {
        "change_reason": CHANGE_REASON,
        "artwork_document_revision_id": UUID_NULL,
        "placement_dxf_artifact_id": UUID_NULL,
        "placement_note": F("str", max_len=2000),
        "print_colour_ref": F("str", max_len=100),
        "length_cm": DIM,
        "width_cm": DIM,
    },
    "ClicheArtworkDecisionRequest": {
        "decision": F("str", required=True, choices=DECISIONS),
        "note": NOTE,
        "evidence_document_revision_id": UUID_NULL,
    },
    "ClicheNewCode": {
        "cliche_id": F("uuid", required=True),
        "cliche_code": F("str", required=True, pattern=CLICHE_CODE),
    },
    "ClicheConflictResolveRequest": {
        "resolution": F("str", required=True, choices=("KEEP_AS_SEPARATE", "ONE_IS_CORRECT", "DATA_ERROR")),
        "new_codes": F("objlist", nested="ClicheNewCode", max_items=50),
        "note": NOTE,
    },
    # ------------------------------------------------------------------------------------- jig, skiving
    "JigCreateRequest": {
        "style_revision_id": F("uuid", required=True),
        "jig_type": F("str", required=True, min_len=1, max_len=64),
        "name_fa": F("str", required=True, min_len=1, max_len=200),
    },
    "JigRevisionCreateRequest": {
        "change_reason": CHANGE_REASON,
        "dxf_artifact_id": UUID_NULL,
        "pattern_dxf_artifact_id": UUID_NULL,
    },
    "SkivingPlanCreateRequest": {
        "style_revision_id": F("uuid", required=True),
        "piece_label": F("str", required=True, min_len=1, max_len=100),
        "material_ref": F("str", max_len=100),
    },
    "SkivingRegionInput": {
        "region_label": F("str", max_len=100),
        "edge_ref": F("str", max_len=100),
        "skiving_kind": F("str", max_len=64),
        "target_f_label": F("str", nullable=True, max_len=16),
        "target_thickness_mm": DIM,
        "width_mm": F("str", required=True, pattern=DECIMAL_TEXT),
        "machine_ref": F("str", max_len=100),
        "direction": F("str", max_len=64),
        "reason": NOTE,
    },
    "SkivingRevisionCreateRequest": {
        "change_reason": CHANGE_REASON,
        "dxf_artifact_id": UUID_NULL,
        "regions": F("objlist", required=True, nested="SkivingRegionInput", min_items=1, max_items=200),
    },
    # ---------------------------------------------------------------------------------- change requests
    "EngineeringChangeCreateRequest": {
        "target_kind": F("str", required=True, choices=ECR_TARGETS),
        "target_id": F("uuid", required=True),
        "reason": F("str", required=True, min_len=3, max_len=1000),
        "proposed_effectivity": F("str", max_len=1000),
    },
    "EngineeringChangeDecisionRequest": {
        "decision": F("str", required=True, choices=DECISIONS),
        "reason": NOTE,
    },
    # --------------------------------------------------------------------------------------- packages
    "TechnicalPackageCreateRequest": {"style_revision_id": F("uuid", required=True)},
    "PackageItemCreateRequest": {
        "item_kind": F("str", required=True, choices=ITEM_KINDS),
        "ref_id": F("uuid", required=True),
    },
    # ------------------------------------------------------------------------------------ fabrication
    "ToolFabricationRequestCreate": {
        "tool_kind": F("str", required=True, choices=TOOL_KINDS),
        "revision_id": F("uuid", required=True),
        "need_type": F("str", required=True, choices=("NEW", "ADDITIONAL_COPY", "REPAIR")),
        "quantity": F("int", required=True, minimum=1, maximum=999),
        "needed_by": F("date", nullable=True),
        "similar_check_note": F("str", max_len=2000),
    },
    "FabricationAcceptRequest": {"supplier_ref": F("str", max_len=200), "note": NOTE},
    "FabricationFollowUpRequest": {"note": F("str", required=True, min_len=3, max_len=2000)},
    "SupplierPromiseRequest": {
        "promised_date": F("date", required=True),
        "supplier_ref": F("str", max_len=200),
        "note": NOTE,
    },
    "ConfirmFitRequest": {"tool_instance_id": F("uuid", required=True)},
    # --------------------------------------------------------------------------------------- toolroom
    "ToolReceiptRequest": {
        "fabrication_request_id": F("uuid", required=True),
        "received_quantity": F("int", required=True, minimum=1, maximum=999),
        "quarantined_quantity": F("int", minimum=0, maximum=999),
        "location_id": F("uuid", required=True),
        "physical_tags": F("strlist", max_items=999, item_pattern=r"^\S(.*\S)?$", item_max_len=64),
        "note": NOTE,
    },
    "ToolMoveRequest": {
        "movement_kind": F("str", required=True, choices=("MOVE", "ISSUE", "RETURN")),
        "to_location_id": UUID_NULL,
        "serial_id": UUID_NULL,
        "reason": NOTE,
    },
    "ToolInspectionRequest": {
        "result_condition": F(
            "str",
            required=True,
            choices=("AVAILABLE", "UNDER_REPAIR", "MISSING", "SCRAPPED"),
        ),
        "reason": REASON,
        "location_id": UUID_NULL,
    },
}

for _name, _spec in PHASE03_BODIES.items():
    assert _name not in BODIES or _name == "EmptyRequest", _name  # never replace a PHASE_01/02 spec
    BODIES[_name] = _spec
