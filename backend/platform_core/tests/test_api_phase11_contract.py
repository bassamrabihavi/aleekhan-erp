"""11.4 contract parity of the PHASE_11 endpoints with docs/api/planned/phase-11.yaml (not merged).

* every operation of the file is routed, with exactly its permission, session only, and nothing else is;
* the request-body specs (``api/phase11/bodies``) equal the request schemas; the tools those of the engine;
* as delivered: the proposed permissions do not exist (DEC-134 OPEN), so every person gets 403, and behind the
  permission every closed gate names its decision;
* per permission two different people: one holds only it (passes), one holds all others (403);
* real sessions on every operation: no session 401, no fresh MFA 401, no key 428, no / weak / broken If-Match
  428 / 412 / 400, an unknown record 404. Every response is validated against the contract.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from django.test import Client

from platform_core.ai.models import AiTool
from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES
from platform_core.api.phase11 import bodies as B
from platform_core.api.phase11.common import Phase11View
from platform_core.identity.models import Permission
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.rules import gates

from . import openapi_contract as oc
from . import phase11_world as w
from .authz_urls import production_routes
from .phase01_api import session_client, superuser
from .phase11_api import (
    BODY,
    MUTATING,
    Operation,
    call,
    catalogue_rows,
    contract_permissions,
    doc,
    operations,
    param_refs,
    proposed,
    refused,
    role_with,
    url,
    validate,
)
from .test_api_phase02_contract import _check_field

OWNER = "owner_admin"
OPS = operations()
WRITES = [o for o in OPS if o[1] in MUTATING and "IdempotencyKey" in param_refs(o[0], o[2])]
FREE = {"previewFormLayout"}
db = pytest.mark.django_db
committed = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
# the engine asks for more than the permission: the right of the module that owns the form, or the role the
# employer named (cost ceiling, switch and tool revocation of the assistant: owner; dead letters and
# retry: owner / IT)
NARROWER = {
    "getEffectiveFormLayout",
    "setAiBudget",
    "enableAiGateway",
    "disableAiGateway",
    "revokeAiToolPermission",
    "replayDeadLetter",
    "discardDeadLetter",
    "retryJob",
}
ALL_GATES = tuple(k for k in gates.PROPOSAL_DECISION if k != "PHASE_06_GATE")


def _name(o: Operation) -> str:
    return str(o[2]["operationId"])


def _by_permission(action: str) -> list[Operation]:
    return [o for o in OPS if o[2]["x-aleekhan-permission"] == action]


# ---------------------------------------------------------------------------------------- static
def test_every_operation_is_routed_with_its_permission_and_nothing_else_is() -> None:
    routed = {
        re.sub(r"<(?:[a-z]+:)?([a-z_]+)>", r"{\1}", route).removeprefix("api/v1"): view
        for route, view in production_routes()
        if issubclass(view, Phase11View)
    }
    assert set(routed) == set(doc()["paths"])
    served = {
        (p, m) for p, v in routed.items() for m in ("get", "post", "put", "patch", "delete") if hasattr(v, m)
    }
    assert served == {(p, m) for p, m, _op in OPS}
    for path, method, op in OPS:
        view, op_id = routed[path], op["operationId"]
        assert set(view.permission_classes) == {permissions.ScopedPermission}, op_id
        unsafe = method in MUTATING
        action = view.write_action if unsafe and view.write_action else view.required_action
        assert action == op["x-aleekhan-permission"], (op_id, action)
        if unsafe:
            assert view.idempotent is (op_id not in FREE), op_id


def test_request_body_specs_equal_the_request_schemas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(oc, "spec", doc)
    schemas = doc()["components"]["schemas"]
    used = {
        op["requestBody"]["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]
        for _p, _m, op in OPS
        if "requestBody" in op
    }
    assert used <= set(BODIES) and used - set(B.PHASE11_BODIES) == {"OptionalNoteRequest", "ReasonRequest"}
    for name, spec in B.PHASE11_BODIES.items():
        schema = schemas[name]
        assert schema["additionalProperties"] is False and set(spec) == set(schema["properties"]), name
        assert {k for k, f in spec.items() if f.required} == set(schema["required"]), name
        for prop, field in spec.items():
            if field.kind == "obj" and field.nullable:
                ref = {"$ref": f"#/components/schemas/{field.nested}"}
                assert schema["properties"][prop]["oneOf"] == [ref, {"type": "null"}], prop
                continue
            _check_field(f"{name}.{prop}", field, schema["properties"][prop])
    assert set(B.TOOLS) == set(AiTool.values)


# ---------------------------------------------------------------------------------------- as delivered
@db
@pytest.mark.usefixtures("clear_cache")
def test_as_delivered_nobody_holds_a_new_permission() -> None:
    """DEC-134 is OPEN: the keys are not in the catalogue, so even a holder of everything is refused."""
    assert not Permission.objects.filter(action__in=proposed()).exists()
    assert set(contract_permissions()) - proposed() == {
        "platform.ops.health.read",
        "platform.ops.job.read",
        "platform.config.field.read",
        "platform.config.field.define",
    }
    c = session_client(superuser())
    for o in OPS:
        if o[2]["x-aleekhan-permission"] in proposed():
            refused(call(c, o), o[0], o[1], 403, "ACCESS_DENIED")


@db
@pytest.mark.usefixtures("clear_cache")
def test_no_session_is_401_everywhere() -> None:
    for o in OPS:
        r = call(Client(REMOTE_ADDR=f"10.77.{OPS.index(o)}.1"), o)
        refused(r, o[0], o[1], 401, "AUTHENTICATION_REQUIRED")


class TestCommitted:
    pytestmark = committed

    def test_closed_gates_as_delivered_name_their_decision(self) -> None:
        """Only the permissions are test-made; the registry is the delivered one. Nothing is written."""
        catalogue_rows()
        c = session_client(role_with(contract_permissions(), OWNER))
        blocked = [o for o in OPS if "x-aleekhan-blocked-by" in o[2]]
        assert len(blocked) == 7
        before = OutboxEvent.objects.count()
        for o in blocked:
            r = call(c, o)
            if _name(o) == "requestJobForceCancel":  # real records are in the flow tests
                refused(r, o[0], o[1], 404, "NOT_FOUND")
                continue
            out = refused(r, o[0], o[1], 409, "RULE_NOT_APPROVED", "GOVERNANCE_NOT_OPEN")
            assert [out["decision_id"]] == o[2]["x-aleekhan-blocked-by"], _name(o)
        assert OutboxEvent.objects.count() == before

    @pytest.mark.parametrize("action", sorted(contract_permissions()))
    def test_holder_passes_and_everybody_else_is_refused(self, action: str) -> None:
        catalogue_rows()
        every = contract_permissions()
        holder, other = role_with([action]), role_with(set(every) - {action})
        for o in _by_permission(action):
            refused(call(session_client(other), o), o[0], o[1], 403, "ACCESS_DENIED")
            r = call(session_client(holder), o)
            assert r.status_code < 500, (_name(o), r.content)
            assert (r.status_code == 403) is (_name(o) in NARROWER), (_name(o), r.content)
            validate(o[0], o[1], r)
            if every[action]:
                late = call(session_client(holder, mfa=False), o)
                refused(late, o[0], o[1], 401, "MFA_REQUIRED")

    def test_headers_of_every_write(self) -> None:
        catalogue_rows()
        for i, o in enumerate(WRITES):
            if i % 12 == 0:
                c = session_client(role_with(contract_permissions(), OWNER))  # below the narrow rate limits
            path, method, _op = o
            refused(call(c, o, key=False), path, method, 428, "IDEMPOTENCY_KEY_REQUIRED")
            if "IfMatch" not in param_refs(path, _op):
                continue
            refused(call(c, o, version=None), path, method, 428, "PRECONDITION_REQUIRED")
            for raw, status, top in (('W/"1"', 412, "VERSION_CONFLICT"), ("x", 400, "VALIDATION_FAILED")):
                r = _raw(c, o, raw)
                refused(r, path, method, status, top)
        assert not AuditEvent.objects.filter(action__icontains="force").exists()

    def test_unknown_records_are_404(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalogue_rows()
        w.open_gates(monkeypatch, "DEC-110", "DEC-111", *ALL_GATES)
        actions = [*contract_permissions(), "identity.customer.read", "identity.customer.manage"]
        for i, o in enumerate(o for o in OPS if "{" in o[0]):
            if i % 12 == 0:
                c = session_client(role_with(actions, OWNER))
            refused(call(c, o), o[0], o[1], 404, "NOT_FOUND")

    def test_a_wrong_body_is_400_and_names_no_value(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalogue_rows()
        w.open_gates(monkeypatch, "DEC-110", "DEC-111", *ALL_GATES)
        typed = "متن-محرمانه-۴۲"
        for i, o in enumerate(o for o in OPS if "requestBody" in o[2]):
            if _name(o) == "requestJobForceCancel":
                continue
            if i % 8 == 0:
                c = session_client(role_with(contract_permissions(), OWNER))
            r = call(c, o, body={"unexpected": typed})
            refused(r, o[0], o[1], 400, "VALIDATION_FAILED")
            assert typed not in r.content.decode(), _name(o)


def _raw(c: Any, o: Operation, if_match: str) -> Any:
    return getattr(c, o[1])(
        oc.BASE_PATH + url(o[0]),
        BODY.get(_name(o), {}),
        content_type="application/json",
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        HTTP_IF_MATCH=if_match,
    )
