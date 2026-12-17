"""PHASE_04 / 04.7 Security & Ops regressions. Synthetic workbooks only (written to ``tmp_path``).

* Job monitoring of the legacy BOM dry-run reader (``ops.monitoring.bom_dry_run_health``, job type
  ``bom_import_dry_run``, DEC-031 (a)): STAGED imports waiting for the operator (counted, not alarmed), a
  RUNNING job older than the runner lease (``BOM_DRY_RUN_STALE``), a STAGED import whose newest dry-run job
  FAILED after the retries (``BOM_DRY_RUN_RETRY_NEEDED``; cleared by the next successful run), permanent
  failures per machine code (counted, not alarmed), column maps awaiting engineering's decision - in
  ``job_status`` and ``outbox_status`` (JSON + text, ``--fail-on warn``), counts / ages / codes only.
* The Rahkaran item list import (DEC-076 (a)) is monitored as an applied source: a failed apply is
  ``IMPORT_APPLY_FAILED`` in ``job_status``; the legacy BOM source (apply closed) is not an applied source.
* The PHASE_04 event families (``material``, ``engineering``) are listed.
* 04.6 test-order fragility: ``ensure_migration_seeds`` (session fixture after a flushed ``--reuse-db``
  database) changes nothing on a migrated database, and re-creates the seeded rows after a flush.
"""

from __future__ import annotations

import io
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.models.functions import Now

from platform_core.devtools import phase04_workbooks as wb
from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.devtools.phase03_workbooks import sha
from platform_core.engineering import bom_workbook_import, dxf_jobs
from platform_core.engineering.bom_models import BomImport
from platform_core.jobs.models import JobRun
from platform_core.material import rahkaran_import as ri
from platform_core.ops.monitoring import (
    BOM_DRY_RUN_JOB_TYPE,
    bom_dry_run_health,
    bom_dry_run_verdict,
    event_families,
    import_health,
)

from .test_phase04_integration import _staged, seed_phase04_integration

pytestmark = pytest.mark.django_db


def _json(cmd: str, *args: str) -> dict[str, Any]:
    out = io.StringIO()
    call_command(cmd, "--json", *args, stdout=out)
    body: dict[str, Any] = json.loads(out.getvalue())
    return body


def _text(cmd: str) -> str:
    out = io.StringIO()
    call_command(cmd, stdout=out)
    return out.getvalue()


@pytest.fixture
def enga() -> Who:
    seed_phase04_integration()
    return holder("engineering_approver")


# ------------------------------------------------------------------------------------ BOM dry-run jobs
def test_bom_dry_run_health_is_ok_when_idle_and_in_both_commands() -> None:
    h = bom_dry_run_health()
    assert (h.staged, h.running, h.stale_running, h.retry_needed, h.awaiting_decision) == (0, 0, 0, 0, 0)
    assert h.failed_24h == {} and h.oldest_staged_age_seconds is None and bom_dry_run_verdict(h) == []
    assert h.lease_seconds == int(dxf_jobs.RUNNER_POLICY.lease.total_seconds())
    jobs = _json("job_status")
    assert jobs["bom_dry_run"] == h.as_dict()
    assert not {r for r in jobs["reasons"] if r.startswith("BOM_")}
    snap = _json("outbox_status")
    assert snap["bom_dry_run"]["staged"] == 0
    assert {"material", "engineering"} <= set(snap["event_families"]) <= set(event_families()) | {"other"}
    assert "bom_dry_run: staged=0" in _text("job_status")
    assert "bom_dry_run: staged=0" in _text("outbox_status")


def test_staged_import_transient_failure_retry_needed_then_cleared(enga: Who) -> None:
    data = wb.bom_book()
    imp = _staged(enga, data)
    h = bom_dry_run_health()
    assert h.staged == 1 and h.oldest_staged_age_seconds is not None
    assert bom_dry_run_verdict(h) == []  # waiting for the operator is counted, not alarmed

    def down(_rev: Any) -> bytes:
        raise OSError("synthetic outage")

    with pytest.raises(OSError):
        bom_workbook_import.dry_run_bom_import(imp.pk, loader=down, sleep=lambda _s: None)
    h = bom_dry_run_health()
    assert (h.staged, h.retry_needed) == (1, 1) and bom_dry_run_verdict(h) == ["BOM_DRY_RUN_RETRY_NEEDED"]
    jobs = _json("job_status")
    assert "BOM_DRY_RUN_RETRY_NEEDED" in jobs["reasons"] and jobs["verdict"] == "warn"
    snap = _json("outbox_status")
    assert "BOM_DRY_RUN_RETRY_NEEDED" in snap["reasons"] and snap["verdict"] in ("warn", "critical")
    with pytest.raises(CommandError):
        call_command("job_status", "--fail-on", "warn", stdout=io.StringIO())
    text = _text("job_status")
    assert "retry_needed=1" in text
    for secret in (imp.source_sha256, str(imp.pk), wb.SYN):
        assert secret not in text  # counts and ages only

    # the operator re-runs it: VALIDATED, a PROPOSED map awaiting engineering, the reason is gone
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=lambda _rev: data, sleep=lambda _s: None)
    assert r.state == "VALIDATED"
    h = bom_dry_run_health()
    assert (h.staged, h.retry_needed, h.awaiting_decision) == (0, 0, 1) and h.last_succeeded_at is not None
    assert bom_dry_run_verdict(h) == []


def test_stale_running_dry_run_job_is_warned(enga: Who) -> None:
    from platform_core.jobs import service as jobs

    data = wb.bom_book()
    imp = _staged(enga, data)
    # a crashed console run: the job was started and never finished; RUNNING for longer than the lease
    job = jobs.enqueue(
        bom_workbook_import._system(),
        job_type=BOM_DRY_RUN_JOB_TYPE,
        task_key=f"{BOM_DRY_RUN_JOB_TYPE}:{imp.pk}:syn",
    )
    jobs.start(job.pk, worker_task_id="bom-dry-run:syn")
    assert bom_dry_run_verdict(bom_dry_run_health()) == []  # just started
    JobRun.objects.filter(pk=job.pk).update(started_at=Now() - timedelta(hours=2))
    h = bom_dry_run_health()
    assert (h.running, h.stale_running, h.retry_needed) == (1, 1, 0)
    assert bom_dry_run_verdict(h) == ["BOM_DRY_RUN_STALE"]
    assert "BOM_DRY_RUN_STALE" in _json("job_status")["reasons"]
    assert "BOM_DRY_RUN_STALE" in _json("outbox_status")["reasons"]
    assert "stale_running=1" in _text("job_status")
    # a crashed run whose job was closed FAILED: retry needed, no longer stale
    other = jobs.enqueue(
        bom_workbook_import._system(),
        job_type=BOM_DRY_RUN_JOB_TYPE,
        task_key=f"{BOM_DRY_RUN_JOB_TYPE}:{imp.pk}:syn2",
    )
    jobs.start(other.pk, worker_task_id="bom-dry-run:syn2")
    jobs.finish(other.pk, ok=False, error_code="JOB_FAILED")
    assert bom_dry_run_verdict(bom_dry_run_health()) == ["BOM_DRY_RUN_STALE", "BOM_DRY_RUN_RETRY_NEEDED"]
    # the operator's next run first finishes the stale job FAILED RUN_STALE, then reads the workbook
    out = bom_workbook_import.dry_run_bom_import(imp.pk, loader=lambda _rev: data, sleep=lambda _s: None)
    assert out.state == "VALIDATED"
    stale = JobRun.objects.get(pk=job.pk)
    assert (stale.state, stale.error_code) == ("FAILED", "RUN_STALE")
    h = bom_dry_run_health()
    assert (h.running, h.stale_running, h.retry_needed, h.awaiting_decision) == (0, 0, 0, 1)
    assert bom_dry_run_verdict(h) == []


def test_permanent_failures_are_counted_by_code_not_alarmed(enga: Who) -> None:
    imp = _staged(enga, wb.bom_book())
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=lambda _rev: b"other bytes")
    assert r.failure_code == "SOURCE_HASH_MISMATCH"
    junk = b"not a workbook"
    imp2 = _staged(enga, junk)
    bom_workbook_import.dry_run_bom_import(imp2.pk, loader=lambda _rev: junk)
    h = bom_dry_run_health()
    assert h.failed_24h == {"SOURCE_HASH_MISMATCH": 1, "WORKBOOK_UNREADABLE": 1}
    assert (h.staged, h.retry_needed) == (0, 0) and bom_dry_run_verdict(h) == []
    assert BomImport.objects.filter(state="FAILED").count() == 2
    assert _json("job_status")["bom_dry_run"]["failed_24h"] == h.failed_24h


# ------------------------------------------------------------------------------- Rahkaran item import
def test_rahkaran_apply_failure_is_import_apply_failed_in_job_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seed_phase04_integration()
    codes = {h.source_code for h in import_health()}
    assert ri.SOURCE_CODE in codes and "legacy_bom_xlsx" not in codes  # apply closed (DEC-031)
    path = wb.write_item_list(tmp_path / "items.xlsx", [wb.item("SYN-OPS-1", f"چرم {wb.SYN}")])

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(ri, "_apply_code", boom)
    with pytest.raises(RuntimeError):
        ri.import_item_list(path, expected_sha256=sha(path), layout=ri.parse_layout(wb.ITEM_LAYOUT))
    jobs = _json("job_status")
    mine = {i["source_code"]: i for i in jobs["imports"]}[ri.SOURCE_CODE]
    assert mine["apply_failed"] == 1 and "IMPORT_APPLY_FAILED" in jobs["reasons"]
    text = _text("job_status")
    assert f"import {ri.SOURCE_CODE}: apply_failed=1" in text
    assert "SYN-OPS-1" not in text and wb.SYN not in text and str(tmp_path) not in text
    monkeypatch.undo()
    rep = ri.import_item_list(path, expected_sha256=sha(path), layout=ri.parse_layout(wb.ITEM_LAYOUT))
    assert rep.status == "APPLIED"
    assert "IMPORT_APPLY_FAILED" not in _json("job_status")["reasons"]


# --------------------------------------------------------------------------- 04.6 test-order fragility
SEED_TABLES = (
    "platform_schema_meta",
    "platform_integration_source",
    "platform_permission",
    "platform_role",
    "platform_role_permission",
    "platform_parameter_definition",
    "platform_parameter_value",
    "platform_job_definition",
    "platform_upload_type",
    "platform_org_unit_type",
    "engineering_material_role",
    "identity_serial_counter",
    "identity_unit_of_measure",
    "commercial_order_type",
    "identity_external_ref_type",
)


def _seed_counts() -> dict[str, int]:
    out: dict[str, int] = {}
    with connection.cursor() as cur:
        for t in SEED_TABLES:
            cur.execute(f"SELECT count(*) FROM public.{t}")  # noqa: S608 - fixed table names
            out[t] = int(cur.fetchone()[0])
    return out


def test_ensure_migration_seeds_changes_nothing_on_a_migrated_database() -> None:
    before = _seed_counts()
    assert all(before.values()), before  # the migrations seeded every one of them
    ensure_migration_seeds()
    ensure_migration_seeds()
    assert _seed_counts() == before


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("audit_cleanup")
def test_ensure_migration_seeds_recreates_the_seeds_after_a_flush() -> None:
    """Transactional: seeded rows -> the flush pytest-django runs after a transactional test (every table
    TRUNCATEd, the state a reused test database is left in) -> ``ensure_migration_seeds`` restores the same
    rows (counts per seed table and the 0010 schema-meta singleton)."""
    from importlib import import_module

    from platform_core.models import SchemaMeta

    ensure_migration_seeds()
    counts = _seed_counts()
    assert all(counts.values()), counts
    call_command("flush", interactive=False, verbosity=0)
    assert not any(_seed_counts().values())
    ensure_migration_seeds()
    assert _seed_counts() == counts
    m10 = import_module("platform_core.migrations.0010_seed_phase01_catalogue")
    assert SchemaMeta.objects.get(pk=1).seeded_by_migration == m10.SEEDED_BY
