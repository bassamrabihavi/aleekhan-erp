"""07.4, DEC-124 (a): repair orders, spare part needs, instruments and their calibration through the services,
with two sessions where it matters (synthetic data; no machine, instrument or interval of the factory)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest

from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase03_factories import dxf_document_revision
from platform_core.engine import rules
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, NotFound, VersionConflict
from platform_core.maintenance import register
from platform_core.maintenance.models import Downtime, Machine
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.planning.calendar_windows import local_day
from platform_core.production import maintenance as mt
from platform_core.production import models as m
from platform_core.production.policy import APPROVED, IN_FORCE
from platform_core.production.refusals import R7

from .phase06_world import catalogue
from .phase07_floor import key, new_line, refuses
from .test_phase07_orders import WHY, logged, sent
from .test_phase07_service_races import race, refused

pytestmark = pytest.mark.django_db
DAY = dt.timedelta(days=1)
SECOND = dt.timedelta(seconds=1)
MNT = "maintenance_officer"


def officer(line: Any = None) -> Any:
    if line is None:
        return with_role(MNT)[1]
    return with_role(MNT, scope_kind="ORG_UNIT", scope_unit=line.org_unit)[1]


def today() -> dt.date:
    return local_day(db_now())


def broken(machine: Machine) -> Downtime:
    return Downtime.objects.create(
        machine=machine, kind="BREAKDOWN", reason_text=WHY, start_at=db_now(), recorded_by=user()
    )


def opened(caller: Any, machine: Machine, **over: Any) -> m.MaintenanceOrder:
    given = {"kind": "REPAIR", "description": WHY, "idempotency_key": key(), **over}
    return mt.open_maintenance_order(caller, machine_id=machine.pk, **given)


def need(caller: Any, order: m.MaintenanceOrder, unit: Any, **over: Any) -> m.MaintenanceOrder:
    given = {"description": "ساختگی", "qty": "2.5", "uom": unit.pk, "idempotency_key": key(), **over}
    return mt.add_spare_part_need(caller, order.pk, **given)


def tool(caller: Any, no: str = "SYN-I1", **over: Any) -> m.MeasuringInstrument:
    given = {"instrument_no": no, "title_fa": "ساختگی", "idempotency_key": key(), **over}
    return mt.register_measuring_instrument(caller, **given)


def calibrate(caller: Any, instrument: m.MeasuringInstrument, **over: Any) -> m.CalibrationRecord:
    day = today()
    given = {"calibrated_on": day, "valid_until": day + DAY, "result": "PASS", "idempotency_key": key()}
    return mt.record_calibration(caller, instrument.pk, **{**given, **over})


def everything() -> tuple[int, ...]:
    kept: tuple[Any, ...] = (
        *(m.MaintenanceOrder, m.SparePartNeed, m.MeasuringInstrument, m.CalibrationRecord),
        *(m.MaintenancePosting, AuditEvent, OutboxEvent),
    )
    return tuple(x.objects.count() for x in kept)


# ------------------------------------------------------------------------------------------- orders
def test_an_order_from_opening_to_its_end() -> None:
    me, machine = officer(), f5.machine(user())
    stop = broken(machine)
    o = opened(me, machine, machine_downtime_id=stop.pk, due_on=today())
    assert (o.status, o.opened_by_id, o.machine_downtime_id) == ("OPEN", me.user_id, stop.pk)
    assert sent("maintenance.order.opened", maintenance_order_id=o.pk, machine_id=machine.pk) == 1
    material = f4.material(f4.uom())
    seen = need(me, o, material.base_uom, material_id=material.pk)
    assert seen.row_version > o.row_version  # the need is part of what a colleague has to have seen
    row = m.SparePartNeed.objects.get(maintenance_order=o)
    assert (row.material_id, str(row.qty), row.supply_reference) == (material.pk, "2.500000", None)
    assert sent("maintenance.spare_part_need.added", maintenance_order_id=o.pk) == 1
    with pytest.raises(VersionConflict):
        mt.complete_maintenance_order(me, o.pk, result_note=WHY, expected_version=o.row_version)
    done = mt.complete_maintenance_order(me, o.pk, result_note=WHY, expected_version=seen.row_version)
    assert (done.status, done.closed_by_id, done.result_note) == ("DONE", me.user_id, WHY)
    assert sent("maintenance.order.completed") == logged("maintenance.order.complete") == 1
    stop.refresh_from_db()
    machine.refresh_from_db()
    assert (stop.status, machine.status) == ("OPEN", "IN_SERVICE")  # neither is touched by an order
    before = everything()
    for act in (mt.complete_maintenance_order, mt.cancel_maintenance_order):
        text = "result_note" if act is mt.complete_maintenance_order else "reason"
        given: dict[str, Any] = {text: WHY}
        with refuses(R7.STATE_NOT_ALLOWED):
            act(me, o.pk, expected_version=done.row_version, **given)
    with refuses(R7.STATE_NOT_ALLOWED):
        need(me, o, material.base_uom)
    assert everything() == before


def test_a_cancelled_order_keeps_its_reason() -> None:
    me = officer()
    o = opened(me, f5.machine(user()), kind="PLANNED_SERVICE")
    assert o.due_on is None  # not given: shown as missing, never proposed
    with refuses(R7.REQUIRED):
        mt.cancel_maintenance_order(me, o.pk, reason=" ", expected_version=o.row_version)
    gone = mt.cancel_maintenance_order(me, o.pk, reason=WHY, expected_version=o.row_version)
    assert (gone.status, gone.result_note, gone.closed_by_id) == ("CANCELLED", WHY, me.user_id)
    assert sent("maintenance.order.cancelled") == 1
    assert AuditEvent.objects.get(action="maintenance.order.cancel").reason == WHY


def test_what_an_order_refuses() -> None:
    me, machine, unit = officer(), f5.machine(user()), f4.uom()
    o = opened(me, machine)
    before, stop = everything(), broken(machine)
    Downtime.objects.filter(pk=stop.pk).update(status="CANCELLED", cancel_reason=WHY)
    gone = f5.machine(user())
    Machine.objects.filter(pk=gone.pk).update(status="RETIRED")
    inactive, material, disputed = f4.uom(), f4.material(f4.uom()), f4.material(unit)
    type(inactive).objects.filter(pk=inactive.pk).update(status="RETIRED")
    type(disputed).objects.filter(pk=disputed.pk).update(status="DISPUTED")
    at = db_now()
    end = partial(mt.complete_maintenance_order, me, o.pk, result_note=WHY, expected_version=o.row_version)
    cases: tuple[tuple[R7, Callable[[], Any]], ...] = (
        (R7.INVALID, lambda: opened(me, machine, kind="CLEANING")),
        (R7.REQUIRED, lambda: opened(me, machine, description="x")),
        (R7.INVALID, lambda: opened(me, machine, due_on=today() - DAY)),
        (R7.INVALID, lambda: opened(me, machine, due_on=at)),
        (R7.INVALID, lambda: opened(me, machine, machine_downtime_id=stop.pk)),
        (R7.INVALID, lambda: opened(me, machine, machine_downtime_id=broken(f5.machine(user())).pk)),
        (R7.STATE_NOT_ALLOWED, lambda: opened(me, gone)),
        (R7.REQUIRED, lambda: opened(me, machine, idempotency_key=" ")),
        *((R7.INVALID, partial(need, me, o, unit, qty=q)) for q in ("0", "0.000", "-1", "1.0000001", "x", 2)),
        (R7.REQUIRED, lambda: need(me, o, unit, description=" ")),
        (R7.INVALID, lambda: need(me, o, inactive)),
        (R7.INVALID, lambda: need(me, o, unit, uom="SYN_NONE")),
        (R7.INVALID, lambda: need(me, o, unit, material_id=uuid.uuid4())),
        (R7.INVALID, lambda: need(me, o, unit, material_id=disputed.pk)),
        (R7.UOM_MISMATCH, lambda: need(me, o, unit, material_id=material.pk)),
        (R7.INVALID, lambda: end(completed_at=o.created_at - SECOND)),
        (R7.INVALID, lambda: end(completed_at=db_now() + DAY)),
        (R7.INVALID, lambda: end(completed_at=at.replace(tzinfo=None))),
    )
    for reason, act in cases:
        with refuses(reason):
            act()
    assert everything() == before
    assert end(completed_at=at).closed_at == at


def test_a_list_of_needs_never_outgrows_what_is_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mt, "MAX_NEEDS", 2)
    me, unit = officer(), f4.uom()
    o = opened(me, f5.machine(user()))
    for _ in range(2):
        need(me, o, unit)
    with refuses(R7.STATE_NOT_ALLOWED):
        need(me, o, unit)


def test_who_may_not_write() -> None:
    line = new_line()
    machine, nowhere = f5.machine(user(), home_line=line), f5.machine(user())
    mine, other, all_lines, unit = officer(line), officer(new_line()), officer(), f4.uom()
    o, far, i = opened(mine, machine), opened(all_lines, nowhere), tool(all_lines)
    before = everything()
    roles = ("qa_inspector", "production_manager", "line_supervisor", "operator_terminal", "owner_admin")
    for caller in (with_role(r)[1] for r in roles):  # Quality and Production only read
        for write in (
            lambda c=caller: opened(c, machine),
            lambda c=caller: need(c, o, unit),
            lambda c=caller: mt.cancel_maintenance_order(c, o.pk, reason=WHY, expected_version=1),
            lambda c=caller: mt.complete_maintenance_order(c, o.pk, result_note=WHY, expected_version=1),
            lambda c=caller: tool(c, "SYN-I2"),
            lambda c=caller: calibrate(c, i),
        ):
            with pytest.raises(AccessDenied):
                write()
    hidden: tuple[Callable[[], Any], ...] = (
        lambda: opened(other, machine),
        lambda: opened(mine, nowhere),  # a machine without a line: factory-wide only
        lambda: mt.open_maintenance_order(
            mine, machine_id=uuid.uuid4(), kind="REPAIR", description=WHY, idempotency_key=key()
        ),
        lambda: need(other, o, unit),
        lambda: need(mine, far, unit),
        lambda: mt.cancel_maintenance_order(other, o.pk, reason=WHY, expected_version=1),
        lambda: mt.cancel_maintenance_order(all_lines, uuid.uuid4(), reason=WHY, expected_version=1),
        lambda: tool(mine, "SYN-I2"),  # an instrument belongs to no line
        lambda: calibrate(mine, i),
        lambda: mt.record_calibration(
            all_lines, uuid.uuid4(), calibrated_on=today(), result="FAIL", idempotency_key=key()
        ),
    )
    for act in hidden:
        with pytest.raises(NotFound):
            act()
    assert everything() == before


def test_a_permanent_key_adds_one_record() -> None:
    me, machine, unit = officer(), f5.machine(user()), f4.uom()
    k = [key() for _ in range(4)]
    o = opened(me, machine, idempotency_key=k[0], due_on=today())
    with_need = need(me, o, unit, idempotency_key=k[1])
    i = tool(me, idempotency_key=k[2])
    c = calibrate(me, i, idempotency_key=k[3])
    before = everything()
    assert opened(me, machine, idempotency_key=k[0], due_on=today()).pk == o.pk
    assert need(me, o, unit, idempotency_key=k[1], qty="2.50").row_version == with_need.row_version
    assert tool(me, idempotency_key=k[2]).pk == i.pk
    assert calibrate(me, i, idempotency_key=k[3]).pk == c.pk
    for other in (
        lambda: opened(me, machine, idempotency_key=k[0]),
        lambda: opened(officer(), machine, idempotency_key=k[0], due_on=today()),
        lambda: need(me, o, unit, idempotency_key=k[1], qty="3"),
        lambda: tool(me, "SYN-I2", idempotency_key=k[2]),
        lambda: calibrate(me, i, idempotency_key=k[3], result="FAIL", valid_until=None),
        lambda: tool(me, "SYN-I3", idempotency_key=k[0]),  # the key of another command
    ):
        with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
            other()
    assert everything() == before
    # the key is found also when the order has ended since
    mt.cancel_maintenance_order(me, o.pk, reason=WHY, expected_version=with_need.row_version)
    assert need(me, o, unit, idempotency_key=k[1]).status == "CANCELLED"
    assert m.SparePartNeed.objects.count() == 1


# ------------------------------------------------------------------------------------------- instruments
def test_instruments_and_what_a_calibration_refuses() -> None:
    me = officer()
    i = tool(me, " SYN-I1 ")
    assert (i.instrument_no, i.status) == ("SYN-I1", "ACTIVE")
    assert sent("maintenance.instrument.registered", instrument_id=i.pk) == 1
    clean = dxf_document_revision(user())
    c = calibrate(me, i, certificate_document_revision_id=clean.pk)
    assert (c.certificate_document_revision_id, c.recorded_by_id) == (clean.pk, me.user_id)
    assert calibrate(me, i, result="FAIL", valid_until=None).certificate_document_revision_id is None
    assert sent("maintenance.calibration.recorded", instrument_id=i.pk) == 2
    retired = tool(me, "SYN-I2")
    m.MeasuringInstrument.objects.filter(pk=retired.pk).update(status="RETIRED")
    dirty = dxf_document_revision(user(), clean=False)
    before, day = everything(), today()
    cases: tuple[tuple[R7, Callable[[], Any]], ...] = (
        (R7.CODE_ALREADY_USED, lambda: tool(me, "SYN-I1")),
        (R7.REQUIRED, lambda: tool(me, "  ")),
        (R7.REQUIRED, lambda: tool(me, "SYN-I3", title_fa="")),
        (R7.INVALID, lambda: calibrate(me, i, valid_until=None)),  # no interval is filled in
        (R7.INVALID, lambda: calibrate(me, i, result="FAIL")),
        (R7.INVALID, lambda: calibrate(me, i, result="OK")),
        (R7.INVALID, lambda: calibrate(me, i, valid_until=day - DAY)),
        (R7.INVALID, lambda: calibrate(me, i, calibrated_on=day + DAY)),
        (R7.REQUIRED, lambda: calibrate(me, i, calibrated_on=None)),
        (R7.STATE_NOT_ALLOWED, lambda: calibrate(me, retired)),
        (R7.INVALID, lambda: calibrate(me, i, certificate_document_revision_id=dirty.pk)),
        (R7.INVALID, lambda: calibrate(me, i, certificate_document_revision_id=uuid.uuid4())),
    )
    for reason, act in cases:
        with refuses(reason):
            act()
    assert everything() == before


def test_the_rule_can_be_closed_again(monkeypatch: pytest.MonkeyPatch) -> None:
    assert APPROVED.options["DEC-124"] == IN_FORCE.options["DEC-124"] == "a"
    me, machine = officer(), f5.machine(user())
    o, i = opened(me, machine), tool(me)
    left = {k: v for k, v in rules.APPROVED_RULE_DECISIONS.items() if k != "DEC-124"}
    monkeypatch.setattr(rules, "APPROVED_RULE_DECISIONS", left)
    before = everything()
    for act in (
        lambda: opened(me, machine),
        lambda: need(me, o, f4.uom()),
        lambda: mt.complete_maintenance_order(me, o.pk, result_note=WHY, expected_version=o.row_version),
        lambda: mt.cancel_maintenance_order(me, o.pk, reason=WHY, expected_version=o.row_version),
        lambda: tool(me, "SYN-I2"),
        lambda: calibrate(me, i),
    ):
        with refuses(R7.MAINTENANCE_RULE_NOT_APPROVED):
            act()
    assert everything() == before


# ------------------------------------------------------------------------------------------- two sessions
@pytest.fixture
def world(audit_cleanup: None) -> None:
    catalogue()
    f7.ensure_phase07_catalogue()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("world")
def test_two_sessions_add_one_record_for_one_key() -> None:
    me, machine, unit = officer(), f5.machine(user()), f4.uom()
    twice = partial(opened, me, machine, idempotency_key=key())
    o = race(twice, twice)
    assert isinstance(o, m.MaintenanceOrder) and m.MaintenanceOrder.objects.get() == o
    again = partial(need, me, o, unit, idempotency_key=key())
    assert isinstance(race(again, again), m.MaintenanceOrder) and m.SparePartNeed.objects.count() == 1
    refused(race(lambda: tool(me), lambda: tool(me)), R7.CODE_ALREADY_USED)
    i = m.MeasuringInstrument.objects.get()
    paper = partial(calibrate, me, i, idempotency_key=key())
    assert isinstance(race(paper, paper), m.CalibrationRecord) and m.CalibrationRecord.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("world")
def test_an_order_ends_once_and_not_behind_the_back_of_a_colleague() -> None:
    me, colleague, machine = officer(), officer(), f5.machine(user())
    o = opened(me, machine)
    end = partial(mt.complete_maintenance_order, colleague, o.pk, result_note=WHY)
    old = o.row_version
    result = race(lambda: need(me, o, f4.uom()), lambda: end(expected_version=old))
    assert isinstance(result, VersionConflict), result
    o.refresh_from_db()
    now = o.row_version
    stop = partial(mt.cancel_maintenance_order, me, o.pk, reason=WHY, expected_version=now)
    result = race(stop, lambda: end(expected_version=now))
    assert isinstance(result, VersionConflict), result
    o.refresh_from_db()
    assert o.status == "CANCELLED"


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("world")
def test_no_order_for_a_machine_that_is_retired_meanwhile() -> None:
    me, machine = officer(), f5.machine(user())
    machine.refresh_from_db()
    retire = partial(
        register.retire_machine, me, machine.pk, expected_version=machine.row_version, reason=WHY
    )
    refused(race(retire, lambda: opened(me, machine)), R7.STATE_NOT_ALLOWED)
    assert not m.MaintenanceOrder.objects.exists()
