"""PHASE_06 / 06.7 performance evidence (marker ``perf``; run with ``pytest -m perf``). SYNTHETIC data only.

Same conventions as ``test_perf_phase01`` .. ``test_perf_phase05``: real PostgreSQL test database, in-process
(engine calls or the Django test client; no proxy, no gunicorn), numbers are evidence of the machine that ran
them (``ALEEKHAN_MACHINE``), every budget is a TECHNICAL DEFAULT gross-regression guard (not an SLA; real
targets belong to the pilot environment). ``ALEEKHAN_PERF_OUT=<file>`` writes the numbers as JSON. Every value
is synthetic («ساختگی», ``SYN`` codes, year 2030): no factory location, lot, quantity, unit, item code or
snapshot figure.

1. Stock reads (p95 over 15 calls, page 49): ``GET /warehouse/lots`` over 5 000 lots of one material
   (newest first; ``held=true`` = ON_HOLD + QUARANTINE; ``sort=expiry``;
   ``held=false&has_expiry=true&sort=expiry``), a walk of 10 cursor pages of 50 with
   ``held=true&sort=expiry``, the stock ledger (5 000 entries) and the availability of that material (5 000
   lot balances).
2. Reconciliation findings: ``GET /integration/reconciliations/{id}/findings`` over 2 000 findings (all /
   ``status=OPEN``).
3. Import of a large synthetic Rahkaran stock workbook (5 000 data rows x 9 columns, one formula column, a
   price column mapped IGNORED_SENSITIVE) through ``import_stock_workbook_with_retry`` (raw cells, staging
   rows, validation, the STAGED snapshot, conflict items), then the first staging-row and raw-cell pages.
"""

from __future__ import annotations

import datetime as dt
import functools
import json
import time
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.engine_fixtures import network as set_network
from platform_core.integration import phase06_import as imp
from platform_core.integration.phase06_models import ErpReconciliation, ReconciliationFinding, SourceCell
from platform_core.warehouse.models import MaterialLot, StockLedgerEntry

from . import phase06_world as w
from .phase01_api import get, session_client
from .test_perf_phase01 import RATES, _latency, _record

pytestmark = [pytest.mark.perf]
LOTS = 5000
FINDINGS = 2000
IMPORT_ROWS = 5000
ITERATIONS = 15
PAGES = 10
PAGE_SIZE = 50
LIST_P95_BUDGET_MS = 5000.0  # TECHNICAL DEFAULT, same guard as PHASE_05
IMPORT_BUDGET_S = 300.0  # TECHNICAL DEFAULT gross-regression guard for 5 000 rows


def _ok(client: Any, url: str, params: dict[str, Any]) -> dict[str, Any]:
    r = get(client, url, params)
    assert r.status_code == 200, (url, r.status_code, r.content[:300])
    body: dict[str, Any] = json.loads(r.content)
    return body


@pytest.fixture
def world() -> w.People:
    ensure_migration_seeds()
    w.catalogue()
    return w.people()


# ------------------------------------------------------------------------------------------ 1. stock reads
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_phase06_stock_reads(settings: Any, world: w.People) -> None:
    set_network(settings)
    by = world.who.user
    mat, _unit = w.stock_material()
    loc = f6.bin_location()
    rc = f6.receipt(by)
    statuses = ("RELEASED", "RELEASED", "RELEASED", "ON_HOLD", "QUARANTINE")
    lots = MaterialLot.objects.bulk_create(
        [
            MaterialLot(
                material=mat,
                lot_no=f"SYN-PERF-{i:05d}",
                lot_kind="LOT",
                uom_id=mat.base_uom_id,
                quality_status="QUARANTINE" if statuses[i % len(statuses)] == "QUARANTINE" else "RELEASED",
                expiry_date=dt.date(2030, 1, 1) + dt.timedelta(days=i % 700) if i % 3 else None,
                receipt=rc,
                created_by=by,
            )
            for i in range(LOTS)
        ]
    )
    # a lot cannot start ON_HOLD (lifecycle guard): RELEASED -> ON_HOLD afterwards, as a hold would do
    MaterialLot.objects.filter(
        pk__in=[lt.pk for i, lt in enumerate(lots) if statuses[i % len(statuses)] == "ON_HOLD"]
    ).update(quality_status="ON_HOLD")
    t0 = time.perf_counter()
    StockLedgerEntry.objects.bulk_create(
        [
            StockLedgerEntry(
                transaction_id=uuid.uuid4(),
                kind="RECEIPT",
                material_id=mat.pk,
                lot=lt,
                qty=Decimal("10"),
                uom_id=mat.base_uom_id,
                to_location=loc,
                receipt=rc,
                occurred_at=f6.T0,
                recorded_by=by,
            )
            for lt in lots
        ]
    )
    ledger_insert_s = round(time.perf_counter() - t0, 2)
    c = session_client(by)
    base = {"material_id": str(mat.pk)}
    reads: list[tuple[str, str, dict[str, Any]]] = [
        ("lots_newest", "/warehouse/lots", base),
        ("lots_held", "/warehouse/lots", {**base, "held": "true"}),
        ("lots_sort_expiry", "/warehouse/lots", {**base, "sort": "expiry"}),
        ("lots_free_with_expiry_sorted", "/warehouse/lots", {**base, "held": "false", "has_expiry": "true",
                                                              "sort": "expiry"}),
        ("stock_ledger", "/warehouse/ledger", base),
        ("availability", "/warehouse/availability", base),
    ]  # fmt: skip
    results: dict[str, Any] = {}
    for name, url, params in reads:
        body = _ok(c, url, params)
        size = len(body["items"] if "items" in body else body["balances"])  # availability is one unpaged list
        stats = _latency(functools.partial(_ok, c, url, params), ITERATIONS)
        results[name] = {**stats, "first_page_items": size}
        assert stats["p95_ms"] <= LIST_P95_BUDGET_MS, (name, stats)

    def walk() -> int:
        seen = 0
        cursor: str | None = None
        for _ in range(PAGES):
            q: dict[str, Any] = {**base, "held": "true", "sort": "expiry", "page_size": PAGE_SIZE}
            if cursor:
                q["cursor"] = cursor
            page = _ok(c, "/warehouse/lots", q)
            seen += len(page["items"])
            cursor = page["page"]["next_cursor"]
            if not cursor:
                break
        return seen

    assert walk() == PAGES * PAGE_SIZE
    stats = _latency(walk, 5)
    results["lots_held_expiry_walk_10_pages"] = {**stats, "items": PAGES * PAGE_SIZE}
    assert stats["p95_ms"] <= LIST_P95_BUDGET_MS * PAGES, stats
    held = sum(1 for i in range(LOTS) if statuses[i % len(statuses)] != "RELEASED")
    _record(
        "phase06_stock_reads",
        {
            "iterations": ITERATIONS,
            "budget_p95_ms": LIST_P95_BUDGET_MS,
            "lots": LOTS,
            "held_lots": held,
            "ledger_entries": LOTS,
            "ledger_bulk_insert_s": ledger_insert_s,
            **results,
        },
    )


# --------------------------------------------------------------------------------- 2. reconciliation findings
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_phase06_reconciliation_findings(settings: Any, world: w.People) -> None:
    set_network(settings)
    mat, _unit = w.stock_material()
    snap = w.accounted_snapshot([w.SnapLine(mat, "5")], uploader=world.dio, accountant=world.whm)
    rec = ErpReconciliation.objects.create(
        source_snapshot=snap, operational_as_of=w.T0, created_by=world.who.user
    )
    ReconciliationFinding.objects.bulk_create(
        [
            ReconciliationFinding(
                reconciliation=rec,
                entity_reference=f"SYN-ITEM-{i:05d}",
                erp_value=Decimal(i % 50),
                operational_value=Decimal(0),
                difference=Decimal(i % 50),
                created_by=world.who.user,
            )
            for i in range(FINDINGS)
        ]
    )
    c = session_client(world.who.user)
    url = f"/integration/reconciliations/{rec.pk}/findings"
    results: dict[str, Any] = {}
    for name, params in (("findings_all", {}), ("findings_open", {"status": "OPEN"})):
        body = _ok(c, url, params)
        stats = _latency(functools.partial(_ok, c, url, params), ITERATIONS)
        results[name] = {**stats, "first_page_items": len(body["items"])}
        assert stats["p95_ms"] <= LIST_P95_BUDGET_MS, (name, stats)
    _record(
        "phase06_reconciliation_findings",
        {"iterations": ITERATIONS, "budget_p95_ms": LIST_P95_BUDGET_MS, "findings": FINDINGS, **results},
    )


# ----------------------------------------------------------------------------------- 3. large workbook import
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_phase06_large_workbook_import(
    settings: Any, world: w.People, monkeypatch: pytest.MonkeyPatch
) -> None:
    from platform_core.devtools import phase04_factories as f4
    from platform_core.integration.models import ImportBatch

    from .test_phase06_integration import _approved_profile

    set_network(settings)
    unit = f4.uom("AREA")
    known = [f4.material(unit) for _ in range(20)]
    prof = _approved_profile(world, unit.code)
    rows: list[list[Any]] = []
    for i in range(IMPORT_ROWS):
        code = known[i].code if i < len(known) else f"SYN-PERF-{i:05d}"
        rows.append(
            [code, f"نام ساختگی {i}", w.UNIT_LABEL, "SYN-ST", 5, 3, 2, ("=", 6) if i == 0 else 6, 1.5]
        )
    t0 = time.perf_counter()
    content = w.synthetic_stock_workbook(rows)
    build_s = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    run = imp.import_stock_workbook_with_retry(
        world.dio.caller, prof.pk, content=content, original_name="syn-perf.xlsx", source_as_of=w.T0,
        sleep=lambda _s: None,
    )  # fmt: skip
    import_s = round(time.perf_counter() - t0, 2)
    assert run.attempts == 1 and run.result.created
    batch = ImportBatch.objects.get(pk=run.result.batch.pk)
    cells = SourceCell.objects.filter(batch=batch).count()
    assert cells >= IMPORT_ROWS * 8  # 8 mapped columns per row (+ headers / title); the price column never
    assert not SourceCell.objects.filter(batch=batch, cell_ref__startswith="I").exists()
    assert import_s <= IMPORT_BUDGET_S, import_s
    c = session_client(world.dio.user)
    base = f"/integration/import-batches/{batch.pk}"
    results: dict[str, Any] = {}
    for name, url in (("staging_rows_first_page", f"{base}/staging-rows"), ("findings", f"{base}/findings")):
        stats = _latency(functools.partial(_ok, c, url, {}), ITERATIONS)
        results[name] = stats
        assert stats["p95_ms"] <= LIST_P95_BUDGET_MS, (name, stats)
    w.open_rules(monkeypatch, "DEC-015", "DEC-101")
    stats = _latency(functools.partial(_ok, c, f"{base}/raw-cells", {"limit": 100, "offset": cells - 100}), 5)
    results["raw_cells_last_page"] = stats
    _record(
        "phase06_large_workbook_import",
        {
            "rows": IMPORT_ROWS,
            "columns": 9,
            "workbook_bytes": len(content),
            "workbook_build_s": build_s,
            "import_s": import_s,
            "budget_s": IMPORT_BUDGET_S,
            "raw_cells": cells,
            "staged_rows": batch.row_count,
            **results,
        },
    )
