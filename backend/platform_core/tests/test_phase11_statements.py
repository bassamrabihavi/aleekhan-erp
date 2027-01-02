"""PHASE_11 / 11.8: the lists, the tool list, health and queues read once what they need, and the names of
people are shown only to a reader of the user directory. Synthetic data only («محیط آزمایشی — داده ساختگی»).

Statements: a longer page costs no further statement, and the answer of the page is the one of a plain
row-by-row reading written here again (:func:`slow_rule` and the others), so the two cannot agree by sharing
a mistake. The permissions exist only in the throw-away test database (``phase11_api``).
"""

from __future__ import annotations

import functools
import json
import uuid
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from unittest import mock

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.ai import conversations, texts, tool_policy, tools
from platform_core.ai.models import AiRequest, AiSourceReference, AiToolPermission
from platform_core.ai.policy import TOOLS
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import caller, give_role
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.identity.models import Role, RolePermission, User
from platform_core.models import IdempotencyRecord, OutboxEvent
from platform_core.ops import dead_letters, health
from platform_core.ops.assistant_health import assistant_health
from platform_core.rules import effective, golden, registry
from platform_core.rules.models import RuleDefinition, RuleGoldenCase, RuleRevision

from . import phase11_ai_world as a
from . import phase11_world as w
from . import test_phase11_fields as fields_test
from .phase01_api import get, if_match, post, session_client
from .phase11_ai_world import running, say, use
from .phase11_api import catalogue_rows, contract_permissions, ok, role_with
from .test_phase11_monitoring import dead_letter

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
RULES, REVS = "/admin/rules", "/admin/rules/{rule_id}/revisions"
LAYS = "/admin/form-layouts/{layout_id}/revisions"
RETIRED = "/admin/dynamic-fields/{field_key}/retirements"
USERS = "platform.identity.user.read"
NAMED = {"created_by_name", "approved_by_name", "published_by_name", "requested_by_name", "decided_by_name"}


def statements(fn: Callable[[], Any]) -> tuple[int, Any]:
    with CaptureQueriesContext(connection) as got:
        out = fn()
    return len(got.captured_queries), out


def plain(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


def reader(*directory: str) -> User:
    """Every permission of the contract; ``directory``: also the right to see users, as the owner has it."""
    catalogue_rows()
    who = role_with(contract_permissions())
    if directory:
        give_role(who, _uncapped(*directory))
    return who


def _uncapped(*actions: str) -> str:
    """A role without a sensitivity cap: a capped right shows nobody in the user directory."""
    code = f"syn_{uuid.uuid4().hex[:10]}"
    role = Role.objects.create(code=code, name_fa="نقش ساختگی آزمون", kind="BUSINESS", status="DRAFT")
    for action in actions:
        RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
    Role.objects.filter(pk=role.pk).update(status="ACTIVE", matrix_version="1.0")
    return code


# ======================================================================== statements and answers
def slow_rule(r: RuleDefinition) -> tuple[str | None, int]:
    """Current revision and the number in review, read for one rule alone."""
    started = RuleRevision.objects.filter(
        rule=r, status__in=("PUBLISHED", "SUPERSEDED"), effective_from__lte=db_now()
    )
    newest: dict[Any, RuleRevision] = {}
    for rev in sorted(started, key=lambda x: (x.published_at, x.revision_no)):
        newest[(rev.scope_level, effective.scope_entity(rev))] = rev
    factory = [v for k, v in newest.items() if k[0] == "FACTORY"]
    rows = factory or list(newest.values())
    current = str(rows[0].pk) if len(rows) == 1 else None
    return current, RuleRevision.objects.filter(rule=r, status="IN_REVIEW").count()


def in_force(rev: RuleRevision) -> None:
    """TEST-ONLY: the whole life of the version two days back; the program publishes for the future only."""
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        cur.execute(
            "UPDATE platform_rule_revision SET created_at = created_at - interval '2 days', "
            "submitted_at = submitted_at - interval '2 days', decided_at = decided_at - interval '2 days', "
            "published_at = published_at - interval '2 days', effective_from = now() - interval '1 day' "
            "WHERE id = %s",
            [rev.pk],
        )
        cur.execute("SET session_replication_role = origin")


def test_the_list_of_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    p, me = w.people(), caller(reader())
    for _ in range(3):
        w.draft(p.author, w.new_rule(p.author))
        w.submitted(p.author, w.new_rule(p.author))
        in_force(w.published(p, w.new_rule(p.author)))
    units = [{"level": "UNIT", "entity_id": str(org_unit().pk)} for _ in range(2)]
    for scopes in ([*units[:1], w.FACTORY], [w.FACTORY, *units], units, units[:1]):  # factory first, else one
        rule = w.new_rule(p.author)
        for scope in scopes:
            in_force(w.published(p, rule, scope=scope))
    few, _ = statements(lambda: registry.rule_page(me, limit=3))
    many, (rows, _last) = statements(lambda: registry.rule_page(me, limit=100))
    own = [r for r in rows if r["origin"] == "REGISTRY"]
    assert len(own) == 13 and many <= few + len(rows) - len(own)  # one per rule of another module, no more
    for r in own:
        rule = RuleDefinition.objects.get(pk=r["rule_id"])
        assert (r["current_revision_id"], r["in_review_count"]) == slow_rule(rule), r
        assert r == registry.rule_view(rule) == registry.get_rule(me, rule.pk)
    assert {bool(r["current_revision_id"]) for r in own} == {True, False}
    assert [bool(slow_rule(x)[0]) for x in RuleDefinition.objects.order_by("created_at")][-4:] == [
        True, True, False, True,
    ]  # fmt: skip
    assert {r["in_review_count"] for r in own} == {0, 1}
    keys = [(r["group"], r["rule_key"]) for r in rows]
    assert keys == sorted(keys) and registry.list_rules(me) == rows


def test_the_versions_of_a_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    p, me = w.people(), caller(reader())
    rule = w.new_rule(p.author)
    first = w.published(p, rule)
    w.published(
        p,
        rule,
        cases=[w.case(1), w.case(2, {"syn_input": "4"}, "5"), w.case(3, {"syn_input": "0"}, "1")],
    )
    back = w.put_back(p, rule, first)
    w.published(p, rule)
    w.put_back(p, rule, back)  # a version that repeats one that repeats another
    bad = w.draft(p.author, rule)
    registry.add_golden_cases(
        p.author.caller, rule.pk, bad.pk, expected_version=bad.row_version, cases=[w.case(1, expected="9")]
    )
    w.draft(p.author, rule)  # no case at all
    revs = list(registry.revision_rows(me, rule.pk))
    assert len(revs) == 7
    few, _ = statements(lambda: registry.revision_views(revs[-2:]))
    many, rows = statements(lambda: registry.revision_views(revs))
    assert few <= 2 and many <= 2
    assert statements(lambda: registry.revision_views([]))[0] <= 1
    for r, rev in zip(rows, revs, strict=True):
        source = rev
        while source.restored_from_id is not None:
            source = RuleRevision.objects.get(pk=source.restored_from_id)
        cases = RuleGoldenCase.objects.filter(revision=source)
        passes = golden.verdict(effective.compiled(rev))
        assert r["golden_case_count"] == cases.count()
        assert r["golden_passed"] is (cases.exists() and all(passes(c) for c in cases))
        assert r == registry.revision_view(rev) == registry.get_revision(me, rule.pk, rev.pk)
    assert [r["golden_case_count"] for r in rows] == [0, 1, 1, 1, 1, 3, 1]
    assert [r["golden_passed"] for r in rows] == [False, False, True, True, True, True, True]


def test_the_list_of_dead_letters(monkeypatch: pytest.MonkeyPatch) -> None:
    me = caller(reader())
    dead = [dead_letter() for _ in range(5)]
    now = db_now()
    stamps = {"ACKED": {"acked_at": now}, "DISCARDED": {"discarded_at": now}}
    for n, d in enumerate(dead):  # n later events wait behind the n-th, and three that do not count
        for state in [*["PENDING"] * n, "ACKED", "DISCARDED", "DEAD_LETTER"]:
            OutboxEvent.objects.create(
                event_type=d.event_type, aggregate_version=1, aggregate_type=d.aggregate_type,
                aggregate_id=d.aggregate_id, actor_type="SYSTEM", payload={"label": "synthetic"},
                delivery_status=state, **stamps.get(state, {}),
            )  # fmt: skip
    few, _ = statements(lambda: dead_letters.dead_letters(me, limit=2))
    many, rows = statements(lambda: dead_letters.dead_letters(me, limit=100))
    assert many == few and len(rows) == 10
    held = {x.row.event_id: x.row.held_behind for x in rows}
    assert [held[d.event_id] for d in dead] == [0, 1, 2, 3, 4]
    for x in rows:
        d = OutboxEvent.objects.get(event_id=x.row.event_id)
        behind = OutboxEvent.objects.filter(
            aggregate_type=d.aggregate_type, aggregate_id=d.aggregate_id, id__gt=d.pk,
            delivery_status__in=("PENDING", "FAILED", "DISPATCHED"),
        )  # fmt: skip
        assert x.row.held_behind == behind.count() and x.row_version == d.row_version
    assert dead_letters.list_dead_letters() == [x.row for x in rows]  # the console


def test_the_questions_of_a_conversation(monkeypatch: pytest.MonkeyPatch) -> None:
    aw = a.world(monkeypatch)
    no, lone = aw.order.order_no, a.talk(aw.seer)
    talk = a.talk(aw.seer)
    with running(aw, use("order_lookup", order=no), say(f"سفارش {no} آماده است [1]", 1)) as provider:
        for n in range(8):
            provider.messages.clear()
            for where in (lone, talk)[(n > 1) :]:
                provider.messages.clear()
                r = a.answered(aw.seer, f"وضعیت سفارش {no} برای {a.CUSTOMER} {n}", talk_id=where.pk)
                assert r.state == "ANSWERED", r.refusal_reason
        a.ask(aw.seer, "پرسش بدون نام", talk_id=talk.pk, confirm=False)
        read, me = conversations.requests, aw.seer.caller
        few, two = statements(lambda: read(me, lone.pk))
        many, rows = statements(lambda: read(me, talk.pk))
        assert (len(two), len(rows)) == (2, 9) and many == few
        for r in rows:
            row = AiRequest.objects.get(pk=r["request_id"])
            assert r == conversations.request(me, row.pk)
            sources = AiSourceReference.objects.filter(request=row).order_by("source_no")
            assert [s["source_no"] for s in r["sources"]] == [s.source_no for s in sources]
            question = texts.reveal(row.question_ciphertext, row.pk, "question", row.key_ref)
            assert question is not None and a.CUSTOMER not in question  # stored with the placeholder
        named = [r for r in rows if a.CUSTOMER in r["question"]]
        assert len(named) == 8 and all(len(r["sources"]) == 1 and r["answer_text"] for r in named)

        a.take_roles(aw.seer)  # the rights are asked again at the next display, not remembered
        give_role(aw.seer.user, "employee")
        later = read(caller(aw.seer.user), talk.pk)
        assert a.CUSTOMER not in json.dumps(later, default=str, ensure_ascii=False)
        assert [r["answer_withheld"] for r in later] == [r in named for r in rows]
        assert not any(r["sources"] or r["answer_text"] for r in later)


def _each_tool(who: Who, known: Any = TOOLS) -> dict[str, str | None]:
    return {k: tools.closed_for(who.caller, t) for k, t in known.items()}


def test_the_tools_of_a_person(monkeypatch: pytest.MonkeyPatch) -> None:
    aw = a.world(monkeypatch)
    a.grant_tools(aw)
    a.grant_tools(aw, "order_lookup", roles=(a.OWNER,))
    twice = holder(a.SEES)
    give_role(twice.user, "employee")
    nobody = holder("employee")
    seen = set()
    for who in (aw.seer, aw.blind, aw.plain, aw.owner, twice, nobody):
        n, rows = statements(functools.partial(tool_policy.my_tools, who.caller))
        assert [r["tool_key"] for r in rows] == list(TOOLS)
        each, slow = statements(functools.partial(_each_tool, who))
        assert tools.closed_for_all(who.caller) == slow
        assert n < 45 and (who is not aw.seer or n < each), (n, each)  # once per right, not per tool
        seen |= set(slow.values())
    assert {None, "PERMISSION_MISSING", "AI_DATA_NOT_APPROVED"} <= seen
    # the class of the permission counts, and a permission of another role does not
    for t in AiToolPermission.objects.filter(role__code=a.SEES).exclude(tool_key="order_lookup"):
        tool_policy.revoke(aw.owner.caller, t.pk, expected_version=t.row_version, reason="synthetic")
    for who in (aw.seer, twice):
        slow = _each_tool(who)
        assert tools.closed_for_all(who.caller) == slow
        assert ("TOOL_NOT_GRANTED" in slow.values()) is (who is aw.seer)
    assert _each_tool(aw.seer)["order_lookup"] is None  # granted for S1; were its data S2, that is too little
    higher = replace(TOOLS["order_lookup"], data_class="S2")
    changed = {**TOOLS, "order_lookup": higher}
    monkeypatch.setattr(tools, "TOOLS", changed)
    slow = _each_tool(aw.seer, changed)
    assert tools.closed_for_all(aw.seer.caller) == slow and slow["order_lookup"] == "TOOL_NOT_GRANTED"


def test_health_and_queues_read_each_figure_once(monkeypatch: pytest.MonkeyPatch) -> None:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL, "N11-8")
    me = caller(reader())
    dead_letter()
    with CaptureQueriesContext(connection) as got:
        rows = health.queues(me)
    whole = len(got.captured_queries)
    texts_of = [q["sql"] for q in got.captured_queries]
    assert whole <= 60 and [r["queue_key"] for r in rows] == [k for k, _ in health.QUEUES]
    for foreign in ("platform_import_batch", "bom_dry_run", "platform_ai_gateway"):  # no queue of this list
        assert not [q for q in texts_of if foreign in q], foreign
    for r in rows:
        n, one = statements(functools.partial(health.queue, me, r["queue_key"]))
        assert n < whole / 2
        assert {**one, "as_of": 0, "oldest_waiting_age_seconds": 0} == {
            **r, "as_of": 0, "oldest_waiting_age_seconds": 0,
        }  # fmt: skip
    with pytest.raises(NotFound):
        health.queue(me, "syn_unknown")

    counted = mock.Mock(side_effect=assistant_health)
    monkeypatch.setattr(health, "assistant_health", counted)
    items = health.subsystem_health(me)["items"]
    assert counted.call_count == 1
    by = {i["subsystem_key"]: i for i in items}
    for key, _name, read in health.SUBSYSTEMS:
        alone = read()
        assert (by[key]["state"], tuple(by[key]["reason_codes"])) == (str(alone.state), alone.reason_codes)

    def broken(**kw: Any) -> Any:
        raise RuntimeError("synthetic")

    monkeypatch.setattr(health, "assistant_health", broken)
    by = {i["subsystem_key"]: i for i in health.subsystem_health(me)["items"]}
    failed = {k for k, i in by.items() if i["reason_codes"] == ["READING_FAILED"]}
    assert failed == {"ai_assistant", "ai_text_retention"}


# ================================================================================= names of people
def _without_names(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _without_names(v) for k, v in value.items() if k not in NAMED}
    return [_without_names(v) for v in value] if isinstance(value, list) else value


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    return {k for v in value for k in _keys(v)} if isinstance(value, list) else set()


def _pages(monkeypatch: pytest.MonkeyPatch) -> tuple[w.People, dict[tuple[str, str], str]]:
    """Every answer that shows a person: contract path -> address."""
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    w.grant(w.AUTHOR, "platform.config.field.define")
    p = w.people()
    rule = w.new_rule(p.author)
    rev = w.published(p, rule)
    in_force(rev)
    w.draft(p.author, rule)
    lay = fields_test.layout_of(p.author)
    form = fields_test.published(p, lay)
    fields_test.draft(p.author, lay)
    d = f.dynamic_field()
    w.ask_retirement(p.checker, d)
    r, y = REVS.format(rule_id=rule.pk), LAYS.format(layout_id=lay.pk)
    return p, {
        (REVS, "list"): r,
        (REVS + "/{revision_id}", "one"): f"{r}/{rev.pk}",
        ("/admin/rules/{rule_id}/effective", "one"): f"/admin/rules/{rule.pk}/effective",
        (LAYS, "list"): y,
        (LAYS + "/{revision_id}", "one"): f"{y}/{form.pk}",
        (RETIRED, "list"): RETIRED.format(field_key=d.field_key),
    }


def test_names_only_for_a_reader_of_the_user_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    p, pages = _pages(monkeypatch)
    people = {str(x.user.pk): x.user.display_name for x in (p.author, p.checker)}
    sees, blind = session_client(reader(USERS)), session_client(reader())
    unit = reader()  # the right in one unit only is not the right of the directory
    give_role(unit, _uncapped(USERS), scope_kind="ORG_UNIT", scope_unit=org_unit())
    listed = {u["user_id"] for u in get(sees, "/admin/users", {"page_size": 100}).json()["items"]}
    assert people.keys() <= listed  # the same people as the directory shows
    for c in (blind, session_client(unit)):
        for (path, _kind), address in pages.items():
            full = ok(get(sees, address), path, "get")
            answer = get(c, address)
            short = ok(answer, path, "get")
            if "at" in short:  # the time of the question
                short["at"] = full["at"]
            assert short == _without_names(full), path
            raw = answer.content.decode()
            assert not _keys(short) & NAMED, path
            assert not any(n in raw or json.dumps(n)[1:-1] in raw for n in people.values()), path
    for (path, kind), address in pages.items():
        full = ok(get(sees, address), path, "get")
        rows = full["items"] if kind == "list" else [full.get("revision", full)]
        assert rows and any(_keys(r) & NAMED for r in rows)
        for r in rows:
            columns = [k for k in NAMED if k in r]
            assert len(columns) == (2 if path == RETIRED else 3), path
            for k in columns:
                who = r[k.removesuffix("_name")]
                assert r[k] == (None if who is None else people[who]), (path, k)
    one = ok(get(sees, pages[(LAYS + "/{revision_id}", "one")]), LAYS + "/{revision_id}", "get")
    assert people[one["published_by"]] == p.checker.user.display_name == one["published_by_name"]


def test_the_answer_of_a_write_never_holds_a_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """It is stored for the ``Idempotency-Key`` and shown again, also after the right is gone."""
    p, _addresses = _pages(monkeypatch)
    me = reader(USERS)
    c = session_client(me)
    rule = w.new_rule(p.author)
    rev = w.submitted(p.author, rule)
    path = REVS + "/{revision_id}/approve"
    address = f"{REVS.format(rule_id=rule.pk)}/{rev.pk}/approve"
    headers = if_match(rev.row_version)
    done = post(c, address, {"reason": "synthetic"}, **headers)
    answer = ok(done, path)
    again = post(c, address, {"reason": "synthetic"}, **headers)
    assert ok(again, path) == answer and again["Idempotent-Replayed"] == "true"
    assert answer["approved_by"] == str(me.pk) and not _keys(answer) & NAMED
    stored = json.dumps(list(IdempotencyRecord.objects.values()), default=str, ensure_ascii=False)
    assert str(me.pk) in stored and "_by_name" not in stored
    assert me.display_name not in stored and p.author.user.display_name not in stored


def test_names_cost_the_same_whatever_the_page_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    _p, pages = _pages(monkeypatch)
    sees = session_client(reader(USERS))
    for (path, kind), address in pages.items():
        if kind == "list" and path != RETIRED:  # a field has one open request at a time
            get(sees, address)
            one, all_of_them = (
                statements(functools.partial(get, sees, address, {"page_size": n})) for n in (1, 50)
            )
            assert len(all_of_them[1].json()["items"]) > len(one[1].json()["items"]) == 1
            assert all_of_them[0] == one[0], (address, one[0], all_of_them[0])
