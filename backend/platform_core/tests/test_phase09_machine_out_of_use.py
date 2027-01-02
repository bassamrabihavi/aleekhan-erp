"""PHASE_09 / 09.6d: planned work of a machine, a person or a line that is out of use by now stays in the plan
and does not stop the next one (REV-1951, migration 0910).
SYNTHETIC values only («محیط آزمایشی — داده ساختگی»)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.phase01_factories import user
from platform_core.maintenance.models import Machine
from platform_core.planning import apply as apply_mod
from platform_core.planning import runs, scenarios, snapshot
from platform_core.planning.models import (
    CommittedAllocation,
    OperationInstance,
    ResourceAllocation,
    ScenarioRun,
    ScheduleVersion,
)
from platform_core.resources.models import LineInstance
from platform_core.workforce.models import WorkforceMember

from .phase05_world import World
from .test_phase05_engine_services import _approve, _approved_commit_run, _run, _scenario, _two_op_world
from .test_phase05_engine_services import p as p  # pytest fixture
from .test_phase05_schema import _approve_slots

pytestmark = pytest.mark.django_db
HALF = dt.timedelta(seconds=30)
FIELDS = ("resource_kind", "resource_id", "slot_no", "start_at", "end_at", "person_min", "machine_min")


def _machine_past_the_guard(pk: Any, **values: Any) -> None:
    """TEST-ONLY: the synthetic plan lies in 2030, and a machine with future work is neither retired nor cut.
    In real life the work is past by then; the guard of the machine is skipped for this one statement."""
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        try:
            assert Machine.objects.filter(pk=pk).update(**values) == 1
        finally:
            cur.execute("SET session_replication_role = DEFAULT")


def _freeze(monkeypatch: pytest.MonkeyPatch, minutes: int = 10 * 365 * 1440) -> None:
    monkeypatch.setitem(snapshot.TECHNICAL_DEFAULT_RULE_SET, "freeze_minutes", minutes)


def _applied(w: World, r: ScenarioRun) -> ScheduleVersion:
    return apply_mod.apply_scenario_run(w.p["po"].caller, r.pk, expected_version=r.row_version)


def _uses(v: ScheduleVersion) -> list[tuple[Any, ...]]:
    rows = CommittedAllocation.objects.filter(schedule_version=v)
    return sorted(rows.values_list("operation_instance__opc_operation", *FIELDS), key=str)


def _out_of_use(w: World, cause: str) -> None:
    machine = w.machines["M1"].pk
    if cause == "retired":
        _machine_past_the_guard(machine, status="RETIRED")
    elif cause == "slots":
        none = ("slots_proposed", "slots_proposed_by", "slots_approved", "slots_approved_by")
        _machine_past_the_guard(machine, slots_approved_at=None, **dict.fromkeys(none))
    elif cause == "person":
        for m in w.members.values():
            assert WorkforceMember.objects.filter(pk=m.pk).update(status="INACTIVE") == 1
    else:
        assert LineInstance.objects.filter(pk=w.lines["L1"].pk).update(status="INACTIVE") == 1


@pytest.mark.parametrize("cause", ["retired", "slots", "person", "line"])
def test_planned_work_stays_when_who_did_it_is_out_of_use(
    p: dict[str, Any], monkeypatch: pytest.MonkeyPatch, cause: str
) -> None:
    """Before: IntegrityError in every later run for the two machine cases. A person who left or a closed line
    never stopped one; that stays so."""
    w = _two_op_world(p)
    _approve_slots(w.machines["M1"], 2, user())
    v1 = _applied(w, _approved_commit_run(w))
    slots = {x[3] for x in _uses(v1) if x[1] == "MACHINE"}
    assert slots == {1, 2}  # both serials at the same time
    _freeze(monkeypatch)
    _out_of_use(w, cause)
    for _ in range(2):  # the version after it repeats the repetition
        v = _applied(w, _approved_commit_run(w))
        assert _uses(v) == _uses(v1)


def test_an_open_operation_gets_no_machine_that_is_out_of_use(
    p: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the first operations are frozen; the second ones need the machine."""
    w = _two_op_world(p)
    v1 = _applied(w, _approved_commit_run(w))
    first = OperationInstance.objects.filter(schedule_version=v1, opc_operation__seq_label="10")
    last = max(first.values_list("start_at", flat=True))
    _freeze(monkeypatch, int((last - dt.datetime.now(dt.UTC)).total_seconds() // 60) + 1)
    frozen = set(
        OperationInstance.objects.filter(schedule_version=v1, start_at__lte=last).values_list(
            "opc_operation__seq_label", flat=True
        )
    )
    assert frozen == {"10"}
    _out_of_use(w, "retired")
    r = _run(w, _scenario(w, "COMMIT_CANDIDATE"))
    assert r.state == "SUCCEEDED" and "MACHINE_NOT_AVAILABLE" in {
        x["code"] for x in r.input_snapshot["violations"]
    }
    v2 = _applied(w, _approve(w, r))
    assert set(
        OperationInstance.objects.filter(schedule_version=v2).values_list(
            "opc_operation__seq_label", flat=True
        )
    ) == {"10"}


def _refused(fn: Callable[[], Any]) -> None:
    with pytest.raises(IntegrityError, match="a MACHINE a machine in service"), transaction.atomic():
        fn()


def test_every_other_use_of_a_retired_machine_is_refused(
    p: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guards themselves, with plain rows: of a run and of a version."""
    w = _two_op_world(p)
    v1 = _applied(w, _approved_commit_run(w))
    a, b = (
        CommittedAllocation.objects.filter(schedule_version=v1, resource_kind="MACHINE")
        .select_related("operation_instance")
        .order_by("start_at")
    )
    hour, one = dt.timedelta(hours=1), a.operation_instance
    other = OperationInstance.objects.get(
        schedule_version=v1, serial=one.serial_id, opc_operation__seq_label="10"
    )
    _out_of_use(w, "retired")

    def running() -> ScenarioRun:
        r, _new = runs.start_scenario_run(
            p["plm"].caller, _scenario(w, "COMMIT_CANDIDATE").pk, idempotency_key=uuid.uuid4()
        )
        return f5.start(r)

    def use(r: ScenarioRun, **over: Any) -> ResourceAllocation:
        data: dict[str, Any] = {
            "run": r, "order_line_id": one.order_line_id, "serial_id": one.serial_id,
            "opc_operation_id": one.opc_operation_id, "line_id": a.line_id, "resource_kind": "MACHINE",
            "resource_id": a.resource_id, "slot_no": a.slot_no, "start_at": a.start_at, "end_at": a.end_at,
            "time_source": "PUBLISHED_STANDARD",
        }  # fmt: skip
        return ResourceAllocation.objects.create(**{**data, **over})

    r0 = running()  # nothing is frozen in this run: planning it again is a new use
    _refused(lambda: use(r0))
    ScenarioRun.objects.filter(pk=r0.pk).update(state="FAILED", error_code="SYN", finished_at=Now())
    _freeze(monkeypatch)
    r = running()
    _refused(lambda: use(r, start_at=a.start_at + hour, end_at=a.end_at + hour))
    _refused(lambda: use(r, end_at=a.end_at + dt.timedelta(minutes=1)))
    _refused(lambda: use(r, slot_no=2))
    _refused(lambda: use(r, opc_operation_id=other.opc_operation_id))
    _refused(
        lambda: use(
            r, serial_id=b.operation_instance.serial_id, order_line_id=b.operation_instance.order_line_id
        )
    )
    use(r)
    # the version of a run: the same rule (``r`` is ended here without its other rows)
    f5.finish(r)
    ScheduleVersion.objects.filter(pk=v1.pk).update(status="SUPERSEDED", superseded_at=Now())
    f5.approve_run(r, user())
    r.refresh_from_db()
    v = f5.schedule_version(r, user(), version_no=v1.version_no + 1)
    copy = OperationInstance.objects.create(
        schedule_version=v, order_line_id=one.order_line_id, serial_id=one.serial_id, line_id=one.line_id,
        opc_operation_id=one.opc_operation_id, quantity=one.quantity, uom_id=one.uom_id, frozen=True,
        time_standard_id=one.time_standard_id, start_at=one.start_at, end_at=one.end_at,
    )  # fmt: skip

    def commit(start: dt.datetime, end: dt.datetime, slot: int = 1) -> CommittedAllocation:
        return CommittedAllocation.objects.create(
            schedule_version=v, operation_instance=copy, resource_kind="MACHINE", resource_id=a.resource_id,
            slot_no=slot, line_id=a.line_id, start_at=start, end_at=end, machine_min=a.machine_min,
        )  # fmt: skip

    _refused(lambda: commit(a.start_at + hour, a.end_at + hour))
    _refused(lambda: commit(a.start_at, a.end_at, slot=2))
    commit(a.start_at, a.end_at)


def _with_seconds(w: World, monkeypatch: pytest.MonkeyPatch) -> ScheduleVersion:
    """TEST-ONLY: a version as it could be made before horizons had to be on a whole minute (REV-1957)."""
    with monkeypatch.context() as m:
        m.setattr(scenarios, "_horizon", lambda s, e: (s + HALF, e + HALF))
        v = _applied(w, _approved_commit_run(w))
    assert all(x[4].second == 30 and x[5].second == 30 for x in _uses(v))
    return v


@pytest.mark.parametrize("cause", ["retired", None])
def test_rev1959_a_version_with_seconds_is_planned_again(
    p: dict[str, Any], monkeypatch: pytest.MonkeyPatch, cause: str | None
) -> None:
    """Before: a horizon on a whole minute shifted the frozen work by half a minute; IntegrityError when the
    machine was retired meanwhile. One serial after the other, so uses of one person touch each other."""
    w = _two_op_world(p)
    v1 = _with_seconds(w, monkeypatch)
    _freeze(monkeypatch)
    if cause:
        _out_of_use(w, cause)
    for _ in range(2):
        v = _applied(w, _approved_commit_run(w))
        assert v.horizon_from.second == 0 and _uses(v) == _uses(v1)
        mine, old = (
            sorted(OperationInstance.objects.filter(schedule_version=x).values_list("start_at", "end_at"))
            for x in (v, v1)
        )
        assert mine == old


def test_rev1959_open_work_starts_after_frozen_work_with_seconds(
    p: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Half of the plan is frozen. The open half is planned on whole minutes and never before its
    predecessor ends; the database refuses a shared resource anyway."""
    w = _two_op_world(p)
    v1 = _with_seconds(w, monkeypatch)
    first = OperationInstance.objects.filter(schedule_version=v1, opc_operation__seq_label="10")
    last = max(first.values_list("start_at", flat=True))
    _freeze(monkeypatch, int((last - dt.datetime.now(dt.UTC)).total_seconds() // 60) + 1)
    v2 = _applied(w, _approved_commit_run(w))
    rows = OperationInstance.objects.filter(schedule_version=v2)
    frozen = {i.serial_id: i for i in rows.filter(opc_operation__seq_label="10")}
    opened = list(rows.filter(opc_operation__seq_label="20", frozen=False))
    assert opened and all(i.frozen and i.end_at.second == 30 for i in frozen.values())
    for i in opened:
        gap = i.start_at - frozen[i.serial_id].end_at
        assert i.start_at.second == 0 and gap > dt.timedelta(0)
