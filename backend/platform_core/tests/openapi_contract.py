"""Validate real HTTP responses against ``docs/api/openapi-draft.yaml`` (OpenAPI 3.1, JSON Schema 2020-12).

Checks per response: the status code is declared for the operation (or, for framework-level failures that
every endpoint can produce, the body is a valid ``Problem``), the content type is declared, the body validates
against the declared schema, and declared headers that are present validate against their schemas
(``X-Request-ID`` is required on every response by the conventions).
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

import yaml
from openapi_schema_validator import OAS31Validator, oas31_format_checker

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENAPI_PATH = REPO_ROOT / "docs" / "api" / "openapi-draft.yaml"
BASE_PATH = "/api/v1"
HTTP_METHODS = ("get", "put", "post", "patch", "delete", "head", "options")
# Statuses any endpoint may produce via the framework (unknown method, payload, rate limit, crash).
GENERIC_PROBLEM_STATUSES = frozenset({400, 404, 405, 413, 429, 500})


@functools.cache
def spec() -> dict[str, Any]:
    with OPENAPI_PATH.open(encoding="utf-8") as fh:
        doc: dict[str, Any] = yaml.safe_load(fh)
    return doc


def _resolve(node: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in node:
        ref = node["$ref"]
        assert ref.startswith("#/"), ref
        target: Any = spec()
        for part in ref[2:].split("/"):
            target = target[part]
        node = target
    return node


def validator(schema: dict[str, Any]) -> OAS31Validator:
    # format checking on (uuid, date-time, uri): a malformed X-Request-ID or timestamp fails the contract
    return OAS31Validator({**schema, "components": spec()["components"]}, format_checker=oas31_format_checker)


# 0.5.0-draft (01.1): path items marked ``x-aleekhan-status: planned`` are contract drafts for a later step
# and are NOT served yet. Route parity uses ``implemented_paths()``; ``test_api_contract_planned``
# pins the rules.
PLANNED_MARKER = "x-aleekhan-status"
PLANNED_VALUE = "planned"


# 10.4: PHASE_10 keeps its contract in a file of its own until the merge with the PHASE_06 thread. Only the
# paths written there, under these prefixes and not planned, may be routed without being in OPENAPI_PATH.
PHASE10_PATH = REPO_ROOT / "docs" / "api" / "phase10-planned.yaml"
PHASE10_PREFIXES = ("/costing/", "/hr/", "/analytics/")


def phase10_paths() -> set[str]:
    with PHASE10_PATH.open(encoding="utf-8") as fh:
        paths = yaml.safe_load(fh)["paths"]
    served = {p for p, item in paths.items() if item.get(PLANNED_MARKER) != PLANNED_VALUE}
    assert all(p.startswith(PHASE10_PREFIXES) for p in served)
    return served


def is_planned(path: str) -> bool:
    return bool(spec()["paths"][path].get(PLANNED_MARKER) == PLANNED_VALUE)


def implemented_paths() -> set[str]:
    return {p for p in spec()["paths"] if not is_planned(p)}


def planned_paths() -> set[str]:
    return {p for p in spec()["paths"] if is_planned(p)}


def operations(*, planned: bool | None = None) -> list[tuple[str, str, dict[str, Any]]]:
    """All operations; ``planned=False`` only implemented ones, ``planned=True`` only planned ones."""
    out = []
    for path, item in spec()["paths"].items():
        if planned is not None and is_planned(path) is not planned:
            continue
        for method in HTTP_METHODS:
            if method in item:
                out.append((path, method, item[method]))
    return out


def operation(path: str, method: str) -> dict[str, Any]:
    op: dict[str, Any] = spec()["paths"][path][method.lower()]
    return op


def validate_response(path: str, method: str, response: Any) -> None:
    """``response`` is a Django test-client response for ``BASE_PATH + path``."""
    op = operation(path, method)
    status = str(response.status_code)
    if response.status_code == 204:  # 01.4: no content (logout, password change)
        assert status in op["responses"], f"{method} {path}: undeclared 204"
        assert "content" not in _resolve(op["responses"][status])
        assert not response.content
        validator({"type": "string", "format": "uuid"}).validate(response.get("X-Request-ID"))
        return
    content_type = response["Content-Type"].split(";")[0].strip()
    is_json = "json" in response.get("Content-Type", "")
    body = json.loads(response.content.decode("utf-8")) if response.content and is_json else None

    # conventions: every response carries a UUID X-Request-ID
    validator({"type": "string", "format": "uuid"}).validate(response.get("X-Request-ID"))
    assert response.get("X-Request-ID"), "X-Request-ID missing"

    declared = op["responses"].get(status)
    if declared is None:
        assert response.status_code in GENERIC_PROBLEM_STATUSES, f"{method} {path}: undeclared {status}"
        assert content_type == "application/problem+json", content_type
        validator({"$ref": "#/components/schemas/Problem"}).validate(body)
        return
    declared = _resolve(declared)
    content = declared.get("content", {})
    assert content_type in content, f"{method} {path} {status}: {content_type} not in {list(content)}"
    if content_type == "application/octet-stream":  # 01.4 download: bytes, not JSON
        return
    validator(content[content_type]["schema"]).validate(body)
    for name, header in declared.get("headers", {}).items():
        value = response.get(name)
        if value is None:
            continue
        schema = dict(_resolve(header)["schema"])
        if schema.get("type") == "integer":
            assert value.isdigit(), (name, value)
            validator(schema).validate(int(value))
        else:
            validator(schema).validate(value)
    if content_type == "application/problem+json":
        assert body is not None
        assert body["request_id"] == response["X-Request-ID"] or response.get("Idempotent-Replayed")
