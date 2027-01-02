"""04.4 contract parity of the PHASE_04 endpoints with docs/api/openapi-draft.yaml (0.12.0-draft).

Successor of ``test_api_contract_planned_phase04`` (04.1 planned rules): every PHASE_04 operation is now
IMPLEMENTED, so the rules pin what is served:

* no planned path is left; every PHASE_04 path (tags ``materials`` / ``bom`` / ``opc`` / ``time-study`` /
  ``production-sheet``) is routed under its owning-module prefix with exactly its contract permission;
* session + matrix v4.0 permission everywhere (none public; DEC-074); the seeded permission catalogue == the
  operations' permissions and MFA flags; every approve / reject / publish operation needs fresh MFA;
* the operations the approved options keep closed (DEC-010 / DEC-011 / DEC-031 (a)) declare
  ``x-aleekhan-closed-by`` with the engine reason and 409; decided-by names APPROVED decisions only;
* mutations carry ``Idempotency-Key`` except the five side-effect free POSTs; PATCH and actions on an existing
  record carry ``If-Match``; request-body specs (``api/phase04/bodies``) == the OpenAPI request schemas;
* durations stay separate (TIME-02), no money field; refusal reasons == the engine catalogue (``ErrorCode``
  unchanged); no PHASE_04 operation exports CSV / XLSX (nothing to neutralise against formula injection);
* real sessions on EVERY operation: no Idempotency-Key 428, missing / weak / malformed If-Match 428 / 412 /
  400,
  an unknown record 404 (never 500), and the role x operation grid of matrix v4.0 (incl.
  ``time_study_observer``
  and ``production_manager``; ``employee`` 403 everywhere, ``management_viewer`` 403 on every write) - each
  response validated against the contract.
"""

from __future__ import annotations

import csv
import re
import uuid
from typing import Any

import pytest
import yaml

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES
from platform_core.api.phase04.bodies import PHASE04_BODIES
from platform_core.engineering.phase04_refusals import REASON_CODE
from platform_core.identity.models import Permission

from . import openapi_contract as oc
from .authz_urls import production_routes
from .phase01_api import code, session_client, superuser, with_roles
from .test_api_phase02_contract import _check_field

PHASE04_TAGS = {"materials", "bom", "opc", "time-study", "production-sheet"}
PREFIXES = ("/materials/", "/engineering/")
PERMISSION = re.compile(r"^(material|engineering)\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
DEC = re.compile(r"^DEC-[0-9]{3}$")
MUTATING = {"post", "put", "patch", "delete"}
SIDE_EFFECT_FREE = {
    "suggestMaterialMatch",
    "validateBomRevision",
    "validateOpcGraph",
    "evaluateTimeStudy",
    "previewProductionSheet",
}
SUB_COLLECTIONS = {
    "nodes",
    "lines",
    "operations",
    "dependencies",
    "resource-requirements",
    "observations",
    "corrections",
}
# DEC-011 (method sheet signed 2026-12-24) opened approveTimePolicy / approveTimeStandard /
# publishTimeStandard
CLOSED = {
    "approveOperationTemplate": ("DEC-010", "TEMPLATE_APPROVAL_CLOSED"),
    "approveWasteRule": ("DEC-031", "WASTE_RULE_NOT_APPROVED"),
    "applyBomImport": ("DEC-031", "BOM_IMPORT_MAPPING_NOT_APPROVED"),
}
REQUIRED_DECIDED = {
    "approveOpcRevision": {"DEC-010"},
    "getBomDxfReconciliation": {"DEC-077"},
    "issueProductionSheet": {"DEC-079", "DEC-080"},
    "recordTimeObservation": {"DEC-080"},
}
MFA_PERMISSIONS = {
    "material.alias.approve",
    "material.uom_conversion.approve",
    "engineering.bom.approve",
    "engineering.opc.approve",
    "engineering.time_standard.approve",
    "engineering.time_standard.publish",
    "engineering.time_policy.approve",
    "engineering.style_time_group.approve",
}
FORBIDDEN_PROPERTY = re.compile(r"(^|_)(cost|price|salary|wage|rial|toman|amount)(_|$)", re.IGNORECASE)
DURATION_FIELDS = {
    "person_min_per_unit",
    "machine_min_per_unit",
    "setup_person_min_per_batch",
    "setup_machine_min_per_batch",
    "wait_calendar_min",
}
OWNER, VIEWER, ENG, ENGA = "owner_admin", "management_viewer", "engineering_officer", "engineering_approver"
TSO, PM, PDS, PO, SUPO = (
    "time_study_observer",
    "production_manager",
    "product_data_steward",
    "planning_officer",
    "supply_officer",
)
PLM = "planning_manager"
# matrix v4.0 (DEC-074 APPROVED, PERMISSION_MATRIX_DRAFT section 12) - pinned independently of migration 0042;
# matrix v6.3 (0062, DEC-011 signed sheet item 5): planning publishes (PM -> PLM) and PLM reads studies /
# standards
GRANTS: dict[str, set[str]] = {
    "material.master.read": {OWNER, VIEWER, ENG, ENGA, PM, PDS, PO, SUPO},
    "material.alias.propose": {ENG, ENGA, PDS},
    "material.alias.approve": {OWNER, ENGA},
    "material.uom_conversion.propose": {ENG, ENGA, PDS},
    "material.uom_conversion.approve": {OWNER, ENGA},
    "engineering.bom.read": {OWNER, VIEWER, ENG, ENGA, PM, PDS, PO, SUPO},
    "engineering.bom.manage": {ENG, ENGA},
    "engineering.bom_reference.manage": {ENG, ENGA, PDS},
    "engineering.bom.approve": {OWNER, ENGA},
    "engineering.opc.read": {OWNER, VIEWER, ENG, ENGA, TSO, PM, PO},
    "engineering.opc.manage": {ENG, ENGA},
    "engineering.opc_reference.manage": {ENG, ENGA},
    "engineering.opc.approve": {OWNER, ENGA},
    "engineering.time_study.read": {OWNER, VIEWER, ENG, ENGA, TSO, PM, PLM},
    "engineering.time_study.manage": {ENG, ENGA},
    "engineering.time_observation.record": {ENG, TSO},
    "engineering.time_observation.review": {ENGA, PM},
    "engineering.time_standard.read": {OWNER, VIEWER, ENG, ENGA, TSO, PM, PO, PLM},
    "engineering.time_standard.manage": {ENG, ENGA},
    "engineering.time_standard.approve": {OWNER, ENGA},
    "engineering.time_standard.publish": {PLM},
    "engineering.time_policy.manage": {ENG, ENGA},
    "engineering.time_policy.approve": {OWNER, ENGA, PM},
    "engineering.production_sheet.read": {OWNER, VIEWER, ENG, ENGA, PM, PO, SUPO},
    "engineering.production_sheet.issue": {PO},
    # matrix v6.4 (0064, DEC-011 signed sheet item 6): style time groups - engineering makes, the head of
    # engineering approves, planning / production managers read
    "engineering.style_time_group.read": {ENG, ENGA, PLM, PM},
    "engineering.style_time_group.manage": {ENG},
    "engineering.style_time_group.approve": {ENGA},
}
GRID_ROLES = (OWNER, VIEWER, ENG, ENGA, TSO, PM, PDS, PO, SUPO, PLM, "employee")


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


def _schema(name: str) -> dict[str, Any]:
    node: dict[str, Any] = oc.spec()["components"]["schemas"][name]
    return node


# ---------------------------------------------------------------------------------------- static rules
def test_every_phase04_operation_is_implemented_and_nothing_is_planned() -> None:
    ops = phase04_operations()
    # DEC-011: + submitTimePolicy; item 6 (matrix v6.4): + 7 style time group operations
    assert len(ops) == 108
    # 05.1 adds PLANNED PHASE_05 paths (other tags); no PHASE_04 path may be planned.
    assert not {path for path, _m, _op in ops} & oc.planned_paths()
    for path, _m, _op in ops:
        item = oc.spec()["paths"][path]
        assert path.startswith(PREFIXES), path
        assert "x-aleekhan-step" not in item and oc.PLANNED_MARKER not in item, path
    # PHASE_04 DEC-011 item 6 (was 0.22.0: DEC-011; 0.21.0: 06.1 / 06.4; 06.6; 06.8; 06.8 final + rw1)
    assert oc.spec()["info"]["version"] == "0.23.0-draft"


def test_contract_conventions_name_the_phase04_rules() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    assert "planned_phase04" not in conv
    impl = conv["implemented_phase04"]
    assert set(impl["tags"]) == PHASE04_TAGS and impl["step"] == "04.4"
    assert set(impl["side_effect_free_operations"]) == SIDE_EFFECT_FREE
    assert set(impl["sub_collections"]) == SUB_COLLECTIONS
    assert impl["closed_operations"] == {k: v[0] for k, v in CLOSED.items()}
    assert conv["planned_error_codes"] == {}
    assert conv["phase04_refusal_reasons"] == {r.value: c.value for r, c in REASON_CODE.items()}
    implemented = set(_schema("ErrorCode")["enum"])
    assert set(conv["phase04_refusal_reasons"].values()) <= implemented
    assert not set(conv["phase04_refusal_reasons"]) & implemented  # reasons live in errors[].code


def test_every_phase04_operation_needs_session_and_a_matrix_v4_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    approved = {d for d, s in _decision_status().items() if s == "APPROVED"}
    decided: dict[str, set[str]] = {}
    for path, method, op in phase04_operations():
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
        for d in op.get("x-aleekhan-decided-by", []):
            assert DEC.match(d) and d in approved, (op_id, d)
            decided.setdefault(op_id, set()).add(d)
    for op_id, needed in REQUIRED_DECIDED.items():
        assert needed <= decided.get(op_id, set()), op_id


def test_closed_operations_answer_rule_not_approved_with_the_engine_reason() -> None:
    ops = _ops()
    closed = {k: v for k, v in ops.items() if "x-aleekhan-closed-by" in v}
    assert set(closed) == set(CLOSED)
    for op_id, (dec, reason) in CLOSED.items():
        op = closed[op_id]
        assert op["x-aleekhan-closed-by"] == {"decision_id": dec, "reason": reason}, op_id
        assert REASON_CODE[next(r for r in REASON_CODE if r.value == reason)].value == "RULE_NOT_APPROVED"
        assert "409" in op["responses"] and "RULE_NOT_APPROVED" in op["description"], op_id
        assert dec in op["x-aleekhan-decided-by"], op_id


def test_phase04_mutations_require_idempotency_and_if_match() -> None:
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
        assert ("IfMatch" in refs) is (method == "patch" or is_action), op_id
        if "IfMatch" in refs:
            assert "412" in op["responses"], op_id


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase04_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS
    for op_id, op in _ops().items():
        if re.match(r"^(approve|reject|publish)", op_id):
            assert op.get("x-aleekhan-mfa-step-up") is True, op_id


def _phase04_schema_names() -> set[str]:
    seen: set[str] = set()
    todo: list[Any] = [op for _p, _m, op in phase04_operations()]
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


def test_durations_stay_separate_no_money_field_and_no_export() -> None:
    duration = _schema("DurationSet")
    assert set(duration["properties"]) == DURATION_FIELDS and duration["additionalProperties"] is False
    names = _phase04_schema_names()
    for name in names:
        for prop in _schema(name).get("properties", {}):
            assert not FORBIDDEN_PROPERTY.search(prop), (name, prop)
            assert prop not in {"total_minutes", "total_time", "total_seconds"}, (name, prop)
    # Security 6 (PHASE_04_DISCOVERY s.7): CSV injection - no PHASE_04 operation answers CSV / spreadsheet
    for _p, _m, op in phase04_operations():
        for resp in op["responses"].values():
            for media in resp.get("content", {}):
                assert media in ("application/json", "application/pdf"), (op["operationId"], media)


def test_material_codes_are_text_and_product_codes_code14() -> None:
    assert _schema("MaterialItem")["properties"]["code"]["type"] == "string"
    assert _schema("MaterialItem")["properties"]["code_namespace"]["enum"] == ["rahkaran_item"]
    header = _schema("ProductionSheetHeader")["properties"]
    assert {"$ref": "#/components/schemas/Code14"} in header["product_code"]["oneOf"]
    assert header["serial_number"]["type"] == "string"


# ---------------------------------------------------------------------------------------- body parity
def _phase04_body_names() -> set[str]:
    names: set[str] = set()
    for _p, _m, op in phase04_operations():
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
    nested = {"TimeStudyResourceConfig", "TimeObservationCorrectedValues", "TimePolicyAllowanceRow"}
    names = _phase04_body_names() | nested
    assert names <= set(BODIES), sorted(names - set(BODIES))
    assert set(PHASE04_BODIES) <= names, sorted(set(PHASE04_BODIES) - names)
    for name in sorted(names):
        schema = _schema(name)
        assert schema.get("additionalProperties") is False, name
        props = schema["properties"]
        assert set(BODIES[name]) == set(props), (name, sorted(set(BODIES[name]) ^ set(props)))
        assert {k for k, f in BODIES[name].items() if f.required} == set(schema.get("required", [])), name
        for prop, spec in BODIES[name].items():
            _check_field(f"{name}.{prop}", spec, props[prop])


def _template(route: str) -> str:
    return re.sub(r"<(?:[a-z]+:)?([a-z_]+)>", lambda m: "{" + m.group(1) + "}", route)


def test_every_phase04_operation_is_routed_with_its_contract_permission() -> None:
    routed = {_template(route).removeprefix("api/v1"): view for route, view in production_routes()}
    for path, method, op in phase04_operations():
        view = routed[path]
        assert hasattr(view, method), (method, path)
        assert set(view.permission_classes) == {permissions.ScopedPermission}, op["operationId"]
        unsafe = method in MUTATING
        action = view.write_action if unsafe and view.write_action else view.required_action
        assert action == op["x-aleekhan-permission"], (op["operationId"], action)
        if unsafe:
            assert view.idempotent is (op["operationId"] not in SIDE_EFFECT_FREE), op["operationId"]


@pytest.mark.django_db
def test_seeded_phase04_permissions_equal_the_operations_and_mfa_flags() -> None:
    """DEC-074 (matrix v4.0, migration 0042) + the DEC-011 rows of matrix v6.4 (0064): exactly the operations'
    permissions, same MFA flag, same holders."""
    operations: dict[str, set[bool]] = {}
    for _p, _m, op in phase04_operations():
        operations.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    seeded = {p.action: p.mfa_step_up for p in Permission.objects.filter(decision_id="DEC-074")}
    assert len(seeded) == 25
    v64 = {
        p.action: p.mfa_step_up
        for p in Permission.objects.filter(decision_id="DEC-011", matrix_version="6.4")
    }
    assert len(v64) == 3
    seeded |= v64
    assert {a: {m} for a, m in seeded.items()} == operations
    from platform_core.identity.models import RolePermission

    held: dict[str, set[str]] = {}
    for action, role in RolePermission.objects.filter(permission__action__in=list(seeded)).values_list(
        "permission__action", "role__code"
    ):
        held.setdefault(action, set()).add(role)
    assert held == GRANTS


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


# ------------------------------------------------------------------------- real-session preconditions
def _url(path: str) -> str:
    def fill(m: re.Match[str]) -> str:
        return "SYN_ROLE" if m.group(1) == "material_role_code" else str(uuid.uuid4())

    return oc.BASE_PATH + re.sub(r"\{([a-z_]+)\}", fill, path)


def _call(c: Any, method: str, url: str, **headers: Any) -> Any:
    return getattr(c, method)(url, "{}", content_type="application/json", **headers)


ALL_OPS = phase04_operations()
WRITES = [(p, m, op) for p, m, op in ALL_OPS if m in MUTATING and op["operationId"] not in SIDE_EFFECT_FREE]
IF_MATCH_WRITES = [w for w in WRITES if "IfMatch" in _param_refs(w[0], w[2])]
RECORD_OPS = [o for o in ALL_OPS if "{" in o[0]]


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


RECORD_READS = [o for o in RECORD_OPS if o[1] == "get"]
RECORD_WRITES = [o for o in RECORD_OPS if o[1] != "get"]


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), RECORD_READS, ids=[o[2]["operationId"] for o in RECORD_READS]
)
def test_unknown_record_read_is_404_never_500(path: str, method: str, op: dict[str, Any]) -> None:
    """A read of a random id: 404 (or 400 for a missing required query parameter) - never 500 or 200."""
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
    """A write on a random id (committed transactions, as in production: the idempotency store refuses an
    outer transaction): 404, 400 for the empty body, or 409 RULE_NOT_APPROVED for an operation the approved
    option keeps closed - never 500, never a success."""
    r = _probe(session_client(superuser()), path, method)
    allowed = (400, 404, 409) if op["operationId"] in CLOSED else (400, 404)
    assert r.status_code in allowed, (op["operationId"], r.status_code, r.content)
    if r.status_code == 409:
        assert code(r) == "RULE_NOT_APPROVED", (op["operationId"], r.content)
    oc.validate_response(path, method, r)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", GRID_ROLES)
def test_role_by_operation_grid_of_matrix_v4(role: str) -> None:
    """Every PHASE_04 operation for one role of matrix v4.0: a role without the permission gets 403
    ACCESS_DENIED; a holder passes the permission gate (any answer but 403 / 5xx: 404 for a random id, 400
    for an
    empty body, 200 for a list). Each response is validated against the contract."""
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
