"""PHASE_11 / 11.6: runs whose process died, slow runs that live, retention that goes on after a crash,
and the timers. Real processes are started and killed; the sweeps come from other connections. Synthetic
data only."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command, get_commands, load_command_class
from django.db import OperationalError, connection, transaction

from platform_core.ai import gateway, retention, runner
from platform_core.ai.models import AiConversation, AiRequest, AiUsage
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.uow import unit_of_work
from platform_core.jobs import recovery, retry
from platform_core.jobs import service as jobs
from platform_core.jobs.models import JobDefinition, JobRun
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.ops import heartbeat, liveness
from platform_core.ops.assistant_health import assistant_health, assistant_verdict
from platform_core.rules import simulation
from platform_core.rules.models import RuleSimulation

from . import phase11_ai_world as a
from . import phase11_world as w
from .phase01_api import body, get, session_client
from .phase11_ai_world import AiWorld, ask, running, say
from .threads import run_concurrently

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("audit_cleanup")]
BACKEND = Path(__file__).resolve().parents[2]
UNITS = BACKEND.parent / "ops" / "systemd"
SYS = RequestContext(Actor.system())
SWEEP = "session_expiry_sweep"
QUESTION = "کدام تعهدها دیر است؟"
ZERO, WAIT_S = timedelta(0), 60.0


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()


# ------------------------------------------------------------------------------------- processes and locks
def environment(**over: str) -> dict[str, str]:
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "aleekhan.settings_test", "ALEEKHAN_ENV": "test"}
    env["PGDATABASE"] = str(connection.settings_dict["NAME"])
    env.pop("ALEEKHAN_TEST_DB_NAME", None)
    env.pop("DATABASE_URL", None)
    return {**env, **over}


@contextmanager
def process(*args: str) -> Iterator[subprocess.Popen[str]]:
    p = subprocess.Popen(
        [sys.executable, *args],
        cwd=BACKEND,
        env=environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        yield p
    finally:
        if p.poll() is None:
            p.kill()
        p.communicate(timeout=WAIT_S)


def kill(p: subprocess.Popen[str]) -> None:
    os.kill(p.pid, signal.SIGKILL)
    assert p.wait(timeout=WAIT_S) == -signal.SIGKILL


def until(what: Callable[[], bool]) -> None:
    end = time.monotonic() + WAIT_S
    while not what():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.05)


def ready(p: subprocess.Popen[str]) -> None:
    assert p.stdout is not None
    seen = []
    for line in p.stdout:
        seen.append(line)
        if line.strip() == "READY":
            return
    raise AssertionError("the process ended early: " + "".join(seen)[-2000:])


@contextmanager
def held_up(table: str) -> Iterator[None]:
    """The unchanged command works on this table and has to wait: slow, but alive."""
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
        yield


def waits_for_table() -> bool:
    with connection.cursor() as cur:  # pg_locks is always live, pg_stat_activity is not inside a transaction
        cur.execute(
            "SELECT count(*) FROM pg_locks l JOIN pg_class c ON c.oid = l.relation"
            " WHERE NOT l.granted AND pg_backend_pid() = ANY(pg_blocking_pids(l.pid))"
        )
        return bool(cur.fetchone()[0])


def lock_free(kind: str, pk: uuid.UUID) -> Callable[[], bool]:
    return lambda: not liveness.owned(kind, [pk])


def changes(pk: uuid.UUID, event_type: str) -> list[str]:
    rows = OutboxEvent.objects.filter(aggregate_id=str(pk), event_type=event_type).order_by("id")
    return [r.payload["state"] for r in rows]


# ----------------------------------------------------------------------------------------- housekeeping runs
def test_a_slow_housekeeping_run_is_left_alone_and_ends_well() -> None:
    with process("manage.py", "run_housekeeping", SWEEP) as p:
        with held_up("platform_session"):
            until(waits_for_table)
            run = JobRun.objects.get()
            assert run.state == "RUNNING"
            assert recovery.close_dead(lease=ZERO) == 0  # silent longer than its lease, but alive
            later = db_now() + timedelta(hours=1)
            state = next(s for s in heartbeat.runner_states(now=later) if s.runner_key == "run_housekeeping")
            assert state.slow and not state.lost
        assert p.wait(timeout=WAIT_S) == 0
    run.refresh_from_db()
    assert run.state == "SUCCEEDED" and changes(run.pk, "platform.ops.job.changed") == [
        "QUEUED",
        "RUNNING",
        "SUCCEEDED",
    ]


def test_a_killed_housekeeping_run_is_closed_and_repeated_once() -> None:
    with process("manage.py", "run_housekeeping", SWEEP) as p, held_up("platform_session"):
        until(waits_for_table)
        run = JobRun.objects.get()
        kill(p)
        assert recovery.close_dead(lease=ZERO) == 0  # the server still works on its last statement
    until(lock_free(liveness.JOB_RUN, run.pk))
    assert recovery.close_dead() == 0  # inside the lease
    closed = run_concurrently(lambda _i: recovery.close_dead(lease=ZERO), 4)
    assert sorted(closed) == [0, 0, 0, 1]
    run.refresh_from_db()
    assert (run.state, run.error_code) == ("FAILED", "RUN_STALE")
    assert recovery.repeat_dead() == 0  # not before the pause
    soon = db_now() + recovery.BACKOFF + timedelta(seconds=5)
    repeated = run_concurrently(lambda _i: recovery.repeat_dead(now=soon), 4)
    assert sorted(repeated) == [0, 0, 0, 1]
    again = JobRun.objects.get(retry_of=run)
    assert (again.state, again.requested_by_id) == ("QUEUED", None)
    taken = run_concurrently(lambda _i: retry.run_queued_retries(), 4)
    assert sorted(t["picked"] for t in taken) == [0, 0, 0, 1] and not any(t["failed"] for t in taken)
    again.refresh_from_db()
    assert again.state == "SUCCEEDED"
    assert changes(run.pk, "platform.ops.job.changed") == ["QUEUED", "RUNNING", "FAILED"]
    assert changes(again.pk, "platform.ops.job.changed") == ["QUEUED", "RUNNING", "SUCCEEDED"]


def dead_run(job_type: str = SWEEP, retry_of: JobRun | None = None) -> JobRun:
    """RUNNING, and no process has it."""
    if retry_of is None:
        run = jobs.enqueue(SYS, job_type=job_type, task_key=f"syn:{uuid.uuid4()}")
    else:
        run = JobRun.objects.get(retry_of=retry_of)
    return jobs.start(run.pk)


@pytest.mark.usefixtures("api_db", "clear_cache")
def test_three_repeats_that_wait_longer_each_time_then_it_is_shown_as_failed() -> None:
    """The employer, 2027-01-02 07:25 UTC: «بله، حداکثر ۳ بار», and then «ناموفق» on page 36."""
    run, pauses, end = dead_run(), [], recovery.REPEAT_WITHIN + timedelta(minutes=1)
    for _ in range(4):
        assert recovery.close_dead(lease=ZERO) == 1
        run.refresh_from_db()
        assert recovery.repeat_dead(now=db_now() + end) == 0  # a day later the daily pass has done the work
        for minutes in (4, 6, 9, 11, 19, 21, 60):
            if recovery.repeat_dead(now=db_now() + timedelta(minutes=minutes)):
                pauses.append(minutes)
                run = dead_run(retry_of=run)
                break
    assert pauses == [6, 11, 21] and JobRun.objects.count() == 4  # three repeats after the first run
    assert recovery.repeat_dead(now=db_now() + timedelta(hours=5)) == 0
    assert 4 * recovery.LEASE + 7 * recovery.BACKOFF < recovery.REPEAT_WITHIN  # all of it fits in one day
    c = session_client(a.holder("it_ops").user)
    rows = body(get(c, "/admin/jobs", {"state": "FAILED"}))["items"]
    assert str(run.pk) in {x["job_id"] for x in rows} and len(rows) == 4
    assert not body(get(c, "/admin/jobs", {"state": "QUEUED"}))["items"]
    parts = {x["subsystem_key"]: x for x in body(get(c, "/admin/health/subsystems"))["items"]}
    assert "HOUSEKEEPING_FAILING" in parts["housekeeping"]["reason_codes"]
    repeat_by(a.holder("it_ops"), run)  # a person, and it dies again: the system does not begin anew
    dead_run(retry_of=run)
    assert recovery.close_dead(lease=ZERO) == 1
    assert recovery.repeat_dead(now=db_now() + timedelta(hours=1)) == 0


def repeat_by(who: Who, run: JobRun) -> None:
    with unit_of_work(who.caller.context()) as uow:
        retry.create_repeat(uow, run, requested_by=who.user.pk, reason="synthetic")


@pytest.mark.parametrize("nth", [1, 2, 3])
def test_rev1295_a_repeat_by_a_person_counts_towards_the_three(nth: int) -> None:
    """Our reading, not on the card: whoever repeats, four runs in a row are all, and the pauses go on."""
    run, by_system, who = dead_run(), [], a.holder("it_ops")
    for repeat in (1, 2, 3):
        assert recovery.close_dead(lease=ZERO) == 1
        run.refresh_from_db()
        if repeat == nth:
            repeat_by(who, run)
        else:
            due = recovery.BACKOFF * 2 ** (repeat - 1)
            assert recovery.repeat_dead(now=db_now() + due - timedelta(minutes=1)) == 0
            assert recovery.repeat_dead(now=db_now() + due + timedelta(minutes=1)) == 1
            by_system.append(repeat)
        run = dead_run(retry_of=run)
        assert run.requested_by_id == (who.user.pk if repeat == nth else None)
    assert recovery.close_dead(lease=ZERO) == 1
    assert len(by_system) == 2 and JobRun.objects.count() == 4
    assert recovery.repeat_dead(now=db_now() + timedelta(hours=1)) == 0


def test_a_later_run_of_the_type_makes_the_repeat_needless() -> None:
    dead_run()
    assert recovery.close_dead(lease=ZERO) == 1
    jobs.run_job(SWEEP)
    assert recovery.repeat_dead(now=db_now() + timedelta(hours=1)) == 0


def test_an_ordinary_failure_is_not_repeated_by_the_system() -> None:
    jobs.finish(dead_run().pk, ok=False, error_code="JOB_FAILED")
    assert recovery.repeat_dead(now=db_now() + timedelta(hours=1)) == 0


def test_a_requested_stop_of_a_dead_run_ends_as_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    run, who = dead_run(), a.holder("it_ops")
    jobs.request_cancel(who.caller, run.pk, reason="synthetic")
    assert recovery.close_dead(lease=ZERO) == 1
    run.refresh_from_db()
    assert run.state == "CANCELLED" and recovery.repeat_dead(now=db_now() + timedelta(hours=1)) == 0


def test_a_run_whose_process_died_before_the_start_is_taken(monkeypatch: pytest.MonkeyPatch) -> None:
    run = jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-orphan")
    assert retry.run_queued_retries()["picked"] == 0  # its own process may be about to start it
    later = db_now() + retry.ORPHAN_AFTER + timedelta(minutes=1)
    monkeypatch.setattr(retry, "db_now", lambda: later)
    assert retry.run_queued_retries() == {"picked": 1, "failed": 0}
    run.refresh_from_db()
    assert run.state == "SUCCEEDED"


def test_jobs_of_other_modules_and_protected_jobs_are_not_touched() -> None:
    others = JobDefinition.objects.exclude(job_type__in=jobs.HOUSEKEEPING_TYPES).values_list("pk", flat=True)
    runs = [dead_run(t) for t in others]
    assert len(runs) >= 4 and recovery.close_dead(lease=ZERO) == 0
    assert set(JobRun.objects.values_list("state", flat=True)) == {"RUNNING"}


def test_a_late_process_does_not_change_a_closed_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """It lost its connection, so its lock, and comes back after the sweep."""
    run = jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-late")

    def slow() -> int:
        monkeypatch.setattr(liveness, "owned", lambda *_a, **_k: set())
        assert recovery.close_dead(lease=ZERO) == 1
        return 0

    monkeypatch.setattr(jobs, "_housekeeping", lambda: {SWEEP: slow})
    done = jobs.execute_housekeeping(run)
    assert (done.state, done.error_code) == ("FAILED", "RUN_STALE")
    assert changes(run.pk, "platform.ops.job.changed") == ["QUEUED", "RUNNING", "FAILED"]


def lose_the_session() -> None:
    """The server ends the session inside a transaction; Django opens another one afterwards."""
    with pytest.raises(OperationalError), transaction.atomic(), connection.cursor() as cur:
        cur.execute("SELECT pg_terminate_backend(pg_backend_pid())")


def test_a_run_that_lost_its_session_is_protected_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1193: the process lives, its lock went with the session; the next checkpoint takes it again."""
    run = jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-session")
    seen: list[bool] = []

    def batch() -> int:
        seen.append(run.pk in liveness.owned(liveness.JOB_RUN, [run.pk]))
        if len(seen) == 1:
            lose_the_session()
            assert not liveness.owned(liveness.JOB_RUN, [run.pk])
            return 1
        assert run_concurrently(lambda _i: recovery.close_dead(lease=ZERO), 2) == [0, 0]
        return 0

    monkeypatch.setattr(jobs, "_housekeeping", lambda: {SWEEP: batch})
    done = jobs.execute_housekeeping(run)
    assert seen == [True, True] and done.state == "SUCCEEDED"
    assert not liveness.owned(liveness.JOB_RUN, [run.pk])  # given back once, not held twice


def test_a_runner_that_lost_its_session_is_not_reported_as_lost() -> None:
    with heartbeat.heartbeat("run_housekeeping") as beat:
        lose_the_session()
        beat()
        later = db_now() + timedelta(hours=1)
        state = next(s for s in heartbeat.runner_states(now=later) if s.runner_key == "run_housekeeping")
        assert state.slow and not state.lost


def test_one_dead_run_that_cannot_be_closed_does_not_stop_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1192"""
    bad, good = dead_run(), dead_run()
    real = jobs._set

    def broken(uow: Any, run: JobRun, *args: Any, **kw: Any) -> Any:
        if run.pk == bad.pk:
            raise RuntimeError("synthetic")
        return real(uow, run, *args, **kw)

    monkeypatch.setattr(jobs, "_set", broken)
    monkeypatch.setattr(recovery.close_rows, "__kwdefaults__", {"lease": ZERO})
    stats = recovery.run_pass()
    assert (stats["stale_closed"], stats["failed"]) == (1, 1)
    good.refresh_from_db()
    bad.refresh_from_db()
    assert (good.state, bad.state) == ("FAILED", "RUNNING")
    with pytest.raises(CommandError):
        call_command("run_housekeeping", "--queued")


# ---------------------------------------------------------------------------------------------- simulations
@pytest.fixture
def simulated(monkeypatch: pytest.MonkeyPatch) -> RuleSimulation:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    who = w.people().author
    rule = w.new_rule(who)
    rev = w.submitted(who, rule)
    return simulation.request_simulation(who.caller, rule.pk, rev.pk, expected_version=rev.row_version)


@pytest.mark.parametrize("killed", [False, True])
def test_a_simulation_slow_or_killed(simulated: RuleSimulation, killed: bool) -> None:
    s = simulated
    with process("manage.py", "run_rule_simulations") as p:
        with held_up("platform_rule_golden_case"):
            until(waits_for_table)
            s.refresh_from_db()
            assert s.state == "RUNNING" and simulation.fail_stale(lease=ZERO) == 0
            if killed:
                kill(p)
        assert killed or p.wait(timeout=WAIT_S) == 0
    until(lock_free(liveness.SIMULATION, s.pk))
    closed = run_concurrently(lambda _i: simulation.fail_stale(lease=ZERO), 3)
    s.refresh_from_db()
    if killed:
        assert (s.state, s.error_code) == ("FAILED", "RUN_STALE") and sorted(closed) == [0, 0, 1]
        assert simulation.run_queued()["picked"] == 0  # the person asks again
    else:
        assert s.state == "SUCCEEDED" and closed == [0, 0, 0]
    base = "platform.rule_simulation"
    names = list(
        OutboxEvent.objects.filter(aggregate_id=str(s.pk)).order_by("id").values_list("event_type", flat=True)
    )
    assert names == [f"{base}.requested", f"{base}.started", f"{base}.finished"]


# ------------------------------------------------------------------------------------------------ questions
@pytest.fixture
def aw(monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


def test_a_killed_question_is_ended_paid_once_and_never_sent_again(aw: AiWorld) -> None:
    with running(aw, say("x")) as p:
        r = ask(aw.seer, QUESTION)
        with process("-m", "platform_core.tests.phase11_runner_process", "question") as proc:
            ready(proc)
            r.refresh_from_db()
            assert r.state == "RUNNING"
            assert runner.sweep(lease=ZERO) == 0  # slow, but alive
            kill(proc)
        until(lock_free(liveness.AI_REQUEST, r.pk))
        assert runner.sweep() == 0  # inside the lease
        assert sorted(run_concurrently(lambda _i: runner.sweep(lease=ZERO), 4)) == [0, 0, 0, 1]
        assert runner.run_queued()["picked"] == 0 and not p.messages
    r.refresh_from_db()
    assert (r.state, r.error_code, r.charged_amount) == ("FAILED", "RUN_STALE", r.reserved_amount)
    row = AiUsage.objects.get()
    assert row.reserved_amount == 0 and row.spent_amount == r.charged_amount and row.failed_count == 1
    assert changes(r.pk, "platform.ai_request.finished") == ["FAILED"]


def test_a_slow_question_ends_by_itself(aw: AiWorld) -> None:
    swept: list[Any] = []

    def slow(_m: Any) -> Any:  # another connection sweeps while the provider works
        swept.extend(run_concurrently(lambda _i: runner.sweep(lease=ZERO), 2))
        return a.use("order_lookup", order=aw.order.order_no)

    with running(aw, slow, say("آماده [1]")):
        r = a.answered(aw.seer, f"وضعیت سفارش {aw.order.order_no}")
    assert swept == [0, 0] and r.state == "ANSWERED"
    assert changes(r.pk, "platform.ai_request.finished") == ["ANSWERED"]


def test_one_question_that_cannot_start_does_not_stop_the_next(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    with running(aw, say("x")):
        first, second = ask(aw.seer, QUESTION), ask(aw.blind, QUESTION)
        real = runner._start

        def broken(pk: uuid.UUID) -> Any:
            if pk == first.pk:
                raise RuntimeError("synthetic")
            return real(pk)

        monkeypatch.setattr(runner, "_start", broken)
        assert (runner.run_queued()["failed"], runner.run_queued()["picked"]) == (1, 0)
    second.refresh_from_db()
    assert second.state == "REFUSED"


def test_the_runners_are_harmless_while_the_assistant_is_off() -> None:
    before = (OutboxEvent.objects.count(), AuditEvent.objects.count())
    env = environment(HTTPS_PROXY="http://127.0.0.1:9", HTTP_PROXY="http://127.0.0.1:9")
    for name in ("run_ai_requests", "run_ai_retention"):
        done = subprocess.run(
            [sys.executable, "manage.py", name],
            cwd=BACKEND,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr[-800:]
        assert not any(json.loads(done.stdout.splitlines()[-1]).values())
    assert (OutboxEvent.objects.count(), AuditEvent.objects.count()) == before


# ------------------------------------------------------------------------------------------------ retention
def old_texts(aw: AiWorld, monkeypatch: pytest.MonkeyPatch, n: int) -> None:
    for i in range(n):
        ask((aw.seer, aw.blind, aw.plain)[i % 3], QUESTION, confirm=False)
    monkeypatch.setattr(retention, "db_now", lambda using="default": db_now(using) + timedelta(days=91))


def test_retention_goes_on_after_a_crash(aw: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    with running(aw, say("x")):
        old_texts(aw, monkeypatch, 5)
    assert retention.overdue() == 5
    assert assistant_verdict(assistant_health(now=db_now() + timedelta(days=91))) == ["AI_TEXTS_OVERDUE"]
    with process("-m", "platform_core.tests.phase11_runner_process", "retention") as proc:
        ready(proc)
        kill(proc)
    left = AiRequest.objects.filter(text_deleted_at__isnull=True)
    until(lambda: left.count() == 3)  # the first batch is done, the second one was rolled back as a whole
    assert not left.exclude(state="NEEDS_CONFIRMATION").exists()
    stats = run_concurrently(lambda _i: retention.purge_all(), 3)
    assert not [s for s in stats if isinstance(s, BaseException)], stats
    assert sum(s["questions"] for s in stats) == 3
    assert not left.exists() and not AiConversation.objects.filter(title_ciphertext__isnull=False).exists()
    assert retention.overdue() == 0
    purged = OutboxEvent.objects.filter(event_type="platform.ai_retention.purged")
    assert sum(e.payload["question_count"] for e in purged) == 5
    assert OutboxEvent.objects.filter(event_type="platform.ai_request.cancelled").count() == 5
    assert OutboxEvent.objects.filter(event_type="platform.ai_conversation.archived").count() == 5


def test_retention_runs_while_the_assistant_is_stopped(aw: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    with running(aw, say("x")):
        old_texts(aw, monkeypatch, 1)
    gateway.disable(aw.owner.caller, reason="synthetic stop")
    call_command("run_ai_retention")
    assert not AiRequest.objects.filter(text_deleted_at__isnull=True).exists()


def test_a_question_that_cannot_be_closed_does_not_stop_the_deletion(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-1192: the dead question stays and is counted, the old text goes, and the command says so."""
    with running(aw, say("x")):
        dead = ask(aw.seer, QUESTION)
        assert runner._start(dead.pk) is not None  # and nobody goes on with it
        old = ask(aw.blind, QUESTION, confirm=False)
        real = runner._close

        def broken(ctx: Any, pk: uuid.UUID, *args: Any, **kw: Any) -> Any:
            if pk == dead.pk:
                raise RuntimeError("synthetic")
            return real(ctx, pk, *args, **kw)

        monkeypatch.setattr(runner, "_close", broken)
        for module in (runner, retention):
            monkeypatch.setattr(module, "db_now", lambda using="default": db_now(using) + timedelta(days=91))
        with pytest.raises(CommandError):
            call_command("run_ai_retention")
        old.refresh_from_db()
        dead.refresh_from_db()
        assert old.text_deleted_at is not None and (dead.state, dead.text_deleted_at) == ("RUNNING", None)
        monkeypatch.setattr(runner, "_close", real)
        call_command("run_ai_retention")  # the next pass closes it and deletes its text
    dead.refresh_from_db()
    assert dead.state == "FAILED" and dead.text_deleted_at is not None


def test_a_text_is_overdue_only_after_the_grace(aw: AiWorld) -> None:
    with running(aw, say("x")):
        ask(aw.seer, QUESTION, confirm=False)
    day_90 = db_now() + timedelta(days=90)
    assert retention.overdue(now=day_90 + timedelta(hours=2)) == 0
    assert retention.overdue(now=day_90 + timedelta(hours=4)) == 1


# --------------------------------------------------------------------------------------------------- timers
NEW_UNITS = {
    "aleekhan-rule-simulations": "run_rule_simulations",
    "aleekhan-ai-requests": "run_ai_requests",
    "aleekhan-ai-retention": "run_ai_retention",
    "aleekhan-housekeeping-queued": "run_housekeeping --queued",
    "aleekhan-housekeeping": "run_housekeeping --all",
    "aleekhan-dxf-extractions": "run_dxf_extractions",
    "aleekhan-job-status": "job_status --json --fail-on warn",
    "aleekhan-outbox-status": "outbox_status --json --fail-on warn",
}


@pytest.mark.parametrize(("unit", "command"), NEW_UNITS.items())
def test_every_unit_starts_a_real_command_and_stops_no_running_job(unit: str, command: str) -> None:
    service = (UNITS / f"{unit}.service").read_text(encoding="utf-8")
    timer = (UNITS / f"{unit}.timer").read_text(encoding="utf-8")
    assert f"ExecStart=/opt/aleekhan/.venv/bin/python manage.py {command}\n" in service
    name, *options = command.split()
    load_command_class(get_commands()[name], name).create_parser("manage.py", name).parse_args(options)
    assert "Type=oneshot" in service and "TimeoutStartSec=infinity" in service
    limits = r"^(MemoryMax|CPUQuota|RuntimeMaxSec|TimeoutSec|WatchdogSec|TasksMax|Environment)="
    assert not re.search(limits, service, re.M)  # nothing ends a run by force (DEC-024); no value in the file
    assert f"Unit={unit}.service" in timer and re.search(r"^(OnUnitInactiveSec|OnCalendar)=", timer, re.M)


def test_runners_without_a_unit_are_known() -> None:
    started = " ".join(p.read_text(encoding="utf-8") for p in UNITS.glob("*.service"))
    keys = {k.removesuffix("_queued") for k in heartbeat.RUNNERS}
    # REV-1191: every runner with a window has a unit, so `job_status --fail-on warn` can reach exit 0;
    # the BOM reader has no window, a person starts it
    missing = {k for k in keys if k not in started}
    assert missing == {"bom_import_dry_run"} and heartbeat.RUNNERS["bom_import_dry_run"].silence is None
