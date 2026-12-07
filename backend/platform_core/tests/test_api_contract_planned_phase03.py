"""Rules for the PHASE_03 operations PLANNED in docs/api/openapi-draft.yaml 0.9.1-draft (steps 03.1, 03.2).

The operations are contract drafts for step 03.4 and are NOT routed (route parity in ``test_api_contract``
covers implemented paths only and asserts that no planned path is served). These tests pin what 03.4 may not
weaken:

* every planned path is a PHASE_03 path (tags ``engineering`` / ``supply`` / ``toolroom``) planned for 03.4,
  under its owning-module prefix; every PHASE_03 path is planned;
* every operation needs the session and a proposed PHASE_03 permission (none public);
* mutations carry ``Idempotency-Key`` unless listed as side-effect free; PATCH and actions on an existing
  resource carry ``If-Match``; the documented answers (401/403/404/409/412/422/428/429) are declared;
* blocked operations name decisions that EXIST in the decision register and are not APPROVED, and declare 409;
  the P0 decisions of 03.1 (DEC-007 / DEC-008 die code and tracker, DEC-009 cliche conflicts, DEC-029 current
  DXF revision) were APPROVED on 2026-12-07: their operations carry ``x-aleekhan-decided-by`` with exactly
  those APPROVED decisions and are no longer blocked; the die-code guard stays (409 RULE_NOT_APPROVED while no
  die-code rule revision is ACTIVE, DB trigger of 0031); release waits for PHASE_04 (dependency marker,
  DEC-063 REJECTED a tooling-only release);
* 14-digit die codes are ``Code14`` strings; the cliche code is never a ``Code14``;
* the refusal reasons proposed for 03.3 map onto existing top-level error codes.
"""

from __future__ import annotations

import csv
import re
from typing import Any

import yaml

from . import openapi_contract as oc

PHASE03_TAGS = {"engineering", "supply", "toolroom"}
PHASE03_STEP = "03.4"
PREFIXES = ("/engineering/", "/supply/", "/toolroom/")
PERMISSION = re.compile(
    r"^(engineering\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*"
    r"|supply\.tool_fabrication\.[a-z][a-z0-9_]*"
    r"|toolroom\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*"
    r"|commercial\.cliche_artwork\.approve)$"
)
DEC = re.compile(r"^DEC-[0-9]{3}$")
MUTATING = {"post", "put", "patch", "delete"}
SIDE_EFFECT_FREE = {"validateDieCode", "checkTechnicalPackage"}
# POST on these sub-collections creates a child resource (no If-Match on the parent).
SUB_COLLECTIONS = {"revisions", "compatibilities", "extraction-runs", "follow-ups", "supplier-promises"}
# the P0 decisions of 03.1 -> the operations they govern (decided 2026-12-07; traceability marker)
REQUIRED_DECIDED = {
    "linkDieCandidateToTracker": {"DEC-007"},
    "issueDieCode": {"DEC-007", "DEC-008"},
    "reconcileDieTrackerEntry": {"DEC-008"},
    "resolveClicheConflict": {"DEC-009"},
    "approveDxfArtifactAsCurrent": {"DEC-029"},
}
# guards that stay after the decisions: 409 RULE_NOT_APPROVED until the server-side precondition exists
REQUIRED_GUARDS = {"issueDieCode", "releaseTechnicalPackage"}
REQUIRED_DEPENDENCY = {"releaseTechnicalPackage": "PHASE_04"}
# Business approvals (maker-checker): fresh MFA, flagged for the role decision (PERMISSION_MATRIX_DRAFT s.9).
MFA_PERMISSIONS = {
    "engineering.dxf.approve",
    "engineering.die.approve",
    "engineering.die_code.issue",
    "engineering.cliche.approve",
    "commercial.cliche_artwork.approve",
    "engineering.jig.approve",
    "engineering.skiving.approve",
    "engineering.change.decide",
    "engineering.package.approve",
    "engineering.package.release",
    "engineering.tool_fabrication.approve",
}
EXISTING_TOP_LEVEL = {
    "VALIDATION_FAILED",
    "STATE_TRANSITION_NOT_ALLOWED",
    "ACCESS_DENIED",
    "SELF_APPROVAL_FORBIDDEN",
    "RULE_NOT_APPROVED",
}


def phase03_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, op) for p, m, op in oc.operations() if set(op["tags"]) & PHASE03_TAGS]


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


def test_phase03_paths_are_planned_for_03_4_and_only_phase03_is_planned() -> None:
    ops = phase03_operations()
    assert len(ops) == 85
    paths = {p for p, _m, _op in ops}
    for path in paths:
        item = oc.spec()["paths"][path]
        assert oc.is_planned(path), path
        assert item["x-aleekhan-step"] == PHASE03_STEP, path
        assert path.startswith(PREFIXES), path
    assert oc.planned_paths() == paths
    tags = {t["name"] for t in oc.spec()["tags"]}
    assert tags >= PHASE03_TAGS
    conv = oc.spec()["x-aleekhan-conventions"]["planned_phase03"]
    assert set(conv["tags"]) == PHASE03_TAGS and conv["step"] == PHASE03_STEP


def test_every_phase03_operation_needs_session_and_a_proposed_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    for path, method, op in phase03_operations():
        sec = op.get("security", oc.spec()["security"])
        assert sec and all(req and set(req) <= schemes for req in sec), (method, path)
        assert PERMISSION.match(op.get("x-aleekhan-permission", "")), op["operationId"]
        assert {"401", "403", "429"} <= set(op["responses"]), op["operationId"]
        if "{" in path:
            assert "404" in op["responses"], op["operationId"]  # out of scope = 404 (BOLA/IDOR)


def test_phase03_mutations_require_idempotency_and_if_match() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]["planned_phase03"]
    assert set(conv["side_effect_free_operations"]) == SIDE_EFFECT_FREE
    for path, method, op in phase03_operations():
        op_id = op["operationId"]
        refs = _param_refs(path, op)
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


def test_blocked_operations_name_open_registered_decisions_and_the_p0_guards_stay() -> None:
    registered, status = _registered_decisions(), _decision_status()
    blocked: dict[str, set[str]] = {}
    for _path, _method, op in phase03_operations():
        decisions = op.get("x-aleekhan-blocked-by")
        if decisions is None:
            continue
        assert decisions, op["operationId"]
        for d in decisions:
            assert DEC.match(d), (op["operationId"], d)
            assert d in registered, (op["operationId"], d)
            assert status.get(d) != "APPROVED", (op["operationId"], d)
        assert "409" in op["responses"], op["operationId"]
        assert "RULE_NOT_APPROVED" in op["description"], op["operationId"]
        blocked[op["operationId"]] = set(decisions)
    decided: dict[str, set[str]] = {}
    for _path, _method, op in phase03_operations():
        for d in op.get("x-aleekhan-decided-by", []):
            assert DEC.match(d) and status.get(d) == "APPROVED", (op["operationId"], d)
            decided.setdefault(op["operationId"], set()).add(d)
    for op_id, needed in REQUIRED_DECIDED.items():
        # an APPROVED decision never blocks; if it is reopened the operation must name it in blocked-by again
        if all(status.get(d) == "APPROVED" for d in needed):
            assert decided.get(op_id) == needed and op_id not in blocked, op_id
        else:
            assert needed <= blocked.get(op_id, set()), op_id
    ops = {op["operationId"]: op for _p, _m, op in phase03_operations()}
    for op_id in REQUIRED_GUARDS:
        assert "409" in ops[op_id]["responses"], op_id
        assert "RULE_NOT_APPROVED" in ops[op_id]["description"], op_id
    deps = {
        op["operationId"]: op["x-aleekhan-blocked-by-dependency"]
        for _p, _m, op in phase03_operations()
        if "x-aleekhan-blocked-by-dependency" in op
    }
    assert deps == REQUIRED_DEPENDENCY


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase03_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS


def test_die_codes_are_code14_and_cliche_codes_are_not() -> None:
    schemas = oc.spec()["components"]["schemas"]
    code14 = {"$ref": "#/components/schemas/Code14"}
    for name in ("Die", "DieTrackerEntry"):
        assert code14 in schemas[name]["properties"]["die_code"]["oneOf"], name
        assert schemas[name]["properties"]["code_namespace"]["enum"] == ["die_code"], name
    for name in ("Cliche", "ClicheCreateRequest", "ClicheConflict"):
        prop = schemas[name]["properties"]["cliche_code"]
        assert prop.get("type") == "string" and "$ref" not in prop and "oneOf" not in prop, name
        assert prop.get("pattern") != schemas["Code14"]["pattern"], name


def test_proposed_refusal_reasons_use_existing_top_level_codes() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    implemented = set(oc.spec()["components"]["schemas"]["ErrorCode"]["enum"])
    reasons = conv["planned_phase03"]["refusal_reasons"]
    assert set(reasons.values()) <= EXISTING_TOP_LEVEL <= implemented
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
    text = (oc.REPO_ROOT / "docs" / "api" / "openapi-draft.yaml").read_text(encoding="utf-8")
    assert yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass
