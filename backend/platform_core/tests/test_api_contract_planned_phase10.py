"""Rules for the PHASE_10 contract docs/api/phase10-planned.yaml (10.1, settled in 10.4, ahead of the start).

The file is separate from ``openapi-draft.yaml`` until the merge with the PHASE_06 thread. All paths but one
are routed; ``test_api_phase10_contract`` compares them with the code. The tests here pin the document:

* every reference resolves, in this file or in ``openapi-draft.yaml``, and no path or operation id collides;
* every operation needs the session and a PHASE_10 permission; mutations are idempotent, actions on an
  existing resource carry ``If-Match``; approvals and every payroll read need fresh MFA;
* pay values are reachable only through ``hr.payroll*`` operations, never by a GET (Gate, HR-01, TC20);
* cost lines name their sources (FIN-01), an incomplete estimate has no total, money is decimal text;
* metrics carry revision, state and source times; a query takes no free expression.
"""

from __future__ import annotations

import csv
import functools
import re
from typing import Any

import yaml
from openapi_schema_validator import OAS31Validator

from platform_core.analytics import metrics
from platform_core.analytics import refusals as analytics
from platform_core.costing import pure
from platform_core.costing import refusals as costing
from platform_core.engine.redaction import is_sensitive_key
from platform_core.hr import refusals as hr

from . import openapi_contract as oc

PLANNED_PATH = oc.REPO_ROOT / "docs" / "api" / "phase10-planned.yaml"
PACKET = oc.REPO_ROOT / "docs" / "discovery" / "PHASE_10_DECISION_PACKET_DRAFT.md"
REGISTER = oc.REPO_ROOT / "handoff" / "11_PROJECT_MANAGEMENT" / "DECISION_REGISTER.csv"
MAIN_PREFIX = "openapi-draft.yaml#/"
PERMISSION = re.compile(r"^(costing|hr|analytics)\.[a-z][a-z0-9_]*\.[a-z]+$")
MFA_PERMISSIONS = {
    "costing.rate.approve",
    "costing.material_price.approve",
    "costing.quote.issue",
    "hr.skill.approve",
    "hr.labour_rate.run",
    "hr.payroll.read",
    "hr.payroll_request.read",
    "hr.payroll_request.decide",
    "analytics.metric.approve",
}
# POST operations that only read: the purpose (or query) travels in the body, never in a URL or access log.
READ_POSTS = {"getMemberPay", "getPayChangeRequest", "queryMetric"}
ACTION = re.compile(r"/(decide|review|issue|withdraw|revoke|publish|submit|retire|complete)$")
PAY_WORD = re.compile(r"(^|_)(pay|salary|wage|payroll|income|earnings|bonus|compensation)(_|$)", re.I)
MONEY_WORD = re.compile(r"_rial$")


@functools.cache
def planned() -> dict[str, Any]:
    with PLANNED_PATH.open(encoding="utf-8") as fh:
        doc: dict[str, Any] = yaml.safe_load(fh)
    return doc


def _follow(ref: str) -> Any:
    if ref.startswith("#/"):
        node: Any = planned()
        parts = ref[2:]
    else:
        assert ref.startswith(MAIN_PREFIX), ref
        node = oc.spec()
        parts = ref[len(MAIN_PREFIX) :]
    for part in parts.split("/"):
        node = node[part]
    return node


def _refs(node: Any) -> list[str]:
    if isinstance(node, dict):
        own = [node["$ref"]] if isinstance(node.get("$ref"), str) else []
        return own + [r for v in node.values() for r in _refs(v)]
    if isinstance(node, list):
        return [r for v in node for r in _refs(v)]
    return []


def _operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, item[m]) for p, item in planned()["paths"].items() for m in oc.HTTP_METHODS if m in item]


def _schemas() -> dict[str, Any]:
    schemas: dict[str, Any] = planned()["components"]["schemas"]
    return schemas


def _reachable(node: Any) -> set[str]:
    seen: set[str] = set()
    todo = _refs(node)
    while todo:
        ref = todo.pop()
        name = ref.rsplit("/", 1)[-1]
        if ref.startswith("#/components/schemas/") and name not in seen:
            seen.add(name)
            todo += _refs(_schemas()[name])
    return seen


def _params(op: dict[str, Any]) -> set[str]:
    return {r.rsplit("/", 1)[-1] for r in _refs(op["parameters"])}


def test_every_reference_resolves_and_every_schema_is_valid_and_used() -> None:
    for ref in _refs(planned()):
        assert _follow(ref) is not None, ref
    for name, schema in _schemas().items():
        OAS31Validator.check_schema(schema)
        if schema.get("type") == "object":
            assert schema["additionalProperties"] is False, name
            assert set(schema["required"]) <= set(schema["properties"]), name
    assert _reachable(planned()["paths"]) == set(_schemas())


def test_paths_do_not_collide_with_the_served_contract_and_one_waits_for_phase_07() -> None:
    ops = _operations()
    ids = [op["operationId"] for _p, _m, op in ops]
    waiting = {p for p, item in planned()["paths"].items() if item.get("x-aleekhan-status") == "planned"}
    assert waiting == {"/hr/performance-summary"}
    assert planned()["paths"]["/hr/performance-summary"]["get"]["x-aleekhan-planned-reason"]
    names = set(_schemas()) & set(oc.spec()["components"]["schemas"])
    assert not names  # the merge renames nothing
    assert len(ids) == len(set(ids)) == 45
    assert not set(ids) & {op["operationId"] for _p, _m, op in oc.operations()}
    for path, item in planned()["paths"].items():
        assert path.startswith(("/costing/", "/hr/", "/analytics/")) and path.isascii(), path
        assert path not in oc.spec()["paths"], path
        assert set(re.findall(r"{(\w+)}", path)) == {p["name"] for p in item.get("parameters", [])}, path


def test_permissions_mfa_and_concurrency_headers() -> None:
    assert planned()["security"] == oc.spec()["security"]
    for path, method, op in _operations():
        name, permission = op["operationId"], op["x-aleekhan-permission"]
        assert "security" not in op and PERMISSION.match(permission), name
        assert op.get("x-aleekhan-mfa-step-up", False) is (permission in MFA_PERMISSIONS), name
        assert {"401", "403", "429"} <= set(op["responses"]), name
        writes = method != "get" and name not in READ_POSTS
        assert ("IdempotencyKey" in _params(op)) is writes, name
        if ACTION.search(path):
            assert "IfMatch" in _params(op) and "412" in op["responses"], name


def test_blocked_and_pending_operations_name_known_decisions_and_answer_409() -> None:
    with REGISTER.open(encoding="utf-8-sig", newline="") as fh:
        registered = {row["decision_id"].strip() for row in csv.DictReader(fh)}
    packet = PACKET.read_text(encoding="utf-8")
    for _path, _method, op in _operations():
        blocked = op.get("x-aleekhan-blocked-by", [])
        pending = op.get("x-aleekhan-pending-proposal", [])
        assert set(blocked) <= registered, op["operationId"]
        assert all(f"## {d} " in packet for d in [*blocked, *pending]), op["operationId"]
        if blocked or pending:
            assert "409" in op["responses"], op["operationId"]
        if op["x-aleekhan-permission"].startswith("hr.payroll"):
            assert blocked == ["DEC-022"], op["operationId"]


def test_pay_values_only_in_payroll_operations_and_never_in_a_get() -> None:
    """HR-01 / TC20 / Gate: a pay field in any other response is a contract violation."""
    with_value = {
        name
        for name, schema in _schemas().items()
        if any(r.endswith("/PayValueRial") for r in _refs(schema)) or name == "PayValueRial"
    }
    for _path, method, op in _operations():
        names = _reachable(op)
        if not op["x-aleekhan-permission"].startswith("hr.payroll"):
            assert not names & with_value, op["operationId"]
            fields = {f for n in names for f in _schemas()[n].get("properties", {})}
            assert not {f for f in fields if PAY_WORD.search(f)}, op["operationId"]
        elif method == "get":
            assert not names & with_value, op["operationId"]
    for name in ("MemberPay", "PayChangeRequest"):
        assert "access_log_id" in _schemas()[name]["required"], name
    # nobody outside the workflow can write a pay record: the only pay writes are the request operations
    writers = {
        op["operationId"]
        for _p, m, op in _operations()
        if m != "get" and _reachable(op.get("requestBody", {})) & with_value
    }
    assert writers == {"createPayChangeRequest"}


def test_every_pay_and_money_field_is_known_to_the_redaction_guard() -> None:
    """REV-1001: audit and outbox protection works by key name, so the names must match its deny-list."""
    covered = set()
    for name, schema in _schemas().items():
        for field, node in schema.get("properties", {}).items():
            if any(r.endswith(("/PayValueRial", "MoneyRial")) for r in _refs(node)):
                assert is_sensitive_key(field), (name, field)
                covered.add(field)
    assert {"salary_value", "proposed_salary_value", "amount_rial", "margin_amount_rial"} <= covered


def test_pay_writes_answer_without_the_value() -> None:
    """REV-1005: idempotency records store response bodies; only the two logged reads return a value."""
    returning = {
        op["operationId"]
        for _p, _m, op in _operations()
        if any(r.endswith("/PayValueRial") for n in _reachable(op["responses"]) for r in _refs(_schemas()[n]))
    }
    assert returning == {"getMemberPay", "getPayChangeRequest"}


def test_a_labour_rate_comes_only_from_a_run_and_the_run_answers_without_the_rate() -> None:
    """DEC-021 (c) / INV-10-16 / P10-C3: in a small group the rate is a pay value."""
    run = next(op for _p, _m, op in _operations() if op["operationId"] == "createLabourRateRun")
    assert run["x-aleekhan-pending-proposal"] == ["P10-D8", "P10-D9"]
    names = _reachable(run)
    assert names == {"LabourRateRunCreateRequest", "LabourRateRunSummary", "HiddenReason"}
    assert set(_schemas()["LabourRateRunSummary"]["properties"]) == {
        "id",
        "resource_class_id",
        "as_of",
        "member_count",
        "small_group",
        "hidden_reason",
        "rule_version",
    }
    revision = _schemas()["CostRateRevision"]
    assert {"labour_rate_run_id", "small_group", "hidden_reason"} <= set(revision["required"])
    assert set(_schemas()["LabourRateRunItem"]["properties"]) == {
        "id", "resource_class_id", "as_of", "hidden", "hidden_reason",
    }  # fmt: skip
    assert "amount_rial" not in revision["required"]  # absent for a small group, never null
    propose = _schemas()["CostRateRevisionProposeRequest"]
    base = {"effective_from": "2020-01-01", "reason": "synthetic"}
    run_id = {"labour_rate_run_id": "00000000-0000-4000-8000-000000000000"}
    rule = {k: propose[k] for k in ("type", "additionalProperties", "required", "oneOf")}
    validator = OAS31Validator({**rule, "properties": {name: {} for name in propose["properties"]}})
    assert validator.is_valid({**base, **run_id}) and validator.is_valid({**base, "amount_rial": "1"})
    assert not validator.is_valid(base) and not validator.is_valid({**base, **run_id, "amount_rial": "1"})


def test_cost_lines_are_traceable_and_money_is_decimal_text() -> None:
    line = _schemas()["EstimateLine"]
    assert {
        "source_kind",
        "source_id",
        "source_revision_no",
        "price_revision_id",
        "rate_revision_id",
        "problem",
    } <= set(line["required"])
    # REV-1010: a missing source is said to be missing, never given an invented id
    for field in ("source_id", "source_revision_no"):
        assert "null" in line["properties"][field]["type"], field
    components = set(_schemas()["CostComponent"]["enum"])
    assert {"MATERIAL", "LABOUR", "MACHINE", "OVERHEAD"} <= components
    estimate = _schemas()["Estimate"]
    assert {"type": "null"} in estimate["properties"]["total_amount_rial"]["anyOf"]
    # field permissions: absent, not null, for a reader without them
    assert not {"lines", "total_amount_rial", "unit_cost_rial"} & set(estimate["required"])
    assert {"TOOLING", "PACKAGING", "FIXED_ORDER"} <= components
    assert "margin_amount_rial" not in _schemas()["QuoteRevision"]["required"]
    for name, schema in _schemas().items():
        for field, node in schema.get("properties", {}).items():
            assert node.get("type") != "number", (name, field)
            if MONEY_WORD.search(field):
                assert any(r.endswith("MoneyRial") for r in _refs(node)), (name, field)


def test_metrics_carry_revision_state_and_source_times_and_no_free_expression() -> None:
    value = _schemas()["MetricValue"]
    assert {"revision_no", "state", "coverage_known", "coverage_total", "source_watermarks"} <= set(
        value["required"]
    )
    assert set(_schemas()["MetricState"]["enum"]) == {"OK", "STALE", "UNAVAILABLE", "NOT_APPROVED"}
    query = set(_schemas()["MetricQueryRequest"]["properties"])
    assert query == {"metric_code", "period_from", "period_to", "dimensions"}
    assert "hidden_row_count" in _schemas()["MetricLineage"]["required"]


def test_refusal_reasons_use_existing_top_level_codes() -> None:
    codes = set(oc.spec()["components"]["schemas"]["ErrorCode"]["enum"])
    discovery = (PACKET.parent / "PHASE_10_DISCOVERY.md").read_text(encoding="utf-8")
    used: dict[str, set[str]] = {}
    for table in (costing.REASON_CODE, hr.REASON_CODE, analytics.REASON_CODE):
        for reason, code in table.items():
            used.setdefault(code.value, set()).add(reason.value)
    listed = planned()["x-aleekhan-refusal-reasons"]
    assert {code: set(reasons) for code, reasons in listed.items()} == used
    later = planned()["x-aleekhan-planned-refusals"]
    assert later == {"RULE_NOT_APPROVED": ["SWU_SCALE_NOT_APPROVED"]}
    for code, reasons in [*listed.items(), *later.items()]:
        assert code in codes, code
        for name in reasons:
            assert f"`{name}`" in discovery, name


def test_no_operation_asks_for_a_text_that_has_no_place() -> None:
    """REV hand-over of 10.3: submitting, withdrawing, publishing and retiring store no reason."""
    without = {op["operationId"] for _p, m, op in _operations() if m == "post" and "requestBody" not in op}
    assert without == {
        "submitPayChangeRequest",
        "withdrawPayChangeRequest",
        "publishMetricRevision",
        "retireMetricRevision",
    }


def test_technical_limits_equal_the_engine() -> None:
    def fits(schema: str, text: str) -> bool:
        return bool(OAS31Validator(_schemas()[schema]).is_valid(text))

    top, amount = int(pure.MAX_QUANTITY), int(pure.MAX_AMOUNT)
    assert [fits("WholeQuantity", str(n)) for n in (0, 1, top, top + 1, top * 10)] == [
        False, True, True, False, False,
    ]  # fmt: skip
    assert not fits("WholeQuantity", "1.0") and not fits("WholeQuantity", "01")
    texts = ("0", "0.0001", str(amount), f"{amount}.0000", f"{amount}.0001", str(amount + 1), "1.00001")
    assert [fits("LimitedMoneyRial", t) for t in texts] == [True, True, True, True, False, False, False]
    assert _schemas()["MetricValueList"]["properties"]["items"]["maxItems"] == metrics.MAX_VALUES
