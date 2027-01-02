"""PHASE_11 / 11.6: every event of the phase is written once, with its effect, versioned, without private
text; nobody consumes them today, so delivery twice or in another order changes nothing. Synthetic
data only."""

from __future__ import annotations

import json
from collections import Counter
from datetime import timedelta
from functools import partial
from typing import Any

import pytest

from platform_core.ai import budget, conversations, gateway, proposals, retention, runner, tool_policy
from platform_core.ai.models import AiConversation, AiGateway, AiRequest
from platform_core.ai.provider import FinalAnswer, Reply, Usage
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.engine import events, outbox
from platform_core.engine.consumers import RegistryPublisher
from platform_core.engine.context import db_now
from platform_core.integration import dispatcher
from platform_core.models import AuditEvent, InboxEvent, OutboxEvent
from platform_core.params import fields, layouts
from platform_core.params.layout_models import DynamicFieldRetirement, FormLayoutRevision
from platform_core.rules import registry, simulation
from platform_core.rules.models import RuleRevision, RuleSimulation

from . import phase11_ai_world as a
from . import phase11_world as w
from . import test_phase11_fields as tf
from .phase11_ai_world import ask, running, say, use

pytestmark = pytest.mark.django_db
PHASE11 = {s.event_type: s for s in events._PHASE11}
RULE_REVISION, LAYOUT_REVISION = "platform.rule_revision", "platform.form_layout_revision"
# every free text of the flows below; none may appear in an event
PRIVATE = ("ساختگی", "synthetic", "آلفاپوش", "Alfapoosh", "نیلگون", "syn_input", "پیگیری", "گزارش هفته")


def _rules_and_layouts(monkeypatch: pytest.MonkeyPatch) -> None:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    w.grant(w.AUTHOR, "identity.customer.read", "identity.customer.manage", "platform.config.field.define")
    w.grant(w.CHECKER, "identity.customer.read")
    p = w.people()
    rule = w.new_rule(p.author)
    one = w.published(p, rule)
    w.published(p, rule)
    rev = w.draft(p.author, rule)
    rev = registry.update_revision(
        p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version, reason="synthetic edit"
    )
    simulation.request_simulation(p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version)
    simulation.run_queued()
    bad = w.submitted(p.author, rule)
    call = partial(registry.reject_revision, p.checker.caller, rule.pk, bad.pk)
    call(expected_version=bad.row_version, reason="synthetic")
    w.put_back(p, rule, one)
    _layouts(p)


def _layouts(p: w.People) -> None:
    d = tf._define(p.author)
    d = tf.step(fields.publish_field, p.checker, d)
    lay = tf.layout_of(p.author)
    tf.in_force(p, lay, f.entry(d.field_key, 2))
    tf.put(p.author, f2.customer(), {d.field_key: "مقدار ساختگی"})
    spare = f.dynamic_field()
    for close, who in (
        (fields.withdraw_retirement, p.checker),
        (fields.reject_retirement, p.checker2),
        (fields.approve_retirement, p.checker2),
    ):
        w.decide_retirement(close, who, spare, w.ask_retirement(p.checker, spare, "گزارش هفته"))
    rev = tf.draft(p.author, lay)
    rev = layouts.update_revision(
        p.author.caller,
        lay.pk,
        rev.pk,
        expected_version=rev.row_version,
        fields=tf.entries(),
        reason="synthetic edit",
    )
    rev = layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    tf.act(layouts.reject_revision, p.checker, lay, rev)


def _assistant(monkeypatch: pytest.MonkeyPatch) -> None:
    aw = a.world(monkeypatch)
    no = aw.order.order_no
    impossible = Reply(FinalAnswer("x", (1,)), Usage(10**9, 10**9))
    with running(aw, use("order_lookup", order=no), say("آماده [1]"), impossible):
        r = a.answered(aw.seer, f"وضعیت سفارش {no} برای {a.CUSTOMER}")
        note = proposals.create(aw.seer.caller, r.pk, text="پیگیری")
        proposals.dismiss(aw.seer.caller, note.pk, expected_version=note.row_version, reason="synthetic")
        _tool_permissions(aw)
        t = a.talk(aw.blind)
        gone = ask(aw.blind, "کدام تعهدها دیر است؟", talk_id=t.pk)
        conversations.cancel(aw.blind.caller, gone.pk, expected_version=gone.row_version)
        late = ask(aw.plain, "کدام تعهدها دیر است؟")
        run = runner._start(late.pk)  # cancelled while its runner works: the cost comes later
        assert run is not None
        late.refresh_from_db()
        conversations.cancel(aw.plain.caller, late.pk, expected_version=late.row_version)
        runner._settle_late(run)
        never = ask(aw.seer, "کدام تعهدها دیر است؟", confirm=False)
        ask(aw.seer, "کدام تعهدها دیر است؟")  # its cost report stops the assistant
        waiting = ask(aw.blind, "کدام تعهدها دیر است؟")
        runner.run_queued()
    waiting.refresh_from_db()
    assert (waiting.state, waiting.refusal_reason) == ("REFUSED", "PROVIDER_DISABLED")
    assert gateway.stopped_by(AiGateway.objects.get()) == "COST_REPORT"
    c = conversations.create_conversation(aw.seer.caller, title="گزارش هفته")
    conversations.archive(aw.seer.caller, c.pk, expected_version=c.row_version)
    monkeypatch.setattr(retention, "db_now", lambda using="default": db_now(using) + timedelta(days=91))
    retention.purge_all()
    monkeypatch.setattr(retention, "db_now", lambda using="default": db_now(using) + timedelta(days=130))
    assert retention.purge_all()["keys_destroyed"] == 1  # the month is over, and 90 days after its end
    never.refresh_from_db()
    assert never.state == "CANCELLED"  # by the retention, as nobody confirmed it
    assert budget.newest() is not None


def _tool_permissions(aw: a.AiWorld) -> None:
    made = partial(tool_policy.propose, aw.owner.caller, max_security_class="S1", reason="synthetic")
    p = made(tool_key="order_lookup", role_code="it_ops")
    p = tool_policy.approve(aw.owner2.caller, p.pk, expected_version=p.row_version, reason="synthetic")
    tool_policy.revoke(aw.owner.caller, p.pk, expected_version=p.row_version, reason="synthetic")
    q = made(tool_key="serial_lookup", role_code="it_ops")
    tool_policy.reject(aw.owner2.caller, q.pk, expected_version=q.row_version, reason="synthetic")


def _written() -> list[OutboxEvent]:
    return list(OutboxEvent.objects.filter(event_type__in=PHASE11).order_by("id"))


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[OutboxEvent]:
    with monkeypatch.context() as m:
        _rules_and_layouts(m)
    with monkeypatch.context() as m:
        _assistant(m)
    return _written()


def test_every_event_is_written_once_with_its_effect(written: list[OutboxEvent]) -> None:
    assert {e.event_type for e in written} == set(PHASE11)  # nothing in the catalogue is only on paper
    # one change = one version = one event of that kind
    seen = Counter((e.event_type, e.aggregate_id, e.aggregate_version) for e in written)
    assert not {k: n for k, n in seen.items() if n > 1}
    # the event stands next to its audit row: same record, same version
    rows = {(x.resource_type, x.resource_id, x.resource_version) for x in AuditEvent.objects.all()}
    assert not [e for e in written if (e.aggregate_type, e.aggregate_id, e.aggregate_version) not in rows]
    # the last event of a record says what the record says
    last = {(e.aggregate_type, e.aggregate_id): e.payload for e in written}
    for kind, model, column in (
        ("platform.ai_request", AiRequest, "state"),
        ("platform.ai_conversation", AiConversation, "status"),
        ("platform.rule_simulation", RuleSimulation, "state"),
        (RULE_REVISION, RuleRevision, "status"),
        (LAYOUT_REVISION, FormLayoutRevision, "status"),
        ("platform.dynamic_field_retirement", DynamicFieldRetirement, "status"),
    ):
        records = list(model._default_manager.all())
        assert records
        for r in records:
            assert last[(kind, str(r.pk))][column] == getattr(r, column), (kind, r.pk)


def test_every_event_is_versioned_and_holds_no_private_text(written: list[OutboxEvent]) -> None:
    head = events.SCHEMA_MIGRATION_HEAD
    for e in written:
        spec = PHASE11[e.event_type]
        assert (e.schema_version, e.producer, e.schema_migration) == (
            spec.current_version,
            spec.producer,
            head,
        )
        assert not events.payload_errors(spec.versions[e.schema_version], e.payload)
        text = json.dumps(e.payload, ensure_ascii=False)
        assert not [p for p in PRIVATE if p in text], (e.event_type, text)


def test_nobody_consumes_them_so_order_and_repetition_change_nothing(written: list[OutboxEvent]) -> None:
    """The phase has no consumer. If one is added, this test fails and its own redelivery tests are due."""
    registry_ = dispatcher.build_registry()
    assert not registry_.event_types & set(PHASE11)

    def state() -> Any:
        models = (AiRequest, AiGateway, RuleRevision, RuleSimulation, FormLayoutRevision)
        return [sorted(m._default_manager.values_list("pk", "row_version")) for m in models]

    before, audits = state(), AuditEvent.objects.count()
    publisher = RegistryPublisher(registry_)
    for e in [*reversed(written), *written]:
        publisher.publish(outbox._envelope(e, 1))
    assert dispatcher.drain().dead_lettered == 0
    assert state() == before and AuditEvent.objects.count() == audits
    assert not InboxEvent.objects.filter(event_type__in=PHASE11).exists()
    assert set(
        OutboxEvent.objects.filter(event_type__in=PHASE11).values_list("delivery_status", flat=True)
    ) == {"ACKED"}
