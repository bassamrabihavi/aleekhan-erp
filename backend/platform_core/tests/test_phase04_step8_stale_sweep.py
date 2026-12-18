"""PHASE_04 / 04.8 - REV-0471: the stale sweep of BOM dry-run job runs is race-safe.

* ``jobs.finish_stale`` closes a run only if it is still RUNNING and older than the cutoff, re-checked under
  the row lock (``SKIP LOCKED``): two concurrent sweeps (two operators re-running the same import) close the
  stale run exactly once and neither raises.
* A slow healthy run that outlives the lease and is swept by a second run while it reads finishes without an
  error and never leaves the import VALIDATED without a SUCCEEDED dry-run job (drill invariant
  ``validated_imports_have_a_succeeded_dry_run``): either its result is discarded (import stays STAGED,
  ``failure_code`` ``RUN_STALE``) or the second run recorded the map with its own SUCCEEDED job.

Synthetic workbooks only (``phase04_workbooks``).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.db import connection
from django.db.models.functions import Now

from platform_core.devtools import phase04_workbooks as wb
from platform_core.devtools.engine_fixtures import ensure_catalogue, ensure_upload_types
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.context import db_now
from platform_core.engineering import bom_workbook_import as bw
from platform_core.engineering import dxf_jobs
from platform_core.engineering.bom_models import BomImport, BomImportColumnMap
from platform_core.jobs import service as jobs
from platform_core.jobs.models import JobRun
from platform_core.models import AuditEvent

from .test_phase04_integration import _staged, seed_phase04_integration
from .threads import run_concurrently

# the drill invariant of ops/backup/drill_verify_phase04.py, verbatim
INVARIANT = """
    SELECT NOT EXISTS (SELECT 1 FROM engineering_bom_import i
                        WHERE i.state = 'VALIDATED'
                          AND NOT EXISTS (
                              SELECT 1 FROM platform_job_run j
                               WHERE j.job_type = 'bom_import_dry_run' AND j.state = 'SUCCEEDED'
                                 AND j.task_key LIKE 'bom_import_dry_run:' || i.id::text || ':%'))"""


def _seed() -> None:
    """Idempotent: a transactional test elsewhere may have flushed the migration-seeded catalogue."""
    ensure_catalogue()
    ensure_upload_types()
    seed_phase04_integration()


def _invariant() -> bool:
    with connection.cursor() as cur:
        cur.execute(INVARIANT)
        row = cur.fetchone()
    assert row is not None
    return bool(row[0])


def _running_job(imp: BomImport, suffix: str, *, age: timedelta | None = None) -> JobRun:
    job = jobs.enqueue(bw._system(), job_type=bw.JOB_TYPE, task_key=f"{bw.JOB_TYPE}:{imp.pk}:{suffix}")
    jobs.start(job.pk, worker_task_id=f"bom-dry-run:{suffix}")
    if age is not None:
        JobRun.objects.filter(pk=job.pk).update(started_at=Now() - age)
    return JobRun.objects.get(pk=job.pk)


def _finish_audits(run: JobRun) -> int:
    return AuditEvent.objects.filter(action="platform.ops.job.finish", resource_id=str(run.pk)).count()


# ------------------------------------------------------------------------------------------ job service
@pytest.mark.django_db
def test_finish_stale_rechecks_state_and_age_under_the_lock() -> None:
    _seed()
    imp = _staged(holder("engineering_approver"), wb.bom_book())
    young = _running_job(imp, "young")
    old = _running_job(imp, "old", age=timedelta(hours=2))
    cutoff = db_now() - timedelta(minutes=30)
    assert jobs.finish_stale(young.pk, started_before=cutoff, error_code="RUN_STALE") is False
    assert jobs.finish_stale(old.pk, started_before=cutoff, error_code="RUN_STALE") is True
    assert jobs.finish_stale(old.pk, started_before=cutoff, error_code="RUN_STALE") is False  # already FAILED
    old.refresh_from_db()
    young.refresh_from_db()
    assert (old.state, old.error_code, young.state) == ("FAILED", "RUN_STALE", "RUNNING")
    assert _finish_audits(old) == 1
    # a late finish of the swept run is tolerated (no state-machine error) and changes nothing
    assert jobs.finish_if_open(old.pk, ok=True) is None
    old.refresh_from_db()
    assert (old.state, old.error_code) == ("FAILED", "RUN_STALE") and _finish_audits(old) == 1
    assert jobs.finish_if_open(young.pk, ok=True) is not None
    young.refresh_from_db()
    assert young.state == "SUCCEEDED"


# ------------------------------------------------------------------------- (a) two concurrent sweeps
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("audit_cleanup")
def test_two_concurrent_sweeps_close_the_stale_run_once() -> None:
    _seed()
    imp = _staged(holder("engineering_approver"), wb.bom_book())
    stale = _running_job(imp, "crashed", age=timedelta(hours=2))
    out = run_concurrently(lambda _i: bw._finish_stale_runs(imp.pk, dxf_jobs.RUNNER_POLICY), 4)
    assert not [r for r in out if isinstance(r, BaseException)], out
    assert sorted(out) == [0, 0, 0, 1]
    stale.refresh_from_db()
    assert (stale.state, stale.error_code) == ("FAILED", "RUN_STALE")
    assert _finish_audits(stale) == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("audit_cleanup")
def test_two_concurrent_dry_runs_over_a_stale_run_both_return_and_keep_the_invariant() -> None:
    _seed()
    data = wb.bom_book()
    imp = _staged(holder("engineering_approver"), data)
    stale = _running_job(imp, "crashed", age=timedelta(hours=2))
    out = run_concurrently(
        lambda _i: bw.dry_run_bom_import(imp.pk, loader=lambda _rev: data, sleep=lambda _s: None), 2
    )
    assert not [r for r in out if isinstance(r, BaseException)], out
    assert {r.state for r in out} == {"VALIDATED"}
    assert sorted(r.already for r in out) == [False, True]
    stale.refresh_from_db()
    assert (stale.state, stale.error_code) == ("FAILED", "RUN_STALE") and _finish_audits(stale) == 1
    assert BomImportColumnMap.objects.filter(bom_import_id=imp.pk).count() == 1
    runs = JobRun.objects.filter(task_key__startswith=f"{bw.JOB_TYPE}:{imp.pk}:").exclude(pk=stale.pk)
    assert sorted(runs.values_list("state", flat=True)) == ["SUCCEEDED", "SUCCEEDED"]
    assert _invariant()


# -------------------------------------------------------------- (b) slow healthy run outliving the lease
def _own_running_job(imp: BomImport) -> JobRun:
    return JobRun.objects.get(task_key__startswith=f"{bw.JOB_TYPE}:{imp.pk}:", state="RUNNING")


@pytest.mark.django_db
def test_slow_run_swept_meanwhile_discards_its_result_without_error() -> None:
    _seed()
    data = wb.bom_book()
    imp = _staged(holder("engineering_approver"), data)
    seen: dict[str, Any] = {}

    def slow_loader(_rev: Any) -> bytes:
        # the read takes longer than the lease; meanwhile another run's sweep closes this run RUN_STALE
        own = _own_running_job(imp)
        JobRun.objects.filter(pk=own.pk).update(started_at=Now() - timedelta(hours=2))
        seen["swept"] = bw._finish_stale_runs(imp.pk, dxf_jobs.RUNNER_POLICY)
        seen["job"] = own.pk
        return data

    r = bw.dry_run_bom_import(imp.pk, loader=slow_loader, sleep=lambda _s: None)
    assert seen["swept"] == 1
    assert (r.state, r.failure_code, r.column_map_id, r.already) == ("STAGED", "RUN_STALE", None, False)
    imp.refresh_from_db()
    assert imp.state == "STAGED" and not BomImportColumnMap.objects.filter(bom_import_id=imp.pk).exists()
    job = JobRun.objects.get(pk=seen["job"])
    assert (job.state, job.error_code) == ("FAILED", "RUN_STALE") and _finish_audits(job) == 1
    assert not AuditEvent.objects.filter(
        action__endswith="bom_import.dry_run", resource_id=str(imp.pk)
    ).exists()  # the discarded VALIDATED edge left no audit row
    assert _invariant()
    # the operator's next run records the map with a SUCCEEDED job
    again = bw.dry_run_bom_import(imp.pk, loader=lambda _rev: data, sleep=lambda _s: None)
    assert (again.state, again.failure_code) == ("VALIDATED", "")
    assert _invariant()


@pytest.mark.django_db
def test_slow_run_overtaken_by_a_second_full_run_returns_the_winners_map() -> None:
    _seed()
    data = wb.bom_book()
    imp = _staged(holder("engineering_approver"), data)
    seen: dict[str, Any] = {}

    def slow_loader(_rev: Any) -> bytes:
        if "job" in seen:  # the second run's own read
            return data
        own = _own_running_job(imp)
        seen["job"] = own.pk
        JobRun.objects.filter(pk=own.pk).update(started_at=Now() - timedelta(hours=2))
        seen["second"] = bw.dry_run_bom_import(imp.pk, loader=slow_loader, sleep=lambda _s: None)
        return data

    r = bw.dry_run_bom_import(imp.pk, loader=slow_loader, sleep=lambda _s: None)
    second = seen["second"]
    assert (second.state, second.already) == ("VALIDATED", False)
    assert (r.state, r.already, r.column_map_id) == ("VALIDATED", True, second.column_map_id)
    job = JobRun.objects.get(pk=seen["job"])
    assert (job.state, job.error_code) == ("FAILED", "RUN_STALE") and _finish_audits(job) == 1
    assert BomImportColumnMap.objects.filter(bom_import_id=imp.pk).count() == 1
    assert _invariant()
