"""PHASE_11 / 11.3 part A: rule registry service, effective lookup, golden cases, simulation (synthetic
data)."""

from __future__ import annotations

import re
import uuid
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import caller as caller_of
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine import rules
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.rules import catalogue, effective, gates, registry, simulation
from platform_core.rules.effective import Place, RuleBook, evaluate_rule
from platform_core.rules.models import RuleDefinition, RuleRevision, RuleSimulation
from platform_core.rules.refusals import R11

from . import phase11_world as w

pytestmark = pytest.mark.django_db


@pytest.fixture
def p(monkeypatch: pytest.MonkeyPatch) -> w.People:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    return w.people()


def refused(fn: Any, code: str, reason: str | None = None) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == code, exc.value.errors
    if reason is not None:
        assert reason in [e.code for e in exc.value.errors]
    return exc.value


def act(fn: Any, who: Any, rule: Any, rev: Any, reason: str = "synthetic") -> Any:
    return fn(who.caller, rule.pk, rev.pk, expected_version=rev.row_version, reason=reason)


def plus(n: str) -> dict[str, Any]:
    return {"op": "ADD", "args": [f.var("syn_input"), f.lit(n)]}


def above(limit: str) -> dict[str, Any]:
    test = {"op": "GT", "args": [f.var("order_line_quantity"), {**f.lit(limit), "uom": _order_uom()}]}
    return {"op": "IF", "args": [test, f.lit("10"), f.lit("20")]}


# ------------------------------------------------------------------------------------------------- lifecycle
def test_life_of_a_rule_leaves_audit_and_events(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.published(p, rule)
    assert rev.status == "PUBLISHED" and rev.published_by_id == p.checker.pk
    assert set(rev.author_ids) == {str(p.author.pk)}
    verbs = ["draft", "golden", "submit", "approve", "publish"]
    past = ["drafted", "golden_changed", "submitted", "approved", "published"]
    actions = (
        AuditEvent.objects.filter(resource_id=str(rev.pk))
        .order_by("chain_seq")
        .values_list("action", flat=True)
    )
    assert list(actions) == [f"platform.rule_revision.{v}" for v in verbs]
    events = OutboxEvent.objects.filter(aggregate_id=str(rev.pk)).values_list("event_type", flat=True)
    assert sorted(events) == sorted(f"platform.rule_revision.{v}" for v in past)
    text = str(list(OutboxEvent.objects.filter(aggregate_id=str(rev.pk)).values_list("payload", flat=True)))
    assert "syn_input" not in text and "expression" not in text


def test_views_carry_exactly_the_contract_keys(p: w.People) -> None:
    schemas = _planned()["components"]["schemas"]
    rule = w.new_rule(p.author)
    rev = w.published(p, rule)
    c = p.author.caller
    for name, view in (
        ("Rule", registry.get_rule(c, rule.pk)),
        ("RuleRevision", registry.get_revision(c, rule.pk, rev.pk)),
        ("RuleSimulation", _simulated(p.author, rule, rev)),
    ):
        assert set(view) == set(schemas[name]["properties"]), name


def _planned() -> dict[str, Any]:
    from pathlib import Path

    import yaml

    path = Path(__file__).resolve().parents[3] / "docs/api/planned/phase-11.yaml"
    doc: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return doc


def test_publication_starts_at_its_time_and_the_old_rule_stays_until_then(p: w.People) -> None:
    rule = w.new_rule(p.author)
    one = w.published(p, rule)
    two = w.published(
        p,
        rule,
        expression=plus("10"),
        cases=[w.case(expected="11")],
        effective_from=f.later(5),
    )
    one.refresh_from_db()
    assert one.status == "SUPERSEDED"
    key = rule.rule_key
    before, after = one.effective_from + timedelta(minutes=1), two.effective_from + timedelta(minutes=1)
    assert evaluate_rule(key, {"syn_input": "1"}, at=before).value == "2"
    assert evaluate_rule(key, {"syn_input": "1"}, at=after).value == "11"
    refused(lambda: evaluate_rule(key, {"syn_input": "1"}), "RULE_NOT_APPROVED", R11.RULE_NOT_IN_FORCE)


def test_result_names_its_revision_and_history_is_untouched(p: w.People) -> None:
    rule = w.new_rule(p.author)
    one = w.published(p, rule)
    at = one.effective_from + timedelta(minutes=1)
    old = evaluate_rule(rule.rule_key, {"syn_input": "1"}, at=at)
    assert old.used == {rule.rule_key: str(one.pk)}
    w.published(p, rule, effective_from=f.later(9))
    assert evaluate_rule(rule.rule_key, {"syn_input": "1"}, at=at) == old


def test_start_in_the_past_is_refused(p: w.People) -> None:
    rule = w.new_rule(p.author)
    past = db_now() - timedelta(minutes=1)
    refused(
        lambda: w.draft(p.author, rule, effective_from=past), "VALIDATION_FAILED", R11.RULE_EFFECTIVE_IN_PAST
    )


def test_update_makes_the_editor_an_author(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.draft(p.author, rule)
    rev = registry.update_revision(
        p.owner.caller,
        rule.pk,
        rev.pk,
        expected_version=rev.row_version,
        reason="edit",
        effective_from=f.later(3),
    )
    assert set(rev.author_ids) == {str(p.author.pk), str(p.owner.pk)}
    refused(
        lambda: registry.update_revision(p.author.caller, rule.pk, rev.pk, expected_version=1, reason="edit"),
        "VERSION_CONFLICT",
    )


def test_only_a_draft_changes(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.submitted(p.author, rule)
    a = p.author.caller
    v = rev.row_version
    refused(
        lambda: registry.update_revision(a, rule.pk, rev.pk, expected_version=v, reason="x"),
        "STATE_TRANSITION_NOT_ALLOWED",
        R11.STATE_NOT_ALLOWED,
    )
    refused(
        lambda: registry.add_golden_cases(a, rule.pk, rev.pk, expected_version=v, cases=[w.case(2)]),
        "STATE_TRANSITION_NOT_ALLOWED",
        R11.STATE_NOT_ALLOWED,
    )


def test_diff_names_the_changed_parts(p: w.People) -> None:
    rule = w.new_rule(p.author)
    one = w.published(p, rule)
    two = w.draft(p.author, rule, effective_from=one.effective_from, expression=plus("3"))
    d = registry.diff(p.author.caller, rule.pk, two.pk, base_revision_id=one.pk)
    assert d["base_revision_id"] == str(one.pk) and len(d["changes"]) == 1
    # nothing is in force yet (the start is later): the base is empty
    assert registry.diff(p.author.caller, rule.pk, two.pk)["base_revision_id"] is None


# ---------------------------------------------------------------------------------------------- golden cases
def test_golden_cases_are_needed_and_must_pass(p: w.People) -> None:
    rule = w.new_rule(p.author)
    a = p.author.caller
    rev = w.draft(p.author, rule)
    refused(
        lambda: registry.submit_revision(a, rule.pk, rev.pk, expected_version=rev.row_version),
        "STATE_TRANSITION_NOT_ALLOWED",
        R11.RULE_GOLDEN_MISSING,
    )
    rev = registry.add_golden_cases(
        a, rule.pk, rev.pk, expected_version=rev.row_version, cases=[w.case(), w.case(2, expected="5")]
    )
    err = refused(
        lambda: registry.submit_revision(a, rule.pk, rev.pk, expected_version=rev.row_version),
        "STATE_TRANSITION_NOT_ALLOWED",
        R11.RULE_GOLDEN_FAILED,
    )
    assert "golden_cases[2]" in [e.field for e in err.errors]
    assert registry.get_revision(a, rule.pk, rev.pk)["golden_passed"] is False
    rev = registry.add_golden_cases(
        a,
        rule.pk,
        rev.pk,
        expected_version=rev.row_version,
        cases=[w.case(2, {"syn_input": "4"}, "5")],
        replace=True,
    )
    assert (
        registry.submit_revision(a, rule.pk, rev.pk, expected_version=rev.row_version).status == "IN_REVIEW"
    )


def test_the_writer_of_a_golden_case_is_an_author(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.draft(p.author, rule)
    rev = registry.add_golden_cases(
        p.owner.caller, rule.pk, rev.pk, expected_version=rev.row_version, cases=[w.case()]
    )
    rev = registry.submit_revision(p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version)
    refused(
        lambda: act(registry.approve_revision, p.owner, rule, rev),
        "SELF_APPROVAL_FORBIDDEN",
        R11.APPROVER_IS_AUTHOR,
    )


# --------------------------------------------------------------------------------------------------- DEC-111
@pytest.mark.parametrize("who", ["author", "owner"])
def test_no_author_approves_or_publishes_the_owner_included(p: w.People, who: str) -> None:
    w.grant(w.AUTHOR, "platform.rule.approve", "platform.rule.publish")  # rights do not help an author
    me: Who = holder(w.AUTHOR) if who == "author" else p.owner
    rule = w.new_rule(me)
    rev = w.submitted(me, rule)
    refused(
        lambda: act(registry.approve_revision, me, rule, rev),
        "SELF_APPROVAL_FORBIDDEN",
        R11.APPROVER_IS_AUTHOR,
    )
    refused(
        lambda: act(registry.reject_revision, me, rule, rev),
        "SELF_APPROVAL_FORBIDDEN",
        R11.APPROVER_IS_AUTHOR,
    )
    rev = act(registry.approve_revision, p.checker, rule, rev)
    refused(
        lambda: act(registry.publish_revision, me, rule, rev),
        "SELF_APPROVAL_FORBIDDEN",
        R11.PUBLISHER_IS_AUTHOR,
    )


def test_the_owner_approves_and_publishes_a_rule_of_somebody_else(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.submitted(p.author, rule)
    o = p.owner.caller
    rev = registry.approve_revision(o, rule.pk, rev.pk, expected_version=rev.row_version, reason="checked")
    assert (
        registry.publish_revision(
            o, rule.pk, rev.pk, expected_version=rev.row_version, reason="checked"
        ).status
        == "PUBLISHED"
    )


def test_reject_is_final(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.submitted(p.author, rule)
    c = p.checker.caller
    rev = registry.reject_revision(c, rule.pk, rev.pk, expected_version=rev.row_version, reason="not good")
    assert registry.get_revision(c, rule.pk, rev.pk)["approved_by"] is None
    refused(
        lambda: registry.approve_revision(
            c, rule.pk, rev.pk, expected_version=rev.row_version, reason="again"
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
    )


# ---------------------------------------------------------------------------------------- permissions, gates
def _calls(who: Any, rule: Any, rev: Any) -> dict[str, Any]:
    c, r, v = who, rule.pk, rev.row_version
    new: dict[str, Any] = {
        "rule_key": f.key("syn_rule"),
        "group": "PLATFORM",
        "label_fa": "ساختگی",
        "owner_module": "platform",
        "decision_id": w.RULE_DECISION,
        "reason": "synthetic",
    }
    content: dict[str, Any] = {
        "scope": w.FACTORY,
        "inputs": [f.inp("syn_input")],
        "expression": w.PLUS,
        "result_type": "DECIMAL",
        "result_uom": None,
        "effective_from": f.later(),
        "reason": "synthetic",
    }
    return {
        "list": lambda: registry.list_rules(c),
        "get": lambda: registry.get_rule(c, r),
        "revisions": lambda: registry.list_revisions(c, r),
        "revision": lambda: registry.get_revision(c, r, rev.pk),
        "effective": lambda: registry.effective_rule(c, r),
        "diff": lambda: registry.diff(c, r, rev.pk),
        "create": lambda: registry.create_rule(c, **new),
        "draft": lambda: registry.draft_revision(c, r, **content),
        "update": lambda: registry.update_revision(c, r, rev.pk, expected_version=v, reason="x"),
        "golden": lambda: registry.add_golden_cases(c, r, rev.pk, expected_version=v, cases=[w.case(7)]),
        "simulate": lambda: simulation.request_simulation(c, r, rev.pk, expected_version=v),
        "submit": lambda: registry.submit_revision(c, r, rev.pk, expected_version=v),
        "approve": lambda: registry.approve_revision(c, r, rev.pk, expected_version=v, reason="xxx"),
        "reject": lambda: registry.reject_revision(c, r, rev.pk, expected_version=v, reason="xxx"),
        "publish": lambda: registry.publish_revision(c, r, rev.pk, expected_version=v, reason="xxx"),
        "rollback": lambda: registry.rollback_rule(
            c, r, target_revision_id=rev.pk, expected_version=rule.row_version, reason="xxx"
        ),
    }


READS = {"list", "get", "revisions", "revision", "effective", "diff"}
DECIDES = {"approve", "reject", "publish", "rollback"}


def test_each_role_reaches_only_its_operations(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.draft(p.author, rule)
    denied: dict[str, set[str]] = {}
    for name in ("author", "checker", "owner", "stranger"):
        out = denied.setdefault(name, set())
        for op, call in _calls(getattr(p, name).caller, rule, rev).items():
            try:
                call()
            except AleekhanError as exc:
                if str(exc.code) == "ACCESS_DENIED":
                    out.add(op)
    every = set(_calls(p.owner.caller, rule, rev))
    assert denied == {
        "author": DECIDES,
        "checker": every - READS - DECIDES,
        "owner": set(),
        "stranger": every,
    }


def test_deciding_needs_a_fresh_second_factor(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.submitted(p.author, rule)
    stale = caller_of(p.checker.user, mfa=False, zone="EXTERNAL")
    calls = _calls(stale, rule, rev)
    for op in sorted(DECIDES):
        refused(calls[op], "MFA_REQUIRED")
    assert calls["get"]()["rule_id"] == str(rule.pk)


def test_the_gates_of_a_rule_as_delivered(monkeypatch: pytest.MonkeyPatch) -> None:
    w.world(monkeypatch)  # permissions only, no gate opened
    who = w.people()
    rev = f.rule_draft()
    calls = _calls(who.owner.caller, rev.rule, rev)
    assert calls["create"]().pk  # DEC-133 is in the registry
    for op in ("approve", "reject", "publish"):  # DEC-111 is in the registry; this one is still a draft
        refused(calls[op], "STATE_TRANSITION_NOT_ALLOWED")
    # DEC-135 is in the registry (APPROVED); there is nothing to put back here
    refused(calls["rollback"], "STATE_TRANSITION_NOT_ALLOWED", R11.NOTHING_TO_RESTORE)
    # drafting and testing are open
    calls["draft"]()
    calls["golden"]()


def test_nobody_has_the_planned_permissions_as_delivered() -> None:
    from platform_core.devtools.engine_fixtures import ensure_catalogue

    ensure_catalogue()
    rev = f.rule_draft()
    for call in _calls(holder(w.OWNER).caller, rev.rule, rev).values():
        refused(call, "ACCESS_DENIED")


def test_a_rule_without_an_approved_decision_is_not_published_or_used(
    p: w.People, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule = w.new_rule(p.author)
    one = w.published(p, rule)
    two = w.approved(p, rule, effective_from=f.later(4))
    w.open_gates(monkeypatch, *w.ALL, rule=False)
    err = refused(
        lambda: act(registry.publish_revision, p.checker, rule, two),
        "RULE_NOT_APPROVED",
        R11.RULE_DECISION_NOT_APPROVED,
    )
    assert err.decision_id == w.RULE_DECISION
    refused(
        lambda: evaluate_rule(rule.rule_key, {"syn_input": "1"}, at=one.effective_from),
        "RULE_NOT_APPROVED",
        R11.RULE_DECISION_NOT_APPROVED,
    )


def test_a_revision_of_another_rule_is_not_found(p: w.People) -> None:
    a, b = w.new_rule(p.author), w.new_rule(p.author)
    rev = w.draft(p.author, a)
    c = p.author.caller
    refused(lambda: registry.get_revision(c, b.pk, rev.pk), "NOT_FOUND")
    refused(lambda: registry.submit_revision(c, b.pk, rev.pk, expected_version=rev.row_version), "NOT_FOUND")
    refused(lambda: registry.get_rule(c, uuid.uuid4()), "NOT_FOUND")


# ------------------------------------------------------------------------------------------------- rollback
def _two(p: w.People) -> tuple[RuleDefinition, RuleRevision, RuleRevision]:
    rule = w.new_rule(p.author)
    one = w.published(p, rule)
    two = w.published(p, rule, expression=plus("10"), cases=[w.case(expected="11")])
    rule.refresh_from_db()
    return rule, one, two


def test_rollback_is_a_new_revision_from_now_on(p: w.People) -> None:
    rule, one, two = _two(p)
    old = rule.row_version
    rev = w.put_back(p, rule, one)
    two.refresh_from_db()
    assert (rev.revision_no, rev.status, rev.restored_from_id) == (3, "PUBLISHED", one.pk)
    assert two.status == "SUPERSEDED" and rev.expression == one.expression
    now = evaluate_rule(rule.rule_key, {"syn_input": "1"})
    assert now.value == "2" and now.revision_id == rev.pk
    refused(
        lambda: registry.rollback_rule(
            p.checker.caller,
            rule.pk,
            target_revision_id=one.pk,
            expected_version=old,
            reason="again",
        ),
        "VERSION_CONFLICT",
    )


def test_rollback_needs_an_earlier_release_and_no_author(p: w.People) -> None:
    rule, _one, two = _two(p)
    c = p.checker.caller

    def back(who: Any, target: RuleRevision) -> Any:
        rule.refresh_from_db()
        return registry.rollback_rule(
            who, rule.pk, target_revision_id=target.pk, expected_version=rule.row_version, reason="go back"
        )

    refused(lambda: back(c, two), "STATE_TRANSITION_NOT_ALLOWED", R11.NOTHING_TO_RESTORE)
    refused(lambda: back(c, w.draft(p.author, rule)), "STATE_TRANSITION_NOT_ALLOWED", R11.NOTHING_TO_RESTORE)


def test_rule_is_put_back_by_two_people(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    """DEC-135 (APPROVED). An author may ask; neither he nor the person who asked approves, rejects or
    publishes, the owner included. Until the publication the rule in force does not change."""
    rule = w.new_rule(p.owner)
    mine = w.submitted(p.owner, rule)
    for fn in (registry.approve_revision, registry.publish_revision):
        mine = act(fn, p.checker, rule, mine)
    live = w.published(p, rule)
    rule.refresh_from_db()
    w.grant(w.AUTHOR, "platform.rule.approve", "platform.rule.publish")
    rev = registry.rollback_rule(
        p.author2.caller,
        rule.pk,
        target_revision_id=mine.pk,
        expected_version=rule.row_version,
        reason="back",
    )
    live.refresh_from_db()
    assert (rev.status, live.status) == ("IN_REVIEW", "PUBLISHED")
    for who in (p.owner, p.author2):
        for fn in (registry.approve_revision, registry.reject_revision):
            refused(partial(act, fn, who, rule, rev), "SELF_APPROVAL_FORBIDDEN", R11.APPROVER_IS_AUTHOR)
    rev = act(registry.approve_revision, p.checker2, rule, rev)
    for who in (p.owner, p.author2):
        again = partial(act, registry.publish_revision, who, rule, rev)
        refused(again, "SELF_APPROVAL_FORBIDDEN", R11.PUBLISHER_IS_AUTHOR)
    rev = act(registry.publish_revision, p.checker2, rule, rev)
    live.refresh_from_db()
    assert rev.published_at is not None and rev.effective_from == rev.published_at
    assert (rev.status, live.status) == ("PUBLISHED", "SUPERSEDED")


def test_an_older_draft_is_not_published_after_a_later_one(p: w.People) -> None:
    rule = w.new_rule(p.author)
    old = w.approved(p, rule)
    w.published(p, rule)
    refused(
        lambda: act(registry.publish_revision, p.checker, rule, old),
        "STATE_TRANSITION_NOT_ALLOWED",
        R11.REVISION_OUTDATED,
    )


# --------------------------------------------------------------------------------------- scope, dependencies
def test_the_most_specific_of_all_fitting_scopes_wins(p: w.People) -> None:
    """DEC-144 (a), PROVISIONAL: style > product > line > unit > factory. Published in mixed order, so the
    newest is not simply the winner, and one level after the other is left out."""
    _t, _c, product, style, _r = f2.styled()
    unit = org_unit()
    line = f5.line(org_unit=unit)
    ids = {"STYLE": style.pk, "PRODUCT": product.pk, "LINE": line.pk, "UNIT": unit.pk, "FACTORY": None}
    results = {"STYLE": "11", "PRODUCT": "21", "LINE": "31", "UNIT": "41", "FACTORY": "51"}
    rule = w.new_rule(p.author)
    for level in ("STYLE", "FACTORY", "PRODUCT", "UNIT", "LINE"):
        entity = ids[level]
        last = w.published(
            p,
            rule,
            scope={"level": level, "entity_id": entity and str(entity)},
            expression=plus(str(int(results[level]) - 1)),
            cases=[w.case(expected=results[level])],
        )
    at = last.effective_from + timedelta(minutes=1)

    def value(place: Place) -> str:
        return evaluate_rule(rule.rule_key, {"syn_input": "1"}, place=place, at=at).value

    names = {"STYLE": "style_id", "PRODUCT": "product_id", "LINE": "line_id", "UNIT": "unit_id"}
    order = [*names, "FACTORY"]
    for n, level in enumerate(order):
        assert value(Place(**{names[x]: ids[x] for x in order[n:-1]})) == results[level], level
    assert value(Place(style_id=style.pk, unit_id=unit.pk)) == "11"  # not only neighbours
    assert value(Place(product_id=product.pk, unit_id=unit.pk)) == "21"
    # what the reading operation asks for: a style brings its product, a line its unit
    for level in order[:-1]:
        found = effective.find(rule.pk, effective.place_of(ids[level]), at)
        assert found is not None and found.scope_level == level
    # another style of the same product takes the product; one that nothing names takes the factory
    assert value(Place(style_id=uuid.uuid4(), product_id=product.pk)) == "21"
    assert value(Place(style_id=uuid.uuid4(), product_id=uuid.uuid4())) == "51"


def test_a_more_specific_scope_wins_from_its_own_start_only(p: w.People) -> None:
    unit = org_unit()
    rule = w.new_rule(p.author)
    w.published(p, rule)
    own = w.published(
        p,
        rule,
        scope={"level": "UNIT", "entity_id": str(unit.pk)},
        expression=plus("5"),
        cases=[w.case(expected="6")],
        effective_from=f.later(3),
    )
    here = Place(unit_id=unit.pk)
    for at, expected in ((own.effective_from - timedelta(seconds=1), "2"), (own.effective_from, "6")):
        assert evaluate_rule(rule.rule_key, {"syn_input": "1"}, place=here, at=at).value == expected


def test_two_fitting_scopes_stop_without_the_decision(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    _t, _c, product, style, _r = f2.styled()
    rule = w.new_rule(p.author)
    w.published(p, rule)
    special = w.published(
        p,
        rule,
        scope={"level": "STYLE", "entity_id": str(style.pk)},
        expression=plus("5"),
        cases=[w.case(expected="6")],
    )
    at = special.effective_from + timedelta(minutes=1)
    here = Place(style_id=style.pk, product_id=product.pk)
    assert evaluate_rule(rule.rule_key, {"syn_input": "1"}, place=here, at=at).value == "6"
    assert evaluate_rule(rule.rule_key, {"syn_input": "1"}, at=at).value == "2"
    w.open_gates(monkeypatch, "DEC-111", "N11-1", "N11-2", "N11-3", "N11-4")  # N11-2 does not open it
    err = refused(
        lambda: evaluate_rule(rule.rule_key, {"syn_input": "1"}, place=here, at=at),
        "RULE_NOT_APPROVED",
        R11.GOVERNANCE_NOT_OPEN,
    )
    assert getattr(err, "decision_id", "") == "DEC-144"


def test_scope_must_exist(p: w.People) -> None:
    rule = w.new_rule(p.author)
    for level, entity in (("STYLE", str(uuid.uuid4())), ("STYLE", None), ("X", None), ("FACTORY", rule.pk)):
        bad = {"level": level, "entity_id": entity}
        refused(partial(w.draft, p.author, rule, scope=bad), "VALIDATION_FAILED", R11.RULE_SCOPE_INVALID)


def test_a_rule_uses_another_rule(p: w.People) -> None:
    base, top = w.new_rule(p.author), w.new_rule(p.author)
    one = w.published(p, base)
    rev = w.published(
        p,
        top,
        inputs=[f.inp(base.rule_key)],
        expression={"op": "MULTIPLY", "args": [f.var(base.rule_key), f.lit("2")]},
        cases=[w.case(inputs={base.rule_key: "2"}, expected="4")],
    )
    at = rev.effective_from + timedelta(minutes=1)
    out = evaluate_rule(top.rule_key, {"syn_input": "1"}, at=at)
    assert out.value == "4" and out.used == {top.rule_key: str(rev.pk), base.rule_key: str(one.pk)}
    # closing the circle is refused at the submission
    refused(
        lambda: w.submitted(
            p.author,
            base,
            inputs=[f.inp(top.rule_key)],
            expression={"op": "ADD", "args": [f.var(top.rule_key), f.lit("1")]},
            cases=[w.case(inputs={top.rule_key: "1"})],
        ),
        "VALIDATION_FAILED",
        R11.RULE_EXPRESSION_CYCLE,
    )
    # a new result unit would break the rule that uses it
    refused(
        lambda: w.submitted(
            p.author,
            base,
            inputs=[f.inp("syn_input", uom="syn_kg")],
            expression=f.var("syn_input"),
            result_uom="syn_kg",
            cases=[w.case(expected="1")],
        ),
        "VALIDATION_FAILED",
        R11.RULE_UOM_MISMATCH,
    )


def test_a_new_key_cannot_take_over_an_input(p: w.People) -> None:
    rule = w.new_rule(p.author)
    w.draft(p.author, rule)
    refused(
        lambda: w.new_rule(p.author, rule_key="syn_input"), "VALIDATION_FAILED", R11.RULE_KEY_USED_AS_INPUT
    )


# ------------------------------------------------------------------------------------------------ catalogue
def test_module_rules_are_listed_and_read_only(p: w.People) -> None:
    c = p.owner.caller
    rows = [r for r in registry.list_rules(c) if r["origin"] != "REGISTRY"]
    assert {r["rule_key"] for r in rows} == set(catalogue.MODULE_KEYS) and len(rows) == 5
    pk = next(iter(catalogue.MODULE_RULES))
    assert registry.get_rule(c, pk)["owner_reference"]
    fake = f.rule_draft()
    for call in ("draft", "update", "golden", "submit", "approve", "publish", "rollback"):
        rule = type("R", (), {"pk": pk, "row_version": 1})()
        refused(_calls(c, rule, fake)[call], "STATE_TRANSITION_NOT_ALLOWED", R11.RULE_OWNED_BY_MODULE)
    key = next(iter(catalogue.MODULE_KEYS))
    refused(
        lambda: w.new_rule(p.author, rule_key=key), "STATE_TRANSITION_NOT_ALLOWED", R11.RULE_OWNED_BY_MODULE
    )


# ----------------------------------------------------------------------------------------------- simulation
def _simulated(who: Who, rule: RuleDefinition, rev: RuleRevision) -> dict[str, Any]:
    s = simulation.request_simulation(who.caller, rule.pk, rev.pk, expected_version=rev.row_version)
    simulation.run_simulation(s.pk)
    return simulation.get_simulation(who.caller, s.pk)


def _quantity_rule(p: w.People, limit: str) -> tuple[RuleDefinition, RuleRevision]:
    rule = w.new_rule(p.author)
    uom = _order_uom()
    rev = w.submitted(
        p.author,
        rule,
        inputs=[f.inp("order_line_quantity", "INTEGER", uom)],
        expression=above(limit),
        cases=[w.case(inputs={"order_line_quantity": "0"}, expected="20")],
    )
    return rule, rev


def _order_uom() -> str:
    from platform_core.commercial.models import CustomerOrderLine

    row = CustomerOrderLine.objects.values_list("uom_id", flat=True).first()
    return row or "syn"


def test_simulation_counts_orders_and_is_repeatable(p: w.People) -> None:
    from platform_core.devtools.phase02_engine import draft_order

    co = holder("commercial_officer")
    for _ in range(3):
        draft_order(co, lines=2)
    w.grant(w.AUTHOR, "commercial.order.read")
    rule, rev = _quantity_rule(p, "5")
    one, two = _simulated(p.author, rule, rev), _simulated(p.author, rule, rev)
    assert one["state"] == "SUCCEEDED" and one["golden_passed"] is True
    impacts = {i["domain"]: i for i in one["impacts"]}
    assert impacts["ORDERS"]["availability"] == "COMPUTED"
    assert impacts["ORDERS"]["affected_count"] == 3  # nothing was in force: every order gets a first result
    assert [i["affected_count"] for i in two["impacts"]] == [i["affected_count"] for i in one["impacts"]]
    assert impacts["PLANNING"]["unavailable_reason"] in ("ACCESS_DENIED", None)
    for domain, reason in (("WAREHOUSE", "NEEDS_PHASE_06"), ("PRODUCTION", "NEEDS_PHASE_07")):
        assert impacts[domain]["availability"] == "NOT_AVAILABLE"
        assert impacts[domain]["unavailable_reason"] == reason and impacts[domain]["affected_count"] is None
    assert RuleRevision.objects.get(pk=rev.pk).row_version == rev.row_version


def test_simulation_against_the_rule_in_force(p: w.People) -> None:
    """A draft with the same content changes nothing; one with another limit changes the orders between."""
    from platform_core.devtools.phase02_engine import draft_order

    draft_order(holder("commercial_officer"))  # quantity 10
    w.grant(w.AUTHOR, "commercial.order.read")
    rule, rev = _quantity_rule(p, "5")
    c = p.checker.caller
    rev = registry.approve_revision(c, rule.pk, rev.pk, expected_version=rev.row_version, reason="xxx")
    registry.publish_revision(c, rule.pk, rev.pk, expected_version=rev.row_version, reason="xxx")
    rule.refresh_from_db()
    # in force now: a restored revision starts at its publication
    cases = [w.case(inputs={"order_line_quantity": "0"}, expected="20")]
    second = w.published(p, rule, inputs=rev.inputs, expression=rev.expression, cases=cases)
    assert second.revision_no == 2
    w.put_back(p, rule, rev)
    same = w.draft(p.author, rule, inputs=rev.inputs, expression=rev.expression)
    other = w.draft(p.author, rule, inputs=rev.inputs, expression=above("50"))
    counts = [_simulated(p.author, rule, r)["impacts"][0]["affected_count"] for r in (same, other)]
    assert counts == [0, 1]


def test_simulation_never_guesses(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.submitted(p.author, rule)  # needs syn_input, which no order has
    w.grant(w.AUTHOR, "commercial.order.read", "planning.schedule.read")
    from platform_core.devtools.phase02_engine import draft_order

    draft_order(holder("commercial_officer"))
    impacts = {i["domain"]: i for i in _simulated(p.author, rule, rev)["impacts"]}
    assert impacts["ORDERS"]["availability"] == "NOT_AVAILABLE"
    assert impacts["ORDERS"]["unavailable_reason"] == "INPUT_NOT_PROVIDED"
    assert all(i["affected_count"] is None for i in impacts.values() if i["availability"] != "COMPUTED")


def test_simulation_of_a_changed_draft_fails(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.draft(p.author, rule)
    s = simulation.request_simulation(p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version)
    registry.update_revision(
        p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version, reason="change"
    )
    simulation.run_simulation(s.pk)
    s = RuleSimulation.objects.get(pk=s.pk)
    assert (s.state, s.impacts) == ("FAILED", []) and s.error_code
    refused(lambda: simulation.run_simulation(s.pk), "STATE_TRANSITION_NOT_ALLOWED")


def test_module_lookup_is_memoised(p: w.People, django_assert_max_num_queries: Any) -> None:
    rule = w.new_rule(p.author)
    rev = w.published(p, rule)
    book = RuleBook(rev.effective_from)
    found = book.revision(rule.rule_key, effective.NOWHERE)
    with django_assert_max_num_queries(0):
        assert book.revision(rule.rule_key, effective.NOWHERE) is found


def test_the_numbers_of_the_proposals_are_those_of_the_decision_log() -> None:
    import csv

    folder = Path(__file__).resolve().parents[3] / "control/decisions"
    with (folder / "DECISIONS_ADDENDUM.csv").open(encoding="utf-8", newline="") as fh:
        topic = {row[0]: " ".join(row) for row in csv.reader(fh) if row}
    with (folder / "DECISION_LOG.csv").open(encoding="utf-8", newline="") as fh:
        logged = {row[0]: row[1] for row in csv.reader(fh) if len(row) > 1}  # the last row of a decision wins
    numbers = {k: v for k, v in gates.PROPOSAL_DECISION.items() if v is not None}
    assert set(gates.PROPOSAL_DECISION) - set(numbers) == {"PHASE_06_GATE"}
    for proposal, number in numbers.items():
        assert re.search(rf"{proposal}(?![0-9])", topic[number]), (proposal, number)
        # open and labelled as the log says: APPROVED by the employer, or PROVISIONAL (DEC-068 default)
        state = logged.get(number) if logged.get(number) in ("APPROVED", "PROVISIONAL") else None
        assert gates.is_open(proposal) is (state is not None), (proposal, number)
        assert rules.APPROVED_RULE_DECISIONS.get(number, "").split(" ")[0] == (state or ""), number
    assert gates.is_open("N11-2") and gates.CONDITIONAL_GATES["scope_precedence"] == "N11-12"
