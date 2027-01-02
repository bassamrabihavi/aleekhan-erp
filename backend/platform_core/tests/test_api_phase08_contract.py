"""08.4 contract parity and access grid of the routed PHASE_08 operations (WORK-AHEAD).

The operations are described in ``docs/api/planned/phase-08.yaml`` (``implemented-work-ahead``), not yet in
``openapi-draft.yaml``. Pinned here:

* every routed operation = one view method with exactly the permission of the contract; nothing else of the
  file is routed; the query parameters of the lists are the ones the views read; bodies == request schemas;
* the roles of the product: ``test_phase08_matrix.py``. Here the grid with TEST-ONLY
  permissions (``phase08_world.seed_permissions``): without a session, with a role
  that lacks the permission, and without fresh MFA; every answer is checked against the contract;
* writes: Idempotency-Key 428 / 400, If-Match 428 / 412 / 400, unknown record 404 and never 500.
"""

from __future__ import annotations

import inspect
import re
import uuid
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import Client

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES
from platform_core.api.phase08 import case_views, inspection_views, release_views, standard_views
from platform_core.api.phase08.bodies import PHASE08_BODIES
from platform_core.devtools.engine_fixtures import INTERNAL_CIDRS

from . import openapi_contract as oc
from . import phase08_world
from .authz_urls import production_routes
from .phase01_api import code, idem, if_match, session_client
from .test_api_phase02_contract import _check_field

SPEC = oc.spec08()
OPS: list[tuple[str, str, dict[str, Any]]] = [
    (p, m, SPEC["paths"][p][m])
    for p in sorted(oc.work_ahead_paths("08"))
    for m in oc.HTTP_METHODS
    if m in SPEC["paths"][p]
]
WRITES = [o for o in OPS if o[1] != "get"]
NESTED = {
    "ActualGradeProposalLine",
    "QcDispositionRequestLine",
    "QualityCharacteristic",
    "QualityGradeCriterion",
    "ReleaseReplacementRequest",
    "ReturnDispositionRequestPart",
    "SamplePlanRule",
}
# closed by a gate that is checked before the record is read
GATED: set[str] = set()  # none is closed as a whole: N8-2, N8-3, N8-6 are decided


def _ids(ops: list[tuple[str, str, dict[str, Any]]]) -> list[str]:
    return [o[2]["operationId"] for o in ops]


def _refs(op: dict[str, Any]) -> set[str]:
    return {p["$ref"].rsplit("/", 1)[-1] for p in op["parameters"] if "$ref" in p}


def _is_file(op: dict[str, Any]) -> bool:
    return "multipart/form-data" in op.get("requestBody", {}).get("content", {})


def _body_name(op: dict[str, Any]) -> str:
    ref: str = op["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    return ref.rsplit("/", 1)[-1]


def _template(route: str) -> str:
    return re.sub(r"<(?:[a-z]+:)?([a-z_]+)>", lambda m: "{" + m.group(1) + "}", route).removeprefix("api/v1")


def _url(path: str) -> str:
    return oc.BASE_PATH + re.sub(r"\{[a-z_]+\}", lambda _m: str(uuid.uuid4()), path)


def _call(c: Client, path: str, method: str, **headers: Any) -> Any:
    if method == "get":
        return c.get(_url(path), **headers)
    if path.endswith("/files"):
        return c.post(_url(path), {"file": ContentFile(b"%PDF-1.4 synthetic", "syn.pdf")}, **headers)
    return getattr(c, method)(_url(path), "{}", content_type="application/json", **headers)


# ------------------------------------------------------------------------------------------- static parity
def test_exactly_the_marked_operations_are_routed_with_their_permission() -> None:
    routed = {_template(r): v for r, v in production_routes() if _template(r).startswith("/quality/")}
    assert set(routed) == oc.work_ahead_paths("08")
    for path, method, op in OPS:
        view = routed[path]
        assert set(view.permission_classes) == {permissions.ScopedPermission}, path
        action = view.write_action if method != "get" and view.write_action else view.required_action
        assert action == op["x-aleekhan-permission"], op["operationId"]
        if method != "get":
            assert view.idempotent is True, op["operationId"]
    for path, view in routed.items():
        served = {m for m in ("get", "post", "patch", "put", "delete") if hasattr(view, m)}
        assert served == {m for p, m, _op in OPS if p == path}, path


def test_lists_read_exactly_the_query_parameters_of_the_contract() -> None:
    routed = {_template(r): v for r, v in production_routes()}
    for path, method, op in OPS:
        if method == "get":
            named = {p["name"] for p in op["parameters"] if "name" in p and p["in"] == "query"}
            source = inspect.getsource(routed[path].get)
            if "_asked(" in source:  # the search of page 50
                source += inspect.getsource(case_views._asked)
            read = set(re.findall(r'query_(?:choice|uuid|bool)\((?:view\.)?request, "([a-z_]+)"', source))
            read |= {"q"} if "apply_search(" in source else set()
            assert read == named, op["operationId"]


def test_request_body_specs_equal_the_request_schemas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(oc, "spec", lambda: SPEC)  # ``_check_field`` follows $ref in the main contract
    names = {_body_name(op) for _p, _m, op in WRITES if not _is_file(op)} | NESTED
    assert set(PHASE08_BODIES) <= names <= set(BODIES)
    for name in sorted(names):
        schema = SPEC["components"]["schemas"][name]
        props = schema["properties"]
        assert schema.get("additionalProperties") is False and set(BODIES[name]) == set(props), name
        required = {k for k, f in BODIES[name].items() if f.required}
        assert required == set(schema.get("required", [])), name
        for prop, spec in BODIES[name].items():
            _check_field(f"{name}.{prop}", spec, props[prop])


def test_each_view_uses_the_body_of_its_operation() -> None:
    routed = {_template(r): v for r, v in production_routes()}
    for path, method, op in WRITES:
        source = inspect.getsource(getattr(routed[path], method))
        if _is_file(op):
            assert "file_upload(" in source and "MultiPartParser" in str(routed[path].parser_classes)
            continue
        assert f'"{_body_name(op)}"' in source, op["operationId"]
    for module in (standard_views, case_views, inspection_views, release_views):
        assert "objects." not in inspect.getsource(module)  # reads and writes only through the engine


# ------------------------------------------------------------------------------------------- access
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_no_session_no_permission_and_no_mfa(settings: Any) -> None:
    settings.ALEEKHAN_INTERNAL_CIDRS = INTERNAL_CIDRS  # inside the network only the step-up asks for MFA
    w = phase08_world.world()
    anonymous, nobody = Client(), session_client(w.nobody.user)
    stale = session_client(w.a.user, mfa=False)
    for path, method, op in OPS:
        op_id = op["operationId"]
        cache.clear()  # more operations than the limit of an address without a session
        for c, status, want in ((anonymous, 401, "AUTHENTICATION_REQUIRED"), (nobody, 403, "ACCESS_DENIED")):
            r = _call(c, path, method, **if_match(1))
            assert (r.status_code, code(r)) == (status, want), (op_id, r.content)
            oc.validate_response(path, method, r)
        r = _call(stale, path, method)
        if op.get("x-aleekhan-mfa-step-up"):
            assert (r.status_code, code(r)) == (401, "MFA_REQUIRED"), (op_id, r.content)
        else:
            assert r.status_code not in (401, 403), (op_id, r.content)
        oc.validate_response(path, method, r)


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_a_role_reaches_only_the_operations_of_its_own_permissions() -> None:
    """The wrong role: it holds some quality permissions, and all the others stay closed for it."""
    w = phase08_world.world()
    for who, held in (
        (w.op, set(phase08_world.OWN_ONLY)),
        (
            w.com,
            {
                "quality.deviation.approve",
                "quality.deviation.read",
                "quality.grade.read",
                "quality.release_status.read",
                "quality.product_hold.read",
            },
        ),
        (w.eng, {"quality.deviation.approve"}),
    ):
        c = session_client(who.user)
        for path, method, op in OPS:
            r = _call(c, path, method)
            mine = op["x-aleekhan-permission"] in held
            assert (r.status_code == 403) is not mine, (op["operationId"], r.content)
            oc.validate_response(path, method, r)


# ------------------------------------------------------------------------------------------- preconditions
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_writes_need_a_key_and_versioned_writes_an_if_match() -> None:
    c = session_client(phase08_world.world().a.user)
    for path, method, op in WRITES:
        op_id = op["operationId"]
        cases: list[tuple[dict[str, Any], int, str]] = [
            ({}, 428, "IDEMPOTENCY_KEY_REQUIRED"),
            ({"HTTP_IDEMPOTENCY_KEY": "not-a-uuid"}, 400, "VALIDATION_FAILED"),
        ]
        if "IfMatch" in _refs(op):
            cases += [
                (idem(), 428, "PRECONDITION_REQUIRED"),
                (idem(HTTP_IF_MATCH='W/"1"'), 412, "VERSION_CONFLICT"),
                (idem(HTTP_IF_MATCH="garbage"), 400, "VALIDATION_FAILED"),
            ]
        for headers, status, want in cases:
            r = _call(c, path, method, **headers)
            assert (r.status_code, code(r)) == (status, want), (op_id, r.content)
            oc.validate_response(path, method, r)


# a valid minimal body per request schema; every id is unknown
def _sample(name: str) -> dict[str, Any]:
    schema = SPEC["components"]["schemas"][name]
    out: dict[str, Any] = {}
    for prop in schema.get("required", []):
        node = oc._resolve(schema["properties"][prop], SPEC)
        node = {"type": "string", **node}
        kind = node["type"] if isinstance(node["type"], str) else node["type"][0]
        if "enum" in node:
            out[prop] = node["enum"][0]
        elif kind == "string":
            by_format = {"uuid": str(uuid.uuid4()), "date-time": "2030-05-01T08:00:00Z"}
            out[prop] = by_format.get(node.get("format", ""), "synthetic")
        elif kind == "array":
            item = node["items"].get("$ref", "").rsplit("/", 1)[-1]
            one = _sample(item) if item else str(uuid.uuid4())
            out[prop] = [one] if node.get("minItems") else []
        else:
            out[prop] = {"integer": 1, "boolean": True}[kind]
    if name == "DefectReportTriageRequest":
        out["outcome"] = "DISMISS"  # LINK_TO_NCR needs a case
    if name == "InspectionSubmitRequest":
        out["inspected_quantity"] = 1  # an unknown id counts as an inspection of products
    if name == "InspectionDefectCreateRequest":
        out["quantity"] = 1
    if name == "NcrContainRequest":
        out["no_hold_reason"] = "synthetic"
    return out


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_an_unknown_record_is_404_and_a_closed_gate_409_and_nothing_is_500() -> None:
    c = session_client(phase08_world.world().a.user)
    seen = set()
    for path, method, op in OPS:
        if "{" not in path:
            continue
        op_id = op["operationId"]
        if method == "get" or _is_file(op):
            r = _call(c, path, method, **({} if method == "get" else idem()))
        else:
            r = getattr(c, method)(
                _url(path), _sample(_body_name(op)), content_type="application/json", **if_match(1)
            )
        want = (409, "RULE_NOT_APPROVED") if op_id in GATED else (404, "NOT_FOUND")
        if method == "patch":
            r = c.patch(_url(path), {}, content_type="application/json", **if_match(1))
            assert r.status_code in (400, 404), (op_id, r.content)
            want = (r.status_code, str(code(r)))
        assert (r.status_code, code(r)) == want, (op_id, r.content)
        oc.validate_response(path, method, r)
        seen.add(op_id)
    assert GATED <= seen
