"""PHASE_05 / 05.6 Integration: the planning input consumer ``planning.input_freshness``, its staging
(``planning_input_signal``), the repair-need queue of the committed schedule, retries / backoff, dead
letter + compensation, freshness of the committed schedule and of a run snapshot, carry-over on a new
committed version, the planner's decision on a need (engine + HTTP, contract-validated), DB guards, a
concurrency race and the capacity solver ops wiring (``job_status`` + ``ops/jobs/run_capacity_solves.sh``).

Upstream events are emitted with their catalogued payloads by a SYSTEM unit of work (the producer contract of
01.6 checks every payload) and carry the ids of the synthetic world (``phase05_world``); nothing in another
module is changed by them or by the consumer. Synthetic data only. Transactional tests (committed rows): the
receipt time of a signal is compared with commit / snapshot times of other transactions, as in production.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.db import DatabaseError, connection, connections, transaction
from django.test import Client

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import ensure_catalogue, ensure_migration_seeds
from platform_core.devtools.phase02_engine import Who
from platform_core.engine import consumers as cs
from platform_core.engine import outbox as ob
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import AleekhanError
from platform_core.engine.events import CATALOGUE
from platform_core.engine.outbox import INTEGRATION_POLICY, OutboxPolicy
from platform_core.engine.uow import unit_of_work
from platform_core.integration import dispatcher
from platform_core.models import AuditEvent, CompensationRecord, InboxEvent, OutboxEvent
from platform_core.ops.monitoring import capacity_solve_health, capacity_solve_verdict
from platform_core.planning import apply as apply_mod
from platform_core.planning import integration as integ
from platform_core.planning import runs, scenarios
from platform_core.planning.integration_models import PlanningInputSignal, PlanningRepairNeed
from platform_core.planning.models import (
    Commitment,
    OperationInstance,
    ScenarioRun,
    ScheduleStatus,
    ScheduleVersion,
)
from platform_core.product_identity.models import Serial

from . import openapi_contract as oc
from . import phase05_world as w5
from .phase01_api import body, get, post, session_client
from .phase05_world import H0, OpSpec, World

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "ops" / "jobs" / "run_capacity_solves.sh"
CONSUMER = integ.CONSUMER


@pytest.fixture
def p() -> dict[str, Who]:
    ensure_migration_seeds()  # an earlier transactional flush removed the seeded rows
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    return w5.people()


# ---------------------------------------------------------------------------------------------- helpers
def _world(p: dict[str, Who]) -> World:
    specs = [
        OpSpec("10", skills=("K",)),
        OpSpec("20", kind="MACHINE", skills=("K",), machines=("MC",), machine_min="3", after=("10",)),
    ]
    w = w5.world(p, specs, machine_classes=("MC",))
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    w5.add_member(w, "B", "L1", skills=("K",))
    w5.add_machine(w, "M1", "L1", "MC")
    return w


def _scenario(w: World, kind: str) -> Any:
    sc = scenarios.create_scenario(
        w.p["plm"].caller,
        code=f"SYN-SC-{uuid.uuid4().hex[:8].upper()}",
        title_fa="سناریوی ساختگی",
        kind=kind,
        horizon_from=H0,
        horizon_to=H0 + dt.timedelta(days=3),
    )
    return scenarios.set_scenario_scope(
        w.p["plm"].caller, sc.pk, expected_version=sc.row_version, order_line_ids=w.order_line_ids
    )


def _queued(w: World, kind: str = "WHAT_IF") -> ScenarioRun:
    r, _ = runs.start_scenario_run(w.p["plm"].caller, _scenario(w, kind).pk, idempotency_key=uuid.uuid4())
    return r


def _commit(w: World) -> ScheduleVersion:
    r = runs.execute_run(_queued(w, "COMMIT_CANDIDATE").pk)
    assert r.state == "SUCCEEDED", (r.state, r.error_code)
    r = runs.decide_scenario_run(
        w.p["plm2"].caller, r.pk, approve=True, expected_version=r.row_version, acknowledge_warnings=True
    )
    return apply_mod.apply_scenario_run(w.p["po"].caller, r.pk, expected_version=r.row_version)


def _committed_world(p: dict[str, Who]) -> tuple[World, ScheduleVersion]:
    w = _world(p)
    dispatcher.drain()  # the world's own upstream events are consumed before the commit
    v = _commit(w)
    dispatcher.drain()
    left = list(
        OutboxEvent.objects.filter(event_type__in=sorted(integ.EVENTS))
        .exclude(delivery_status="ACKED")
        .values_list("event_type", "delivery_status", "last_error")
    )
    assert left == [] and integ.input_freshness()["state"] == "CURRENT", left
    return w, v


def _emit(event_type: str, aggregate_type: str, aggregate_id: Any, payload: dict[str, Any]) -> uuid.UUID:
    with unit_of_work(RequestContext(Actor.system())) as uow:
        uow.audit(
            action=f"{event_type}.synthetic", resource_type=aggregate_type, resource_id=str(aggregate_id)
        )
        uow.emit(
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=str(aggregate_id),
            aggregate_version=1,
            payload=payload,
        )
    row = OutboxEvent.objects.filter(event_type=event_type).order_by("-id").first()
    assert row is not None
    return row.event_id


def _serial_cancelled(serial: Serial) -> uuid.UUID:
    return _emit(
        "identity.serial.cancelled",
        "identity.serial",
        serial.pk,
        {"id": str(serial.pk), "status": "CANCELLED"},
    )


def _order_event(w: World, verb: str, **extra: Any) -> uuid.UUID:
    order_id = w.order_lines[0].order_id
    payload = {"id": str(order_id), "status": "RELEASED_TO_PLAN", "version": 2, **extra}
    return _emit(f"commercial.order.{verb}", "commercial.customer_order", order_id, payload)


def _standard_event(w: World, verb: str, seq: str = "10") -> uuid.UUID:
    st = w.standards[seq]
    payload = {
        "id": str(st.pk),
        "standard_no": st.standard_no,
        "opc_operation_id": str(st.opc_operation_id),
        "revision_no": st.revision_no,
        "status": "SUPERSEDED",
    }
    return _emit(f"engineering.time_standard.{verb}", "engineering.time_standard", st.pk, payload)


def _needs(**f: Any) -> list[PlanningRepairNeed]:
    return list(PlanningRepairNeed.objects.filter(**f).order_by("reason", "serial_id"))


def _frozen_schedule(v: ScheduleVersion) -> tuple[Any, ...]:
    v.refresh_from_db()
    return (
        v.status,
        v.row_version,
        sorted(OperationInstance.objects.filter(schedule_version=v).values_list("id", "start_at", "end_at")),
        sorted(Commitment.objects.filter(schedule_version=v).values_list("id", "status", "row_version")),
    )


def _envelope(event_id: uuid.UUID) -> ob.EventEnvelope:
    row = OutboxEvent.objects.get(event_id=event_id)
    return ob.EventEnvelope(
        event_id=row.event_id,
        event_type=row.event_type,
        schema_version=row.schema_version,
        aggregate_type=row.aggregate_type,
        aggregate_id=row.aggregate_id,
        aggregate_version=row.aggregate_version,
        occurred_at=row.occurred_at,
        actor_type=row.actor_type,
        actor_id=row.actor_id,
        request_id=row.request_id,
        correlation_id=row.correlation_id,
        causation_id=row.causation_id,
        payload=row.payload,
        attempt=1,
    )


# ---------------------------------------------------------------------------------------------- wiring
def test_consumer_subscribes_only_to_catalogued_upstream_events_and_documents_compensation() -> None:
    assert integ.EVENTS and integ.EVENTS <= set(CATALOGUE.event_types)
    producers = {CATALOGUE.as_dict()[t]["producer"] for t in integ.EVENTS}
    assert "platform_core.planning" not in producers  # only other modules' events: no self-consumption
    assert producers == {
        "platform_core.commercial",
        "platform_core.product_identity",
        "platform_core.toolroom",
        "platform_core.engineering",
        "platform_core.supply",
    }
    assert integ.HANDLER.compensate is not None and "never repaired" in integ.HANDLER.compensation_doc
    assert CONSUMER in dispatcher.build_registry().consumers
    # every reason of a need comes from a kind that can invalidate a committed version (+ the lost input)
    assert {r.value for r in integ.NEED_REASON.values()} | {"INPUT_DELIVERY_FAILED"} == {
        "SERIAL_CANCELLED",
        "ORDER_CANCELLED",
        "ORDER_CHANGED",
        "PACKAGE_SUPERSEDED",
        "STANDARD_SUPERSEDED",
        "STANDARD_REVALIDATION",
        "INPUT_DELIVERY_FAILED",
    }


# ---------------------------------------------------------------------------------------------- needs
def test_cancelled_serial_raises_one_need_idempotently_and_never_changes_the_committed_schedule(
    p: dict[str, Who],
) -> None:
    w, v = _committed_world(p)
    before = _frozen_schedule(v)
    s0, s1 = w.serials
    ev = _serial_cancelled(s0)
    dispatcher.drain()
    (sig,) = PlanningInputSignal.objects.filter(source_event_id=ev)
    assert (sig.kind, sig.delivery, sig.scope, sig.serial_ids) == (
        "SERIAL_CANCELLED",
        "PROCESSED",
        "SERIALS",
        [str(s0.pk)],
    )
    assert (
        sig.committed_impact is True and sig.schedule_version_id == v.pk and sig.received_at > v.committed_at
    )
    (need,) = _needs()
    assert (need.reason, need.status, need.serial_id, need.schedule_version_id) == (
        "SERIAL_CANCELLED",
        "OPEN",
        s0.pk,
        v.pk,
    )
    raised = OutboxEvent.objects.get(event_type="planning.repair_need.raised")
    assert raised.payload == {
        "id": str(need.pk),
        "schedule_version_id": str(v.pk),
        "serial_id": str(s0.pk),
        "kind": "SERIAL_CANCELLED",
        "status": "OPEN",
        "resolution": None,
    }
    assert AuditEvent.objects.filter(action="planning.repair_need.raise", actor_type="SYSTEM").count() == 1
    # redelivery: the inbox skips it; the handler itself is idempotent too
    assert cs.process_once(integ.HANDLER, _envelope(ev)) is False
    with transaction.atomic():
        integ.handle(_envelope(ev), cs._handler_context(_envelope(ev), "default"))
    assert PlanningInputSignal.objects.filter(source_event_id=ev).count() == 1
    assert InboxEvent.objects.filter(consumer=CONSUMER, event_id=ev).count() == 1
    # a second cancellation event of the same serial: a new signal, still ONE open need (v, reason, serial)
    _serial_cancelled(s0)
    # the order cancelled: one ORDER_CANCELLED need per committed serial of the order
    _order_event(w, "cancelled")
    dispatcher.drain()
    assert PlanningInputSignal.objects.filter(kind="SERIAL_CANCELLED").count() == 2
    assert [(n.reason, n.serial_id) for n in _needs(status="OPEN")] == [
        ("ORDER_CANCELLED", s) for s in sorted([s0.pk, s1.pk])
    ] + [("SERIAL_CANCELLED", s0.pk)]
    # compensation = a need, never a repair: committed schedule, operations and commitments untouched
    assert _frozen_schedule(v) == before
    assert set(Serial.objects.filter(pk__in=[s0.pk, s1.pk]).values_list("status", flat=True)) == {"ALLOCATED"}
    fr = integ.input_freshness()
    assert fr["state"] == "REPAIR_NEEDED"
    assert fr["schedule"]["open_by_reason"] == {"ORDER_CANCELLED": 2, "SERIAL_CANCELLED": 1}


def test_new_demand_and_tool_changes_mark_freshness_without_a_need(p: dict[str, Who]) -> None:
    w, v = _committed_world(p)
    run = _queued(w)  # a run snapshot taken now
    assert integ.input_freshness(run=run)["run"]["state"] == "CURRENT"
    _order_event(w, "released")
    # not consumed yet: the schedule (and the run) wait for delivery, never "current"
    fr = integ.input_freshness(run=run)
    assert (fr["state"], fr["delivery"]["undelivered_events"], fr["run"]["state"]) == (
        "PENDING_DELIVERY",
        1,
        "PENDING_DELIVERY",
    )
    dispatcher.drain()
    tool = uuid.uuid4()
    _emit(
        "toolroom.instance.moved",
        "toolroom.instance",
        uuid.uuid4(),
        {
            "id": str(uuid.uuid4()),
            "tool_kind": "DIE",
            "tool_id": str(tool),
            "movement_kind": "MOVE",
            "seq": 2,
            "condition": "MISSING",
        },
    )
    dispatcher.drain()
    assert _needs() == []  # new demand / tool movement never invalidates the committed version (C-167)
    fr = integ.input_freshness(run=run)
    assert fr["state"] == "CHANGED_SINCE_COMMIT"
    assert fr["schedule"]["signals_by_kind"] == {"ORDER_RELEASED": 1, "TOOL_AVAILABILITY": 1}
    assert fr["delivery"]["undelivered_events"] == 0 and fr["delivery"]["lost_inputs"] == 0
    assert fr["run"]["state"] == "INPUT_CHANGED"
    assert fr["run"]["relevant_by_kind"] == {"ORDER_RELEASED": 1, "TOOL_AVAILABILITY": 1}
    sig = PlanningInputSignal.objects.get(kind="TOOL_AVAILABILITY")
    assert (sig.scope, sig.serial_ids, sig.committed_impact) == ("GLOBAL", [], False)
    v.refresh_from_db()
    assert v.status == ScheduleStatus.COMMITTED


# ---------------------------------------------------------------------------------------------- delivery
def test_transient_failure_is_retried_with_backoff_then_applied_once(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    w, _v = _committed_world(p)
    real = integ.affected
    calls = {"n": 0}

    def flaky(kind: Any, env: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("SYNTHETIC transient failure")
        return real(kind, env)

    monkeypatch.setattr(integ, "affected", flaky)
    ev = _serial_cancelled(w.serials[0])
    stats = dispatcher.run_pass()
    row = OutboxEvent.objects.get(event_id=ev)
    assert (stats.failed, row.delivery_status, row.attempts) == (1, "FAILED", 1)
    assert row.last_error == f"HANDLER_FAILED:{CONSUMER}:ConnectionError"  # safe code, never the message
    assert row.next_attempt_at > row.updated_at - dt.timedelta(seconds=1)  # backed off
    assert not PlanningInputSignal.objects.filter(
        source_event_id=ev
    ).exists()  # rolled back with the inbox row
    assert not InboxEvent.objects.filter(consumer=CONSUMER, event_id=ev).exists()
    assert dispatcher.run_pass().claimed == 0  # not due before the backoff delay
    stats = dispatcher.run_pass(now=row.next_attempt_at + dt.timedelta(seconds=1))
    row.refresh_from_db()
    assert (stats.delivered, row.delivery_status) == (1, "ACKED")
    assert PlanningInputSignal.objects.filter(source_event_id=ev).count() == 1
    assert len(_needs(status="OPEN")) == 1
    # the delay is the integration policy's (5 s base, jitter shortens by at most 25 %)
    assert INTEGRATION_POLICY.max_attempts == 8


def test_dead_letter_records_the_lost_input_raises_a_need_and_a_replay_restores_freshness(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    w, v = _committed_world(p)
    before = _frozen_schedule(v)

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("SYNTHETIC permanent failure")

    monkeypatch.setattr(integ, "affected", boom)
    ev = _order_event(w, "changed", change_request_id=str(uuid.uuid4()), kind="DUE_DATE")
    policy = OutboxPolicy(
        max_attempts=1, base_delay=dt.timedelta(milliseconds=1), max_delay=dt.timedelta(seconds=1)
    )
    stats = dispatcher.drain(policy=policy)
    assert stats.dead_lettered == 1
    assert OutboxEvent.objects.get(event_id=ev).delivery_status == "DEAD_LETTER"
    rec = CompensationRecord.objects.get(consumer=CONSUMER, event_id=ev)
    assert rec.outcome == "COMPLETED"  # the hook recorded the lost input (no manual step needed to see it)
    (lost,) = PlanningInputSignal.objects.filter(source_event_id=ev)
    assert (lost.delivery, lost.scope, lost.committed_impact) == ("DEAD_LETTERED", "GLOBAL", True)
    (need,) = _needs(status="OPEN")
    assert (need.reason, need.serial_id, need.schedule_version_id) == ("INPUT_DELIVERY_FAILED", None, v.pk)
    fr = integ.input_freshness()
    assert fr["state"] == "INPUT_UNKNOWN"
    assert (fr["delivery"]["lost_inputs"], fr["delivery"]["dead_letters"]) == (1, 1)
    h = capacity_solve_health()
    assert h.planning_inputs_lost == 1 and h.open_repair_needs == 1
    assert "PLANNING_INPUT_LOST" in capacity_solve_verdict(h)
    # the compensation is idempotent: a sweep records nothing more
    publisher = cs.RegistryPublisher(dispatcher.build_registry())
    cs.sweep_dead_letters(publisher)
    assert CompensationRecord.objects.filter(event_id=ev).count() == 1
    assert PlanningInputSignal.objects.filter(source_event_id=ev).count() == 1
    assert _frozen_schedule(v) == before
    # the cause is fixed and an operator replays the event: the input is processed, the loss is closed
    monkeypatch.undo()
    ob.replay_dead_letter(w.p["plm"].caller.context(None), ev, reason="سبب خطا رفع شد (ساختگی)")
    dispatcher.drain()
    assert PlanningInputSignal.objects.filter(source_event_id=ev, delivery="PROCESSED").count() == 1
    fr = integ.input_freshness()
    assert fr["delivery"]["lost_inputs"] == 0 and fr["state"] == "REPAIR_NEEDED"
    assert {n.reason for n in _needs(status="OPEN")} == {"INPUT_DELIVERY_FAILED", "ORDER_CHANGED"}
    assert "PLANNING_INPUT_LOST" not in capacity_solve_verdict(capacity_solve_health())


# ---------------------------------------------------------------------------------------------- carry over
def test_a_new_committed_version_closes_the_old_needs_and_carries_over_those_that_still_apply(
    p: dict[str, Who],
) -> None:
    w, v1 = _committed_world(p)
    _standard_event(w, "superseded", "10")
    _order_event(w, "changed", change_request_id=str(uuid.uuid4()), kind="QUANTITY")
    dispatcher.drain()
    old = _needs(schedule_version=v1, status="OPEN")
    assert sorted({n.reason for n in old}) == ["ORDER_CHANGED", "STANDARD_SUPERSEDED"] and len(old) == 4
    v2 = _commit(w)  # its snapshot was taken after both changes were received
    v1.refresh_from_db()
    assert (v1.status, v2.status) == ("SUPERSEDED", "COMMITTED")
    closed = _needs(schedule_version=v1)
    assert {(n.status, n.resolution, n.resolved_by_id) for n in closed} == {
        ("RESOLVED", "VERSION_SUPERSEDED", None)
    }
    carried = _needs(schedule_version=v2, status="OPEN")
    # the order change is reflected by the new snapshot; the (synthetic) superseded standard is still used
    assert {n.reason for n in carried} == {"STANDARD_SUPERSEDED"} and len(carried) == 2
    assert {n.carried_from_id for n in carried} == {n.pk for n in closed if n.reason == "STANDARD_SUPERSEDED"}
    assert OutboxEvent.objects.filter(event_type="planning.repair_need.resolved").count() == 4
    fr = integ.input_freshness()
    assert fr["schedule"]["schedule_version_id"] == str(v2.pk)
    assert fr["schedule"]["open_by_reason"] == {"STANDARD_SUPERSEDED": 2}


def test_package_superseded_raises_needs_only_when_the_route_changes(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    w, v = _committed_world(p)
    pkg = w.package
    payload = {"id": str(pkg.pk), "package_no": pkg.package_no, "status": "SUPERSEDED"}
    _emit("engineering.package.superseded", "engineering.package", pkg.pk, payload)
    dispatcher.drain()
    assert _needs() == []  # the newest RELEASED package still pins the same OPC revision
    monkeypatch.setattr(
        integ, "current_route", lambda _sr: uuid.uuid4()
    )  # a newer release with another route
    _emit("engineering.package.superseded", "engineering.package", pkg.pk, payload)
    dispatcher.drain()
    assert [(n.reason, n.serial_id) for n in _needs()] == [
        ("PACKAGE_SUPERSEDED", s) for s in sorted(w5_serials(w))
    ]
    sig = PlanningInputSignal.objects.filter(kind="PACKAGE_SUPERSEDED").order_by("received_at").last()
    assert sig is not None and sorted(sig.serial_ids) == sorted(str(s) for s in w5_serials(w))
    assert v.status == "COMMITTED"


def w5_serials(w: World) -> list[uuid.UUID]:
    return [s.pk for s in w.serials]


# ---------------------------------------------------------------------------------------------- decision
def _refused(fn: Callable[[], Any], code: str, reason: str | None = None) -> None:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == code, (exc.value.code, exc.value.errors)
    if reason:
        assert reason in [e.code for e in exc.value.errors]


def test_planner_resolves_or_dismisses_a_need_with_a_reason_and_the_api_serves_the_contract(
    p: dict[str, Who],
) -> None:
    w, v = _committed_world(p)
    _serial_cancelled(w.serials[0])
    _serial_cancelled(w.serials[1])
    dispatcher.drain()
    n0, n1 = _needs()
    po = w.p["po"]
    _refused(
        lambda: integ.resolve_repair_need(
            p["viewer"].caller, n0.pk, expected_version=1, outcome="DISMISSED", note="سبب ساختگی"
        ),
        "ACCESS_DENIED",
    )
    _refused(
        lambda: integ.resolve_repair_need(
            po.caller, n0.pk, expected_version=1, outcome="DISMISSED", note="ok"
        ),
        "VALIDATION_FAILED",
    )
    _refused(
        lambda: integ.resolve_repair_need(
            po.caller, n0.pk, expected_version=1, outcome="CLOSED", note="سبب ساختگی"
        ),
        "VALIDATION_FAILED",
    )
    _refused(
        lambda: integ.resolve_repair_need(
            po.caller, n0.pk, expected_version=9, outcome="DISMISSED", note="سبب ساختگی"
        ),
        "VERSION_CONFLICT",
    )
    done = integ.resolve_repair_need(
        po.caller,
        n0.pk,
        expected_version=n0.row_version,
        outcome="DISMISSED",
        note="سریال ساختگی خارج از افق است",
    )
    assert (done.status, done.resolution, done.resolved_by_id, done.row_version) == (
        "DISMISSED",
        "DECIDED",
        po.pk,
        2,
    )
    assert OutboxEvent.objects.filter(event_type="planning.repair_need.dismissed").count() == 1
    assert AuditEvent.objects.filter(
        action="planning.repair_need.dismiss", reason="سریال ساختگی خارج از افق است"
    ).exists()
    _refused(
        lambda: integ.resolve_repair_need(
            po.caller, n0.pk, expected_version=2, outcome="RESOLVED", note="سبب ساختگی"
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        "STATE_NOT_ALLOWED",
    )
    # HTTP: freshness, list, detail (ETag), resolve (If-Match + Idempotency-Key, replay = the same answer)
    c: Client = session_client(po.user)
    r = get(c, "/planning/input-freshness")
    assert r.status_code == 200 and r["Cache-Control"].startswith("no-store"), r.content[:400]
    oc.validate_response("/planning/input-freshness", "get", r)
    assert body(r)["state"] == "REPAIR_NEEDED" and body(r)["run"] is None
    run = _queued(w)
    r = get(c, "/planning/input-freshness", {"scenario_run_id": str(run.pk)})
    oc.validate_response("/planning/input-freshness", "get", r)
    assert body(r)["run"]["scenario_run_id"] == str(run.pk) and body(r)["run"]["state"] == "CURRENT"
    assert get(c, "/planning/input-freshness", {"scenario_run_id": str(uuid.uuid4())}).status_code == 404
    cm = session_client(p["cm"].user)  # schedule.read, no scenario.read
    assert get(cm, "/planning/input-freshness").status_code == 200
    assert get(cm, "/planning/input-freshness", {"scenario_run_id": str(run.pk)}).status_code == 403
    r = get(c, "/planning/repair-needs", {"status": "OPEN"})
    oc.validate_response("/planning/repair-needs", "get", r)
    assert [i["repair_need_id"] for i in body(r)["items"]] == [str(n1.pk)]
    path = f"/planning/repair-needs/{n1.pk}"
    r = get(c, path)
    oc.validate_response("/planning/repair-needs/{repair_need_id}", "get", r)
    assert r["ETag"] == '"1"' and body(r)["signal"]["kind"] == "SERIAL_CANCELLED"
    key = str(uuid.uuid4())
    data = {"outcome": "RESOLVED", "note": "سناریوی ترمیم ساختگی اجرا شد"}
    r = post(c, f"{path}/resolve", data, HTTP_IF_MATCH='"1"', HTTP_IDEMPOTENCY_KEY=key)
    assert r.status_code == 200, r.content[:400]
    oc.validate_response("/planning/repair-needs/{repair_need_id}/resolve", "post", r)
    assert body(r)["status"] == "RESOLVED" and body(r)["resolution"] == "DECIDED"
    again = post(c, f"{path}/resolve", data, HTTP_IF_MATCH='"1"', HTTP_IDEMPOTENCY_KEY=key)
    assert again.status_code == 200 and body(again) == body(r)
    r = post(c, f"{path}/resolve", data, HTTP_IF_MATCH='"2"', HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert r.status_code == 409
    oc.validate_response("/planning/repair-needs/{repair_need_id}/resolve", "post", r)
    viewer = session_client(p["viewer"].user)
    r = post(viewer, f"{path}/resolve", data, HTTP_IF_MATCH='"2"', HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert r.status_code == 403
    assert integ.input_freshness()["state"] == "CHANGED_SINCE_COMMIT"
    assert v.status == "COMMITTED"


def test_db_guards_signals_are_append_only_and_decided_needs_are_frozen(p: dict[str, Who]) -> None:
    w, _v = _committed_world(p)
    _serial_cancelled(w.serials[0])
    dispatcher.drain()
    (n,) = _needs()
    sig = n.signal
    for sql, params in (
        ("UPDATE planning_input_signal SET kind = 'ORDER_CHANGED' WHERE id = %s", [sig.pk]),
        ("DELETE FROM planning_input_signal WHERE id = %s", [sig.pk]),
        ("DELETE FROM planning_repair_need WHERE id = %s", [n.pk]),
        ("UPDATE planning_repair_need SET reason = 'ORDER_CHANGED' WHERE id = %s", [n.pk]),
        ("UPDATE planning_repair_need SET status = 'DISMISSED' WHERE id = %s", [n.pk]),  # no decider / note
        ("UPDATE planning_repair_need SET status = 'BOGUS' WHERE id = %s", [n.pk]),
    ):
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
            cur.execute(sql, params)
    integ.resolve_repair_need(
        w.p["po"].caller, n.pk, expected_version=1, outcome="RESOLVED", note="سبب ساختگی"
    )
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
        cur.execute(
            "UPDATE planning_repair_need SET status = 'OPEN', resolution = NULL, resolved_at = NULL, "
            "resolved_by_id = NULL, resolution_note = '' WHERE id = %s",
            [n.pk],
        )
    # a second OPEN need of the same (version, reason, serial): partial UNIQUE (NULLS NOT DISTINCT)
    with pytest.raises(DatabaseError), transaction.atomic():
        for _ in range(2):
            PlanningRepairNeed.objects.create(
                schedule_version_id=n.schedule_version_id, signal=sig, reason="INPUT_DELIVERY_FAILED"
            )


# ---------------------------------------------------------------------------------------------- race
def test_concurrent_consumers_raise_one_open_need_per_version_reason_and_serial(p: dict[str, Who]) -> None:
    w, _v = _committed_world(p)
    events = [_serial_cancelled(w.serials[0]) for _ in range(4)]
    envelopes = [_envelope(e) for e in events]
    barrier = threading.Barrier(len(envelopes))
    errors: list[BaseException] = []

    def worker(env: ob.EventEnvelope) -> None:
        try:
            barrier.wait(timeout=10)
            cs.process_once(integ.HANDLER, env)
        except BaseException as exc:  # asserted below
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(e,)) for e in envelopes]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not errors, errors
    assert PlanningInputSignal.objects.filter(source_event_id__in=events).count() == 4
    assert len(_needs(status="OPEN")) == 1
    assert OutboxEvent.objects.filter(event_type="planning.repair_need.raised").count() == 1


# ---------------------------------------------------------------------------------------------- ops wiring
def test_job_status_reports_the_capacity_solver_queue_and_its_verdicts(p: dict[str, Who]) -> None:
    w = _world(p)
    _queued(w)
    out = StringIO()
    call_command("job_status", "--json", stdout=out)
    block = json.loads(out.getvalue())["capacity_solve"]
    assert (block["queued"], block["running"], block["stale_running"]) == (1, 0, 0)
    assert block["lease_seconds"] == int(runs.WORKER_POLICY.lease.total_seconds())
    later = capacity_solve_health(now=dt.datetime.now(dt.UTC) + dt.timedelta(minutes=20))
    assert capacity_solve_verdict(later) == ["CAPACITY_SOLVE_BACKLOG"]
    text = StringIO()
    call_command("job_status", stdout=text)
    assert "capacity_solve: queued=1" in text.getvalue()


def _script_env(tmp: Path) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "PYTHON": sys.executable,
            "DJANGO_SETTINGS_MODULE": "aleekhan.settings_test",
            "ALEEKHAN_ENV": "test",
            "PGDATABASE": str(connection.settings_dict["NAME"]),
            "ALEEKHAN_LOCK_DIR": str(tmp),
            "ALEEKHAN_APP_DIR": str(REPO),
        }
    )
    env.pop("ALEEKHAN_TEST_DB_NAME", None)
    return env


def test_ops_script_runs_one_worker_pass_at_a_time(p: dict[str, Who], tmp_path: Path) -> None:
    w = _world(p)
    r = _queued(w)
    env = _script_env(tmp_path)
    status = subprocess.run(
        [str(SCRIPT), "--status"], env=env, capture_output=True, text=True, timeout=120, check=False
    )
    assert status.returncode == 0, status.stderr[-800:]
    assert json.loads(status.stdout.strip().splitlines()[-1]) == {"runs_by_state": {"QUEUED": 1}}
    # a pass already holds the lock: the timer's next start exits 0 at once, nothing runs
    with (tmp_path / "aleekhan-capacity-solves.lock").open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        busy = subprocess.run(
            [str(SCRIPT)], env=env, capture_output=True, text=True, timeout=120, check=False
        )
    assert busy.returncode == 0 and json.loads(busy.stdout) == {"skipped": "PASS_ALREADY_RUNNING"}
    r.refresh_from_db()
    assert r.state == "QUEUED"
    done = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, (done.stdout[-400:], done.stderr[-800:])
    assert json.loads(done.stdout.strip().splitlines()[-1]) == {"failed": 0, "picked": 1, "stale_failed": 0}
    r.refresh_from_db()
    assert r.state == "SUCCEEDED"
    bad = subprocess.run(
        [str(SCRIPT), "--drain"], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert bad.returncode == 2
