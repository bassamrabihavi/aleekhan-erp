"""PHASE_05 / 05.3 domain engine - use cases on the test database (no HTTP): programs / forecast
consumption (DEC-089 (a), QA 30), calendars (DEC-013 / DEC-034 (a)), the capacity read model (APPROVED
calendars only), scenarios and solver runs through the ``capacity_solve`` job (start idempotency, one active
run, cancel QUEUED / RUNNING / after the search, time limit, stale lease), zero person / machine overlap on
the written allocations (Gate a), WHAT_IF never committed (Gate d), resource transfer effect on both lines
(Gate c, DEC-091 (a)), unapproved inputs never FIRM (Gate e, DEC-085 (a)), apply -> schedule version with
the stale-input and frozen-window checks, schedule repair, unknown time standard -> warning / block, planning
estimates, FastTrack (DEC-014 (a): approval closed). Every mutation writes audit + a catalogued outbox event;
every catalogued PHASE_05 event is asserted by name here. Every value is SYNTHETIC."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.db.models.functions import Now

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.jobs.models import JobRun
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.planning import apply as apply_mod
from platform_core.planning import capacity, fasttrack, programs, runs, scenarios, snapshot, solver
from platform_core.planning.models import (
    Commitment,
    ConstraintViolation,
    OperationInstance,
    ProgramVersion,
    ResourceAllocation,
    ResourceTransfer,
    ScenarioRun,
    ScheduleVersion,
)
from platform_core.planning.refusals import R5, REASON_CODE
from platform_core.resources import calendars
from platform_core.resources.models import CalendarRevision
from platform_core.workforce.models import WorkforceMember

from . import phase05_world as w5
from .phase05_world import H0, OpSpec, World

pytestmark = pytest.mark.django_db
D = Decimal
DAY = 1440


# ---------------------------------------------------------------------------------------------- helpers
def refused(fn: Callable[[], Any], reason: str | None = None, *, code: str | None = None) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    expected = code or str(REASON_CODE[R5(str(reason))])
    assert str(exc.value.code) == expected, (exc.value.code, exc.value.errors)
    if reason is not None:
        assert reason in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


def emitted(event: str, **payload: Any) -> OutboxEvent:
    qs = OutboxEvent.objects.filter(event_type=event)
    for k, v in payload.items():
        qs = qs.filter(**{f"payload__{k}": v})
    ev = qs.order_by("-id").first()
    assert ev is not None, (event, payload)
    action = event.rsplit(".", 1)[0]
    assert AuditEvent.objects.filter(action__startswith=f"{action}.").exists(), action
    return ev


def _job(r: ScenarioRun) -> JobRun:
    assert r.job_run_id is not None
    return JobRun.objects.get(pk=r.job_run_id)


def _fresh(model: Any, obj: Any) -> Any:
    return model.objects.get(pk=obj.pk)


@pytest.fixture
def p() -> dict[str, Who]:
    ensure_migration_seeds()  # robust to an earlier transactional flush of a reused test database
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    return w5.people()


def _two_op_world(p: dict[str, Who], **kw: Any) -> World:
    """Two serials; op 10: skill K, 60 min; op 20: skill K + machine class MC, machine 30 min (after 10)."""
    specs = [
        OpSpec("10", skills=("K",)),
        OpSpec("20", kind="MACHINE", skills=("K",), machines=("MC",), machine_min="3", after=("10",)),
    ]
    w = w5.world(p, specs, machine_classes=("MC",), **kw)
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    w5.add_member(w, "B", "L1", skills=("K",))
    w5.add_machine(w, "M1", "L1", "MC")
    return w


def _scenario(w: World, kind: str = "WHAT_IF", who: str = "plm", days: int = 3) -> Any:
    sc = scenarios.create_scenario(
        w.p[who].caller,
        code=f"SYN-SC-{uuid.uuid4().hex[:8].upper()}",
        title_fa="سناریوی ساختگی",
        kind=kind,
        horizon_from=H0,
        horizon_to=H0 + dt.timedelta(days=days),
    )
    return scenarios.set_scenario_scope(
        w.p[who].caller, sc.pk, expected_version=sc.row_version, order_line_ids=w.order_line_ids
    )


def _run(w: World, sc: Any, who: str = "plm", **hooks: Any) -> ScenarioRun:
    r, created = runs.start_scenario_run(w.p[who].caller, sc.pk, idempotency_key=uuid.uuid4())
    assert created and r.state == "QUEUED" and r.job_run_id is not None
    return runs.execute_run(r.pk, hooks=runs.RunHooks(**hooks) if hooks else None)


def _assert_no_overlap(r: ScenarioRun) -> None:
    """Gate (a) on the written rows: no person / machine slot holds two overlapping allocations."""
    with connection.cursor() as cur:
        cur.execute(
            """SELECT count(*) FROM planning_resource_allocation a
                 JOIN planning_resource_allocation b
                   ON a.run_id = b.run_id AND a.resource_kind = b.resource_kind
                  AND a.resource_id = b.resource_id AND a.slot_no = b.slot_no AND a.id < b.id
                  AND a.start_at < b.end_at AND b.start_at < a.end_at
                WHERE a.run_id = %s""",
            [r.pk],
        )
        assert cur.fetchone() == (0,)


# ---------------------------------------------------------------------------------------------- Gate (a)
def test_gate_a_run_through_the_job_writes_allocations_without_any_overlap(p: dict[str, Who]) -> None:
    w = _two_op_world(p)
    sc = _scenario(w)
    key = uuid.uuid4()
    r, created = runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=key)
    again, created2 = runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=key)
    assert created and not created2 and again.pk == r.pk  # idempotent replay
    other = _scenario(w)
    refused(
        lambda: runs.start_scenario_run(p["plm"].caller, other.pk, idempotency_key=key),
        "IDEMPOTENCY_PAYLOAD_MISMATCH",
    )
    refused(
        lambda: runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4()),
        "RUN_ALREADY_ACTIVE",
    )
    refused(
        lambda: runs.start_scenario_run(
            p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4(), time_limit_seconds=0
        ),
        "TIME_LIMIT_OUT_OF_RANGE",
    )
    job = _job(r)
    assert job.job_type_id == "capacity_solve" or getattr(job.job_type, "job_type", "") == "capacity_solve"
    snap = r.input_snapshot
    assert snap["rule_set"]["status"] == "TECHNICAL_DEFAULT" and len(snap["serials"]) == 2
    assert r.input_hash == snapshot.snapshot_hash(snap)
    out = runs.execute_run(r.pk)
    assert (out.state, out.solver_status, out.stop_reason) == ("SUCCEEDED", "OPTIMAL", "COMPLETED")
    assert _job(r).state == "SUCCEEDED"
    allocs = list(ResourceAllocation.objects.filter(run=out))
    assert {a.resource_kind for a in allocs} == {"PERSON", "MACHINE"}
    assert len([a for a in allocs if a.resource_kind == "PERSON"]) == 4  # 2 serials x 2 ops x 1 person
    _assert_no_overlap(out)
    for a in allocs:  # inside the line's working window 08:00-12:00 local
        local_s, local_e = a.start_at.astimezone(w5.TEHRAN), a.end_at.astimezone(w5.TEHRAN)
        assert (
            dt.time(8) <= local_s.time()
            and local_e.time() <= dt.time(12)
            and local_s.date() == local_e.date()
        )
    assert out.firm_commit_eligible is False and "RULE_SET_NOT_APPROVED" in out.firm_commit_blockers
    summary = runs.run_summary(out)
    assert summary["allocations"] == len(allocs) and summary["rule_set_status"] == "TECHNICAL_DEFAULT"
    assert "RULE_SET_TECHNICAL_DEFAULT" in {v["code"] for v in summary["violations"]}
    emitted("planning.scenario_run.queued", id=str(r.pk))
    emitted("planning.scenario_run.started", id=str(r.pk))
    emitted("planning.scenario_run.calculated", id=str(r.pk))
    emitted("planning.capacity_scenario.created", id=str(sc.pk))
    emitted("planning.capacity_scenario.scope_changed", id=str(sc.pk))
    assert runs.execute_run(r.pk).state == "SUCCEEDED"  # a second worker pick is a no-op


def test_viewer_cannot_create_or_run_scenarios(p: dict[str, Who]) -> None:
    refused(
        lambda: scenarios.create_scenario(
            p["viewer"].caller,
            code="SYN-SC-VIEW",
            title_fa="سناریوی ساختگی",
            kind="WHAT_IF",
            horizon_from=H0,
            horizon_to=H0 + dt.timedelta(days=1),
        ),
        code="ACCESS_DENIED",
    )
    refused(
        lambda: scenarios.create_scenario(
            p["plm"].caller,
            code="SYN-SC-LONG",
            title_fa="سناریوی ساختگی",
            kind="WHAT_IF",
            horizon_from=H0,
            horizon_to=H0 + dt.timedelta(days=93),
        ),
        "HORIZON_TOO_LONG",
    )
    refused(
        lambda: scenarios.create_scenario(
            p["plm"].caller,
            code="SYN-SC-REP",
            title_fa="سناریوی ساختگی",
            kind="REPAIR",
            horizon_from=H0,
            horizon_to=H0 + dt.timedelta(days=1),
        ),
        "INVALID",
    )


# ---------------------------------------------------------------------------------------------- Gate (d)
def test_gate_d_what_if_is_never_approved_for_commit_nor_applied(p: dict[str, Who]) -> None:
    w = _two_op_world(p)
    sc = _scenario(w, "WHAT_IF")
    r = _run(w, sc)
    assert r.state == "SUCCEEDED" and r.firm_commit_eligible is False
    assert "SCENARIO_NOT_COMMITTABLE" in r.firm_commit_blockers
    refused(
        lambda: runs.decide_scenario_run(
            p["plm2"].caller, r.pk, approve=True, expected_version=r.row_version, acknowledge_warnings=True
        ),
        "SCENARIO_NOT_COMMITTABLE",
    )
    refused(
        lambda: apply_mod.apply_scenario_run(p["po"].caller, r.pk, expected_version=r.row_version),
        "SCENARIO_NOT_COMMITTABLE",
    )
    assert not ScheduleVersion.objects.filter(source_run=r).exists()
    r = runs.decide_scenario_run(
        p["plm2"].caller, r.pk, approve=False, expected_version=r.row_version, reason="synthetic reject"
    )
    assert r.approval_status == "REJECTED"
    emitted("planning.scenario_run.rejected", id=str(r.pk))
    sc = scenarios.archive_scenario(p["plm"].caller, sc.pk, expected_version=_fresh(type(sc), sc).row_version)
    assert sc.status == "ARCHIVED"
    emitted("planning.capacity_scenario.archived", id=str(sc.pk))
    refused(
        lambda: runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4()),
        "SCENARIO_NOT_DRAFT",
    )


# ------------------------------------------------------------------------------------------ apply / Gate (e)
def _approved_commit_run(w: World, kind: str = "COMMIT_CANDIDATE") -> ScenarioRun:
    sc = _scenario(w, kind)
    r = _run(w, sc)
    assert r.state == "SUCCEEDED", (r.state, r.error_code)
    return _approve(w, r)


def _approve(w: World, r: ScenarioRun) -> ScenarioRun:
    p = w.p
    refused(
        lambda: runs.decide_scenario_run(p["plm"].caller, r.pk, approve=True, expected_version=r.row_version),
        "APPROVER_IS_SCENARIO_CREATOR",
    )
    refused(
        lambda: runs.decide_scenario_run(
            p["plm2"].caller, r.pk, approve=True, expected_version=r.row_version
        ),
        "WARNINGS_NOT_ACKNOWLEDGED",  # RULE_SET_TECHNICAL_DEFAULT is always a warning in 05.3
    )
    out = runs.decide_scenario_run(
        p["plm2"].caller, r.pk, approve=True, expected_version=r.row_version, acknowledge_warnings=True
    )
    emitted("planning.scenario_run.approved", id=str(r.pk))
    return out


def test_gate_e_apply_commits_a_version_with_tentative_commitments_only(p: dict[str, Who]) -> None:
    w = _two_op_world(p)
    r = _approved_commit_run(w)
    assert r.firm_commit_eligible is False and r.firm_commit_blockers == ["RULE_SET_NOT_APPROVED"]
    refused(
        lambda: apply_mod.apply_scenario_run(p["viewer"].caller, r.pk, expected_version=r.row_version),
        code="ACCESS_DENIED",
    )
    v = apply_mod.apply_scenario_run(p["po"].caller, r.pk, expected_version=r.row_version)
    assert (v.status, v.sealed, v.source_run_id, v.approved_by_id) == ("COMMITTED", True, r.pk, p["plm2"].pk)
    again = apply_mod.apply_scenario_run(p["po"].caller, r.pk, expected_version=r.row_version)
    assert again.pk == v.pk  # replay: the same version, no second write
    assert ScheduleVersion.objects.filter(source_run=r).count() == 1
    cms = list(Commitment.objects.filter(schedule_version=v))
    assert len(cms) == 2 and {c.firmness for c in cms} == {"TENTATIVE"}  # Gate (e): never FIRM in 05.3
    assert {c.status for c in cms} == {"ON_TRACK"} and all(
        c.committed_date <= dt.date(2030, 3, 6) for c in cms
    )
    insts = OperationInstance.objects.filter(schedule_version=v)
    assert insts.count() == 4 and all(i.time_standard_id for i in insts)
    assert _fresh(ScenarioRun, r).applied_schedule_version_id == v.pk
    emitted("planning.schedule_version.committed", id=str(v.pk))
    emitted("planning.commitment.changed", schedule_version_id=str(v.pk), firmness="TENTATIVE")


def test_apply_refuses_a_run_whose_inputs_changed_or_that_is_not_approved(p: dict[str, Who]) -> None:
    w = _two_op_world(p)
    sc = _scenario(w, "COMMIT_CANDIDATE")
    r = _run(w, sc)
    refused(
        lambda: apply_mod.apply_scenario_run(p["po"].caller, r.pk, expected_version=r.row_version),
        "RUN_NOT_APPROVED",
    )
    r = _approve(w, r)
    WorkforceMember.objects.filter(pk=w.members["B"].pk).update(status="INACTIVE")  # input changed
    refused(
        lambda: apply_mod.apply_scenario_run(p["po"].caller, r.pk, expected_version=r.row_version),
        "INPUT_SNAPSHOT_STALE",
    )
    assert not ScheduleVersion.objects.filter(source_run=r).exists()


def test_rev0532_scoped_apply_never_drops_commitments_outside_its_scope(p: dict[str, Who]) -> None:
    """REV-0532: X and Y committed by a full-scope apply; a COMMIT_CANDIDATE scoped to X only would
    supersede Y's commitment and drop its operations -> APPLY_SCOPE_INCOMPLETE, Y untouched."""
    w = _two_op_world(p)
    r1 = _approved_commit_run(w)
    v1 = apply_mod.apply_scenario_run(p["po"].caller, r1.pk, expected_version=r1.row_version)
    x, y = w.order_line_ids
    before = {c.order_line_id: c.pk for c in Commitment.objects.exclude(status="SUPERSEDED")}
    assert set(before) == {x, y}
    sc = scenarios.create_scenario(
        p["plm"].caller,
        code=f"SYN-SC-{uuid.uuid4().hex[:8].upper()}",
        title_fa="سناریوی ساختگی",
        kind="COMMIT_CANDIDATE",
        horizon_from=H0,
        horizon_to=H0 + dt.timedelta(days=3),
    )
    sc = scenarios.set_scenario_scope(
        p["plm"].caller, sc.pk, expected_version=sc.row_version, order_line_ids=[x]
    )
    r2 = _run(w, sc)
    assert r2.state == "SUCCEEDED", (r2.state, r2.error_code)
    r2 = _approve(w, r2)
    refused(
        lambda: apply_mod.apply_scenario_run(p["po"].caller, r2.pk, expected_version=r2.row_version),
        "APPLY_SCOPE_INCOMPLETE",
    )
    assert not ScheduleVersion.objects.filter(source_run=r2).exists()
    assert _fresh(ScheduleVersion, v1).status == "COMMITTED"
    after = {c.order_line_id: c.pk for c in Commitment.objects.exclude(status="SUPERSEDED")}
    assert after == before  # Y's (and X's) commitment untouched
    assert OperationInstance.objects.filter(schedule_version=v1, order_line_id=y).exists()
    assert apply_mod.uncovered_commitments(set(), set(), {"Y"}, {"Y"}) == []  # unscoped: nothing by scope
    assert apply_mod.uncovered_commitments({"X"}, {"X"}, {"X", "Y"}, {"X", "Y"}) == ["Y"]
    assert apply_mod.uncovered_commitments({"X"}, {"X"}, {"X", "Y"}, {"X"}) == []  # Y no longer demand
    assert apply_mod.uncovered_commitments({"X"}, {"X", "Y"}, {"X", "Y"}, {"X", "Y"}) == []  # Y frozen


def test_repair_carries_frozen_operations_and_supersedes_the_version(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    w = _two_op_world(p)
    r1 = _approved_commit_run(w)
    v1 = apply_mod.apply_scenario_run(p["po"].caller, r1.pk, expected_version=r1.row_version)
    # SYN freeze window covering the whole synthetic horizon (the real value is DEC-088, not approved)
    monkeypatch.setitem(snapshot.TECHNICAL_DEFAULT_RULE_SET, "freeze_minutes", 10 * 365 * DAY)
    rep = scenarios.start_schedule_repair(
        p["po"].caller,
        schedule_version_id=v1.pk,
        expected_version=v1.row_version,
        trigger_kind="MANUAL",
        code=f"SYN-REP-{uuid.uuid4().hex[:6].upper()}",
        title_fa="ترمیم ساختگی",
    )
    assert (rep.kind, rep.base_schedule_version_id) == ("REPAIR", v1.pk)
    emitted("planning.capacity_scenario.repair_started", id=str(rep.pk))
    r2 = runs.execute_run(runs.start_scenario_run(p["po"].caller, rep.pk, idempotency_key=uuid.uuid4())[0].pk)
    snap = r2.input_snapshot
    assert len(snap["frozen"]) == 4 and all(o["fixed"] is not None for o in snap["operations"])
    r2 = _approve_as(w, r2, "plm")
    plan = apply_mod._plan_from_run(r2, snap)
    assert not apply_mod._frozen_moved(snap, plan)
    moved = {k: dict(v) for k, v in plan.items()}
    first = sorted(moved)[0]
    moved[first]["start"] += 1
    assert apply_mod._frozen_moved(snap, moved)  # FROZEN_OPERATION_MOVED is refused at apply
    v2 = apply_mod.apply_scenario_run(p["po"].caller, r2.pk, expected_version=r2.row_version)
    assert _fresh(ScheduleVersion, v1).status == "SUPERSEDED" and v2.status == "COMMITTED"
    old = {
        (i.serial_id, i.opc_operation_id): (i.start_at, i.end_at, i.line_id)
        for i in OperationInstance.objects.filter(schedule_version=v1)
    }
    new = {
        (i.serial_id, i.opc_operation_id): (i.start_at, i.end_at, i.line_id)
        for i in OperationInstance.objects.filter(schedule_version=v2)
    }
    assert old == new and all(i.frozen for i in OperationInstance.objects.filter(schedule_version=v2))
    assert Commitment.objects.filter(schedule_version=v1, status="SUPERSEDED").count() == 2
    assert Commitment.objects.filter(schedule_version=v2, version_no=2).count() == 2
    emitted("planning.schedule_version.superseded", id=str(v1.pk))
    refused(
        lambda: scenarios.start_schedule_repair(
            p["po"].caller,
            schedule_version_id=v1.pk,
            expected_version=_fresh(ScheduleVersion, v1).row_version,
            trigger_kind="MANUAL",
            code=f"SYN-REP-{uuid.uuid4().hex[:6].upper()}",
            title_fa="ترمیم ساختگی",
        ),
        "NO_COMMITTED_SCHEDULE",
    )


def _approve_as(w: World, r: ScenarioRun, who: str) -> ScenarioRun:
    return runs.decide_scenario_run(
        w.p[who].caller, r.pk, approve=True, expected_version=r.row_version, acknowledge_warnings=True
    )


# ---------------------------------------------------------------------------------------------- Gate (c)
def test_gate_c_resource_transfer_effect_on_both_lines(p: dict[str, Who]) -> None:
    """Member A works on L1 (donor). A transfer of A to L2 for the first synthetic day moves A's 240
    available minutes of that day: donor -240, receiver +240, net 0 (INV-05-09); the run records the
    effect on both lines; approval needs the computed effect and a decider other than the proposer."""
    specs = [OpSpec("10", skills=("K",))]
    w = w5.world(p, specs, n=1)
    w5.add_line(w, "L1")
    w5.add_line(w, "L2")
    w5.add_member(w, "A", "L1", skills=("K",))
    w5.add_member(w, "C", "L2")  # no skill K: L2 alone cannot do op 10
    sc = _scenario(w)
    day1 = (H0, H0 + dt.timedelta(days=1))
    refused(
        lambda: scenarios.propose_resource_transfer(
            p["plm"].caller,
            sc.pk,
            from_line_id=w.lines["L1"].pk,
            to_line_id=w.lines["L2"].pk,
            start_at=day1[0],
            end_at=day1[1],
            reason="synthetic transfer",
        ),
        "TRANSFER_EMPTY",
    )
    refused(
        lambda: scenarios.propose_resource_transfer(
            p["plm"].caller,
            sc.pk,
            from_line_id=w.lines["L1"].pk,
            to_line_id=w.lines["L2"].pk,
            start_at=day1[0],
            end_at=day1[1],
            reason="synthetic transfer",
            member_ids=[w.members["C"].pk],
        ),
        "TRANSFER_MEMBER_NOT_ON_DONOR_LINE",
    )
    other_cls = f5.resource_class("MACHINE_CLASS")
    w.classes["MX"] = other_cls
    w5.add_machine(w, "MX", "L2", "MX")
    refused(
        lambda: scenarios.propose_resource_transfer(
            p["plm"].caller,
            sc.pk,
            from_line_id=w.lines["L1"].pk,
            to_line_id=w.lines["L2"].pk,
            start_at=day1[0],
            end_at=day1[1],
            reason="synthetic transfer",
            machine_ids=[w.machines["MX"].pk],
        ),
        "TRANSFER_MACHINE_NOT_ON_DONOR_LINE",
    )
    refused(
        lambda: scenarios.propose_resource_transfer(
            p["plm"].caller,
            sc.pk,
            from_line_id=w.lines["L1"].pk,
            to_line_id=w.lines["L2"].pk,
            start_at=day1[0],
            end_at=day1[1] + dt.timedelta(days=5),
            reason="synthetic transfer",
            member_ids=[w.members["A"].pk],
        ),
        "OUTSIDE_HORIZON",
    )
    t = scenarios.propose_resource_transfer(
        p["plm"].caller,
        sc.pk,
        from_line_id=w.lines["L1"].pk,
        to_line_id=w.lines["L2"].pk,
        start_at=day1[0],
        end_at=day1[1],
        reason="synthetic transfer",
        member_ids=[w.members["A"].pk],
    )
    emitted("planning.resource_transfer.proposed", id=str(t.pk))
    refused(
        lambda: scenarios.decide_resource_transfer(
            p["plm2"].caller, t.pk, approve=True, expected_version=t.row_version
        ),
        "TRANSFER_EFFECT_NOT_COMPUTED",
    )
    r = _run(w, _fresh(type(sc), sc))
    assert r.state == "SUCCEEDED" and r.solver_status == "OPTIMAL"
    t = _fresh(ResourceTransfer, t)
    assert t.computed_by_run_id == r.pk
    assert t.donor_effect["capacity_person_minutes"] == -240 and t.donor_effect["line_id"] == str(
        w.lines["L1"].pk
    )
    assert t.receiver_effect["capacity_person_minutes"] == 240 and t.receiver_effect["line_id"] == str(
        w.lines["L2"].pk
    )
    assert t.net_effect["capacity_person_minutes"] == 0
    # A works on L2 during the transfer day and on L1 afterwards: the plan uses A where A is
    a = ResourceAllocation.objects.get(run=r, resource_id=w.members["A"].pk)
    on_day1 = a.start_at < day1[1]
    assert str(a.line_id) == str(w.lines["L2" if on_day1 else "L1"].pk)
    assert on_day1 and t.receiver_effect["planned_person_minutes"] == 60  # earliest slot is on the receiver
    assert t.donor_effect["planned_person_minutes"] == 0
    emitted("planning.resource_transfer.effects_computed", id=str(t.pk))
    refused(
        lambda: scenarios.decide_resource_transfer(
            p["plm"].caller, t.pk, approve=True, expected_version=t.row_version
        ),
        "DECIDER_IS_PROPOSER",
    )
    t = scenarios.decide_resource_transfer(
        p["plm2"].caller, t.pk, approve=True, expected_version=t.row_version
    )
    assert t.status == "APPROVED"
    emitted("planning.resource_transfer.approved", id=str(t.pk))
    t2 = scenarios.propose_resource_transfer(
        p["plm"].caller,
        sc.pk,
        from_line_id=w.lines["L1"].pk,
        to_line_id=w.lines["L2"].pk,
        start_at=day1[1],
        end_at=day1[1] + dt.timedelta(hours=12),
        reason="synthetic transfer 2",
        member_ids=[w.members["A"].pk],
    )
    t2 = scenarios.remove_resource_transfer(
        p["plm"].caller, t2.pk, expected_version=t2.row_version, reason="synthetic"
    )
    assert t2.status == "REMOVED"
    emitted("planning.resource_transfer.removed", id=str(t2.pk))
    t3 = scenarios.propose_resource_transfer(
        p["plm"].caller,
        sc.pk,
        from_line_id=w.lines["L1"].pk,
        to_line_id=w.lines["L2"].pk,
        start_at=day1[1],
        end_at=day1[1] + dt.timedelta(hours=12),
        reason="synthetic transfer 3",
        member_ids=[w.members["A"].pk],
    )
    t3 = scenarios.decide_resource_transfer(
        p["plm2"].caller, t3.pk, approve=False, expected_version=t3.row_version, reason="synthetic reject"
    )
    emitted("planning.resource_transfer.rejected", id=str(t3.pk))


# ---------------------------------------------------------------------------------------------- Gate (b)
def test_gate_b_cancel_queued_running_and_after_the_search_keeps_nothing(p: dict[str, Who]) -> None:
    w = _two_op_world(p)
    sc = _scenario(w)
    r, _ = runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    r = runs.cancel_scenario_run(
        p["plm"].caller, r.pk, reason="synthetic cancel", expected_version=r.row_version
    )
    assert (r.state, r.stop_reason) == ("CANCELLED", "CANCELLED")
    assert _job(r).state == "CANCELLED"
    assert runs.execute_run(r.pk).state == "CANCELLED"  # the worker never starts it
    emitted("planning.scenario_run.cancelled", id=str(r.pk))
    refused(lambda: runs.cancel_scenario_run(p["plm"].caller, r.pk, reason="again"), "STATE_NOT_ALLOWED")

    def cancel_now(run_id: uuid.UUID) -> None:
        runs.cancel_scenario_run(p["plm"].caller, run_id, reason="synthetic cancel while running")

    r2, _ = runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    out = runs.execute_run(r2.pk, hooks=runs.RunHooks(before_solve=cancel_now))
    assert (out.state, out.stop_reason) == ("CANCELLED", "CANCELLED")
    assert not ResourceAllocation.objects.filter(run=out).exists()
    assert _job(out).state == "CANCELLED"
    emitted("planning.scenario_run.cancel_requested", id=str(r2.pk))
    r3, _ = runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    out3 = runs.execute_run(r3.pk, hooks=runs.RunHooks(after_solve=cancel_now))
    assert out3.state == "CANCELLED" and not ResourceAllocation.objects.filter(run=out3).exists()
    assert not ConstraintViolation.objects.filter(run=out3).exists()
    # REV-0533: a cancel between the job start and QUEUED -> RUNNING never leaves the job RUNNING
    r4, _ = runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    out4 = runs.execute_run(r4.pk, hooks=runs.RunHooks(after_job_start=cancel_now))
    assert (out4.state, out4.stop_reason, out4.started_at) == ("CANCELLED", "CANCELLED", None)
    assert _job(out4).state == "CANCELLED" and _job(out4).finished_at is not None


def test_gate_b_time_limit_never_reports_optimal_and_a_stale_lease_fails_the_run(p: dict[str, Who]) -> None:
    w = _two_op_world(p)
    sc = _scenario(w, "COMMIT_CANDIDATE")
    params = solver.SolveParams(time_limit_s=10, deterministic_limit=0.0)
    out = _run(w, sc, params=params)
    assert out.state == "SUCCEEDED" and out.stop_reason == "TIME_LIMIT" and out.solver_status != "OPTIMAL"
    if out.solver_status != "FEASIBLE":  # no plan within the limit: nothing written, never approvable
        assert not ResourceAllocation.objects.filter(run=out).exists()
        assert "RUN_HAS_NO_PLAN" in out.firm_commit_blockers
        refused(
            lambda: runs.decide_scenario_run(
                p["plm2"].caller,
                out.pk,
                approve=True,
                expected_version=out.row_version,
                acknowledge_warnings=True,
            ),
            "RUN_HAS_NO_PLAN",
        )
    r, _ = runs.start_scenario_run(p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    ScenarioRun.objects.filter(pk=r.pk).update(state="RUNNING", started_at=Now() - dt.timedelta(hours=2))
    stats = runs.run_queued()
    assert stats["stale_failed"] >= 1
    r = _fresh(ScenarioRun, r)
    assert (r.state, r.error_code) == ("FAILED", "RUN_STALE")
    emitted("planning.scenario_run.failed", id=str(r.pk))


# ------------------------------------------------------------------------------------------ time standards
def test_unknown_time_standard_blocks_commit_candidates_and_warns_in_what_if(p: dict[str, Who]) -> None:
    specs = [OpSpec("10", skills=("K",)), OpSpec("20", skills=("K",), after=("10",), publish=False)]
    w = w5.world(p, specs, n=1)
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    op20 = str(w.ops["20"].pk)
    cc = _run(w, _scenario(w, "COMMIT_CANDIDATE"))
    vio = {(v.code, v.severity, v.ref_id) for v in ConstraintViolation.objects.filter(run=cc)}
    assert ("NO_APPROVED_STANDARD", "HARD", op20) in vio
    assert cc.input_snapshot["serials"] == [] and not ResourceAllocation.objects.filter(run=cc).exists()
    wi = _run(w, _scenario(w, "WHAT_IF"))
    assert ("NO_APPROVED_STANDARD", "WARNING", op20) in {
        (v.code, v.severity, v.ref_id) for v in ConstraintViolation.objects.filter(run=wi)
    }
    # WHAT_IF_UNVERIFIED with an approved planning estimate: scheduled, labelled, never committable
    un = _scenario(w, "WHAT_IF_UNVERIFIED")
    refused(
        lambda: scenarios.create_planning_estimate(
            p["plm"].caller,
            _scenario(w, "WHAT_IF").pk,
            opc_operation_id=w.ops["20"].pk,
            style_revision_id=w.style_rev.pk,
            confidence="LOW",
            basis_text="synthetic guess",
            durations={"person_min_per_unit": "3"},
        ),
        "ESTIMATE_SCENARIO_NOT_UNVERIFIED",
    )
    est = scenarios.create_planning_estimate(
        p["plm"].caller,
        un.pk,
        opc_operation_id=w.ops["20"].pk,
        style_revision_id=w.style_rev.pk,
        confidence="LOW",
        basis_text="synthetic guess",
        durations={"person_min_per_unit": "3"},
    )
    emitted("planning.estimate.proposed", id=str(est.pk))
    refused(
        lambda: scenarios.decide_planning_estimate(
            p["plm"].caller, est.pk, approve=True, expected_version=est.row_version
        ),
        "DECIDER_IS_PROPOSER",
    )
    est = scenarios.decide_planning_estimate(
        p["plm2"].caller, est.pk, approve=True, expected_version=est.row_version
    )
    emitted("planning.estimate.approved", id=str(est.pk))
    ur = _run(w, _fresh(type(un), un))
    assert len(ur.input_snapshot["serials"]) == 1
    assert {o["time_source"] for o in ur.input_snapshot["operations"]} == {
        "PUBLISHED_STANDARD",
        "PLANNING_ESTIMATE",
    }
    assert "PLANNING_ESTIMATE_USED" in ur.firm_commit_blockers
    assert ResourceAllocation.objects.filter(run=ur, time_source="PLANNING_ESTIMATE").count() == 1
    e2 = scenarios.create_planning_estimate(
        p["plm"].caller,
        un.pk,
        opc_operation_id=w.ops["10"].pk,
        style_revision_id=w.style_rev.pk,
        confidence="LOW",
        basis_text="synthetic guess",
        durations={"person_min_per_unit": "3"},
    )
    scenarios.decide_planning_estimate(
        p["plm2"].caller, e2.pk, approve=False, expected_version=e2.row_version, reason="synthetic reject"
    )
    emitted("planning.estimate.rejected", id=str(e2.pk))


def test_tool_and_rack_requirements_are_not_modelled_and_labelled(p: dict[str, Who]) -> None:
    """INV-05-19: a TOOL_KIND requirement is never invented as capacity: warning + TOOL_PROMISE label; the
    operation is planned on persons only and no TOOL allocation is written."""
    specs = [OpSpec("10", skills=("K",), machines=("TK",))]
    w = w5.world(p, specs, n=1, tool_classes=("TK",))
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    r = _run(w, _scenario(w))
    assert r.state == "SUCCEEDED"
    vio = {(v.code, v.severity) for v in ConstraintViolation.objects.filter(run=r)}
    assert ("TOOL_CAPACITY_NOT_MODELLED", "WARNING") in vio
    assert "TOOL_PROMISE" in r.input_snapshot["serials"][0]["unverified"]
    assert {a.resource_kind for a in ResourceAllocation.objects.filter(run=r)} == {"PERSON"}


# ---------------------------------------------------------------------------------------------- programs
def _program(p: dict[str, Who]) -> Any:
    import secrets

    return programs.create_program(
        p["po"].caller,
        kind="SEASON",
        code=f"PG-1409-{secrets.randbelow(9999) + 1}",
        title_fa="برنامه ساختگی",
        period_start=dt.date(2030, 3, 1),
        period_end=dt.date(2030, 5, 31),
    )


def test_program_versions_lifecycle_and_qa30_forecast_consumption(p: dict[str, Who]) -> None:
    po, plm = p["po"], p["plm"]
    style, _sr, lines = w5.released_demand(p, n=2, due=dt.date(2030, 3, 15))
    product = style.product
    prog = _program(p)
    emitted("planning.program.created", id=str(prog.pk))
    refused(
        lambda: programs.create_program(
            po.caller,
            kind="MONTH",
            code="PG-1409-X",
            title_fa="ساختگی",
            period_start=dt.date(2030, 3, 1),
            period_end=dt.date(2030, 3, 31),
        ),
        "INVALID",
    )
    v = programs.create_program_version(po.caller, prog.pk)
    emitted("planning.program_version.created", id=str(v.pk))
    refused(
        lambda: programs.create_program_version(po.caller, prog.pk, change_reason="again"),
        "OPEN_VERSION_EXISTS",
    )
    refused(
        lambda: programs.submit_program_version(po.caller, v.pk, expected_version=v.row_version),
        "PROGRAM_VERSION_EMPTY",
    )
    refused(
        lambda: programs.add_forecast_line(
            po.caller,
            v.pk,
            expected_version=v.row_version,
            product_id=product.pk,
            quantity="10000",
            period_start=dt.date(2030, 6, 1),
            period_end=dt.date(2030, 6, 30),
        ),
        "PERIOD_OUTSIDE_PROGRAM",
    )
    refused(
        lambda: programs.add_forecast_line(
            po.caller,
            v.pk,
            expected_version=v.row_version,
            product_id=product.pk,
            quantity=10000.0,
            period_start=dt.date(2030, 3, 1),
            period_end=dt.date(2030, 3, 31),
        ),
        "QUANTITY_FORMAT",  # a float is never a quantity
    )
    ln = programs.add_forecast_line(
        po.caller,
        v.pk,
        expected_version=v.row_version,
        product_id=product.pk,
        quantity="10000",
        period_start=dt.date(2030, 3, 1),
        period_end=dt.date(2030, 3, 31),
    )
    assert ln.uom_id == product.product_type.uom_id  # DEC-058: never chosen by the caller
    v = _fresh(ProgramVersion, v)
    ln = programs.update_forecast_line(po.caller, ln.pk, expected_version=v.row_version, quantity="9000")
    v = _fresh(ProgramVersion, v)
    extra = programs.add_forecast_line(
        po.caller,
        v.pk,
        expected_version=v.row_version,
        product_id=product.pk,
        quantity="5",
        period_start=dt.date(2030, 4, 1),
        period_end=dt.date(2030, 4, 30),
    )
    v = programs.remove_forecast_line(
        po.caller, extra.pk, expected_version=_fresh(ProgramVersion, v).row_version
    )
    v = programs.update_forecast_line(
        po.caller, ln.pk, expected_version=v.row_version, quantity="10000"
    ).program_version
    emitted("planning.program_version.forecast_changed", id=str(v.pk), change="LINE_REMOVED")
    v = _fresh(ProgramVersion, v)
    refused(lambda: programs.preview_consumption(po.caller, v.pk), "STATE_NOT_ALLOWED")
    v = programs.submit_program_version(po.caller, v.pk, expected_version=v.row_version)
    emitted("planning.program_version.submitted", id=str(v.pk))
    refused(
        lambda: programs.decide_program_version(
            po.caller, v.pk, approve=True, expected_version=v.row_version
        ),
        code="ACCESS_DENIED",
    )
    v = programs.decide_program_version(plm.caller, v.pk, approve=True, expected_version=v.row_version)
    assert v.status == "APPROVED"
    emitted("planning.program_version.approved", id=str(v.pk))
    pv = programs.preview_consumption(po.caller, v.pk)
    assert [r["consumed_qty"] for r in pv["rows"]] == ["10", "10"]  # two order lines of 10 pieces
    refused(
        lambda: programs.apply_consumption(po.caller, v.pk, preview_hash="0" * 64),
        "CONSUMPTION_PREVIEW_STALE",
    )
    out = programs.apply_consumption(po.caller, v.pk, preview_hash=pv["preview_hash"])
    assert out["rows"] == pv["rows"]
    emitted("planning.program_version.consumption_applied", id=str(v.pk), consumed_lines=2)
    assert programs.preview_consumption(po.caller, v.pk)["rows"] == []  # consumed once per version
    buckets = programs.demand_buckets(po.caller, v.pk)
    # INV-05-01 / QA 30 shape: firm 20 + remaining forecast 9980 = 10000 (never 10020)
    assert (buckets[0]["firm"], buckets[0]["remaining_forecast"], buckets[0]["total_demand"]) == (
        "20",
        "9980",
        "10000",
    )
    v2 = programs.create_program_version(
        po.caller, prog.pk, based_on_version_id=v.pk, change_reason="synthetic v2"
    )
    v2 = programs.submit_program_version(po.caller, v2.pk, expected_version=v2.row_version)
    v2 = programs.decide_program_version(plm.caller, v2.pk, approve=True, expected_version=v2.row_version)
    assert _fresh(ProgramVersion, v).status == "SUPERSEDED"
    emitted("planning.program_version.superseded", id=str(v.pk))
    v3 = programs.create_program_version(
        p["plm"].caller, prog.pk, based_on_version_id=v2.pk, change_reason="synthetic v3"
    )
    v3 = programs.submit_program_version(p["plm"].caller, v3.pk, expected_version=v3.row_version)
    refused(
        lambda: programs.decide_program_version(
            plm.caller, v3.pk, approve=True, expected_version=v3.row_version
        ),
        "APPROVER_IS_MAKER",
    )
    v3 = programs.decide_program_version(
        p["owner"].caller, v3.pk, approve=False, expected_version=v3.row_version, reason="synthetic reject"
    )
    emitted("planning.program_version.rejected", id=str(v3.pk))
    assert len(lines) == 2


def test_rev0531_overlapping_forecast_lines_are_refused_and_the_excess_counts_once(p: dict[str, Who]) -> None:
    """REV-0531 (PLAN-01): a line overlapping another line of the version (same product / period, a NULL
    style overlaps every style) is refused on add / change / submit; with one line per scope an order line
    matches one line and the excess over it counts once, as firm (total = max(firm, forecast))."""
    po, plm = p["po"], p["plm"]
    style, _sr, lines = w5.released_demand(p, n=2, due=dt.date(2030, 3, 15))  # two order lines of 10
    product = style.product
    prog = _program(p)
    v = programs.create_program_version(po.caller, prog.pk)
    any_style = programs.add_forecast_line(
        po.caller,
        v.pk,
        expected_version=v.row_version,
        product_id=product.pk,
        quantity="15",
        period_start=dt.date(2030, 3, 1),
        period_end=dt.date(2030, 3, 31),
    )
    v = _fresh(ProgramVersion, v)
    refused(  # reviewer repro: style-specific line inside the period of an any-style line
        lambda: programs.add_forecast_line(
            po.caller,
            v.pk,
            expected_version=v.row_version,
            product_id=product.pk,
            style_id=style.pk,
            quantity="1000",
            period_start=dt.date(2030, 3, 10),
            period_end=dt.date(2030, 3, 20),
        ),
        "FORECAST_LINE_OVERLAP",
    )
    april = programs.add_forecast_line(
        po.caller,
        v.pk,
        expected_version=v.row_version,
        product_id=product.pk,
        style_id=style.pk,
        quantity="5",
        period_start=dt.date(2030, 4, 1),
        period_end=dt.date(2030, 4, 30),
    )
    v = _fresh(ProgramVersion, v)
    refused(  # moving the April line into March would overlap too
        lambda: programs.update_forecast_line(
            po.caller,
            april.pk,
            expected_version=v.row_version,
            quantity="5",
            period_start=dt.date(2030, 3, 31),
        ),
        "FORECAST_LINE_OVERLAP",
    )
    from platform_core.planning.models import ForecastLine

    legacy = ForecastLine.objects.create(  # a line written before REV-0531 (e.g. copied from an old version)
        program_version=v,
        product_id=product.pk,
        style_id=style.pk,
        quantity=D(1),
        uom_id=any_style.uom_id,
        period_start=dt.date(2030, 3, 2),
        period_end=dt.date(2030, 3, 3),
        created_by_id=po.pk,
        updated_by_id=po.pk,
    )
    refused(
        lambda: programs.submit_program_version(po.caller, v.pk, expected_version=v.row_version),
        "FORECAST_LINE_OVERLAP",
    )
    v = programs.remove_forecast_line(po.caller, legacy.pk, expected_version=v.row_version)
    v = programs.submit_program_version(po.caller, v.pk, expected_version=v.row_version)
    v = programs.decide_program_version(plm.caller, v.pk, approve=True, expected_version=v.row_version)
    pv = programs.preview_consumption(po.caller, v.pk)
    assert [(r["forecast_line_id"], r["consumed_qty"]) for r in pv["rows"]] == [
        (str(any_style.pk), "10"),
        (str(any_style.pk), "5"),  # the second order line takes the last 5; its other 5 are firm only
    ]
    programs.apply_consumption(po.caller, v.pk, preview_hash=pv["preview_hash"])
    buckets = {b["forecast_line_id"]: b for b in programs.demand_buckets(po.caller, v.pk)}
    march = buckets[str(any_style.pk)]
    assert (march["forecast"], march["consumed"], march["firm"], march["remaining_forecast"]) == (
        "15",
        "15",
        "20",
        "0",
    )
    assert march["total_demand"] == "20"  # max(firm 20, forecast 15): the excess 5 counted once
    assert buckets[str(april.pk)]["total_demand"] == "5"
    total = sum((D(b["total_demand"]) for b in buckets.values()), D(0))
    assert total == D(25)  # 20 firm + 5 April forecast; never 20 + 15 + 5
    assert len(lines) == 2


def test_rev0536_firm_counts_every_matching_order_even_after_the_line_is_exhausted(p: dict[str, Who]) -> None:
    """REV-0536: forecast 10, three firm orders of 10 -> the first consumes the whole line, the others get no
    ledger row; ``firm`` is still 30 (3 orders), never only the orders with a ledger row."""
    po, plm = p["po"], p["plm"]
    style, _sr, _lines = w5.released_demand(p, n=3, due=dt.date(2030, 3, 15))
    prog = _program(p)
    v = programs.create_program_version(po.caller, prog.pk)
    fl = programs.add_forecast_line(
        po.caller,
        v.pk,
        expected_version=v.row_version,
        product_id=style.product.pk,
        quantity="10",
        period_start=dt.date(2030, 3, 1),
        period_end=dt.date(2030, 3, 31),
    )
    v = _fresh(ProgramVersion, v)
    v = programs.submit_program_version(po.caller, v.pk, expected_version=v.row_version)
    v = programs.decide_program_version(plm.caller, v.pk, approve=True, expected_version=v.row_version)
    (before,) = programs.demand_buckets(po.caller, v.pk)
    assert (before["firm"], before["firm_orders"], before["consumption_pending"]) == ("30", 3, True)
    pv = programs.preview_consumption(po.caller, v.pk)
    assert [r["consumed_qty"] for r in pv["rows"]] == ["10"]  # only the first order has a ledger row
    programs.apply_consumption(po.caller, v.pk, preview_hash=pv["preview_hash"])
    (b,) = programs.demand_buckets(po.caller, v.pk)
    assert b["forecast_line_id"] == str(fl.pk)
    assert (b["forecast"], b["consumed"], b["firm"], b["firm_orders"]) == ("10", "10", "30", 3)
    assert (b["remaining_forecast"], b["total_demand"], b["consumption_pending"]) == ("0", "30", False)


def test_rev0539_a_consumed_order_that_no_longer_matches_is_flagged_stale_and_not_subtracted(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-0539: forecast 25, two firm orders of 10 consumed (ledger 20). One order then leaves the firm
    demand (cancelled / moved out of the period): its ledger row stays (append-only, reversal undecided -
    DEC-089) but is stale - remaining = 25 - 10 = 15, total = 10 + 15 = 25 and the bucket says so; never
    the silent under-statement remaining 5 / total 15."""
    po, plm = p["po"], p["plm"]
    style, _sr, _lines = w5.released_demand(p, n=2, due=dt.date(2030, 3, 15))
    prog = _program(p)
    v = programs.create_program_version(po.caller, prog.pk)
    programs.add_forecast_line(
        po.caller,
        v.pk,
        expected_version=v.row_version,
        product_id=style.product.pk,
        quantity="25",
        period_start=dt.date(2030, 3, 1),
        period_end=dt.date(2030, 3, 31),
    )
    v = _fresh(ProgramVersion, v)
    v = programs.submit_program_version(po.caller, v.pk, expected_version=v.row_version)
    v = programs.decide_program_version(plm.caller, v.pk, approve=True, expected_version=v.row_version)
    pv = programs.preview_consumption(po.caller, v.pk)
    assert [r["consumed_qty"] for r in pv["rows"]] == ["10", "10"]
    programs.apply_consumption(po.caller, v.pk, preview_hash=pv["preview_hash"])
    (b,) = programs.demand_buckets(po.caller, v.pk)
    assert (b["consumed"], b["firm"], b["remaining_forecast"], b["total_demand"]) == ("20", "20", "5", "25")
    assert (b["consumed_stale"], b["consumption_stale"]) == ("0", False)
    real = programs._demand
    gone = str(pv["rows"][0]["order_line_id"])

    def without_one() -> list[dict[str, Any]]:
        return [o for o in real() if str(o["order_line_id"]) != gone]

    monkeypatch.setattr(programs, "_demand", without_one)
    (b,) = programs.demand_buckets(po.caller, v.pk)
    assert (b["consumed"], b["firm"], b["firm_orders"]) == ("20", "10", 1)  # the ledger is never rewritten
    assert (b["consumed_stale"], b["consumption_stale"]) == ("10", True)
    assert (b["remaining_forecast"], b["total_demand"]) == ("15", "25")  # not 5 / 15


# ---------------------------------------------------------------------------------------------- calendars
def test_calendar_revision_content_lifecycle_and_supersede(p: dict[str, Who]) -> None:
    pm, pm2 = p["pm"], p["pm2"]
    cal = calendars.create_calendar(
        pm.caller, code=f"SYN-CAL-{uuid.uuid4().hex[:6].upper()}", title_fa="تقویم ساختگی", scope_kind="LINE"
    )
    emitted("resource.calendar.created", id=str(cal.pk))
    rev = calendars.create_calendar_revision(
        pm.caller, cal.pk, valid_from=dt.date(2030, 3, 1), rotation_cycle_days=2
    )
    emitted("resource.calendar_revision.created", id=str(rev.pk))
    refused(
        lambda: calendars.create_calendar_revision(
            pm.caller, cal.pk, valid_from=dt.date(2030, 4, 1), change_reason="x2x"
        ),
        "OPEN_VERSION_EXISTS",
    )
    refused(
        lambda: calendars.submit_calendar_revision(pm.caller, rev.pk, expected_version=rev.row_version),
        "CALENDAR_REVISION_EMPTY",
    )

    def ver() -> int:
        return int(_fresh(CalendarRevision, rev).row_version)

    day = calendars.add_shift(
        pm.caller,
        rev.pk,
        expected_version=ver(),
        shift_code="D",
        title_fa="روز ساختگی",
        start_local=dt.time(8),
        end_local=dt.time(12),
    )
    night = calendars.add_shift(
        pm.caller,
        rev.pk,
        expected_version=ver(),
        shift_code="N",
        title_fa="شب ساختگی",
        start_local=dt.time(22),
        end_local=dt.time(6),
    )
    assert night.crosses_midnight and not day.crosses_midnight
    early = calendars.add_shift(
        pm.caller,
        rev.pk,
        expected_version=ver(),
        shift_code="E",
        title_fa="زود ساختگی",
        start_local=dt.time(11),
        end_local=dt.time(13),
    )
    refused(
        lambda: calendars.add_shift(
            pm.caller,
            rev.pk,
            expected_version=ver(),
            shift_code="Z",
            title_fa="صفر",
            start_local=dt.time(8),
            end_local=dt.time(8),
        ),
        "INTERVAL_INVALID",
    )
    refused(
        lambda: calendars.add_break(
            pm.caller,
            rev.pk,
            expected_version=ver(),
            shift_id=day.pk,
            start_local=dt.time(12, 30),
            end_local=dt.time(13),
        ),
        "INTERVAL_INVALID",  # outside the shift
    )
    brk = calendars.add_break(
        pm.caller,
        rev.pk,
        expected_version=ver(),
        shift_id=night.pk,
        start_local=dt.time(1),
        end_local=dt.time(1, 30),
    )
    assert brk.counts_as_work is None  # undecided = excluded (DEC-013 (a))
    calendars.remove_break(pm.caller, brk.pk, expected_version=ver())
    refused(
        lambda: calendars.set_week_day(
            pm.caller, rev.pk, expected_version=ver(), iso_weekday=1, shift_ids=[day.pk, early.pk]
        ),
        "INTERVAL_INVALID",  # overlapping shifts on one day
    )
    calendars.set_week_day(
        pm.caller, rev.pk, expected_version=ver(), iso_weekday=1, shift_ids=[day.pk, night.pk]
    )
    calendars.remove_shift(pm.caller, early.pk, expected_version=ver())
    refused(
        lambda: calendars.set_rotation_day(
            pm.caller, rev.pk, expected_version=ver(), crew_code="A", cycle_day=3, shift_id=day.pk
        ),
        "INVALID",  # outside the 2-day cycle
    )
    calendars.set_rotation_day(
        pm.caller, rev.pk, expected_version=ver(), crew_code="A", cycle_day=1, shift_id=day.pk
    )
    calendars.set_rotation_day(
        pm.caller, rev.pk, expected_version=ver(), crew_code="A", cycle_day=2, shift_id=None
    )
    refused(
        lambda: calendars.add_exception(
            pm.caller, rev.pk, expected_version=ver(), exception_date=dt.date(2030, 3, 9), kind="EXTRA_DAY"
        ),
        "REQUIRED",
    )
    ex = calendars.add_exception(
        pm.caller, rev.pk, expected_version=ver(), exception_date=dt.date(2030, 3, 9), kind="HOLIDAY"
    )
    calendars.remove_exception(pm.caller, ex.pk, expected_version=ver())
    calendars.add_exception(
        pm.caller,
        rev.pk,
        expected_version=ver(),
        exception_date=dt.date(2030, 3, 10),
        kind="SHORT_DAY",
        shift_id=day.pk,
    )
    emitted("resource.calendar_revision.content_changed", id=str(rev.pk), change="EXCEPTION_ADDED")
    rev = calendars.submit_calendar_revision(pm.caller, rev.pk, expected_version=ver())
    emitted("resource.calendar_revision.submitted", id=str(rev.pk))
    refused(
        lambda: calendars.add_shift(
            pm.caller,
            rev.pk,
            expected_version=rev.row_version,
            shift_code="X",
            title_fa="دیر",
            start_local=dt.time(14),
            end_local=dt.time(15),
        ),
        "STATE_NOT_ALLOWED",
    )
    refused(
        lambda: calendars.decide_calendar_revision(
            pm.caller, rev.pk, approve=True, expected_version=rev.row_version
        ),
        "APPROVER_IS_MAKER",
    )
    rev = calendars.decide_calendar_revision(
        pm2.caller, rev.pk, approve=True, expected_version=rev.row_version
    )
    assert rev.status == "APPROVED"
    emitted("resource.calendar_revision.approved", id=str(rev.pk))
    rev2 = calendars.create_calendar_revision(
        pm.caller,
        cal.pk,
        valid_from=dt.date(2030, 3, 1),
        rotation_cycle_days=1,
        parent_revision_id=rev.pk,
        change_reason="synthetic change",
    )
    from platform_core.resources.models import (
        CalendarException,
        CalendarRotationDay,
        CalendarShift,
        CalendarWeekDay,
    )

    assert CalendarShift.objects.filter(calendar_revision=rev2).count() == 2
    assert CalendarWeekDay.objects.filter(calendar_revision=rev2).count() == 2
    assert (
        CalendarRotationDay.objects.filter(calendar_revision=rev2).count() == 1
    )  # day 2 is outside the new cycle
    assert CalendarException.objects.filter(calendar_revision=rev2).count() == 1
    rev2 = calendars.submit_calendar_revision(pm.caller, rev2.pk, expected_version=rev2.row_version)
    rev2 = calendars.decide_calendar_revision(
        p["owner"].caller, rev2.pk, approve=True, expected_version=rev2.row_version
    )
    assert _fresh(CalendarRevision, rev).status == "SUPERSEDED"
    emitted("resource.calendar_revision.superseded", id=str(rev.pk))
    rev3 = calendars.create_calendar_revision(
        pm.caller,
        cal.pk,
        valid_from=dt.date(2030, 6, 1),
        parent_revision_id=rev2.pk,
        change_reason="synthetic third",
    )
    rev3 = calendars.submit_calendar_revision(pm.caller, rev3.pk, expected_version=rev3.row_version)
    rev3 = calendars.decide_calendar_revision(
        pm2.caller, rev3.pk, approve=False, expected_version=rev3.row_version, reason="synthetic reject"
    )
    emitted("resource.calendar_revision.rejected", id=str(rev3.pk))


# ---------------------------------------------------------------------------------------------- capacity
def test_capacity_read_model_counts_approved_calendars_only(p: dict[str, Who]) -> None:
    w = w5.world(p, [OpSpec("10", skills=("K",))], n=1)
    l1 = w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    cal = f5.calendar()
    rev = f5.calendar_revision(cal, p["pm"].user, valid_from=w5.CAL_FROM)  # DRAFT: never counted
    s = f5.shift(rev, "S1", dt.time(8), dt.time(16))
    from platform_core.resources.models import CalendarWeekDay

    CalendarWeekDay.objects.create(calendar_revision=rev, iso_weekday=1, shift=s)
    l2 = f5.line(calendar=cal)
    out = capacity.available_minutes(
        p["po"].caller, first_day=w5.DAY0, last_day=w5.DAY0 + dt.timedelta(days=1)
    )
    by_line = {x["line_id"]: x for x in out["lines"]}
    assert out["basis"] == "APPROVED_CALENDARS_ONLY"
    assert [d["minutes"] for d in by_line[str(l1.pk)]["days"]] == ["240", "240"]
    assert [d["minutes"] for d in by_line[str(l2.pk)]["days"]] == [None, None]  # DRAFT: nothing invented
    person = next(x for x in out["persons"] if x["member_id"] == str(w.members["A"].pk))
    assert [str(d["minutes"]) for d in person["days"]] == ["240", "240"]
    refused(
        lambda: capacity.available_minutes(
            p["po"].caller, first_day=w5.DAY0, last_day=w5.DAY0 + dt.timedelta(days=100)
        ),
        "HORIZON_TOO_LONG",
    )
    refused(
        lambda: capacity.available_minutes(p["engo"].caller, first_day=w5.DAY0, last_day=w5.DAY0),
        code="ACCESS_DENIED",
    )


# ---------------------------------------------------------------------------------------------- FastTrack
def test_fasttrack_is_simulated_in_what_if_only_and_approval_stays_closed(p: dict[str, Who]) -> None:
    w = _two_op_world(p)
    s1, s2 = w.serials
    refused(
        lambda: fasttrack.request_fasttrack(p["po"].caller, uuid.uuid4(), reason="synthetic"),
        "FASTTRACK_SERIAL_NOT_IN_DEMAND",
    )
    ft = fasttrack.request_fasttrack(p["po"].caller, s2.pk, reason="synthetic urgent")
    emitted("planning.fasttrack_request.requested", id=str(ft.pk))
    refused(
        lambda: fasttrack.request_fasttrack(p["cm"].caller, s2.pk, reason="synthetic"),
        "FASTTRACK_ALREADY_OPEN",
    )
    wi = _run(w, _scenario(w, "WHAT_IF"))
    serials = {s["serial_id"]: s for s in wi.input_snapshot["serials"]}
    assert serials[str(s2.pk)]["fast_track"] is True and serials[str(s1.pk)]["fast_track"] is False
    assert "FASTTRACK_SIMULATED" in {v.code for v in ConstraintViolation.objects.filter(run=wi)}
    cc = _run(w, _scenario(w, "COMMIT_CANDIDATE"))
    assert all(s["fast_track"] is False for s in cc.input_snapshot["serials"])  # ignored in committable runs
    assert "FASTTRACK_RULE_NOT_APPROVED" in {v.code for v in ConstraintViolation.objects.filter(run=cc)}
    refused(
        lambda: fasttrack.record_fasttrack_impact(
            p["po"].caller, ft.pk, run_id=cc.pk, expected_version=ft.row_version
        ),
        "FASTTRACK_IMPACT_RUN_INVALID",
    )
    ft = fasttrack.record_fasttrack_impact(
        p["po"].caller, ft.pk, run_id=wi.pk, expected_version=ft.row_version
    )
    assert ft.donor_impact_run_id == wi.pk
    emitted("planning.fasttrack_request.impact_recorded", id=str(ft.pk))
    impact = fasttrack.fasttrack_impact(p["po"].caller, ft.pk)
    assert impact["run_id"] == str(wi.pk) and isinstance(impact["commitments"], list)
    exc = refused(
        lambda: fasttrack.decide_fasttrack(
            p["plm"].caller, ft.pk, approve=True, expected_version=ft.row_version
        ),
        "FASTTRACK_RULE_NOT_APPROVED",
    )
    assert "DEC-014" in str(getattr(exc, "decision_id", ""))
    refused(
        lambda: fasttrack.decide_fasttrack(
            p["plm"].caller, ft.pk, approve=False, expected_version=ft.row_version, reason="x"
        ),
        "REQUIRED",
    )
    po_ft = fasttrack.request_fasttrack(p["plm"].caller, s1.pk, reason="synthetic urgent 2")
    refused(
        lambda: fasttrack.decide_fasttrack(
            p["plm"].caller, po_ft.pk, approve=False, expected_version=po_ft.row_version, reason="synthetic"
        ),
        "DECIDER_IS_PROPOSER",
    )
    po_ft = fasttrack.decide_fasttrack(
        p["owner"].caller,
        po_ft.pk,
        approve=False,
        expected_version=po_ft.row_version,
        reason="synthetic reject",
    )
    assert po_ft.status == "REJECTED"
    emitted("planning.fasttrack_request.rejected", id=str(po_ft.pk))
    refused(
        lambda: fasttrack.withdraw_fasttrack(
            p["cm"].caller, ft.pk, expected_version=_fresh(type(ft), ft).row_version, reason="synthetic"
        ),
        "STATE_NOT_ALLOWED",
    )
    ft = fasttrack.withdraw_fasttrack(
        p["po"].caller, ft.pk, expected_version=_fresh(type(ft), ft).row_version, reason="synthetic withdraw"
    )
    assert ft.status == "WITHDRAWN"
    emitted("planning.fasttrack_request.withdrawn", id=str(ft.pk))


# ---------------------------------------------------------------------------------------------- coverage
# ------------------------------------------------- 05.4: production lines, planning roster, machine register
def test_line_roster_and_machine_register_services_emit_their_events(p: dict[str, Who]) -> None:
    """05.4: the line register, the planning roster and the machine register write through one unit of work
    (audit + catalogued outbox event; ids and codes only) and refuse overlaps / a retired machine."""
    from platform_core.maintenance import register
    from platform_core.maintenance.models import DowntimeKind
    from platform_core.resources import lines
    from platform_core.workforce import roster
    from platform_core.workforce.models import AbsenceKind

    pm, pm2 = p["pm"], p["pm2"]
    mnt = holder("maintenance_officer")
    cal, _rev = w5.approved_calendar(pm.user, pm2.user)
    ln = lines.create_line(pm.caller, code=f"SYN-L{uuid.uuid4().hex[:5].upper()}", title_fa="خط ساختگی")
    emitted("resource.line.created", id=str(ln.pk))
    ln = lines.update_line(pm.caller, ln.pk, expected_version=ln.row_version, calendar_id=cal.pk)
    emitted("resource.line.changed", id=str(ln.pk))
    assert ln.calendar_id == cal.pk

    m = roster.create_member(pm.caller, display_label="عضو ساختگی", home_line_id=ln.pk, crew_code="A")
    emitted("workforce.member.created", id=str(m.pk))
    m = roster.update_member(pm.caller, m.pk, expected_version=m.row_version, crew_code="B")
    emitted("workforce.member.changed", id=str(m.pk))

    cls = f5.resource_class("SKILL")
    sk = roster.propose_skill(
        pm.caller, m.pk, resource_class_id=cls.pk, skill_status="TRAINED", valid_from=dt.date(2030, 3, 1)
    )
    emitted("workforce.skill.proposed", id=str(sk.pk))
    refused(
        lambda: roster.decide_skill(pm.caller, sk.pk, approve=True, expected_version=sk.row_version),
        code="SELF_APPROVAL_FORBIDDEN",
    )
    sk = roster.decide_skill(pm2.caller, sk.pk, approve=True, expected_version=sk.row_version)
    emitted("workforce.skill.approved", id=str(sk.pk))
    sk = roster.revoke_skill(pm2.caller, sk.pk, expected_version=sk.row_version, reason="آموزش منقضی")
    emitted("workforce.skill.revoked", id=str(sk.pk))
    sk2 = roster.propose_skill(
        pm.caller, m.pk, resource_class_id=cls.pk, skill_status="TRAINED", valid_from=dt.date(2030, 4, 1)
    )
    sk2 = roster.decide_skill(
        pm2.caller, sk2.pk, approve=False, expected_version=sk2.row_version, reason="مدرک کافی نیست"
    )
    emitted("workforce.skill.rejected", id=str(sk2.pk))

    t0 = dt.datetime(2030, 3, 2, 6, 0, tzinfo=dt.UTC)
    kind = AbsenceKind.values[0]
    ab = roster.record_absence(pm.caller, m.pk, start_at=t0, end_at=t0 + dt.timedelta(hours=8), kind=kind)
    emitted("workforce.absence.recorded", id=str(ab.pk))
    refused(
        lambda: roster.record_absence(
            pm.caller, m.pk, start_at=t0 + dt.timedelta(hours=2), end_at=t0 + dt.timedelta(hours=9), kind=kind
        ),
        "PERIOD_OVERLAP",
    )
    ab = roster.cancel_absence(pm.caller, ab.pk, expected_version=ab.row_version)
    emitted("workforce.absence.cancelled", id=str(ab.pk))

    sa = roster.create_shift_assignment(
        pm.caller, member_id=m.pk, line_id=ln.pk, calendar_id=cal.pk, valid_from=dt.date(2030, 3, 1)
    )
    emitted("workforce.shift_assignment.created", id=str(sa.pk))
    refused(
        lambda: roster.create_shift_assignment(
            pm.caller, member_id=m.pk, line_id=ln.pk, calendar_id=cal.pk, valid_from=dt.date(2030, 3, 10)
        ),
        "PERIOD_OVERLAP",
    )
    sa = roster.end_shift_assignment(
        pm.caller, sa.pk, expected_version=sa.row_version, valid_to=dt.date(2030, 3, 31), reason="جابجایی"
    )
    emitted("workforce.shift_assignment.ended", id=str(sa.pk))

    mc = register.register_machine(
        mnt.caller,
        code=f"SYN-M{uuid.uuid4().hex[:5].upper()}",
        title_fa="ماشین ساختگی",
        resource_class_id=f5.resource_class("MACHINE_CLASS").pk,
        shared=False,
        home_line_id=ln.pk,
        slots_proposed=2,
    )
    emitted("maintenance.machine.registered", id=str(mc.pk))
    mc = register.update_machine(mnt.caller, mc.pk, expected_version=mc.row_version, shared=True)
    emitted("maintenance.machine.changed", id=str(mc.pk))
    mc = register.approve_machine_slots(pm.caller, mc.pk, expected_version=mc.row_version, slots=2)
    emitted("maintenance.machine.slots_approved", id=str(mc.pk))

    dk = DowntimeKind.values[0]
    ran = db_now() - dt.timedelta(hours=4)  # a release is never ahead of time (REV-1165)
    dt1 = register.record_downtime(mnt.caller, machine_id=mc.pk, kind=dk, reason_text="تعمیر", start_at=ran)
    emitted("maintenance.downtime.recorded", id=str(dt1.pk))
    dt1 = register.update_downtime(
        mnt.caller,
        dt1.pk,
        expected_version=dt1.row_version,
        estimated_recovery_at=ran + dt.timedelta(hours=4),
    )
    emitted("maintenance.downtime.changed", id=str(dt1.pk))
    refused(
        lambda: register.release_downtime(
            pm.caller, dt1.pk, expected_version=dt1.row_version, actual_recovery_at=t0 + dt.timedelta(hours=3)
        ),
        "INVALID",
    )
    dt1 = register.release_downtime(
        pm.caller, dt1.pk, expected_version=dt1.row_version, actual_recovery_at=ran + dt.timedelta(hours=3)
    )
    emitted("maintenance.downtime.released", id=str(dt1.pk))
    dt2 = register.record_downtime(
        mnt.caller, machine_id=mc.pk, kind=dk, reason_text="بازرسی", start_at=t0 + dt.timedelta(days=1)
    )
    dt2 = register.cancel_downtime(mnt.caller, dt2.pk, expected_version=dt2.row_version, reason="اشتباه ثبت")
    emitted("maintenance.downtime.cancelled", id=str(dt2.pk))

    mc.refresh_from_db()  # the stop took the machine down and the release brought it back
    mc = register.retire_machine(mnt.caller, mc.pk, expected_version=mc.row_version, reason="فرسوده")
    emitted("maintenance.machine.retired", id=str(mc.pk))
    refused(
        lambda: register.record_downtime(
            mnt.caller, machine_id=mc.pk, kind=dk, reason_text="بازرسی", start_at=t0
        ),
        "STATE_NOT_ALLOWED",
    )
    # S1 payloads: never the free text of a reason / label
    texts = {"عضو ساختگی", "تعمیر", "آموزش منقضی", "فرسوده"}
    for ev in OutboxEvent.objects.filter(event_type__startswith=("workforce.")).order_by("-id")[:20]:
        assert not texts & {str(v) for v in ev.payload.values()}


PHASE05_EVENT_PREFIXES = ("planning.", "resource.", "workforce.", "maintenance.")
# PHASE_07 also writes under ``maintenance.``; its own tests cover these
PHASE07_MAINTENANCE = (
    "maintenance.order.",
    "maintenance.spare_part_need.",
    "maintenance.instrument.",
    "maintenance.calibration.",
    "maintenance.calibration_certificate.",
)


def test_every_phase05_catalogued_event_has_a_service_test() -> None:
    """REV-0524: every PHASE_05 outbox event of the catalogue is asserted by name in this module."""
    from pathlib import Path

    from platform_core.engine.events import CATALOGUE

    src = Path(__file__).read_text(encoding="utf-8")
    # 05.6: the repair-need events are emitted by the planning input consumer / resolve and asserted (outbox
    # payload + audit) in the integration module
    integ = Path(__file__).with_name("test_phase05_integration.py").read_text(encoding="utf-8")
    events = sorted(
        e
        for e in CATALOGUE.event_types
        if e.startswith(PHASE05_EVENT_PREFIXES) and not e.startswith(PHASE07_MAINTENANCE)
    )
    assert len(events) == 65, events  # 05.3: 42; 05.4: +20 (lines, roster, machines); 05.6: +3 repair need
    missing = [
        e
        for e in events
        if f'emitted("{e}"' not in src
        and f'OutboxEvent.objects.filter(event_type="{e}")' not in integ
        and f'OutboxEvent.objects.get(event_type="{e}")' not in integ
    ]
    assert missing == []
