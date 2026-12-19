"""Rules for the PHASE_05 operations PLANNED in docs/api/openapi-draft.yaml 0.13.0-draft (step 05.1).

The operations are contract drafts for step 05.4 and are NOT routed (route parity in ``test_api_contract``
covers implemented paths only and asserts that no planned path is served). These tests pin what 05.4 may not
weaken:

* every planned path is a PHASE_05 path (tags ``planning-program`` / ``planning-capacity`` /
  ``planning-schedule`` / ``resources`` / ``maintenance``) planned for 05.4 under its owning-module prefix;
  every PHASE_05 path is planned and nothing else is planned;
* every operation needs the session and a proposed PHASE_05 permission (none public; deny by default until
  matrix v5.0, proposal N5-1);
* mutations carry ``Idempotency-Key`` unless listed as side-effect free; PATCH and actions on an existing
  resource carry ``If-Match``; starting a solver run answers 202 (asynchronous job);
* blocked operations name decisions that EXIST in the decision register and are not APPROVED, and declare 409
  (DEC-013 / DEC-034 calendar approval, DEC-013 firm commit, DEC-014 FastTrack); rules waiting for a NEW
  proposal (N5-x) declare 409 too;
* business approvals need fresh MFA and every operation sharing a permission shares the flag;
* Gate rules visible in the contract: WHAT_IF kinds exist next to the committable kinds, the solver
  status keeps FEASIBLE / UNKNOWN apart from OPTIMAL, person and machine minutes stay separate, no SWU
  field (DEC-012) and no cost / price / salary field exists;
* the refusal reasons proposed for 05.3 map onto existing top-level error codes;
* the document has no duplicate mapping key.
"""

from __future__ import annotations

import csv
import re
from typing import Any

import yaml

from . import openapi_contract as oc

PHASE05_TAGS = {"planning-program", "planning-capacity", "planning-schedule", "resources", "maintenance"}
PHASE05_STEP = "05.4"
PREFIXES = ("/planning/", "/resources/", "/maintenance/")
PERMISSION = re.compile(r"^(planning|resource|maintenance)\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
DEC = re.compile(r"^DEC-[0-9]{3}$")
PROPOSAL = re.compile(r"^N5-[0-9]+$")
MUTATING = {"post", "put", "patch", "delete"}
SIDE_EFFECT_FREE = {"previewForecastConsumption", "screenCapacity"}
# POST on these sub-collections creates a child resource (no If-Match on the parent).
SUB_COLLECTIONS = {"versions", "forecast-lines", "revisions", "skills", "absences", "transfers", "estimates"}
REQUIRED_BLOCKS = {
    "approveCalendarRevision": {"DEC-013", "DEC-034"},
    "applyScenarioRun": {"DEC-013"},
    "approveFastTrackRequest": {"DEC-014"},
}
REQUIRED_PENDING = {
    "applyScenarioRun": "N5-2",
    "createWorkforceMember": "N5-3",
    "proposeMemberSkill": "N5-3",
    "approveMemberSkill": "N5-3",
    "recordPlannedAbsence": "N5-3",
    "registerMachine": "N5-4",
    "approveMachineSlots": "N5-4",
    "applyForecastConsumption": "N5-6",
    "approveProgramVersion": "N5-7",
    "approveResourceTransfer": "N5-8",
}
# Business approvals (maker-checker): fresh MFA (PERMISSION_MATRIX_DRAFT s.13, proposal N5-1).
MFA_PERMISSIONS = {
    "planning.program.approve",
    "planning.scenario.approve",
    "planning.schedule.apply",
    "planning.transfer.approve",
    "planning.estimate.approve",
    "planning.fasttrack.approve",
    "resource.calendar.approve",
    "resource.skill.approve",
    "maintenance.machine.approve",
}
EXISTING_TOP_LEVEL = {
    "VALIDATION_FAILED",
    "STATE_TRANSITION_NOT_ALLOWED",
    "ACCESS_DENIED",
    "SELF_APPROVAL_FORBIDDEN",
    "RULE_NOT_APPROVED",
}
FORBIDDEN_PROPERTY = re.compile(r"(^|_)(cost|price|salary|wage|rial|toman|amount|swu)(_|$)", re.IGNORECASE)


def phase05_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, op) for p, m, op in oc.operations() if set(op["tags"]) & PHASE05_TAGS]


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in phase05_operations()}


def _conv() -> dict[str, Any]:
    conv: dict[str, Any] = oc.spec()["x-aleekhan-conventions"]["planned_phase05"]
    return conv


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


def _schema(name: str) -> dict[str, Any]:
    node: dict[str, Any] = oc.spec()["components"]["schemas"][name]
    return node


def test_phase05_paths_are_planned_for_05_4_and_only_phase05_is_planned() -> None:
    ops = phase05_operations()
    assert len(ops) == 99
    paths = {p for p, _m, _op in ops}
    for path in paths:
        item = oc.spec()["paths"][path]
        assert oc.is_planned(path), path
        assert item["x-aleekhan-step"] == PHASE05_STEP, path
        assert path.startswith(PREFIXES), path
    assert oc.planned_paths() == paths
    tags = {t["name"] for t in oc.spec()["tags"]}
    assert tags >= PHASE05_TAGS
    assert set(_conv()["tags"]) == PHASE05_TAGS and _conv()["step"] == PHASE05_STEP
    assert oc.spec()["info"]["version"] == "0.13.0-draft"


def test_every_phase05_operation_needs_session_and_a_proposed_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    for path, method, op in phase05_operations():
        sec = op.get("security", oc.spec()["security"])
        assert sec and all(req and set(req) <= schemes for req in sec), (method, path)
        assert PERMISSION.match(op.get("x-aleekhan-permission", "")), op["operationId"]
        assert {"401", "403", "429"} <= set(op["responses"]), op["operationId"]
        if "{" in path:
            assert "404" in op["responses"], op["operationId"]  # out of scope = 404 (BOLA/IDOR)


def test_phase05_mutations_require_idempotency_and_if_match() -> None:
    assert set(_conv()["side_effect_free_operations"]) == SIDE_EFFECT_FREE
    assert set(_conv()["sub_collections"]) == SUB_COLLECTIONS
    for path, method, op in phase05_operations():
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


def test_solver_runs_are_asynchronous_and_cancellable() -> None:
    ops = _ops()
    start = ops["startScenarioRun"]
    assert "202" in start["responses"] and "200" not in start["responses"]
    assert start["responses"]["202"]["content"]["application/json"]["schema"]["$ref"].endswith("/ScenarioRun")
    assert "cancelScenarioRun" in ops
    run = _schema("ScenarioRun")["properties"]
    assert set(run["state"]["enum"]) >= {
        "QUEUED",
        "RUNNING",
        "CANCEL_REQUESTED",
        "CANCELLED",
        "SUCCEEDED",
        "FAILED",
    }
    assert set(run["stop_reason"]["enum"]) >= {"TIME_LIMIT", "CANCELLED"}
    assert set(_schema("SolverStatus")["enum"]) == {
        "OPTIMAL",
        "FEASIBLE",
        "INFEASIBLE",
        "UNKNOWN",
        "MODEL_INVALID",
    }
    assert {"relative_gap", "input_hash", "time_limit_seconds", "job_id", "firm_commit_blockers"} <= set(run)


def test_what_if_is_separate_from_commit() -> None:
    kinds = set(_schema("CapacityScenarioKind")["enum"])
    assert kinds == {"WHAT_IF", "WHAT_IF_UNVERIFIED", "COMMIT_CANDIDATE", "REPAIR"}
    assert (
        "WHAT_IF" in _conv()["what_if_rule"] and "never create a ScheduleVersion" in _conv()["what_if_rule"]
    )
    # only applyScenarioRun creates a committed schedule version, and it is guarded
    creators = {
        op["operationId"]
        for _p, method, op in phase05_operations()
        if method == "post"
        and op["responses"]
        .get("200", {})
        .get("content", {})
        .get("application/json", {})
        .get("schema", {})
        .get("$ref", "")
        == "#/components/schemas/ScheduleVersion"
    }
    assert creators == {"applyScenarioRun"}
    assert set(_schema("Commitment")["properties"]["firmness"]["enum"]) == {"FIRM", "TENTATIVE"}
    assert "unverified_constraints" in _schema("ScheduleVersion")["properties"]


def test_blocked_operations_name_open_registered_decisions_and_the_guards_stay() -> None:
    registered, status = _registered_decisions(), _decision_status()
    blocked: dict[str, set[str]] = {}
    for _path, _method, op in phase05_operations():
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
    assert blocked == REQUIRED_BLOCKS
    assert {k: set(v) for k, v in _conv()["blocked_by_decisions"].items()} == REQUIRED_BLOCKS


def test_operations_waiting_for_a_new_proposal_are_refused_until_decided() -> None:
    pending = {
        op["operationId"]: op["x-aleekhan-pending-proposal"]
        for _p, _m, op in phase05_operations()
        if "x-aleekhan-pending-proposal" in op
    }
    assert pending == REQUIRED_PENDING
    assert _conv()["pending_new_decisions"] == REQUIRED_PENDING
    ops = _ops()
    for op_id, proposal in pending.items():
        assert PROPOSAL.match(proposal), op_id
        assert "409" in ops[op_id]["responses"] and "RULE_NOT_APPROVED" in ops[op_id]["description"], op_id


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase05_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS
    for op_id, op in _ops().items():
        if re.match(r"^(approve|reject|apply(?!Forecast)|revoke)", op_id):
            assert op.get("x-aleekhan-mfa-step-up") is True, op_id


def _phase05_schema_names() -> set[str]:
    """Schemas reachable from a PHASE_05 operation (request bodies and responses)."""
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

    for _p, _m, op in phase05_operations():
        walk(op.get("requestBody", {}))
        walk(op["responses"])
    return seen


def test_minutes_stay_separate_and_no_money_or_swu_field_exists() -> None:
    schemas = oc.spec()["components"]["schemas"]
    names = _phase05_schema_names()
    assert "DurationSet" in names  # scenario-only estimates keep the four typed durations
    for name in names:
        for prop in schemas[name].get("properties", {}):
            assert not FORBIDDEN_PROPERTY.search(prop), (name, prop)
            assert prop not in {"total_minutes", "total_time", "total_seconds"}, (name, prop)
    alloc = schemas["ResourceAllocation"]["properties"]
    assert {"person_min", "machine_min"} <= set(alloc)
    member = schemas["WorkforceMember"]["properties"]
    assert set(member) == {
        "member_id",
        "display_label",
        "user_id",
        "home_line_id",
        "crew_code",
        "status",
        "row_version",
    }


def test_proposed_refusal_reasons_use_existing_top_level_codes() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    implemented = set(_schema("ErrorCode")["enum"])
    reasons = _conv()["refusal_reasons"]
    assert set(reasons.values()) <= EXISTING_TOP_LEVEL <= implemented
    assert not set(reasons) & implemented  # reasons live in errors[].code, ErrorCode is unchanged
    assert {
        "NO_APPROVED_STANDARD",
        "CALENDAR_NOT_APPROVED",
        "RESOURCE_DOUBLE_BOOKED",
        "SOLVER_RESULT_NOT_FEASIBLE",
    } <= set(reasons)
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
    text = oc.OPENAPI_PATH.read_text(encoding="utf-8")
    assert yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 - SafeLoader subclass
