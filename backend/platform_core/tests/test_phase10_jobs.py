"""PHASE_10 / 10.6 the scheduled jobs on PostgreSQL: approved pay changes on their start day, certificates and
quotes after their last valid day. Due days and the Tehran day boundary, two runs at once, a failing record
among good ones, a crash and its retry, waiting times, job status, and a search of audit, events, job rows,
logs and output for a value or a name. SYNTHETIC data only."""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import logging
import os
import subprocess
import uuid
from collections.abc import Callable
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.functions import Now

from platform_core.costing import p10common, quotes
from platform_core.costing.models import Quote, QuoteRevision
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.hr import pay, skills, vault
from platform_core.hr.models import Certificate, PayAccessLog, PayChangeDecision, PayChangeRequest, PayRecord
from platform_core.jobs import phase10, service
from platform_core.jobs.models import JobDefinition, JobRun
from platform_core.jobs.sweeps import PHASE10_TYPES, RECORD_FAILED, Sweep, SweepIncomplete
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.ops import monitoring
from platform_core.product_identity.jalali import TEHRAN
from platform_core.tests import phase06_world
from platform_core.tests import phase10_world as w
from platform_core.tests.threads import run_concurrently

pytestmark = pytest.mark.django_db
tx = pytest.mark.django_db(transaction=True)
PAY, CERTIFICATE, QUOTE = PHASE10_TYPES
VALUE = "987654321.1234"  # SYNTHETIC pay value and price, easy to find when it leaks
NAME = "نام ساختگی محرمانه"
SECRET = "synthetic secret 987654"
DAY = dt.timedelta(days=1)
SCRIPT = Path(__file__).resolve().parents[3] / "ops" / "jobs" / "run_phase10_jobs.sh"


# ---------------------------------------------------------------------------------------------- due records
def due_pay(start: dt.date) -> PayChangeRequest:
    """An approved request that has not taken effect."""
    return f.approved_pay_request(f5.member(display_label=f"{NAME} {uuid.uuid4().hex[:6]}"), start, VALUE)


def certificate(last_day: dt.date) -> Certificate:
    row: Certificate = Certificate.objects.create(
        member=f5.member(display_label=f"{NAME} {uuid.uuid4().hex[:6]}"),
        resource_class=f5.resource_class(),
        title=SECRET,
        issued_on=f.D0,
        valid_until=last_day,
    )
    return row


def issued(last_day: dt.date) -> QuoteRevision:
    """An issued offer; the guards refuse a past day, so they are off to let time pass."""
    rev = f.quote_revision(f.reviewed_estimate(), unit_price_rial=VALUE, margin_basis=SECRET)
    f.review(rev)
    f.issue(rev)
    with transaction.atomic(), w.unguarded() as cur:
        cur.execute("UPDATE costing_quote_revision SET valid_until = %s WHERE id = %s", [last_day, rev.pk])
    rev.refresh_from_db()
    return rev


def state(row: Any) -> str:
    row.refresh_from_db()
    return str(row.stage if isinstance(row, PayChangeRequest) else row.status)


def clock(monkeypatch: pytest.MonkeyPatch, now: dt.datetime) -> None:
    """The time of the jobs; the guards of the database keep the real one."""
    monkeypatch.setattr(phase10, "db_now", lambda *_: now)


def results() -> dict[str, str]:
    return {k: r["result"] for k, r in phase10.run_due().items()}


def runs(job_type: str) -> list[tuple[str, str]]:
    return list(
        JobRun.objects.filter(job_type_id=job_type)
        .order_by("queued_at", "id")
        .values_list("state", "error_code")
    )


# ------------------------------------------------------------------------------------------------ due days
def test_due_today_tomorrow_and_long_overdue() -> None:
    today = p10common.today()
    pays = [due_pay(d) for d in (today, today + DAY, f.D0)]
    certificates = [certificate(d) for d in (today, today - DAY, f.D0 + DAY)]
    offers = [issued(d) for d in (today, today - DAY, f.D0 + DAY)]
    assert {k: j.pending for k, j in phase10.health().items()} == {PAY: 2, CERTIFICATE: 2, QUOTE: 2}
    assert results() == dict.fromkeys(PHASE10_TYPES, "SUCCEEDED")
    assert [state(r) for r in pays] == ["EFFECTIVE", "APPROVED", "EFFECTIVE"]
    # the last valid day itself still counts
    assert [state(c) for c in certificates] == ["VALID", "EXPIRED", "EXPIRED"]
    assert [state(r) for r in offers] == ["ISSUED", "EXPIRED", "EXPIRED"]
    # a late run keeps the start date of the request
    assert set(PayRecord.objects.values_list("effective_from", flat=True)) == {today, f.D0}
    assert results() == dict.fromkeys(PHASE10_TYPES, "NOTHING_DUE")
    assert JobRun.objects.count() == 3
    # work that becomes due after the run of the day does not wait for tomorrow
    late = due_pay(today)
    assert results() == {PAY: "SUCCEEDED", CERTIFICATE: "NOTHING_DUE", QUOTE: "NOTHING_DUE"}
    assert (state(late), PayRecord.objects.count()) == ("EFFECTIVE", 3)
    f.flush_deferred()


@pytest.mark.parametrize(("second", "done"), [(-1, 0), (0, 1)])
def test_the_day_changes_at_midnight_in_tehran(
    monkeypatch: pytest.MonkeyPatch, second: int, done: int
) -> None:
    day = p10common.today() - 10 * DAY
    midnight = dt.datetime.combine(day, dt.time(), TEHRAN).astimezone(dt.UTC)
    assert midnight.date() == day - DAY and midnight.hour == 20  # still the day before in UTC
    monkeypatch.setattr(p10common, "db_now", lambda *_: midnight + dt.timedelta(seconds=second))
    req, cert, offer = due_pay(day), certificate(day - DAY), issued(day - DAY)
    found = (pay.apply_due_pay(), skills.expire_certificates(), quotes.quote_sweep().run())
    assert found == (done,) * 3
    expected = ("EFFECTIVE", "EXPIRED", "EXPIRED") if done else ("APPROVED", "VALID", "ISSUED")
    assert (state(req), state(cert), state(offer)) == expected


def test_a_job_that_ran_yesterday_runs_again_after_midnight_in_tehran() -> None:
    assert set(results().values()) == {"SUCCEEDED"}
    now = db_now()
    tomorrow = dt.datetime.combine(now.astimezone(TEHRAN).date() + DAY, dt.time(), TEHRAN)
    before, after = tomorrow - dt.timedelta(seconds=1), tomorrow
    assert [phase10.health(now=t)[PAY].done_today for t in (now, before, after)] == [True, True, False]


def test_missed_changes_of_one_person_take_effect_in_the_order_of_their_start() -> None:
    member = f5.member()
    # approved in the wrong order
    reqs = [f.approved_pay_request(member, f.D0 + n * DAY) for n in (40, 1, 20)]
    assert results()[PAY] == "SUCCEEDED"
    found = PayRecord.objects.filter(member=member).order_by("effective_from")
    assert [r.source_request_id for r in found] == [reqs[1].pk, reqs[2].pk, reqs[0].pk]
    assert {state(r) for r in reqs} == {"EFFECTIVE"}


# ------------------------------------------------------------------------------------------- two at once
@tx
@pytest.mark.usefixtures("audit_cleanup")
def test_two_runs_at_once_write_everything_once() -> None:
    phase06_world.catalogue()
    past = p10common.today() - DAY
    pays = [due_pay(past) for _ in range(4)]
    certificates = [certificate(past) for _ in range(4)]
    offers = [issued(past) for _ in range(2)]
    for job_type in PHASE10_TYPES:
        done = run_concurrently(lambda _i, j=job_type: service.run_job(j).state, 2)  # type: ignore[misc]
        assert done == ["SUCCEEDED", "SUCCEEDED"], (job_type, done)
    assert {state(r) for r in pays} == {"EFFECTIVE"} and PayRecord.objects.count() == 4
    assert {state(r) for r in (*certificates, *offers)} == {"EXPIRED"}
    events = OutboxEvent.objects.values_list("event_type", flat=True)
    assert list(events).count("hr.certificate.expired") == 4
    assert list(events).count("costing.quote_revision.expired") == 2
    assert AuditEvent.objects.filter(action="hr.pay_record.create").count() == 4


# --------------------------------------------------------------------------------------- one bad record
def break_one(monkeypatch: pytest.MonkeyPatch, job_type: str) -> tuple[list[Any], Callable[[], None]]:
    """Three due records; the first in the order of the sweep fails with a message that quotes data."""
    past = p10common.today() - DAY
    make: Callable[[dt.date], Any] = {PAY: due_pay, CERTIFICATE: certificate, QUOTE: issued}[job_type]
    rows = sorted((make(past) for _ in range(3)), key=lambda r: r.member_id if job_type == PAY else r.pk)
    module, name = {
        PAY: (pay, "_apply_due"), CERTIFICATE: (skills, "write"), QUOTE: (quotes, "_close"),
    }[job_type]  # fmt: skip
    real, bad = getattr(module, name), rows[0]

    def failing(*args: Any, **kw: Any) -> Any:
        if bad.member_id in args if job_type == PAY else any(getattr(a, "pk", None) == bad.pk for a in args):
            raise RuntimeError(f"synthetic failure {VALUE} {NAME}")
        return real(*args, **kw)

    monkeypatch.setattr(module, name, failing)
    return rows, lambda: monkeypatch.setattr(module, name, real)


@pytest.mark.parametrize("job_type", PHASE10_TYPES)
def test_a_failing_record_waits_alone_and_stays_visible(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, job_type: str
) -> None:
    monkeypatch.setattr(Sweep, "__init__", _small_pages(Sweep.__init__))
    rows, repair = break_one(monkeypatch, job_type)
    done, open_ = ("EFFECTIVE", "APPROVED") if job_type == PAY else ("EXPIRED", None)
    open_ = open_ or ("VALID" if job_type == CERTIFICATE else "ISSUED")
    code = "PAY_SWEEP_INCOMPLETE" if job_type == PAY else "SWEEP_INCOMPLETE"
    first = phase10.run_due()
    assert first[job_type] == {"result": "FAILED", "error_code": code}
    assert {r["result"] for k, r in first.items() if k != job_type} == {"SUCCEEDED"}
    assert [state(r) for r in rows] == [open_, done, done]  # also those of later pages
    key = str(rows[0].member_id if job_type == PAY else rows[0].pk)
    assert key in caplog.text and "RuntimeError" in caplog.text
    assert VALUE not in caplog.text and NAME not in caplog.text
    tried = AuditEvent.objects.filter(action=RECORD_FAILED)
    assert [(r.resource_id, r.outcome, (r.after or {})["error"]) for r in tried.all()] == [
        (key, "FAILED", "RuntimeError")
    ]

    job = phase10.health()[job_type]
    assert (job.pending, job.failing, job.waiting, job.failed_attempts, job.done_today) == (1, 1, 1, 0, False)
    at = job.next_attempt_at
    assert at is not None
    clock(monkeypatch, at - dt.timedelta(seconds=1))
    assert results()[job_type] == "WAITING_FOR_RETRY"
    # REV-1281: a healthy record that becomes due meanwhile is handled at the next pass, the other still waits
    make: Callable[[dt.date], Any] = {PAY: due_pay, CERTIFICATE: certificate, QUOTE: issued}[job_type]
    late = make(p10common.today() - DAY)
    assert results()[job_type] == "FAILED"  # the failure stays visible
    assert (state(late), state(rows[0]), tried.count()) == (done, open_, 1)
    assert phase10.health()[job_type].next_attempt_at == at
    assert results()[job_type] == "WAITING_FOR_RETRY"

    clock(monkeypatch, at)
    assert results()[job_type] == "FAILED"  # tried again, still broken
    assert tried.count() == 2
    again = phase10.health()[job_type]
    assert again.next_attempt_at is not None
    repair()
    clock(monkeypatch, again.next_attempt_at)
    assert results()[job_type] == "SUCCEEDED"
    assert {state(r) for r in (*rows, late)} == {done}
    health = phase10.health()[job_type]
    assert (health.pending, health.failing, health.next_attempt_at) == (0, 0, None)
    assert runs(job_type) == [("FAILED", code)] * 3 + [("SUCCEEDED", "")]
    if job_type == PAY:
        assert PayRecord.objects.count() == 4


def test_a_later_pay_change_does_not_inherit_the_waiting_time(monkeypatch: pytest.MonkeyPatch) -> None:
    rows, repair = break_one(monkeypatch, PAY)
    assert results()[PAY] == "FAILED"
    repair()
    call_command("run_housekeeping", PAY, stdout=StringIO())  # by hand, without the waiting time
    assert state(rows[0]) == "EFFECTIVE"
    later = f.approved_pay_request(rows[0].member, p10common.today(), VALUE)
    assert (phase10.health()[PAY].pending, phase10.health()[PAY].failing) == (1, 0)
    assert (results()[PAY], state(later)) == ("SUCCEEDED", "EFFECTIVE")


def test_the_waiting_time_of_a_record_doubles_up_to_its_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    break_one(monkeypatch, PAY)
    minutes = []
    for _ in range(8):
        assert service.run_job(PAY).state == "FAILED"  # every due record is tried
        last = AuditEvent.objects.filter(action=RECORD_FAILED).latest("occurred_at").occurred_at
        at = phase10.health()[PAY].next_attempt_at
        assert at is not None
        minutes.append((at - last).total_seconds() / 60)
    assert minutes == [5, 10, 20, 40, 80, 160, 240, 240]


def test_a_run_that_stops_at_its_limit_of_pages_reports_its_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1284"""
    monkeypatch.setattr(Sweep, "__init__", _small_pages(Sweep.__init__))
    break_one(monkeypatch, PAY)
    run = service.run_job(PAY, max_batches=3)
    assert (run.state, run.error_code) == ("FAILED", "PAY_SWEEP_INCOMPLETE")
    assert phase10.health()[PAY].pending == 1


def test_a_cancelled_run_does_not_hide_an_open_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1283 a: with a success on the day before, only this reason is left."""
    break_one(monkeypatch, PAY)
    assert results()[PAY] == "FAILED"
    run = service.enqueue(service._system(), job_type=PAY, task_key=f"syn:{uuid.uuid4()}")
    JobRun.objects.filter(pk=run.pk).update(
        state="CANCELLED",
        cancel_requested_at=Now(),
        cancel_reason="synthetic",
        cancel_requested_by=user(),
        finished_at=Now(),
    )
    health = {j.job_type: j for j in monitoring.housekeeping_health()}
    assert not health[PAY].failing
    assert "PHASE10_JOB_FAILING" in _status()["reasons"]


def test_a_run_that_died_after_a_cancel_request_is_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1283 b"""
    run = service.enqueue(service._system(), job_type=PAY, task_key=f"syn:{uuid.uuid4()}")
    service.start(run.pk)
    JobRun.objects.filter(pk=run.pk).update(
        state="CANCEL_REQUESTED",
        cancel_requested_at=Now(),
        cancel_reason="synthetic",
        cancel_requested_by=user(),
    )
    assert results()[PAY] == "ALREADY_RUNNING"
    later = db_now() + phase10.LEASE + dt.timedelta(minutes=10)
    job = phase10.health(now=later)[PAY]
    assert (job.running, job.stale_running) == (1, 1)
    assert "PHASE10_JOB_STALE" in phase10.verdict(phase10.health(now=later))
    clock(monkeypatch, later)
    results()
    run.refresh_from_db()
    assert (run.state, run.error_code, run.cancel_too_late) == ("FAILED", "RUN_STALE", True)


def test_due_records_without_any_run_since_midnight_are_reported() -> None:
    """REV-1285: a stopped timer shows after an hour, not after 26."""
    results()
    tomorrow = dt.datetime.combine(p10common.today() + DAY, dt.time(), TEHRAN)
    late = tomorrow + phase10.START_WARN
    assert phase10.verdict(phase10.health(now=late)) == []  # nothing is due
    due_pay(p10common.today())
    assert phase10.verdict(phase10.health(now=late - dt.timedelta(seconds=1))) == []
    assert phase10.verdict(phase10.health(now=late)) == ["PHASE10_JOB_NOT_STARTED"]


def _small_pages(real: Any) -> Any:
    def init(self: Sweep, *args: Any, **kw: Any) -> None:
        real(self, *args, **{**kw, "page": 1})

    return init


def test_the_waiting_time_of_a_job_that_fails_as_a_whole() -> None:
    minutes = []
    for _ in range(8):
        run = service.enqueue(service._system(), job_type=PAY, task_key=f"syn:{uuid.uuid4()}")
        service.start(run.pk)
        end = service.finish(run.pk, ok=False, error_code="SYN_FAILED").finished_at
        at = phase10.health()[PAY].next_attempt_at
        assert at is not None and end is not None
        minutes.append((at - end).total_seconds() / 60)
    assert minutes == [5, 10, 20, 40, 80, 160, 240, 240]


def test_a_job_that_cannot_run_stops_no_other_job(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    cert, real = certificate(f.D0 + DAY), service.run_job

    def broken(job_type: str, **kw: Any) -> JobRun:
        if job_type == PAY:
            raise RuntimeError(VALUE)
        return real(job_type, **kw)

    monkeypatch.setattr(service, "run_job", broken)
    with pytest.raises(CommandError, match=PAY):
        call_command("run_phase10_jobs")
    printed = json.loads(capsys.readouterr().out)
    assert printed[PAY] == {"result": "NOT_RUN", "error_code": "JOB_NOT_RUN"}
    assert (printed[CERTIFICATE]["result"], state(cert)) == ("SUCCEEDED", "EXPIRED")


# ------------------------------------------------------------------------------------------------- crash
@tx
@pytest.mark.usefixtures("audit_cleanup")
def test_a_crash_in_the_middle_loses_nothing_and_repeats_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    phase06_world.catalogue()
    past = p10common.today() - DAY
    rows = sorted((due_pay(past) for _ in range(3)), key=lambda r: r.member_id)
    real = PayRecord.objects.create

    def dies(**kw: Any) -> PayRecord:
        real(**kw)
        if kw["member_id"] == rows[1].member_id:
            raise SystemExit  # the process ends inside the transaction of the second person
        return PayRecord.objects.get(source_request=kw["source_request"])

    monkeypatch.setattr(PayRecord.objects, "create", dies)
    with pytest.raises(SystemExit):
        service.run_job(PAY)
    monkeypatch.setattr(PayRecord.objects, "create", real)
    assert [state(r) for r in rows] == ["EFFECTIVE", "APPROVED", "APPROVED"]
    first = PayRecord.objects.get()
    assert runs(PAY) == [("RUNNING", "")]

    assert results()[PAY] == "ALREADY_RUNNING"  # nobody knows yet that it is dead
    started = JobRun.objects.get(job_type_id=PAY).started_at
    assert started is not None
    later = started + phase10.LEASE + dt.timedelta(minutes=10)
    assert phase10.verdict(phase10.health(now=later)) == ["PHASE10_JOB_STALE"]
    clock(monkeypatch, later)
    assert results()[PAY] == "SUCCEEDED"
    assert runs(PAY) == [("FAILED", "RUN_STALE"), ("SUCCEEDED", "")]
    assert {state(r) for r in rows} == {"EFFECTIVE"}
    assert PayRecord.objects.count() == 3 and PayRecord.objects.filter(pk=first.pk).exists()
    assert AuditEvent.objects.filter(action="hr.pay_record.create").count() == 3


def test_a_slow_run_that_was_closed_as_dead_ends_without_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow() -> int:
        run = JobRun.objects.get(job_type_id=PAY)
        assert service.finish_stale(run.pk, started_before=db_now() + DAY, error_code="RUN_STALE")
        return 0

    real = service._housekeeping
    monkeypatch.setattr(service, "_housekeeping", lambda: {**real(), PAY: slow})
    run = service.run_job(PAY)
    assert (run.state, run.error_code) == ("FAILED", "RUN_STALE")


# ------------------------------------------------------------------------------------------- job status
def _status() -> dict[str, Any]:
    out = StringIO()
    call_command("job_status", "--json", stdout=out)
    body: dict[str, Any] = json.loads(out.getvalue())
    return body


def test_job_status_shows_the_jobs_and_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    assert set(PHASE10_TYPES) <= set(service.HOUSEKEEPING_TYPES)
    before = {j["job_type"]: j for j in _status()["jobs"]}
    assert all(before[t]["overdue"] and before[t]["last_state"] is None for t in PHASE10_TYPES)
    _rows, repair = break_one(monkeypatch, PAY)
    phase10.run_due()
    body = _status()
    jobs = {j["job_type"]: j for j in body["jobs"]}
    assert (jobs[PAY]["failing"], jobs[PAY]["last_error_code"]) == (True, "PAY_SWEEP_INCOMPLETE")
    assert not (jobs[QUOTE]["failing"] or jobs[QUOTE]["overdue"])
    assert {"HOUSEKEEPING_FAILING", "PHASE10_JOB_FAILING"} <= set(body["reasons"])
    assert body["phase10_jobs"][PAY]["pending"] == 1 and body["phase10_jobs"][PAY]["failing"] == 1
    out = StringIO()
    call_command("job_status", stdout=out)
    assert f"phase10 {PAY}: pending=1" in out.getvalue()
    with pytest.raises(CommandError):
        call_command("job_status", "--fail-on", "warn", stdout=StringIO())
    repair()
    call_command("run_housekeeping", PAY, stdout=StringIO())  # by hand, without the waiting time
    health = {j.job_type: j for j in monitoring.housekeeping_health()}
    assert not (health[PAY].failing or health[PAY].overdue)
    assert phase10.health()[PAY].failing == 0


def test_the_status_option_runs_nothing(capsys: Any) -> None:
    due_pay(f.D0)
    call_command("run_phase10_jobs", "--status")
    assert json.loads(capsys.readouterr().out)[PAY]["pending"] == 1
    assert not JobRun.objects.exists() and not PayRecord.objects.exists()


def test_the_script_takes_one_pass_at_a_time_and_no_other_argument(tmp_path: Path) -> None:
    env = {**os.environ, "PYTHON": "/bin/echo", "ALEEKHAN_LOCK_DIR": str(tmp_path)}

    def script(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(SCRIPT), *args], env=env, capture_output=True, text=True, check=False)

    assert script("--all").returncode == 2
    assert script().stdout.strip() == "manage.py run_phase10_jobs"
    with open(tmp_path / "aleekhan-phase10-jobs.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        busy = script()
        assert (busy.returncode, json.loads(busy.stdout)) == (0, {"skipped": "PASS_ALREADY_RUNNING"})
        assert script("--status").stdout.strip() == "manage.py run_phase10_jobs --status"


# --------------------------------------------------------------------------------- privacy and the system
def test_no_value_and_no_name_in_audit_events_job_rows_logs_and_output(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, capsys: Any
) -> None:
    caplog.set_level(logging.DEBUG, logger="platform_core")
    past = p10common.today() - DAY
    certificate(past)
    issued(past)
    seen_audit = set(AuditEvent.objects.values_list("pk", flat=True))
    seen_events = set(OutboxEvent.objects.values_list("pk", flat=True))
    break_one(monkeypatch, PAY)
    with pytest.raises(CommandError) as info:
        call_command("run_phase10_jobs")
    call_command("run_phase10_jobs", "--status")
    call_command("job_status")
    call_command("job_status", "--json")
    audit = list(AuditEvent.objects.exclude(pk__in=seen_audit).values())
    events = list(OutboxEvent.objects.exclude(pk__in=seen_events).values())
    text = " ".join(
        [
            str(audit),
            str(events),
            str(list(JobRun.objects.values())),
            str(info.value),
            caplog.text,
            *capsys.readouterr(),
        ]
    )
    assert len(audit) > 6 and len(events) > 6 and PAY in text
    for leak in (VALUE, "987654321", NAME, SECRET):
        assert leak not in text
    # nothing about pay goes to the outbox but the state of the job itself
    assert {e["event_type"] for e in events} == {
        "platform.ops.job.changed",
        "hr.certificate.expired",
        "costing.quote_revision.expired",
    }
    assert {a["actor_type"] for a in audit} == {"SYSTEM"} and {a["actor_id"] for a in audit} == {None}


def test_the_system_decides_nothing_and_reads_no_pay(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_reading(*_a: Any, **_kw: Any) -> None:
        raise AssertionError("the sweep decrypts nothing")

    monkeypatch.setattr(vault, "unseal", no_reading)
    waiting = [f.pay_request() for _ in range(5)]
    for req, stages in zip(waiting[1:4], (0, 1, 2), strict=True):
        f.submit_pay(req)
        for stage in ("PERFORMANCE_REVIEW", "HR_REVIEW")[:stages]:
            f.pay_decision(req, stage)
    PayChangeRequest.objects.filter(pk=waiting[4].pk).update(stage="WITHDRAWN")
    rejected = f.pay_request()
    f.submit_pay(rejected)
    f.pay_decision(rejected, "PERFORMANCE_REVIEW", decision="REJECT")
    before = [state(r) for r in (*waiting, rejected)]
    assert before == [
        "DRAFT", "PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL", "WITHDRAWN", "REJECTED",
    ]  # fmt: skip
    approved = due_pay(f.D0)
    offer = f.quote_revision(f.reviewed_estimate(), valid_until=f.D0)  # a draft with a past day
    revoked = certificate(f.D0 + DAY)
    Certificate.objects.filter(pk=revoked.pk).update(
        status="REVOKED", revoked_by=user(), revoked_at=db_now(), revoke_reason="synthetic"
    )
    assert set(results().values()) == {"SUCCEEDED"}
    assert [state(r) for r in (*waiting, rejected)] == before
    assert (state(approved), state(offer), state(revoked)) == ("EFFECTIVE", "DRAFT", "REVOKED")
    record = PayRecord.objects.get()
    last = PayChangeDecision.objects.get(request=approved, stage="MANAGEMENT_APPROVAL")
    assert record.created_by_id == last.decided_by_id  # the last approver, not the system
    assert bytes(record.salary_value_encrypted) == bytes(approved.proposed_salary_value_encrypted)
    assert not PayAccessLog.objects.exists()


def test_an_expired_offer_moves_the_version_of_its_quote() -> None:
    rev = issued(p10common.today() - DAY)
    before = Quote.objects.get(pk=rev.quote_id).row_version
    assert quotes.quote_sweep().run() == 1
    rev.refresh_from_db()
    assert (rev.status, rev.close_reason, rev.updated_by_id) == ("EXPIRED", "", None)
    assert rev.closed_at is not None
    assert Quote.objects.get(pk=rev.quote_id).row_version == before + 1


def test_a_sweep_reports_its_failures_only_at_the_end() -> None:
    assert issubclass(pay.PaySweepIncomplete, SweepIncomplete)
    exc = pay.PaySweepIncomplete(2, (uuid.uuid4(),))
    assert str(exc) == "2 rows written, 1 records failed"


# --------------------------------------------------------------------------------------------- migration
@tx
@pytest.mark.usefixtures("audit_cleanup")
def test_the_job_types_go_and_come_back_with_1006() -> None:
    phase06_world.catalogue()

    def migrate(name: str) -> None:
        ex = MigrationExecutor(connection)
        ex.migrate([("platform_core", name)])

    def types() -> set[str]:
        return set(JobDefinition.objects.values_list("job_type", flat=True))

    full = types()
    run = service.run_job(PAY)
    other = service.run_job("session_expiry_sweep")
    try:
        migrate("1005_phase10_labour_overhead")
        assert types() == full - set(PHASE10_TYPES)
        assert set(JobRun.objects.values_list("pk", flat=True)) == {other.pk}
        assert AuditEvent.objects.filter(resource_id=str(run.pk)).exists()
        assert {j.job_type for j in monitoring.housekeeping_health()}.isdisjoint(PHASE10_TYPES)
        assert set(results().values()) == {"NOT_RUN"}
    finally:
        migrate("1009_phase10_inactive_member_pay")  # the head
    assert types() == full
    assert service.run_job(PAY).state == "SUCCEEDED"
