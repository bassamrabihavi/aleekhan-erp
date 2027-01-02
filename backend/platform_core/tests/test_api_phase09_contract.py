"""PHASE_09 / 09.4 (work-ahead): the served operations against ``docs/api/planned/phase-09.yaml``.

* every operation of the file is open or named in :data:`NOT_SERVED` with a reason; every other method is 405;
* in the product nobody may call them (no permission is seeded), with the seed of ``phase09_world`` exactly
  the planned roles may;
* what every operation needs before the engine is asked: session, CSRF token, rate limit, permission, fresh
  second factor, ``Idempotency-Key``, scope, ``If-Match``, body.

SYNTHETIC values only."""

from __future__ import annotations

import re
import uuid
from datetime import timedelta
from typing import Any, Final

import pytest
from django.test import Client, override_settings

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES, F
from platform_core.api.phase09.bodies import NO_BODY, PHASE09_BODIES
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.dispatch.commands import ACTION
from platform_core.engine.context import db_now
from platform_core.identity.models import Permission, Session

from .authz_urls import production_routes
from .phase01_api import API, code, idem, session_client, superuser, with_roles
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
    doer,
    everything,
    ok,
    refused,
    url,
)
from .phase09_delivery_world import Depot, depot
from .phase09_world import World, world
from .test_api_contract_planned_phase09 import MFA, by_id, fragment, refs
from .test_api_phase02_contract import _check_field

HTTP = ("get", "post", "put", "patch", "delete")
NOT_SERVED: Final[dict[str, str]] = {}  # operation -> why it has no route
CREATED = {o for o in WRITES if "201" in by_id()[o]["responses"]}
WITHOUT_BODY = {o for o in WRITES if "requestBody" not in by_id()[o]}
# {} is a whole request for these
NOTHING_REQUIRED = {"updateFgLocation", "updateShipment", "approveFgCount", *WITHOUT_BODY}
real = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]


def committed(fn: Any) -> Any:
    for mark in real:
        fn = mark(fn)
    return fn


# ----------------------------------------------------------------------------------------- routes and bodies
def test_every_operation_is_routed_or_named_with_a_reason() -> None:
    served: dict[tuple[str, str], Any] = {}
    for route, view in production_routes():
        path = re.sub(r"<uuid:(\w+)>", r"{\1}", route).removeprefix("api/v1")
        if path.startswith(("/fg", "/dispatch")) or view.__module__.startswith("platform_core.api.phase09"):
            served |= {(path, m): view for m in HTTP if hasattr(view, m)}
    assert set(by_id()) == set(ACTION) | set(NOT_SERVED) and all(NOT_SERVED.values())
    assert set(served) == {WHERE[o] for o in by_id() if o not in NOT_SERVED} and len(served) == 52
    for operation, action in ACTION.items():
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
        name = schema.get("$ref", "").rsplit("/", 1)[-1]
        schema = schemas.get(name, schema)
        if field.kind != "objlist":
            _check_field(where, field, schema)
            return
        assert (field.min_items, field.max_items) == (schema["minItems"], schema["maxItems"]), where
        assert field.nested is not None
        items = schema["items"]
        same(field.nested, schemas[items["$ref"].rsplit("/", 1)[-1]] if "$ref" in items else items)

    assert WITHOUT_BODY == {"submitFgCount", "reconcileShipment"} and BODIES[NO_BODY] == {}
    for operation in set(WRITES) - WITHOUT_BODY:
        content = by_id()[operation]["requestBody"]["content"]["application/json"]
        name = content["schema"]["$ref"].rsplit("/", 1)[-1]
        same(name, schemas[name])
    assert used == set(PHASE09_BODIES) - {NO_BODY}


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_other_methods_are_405() -> None:
    world()
    c = session_client(with_roles("commercial_officer", "warehouse_officer", "warehouse_manager"))
    for path in {WHERE[o][0] for o in ACTION}:
        open_here = {m for p, m in (WHERE[o] for o in ACTION) if p == path}
        where = API + re.sub(r"\{\w+\}", lambda _m: str(uuid.uuid4()), path)
        for method in set(HTTP) - open_here:
            r = c.generic(method, where, "{}", "application/json", **idem())
            assert (r.status_code, code(r)) == (405, "METHOD_NOT_ALLOWED"), (method, path)


# ------------------------------------------------------------------------------------------- who may
@committed
def test_in_the_product_every_operation_is_403() -> None:
    """No seed: the permissions do not exist, so not even a person with every role and permission may."""
    assert not Permission.objects.filter(action__regex=r"^(fg|dispatch)\.").exists()
    roles = with_roles("commercial_officer", "commercial_manager", "warehouse_officer", "warehouse_manager",
                       "qa_inspector", "owner_admin")  # fmt: skip
    for c in (session_client(superuser()), session_client(roles)):
        with Unchanged():
            for operation in ACTION:
                refused(call(c, operation, uuid.uuid4()), operation, 403, "ACCESS_DENIED")


@committed
@pytest.mark.parametrize("name", ["co", "wo", "wm", "both", "nobody"])
def test_an_operation_is_open_to_its_planned_roles_only(name: str) -> None:
    """A holder gets the real answer with the declared status, anybody else 403 and nothing written."""
    w = depot()
    who = getattr(w, name)
    c, given = cl(who), everything(w, who if name in MAY["cancelFgCount"] else None)
    assert set(given) == set(ACTION) == set(MAY)
    for operation, (record, data) in given.items():
        if name in MAY[operation]:
            ok(call(c, operation, record, data), operation, 201 if operation in CREATED else 200)
        else:
            with Unchanged():
                refused(call(c, operation, record, data), operation, 403, "ACCESS_DENIED")


@committed
def test_outside_the_scope_a_record_is_404_and_a_list_empty() -> None:
    """``unit`` has every role, but only for one org unit. A stale version or a wrong body changes nothing."""
    w = depot()
    c, given = cl(w.unit), everything(w)
    with Unchanged():
        for operation, (record, data) in given.items():
            r = call(c, operation, record, data)
            if operation.startswith("list") and record is None:  # a list of one record: 404 like the record
                assert ok(r, operation)["items"] == [], operation
                assert ok(call(cl(w.both), operation), operation)["items"], operation
                continue
            if operation.endswith("Summary"):
                seen = ok(call(cl(w.both), operation), operation)
                assert {v for k, v in ok(r, operation).items() if k not in ("as_of", "hidden_by_count")} == {
                    0
                }, operation
                assert any(v for k, v in seen.items() if k != "as_of"), operation
                continue
            refused(r, operation, 404, "NOT_FOUND")
            if operation in ON_A_RECORD:
                stale = call(c, operation, record, {"x": 1}, HTTP_IF_MATCH='"99"')
                refused(stale, operation, 404, "NOT_FOUND")


@committed
def test_an_unknown_record_is_404() -> None:
    w = depot()
    for operation, (record, data) in everything(w).items():
        if record is not None:
            c = cl(doer(w, operation))
            r = call(c, operation, uuid.uuid4(), data, HTTP_IF_MATCH='"1"')
            refused(r, operation, 404, "NOT_FOUND")
            assert call(c, operation, "not-a-uuid", data).status_code == 404


@committed
def test_the_deciding_operations_need_a_fresh_second_factor() -> None:
    """Without one, and with one of yesterday: 401 and nothing written. The others take that of yesterday."""
    w = depot()
    given = everything(w)
    asks = {o for o, action in ACTION.items() if action in MFA}
    assert "correctCustomerReceipt" in asks and len(asks) == 7

    def yesterday(who: Who) -> Client:
        c = cl(who)
        verified = db_now() - timedelta(days=1)
        Session.objects.filter(user=who.user, state="ACTIVE").update(mfa_verified_at=verified)
        return c

    with Unchanged():
        for operation in asks:
            for c in (cl(w.wm, mfa=False), yesterday(w.wm)):
                refused(call(c, operation, *given[operation]), operation, 401, "MFA_REQUIRED")
    for operation in sorted(set(ACTION) - asks):
        r = call(yesterday(doer(w, operation)), operation, *given[operation])
        ok(r, operation, 201 if operation in CREATED else 200)


# ----------------------------------------------------------------------------------------- before the engine
@committed
def test_session_and_csrf_token_are_required() -> None:
    w: Depot = depot()
    given = everything(w)
    with Unchanged():
        for operation, (record, data) in given.items():
            refused(call(Client(), operation, record, data), operation, 401, "AUTHENTICATION_REQUIRED")
        for operation in WRITES:
            c = cl(doer(w, operation), csrf=True)
            refused(call(c, operation, *given[operation]), operation, 403, "ACCESS_DENIED")
    c = cl(w.both, csrf=True)
    token = c.get(f"{API}/auth/login").cookies["csrftoken"].value
    r = call(c, "createShipment", *given["createShipment"], HTTP_X_CSRFTOKEN=token)
    ok(r, "createShipment", 201)


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_key_and_version_are_asked_before_the_body() -> None:
    """A missing key is 428 as in the whole API (``IDEMPOTENCY_KEY_REQUIRED``), a malformed one 400."""
    w = depot()
    some = str(uuid.uuid4())
    with Unchanged():
        for operation in WRITES:
            c = cl(doer(w, operation))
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
            if operation in WITHOUT_BODY:
                r = c.post(
                    where, '{"reason": "SYN"}', content_type="application/json", **idem(HTTP_IF_MATCH='"1"')
                )
                out = refused(r, operation, 400, "VALIDATION_FAILED")
                assert [(e["field"], e["code"]) for e in out["errors"]] == [("reason", "UNKNOWN_FIELD")]
            if operation not in NOTHING_REQUIRED:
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
def test_every_operation_is_rate_limited() -> None:
    """Refused requests count too, so nobody can try without an end. Every person has a bucket of his own."""
    world()
    for operation in ACTION:
        c = cl(holder("employee"))
        for _ in range(3):
            refused(call(c, operation, uuid.uuid4()), operation, 403, "ACCESS_DENIED")
        r = call(c, operation, uuid.uuid4())
        refused(r, operation, 429, "RATE_LIMITED")
        assert int(r["Retry-After"]) >= 1


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_the_request_id_is_echoed_and_named_in_a_problem() -> None:
    w: World = world()
    for operation in READS:
        rid = str(uuid.uuid4())
        r = call(cl(w.nobody), operation, uuid.uuid4(), HTTP_X_REQUEST_ID=rid)
        assert r["X-Request-ID"] == rid == check(r, operation)["request_id"]
