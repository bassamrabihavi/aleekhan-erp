"""PHASE_06 / 06.6 Integration: the warehouse input consumer ``warehouse.material_inputs``, its staging
(``warehouse_input_signal``), the input-need queue (conflict queue) of the warehouse's open work, retries /
backoff, dead letter + compensation, freshness (incl. the Rahkaran snapshot queue), the user's decision on a
need (engine + HTTP, contract-validated), DB guards, a concurrency race, the Rahkaran import with retries and
backoff, the conflict items of a staged snapshot, and the REV-0655 server-side lot filters of page 49.

Upstream events are emitted with their catalogued payloads by a SYSTEM unit of work (the producer contract of
01.6 checks every payload) and carry the ids of the synthetic world; nothing in another module is changed by
them or by the consumer, and no warehouse record (separation, reservation, GAP case, stock) is changed by the
consumer either. Every rule gate stays closed (409 RULE_NOT_APPROVED where it applies); Rahkaran is never
written. Synthetic data only («داده ساختگی»). Transactional tests (committed rows), as the dispatcher runs.
"""

from __future__ import annotations

import datetime as dt
import threading
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, OperationalError, connection, connections, transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.phase01_factories import user
from platform_core.engine import consumers as cs
from platform_core.engine import outbox as ob
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import AleekhanError, DependencyUnavailable
from platform_core.engine.events import CATALOGUE
from platform_core.engine.outbox import OutboxPolicy
from platform_core.engine.uow import unit_of_work
from platform_core.integration import dispatcher
from platform_core.integration import imports as im
from platform_core.integration import phase06_import as imp
from platform_core.integration.models import ConflictItem
from platform_core.integration.phase06_models import ErpReconciliation, ReconciliationFinding
from platform_core.material.models import MaterialItem, MaterialUomConversion
from platform_core.models import AuditEvent, CompensationRecord, InboxEvent, OutboxEvent
from platform_core.supply.material_models import RequirementRun
from platform_core.warehouse import integration as integ
from platform_core.warehouse import snapshots
from platform_core.warehouse.integration_models import (
    InputNeedReason,
    WarehouseInputNeed,
    WarehouseInputSignal,
)
from platform_core.warehouse.models import (
    GapCase,
    MaterialLot,
    MaterialReservation,
    Separation,
    SeparationLine,
    SourceSnapshot,
)
from platform_core.warehouse.refusals import R6

from . import openapi_contract as oc
from . import phase06_world as w
from .phase01_api import body, get, post, session_client, with_roles
from .phase06_world import People

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
CONSUMER = integ.CONSUMER
D = Decimal


@pytest.fixture
def p() -> People:
    ensure_migration_seeds()  # an earlier transactional flush removed the seeded rows
    w.catalogue()
    return w.people()


# ---------------------------------------------------------------------------------------------- helpers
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


def _serial_cancelled(serial_id: Any) -> uuid.UUID:
    return _emit(
        "identity.serial.cancelled",
        "identity.serial",
        serial_id,
        {"id": str(serial_id), "status": "CANCELLED"},
    )


def _order(verb: str, order_id: Any) -> uuid.UUID:
    payload = {"id": str(order_id), "status": "CANCELLED" if verb == "cancelled" else "RELEASED_TO_PLAN"}
    return _emit(f"commercial.order.{verb}", "commercial.customer_order", order_id, {**payload, "version": 2})


def _package_superseded(pkg: Any) -> uuid.UUID:
    return _emit(
        "engineering.package.superseded",
        "engineering.package",
        pkg.pk,
        {"id": str(pkg.pk), "package_no": pkg.package_no, "status": "SUPERSEDED"},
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


def _needs(**f: Any) -> list[WarehouseInputNeed]:
    return list(WarehouseInputNeed.objects.filter(**f).order_by("reason", "target_type", "created_at"))


def _gap(sep: Separation, line: SeparationLine) -> GapCase:
    mat = MaterialItem.objects.get(pk=line.material_id)
    return GapCase.objects.create(
        gap_no=f"SYN-GP-{uuid.uuid4().hex[:8].upper()}",
        serial_id=sep.serial_id,
        material=mat,
        separation_line=line,
        qty_original=D("3"),
        qty_open=D("3"),
        uom_id=mat.base_uom_id,
        raised_by=user(),
    )


def _frozen(sep: Separation, gap: GapCase | None = None) -> tuple[Any, ...]:
    """The warehouse records the consumer must never change (state + row version)."""
    s = Separation.objects.get(pk=sep.pk)
    lines = sorted(SeparationLine.objects.filter(separation=sep).values_list("id", "state", "row_version"))
    res = sorted(MaterialReservation.objects.filter(separation=sep).values_list("id", "state", "row_version"))
    g = (
        GapCase.objects.filter(pk=gap.pk).values_list("state", "qty_open", "row_version").first()
        if gap
        else None
    )
    return s.status, s.row_version, lines, res, g


def _drained() -> None:
    dispatcher.drain()
    left = list(
        OutboxEvent.objects.filter(event_type__in=sorted(integ.EVENTS))
        .exclude(delivery_status="ACKED")
        .values_list("event_type", "delivery_status", "last_error")
    )
    assert left == [], left


def _world() -> tuple[Separation, SeparationLine, GapCase]:
    mat, _u = w.stock_material()
    sep, line = f6.demand(mat, "6")
    gap = _gap(sep, line)
    _drained()  # the world's own upstream events (order release, package release) are consumed first
    return sep, line, gap


# ---------------------------------------------------------------------------------------------- wiring
def test_consumer_subscribes_only_to_catalogued_upstream_events_and_documents_compensation() -> None:
    assert integ.EVENTS and integ.EVENTS <= set(CATALOGUE.event_types)
    producers = {CATALOGUE.as_dict()[t]["producer"] for t in integ.EVENTS}
    assert "platform_core.warehouse" not in producers  # only other modules' events: no self-consumption
    assert "platform_core.integration" not in producers and "platform_core.supply" not in producers
    assert producers == {
        "platform_core.commercial",
        "platform_core.product_identity",
        "platform_core.engineering",
        "platform_core.material",
        "platform_core.planning",
    }
    assert (
        integ.HANDLER.compensate is not None
        and "never changed automatically" in integ.HANDLER.compensation_doc
    )
    assert CONSUMER in dispatcher.build_registry().consumers
    assert {r.value for r in integ.NEED_REASON.values()} | {"INPUT_DELIVERY_FAILED"} == {
        "SERIAL_CANCELLED",
        "ORDER_CANCELLED",
        "ORDER_CHANGED",
        "PACKAGE_SUPERSEDED",
        "CONVERSION_RETIRED",
        "INPUT_DELIVERY_FAILED",
    }
    # R-112: PHASE_05 events mark freshness only, never a need
    assert not {integ.KIND_BY_EVENT[e] for e in integ.EVENTS if e.startswith("planning.")} & set(
        integ.NEED_REASON
    )


def test_phase06_events_with_downstream_delivery_are_catalogued_s1_and_acknowledged_today() -> None:
    """The 52 PHASE_06 events of 06.3 (+ 4 of 06.6) are catalogued S1; the ones other modules will consume are
    named with their consumer; PHASE_07 consumes its two, the dispatcher acknowledges the others."""
    phase06 = {
        t
        for t, spec in CATALOGUE.as_dict().items()
        if spec["producer"]
        in ("platform_core.warehouse", "platform_core.integration", "platform_core.supply")
        and t.split(".")[0] in ("warehouse", "qa", "integration", "supply")
        and not t.startswith("supply.tool_fabrication.")
    } | {"platform.integration.source_cells_stored", "platform.integration.import_failed"}
    assert len(phase06) == 52 + 4
    assert set(integ.PUBLISHED_FOR_DOWNSTREAM) <= phase06
    assert all(CATALOGUE.as_dict()[t]["sensitivity"] == "S1" for t in phase06)
    registry = dispatcher.build_registry()
    wired = {"warehouse.stock_transaction.issued", "warehouse.stock_transaction.returned"}  # PHASE_07 (C-241)
    assert set(integ.PUBLISHED_FOR_DOWNSTREAM) & registry.event_types == wired
    for t in wired:
        assert [h.consumer for h in registry.handlers_for(t)] == ["production.material_receipts"]
    for t in integ.PUBLISHED_FOR_DOWNSTREAM:
        props = CATALOGUE.as_dict()[t]["versions"]["1"]["properties"]
        assert not any(k.endswith("qty") or "price" in k or "name" in k for k in props), t


# ---------------------------------------------------------------------------------------------- needs
def test_cancelled_serial_raises_one_need_per_target_idempotently_and_changes_nothing(p: People) -> None:
    sep, _line, gap = _world()
    before = _frozen(sep, gap)
    ev = _serial_cancelled(sep.serial_id)
    _drained()
    (sig,) = WarehouseInputSignal.objects.filter(source_event_id=ev)
    assert (sig.kind, sig.delivery, sig.scope, sig.serial_ids) == (
        "SERIAL_CANCELLED",
        "PROCESSED",
        "SERIALS",
        [str(sep.serial_id)],
    )
    needs = _needs()
    assert [(n.reason, n.target_type, n.separation_id, n.gap_case_id, n.status) for n in needs] == [
        ("SERIAL_CANCELLED", "GAP_CASE", None, gap.pk, "OPEN"),
        ("SERIAL_CANCELLED", "SEPARATION", sep.pk, None, "OPEN"),
    ]
    assert all(n.serial_id == sep.serial_id and n.signal_id == sig.pk for n in needs)
    raised = OutboxEvent.objects.filter(event_type="warehouse.input_need.raised").order_by("id")
    assert [r.payload["target_type"] for r in raised] == ["SEPARATION", "GAP_CASE"]
    assert raised[0].payload == {
        "id": str(needs[1].pk),
        "kind": "SERIAL_CANCELLED",
        "target_type": "SEPARATION",
        "separation_id": str(sep.pk),
        "gap_case_id": None,
        "serial_id": str(sep.serial_id),
        "status": "OPEN",
    }
    assert AuditEvent.objects.filter(action="warehouse.input_need.raise", actor_type="SYSTEM").count() == 2
    # redelivery: the inbox skips it; the handler itself is idempotent too
    assert cs.process_once(integ.HANDLER, _envelope(ev)) is False
    with transaction.atomic():
        integ.handle(_envelope(ev), cs._handler_context(_envelope(ev), "default"))
    assert WarehouseInputSignal.objects.filter(source_event_id=ev).count() == 1
    assert InboxEvent.objects.filter(consumer=CONSUMER, event_id=ev).count() == 1
    # a second cancellation of the same serial: a new signal, still ONE open need per (reason, target)
    _serial_cancelled(sep.serial_id)
    # the order cancelled: ORDER_CANCELLED needs for the same targets (another reason)
    order_id = CustomerOrderLine.objects.get(serial_id=sep.serial_id).order_id
    _order("cancelled", order_id)
    _drained()
    assert WarehouseInputSignal.objects.filter(kind="SERIAL_CANCELLED").count() == 2
    assert [(n.reason, n.target_type) for n in _needs(status="OPEN")] == [
        ("ORDER_CANCELLED", "GAP_CASE"),
        ("ORDER_CANCELLED", "SEPARATION"),
        ("SERIAL_CANCELLED", "GAP_CASE"),
        ("SERIAL_CANCELLED", "SEPARATION"),
    ]
    # compensation = a need, never a change: separation, lines, reservations and the GAP case untouched
    assert _frozen(sep, gap) == before
    fr = integ.input_freshness()
    assert fr["state"] == "ACTION_NEEDED" and fr["open_input_needs"] == 4
    assert fr["open_by_reason"] == {"ORDER_CANCELLED": 2, "SERIAL_CANCELLED": 2}


def test_order_change_questions_the_separation_only_and_new_demand_marks_freshness(p: People) -> None:
    sep, _line, gap = _world()
    order_id = CustomerOrderLine.objects.get(serial_id=sep.serial_id).order_id
    _emit(
        "commercial.order.changed",
        "commercial.customer_order",
        order_id,
        {
            "id": str(order_id),
            "status": "RELEASED_TO_PLAN",
            "version": 2,
            "change_request_id": str(uuid.uuid4()),
            "kind": "QUANTITY",
        },
    )
    _order("released", order_id)
    _emit(
        "planning.schedule_version.committed",
        "planning.schedule_version",
        uuid.uuid4(),
        {
            "id": str(uuid.uuid4()),
            "version_no": 1,
            "source_run_id": str(uuid.uuid4()),
            "status": "COMMITTED",
            "operations": 2,
            "commitments": 1,
        },
    )
    assert integ.input_freshness()["state"] == "PENDING_DELIVERY"  # not consumed yet: never "current"
    assert integ.input_freshness()["delivery"]["undelivered_events"] == 3
    _drained()
    assert [(n.reason, n.target_type) for n in _needs()] == [("ORDER_CHANGED", "SEPARATION")]  # GAP untouched
    kinds = sorted(WarehouseInputSignal.objects.filter(delivery="PROCESSED").values_list("kind", flat=True))
    assert {"ORDER_CHANGED", "ORDER_RELEASED", "SCHEDULE_COMMITTED"} <= set(kinds)
    sched = WarehouseInputSignal.objects.get(kind="SCHEDULE_COMMITTED")
    assert (sched.scope, sched.serial_ids) == ("GLOBAL", [])
    assert GapCase.objects.get(pk=gap.pk).state == "OPEN"


def test_package_supersede_raises_a_need_only_when_the_new_release_pins_another_bom(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    sep, _line, _gap = _world()
    pkg = sep.technical_package
    # the package is still the newest RELEASED one of its style revision (same BOM): nothing to question
    _package_superseded(pkg)
    _drained()
    assert _needs() == []
    assert WarehouseInputSignal.objects.get(kind="PACKAGE_SUPERSEDED").scope == "GLOBAL"
    # the release that replaced it pins another BOM revision (the builder path is exercised in PHASE_04)
    monkeypatch.setattr(integ, "current_bom", lambda _style: uuid.uuid4())
    _package_superseded(pkg)
    _drained()
    ((reason, target, sid),) = [(n.reason, n.target_type, n.separation_id) for n in _needs()]
    assert (reason, target, sid) == ("PACKAGE_SUPERSEDED", "SEPARATION", sep.pk)
    assert Separation.objects.get(pk=sep.pk).status == "OPEN"


def test_retired_conversion_questions_the_open_separation_whose_line_uses_it(p: People) -> None:
    by, checker = user(), user()
    ser, pkg = f6.serial_with_package()
    sep = f6.separation(ser, pkg, by)
    mat, unit = f6.material()
    bom_unit = f4.uom("AREA")
    conv = MaterialUomConversion.objects.create(
        from_uom=bom_unit, to_uom=unit, factor=D("2"), basis_note="synthetic factor", created_by=by
    )
    MaterialUomConversion.objects.filter(pk=conv.pk).update(
        status="APPROVED", decided_by=checker, decided_at=Now()
    )
    f6.separation_line(
        sep, mat, bom_uom_id=bom_unit.pk, conversion=conv, conversion_check="APPROVED", bom_qty=D("5")
    )
    _drained()
    other_conv = uuid.uuid4()
    for cid in (other_conv, conv.pk):
        _emit(
            "material.uom_conversion.retired",
            "material.uom_conversion",
            cid,
            {"id": str(cid), "status": "RETIRED", "material_id": None},
        )
    _drained()
    ((reason, target, sid),) = [(n.reason, n.target_type, n.separation_id) for n in _needs()]
    assert (reason, target, sid) == ("CONVERSION_RETIRED", "SEPARATION", sep.pk)


# ---------------------------------------------------------------------------------------------- delivery
def test_transient_failure_is_retried_with_backoff_then_applied_once(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    sep, _line, _gap = _world()
    real = integ.targets
    calls = {"n": 0}

    def flaky(kind: Any, env: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("SYNTHETIC transient failure")
        return real(kind, env)

    monkeypatch.setattr(integ, "targets", flaky)
    ev = _serial_cancelled(sep.serial_id)
    stats = dispatcher.run_pass()
    row = OutboxEvent.objects.get(event_id=ev)
    assert (stats.failed, row.delivery_status, row.attempts) == (1, "FAILED", 1)
    assert row.last_error == f"HANDLER_FAILED:{CONSUMER}:ConnectionError"  # safe code, never the message
    assert row.next_attempt_at > row.updated_at - dt.timedelta(seconds=1)  # backed off
    assert not WarehouseInputSignal.objects.filter(source_event_id=ev).exists()  # rolled back with the inbox
    assert not InboxEvent.objects.filter(consumer=CONSUMER, event_id=ev).exists()
    # the planning consumer of the same event is not re-run by the retry (its inbox row exists)
    assert InboxEvent.objects.filter(consumer="planning.input_freshness", event_id=ev).count() == 1
    assert dispatcher.run_pass().claimed == 0  # not due before the backoff delay
    stats = dispatcher.run_pass(now=row.next_attempt_at + dt.timedelta(seconds=1))
    row.refresh_from_db()
    assert (stats.delivered, row.delivery_status) == (1, "ACKED")
    assert WarehouseInputSignal.objects.filter(source_event_id=ev).count() == 1
    assert len(_needs(status="OPEN")) == 2


def test_dead_letter_records_the_lost_input_raises_a_global_need_and_a_replay_restores_freshness(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    sep, _line, gap = _world()
    before = _frozen(sep, gap)

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("SYNTHETIC permanent failure")

    monkeypatch.setattr(integ, "targets", boom)
    ev = _serial_cancelled(sep.serial_id)
    policy = OutboxPolicy(
        max_attempts=1, base_delay=dt.timedelta(milliseconds=1), max_delay=dt.timedelta(seconds=1)
    )
    stats = dispatcher.drain(policy=policy)
    assert stats.dead_lettered == 1
    assert OutboxEvent.objects.get(event_id=ev).delivery_status == "DEAD_LETTER"
    rec = CompensationRecord.objects.get(consumer=CONSUMER, event_id=ev)
    assert rec.outcome == "COMPLETED"  # the hook recorded the lost input
    (lost,) = WarehouseInputSignal.objects.filter(source_event_id=ev)
    assert (lost.delivery, lost.scope, lost.serial_ids) == ("DEAD_LETTERED", "GLOBAL", [])
    (need,) = _needs(status="OPEN")
    assert (need.reason, need.target_type, need.separation_id, need.serial_id) == (
        "INPUT_DELIVERY_FAILED",
        "GLOBAL",
        None,
        None,
    )
    fr = integ.input_freshness()
    assert fr["state"] == "INPUT_UNKNOWN"
    assert (fr["delivery"]["lost_inputs"], fr["delivery"]["dead_letters"]) == (1, 1)
    # the compensation is idempotent: a sweep records nothing more
    publisher = cs.RegistryPublisher(dispatcher.build_registry())
    cs.sweep_dead_letters(publisher)
    assert CompensationRecord.objects.filter(event_id=ev, consumer=CONSUMER).count() == 1
    assert WarehouseInputSignal.objects.filter(source_event_id=ev).count() == 1
    assert _frozen(sep, gap) == before
    # the cause is fixed and an operator replays the event: the input is processed, the loss is closed
    monkeypatch.undo()
    ob.replay_dead_letter(p.whm.caller.context(None), ev, reason="سبب خطا رفع شد (ساختگی)")
    dispatcher.drain()
    assert WarehouseInputSignal.objects.filter(source_event_id=ev, delivery="PROCESSED").count() == 1
    fr = integ.input_freshness()
    assert fr["delivery"]["lost_inputs"] == 0 and fr["state"] == "ACTION_NEEDED"
    assert {n.reason for n in _needs(status="OPEN")} == {"INPUT_DELIVERY_FAILED", "SERIAL_CANCELLED"}


# ---------------------------------------------------------------------------------------------- decision
def test_resolve_and_dismiss_need_a_note_the_permission_and_an_open_need(p: People) -> None:
    sep, _line, gap = _world()
    _serial_cancelled(sep.serial_id)
    _drained()
    n_gap, n_sep = _needs()
    before = _frozen(sep, gap)
    with pytest.raises(AleekhanError) as exc:
        integ.resolve_input_need(
            p.supo.caller, n_sep.pk, expected_version=n_sep.row_version, outcome="RESOLVED", note="ساختگی"
        )
    assert exc.value.code.value == "ACCESS_DENIED"
    with pytest.raises(AleekhanError) as exc:
        integ.resolve_input_need(
            p.who.caller, n_sep.pk, expected_version=n_sep.row_version, outcome="RESOLVED", note="x"
        )
    assert exc.value.errors[0].field == "note"
    with pytest.raises(AleekhanError) as exc:
        integ.resolve_input_need(
            p.who.caller, n_sep.pk, expected_version=n_sep.row_version, outcome="OPEN", note="ساختگی"
        )
    assert exc.value.errors[0].code == R6.INVALID.value
    n = integ.resolve_input_need(
        p.who.caller, n_sep.pk, expected_version=n_sep.row_version, outcome="RESOLVED", note="جداسازی لغو شد"
    )
    assert (n.status, n.resolved_by_id, n.row_version) == ("RESOLVED", p.who.user.pk, 2)
    d = integ.resolve_input_need(
        p.whm.caller,
        n_gap.pk,
        expected_version=n_gap.row_version,
        outcome="DISMISSED",
        note="کسری ادامه دارد",
    )
    assert d.status == "DISMISSED"
    with pytest.raises(AleekhanError) as exc:
        integ.resolve_input_need(
            p.who.caller, n.pk, expected_version=n.row_version, outcome="DISMISSED", note="دوباره"
        )
    assert exc.value.errors[0].code == R6.STATE_NOT_ALLOWED.value
    ev = OutboxEvent.objects.get(event_type="warehouse.input_need.dismissed")
    assert ev.payload["status"] == "DISMISSED" and ev.payload["target_type"] == "GAP_CASE"
    assert OutboxEvent.objects.filter(event_type="warehouse.input_need.resolved").count() == 1
    assert _frozen(sep, gap) == before  # the decision changes nothing else
    assert integ.input_freshness()["state"] == "CURRENT"


def test_http_freshness_queue_and_resolve_are_contract_valid_and_scoped(p: People) -> None:
    sep, _line, _gap = _world()
    _serial_cancelled(sep.serial_id)
    _drained()
    c = session_client(p.who.user)
    r = get(c, "/warehouse/input-freshness")
    assert r.status_code == 200 and r["Cache-Control"] == "no-store"
    oc.validate_response("/warehouse/input-freshness", "get", r)
    b = body(r)
    assert b["state"] == "ACTION_NEEDED" and b["rahkaran"]["source_code"] == "rahkaran_excel"
    assert "SNAPSHOT_NOT_ACCOUNTED" in b["rahkaran"]["attention"]
    assert b["rahkaran"]["snapshot"]["blocked_by_decisions"] == ["DEC-016"]  # TECHNICAL_DEFAULT basis
    r = get(c, "/warehouse/input-needs", {"status": "OPEN", "target_type": "SEPARATION"})
    oc.validate_response("/warehouse/input-needs", "get", r)
    (item,) = body(r)["items"]
    assert item["separation_id"] == str(sep.pk) and item["signal"]["kind"] == "SERIAL_CANCELLED"
    assert get(c, "/warehouse/input-needs", {"reason": "NOPE"}).status_code == 400
    path = f"/warehouse/input-needs/{item['input_need_id']}"
    r = get(c, path)
    assert r.status_code == 200 and r["ETag"] == '"1"'
    oc.validate_response("/warehouse/input-needs/{input_need_id}", "get", r)
    data = {"outcome": "RESOLVED", "note": "جداسازی بررسی شد (ساختگی)"}
    key = str(uuid.uuid4())
    r = post(c, f"{path}/resolve", data, HTTP_IF_MATCH='"1"', HTTP_IDEMPOTENCY_KEY=key)
    assert r.status_code == 200 and body(r)["status"] == "RESOLVED", r.content
    oc.validate_response("/warehouse/input-needs/{input_need_id}/resolve", "post", r)
    again = post(c, f"{path}/resolve", data, HTTP_IF_MATCH='"1"', HTTP_IDEMPOTENCY_KEY=key)
    assert again.status_code == 200 and again["Idempotent-Replayed"] == "true"
    r = post(c, f"{path}/resolve", data, HTTP_IF_MATCH='"2"', HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert r.status_code == 409 and body(r)["errors"][0]["code"] == "STATE_NOT_ALLOWED"
    oc.validate_response("/warehouse/input-needs/{input_need_id}/resolve", "post", r)
    # supply officer: reads the queue (warehouse.stock.read), never decides it (warehouse.reservation.confirm)
    supo = session_client(p.supo.user)
    assert get(supo, "/warehouse/input-freshness").status_code == 200
    r = post(supo, f"{path}/resolve", data, HTTP_IF_MATCH='"2"', HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert r.status_code == 403
    employee = session_client(with_roles("employee"))
    assert get(employee, "/warehouse/input-freshness").status_code == 403
    assert get(employee, path).status_code == 403


# ---------------------------------------------------------------------------------------------- DB guards
def _refused(fn: Callable[[], Any], rule: str) -> None:
    with pytest.raises(DatabaseError) as exc, transaction.atomic():
        fn()
    assert rule in str(exc.value), str(exc.value)


def test_db_guards_append_only_signal_frozen_needs_target_and_one_open_need(p: People) -> None:
    sep, _line, gap = _world()
    _serial_cancelled(sep.serial_id)
    _drained()
    sig = WarehouseInputSignal.objects.get(kind="SERIAL_CANCELLED")
    _refused(lambda: WarehouseInputSignal.objects.filter(pk=sig.pk).update(kind="ORDER_CHANGED"), "append")
    _refused(lambda: WarehouseInputSignal.objects.filter(pk=sig.pk).delete(), "")
    _n_gap, n_sep = _needs()
    _refused(lambda: WarehouseInputNeed.objects.filter(pk=n_sep.pk).delete(), "")
    _refused(
        lambda: WarehouseInputNeed.objects.create(
            signal=sig, reason="SERIAL_CANCELLED", target_type="SEPARATION", separation=sep
        ),
        "uq_warehouse_input_need_open",
    )
    _refused(
        lambda: WarehouseInputNeed.objects.create(
            signal=sig, reason="SERIAL_CANCELLED", target_type="GLOBAL", serial_id=sep.serial_id
        ),
        "ck_warehouse_input_need_target",
    )
    _refused(
        lambda: WarehouseInputNeed.objects.create(
            signal=sig, reason="ORDER_CHANGED", target_type="SEPARATION", separation=sep, gap_case=gap
        ),
        "ck_warehouse_input_need_target",
    )
    _refused(
        lambda: WarehouseInputNeed.objects.filter(pk=n_sep.pk).update(status="RESOLVED"),
        "ck_warehouse_input_need_closed",
    )
    _refused(
        lambda: WarehouseInputNeed.objects.filter(pk=n_sep.pk).update(reason="ORDER_CHANGED"), "immutable"
    )
    who = user()
    WarehouseInputNeed.objects.filter(pk=n_sep.pk).update(
        status="DISMISSED", resolved_by=who, resolved_at=Now(), resolution_note="ساختگی"
    )
    _refused(
        lambda: WarehouseInputNeed.objects.filter(pk=n_sep.pk).update(resolution_note="دیگر"), "terminal"
    )
    # a closed need frees the slot: the same (reason, target) may be raised again
    WarehouseInputNeed.objects.create(
        signal=sig, reason="SERIAL_CANCELLED", target_type="SEPARATION", separation=sep
    )


def test_concurrent_raises_of_the_same_need_converge_on_one(p: People) -> None:
    sep, _line, _gap = _world()
    ev = _serial_cancelled(sep.serial_id)  # not dispatched: the signal below is written by hand
    sig = WarehouseInputSignal.objects.create(
        source_event_id=ev,
        delivery="PROCESSED",
        event_type="identity.serial.cancelled",
        aggregate_type="identity.serial",
        aggregate_id=str(sep.serial_id),
        kind="SERIAL_CANCELLED",
        scope="SERIALS",
        serial_ids=[str(sep.serial_id)],
        occurred_at=Now(),
    )
    barrier = threading.Barrier(4)
    out: list[Any] = []
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            barrier.wait(timeout=10)
            with transaction.atomic():
                out.append(
                    integ._raise_need(
                        RequestContext(Actor.system()),
                        sig,
                        InputNeedReason.SERIAL_CANCELLED,
                        separation=sep,
                    )
                )
        except BaseException as exc:
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == []
    assert sum(n is not None for n in out) == 1
    assert WarehouseInputNeed.objects.filter(separation=sep, status="OPEN").count() == 1
    assert OutboxEvent.objects.filter(event_type="warehouse.input_need.raised").count() == 1
    assert connection.is_usable()


# ---------------------------------------------------------------------------------------------- freshness
def test_requirement_run_freshness_and_rahkaran_queue_with_findings(p: People) -> None:
    assert integ.input_freshness()["requirement_run"] is None
    RequirementRun.objects.create(
        computed_by=user(), demand_as_of=w.T0, stock_as_of=w.T0, rule_version="SYN-provisional"
    )
    assert integ.input_freshness()["requirement_run"]["state"] == "CURRENT"
    _emit(
        "planning.program_version.approved",
        "planning.program_version",
        uuid.uuid4(),
        {"id": str(uuid.uuid4()), "program_id": str(uuid.uuid4()), "version_no": 2, "status": "APPROVED"},
    )
    _emit(
        "material.item.status_changed",
        "material.item",
        uuid.uuid4(),
        {"id": str(uuid.uuid4()), "status": "RETIRED"},
    )
    _drained()
    rr = integ.input_freshness()["requirement_run"]
    assert rr["state"] == "INPUT_CHANGED" and rr["signals_by_kind"] == {
        "MATERIAL_STATUS": 1,
        "PROGRAM_VERSION": 1,
    }
    assert _needs() == []  # freshness only
    # an ACCOUNTED snapshot with an OPEN reconciliation and one OPEN finding (synthetic rows)
    mat, _u = w.stock_material()
    snap = w.accounted_snapshot([w.SnapLine(mat, "5")], uploader=p.dio, accountant=p.whm)
    rec = ErpReconciliation.objects.create(
        source_snapshot=snap, operational_as_of=w.T0, created_by=p.who.user
    )
    ReconciliationFinding.objects.create(
        reconciliation=rec, entity_reference="SYN-ITEM", erp_value=D("5"), operational_value=D("0"),
        difference=D("5"), created_by=p.who.user,
    )  # fmt: skip
    q = integ.rahkaran_queue()
    assert (q["open_reconciliations"], q["open_findings"]) == (1, 1)
    assert (
        q["snapshot"]["snapshot_id"] == str(snap.pk)
        and q["snapshot"]["threshold_basis"] == "TECHNICAL_DEFAULT"
    )
    assert "FINDINGS_OPEN" in q["attention"] and "SNAPSHOT_NOT_ACCOUNTED" not in q["attention"]
    rr = integ.input_freshness()["requirement_run"]
    assert rr["newer_snapshot_accounted"] is True


# ---------------------------------------------------------------------------------------------- Rahkaran
def _approved_profile(p: People, unit_code: str) -> Any:
    prof = imp.create_import_profile(
        p.dio.caller, code="syn_rahkaran_stock_66", name_fa="پروفایل ساختگی", target="RAHKARAN_STOCK_SNAPSHOT"
    )
    rev = imp.propose_profile_revision(
        p.dio.caller,
        prof.pk,
        sheet_name=w.SHEET,
        header_row=2,
        header_mappings=w.mapping(),
        unit_declarations=[{"source_label": w.UNIT_LABEL, "uom": unit_code}],
        change_reason="نگاشت ساختگی",
    )
    imp.decide_profile_revision(p.whm.caller, rev.pk, approve=True, expected_version=rev.row_version)
    return prof


def _workbook(known: MaterialItem) -> bytes:
    return w.synthetic_stock_workbook(
        [
            [known.code, "نام ساختگی یک", w.UNIT_LABEL, "SYN-ST", 5, 3, 2, ("=", 6), 1234],
            ["SYN-NOT-IN-MASTER", "نام ساختگی سه", w.UNIT_LABEL, "SYN-ST", 1, 0, 0, 2, 7],
        ]
    )


class _Pg(Exception):
    sqlstate = "40P01"  # deadlock_detected: transient


def _transient() -> OperationalError:
    exc = OperationalError("SYNTHETIC deadlock")
    exc.__cause__ = _Pg()
    return exc


def test_import_raises_snapshot_conflicts_once_and_never_accounts_the_snapshot(p: People) -> None:
    known, unit = w.stock_material()
    prof = _approved_profile(p, unit.code)
    content = _workbook(known)
    run = imp.import_stock_workbook_with_retry(
        p.dio.caller,
        prof.pk,
        content=content,
        original_name="syn.xlsx",
        source_as_of=w.T0,
        sleep=lambda _s: None,
    )
    assert run.attempts == 1 and run.result.created
    items = {c.kind: c for c in ConflictItem.objects.filter(source__code="rahkaran_excel", status="OPEN")}
    assert set(items) == {"rahkaran_line_unmatched", "rahkaran_balance_mismatch"}
    snap_id = str(run.result.snapshot_id)
    for c in items.values():
        assert c.conflict_key == f"snapshot:{snap_id}" and c.batch_id == run.result.batch.pk
        assert c.details == {"snapshot_id": snap_id, "line_count": 1, "cell_refs": ["A4"]}
    assert "SYN-NOT-IN-MASTER" not in str([c.details for c in items.values()])  # cell refs only, never a code
    assert OutboxEvent.objects.filter(event_type="platform.integration.conflict_raised").count() == 2
    # WH-01: the same file again = the same batch / snapshot, no new conflict item
    again = imp.import_stock_workbook_with_retry(
        p.dio.caller, prof.pk, content=content, original_name="copy.xlsx", source_as_of=w.T0
    )
    assert (
        not again.result.created and ConflictItem.objects.filter(source__code="rahkaran_excel").count() == 2
    )
    q = integ.rahkaran_queue()
    assert q["staged_snapshots"] == 1 and q["open_conflicts"] == 2
    assert q["attention"] == ["SNAPSHOT_NOT_ACCOUNTED", "SNAPSHOT_STAGED_NOT_ACCOUNTED", "CONFLICTS_OPEN"]
    assert q["import"]["freshness"] == "fresh" and q["import"]["threshold_basis"] == "TECHNICAL_DEFAULT"
    # the integration never accounts: the snapshot stays STAGED until the warehouse manager accepts it after
    # checking its totals (06.8: DEC-016 (c) APPROVED - the rule gate is open; this file's control totals do
    # not balance, so the manager's acceptance is refused for that reason, never RULE_NOT_APPROVED)
    assert run.result.snapshot_id is not None
    snap = SourceSnapshot.objects.get(pk=run.result.snapshot_id)
    assert snap.status == "STAGED"
    with pytest.raises(AleekhanError) as exc:
        snapshots.account_snapshot(p.whm.caller, snap.pk, expected_version=snap.row_version)
    assert exc.value.code.value == "STATE_TRANSITION_NOT_ALLOWED"
    assert "SNAPSHOT_CONTROL_TOTALS_FAILED" in {e.code for e in exc.value.errors}
    assert SourceSnapshot.objects.get(pk=snap.pk).status == "STAGED"


def test_import_retries_transient_failures_with_backoff_and_records_the_give_up(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    known, unit = w.stock_material()
    prof = _approved_profile(p, unit.code)
    content = _workbook(known)
    real = imp.import_stock_workbook
    calls = {"n": 0}

    def flaky(*a: Any, **k: Any) -> Any:
        calls["n"] += 1
        if calls["n"] <= 2:
            raise _transient()
        return real(*a, **k)

    slept: list[float] = []
    monkeypatch.setattr(imp, "import_stock_workbook", flaky)
    run = imp.import_stock_workbook_with_retry(
        p.dio.caller,
        prof.pk,
        content=content,
        original_name="syn.xlsx",
        source_as_of=w.T0,
        sleep=slept.append,
    )
    assert run.attempts == 3 and run.result.created and len(slept) == 2
    pol = im.APPLY_RETRY_POLICY
    assert pol.base.total_seconds() * 0.75 <= slept[0] <= pol.base.total_seconds()
    assert slept[1] > slept[0]  # exponential
    assert not OutboxEvent.objects.filter(event_type="platform.integration.import_failed").exists()

    # every attempt transient: give up after max_attempts, record the failure, answer 503
    def always(*_a: Any, **_k: Any) -> Any:
        raise _transient()

    monkeypatch.setattr(imp, "import_stock_workbook", always)
    other = w.synthetic_stock_workbook([[known.code, "ساختگی", w.UNIT_LABEL, "SYN-ST", 1, 0, 0, 1, 1]])
    slept.clear()
    with pytest.raises(DependencyUnavailable):
        imp.import_stock_workbook_with_retry(
            p.dio.caller,
            prof.pk,
            content=other,
            original_name="b.xlsx",
            source_as_of=w.T0,
            sleep=slept.append,
        )
    assert len(slept) == pol.max_attempts - 1
    (failed,) = OutboxEvent.objects.filter(event_type="platform.integration.import_failed")
    assert failed.payload["attempts"] == pol.max_attempts and failed.payload["error_code"] == "SQLSTATE_40P01"
    assert set(failed.payload) == {"source_code", "sha256", "attempts", "error_code"}
    assert (
        AuditEvent.objects.filter(action="platform.integration.import.failed", outcome="FAILED").count() == 1
    )
    # the failure came after the last successful import (the first one above): the queue says so
    q = integ.rahkaran_queue()
    assert "IMPORT_FAILED" in q["attention"] and q["import"]["failures_since_success"] == 1
    # a refusal is an answer: never retried, never recorded
    monkeypatch.setattr(imp, "import_stock_workbook", real)
    slept.clear()
    with pytest.raises(AleekhanError) as exc:
        imp.import_stock_workbook_with_retry(
            p.dio.caller, prof.pk, content=b"not a workbook", original_name="x.xlsx", source_as_of=w.T0,
            sleep=slept.append,
        )  # fmt: skip
    assert exc.value.errors[0].code == R6.WORKBOOK_UNREADABLE.value and slept == []
    assert OutboxEvent.objects.filter(event_type="platform.integration.import_failed").count() == 1


def test_import_retry_inside_an_outer_transaction_uses_savepoints(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The HTTP path: the idempotency transaction is open; a failed attempt rolls back to its savepoint."""
    known, unit = w.stock_material()
    prof = _approved_profile(p, unit.code)
    real = imp.import_stock_workbook
    calls = {"n": 0}

    def flaky(*a: Any, **k: Any) -> Any:
        calls["n"] += 1
        res = real(*a, **k)
        if calls["n"] == 1:
            raise _transient()  # after its writes: they must be rolled back with the savepoint
        return res

    monkeypatch.setattr(imp, "import_stock_workbook", flaky)
    with transaction.atomic():
        run = imp.import_stock_workbook_with_retry(
            p.dio.caller, prof.pk, content=_workbook(known), original_name="s.xlsx", source_as_of=w.T0,
            sleep=lambda _s: None,
        )  # fmt: skip
    assert run.attempts == 2 and run.result.created
    assert SourceSnapshot.objects.count() == 1 and ConflictItem.objects.filter(status="OPEN").count() == 2


# ---------------------------------------------------------------------------------------------- REV-0655
def test_rev0655_lot_hold_filter_and_expiry_order_are_server_side_across_pages(p: People) -> None:
    mat, _u = w.stock_material()
    by = user()
    made = {
        "rel_late": f6.lot(mat, by, "RELEASED", expiry_date=dt.date(2031, 3, 1)),
        "hold": f6.lot(mat, by, "RELEASED", expiry_date=dt.date(2031, 1, 1)),
        "quar": f6.lot(mat, by, "QUARANTINE"),
        "rel_soon": f6.lot(mat, by, "RELEASED", expiry_date=dt.date(2030, 12, 1)),
        "rel_none": f6.lot(mat, by, "RELEASED"),
    }
    MaterialLot.objects.filter(pk=made["hold"].pk).update(quality_status="ON_HOLD")  # RELEASED -> ON_HOLD
    c = session_client(p.who.user)

    def walk(params: dict[str, Any]) -> list[str]:
        ids: list[str] = []
        cursor = None
        for _ in range(10):
            q = {"material_id": str(mat.pk), "page_size": 1, **params}
            if cursor:
                q["cursor"] = cursor
            r = get(c, "/warehouse/lots", q)
            assert r.status_code == 200, r.content
            oc.validate_response("/warehouse/lots", "get", r)
            b = body(r)
            ids += [it["material_lot_id"] for it in b["items"]]
            cursor = b["page"]["next_cursor"]
            if not cursor:
                break
        return ids

    name = {str(v.pk): k for k, v in made.items()}
    assert sorted(name[i] for i in walk({"held": "true"})) == ["hold", "quar"]  # QUARANTINE is held too
    assert sorted(name[i] for i in walk({"held": "false"})) == ["rel_late", "rel_none", "rel_soon"]
    assert [name[i] for i in walk({"sort": "expiry", "has_expiry": "true"})] == [
        "rel_soon",
        "hold",
        "rel_late",
    ]
    order = [name[i] for i in walk({"sort": "expiry"})]
    assert order[:3] == ["rel_soon", "hold", "rel_late"] and sorted(order[3:]) == ["quar", "rel_none"]
    assert [name[i] for i in walk({"sort": "expiry", "has_expiry": "true", "held": "true"})] == ["hold"]
    assert get(c, "/warehouse/lots", {"held": "yes"}).status_code == 400
    assert get(c, "/warehouse/lots", {"sort": "oldest"}).status_code == 400
    assert MaterialLot.objects.filter(material=mat).count() == 5
