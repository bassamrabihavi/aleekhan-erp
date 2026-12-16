"""PHASE_03 / 03.7 performance evidence (marker ``perf``; run with ``pytest -m perf``). SYNTHETIC data only.

Same conventions as ``test_perf_phase01`` / ``test_perf_phase02``: real PostgreSQL test database, in-process
(Django test client or engine calls; no proxy, no gunicorn), numbers are evidence of the machine that ran them
(``ALEEKHAN_MACHINE``), every budget is a TECHNICAL DEFAULT gross-regression guard (not an SLA; real targets
belong to the pilot environment). ``ALEEKHAN_PERF_OUT=<file>`` writes the numbers as JSON.

Volumes are about twice the real sources (docs/discovery/PHASE_03_SOURCE_FACTS.md: tracker Sheet3 2676 rows,
Sheet1 597 data rows; cliche book 303 rows / 12 conflicting codes), values synthetic («ساختگی», prefix 9999).

1. Tracker import of a synthetic large workbook (5000 register + 1200 supply + 2000 Rahkaran rows): dry run
   (rolled-back apply, preview counts) and apply; then page 8 KPIs (``DieCountsView``, which reads every
   tracker entry of the newest APPLIED batch - 03.4 review risk 1).
2. Die list and search (page 9) on 5000 dies, and ``SimilarDiesView`` (a Python scan over every non-retired
   die, normalising each name - 03.4 review risk 1) for a candidate with 20 same-name dies.
3. Cliche book import (3000 rows, 120 codes on two differing rows -> 120 conflicts), the cliche list, the
   conflict queue and the page 11 KPIs.
4. DXF extraction job throughput: 20 queued runs of a 25-group drawing executed by the runner
   (``dxf_jobs.run_queued``: job run, parse, all-or-nothing candidate publication).
5. Outbox dispatcher drain (``integration.dispatcher.drain``): 1000 projection-consumer events + 1000 events
   no consumer subscribes to.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from django.test import override_settings

from platform_core.devtools.engine_fixtures import network as set_network
from platform_core.devtools.phase02_engine import holder
from platform_core.devtools.phase03_drawings import dxf_revision, loader_for, synthetic_drawing
from platform_core.devtools.phase03_workbooks import RegisterRow, sha, write_cliche_book, write_tracker
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.uow import unit_of_work
from platform_core.engineering import cliche_import, dxf, dxf_jobs, tracker_import
from platform_core.engineering.models import ClicheConflict, Die, DieCandidate, DieTrackerEntry
from platform_core.integration import dispatcher
from platform_core.models import OutboxEvent

from .phase01_api import get, session_client, with_roles
from .test_perf_phase01 import RATES, _latency, _record

pytestmark = [pytest.mark.perf]
SYN = "ساختگی"

REGISTER_ROWS = 5000
SUPPLY_ROWS = 1200
RAHKARAN_ROWS = 2000
DIES = 5000
SAME_NAME_DIES = 20
CLICHE_ROWS = 3000
CLICHE_CONFLICTS = 120
DXF_RUNS = 20
DXF_GROUPS = 25
OUTBOX_EVENTS = 1000  # per kind (consumed + unsubscribed)
ITERATIONS = 15
# TECHNICAL DEFAULT budgets (gross-regression guards, not SLAs); same 5 s list budget as PHASE_01 / PHASE_02
IMPORT_BUDGET_S = 300.0
LIST_P95_BUDGET_MS = 5000.0
SCAN_P95_BUDGET_MS = 5000.0
DXF_MIN_RUNS_PER_S = 0.2
DISPATCH_MIN_EVENTS_PER_S = 50.0


def _page(c: Any, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    r = get(c, url, params or {})
    assert r.status_code == 200, (url, r.status_code, r.content[:300])
    body: dict[str, Any] = json.loads(r.content)
    return body


# ---------------------------------------------------------------------- 1. tracker import + page 8 KPIs
def _large_tracker(path: Path) -> Path:
    register = [
        RegisterRow(
            f"{1 + i // 3:04d}",
            f"تیغه {SYN} {i}",
            material="چوب" if i % 2 else "فلز",
            code=f"999991{1 + i // 3:04d}01{1 + i % 3:02d}",
            formula=i % 2 == 0,
            desc=f"شرح {SYN} {i}",
        )
        for i in range(REGISTER_ROWS)
    ]
    supply = [
        {
            "کد": f"{1 + i:04d}",
            "نوع محصول": "کفش",
            "نوع تیغه": "چوب",
            "تامین کننده": f"تامین {SYN}",
            "وضعیت": "ok",
        }
        for i in range(SUPPLY_ROWS)
    ]
    rahkaran = [(f"تیغه {SYN} {i}", f"999991{1 + i // 3:04d}01{1 + i % 3:02d}") for i in range(RAHKARAN_ROWS)]
    return write_tracker(path, register, supply=supply, rahkaran=rahkaran)


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_tracker_import_dry_run_apply_and_die_counts(settings: Any, tmp_path: Path) -> None:
    set_network(settings)
    path = _large_tracker(tmp_path / "large-synthetic-tracker.xlsx")
    t0 = time.perf_counter()
    dry = tracker_import.import_tracker_workbook(path, expected_sha256=sha(path), dry_run=True)
    dry_s = time.perf_counter() - t0
    assert dry.dry_run and not DieTrackerEntry.objects.exists()  # preview only, nothing kept
    t0 = time.perf_counter()
    report = tracker_import.import_tracker_workbook(path, expected_sha256=sha(path))
    apply_s = time.perf_counter() - t0
    assert report.status == "APPLIED"
    entries = DieTrackerEntry.objects.count()
    assert entries == REGISTER_ROWS + SUPPLY_ROWS + RAHKARAN_ROWS
    reader = session_client(with_roles("engineering_officer"))
    counts = _latency(lambda: _page(reader, "/engineering/dies/counts"), ITERATIONS)
    assert _page(reader, "/engineering/dies/counts")["tracker"]["entries"] == entries
    _record(
        "tracker_import_large",
        {
            "file_bytes": path.stat().st_size,
            "register_rows": REGISTER_ROWS,
            "supply_rows": SUPPLY_ROWS,
            "rahkaran_rows": RAHKARAN_ROWS,
            "entries": entries,
            "dry_run_seconds": round(dry_s, 2),
            "apply_seconds": round(apply_s, 2),
            "report_counts": dict(sorted(report.counts.items())),
            "die_counts_view": counts,
            "budget_s": IMPORT_BUDGET_S,
            "budget_p95_ms": LIST_P95_BUDGET_MS,
        },
    )
    assert dry_s < IMPORT_BUDGET_S and apply_s < IMPORT_BUDGET_S
    assert counts["p95_ms"] < LIST_P95_BUDGET_MS


# ------------------------------------------------------------- 2. die list / search / similar-dies scan
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_die_list_search_and_similar_dies_scan(settings: Any) -> None:
    set_network(settings)
    engo = holder("engineering_officer")
    same = f"تیغه همنام {SYN}"
    Die.objects.bulk_create(
        [
            Die(
                die_name=same if i < SAME_NAME_DIES else f"تیغه {SYN} {i:05d}",
                material="WOOD" if i % 2 else "METAL",
                created_by=engo.user,
            )
            for i in range(DIES)
        ],
        batch_size=1000,
    )
    data = synthetic_drawing(1, text=same)
    art = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=dxf_revision(engo.user, data).pk,
        purpose="DIE",
        loader=loader_for(data),
    )[0]
    dxf.start_extraction(engo.caller, art.pk)
    assert dxf_jobs.run_queued(loader=loader_for(data)).succeeded == 1
    cand = DieCandidate.objects.get(extraction_run__dxf_artifact=art)
    reader = session_client(engo.user)
    similar_url = f"/engineering/die-candidates/{cand.pk}/similar-dies"
    found = _page(reader, similar_url)
    assert len(found["items"]) == SAME_NAME_DIES and found["truncated"] is False

    def walk() -> int:
        cursor, n = None, 0
        for _ in range(5):
            data = _page(
                reader, "/engineering/dies", {"page_size": 100, **({"cursor": cursor} if cursor else {})}
            )
            n += len(data["items"])
            cursor = data["page"]["next_cursor"]
            if not cursor:
                break
        return n

    results = {
        "die_list": _latency(lambda: _page(reader, "/engineering/dies", {"page_size": 100}), ITERATIONS),
        "die_search": _latency(
            lambda: _page(reader, "/engineering/dies", {"page_size": 100, "q": "04999"}), ITERATIONS
        ),
        "similar_dies_scan": _latency(lambda: _page(reader, similar_url), ITERATIONS),
        "die_counts": _latency(lambda: _page(reader, "/engineering/dies/counts"), ITERATIONS),
    }
    t0 = time.perf_counter()
    assert walk() == 500
    results["die_list"]["five_pages_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    assert len(_page(reader, "/engineering/dies", {"page_size": 100, "q": "04999"})["items"]) == 1
    _record(
        "die_list_search_similar",
        {
            "dies": DIES,
            "same_name_dies": SAME_NAME_DIES,
            "page_size": 100,
            "results": results,
            "budget_list_p95_ms": LIST_P95_BUDGET_MS,
            "budget_scan_p95_ms": SCAN_P95_BUDGET_MS,
        },
    )
    for name in ("die_list", "die_search", "die_counts"):
        assert results[name]["p95_ms"] < LIST_P95_BUDGET_MS, (name, results[name])
    assert results["similar_dies_scan"]["p95_ms"] < SCAN_P95_BUDGET_MS


# ------------------------------------------------------------------ 3. cliche import, list, conflicts
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_cliche_import_list_and_conflicts(settings: Any, tmp_path: Path) -> None:
    set_network(settings)
    single = CLICHE_ROWS - 2 * CLICHE_CONFLICTS
    rows: list[dict[str, Any]] = [
        {"ردیف": i, "برند": f"برند {SYN} {i % 40}", "کد کلیشه": f"SYN{i:06d}", "طول cm": 10, "عرض cm": 5}
        for i in range(single)
    ]
    for k in range(CLICHE_CONFLICTS):  # the same code on two rows with different dimensions
        for w in (5, 6):
            rows.append(
                {
                    "ردیف": len(rows),
                    "برند": f"برند {SYN}",
                    "کد کلیشه": f"SYNX{k:05d}",
                    "طول cm": 10,
                    "عرض cm": w,
                }
            )
    path = write_cliche_book(tmp_path / "large-synthetic-cliche.xlsx", rows)
    t0 = time.perf_counter()
    report = cliche_import.import_cliche_workbook(path, expected_sha256=sha(path))
    import_s = time.perf_counter() - t0
    assert report.status == "APPLIED"
    assert ClicheConflict.objects.count() == CLICHE_CONFLICTS
    reader = session_client(with_roles("engineering_officer"))
    results = {
        "cliche_list": _latency(
            lambda: _page(reader, "/engineering/cliches", {"page_size": 100}), ITERATIONS
        ),
        "cliche_search": _latency(
            lambda: _page(reader, "/engineering/cliches", {"page_size": 100, "q": "SYN0012"}), ITERATIONS
        ),
        "cliche_conflicts": _latency(
            lambda: _page(reader, "/engineering/cliche-conflicts", {"page_size": 100}), ITERATIONS
        ),
        "cliche_counts": _latency(lambda: _page(reader, "/engineering/cliches/counts"), ITERATIONS),
    }
    assert _page(reader, "/engineering/cliches/counts")["open_conflicts"] == CLICHE_CONFLICTS
    _record(
        "cliche_import_list_conflicts",
        {
            "rows": len(rows),
            "conflicts": CLICHE_CONFLICTS,
            "import_seconds": round(import_s, 2),
            "results": results,
            "budget_s": IMPORT_BUDGET_S,
            "budget_p95_ms": LIST_P95_BUDGET_MS,
        },
    )
    assert import_s < IMPORT_BUDGET_S
    for name, r in results.items():
        assert r["p95_ms"] < LIST_P95_BUDGET_MS, (name, r)


# ------------------------------------------------------------------------ 4. DXF extraction throughput
@pytest.mark.django_db
def test_perf_dxf_extraction_job_throughput() -> None:
    engo = holder("engineering_officer")
    drawings: dict[str, bytes] = {}
    for i in range(DXF_RUNS):
        data = synthetic_drawing(DXF_GROUPS, seed=i)
        rev = dxf_revision(engo.user, data, name=f"syn-perf-{i}.dxf")
        drawings[rev.sha256] = data
        art = dxf.register_dxf_artifact(
            engo.caller, document_revision_id=rev.pk, purpose="DIE", loader=loader_for(data)
        )[0]
        dxf.start_extraction(engo.caller, art.pk)
    policy = dxf_jobs.RunnerPolicy(batch_size=DXF_RUNS)
    t0 = time.perf_counter()
    stats = dxf_jobs.run_queued(loader=lambda rev: drawings[rev.sha256], policy=policy)
    seconds = time.perf_counter() - t0
    assert (stats.picked, stats.succeeded, stats.failed) == (DXF_RUNS, DXF_RUNS, 0)
    candidates = DieCandidate.objects.count()
    assert candidates == DXF_RUNS * DXF_GROUPS
    rate = DXF_RUNS / seconds
    _record(
        "dxf_extraction_throughput",
        {
            "runs": DXF_RUNS,
            "groups_per_drawing": DXF_GROUPS,
            "drawing_bytes": len(next(iter(drawings.values()))),
            "candidates": candidates,
            "seconds": round(seconds, 2),
            "runs_per_s": round(rate, 2),
            "candidates_per_s": round(candidates / seconds, 1),
            "min_runs_per_s": DXF_MIN_RUNS_PER_S,
        },
    )
    assert rate > DXF_MIN_RUNS_PER_S


# --------------------------------------------------------------------------- 5. outbox dispatcher drain
@pytest.mark.django_db
def test_perf_outbox_dispatcher_drain() -> None:
    ctx = RequestContext(Actor.system())
    with unit_of_work(ctx) as uow:
        uow.audit(action="platform.ops.perf_seed", resource_type="platform.synthetic", resource_id="perf03")
        for i in range(OUTBOX_EVENTS):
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
            uow.emit(
                event_type="platform.synthetic.perf_seeded",
                aggregate_type="platform.synthetic",
                aggregate_id=f"perf03-{i}",
                aggregate_version=1,
                payload={"label": "synthetic_perf", "i": i},
            )
    total = 2 * OUTBOX_EVENTS
    t0 = time.perf_counter()
    stats = dispatcher.drain()
    seconds = time.perf_counter() - t0
    assert stats.delivered == total and stats.dead_lettered == 0
    assert not OutboxEvent.objects.exclude(delivery_status="ACKED").exists()
    rate = total / seconds
    _record(
        "outbox_dispatcher_drain",
        {
            "events": total,
            "projection_consumer_events": OUTBOX_EVENTS,
            "unsubscribed_events": OUTBOX_EVENTS,
            "seconds": round(seconds, 2),
            "events_per_s": round(rate, 1),
            "min_events_per_s": DISPATCH_MIN_EVENTS_PER_S,
        },
    )
    assert rate > DISPATCH_MIN_EVENTS_PER_S
