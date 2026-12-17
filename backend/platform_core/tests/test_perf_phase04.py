"""PHASE_04 / 04.7 performance evidence (marker ``perf``; run with ``pytest -m perf``). SYNTHETIC data only.

Same conventions as ``test_perf_phase01`` .. ``test_perf_phase03``: real PostgreSQL test database, in-process
(Django test client or engine calls; no proxy, no gunicorn), numbers are evidence of the machine that ran them
(``ALEEKHAN_MACHINE``), every budget is a TECHNICAL DEFAULT gross-regression guard (not an SLA; real targets
belong to the pilot environment). ``ALEEKHAN_PERF_OUT=<file>`` writes the numbers as JSON. Every value is
synthetic («ساختگی», ``SYN-`` item codes, ``SYN_`` units); no real BOM, route, time or material.

1. BOM aggregate (page 5, ``GET /engineering/boms/{id}/aggregate``) and validation
   (``POST .../validate``) on a large synthetic multilevel tree: PRODUCT -> 20 ASSEMBLY -> 25 PART each, two
   resolved lines per part (1000 lines, 50 materials) - half the contract cap of 2000 children per revision;
   the line list of the revision (``GET .../lines``, every line in one response).
2. OPC graph validation (page 6, ``POST /engineering/opc/{id}/validate``: cycle search + parallel levels) on a
   layered synthetic DAG of 300 operations (30 levels x 10, each operation after two of the previous level,
   580 edges), the operation list, and one more dependency through the engine (cycle check on the graph).
3. List endpoints: the material master (5000 items) list and search (``GET /materials/items``), the raw
   observations of one time study (2000 observations, ``GET .../observations`` paged).
4. Rahkaran item list import (DEC-076 (a)) of a synthetic 5000-row export: dry run (rolled-back apply) and
   apply.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.test import override_settings

from platform_core.devtools import phase04_factories as f
from platform_core.devtools import phase04_workbooks as wb
from platform_core.devtools.engine_fixtures import network as set_network
from platform_core.devtools.phase02_engine import chain, holder
from platform_core.devtools.phase03_workbooks import sha
from platform_core.engineering import opc, time_study
from platform_core.engineering.bom_models import BomLine, BomNode
from platform_core.engineering.opc_models import OpcDependency, OpcOperation, OpcRevision
from platform_core.engineering.time_models import TimeObservation
from platform_core.material import rahkaran_import as ri
from platform_core.material.models import MaterialItem

from .phase01_api import get, post, session_client
from .test_perf_phase01 import RATES, _latency, _record

pytestmark = [pytest.mark.perf]
SYN = wb.SYN

ASSEMBLIES = 20
PARTS_PER_ASSEMBLY = 25
LINES_PER_PART = 2
BOM_MATERIALS = 50
OPC_LEVELS = 30
OPC_WIDTH = 10
MATERIALS = 5000
OBSERVATIONS = 2000
ITEM_ROWS = 5000
ITERATIONS = 15
# TECHNICAL DEFAULT budgets (gross-regression guards, not SLAs); same 5 s read budget as PHASE_01..03
LIST_P95_BUDGET_MS = 5000.0
COMPUTE_P95_BUDGET_MS = 5000.0
IMPORT_BUDGET_S = 300.0


def _ok(r: Any, url: str) -> dict[str, Any]:
    assert r.status_code == 200, (url, r.status_code, r.content[:300])
    body: dict[str, Any] = json.loads(r.content)
    return body


def _page(c: Any, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return _ok(get(c, url, params or {}), url)


# ------------------------------------------------------------------------------ 1. BOM aggregate / validate
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_bom_aggregate_and_validation_on_a_large_tree(settings: Any) -> None:
    set_network(settings)
    engo = holder("engineering_officer")
    _s, sr = chain()
    area = f.uom("AREA")
    materials = MaterialItem.objects.bulk_create(
        [
            MaterialItem(
                code=f"SYN-PERF-{i:04d}",
                canonical_name_fa=f"ماده {SYN} {i}",
                base_uom=area,
                material_kind="LEATHER",
                status="IMPORTED_UNVERIFIED",
            )
            for i in range(BOM_MATERIALS)
        ]
    )
    rev = f.bom_revision(sr, engo.user)
    root = f.root(rev)
    asms = BomNode.objects.bulk_create(
        [
            BomNode(
                bom_revision=rev,
                parent_node=root,
                node_kind="ASSEMBLY",
                name_fa=f"مجموعه {SYN} {a}",
                qty_per_parent=Decimal(2),
                qty_uom=area,
            )
            for a in range(ASSEMBLIES)
        ]
    )
    parts = BomNode.objects.bulk_create(
        [
            BomNode(
                bom_revision=rev,
                parent_node=asm,
                node_kind="PART",
                name_fa=f"قطعه {SYN} {a}-{p}",
                qty_per_parent=Decimal(3),
                qty_uom=area,
            )
            for a, asm in enumerate(asms)
            for p in range(PARTS_PER_ASSEMBLY)
        ]
    )
    roles = ("MAIN_LEATHER", "LINING")
    BomLine.objects.bulk_create(
        [
            BomLine(
                bom_revision=rev,
                node=part,
                role_id=roles[k],
                display_order=1,
                material=materials[(i + k) % BOM_MATERIALS],
                material_text_raw=f"متن {SYN}",
                material_code_snapshot=materials[(i + k) % BOM_MATERIALS].code,
                resolution="RESOLVED",
                net_qty=Decimal("0.5"),
                qty_uom=area,
                waste_source="LINE",
                waste_rate=Decimal("0.1"),
                waste_reason=f"مقدار مهندس {SYN}",
            )
            for i, part in enumerate(parts)
            for k in range(LINES_PER_PART)
        ],
        batch_size=500,
    )
    lines = BomLine.objects.filter(bom_revision=rev).count()
    assert lines == ASSEMBLIES * PARTS_PER_ASSEMBLY * LINES_PER_PART
    reader = session_client(engo.user)
    agg_url = f"/engineering/boms/{rev.pk}/aggregate"
    body = _page(reader, agg_url, {"quantity": "10"})
    rows = body.get("items", body.get("rows", []))
    assert len(rows) == BOM_MATERIALS
    # every line counted once: net = 2 x 3 x 0.5 per line, 1000 lines, x10 units
    total = sum(Decimal(r["net_total"]) for r in rows)
    assert total == Decimal(3) * lines * 10, total
    val_url = f"/engineering/boms/{rev.pk}/validate"

    def validate() -> dict[str, Any]:
        return _ok(post(reader, val_url, {}), val_url)

    results = {
        "bom_aggregate": _latency(lambda: _page(reader, agg_url, {"quantity": "10"}), ITERATIONS),
        "bom_validate": _latency(validate, ITERATIONS),
        "bom_lines_list": _latency(lambda: _page(reader, f"/engineering/boms/{rev.pk}/lines"), ITERATIONS),
    }
    assert len(_page(reader, f"/engineering/boms/{rev.pk}/lines")["items"]) == lines
    _record(
        "bom_aggregate_large_tree",
        {
            "nodes": 1 + ASSEMBLIES + len(parts),
            "lines": lines,
            "materials": BOM_MATERIALS,
            "results": results,
            "budget_p95_ms": COMPUTE_P95_BUDGET_MS,
        },
    )
    for name, r in results.items():
        assert r["p95_ms"] < COMPUTE_P95_BUDGET_MS, (name, r)


# ------------------------------------------------------------------------------ 2. OPC graph validation
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_opc_graph_validation_on_a_layered_dag(settings: Any) -> None:
    set_network(settings)
    engo = holder("engineering_officer")
    _s, sr = chain()
    rev = f.opc_revision(sr, engo.user)
    ops = OpcOperation.objects.bulk_create(
        [
            OpcOperation(
                opc_revision=rev,
                seq_label=f"{lvl:02d}{w:02d}",
                title_fa=f"عملیات {SYN} {lvl}-{w}",
                op_kind="MANUAL",
                min_persons=1,
                max_persons=1,
            )
            for lvl in range(OPC_LEVELS)
            for w in range(OPC_WIDTH)
        ]
    )
    grid = [ops[lvl * OPC_WIDTH : (lvl + 1) * OPC_WIDTH] for lvl in range(OPC_LEVELS)]
    t0 = time.perf_counter()
    OpcDependency.objects.bulk_create(
        [
            OpcDependency(
                opc_revision=rev, predecessor=grid[lvl - 1][(w + d) % OPC_WIDTH], successor=grid[lvl][w]
            )
            for lvl in range(1, OPC_LEVELS)
            for w in range(OPC_WIDTH)
            for d in (0, 1)
        ],
        batch_size=500,
    )
    insert_s = time.perf_counter() - t0  # every row passes the 0040 acyclic trigger
    edges = OpcDependency.objects.filter(opc_revision=rev).count()
    assert edges == (OPC_LEVELS - 1) * OPC_WIDTH * 2
    reader = session_client(engo.user)
    url = f"/engineering/opc/{rev.pk}/validate"

    def validate() -> dict[str, Any]:
        return _ok(post(reader, url, {}), url)

    body = validate()
    assert body["acyclic"] is True and len(body["parallel_levels"]) == OPC_LEVELS
    results = {
        "opc_validate": _latency(validate, ITERATIONS),
        "opc_operations_list": _latency(
            lambda: _page(reader, f"/engineering/opc/{rev.pk}/operations"), ITERATIONS
        ),
    }
    # one more edge through the engine (cycle check on the whole graph, audit + outbox); a back
    # edge is refused
    t0 = time.perf_counter()
    opc.add_dependency(
        engo.caller,
        rev.pk,
        predecessor_id=grid[0][0].pk,
        successor_id=grid[OPC_LEVELS - 1][0].pk,
        expected_version=OpcRevision.objects.get(pk=rev.pk).row_version,
    )
    add_ms = round((time.perf_counter() - t0) * 1000, 1)
    from platform_core.engine.errors import AleekhanError

    t0 = time.perf_counter()
    with pytest.raises(AleekhanError):
        opc.add_dependency(
            engo.caller,
            rev.pk,
            predecessor_id=grid[OPC_LEVELS - 1][0].pk,
            successor_id=grid[0][0].pk,
            expected_version=OpcRevision.objects.get(pk=rev.pk).row_version,
        )
    cycle_ms = round((time.perf_counter() - t0) * 1000, 1)
    _record(
        "opc_graph_validation_layered_dag",
        {
            "operations": len(ops),
            "dependencies": edges,
            "levels": OPC_LEVELS,
            "edge_insert_seconds_with_acyclic_trigger": round(insert_s, 2),
            "results": results,
            "engine_add_dependency_ms": add_ms,
            "engine_cycle_refusal_ms": cycle_ms,
            "budget_p95_ms": COMPUTE_P95_BUDGET_MS,
        },
    )
    for name, r in results.items():
        assert r["p95_ms"] < COMPUTE_P95_BUDGET_MS, (name, r)
    assert add_ms < COMPUTE_P95_BUDGET_MS and cycle_ms < COMPUTE_P95_BUDGET_MS


# ------------------------------------------------------------------------------ 3. list endpoints
@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_material_list_search_and_observation_list(settings: Any) -> None:
    set_network(settings)
    engo, tso = holder("engineering_officer"), holder("time_study_observer")
    unit = f.uom("COUNT")
    MaterialItem.objects.bulk_create(
        [
            MaterialItem(
                code=f"SYN-L-{i:05d}",
                canonical_name_fa=f"ماده {SYN} {i:05d}",
                base_uom=unit,
                material_kind="LEATHER" if i % 2 else "THREAD",
                status="IMPORTED_UNVERIFIED",
            )
            for i in range(MATERIALS)
        ],
        batch_size=1000,
    )
    _s, sr = chain()
    rev = f.opc_revision(sr, engo.user)
    op = f.operation(rev, "10")
    st = time_study.create_study(
        engo.caller,
        opc_operation_id=op.pk,
        purpose=f"مطالعه {SYN}",
        observation_type="REPETITIVE_UNIT",
        observer_ids=[tso.user.pk],
    )
    st = time_study.start_study(engo.caller, st.pk, expected_version=st.row_version)
    t0 = dt.datetime(2026, 12, 1, 6, 0, tzinfo=dt.UTC)
    TimeObservation.objects.bulk_create(
        [
            TimeObservation(
                time_study=st,
                observation_kind="REPETITIVE_UNIT",
                start_utc=t0 + dt.timedelta(minutes=i),
                end_utc=t0 + dt.timedelta(minutes=i, seconds=60),
                elapsed_seconds=Decimal("60.000"),
                quantity_input=Decimal(1),
                quantity_good=Decimal(1),
                quantity_scrap=Decimal(0),
                person_active_seconds=[42.5],
                operator_count=1,
                observer=tso.user,
                idempotency_key=uuid.uuid4(),
                created_by=tso.user,
            )
            for i in range(OBSERVATIONS)
        ],
        batch_size=500,
    )
    reader = session_client(engo.user)
    obs_url = f"/engineering/time-studies/{st.pk}/observations"

    def walk(url: str, pages: int = 5) -> int:
        cursor, n = None, 0
        for _ in range(pages):
            data = _page(reader, url, {"page_size": 100, **({"cursor": cursor} if cursor else {})})
            n += len(data["items"])
            cursor = data["page"]["next_cursor"]
            if not cursor:
                break
        return n

    results = {
        "material_list": _latency(lambda: _page(reader, "/materials/items", {"page_size": 100}), ITERATIONS),
        "material_search": _latency(
            lambda: _page(reader, "/materials/items", {"page_size": 100, "q": "SYN-L-04999"}), ITERATIONS
        ),
        "material_filter_kind": _latency(
            lambda: _page(reader, "/materials/items", {"page_size": 100, "material_kind": "THREAD"}),
            ITERATIONS,
        ),
        "observation_list": _latency(lambda: _page(reader, obs_url, {"page_size": 100}), ITERATIONS),
    }
    assert len(_page(reader, "/materials/items", {"page_size": 100, "q": "SYN-L-04999"})["items"]) == 1
    t = time.perf_counter()
    assert walk("/materials/items") == 500
    results["material_list"]["five_pages_ms"] = round((time.perf_counter() - t) * 1000, 1)
    t = time.perf_counter()
    assert walk(obs_url) == 500
    results["observation_list"]["five_pages_ms"] = round((time.perf_counter() - t) * 1000, 1)
    _record(
        "phase04_list_endpoints",
        {
            "materials": MATERIALS,
            "observations": OBSERVATIONS,
            "page_size": 100,
            "results": results,
            "budget_p95_ms": LIST_P95_BUDGET_MS,
        },
    )
    for name, r in results.items():
        assert r["p95_ms"] < LIST_P95_BUDGET_MS, (name, r)


# ------------------------------------------------------------------------------ 4. Rahkaran item import
@pytest.mark.django_db
def test_perf_rahkaran_item_import_dry_run_and_apply(tmp_path: Path) -> None:
    from .test_phase04_integration import seed_phase04_integration

    seed_phase04_integration()
    rows = [
        wb.item(
            f"SYN-R-{i:05d}",
            f"کالا {SYN} {i:05d}",
            unit=("عدد ساختگی", "متر ساختگی", "فوت مربع ساختگی")[i % 3],
            kind=("چرم ساختگی", "نخ ساختگی")[i % 2],
        )
        for i in range(ITEM_ROWS)
    ]
    path = wb.write_item_list(tmp_path / "large-synthetic-items.xlsx", rows)
    layout = ri.parse_layout(wb.ITEM_LAYOUT)
    t0 = time.perf_counter()
    dry = ri.import_item_list(path, expected_sha256=sha(path), layout=layout, dry_run=True)
    dry_s = time.perf_counter() - t0
    assert dry.dry_run and not MaterialItem.objects.exists()
    t0 = time.perf_counter()
    report = ri.import_item_list(path, expected_sha256=sha(path), layout=layout)
    apply_s = time.perf_counter() - t0
    assert report.status == "APPLIED" and MaterialItem.objects.count() == ITEM_ROWS
    _record(
        "rahkaran_item_import_large",
        {
            "rows": ITEM_ROWS,
            "file_bytes": path.stat().st_size,
            "dry_run_seconds": round(dry_s, 2),
            "apply_seconds": round(apply_s, 2),
            "report_counts": dict(sorted(report.counts.items())),
            "budget_s": IMPORT_BUDGET_S,
        },
    )
    assert dry_s < IMPORT_BUDGET_S and apply_s < IMPORT_BUDGET_S
