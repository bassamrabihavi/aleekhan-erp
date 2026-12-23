"""PHASE_10 / 10.3 metrics engine: value, state and hash of a snapshot (pure), the dictionary, stored
snapshots with lineage, query and drill-down on PostgreSQL. SYNTHETIC metrics only: no metric, formula or
target of the factory is defined here (P10-D7 is open)."""

from __future__ import annotations

import datetime as dt
import functools
import json
import uuid
from collections.abc import Callable
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from platform_core.analytics import commands, metrics, policy, pure, refusals
from platform_core.analytics.models import Metric, MetricLineage, MetricRevision, MetricSnapshot
from platform_core.analytics.pure import Computation, SourceRow, Watermark
from platform_core.analytics.refusals import M10
from platform_core.costing.refusals import R10
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.errors import AccessDenied, AleekhanError, ErrorCode, NotFound
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.tests import phase10_world as w
from platform_core.tests import test_api_contract_planned_phase10 as contract
from platform_core.tests.test_phase10_engine_services import matches

D = Decimal
NOW = dt.datetime(2020, 2, 1, 8, 0, tzinfo=dt.UTC)
CLASS, MEMBER = "engineering_resource_class", "workforce_member"
PERIOD: dict[str, Any] = {"period_from": dt.date(2020, 1, 1), "period_to": dt.date(2020, 1, 31)}
METRIC = ("analytics.metric.read", "analytics.metric.manage", "analytics.metric.approve")
BODY: dict[str, Any] = {
    "metric_code": "syn_metric", "name_fa": "سنجهٔ ساختگی", "formula_key": "syn_sum",
    "formula_text": "synthetic formula", "unit": "count", "required_sources": [CLASS, MEMBER],
    "allowed_dimensions": ["line", "shift"], "owner_unit": "synthetic unit",
}  # fmt: skip


@pytest.fixture(autouse=True)
def names(monkeypatch: pytest.MonkeyPatch) -> None:
    w.approve_metric_names(monkeypatch)


def uid(n: int) -> uuid.UUID:
    return uuid.UUID(int=n)


def refused(code: R10 | M10, fn: Callable[..., Any], /, *args: Any, **kw: Any) -> AleekhanError:
    with pytest.raises(AleekhanError) as info:
        fn(*args, **kw)
    assert code.value in [e.code for e in info.value.errors], (info.value.code, info.value.errors)
    return info.value


def computed(*rows: SourceRow, **over: Any) -> Computation:
    data: dict[str, Any] = {
        "watermarks": (Watermark(CLASS, NOW), Watermark(MEMBER, NOW)),
        "coverage": (1, 2),
        "rows": rows,
        **over,
    }
    return Computation(**data)


# ------------------------------------------------------------------------------------------------ pure
resolve = functools.partial(pure.resolve, now=NOW + dt.timedelta(days=1))


REQUIRED = (CLASS, MEMBER)


@given(st.lists(st.decimals(min_value=-(10**9), max_value=10**9, places=6), min_size=1, max_size=20))
def test_the_value_is_the_exact_sum_of_its_lineage_in_any_order(parts: list[Decimal]) -> None:
    rows = [SourceRow(CLASS, uid(n), p) for n, p in enumerate(parts)]
    one, two = computed(*rows), computed(*reversed(rows))
    a, b = resolve(one, REQUIRED), resolve(two, REQUIRED)
    assert a == b and a.state == "OK" and a.value == sum(parts) == sum(r.contribution for r in a.lineage)
    keys: dict[str, Any] = {"revision_id": uid(1), "dimensions": {}, "period": (NOW.date(), NOW.date())}
    assert pure.input_hash(one, a, **keys) == pure.input_hash(two, b, **keys)


def test_a_true_zero_needs_a_row_that_was_read() -> None:
    nothing = resolve(computed(), REQUIRED)
    assert (nothing.state, nothing.value, nothing.lineage) == ("UNAVAILABLE", None, ())
    proven = resolve(computed(evidence=(SourceRow(CLASS, uid(1)),)), REQUIRED)
    assert (proven.state, proven.value, len(proven.lineage)) == ("OK", D(0), 1)
    cancelled = resolve(computed(SourceRow(CLASS, uid(1), D(2)), SourceRow(CLASS, uid(2), D(-2))), REQUIRED)
    assert (cancelled.state, cancelled.value, len(cancelled.lineage)) == ("OK", D(0), 2)


def test_nothing_known_is_never_a_zero() -> None:
    """REV-1067: evidence of an empty part does not prove a zero for a scope that is not covered at all."""
    proof = (SourceRow(CLASS, uid(1)),)
    for coverage, state in (((0, 10), "UNAVAILABLE"), ((1, 10), "OK"), ((0, 0), "OK")):
        assert resolve(computed(evidence=proof, coverage=coverage), REQUIRED).state == state
    assert resolve(computed(SourceRow(CLASS, uid(1), D(3)), coverage=(0, 10)), REQUIRED).value is None


def test_the_state_never_hides_a_missing_rule_or_source() -> None:
    row = SourceRow(CLASS, uid(1), D(5))
    fresh = Watermark(MEMBER, NOW)
    cases: list[tuple[str, dict[str, Any]]] = [
        ("NOT_APPROVED", {"rule_missing": True, "watermarks": ()}),
        ("UNAVAILABLE", {"watermarks": (fresh,)}),
        ("UNAVAILABLE", {"watermarks": (fresh, Watermark(CLASS, None))}),
        ("UNAVAILABLE", {"watermarks": (Watermark(MEMBER, NOW, stale=True),)}),
        ("STALE", {"watermarks": (fresh, Watermark(CLASS, NOW, stale=True))}),
        ("OK", {}),
    ]
    for state, over in cases:
        got = resolve(computed(row, **over), REQUIRED)
        assert got.state == state and (got.value is None) is (state != "OK") is (not got.lineage), state


def test_an_error_of_the_calculation_is_never_a_value() -> None:
    row = SourceRow(CLASS, uid(1), D(1))
    bad = [
        computed(row, row),
        computed(SourceRow(CLASS, uid(1), D("0.0000001"))),
        computed(SourceRow(CLASS, uid(1), D("NaN"))),
        computed(SourceRow(CLASS, uid(1), D(10) ** 18)),
        computed(SourceRow(CLASS, uid(1), D(10) ** 18 - 1), SourceRow(CLASS, uid(2), D(1))),
        computed(SourceRow("commercial_customer_order", uid(1), D(1))),
        computed(row, coverage=(3, 2)),
        computed(evidence=(row,)),
        computed(row, watermarks=(Watermark(CLASS, NOW), Watermark(CLASS, NOW))),
        computed(row, watermarks=(Watermark("other", NOW),)),
        computed(row, watermarks=(Watermark(CLASS, dt.datetime(2020, 1, 1)),)),
    ]
    for c in bad:
        with pytest.raises(ValueError, match=r"^(a|coverage|evidence) "):
            resolve(c, REQUIRED)
    for table in ("costing_rate_revision", "hr_pay_record"):  # even if a definition required it
        with pytest.raises(ValueError, match="unrestricted"):
            resolve(
                Computation((Watermark(table, NOW),), (1, 1), (SourceRow(table, uid(1), D(1)),)), (table,)
            )


def test_the_hash_names_every_input() -> None:
    keys: dict[str, Any] = {"revision_id": uid(1), "dimensions": {}, "period": (NOW.date(), NOW.date())}

    def digest(c: Computation, **over: Any) -> str:
        return pure.input_hash(c, resolve(c, REQUIRED), **{**keys, **over})

    row = SourceRow(CLASS, uid(1), D(1))
    later = (Watermark(CLASS, NOW + dt.timedelta(hours=1)), Watermark(MEMBER, NOW))
    hashes = [
        digest(computed(row)),
        digest(computed(SourceRow(CLASS, uid(1), D(2)))),
        digest(computed(SourceRow(CLASS, uid(2), D(1)))),
        digest(computed(row, coverage=(2, 2))),
        digest(computed(row, watermarks=later)),
        digest(computed(row, rule_missing=True)),
        digest(computed(row), dimensions={"line": "A"}),
        digest(computed(row), revision_id=uid(2)),
        digest(computed(row), period=(NOW.date(), dt.date(2020, 2, 2))),
    ]
    assert len(set(hashes)) == len(hashes)
    assert digest(computed(SourceRow(CLASS, uid(1), D("1.000000")))) == hashes[0]


def test_guards_machine_and_reasons_match_the_database() -> None:
    m1002: Any = import_module("platform_core.migrations.1002_phase10_db_guards")
    assert tuple(m1002.LIFECYCLES["analytics_metric_revision"]) == metrics.EDGES
    source = Path(m1002.__file__).read_text(encoding="utf-8")
    assert f"lower(x) ~ '{pure.RESTRICTED_SOURCE}'" in source
    assert f"source_type ~ '^{pure.RESTRICTED_SOURCE}'" in source
    assert set(refusals.REASON_CODE) == set(M10)
    for reason, code in refusals.REASON_CODE.items():
        assert refused(reason, refusals.refuse, reason).code == code


# ------------------------------------------------------------------------------------------------ dictionary
@pytest.fixture
def maker() -> Who:
    return w.holder(*METRIC)


@pytest.fixture
def checker() -> Who:
    return w.holder(*METRIC)


def propose(who: Who, **over: Any) -> MetricRevision:
    return metrics.propose_metric(who.caller, **{**BODY, **over})


def decide(who: Who, rev: MetricRevision, decision: str = "APPROVE") -> MetricRevision:
    return metrics.decide_metric(
        who.caller, rev.pk, decision=decision, note="synthetic", expected_version=rev.row_version
    )


def publish(who: Who, rev: MetricRevision) -> MetricRevision:
    return metrics.publish_metric(who.caller, rev.pk, expected_version=rev.row_version)


def retire(who: Who, rev: MetricRevision) -> MetricRevision:
    return metrics.retire_metric(who.caller, rev.pk, expected_version=rev.row_version)


@pytest.fixture
def published(maker: Who, checker: Who) -> MetricRevision:
    return publish(checker, decide(checker, propose(maker)))


db = pytest.mark.django_db


@db
def test_nothing_is_shipped_and_nothing_works_without_a_permission() -> None:
    assert not Metric.objects.exists() and dict(metrics.SOURCE_READ) == {}
    nobody, pk = w.holder().caller, uuid.uuid4()
    v: dict[str, Any] = {"expected_version": 1}
    calls: list[Callable[[], Any]] = [
        lambda: metrics.propose_metric(nobody, **BODY),
        lambda: metrics.decide_metric(nobody, pk, decision="APPROVE", note="x", **v),
        lambda: metrics.publish_metric(nobody, pk, **v),
        lambda: metrics.retire_metric(nobody, pk, **v),
        lambda: metrics.list_metrics(nobody),
        lambda: metrics.query_metric(nobody, metric_code="x", **PERIOD),
        lambda: metrics.get_lineage(nobody, pk),
    ]
    for call in calls:
        with pytest.raises(AccessDenied):
            call()


@db
def test_the_life_of_a_metric_definition(maker: Who, checker: Who) -> None:
    first = propose(maker)
    refused(R10.APPROVER_IS_MAKER, decide, maker, first)
    refused(R10.STATE_NOT_ALLOWED, publish, checker, first)
    first = publish(checker, decide(checker, first))
    second, third = decide(checker, propose(maker)), decide(checker, propose(maker))
    third = publish(checker, third)
    first.refresh_from_db()
    assert (first.status, first.retired_by_id, third.status) == ("RETIRED", checker.pk, "PUBLISHED")
    assert (first.revision_no, second.revision_no, third.revision_no) == (1, 2, 3)
    refused(R10.STATE_NOT_ALLOWED, publish, checker, second)  # older than the published one
    assert decide(checker, propose(maker), "REJECT").status == "REJECTED"
    third = retire(checker, third)
    assert third.status == "RETIRED" and Metric.objects.count() == 1
    refused(R10.STATE_NOT_ALLOWED, retire, checker, third)
    for row in metrics.list_metrics(maker.caller):
        matches("MetricRevision", row)


@db
def test_no_pay_rate_estimate_or_quote_table_in_a_definition(maker: Who) -> None:
    for table in (
        "hr_pay_record", "hr_pay_change_request", "hr_labour_rate_run", "hr_labour_rate_run_input",
        "costing_rate_revision", "costing_estimate", "costing_estimate_line", "costing_quote_revision",
        "public_costing_rate_revision", "hr_pay_record_period_v",
    ):  # fmt: skip
        refused(M10.METRIC_SOURCE_NOT_ALLOWED, propose, maker, required_sources=[CLASS, table])
    for hidden in ("Costing_Rate_Revision", "public.costing_rate_revision", " hr_pay_record", 5):
        refused(R10.INVALID, propose, maker, required_sources=[CLASS, hidden])
    refused(R10.REQUIRED, propose, maker, required_sources=[])
    refused(R10.INVALID, propose, maker, required_sources=[CLASS, CLASS])
    refused(R10.INVALID, propose, maker, required_sources=CLASS)
    refused(R10.INVALID, propose, maker, metric_code="Not A Key")
    assert not Metric.objects.exists()


def test_the_shipped_lists_are_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    assert policy.DIMENSIONS == policy.SOURCES == frozenset()


@db
def test_only_a_listed_dimension_is_accepted(maker: Who) -> None:
    """REV-1062: a word that nobody thought of is refused as well."""
    for name in (
        "staff", "staff_no", "badge_no", "full_name", "national_code", "sewer", "supervisor", "nafar",
        "skill_validity_id", "member_id", "never_heard_of",
    ):  # fmt: skip
        exc = refused(M10.METRIC_DIMENSION_NOT_LISTED, propose, maker, allowed_dimensions=["line", name])
        assert exc.code == ErrorCode.RULE_NOT_APPROVED
    assert propose(maker, allowed_dimensions=["line"]).allowed_dimensions == ["line"]


@db
def test_only_a_listed_source_is_accepted(maker: Who) -> None:
    """REV-1071: none of these is pay, but each shows what its own permission protects."""
    for table in (
        "costing_material_price_revision", "hr_skill_assessment", "hr_certificate", "hr_training_record",
        "platform_audit_event", "platform_idempotency_record", "no_such_table",
    ):  # fmt: skip
        exc = refused(M10.METRIC_SOURCE_NOT_LISTED, propose, maker, required_sources=[CLASS, table])
        assert exc.code == ErrorCode.RULE_NOT_APPROVED


@db
@pytest.mark.parametrize("name", ["DIMENSIONS", "SOURCES"])
def test_a_name_taken_off_the_list_closes_what_was_made_with_it(
    maker: Who, checker: Who, published: MetricRevision, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    snap, _ = store(published, computed(*rows("1")))
    waiting, approved = propose(maker), decide(checker, propose(maker))
    code = M10.METRIC_DIMENSION_NOT_LISTED if name == "DIMENSIONS" else M10.METRIC_SOURCE_NOT_LISTED
    monkeypatch.setattr(policy, name, frozenset())
    refused(code, decide, checker, waiting)
    refused(code, publish, checker, approved)
    refused(code, store, published, computed(*rows("2")))
    refused(code, metrics.query_metric, maker.caller, metric_code="syn_metric", **PERIOD)
    refused(code, metrics.get_lineage, maker.caller, snap.pk)  # REV-1101
    assert decide(checker, waiting, "REJECT").status == "REJECTED"


# ------------------------------------------------------------------------------------------------ snapshots
def store(rev: MetricRevision, c: Computation, **dims: str) -> tuple[MetricSnapshot, bool]:
    return metrics.store_snapshot(rev.pk, dimensions=dims, computation=c, **PERIOD)


def rows(*parts: str) -> list[SourceRow]:
    return [SourceRow(CLASS, f5.resource_class().pk, D(p)) for p in parts]


@db
def test_a_snapshot_is_stored_once_with_its_lineage(published: MetricRevision) -> None:
    c = computed(*rows("1.5", "2.25", "-0.75"))
    snap, stored = store(published, c, line="A")
    assert stored and (snap.state, snap.value, snap.lineage_count) == ("OK", D(3), 3)
    f.flush_deferred()
    lineage = MetricLineage.objects.filter(snapshot=snap)
    assert sum(x.contribution for x in lineage) == snap.value
    counts = AuditEvent.objects.count(), OutboxEvent.objects.count()
    again, stored = store(published, Computation(c.watermarks, c.coverage, list(reversed(c.rows))), line="A")
    assert (again.pk, stored) == (snap.pk, False)
    assert (AuditEvent.objects.count(), OutboxEvent.objects.count()) == counts
    newer, stored = store(published, computed(*rows("9")), line="A")
    assert stored and newer.pk != snap.pk
    event = OutboxEvent.objects.get(aggregate_id=str(snap.pk))
    assert event.payload == {"id": str(snap.pk), "metric_revision_id": str(published.pk)}
    f.flush_deferred()


@db
def test_a_zero_is_stored_only_with_evidence(maker: Who, published: MetricRevision) -> None:
    ask = functools.partial(metrics.query_metric, maker.caller, metric_code="syn_metric", **PERIOD)
    store(published, computed())
    (shown,) = ask()
    assert (shown["state"], shown["points"]) == ("UNAVAILABLE", [{"dimension_values": [], "value": None}])
    store(published, computed(evidence=[SourceRow(MEMBER, f5.member().pk)]))
    (shown,) = ask()
    assert (shown["state"], shown["points"][0]["value"]) == ("OK", "0")
    matches("MetricValue", shown)
    f.flush_deferred()


@db
def test_a_slow_job_with_older_sources_does_not_replace_a_newer_value(
    maker: Who, published: MetricRevision
) -> None:
    def read_at(days: int, value: str | None) -> tuple[MetricSnapshot, bool]:
        at = NOW + dt.timedelta(days=days)
        marks = (Watermark(CLASS, at if value else None), Watermark(MEMBER, NOW))
        return store(published, computed(*rows(value or "0"), watermarks=marks))

    ask = functools.partial(metrics.query_metric, maker.caller, metric_code="syn_metric", **PERIOD)
    newer, _ = read_at(2, "5")
    assert read_at(0, "3") == (newer, False)
    (shown,) = ask()
    assert shown["points"][0]["value"] == "5" and shown["snapshot_id"] == str(newer.pk)
    # the answer shows how old it is, because no maximum age is decided
    assert dt.datetime.fromisoformat(shown["computed_at"]) == newer.computed_at
    assert (NOW + dt.timedelta(days=2)).isoformat() in {m["as_of"] for m in shown["source_watermarks"]}
    # a source that cannot be read now is news, but it does not open the door for the older reading
    gone, stored = read_at(3, None)
    assert stored and gone.state == "UNAVAILABLE"
    assert read_at(1, "3") == (gone, False)
    assert read_at(3, "7")[1] is True


@db
def test_a_watermark_of_the_future_stores_nothing(published: MetricRevision) -> None:
    marks = (Watermark(CLASS, dt.datetime(2099, 1, 1, tzinfo=dt.UTC)), Watermark(MEMBER, NOW))
    with pytest.raises(ValueError, match="not in the future"):
        store(published, computed(*rows("1"), watermarks=marks))
    assert not MetricSnapshot.objects.exists()


@db
def test_a_snapshot_needs_a_published_revision_allowed_dimensions_and_real_rows(
    maker: Who, checker: Who, published: MetricRevision
) -> None:
    c = computed(*rows("1"))
    refused(M10.METRIC_NOT_PUBLISHED, store, decide(checker, propose(maker)), c)
    refused(M10.METRIC_DIMENSION_NOT_ALLOWED, store, published, c, customer="x")
    refused(R10.REQUIRED, store, published, c, line=" ")
    with pytest.raises(Exception, match="ck_analytics_metric_lineage_source_row"):
        store(published, computed(SourceRow(CLASS, uuid.uuid4(), D(1))))
    assert not MetricSnapshot.objects.exists()


@db
def test_a_labour_rate_cannot_be_copied_into_a_snapshot(published: MetricRevision) -> None:
    """Three locks: the definition (tested above), the calculation, and the database below them."""
    rate = f.rate(f.rate_card("LABOUR"))
    with pytest.raises(ValueError, match="unrestricted"):
        store(published, computed(SourceRow("costing_rate_revision", rate.pk, rate.amount_rial)))
    old = f.metric_revision()  # by hand, without the engine
    with pytest.raises(Exception, match="ck_analytics_metric_revision_no_pay_source"):
        f.metric_revision(old.metric, no=2, required_sources=["costing_rate_revision"])


@db
def test_a_query_names_a_published_metric_a_period_and_allowed_dimensions(
    maker: Who, checker: Who, published: MetricRevision
) -> None:
    ask = functools.partial(metrics.query_metric, maker.caller, **{"metric_code": "syn_metric", **PERIOD})
    assert ask() == []  # nothing stored: no value and no zero
    store(published, computed(*rows("1")), line="A")
    store(published, computed(*rows("2")), line="A")
    store(published, computed(*rows("5")), line="B")
    store(published, computed(*rows("7")))
    shown = ask(dimensions=["line"])
    for value in shown:
        matches("MetricValue", value)
    points = {p["dimension_values"][0]: p["value"] for value in shown for p in value["points"]}
    assert points == {"A": "2", "B": "5"}  # the newest one, never added up
    assert [v["points"][0]["value"] for v in ask()] == ["7"]
    assert ask(dimensions=["line", "shift"]) == [] == ask(period_to=dt.date(2020, 2, 1))
    refused(M10.METRIC_DIMENSION_NOT_ALLOWED, ask, dimensions=["customer"])
    refused(R10.INVALID, ask, dimensions=["line"] * 2)
    refused(R10.INVALID, ask, dimensions=["a", "b", "c", "d"])
    refused(R10.INVALID, ask, period_to="2019-12-31")
    refused(M10.METRIC_NOT_PUBLISHED, ask, metric_code="syn_other")
    retire(checker, published)
    refused(M10.METRIC_NOT_PUBLISHED, ask)


@db
def test_lineage_shows_only_rows_the_reader_may_see(
    maker: Who, published: MetricRevision, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = computed(*rows("1", "2", "3"), SourceRow(MEMBER, f5.member().pk, D(4)))
    snap, _ = store(published, c)
    shown = metrics.get_lineage(maker.caller, snap.pk)
    assert (shown["rows"], shown["hidden_row_count"], shown["next_cursor"]) == ([], 4, None)
    monkeypatch.setattr(
        metrics, "SOURCE_READ", MappingProxyType({CLASS: "commercial.order.read", MEMBER: "no.such.action"})
    )
    assert metrics.get_lineage(maker.caller, snap.pk)["hidden_row_count"] == 4
    seer = w.holder("analytics.metric.read", "commercial.order.read")
    first = metrics.get_lineage(seer.caller, snap.pk, limit=2)
    rest = metrics.get_lineage(seer.caller, snap.pk, limit=2, after=int(first["next_cursor"]))
    page = {"page_size": 2, "next_cursor": first["next_cursor"]}  # as the API puts it
    matches("MetricLineage", {**{k: v for k, v in first.items() if k != "next_cursor"}, "page": page})
    parts = [r["contribution"] for page in (first, rest) for r in page["rows"]]
    assert sorted(parts) == ["1", "2", "3"] and rest["next_cursor"] is None
    assert first["hidden_row_count"] == rest["hidden_row_count"] == 1
    with pytest.raises(NotFound):
        metrics.get_lineage(maker.caller, uuid.uuid4())


# ------------------------------------------------------------------------------------------------ commands
@pytest.mark.django_db(transaction=True)
def test_metric_commands_are_idempotent(audit_cleanup: None) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()
    maker, checker = w.holder(*METRIC), w.holder(*METRIC)
    ids = {op["operationId"] for _p, _m, op in contract._operations()}
    assert ids >= commands.OPERATIONS
    key = uuid.uuid4()
    send = functools.partial(commands.run, maker.caller, key=key, operation="proposeMetricRevision")
    made, again = send(body=BODY), send(body=BODY)
    assert (made.replayed, again.replayed, again.response.body) == (False, True, made.response.body)
    matches("MetricRevision", made.response.body)
    assert MetricRevision.objects.count() == 1
    target = uuid.UUID(made.response.body["id"])
    # a refusal is stored too, and its replay keeps the status of the problem
    body, key = {"decision": "APPROVE", "note": "x"}, uuid.uuid4()
    own = functools.partial(
        commands.run, maker.caller, key=key, operation="decideMetricRevision", body=body, target=target,
        expected_version=1,
    )  # fmt: skip
    refused(R10.APPROVER_IS_MAKER, own)
    replay = own()
    assert (replay.replayed, replay.response.status) == (True, 403)
    done = commands.run(
        checker.caller, key=uuid.uuid4(), operation="decideMetricRevision", body=body, target=target,
        expected_version=1,
    )  # fmt: skip
    assert done.response.body["status"] == "APPROVED"
    for row in OutboxEvent.objects.filter(event_type__startswith="analytics."):
        assert "synthetic" not in json.dumps(row.payload) and set(row.payload) == {
            "id", "metric_id", "revision_no",
        }  # fmt: skip
