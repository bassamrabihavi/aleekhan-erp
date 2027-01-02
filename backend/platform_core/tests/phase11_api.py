"""Shared helpers of the PHASE_11 HTTP tests (11.4; not a test module). «محیط آزمایشی — داده ساختگی»

* the contract is ``docs/api/planned/phase-11.yaml``: a separate file, not merged into ``openapi-draft.yaml``;
  :func:`validate` checks a real response against it with the validator of the main contract;
* :func:`catalogue_rows` + :func:`role_with` TEST-ONLY: the proposed permission keys (DEC-134 is OPEN, no
  migration creates them) are added to the throw-away test database with the MFA flag of the contract, and a
  synthetic role holds exactly the named ones.
"""

from __future__ import annotations

import functools
import re
import secrets
import uuid
from collections.abc import Iterable, Mapping
from typing import Any, Final
from unittest import mock

import yaml
from django.conf import settings
from django.db import connection

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.identity.models import Permission, Role, RolePermission, User

from . import openapi_contract as oc
from .phase01_api import body, code

CONTRACT: Final = oc.REPO_ROOT / "docs" / "api" / "planned" / "phase-11.yaml"
MUTATING: Final = {"post", "put", "patch", "delete"}
Operation = tuple[str, str, dict[str, Any]]


@functools.cache
def doc() -> dict[str, Any]:
    out: dict[str, Any] = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    return out


def operations() -> list[Operation]:
    return [(p, m, item[m]) for p, item in doc()["paths"].items() for m in oc.HTTP_METHODS if m in item]


def param_refs(path: str, op: dict[str, Any]) -> set[str]:
    refs = doc()["paths"][path].get("parameters", []) + op.get("parameters", [])
    return {r["$ref"].rsplit("/", 1)[-1] for r in refs}


def validate(path: str, method: str, response: Any) -> None:
    with mock.patch.object(oc, "spec", doc):
        oc.validate_response(path, method, response)


def ok(r: Any, path: str, method: str = "post", status: int = 200) -> dict[str, Any]:
    assert r.status_code == status, (method, path, r.status_code, r.content[:800])
    validate(path, method, r)
    out: dict[str, Any] = body(r)
    return out


def refused(
    r: Any, path: str, method: str, status: int, top: str, reason: str | None = None
) -> dict[str, Any]:
    assert r.status_code == status and code(r) == top, (method, path, r.status_code, r.content[:800])
    out: dict[str, Any] = body(r)
    if reason is not None:
        assert reason in [e["code"] for e in out.get("errors", [])], out
    validate(path, method, r)
    return out


# ------------------------------------------------------------------------------------------ permissions
def contract_permissions() -> dict[str, bool]:
    """Permission -> needs a fresh MFA."""
    return {
        op["x-aleekhan-permission"]: bool(op.get("x-aleekhan-mfa-step-up")) for _p, _m, op in operations()
    }


def proposed() -> set[str]:
    return {op["x-aleekhan-permission"] for _p, _m, op in operations() if "PROPOSED" in op["description"]}


def catalogue_rows() -> None:
    from platform_core.tests.conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    f2.ensure_phase02_catalogue()
    for action, mfa in contract_permissions().items():
        Permission.objects.get_or_create(
            action=action,
            defaults={
                "module": "platform",
                "description_fa": "مجوز ساختگی آزمون",
                "mfa_step_up": mfa,
                "business_approval": False,
                "maker_checker": False,
                "matrix_version": "9.9",
                "decision_id": "DEC-999",
            },
        )


def role_with(actions: Iterable[str], *also: str) -> User:
    """A new person with a role of exactly these permissions, for the whole factory, and the roles named."""
    role = Role.objects.create(
        code=f"syn_{secrets.token_hex(5)}", name_fa="نقش ساختگی آزمون", kind="BUSINESS", status="DRAFT"
    )
    for action in actions:
        RolePermission.objects.create(
            role=role, permission_id=action, grant_mode="SCOPE", max_sensitivity="S2"
        )
    Role.objects.filter(pk=role.pk).update(status="ACTIVE", matrix_version="1.0")
    who = person()
    for name in (role.code, *also):
        give_role(who, name)
    return who


# ------------------------------------------------------------------------------------------ requests
WHY: Final = {"reason": "synthetic"}
_REV: Final = {
    "scope": {"level": "FACTORY", "entity_id": None},
    "inputs": [{"key": "syn_input", "value_type": "DECIMAL", "uom": None}],
    "expression": {"op": "VARIABLE", "variable": "syn_input"},
    "result_type": "DECIMAL",
    "result_uom": None,
    "effective_from": "2099-01-01T00:00:00Z",
    "reason": "synthetic",
}
_CASES: Final = {
    "cases": [{"case_no": 1, "inputs": {"syn_input": "1"}, "expected": "1", "source_ref": "synthetic"}]
}
_LAYOUT: Final = {"fields": [], "effective_from": "2099-01-01T00:00:00Z", "reason": "synthetic"}
_BACK: Final = {"target_revision_id": str(uuid.uuid4()), "reason": "synthetic"}
_VALUES: Final = {"values": [{"field_key": "syn_field", "value": "1"}]}
# a valid body per operation; an operation without an entry takes ``{}``
BODY: Final[Mapping[str, dict[str, Any]]] = {
    "createRule": {
        "rule_key": "syn_rule_api",
        "group": "PLATFORM",
        "label_fa": "قاعده ساختگی",
        "owner_module": "platform",
        "decision_id": "DEC-999",
        "reason": "synthetic",
    },
    "draftRuleRevision": _REV,
    "updateRuleRevision": _REV,
    "addRuleGoldenCases": _CASES,
    "changeRuleGoldenCases": _CASES,
    "rollbackRule": _BACK,
    "setDynamicFieldOptions": {"allowed_values": ["الف"], "reason": "synthetic"},
    "createFormLayout": {"entity_scope": "customer", "label_fa": "فرم ساختگی", "reason": "synthetic"},
    "draftFormLayoutRevision": _LAYOUT,
    "updateFormLayoutRevision": _LAYOUT,
    "previewFormLayout": {"values": []},
    "rollbackFormLayout": _BACK,
    "updateDynamicFieldValues": _VALUES,
    "createAiConversation": {"title": "گفتگوی ساختگی"},
    "askAiQuestion": {"question": "پرسش ساختگی"},
    "createAiActionProposal": {"text": "یادداشت ساختگی"},
    "enableAiGateway": {"provider_key": "syn_provider", "text_retention_days": 90, "reason": "synthetic"},
    "proposeAiToolPermission": {
        "tool_key": "order_lookup",
        "role_code": "employee",
        "max_security_class": "S1",
        "reason": "synthetic",
    },
    "setAiBudget": {
        "period": "DAY",
        "ceiling_amount": "10",
        "currency": "XTS",
        "input_price": "1",
        "output_price": "1",
        "tariff_unit_tokens": 1000,
        "reason": "synthetic",
    },
    **{
        op["operationId"]: WHY
        for _p, _m, op in operations()
        if "ReasonRequest" in str(op.get("requestBody", ""))
    },
}
QUERY: Final[Mapping[str, dict[str, str]]] = {
    "getEffectiveFormLayout": {"entity_scope": "customer"},
    "listHealthSamples": {"from": "2030-01-01T00:00:00Z", "to": "2030-01-02T00:00:00Z"},
    "listAiRequestAudit": {"from": "2030-01-01T00:00:00Z", "to": "2030-01-02T00:00:00Z"},
    "listAiUsage": {"day_from": "2030-01-01", "day_to": "2030-01-02"},
}


def url(path: str, **ids: Any) -> str:
    """Unknown ids where none is given."""
    known = {"field_key": "syn_unknown", "queue_key": "syn_unknown", "entity_scope": "customer", **ids}
    return re.sub(r"\{([a-z_]+)\}", lambda m: str(known.get(m.group(1)) or uuid.uuid4()), path)


def call(
    c: Any, op: Operation, *, body: Any = None, key: bool = True, version: int | None = 1, **ids: Any
) -> Any:
    path, method, spec = op
    target, op_id = oc.BASE_PATH + url(path, **ids), spec["operationId"]
    if method == "get":
        return c.get(target, QUERY.get(op_id, {}))
    refs, headers = param_refs(path, spec), {}
    if key and "IdempotencyKey" in refs:
        headers["HTTP_IDEMPOTENCY_KEY"] = str(uuid.uuid4())
    if version is not None and "IfMatch" in refs:
        headers["HTTP_IF_MATCH"] = f'"{version}"'
    data = BODY.get(op_id, {}) if body is None else body
    return getattr(c, method)(target, data, content_type="application/json", **headers)
