"""PHASE_11 / 11.3 part A: the same use cases from two connections (synthetic data, removed by the flush).

The second session is proven to wait for the first (``pg_blocking_pids``) and then decides on its result."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine import idempotency as idem
from platform_core.engine.errors import AleekhanError
from platform_core.jobs import retry
from platform_core.jobs.models import JobRun
from platform_core.models import OutboxEvent
from platform_core.ops import dead_letters
from platform_core.params import field_values, fields, layouts
from platform_core.params.layout_models import DynamicFieldRetirement
from platform_core.rules import registry, simulation
from platform_core.rules.models import RuleDefinition, RuleRevision, RuleSimulation
from platform_core.rules.refusals import R11
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first

from . import phase11_world as w
from .test_phase11_fields import act as act_layout
from .test_phase11_fields import in_force, layout_of, put
from .test_phase11_monitoring import MOVES, dead_letter, failed_run
from .test_phase11_rules import act, plus

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def p(audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> w.People:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    w.grant(w.AUTHOR, "identity.customer.read", "identity.customer.manage")
    w.grant(w.CHECKER, "identity.customer.read")
    return w.people()


def race(first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    return _second_session_waits_for_first(second, first)


def lost(result: Any, code: str) -> None:
    assert isinstance(result, AleekhanError), result
    assert code in [str(result.code), *(e.code for e in result.errors)], (result.code, result.errors)


def one_published(rule: RuleDefinition) -> RuleRevision:
    return RuleRevision.objects.get(rule=rule, status="PUBLISHED")


def test_one_revision_published_twice(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.approved(p, rule)
    result = race(
        lambda: act(registry.publish_revision, p.checker, rule, rev),
        lambda: act(registry.publish_revision, p.checker2, rule, rev),
    )
    lost(result, "VERSION_CONFLICT")
    assert one_published(rule).published_by_id == p.checker.pk


def test_two_revisions_published_together(p: w.People) -> None:
    rule = w.new_rule(p.author)
    one = w.approved(p, rule)
    two = w.approved(p, rule, expression=plus("5"), cases=[w.case(expected="6")])
    result = race(
        lambda: act(registry.publish_revision, p.checker, rule, two),
        lambda: act(registry.publish_revision, p.checker2, rule, one),
    )
    lost(result, R11.REVISION_OUTDATED)  # an older draft does not replace the later one
    assert one_published(rule).pk == two.pk


def _with_history(p: w.People) -> tuple[RuleDefinition, RuleRevision, RuleRevision]:
    rule = w.new_rule(p.author)
    one = w.published(p, rule)
    w.published(p, rule)
    three = w.approved(p, rule, expression=plus("7"), cases=[w.case(expected="8")])
    rule.refresh_from_db()
    return rule, one, three


def _back(p: w.People, rule: RuleDefinition, target: RuleRevision) -> Any:
    return registry.rollback_rule(
        p.checker2.caller,
        rule.pk,
        target_revision_id=target.pk,
        expected_version=rule.row_version,
        reason="synthetic",
    )


def test_a_rollback_loses_against_a_publication(p: w.People) -> None:
    rule, one, three = _with_history(p)
    result = race(lambda: act(registry.publish_revision, p.checker, rule, three), lambda: _back(p, rule, one))
    lost(result, "VERSION_CONFLICT")
    assert one_published(rule).pk == three.pk


def test_a_publication_loses_against_a_rollback(p: w.People) -> None:
    rule, one, three = _with_history(p)
    back = act(registry.approve_revision, p.checker, rule, _back(p, rule, one))
    result = race(
        lambda: act(registry.publish_revision, p.checker, rule, back),
        lambda: act(registry.publish_revision, p.checker2, rule, three),
    )
    lost(result, R11.REVISION_OUTDATED)
    assert one_published(rule).restored_from_id == one.pk


def test_an_edit_next_to_the_submission(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.draft(p.author, rule)
    rev = registry.add_golden_cases(
        p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version, cases=[w.case()]
    )
    v = rev.row_version
    result = race(
        lambda: registry.submit_revision(p.author.caller, rule.pk, rev.pk, expected_version=v),
        lambda: registry.update_revision(
            p.author2.caller, rule.pk, rev.pk, expected_version=v, reason="late", expression=plus("9")
        ),
    )
    lost(result, "VERSION_CONFLICT")
    rev.refresh_from_db()
    assert rev.status == "IN_REVIEW" and rev.author_ids == [str(p.author.pk)]


def test_two_rules_cannot_close_a_circle_together(p: w.People) -> None:
    a, b = w.new_rule(p.author), w.new_rule(p.author)

    def uses(rule: RuleDefinition, other: RuleDefinition) -> RuleRevision:
        return w.approved(
            p,
            rule,
            inputs=[f.inp(other.rule_key)],
            expression={"op": "ADD", "args": [f.var(other.rule_key), f.lit("1")]},
            cases=[w.case(inputs={other.rule_key: "1"})],
        )

    ra, rb = uses(a, b), uses(b, a)
    result = race(
        lambda: act(registry.publish_revision, p.checker, a, ra),
        lambda: act(registry.publish_revision, p.checker2, b, rb),
    )
    lost(result, R11.RULE_EXPRESSION_CYCLE)


def test_the_same_request_twice_makes_one_draft(p: w.People) -> None:
    rule = w.new_rule(p.author)
    key, ctx = uuid.uuid4(), p.author.caller.context()

    def send() -> idem.IdempotentResult:
        def handler(_uow: Any) -> idem.StoredResponse:
            return idem.StoredResponse(201, {"revision_id": str(w.draft(p.author, rule).pk)})

        return idem.run_idempotent(ctx, key=key, method="POST", endpoint="/x", body={"a": 1}, handler=handler)

    first, second = send(), send()
    assert second.replayed and second.response.body == first.response.body
    assert RuleRevision.objects.filter(rule=rule).count() == 1


def test_a_simulation_runs_read_only_in_its_own_transaction(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.submitted(p.author, rule)
    s = simulation.request_simulation(p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version)
    simulation.run_simulation(s.pk)
    s.refresh_from_db()
    assert (s.state, s.golden_passed) == ("SUCCEEDED", True) and len(s.impacts) == 6


def test_a_simulation_starts_once(p: w.People) -> None:
    rule = w.new_rule(p.author)
    rev = w.draft(p.author, rule)
    s = simulation.request_simulation(p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version)
    result = race(lambda: simulation.run_simulation(s.pk), lambda: simulation.run_simulation(s.pk))
    lost(result, R11.STATE_NOT_ALLOWED)
    assert RuleSimulation.objects.get(pk=s.pk).state == "SUCCEEDED"


def test_two_writers_of_one_record(p: w.People) -> None:
    d = f.dynamic_field()
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    c = f2.customer()

    def write(who: Any, text: str) -> Any:
        return field_values.update_values(
            who.caller,
            "customer",
            c.pk,
            expected_version=1,  # both saw the record without values
            values=[{"field_key": d.field_key, "value": text}],
        )

    lost(race(lambda: write(p.author, "one"), lambda: write(p.author2, "two")), "VERSION_CONFLICT")
    got = field_values.get_values(p.author.caller, "customer", c.pk)
    assert got["values"] == [{"field_key": d.field_key, "value": "one"}]


def test_a_value_next_to_the_retirement_of_its_field(p: w.People) -> None:
    d = f.dynamic_field()
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    c = f2.customer()
    r = w.ask_retirement(p.checker, d)
    result = race(
        lambda: w.decide_retirement(fields.approve_retirement, p.checker2, d, r),
        lambda: put(p.author, c, {d.field_key: "late"}),
    )
    lost(result, R11.FIELD_NOT_EDITABLE)


def test_two_people_ask_for_the_same_retirement(p: w.People) -> None:
    d = f.dynamic_field()
    result = race(lambda: w.ask_retirement(p.checker, d), lambda: w.ask_retirement(p.checker2, d))
    lost(result, R11.STATE_NOT_ALLOWED)
    assert DynamicFieldRetirement.objects.get().created_by_id == p.checker.user.pk


@pytest.mark.parametrize("approve_first", [True, False])
def test_a_decision_next_to_the_withdrawal(p: w.People, approve_first: bool) -> None:
    """One result and one event of it: either the field is retired or it stays, never something between."""
    d = f.dynamic_field()
    r = w.ask_retirement(p.checker, d)
    both = [
        lambda: w.decide_retirement(fields.approve_retirement, p.checker2, d, r),
        lambda: w.decide_retirement(fields.withdraw_retirement, p.checker, d, r),
    ]
    lost(race(*(both if approve_first else both[::-1])), "VERSION_CONFLICT")
    d.refresh_from_db()
    state = DynamicFieldRetirement.objects.get().status
    assert (state, d.status) == (("APPROVED", "RETIRED") if approve_first else ("WITHDRAWN", "PUBLISHED"))
    assert OutboxEvent.objects.filter(aggregate_id=str(r.pk)).count() == 2


def test_a_layout_next_to_the_retirement_of_its_field(p: w.People) -> None:
    d = f.dynamic_field()
    lay = layout_of(p.author)
    rev = layouts.draft_revision(
        p.author.caller,
        lay.pk,
        fields=[f.entry("display_name_fa", 1), f.entry(d.field_key, 2, required=True)],
        effective_from=f.later(),
        reason="synthetic",
    )
    rev = layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    rev = act_layout(layouts.approve_revision, p.checker, lay, rev)
    r = w.ask_retirement(p.checker, d)
    result = race(
        lambda: w.decide_retirement(fields.approve_retirement, p.checker2, d, r),
        lambda: act_layout(layouts.publish_revision, p.checker, lay, rev),
    )
    lost(result, R11.LAYOUT_FIELD_NOT_PUBLISHED)


@pytest.mark.parametrize("retire_first", [True, False])
def test_a_retirement_and_a_layout_whose_condition_reads_the_field(p: w.People, retire_first: bool) -> None:
    """REV-1201: whoever comes second waits and is refused with the reason."""
    read, lay = f.dynamic_field(), layout_of(p.author)
    condition = {"op": "EQ", "args": [f.var(read.field_key), f.lit("x")]}
    rev = layouts.draft_revision(
        p.author.caller,
        lay.pk,
        fields=[
            f.entry("display_name_fa", 1),
            f.entry(read.field_key, 2),
            f.entry("legal_name_fa", 3, required_if=condition),
        ],
        effective_from=f.later(),
        reason="synthetic",
    )
    rev = layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    rev = act_layout(layouts.approve_revision, p.checker, lay, rev)
    r = w.ask_retirement(p.checker, read)

    def retire() -> Any:
        return w.decide_retirement(fields.approve_retirement, p.checker2, read, r)

    def publish() -> Any:
        return act_layout(layouts.publish_revision, p.checker, lay, rev)

    if retire_first:
        lost(race(retire, publish), R11.LAYOUT_FIELD_NOT_PUBLISHED)
    else:
        lost(race(publish, retire), R11.FIELD_CONDITION_IN_USE)
    r.refresh_from_db()
    read.refresh_from_db()
    assert (r.status, read.status) == (("APPROVED", "RETIRED") if retire_first else ("PENDING", "PUBLISHED"))


# ------------------------------------------------------------------------- DEC-139: two people on page 36
def test_two_people_repeat_the_same_job(ops: tuple[Who, Who]) -> None:
    run = failed_run()

    def again(who: Who) -> Callable[[], Any]:
        return lambda: retry.retry_job(
            who.caller, run.pk, expected_version=run.row_version, reason="synthetic"
        )

    lost(race(again(ops[0]), again(ops[1])), "JOB_NOT_RETRYABLE")
    assert JobRun.objects.get(retry_of=run).requested_by_id == ops[0].pk


def test_an_event_is_sent_again_and_discarded_together(ops: tuple[Who, Who]) -> None:
    row, (owner, it) = dead_letter(), ops
    how: dict[str, Any] = {"expected_version": row.row_version, "reason": "synthetic"}
    result = race(
        lambda: dead_letters.replay(it.caller, row.event_id, **how),
        lambda: dead_letters.discard(owner.caller, row.event_id, **how),
    )
    lost(result, "VERSION_CONFLICT")
    row.refresh_from_db()
    assert row.delivery_status == "PENDING"  # the discard is final, so it must not win over a newer state


@pytest.fixture
def ops(audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> tuple[Who, Who]:
    w.world(monkeypatch)
    w.grant_planned(MOVES, (), {"owner_admin": MOVES, "it_ops": MOVES})
    w.open_gates(monkeypatch, *w.ALL, "N11-8")
    return holder("owner_admin"), holder("it_ops")
