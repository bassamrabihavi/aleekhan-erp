"""PHASE_03 / 03.7 Security & Ops regressions. Synthetic drawings / events only.

* Job monitoring of the DXF extraction runner (``ops.monitoring.dxf_extraction_health``): counts and ages in
  ``outbox_status`` / ``job_status`` (``dxf_extraction``), reasons ``DXF_RUN_STALE`` and ``DXF_QUEUE_BACKLOG``
  (warn), failures of the last 24 h and runs an approver may re-queue (DEC-073 (a) PROVISIONAL); nothing but
  counts, ages and times is printed (no artifact name, hash or text).
* Outbox monitoring of the PHASE_03 consumer: a dead-lettered tool-location projection event (REV-0337) is
  ``critical`` (``DEAD_LETTER_PRESENT``), counted in its event family and leaves one open compensation record;
  the PHASE_03 families are listed when idle.
* REV-0362: reversing migration 0038 is refused once a second attempt exists (the old three-column input key
  would be violated; never a silent delete) and the database stays at 0038 (the test steps down to 0038
  first, so it holds whatever migrations follow); it succeeds - rows kept - when
  only first attempts exist.
"""

from __future__ import annotations

import io
import json
from datetime import timedelta
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection
from django.db.models.functions import Now

from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import db_now
from platform_core.engineering import dxf, dxf_jobs
from platform_core.engineering.models import DxfExtractionRun
from platform_core.ops.monitoring import (
    DXF_QUEUE_BACKLOG_WARN,
    dxf_extraction_health,
    dxf_extraction_verdict,
    outbox_snapshot,
)

from .test_phase03_engine_services import drawing, dxf_revision, loader_for

FAST = dxf_jobs.RunnerPolicy(base=timedelta(milliseconds=1), cap=timedelta(milliseconds=2))
SYN_NAME = "syn-ops-ساختگی-drawing.dxf"


def _json(cmd: str, *args: str) -> dict[str, Any]:
    out = io.StringIO()
    call_command(cmd, "--json", *args, stdout=out)
    body: dict[str, Any] = json.loads(out.getvalue())
    return body


def _queued(who: Who, data: bytes) -> DxfExtractionRun:
    art = dxf.register_dxf_artifact(
        who.caller,
        document_revision_id=dxf_revision(who.user, data, name=SYN_NAME).pk,
        purpose="DIE",
        loader=loader_for(data),
    )[0]
    return dxf.start_extraction(who.caller, art.pk)[0]


# ------------------------------------------------------------------------------- DXF job monitoring
@pytest.mark.django_db
def test_dxf_queue_health_is_ok_when_idle_and_lists_the_phase03_families() -> None:
    h = dxf_extraction_health()
    assert (h.queued, h.running, h.stale_running, h.failed_24h, h.awaiting_retry) == (0, 0, 0, 0, 0)
    assert h.oldest_queued_age_seconds is None and dxf_extraction_verdict(h) == []
    assert h.lease_seconds == int(dxf_jobs.RUNNER_POLICY.lease.total_seconds())
    snap = _json("outbox_status")
    assert snap["dxf_extraction"]["queued"] == 0
    assert not {r for r in snap["reasons"] if r.startswith("DXF_")}
    assert {"engineering", "toolroom", "supply"} <= set(snap["event_families"])
    jobs = _json("job_status")
    assert jobs["dxf_extraction"] == h.as_dict()


@pytest.mark.django_db
def test_queue_backlog_stale_running_failure_and_retry_are_monitored() -> None:
    engo, enga = holder("engineering_officer"), holder("engineering_approver")
    data = drawing(1)
    run = _queued(engo, data)
    h = dxf_extraction_health()
    assert h.queued == 1 and h.oldest_queued_age_seconds is not None
    assert dxf_extraction_verdict(h) == []  # just queued
    later = db_now() + DXF_QUEUE_BACKLOG_WARN + timedelta(minutes=1)
    assert dxf_extraction_verdict(dxf_extraction_health(now=later)) == ["DXF_QUEUE_BACKLOG"]

    # a crashed runner: RUNNING for longer than the lease -> warn in both commands (exit 1 with --fail-on)
    DxfExtractionRun.objects.filter(pk=run.pk).update(state="RUNNING", started_at=Now() - timedelta(hours=2))
    snap = _json("outbox_status")
    assert snap["dxf_extraction"]["stale_running"] == 1 and "DXF_RUN_STALE" in snap["reasons"]
    assert snap["verdict"] in ("warn", "critical")
    jobs = _json("job_status")
    assert "DXF_RUN_STALE" in jobs["reasons"] and jobs["verdict"] == "warn"
    with pytest.raises(CommandError):
        call_command("job_status", "--fail-on", "warn", stdout=io.StringIO())
    text = io.StringIO()
    call_command("job_status", stdout=text)
    out = text.getvalue()
    assert "dxf_extraction: queued=0 running=1 stale_running=1" in out
    for secret in (SYN_NAME, run.source_sha256, str(run.pk), str(run.dxf_artifact_id)):
        assert secret not in out  # counts and ages only

    # the next runner pass fails it RUN_STALE: a failure of the last 24 h an approver may re-queue
    stats = dxf_jobs.run_queued(loader=loader_for(data), policy=FAST, sleep=lambda _s: None)
    assert stats.stale_failed == 1
    h = dxf_extraction_health()
    assert (h.running, h.stale_running, h.failed_24h, h.awaiting_retry) == (0, 0, 1, 1)
    assert dxf_extraction_verdict(h) == []  # a failed run is counted, not alarmed
    failed = DxfExtractionRun.objects.get(pk=run.pk)
    new = dxf.retry_extraction(enga.caller, failed.pk, expected_version=failed.row_version)
    h = dxf_extraction_health()
    assert (h.queued, h.awaiting_retry) == (1, 0)
    dxf_jobs.run_queued(loader=loader_for(data), policy=FAST, sleep=lambda _s: None)
    h = dxf_extraction_health()
    assert DxfExtractionRun.objects.get(pk=new.pk).state == "SUCCEEDED"
    assert (h.queued, h.failed_24h, h.awaiting_retry) == (0, 1, 0) and h.last_succeeded_at is not None
    text = io.StringIO()
    call_command("outbox_status", stdout=text)
    assert "dxf_extraction: queued=0 running=0 stale_running=0" in text.getvalue()
    assert SYN_NAME not in text.getvalue() and run.source_sha256 not in text.getvalue()


@pytest.mark.django_db
def test_dead_lettered_projection_event_is_critical_counted_and_compensated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import uuid

    from platform_core.engine.context import Actor, RequestContext
    from platform_core.engine.outbox import OutboxPolicy
    from platform_core.engine.uow import unit_of_work
    from platform_core.engineering import projection
    from platform_core.integration import dispatcher

    with unit_of_work(RequestContext(Actor.system())) as uow:
        uow.audit(action="toolroom.instance.move", resource_type="toolroom.instance", resource_id="syn")
        uow.emit(
            event_type="toolroom.instance.moved",
            aggregate_type="toolroom.instance",
            aggregate_id=str(uuid.uuid4()),
            aggregate_version=1,
            payload={
                "id": str(uuid.uuid4()),
                "tool_kind": "DIE",
                "tool_id": str(uuid.uuid4()),
                "movement_kind": "MOVE",
                "seq": 2,
                "condition": "AVAILABLE",
            },
        )
    before = outbox_snapshot()
    assert before.families["toolroom"]["undelivered"] == 1 and before.oldest_pending_age_seconds is not None

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("synthetic consumer failure")

    monkeypatch.setattr(projection, "rebuild", boom)
    policy = OutboxPolicy(
        max_attempts=1, base_delay=timedelta(milliseconds=1), max_delay=timedelta(seconds=1)
    )
    assert dispatcher.drain(policy=policy).dead_lettered == 1
    snap = outbox_snapshot()
    assert snap.verdict == "critical" and "DEAD_LETTER_PRESENT" in snap.reasons
    assert snap.dead_letters == 1 and snap.oldest_dead_letter_at is not None
    assert snap.families["toolroom"] == {"undelivered": 0, "dead_letter": 1}
    assert snap.integration is not None and snap.integration.compensation_open == 1
    with pytest.raises(CommandError):
        call_command("outbox_status", "--fail-on", "critical", stdout=io.StringIO())


# --------------------------------------------------------------------------------------- REV-0362
APP = "platform_core"
M37 = (APP, "0037_phase03_integration")
M38 = (APP, "0038_dec073_dxf_run_retry")


def _applied() -> set[str]:
    with connection.cursor() as cur:
        cur.execute("SELECT name FROM django_migrations WHERE app = %s", [APP])
        return {n for (n,) in cur.fetchall()}


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db")
def test_rev0362_reversing_0038_is_refused_once_a_second_attempt_exists() -> None:
    from .migration_helpers import drop_counter_rows_unknown_to
    from .test_phase03_migrations import _leaf, _migrate, _run_constraints, _snapshot

    leaf = _leaf()
    drop_counter_rows_unknown_to(M37)  # 0043 (04.3) counter kinds are reversed on the way down
    engo, enga = holder("engineering_officer"), holder("engineering_approver")
    data = drawing(1)
    run = _queued(engo, data)
    failed = dxf_jobs.run_one(run.pk, loader=loader_for(drawing(7)), policy=FAST, sleep=lambda _s: None)
    assert failed.state == "FAILED"
    second = dxf.retry_extraction(enga.caller, failed.pk, expected_version=failed.row_version)
    assert second.attempt_no == 2
    try:
        # Isolate the 0038 reverse from whatever follows it (PHASE_04 0039+): first step down to 0038 (each
        # later reverse commits on its own), snapshot there, then only the 0038 reverse is attempted.
        _migrate(M38)
        assert M38[1] in _applied()
        assert not {n for n in _applied() if n > M38[1]}  # 0039+ unapplied (4-digit prefixes sort)
        schema_before = _snapshot()
        with pytest.raises(IntegrityError):
            _migrate(M37)
        # the reverse ran in one transaction: still at 0038, schema untouched, both attempts kept
        assert M38[1] in _applied()
        assert not {n for n in _applied() if n > M38[1]}
        assert _snapshot() == schema_before
        assert "attempt_no" in _run_constraints()["uq_engineering_dxf_run_input"]
        attempts = sorted(
            DxfExtractionRun.objects.filter(dxf_artifact_id=run.dxf_artifact_id).values_list(
                "attempt_no", flat=True
            )
        )
        assert attempts == [1, 2]
    finally:
        _migrate(leaf)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db")
def test_rev0362_reversing_0038_succeeds_with_first_attempts_only_and_keeps_the_rows() -> None:
    from .migration_helpers import drop_counter_rows_unknown_to
    from .test_phase03_migrations import _leaf, _migrate, _snapshot

    leaf = _leaf()
    drop_counter_rows_unknown_to(M37)  # 0043 (04.3) counter kinds are reversed on the way down
    engo = holder("engineering_officer")
    good = drawing(1)  # the bytes carry a fresh GUID per call: keep one copy
    ok = _queued(engo, good)
    dxf_jobs.run_one(ok.pk, loader=loader_for(good), policy=FAST, sleep=lambda _s: None)
    bad = _queued(engo, drawing(2))
    dxf_jobs.run_one(bad.pk, loader=loader_for(drawing(7)), policy=FAST, sleep=lambda _s: None)
    states = dict(DxfExtractionRun.objects.values_list("pk", "state"))
    assert states == {ok.pk: "SUCCEEDED", bad.pk: "FAILED"}
    schema_before = _snapshot()
    try:
        _migrate(M37)
        assert M38[1] not in _applied()
        assert leaf[1] not in _applied()
        with connection.cursor() as cur:
            cur.execute("SELECT id, state FROM engineering_dxf_extraction_run")
            assert dict(cur.fetchall()) == states  # rows kept by the reverse
        _migrate(leaf)
        assert _snapshot() == schema_before
        assert set(DxfExtractionRun.objects.values_list("attempt_no", flat=True)) == {1}
        assert not DxfExtractionRun.objects.filter(retry_of__isnull=False).exists()
        assert dict(DxfExtractionRun.objects.values_list("pk", "state")) == states
    finally:
        _migrate(leaf)
