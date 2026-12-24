"""PHASE_11 / 11.2 schema contract: tables, names, the empty seed, and every database guard of migration 1102
(revisions, expressions, golden cases, layouts, dynamic fields, AI gateway/trace/budget, monitoring, retry).

Preparatory: PHASE_11 is not formally started. Synthetic data only (``phase11_factories``). Guards are tested
with raw ORM writes, without an engine; audit, outbox, permissions and MFA belong to 11.3 / 11.4.
Ids: P11-INV-xx and D-numbers of docs/discovery/PHASE_11_DISCOVERY.md.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.db import IntegrityError, InternalError, connection, transaction
from django.db.models import F
from django.db.models.functions import Now

from platform_core.ai import models as ai
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import assignment, user
from platform_core.identity.models import Permission, Role
from platform_core.jobs.models import JobRun, JobState
from platform_core.ops.models import HealthSample, RunnerHeartbeat
from platform_core.params.layout_models import (
    FORM_ENTITY_SCOPES,
    DynamicFieldValue,
    DynamicFieldValueSet,
    FormLayoutRevision,
)
from platform_core.rules.models import RuleRevision, RuleSimulation

pytestmark = pytest.mark.django_db
GUARDS = import_module("platform_core.migrations.1102_phase11_db_guards")
SEED = import_module("platform_core.migrations.1103_phase11_seed_rollback_guard")
TWO = import_module("platform_core.migrations.1104_phase11_two_people")
TABLES = [*GUARDS.PHASE11_TABLES, TWO.TABLE]
AI_TABLES = [t for t in TABLES if t.startswith("platform_ai_")]
CONTRACT = yaml.safe_load(
    (Path(__file__).resolve().parents[3] / "docs/api/planned/phase-11.yaml").read_text(encoding="utf-8")
)
SCHEMAS = CONTRACT["components"]["schemas"]


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()


@contextmanager
def refused(rule: str) -> Iterator[None]:
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
    assert rule in str(exc.value), str(exc.value)


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _update(obj: Any, **values: Any) -> None:
    type(obj).objects.filter(pk=obj.pk).update(**values)


def _delete(obj: Any) -> None:
    """Plain SQL, so the database guard answers and not Django's PROTECT collector."""
    with connection.cursor() as cur:
        cur.execute(f"DELETE FROM {obj._meta.db_table} WHERE id = %s", [obj.pk])  # noqa: S608


# ================================================================================ structure
def test_tables_exist_and_the_rollback_guard_covers_them() -> None:
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert set(TABLES) <= tables and len(TABLES) == len(set(TABLES)) == 21
    assert {*SEED.DATA_TABLES, TWO.TABLE, "platform_ai_gateway", "platform_runner_heartbeat"} == set(TABLES)


def test_names_follow_the_convention() -> None:
    altered = [*TABLES, "platform_dynamic_field_definition", "platform_job_run"]
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    bad = [
        n
        for n, k in _rows(
            "SELECT c.conname, c.contype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "WHERE t.relname = ANY(%s)",
            [altered],
        )
        if not (n.endswith("_pkey") if k == "p" else n.startswith(prefix[k]))
    ]
    bad += [
        n
        for (n,) in _rows(
            "SELECT ic.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) AND NOT EXISTS "
            "(SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
            [altered],
        )
        if not n.startswith(("ix_", "uq_"))
    ]
    bad += [
        n
        for (n,) in _rows(
            "SELECT tgname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [altered],
        )
        if not n.startswith("trg_")
    ]
    assert bad == []


def test_every_foreign_key_leads_an_index_and_never_cascades() -> None:
    altered = [*TABLES, "platform_dynamic_field_definition", "platform_job_run"]
    assert (
        _rows(
            "SELECT c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND (c.confdeltype <> 'a' OR NOT EXISTS "
            "(SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1]))",
            [altered],
        )
        == []
    )


def test_every_table_is_append_only_or_protected_from_delete() -> None:
    guarded = {
        r[0]
        for r in _rows(
            "SELECT c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE g.tgname ~ '_(no_delete|append_only|keep)$' AND c.relname = ANY(%s)",
            [TABLES],
        )
    }
    assert set(TABLES) - guarded == {"platform_runner_heartbeat"}  # operational state, no evidence


def test_enumerations_equal_the_planned_contract() -> None:
    from platform_core.ops.models import SubsystemState
    from platform_core.rules import models as rules
    from platform_core.rules.common import ConfigRevisionStatus

    pairs = {
        "RuleGroup": rules.RuleGroup,
        "RuleRevisionStatus": ConfigRevisionStatus,
        "LayoutStatus": ConfigRevisionStatus,
        "RuleValueType": rules.RuleValueType,
        "SubsystemState": SubsystemState,
        "AiToolKey": ai.AiTool,
        "AiRequestState": ai.AiRequestState,
        "AiRefusalReason": ai.AiRefusalReason,
    }
    for name, choices in pairs.items():
        assert SCHEMAS[name]["enum"] == list(choices.values), name
    assert SCHEMAS["RuleScope"]["properties"]["level"]["enum"] == list(rules.RuleScopeLevel.values)
    assert SCHEMAS["AiToolCall"]["properties"]["outcome"]["enum"] == list(ai.ToolOutcome.values)
    assert SCHEMAS["AiGatewayStatus"]["properties"]["provider_kind"]["enum"] == list(ai.ProviderKind.values)
    allowed = CONTRACT["x-aleekhan-conventions"]["ai_outbound_allow_list"]["tools"]
    assert {str(t) for t in ai.APPROVED_TOOLS} == set(allowed)


def test_only_the_gateway_is_seeded_and_it_is_off() -> None:
    assert _rows(
        "SELECT id, state, provider_kind, provider_key, text_retention_days FROM platform_ai_gateway"
    ) == [(1, "OFF", "NONE", None, None)]
    for table in SEED.DATA_TABLES:
        assert _rows(f"SELECT count(*) FROM {table}") == [(0,)], table  # noqa: S608
    # no right is granted while N11-1 is open
    assert not Permission.objects.filter(action__startswith="ai.").exists()
    assert not Permission.objects.filter(action__startswith="platform.rule.").exists()
    assert not Permission.objects.filter(action__startswith="platform.config.layout.").exists()
    assert not Role.objects.filter(code__in=["rule_editor", "ai_user"]).exists()


# ================================================================================ rules
@pytest.mark.parametrize(
    ("values", "rule"),
    [
        ({"rule_key": "Bad Key"}, "ck_rule_definition_key"),
        ({"decision_id": ""}, "ck_rule_definition_decision"),
        ({"group": "OTHER"}, "ck_rule_definition_group"),
        ({"owner_module": "X"}, "ck_rule_definition_module"),
    ],
)
def test_rule_definition_checks(values: dict[str, Any], rule: str) -> None:
    with refused(rule):
        f.rule(**values)


def test_rule_definition_identity_never_changes() -> None:
    r = f.rule()
    for values in ({"rule_key": "syn_other"}, {"decision_id": "DEC-001"}, {"owner_module": "other"}):
        with refused("immutable_column"):
            _update(r, **values)
    with refused("append-only"):
        _delete(r)
    with refused("uq_rule_definition_key"):
        f.rule(rule_key=r.rule_key)


GOOD = [
    f.lit("00012345678901"),  # digits stay text
    {"op": "IF", "args": [{"op": "GT", "args": [f.var("syn_input"), f.lit("1")]}, f.lit("a"), f.lit("b")]},
    {"op": "ROUND", "literal": None, "variable": None, "uom": None, "args": [f.var("syn_input")]},
]
BAD: list[tuple[Any, str]] = [
    ([], "ck_rule_revision_expr"),
    ("SELECT 1", "ck_rule_revision_expr"),
    ({"op": "SQL", "args": []}, "unknown operator"),
    ({"op": "LITERAL", "literal": "1", "sql": "DROP TABLE x"}, "unknown key"),
    ({"op": "LITERAL", "literal": 1.5}, "a literal is a text"),
    ({"op": "ADD", "args": [f.lit("1")]}, "ADD takes 2 to 16"),
    ({"op": "ADD", "literal": "1", "args": [f.lit("1"), f.lit("2")]}, "does not fit the operator"),
    ({"op": "VARIABLE", "variable": "x; DROP TABLE y"}, "a variable is a system key"),
    ({"op": "NOT", "args": ["os.system('x')"]}, "a node is not an object"),
    ({"op": "NOT", "args": f.lit("1")}, "args is not an array"),
    ({"args": []}, "op is missing"),
]


@pytest.mark.parametrize("expression", GOOD)
def test_well_formed_expression_trees_are_stored(expression: dict[str, Any]) -> None:
    assert f.rule_draft(expression=expression).expression == expression


@pytest.mark.parametrize(("expression", "rule"), BAD)
def test_only_a_closed_expression_tree_can_be_stored(expression: Any, rule: str) -> None:
    with refused(rule):
        f.rule_draft(expression=expression)


def test_expression_depth_is_limited_also_on_update() -> None:
    deep: dict[str, Any] = f.lit("true")
    for _ in range(31):
        deep = {"op": "NOT", "args": [deep]}
    rev = f.rule_draft(expression=deep)
    with refused("more than 32 levels"):
        _update(rev, expression={"op": "NOT", "args": [deep]}, updated_by=user())


@pytest.mark.parametrize(
    "inputs",
    [
        [{"key": "syn_a", "value_type": "FLOAT", "uom": None}],
        [f.inp("syn_a"), f.inp("syn_a")],
        [{**f.inp("syn_a"), "sql": "x"}],
        ["syn_a"],
        {"syn_a": "DECIMAL"},
    ],
)
def test_inputs_are_typed_and_distinct(inputs: Any) -> None:
    with refused("ck_rule_revision_inputs"):
        f.rule_draft(inputs=inputs)


def test_scope_names_exactly_one_target() -> None:
    _t, _c, prod, sty, _r = f2.styled()
    assert f.rule_draft(scope_level="STYLE", scope_style=sty).scope_style_id == sty.pk
    for values in (
        {"scope_level": "STYLE"},
        {"scope_level": "FACTORY", "scope_product": prod},
        {"scope_level": "PRODUCT", "scope_product": prod, "scope_style": sty},
    ):
        with refused("ck_rule_revision_scope"):
            f.rule_draft(**values)


def test_rule_submission_needs_golden_cases_and_declared_variables() -> None:
    rev = f.rule_draft()
    with refused("ck_rule_revision_golden_required"):
        f.submit(rev)
    f.golden(rev)
    with refused("ck_rule_revision_golden_checked"):
        _update(rev, status="IN_REVIEW", submitted_by=rev.created_by, submitted_at=Now())
    f.submit(rev)
    other = f.rule_draft(expression=f.var("syn_unknown"))
    f.golden(other)
    with refused("ck_rule_revision_variables"):
        f.submit(other)


def test_golden_cases_are_frozen_after_the_draft() -> None:
    rev = f.rule_draft()
    case = f.golden(rev)
    with refused("ck_rule_golden_case_inputs"):
        _update(case, inputs={"syn_input": 1}, updated_by=user())
    _update(case, expected="3", updated_by=user())
    f.submit(rev)
    for change in (
        lambda: _update(case, expected="4"),
        lambda: f.golden(rev, 2),
        lambda: _delete(case),
    ):
        with refused("open_only"):
            change()


@pytest.fixture(params=["rule", "layout"])
def draft(request: pytest.FixtureRequest) -> Any:
    if request.param == "rule":
        rev: Any = f.rule_draft()
        f.golden(rev)
        return rev
    return f.layout_draft()


def _content(rev: Any) -> dict[str, Any]:
    if isinstance(rev, RuleRevision):
        return {"expression": f.lit("9")}
    return {"fields": [f.entry("another_builtin")]}


def test_a_revision_starts_as_draft_and_follows_the_lifecycle(draft: Any) -> None:
    make = f.rule_draft if isinstance(draft, RuleRevision) else f.layout_draft
    with refused("starts_as_draft"):
        make(status="IN_REVIEW", submitted_by=user(), submitted_at=Now())
    for state in ("APPROVED", "PUBLISHED", "SUPERSEDED", "REJECTED"):
        with refused("lifecycle"):
            _update(draft, status=state)


def test_author_editor_and_submitter_cannot_decide(draft: Any) -> None:
    editor, submitter = user(), user()
    with refused("_editor"):
        _update(draft, **_content(draft))
    _update(draft, updated_by=editor, **_content(draft))
    # a later editor does not hide the earlier one
    _update(draft, updated_by=user(), reason="synthetic change")
    f.submit(draft, submitter)
    assert {str(draft.created_by_id), str(editor.pk), str(submitter.pk)} <= set(draft.author_ids)
    for who in (draft.created_by, editor, submitter):
        for state in ("APPROVED", "REJECTED"):
            with refused("decided_by_other"):
                _update(draft, status=state, decided_by=who, decided_at=Now())
    f.approve(draft)
    assert draft.status == "APPROVED"


def test_the_author_list_cannot_be_forged(draft: Any) -> None:
    _update(draft, author_ids=[])
    draft.refresh_from_db()
    assert draft.author_ids == [str(draft.created_by_id)]


def test_no_author_approves_or_publishes_a_rule_not_even_the_owner() -> None:
    """DEC-111 (= N11-3): a second person or the owner, never the author of the rule."""
    owner, editor, submitter, tester = user(), user(), user(), user()
    assignment(owner, "owner_admin", None)
    rev = f.rule_draft(author=owner)
    _update(rev, updated_by=editor, **_content(rev))
    f.golden(rev, author=tester)
    f.submit(rev, submitter)
    authors = (owner, editor, submitter, tester)
    assert set(rev.author_ids) == {str(u.pk) for u in authors}
    for who in authors:
        with refused("ck_platform_rule_revision_decided_by_other"):
            f.approve(rev, who)
        rev.refresh_from_db()
    second = user()
    f.approve(rev, second)
    for who in authors:
        with refused("ck_platform_rule_revision_published_by_other"):
            f.publish(rev, who)
        rev.refresh_from_db()
    f.publish(rev, second)  # the approver may publish
    assert rev.status == "PUBLISHED"


def test_the_owner_approves_and_publishes_a_rule_of_somebody_else() -> None:
    owner = user()
    assignment(owner, "owner_admin", None)
    rev = f.rule_draft()
    f.golden(rev)
    f.submit(rev)
    f.approve(rev, owner)
    f.publish(rev, owner)
    assert (rev.status, rev.decided_by, rev.published_by) == ("PUBLISHED", owner, owner)


def test_an_author_cannot_put_his_own_rule_back_alone() -> None:
    first = f.published_rule()
    author, other = first.created_by, user()
    f.published_rule(first.rule)
    RuleRevision.objects.filter(rule=first.rule, status="PUBLISHED").update(
        status="SUPERSEDED", superseded_at=Now()
    )
    first.refresh_from_db()
    alone = {"status": "PUBLISHED", "published_by": user(), "published_at": Now()}
    with refused("restored_needs_review"):  # DEC-135: nobody alone, whoever he is
        RuleRevision.objects.create(**{**f.rollback_values(first, other), **alone})
    back = RuleRevision.objects.create(**f.rollback_values(first, author))
    back.refresh_from_db()
    with refused("decided_by_other"):
        f.approve(back, author)
    back.refresh_from_db()
    f.approve(back)
    with refused("published_by_other"):
        f.publish(back, author)
    back.refresh_from_db()
    f.publish(back, other)
    _update(back, status="SUPERSEDED", superseded_at=Now())
    back.refresh_from_db()
    again = RuleRevision.objects.create(**f.rollback_values(back, other))
    again.refresh_from_db()
    assert set(again.author_ids) == {str(author.pk), str(other.pk)}  # the first author stays one in the copy
    with refused("decided_by_other"):
        f.approve(again, author)


def test_published_and_superseded_revisions_are_immutable(draft: Any) -> None:
    f.submit(draft)
    for change in (_content(draft), {"effective_from": f.later(9)}, {"reason": "other"}):
        with refused("frozen"):
            _update(draft, updated_by=user(), **change)
    f.approve(draft)
    f.publish(draft)
    assert draft.published_at is not None
    for change in (_content(draft), {"effective_from": f.later(9)}, {"golden_checked_at": None}):
        if "golden_checked_at" in change and not isinstance(draft, RuleRevision):
            continue
        with refused("frozen"):
            _update(draft, **change)
    for change in ({"published_by": user()}, {"decided_by": user()}):
        with refused("set_once"):
            _update(draft, **change)
    with refused("lifecycle"):
        _update(draft, status="DRAFT")
    with refused("append-only"):
        _delete(draft)
    _update(draft, status="SUPERSEDED", superseded_at=Now())
    with refused("terminal_immutable"):
        _update(draft, status="PUBLISHED", superseded_at=None)


def test_a_publication_is_never_backdated(draft: Any) -> None:
    _update(draft, effective_from=f.later(-1), updated_by=user())
    f.submit(draft)
    f.approve(draft)
    with refused("not_backdated"):
        f.publish(draft)
    # published_at is the server time of the statement, a caller cannot move it back
    with refused("not_backdated"):
        _update(draft, status="PUBLISHED", published_by=user(), published_at=f.later(-5))


def test_one_published_revision_per_rule_and_scope() -> None:
    r = f.rule()
    f.published_rule(r)
    rev = f.rule_draft(r)
    f.golden(rev)
    f.submit(rev)
    f.approve(rev)
    with refused("uq_rule_revision_one_published"):
        _update(rev, status="PUBLISHED", published_by=user(), published_at=Now())
    _t, _c, prod, _s, _r = f2.styled()
    assert f.published_rule(r, scope_level="PRODUCT", scope_product=prod).status == "PUBLISHED"
    assert RuleRevision.objects.filter(rule=r, status="PUBLISHED").count() == 2


@pytest.mark.parametrize("make", [f.published_rule, f.published_layout])
def test_rollback_is_a_new_revision_with_the_same_content(make: Any) -> None:
    first = make()
    second = make(first.rule if isinstance(first, RuleRevision) else first.layout)
    first.refresh_from_db()
    assert (first.status, second.status) == ("SUPERSEDED", "PUBLISHED")
    model, by = type(first), user()
    values = f.rollback_values(first, by)
    field = "expression" if model is RuleRevision else "fields"
    model.objects.filter(pk=second.pk).update(status="SUPERSEDED", superseded_at=Now())
    with refused("restores_same_content"):
        model.objects.create(**{**values, **_content(first)})
    if model is RuleRevision:
        with refused("restores_released"):  # a released revision, but of another rule
            model.objects.create(**{**values, "restored_from": make()})
    third = model.objects.create(**values)
    f.approve(third)
    f.publish(third)
    assert third.status == "PUBLISHED" and getattr(third, field) == getattr(first, field)
    second.refresh_from_db()
    assert second.status == "SUPERSEDED"  # history stays; results of the second keep pointing at it


def test_a_rollback_passes_through_a_second_person() -> None:
    """DEC-135 (PROVISIONAL): the restored revision starts IN_REVIEW and is decided by somebody else."""
    first, by = f.published_rule(), user()
    values = {**f.rollback_values(first, by), "effective_from": f.later()}
    rev = RuleRevision.objects.create(**values)
    with refused("decided_by_other"):
        f.approve(rev, by)
    f.approve(rev)
    f.publish(rev)
    assert rev.status == "PUBLISHED"


def test_a_draft_or_rejected_revision_cannot_be_restored() -> None:
    draft_rev = f.rule_draft()
    with refused("restores_released"):
        RuleRevision.objects.create(**f.rollback_values(draft_rev, user()))


def test_rule_dependency_cycles_are_refused() -> None:
    a, b, c = f.rule(), f.rule(), f.rule()
    own = f.rule_draft(a, depends_on=a.rule_key)
    f.golden(own)
    with refused("ck_rule_revision_no_cycle"):
        f.submit(own)
    f.published_rule(a, depends_on=b.rule_key)
    f.published_rule(b, depends_on=c.rule_key)
    closing = f.rule_draft(c, depends_on=a.rule_key)
    f.golden(closing)
    with refused("ck_rule_revision_no_cycle"):
        f.submit(closing)
    f.published_rule(c, depends_on="syn_plain")  # a chain without a cycle is fine


def test_a_replaced_rule_counts_until_its_successor_starts() -> None:
    a, b = f.rule(), f.rule()
    f.published_rule(a, depends_on=b.rule_key)
    f.published_rule(
        a, depends_on="syn_plain", effective_from=f.later(48)
    )  # starts later: the first still applies
    rev = f.rule_draft(b, depends_on=a.rule_key)
    f.golden(rev)
    with refused("ck_rule_revision_no_cycle"):
        f.submit(rev)


def test_simulation_pins_the_revision_version_and_its_result_is_final() -> None:
    rev = f.rule_draft()
    _update(rev, reason="synthetic change", updated_by=user())
    sim = RuleSimulation.objects.create(revision=rev, started_by=user())
    sim.refresh_from_db()
    assert sim.revision_version == 2
    ok = {
        "domain": "ORDERS",
        "availability": "COMPUTED",
        "affected_count": 3,
        "as_of": "2030-01-01T00:00:00Z",
    }
    none = {"domain": "WAREHOUSE", "availability": "NOT_AVAILABLE", "unavailable_reason": "NO_ADAPTER"}
    _update(sim, state="RUNNING")
    done = {"state": "SUCCEEDED", "golden_passed": True, "finished_at": Now()}
    for bad in (
        [{**none, "affected_count": 5}],
        [{**ok, "affected_count": None}],
        [{**ok, "domain": "X"}],
        ["x"],
    ):
        with refused("ck_rule_simulation_impacts"):
            _update(sim, impacts=bad, **done)
    with refused("ck_rule_simulation_result"):
        _update(sim, impacts=[ok])
    _update(sim, impacts=[ok, none], **done)
    with refused("terminal_immutable"):
        _update(sim, impacts=[none])


# ================================================================================ dynamic fields
def test_dynamic_field_publication_needs_a_second_person() -> None:
    author, editor = user(), user()
    fld = f.dynamic_field(published=False, author=author)
    _update(fld, label_fa="برچسب دوم", updated_by=editor)
    _update(fld, label_fa="برچسب سوم", updated_by=user())
    for who in (author, editor):
        with refused("ck_dynamic_field_published_by_other"):
            _update(fld, status="PUBLISHED", published_by=who, published_at=Now())
    with refused("ck_dynamic_field_publish_only"):
        _update(fld, status="PUBLISHED", published_by=user(), published_at=Now(), label_fa="دیگر")
    _update(fld, status="PUBLISHED", published_by=user(), published_at=Now())


def test_dynamic_field_key_is_immutable_and_a_published_field_is_frozen() -> None:
    fld = f.dynamic_field(published=False)
    with refused("immutable_column"):
        _update(fld, field_key="syn_other")
    fld = f.dynamic_field(datatype="ENUM", allowed_values=["a", "b"])
    for change in (
        {"datatype": "STRING"},
        {"label_fa": "x"},
        {"allowed_values": ["a"]},
        {"security_class": "S0"},
    ):
        with refused("frozen"):
            _update(fld, **change)
    with refused("lifecycle"):
        _update(fld, status="DRAFT", published_by=None, published_at=None)
    f.retire(fld)
    with refused("terminal_immutable"):
        _update(fld, status="PUBLISHED", retired_by=None, retired_at=None)


@pytest.mark.parametrize(
    ("values", "rule"),
    [
        ({"datatype": "ENUM"}, "ck_dynamic_field_enum_values"),
        ({"datatype": "REFERENCE"}, "ck_dynamic_field_reference_scope"),
        ({"datatype": "STRING", "allowed_values": ["a"]}, "ck_dynamic_field_enum_values"),
        ({"datatype": "ENUM", "allowed_values": []}, "ck_dynamic_field_enum_list"),
        ({"datatype": "ENUM", "allowed_values": ["a", "a"]}, "ck_dynamic_field_enum_list"),
        ({"datatype": "REFERENCE", "reference_scope": "lot"}, "ck_dynamic_field_reference_ready"),
        ({"entity_scope": "warehouse_lot"}, "ck_dynamic_field_scope_ready"),
    ],
)
def test_a_field_is_published_only_when_it_can_be_validated(values: dict[str, Any], rule: str) -> None:
    with refused(rule):
        f.dynamic_field(**values)


def test_entity_scopes_match_the_database_function() -> None:
    assert (
        _rows(
            "SELECT s FROM unnest(%s::text[]) s WHERE phase11_entity_table(s) IS NULL",
            [list(FORM_ENTITY_SCOPES)],
        )
        == []
    )
    for scope in FORM_ENTITY_SCOPES:
        with refused("ck_dynamic_field_value_set_entity"):
            DynamicFieldValueSet.objects.create(entity_scope=scope, entity_id=uuid.uuid4())


@pytest.mark.parametrize(
    ("over", "good", "bad"),
    [
        ({"datatype": "INTEGER"}, "-12", "012"),
        ({"datatype": "DECIMAL"}, "0.250", "1,5"),
        ({"datatype": "BOOLEAN"}, "true", "yes"),
        ({"datatype": "DATE"}, "2030-02-28", "2030-02-30"),
        ({"datatype": "STRING"}, "00012345678901", "  "),
        ({"datatype": "ENUM", "allowed_values": ["a", "b"]}, "b", "c"),
        ({"datatype": "REFERENCE", "reference_scope": "customer"}, None, str(uuid.uuid4())),
    ],
)
def test_values_are_canonical_text_of_the_datatype(over: dict[str, Any], good: str | None, bad: str) -> None:
    cust = f2.customer()
    vs = DynamicFieldValueSet.objects.create(entity_scope="customer", entity_id=cust.pk)
    fld = f.dynamic_field(**over)
    with refused("ck_dynamic_field_value_type"):
        DynamicFieldValue.objects.create(value_set=vs, field=fld, value=bad)
    DynamicFieldValue.objects.create(value_set=vs, field=fld, value=good or str(cust.pk))
    with refused("uq_dynamic_field_value_field"):
        DynamicFieldValue.objects.create(value_set=vs, field=fld, value=None)


def test_values_survive_the_retirement_and_move_the_set_version() -> None:
    vs = DynamicFieldValueSet.objects.create(entity_scope="customer", entity_id=f2.customer().pk)
    fld, other = f.dynamic_field(), f.dynamic_field(entity_scope="order")
    with refused("ck_dynamic_field_value_published"):
        DynamicFieldValue.objects.create(value_set=vs, field=f.dynamic_field(published=False), value="x")
    with refused("ck_dynamic_field_value_published"):
        DynamicFieldValue.objects.create(value_set=vs, field=other, value="x")
    val = DynamicFieldValue.objects.create(value_set=vs, field=fld, value="x")
    _update(val, value=None, updated_by=user())
    vs.refresh_from_db()
    assert vs.row_version == 3
    _update(val, value="kept", updated_by=user())
    f.retire(fld)
    with refused("ck_dynamic_field_value_published"):
        _update(val, value="y")
    with refused("append-only"):
        _delete(val)
    val.refresh_from_db()
    assert val.value == "kept"


# ================================================================================ form layout
@pytest.mark.parametrize(
    "fields",
    [
        {"a": 1},
        ["builtin_name"],
        [f.entry("builtin_name"), f.entry("builtin_name", 2)],
        [f.entry("builtin_name", 0)],
        [f.entry("builtin_name", access="ADMIN")],
        [f.entry("builtin_name", required="yes")],
        [{**f.entry("builtin_name"), "script": "x"}],
        [f.entry("builtin_name", required_if={"op": "EVAL"})],
    ],
)
def test_layout_fields_have_a_closed_shape(fields: Any) -> None:
    with refused("ck_form_layout_revision_fields"):
        f.layout_draft(fields=fields)


def test_layout_problems_are_allowed_in_a_draft_but_not_in_review() -> None:
    fld = f.dynamic_field(published=False)
    condition = {"op": "EQ", "args": [f.var("syn_elsewhere"), f.lit("x")]}
    cases = {
        "ck_form_layout_revision_hidden_required": [f.entry("builtin_name", access="HIDDEN", required=True)],
        "ck_form_layout_revision_condition": [f.entry("builtin_name", required_if=condition)],
        "ck_form_layout_revision_field_published": [f.entry(fld.field_key)],
    }
    for rule, fields in cases.items():
        rev = f.layout_draft(fields=fields)
        with refused(rule):
            f.submit(rev)
    rev = f.layout_draft(f.layout("warehouse_lot"))
    with refused("ck_form_layout_revision_scope_ready"):
        f.submit(rev)


def test_a_field_is_retired_by_two_people_only() -> None:
    """DEC-135 (PROVISIONAL), held by 1104 whatever the application does."""
    author, asker, other = user(), user(), user()
    fld = f.dynamic_field(author=author)
    gone = {"status": "RETIRED", "retired_at": Now()}
    with refused("ck_dynamic_field_retired_by_decision"):
        _update(fld, retired_by=other, **gone)
    r = f.retirement(fld, asker)
    with refused("uq_dynamic_field_retirement_one_pending"):
        f.retirement(fld, other)
    with refused("ck_dynamic_field_retired_by_decision"):  # a waiting request is no decision
        _update(fld, retired_by=other, **gone)
    for who in (asker, author):
        for status in ("APPROVED", "REJECTED"):
            with refused("ck_dynamic_field_retirement_decided_by_other"):
                f.close_retirement(r, status, who)
            r.refresh_from_db()
    with refused("ck_dynamic_field_retirement_withdrawn_by_asker"):
        f.close_retirement(r, "WITHDRAWN", other)
    r.refresh_from_db()
    with refused("immutable"):
        _update(r, created_by=other)
    f.close_retirement(r, "APPROVED", other)
    with refused("ck_dynamic_field_retired_by_decision"):  # only by the person who approved
        _update(fld, retired_by=asker, **gone)
    _update(fld, retired_by=other, **gone)
    with refused("terminal"):
        _update(r, status="PENDING", decided_by=None, decided_at=None, decision_reason=None)
    with refused("append-only"):
        _delete(r)
    with refused("ck_dynamic_field_retirement_published"):
        f.retirement(fld, asker)


def test_an_approved_request_retires_its_field_in_the_same_transaction() -> None:
    """REV-1202: held at commit by a deferred check of 1104."""
    fld, by = f.dynamic_field(), user()
    with refused("ck_dynamic_field_retirement_carried_out"):
        f.close_retirement(f.retirement(fld), "APPROVED", by)
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # what the commit does
    f.retire(fld)
    f.close_retirement(f.retirement(f.dynamic_field()), "REJECTED", by)  # nothing to carry out
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_a_restored_layout_is_not_published_by_who_put_it_back() -> None:
    first, by = f.published_layout(), user()
    f.published_layout(first.layout)
    FormLayoutRevision.objects.filter(layout=first.layout, status="PUBLISHED").update(
        status="SUPERSEDED", superseded_at=Now()
    )
    first.refresh_from_db()
    alone = {"status": "PUBLISHED", "published_by": user(), "published_at": Now()}
    with refused("restored_needs_review"):
        FormLayoutRevision.objects.create(**{**f.rollback_values(first, by), **alone})
    back = FormLayoutRevision.objects.create(**f.rollback_values(first, by))
    back.refresh_from_db()
    assert {str(by.pk), str(first.created_by_id)} <= set(back.author_ids)
    for who in (by, first.created_by):
        with refused("decided_by_other"):
            f.approve(back, who)
        back.refresh_from_db()
    f.approve(back)
    for who in (by, first.created_by):
        with refused("published_by_other"):
            f.publish(back, who)
        back.refresh_from_db()
    f.publish(back)
    assert back.status == "PUBLISHED"


def test_a_field_retired_during_the_review_stops_the_publication() -> None:
    fld = f.dynamic_field()
    rev = f.layout_draft(fields=[f.entry(fld.field_key)])
    f.submit(rev)
    f.approve(rev)
    f.retire(fld)
    with refused("ck_form_layout_revision_field_published"):
        f.publish(rev)


def test_a_new_mandatory_field_never_invalidates_an_old_record() -> None:
    """P11-INV-11: the old record stays valid and editable without the value."""
    old, fld = f2.customer(), f.dynamic_field()
    rev = f.published_layout(fields=[f.entry(fld.field_key, required=True)])
    assert rev.published_at is not None
    assert rev.effective_from > rev.published_at > old.created_at
    before = old.row_version
    type(old).objects.filter(pk=old.pk).update(updated_by=user())
    old.refresh_from_db()
    assert old.row_version == before + 1
    assert not DynamicFieldValueSet.objects.filter(entity_id=old.pk).exists()
    # no guard outside PHASE_11 reads a layout or a value
    readers = _rows(
        "SELECT c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
        "JOIN pg_proc p ON p.oid = g.tgfoid WHERE NOT g.tgisinternal "
        "AND p.prosrc ~ 'platform_(form_layout|dynamic_field)' AND c.relname <> ALL(%s)",
        [[*TABLES, "platform_dynamic_field_definition"]],
    )
    assert readers == []


# ================================================================================ AI gateway
def test_the_gateway_cannot_be_on_without_every_approved_piece() -> None:
    with refused("ck_ai_gateway_on_budget"):
        ai.AiGateway.objects.filter(pk=1).update(state="ON")
    f.budget()
    for missing in (
        {"provider_key": None, "provider_kind": "NONE"},
        {"provider_decision_id": None},
        {"retention_decision_id": None},
        {"text_retention_days": None},
        {"enabled_by": None, "enabled_at": None},
    ):
        with refused("ck_ai_gateway_on_configured"):
            f.gateway_on(**missing)
    with refused("ck_ai_gateway_decision_fmt"):
        f.gateway_on(provider_decision_id="N11-9")
    assert f.gateway_on().state == "ON"


def test_the_gateway_is_one_row_that_stops_at_once_and_changes_only_when_stopped() -> None:
    with refused("ck_ai_gateway_singleton"):
        ai.AiGateway.objects.create(id=2)
    with refused("append-only"):
        ai.AiGateway.objects.all().delete()
    f.gateway_on()
    with refused("ck_ai_gateway_stop_first"):
        ai.AiGateway.objects.update(provider_key="syn_second")
    f.gateway_stop()
    ai.AiGateway.objects.update(provider_key="syn_second")
    assert f.gateway_on(provider_key="syn_second").state == "ON"


def test_no_address_secret_or_plain_text_column_exists() -> None:
    cols = _rows(
        "SELECT table_name, column_name, data_type FROM information_schema.columns"
        " WHERE table_name = ANY(%s)",
        [AI_TABLES],
    )
    names = {c for _t, c, _d in cols}
    assert not [
        c for c in names if re.search(r"url|address|endpoint|secret|token$|api_key|password|e_?mail|phone", c)
    ]
    assert {c for _t, c, d in cols if d == "bytea"} == {c for c in names if c.endswith("_ciphertext")}
    # texts of the assistant exist only sealed; the other text columns are codes with a CHECK, or a reason
    assert not names & {"question", "answer", "outbound_question", "title", "text", "name", "customer_name"}
    assert [t for t, c, _d in cols if c == "reason"] and {t for t, c, _d in cols if c == "reason"} == {
        "platform_ai_budget",
        "platform_ai_tool_permission",
    }


def test_budget_versions_are_append_only_and_consecutive() -> None:
    b = f.budget()
    with refused("uq_ai_budget_version"):
        f.budget(version_no=5)
    with refused("append-only"):
        _update(b, ceiling_amount=Decimal("999"))
    with refused("append-only"):
        _delete(b)
    for values, rule in (
        ({"ceiling_amount": Decimal("0")}, "ck_ai_budget_ceiling_pos"),
        ({"period": "MONTH"}, "ck_ai_budget_month_calendar"),
        ({"reason": "x"}, "ck_ai_budget_reason"),
        ({"currency": "toman"}, "ck_ai_budget_currency"),
    ):
        with (
            refused(rule)
            if rule != "ck_ai_budget_currency"
            else pytest.raises(Exception, match=r"too long|currency")
        ):
            with transaction.atomic():
                f.budget(**values)
    assert f.budget(period="MONTH", month_calendar="JALALI").version_no == 2


def test_reservations_stop_at_the_ceiling_but_spending_is_always_recorded() -> None:
    with refused("ck_ai_usage_gateway_on"):
        f.usage(budget=f.budget("10"), reserved_amount=Decimal("1"))
    f.budget("10")
    f.gateway_on()
    use = f.usage(reserved_amount=Decimal("6"))
    with refused("ck_ai_usage_ceiling"):
        _update(use, reserved_amount=Decimal("10.000001"))
    # a second provider or currency row does not open a second purse
    with refused("ck_ai_usage_ceiling"):
        f.usage(provider_key="syn_second", reserved_amount=Decimal("5"))
    with refused("ck_ai_usage_current_budget"):
        f.usage(currency="XXX", reserved_amount=Decimal("1"))
    _update(use, reserved_amount=Decimal("0"), spent_amount=Decimal("12"))
    with refused("ck_ai_usage_ceiling"):
        _update(use, reserved_amount=Decimal("1"))
    with refused("ck_ai_usage_only_grows"):
        _update(use, spent_amount=Decimal("0"))
    with refused("ck_ai_usage_current_budget"):  # a new ceiling applies at once
        f.budget("50")
        _update(use, reserved_amount=Decimal("1"))


def test_a_month_period_cannot_be_shortened() -> None:
    """The sum over the period: ``test_phase11_review_r1.py``."""
    f.budget("10", period="MONTH", month_calendar="GREGORIAN")
    f.gateway_on()
    first = f.today().replace(day=1)
    with refused("ck_ai_usage_period"):
        f.usage(period_started_on=first + timedelta(days=1), reserved_amount=Decimal("4"))
    f.usage(period_started_on=first, reserved_amount=Decimal("4"))


# ================================================================================ AI requests
def test_no_question_is_taken_or_sent_while_the_gateway_is_not_on() -> None:
    for state in ("QUEUED", "NEEDS_CONFIRMATION"):
        with refused("ck_ai_request_gateway_on"):
            f.ai_request(state)
    assert f.ai_request(
        "REFUSED", question_ciphertext=None, outbound_question_ciphertext=None
    ).pk  # is stored
    f.gateway_on()
    use = f.usage(reserved_amount=Decimal("1"))
    waiting = f.ai_request("NEEDS_CONFIRMATION")
    with refused("ck_ai_request_confirmed"):
        _update(waiting, state="QUEUED")
    queued = f.ai_request()
    start = {"state": "RUNNING", "started_at": Now(), "provider_key": f.PROVIDER, "usage": use}
    with refused("ck_ai_request_started"):  # nothing starts without a reserved upper bound
        _update(queued, **start)
    with refused("ck_ai_request_one_provider"):
        _update(queued, **{**start, "provider_key": "syn_second", "reserved_amount": Decimal("1")})
    f.gateway_stop()
    with refused("ck_ai_request_gateway_on"):
        _update(waiting, state="QUEUED", confirmed_at=Now())
    with refused("ck_ai_request_gateway_on"):
        _update(queued, reserved_amount=Decimal("1"), **start)
    _update(queued, state="CANCELLED", finished_at=Now())


def test_an_answer_needs_a_source_returned_in_the_same_request() -> None:
    other = f.running_request()
    foreign = f.tool_call(other)
    req = f.running_request()
    answer = {"state": "ANSWERED", "answer_ciphertext": f.SEALED, "finished_at": Now()}
    with refused("ck_ai_request_has_source"):
        _update(req, **answer)
    denied = f.tool_call(req, outcome="DENIED", record_count=0, fields_sent=[])
    for call in (foreign, denied):
        with refused("ck_ai_source_reference_returned"):
            f.source(req, call)
    f.source(req, f.tool_call(req, 2))
    _update(req, **answer)


def test_what_was_sent_never_changes_and_a_finished_request_is_final() -> None:
    req = f.running_request()
    for col in (
        "question_ciphertext",
        "outbound_question_ciphertext",
        "answer_ciphertext",
        "references_ciphertext",
    ):
        with refused("ck_ai_request_text_write_once"):
            _update(req, **{col: b"other"})
    with refused("set_once"):
        _update(req, reserved_amount=Decimal("0"))
    f.source(req, f.tool_call(req))
    _update(req, state="ANSWERED", answer_ciphertext=f.SEALED, finished_at=Now())
    with refused("lifecycle"):
        _update(req, state="RUNNING", finished_at=None, answer_ciphertext=None)
    with refused("ck_ai_request_text_write_once"):
        _update(req, answer_ciphertext=b"other")
    with refused("terminal_immutable"):
        _update(req, model_ref="syn-model")
    _update(req, charged_amount=Decimal("0.5"), input_tokens=10, output_tokens=5)
    with refused("append-only"):
        _delete(req)


def test_trace_rows_are_append_only_and_hold_names_codes_and_ids_only() -> None:
    req = f.running_request()
    call = f.tool_call(req)
    src = f.source(req, call)
    for row, change in ((call, {"record_count": 9}), (src, {"stale": True})):
        with refused("append-only"):
            _update(row, **change)
        with refused("append-only"):
            _delete(row)
    for fields in (["مشتری ساختگی"], ["order_no", "order_no"], ["SO-1405-0001"], [{"order_no": "1"}]):
        with refused("ck_ai_tool_call_field_names"):
            f.tool_call(req, 2, fields_sent=fields)
    with refused("ck_ai_tool_call_nothing_sent"):
        f.tool_call(req, 2, outcome="DENIED")
    with refused("ck_ai_tool_call_tool_key"):
        f.tool_call(req, 2, tool_key="payroll_lookup", outcome="DENIED", record_count=0, fields_sent=[])
    for values in ({"revision": "نام"}, {"revision": "a b"}):
        with refused("ck_ai_source_reference_revision"):
            f.source(req, call, 2, **values)
    _update(req, state="FAILED", error_code="PROVIDER_UNREACHABLE", finished_at=Now())
    with refused("request_open"):
        f.tool_call(req, 2)


def test_placeholders_are_random_codes_and_go_with_the_text() -> None:
    cust = f2.customer()
    br = f2.brand(cust)
    req = f.running_request()
    ps = f.pseudonym(req, customer=cust)
    f.pseudonym(req, brand=br, placeholder="BRAND_00000001")
    for values, rule in (
        ({"placeholder": cust.display_name_fa[:30], "customer": f2.customer()}, "ck_ai_pseudonym"),
        ({"placeholder": "BRAND_AAAAAAAA", "customer": f2.customer()}, "ck_ai_pseudonym_target"),
        ({"placeholder": ps.placeholder, "customer": f2.customer()}, "uq_ai_pseudonym_placeholder"),
        ({"customer": cust}, "uq_ai_pseudonym_customer"),
    ):
        with refused(rule):
            f.pseudonym(req, **values)
    with refused("ck_ai_pseudonym_with_text"):
        _delete(ps)
    with refused("ck_ai_pseudonym_with_text"):
        _update(ps, placeholder="CUSTOMER_ZZZZZZZZ")
    f.source(req, f.tool_call(req))
    _update(req, state="ANSWERED", answer_ciphertext=f.SEALED, finished_at=Now())
    note = f.proposal(req)
    gone = dict.fromkeys(ai.AI_TEXTS)
    with refused("ck_ai_request_text_delete_all"):
        _update(req, question_ciphertext=None)
    with refused("ck_ai_request_text_deleted"):
        _update(req, text_deleted_at=Now(), question_ciphertext=None)
    _update(req, text_deleted_at=Now(), **gone)
    assert not ai.AiPseudonym.objects.filter(request=req).exists()
    note.refresh_from_db()
    assert note.text_ciphertext is None and note.text_deleted_at is not None
    assert ai.AiToolCall.objects.filter(request=req).count() == 1  # the trace stays (P11-INV-09)
    with refused("request_open"):
        f.pseudonym(req, customer=cust)


def test_text_of_a_running_request_cannot_be_deleted() -> None:
    req = f.running_request()
    with refused("ck_ai_request_text_deleted"):
        _update(req, text_deleted_at=Now(), **dict.fromkeys(ai.AI_TEXTS))


def test_tool_permission_second_person_and_approved_data_only() -> None:
    p = f.tool_permission()
    with refused("ck_ai_tool_permission_decided_by_other"):
        _update(p, status="ACTIVE", decided_by=p.proposed_by, decided_at=Now())
    _update(p, status="ACTIVE", decided_by=user(), decided_at=Now())
    with refused("immutable_column"):
        _update(p, max_security_class="S2")
    twin = f.tool_permission()
    with refused("uq_ai_tool_permission_active"):
        _update(twin, status="ACTIVE", decided_by=user(), decided_at=Now())
    with refused("ck_ai_tool_permission_max_security_class"):
        f.tool_permission(max_security_class="S3")
    for tool in ("capacity_available", "machine_downtime", "material_gap_status", "production_status"):
        open_tool = f.tool_permission(tool)
        with refused("ck_ai_tool_permission_approved_data"):  # N11-10 is open
            _update(open_tool, status="ACTIVE", decided_by=user(), decided_at=Now())
    _update(p, status="REVOKED", revoked_by=user(), revoked_at=Now())
    with refused("terminal_immutable"):
        _update(p, status="ACTIVE", revoked_by=None, revoked_at=None)
    _update(twin, status="ACTIVE", decided_by=user(), decided_at=Now())


def test_no_ai_table_can_reach_business_data() -> None:
    """P11-INV-04: nothing refers to an AI row; no AI trigger writes elsewhere; no note has a target."""
    assert (
        _rows(
            "SELECT c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "JOIN pg_class r ON r.oid = c.confrelid WHERE c.contype = 'f' "
            "AND r.relname = ANY(%s) AND t.relname <> ALL(%s)",
            [AI_TABLES, AI_TABLES],
        )
        == []
    )
    written: set[str] = set()
    for _t, src in _rows(
        "SELECT c.relname, p.prosrc FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
        "JOIN pg_proc p ON p.oid = g.tgfoid WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
        [AI_TABLES],
    ):
        written |= set(re.findall(r"(?:INSERT INTO|DELETE FROM|UPDATE)\s+public\.(\w+)", src))
    assert written == {"platform_ai_pseudonym", "platform_ai_action_proposal"}
    assert {x.name for x in ai.AiActionProposal._meta.fields} == {
        "id",
        "request",
        "text_ciphertext",
        "key_ref",
        "target_page",
        "status",
        "text_deleted_at",
        "created_at",
        "updated_at",
        "row_version",
    }


@pytest.mark.django_db(transaction=True)
def test_a_read_only_transaction_stops_a_write() -> None:
    """The mechanism 11.3 relies on for every tool call (P11-INV-04)."""
    with pytest.raises(InternalError, match="read-only transaction"), transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
        f2.customer()


# ================================================================================ monitoring, jobs
def test_health_samples_are_append_only_codes() -> None:
    s = HealthSample.objects.create(subsystem_key="outbox", state="UP")
    with refused("append-only"):
        _update(s, state="DOWN")
    with refused("append-only"):
        _delete(s)
    for codes in (["free text here"], ["A" * 65], ["OUTBOX_STALE", "OUTBOX_STALE"]):
        with refused("ck_health_sample_codes"):
            HealthSample.objects.create(subsystem_key="outbox", state="DOWN", reason_codes=codes)
    with refused("ck_health_sample_state"):
        HealthSample.objects.create(subsystem_key="outbox", state="96%")


def test_a_heartbeat_only_moves_forward_and_ends_once() -> None:
    hb = RunnerHeartbeat.objects.create(runner_key="run_capacity_solves")
    _update(hb, last_seen_at=F("last_seen_at") + timedelta(seconds=5))
    with refused("ck_runner_heartbeat_forward"):
        _update(hb, last_seen_at=F("last_seen_at") - timedelta(seconds=1))
    _update(hb, stopped_at=F("last_seen_at"))
    with refused("ck_runner_heartbeat_forward"):
        _update(hb, last_seen_at=F("last_seen_at") + timedelta(seconds=5))
    assert hb.delete()[0] == 1


def _run(job_type: str, state: str = "FAILED", **over: Any) -> JobRun:
    ended = (
        {"started_at": Now(), "finished_at": Now(), "error_code": "SYN_ERROR"} if state == "FAILED" else {}
    )
    return JobRun.objects.create(
        job_type_id=job_type, task_key=f.key("syn_task"), state=state, **ended, **over
    )


def _job_types() -> tuple[str, str, str]:
    free = _rows("SELECT job_type FROM platform_job_definition WHERE NOT protected ORDER BY 1 LIMIT 2")
    ((prot,),) = _rows("SELECT job_type FROM platform_job_definition WHERE protected ORDER BY 1 LIMIT 1")
    return free[0][0], free[1][0], prot


def test_retry_repeats_one_failed_run_of_the_same_unprotected_type() -> None:
    kind, other_kind, protected = _job_types()
    failed = _run(kind)
    for parent, job_type in (
        (_run(kind, "QUEUED"), kind),
        (failed, other_kind),
        (_run(protected), protected),
    ):
        with refused("ck_job_run_retry"):
            _run(job_type, "QUEUED", retry_of=parent)
    again = _run(kind, "QUEUED", retry_of=failed)
    with refused("uq_job_run_retry_of"):
        _run(kind, "QUEUED", retry_of=failed)
    with refused("immutable_column"):
        _update(again, retry_of=None)


def test_no_force_stop_exists_and_a_protected_run_still_cannot_be_cancelled() -> None:
    """SEC-02 / DEC-024: no new state, column or trigger opens a forced end."""
    assert set(JobState.values) == {
        "QUEUED",
        "RUNNING",
        "CANCEL_REQUESTED",
        "CANCELLED",
        "SUCCEEDED",
        "FAILED",
    }
    assert not [x.name for x in JobRun._meta.fields if "force" in x.name or "kill" in x.name]
    _a, _b, protected = _job_types()
    run = _run(protected, "RUNNING", started_at=Now())
    with refused("JOB_PROTECTED"):
        _update(
            run,
            state="CANCEL_REQUESTED",
            cancel_requested_by=user(),
            cancel_requested_at=Now(),
            cancel_reason="syn",
        )
