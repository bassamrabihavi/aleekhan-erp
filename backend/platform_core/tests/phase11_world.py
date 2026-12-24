"""Synthetic PHASE_11 world for the 11.3 engine tests (not a test module; «محیط آزمایشی — داده ساختگی»).

* :func:`grant_planned`  TEST-ONLY: the planned permission keys (N11-1 is open, no migration creates them) are
  added to the throw-away test database and granted to existing roles, so the engine behind the permission can
  be tried. Who really gets them is the answer to N11-1.
* :func:`open_gates`     TEST-ONLY: DEC-111 and, per proposal ``N11-x``, its decision (invented if it has
  none) are put into the reviewed registry for one test. The production registry is not changed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import pytest
from django.conf import settings
from django.db import connection, transaction

from platform_core.authz import policy
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine import rules
from platform_core.identity.models import Permission, Role, RolePermission
from platform_core.params import fields, layouts
from platform_core.rules import gates, registry
from platform_core.rules.models import RuleDefinition, RuleRevision

RULE_DECISION = "DEC-999"  # invented; the decision the synthetic rules name
PROPOSALS = {"PHASE_06_GATE": "DEC-982"}  # invented; the others have their real number
AUTHOR, CHECKER, OWNER = "product_data_steward", "code_rule_approver", "owner_admin"
_PLAIN = (
    "platform.rule.read",
    "platform.rule.draft",
    "platform.rule.simulate",
    "platform.config.layout.read",
    "platform.config.layout.draft",
    "platform.config.layout.use",
    "platform.config.field_value.read",
    "platform.config.field_value.update",
)
_DECIDING = (
    "platform.rule.approve",
    "platform.rule.publish",
    "platform.config.layout.approve",
    "platform.config.layout.publish",
    "platform.config.field.publish",
)
_READING = ("platform.rule.read", "platform.config.layout.read")
GRANTS: Mapping[str, tuple[str, ...]] = {
    AUTHOR: _PLAIN,
    CHECKER: (*_READING, *_DECIDING),
    OWNER: (*_PLAIN, *_DECIDING),
}


def grant(role: str, *actions: str, max_sensitivity: str = "") -> None:
    """TEST-ONLY (module docstring)."""
    from platform_core.tests.conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for action in actions:
                RolePermission.objects.update_or_create(
                    role=Role.objects.get(code=role),
                    permission_id=action,
                    defaults={"grant_mode": "SCOPE", "max_sensitivity": max_sensitivity},
                )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")


def grant_planned(
    plain: tuple[str, ...] = _PLAIN,
    deciding_actions: tuple[str, ...] = _DECIDING,
    grants: Mapping[str, tuple[str, ...]] = GRANTS,
) -> None:
    for action in (*plain, *deciding_actions):
        deciding = action in deciding_actions
        Permission.objects.get_or_create(
            action=action,
            defaults={
                "module": "platform",
                "description_fa": "مجوز ساختگی آزمون",
                "mfa_step_up": deciding,
                "business_approval": deciding,
                "maker_checker": deciding,
                "matrix_version": "9.9",
                "decision_id": RULE_DECISION,
            },
        )
    for role, actions in grants.items():
        grant(role, *actions)


def world(monkeypatch: pytest.MonkeyPatch) -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    grant_planned()
    monkeypatch.setattr(policy, "OWNER_BA_ACTIONS", policy.OWNER_BA_ACTIONS | set(_DECIDING))


def open_gates(monkeypatch: pytest.MonkeyPatch, *refs: str, rule: bool = True) -> None:
    """``refs``: DEC-### or N11-x. ``rule``: also the invented decision the synthetic rules name."""
    real = {k: None if k in PROPOSALS else v for k, v in gates.PROPOSAL_DECISION.items()}
    named = {r: real[r] or PROPOSALS[r] for r in refs if not r.startswith("DEC-")}
    monkeypatch.setattr(gates, "PROPOSAL_DECISION", MappingProxyType({**real, **named}))
    decisions = {
        *(r for r in refs if r.startswith("DEC-")),
        *named.values(),
        *([RULE_DECISION] if rule else []),
    }
    monkeypatch.setattr(
        rules, "APPROVED_RULE_DECISIONS", MappingProxyType({d: "11.3 test (synthetic)" for d in decisions})
    )


ALL = ("DEC-111", "N11-1", "N11-2", "N11-3", "N11-4", "N11-12")


@dataclass(frozen=True)
class People:
    author: Who
    author2: Who
    checker: Who
    checker2: Who
    owner: Who
    stranger: Who


def people() -> People:
    return People(
        author=holder(AUTHOR),
        author2=holder(AUTHOR),
        checker=holder(CHECKER),
        checker2=holder(CHECKER),
        owner=holder(OWNER),
        stranger=holder("employee"),
    )


# ------------------------------------------------------------------------------ rules through the engine
FACTORY = {"level": "FACTORY", "entity_id": None}
PLUS = {"op": "ADD", "args": [f.var("syn_input"), f.lit("1")]}


def new_rule(who: Who, **over: Any) -> RuleDefinition:
    values = {
        "rule_key": f.key("syn_rule"),
        "group": "PLATFORM",
        "label_fa": "قاعده ساختگی",
        "owner_module": "platform",
        "decision_id": RULE_DECISION,
        "reason": "synthetic",
    }
    return registry.create_rule(who.caller, **{**values, **over})


def draft(who: Who, rule: RuleDefinition, **over: Any) -> RuleRevision:
    values: dict[str, Any] = {
        "scope": FACTORY,
        "inputs": [f.inp("syn_input")],
        "expression": PLUS,
        "result_type": "DECIMAL",
        "result_uom": None,
        "effective_from": f.later(),
        "reason": "synthetic",
    }
    return registry.draft_revision(who.caller, rule.pk, **{**values, **over})


def case(no: int = 1, inputs: Any = None, expected: str = "2") -> dict[str, Any]:
    return {
        "case_no": no,
        "inputs": {"syn_input": "1"} if inputs is None else inputs,
        "expected": expected,
        "source_ref": "synthetic",
    }


def submitted(who: Who, rule: RuleDefinition, *, cases: Any = None, **over: Any) -> RuleRevision:
    rev = draft(who, rule, **over)
    rev = registry.add_golden_cases(
        who.caller, rule.pk, rev.pk, expected_version=rev.row_version, cases=cases or [case()]
    )
    return registry.submit_revision(who.caller, rule.pk, rev.pk, expected_version=rev.row_version)


def approved(p: People, rule: RuleDefinition, **over: Any) -> RuleRevision:
    rev = submitted(p.author, rule, **over)
    return registry.approve_revision(
        p.checker.caller, rule.pk, rev.pk, expected_version=rev.row_version, reason="synthetic"
    )


def published(p: People, rule: RuleDefinition, **over: Any) -> RuleRevision:
    rev = approved(p, rule, **over)
    return registry.publish_revision(
        p.checker.caller, rule.pk, rev.pk, expected_version=rev.row_version, reason="synthetic"
    )


# ---------------------------------------------------- two people (DEC-135): checker asks, checker2 decides
def put_back(p: People, rule: RuleDefinition, target: RuleRevision, reason: str = "back") -> RuleRevision:
    rule.refresh_from_db()
    rev = registry.rollback_rule(
        p.checker.caller,
        rule.pk,
        target_revision_id=target.pk,
        expected_version=rule.row_version,
        reason=reason,
    )
    for fn in (registry.approve_revision, registry.publish_revision):
        rev = fn(p.checker2.caller, rule.pk, rev.pk, expected_version=rev.row_version, reason="agree")
    return rev


def put_layout_back(p: People, lay: Any, target: Any) -> Any:
    lay.refresh_from_db()
    rev = layouts.rollback_layout(
        p.checker.caller,
        lay.pk,
        target_revision_id=target.pk,
        expected_version=lay.row_version,
        reason="now",
    )
    for fn in (layouts.approve_revision, layouts.publish_revision):
        rev = fn(p.checker2.caller, lay.pk, rev.pk, expected_version=rev.row_version, reason="agree")
    return rev


def ask_retirement(who: Who, d: Any, reason: str = "synthetic") -> Any:
    d.refresh_from_db()
    return fields.retire_field(who.caller, d.field_key, expected_version=d.row_version, reason=reason)


def decide_retirement(fn: Any, who: Who, d: Any, r: Any) -> Any:
    return fn(who.caller, d.field_key, r.pk, expected_version=r.row_version, reason="synthetic")


def retire(p: People, d: Any) -> Any:
    done = decide_retirement(fields.approve_retirement, p.checker2, d, ask_retirement(p.checker, d))
    d.refresh_from_db()
    return done
