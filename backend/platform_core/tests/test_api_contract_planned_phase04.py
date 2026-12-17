"""Rules for the PHASE_04 operations PLANNED in docs/api/openapi-draft.yaml 0.11.0-draft (step 04.1).

The operations are contract drafts for step 04.4 and are NOT routed (route parity in ``test_api_contract``
covers implemented paths only and asserts that no planned path is served). These tests pin what 04.4 may not
weaken:

* every planned path is a PHASE_04 path (tags ``materials`` / ``bom`` / ``opc`` / ``time-study`` /
  ``production-sheet``) planned for 04.4 under its owning-module prefix; every PHASE_04 path is planned and
  nothing else is planned;
* every operation needs the session and a proposed PHASE_04 permission (none public; deny by default until
  matrix v4.0, proposal N-1);
* mutations carry ``Idempotency-Key`` unless listed as side-effect free; PATCH and actions on an existing
  resource carry ``If-Match``; the documented answers (401/403/404/409/412/422/428/429) are declared;
* blocked operations name decisions that EXIST in the decision register and are not APPROVED (except DEC-010 /
  DEC-011 / DEC-031, APPROVED 2026-12-17 with options that keep the operations closed), and declare 409;
  the P0/P1 guards of 04.1 stay pinned (DEC-010 OPC approval, DEC-011 standard approve / publish / policy,
  DEC-031 legacy import apply and waste rules); rules waiting for a NEW proposal (N-x) declare 409 too;
* business approvals need fresh MFA and every operation sharing a permission shares the flag;
* durations stay separate (``DurationSet``, TIME-02) and no cost / price / salary field exists;
* the refusal reasons proposed for 04.3 map onto existing top-level error codes;
* the document has no duplicate mapping key.
"""

from __future__ import annotations

import csv
import re
from typing import Any

import yaml

from . import openapi_contract as oc

PHASE04_TAGS = {"materials", "bom", "opc", "time-study", "production-sheet"}
PHASE04_STEP = "04.4"
PREFIXES = ("/materials/", "/engineering/")
PERMISSION = re.compile(r"^(material|engineering)\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
DEC = re.compile(r"^DEC-[0-9]{3}$")
PROPOSAL = re.compile(r"^N-[0-9]+$")
MUTATING = {"post", "put", "patch", "delete"}
SIDE_EFFECT_FREE = {
    "suggestMaterialMatch",
    "validateBomRevision",
    "validateOpcGraph",
    "evaluateTimeStudy",
    "previewProductionSheet",
}
# POST on these sub-collections creates a child resource (no If-Match on the parent).
SUB_COLLECTIONS = {
    "nodes",
    "lines",
    "operations",
    "dependencies",
    "resource-requirements",
    "observations",
    "corrections",
}
REQUIRED_BLOCKS = {
    "approveOperationTemplate": {"DEC-010"},
    "approveOpcRevision": {"DEC-010"},
    "approveTimeStandard": {"DEC-011"},
    "publishTimeStandard": {"DEC-011"},
    "approveTimePolicy": {"DEC-011"},
    "applyBomImport": {"DEC-031"},
    "approveWasteRule": {"DEC-031"},
}
# Decisions APPROVED whose approved option keeps the blocked operations closed (guard marker must stay).
APPROVED_BUT_STILL_CLOSED = {"DEC-010", "DEC-011", "DEC-031"}
REQUIRED_PENDING = {"getBomDxfReconciliation": "N-4", "issueProductionSheet": "N-6"}
# Business approvals (maker-checker): fresh MFA (PERMISSION_MATRIX_DRAFT s.12, proposal N-1).
MFA_PERMISSIONS = {
    "material.alias.approve",
    "material.uom_conversion.approve",
    "engineering.bom.approve",
    "engineering.opc.approve",
    "engineering.time_standard.approve",
    "engineering.time_standard.publish",
    "engineering.time_policy.approve",
}
EXISTING_TOP_LEVEL = {
    "VALIDATION_FAILED",
    "STATE_TRANSITION_NOT_ALLOWED",
    "ACCESS_DENIED",
    "SELF_APPROVAL_FORBIDDEN",
    "RULE_NOT_APPROVED",
}
FORBIDDEN_PROPERTY = re.compile(r"(^|_)(cost|price|salary|wage|rial|toman|amount)(_|$)", re.IGNORECASE)
DURATION_FIELDS = {
    "person_min_per_unit",
    "machine_min_per_unit",
    "setup_person_min_per_batch",
    "setup_machine_min_per_batch",
    "wait_calendar_min",
}


def phase04_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, op) for p, m, op in oc.operations() if set(op["tags"]) & PHASE04_TAGS]


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in phase04_operations()}


def _param_refs(path: str, op: dict[str, Any]) -> set[str]:
    item = oc.spec()["paths"][path]
    refs = [p.get("$ref", "") for p in item.get("parameters", []) + op.get("parameters", [])]
    return {r.rsplit("/", 1)[-1] for r in refs}


def _decision_status() -> dict[str, str]:
    log = oc.REPO_ROOT / "control" / "decisions" / "DECISION_LOG.csv"
    with log.open(encoding="utf-8", newline="") as fh:
        return {row["decision_id"]: row["status"] for row in csv.DictReader(fh)}


def _registered_decisions() -> set[str]:
    ids: set[str] = set()
    for path in (
        oc.REPO_ROOT / "handoff" / "11_PROJECT_MANAGEMENT" / "DECISION_REGISTER.csv",
        oc.REPO_ROOT / "control" / "decisions" / "DECISIONS_ADDENDUM.csv",
        oc.REPO_ROOT / "control" / "decisions" / "DECISION_LOG.csv",
    ):
        with path.open(encoding="utf-8-sig", newline="") as fh:
            ids |= {row["decision_id"].strip() for row in csv.DictReader(fh)}
    return ids


def test_phase04_paths_are_planned_for_04_4_and_only_phase04_is_planned() -> None:
    ops = phase04_operations()
    assert len(ops) == 100
    paths = {p for p, _m, _op in ops}
    for path in paths:
        item = oc.spec()["paths"][path]
        assert oc.is_planned(path), path
        assert item["x-aleekhan-step"] == PHASE04_STEP, path
        assert path.startswith(PREFIXES), path
    assert oc.planned_paths() == paths
    tags = {t["name"] for t in oc.spec()["tags"]}
    assert tags >= PHASE04_TAGS
    conv = oc.spec()["x-aleekhan-conventions"]["planned_phase04"]
    assert set(conv["tags"]) == PHASE04_TAGS and conv["step"] == PHASE04_STEP
    assert oc.spec()["info"]["version"] == "0.11.0-draft"


def test_every_phase04_operation_needs_session_and_a_proposed_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    for path, method, op in phase04_operations():
        sec = op.get("security", oc.spec()["security"])
        assert sec and all(req and set(req) <= schemes for req in sec), (method, path)
        assert PERMISSION.match(op.get("x-aleekhan-permission", "")), op["operationId"]
        assert {"401", "403", "429"} <= set(op["responses"]), op["operationId"]
        if "{" in path:
            assert "404" in op["responses"], op["operationId"]  # out of scope = 404 (BOLA/IDOR)


def test_phase04_mutations_require_idempotency_and_if_match() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]["planned_phase04"]
    assert set(conv["side_effect_free_operations"]) == SIDE_EFFECT_FREE
    assert set(conv["sub_collections"]) == SUB_COLLECTIONS
    for path, method, op in phase04_operations():
        op_id = op["operationId"]
        refs = _param_refs(path, op)
        assert method != "delete", op_id  # removal is an explicit audited action (POST .../remove)
        if op_id in SIDE_EFFECT_FREE:
            assert method == "post" and "IdempotencyKey" not in refs, op_id
            continue
        if method not in MUTATING:
            assert "IdempotencyKey" not in refs, op_id
            continue
        assert "IdempotencyKey" in refs, op_id
        assert {"409", "422", "428"} <= set(op["responses"]), op_id
        last = path.rsplit("/", 1)[-1]
        is_action = (
            method == "post" and "{" in path and not last.startswith("{") and last not in SUB_COLLECTIONS
        )
        if method == "patch" or is_action:
            assert "IfMatch" in refs and "412" in op["responses"], op_id


def test_blocked_operations_name_registered_decisions_and_the_guards_stay() -> None:
    registered, status = _registered_decisions(), _decision_status()
    # DEC-010 / DEC-011 / DEC-031 were APPROVED by the employer on 2026-12-17 10:56 UTC (DECISION_LOG.csv).
    # The approved options do not open these operations in the draft contract: they stay refused (409
    # RULE_NOT_APPROVED) until the rule is implemented and its own preconditions hold (e.g. DEC-011: method
    # sheet signed by Engineering + Production; DEC-031: confirmed dry run). Any other blocker must be open.
    for d in APPROVED_BUT_STILL_CLOSED:
        assert d in registered, d
        assert status.get(d) == "APPROVED", d
    blocked: dict[str, set[str]] = {}
    for _path, _method, op in phase04_operations():
        decisions = op.get("x-aleekhan-blocked-by")
        if decisions is None:
            continue
        assert decisions, op["operationId"]
        for d in decisions:
            assert DEC.match(d), (op["operationId"], d)
            assert d in registered, (op["operationId"], d)
            assert status.get(d) != "APPROVED" or d in APPROVED_BUT_STILL_CLOSED, (op["operationId"], d)
        assert "409" in op["responses"], op["operationId"]
        assert "RULE_NOT_APPROVED" in op["description"], op["operationId"]
        blocked[op["operationId"]] = set(decisions)
    assert blocked == REQUIRED_BLOCKS


def test_operations_waiting_for_a_new_proposal_are_refused_until_decided() -> None:
    pending = {
        op["operationId"]: op["x-aleekhan-pending-proposal"]
        for _p, _m, op in phase04_operations()
        if "x-aleekhan-pending-proposal" in op
    }
    assert pending == REQUIRED_PENDING
    assert oc.spec()["x-aleekhan-conventions"]["planned_phase04"]["pending_new_decisions"] == REQUIRED_PENDING
    ops = _ops()
    for op_id, proposal in pending.items():
        assert PROPOSAL.match(proposal), op_id
        assert "409" in ops[op_id]["responses"] and "RULE_NOT_APPROVED" in ops[op_id]["description"], op_id


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase04_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS
    # every approve / reject / publish operation is a business decision behind fresh MFA
    for op_id, op in _ops().items():
        if re.match(r"^(approve|reject|publish)", op_id):
            assert op.get("x-aleekhan-mfa-step-up") is True, op_id


def _phase04_schema_names() -> set[str]:
    """Schemas reachable from a PHASE_04 operation (request bodies and responses)."""
    schemas = oc.spec()["components"]["schemas"]
    seen: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref", "")
            if ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[-1]
                if name not in seen:
                    seen.add(name)
                    walk(schemas[name])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for _p, _m, op in phase04_operations():
        walk(op.get("requestBody", {}))
        walk(op["responses"])
    return seen


def test_durations_stay_separate_and_no_money_field_exists() -> None:
    schemas = oc.spec()["components"]["schemas"]
    duration = schemas["DurationSet"]
    assert set(duration["properties"]) == DURATION_FIELDS
    assert duration["additionalProperties"] is False
    for name in _phase04_schema_names():
        for prop in schemas[name].get("properties", {}):
            assert not FORBIDDEN_PROPERTY.search(prop), (name, prop)
            assert prop not in {"total_minutes", "total_time", "total_seconds"}, (name, prop)


def test_proposed_refusal_reasons_use_existing_top_level_codes() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    implemented = set(oc.spec()["components"]["schemas"]["ErrorCode"]["enum"])
    reasons = conv["planned_phase04"]["refusal_reasons"]
    assert set(reasons.values()) <= EXISTING_TOP_LEVEL <= implemented
    assert not set(reasons) & implemented  # reasons live in errors[].code, ErrorCode is unchanged
    assert conv["planned_error_codes"] == {}


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that refuses a repeated mapping key (a later block silently replaces an earlier one)."""


def _no_duplicates(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    seen: set[Any] = set()
    for key_node, _value in node.value:
        key = loader.construct_object(key_node, deep=deep)
        assert key not in seen, f"duplicate key {key!r} at line {key_node.start_mark.line + 1}"
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


def test_contract_document_has_no_duplicate_keys() -> None:
    """03.1 lesson: a new schema named like an existing one (ReasonRequest) replaced the PHASE_01 one."""
    text = oc.OPENAPI_PATH.read_text(encoding="utf-8")
    assert yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass
