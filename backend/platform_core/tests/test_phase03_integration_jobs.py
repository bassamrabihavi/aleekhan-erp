"""PHASE_03 / 03.6: DXF extraction job runner (retries + backoff, compensation, freshness, monitoring) and the
outbox dispatcher wiring (REV-0337). Synthetic drawings only."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.core.management import call_command
from django.db.models.functions import Now

from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engineering import dxf, dxf_jobs, projection
from platform_core.engineering.models import DieCandidate, DxfExtractionRun
from platform_core.integration import dispatcher
from platform_core.jobs.models import JobRun
from platform_core.models import CompensationRecord

from .test_phase03_engine_services import drawing, dxf_revision, loader_for

pytestmark = pytest.mark.django_db
FAST = dxf_jobs.RunnerPolicy(base=timedelta(milliseconds=1), cap=timedelta(milliseconds=2))


@pytest.fixture
def engo() -> Who:
    return holder("engineering_officer")


def _queued(engo: Who, data: bytes) -> DxfExtractionRun:
    art = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=dxf_revision(engo.user, data).pk,
        purpose="DIE",
        loader=loader_for(data),
    )[0]
    return dxf.start_extraction(engo.caller, art.pk)[0]


def _flaky(data: bytes, failures: int) -> Callable[[Any], bytes]:
    calls = {"n": 0}

    def load(_rev: Any) -> bytes:
        calls["n"] += 1
        if calls["n"] <= failures:
            raise OSError("synthetic transient read error")
        return data

    return load


def test_runner_executes_queued_runs_under_a_job_and_retries_transient_reads(engo: Who) -> None:
    data = drawing(2)
    run = _queued(engo, data)
    sleeps: list[float] = []
    stats = dxf_jobs.run_queued(loader=_flaky(data, 2), policy=FAST, sleep=sleeps.append)
    assert (stats.picked, stats.succeeded, stats.failed, stats.loader_retries) == (1, 1, 0, 2)
    assert len(sleeps) == 2 and sleeps[1] >= sleeps[0] > 0  # exponential backoff between attempts
    run.refresh_from_db()
    assert run.state == "SUCCEEDED" and run.candidate_count == 2 and run.job_run_id is not None
    job = JobRun.objects.get(pk=run.job_run_id)
    assert job.job_type_id == "dxf_extraction" and job.state == "SUCCEEDED"
    assert job.task_key == f"dxf_extraction:{run.pk}"
    # idempotent: a second pass finds nothing queued; the run / job are untouched
    again = dxf_jobs.run_queued(loader=loader_for(data), policy=FAST, sleep=sleeps.append)
    assert again.picked == 0 and dxf_jobs.run_one(run.pk, loader=loader_for(data)).pk == run.pk


def test_runner_gives_up_after_the_last_attempt_and_publishes_nothing(engo: Who) -> None:
    data = drawing(1)
    run = _queued(engo, data)
    stats = dxf_jobs.run_queued(loader=_flaky(data, 99), policy=FAST, sleep=lambda _s: None)
    assert (stats.failed, stats.loader_retries) == (1, FAST.max_attempts - 1)
    run.refresh_from_db()
    assert run.state == "FAILED" and run.error_code == "SOURCE_BYTES_UNAVAILABLE"
    assert not DieCandidate.objects.filter(extraction_run=run).exists()  # compensation: nothing published
    assert run.job_run_id is not None
    job = JobRun.objects.get(pk=run.job_run_id)
    assert job.state == "FAILED" and job.error_code == "SOURCE_BYTES_UNAVAILABLE"


def test_permanent_errors_are_not_retried(engo: Who) -> None:
    data = drawing(1)
    run = _queued(engo, data)
    stats = dxf_jobs.run_queued(loader=loader_for(drawing(3)), policy=FAST, sleep=lambda _s: None)
    assert (stats.failed, stats.loader_retries) == (1, 0)
    run.refresh_from_db()
    assert run.error_code == "SOURCE_HASH_MISMATCH"


def test_stale_running_run_is_failed_and_reported(engo: Who) -> None:
    data = drawing(1)
    run = _queued(engo, data)
    DxfExtractionRun.objects.filter(pk=run.pk).update(state="RUNNING", started_at=Now() - timedelta(hours=2))
    health = dxf_jobs.queue_health()
    assert health["running"] == 1 and health["oldest_running_age_s"] >= 3600
    assert dxf_jobs.fail_stale_runs(policy=FAST) == 1
    run.refresh_from_db()
    assert run.state == "FAILED" and run.error_code == "RUN_STALE"
    assert dxf_jobs.queue_health()["running"] == 0


def test_runner_command_status_prints_counts_only(engo: Who, capsys: pytest.CaptureFixture[str]) -> None:
    _queued(engo, drawing(1))
    call_command("run_dxf_extractions", "--status")
    out = capsys.readouterr().out
    assert '"queued": 1' in out


# ---------------------------------------------------------------------------------------- dispatcher
def test_dispatcher_registry_wires_the_projection_consumer() -> None:
    from platform_core.planning import integration as planning_inputs  # 05.6: the second consumer
    from platform_core.production import integration as production_inputs  # 07.2 part B: the fourth
    from platform_core.warehouse import integration as warehouse_inputs  # 06.6: the third consumer

    reg = dispatcher.build_registry()
    assert reg.consumers == sorted(
        x.CONSUMER for x in (projection, planning_inputs, warehouse_inputs, production_inputs)
    )
    assert (
        reg.event_types
        == projection.EVENTS
        | planning_inputs.EVENTS
        | warehouse_inputs.EVENTS
        | production_inputs.HANDLER.event_types
    )
    assert [h.consumer for h in reg.handlers_for("toolroom.instance.moved")] == sorted(
        [projection.CONSUMER, planning_inputs.CONSUMER]
    )


def test_dead_lettered_projection_event_records_compensation_and_rebuild_repairs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A consumer that keeps failing: the event is retried with backoff, then DEAD_LETTER with one
    compensation record for the projection consumer (MANUAL_REQUIRED: the read model is repaired by a
    rebuild); nothing in the toolroom is touched."""
    import uuid

    from platform_core.engine.context import Actor, RequestContext
    from platform_core.engine.outbox import OutboxPolicy
    from platform_core.engine.uow import unit_of_work
    from platform_core.models import OutboxEvent

    tool_id = uuid.uuid4()
    with unit_of_work(RequestContext(Actor.system())) as uow:
        uow.audit(
            action="toolroom.instance.move", resource_type="toolroom.instance", resource_id=str(tool_id)
        )
        uow.emit(
            event_type="toolroom.instance.moved",
            aggregate_type="toolroom.instance",
            aggregate_id=str(uuid.uuid4()),
            aggregate_version=1,
            payload={
                "id": str(uuid.uuid4()),
                "tool_kind": "DIE",
                "tool_id": str(tool_id),
                "movement_kind": "MOVE",
                "seq": 2,
                "condition": "AVAILABLE",
            },
        )

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("synthetic consumer failure")

    monkeypatch.setattr(projection, "rebuild", boom)
    policy = OutboxPolicy(
        max_attempts=1, base_delay=timedelta(milliseconds=1), max_delay=timedelta(seconds=1)
    )
    stats = dispatcher.drain(policy=policy)
    assert stats.dead_lettered >= 1
    row = OutboxEvent.objects.get(event_type="toolroom.instance.moved")
    assert row.delivery_status == "DEAD_LETTER"
    rec = CompensationRecord.objects.get(consumer=projection.CONSUMER, event_id=row.event_id)
    assert rec.outcome == "MANUAL_REQUIRED"
    monkeypatch.undo()
    assert projection.rebuild_all() == 0  # no copies of the synthetic tool: nothing to rebuild, no error
