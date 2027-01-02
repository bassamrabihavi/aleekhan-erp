"""PHASE_04 request bodies (contract 0.12.0-draft, step 04.4) as field specs of the shared validator.

They mirror the OpenAPI request schemas (``additionalProperties: false``; ``test_api_phase04_contract``
compares field names, required sets and constraints with docs/api/openapi-draft.yaml). Quantities, rates and
seconds are decimal TEXT (``DecimalText``), never a JSON number; the engine checks them again
(``QUANTITY_FORMAT``).
UUID lists are checked item by item in the views (``uuids``).
"""

from __future__ import annotations

from typing import Final

from ..phase01.common import BODIES, F

PHASE04_BODIES: Final[dict[str, dict[str, F]]] = {
    "AnomalyFlagRequest": {
        "reason": F("str", required=True, min_len=3, max_len=1000),
        "request_exclusion": F("bool", required=True),
    },
    "BomAttributeValueCreateRequest": {
        "kind": F("str", required=True, choices=("COLOUR", "FINISH", "PRINT_TYPE")),
        "label_fa": F("str", required=True, min_len=1, max_len=100),
        "legacy_texts": F("strlist", max_items=50, item_max_len=200),
    },
    "BomAttributeValueUpdateRequest": {
        "label_fa": F("str", min_len=1, max_len=100),
        "legacy_texts": F("strlist", max_items=50, item_max_len=200),
        "status": F("str", choices=("ACTIVE", "RETIRED")),
    },
    "BomImportApplyRequest": {
        "target_style_revision_id": F("uuid", required=True),
        "change_reason": F("str", required=True, min_len=3, max_len=1000),
    },
    "BomImportCreateRequest": {
        "document_revision_id": F("uuid", required=True),
        "target_style_revision_id": F("uuid", nullable=True),
    },
    "BomLineCreateRequest": {
        "node_id": F("uuid", required=True),
        "role_code": F("str", required=True, max_len=32, pattern=r"^[A-Z][A-Z0-9_]{1,31}$"),
        "display_order": F("int", minimum=1),
        "material_id": F("uuid", nullable=True),
        "material_text_raw": F("str", max_len=300),
        "colour_id": F("uuid", nullable=True),
        "finish_id": F("uuid", nullable=True),
        "print_type_id": F("uuid", nullable=True),
        "net_qty": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "qty_uom": F("str", nullable=True, min_len=1, max_len=16),
        "waste_rate": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "waste_source": F("str", required=True, choices=("RULE", "LINE", "UNKNOWN")),
        "waste_rule_revision_id": F("uuid", nullable=True),
        "waste_reason": F("str", max_len=1000),
        "usage_location": F("str", max_len=200),
        "required_grade_text": F("str", max_len=100),
        "alternative_set_label": F("str", max_len=60),
    },
    "BomLineOrderRequest": {
        "node_id": F("uuid", required=True),
        "role_code": F("str", required=True, max_len=32, pattern=r"^[A-Z][A-Z0-9_]{1,31}$"),
        "bom_line_ids": F("strlist", required=True, max_items=500, min_items=1),
    },
    "BomLineUpdateRequest": {
        "material_id": F("uuid", nullable=True),
        "material_text_raw": F("str", max_len=300),
        "colour_id": F("uuid", nullable=True),
        "finish_id": F("uuid", nullable=True),
        "print_type_id": F("uuid", nullable=True),
        "net_qty": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "qty_uom": F("str", nullable=True, min_len=1, max_len=16),
        "waste_rate": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "waste_source": F("str", choices=("RULE", "LINE", "UNKNOWN")),
        "waste_rule_revision_id": F("uuid", nullable=True),
        "waste_reason": F("str", max_len=1000),
        "usage_location": F("str", max_len=200),
        "required_grade_text": F("str", max_len=100),
        "alternative_set_label": F("str", max_len=60),
    },
    "BomNodeCreateRequest": {
        "parent_node_id": F("uuid", required=True),
        "node_kind": F("str", required=True, choices=("ASSEMBLY", "PART")),
        "name_fa": F("str", required=True, min_len=1, max_len=200),
        "qty_per_parent": F("str", required=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "qty_uom": F("str", required=True, min_len=1, max_len=16),
        "sort_order": F("int", minimum=0),
        "pattern_dxf_artifact_id": F("uuid", nullable=True),
        "die_revision_id": F("uuid", nullable=True),
        "skiving_plan_id": F("uuid", nullable=True),
        "cut_qty_per_unit": F("int", nullable=True, minimum=1),
        "mirror": F("str", choices=("NONE", "PAIR_LEFT_RIGHT")),
        "crop_direction": F("str", max_len=60),
        "print_type_id": F("uuid", nullable=True),
        "cut_mix_label": F("str", max_len=60),
    },
    "BomNodeUpdateRequest": {
        "name_fa": F("str", min_len=1, max_len=200),
        "qty_per_parent": F("str", max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "qty_uom": F("str", min_len=1, max_len=16),
        "sort_order": F("int", minimum=0),
        "pattern_dxf_artifact_id": F("uuid", nullable=True),
        "die_revision_id": F("uuid", nullable=True),
        "skiving_plan_id": F("uuid", nullable=True),
        "cut_qty_per_unit": F("int", nullable=True, minimum=1),
        "mirror": F("str", choices=("NONE", "PAIR_LEFT_RIGHT")),
        "crop_direction": F("str", max_len=60),
        "print_type_id": F("uuid", nullable=True),
        "cut_mix_label": F("str", max_len=60),
    },
    "BomRevisionCreateRequest": {
        "style_revision_id": F("uuid", required=True),
        "origin": F("str", required=True, choices=("MANUAL", "COPY")),
        "copy_from_bom_revision_id": F("uuid", nullable=True),
        "change_reason": F("str", max_len=1000),
        "note": F("str", max_len=2000),
    },
    "BomRevisionUpdateRequest": {
        "note": F("str", max_len=2000),
        "change_reason": F("str", min_len=3, max_len=1000),
    },
    "ExclusionDecisionRequest": {
        "decision": F("str", required=True, choices=("APPROVED", "REJECTED")),
        "reason": F("str", required=True, min_len=3, max_len=1000),
    },
    "MaterialAliasCreateRequest": {
        "alias_text_raw": F("str", required=True, min_len=1, max_len=200),
        "material_id": F("uuid", required=True),
        "reason": F("str", required=True, min_len=3, max_len=1000),
    },
    "MaterialMatchRequest": {
        "text": F("str", required=True, min_len=1, max_len=300),
        "limit": F("int", minimum=1, maximum=20),
    },
    "MaterialRoleCreateRequest": {
        "code": F("str", required=True, pattern=r"^[A-Z][A-Z0-9_]{1,31}$"),
        "label_fa": F("str", required=True, min_len=1, max_len=60),
        "display_prefix_fa": F("str", max_len=30),
        "sort_order": F("int", minimum=0, maximum=9999),
    },
    "MaterialRoleUpdateRequest": {
        "label_fa": F("str", min_len=1, max_len=60),
        "display_prefix_fa": F("str", max_len=30),
        "sort_order": F("int", minimum=0, maximum=9999),
        "status": F("str", choices=("ACTIVE", "RETIRED")),
    },
    "OpcApproveRequest": {
        "note": F("str", max_len=1000),
        "shoe_route_confirmed": F("bool"),
    },
    "OpcDependencyCreateRequest": {
        "predecessor_id": F("uuid", required=True),
        "successor_id": F("uuid", required=True),
        "kind": F("str", choices=("FINISH_START",)),
    },
    "OpcOperationCreateRequest": {
        "seq_label": F("str", required=True, min_len=1, max_len=16),
        "operation_template_id": F("uuid", nullable=True),
        "title_fa": F("str", required=True, min_len=1, max_len=200),
        "op_kind": F("str", required=True, choices=("MANUAL", "MACHINE", "WAIT", "QC", "SETUP")),
        "output_uom": F("str", choices=("PIECE", "PAIR")),
        "optional": F("bool"),
        "alternative_group": F("str", nullable=True, max_len=32),
        "min_persons": F("int", minimum=0),
        "max_persons": F("int", minimum=0),
        "bom_node_id": F("uuid", nullable=True),
        "quality_gate": F("bool"),
    },
    "OpcOperationUpdateRequest": {
        "seq_label": F("str", min_len=1, max_len=16),
        "title_fa": F("str", min_len=1, max_len=200),
        "op_kind": F("str", choices=("MANUAL", "MACHINE", "WAIT", "QC", "SETUP")),
        "optional": F("bool"),
        "alternative_group": F("str", nullable=True, max_len=32),
        "min_persons": F("int", minimum=0),
        "max_persons": F("int", minimum=0),
        "bom_node_id": F("uuid", nullable=True),
        "quality_gate": F("bool"),
    },
    "OpcResourceRequirementCreateRequest": {
        "resource_class_id": F("uuid", required=True),
        "quantity": F("int", required=True, minimum=1),
        "concurrent": F("bool"),
        "die_revision_id": F("uuid", nullable=True),
        "jig_revision_id": F("uuid", nullable=True),
        "cliche_revision_id": F("uuid", nullable=True),
    },
    "OpcRevisionCreateRequest": {
        "style_revision_id": F("uuid", required=True),
        "copy_from_opc_revision_id": F("uuid", nullable=True),
        "operation_template_ids": F("strlist", max_items=200),
        "change_reason": F("str", max_len=1000),
    },
    "OperationTemplateCreateRequest": {
        "family": F("str", required=True, choices=("BAG", "SHOE", "BELT", "POCKET")),
        "operation_code": F("str", required=True, max_len=16, pattern=r"^[A-Z]{2,5}-[0-9]{3}$"),
        "title_fa": F("str", required=True, min_len=1, max_len=200),
        "route_stage": F("str", max_len=60),
        "op_kind": F("str", required=True, choices=("MANUAL", "MACHINE", "WAIT", "QC", "SETUP")),
        "optional": F("bool"),
        "provenance": F("str", required=True, choices=("LEGACY_ROUTE", "CONDITIONAL", "PROPOSED")),
        "legacy_aliases": F("strlist", max_items=50, item_max_len=200),
        "change_reason": F("str", required=True, min_len=3, max_len=1000),
    },
    "OperationTemplateUpdateRequest": {
        "title_fa": F("str", min_len=1, max_len=200),
        "route_stage": F("str", max_len=60),
        "op_kind": F("str", choices=("MANUAL", "MACHINE", "WAIT", "QC", "SETUP")),
        "optional": F("bool"),
        "legacy_aliases": F("strlist", max_items=50, item_max_len=200),
    },
    "ProductionSheetIssueRequest": {
        "serial_id": F("uuid", required=True),
        "form_code": F("str", required=True, min_len=1, max_len=32),
    },
    "ProductionSheetPreviewRequest": {
        "serial_id": F("uuid", required=True),
        "form_code": F("str", required=True, min_len=1, max_len=32),
    },
    "ResourceClassCreateRequest": {
        "kind": F("str", required=True, choices=("SKILL", "MACHINE_CLASS", "TOOL_KIND", "RACK")),
        "code": F("str", required=True, max_len=32, pattern=r"^[A-Z][A-Z0-9_]{1,31}$"),
        "label_fa": F("str", required=True, min_len=1, max_len=100),
    },
    "ResourceClassUpdateRequest": {
        "label_fa": F("str", min_len=1, max_len=100),
        "status": F("str", choices=("ACTIVE", "RETIRED")),
    },
    "TimeObservationCorrectedValues": {
        "start_utc": F("ts"),
        "end_utc": F("ts"),
        "quantity_input": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "quantity_good": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "quantity_scrap": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "person_active_seconds": F(
            "strlist", max_items=20, item_pattern=r"^-?[0-9]+(\.[0-9]+)?$", item_max_len=32
        ),
        "machine_busy_seconds": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "waiting_seconds": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "setup_seconds": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "batch_size": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
    },
    "TimeObservationCorrectionRequest": {
        "corrected": F("obj", required=True, nested="TimeObservationCorrectedValues"),
        "reason": F("str", required=True, min_len=3, max_len=1000),
    },
    "TimeObservationFields": {
        "observation_kind": F(
            "str",
            required=True,
            choices=(
                "REPETITIVE_UNIT",
                "BATCH",
                "SETUP",
                "MANUAL",
                "MACHINE_ACTIVE",
                "WAIT",
                "REWORK",
                "SCRAP",
                "DOWNTIME",
            ),
        ),
        "reason_code": F("str", nullable=True, max_len=32),
        "start_utc": F("ts", required=True),
        "end_utc": F("ts", required=True),
        "quantity_input": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "quantity_good": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "quantity_scrap": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "person_active_seconds": F(
            "strlist", max_items=20, item_pattern=r"^-?[0-9]+(\.[0-9]+)?$", item_max_len=32
        ),
        "skill_status": F("str", choices=("UNKNOWN", "TRAINED", "LEARNER")),
        "machine_busy_seconds": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "waiting_seconds": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "setup_seconds": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "batch_ref": F("str", nullable=True, max_len=64),
        "batch_size": F("str", nullable=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "machine_ref": F("str", nullable=True, max_len=64),
        "condition_note": F("str", max_len=1000),
        "source_hash": F("str", nullable=True, pattern=r"^[0-9a-f]{64}$"),
        "operator_no": F("int", nullable=True, minimum=1, maximum=99),
    },
    "StyleTimeGroupCreateRequest": {
        "group_code": F("str", required=True, min_len=2, max_len=32, pattern=r"^[A-Z][A-Z0-9_-]{1,31}$"),
        "name_fa": F("str", required=True, min_len=1, max_len=200),
        "style_ids": F("strlist", required=True, min_items=2, max_items=200),
        "change_reason": F("str", max_len=1000),
    },
    "TimePolicyAllowanceRow": {
        "condition": F("str", required=True, min_len=1, max_len=200),
        "fraction": F("str", required=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
    },
    "TimePolicyCreateRequest": {
        "sampling_rule": F("map"),
        "centre_method": F("str", nullable=True, choices=("MEDIAN", "TRIMMED_MEAN")),
        "rating_method": F("str", min_len=1, max_len=64),
        "allowance_basis": F("str", nullable=True, choices=("PCT_OF_BASIC", "PCT_OF_STANDARD")),
        "allowance_rows": F("objlist", max_items=100, nested="TimePolicyAllowanceRow"),
        "impact_rules": F("map"),
        "change_reason": F("str", required=True, min_len=3, max_len=1000),
        "decision_id": F("str", pattern=r"^DEC-[0-9]{3}$"),
    },
    "TimeStandardApproveRequest": {
        "note": F("str", max_len=1000),
        "policy_revision_id": F("uuid", nullable=True),
    },
    "TimeStandardDraftRequest": {
        "time_study_id": F("uuid", required=True),
        "method_key": F("str", required=True, min_len=1, max_len=64),
        "change_reason": F("str", required=True, min_len=3, max_len=1000),
        "allowance_class": F("str", required=True, choices=("SEATED", "STANDING", "HEAVY_OR_HOT")),
        "basis": F("str", choices=("MEASURED", "ESTIMATE")),
    },
    "TimeStandardRevalidationRequest": {
        "reason": F("str", required=True, min_len=3, max_len=500),
        # MATERIAL is accepted by the schema and always refused by the engine (DEC-011 item 8:
        # MATERIAL_CHANGE_NEEDS_NO_RESTUDY), so the caller learns why
        "cause": F(
            "str",
            required=True,
            choices=("MACHINE_OR_TOOL", "METHOD", "PERSON_COUNT", "PART_SHAPE", "MATERIAL"),
        ),
    },
    "TimeStandardPublishRequest": {
        "effective_from_utc": F("ts", nullable=True),
    },
    "TimeStudyCreateRequest": {
        "opc_operation_id": F("uuid", required=True),
        "purpose": F("str", required=True, min_len=3, max_len=500),
        "observation_type": F(
            "str",
            required=True,
            choices=("REPETITIVE_UNIT", "BATCH", "SETUP", "MANUAL", "MACHINE_ACTIVE", "WAIT"),
        ),
        "method_text": F("str", min_len=3, max_len=1000),
        "resource_config": F("obj", nested="TimeStudyResourceConfig"),
        "planned_sample_note": F("str", max_len=500),
        "observer_ids": F("strlist", required=True, max_items=20, min_items=1),
    },
    "TimeStudyResourceConfig": {
        "persons": F("int", minimum=0, maximum=99),
        "machine_class_id": F("uuid", nullable=True),
        "tool_refs": F("strlist", max_items=20),
    },
    "TimeStudyUpdateRequest": {
        "purpose": F("str", min_len=3, max_len=500),
        "method_text": F("str", min_len=3, max_len=1000),
        "planned_sample_note": F("str", max_len=500),
        "observer_ids": F("strlist", max_items=20),
    },
    "UomConversionCreateRequest": {
        "from_uom": F("str", required=True, min_len=1, max_len=16),
        "to_uom": F("str", required=True, min_len=1, max_len=16),
        "factor": F("str", required=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "material_id": F("uuid", nullable=True),
        "basis_note": F("str", required=True, min_len=3, max_len=500),
    },
    "WasteRuleCreateRequest": {
        "waste_rule_id": F("uuid", nullable=True),
        "scope_kind": F("str", required=True, choices=("ROLE", "MATERIAL_KIND", "MATERIAL")),
        "scope_ref": F("str", required=True, min_len=1, max_len=64),
        "waste_rate": F("str", required=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "reason": F("str", required=True, min_len=3, max_len=1000),
    },
}

BODIES.update(PHASE04_BODIES)
