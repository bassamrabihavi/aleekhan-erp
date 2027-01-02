"""PHASE_11 / 11.3: queues, health, heartbeat, retry, dead letters, force stop and the simulation runner
(D2 to D5; SEC-02). Synthetic data only."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from platform_core.api.logging import JsonFormatter
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.errors import AleekhanError, EngineContractError
from platform_core.engine.uow import unit_of_work
from platform_core.jobs import retry
from platform_core.jobs import service as jobs
from platform_core.jobs.models import JobRun
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.ops import dead_letters, health, heartbeat, liveness
from platform_core.ops.models import HealthSample, RunnerHeartbeat
from platform_core.rules import simulation
from platform_core.rules.models import RuleSimulation
from platform_core.rules.refusals import reasons_of

from . import phase11_world as w
from .test_phase11_rules import _quantity_rule

pytestmark = pytest.mark.django_db
SYS = RequestContext(Actor.system())
SWEEP, PROTECTED = "session_expiry_sweep", "db_backup"
READS = ("platform.ops.health.read",)
MOVES = (
    "platform.ops.job.retry",
    "platform.ops.job.force_cancel",
    "platform.ops.dead_letter.read",
    "platform.ops.dead_letter.replay",
    "platform.ops.dead_letter.discard",
)
OWNER, IT = "owner_admin", "it_ops"


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> None:
    w.world(monkeypatch)
    everything = (*READS, *MOVES)
    # the employee gets every permission on purpose: a permission alone must not open the dead letters
    w.grant_planned(everything, (), {OWNER: everything, IT: everything, "employee": everything})
    w.grant("employee", "platform.ops.job.read")
    w.open_gates(monkeypatch, *w.ALL, "N11-8")


def code_of(call: Callable[[], Any]) -> tuple[str, list[str]]:
    with pytest.raises(AleekhanError) as exc:
        call()
    return str(exc.value.code), reasons_of(exc.value)


def failed_run(job_type: str = SWEEP) -> JobRun:
    run = jobs.enqueue(SYS, job_type=job_type, task_key=f"syn:{uuid.uuid4()}")
    jobs.start(run.pk)
    return jobs.finish(run.pk, ok=False, error_code="SYNTHETIC_FAILURE")


def forced(
    who: Who, run_id: uuid.UUID, reason: str = "synthetic attempt", **kw: Any
) -> tuple[str, list[str]]:
    return code_of(lambda: jobs.force_kill(who.caller, run_id, reason=reason, **kw))


# ------------------------------------------------------------------------------------------------ SEC-02
@pytest.mark.parametrize("state", ["QUEUED", "RUNNING"])
def test_sec02_a_protected_job_is_never_stopped_and_the_attempt_is_audited(world: None, state: str) -> None:
    run = jobs.enqueue(SYS, job_type=PROTECTED, task_key="syn-backup")
    if state == "RUNNING":
        run = jobs.start(run.pk)
    assert forced(holder(OWNER), run.pk) == ("JOB_PROTECTED", ["JOB_FORCE_CANCEL_PROTECTED"])
    after = JobRun.objects.get(pk=run.pk)
    assert (after.state, after.row_version) == (state, run.row_version)
    row = AuditEvent.objects.get(action="platform.ops.job.force_cancel")
    assert (row.outcome, row.resource_id, row.reason) == ("DENIED", str(run.pk), "synthetic attempt")
    assert row.after == {
        "refused_with": "JOB_PROTECTED",
        "protected": True,
        "job_type": PROTECTED,
        "state": state,
    }


def test_sec02_no_job_at_all_is_stopped_by_force(world: None) -> None:
    owner = holder(OWNER)
    run = jobs.start(jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-r").pk)
    with pytest.raises(AleekhanError) as exc:
        jobs.force_kill(owner.caller, run.pk, reason="synthetic attempt")
    assert str(exc.value.code) == "STATE_TRANSITION_NOT_ALLOWED"  # decided (DEC-024: no), not waiting
    assert reasons_of(exc.value) == ["JOB_FORCE_CANCEL_NOT_AVAILABLE"] and exc.value.decision_id is None
    assert forced(owner, run.pk, reason="")[0] == "VALIDATION_FAILED"
    assert forced(owner, run.pk, expected_version=99)[0] == "VERSION_CONFLICT"
    assert forced(owner, uuid.uuid4())[0] == "NOT_FOUND"
    assert forced(holder("management_viewer"), run.pk)[0] == "ACCESS_DENIED"
    assert JobRun.objects.get(pk=run.pk).state == "RUNNING"
    rows = AuditEvent.objects.filter(action="platform.ops.job.force_cancel")
    assert rows.count() == 5 and set(rows.values_list("outcome", flat=True)) == {"DENIED"}


def test_sec02_the_audit_row_cannot_be_lost_in_an_outer_transaction(world: None) -> None:
    run = jobs.enqueue(SYS, job_type=PROTECTED, task_key="syn-backup")
    with pytest.raises(EngineContractError), unit_of_work(SYS, require_event=False):
        jobs.force_kill(holder(OWNER).caller, run.pk, reason="synthetic attempt")


# ------------------------------------------------------------------------------------------------- retry
def test_a_retry_is_a_new_run_and_happens_once(world: None) -> None:
    it, old = holder(IT), failed_run()

    def again() -> JobRun:
        return retry.retry_job(it.caller, old.pk, expected_version=old.row_version, reason="synthetic")

    new = again()
    assert (new.state, new.retry_of_id, new.job_type_id) == ("QUEUED", old.pk, SWEEP)
    assert JobRun.objects.get(pk=old.pk).state == "FAILED"
    assert code_of(again) == ("STATE_TRANSITION_NOT_ALLOWED", ["JOB_NOT_RETRYABLE"])
    assert retry.run_queued_retries() == {"picked": 1, "failed": 0}
    assert JobRun.objects.get(pk=new.pk).state == "SUCCEEDED"
    assert retry.run_queued_retries() == {"picked": 0, "failed": 0}


def test_what_cannot_be_repeated(world: None, monkeypatch: pytest.MonkeyPatch) -> None:
    it = holder(IT)

    def attempt(run: JobRun, who: Who = it, **over: Any) -> tuple[str, list[str]]:
        values = {"expected_version": run.row_version, "reason": "synthetic", **over}
        return code_of(lambda: retry.retry_job(who.caller, run.pk, **values))

    assert attempt(failed_run(PROTECTED))[0] == "JOB_PROTECTED"
    queued = jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-q")
    assert attempt(queued) == ("STATE_TRANSITION_NOT_ALLOWED", ["JOB_NOT_RETRYABLE"])
    old = failed_run()
    assert attempt(old, expected_version=99)[0] == "VERSION_CONFLICT"
    assert attempt(old, reason="")[0] == "VALIDATION_FAILED"
    # the employee holds the permission in this world: DEC-139 (a) also asks for the role
    for role in ("management_viewer", "employee"):
        assert attempt(old, who=holder(role))[0] == "ACCESS_DENIED"
    owned = [t for t in _job_types() if t not in jobs.HOUSEKEEPING_TYPES]
    assert owned
    assert attempt(failed_run(owned[0])) == ("STATE_TRANSITION_NOT_ALLOWED", ["JOB_OWNED_BY_MODULE"])
    w.open_gates(monkeypatch, *w.ALL)  # DEC-139 closed again: the way back
    assert attempt(old) == ("RULE_NOT_APPROVED", ["GOVERNANCE_NOT_OPEN"])
    assert not JobRun.objects.filter(retry_of__isnull=False).exists()


def _job_types() -> list[str]:
    from platform_core.jobs.models import JobDefinition

    return list(JobDefinition.objects.filter(protected=False).values_list("pk", flat=True))


# ------------------------------------------------------------------------------------------ dead letters
def dead_letter() -> OutboxEvent:
    jobs.enqueue(SYS, job_type=SWEEP, task_key=f"syn:{uuid.uuid4()}")
    row = OutboxEvent.objects.latest("id")
    OutboxEvent.objects.filter(pk=row.pk).update(delivery_status="DISPATCHED", dispatched_at=db_now())
    OutboxEvent.objects.filter(pk=row.pk).update(delivery_status="DEAD_LETTER", attempts=3, last_error="X")
    row.refresh_from_db()
    return row


@pytest.mark.parametrize(
    ("move", "role", "result"),
    [
        ("replay", OWNER, "PENDING"),
        ("replay", IT, "PENDING"),
        ("replay", "employee", None),
        ("discard", OWNER, "DISCARDED"),
        ("discard", IT, None),
        ("discard", "employee", None),
    ],
)
def test_who_may_move_a_dead_letter(world: None, move: str, role: str, result: str | None) -> None:
    row, who = dead_letter(), holder(role)

    def call() -> Any:
        fn = getattr(dead_letters, move)
        return fn(who.caller, row.event_id, expected_version=row.row_version, reason="synthetic")

    if result is None:
        assert code_of(call)[0] == "ACCESS_DENIED"
    else:
        call()
    row.refresh_from_db()
    assert row.delivery_status == (result or "DEAD_LETTER")
    audit = AuditEvent.objects.filter(action=f"platform.outbox.{move}")
    assert audit.count() == (result is not None)


def test_a_dead_letter_needs_gate_version_reason_and_shows_no_content(
    world: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    row, owner = dead_letter(), holder(OWNER)
    [shown] = dead_letters.dead_letters(owner.caller)
    assert (shown.row.event_id, shown.row_version) == (row.event_id, row.row_version)
    assert not {"payload", "last_error", "actor_id"} & set(vars(shown.row))

    def attempt(move: Any, **over: Any) -> tuple[str, list[str]]:
        values = {"expected_version": row.row_version, "reason": "synthetic", **over}
        return code_of(lambda: move(owner.caller, row.event_id, **values))

    both = (dead_letters.replay, dead_letters.discard)
    for move in both:
        assert attempt(move, expected_version=99)[0] == "VERSION_CONFLICT"
        assert attempt(move, reason=" ")[0] == "VALIDATION_FAILED"
    w.open_gates(monkeypatch, *w.ALL)
    for move in both:
        assert attempt(move) == ("RULE_NOT_APPROVED", ["GOVERNANCE_NOT_OPEN"])


# -------------------------------------------------------------------------------------- queues and health
def test_queues_count_and_warn(world: None, monkeypatch: pytest.MonkeyPatch) -> None:
    who = holder("employee").caller
    calm = health.queue(who, "housekeeping")
    assert (calm["waiting"], calm["verdict"], calm["oldest_waiting_age_seconds"]) == (0, "OK", None)
    jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-old")
    failed_run()
    later = db_now() + timedelta(hours=1, minutes=1)
    monkeypatch.setattr(health, "db_now", lambda: later)
    busy = health.queue(who, "housekeeping")
    assert (busy["waiting"], busy["failed"], busy["verdict"]) == (1, 1, "WARN")
    assert busy["reason_codes"] == ["QUEUE_BACKLOG"] and busy["oldest_waiting_age_seconds"] >= 3600
    dead_letter()
    events = health.queue(who, "event_outbox")
    assert (events["dead_letter"], events["verdict"]) == (1, "CRITICAL")
    assert {q["queue_key"] for q in health.queues(who)} == {
        "event_outbox", "housekeeping", "dxf_extraction", "capacity_solve", "rule_simulation", "ai_request",
    }  # fmt: skip
    assert code_of(lambda: health.queue(who, "nothing"))[0] == "NOT_FOUND"
    assert code_of(lambda: health.queues(holder("operator_terminal").caller))[0] == "ACCESS_DENIED"


@pytest.mark.parametrize("by_person", [True, False])
def test_the_health_page_says_who_stopped_the_assistant(world: None, by_person: bool) -> None:
    owner = holder(OWNER)
    stopped_gateway(owner.pk if by_person else None)
    view = health.subsystem_health(holder("employee").caller)
    row = next(r for r in view["items"] if r["subsystem_key"] == "ai_assistant")
    expected = (
        ("UNKNOWN", ["AI_GATEWAY_SUSPENDED"])
        if by_person
        else ("DOWN", ["AI_GATEWAY_SUSPENDED", "AI_GATEWAY_COST_STOP"])
    )
    assert (row["state"], row["reason_codes"]) == expected


@pytest.mark.parametrize("by_person", [True, False])
def test_the_commands_warn_only_about_a_stop_by_the_system(
    world: None, by_person: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    owner = holder(OWNER)
    stopped_gateway(owner.pk if by_person else None)
    for command in ("job_status", "outbox_status"):
        call_command(command, "--json")
        out = json.loads(capsys.readouterr().out)
        assert (out["assistant"]["state"], out["assistant"]["stopped_by"]) == (
            "SUSPENDED",
            "PERSON" if by_person else "COST_REPORT",
        )
        assert ("AI_GATEWAY_COST_STOP" in out["reasons"]) is not by_person
        assert str(owner.pk) not in json.dumps(out)
        call_command(command)
        assert "assistant: state=SUSPENDED" in capsys.readouterr().out
    if not by_person:
        with pytest.raises(CommandError) as exc:
            call_command("outbox_status", "--fail-on", "warn")
        assert exc.value.returncode == 1 and "AI_GATEWAY_COST_STOP" in str(exc.value)


def test_job_status_names_missing_dead_and_slow_runners(
    world: None, capsys: pytest.CaptureFixture[str]
) -> None:
    def reasons() -> tuple[dict[str, Any], set[str]]:
        call_command("job_status", "--json")
        out = json.loads(capsys.readouterr().out)
        return out["runners"], {r for r in out["reasons"] if r.startswith("RUNNER_")}

    runners, seen = reasons()
    assert set(runners) == set(heartbeat.RUNNERS) and seen == {"RUNNER_NEVER_SEEN"}
    for key in heartbeat.RUNNERS:
        if key != "bom_import_dry_run":  # started by a person: never missing
            with heartbeat.heartbeat(key):
                pass
    assert reasons()[1] == set()
    then = db_now() - timedelta(hours=2)
    dead = RunnerHeartbeat.objects.create(
        id=uuid.uuid4(), runner_key="run_ai_requests", started_at=then, last_seen_at=then
    )
    runners, seen = reasons()
    assert seen == set()  # a later pass has ended well
    RunnerHeartbeat.objects.filter(stopped_at__isnull=False, runner_key="run_ai_requests").delete()
    runners, seen = reasons()
    assert seen == {"RUNNER_LOST"} and runners["run_ai_requests"]["state"] == "DOWN"
    with liveness.owning(liveness.RUNNER, dead.pk):
        assert reasons()[1] == {"RUNNER_SLOW"}
    with pytest.raises(CommandError) as exc:
        call_command("job_status", "--fail-on", "warn")
    assert exc.value.returncode == 1


def test_a_queue_tells_a_dead_run_from_a_slow_one(
    world: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run = jobs.start(jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-r").pk)
    later = db_now() + timedelta(hours=1)
    monkeypatch.setattr(health, "db_now", lambda *_a: later)
    assert "HOUSEKEEPING_RUN_STALE" in health.runner_status()[1]
    with liveness.owning(liveness.JOB_RUN, run.pk):
        codes = health.runner_status()[1]
        assert "HOUSEKEEPING_RUN_SLOW" in codes and "HOUSEKEEPING_RUN_STALE" not in codes
        assert health.queue(holder("employee").caller, "housekeeping")["reason_codes"] == ["RUN_SLOW"]
    call_command("job_status")
    assert "queue housekeeping: waiting=0 running=1" in capsys.readouterr().out


def stopped_gateway(by: uuid.UUID | None) -> None:
    """TEST-ONLY: the state after a stop, without the way to it (OFF -> ON needs a configured provider)."""
    from platform_core.ai.models import AiGateway

    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # no pending trigger events
        cur.execute("ALTER TABLE platform_ai_gateway DISABLE TRIGGER USER")
        AiGateway.objects.update(state="SUSPENDED", suspended_at=db_now(), suspended_by_id=by)
        cur.execute("ALTER TABLE platform_ai_gateway ENABLE TRIGGER USER")


def test_health_says_unknown_instead_of_guessing(world: None, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> Any:
        raise RuntimeError("synthetic")

    monkeypatch.setattr(health, "SUBSYSTEMS", (*health.SUBSYSTEMS, ("syn_broken", "x", broken)))
    view = health.subsystem_health(holder("employee").caller)
    rows = {r["subsystem_key"]: r for r in view["items"]}
    assert rows["database"]["state"] == "UP"
    assert (rows["ai_assistant"]["state"], rows["ai_assistant"]["reason_codes"]) == (
        "UNKNOWN",
        ["AI_GATEWAY_OFF"],
    )
    assert (rows["syn_broken"]["state"], rows["syn_broken"]["reason_codes"]) == (
        "UNKNOWN",
        ["READING_FAILED"],
    )
    assert rows["run_ai_requests"]["reason_codes"] == ["RUNNER_NEVER_SEEN"]
    assert not {"cpu", "ram", "percent"} & {k for r in view["items"] for k in r}


def test_samples_are_closed_until_a_retention_is_decided(
    world: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert code_of(health.sample_health) == (
        "RULE_NOT_APPROVED",
        ["GOVERNANCE_NOT_OPEN"],
    )
    assert not HealthSample.objects.exists()
    w.open_gates(monkeypatch, *w.ALL, "N11-11")
    n = health.sample_health()
    who = holder("employee").caller
    assert health.health_samples(who).count() == n > 10
    [one] = health.health_samples(who, subsystem_key="database")
    assert health.sample_view(one)["state"] == "UP"
    assert not health.health_samples(who, to_time=one.sampled_at).exists()


# --------------------------------------------------------------------------------------------- heartbeat
def state(key: str, after: timedelta = timedelta(0)) -> heartbeat.RunnerState:
    return next(s for s in heartbeat.runner_states(now=db_now() + after) if s.runner_key == key)


def test_life_of_a_heartbeat() -> None:
    key = "run_rule_simulations"
    assert state(key).silent and state(key).last_seen_at is None
    with heartbeat.heartbeat(key) as beat:
        beat()
        assert state(key).active
        silent = state(key, timedelta(hours=1))  # its process is alive: slow, not dead (11.6)
        assert (silent.slow, silent.active, silent.lost, silent.silent) == (True, True, False, False)
    ended = state(key)
    assert (
        not (ended.active or ended.lost or ended.slow or ended.silent)
        and state(key, timedelta(hours=1)).silent
    )
    with heartbeat.heartbeat(key):
        pass
    assert RunnerHeartbeat.objects.filter(runner_key=key).count() == 1  # the old closed row is replaced
    with pytest.raises(ValueError, match="unknown runner"), heartbeat.heartbeat("nobody"):
        pass


def test_an_error_closes_the_heartbeat_and_a_crash_leaves_it_open() -> None:
    key = "run_dxf_extractions"
    with pytest.raises(RuntimeError), heartbeat.heartbeat(key):
        raise RuntimeError("synthetic")
    assert RunnerHeartbeat.objects.get(runner_key=key).stopped_at is not None
    RunnerHeartbeat.objects.create(id=uuid.uuid4(), runner_key=key)  # a process that never came back
    assert state(key, timedelta(hours=1)).lost


def test_monitoring_never_stops_a_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    from django.db import DatabaseError

    def full(*_a: Any) -> None:
        raise DatabaseError("synthetic")

    monkeypatch.setattr(heartbeat, "_start", full)
    worked = False
    with heartbeat.heartbeat("run_housekeeping") as beat:
        beat()
        worked = True
    assert worked


@pytest.mark.parametrize(
    ("command", "options"),
    [
        ("run_rule_simulations", {}),
        ("run_capacity_solves", {}),
        ("run_dxf_extractions", {}),
        ("run_housekeeping", {"queued": True}),
        ("run_ai_requests", {}),
        ("run_ai_retention", {}),
    ],
)
def test_every_runner_leaves_a_sign_of_life(world: None, command: str, options: dict[str, Any]) -> None:
    call_command(command, **options)
    key = f"{command}_queued" if options else command  # its own timer, its own sign of life (11.6)
    assert RunnerHeartbeat.objects.get().runner_key == key
    assert RunnerHeartbeat.objects.get().stopped_at is not None


# ------------------------------------------------------------------------------------- simulation runner
def queued_simulation(p: w.People) -> RuleSimulation:
    rule, rev = _quantity_rule(p, "5")
    return simulation.request_simulation(p.author.caller, rule.pk, rev.pk, expected_version=rev.row_version)


def test_the_runner_computes_queued_simulations_once(world: None, capsys: pytest.CaptureFixture[str]) -> None:
    s = queued_simulation(w.people())
    call_command("run_rule_simulations")
    assert json.loads(capsys.readouterr().out) == {"failed": 0, "picked": 1, "stale_failed": 0}
    s.refresh_from_db()
    assert s.state == "SUCCEEDED"
    assert simulation.run_queued() == {"failed": 0, "picked": 0, "stale_failed": 0}


def test_a_simulation_whose_runner_died_is_closed_and_not_repeated(
    world: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = queued_simulation(w.people())

    def killed(_s: Any) -> Any:
        raise SystemExit(137)  # no handler of the runner sees this

    with monkeypatch.context() as m, pytest.raises(SystemExit):
        m.setattr(simulation, "_compute", killed)
        simulation.run_queued()
    s.refresh_from_db()
    assert s.state == "RUNNING"
    assert simulation.run_queued() == {"failed": 0, "picked": 0, "stale_failed": 0}  # inside its lease
    assert simulation.fail_stale(lease=timedelta(0)) == 1
    s.refresh_from_db()
    assert (s.state, s.error_code) == ("FAILED", "RUN_STALE")
    late = simulation._finish(SYS, s, {"state": "SUCCEEDED"})  # the dead runner comes back
    assert late.state == "FAILED" and simulation.run_queued()["picked"] == 0


def test_an_error_in_one_simulation_does_not_stop_the_next(
    world: None, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    p = w.people()
    first, second = queued_simulation(p), queued_simulation(p)
    real = simulation._compute

    def once(s: RuleSimulation) -> Any:
        if s.pk == first.pk:
            raise RuntimeError("synthetic")
        return real(s)

    monkeypatch.setattr(simulation, "_compute", once)
    with pytest.raises(CommandError, match="failed simulations: 1"):
        call_command("run_rule_simulations")
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.state, second.state) == ("FAILED", "SUCCEEDED")
    [line] = [JsonFormatter().format(r) for r in caplog.records if r.msg == "rule simulation failed"]
    assert json.loads(line)["simulation_id"] == str(first.pk)  # which one it was, and not why


def test_nobody_holds_the_planned_permissions() -> None:
    from platform_core.identity.models import Permission

    planned = [*MOVES, "ai.assistant.use", "ai.gateway.enable", "ai.budget.set"]
    assert not Permission.objects.filter(action__in=planned).exists()
