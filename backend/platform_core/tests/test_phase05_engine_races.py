"""REV-0525 - the solver never holds a lock during the search and its result write is ONE short transaction
with a bounded lock wait (PostgreSQL, two connections, committed rows; synthetic data only).

* during the search (``before_solve`` hook) a second connection can lock the run row and the machine row
  with ``NOWAIT``: ``execute_run`` holds no transaction and no row lock while CP-SAT searches;
* a second session holds the machine row (``FOR UPDATE``, e.g. a retire in progress); the result write reads
  the machine ``FOR SHARE`` (0047 allocation guard) and waits at most ``WorkerPolicy.lock_timeout_ms``: the
  run ends FAILED ``RESOURCE_LOCK_TIMEOUT``, nothing of the result is kept (no allocation, no violation),
  the job is FAILED and the blocking session was proven to block (``pg_blocking_pids``);
* once the lock is gone a new run of the same scenario succeeds.

Committed rows are removed by the transactional flush (``audit_cleanup``)."""

from __future__ import annotations

import queue
import threading
import time
import uuid
from typing import Any

import pytest
from django.db import connection, connections

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import ensure_catalogue, ensure_migration_seeds
from platform_core.jobs.models import JobRun
from platform_core.planning import runs, scenarios
from platform_core.planning.models import ConstraintViolation, ResourceAllocation

from . import phase05_world as w5
from .phase05_world import H0, OpSpec


@pytest.fixture
def phase05_race(audit_cleanup: None) -> None:
    ensure_migration_seeds()  # an earlier transactional flush removed the seeded rows (DEC-053 upload types)
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase05_race")]

WAIT_S = 15.0


def _world() -> tuple[w5.World, Any]:
    import datetime as dt

    p = w5.people()
    specs = [OpSpec("10", kind="MACHINE", skills=("K",), machines=("MC",), machine_min="3")]
    w = w5.world(p, specs, n=1, machine_classes=("MC",))
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    w5.add_machine(w, "M1", "L1", "MC")
    sc = scenarios.create_scenario(
        p["plm"].caller,
        code=f"SYN-SC-{uuid.uuid4().hex[:8].upper()}",
        title_fa="سناریوی ساختگی",
        kind="WHAT_IF",
        horizon_from=H0,
        horizon_to=H0 + dt.timedelta(days=2),
    )
    sc = scenarios.set_scenario_scope(
        p["plm"].caller, sc.pk, expected_version=sc.row_version, order_line_ids=w.order_line_ids
    )
    return w, sc


def _other_connection(sql: str, params: list[Any]) -> Any:
    """Run ``sql`` on a fresh connection (own transaction, rolled back); return the rows or the error."""
    out: list[Any] = [None]

    def worker() -> None:
        try:
            with connections["default"].cursor() as cur:
                cur.execute("BEGIN")
                cur.execute(sql, params)
                out[0] = cur.fetchall()
                cur.execute("ROLLBACK")
        except BaseException as exc:  # asserted by the test
            out[0] = exc
        finally:
            connections.close_all()

    t = threading.Thread(target=worker)
    t.start()
    t.join(timeout=WAIT_S)
    assert not t.is_alive()
    return out[0]


def test_no_lock_is_held_during_the_search() -> None:
    w, sc = _world()
    r, _ = runs.start_scenario_run(w.p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    seen: dict[str, Any] = {}

    def during_search(run_id: uuid.UUID) -> None:
        seen["atomic"] = connection.in_atomic_block
        seen["run"] = _other_connection(
            "SELECT state FROM planning_scenario_run WHERE id = %s FOR UPDATE NOWAIT", [run_id]
        )
        seen["machine"] = _other_connection(
            "SELECT id FROM maintenance_machine WHERE id = %s FOR UPDATE NOWAIT", [w.machines["M1"].pk]
        )

    out = runs.execute_run(r.pk, hooks=runs.RunHooks(before_solve=during_search))
    assert seen["atomic"] is False
    assert seen["run"] == [("RUNNING",)], seen["run"]  # no lock on the run row during the search
    assert seen["machine"] == [(w.machines["M1"].pk,)], seen["machine"]
    assert out.state == "SUCCEEDED" and ResourceAllocation.objects.filter(run=out).count() == 2


def test_result_write_waits_bounded_for_a_machine_lock_and_keeps_nothing() -> None:
    w, sc = _world()
    machine_id = w.machines["M1"].pk
    r, _ = runs.start_scenario_run(w.p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    locked = threading.Event()
    release = threading.Event()
    pids: queue.Queue[int] = queue.Queue()

    def holder() -> None:
        try:
            with connections["default"].cursor() as cur:
                cur.execute("BEGIN")
                cur.execute("SELECT pg_backend_pid()")
                pids.put(cur.fetchone()[0])
                cur.execute("SELECT id FROM maintenance_machine WHERE id = %s FOR UPDATE", [machine_id])
                locked.set()
                release.wait(WAIT_S)
                cur.execute("ROLLBACK")
        finally:
            connections.close_all()

    t = threading.Thread(target=holder)
    t.start()
    assert locked.wait(WAIT_S)
    holder_pid = pids.get(timeout=WAIT_S)
    blocked: dict[str, bool] = {"seen": False}
    stop = threading.Event()

    def watch() -> None:  # proves the write really waited for the holder (not another failure)
        try:
            with connections["default"].cursor() as cur:
                while not stop.is_set():
                    cur.execute(
                        "SELECT count(*) FROM pg_stat_activity WHERE %s = ANY(pg_blocking_pids(pid))",
                        [holder_pid],
                    )
                    if cur.fetchone()[0]:
                        blocked["seen"] = True
                        return
                    time.sleep(0.02)
        finally:
            connections.close_all()

    watcher = threading.Thread(target=watch)
    watcher.start()
    t0 = time.monotonic()
    try:
        out = runs.execute_run(r.pk, policy=runs.WorkerPolicy(lock_timeout_ms=1500))
    finally:
        stop.set()
        watcher.join(timeout=WAIT_S)
        release.set()
        t.join(timeout=WAIT_S)
    waited = time.monotonic() - t0
    assert blocked["seen"], "the result write did not wait for the machine lock"
    assert (out.state, out.error_code, out.stop_reason) == ("FAILED", "RESOURCE_LOCK_TIMEOUT", "ERROR")
    assert waited < 1.5 + 10  # bounded: the lock timeout, never the holder's whole transaction
    assert not ResourceAllocation.objects.filter(run=out).exists()
    assert not ConstraintViolation.objects.filter(run=out).exists()
    assert JobRun.objects.get(pk=out.job_run_id or uuid.uuid4()).state == "FAILED"
    again, _ = runs.start_scenario_run(w.p["plm"].caller, sc.pk, idempotency_key=uuid.uuid4())
    assert runs.execute_run(again.pk).state == "SUCCEEDED"
