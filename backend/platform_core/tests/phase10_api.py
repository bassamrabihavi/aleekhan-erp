"""TEST-ONLY helpers for the PHASE_10 HTTP tests (10.4). Every answer is checked against
``docs/api/phase10-planned.yaml`` before a test sees it. Synthetic people and values only."""

from __future__ import annotations

import functools
import json
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from django.test import Client
from openapi_schema_validator import OAS31Validator, oas31_format_checker

from platform_core.api.phase10.common import WRITES
from platform_core.devtools.engine_fixtures import INTERNAL_IP
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.context import db_now
from platform_core.identity.models import Session as LoginSession
from platform_core.tests import openapi_contract as oc
from platform_core.tests import phase01_api as api
from platform_core.tests import test_api_contract_planned_phase10 as contract

WAITING = {"getPerformanceSummary"}  # PHASE_07
OPS: dict[str, tuple[str, str, dict[str, Any]]] = {
    op["operationId"]: (method, path, op)
    for path, method, op in contract._operations()
    if op["operationId"] not in WAITING
}
PAY = {"createPayChangeRequest", "submitPayChangeRequest", "withdrawPayChangeRequest",
       "decidePayChangeRequest", "getMemberPay", "getPayChangeRequest", "listPayChangeRequests",
       "requestPayChangeCancellation", "decidePayChangeCancellation"}  # fmt: skip


def declared(op: dict[str, Any], status: int) -> dict[str, Any] | None:
    node = op["responses"].get(str(status))
    return None if node is None else resolved(node)


def resolved(node: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in node:
        node = contract._follow(node["$ref"])
    return node


@functools.cache
def _validator(op_id: str, status: int, media: str) -> OAS31Validator:
    op = OPS[op_id][2]
    found = declared(op, status)
    if found is None:
        assert status in oc.GENERIC_PROBLEM_STATUSES, (op_id, status, "is not declared")
        assert media == "application/problem+json"
        schema = oc.spec()["components"]["schemas"]["Problem"]
    else:
        assert media in found["content"], (op_id, status, media)
        schema = found["content"][media]["schema"]
    return OAS31Validator(_inline_all(schema), format_checker=oas31_format_checker)


def _inline_all(node: Any) -> Any:
    """``_inline`` also for references inside ``openapi-draft.yaml`` (same prefix ``#/``)."""
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref.startswith("#/"):
                try:
                    target = contract._follow(ref)
                except KeyError:
                    target = oc._resolve(node)
                return _inline_all(target)
            return _inline_all(contract._follow(ref))
        return {k: _inline_all(v) for k, v in node.items()}
    return [_inline_all(v) for v in node] if isinstance(node, list) else node


def check(op_id: str, resp: Any) -> None:
    status = resp.status_code
    media = resp["Content-Type"].split(";")[0]
    _validator(op_id, status, media).validate(json.loads(resp.content))
    uuid.UUID(resp["X-Request-ID"])
    assert "no-store" in resp["Cache-Control"], op_id
    found = declared(OPS[op_id][2], status)
    for name in (found or {}).get("headers", {}) if status < 400 else ():  # problems: shared, tested there
        if name != "Idempotent-Replayed":  # only on a replay
            assert resp.get(name), (op_id, status, name)
    if status >= 400:
        assert media == "application/problem+json", op_id


def names_of(op: dict[str, Any]) -> set[str]:
    return {p["$ref"].rsplit("/", 1)[-1] if "$ref" in p else p["name"] for p in op.get("parameters", [])}


def body_name(op: dict[str, Any]) -> str | None:
    if "requestBody" not in op:
        return None
    name: str = op["requestBody"]["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]
    return name


def body_for(op_id: str) -> dict[str, Any]:
    """A request of the right form, from the schema alone; the records it names do not exist."""

    def one(s: dict[str, Any]) -> Any:
        if "enum" in s:
            return s["enum"][0]
        if s["type"] == "integer":
            return s["minimum"]
        if s["type"] == "array":
            return ["engineering_resource_class"] * s.get("minItems", 0)
        if "format" in s:
            return {"uuid": str(uuid.uuid4()), "date": "2020-01-01"}[s["format"]]
        form = {k: v for k, v in s.items() if k in ("type", "pattern")}
        return next(text for text in ("1", "syn_key", "SYN") if OAS31Validator(form).is_valid(text))

    name = body_name(OPS[op_id][2])
    full = _inline_all(contract._schemas()[name]) if name else {"properties": {}}
    out = {k: one(full["properties"][k]) for k in full.get("required", [])}
    return {**out, "amount_rial": "1"} if op_id == "proposeCostRateRevision" else out


def version_for(op_id: str) -> dict[str, Any]:
    return {"version": 1} if op_id in WRITES and WRITES[op_id].versioned else {}


def path_of(op_id: str, target: uuid.UUID | str | None = None) -> str:
    path = OPS[op_id][1]
    if "{" not in path:
        return path
    start, end = path.index("{"), path.index("}")
    return f"{path[:start]}{target or uuid.uuid4()}{path[end + 1 :]}"


def call(
    c: Client,
    op_id: str,
    body: Any = None,
    *,
    target: Any = None,
    version: int | None = None,
    key: str | None = None,
    query: dict[str, Any] | None = None,
    raw: bytes | None = None,
    **headers: Any,
) -> Any:
    method = OPS[op_id][0]
    path = path_of(op_id, target)
    if method == "get":
        resp = api.get(c, path, query, **headers)
    else:
        if op_id in WRITES:
            headers.setdefault("HTTP_IDEMPOTENCY_KEY", key or str(uuid.uuid4()))
        if version is not None:
            headers["HTTP_IF_MATCH"] = f'"{version}"'
        data = raw if raw is not None else json.dumps(body if body is not None else {})
        resp = c.post(f"{api.API}{path}", data, content_type="application/json", **headers)
    check(op_id, resp)
    return resp


def client_of(who: Who, *, mfa: bool = True) -> Client:
    """``mfa=False``: verified at the login, too long ago for a step-up."""
    sid, token = api.open_token(who.user)
    if not mfa:
        LoginSession.objects.filter(pk=sid).update(mfa_verified_at=db_now() - timedelta(hours=1))
    c = Client(REMOTE_ADDR=INTERNAL_IP)
    c.cookies["aleekhan_session"] = token
    return c


@dataclass
class Session:
    """One person with a real session; ``seen`` collects the operations that were answered with 2xx."""

    who: Who
    client: Client
    seen: set[str] = field(default_factory=set)

    @classmethod
    def of(cls, who: Who, *, mfa: bool = True, seen: set[str] | None = None) -> Session:
        return cls(who, client_of(who, mfa=mfa), set() if seen is None else seen)

    def ask(self, op_id: str, body: Any = None, *, status: int = 200, **kw: Any) -> Any:
        """A read. The decoded answer."""
        resp = call(self.client, op_id, body, **kw)
        assert resp.status_code == status, (op_id, resp.status_code, resp.content)
        if status < 300:
            self.seen.add(op_id)
        return api.body(resp)

    def fail(self, op_id: str, body: Any = None, *, status: int, reason: str = "", **kw: Any) -> Any:
        got = self.ask(op_id, body, status=status, **kw)
        assert not reason or reason in [e["code"] for e in got.get("errors", [])] + [got["code"]], got
        return got

    def do(self, op_id: str, body: Any = None, *, version: int | None = None, target: Any = None) -> Any:
        """A write, with what every write must do: no key, a malformed key, and for a versioned one no, a
        malformed and a stale ``If-Match`` are refused; the same key again gives the same answer."""
        spec, send = WRITES[op_id], functools.partial(call, self.client, op_id, body, target=target)
        path = f"{api.API}{path_of(op_id, target)}"
        text = json.dumps(body or {})
        match: dict[str, Any] = {} if version is None else {"HTTP_IF_MATCH": f'"{version}"'}
        bare = self.client.post(path, text, content_type="application/json", **match)
        check(op_id, bare)
        assert (bare.status_code, api.code(bare)) == (428, "IDEMPOTENCY_KEY_REQUIRED"), op_id
        assert send(version=version, key="not-a-uuid").status_code == 400
        assert spec.versioned is (version is not None), op_id
        if version is not None:
            none, stale = send(), send(version=version + 7)
            assert (none.status_code, stale.status_code) == (428, 412), (op_id, none.content, stale.content)
            assert api.code(stale) == "VERSION_CONFLICT"
            assert send(HTTP_IF_MATCH="W/x").status_code == 400
        key = str(uuid.uuid4())
        first, again = send(version=version, key=key), send(version=version, key=key)
        assert first.status_code == (201 if spec.created else 200), (op_id, first.content)
        assert not first.get("Idempotent-Replayed") and again["Idempotent-Replayed"] == "true"
        assert (again.status_code, api.body(again)) == (first.status_code, api.body(first)), op_id
        got = api.body(first)
        assert first.get("ETag") == again.get("ETag")
        if "row_version" in got:
            assert api.etag_version(first) == got["row_version"], op_id
        self.seen.add(op_id)
        return got
