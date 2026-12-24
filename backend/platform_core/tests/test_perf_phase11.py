"""PHASE_11 / 11.7 performance evidence (marker ``perf``; run with ``pytest -m perf``). SYNTHETIC data only
(«محیط آزمایشی — داده ساختگی»).

The project has **no** response-time target for these pages, so no test here passes or fails on a time: the
numbers are recorded with the machine that measured them (``ALEEKHAN_PERF_OUT=<file>`` writes them). What is
asserted is what does not depend on the machine: how many statements a further row of a page costs (four lists
need one to three, known and bounded by the page of 100), and that every row is really there. Per operation
the plan of every statement is asked from PostgreSQL and the
sequential scans of large tables are written down.

1. every GET operation of the contract over a filled database (:data:`VOLUME`), a page of 10 and of 50;
2. the evaluation of a rule, a form as a person gets it, and a simulation over the open orders;
3. one pass of the retention over many old questions, and the pass that finds nothing;
4. one question through the scripted provider: the time of the program itself, without any provider.
"""

from __future__ import annotations

import functools
import json
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

import pytest
from django.conf import settings
from django.db import connection, transaction
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from platform_core.ai import proposals, retention, runner, texts
from platform_core.ai.models import AiConversation, AiRequest, AiToolPermission
from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import give_role
from platform_core.engine.context import db_now
from platform_core.models import OutboxEvent
from platform_core.ops.models import HealthSample
from platform_core.params import layouts
from platform_core.params.layout_models import DynamicFieldValue, DynamicFieldValueSet
from platform_core.rules import simulation
from platform_core.rules.effective import evaluate_rule
from platform_core.rules.models import RuleSimulation

from . import openapi_contract as oc
from . import phase11_ai_world as a
from . import phase11_world as w
from .phase01_api import session_client
from .phase11_ai_world import running, say, use
from .phase11_api import QUERY, catalogue_rows, contract_permissions, operations, role_with, url
from .test_perf_phase01 import _latency
from .test_perf_phase01 import _record as record_with_machine

pytestmark = [pytest.mark.perf, pytest.mark.django_db]
ITERATIONS = 15
RATES = dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "1000000/min")  # not the subject here
VOLUME = {
    "platform_rule_definition": 300,
    "revisions_of_one_rule": 40,
    "platform_form_layout_revision": 40,
    "fields_of_the_layout": 60,
    "platform_dynamic_field_value": 50_000,
    "platform_ai_conversation": 5_000,
    "platform_ai_request": 25_000,
    "platform_ai_tool_call": 50_000,
    "platform_ai_source_reference": 50_000,
    "conversations_of_the_person": 300,
    "questions_of_one_conversation": 200,
    "platform_outbox_event": 50_000,
    "dead_letters": 2_000,
    "platform_health_sample": 50_000,
    "open_order_lines": 3_000,
}
LARGE = 2_000  # rows; a sequential scan of a smaller table is no finding


def clone(table: str, pk: Any, n: int, key: str = "id", **sql: str) -> None:
    """``n`` copies of one valid row with a new key. ``sql``: column -> expression over ``g`` (1 to n)."""
    from platform_core.tests.conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, "test")
    q = connection.ops.quote_name
    with connection.cursor() as cur:
        cur.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name = %s AND is_generated = 'NEVER' AND is_identity = 'NO'",
            [table],
        )
        columns = [c for (c,) in cur.fetchall()]
        given = {key: "gen_random_uuid()", **sql}
        assert set(given) <= set(columns), (table, set(given) - set(columns))
        values = ", ".join(given.get(c, f"t.{q(c)}") for c in columns)
        with _guards_off():  # they are not measured here
            cur.execute(
                f"INSERT INTO {q(table)} ({', '.join(map(q, columns))}) SELECT {values} "  # noqa: S608
                f"FROM {q(table)} t, generate_series(1, %s) g WHERE t.{q(key)} = %s",
                [n, pk],
            )
            assert cur.rowcount == n, table


@contextmanager
def _guards_off() -> Iterator[None]:
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        yield
        cur.execute("SET LOCAL session_replication_role = origin")


def in_force_since_yesterday(table: str, pk: Any) -> None:
    """The whole life of the version two days back: the program publishes for the future only."""
    times = ("created_at", "submitted_at", "decided_at", "published_at")
    earlier = ", ".join(f"{c} = {c} - interval '2 days'" for c in times)
    with _guards_off(), connection.cursor() as cur:
        cur.execute(
            f"UPDATE {table} SET {earlier}, effective_from = now() - interval '1 day' "  # noqa: S608
            "WHERE id = %s",
            [pk],
        )


def _record(name: str, data: dict[str, Any]) -> None:
    record_with_machine(
        name, {"budget_basis": "none: the project has no target; times are only recorded", **data}
    )


def analyze() -> None:
    with connection.cursor() as cur:
        cur.execute("ANALYZE")


def _scans(node: dict[str, Any]) -> list[dict[str, Any]]:
    own = []
    if node["Node Type"] == "Seq Scan":
        own = [{"table": node["Relation Name"], "filter": node.get("Filter", "")[:160]}]
    return own + [x for child in node.get("Plans", []) for x in _scans(child)]


def large_scans(statements: list[str]) -> list[dict[str, Any]]:
    """Sequential scans of large tables in the plans of these statements, each once."""
    found: dict[str, dict[str, Any]] = {}
    with connection.cursor() as cur:
        cur.execute(
            "SELECT relname, reltuples FROM pg_class WHERE relkind = 'r' AND reltuples >= %s", [LARGE]
        )
        large = dict(cur.fetchall())
        for sql in statements:
            if not sql.lstrip().upper().startswith("SELECT") or "FOR UPDATE" in sql:
                continue
            cur.execute("EXPLAIN (FORMAT JSON) " + sql.replace("%", "%%"), [])
            plan = cur.fetchone()[0][0]["Plan"]
            for scan in _scans(plan):
                if scan["table"] in large:
                    found[json.dumps(scan)] = {**scan, "rows": int(large[scan["table"]])}
    return list(found.values())


def _statements(fn: Any) -> list[str]:
    with CaptureQueriesContext(
        connection,
    ) as got:
        fn()
    return [x["sql"] for x in got.captured_queries]


# ------------------------------------------------------------------------------------------------ the volume
class Filled:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        w.world(monkeypatch)
        self.aw = a.world(monkeypatch, *a.GATES, *w.ALL, "N11-8", "N11-11", "PHASE_06_GATE", "DEC-015")
        catalogue_rows()
        self.admin = role_with([*contract_permissions(), "identity.customer.read", *a.TOOL_READS], a.OWNER)
        self.ids: dict[str, Any] = {}
        self._rules()
        self._forms()
        self._assistant()
        self._operations()
        analyze()

    def _rules(self) -> None:
        rev = f.rule_draft()
        f.golden(rev)
        f.submit(rev)
        f.approve(rev)
        f.publish(rev)
        self.rule, self.rev = rev.rule, rev
        clone(
            "platform_rule_definition",
            rev.rule_id,
            VOLUME["platform_rule_definition"],
            rule_key="'syn_perf_' || g",
        )
        clone(
            "platform_rule_revision",
            rev.pk,
            VOLUME["revisions_of_one_rule"],
            revision_no="g + 1",
            status="'SUPERSEDED'",
            superseded_at="now()",
        )
        with _guards_off(), connection.cursor() as cur:  # every version has its golden cases
            cur.execute(
                "INSERT INTO platform_rule_golden_case (id, revision_id, case_no, inputs, expected, "
                "source_ref, author_ids, created_by_id, updated_by_id, created_at, updated_at, row_version) "
                "SELECT gen_random_uuid(), r.id, c.n, g.inputs, g.expected, g.source_ref, g.author_ids, "
                "g.created_by_id, g.updated_by_id, now(), now(), 1 FROM platform_rule_golden_case g, "
                "generate_series(2, 10) c(n), platform_rule_revision r "
                "WHERE g.revision_id = %s AND r.rule_id = %s",
                [rev.pk, rev.rule_id],
            )
        sim = simulation.request_simulation(
            self._simulator(), rev.rule_id, rev.pk, expected_version=rev.row_version
        )
        self.ids |= {"rule_id": rev.rule_id, "revision_id": rev.pk, "simulation_id": sim.pk}

    def _simulator(self) -> Any:
        from platform_core.devtools.engine_fixtures import caller

        return caller(self.admin)

    def _forms(self) -> None:
        made = [f.dynamic_field() for _ in range(VOLUME["fields_of_the_layout"] - 1)]
        entries = [f.entry("display_name_fa", 1), *(f.entry(d.field_key, i) for i, d in enumerate(made, 2))]
        lay = f.layout()
        rev = f.published_layout(lay, entries)
        clone(
            "platform_form_layout_revision",
            rev.pk,
            VOLUME["platform_form_layout_revision"],
            revision_no="g + 1",
            status="'SUPERSEDED'",
            superseded_at="now()",
        )
        in_force_since_yesterday("platform_form_layout_revision", rev.pk)
        self.customer = f2.customer()
        vs = DynamicFieldValueSet.objects.create(entity_scope="customer", entity_id=self.customer.pk)
        for d in made[:10]:
            DynamicFieldValue.objects.create(value_set=vs, field=d, value="syn")
        sets = VOLUME["platform_dynamic_field_value"] // 10
        clone("platform_dynamic_field_value_set", vs.pk, sets, entity_id="gen_random_uuid()")
        with _guards_off(), connection.cursor() as cur:
            cur.execute(
                "INSERT INTO platform_dynamic_field_value (id, value_set_id, field_id, value, created_at, "
                "updated_at, row_version) "
                "SELECT gen_random_uuid(), s.id, v.field_id, v.value, now(), now(), 1 "
                "FROM platform_dynamic_field_value_set s, platform_dynamic_field_value v "
                "WHERE v.value_set_id = %s AND s.id <> %s",
                [vs.pk, vs.pk],
            )
        self.layout = lay
        self.ids |= {"layout_id": lay.pk, "field_key": made[0].field_key, "entity_id": self.customer.pk}
        self.form_revision = rev.pk

    def _assistant(self) -> None:
        aw, no = self.aw, self.aw.order.order_no
        give_role(self.admin, a.SEES)
        me = type(aw.seer)(self.admin, self._simulator())
        with running(aw, use("order_lookup", order=no), say(f"سفارش {no} آماده است [1]", 1)):
            r = a.answered(me, f"وضعیت سفارش {no} برای {a.CUSTOMER}")
        assert r.state == "ANSWERED"
        talks, asks = [], []
        ref = r.key_ref
        for i in range(VOLUME["conversations_of_the_person"]):
            pk = uuid.uuid4()
            _k, sealed = texts.seal(f"گفتگوی ساختگی {i}", pk, "title", ref)
            talks.append(AiConversation(pk=pk, owner=self.admin, title_ciphertext=sealed, key_ref=ref))
        AiConversation.objects.bulk_create(talks)
        for i in range(VOLUME["questions_of_one_conversation"]):
            pk = uuid.uuid4()
            q, sent = (
                texts.seal(f"پرسش ساختگی {i}", pk, c, ref)[1] for c in ("question", "outbound_question")
            )
            asks.append(
                AiRequest(
                    pk=pk,
                    conversation_id=r.conversation_id,
                    state="REFUSED",
                    key_ref=ref,
                    refusal_reason="PROVIDER_DISABLED",
                    finished_at=db_now(),
                    question_ciphertext=q,
                    outbound_question_ciphertext=sent,
                    policy_version=r.policy_version,
                )
            )
        AiRequest.objects.bulk_create(asks)
        # other people: rows of another owner; their texts are never opened here
        other = f.conversation()
        clone(
            "platform_ai_conversation",
            other.pk,
            VOLUME["platform_ai_conversation"],
            created_at="now() - g * interval '20 minutes'",
        )
        clone(
            "platform_ai_request",
            r.pk,
            VOLUME["platform_ai_request"],
            conversation_id="(SELECT id FROM platform_ai_conversation "  # noqa: S608 - a key of this test
            f"WHERE owner_id = '{other.owner_id}' "
            "AND id <> t.id ORDER BY id OFFSET 0 LIMIT 1)",
            created_at="now() - g * interval '4 minutes'",
        )
        with _guards_off(), connection.cursor() as cur:
            cur.execute(
                "WITH c AS (SELECT id, row_number() OVER (ORDER BY id) - 1 AS n "
                "FROM platform_ai_conversation "
                "WHERE owner_id = %s), r AS (SELECT id, row_number() OVER (ORDER BY created_at) AS n "
                "FROM platform_ai_request WHERE conversation_id IN (SELECT id FROM c)) "
                "UPDATE platform_ai_request t SET conversation_id = c.id FROM c, r "
                "WHERE t.id = r.id AND c.n = r.n %% %s",
                [other.owner_id, VOLUME["platform_ai_conversation"]],
            )
            for table, link in (
                ("platform_ai_tool_call", "call_no"),
                ("platform_ai_source_reference", "source_no"),
            ):
                cur.execute(
                    "SELECT string_agg(quote_ident(column_name), ', ') FROM information_schema.columns "
                    "WHERE table_name = %s AND column_name NOT IN ('id', 'request_id', %s)",
                    [table, link],
                )
                rest = cur.fetchone()[0]
                cur.execute(
                    f"INSERT INTO {table} (id, request_id, {link}, {rest}) "  # noqa: S608
                    "SELECT gen_random_uuid(), q.id, g, "
                    f"{', '.join('t.' + c.strip() for c in rest.split(','))} "
                    f"FROM {table} t, platform_ai_request q, "
                    "generate_series(1, 2) g WHERE t.request_id = %s "
                    "AND q.id <> t.request_id AND q.state = 'ANSWERED'",
                    [r.pk],
                )
                assert cur.rowcount == VOLUME[table]
        proposals.create(me.caller, r.pk, text="یادداشت ساختگی")
        permission = AiToolPermission.objects.all()[0]
        self.ids |= {"conversation_id": r.conversation_id, "ai_request_id": r.pk, "request_id": r.pk}
        self.ids |= {"tool_permission_id": permission.pk, "permission_id": permission.pk}

    def _operations(self) -> None:
        dead = OutboxEvent.objects.create(
            event_type="platform.synthetic.drill_seeded",
            aggregate_version=1,
            aggregate_type="platform.synthetic",
            aggregate_id="syn-perf",
            actor_type="SYSTEM",
            payload={"label": "synthetic"},
            delivery_status="DEAD_LETTER",
        )
        clone(
            "platform_outbox_event",
            dead.event_id,
            VOLUME["dead_letters"],
            "event_id",
            aggregate_id="'syn-dead-' || g",
        )
        clone(
            "platform_outbox_event",
            dead.event_id,
            VOLUME["platform_outbox_event"],
            "event_id",
            aggregate_id="'syn-' || g",
            delivery_status="'ACKED'",
            acked_at="now()",
            dispatched_at="now()",
        )
        s = HealthSample.objects.create(
            subsystem_key="database", state="UP", reason_codes=[], sampled_at=db_now()
        )
        clone(
            "platform_health_sample",
            s.pk,
            VOLUME["platform_health_sample"],
            sampled_at="now() - g * interval '1 minute'",
        )
        self.ids |= {"queue_key": "event_outbox"}


@pytest.fixture
def filled(monkeypatch: pytest.MonkeyPatch) -> Filled:
    with override_settings(ALEEKHAN_THROTTLE_RATES=RATES):
        return Filled(monkeypatch)


# ------------------------------------------------------------------------------------------------ 1. reads
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_phase11_reads(filled: Filled) -> None:
    c = session_client(filled.admin)
    results: dict[str, Any] = {}
    grows: dict[str, Any] = {}
    now = db_now()
    window = {"from": (now - timedelta(days=30)).isoformat(), "to": (now + timedelta(days=1)).isoformat()}
    window = {k: v.replace("+00:00", "Z") for k, v in window.items()}
    query = {
        **QUERY,
        "listHealthSamples": window,
        "listAiRequestAudit": window,
        "listAiUsage": {"day_from": "2020-01-01", "day_to": "2099-01-01"},
    }
    for path, method, op in operations():
        if method != "get":
            continue
        name, ids = op["operationId"], dict(filled.ids)
        if "/form-layouts/" in path:
            ids["revision_id"] = filled.form_revision
        target = oc.BASE_PATH + url(path, **ids)
        params = query.get(name, {})

        def read(size: int | None = None, target: str = target, params: Any = params) -> Any:
            r = c.get(target, {**params, **({"page_size": size} if size else {})})
            assert r.status_code == 200, (target, r.status_code, r.content[:300])
            return json.loads(r.content)

        body = read()
        pages = isinstance(body, dict) and "page" in body
        read()  # the caches of the process are warm
        small, large = (functools.partial(read, n if pages else None) for n in (10, 50))
        few, many = _statements(small), _statements(large)
        rows = len(read(50)["items"]) if pages else 0
        if rows > 10 and len(many) > len(few):
            grows[name] = round((len(many) - len(few)) / (rows - 10), 1)
        results[name] = {
            **_latency(large, ITERATIONS),
            "rows": rows if pages else None,
            "statements": {"page_10": len(few), "page_50": len(many)} if pages else len(many),
            "sequential_scans_of_large_tables": large_scans(many),
        }
    _record("reads", {"volume": VOLUME, "statements_per_further_row_of_a_page": grows, "results": results})
    assert len(results) == 38
    # a page has at most 100 rows; more than three statements for one row would be a new fault
    assert set(grows) <= {"listRules", "listRuleRevisions", "listDeadLetters", "listAiRequests"}, grows
    assert max(grows.values(), default=0) <= 3, grows
    assert results["getEffectiveFormLayout"]["statements"] < 80  # not one check of the rights per field


# ------------------------------------------------------------------------------------------------ 2. rules
def test_perf_phase11_rules_and_forms(filled: Filled, monkeypatch: pytest.MonkeyPatch) -> None:
    me = filled._simulator()
    in_force_since_yesterday("platform_rule_revision", filled.rev.pk)
    line = CustomerOrderLine.objects.get(order=filled.aw.order)
    orders, n = "commercial_customer_order", VOLUME["open_order_lines"]
    clone(orders, filled.aw.order.pk, n, order_no="'SYN-PERF-' || g")
    clone(
        "commercial_customer_order_line",
        line.pk,
        n,
        line_no="g + 1",
        serial_id="NULL",
        status="'OPEN'",
        order_version="0",
    )
    with _guards_off(), connection.cursor() as cur:  # one line per order
        cur.execute(
            "WITH o AS (SELECT id, row_number() OVER (ORDER BY id) n FROM commercial_customer_order "
            "WHERE order_no LIKE 'SYN-PERF-%%'), l AS (SELECT id, row_number() OVER (ORDER BY id) n "
            "FROM commercial_customer_order_line WHERE serial_id IS NULL AND status = 'OPEN') "
            "UPDATE commercial_customer_order_line t SET order_id = o.id FROM o, l "
            "WHERE t.id = l.id AND o.n = l.n"
        )
    analyze()
    key = filled.rule.rule_key

    def alone() -> None:
        assert evaluate_rule(key, {"syn_input": "1"}).value == "2"

    p = w.people()
    big = {"op": "GT", "args": [f.var("order_line_quantity"), {**f.lit("0"), "uom": line.uom_id}]}
    rule = w.new_rule(p.author)
    rev = w.draft(
        p.author,
        rule,
        inputs=[f.inp("order_line_quantity", "INTEGER", line.uom_id)],
        expression={"op": "IF", "args": [big, f.lit("10"), f.lit("20")]},
    )
    s = simulation.request_simulation(me, rule.pk, rev.pk, expected_version=rev.row_version)
    began = time.perf_counter()
    done: list[str] = _statements(lambda: simulation.run_simulation(s.pk))
    seconds = time.perf_counter() - began
    got = RuleSimulation.objects.get(pk=s.pk)
    counted = {i["domain"]: i.get("affected_count") for i in got.impacts}
    assert got.state == "SUCCEEDED" and counted["ORDERS"] == n + 1, (got.state, got.impacts)

    def layout() -> dict[str, Any]:
        return layouts.effective_layout(me, "customer")

    assert len(layout()["fields"]) == VOLUME["fields_of_the_layout"]
    _record(
        "rules_and_forms",
        {
            "evaluate_rule": {**_latency(alone, 200), "statements": len(_statements(alone))},
            "evaluate_rule_plan": large_scans(_statements(alone)),
            "effective_layout": {**_latency(layout, ITERATIONS), "statements": len(_statements(layout))},
            "simulation": {
                "orders": n + 1,
                "seconds": round(seconds, 2),
                "statements": len(done),
                "sequential_scans_of_large_tables": large_scans(done),
            },
        },
    )
    assert len(done) < 60  # not one statement per order


# ---------------------------------------------------------------------------------------------- 3. retention
def test_perf_phase11_retention(filled: Filled, monkeypatch: pytest.MonkeyPatch) -> None:
    now = db_now()
    monkeypatch.setattr(retention, "db_now", lambda using="default": now + timedelta(days=200))
    waiting = AiRequest.objects.filter(text_deleted_at__isnull=True).count()
    assert waiting > VOLUME["platform_ai_request"]
    overdue_plan = large_scans(_statements(lambda: retention.overdue()))
    began = time.perf_counter()
    first = _statements(retention.purge_texts)
    batch = time.perf_counter() - began
    began = time.perf_counter()
    stats = retention.purge_all()
    seconds = time.perf_counter() - began
    assert not AiRequest.objects.filter(text_deleted_at__isnull=True).exists()
    assert stats["questions"] + retention.BATCH == waiting and stats["failed"] == 0 == retention.overdue()
    analyze()
    _record(
        "retention",
        {
            "questions": waiting,
            "conversations": AiConversation.objects.count(),
            "batch_size": retention.BATCH,
            "one_batch": {"seconds": round(batch, 3), "statements": len(first)},
            "the_rest": {
                "seconds": round(seconds, 2),
                "questions_per_s": round(stats["questions"] / seconds),
            },
            "nothing_left": _latency(retention.purge_all, ITERATIONS),
            "overdue_plan": overdue_plan,
            "batch_plan": large_scans(first),
            "nothing_left_plan": large_scans(_statements(retention.purge_all)),
        },
    )


# ---------------------------------------------------------------------------------------------- 4. a question
def test_perf_phase11_a_question(filled: Filled) -> None:
    aw, no = filled.aw, filled.aw.order.order_no
    steps = (
        use("order_lookup", order=no),
        use("serial_tracking", serial=aw.serial.serial_number),
        say("[1]", 1),
    )
    took = []
    with running(aw, *steps) as provider:
        for _ in range(5):
            provider.messages.clear()
            r = a.ask(aw.seer, f"وضعیت سفارش {no} سریال {aw.serial.serial_number}")
            began = time.perf_counter()
            statements = _statements(lambda pk=r.pk: runner.run_question(pk))
            took.append((time.perf_counter() - began) * 1000)
            r.refresh_from_db()
            assert r.state == "ANSWERED", r.refusal_reason
    _record(
        "a_question",
        {
            "ms": [round(x, 1) for x in took],
            "statements": len(statements),
            "tool_calls": 2,
            "note": "scripted provider: no network, no time of a model",
            "sequential_scans_of_large_tables": large_scans(statements),
        },
    )
