"""05.4 contract parity of the PHASE_05 endpoints with docs/api/openapi-draft.yaml (0.15.0-draft, 05.6: +4).

Successor of ``test_api_contract_planned_phase05`` (05.1 planned rules): 97 of the 99 PHASE_05 operations
are now IMPLEMENTED, so the rules pin what is served:

* the two operations kept PLANNED (``getProgramMaterialRequirements``, ``screenCapacity``) carry
  ``x-aleekhan-planned-reason`` and are not routed; every other PHASE_05 path (tags ``planning-program`` /
  ``planning-capacity`` / ``planning-schedule`` / ``resources`` / ``maintenance``) is routed under its
  owning-module prefix with exactly its contract permission;
* session + matrix v5.0 permission everywhere (none public; DEC-084 (a) APPROVED); the seeded permission
  catalogue == the operations' permissions, MFA flags and holders; the eight approvals and
  ``planning.schedule.apply`` need fresh MFA;
* PROVISIONAL decisions are named by ``x-aleekhan-provisional-by`` (they exist in the register as
  PROVISIONAL), never by ``x-aleekhan-decided-by``; 06.8 rework 1: none is left (all approved 2026-12-24
  08:23 UTC); ``approveFastTrackRequest`` is decided by DEC-014 yet still declares ``x-aleekhan-closed-by``
  DEC-014 and 409 (the FastTrack limit and freeze period are open);
* mutations carry ``Idempotency-Key`` except the side-effect free preview; PATCH and actions on an existing
  record carry ``If-Match`` (and ``startScenarioRun``, which checks the scenario version);
  ``startScenarioRun`` answers 202; request-body specs (``api/phase05/bodies``) == the OpenAPI request
  schemas;
* person-min / machine-min stay separate, no money / SWU field (DEC-012), WHAT_IF kinds next to the
  committable kinds, FEASIBLE / UNKNOWN apart from OPTIMAL; ``Commitment.schedule_version_id`` is NOT NULL
  as in the DB; refusal reasons == the engine catalogue (``ErrorCode`` unchanged);
* real sessions on EVERY implemented operation: no Idempotency-Key 428, missing / weak / malformed If-Match
  428 / 412 / 400, an unknown record 404 (never 500; 409 for the closed FastTrack approval), and the role x
  operation grid of matrix v5.0 (incl. ``planning_manager``, ``maintenance_officer``, ``line_supervisor``;
  ``employee`` 403 everywhere) - each response validated against the contract.
"""

from __future__ import annotations

import csv
import re
import uuid
from typing import Any

import pytest

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES, F
from platform_core.api.phase05.bodies import PHASE05_BODIES
from platform_core.identity.models import Permission, RolePermission
from platform_core.planning.refusals import REASON_CODE

from . import openapi_contract as oc
from .authz_urls import production_routes
from .phase01_api import code, session_client, superuser, with_roles
from .test_api_phase02_contract import _check_field

PHASE05_TAGS = {"planning-program", "planning-capacity", "planning-schedule", "resources", "maintenance"}
PREFIXES = ("/planning/", "/resources/", "/maintenance/")
PERMISSION = re.compile(r"^(planning|resource|maintenance)\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
DEC = re.compile(r"^DEC-[0-9]{3}$")
MUTATING = {"post", "put", "patch", "delete"}
SIDE_EFFECT_FREE = {"previewForecastConsumption"}
KEPT_PLANNED = {"getProgramMaterialRequirements", "screenCapacity"}
SUB_COLLECTIONS = {
    "versions",
    "forecast-lines",
    "revisions",
    "skills",
    "absences",
    "transfers",
    "estimates",
    "runs",
}
IF_MATCH_ON_CREATE = {"startScenarioRun"}  # the scenario's version: the run solves exactly what was reviewed
CLOSED = {"approveFastTrackRequest": ("DEC-014", "FASTTRACK_RULE_NOT_APPROVED")}
# 06.8 rework 1 (REV-1100): the employer approved every PROVISIONAL item on 2026-12-24 08:23 UTC; the six
# markers below moved from ``x-aleekhan-provisional-by`` to ``x-aleekhan-decided-by`` (behaviour unchanged)
PROVISIONAL: dict[str, set[str]] = {}
DECIDED_2026_12_24 = {
    "approveCalendarRevision": {"DEC-034"},
    "approveProgramVersion": {"DEC-090"},
    "registerMachine": {"DEC-087"},
    "approveMachineSlots": {"DEC-087"},
    "approveResourceTransfer": {"DEC-091"},
    "approveFastTrackRequest": {"DEC-014"},
}
# partly open parts of approved decisions: listed in the contract and never presented as decided
OPEN_PARTS = {"DEC-014", "DEC-034", "DEC-088"}
# 06.1 moved these from PROVISIONAL to ``x-aleekhan-decided-by`` (the decisions are APPROVED); REV-0602 (06.1
# review): pinned here so an accidental drop of a decided-by marker fails (same check as phase03
# NOW_DECIDED_OPS)
NOW_DECIDED = {
    "approveCalendarRevision": {"DEC-013", "DEC-034"},
    "applyScenarioRun": {"DEC-013", "DEC-085"},
    "applyForecastConsumption": {"DEC-089"},
    "createWorkforceMember": {"DEC-086"},
    "proposeMemberSkill": {"DEC-086"},
    "approveMemberSkill": {"DEC-086"},
    "recordPlannedAbsence": {"DEC-086"},
    **{k: v for k, v in DECIDED_2026_12_24.items() if k != "approveCalendarRevision"},
}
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
FORBIDDEN_PROPERTY = re.compile(r"(^|_)(cost|price|salary|wage|rial|toman|amount|swu)(_|$)", re.IGNORECASE)
NESTED_BODIES = {
    "ShiftDefinition",
    "CalendarBreak",
    "CalendarWeekDay",
    "CalendarRotation",
    "CalendarRotationCrew",
    "CalendarException",
    "DurationSet",
    "CapacityScenarioDemandScope",
}
OWNER, VIEWER, PO, PLM, PM = (
    "owner_admin",
    "management_viewer",
    "planning_officer",
    "planning_manager",
    "production_manager",
)
MNT, LSUP, CM = "maintenance_officer", "line_supervisor", "commercial_manager"
# matrix v5.0 (DEC-084 (a) APPROVED, PERMISSION_MATRIX_DRAFT section 13) - pinned independently of 0049
GRANTS: dict[str, set[str]] = {
    "planning.program.read": {OWNER, VIEWER, PO, PLM, PM, CM},
    "planning.program.manage": {PO, PLM},
    "planning.program.approve": {OWNER, PLM},
    "planning.demand.read": {OWNER, VIEWER, PO, PLM, PM, LSUP, CM},
    "planning.capacity.read": {OWNER, VIEWER, PO, PLM, PM, MNT, LSUP},
    "planning.scenario.read": {OWNER, VIEWER, PO, PLM, PM, LSUP},
    "planning.scenario.manage": {PO, PLM, LSUP},
    "planning.scenario.approve": {OWNER, PLM},
    "planning.schedule.read": {OWNER, VIEWER, PO, PLM, PM, MNT, LSUP, CM},
    "planning.schedule.apply": {PO, PLM},
    "planning.transfer.approve": {OWNER, PLM},
    "planning.estimate.approve": {PLM},
    "planning.fasttrack.request": {PO, PLM, CM},
    "planning.fasttrack.approve": {OWNER, PLM},
    "resource.line.read": {OWNER, VIEWER, PO, PLM, PM, MNT, LSUP},
    "resource.line.manage": {PLM, PM},
    "resource.calendar.read": {OWNER, VIEWER, PO, PLM, PM, MNT, LSUP},
    "resource.calendar.manage": {PLM, PM},
    "resource.calendar.approve": {OWNER, PM},
    "resource.workforce.read": {OWNER, PO, PLM, PM, LSUP},
    "resource.workforce.manage": {PLM, PM},
    "resource.skill.approve": {OWNER, PM},
    "resource.absence.read": {PO, PLM, PM, LSUP},
    "resource.absence.manage": {PM, LSUP},
    "maintenance.machine.read": {OWNER, VIEWER, PO, PLM, PM, MNT, LSUP},
    "maintenance.machine.manage": {MNT},
    "maintenance.machine.approve": {OWNER, PM},
    "maintenance.downtime.record": {PM, MNT, LSUP},
    "maintenance.downtime.release": {PM, MNT},
}
GRID_ROLES = (OWNER, VIEWER, PO, PLM, PM, MNT, LSUP, CM, "employee")


def all_phase05_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, op) for p, m, op in oc.operations() if set(op["tags"]) & PHASE05_TAGS]


def phase05_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [o for o in all_phase05_operations() if o[2]["operationId"] not in KEPT_PLANNED]


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in phase05_operations()}


def _param_refs(path: str, op: dict[str, Any]) -> set[str]:
    item = oc.spec()["paths"][path]
    refs = [p.get("$ref", "") for p in item.get("parameters", []) + op.get("parameters", [])]
    return {r.rsplit("/", 1)[-1] for r in refs}


def _decision_status() -> dict[str, str]:
    log = oc.REPO_ROOT / "control" / "decisions" / "DECISION_LOG.csv"
    with log.open(encoding="utf-8", newline="") as fh:
        return {row["decision_id"]: row["status"] for row in csv.DictReader(fh)}


def _schema(name: str) -> dict[str, Any]:
    node: dict[str, Any] = oc.spec()["components"]["schemas"][name]
    return node


# ---------------------------------------------------------------------------------------- static rules
def test_phase05_operations_are_implemented_except_the_two_kept_planned() -> None:
    every = all_phase05_operations()
    assert len(every) == 103  # 05.6: + input freshness, repair needs (list / get / resolve)
    assert len(phase05_operations()) == 101
    planned = oc.planned_paths()
    for path, _m, op in every:
        item = oc.spec()["paths"][path]
        assert path.startswith(PREFIXES), path
        if op["operationId"] in KEPT_PLANNED:
            assert path in planned, path
            assert len(item.get("x-aleekhan-planned-reason", "")) > 40, path
        else:
            assert path not in planned and "x-aleekhan-step" not in item, path
    assert {op["operationId"] for p, _m, op in every if p in planned} == KEPT_PLANNED
    # PHASE_04 DEC-011 item 6 (was 0.22.0: DEC-011; 0.21.0: 06.1 / 06.4; 06.6; 06.8; 06.8 final + rw1)
    assert oc.spec()["info"]["version"] == "0.23.0-draft"


def test_contract_conventions_name_the_phase05_rules() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    assert "planned_phase05" not in conv
    impl = conv["implemented_phase05"]
    assert set(impl["tags"]) == PHASE05_TAGS and impl["step"] == "05.4"
    assert set(impl["side_effect_free_operations"]) == SIDE_EFFECT_FREE
    assert set(impl["sub_collections"]) | {"runs"} == SUB_COLLECTIONS
    assert impl["closed_operations"] == {k: v[0] for k, v in CLOSED.items()}
    assert set(impl["planned_operations"]) == KEPT_PLANNED
    assert {k: set(v) for k, v in impl["provisional_operations"].items()} == PROVISIONAL
    assert {k: set(v) for k, v in impl["decided_2026_12_24_operations"].items()} == DECIDED_2026_12_24
    assert set(impl["open_parts"]) == OPEN_PARTS
    assert "freeze period" in impl["open_parts"]["DEC-014"] and "overtime" in impl["open_parts"]["DEC-034"]
    assert set(impl["asynchronous_operations"]) == {"startScenarioRun"}
    assert conv["phase05_refusal_reasons"] == {r.value: c.value for r, c in REASON_CODE.items()}
    implemented = set(_schema("ErrorCode")["enum"])
    assert set(conv["phase05_refusal_reasons"].values()) <= implemented
    assert not set(conv["phase05_refusal_reasons"]) & implemented  # reasons live in errors[].code


def test_every_phase05_operation_needs_session_and_a_matrix_v5_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    status = _decision_status()
    seen_provisional: dict[str, set[str]] = {}
    seen_decided: dict[str, set[str]] = {}
    for path, method, op in phase05_operations():
        op_id = op["operationId"]
        sec = op.get("security", oc.spec()["security"])
        assert sec and all(req and set(req) <= schemes for req in sec), op_id
        assert PERMISSION.match(op.get("x-aleekhan-permission", "")), op_id
        assert op["x-aleekhan-permission"] in GRANTS, op_id
        assert {"401", "403", "429"} <= set(op["responses"]), op_id
        if "{" in path or method == "post":
            assert "404" in op["responses"], op_id  # out of scope / unknown reference = 404 (BOLA)
        assert "x-aleekhan-blocked-by" not in op and "x-aleekhan-pending-proposal" not in op, op_id
        assert "deny by default; no role holds it" not in op["description"], op_id
        assert "PENDING new decision" not in op["description"], op_id
        for d in op.get("x-aleekhan-decided-by", []):
            assert DEC.match(d) and status.get(d) == "APPROVED", (op_id, d)
            seen_decided.setdefault(op_id, set()).add(d)
        for d in op.get("x-aleekhan-provisional-by", []):
            assert DEC.match(d) and status.get(d) == "PROVISIONAL", (op_id, d)
            seen_provisional.setdefault(op_id, set()).add(d)
    assert seen_provisional == PROVISIONAL
    for op_id, decs in NOW_DECIDED.items():  # REV-0602
        assert decs <= seen_decided.get(op_id, set()), op_id
    for op_id, decs in DECIDED_2026_12_24.items():  # REV-1100
        assert decs <= seen_decided.get(op_id, set()), op_id
        assert "PROVISIONAL" not in _ops()[op_id]["description"], op_id
    assert not set(NOW_DECIDED) & set(PROVISIONAL)


def test_closed_fasttrack_approval_answers_rule_not_approved() -> None:
    ops = _ops()
    closed = {k: v for k, v in ops.items() if "x-aleekhan-closed-by" in v}
    assert set(closed) == set(CLOSED)
    for op_id, (dec, reason) in CLOSED.items():
        op = closed[op_id]
        assert op["x-aleekhan-closed-by"] == {"decision_id": dec, "reason": reason}, op_id
        assert REASON_CODE[next(r for r in REASON_CODE if r.value == reason)].value == "RULE_NOT_APPROVED"
        assert "409" in op["responses"] and "RULE_NOT_APPROVED" in op["description"], op_id


def test_phase05_mutations_require_idempotency_and_if_match() -> None:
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
        assert ("IfMatch" in refs) is (method == "patch" or is_action or op_id in IF_MATCH_ON_CREATE), op_id
        if "IfMatch" in refs:
            assert "412" in op["responses"], op_id


def test_solver_runs_are_asynchronous() -> None:
    op = _ops()["startScenarioRun"]
    assert set(r for r in op["responses"] if r.startswith("2")) == {"202"}
    assert _schema("ScenarioRun")["properties"]["state"]["enum"] == [
        "QUEUED",
        "RUNNING",
        "CANCEL_REQUESTED",
        "CANCELLED",
        "SUCCEEDED",
        "FAILED",
    ]
    assert {"OPTIMAL", "FEASIBLE", "UNKNOWN", "INFEASIBLE"} <= set(_schema("SolverStatus")["enum"])
    kinds = set(_schema("CapacityScenarioKind")["enum"])
    assert {"WHAT_IF", "WHAT_IF_UNVERIFIED", "COMMIT_CANDIDATE", "REPAIR"} == kinds


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase05_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS
    for op_id, op in _ops().items():
        if re.match(r"^(approve|reject|revoke|apply)", op_id) and op_id not in {"applyForecastConsumption"}:
            assert op.get("x-aleekhan-mfa-step-up") is True, op_id


def _phase05_schema_names() -> set[str]:
    seen: set[str] = set()
    todo: list[Any] = [op for _p, _m, op in phase05_operations()]
    while todo:
        node = todo.pop()
        if isinstance(node, dict):
            ref = node.get("$ref", "")
            if ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[-1]
                if name not in seen:
                    seen.add(name)
                    todo.append(_schema(name))
            todo.extend(node.values())
        elif isinstance(node, list):
            todo.extend(node)
    return seen


def test_minutes_stay_separate_no_money_or_swu_field_and_db_aligned_nullability() -> None:
    for name in _phase05_schema_names():
        for prop in _schema(name).get("properties", {}):
            assert not FORBIDDEN_PROPERTY.search(prop), (name, prop)
            assert prop not in {"total_minutes", "total_time"}, (name, prop)
    alloc = _schema("ResourceAllocation")["properties"]
    assert {"person_min", "machine_min"} <= set(alloc)
    # 05.2 gap closed: planning_commitment.schedule_version_id is NOT NULL in the DB
    assert _schema("Commitment")["properties"]["schedule_version_id"] == {"type": "string", "format": "uuid"}
    for _p, _m, op in phase05_operations():
        for resp in op["responses"].values():
            for media in resp.get("content", {}):
                assert media == "application/json", (op["operationId"], media)


# ---------------------------------------------------------------------------------------- body parity
def _phase05_body_names() -> set[str]:
    names: set[str] = set()
    for _p, _m, op in phase05_operations():
        ref = (
            op.get("requestBody", {})
            .get("content", {})
            .get("application/json", {})
            .get("schema", {})
            .get("$ref")
        )
        if ref:
            names.add(ref.rsplit("/", 1)[-1])
    return names


def _check(where: str, spec: F, schema: dict[str, Any]) -> None:
    """``_check_field`` plus a nullable nested object (``oneOf: [$ref, null]``)."""
    if spec.kind == "obj" and "oneOf" in schema:
        refs = [x["$ref"] for x in schema["oneOf"] if "$ref" in x]
        assert len(refs) == 1 and refs[0].rsplit("/", 1)[-1] == spec.nested, where
        assert spec.nullable is any(x.get("type") == "null" for x in schema["oneOf"]), where
        return
    _check_field(where, spec, schema)


def test_request_body_specs_equal_the_openapi_request_schemas() -> None:
    names = _phase05_body_names() | NESTED_BODIES
    assert names <= set(BODIES), sorted(names - set(BODIES))
    assert set(PHASE05_BODIES) <= names, sorted(set(PHASE05_BODIES) - names)
    for name in sorted(names):
        schema = _schema(name)
        assert schema.get("additionalProperties") is False, name
        props = schema["properties"]
        assert set(BODIES[name]) == set(props), (name, sorted(set(BODIES[name]) ^ set(props)))
        assert {k for k, f in BODIES[name].items() if f.required} == set(schema.get("required", [])), name
        for prop, spec in BODIES[name].items():
            _check(f"{name}.{prop}", spec, props[prop])


def _template(route: str) -> str:
    return re.sub(r"<(?:[a-z]+:)?([a-z_]+)>", lambda m: "{" + m.group(1) + "}", route)


def test_every_phase05_operation_is_routed_with_its_contract_permission() -> None:
    routed = {_template(route).removeprefix("api/v1"): view for route, view in production_routes()}
    for path, method, op in phase05_operations():
        view = routed[path]
        assert hasattr(view, method), (method, path)
        assert set(view.permission_classes) == {permissions.ScopedPermission}, op["operationId"]
        unsafe = method in MUTATING
        action = view.write_action if unsafe and view.write_action else view.required_action
        assert action == op["x-aleekhan-permission"], (op["operationId"], action)
        if unsafe:
            assert view.idempotent is (op["operationId"] not in SIDE_EFFECT_FREE), op["operationId"]
    for path, _m, op in all_phase05_operations():
        if op["operationId"] in KEPT_PLANNED:
            assert path not in routed, path


@pytest.mark.django_db
def test_seeded_phase05_permissions_equal_the_operations_mfa_flags_and_holders() -> None:
    operations: dict[str, set[bool]] = {}
    for _p, _m, op in phase05_operations():
        operations.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    seeded = {p.action: p.mfa_step_up for p in Permission.objects.filter(decision_id="DEC-084")}
    assert len(seeded) == 29
    assert {a: {m} for a, m in seeded.items()} == operations
    held: dict[str, set[str]] = {}
    for action, role in RolePermission.objects.filter(permission__action__in=list(seeded)).values_list(
        "permission__action", "role__code"
    ):
        held.setdefault(action, set()).add(role)
    assert held == GRANTS


# ------------------------------------------------------------------------- real-session preconditions
def _url(path: str) -> str:
    return oc.BASE_PATH + re.sub(r"\{([a-z_]+)\}", lambda m: str(uuid.uuid4()), path)


def _call(c: Any, method: str, url: str, **headers: Any) -> Any:
    return getattr(c, method)(url, "{}", content_type="application/json", **headers)


ALL_OPS = phase05_operations()
WRITES = [(p, m, op) for p, m, op in ALL_OPS if m in MUTATING and op["operationId"] not in SIDE_EFFECT_FREE]
IF_MATCH_WRITES = [w for w in WRITES if "IfMatch" in _param_refs(w[0], w[2])]
RECORD_OPS = [o for o in ALL_OPS if "{" in o[0]]
RECORD_READS = [o for o in RECORD_OPS if o[1] == "get"]
RECORD_WRITES = [o for o in RECORD_OPS if o[1] != "get"]


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(("path", "method", "op"), WRITES, ids=[w[2]["operationId"] for w in WRITES])
def test_every_write_requires_an_idempotency_key(path: str, method: str, op: dict[str, Any]) -> None:
    c = session_client(superuser())
    r = _call(c, method, _url(path))
    assert r.status_code == 428 and code(r) == "IDEMPOTENCY_KEY_REQUIRED", (op["operationId"], r.content)
    oc.validate_response(path, method, r)
    r = _call(c, method, _url(path), HTTP_IDEMPOTENCY_KEY="not-a-uuid")
    assert r.status_code == 400 and code(r) == "VALIDATION_FAILED", op["operationId"]


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), IF_MATCH_WRITES, ids=[w[2]["operationId"] for w in IF_MATCH_WRITES]
)
def test_every_versioned_write_requires_if_match(path: str, method: str, op: dict[str, Any]) -> None:
    c = session_client(superuser())
    key = {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}
    r = _call(c, method, _url(path), **key)
    assert r.status_code == 428 and code(r) == "PRECONDITION_REQUIRED", (op["operationId"], r.content)
    oc.validate_response(path, method, r)
    r = _call(c, method, _url(path), HTTP_IF_MATCH='W/"1"', **key)
    assert r.status_code == 412 and code(r) == "VERSION_CONFLICT", op["operationId"]
    oc.validate_response(path, method, r)
    r = _call(c, method, _url(path), HTTP_IF_MATCH="garbage", **key)
    assert r.status_code == 400 and code(r) == "VALIDATION_FAILED", op["operationId"]


def _probe(c: Any, path: str, method: str) -> Any:
    if method == "get":
        return c.get(_url(path))
    return _call(c, method, _url(path), HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), HTTP_IF_MATCH='"1"')


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), RECORD_READS, ids=[o[2]["operationId"] for o in RECORD_READS]
)
def test_unknown_record_read_is_404_never_500(path: str, method: str, op: dict[str, Any]) -> None:
    r = _probe(session_client(superuser()), path, method)
    assert r.status_code in (400, 404), (op["operationId"], r.status_code, r.content)
    oc.validate_response(path, method, r)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), RECORD_WRITES, ids=[o[2]["operationId"] for o in RECORD_WRITES]
)
def test_unknown_record_write_is_404_or_a_body_error_never_500(
    path: str, method: str, op: dict[str, Any]
) -> None:
    r = _probe(session_client(superuser()), path, method)
    allowed = (400, 404, 409) if op["operationId"] in CLOSED else (400, 404)
    assert r.status_code in allowed, (op["operationId"], r.status_code, r.content)
    if r.status_code == 409:
        assert code(r) == "RULE_NOT_APPROVED", (op["operationId"], r.content)
    oc.validate_response(path, method, r)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", GRID_ROLES)
def test_role_by_operation_grid_of_matrix_v5(role: str) -> None:
    """Every implemented PHASE_05 operation for one role of matrix v5.0 (GLOBAL assignment): without the
    permission
    403 ACCESS_DENIED; a holder passes the permission gate (any answer but 403 / 5xx: 404 for a random id,
    400 for an
    empty body or a missing window, 200 for a list). Each response is validated against the contract."""
    c = session_client(with_roles(role))
    for path, method, op in ALL_OPS:
        holds = role in GRANTS[op["x-aleekhan-permission"]]
        r = _probe(c, path, method)
        if holds:
            assert r.status_code != 403 and r.status_code < 500, (
                role,
                op["operationId"],
                r.status_code,
                r.content,
            )
        else:
            assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (
                role,
                op["operationId"],
                r.status_code,
            )
        oc.validate_response(path, method, r)
