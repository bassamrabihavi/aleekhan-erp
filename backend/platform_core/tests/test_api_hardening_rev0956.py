"""06.8 hardening (REV-0956): inputs that used to answer 500 answer 400 ``VALIDATION_FAILED`` (problem+json).

1. a lone UTF-16 surrogate (``"\\ud800"``) or a NUL escape (``"\\u0000"``) in a JSON request body;
2. a list cursor whose decoded position contains NUL;
3. a JSON body nested about 100,000 levels deep (limit: ``MAX_JSON_DEPTH``, a technical default).

The body checks live in the one shared parser (``platform_core.api.parsers``), the cursor check in the shared
paginator (``platform_core.api.pagination``). Every value here is synthetic.
"""

from __future__ import annotations

import base64
import io
import json
from typing import Any

import pytest
from django.test import Client
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from platform_core.api.pagination import AleekhanCursorPagination
from platform_core.api.parsers import MAX_JSON_DEPTH, AleekhanJSONParser, check_body, storable
from platform_core.engine.errors import ValidationFailed
from platform_core.models import AuditEvent, OutboxEvent

from . import openapi_contract as oc
from . import phase06_world as w
from .phase01_api import API, body, code, get, idem, session_client, superuser
from .phase06_world import People

L = "/warehouse/locations"


def _nested(depth: int) -> str:
    return "[" * depth + "]" * depth


def _parse(raw: bytes) -> Any:
    return AleekhanJSONParser().parse(io.BytesIO(raw), "application/json", {"encoding": "utf-8"})


# ---------------------------------------------------------------------------------------------- unit
@pytest.mark.parametrize(
    ("text", "ok"),
    [("مکان ساختگی", True), ("", True), ("a\ud800b", False), ("\udfff", False), ("a\x00b", False)],
)
def test_storable(text: str, ok: bool) -> None:
    assert storable(text) is ok


@pytest.mark.parametrize(
    "raw",
    [
        b'{"code": "\\ud800"}',
        b'{"code": "a\\udc00b"}',
        b'{"name_fa": "a\\u0000b"}',
        b'{"lines": [{"lot_no": "\\ud83d"}]}',
        b'{"\\ud800": 1}',
        b'["\\ud800"]',
        b'"\\ud800"',
    ],
)
def test_parser_refuses_unstorable_text(raw: bytes) -> None:
    with pytest.raises(ValidationFailed) as exc:
        _parse(raw)
    assert exc.value.http_status == 400
    assert [e.code for e in exc.value.errors] == ["INVALID"]


def test_parser_names_the_top_level_key() -> None:
    with pytest.raises(ValidationFailed) as exc:
        _parse(b'{"ok": "x", "lines": [{"lot_no": "\\ud800"}]}')
    assert [(e.field, e.code) for e in exc.value.errors] == [("lines", "INVALID")]


def test_parser_keeps_a_valid_surrogate_pair_and_persian_text() -> None:
    assert _parse('{"a": "\\ud83d\\ude00", "b": "مکان"}'.encode()) == {"a": "\U0001f600", "b": "مکان"}


def test_depth_limit_is_inclusive() -> None:
    check_body(json.loads(_nested(MAX_JSON_DEPTH)))
    with pytest.raises(ValidationFailed):
        check_body(json.loads(_nested(MAX_JSON_DEPTH + 1)))
    obj: Any = 1
    for _ in range(MAX_JSON_DEPTH + 1):
        obj = {"k": obj}
    with pytest.raises(ValidationFailed):
        check_body(obj)


@pytest.mark.parametrize("depth", [MAX_JSON_DEPTH + 1, 5_000, 100_000])
def test_parser_refuses_deep_nesting(depth: int) -> None:
    with pytest.raises(ValidationFailed) as exc:
        _parse(_nested(depth).encode())
    assert [(e.field, e.code) for e in exc.value.errors] == [("body", "INVALID")]


def test_parser_still_maps_broken_json_to_parse_error() -> None:
    from rest_framework.exceptions import ParseError

    with pytest.raises(ParseError):
        _parse(b'{"a": ')
    with pytest.raises(ParseError):
        _parse(b'{"a": NaN}')  # STRICT_JSON kept


def test_settings_use_the_shared_parser() -> None:
    from rest_framework.settings import api_settings

    parsers: list[object] = list(api_settings.DEFAULT_PARSER_CLASSES)
    assert parsers == [AleekhanJSONParser]


@pytest.mark.parametrize("position", ["a\x00b", "\x00"])
def test_cursor_with_nul_position_is_invalid_cursor(position: str) -> None:
    token = base64.b64encode(f"p={position}".encode("ascii")).decode("ascii")
    request = Request(APIRequestFactory().get("/x", {"cursor": token}))
    with pytest.raises(ValidationFailed) as exc:
        AleekhanCursorPagination().decode_cursor(request)
    assert [(e.field, e.code) for e in exc.value.errors] == [("cursor", "INVALID_CURSOR")]


# ------------------------------------------------------------------------------- HTTP (PHASE_06)
http = pytest.mark.usefixtures("api_db", "clear_cache")


@pytest.fixture
def p() -> People:
    w.catalogue()
    w.grant_withheld()
    return w.people()


def _raw_post(c: Client, raw: str, **headers: Any) -> Any:
    return c.post(f"{API}{L}", raw, content_type="application/json", **headers)


def _bad_request(r: Any, method: str, field: str, err_code: str) -> None:
    assert r.status_code == 400, (r.status_code, r.content[:400])
    assert r["Content-Type"] == "application/problem+json"
    assert code(r) == "VALIDATION_FAILED"
    out = body(r)
    assert {"field": field, "code": err_code} in out["errors"], out
    assert out["request_id"] == r["X-Request-ID"]
    oc.validate_response(L, method, r)


def _counts() -> tuple[int, int]:
    return AuditEvent.objects.count(), OutboxEvent.objects.count()


@http
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("raw", "field"),
    [
        ('{"code": "SYN-WA-\\ud800", "name_fa": "x", "kind": "WAREHOUSE", "parent_id": null}', "code"),
        (
            '{"code": "SYN-WA-AAAAAA", "name_fa": "\\udc00", "kind": "WAREHOUSE", "parent_id": null}',
            "name_fa",
        ),
        (
            '{"code": "SYN-WA-AAAAAB", "name_fa": "a\\u0000b", "kind": "WAREHOUSE", "parent_id": null}',
            "name_fa",
        ),
        ('{"\\ud800": 1, "code": "SYN-WA-AAAAAC"}', "body"),
    ],
)
def test_create_warehouse_location_with_unstorable_text_is_400(p: People, raw: str, field: str) -> None:
    c = session_client(p.who.user)
    before = _counts()
    _bad_request(_raw_post(c, raw, **idem()), "post", field, "INVALID")
    assert _counts() == before


@http
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("depth", [MAX_JSON_DEPTH + 1, 100_000])
def test_create_warehouse_location_with_deep_nesting_is_400(p: People, depth: int) -> None:
    c = session_client(p.who.user)
    before = _counts()
    raw = '{"code": "SYN-WA-AAAAAD", "name_fa": ' + _nested(depth) + "}"
    _bad_request(_raw_post(c, raw, **idem()), "post", "body", "INVALID")
    assert _counts() == before


@http
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("position", ["SYN\x00", "\x00"])
def test_location_list_cursor_with_nul_is_400(p: People, position: str) -> None:
    c = session_client(p.who.user)
    token = base64.b64encode(f"p={position}".encode("ascii")).decode("ascii")
    _bad_request(get(c, L, {"cursor": token}), "get", "cursor", "INVALID_CURSOR")
    # a well-formed cursor still works
    ok = get(c, L, {"page_size": 1})
    assert ok.status_code == 200, ok.content[:400]


# ------------------------------------------------------------------------- NUL in a query parameter
# (REV-2105)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_nul_in_any_query_parameter_is_400_everywhere() -> None:
    """One check in the base view: the eight filters of the review, a name no view knows, and every other
    collection of every contract. Who may not call the operation hears that first."""
    c = session_client(superuser())
    named = {
        "/identity/external-refs": "value",
        "/commercial/customer-orders": "external_po_number",
        "/engineering/jigs": "jig_type",
        "/materials/items": "material_kind",
        "/documents": "entity_id",
        "/integration/import-profiles": "source_code",
        "/integration/import-batches": "source_code",
        "/warehouse/lots": "lot_no",
    }
    routed = {p: oc.spec()["paths"][p] for p in oc.implemented_paths()}
    ahead = oc.work_ahead_paths()
    routed |= {p: item for p, item in oc.spec07()["paths"].items() if p in ahead}
    gate = "/access-gate/check"  # a stub without a session: nobody is let in (PHASE_00)
    paths = sorted(p for p, item in routed.items() if "get" in item and "{" not in p and p != gate)
    assert set(named) <= set(paths) and len(paths) > 90
    for path in paths:
        for name in {named.get(path, "q"), "no_such_parameter"}:
            r = c.get(f"{API}{path}", {name: "a\x00b"})
            assert r.status_code == 400, (path, name, r.content)
            assert [(e["field"], e["code"]) for e in body(r)["errors"]] == [(name, "INVALID")], path
    assert c.get(f"{API}/materials/items", {"a\x00b": "x"}).status_code == 400
    assert Client().get(f"{API}/materials/items", {"q": "a\x00b"}).status_code == 401
