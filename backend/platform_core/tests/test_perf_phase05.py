"""PHASE_05 / 05.7 performance evidence (marker ``perf``; run with ``pytest -m perf``). SYNTHETIC data only.

Same conventions as ``test_perf_phase01`` .. ``test_perf_phase04``: real PostgreSQL test database, in-process
(engine calls or the Django test client; no proxy, no gunicorn), numbers are evidence of the machine that ran
them (``ALEEKHAN_MACHINE``), every budget is a TECHNICAL DEFAULT gross-regression guard (not an SLA; real
targets belong to the pilot environment). ``ALEEKHAN_PERF_OUT=<file>`` writes the numbers as JSON. Every value
is synthetic («ساختگی», ``SYN`` codes, year 2030): no factory line, shift, person, skill, machine or duration.

1. Solver (pure CP-SAT, ``planning.solver``) on a synthetic mid-size instance: 3 lines with two working
   windows a day over 5 days, 30 persons (two skill classes), 6 machines, 40 serials x 4 operations
   (160 operations, chains with a WAIT and a machine step). The search is bounded by the run's time limit
   (TECHNICAL DEFAULT 30 s): the wall time stays within the limit plus a build grace, the result is a plan
   that the independent checker accepts (zero person / machine overlap, Gate (a)) and a stop by the limit is
   never reported OPTIMAL (TC14).
2. Worker path end to end (``runs.execute_run`` = ``run_capacity_solves``): snapshot from the database, search
   outside any transaction, result written in one short transaction, on the synthetic world of 12 serials.
3. List / read endpoints (p95 over 15 calls): scenarios (500), machines (200), downtimes (200), roster
   (300 entries), available capacity (300 persons x 31 days), scenario runs of one scenario (200).
"""

from __future__ import annotations

import datetime as dt
import functools
import json
import random
import time
from typing import Any

import pytest
from django.test import override_settings

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import network as set_network
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.maintenance.models import Downtime, Machine
from platform_core.planning import runs, solver
from platform_core.planning.models import CapacityScenario
from platform_core.workforce.models import ShiftAssignment, WorkforceMember

from . import phase05_world as w5
from .phase01_api import get, session_client
from .test_perf_phase01 import RATES, _latency, _record

pytestmark = [pytest.mark.perf]
LINES = 3
DAYS = 5
PERSONS = 30
MACHINES = 6
SERIALS = 40
TIME_LIMIT_S = 30.0  # the run's TECHNICAL DEFAULT (snapshot.TECHNICAL_DEFAULT_RULE_SET)
BUILD_GRACE_S = 30.0  # model build + checker, TECHNICAL DEFAULT gross-regression guard
WORKER_BUDGET_S = 120.0
LIST_P95_BUDGET_MS = 5000.0
ITERATIONS = 15


# ------------------------------------------------------------------------------- 1. pure solver, mid size
def _mid_size_snapshot(seed: int = 5307) -> dict[str, Any]:
    rng = random.Random(seed)  # noqa: S311 - synthetic test data, not security
    lines = [f"L{i}" for i in range(LINES)]
    day = 24 * 60
    windows = [[d * day + 240, d * day + 480] for d in range(DAYS)] + [
        [d * day + 510, d * day + 720] for d in range(DAYS)
    ]
    windows.sort()
    horizon = DAYS * day
    persons = []
    for i in range(PERSONS):
        home = lines[i % LINES]
        skills = ["K1"] if i % 3 else ["K1", "K2"]
        persons.append({"id": f"P{i}", "skills": skills, "windows": {home: windows}})
    machines = [
        {
            "id": f"M{i}",
            "class_id": "MC",
            "slots": 1,
            "shared": False,
            "home_line": lines[i % LINES],
            "windows": {lines[i % LINES]: windows},
        }
        for i in range(MACHINES)
    ]
    base = {
        "free_persons": 0,
        "machine_classes": [],
        "fixed": None,
        "frozen": None,
        "fixed_resources": [],
        "base_start": None,
    }
    serials, ops = [], []
    for s in range(SERIALS):
        sid = f"S{s}"
        keys = [f"{sid}:{k}" for k in range(4)]
        ops += [
            {
                **base,
                "key": keys[0],
                "serial_id": sid,
                "op_kind": "MANUAL",
                "duration": rng.randint(30, 60),
                "skills": ["K1"],
                "preds": [],
            },
            {
                **base,
                "key": keys[1],
                "serial_id": sid,
                "op_kind": "WAIT",
                "duration": 30,
                "skills": [],
                "preds": [keys[0]],
            },
            {
                **base,
                "key": keys[2],
                "serial_id": sid,
                "op_kind": "MACHINE",
                "duration": rng.randint(20, 40),
                "skills": ["K1"],
                "machine_classes": ["MC"],
                "preds": [keys[1]],
            },
            {
                **base,
                "key": keys[3],
                "serial_id": sid,
                "op_kind": "MANUAL",
                "duration": rng.randint(20, 50),
                "skills": ["K2"],
                "preds": [keys[2]],
            },
        ]
        serials.append(
            {"serial_id": sid, "lines": [lines[s % LINES]], "due": (2 + s % 3) * day, "fast_track": False}
        )
    return {
        "horizon_minutes": horizon,
        "release_minute": 0,
        "lines": [{"id": ln, "windows": windows} for ln in lines],
        "persons": persons,
        "machines": machines,
        "serials": serials,
        "operations": ops,
        "frozen": [],
    }


def test_perf_solver_mid_size_instance_within_the_time_limit() -> None:
    snap = _mid_size_snapshot()
    t0 = time.perf_counter()
    res = solver.solve(snap, solver.SolveParams(time_limit_s=TIME_LIMIT_S))
    wall = time.perf_counter() - t0
    status, stop = solver.map_status(res)
    defects = solver.check_plan(snap, res) if res.has_plan else ["NO_PLAN"]
    _record(
        "solver_mid_size",
        {
            "lines": LINES,
            "days": DAYS,
            "persons": PERSONS,
            "machines": MACHINES,
            "serials": SERIALS,
            "operations": len(snap["operations"]),
            "time_limit_s": TIME_LIMIT_S,
            "wall_s": round(wall, 2),
            "solver_wall_s": round(res.wall_s, 2),
            "cp_status": res.cp_status,
            "solver_status": status,
            "stop_reason": stop,
            "scheduled": len(res.scheduled),
            "unscheduled": len(res.unscheduled),
            "checker_defects": len(defects),
            "budget_s": TIME_LIMIT_S + BUILD_GRACE_S,
        },
    )
    assert wall <= TIME_LIMIT_S + BUILD_GRACE_S, wall
    assert res.has_plan and defects == [], (res.cp_status, defects[:5])
    assert len(res.scheduled) > 0
    if stop == "TIME_LIMIT":
        assert status != "OPTIMAL"  # TC14: a limit never reports OPTIMAL


# ---------------------------------------------------------------------------------- 2. worker end to end
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_perf_worker_run_end_to_end() -> None:
    from .test_phase05_integration import _queued

    f5.ensure_phase05_catalogue()
    p: dict[str, Who] = w5.people()
    specs = [
        w5.OpSpec("10", skills=("K",)),
        w5.OpSpec("20", kind="MACHINE", skills=("K",), machines=("MC",), machine_min="3", after=("10",)),
    ]
    w = w5.world(p, specs, machine_classes=("MC",), n=12)
    for ln in ("L1", "L2"):
        w5.add_line(w, ln)
    for i, ln in enumerate(("L1", "L1", "L1", "L2", "L2", "L2")):
        w5.add_member(w, f"P{i}", ln, skills=("K",))
    w5.add_machine(w, "M1", "L1", "MC")
    w5.add_machine(w, "M2", "L2", "MC")
    queued = _queued(w, "WHAT_IF")
    t0 = time.perf_counter()
    r = runs.execute_run(queued.pk)
    wall = time.perf_counter() - t0
    _record(
        "worker_run_end_to_end",
        {
            "serials": 12,
            "operations": 24,
            "persons": 6,
            "machines": 2,
            "wall_s": round(wall, 2),
            "state": r.state,
            "solver_status": r.solver_status,
            "stop_reason": r.stop_reason,
            "budget_s": WORKER_BUDGET_S,
        },
    )
    assert r.state == "SUCCEEDED", (r.state, r.error_code)
    assert wall <= WORKER_BUDGET_S


# ------------------------------------------------------------------------------------- 3. list endpoints
def _ok(c: Any, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    r = get(c, url, params or {})
    assert r.status_code == 200, (url, r.status_code, r.content[:300])
    body: dict[str, Any] = json.loads(r.content)
    return body


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_phase05_list_endpoints(settings: Any) -> None:
    set_network(settings)
    f5.ensure_phase05_catalogue()
    pm, pm2 = holder("production_manager"), holder("production_manager")
    cal, _rev = w5.approved_calendar(pm.user, pm2.user)
    lines = [f5.line(calendar=cal) for _ in range(3)]
    members = WorkforceMember.objects.bulk_create(
        [WorkforceMember(display_label=f"نفر ساختگی {i}", home_line=lines[i % 3]) for i in range(300)]
    )
    ShiftAssignment.objects.bulk_create(
        [
            ShiftAssignment(
                member=m, line=m.home_line, calendar=cal, valid_from=w5.CAL_FROM, created_by=pm.user
            )
            for m in members
        ]
    )
    mclass = f5.resource_class("MACHINE_CLASS")
    machines = Machine.objects.bulk_create(
        [
            Machine(
                code=f"SYN-PERF-{i:03d}",
                title_fa=f"ماشین ساختگی {i}",
                resource_class=mclass,
                home_line=lines[i % 3],
                created_by=pm.user,
            )
            for i in range(200)
        ]
    )
    t0 = dt.datetime(2030, 4, 1, 4, 30, tzinfo=dt.UTC)
    Downtime.objects.bulk_create(
        [
            Downtime(
                machine=m,
                kind="PLANNED_SERVICE",
                reason_text="سرویس ساختگی",
                start_at=t0,
                estimated_recovery_at=t0 + dt.timedelta(hours=2),
                recorded_by=pm.user,
            )
            for m in machines
        ]
    )
    plm = holder("planning_manager")
    sc_rows = CapacityScenario.objects.bulk_create(
        [
            CapacityScenario(
                code=f"SYN-PERF-{i:04d}",
                title_fa=f"سناریوی ساختگی {i}",
                kind="WHAT_IF",
                horizon_from=f5.at(0),
                horizon_to=f5.at(24 * 14),
                created_by=plm.user,
            )
            for i in range(500)
        ]
    )
    sc = sc_rows[0]
    for _ in range(200):
        f5.finish(f5.run(sc, plm.user))  # SUCCEEDED synthetic runs (one active run per scenario at a time)
    c = session_client(plm.user)
    c_pm = session_client(pm.user)
    reads: list[tuple[str, Any, str, dict[str, Any]]] = [
        ("scenarios_500", c, "/planning/capacity-scenarios", {}),
        ("scenario_runs_200", c, f"/planning/capacity-scenarios/{sc.pk}/runs", {}),
        ("machines_200", c_pm, "/maintenance/machines", {}),
        ("downtimes_200", c_pm, "/maintenance/downtimes", {}),
        ("roster_300", c_pm, "/resources/workforce", {}),
        (
            "capacity_300_persons_31_days",
            c,
            "/planning/capacity/available",
            {"first_day": "2030-03-01", "last_day": "2030-03-31"},
        ),
    ]
    results: dict[str, Any] = {}
    for name, client, url, params in reads:
        body = _ok(client, url, params)
        size = len(body.get("items", body.get("persons", [])))
        stats = _latency(functools.partial(_ok, client, url, params), ITERATIONS)
        results[name] = {**stats, "first_page_items": size}
        assert stats["p95_ms"] <= LIST_P95_BUDGET_MS, (name, stats)
    assert results["capacity_300_persons_31_days"]["first_page_items"] == 300
    _record(
        "phase05_list_endpoints", {"iterations": ITERATIONS, "budget_p95_ms": LIST_P95_BUDGET_MS, **results}
    )
