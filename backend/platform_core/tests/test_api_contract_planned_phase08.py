"""Rules for the PHASE_08 operations PLANNED in docs/api/planned/phase-08.yaml (step 08.1, work-ahead).

PHASE_08 is not formally started; the file is a standalone draft, merged into ``openapi-draft.yaml`` later.
Static tests only (no database). They pin what 08.4 may not weaken:

* the document is a valid OpenAPI 3.1 document, has no duplicate mapping key and collides with nothing in
  ``openapi-draft.yaml`` (paths, operation ids, component names; shared components are equal copies);
* every operation needs the session and a proposed ``quality.*`` permission; writes carry ``Idempotency-Key``
  and actions / PATCH ``If-Match``; approvals and releases need fresh MFA;
* operations whose rule is open name DEC-019 or an N8 proposal and declare 409; operations that need PHASE_07
  say so;
* no price / cost / salary field, no operation that writes warehouse stock or the production ledger;
* no grade criterion, defect code or sample size is shipped (no default / example value in a schema);
* an NCR is CLOSED only with evidence and a verification (QC-03), required and actual grade are separate
  (QC-01), a hold on a release record blocks shipping (QC-02).
"""

from __future__ import annotations

import functools
import itertools
import re
from pathlib import Path
from typing import Any

import yaml
from openapi_schema_validator import OAS31Validator, oas31_format_checker
from openapi_spec_validator import validate

from . import openapi_contract as oc

PLANNED_PATH: Path = oc.REPO_ROOT / "docs" / "api" / "planned" / "phase-08.yaml"
STEP = "08.4"
OPERATION_COUNT = 116
PATH_COUNT = 91
ROUTED_OPERATION_COUNT = 113
ROUTED_PATH_COUNT = 88
# without a service to answer them
KEPT_PLANNED = {
    "getEffectiveQualitySpec",
    "getQualitySummary",
    "listQualityActivity",
}
PERMISSION = re.compile(r"^quality\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
MUTATING = {"post", "patch", "put", "delete"}
SUB_COLLECTIONS = {
    "revisions",
    "measurements",
    "defects",
    "capa-actions",
    "blocked-goods-dispositions",
    "files",
}
BUILD_ORDERS = {"INDEPENDENT", "WAITS_PHASE_06", "WAITS_PHASE_07", "WAITS_PHASE_09"}
DEC_019 = {"DEC-019"}
REQUIRED_BLOCKS = {
    "getEffectiveQualitySpec": DEC_019,
}
# DEC-019 is asked in seven questions; Q1 (same or higher ships, lower needs a permit), Q2 for products
# (A+ > A > B > C) and Q3 (criteria per customer only) are decided; the material grade list of Q2 is open.
Q1 = "DEC-019-Q1"
Q2 = "DEC-019-Q2"
Q3 = "DEC-019-Q3"
Q6 = "DEC-019-Q6"  # a permit for a lower grade: quality and commercial manager, consent of the customer
OPEN_QUESTIONS = {
    "getEffectiveQualitySpec": {"DEC-019-Q5"},
}
USES_Q1 = {
    "decideQcDisposition",
    "correctReleaseRecord",
    "decideReturnDisposition",
    "approveDeviationPermit",
    "getReleaseStatus",
    "getGradeAllowance",
}
# these operations give a grade: they wait for the approved standard of that customer, not for a decision
NEEDS_CUSTOMER_STANDARD = {
    "proposeActualGrades",
    "decideQcDisposition",
    "correctReleaseRecord",
    "decideReturnDisposition",
}
USES_Q3 = NEEDS_CUSTOMER_STANDARD | {"approveQualitySpecRevision", "getEffectiveQualitySpec"}
REQUIRED_PENDING = {
    "approveDeviationPermit": {"N8-8"},
}
WAITS_PHASE_07 = {
    "uploadDispositionFile",
    "uploadReleaseRecordFile",
    "uploadProductHoldFile",
    "startProductInspection",
    "getActualGrades",
    "proposeActualGrades",
    "decideQcDisposition",
    "getQcDisposition",
    "reverseQcDisposition",
    "listSubmissionsForInspection",
    "listProductHolds",
    "applyProductHold",
    "getProductHold",
    "releaseProductHold",
    "listReleaseRecords",
    "getReleaseRecord",
    "withdrawReleaseRecord",
    "correctReleaseRecord",
    "getReleaseStatus",
    "getGradeAllowance",
    "listReleaseRecordFiles",
    "downloadReleaseRecordFile",
    "listProductHoldFiles",
    "downloadProductHoldFile",
    "listQcDispositionFiles",
    "downloadQcDispositionFile",
}
WAITS_PHASE_09 = {
    "listReturnReinspections",
    "getReturnReinspection",
    "startReturnInspection",
    "decideReturnDisposition",
    "listBlockedGoodsDispositions",
    "decideBlockedGoods",
    "getBlockedGoodsDisposition",
    "endBlockedGoodsDisposition",
}
# the inspection table itself is created by the migration that needs the PHASE_06 lots (REV-1203)
WAITS_PHASE_06 = {
    "startIncomingInspection",
    "decideIncomingInspection",
    "listInspections",
    "getInspection",
    "listInspectionMeasurements",
    "recordInspectionMeasurement",
    "listInspectionDefects",
    "recordInspectionDefect",
    "attachInspectionEvidence",
    "listInspectionFiles",
    "downloadInspectionFile",
    "uploadInspectionFile",
    "submitInspection",
    "cancelInspection",
}
MFA_PERMISSIONS = {
    "quality.grade.approve",
    "quality.spec.approve",
    "quality.sample_plan.approve",
    "quality.defect.approve",
    "quality.incoming_inspection.decide",
    "quality.qc_disposition.decide",
    "quality.qc_disposition.reverse",
    "quality.product_hold.release",
    "quality.release_record.withdraw",
    "quality.release_record.correct",
    "quality.ncr.approve_action",
    "quality.ncr.verify",
    "quality.ncr.close",
    "quality.capa.verify_effectiveness",
    "quality.deviation.approve",
    "quality.deviation.revoke",
}
FORBIDDEN_PROPERTY = re.compile(
    r"(^|_)(cost|price|prices|tax|vat|salary|wage|payroll|rial|toman|amount|discount|phone|address)(_|$)",
    re.IGNORECASE,
)
# names of PHASE_06 stock postings and PHASE_07 ledger postings that must not appear as a PHASE_08 write
STOCK_OR_LEDGER_WORD = re.compile(
    r"(stock|receipt|issue(?!d)|reserv|separat|ledger|transfer|dispatch|ship|scrap|bundle)", re.IGNORECASE
)
UUID_A = "11111111-1111-4111-8111-111111111111"
UUID_B = "22222222-2222-4222-8222-222222222222"
NOW = "2026-12-22T10:00:00Z"


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _no_duplicates(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    seen: set[Any] = set()
    for key_node, _value in node.value:
        key = loader.construct_object(key_node, deep=True)
        assert key not in seen, f"duplicate key {key!r} at line {key_node.start_mark.line + 1}"
        seen.add(key)
    return loader.construct_mapping(node, deep=True)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


@functools.cache
def spec() -> dict[str, Any]:
    with PLANNED_PATH.open(encoding="utf-8") as fh:
        doc: dict[str, Any] = yaml.load(fh, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass
    return doc


def operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (path, method, item[method])
        for path, item in spec()["paths"].items()
        for method in oc.HTTP_METHODS
        if method in item
    ]


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in operations()}


def _schemas() -> dict[str, Any]:
    schemas: dict[str, Any] = spec()["components"]["schemas"]
    return schemas


def _conv() -> dict[str, Any]:
    conv: dict[str, Any] = spec()["x-aleekhan-conventions"]["planned_phase08"]
    return conv


def _param_refs(op: dict[str, Any]) -> set[str]:
    return {p["$ref"].rsplit("/", 1)[-1] for p in op["parameters"] if "$ref" in p}


def _marker(name: str) -> dict[str, set[str]]:
    return {op_id: set(op[name]) for op_id, op in _ops().items() if name in op}


def _valid(schema: str, body: dict[str, Any]) -> bool:
    validator = OAS31Validator(
        {"$ref": f"#/components/schemas/{schema}", "components": spec()["components"]},
        format_checker=oas31_format_checker,
    )
    return bool(validator.is_valid(body))


# ------------------------------------------------------------------------------------------- document
def test_document_is_valid_openapi_31_planned_and_labelled_as_work_ahead() -> None:
    validate(spec())
    assert spec()["openapi"] == "3.1.0"
    assert "NOT formally started" in spec()["info"]["description"]
    assert "NOT formally started" in _conv()["work_ahead"]
    assert len(operations()) == OPERATION_COUNT == _conv()["operation_count"]
    assert len(spec()["paths"]) == PATH_COUNT == _conv()["path_count"]
    for path, item in spec()["paths"].items():
        assert path.startswith("/quality/"), path
        assert item["x-aleekhan-status"] in ("planned", oc.WORK_AHEAD["08"].value), path
        assert item["x-aleekhan-step"] == STEP, path
    assert {t for _p, _m, op in operations() for t in op["tags"]} == set(_conv()["tags"])


def test_everything_with_a_service_is_routed_ahead_and_the_others_say_why_not() -> None:
    routed = [o for o in operations() if o[0] in oc.work_ahead_paths("08")]
    assert len(routed) == ROUTED_OPERATION_COUNT == _conv()["routed_operation_count"]
    assert len(oc.work_ahead_paths("08")) == ROUTED_PATH_COUNT
    for path, _method, op in operations():
        if path in oc.work_ahead_paths("08"):
            assert "ROUTED as work-ahead" in op["description"], op["operationId"]
        else:
            assert len(spec()["paths"][path]["x-aleekhan-planned-reason"]) > 40, path
    assert KEPT_PLANNED == {
        op["operationId"] for p, _m, op in operations() if p not in oc.work_ahead_paths("08")
    }


def test_nothing_collides_with_the_main_contract() -> None:
    main = oc.spec()
    assert not set(spec()["paths"]) & set(main["paths"])
    ids = [op["operationId"] for _p, _m, op in operations()]
    assert len(ids) == len(set(ids))
    assert not set(ids) & {op["operationId"] for _p, _m, op in oc.operations()}
    assert not {t["name"] for t in spec()["tags"]} & {t["name"] for t in main["tags"]}
    shared = spec()["x-aleekhan-conventions"]["shared_components"]
    for section, components in spec()["components"].items():
        both = set(components) & set(main["components"][section])
        assert both == set(shared[section]), section  # listed, so the merge can drop the copies
        for name in both:
            assert components[name] == main["components"][section][name], (section, name)


# ------------------------------------------------------------------------------------------- access
def test_every_operation_needs_the_session_and_a_proposed_permission() -> None:
    assert spec()["security"] == [{"sessionCookie": []}]
    used = set()
    for path, _method, op in operations():
        op_id = op["operationId"]
        assert "security" not in op, op_id  # never public
        assert PERMISSION.match(op["x-aleekhan-permission"]), op_id
        used.add(op["x-aleekhan-permission"])
        # N8-1 is decided: the routed ones are in the matrix; the others have none before their step
        routed = op["description"].startswith("ROUTED")
        marks = (
            any(f"matrix {v}" in op["description"] for v in ("8.0", "8.1")),
            "not granted before its step" in op["description"],
        )
        assert marks == (routed, not routed) and "N8-1 decided" in op["description"], op_id
        assert {"401", "403", "429"} <= set(op["responses"]), op_id
        if "{" in path:
            assert "404" in op["responses"], op_id  # out of scope = 404 (BOLA/IDOR)
    assert used == set(_conv()["permissions"])


def test_writes_are_idempotent_and_actions_carry_if_match() -> None:
    assert _conv()["side_effect_free_operations"] == []
    assert set(_conv()["sub_collections"]) == SUB_COLLECTIONS
    for path, method, op in operations():
        op_id, refs = op["operationId"], _param_refs(op)
        assert method not in ("delete", "put"), op_id  # retire / cancel / revoke are audited actions
        if method not in MUTATING:
            assert "IdempotencyKey" not in refs, op_id
            continue
        assert "IdempotencyKey" in refs and op["requestBody"]["required"] is True, op_id
        assert {"400", "409", "422", "428"} <= set(op["responses"]), op_id
        last = path.rsplit("/", 1)[-1]
        if method == "patch" or ("{" in path and last not in SUB_COLLECTIONS):
            assert "IfMatch" in refs and "412" in op["responses"], op_id


def test_errors_are_structured_problems_and_reasons_use_existing_codes() -> None:
    for _path, _method, op in operations():
        for status, node in op["responses"].items():
            if not status.startswith("2"):
                name = node["$ref"].rsplit("/", 1)[-1]
                content = spec()["components"]["responses"][name]["content"]
                assert set(content) == {"application/problem+json"}, (op["operationId"], status)
    codes = set(_schemas()["ErrorCode"]["enum"])
    reasons = [r for group in _conv()["refusal_reasons"].values() for r in group]
    assert set(_conv()["refusal_reasons"]) <= codes
    assert len(reasons) == len(set(reasons)) and not set(reasons) & codes


def test_approvals_and_releases_need_fresh_mfa() -> None:
    flags: dict[str, set[bool]] = {}
    for op in _ops().values():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(op.get("x-aleekhan-mfa-step-up", False))
    assert all(len(f) == 1 for f in flags.values())
    assert {p for p, f in flags.items() if f == {True}} == MFA_PERMISSIONS == set(_conv()["mfa_permissions"])
    for op_id, op in _ops().items():
        if re.match(r"^(approve|decide|release|withdraw|correct|reverse|verify|close|revoke|reject)", op_id):
            assert op.get("x-aleekhan-mfa-step-up") is True, op_id


# ------------------------------------------------------------------------------------------- open rules
def test_blocked_and_pending_sets() -> None:
    assert _marker("x-aleekhan-blocked-by") == REQUIRED_BLOCKS
    assert _marker("x-aleekhan-pending-proposal") == REQUIRED_PENDING
    assert _marker("x-aleekhan-conditionally-blocked-by") == {
        # only the material list; DEC-096 (exact match) is APPROVED since 2026-12-24 04:33 UTC
        "decideIncomingInspection": DEC_019,
        "approveQualityGrade": DEC_019,
    }
    # DEC-015 is APPROVED since 2026-12-23 10:32 UTC
    assert _marker("x-aleekhan-provisional-by") == {} == _conv()["provisional_operations"]
    assert _conv()["decided_proposals"]["N8-4"].startswith("DEC-151, APPROVED by the employer")
    assert _conv()["incoming_inspection_rule"].startswith(
        "DEC-151, APPROVED by the employer (card, 2026-12-24"
    )
    assert "sample_size" not in _schemas()["IncomingInspectionCreateRequest"]["properties"]
    assert "PROVISIONAL" not in _ops()["approveDefectCode"]["description"]  # DEC-149 is APPROVED
    assert _conv()["decided_proposals"]["N8-2"].startswith("DEC-149, APPROVED by the employer")
    assert _conv()["decided_proposals"]["N8-5"].startswith(
        "DEC-150, APPROVED by the employer (card, 2026-12-24 04:36 UTC), option (a)"
    )
    open_questions = OPEN_QUESTIONS | {"approveQualityGrade": {"DEC-019-Q2-MATERIAL"}}
    assert _marker("x-aleekhan-open-questions") == open_questions
    assert OPEN_QUESTIONS.keys() == REQUIRED_BLOCKS.keys()
    assert not any({Q1, Q2, Q3, Q6} & q for q in open_questions.values())  # 16:46, 17:30, 19:55 UTC
    decided = {key: {Q1, Q2} for key in USES_Q1} | {
        "approveDeviationPermit": {Q1, Q6},
        "approveQualityGrade": {Q2},
        "proposeActualGrades": {Q2},
    }
    for op_id in USES_Q3:
        decided[op_id] = decided.get(op_id, set()) | {Q3}
    assert _marker("x-aleekhan-decided-questions") == decided
    assert {k: set(v) for k, v in _conv()["open_questions"].items()} == open_questions
    for key, expected in (
        ("blocked_by_decisions", REQUIRED_BLOCKS),
        ("pending_new_decisions", REQUIRED_PENDING),
    ):
        assert {k: set(v) for k, v in _conv()[key].items()} == expected
    for op_id in REQUIRED_BLOCKS.keys() | REQUIRED_PENDING.keys():
        op = _ops()[op_id]
        assert "409" in op["responses"] and "RULE_NOT_APPROVED" in op["description"], op_id


def test_build_order_marks_what_waits_for_other_phases() -> None:
    orders = {op_id: op["x-aleekhan-build-order"] for op_id, op in _ops().items()}
    assert set(orders.values()) == BUILD_ORDERS
    assert {o for o, v in orders.items() if v == "WAITS_PHASE_07"} == WAITS_PHASE_07
    assert {o for o, v in orders.items() if v == "WAITS_PHASE_06"} == WAITS_PHASE_06
    assert {o for o, v in orders.items() if v == "WAITS_PHASE_09"} == WAITS_PHASE_09
    # PHASE_07 is there; without PHASE_09 no goods return and none are in the store
    assert _marker("x-aleekhan-blocked-by-dependency") == {o: {"PHASE_09"} for o in WAITS_PHASE_09}
    assert {k: set(v) for k, v in _conv()["blocked_by_dependency"].items()} == {
        o: {"PHASE_09"} for o in WAITS_PHASE_09
    }


def test_a_product_is_counted_and_a_lot_is_measured() -> None:
    """One schema for both kinds of inspection: a field that the other kind has is there and null."""
    ins = _schemas()["Inspection"]
    assert set(ins["required"]) == set(ins["properties"]), "nothing is left out silently"
    assert ins["properties"]["inspected_quantity"]["type"] == ["integer", "null"]
    submit = _schemas()["InspectionSubmitRequest"]["properties"]
    assert {"inspected_quantity", "inspected_quantity_text", "written_result", "note"} == set(submit)
    entry = _schemas()["InspectionDefect"]["properties"]
    assert entry["quantity"]["type"] == ["integer", "null"] and "quantity_text" in entry
    assert "(DEC-156)" in submit["written_result"]["description"]


def test_scrap_is_confirmed_where_no_line_kind_says_it() -> None:
    for name in ("ReturnDispositionRequestPart", "BlockedGoodsDecisionRequest"):
        assert _schemas()[name]["properties"]["scrap_confirmed"]["type"] == "boolean", name


# ------------------------------------------------------------------------------------------- boundaries
def test_no_money_salary_or_contact_field_and_no_shipped_factory_value() -> None:
    def walk(node: Any, where: str) -> None:
        if isinstance(node, dict):
            for prop in node.get("properties", {}):
                assert not FORBIDDEN_PROPERTY.search(prop), (where, prop)
            if where not in spec()["x-aleekhan-conventions"]["shared_components"]["schemas"]:
                assert not {"default", "example", "examples"} & set(node), (
                    where
                )  # nothing invented as a value
            for value in node.values():
                walk(value, where)
        elif isinstance(node, list):
            for value in node:
                walk(value, where)

    for name, schema in _schemas().items():
        walk(schema, name)
    for op_id, op in _ops().items():
        for p in op["parameters"]:
            assert not FORBIDDEN_PROPERTY.search(p.get("name", "")), op_id


def test_no_operation_writes_warehouse_stock_or_the_production_ledger() -> None:
    for path, method, op in operations():
        if method in MUTATING:
            assert not STOCK_OR_LEDGER_WORD.search(path + " " + op["operationId"]), op["operationId"]
        assert not re.match(r"^/(warehouse|production|qa|fg|dispatch)/", path), path
    assert "writes no warehouse table" in _conv()["warehouse_rule"]
    assert "posts no production ledger entry" in _conv()["production_rule"]
    decide = _ops()["decideIncomingInspection"]
    assert "release_quality_hold" in decide["description"]
    body = _schemas()["IncomingInspectionDecisionRequest"]
    assert {"quality_hold_id", "quality_hold_row_version"} <= set(body["required"])
    assert not {p for p in body["properties"] if "quantity" in p or p.endswith("_qty")}
    # the ledger is written by the PHASE_07 service only; QC submissions are read only here
    assert "production.services.qc.apply_quality_disposition" in _conv()["production_rule"]
    assert "until 07.1 is reviewed" in _conv()["production_rule"]
    writes_submission = [o for p, m, o in operations() if m in MUTATING and "qc-submissions" in p]
    assert writes_submission == []


# ------------------------------------------------------------------------------------------- acceptance
def test_qc01_required_and_actual_grade_are_separate_and_the_rank_is_approved_data() -> None:
    schemas = _schemas()
    assert "Read-only" in schemas["RequiredGradeSnapshot"]["description"]
    for op_id, op in _ops().items():
        for body in op.get("requestBody", {}).get("content", {}).values():
            ref = body["schema"]["$ref"].rsplit("/", 1)[-1]
            assert not {"required_grade", "required_grade_text"} & set(schemas[ref]["properties"]), op_id
    rank = schemas["QualityGrade"]["properties"]["rank"]
    assert rank["type"] == ["integer", "null"] and "comparison refused" in rank["description"]
    assert "null for MATERIAL" in rank["description"]  # material lots stay with DEC-096
    assert "always means refuse" in schemas["QualityGrade"]["description"]
    permit = schemas["DeviationPermit"]
    assert {"serial_id", "quantity", "valid_from", "valid_to", "spec_revision_id"} <= set(permit["required"])


def test_a_standard_belongs_to_one_customer_and_nothing_is_a_fallback() -> None:
    """DEC-019 Q3 (employer card, 2026-12-22 19:55 UTC)."""
    rule = _conv()["customer_standard_rule"]
    assert (rule["scope"], rule["fallback"], rule["without_approved_standard"]) == (
        "CUSTOMER",
        "NONE",
        "refuse",
    )
    assert "PROPOSAL" in rule["narrowing"] and "never both" in rule["levels"]
    assert "19:55 UTC" in _conv()["decided_questions"][Q3]
    marked = {o for o, op in _ops().items() if op.get("x-aleekhan-needs-customer-standard") is True}
    assert marked == NEEDS_CUSTOMER_STANDARD
    for op_id in NEEDS_CUSTOMER_STANDARD:
        op = _ops()[op_id]
        assert "NO_APPROVED_SPEC" in op["description"] and "409" in op["responses"], op_id
        assert "no general or family standard to fall back on" in op["description"], op_id
    spec_schema = _schemas()["QualitySpec"]
    assert "customer_id" in spec_schema["required"]
    name = "QualitySpecCreateRequest"
    body = {"code": "SYN-1", "title_fa": "synthetic", "subject": "PRODUCT", "customer_id": UUID_A}
    # DECIDED (employer, card 2026-12-23 04:32 UTC): one factory standard per material, for all customers
    of_material = _conv()["material_standard_rule"]
    assert (of_material["status"], of_material["scope"]) == ("DECIDED", "FACTORY")
    assert "2026-12-23 04:32 UTC" in of_material["source"]
    assert (of_material["unique_per"], of_material["customer_id"]) == ("material_id", "null")
    assert rule["applies_to"] == "PRODUCT"
    material = {**body, "subject": "MATERIAL", "material_id": UUID_B, "customer_id": None}
    assert (
        _valid(name, body) and _valid(name, {**body, "product_class_id": UUID_B}) and _valid(name, material)
    )
    for bad in (
        {k: v for k, v in body.items() if k != "customer_id"},
        {**body, "customer_id": None},
        {**body, "material_id": UUID_B},
        {**body, "subject": "MATERIAL"},
        {**material, "customer_id": UUID_A},
        {**material, "material_id": None},
        {**material, "product_class_id": UUID_B},
    ):
        assert not _valid(name, bad), bad


def test_qc01_same_or_higher_ships_and_lower_needs_a_permit() -> None:
    schemas = _schemas()
    assert "same grade or higher ships freely" in _conv()["decided_questions"][Q1]
    assert "Material lots stay with DEC-096" in _conv()["decided_questions"][Q1]
    assert schemas["GradeVerdict"]["enum"] == ["ALLOWED_SAME_OR_HIGHER", "ALLOWED_BY_PERMIT", "REFUSED"]
    required = set(schemas["GradeAllowance"]["required"])
    assert {"verdict", "allowed_quantity", "permit_remaining_quantity", "refusal"} <= required
    op = _ops()["getGradeAllowance"]
    asked = {p["name"] for p in op["parameters"] if p.get("required") is True}
    assert asked == {"serial_id", "grade_id"} and "Fail closed" in op["description"]


# ---- one permit match rule for release, pick and dispatch (REV-1201)
def _matches(permit: dict[str, Any], facts: dict[str, Any], conditions: list[dict[str, Any]]) -> bool:
    """Reads the rule of the contract; a missing fact refuses. The 08.3 engine must agree."""
    for rule in conditions:
        value = permit[rule["permit"]]
        if "equals" in rule:
            ok = value == rule["equals"]
        elif "equals_fact" in rule:
            ok = value is not None and value == facts[rule["equals_fact"]]
        elif "null_or_equals_fact" in rule:
            ok = value is None or value == facts[rule["null_or_equals_fact"]]
        elif "not_after_fact" in rule:
            ok = value <= facts[rule["not_after_fact"]]
        else:
            ok = value > facts[rule["after_fact"]]
        if not ok:
            return False
    return True


def test_a_permit_covers_only_its_own_grade_kind_serial_revision_and_window() -> None:
    rule = _conv()["permit_match_rule"]
    assert rule["applies_to"] == ["release", "pick", "dispatch"] and rule["missing_fact"] == "refuse"
    assert "exactly its accepted grade" in rule["grades_between"]
    facts = {
        "serial_id": "S1",
        "unit": "PIECE",
        "actual_grade_id": "G-low",
        "order_required_grade_id": "G-high",
        "pinned_spec_revision_id": "R1",
        "serial_technical_package_id": "P1",
        "now": "2026-01-15",
    }
    permit = {
        "kind": "GRADE_DIFFERENCE",
        "state": "APPROVED",
        "serial_id": "S1",
        "unit": "PIECE",
        "accepted_grade_id": "G-low",
        "required_grade_id": "G-high",
        "spec_revision_id": "R1",
        "technical_package_id": None,
        "valid_from": "2026-01-01",
        "valid_to": "2026-02-01",
    }
    assert set(permit) <= set(_schemas()["DeviationPermit"]["properties"])
    assert _matches(permit, facts, rule["conditions"])
    other_kinds = [k for k in _schemas()["DeviationKind"]["enum"] if k != "GRADE_DIFFERENCE"]
    other_states = [k for k in _schemas()["DeviationState"]["enum"] if k != "APPROVED"]
    wrong = [{"kind": k} for k in other_kinds] + [{"state": k} for k in other_states]
    wrong += [
        {"accepted_grade_id": "G-middle"},  # a grade between the two is not covered
        {"accepted_grade_id": "G-lowest"},
        {"accepted_grade_id": None},
        {"required_grade_id": "G-other"},
        {"serial_id": "S2"},
        {"unit": "PAIR"},
        {"spec_revision_id": "R2"},
        {"technical_package_id": "P2"},
        {"valid_from": "2026-01-16"},
        {"valid_to": "2026-01-15"},
    ]
    for change in wrong:
        assert not _matches({**permit, **change}, facts, rule["conditions"]), change
    for fact in ("actual_grade_id", "order_required_grade_id"):
        assert not _matches(permit, {**facts, fact: None}, rule["conditions"]), fact
    for op_id in (
        "decideQcDisposition",
        "correctReleaseRecord",
        "decideReturnDisposition",
        "getGradeAllowance",
    ):
        assert "permit_match_rule" in _ops()[op_id]["description"], op_id


def _permit_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "kind": "GRADE_DIFFERENCE",
        "serial_id": UUID_A,
        "required_grade_id": UUID_A,
        "accepted_grade_id": UUID_B,
        "spec_revision_id": UUID_A,
        "quantity": 1,
        "valid_from": NOW,
        "valid_to": NOW,
        "justification_fa": "synthetic",
    }
    return {k: v for k, v in (body | over).items() if v != "ABSENT"}


def test_a_permit_names_its_grades_and_its_revision() -> None:
    name = "DeviationPermitCreateRequest"
    assert _valid(name, _permit_body())
    assert _valid(name, _permit_body(spec_revision_id=None, technical_package_id=UUID_A))
    other = {"kind": "APPEARANCE_CHANGE", "required_grade_id": None, "accepted_grade_id": None}
    assert _valid(name, _permit_body(**other))
    for bad in (
        {"accepted_grade_id": "ABSENT"},
        {"accepted_grade_id": None},
        {"required_grade_id": "ABSENT"},
        {"required_grade_id": None},
        {"spec_revision_id": "ABSENT"},
        {"spec_revision_id": None, "technical_package_id": None},
        {**other, "spec_revision_id": "ABSENT"},
        {"kind": "APPEARANCE_CHANGE"},  # only a grade permit may name grades
    ):
        assert not _valid(name, _permit_body(**bad)), bad
    # the stored permit follows the same rules, so no reader has to guess
    assert _schemas()["DeviationPermit"]["allOf"] == _schemas()[name]["allOf"]
    update = "DeviationPermitUpdateRequest"
    assert _valid(update, {"quantity": 2})
    for change in ({"accepted_grade_id": None}, {"spec_revision_id": None, "technical_package_id": None}):
        assert not _valid(update, change), change


def test_product_grades_are_the_four_the_employer_decided_and_still_need_an_approval() -> None:
    grades = _conv()["decided_product_grades"]
    assert grades["highest_first"] == ["A+", "A", "B", "C"] and "17:30 UTC" in grades["source"]
    assert grades["material_list"] == "OPEN"  # never defaulted
    approve = _ops()["approveQualityGrade"]
    assert "409" in approve["responses"] and approve["x-aleekhan-mfa-step-up"] is True
    assert "Approving a grade of the material list answers 409" in approve["description"]
    assert "x-aleekhan-blocked-by" not in approve
    assert "nothing is active before its approval" in _schemas()["QualityGrade"]["description"]


def test_quality_uses_the_lock_order_of_production_and_finished_goods() -> None:
    assert _conv()["lock_order"] == [
        "work_batch",
        "qc_release_record",
        "deviation_permit",
        "stock_balance",
    ]
    booking = _conv()["permit_use_rule"]
    assert "once per shipment with all its lines" in booking and "ascending id" in booking


def test_dispositions_name_their_source_and_hold_is_not_final() -> None:
    schemas = _schemas()
    assert schemas["QcDispositionKind"]["enum"] == ["RELEASED", "REWORK", "HOLD", "SCRAP"]
    assert "HOLD is not final" in schemas["QcDispositionKind"]["description"]
    assert schemas["DispositionSource"]["enum"] == ["UNDECIDED", "HELD"]
    assert (
        "undecided + released + rework + scrap + held = submitted"
        in (schemas["InspectionSubmission"]["description"])
    )
    submission = schemas["InspectionSubmission"]["properties"]
    for name in ("released", "rework", "scrap", "held", "undecided"):
        assert submission[f"{name}_quantity"]["type"] == "integer"
    assert submission["origin"]["enum"] == ["FIRST", "REWORK"]
    assert {"ledger_entry_id", "parent_submission_id", "submission_no", "batch_operation_id"} <= set(
        submission
    )
    line = {"kind": "SCRAP", "source": "HELD", "quantity": 1}
    assert _valid("QcDispositionRequest", {"lines": [line], "note": "synthetic"})
    for bad in ({"kind": "SCRAP", "quantity": 1}, {**line, "kind": "HOLD"}, {**line, "quantity": 0}):
        assert not _valid("QcDispositionRequest", {"lines": [bad], "note": "synthetic"})


def test_the_production_interface_is_the_one_of_phase_07() -> None:
    rule = _conv()["production_rule"]
    assert "(caller, *, qc_submission_id, disposition_id, lines [{outcome, source, qty, defect_code}]" in rule
    assert _conv()["event_types"]["consumed"] == [
        "production.qc_submission.submitted",
        "fg.stock.issued_blocked",
    ]
    assert "quality.disposition.recorded" in _conv()["event_types"]["published_for_other_phases"]
    # an intermediate quality gate must never create goods that the FG warehouse can receive
    submission = _schemas()["InspectionSubmission"]
    assert "is_final_gate" in submission["required"]
    assert submission["properties"]["is_final_gate"]["type"] == "boolean"  # never unknown
    assert "final quality gate only" in _ops()["decideQcDisposition"]["description"]
    calibration = set(_schemas()["InspectionMeasurement"]["properties"]["instrument_calibration"]["enum"])
    assert {"VALID", "EXPIRED", "NEVER_CALIBRATED", "FAILED", "NOT_VERIFIED"} <= calibration


def test_a_release_without_a_standard_gives_its_reason() -> None:
    """DEC-156, answered by the employer on 2026-12-30."""
    assert "without_standard_reason" in _schemas()["IncomingInspectionDecisionRequest"]["properties"]
    rule = _conv()["material_without_standard_rule"]
    assert rule.startswith("DEC-156, APPROVED by the employer (2026-12-30), option (b)")
    assert "PROVISIONAL" not in rule


def test_who_may_write_into_the_inspection_of_a_lot_and_who_registers_a_file() -> None:
    for name in ("recordInspectionMeasurement", "recordInspectionDefect", "attachInspectionEvidence"):
        assert "of a lot also needs qa.material_hold.read" in " ".join(_ops()[name]["description"].split())
    for name, owner in (("reverseQcDisposition", "quality_disposition"),
                        ("correctReleaseRecord", "quality_release_record")):  # fmt: skip
        text = " ".join(_ops()[name]["description"].split())
        assert "document_controller" in text and f"owner entity {owner}" in text


def test_customer_returns_are_inspected_again_into_a_new_marked_release() -> None:
    schemas = _schemas()
    request = schemas["ReturnReinspection"]
    assert {
        "return_id",
        "shipment_line_id",
        "receipt_id",
        "serial_id",
        "original_release_record_ids",
        "counted_quantity",
        "origin",
        "reason",
        "received_at",
    } <= set(request["required"])
    assert not {p for p in request["properties"] if re.search(r"customer|contact|name", p)}
    errors = ["DISPATCH_ENTRY_ERROR", "RECEIPT_ENTRY_ERROR"]
    assert schemas["ReturnOrigin"]["enum"] == ["REFUSED", "AFTER_ACCEPTANCE", *errors, "GRADE_ERROR"]
    # one of shipment line, receipt and wrongly graded release is named, by origin (PHASE_09 INV-09-14)
    body: dict[str, Any] = {
        "return_reinspection_id": UUID_A,
        "return_id": UUID_A,
        "state": "REQUESTED",
        "serial_id": UUID_A,
        "original_release_record_ids": [UUID_A],
        "counted_quantity": {"quantity": 1, "unit": "PIECE"},
        "reason": "synthetic",
        "received_at": NOW,
        "inspection_id": None,
        "disposition": None,
        "created_by": None,
        "created_at": NOW,
        "row_version": 1,
    }
    ids = ("shipment_line_id", "receipt_id", "graded_release_record_id")
    assert set(ids) <= set(request["required"])
    assert "shipped_quantities" in request["required"]
    for origin in schemas["ReturnOrigin"]["enum"]:
        named = {"RECEIPT_ENTRY_ERROR": ids[1], "GRADE_ERROR": ids[2]}.get(origin, ids[0])
        out = [{"release_record_id": UUID_A, "quantity": 1}]
        body["shipped_quantities"] = out if named == ids[0] else None  # exactly for goods that were shipped
        wrong = {**body, "shipped_quantities": None if named == ids[0] else out}
        assert not _valid(
            "ReturnReinspection", {**wrong, "origin": origin, **dict.fromkeys(ids), named: UUID_A}
        )
        for combination in itertools.product((None, UUID_A), repeat=3):
            given = dict(zip(ids, combination, strict=True))
            right = {k for k, v in given.items() if v} == {named}
            assert _valid("ReturnReinspection", {**body, "origin": origin, **given}) is right, (origin, given)
        many = {**dict.fromkeys(ids), named: UUID_A, "original_release_record_ids": [UUID_A, UUID_B]}
        assert _valid("ReturnReinspection", {**body, "origin": origin, **many}) is (named == ids[0]), origin
    assert schemas["ReinspectionOutcome"]["enum"] == ["RELEASED", "REWORK", "SCRAP"]
    assert "sum exactly to the counted quantity" in schemas["ReturnDisposition"]["description"]
    assert "customer_return_id" in schemas["ReleaseRecord"]["required"]
    assert "idempotent on return_id" in _conv()["return_rule"]
    # the request itself comes from the PHASE_09 service, not over HTTP
    assert [m for p, m, _o in operations() if "/return-reinspections" in p] == ["get", "get"]
    part = {"outcome": "SCRAP", "quantity": 1, "original_release_record_id": UUID_A}
    released = {**part, "outcome": "RELEASED", "grade_id": UUID_B}
    seen = {"note": "synthetic", "inspection_row_version": 1}  # the version of the inspection that was seen
    assert _valid("ReturnDispositionRequest", {"parts": [part, released], **seen})
    assert not _valid("ReturnDispositionRequest", {"parts": [part, released], "note": "synthetic"})
    for bad in (
        {**part, "outcome": "HOLD"},
        {**part, "outcome": "RELEASED"},  # no grade
        {**released, "grade_id": None},
        {**part, "grade_id": UUID_B},  # a grade on scrap
        {"outcome": "SCRAP", "quantity": 1},
    ):
        assert not _valid("ReturnDispositionRequest", {"parts": [bad], **seen})


class _PermitBook:
    """The arithmetic of ``permit_quantity_rule`` on synthetic figures; the 08.3 engine must agree."""

    def __init__(self, quantity: int) -> None:
        self.quantity = quantity
        self.releases: dict[str, int] = {}  # not withdrawn
        self.used: dict[str, int] = {}
        self.wrong_dispatch: dict[str, int] = {}  # given back
        self.wrong_receipt: dict[str, int] = {}  # given back

    @property
    def remaining(self) -> int:
        back = sum(self.wrong_dispatch.get(r, 0) + self.wrong_receipt.get(r, 0) for r in self.releases)
        return self.quantity - sum(self.releases.values()) + back

    def release(self, name: str, quantity: int) -> bool:
        if quantity > self.remaining:
            return False
        self.releases[name] = quantity
        return True

    def dispatch(self, name: str, quantity: int) -> bool:
        if self.used.get(name, 0) + quantity > self.releases.get(name, 0) - self.wrong_receipt.get(name, 0):
            return False
        self.used[name] = self.used.get(name, 0) + quantity
        return True


def test_one_formula_for_the_remaining_quantity_of_a_permit() -> None:
    rule = _conv()["permit_quantity_rule"]
    assert rule["remaining"] == (
        "quantity - sum of (quantity - given back) of the release records that name the permit and are not"
        " WITHDRAWN"
    )
    assert "remaining does not change" in rule["dispatch_effect"]
    # REV-1209: permit 20, release 10, dispatch 10, release 10 more is allowed; one more is not
    book = _PermitBook(20)
    assert book.release("r1", 10) and book.dispatch("r1", 10) and book.remaining == 10
    assert book.release("r2", 10) and book.remaining == 0
    assert not book.release("r3", 1) and not book.dispatch("r1", 1)
    del book.releases["r2"]  # withdrawn: the room comes back
    assert book.release("r3", 10)
    # REV-1208: permit 10, all dispatched by mistake; 7 are counted back and released again, 3 did leave
    assert "counted quantity" in rule["give_back"] and "before the new release" in rule["give_back"]
    book = _PermitBook(10)
    assert book.release("r1", 10) and book.remaining == 0 and book.dispatch("r1", 10)
    assert not book.release("return", 7)  # an ordinary return, or a return that is not decided yet
    book.wrong_dispatch["r1"] = 7
    assert book.release("return", 7) and book.remaining == 0
    assert book.dispatch("return", 7) and not book.dispatch("r1", 1)
    # permit 10, received by mistake, 6 found: they move to the new release, the old one keeps 4
    book = _PermitBook(10)
    assert book.release("r1", 10)
    book.wrong_receipt["r1"] = 6
    assert book.release("return", 6) and not book.release("more", 1)
    assert not book.dispatch("r1", 5) and book.dispatch("r1", 4) and book.dispatch("return", 6)
    # so "used up" is a figure and no state that would stop the second departure
    assert set(_schemas()["DeviationState"]["enum"]) == {
        "DRAFT",
        "SUBMITTED",
        "APPROVED",
        "REJECTED",
        "EXPIRED",
        "REVOKED",
    }
    permit = _schemas()["DeviationPermit"]
    assert {"reserved_quantity", "remaining_quantity", "dispatched_quantity"} <= set(permit["required"])
    assert "consumed_quantity" not in permit["properties"]


def test_a_release_names_its_permit_and_the_system_never_chooses() -> None:
    assert _conv()["permit_quantity_rule"]["assignment"].startswith("EXPLICIT")
    schemas = _schemas()
    assert "deviation_permit_id" in schemas["ReleaseRecord"]["required"]
    assert "never picks one" in schemas["GradeAllowance"]["properties"]["permit_ids"]["description"]
    for op_id in ("decideQcDisposition", "correctReleaseRecord", "decideReturnDisposition"):
        assert "that the user names" in _ops()[op_id]["description"], op_id
    line = {"kind": "RELEASED", "source": "UNDECIDED", "quantity": 1, "grade_id": UUID_A}
    named = {**line, "deviation_permit_id": UUID_B}
    assert _valid("QcDispositionRequest", {"lines": [line, named], "note": "synthetic"})
    scrap = {"kind": "SCRAP", "source": "HELD", "quantity": 1, "deviation_permit_id": UUID_B}
    assert not _valid("QcDispositionRequest", {"lines": [scrap], "note": "synthetic"})
    part = {"outcome": "SCRAP", "quantity": 1, "original_release_record_id": UUID_A}
    released = {**part, "outcome": "RELEASED", "grade_id": UUID_B, "deviation_permit_id": UUID_A}
    seen = {"note": "synthetic", "inspection_row_version": 1}
    assert _valid("ReturnDispositionRequest", {"parts": [released], **seen})
    scrapped = {**part, "deviation_permit_id": UUID_A}
    assert not _valid("ReturnDispositionRequest", {"parts": [scrapped], **seen})


def test_every_release_has_a_work_batch_and_a_submission_names_its_source() -> None:
    assert "19:54 UTC" in _conv()["new_production_only_rule"]
    record = _schemas()["ReleaseRecord"]
    assert "work_batch_id" in record["required"]
    assert record["properties"]["work_batch_id"]["type"] == "string"  # never null
    submission = _schemas()["InspectionSubmission"]
    assert submission["properties"]["source_kind"]["enum"] == [
        "ORDER",
        "CUSTOMER_RETURN",
        "STORE_BLOCKED",
        "RECEIPT_REVERSED",
    ]
    assert {"source_kind", "source_id"} <= set(submission["required"])
    assert "customer_return_id" not in submission["properties"]
    # the two numbers alone (DEC-189): nothing that names the customer or the order
    assert {"batch_no", "serial_number"} <= set(submission["required"])
    assert not [k for k in submission["properties"] if "customer" in k or "order" in k]
    body: dict[str, Any] = dict.fromkeys(submission["properties"], UUID_A)
    body |= dict.fromkeys((k for k in body if k.endswith("_quantity")), 0)
    body |= {"is_final_gate": True, "submission_no": 1, "origin": "FIRST", "submitted_at": NOW}
    body |= {"submitted_quantity": {"quantity": 1, "unit": "PIECE"}, "parent_submission_id": None}
    body |= {"batch_no": None, "serial_number": None}
    assert _valid("InspectionSubmission", {**body, "source_kind": "ORDER", "source_id": None})
    assert not _valid("InspectionSubmission", {**body, "source_kind": "ORDER", "source_id": UUID_A})
    for kind in ("CUSTOMER_RETURN", "STORE_BLOCKED", "RECEIPT_REVERSED"):
        assert _valid("InspectionSubmission", {**body, "source_kind": kind, "source_id": UUID_A})
        assert not _valid("InspectionSubmission", {**body, "source_kind": kind, "source_id": None})


def test_permit_use_is_booked_once_per_departure() -> None:
    use = _schemas()["DeviationUse"]
    assert {"deviation_permit_id", "release_record_id", "shipment_line_id", "return_id", "kind"} <= set(
        use["required"]
    )
    row = {"use_id": UUID_A, "deviation_permit_id": UUID_A, "release_record_id": UUID_A, "quantity": 1,
           "used_at": NOW}  # fmt: skip
    out, back = (
        {"shipment_line_id": UUID_A, "return_id": None},
        {"shipment_line_id": None, "return_id": UUID_A},
    )
    assert _valid("DeviationUse", {**row, "kind": "USE", **out})
    assert _valid("DeviationUse", {**row, "kind": "GIVE_BACK", **back})
    assert _valid("DeviationUse", {**row, "kind": "GIVE_BACK", **back, "shipment_line_id": UUID_A})
    assert not _valid("DeviationUse", {**row, "kind": "USE", **back})
    assert not _valid("DeviationUse", {**row, "kind": "GIVE_BACK", **out})
    assert use["properties"]["kind"]["enum"] == ["USE", "GIVE_BACK"]
    rule = _conv()["permit_use_rule"]
    assert "Not covered = refused" in rule and "A dispatch is never reversed" in rule


def test_a_disposition_is_taken_back_only_as_a_whole() -> None:
    op = _ops()["reverseQcDisposition"]
    assert "reverse_quality_disposition" in op["description"] and "DISPOSITION_IN_USE" in op["description"]
    assert "reverseProductionEntry refuses QC entries" in _conv()["production_rule"]
    assert (
        "a correction keeps it" in _schemas()["ReleaseRecord"]["properties"]["disposition_id"]["description"]
    )
    # no way to name a line or a quantity: whole disposition only
    assert set(_schemas()["DispositionReverseRequest"]["properties"]) == {
        "reason",
        "evidence_document_revision_ids",
    }
    assert "withdrawn_release_record_ids" in _schemas()["DispositionReversal"]["required"]
    for op_id in ("withdrawReleaseRecord", "correctReleaseRecord"):
        assert "neither a notice nor a return of a wrong receipt" in _ops()[op_id]["description"], op_id


def test_goods_of_a_wrong_receipt_or_a_wrong_grade_follow_the_agreed_way() -> None:
    """Agreed with PHASE_07 and PHASE_09 on 2026-12-23 (discovery 4.2c)."""
    conv = _conv()
    notice = conv["return_notice_rule"]
    for part in ("return id, receipt id", "release record ids, received quantity", "a count of 0 sends none",
                 "RELEASE_RECORD_IN_USE, DISPOSITION_IN_USE"):  # fmt: skip
        assert part in notice, part
    for op_id in ("reverseQcDisposition", "withdrawReleaseRecord", "correctReleaseRecord"):
        assert "return_notice_rule" in _ops()[op_id]["description"], op_id
    wrong = conv["wrong_receipt_rule"]
    assert "the original qc_submission_id and the original disposition_id" in wrong
    assert "RECEIPT_REVERSED, source_id = our return disposition id" in wrong
    assert "source_receipt_id is set exactly for RECEIPT_REVERSED" in conv["production_rule"]
    assert "RECEIPT_REVERSED" in _ops()["decideReturnDisposition"]["description"]
    grade = conv["grade_error_rule"]
    assert "the receipt is not taken back" in grade and "ON_HOLD" in grade
    assert len(conv["wrong_receipt_open_points"]) == 1  # the only point still open


def test_blocked_goods_leave_the_store_only_on_a_quality_disposition() -> None:
    schemas = _schemas()
    record = schemas["BlockedGoodsDisposition"]
    assert {"blocked_goods_disposition_id", "release_record_id", "kind", "quantity"} <= set(
        record["required"]
    )
    assert schemas["BlockedGoodsKind"]["enum"] == ["REWORK", "SCRAP"]
    assert "stays ON_HOLD" in record["description"] and "Moves no stock" in record["description"]
    assert "BLOCKED_GOODS_STILL_OPEN" in _ops()["releaseProductHold"]["description"]
    assert "source_kind STORE_BLOCKED" in _ops()["decideBlockedGoods"]["description"]
    body = {"product_hold_id": UUID_A, "kind": "SCRAP", "quantity": 1, "reason": "synthetic"}
    assert _valid("BlockedGoodsDecisionRequest", body)
    for bad in ({**body, "quantity": 0}, {**body, "kind": "RELEASED"}):
        assert not _valid("BlockedGoodsDecisionRequest", bad)
    # REV-1341: another person ends the rest, with a reason, and nothing becomes usable by that
    end = _ops()["endBlockedGoodsDisposition"]["description"]
    assert "Nothing is booked" in end and "stays ON_HOLD" in end and "INTERIM" in end
    assert not _valid("BlockedGoodsEndRequest", {}) and _valid(
        "BlockedGoodsEndRequest", {"reason": "synthetic"}
    )
    assert schemas["BlockedGoodsState"]["enum"] == ["OPEN", "ISSUED", "ENDED"]
    # REV-1344
    assert "replaced_critical_defect_ids" in schemas["Inspection"]["required"]


def test_reworked_returns_come_back_as_a_first_submission_without_the_return_mark() -> None:
    mark = _schemas()["InspectionSubmission"]["properties"]["source_id"]
    assert "Submission 1" in mark["description"] and "does not carry the return mark" in mark["description"]
    assert (
        "open_returned_goods_rework(caller, *, source_kind CUSTOMER_RETURN | STORE_BLOCKED | RECEIPT_REVERSED"
        in (_conv()["production_rule"])
    )
    assert "counted quantity as returned_qty" in _ops()["decideReturnDisposition"]["description"]


def test_production_can_ask_whether_a_batch_or_lot_is_on_hold() -> None:
    rule = _conv()["hold_read_rule"]
    assert "quality.services.holds.quality_hold_state(caller, *" in rule and "UNKNOWN blocks" in rule
    assert "ON_HOLD only for a critical defect" in rule  # DEC-150: good pieces do not wait for bad ones
    assert "held units and an ACTIVE product hold stop only themselves" in rule


def test_release_record_is_immutable_with_one_grade_and_an_integer_quantity() -> None:
    schemas = _schemas()
    record = schemas["ReleaseRecord"]
    props = record["properties"]
    assert props["quantity"]["type"] == "integer" and props["quantity"]["minimum"] == 1
    assert props["grade_id"]["type"] == "string"  # exactly one, never null
    assert {"work_batch_id", "serial_id", "unit", "released_by", "released_at", "state"} <= set(
        record["required"]
    )
    assert schemas["ReleaseRecordState"]["enum"] == ["ACTIVE", "ON_HOLD", "WITHDRAWN"]
    writes = {
        op["operationId"] for p, m, op in operations() if m in MUTATING and p.startswith("/quality/release-r")
    }
    # records of their own, the release row keeps its content
    writes -= {"decideBlockedGoods", "uploadReleaseRecordFile"}
    assert writes == {"withdrawReleaseRecord", "correctReleaseRecord"}  # no edit, no direct create
    assert "sum exactly" in schemas["ReleaseRecordCorrectRequest"]["description"]
    for op_id in writes:  # goods already in the FG warehouse / shipped
        assert "RELEASE_RECORD_IN_USE" in _ops()[op_id]["description"], op_id


def test_qc02_a_hold_uses_the_lock_that_dispatch_takes() -> None:
    assert "same row lock (QC-02 race)" in _conv()["release_record_rule"]
    apply = _ops()["applyProductHold"]
    assert "row lock" in apply["description"] and "after FG receipt" in apply["summary"]
    # a restriction can always be added: no rule gate
    assert not {"x-aleekhan-blocked-by", "x-aleekhan-pending-proposal"} & set(apply)
    status = _schemas()["ReleaseStatus"]
    assert {"active_quantity", "on_hold_quantity", "submission_held_quantity"} <= set(status["required"])
    assert "Fail closed" in _ops()["getReleaseStatus"]["description"]


def test_qc03_closing_needs_evidence_and_verification() -> None:
    schemas = _schemas()
    assert schemas["NcrState"]["enum"] == [
        "OPEN",
        "CONTAINED",
        "INVESTIGATED",
        "ACTION_APPROVED",
        "VERIFIED",
        "CLOSED",
    ]
    good = {"note": "synthetic", "evidence_document_revision_ids": [UUID_A]}
    for name in ("NcrVerifyRequest", "CapaCompleteRequest"):
        assert _valid(name, good)
        assert not _valid(name, {**good, "evidence_document_revision_ids": []})
        assert not _valid(name, {"note": "synthetic"})
    assert _valid("NcrCloseRequest", {**good, "verification_acknowledged": True})
    for bad in (
        good,
        {**good, "verification_acknowledged": False},
        {"note": "synthetic", "verification_acknowledged": True},
        {**good, "evidence_document_revision_ids": [], "verification_acknowledged": True},
    ):
        assert not _valid("NcrCloseRequest", bad)
    assert (
        len({_ops()[o]["x-aleekhan-permission"] for o in ("approveNcrAction", "verifyNcr", "closeNcr")}) == 3
    )


def _may_verify(actions: list[dict[str, Any]], rule: dict[str, Any]) -> bool:
    answers = {a[rule["answer_field"]]: a for a in actions if a["state"] != "CANCELLED"}

    def settled(action: dict[str, Any]) -> bool:
        if action["state"] != rule["answered_state"]:
            return action["state"] in rule["settled_states"]
        end: dict[str, Any] | None = action
        while end is not None and end["state"] == rule["answered_state"]:
            end = answers.get(end["capa_action_id"])
        return end is not None and end["state"] == rule["answer_must_end_in"]

    effective = sum(a["state"] == "EFFECTIVE" for a in actions)
    return effective >= rule["minimum_effective"] and all(settled(a) for a in actions)


def test_a_failed_or_impossible_action_never_blocks_the_case_for_ever() -> None:
    conv = _conv()
    ncr, capa = conv["ncr_transitions"], conv["capa_transitions"]
    assert set(ncr) == set(_schemas()["NcrState"]["enum"])
    assert set(capa) == set(_schemas()["CapaState"]["enum"])
    assert [s for s, nxt in ncr.items() if not nxt] == ["CLOSED"]
    assert "INVESTIGATED" in ncr["ACTION_APPROVED"] and "CANCELLED" in capa["APPROVED"]
    rule = conv["ncr_verification_rule"]
    assert rule["decided_by"] == "N8-6" and rule["minimum_effective_corrective"] == 1
    assert rule["answer_field"] in _schemas()["CapaActionCreateRequest"]["properties"]
    assert {"supersedes_action_id", "superseded_by_action_id", "cancel_reason"} <= set(
        _schemas()["CapaAction"]["required"]
    )

    def action(no: str, state: str, supersedes: str | None = None) -> dict[str, Any]:
        return {"capa_action_id": no, "state": state, "supersedes_action_id": supersedes}

    failed, good = action("1", "NOT_EFFECTIVE"), action("2", "EFFECTIVE", "1")
    chain = [failed, action("2", "NOT_EFFECTIVE", "1"), action("3", "EFFECTIVE", "2")]
    assert _may_verify([failed, good], rule) and _may_verify(chain, rule)
    assert _may_verify([action("1", "CANCELLED"), action("2", "EFFECTIVE")], rule)
    for bad in (
        [],
        [failed],
        [failed, action("2", "EFFECTIVE")],  # effective, but answers nothing
        [failed, action("2", "CANCELLED", "1"), action("3", "EFFECTIVE")],
        [action("1", "CANCELLED")],  # nothing effective
        [good, action("4", "DONE")],
        chain[:2],
    ):
        assert not _may_verify(bad, rule), bad
    cancel = _ops()["cancelApprovedCapaAction"]
    assert cancel["x-aleekhan-mfa-step-up"] is True and "neither the action owner" in cancel["description"]


def _ncr(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = dict.fromkeys(_schemas()["Ncr"]["properties"])
    body |= {
        "ncr_id": UUID_A,
        "ncr_no": "SYN-1",
        "state": "OPEN",
        "subject_kind": "SERIAL",
        "serial_id": UUID_B,
        "severity": "MINOR",
        "defect_ids": [],
        "title_fa": "synthetic",
        "description_fa": "synthetic",
        "created_at": NOW,
        "row_version": 1,
    }
    return body | over


def test_qc03_a_closed_case_without_verification_or_closure_is_not_representable() -> None:
    verification = {
        "result": "EFFECTIVE",
        "verified_by": UUID_A,
        "verified_at": NOW,
        "note": "synthetic",
        "evidence_document_revision_ids": [UUID_B],
    }
    closure = {
        "closed_by": UUID_B,
        "closed_at": NOW,
        "note": "synthetic",
        "evidence_document_revision_ids": [UUID_A],
    }
    assert _valid("Ncr", _ncr())
    assert _valid("Ncr", _ncr(state="VERIFIED", verification=verification))
    assert _valid("Ncr", _ncr(state="CLOSED", verification=verification, closure=closure))
    for bad in (
        _ncr(state="VERIFIED"),
        _ncr(state="CLOSED", verification=verification),
        _ncr(state="CLOSED", closure=closure),
        _ncr(
            state="CLOSED",
            verification=verification,
            closure={**closure, "evidence_document_revision_ids": []},
        ),
    ):
        assert not _valid("Ncr", bad)
