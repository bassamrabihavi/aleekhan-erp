"""PHASE_10 request bodies (``docs/api/phase10-planned.yaml``, 10.4) as field specs of the shared validator.

They equal the request schemas of the contract (tested). They are not registered in ``BODIES``: only
``common.read_body`` uses them, which keeps typed text out of its refusals. Money and pay are decimal text,
never a JSON number; the engine checks every value again."""

from __future__ import annotations

from typing import Final

from platform_core.analytics.metrics import MAX_NAMES, MAX_QUERY_DIMENSIONS
from platform_core.costing.models import PriceBasis, RateKind
from platform_core.costing.policy import OVERHEAD_DRIVER
from platform_core.hr.models import TrainingResult
from platform_core.planning.common import CODE_PATTERN
from platform_core.schema_common import ENTITY_TYPE_PATTERN, SYSTEM_KEY_PATTERN

from ..phase01.common import F
from ..phase06.bodies import UOM_REQ

MONEY: Final = r"^(0|[1-9][0-9]{0,17})(\.[0-9]{1,4})?$"
# TECHNICAL: costing.pure.MAX_AMOUNT and MAX_QUANTITY
LIMITED_MONEY: Final = r"^((0|[1-9][0-9]{0,8})(\.[0-9]{1,4})?|1000000000(\.0{1,4})?)$"
QUANTITY: Final = r"^([1-9][0-9]{0,6}|10000000)$"
UUID: Final = F("uuid")
UUID_REQ: Final = F("uuid", required=True)
DATE: Final = F("date")
DATE_REQ: Final = F("date", required=True)
TEXT: Final = F("str", required=True, min_len=1, max_len=2000)
NAME: Final = F("str", required=True, min_len=1, max_len=128)
KEY: Final = F("str", required=True, pattern=SYSTEM_KEY_PATTERN)
MONEY_REQ: Final = F("str", required=True, pattern=MONEY)
DECISION: Final = F("str", required=True, choices=("APPROVE", "REJECT"))
_OFFER: Final = {
    "estimate_id": UUID_REQ,
    "unit_price_rial": MONEY_REQ,
    "margin_basis": TEXT,
    "valid_until": DATE,
}

PHASE10_BODIES: Final[dict[str, dict[str, F]]] = {
    "CostRateCardCreateRequest": {
        "code": F("str", required=True, pattern=CODE_PATTERN),
        "name_fa": NAME,
        "kind": F("str", required=True, choices=tuple(RateKind.values)),
        "resource_class_id": UUID,
        "overhead_driver": F("str", choices=(OVERHEAD_DRIVER,)),
    },
    "CostRateRevisionProposeRequest": {
        "labour_rate_run_id": UUID,
        "amount_rial": F("str", pattern=LIMITED_MONEY),
        "effective_from": DATE_REQ,
        "reason": TEXT,
    },
    "DecisionRequest": {"decision": DECISION, "note": TEXT},
    "MaterialPriceProposeRequest": {
        "material_id": UUID_REQ,
        "uom_id": UOM_REQ,
        "basis": F("str", required=True, choices=tuple(PriceBasis.values)),
        "amount_rial": F("str", required=True, pattern=LIMITED_MONEY),
        "effective_from": DATE_REQ,
        "reason": TEXT,
        "valid_until": DATE,
        "supplier_id": UUID,
    },
    "EstimateCreateRequest": {
        "style_revision_id": UUID_REQ,
        "bom_revision_id": UUID_REQ,
        "opc_revision_id": UUID_REQ,
        "quantity": F("str", required=True, pattern=QUANTITY),
        "as_of": DATE_REQ,
    },
    "EstimateReviewRequest": {"note": TEXT},
    "QuoteCreateRequest": {"customer_id": UUID_REQ, **_OFFER},
    "QuoteRevisionCreateRequest": _OFFER,
    "QuoteIssueRequest": {"valid_until": DATE_REQ, "note": TEXT},
    "LongReasonRequest": {"reason": TEXT},
    "SkillAssessmentProposeRequest": {
        "skill_validity_id": UUID_REQ,
        "level": F("int", required=True, minimum=1, maximum=5),
        "assessed_on": DATE_REQ,
        "review_due": DATE,
    },
    "CertificateCreateRequest": {
        "member_id": UUID_REQ,
        "resource_class_id": UUID_REQ,
        "title": NAME,
        "issued_on": DATE_REQ,
        "valid_until": DATE,
        "document_id": UUID,
    },
    "TrainingRecordCreateRequest": {
        "member_id": UUID_REQ,
        "title": NAME,
        "started_on": DATE_REQ,
        "result": F("str", required=True, choices=tuple(TrainingResult.values)),
        "ended_on": DATE,
        "document_id": UUID,
    },
    "TrainingRecordCompleteRequest": {
        "result": F("str", required=True, choices=("PASSED", "NOT_PASSED")),
        "ended_on": DATE_REQ,
        "document_id": UUID,
    },
    "LabourRateRunCreateRequest": {"resource_class_id": UUID_REQ, "as_of": DATE_REQ},
    "PayChangeRequestCreateRequest": {
        "member_id": UUID_REQ,
        "proposed_salary_value": MONEY_REQ,
        "effective_from": DATE_REQ,
        "reason": TEXT,
    },
    "PayChangeCancellationRequest": {"reason": TEXT},
    "PurposeRequest": {"purpose": TEXT},
    "MetricRevisionProposeRequest": {
        "metric_code": KEY,
        "name_fa": NAME,
        "formula_key": KEY,
        "formula_text": TEXT,
        "unit": F("str", required=True, min_len=1, max_len=64),
        "required_sources": F(
            "strlist", required=True, min_items=1, max_items=MAX_NAMES, item_pattern=ENTITY_TYPE_PATTERN
        ),
        "allowed_dimensions": F(
            "strlist", required=True, max_items=MAX_NAMES, item_pattern=ENTITY_TYPE_PATTERN
        ),
        "owner_unit": NAME,
    },
    "MetricQueryRequest": {
        "metric_code": KEY,
        "period_from": DATE_REQ,
        "period_to": DATE_REQ,
        "dimensions": F("strlist", max_items=MAX_QUERY_DIMENSIONS, item_pattern=ENTITY_TYPE_PATTERN),
    },
}
