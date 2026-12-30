"""03.4 contract parity of the PHASE_03 endpoints with docs/api/openapi-draft.yaml (0.10.0-draft).

Successor of ``test_api_contract_planned_phase03`` (03.1 / 03.2 planned rules): every PHASE_03 operation is
now IMPLEMENTED, so the rules pin what is served:

* no planned path is left; every PHASE_03 path is routed (route parity in ``test_api_contract``) under
  its module prefix; decided-by names APPROVED decisions only; release keeps its PHASE_04 dependency
  marker and the die-code reservation its DEC-008 guard;
* session + matrix v3.0 permission everywhere (none public); mutations carry ``Idempotency-Key`` except
  the two side-effect free POSTs; actions on an existing resource carry ``If-Match``;
* request-body specs (``api/phase03/bodies``) == the OpenAPI request schemas; every routed view checks exactly
  the contract permission; the seeded permission catalogue (matrix v3.0, DEC-062) == the operations'
  permissions and MFA flags; the refusal reasons of the contract == the engine catalogue;
* 14-digit die codes are ``Code14`` strings, cliche codes never; REV-0334: no golden row is ever accepted;
  DEC-071 (b) PROVISIONAL (03.6): the only die-code rule writes are the three MFA operations of
  ``engineering.die_code.issue``; DEC-073 (a) PROVISIONAL: ``retryExtractionRun`` (matrix v3.2);
* real sessions on EVERY operation: no Idempotency-Key 428, missing / weak / malformed If-Match 428 / 412 /
  400, ``employee`` 403 everywhere, ``management_viewer`` 403 on every write - each response validated against
  the contract.
"""

from __future__ import annotations

import csv
import re
import uuid
from typing import Any

import pytest

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES
from platform_core.api.phase03.bodies import PHASE03_BODIES
from platform_core.authz import policy as P
from platform_core.engineering.refusals import REASON_CODE
from platform_core.identity.models import Permission

from . import openapi_contract as oc
from .authz_urls import production_routes
from .phase01_api import code, session_client, superuser, with_roles
from .test_api_phase02_contract import _check_field

PHASE03_TAGS = {"engineering", "supply", "toolroom"}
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
# POST on these sub-collections creates a child (or queues a run): no If-Match on the parent.
SUB_COLLECTIONS = {
    "revisions",
    "compatibilities",
    "extraction-runs",
    "follow-ups",
    "supplier-promises",
    "links",
    "link-suggestions",
    "die-codes",
}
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
REQUIRED_DECIDED = {
    "approveDxfArtifactAsCurrent": {"DEC-029"},
    "reserveDieCode": {"DEC-007", "DEC-008"},
    "reissueDieCode": {"DEC-008"},
    "proposeDieTrackerLink": {"DEC-007"},
    "decideDieTrackerLink": {"DEC-007"},
    "resolveClicheConflict": {"DEC-009"},
    "recordToolReceipt": {"DEC-064"},
}
REMOVED = {
    "updateDie",
    "updateCliche",
    "issueDieCode",
    "linkDieCandidateToTracker",
    "reconcileDieTrackerEntry",
}
ADDED_IN_03_4 = {
    "rejectDxfArtifact",
    "listExtractionRuns",
    "getDxfCounts",
    "registerDieCandidate",
    "proposeDieTrackerLink",
    "suggestDieTrackerLinks",
    "decideDieTrackerLink",
    "reserveDieCode",
    "confirmDieCode",
    "cancelDieCode",
    "reissueDieCode",
    "listDieCodeRules",
    "inspectToolInstance",
    "listToolroomLocations",
    "startToolFabrication",
}


# 03.6: DEC-071 (b) / DEC-073 (a), applied PROVISIONAL (DEC-068 default), APPROVED by the employer 2026-12-17;
# 06.1 moved their contract markers from x-aleekhan-provisional-by to x-aleekhan-decided-by.
ADDED_IN_03_6 = {
    "createDieCodeRule",
    "getDieCodeRule",
    "recordDieCodeRuleGoldenRun",
    "activateDieCodeRule",
    "retryExtractionRun",
}
PROVISIONAL_OPS: dict[str, set[str]] = {}
NOW_DECIDED_OPS = {
    "createDieCodeRule": {"DEC-071"},
    "recordDieCodeRuleGoldenRun": {"DEC-069", "DEC-071"},
    "activateDieCodeRule": {"DEC-071"},
    "retryExtractionRun": {"DEC-073"},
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


def _schema(name: str) -> dict[str, Any]:
    node: dict[str, Any] = oc.spec()["components"]["schemas"][name]
    return node


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in phase03_operations()}


# ---------------------------------------------------------------------------------------- static rules
def test_every_phase03_operation_is_implemented_and_nothing_is_planned() -> None:
    ops = phase03_operations()
    assert len(ops) == 112
    # 04.1 adds PLANNED PHASE_04 paths (other tags); no PHASE_03 path may be planned.
    assert not {path for path, _m, _op in ops} & oc.planned_paths()
    for path, _m, _op in ops:
        item = oc.spec()["paths"][path]
        assert path.startswith(PREFIXES), path  # owning-module prefix
        assert "x-aleekhan-step" not in item and oc.PLANNED_MARKER not in item, path
    ids = set(_ops())
    assert ADDED_IN_03_4 <= ids and ADDED_IN_03_6 <= ids and not REMOVED & ids
    # PHASE_04 DEC-011 item 6 (was 0.22.0: DEC-011; 0.21.0: 05.1 / 06.1; 05.6; 06.4; 06.6; 06.8 final + rw1)
    assert oc.spec()["info"]["version"] == "0.23.0-draft"


def test_contract_conventions_name_the_phase03_rules() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    assert "planned_phase03" not in conv
    impl = conv["implemented_phase03"]
    assert set(impl["tags"]) == PHASE03_TAGS and impl["step"] == "03.4"
    assert set(impl["side_effect_free_operations"]) == SIDE_EFFECT_FREE
    assert conv["planned_error_codes"] == {}
    assert conv["phase03_refusal_reasons"] == {r.value: c.value for r, c in REASON_CODE.items()}
    assert set(conv["phase03_refusal_reasons"].values()) <= set(_schema("ErrorCode")["enum"])


def test_every_phase03_operation_needs_session_and_a_decided_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    approved = {d for d, s in _decision_status().items() if s == "APPROVED"}
    decided: dict[str, set[str]] = {}
    for path, method, op in phase03_operations():
        sec = op.get("security", oc.spec()["security"])
        assert sec and all(req and set(req) <= schemes for req in sec), (method, path)
        assert PERMISSION.match(op.get("x-aleekhan-permission", "")), op["operationId"]
        assert {"401", "403", "429"} <= set(op["responses"]), op["operationId"]
        if "{" in path:
            assert "404" in op["responses"], op["operationId"]  # out of scope = 404 (BOLA/IDOR)
        assert "x-aleekhan-blocked-by" not in op, op["operationId"]
        for d in op.get("x-aleekhan-decided-by", []):
            assert DEC.match(d) and d in approved, (op["operationId"], d)
            decided.setdefault(op["operationId"], set()).add(d)
    for op_id, needed in REQUIRED_DECIDED.items():
        assert needed <= decided.get(op_id, set()), op_id
    # a PROVISIONAL (DEC-068 default) decision is named separately and never as decided-by
    status = _decision_status()
    provisional = {
        op["operationId"]: set(op["x-aleekhan-provisional-by"])
        for _p, _m, op in phase03_operations()
        if "x-aleekhan-provisional-by" in op
    }
    assert provisional == PROVISIONAL_OPS
    for op_id, decs in NOW_DECIDED_OPS.items():
        assert decs <= decided.get(op_id, set()), op_id
    for op_id, decs in provisional.items():
        assert all(DEC.match(d) and status.get(d) in ("PROVISIONAL", "APPROVED") for d in decs), op_id
    ops = _ops()
    deps = {
        k: v["x-aleekhan-blocked-by-dependency"]
        for k, v in ops.items()
        if "x-aleekhan-blocked-by-dependency" in v
    }
    assert deps == {}  # 04.4: the release runs the PHASE_04 release rule set (DEC-075)
    assert ops["releaseTechnicalPackage"]["x-aleekhan-decided-by"] == ["DEC-075"]
    for op_id, words in (
        ("releaseTechnicalPackage", ("STATE_TRANSITION_NOT_ALLOWED", "RELEASE_HAS_PROBLEMS", "DEC-075")),
        ("reserveDieCode", ("RULE_NOT_APPROVED", "NO_ACTIVE_DIE_CODE_RULE", "NEAR_DUPLICATE_DIE_NAME")),
    ):
        assert "409" in ops[op_id]["responses"]
        assert all(w in ops[op_id]["description"] for w in words), op_id


def test_phase03_mutations_require_idempotency_and_if_match() -> None:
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
        assert ("IfMatch" in refs) is is_action, op_id
        if is_action:
            assert "412" in op["responses"], op_id


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase03_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS


def test_die_codes_are_code14_and_cliche_codes_are_not() -> None:
    code14 = {"$ref": "#/components/schemas/Code14"}
    for name, prop in (
        ("Die", "die_code"),
        ("DieTrackerEntry", "die_code"),
        ("DieCandidate", "linked_die_code"),
    ):
        assert code14 in _schema(name)["properties"][prop]["oneOf"], name
    assert _schema("DieCode")["properties"]["code"] == code14
    for name in ("Die", "DieTrackerEntry", "DieCode"):
        assert _schema(name)["properties"]["code_namespace"]["enum"] == ["die_code"], name
    for name in ("Cliche", "ClicheCreateRequest", "ClicheConflict"):
        prop = _schema(name)["properties"]["cliche_code"]
        assert prop.get("type") == "string" and "$ref" not in prop and "oneOf" not in prop, name
        assert prop.get("pattern") != _schema("Code14")["pattern"], name


def test_die_code_rule_writes_are_the_dec071_mfa_operations_and_never_take_golden_rows() -> None:
    """REV-0334 + DEC-071 (b) PROVISIONAL: the only rule writes are create / golden run / activate, each
    ``engineering.die_code.issue`` with fresh MFA; the golden run names an import batch only (no rows)."""
    writes = {
        op["operationId"]: op
        for path, method, op in phase03_operations()
        if "die-code-rule" in path and method != "get"
    }
    assert set(writes) == {"createDieCodeRule", "recordDieCodeRuleGoldenRun", "activateDieCodeRule"}
    for op_id, op in writes.items():
        assert op["x-aleekhan-permission"] == "engineering.die_code.issue", op_id
        assert op.get("x-aleekhan-mfa-step-up") is True, op_id
    assert set(PHASE03_BODIES["DieCodeRuleGoldenRunRequest"]) == {"import_batch_id"}
    for name, spec in PHASE03_BODIES.items():
        assert not any("row" in f for f in spec), name  # no caller-supplied register / golden rows
    routed = {r for r, _v in production_routes()}
    golden = [r for r in routed if "die-code-rule" in r and "golden" in r]
    assert golden == ["api/v1/engineering/die-code-rules/<uuid:die_code_rule_id>/golden-run"]


def test_read_models_mark_undecided_and_later_phase_figures() -> None:
    marker = {"$ref": "#/components/schemas/RuleNotApprovedMarker"}
    assert _schema("ToolFabricationRequestSummary")["properties"]["at_risk"] == marker
    assert _schema("ToolFabricationCounts")["properties"]["at_risk"] == marker
    assert _schema("EngineeringChangeImpact")["properties"]["at_risk"] == marker
    assert _schema("TechnicalPackage")["properties"]["release_lock"]["$ref"].endswith("PackageReleaseLock")
    sections = _schema("Phase03UnavailableSections")["items"]["properties"]["section"]["enum"]
    assert set(sections) == {"serial_usage", "rahkaran_reconciliation", "supplier_master"}


def _phase03_schema_names() -> set[str]:
    seen: set[str] = set()
    todo: list[Any] = [op for _p, _m, op in phase03_operations()]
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


def test_no_phase03_schema_types_a_code_or_dimension_as_a_number() -> None:
    suspicious = re.compile(
        r"^(code|codes|die_code|linked_die_code|cliche_code|product_no|min_[xy]|max_[xy])$|_(mm|cm)$"
    )
    names = _phase03_schema_names()
    assert {"Die", "DieCode", "Cliche", "SkivingRegion", "ToolFabricationRequest"} <= names
    for name in names:
        for prop_name, prop in _schema(name).get("properties", {}).items():
            if suspicious.search(prop_name):
                types = prop.get("type", "string")
                types = types if isinstance(types, list) else [types]
                assert "integer" not in types and "number" not in types, (name, prop_name)


# ---------------------------------------------------------------------------------------- body parity
def _phase03_body_names() -> set[str]:
    names: set[str] = set()
    for _p, _m, op in phase03_operations():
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


def test_request_body_specs_equal_the_openapi_request_schemas() -> None:
    nested = {"NewDieProposal", "ClicheNewCode", "SkivingRegionInput", "DieCodeTypeSegmentInput"}
    names = _phase03_body_names() | nested
    assert names <= set(BODIES), sorted(names - set(BODIES))
    assert set(PHASE03_BODIES) <= names, sorted(set(PHASE03_BODIES) - names)
    for name in sorted(names):
        schema = _schema(name)
        assert schema.get("additionalProperties") is False, name
        props = schema["properties"]
        assert set(BODIES[name]) == set(props), (name, sorted(set(BODIES[name]) ^ set(props)))
        assert {k for k, f in BODIES[name].items() if f.required} == set(schema.get("required", [])), name
        for prop, spec in BODIES[name].items():
            node = props[prop]
            if spec.kind == "obj" and "oneOf" in node:  # nullable nested object: name + nullability
                refs = [x.get("$ref", "") for x in node["oneOf"]]
                assert f"#/components/schemas/{spec.nested}" in refs, (name, prop)
                assert spec.nullable is ({"type": "null"} in node["oneOf"]), (name, prop)
                continue
            _check_field(f"{name}.{prop}", spec, node)


def _template(route: str) -> str:
    return re.sub(r"<(?:[a-z]+:)?([a-z_]+)>", lambda m: "{" + m.group(1) + "}", route)


def test_every_phase03_operation_is_routed_with_its_contract_permission() -> None:
    routed = {_template(route).removeprefix("api/v1"): view for route, view in production_routes()}
    for path, method, op in phase03_operations():
        view = routed[path]
        assert hasattr(view, method), (method, path)
        assert set(view.permission_classes) == {permissions.ScopedPermission}, op["operationId"]
        unsafe = method in MUTATING
        action = view.write_action if unsafe and view.write_action else view.required_action
        assert action == op["x-aleekhan-permission"], (op["operationId"], action)
        if unsafe:
            assert view.idempotent is (op["operationId"] not in SIDE_EFFECT_FREE), op["operationId"]


@pytest.mark.django_db
def test_seeded_phase03_permissions_equal_the_operations_and_mfa_flags() -> None:
    """DEC-062 (matrix v3.0, migration 0033) + DEC-073 (matrix v3.2, migration 0038): exactly the operations'
    permissions, same MFA flag."""
    operations: dict[str, set[bool]] = {}
    for _p, _m, op in phase03_operations():
        operations.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    seeded = {p.action: p.mfa_step_up for p in Permission.objects.filter(decision_id="DEC-062")}
    assert len(seeded) == 38
    dec073 = {p.action: p.mfa_step_up for p in Permission.objects.filter(decision_id="DEC-073")}
    assert dec073 == {"engineering.extraction_run.retry": False}
    seeded |= dec073
    assert {a: {m} for a, m in seeded.items()} == operations


# ------------------------------------------------------------------------- real-session preconditions
def _url(path: str) -> str:
    return oc.BASE_PATH + re.sub(r"\{([a-z_]+)\}", lambda _m: str(uuid.uuid4()), path)


def _call(c: Any, method: str, url: str, **headers: Any) -> Any:
    return getattr(c, method)(url, "{}", content_type="application/json", **headers)


WRITES = [
    (p, m, op)
    for p, m, op in phase03_operations()
    if m in MUTATING and op["operationId"] not in SIDE_EFFECT_FREE
]
IF_MATCH_WRITES = [w for w in WRITES if "IfMatch" in _param_refs(w[0], w[2])]
RECORD_WRITES = [w for w in WRITES if "{" in w[0]]  # a write on an existing record (path carries an id)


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


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), RECORD_WRITES, ids=[w[2]["operationId"] for w in RECORD_WRITES]
)
def test_unknown_record_is_404_never_500(path: str, method: str, op: dict[str, Any]) -> None:
    """A write on a random id: 404, 400 (body) or a 409 guard that is independent of the record (no active
    die-code rule, release lock) - never 500 and never a success. Collection creates carry no id (not
    parametrized)."""
    c = session_client(superuser())
    r = _call(c, method, _url(path), HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), HTTP_IF_MATCH='"1"')
    assert r.status_code in (400, 404, 409), (op["operationId"], r.status_code, r.content)
    oc.validate_response(path, method, r)


ALL_OPS = phase03_operations()
VIEWER_WRITES = [
    (p, m, op) for p, m, op in ALL_OPS if m in MUTATING and op["operationId"] not in SIDE_EFFECT_FREE
]


def _probe(c: Any, path: str, method: str) -> Any:
    if method == "get":
        return c.get(_url(path))
    return _call(c, method, _url(path), HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), HTTP_IF_MATCH='"1"')


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(("path", "method", "op"), ALL_OPS, ids=[o[2]["operationId"] for o in ALL_OPS])
def test_employee_has_no_phase03_access(path: str, method: str, op: dict[str, Any]) -> None:
    """DEC-062: ``employee`` holds no PHASE_03 permission -> 403 on every operation."""
    u = with_roles("employee")
    assert not P.can(P.Caller(u.pk), op["x-aleekhan-permission"])
    r = _probe(session_client(u), path, method)
    assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (op["operationId"], r.status_code)
    oc.validate_response(path, method, r)


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), VIEWER_WRITES, ids=[o[2]["operationId"] for o in VIEWER_WRITES]
)
def test_management_viewer_never_writes(path: str, method: str, op: dict[str, Any]) -> None:
    """DEC-062: ``management_viewer`` is read-only -> 403 on every PHASE_03 write."""
    r = _probe(session_client(with_roles("management_viewer")), path, method)
    assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (op["operationId"], r.status_code)
    oc.validate_response(path, method, r)
