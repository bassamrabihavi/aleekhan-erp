"""Validate real HTTP responses against ``docs/api/openapi-draft.yaml`` (OpenAPI 3.1, JSON Schema 2020-12).

Checks per response: the status code is declared for the operation (or, for framework-level failures that
every endpoint can produce, the body is a valid ``Problem``), the content type is declared, the body validates
against the declared schema, and declared headers that are present validate against their schemas
(``X-Request-ID`` is required on every response by the conventions).
"""

from __future__ import annotations

import copy
import functools
import json
from dataclasses import dataclass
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
    # fields that a phase served ahead adds to an answer of an earlier one (REV-1402); merged with its file
    added = ahead_spec("08")["x-aleekhan-conventions"]["planned_phase08"]["fields_added_to_phase06"]
    for name, fields in added.items():
        schema = doc["components"]["schemas"][name]
        assert not set(fields) & set(schema["properties"]), name
        schema["properties"].update(fields)
        schema["required"] = [*schema["required"], *fields]
    return doc


@dataclass(frozen=True)
class WorkAhead:
    """A phase that is served before it starts: its contract is still a planned file of its own. Only path
    items with ``marker: value`` are routed, all others are planned. ``prefixes``: what it may serve."""

    file: str
    marker: str
    value: str
    prefixes: tuple[str, ...]


# The file of a phase is merged into ``openapi-draft.yaml`` when the phase starts; its line here goes then.
WORK_AHEAD: dict[str, WorkAhead] = {
    "07": WorkAhead(
        "phase-07.yaml", "x-aleekhan-served", "work-ahead", ("/production/", "/maintenance/")
    ),  # 07.4
    "08": WorkAhead("phase-08.yaml", "x-aleekhan-status", "implemented-work-ahead", ("/quality/",)),  # 08.4
}


# PHASE_09 is built ahead of its formal start: its contract is a fragment of its own until it is merged into
# the shared document. Its paths marked ``routed`` (09.4) are served; a new one would be ``planned``.
PHASE09_FRAGMENT_PATH = OPENAPI_PATH.parent / "planned" / "phase-09.yaml"


@functools.cache
def phase09_fragment() -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(PHASE09_FRAGMENT_PATH.read_text(encoding="utf-8"))
    return doc


@functools.cache
def spec_with_phase09() -> dict[str, Any]:
    """The shared contract with the fragment merged in; a clash of names fails."""
    base, part = copy.deepcopy(spec()), copy.deepcopy(phase09_fragment())
    schemas, more = base["components"]["schemas"], part["components"]["schemas"]
    assert not set(base["paths"]) & set(part["paths"]) and not set(schemas) & set(more)
    base["paths"].update(part["paths"])
    schemas.update(more)
    # properties that the phase adds to answers of the shared contract (``shipped_qty`` of an order line)
    for name, properties in part["x-aleekhan-fragment"]["extends"].items():
        assert not set(schemas[name]["properties"]) & set(properties)
        schemas[name]["properties"].update(properties)
    return base


def phase09_paths(status: str) -> set[str]:
    return {p for p, item in phase09_fragment()["paths"].items() if item[PLANNED_MARKER] == status}


@functools.cache
def ahead_spec(phase: str) -> dict[str, Any]:
    path = REPO_ROOT / "docs" / "api" / "planned" / WORK_AHEAD[phase].file
    with path.open(encoding="utf-8") as fh:
        doc: dict[str, Any] = yaml.load(fh, Loader=yaml.CSafeLoader)
    return doc


def spec07() -> dict[str, Any]:
    return ahead_spec("07")


def spec08() -> dict[str, Any]:
    return ahead_spec("08")


@functools.cache
def work_ahead_paths(phase: str | None = None) -> frozenset[str]:
    """Routed paths that are not in ``openapi-draft.yaml`` yet: of one phase, or of all."""
    if phase is None:
        return frozenset().union(*(work_ahead_paths(p) for p in WORK_AHEAD))
    way = WORK_AHEAD[phase]
    return frozenset(p for p, item in ahead_spec(phase)["paths"].items() if item.get(way.marker) == way.value)


def _document_of(path: str) -> dict[str, Any]:
    """The contract that describes ``path``: the shared one, or the file of the phase that serves it ahead."""
    if path not in spec()["paths"]:
        for phase in WORK_AHEAD:
            if path in work_ahead_paths(phase):
                return ahead_spec(phase)
    return spec()


def _resolve(node: dict[str, Any], doc: dict[str, Any] | None = None) -> dict[str, Any]:
    while "$ref" in node:
        ref = node["$ref"]
        assert ref.startswith("#/"), ref
        target: Any = doc or spec()
        for part in ref[2:].split("/"):
            target = target[part]
        node = target
    return node


def validator(schema: dict[str, Any], doc: dict[str, Any] | None = None) -> OAS31Validator:
    # format checking on (uuid, date-time, uri): a malformed X-Request-ID or timestamp fails the contract
    components = (doc or spec())["components"]
    return OAS31Validator({**schema, "components": components}, format_checker=oas31_format_checker)


# 0.5.0-draft (01.1): path items marked ``x-aleekhan-status: planned`` are contract drafts for a later step
# and are NOT served yet. Route parity uses ``implemented_paths()``; ``test_api_contract_planned``
# pins the rules.
PLANNED_MARKER = "x-aleekhan-status"
PLANNED_VALUE = "planned"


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
    op: dict[str, Any] = _document_of(path)["paths"][path][method.lower()]
    return op


def validate_response(path: str, method: str, response: Any, doc: dict[str, Any] | None = None) -> None:
    """``response`` is a Django test-client response for ``BASE_PATH + path``; ``doc``: this contract and no
    other, otherwise the one that describes the path (PHASE_09: :func:`spec_with_phase09`)."""
    doc = doc or _document_of(path)
    op = doc["paths"][path][method.lower()]
    status = str(response.status_code)
    if response.status_code == 204:  # 01.4: no content (logout, password change)
        assert status in op["responses"], f"{method} {path}: undeclared 204"
        assert "content" not in _resolve(op["responses"][status], doc)
        assert not response.content
        validator({"type": "string", "format": "uuid"}, doc).validate(response.get("X-Request-ID"))
        return
    content_type = response["Content-Type"].split(";")[0].strip()
    is_json = "json" in response.get("Content-Type", "")
    body = json.loads(response.content.decode("utf-8")) if response.content and is_json else None

    # conventions: every response carries a UUID X-Request-ID
    validator({"type": "string", "format": "uuid"}, doc).validate(response.get("X-Request-ID"))
    assert response.get("X-Request-ID"), "X-Request-ID missing"

    declared = op["responses"].get(status)
    if declared is None:
        assert response.status_code in GENERIC_PROBLEM_STATUSES, f"{method} {path}: undeclared {status}"
        assert content_type == "application/problem+json", content_type
        validator({"$ref": "#/components/schemas/Problem"}, doc).validate(body)
        return
    declared = _resolve(declared, doc)
    content = declared.get("content", {})
    assert content_type in content, f"{method} {path} {status}: {content_type} not in {list(content)}"
    if content_type == "application/octet-stream":  # 01.4 download: bytes, not JSON
        return
    validator(content[content_type]["schema"], doc).validate(body)
    for name, header in declared.get("headers", {}).items():
        value = response.get(name)
        if value is None:
            continue
        schema = dict(_resolve(header, doc)["schema"])
        if schema.get("type") == "integer":
            assert value.isdigit(), (name, value)
            validator(schema, doc).validate(int(value))
        else:
            validator(schema, doc).validate(value)
    if content_type == "application/problem+json":
        assert body is not None
        assert body["request_id"] == response["X-Request-ID"] or response.get("Idempotent-Replayed")
