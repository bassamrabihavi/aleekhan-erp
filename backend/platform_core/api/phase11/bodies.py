"""PHASE_11 request bodies as field specs of the shared validator (step 11.4).

They mirror the request schemas of ``docs/api/planned/phase-11.yaml`` (``additionalProperties: false``;
``test_api_phase11_contract`` compares names, required sets and constraints). The engine checks the content
again. Figures of a rule and of the cost ceiling are TEXT, never a JSON number.
"""

from __future__ import annotations

from typing import Final

from platform_core.schema_common import DECISION_ID_PATTERN, MODULE_PATTERN, SYSTEM_KEY_PATTERN

from ..phase01.common import BODIES, F

GROUPS: Final = (
    "PLANNING",
    "QUALITY",
    "SUPPLY",
    "WAREHOUSE",
    "PRODUCTION",
    "CODING",
    "COSTING",
    "PLATFORM",
)
VALUE_TYPES: Final = ("DECIMAL", "INTEGER", "BOOLEAN", "TEXT", "ENUM", "DATE")
OPERATORS: Final = (
    "LITERAL",
    "VARIABLE",
    "ADD",
    "SUBTRACT",
    "MULTIPLY",
    "DIVIDE",
    "MIN",
    "MAX",
    "ROUND",
    "EQ",
    "NE",
    "LT",
    "LTE",
    "GT",
    "GTE",
    "AND",
    "OR",
    "NOT",
    "IF",
)
TOOLS: Final = (
    "order_lookup",
    "serial_lookup",
    "serial_tracking",
    "commitment_status",
    "planning_overview",
    "capacity_available",
    "machine_downtime",
    "stock_availability",
    "material_gap_status",
    "production_status",
)
AMOUNT: Final = r"^[0-9]{1,18}(\.[0-9]{1,6})?$"
ENTITY_SCOPE: Final = r"^[a-z][a-z0-9_]{0,63}$"
REASON: Final = F("str", required=True, min_len=3, max_len=500)
WHY: Final = F("str", required=True, min_len=1, max_len=500)  # draft and create requests
KEY: Final = F("str", required=True, pattern=SYSTEM_KEY_PATTERN)
LABEL: Final = F("str", required=True, min_len=1, max_len=200)
UOM: Final = F("str", nullable=True, max_len=32)
UOM_REQ: Final = F("str", required=True, nullable=True, max_len=32)
MONEY: Final = F("str", required=True, max_len=32, pattern=AMOUNT)

PHASE11_BODIES: Final[dict[str, dict[str, F]]] = {
    # ---------------------------------------------------------------------------- rules (page 47)
    "RuleScope": {
        "level": F("str", required=True, choices=("FACTORY", "UNIT", "LINE", "PRODUCT", "STYLE")),
        "entity_id": F("uuid", required=True, nullable=True),
    },
    "RuleExpression": {
        "op": F("str", required=True, choices=OPERATORS),
        "literal": F("str", nullable=True, max_len=100),
        "variable": F("str", nullable=True, max_len=64),
        "uom": UOM,
        "args": F("objlist", nested="RuleExpression", max_items=16),
    },
    "RuleInput": {
        "key": KEY,
        "value_type": F("str", required=True, choices=VALUE_TYPES),
        "uom": UOM_REQ,
    },
    "RuleCreateRequest": {
        "rule_key": KEY,
        "group": F("str", required=True, choices=GROUPS),
        "label_fa": LABEL,
        "owner_module": F("str", required=True, pattern=MODULE_PATTERN),
        "decision_id": F("str", required=True, pattern=DECISION_ID_PATTERN),
        "reason": WHY,
    },
    "RuleRevisionDraftRequest": {
        "scope": F("obj", required=True, nested="RuleScope"),
        "inputs": F("objlist", required=True, nested="RuleInput", max_items=32),
        "expression": F("obj", required=True, nested="RuleExpression"),
        "result_type": F("str", required=True, choices=VALUE_TYPES),
        "result_uom": UOM_REQ,
        "effective_from": F("ts", required=True),
        "reason": WHY,
    },
    "RuleRevisionUpdateRequest": {
        "scope": F("obj", nested="RuleScope"),
        "inputs": F("objlist", nested="RuleInput", max_items=32),
        "expression": F("obj", nested="RuleExpression"),
        "result_type": F("str", choices=VALUE_TYPES),
        "result_uom": UOM,
        "effective_from": F("ts"),
        "reason": WHY,
    },
    "RuleGoldenCase": {
        "case_no": F("int", required=True, minimum=1),
        "inputs": F("map", required=True),
        "expected": F("str", required=True, max_len=100),
        "source_ref": LABEL,
    },
    "RuleGoldenCasesRequest": {
        "cases": F("objlist", required=True, nested="RuleGoldenCase", min_items=1, max_items=100)
    },
    "RuleRollbackRequest": {"target_revision_id": F("uuid", required=True), "reason": REASON},
    # ---------------------------------------------------------------------------- fields, layouts (page 42)
    "DynamicFieldOptionsRequest": {
        "allowed_values": F("strlist", nullable=True, max_items=200, item_max_len=100),
        "reference_scope": F("str", nullable=True, pattern=ENTITY_SCOPE),
        "reason": REASON,
    },
    "FormLayoutCreateRequest": {
        "entity_scope": F("str", required=True, pattern=ENTITY_SCOPE),
        "label_fa": LABEL,
        "reason": WHY,
    },
    "LayoutField": {
        "field_key": KEY,
        "zone_key": KEY,
        "display_order": F("int", required=True, minimum=1, maximum=500),
        "required": F("bool", required=True),
        "required_if": F("obj", required=True, nullable=True, nested="RuleExpression"),
        "access": F("str", required=True, choices=("HIDDEN", "READ_ONLY", "EDITABLE")),
    },
    "FormLayoutDraftRequest": {
        "fields": F("objlist", required=True, nested="LayoutField", max_items=200),
        "effective_from": F("ts", required=True),
        "reason": WHY,
    },
    "FormLayoutUpdateRequest": {
        "fields": F("objlist", nested="LayoutField", max_items=200),
        "effective_from": F("ts"),
        "reason": WHY,
    },
    "LayoutRollbackRequest": {"target_revision_id": F("uuid", required=True), "reason": REASON},
    "DynamicFieldValue": {"field_key": KEY, "value": F("str", required=True, nullable=True, max_len=2000)},
    "LayoutPreviewRequest": {
        "values": F("objlist", required=True, nested="DynamicFieldValue", max_items=200)
    },
    "DynamicFieldValuesUpdate": {
        "values": F("objlist", required=True, nested="DynamicFieldValue", min_items=1, max_items=200),
        "reason": F("str", min_len=1, max_len=500),
    },
    # ---------------------------------------------------------------------------- assistant (page 45)
    "AiConversationCreateRequest": {"title": LABEL},
    "AiQuestionRequest": {"question": F("str", required=True, min_len=1, max_len=4000)},
    "AiProposalCreateRequest": {
        "text": F("str", required=True, min_len=1, max_len=4000),
        "target_page": F("int", nullable=True, minimum=1, maximum=52),
    },
    "AiEnableRequest": {
        "provider_key": KEY,
        "text_retention_days": F("int", required=True, minimum=1, maximum=3650),
        "reason": REASON,
    },
    "AiToolPermissionProposal": {
        "tool_key": F("str", required=True, choices=TOOLS),
        "role_code": KEY,
        "max_security_class": F("str", required=True, choices=("S0", "S1", "S2")),
        "reason": REASON,
    },
    "AiBudgetUpdateRequest": {
        "period": F("str", required=True, choices=("DAY", "MONTH")),
        "month_calendar": F("str", nullable=True, choices=("JALALI", "GREGORIAN")),
        "ceiling_amount": MONEY,
        "currency": F("str", required=True, pattern=r"^[A-Z]{3}$"),
        "input_price": MONEY,
        "output_price": MONEY,
        "tariff_unit_tokens": F("int", required=True, minimum=1, maximum=2147483647),
        "reason": REASON,
    },
}

BODIES.update(PHASE11_BODIES)
