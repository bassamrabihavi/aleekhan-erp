"""PHASE_09 / 09.4 part A (work-ahead): the served operations against ``docs/api/planned/phase-09.yaml``.

* exactly the 16 operations of ``dispatch.commands.PERMISSION`` are open; every other operation of the file is
  404 and every other method 405;
* in the product nobody may call them (no permission is seeded), with the seed of ``phase09_world`` exactly
  the planned roles may;
* what every operation needs before the engine is asked: session, CSRF token, rate limit, permission,
  ``Idempotency-Key``, scope, ``If-Match``, body.

SYNTHETIC values only."""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from django.test import Client, override_settings

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES, F
from platform_core.api.phase09.bodies import PHASE09_BODIES
from platform_core.devtools import phase09_factories as f9
from platform_core.dispatch.commands import PERMISSION
from platform_core.identity.models import Permission

from . import openapi_contract as oc
from .authz_urls import production_routes
from .phase01_api import API, body, code, idem, session_client, superuser, with_roles
from .phase09_api import (
    MAY,
    ON_A_RECORD,
    READS,
    WHERE,
    WRITES,
    Unchanged,
    call,
    check,
    cl,
    ok,
    refused,
    requests,
    url,
)
from .phase09_world import World, world
from .test_api_contract_planned_phase09 import by_id, fragment, ops, refs
from .test_api_phase02_contract import _check_field

HTTP = ("get", "post", "put", "patch", "delete")
CREATED = {"createFgLocation", "enterSalesDocument", "createShipment"}
real = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]


def committed(fn: Any) -> Any:
    for mark in real:
        fn = mark(fn)
    return fn


# ----------------------------------------------------------------------------------------- routes and bodies
def test_exactly_the_sixteen_operations_of_part_a_are_routed() -> None:
    served: dict[tuple[str, str], Any] = {}
    for route, view in production_routes():
        path = re.sub(r"<uuid:(\w+)>", r"{\1}", route).removeprefix("api/v1")
        if path.startswith(("/fg", "/dispatch")) or view.__module__.startswith("platform_core.api.phase09"):
            served |= {(path, m): view for m in HTTP if hasattr(view, m)}
    assert set(served) == {WHERE[o] for o in PERMISSION} and len(served) == 16
    for operation, action in PERMISSION.items():
        op, view = by_id()[operation], served[WHERE[operation]]
        write = WHERE[operation][1] != "get"
        assert op["x-aleekhan-permission"] == action, operation
        assert (view.write_action if write and view.write_action else view.required_action) == action
        assert view.permission_classes == [permissions.ScopedPermission] and view.idempotent is True
        assert ("IfMatch" in refs(op)) == (operation in ON_A_RECORD), operation


def test_bodies_are_the_request_schemas() -> None:
    schemas, used = fragment()["components"]["schemas"], set()

    def same(name: str, schema: dict[str, Any]) -> None:
        spec, props = BODIES[name], schema["properties"]
        used.add(name)
        assert schema["additionalProperties"] is False and set(spec) == set(props), name
        assert {k for k, f in spec.items() if f.required} == set(schema["required"]), name
        for key, field in spec.items():
            compare(f"{name}.{key}", field, props[key])

    def compare(where: str, field: F, schema: dict[str, Any]) -> None:
        if field.kind != "objlist":
            _check_field(where, field, schema)
            return
        assert (field.min_items, field.max_items) == (schema["minItems"], schema["maxItems"]), where
        assert field.nested is not None
        items = schema["items"]
        same(field.nested, schemas[items["$ref"].rsplit("/", 1)[-1]] if "$ref" in items else items)

    for operation in WRITES:
        content = by_id()[operation]["requestBody"]["content"]["application/json"]
        name = content["schema"]["$ref"].rsplit("/", 1)[-1]
        same(name, schemas[name])
    assert used == set(PHASE09_BODIES)


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_operations_of_part_b_are_404_and_other_methods_405() -> None:
    w = world()
    clients = [cl(w.both), cl(w.wm), session_client(superuser())]
    later = [(p, m, op["operationId"]) for p, m, op in ops() if op["operationId"] not in PERMISSION]
    assert len(later) == 33
    for path, method, operation in later:
        where = API + re.sub(r"\{\w+\}", lambda _m: str(uuid.uuid4()), path)
        for c in clients:
            r = c.generic(method, where, "{}", "application/json", **idem(HTTP_IF_MATCH='"1"'))
            assert r.status_code == 404 and code(r) == "NOT_FOUND", (operation, r.status_code)
            oc.validator({"$ref": "#/components/schemas/Problem"}).validate(body(r))
    c = session_client(with_roles("commercial_officer", "warehouse_officer", "warehouse_manager"))
    for path in {WHERE[o][0] for o in PERMISSION}:
        open_here = {m for p, m in (WHERE[o] for o in PERMISSION) if p == path}
        where = API + re.sub(r"\{\w+\}", lambda _m: str(uuid.uuid4()), path)
        for method in set(HTTP) - open_here:
            r = c.generic(method, where, "{}", "application/json", **idem())
            assert (r.status_code, code(r)) == (405, "METHOD_NOT_ALLOWED"), (method, path)


# ------------------------------------------------------------------------------------------- who may
@committed
def test_in_the_product_every_operation_is_403() -> None:
    """No seed: the permissions do not exist, so not even a person with every role and permission may."""
    assert not Permission.objects.filter(action__regex=r"^(fg|dispatch)\.").exists()
    (ln,) = f9.order_lines()
    given = requests(World.__new__(World), ln)
    assert set(given) == set(PERMISSION)
    roles = with_roles("commercial_officer", "commercial_manager", "warehouse_officer", "warehouse_manager",
                       "qa_inspector", "owner_admin")  # fmt: skip
    for c in (session_client(superuser()), session_client(roles)):
        with Unchanged():
            for operation, (record, data) in given.items():
                refused(call(c, operation, record, data), operation, 403, "ACCESS_DENIED")


@committed
@pytest.mark.parametrize("name", ["co", "wo", "wm", "both", "nobody"])
def test_an_operation_is_open_to_its_planned_roles_only(name: str) -> None:
    """A holder gets the real answer with the declared status, anybody else 403 and nothing written."""
    w = world()
    (ln,) = f9.order_lines()
    c, given = cl(getattr(w, name)), requests(w, ln)
    for operation, (record, data) in given.items():
        if name in MAY[operation]:
            ok(call(c, operation, record, data), operation, 201 if operation in CREATED else 200)
        else:
            with Unchanged():
                refused(call(c, operation, record, data), operation, 403, "ACCESS_DENIED")


@committed
def test_outside_the_scope_a_record_is_404_and_a_list_empty() -> None:
    """``unit`` has every role, but only for one org unit. A stale version or a wrong body changes nothing."""
    w = world()
    (ln,) = f9.order_lines()
    c, given = cl(w.unit), requests(w, ln)
    with Unchanged():
        for operation, (record, data) in given.items():
            r = call(c, operation, record, data)
            if operation.startswith("list"):
                assert ok(r, operation)["items"] == [], operation
                assert ok(call(cl(w.both), operation), operation)["items"], operation
                continue
            refused(r, operation, 404, "NOT_FOUND")
            if operation in ON_A_RECORD:
                stale = call(c, operation, record, {"x": 1}, HTTP_IF_MATCH='"99"')
                refused(stale, operation, 404, "NOT_FOUND")


@committed
def test_an_unknown_record_is_404() -> None:
    w = world()
    (ln,) = f9.order_lines()
    for operation, (record, data) in requests(w, ln).items():
        if record is not None:
            c = cl(w.wm if operation == "updateFgLocation" else w.both)
            r = call(c, operation, uuid.uuid4(), data, HTTP_IF_MATCH='"1"')
            refused(r, operation, 404, "NOT_FOUND")
            assert call(c, operation, "not-a-uuid", data).status_code == 404


# ----------------------------------------------------------------------------------------- before the engine
@committed
def test_session_and_csrf_token_are_required() -> None:
    w = world()
    (ln,) = f9.order_lines()
    given = requests(w, ln)
    with Unchanged():
        for operation, (record, data) in given.items():
            refused(call(Client(), operation, record, data), operation, 401, "AUTHENTICATION_REQUIRED")
        for operation in WRITES:
            c = cl(w.wm if operation.endswith("FgLocation") else w.both, csrf=True)
            refused(call(c, operation, *given[operation]), operation, 403, "ACCESS_DENIED")
    c = cl(w.both, csrf=True)
    token = c.get(f"{API}/auth/login").cookies["csrftoken"].value
    r = call(c, "createShipment", *given["createShipment"], HTTP_X_CSRFTOKEN=token)
    ok(r, "createShipment", 201)


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_key_and_version_are_asked_before_the_body() -> None:
    """A missing key is 428 as in the whole API (``IDEMPOTENCY_KEY_REQUIRED``), a malformed one 400."""
    w = world()
    some = str(uuid.uuid4())
    with Unchanged():
        for operation in WRITES:
            c = cl(w.wm if operation.endswith("FgLocation") else w.both)
            sent = getattr(c, WHERE[operation][1])
            where = API + url(operation, some)

            def send(headers: dict[str, str], send: Any = sent, where: str = where) -> Any:
                return send(where, "{}", content_type="application/json", **headers)

            refused(send({}), operation, 428, "IDEMPOTENCY_KEY_REQUIRED")
            refused(send({"HTTP_IDEMPOTENCY_KEY": "x"}), operation, 400, "VALIDATION_FAILED")
            if operation in ON_A_RECORD:
                refused(send(idem()), operation, 428, "PRECONDITION_REQUIRED")
                refused(send(idem(HTTP_IF_MATCH='W/"1"')), operation, 412, "VERSION_CONFLICT")
                refused(send(idem(HTTP_IF_MATCH="*")), operation, 400, "VALIDATION_FAILED")
            if operation != "updateFgLocation" and operation != "updateShipment":
                r = send(idem(HTTP_IF_MATCH='"1"'))
                out = refused(r, operation, 400, "VALIDATION_FAILED")
                assert {e["code"] for e in out["errors"]} == {"REQUIRED"}, out


@committed
@override_settings(
    ALEEKHAN_THROTTLE_RATES={
        "anon": "3/min",
        "principal": "3/min",
        "health": "1000/min",
        "login_ip": "1000/min",
        "login_user": "1000/min",
    }
)
@pytest.mark.parametrize("operation", sorted(PERMISSION))
def test_every_operation_is_rate_limited(operation: str) -> None:
    """Refused requests count too, so nobody can try without an end."""
    w = world()
    c = cl(w.nobody)
    for _ in range(3):
        refused(call(c, operation, uuid.uuid4()), operation, 403, "ACCESS_DENIED")
    r = call(c, operation, uuid.uuid4())
    refused(r, operation, 429, "RATE_LIMITED")
    assert int(r["Retry-After"]) >= 1
    assert call(cl(w.wm), operation, uuid.uuid4()).status_code != 429  # a bucket of its own


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_the_request_id_is_echoed_and_named_in_a_problem() -> None:
    w = world()
    for operation in READS:
        rid = str(uuid.uuid4())
        r = call(cl(w.nobody), operation, uuid.uuid4(), HTTP_X_REQUEST_ID=rid)
        assert r["X-Request-ID"] == rid == check(r, operation)["request_id"]
