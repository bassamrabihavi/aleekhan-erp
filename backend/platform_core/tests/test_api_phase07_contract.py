"""07.4: the PHASE_07 endpoints equal their contract ``docs/api/planned/phase-07.yaml`` (work ahead; the
openapi-draft is untouched). ``test_api_contract_planned_phase07`` holds the rules of the contract itself, the
route parity is in ``test_api_contract``. Here:

* every served operation has exactly its permission; the body specs equal the request schemas;
* on every operation with a real session: key and version required, an unknown record is 404 and never 500,
  an operation that waits for a decision answers 409 with its number, and the role grid of matrix v7.0. Every
  answer is validated against the contract.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES
from platform_core.api.phase07.bodies import PHASE07_BODIES
from platform_core.api.phase07.common import write_permissions
from platform_core.devtools import phase07_factories as f7
from platform_core.identity.models import RolePermission

from . import openapi_contract as oc
from .authz_urls import production_routes
from .phase01_api import body, code, session_client, superuser, with_roles
from .test_api_phase02_contract import _check_field

MUTATING = {"post", "patch"}
ANY_OF = "x-aleekhan-permission-any-of"
NESTED = {"SeparatePiecePair", "BatchRouteDecision", "LineSplitShare", "ShiftPresenceEntry", "HandoverCount",
          "OfflineEvent"}  # fmt: skip
NOT_SERVED = {
    "listProductionMaterialReceipts",
    "acceptIssuedMaterial",
    "recordMaterialConsumption",
    "requestMaterialReturn",
    "listMaterialReturnRequests",
    "cancelMaterialReturnRequest",
}
GRID = ("operator_terminal", "line_supervisor", "production_manager", "planning_manager", "planning_officer",
        "maintenance_officer", "warehouse_officer", "warehouse_manager", "qa_inspector", "management_viewer",
        "it_ops", "owner_admin", "employee")  # fmt: skip

DOC = oc.spec07()
CONV = DOC["x-aleekhan-conventions"]["planned_phase07"]
WAITING = CONV["blocked_by_decisions"] | CONV["pending_new_decisions"]
EVERY = [
    (path, method, op)
    for path, item in DOC["paths"].items()
    for method, op in item.items()
    if method in oc.HTTP_METHODS
]
OPS = [o for o in EVERY if o[0] in oc.work_ahead_paths("07")]
WRITES = [o for o in OPS if o[1] in MUTATING]
RECORDS = [o for o in OPS if "{" in o[0]]


def _versioned(op: dict[str, Any]) -> bool:
    return any(p.get("$ref", "").endswith("/IfMatch") for p in op.get("parameters", []))


def _names(ops: list[Any]) -> list[str]:
    return [o[2]["operationId"] for o in ops]


def _url(path: str) -> str:
    return oc.BASE_PATH + re.sub(r"\{[a-z_]+\}", lambda _: str(uuid.uuid4()), path)


def _call(c: Any, path: str, method: str, **headers: Any) -> Any:
    if method == "get":
        return c.get(_url(path))
    r = getattr(c, method)(_url(path), "{}", content_type="application/json", **headers)
    oc.validate_response(path, method, r, DOC)
    return r


def _probe(c: Any, path: str, method: str) -> Any:
    r = _call(c, path, method, HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), HTTP_IF_MATCH='"1"')
    oc.validate_response(path, method, r, DOC)
    return r


# ---------------------------------------------------------------------------------------- static
def test_what_is_served() -> None:
    assert len(OPS) == len(EVERY) - 6 and set(_names(EVERY)) - set(_names(OPS)) == NOT_SERVED
    routed = {
        re.sub(r"<(?:[a-z]+:)?([a-z_]+)>", r"{\1}", route).removeprefix("api/v1"): view
        for route, view in production_routes()
    }
    methods: dict[str, set[str]] = {}
    for path, method, op in OPS:
        view = routed[path]
        methods.setdefault(path, set()).add(method)
        asked = permissions.SessionOperation if ANY_OF in op else permissions.ScopedPermission
        assert set(view.permission_classes) == {asked}, op["operationId"]
        action = view.write_action if method in MUTATING and view.write_action else view.required_action
        assert action == op["x-aleekhan-permission"], op["operationId"]
        assert method == "get" or view.idempotent is True
    for path, wanted in methods.items():
        have = {x for x in ("get", "post", "put", "patch", "delete") if hasattr(routed[path], x)}
        assert have == wanted, path


def test_who_may_send_a_write_may_close_it() -> None:
    """``closeCommand`` is open to the holders of every write of this part, and to nobody else."""
    writes = {op["x-aleekhan-permission"] for _p, _m, op in WRITES if ANY_OF not in op}
    (closing,) = (op for _p, _m, op in OPS if ANY_OF in op)
    assert closing["operationId"] == "closeCommand"
    assert closing[ANY_OF] == sorted(writes) == list(write_permissions())
    assert closing["x-aleekhan-permission"] in writes


def test_request_body_specs_equal_the_request_schemas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(oc, "spec", oc.spec07)  # ``_check_field`` follows references through it
    names = set(NESTED)
    for _p, _m, op in OPS:
        content = op.get("requestBody", {}).get("content", {})
        if ref := content.get("application/json", {}).get("schema", {}).get("$ref"):
            names.add(ref.rsplit("/", 1)[-1])
    assert set(PHASE07_BODIES) == names - {"ReasonRequest"}
    for name in sorted(names):
        schema = DOC["components"]["schemas"][name]
        assert schema["additionalProperties"] is False, name
        assert set(BODIES[name]) == set(schema["properties"]), name
        assert {k for k, f in BODIES[name].items() if f.required} == set(schema.get("required", [])), name
        for prop, spec in BODIES[name].items():
            _check_field(f"{name}.{prop}", spec, schema["properties"][prop])


# ---------------------------------------------------------------------------------------- every operation
@pytest.fixture
def seeded(api_db: None, clear_cache: None) -> None:
    f7.ensure_phase07_catalogue()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("seeded")
def test_every_write_needs_a_key_and_a_version() -> None:
    c = session_client(superuser())
    for path, method, op in WRITES:
        name, key = op["operationId"], {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}
        r = _call(c, path, method)
        assert (r.status_code, code(r)) == (428, "IDEMPOTENCY_KEY_REQUIRED"), name
        r = _call(c, path, method, HTTP_IDEMPOTENCY_KEY="no")
        assert (r.status_code, code(r)) == (400, "VALIDATION_FAILED"), name
        if _versioned(op):
            r = _call(c, path, method, **key)
            assert (r.status_code, code(r)) == (428, "PRECONDITION_REQUIRED"), name
            r = _call(c, path, method, HTTP_IF_MATCH='W/"1"', **key)
            assert (r.status_code, code(r)) == (412, "VERSION_CONFLICT"), name


def _sample(schema: dict[str, Any]) -> Any:
    """A body that the contract accepts."""
    if "$ref" in schema:
        return _sample(DOC["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]])
    if "oneOf" in schema:
        return _sample(schema["oneOf"][0])
    kind = schema["type"] if isinstance(schema["type"], str) else schema["type"][0]
    if kind == "object":
        return {k: _sample(schema["properties"][k]) for k in schema.get("required", [])}
    if kind == "array":
        return [_sample(schema["items"]) for _ in range(schema.get("minItems", 0))]
    if kind == "integer":
        return schema.get("minimum", 1)
    if kind == "boolean":
        return False
    if "enum" in schema:
        return schema["enum"][0]
    texts = {"uuid": str(uuid.uuid4()), "date": "2026-12-01", "date-time": "2026-12-01T06:00:00Z"}
    if "format" in schema:
        return texts[schema["format"]]
    return next(x for x in ("KG", "12.5") if re.match(schema.get("pattern", ""), x)).ljust(
        schema.get("minLength", 0), "x"
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("seeded")
def test_an_unknown_record_and_an_undecided_rule() -> None:
    """With a complete body: an unknown record is 404; what waits for a decision names it, whatever the id."""
    c = session_client(superuser())
    seen = set()
    for path, method, op in OPS:
        name = op["operationId"]
        if "{" not in path and name not in WAITING:
            continue
        given = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
        if method == "get":
            r = c.get(_url(path))
        else:
            r = getattr(c, method)(
                _url(path),
                _sample(given) if given else {},
                content_type="application/json",
                HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
                HTTP_IF_MATCH='"1"',
            )
        oc.validate_response(path, method, r, DOC)
        if name == "syncOfflineEvents":
            assert r.status_code == 409 and body(r)["errors"][0]["code"] == "OFFLINE_NOT_ALLOWED"
        elif name in WAITING:
            assert (r.status_code, code(r)) == (409, "RULE_NOT_APPROVED"), (name, r.content)
            assert [body(r)["decision_id"]] == WAITING[name], name
        else:
            assert (r.status_code, code(r)) == (404, "NOT_FOUND"), (name, r.status_code, r.content)
        seen.add(name)
    assert set(WAITING) - NOT_SERVED <= seen


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("seeded")
@pytest.mark.parametrize("role", GRID)
def test_role_grid_of_matrix_v7(role: str) -> None:
    """A holder gets past the permission, everybody else is stopped there."""
    held = set(RolePermission.objects.filter(role__code=role).values_list("permission__action", flat=True))
    c = session_client(with_roles(role))
    for path, method, op in OPS:
        r = _probe(c, path, method)
        name = op["operationId"]
        if held & set(op.get(ANY_OF, [op["x-aleekhan-permission"]])):
            assert r.status_code != 403 and r.status_code < 500, (name, r.status_code, r.content)
        else:
            assert (r.status_code, code(r)) == (403, "ACCESS_DENIED"), (name, r.status_code)
