"""PHASE_07 performance evidence (marker ``perf``): the lists of batches with the material of every order
(REV-2150).

Conventions of ``test_perf_phase01`` .. ``06``: real PostgreSQL, in-process, synthetic data; the budget is a
technical default against gross regressions, not a promise. ``ALEEKHAN_PERF_OUT=<file>`` writes the numbers as
JSON.

One line, 20 orders of 5 batches, two items each: counted deliveries, returns without a request, every third
order with a delivery nobody counted. Pages of 100 rows: batches, work orders, deliveries; the board of the
cutting; own work of an operator; the operations of one batch."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.engine_fixtures import network as set_network
from platform_core.production import models as m
from platform_core.production import ports

from .phase07_api import Person
from .phase07_floor import doubles
from .phase07_material import MaterialPlant, real_material
from .test_perf_phase01 import RATES, _latency, _record

__all__ = ["doubles"]
pytestmark = [pytest.mark.perf, pytest.mark.django_db, pytest.mark.usefixtures("clear_cache")]
ORDERS, BATCHES, ITERATIONS = 20, 5, 15
BUDGET_MS = 5000.0  # TECHNICAL DEFAULT, same guard as PHASE_05 and 06


@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_phase07_lists_of_batches(settings: Any, doubles: Any) -> None:
    ensure_migration_seeds()
    set_network(settings)
    with ports.connected(real_material(doubles)):
        plants: list[MaterialPlant] = []
        for i in range(ORDERS):
            p = MaterialPlant("2", "0.5", quantity=BATCHES)
            if plants:  # every order on the line of the first one
                p.line, p.sup, p.operator, p.member = (
                    plants[0].line, plants[0].sup, plants[0].operator, plants[0].member)  # fmt: skip
            p.running(*[1] * BATCHES)
            p.stock(0)
            p.stock(1)
            p.separate()
            for item, n in ((0, "10"), (1, "2.5")):
                p.accept(p.issue(item, n), n, *[p.batch(b) for b in range(BATCHES)])
            if i % 3 == 0:
                p.more(0, "1")
            p.give_back("0.5")
            plants.append(p)
        sup, op, pm = Person(plants[0].sup), Person(plants[0].operator), Person(plants[0].pm)
        day = "/production"
        out: dict[str, Any] = {"orders": ORDERS, "batches": m.WorkBatch.objects.count(), "statements": {}}
        for name, who, path, query in (
            ("batches", sup, f"{day}/batches", {"page_size": 100}),
            ("batches_all_lines", pm, f"{day}/batches", {"page_size": 100}),
            ("work_orders", sup, f"{day}/work-orders", {"page_size": 100}),
            ("material_receipts", sup, f"{day}/material-receipts", {"page_size": 100}),
            ("receipts_to_count", sup, f"{day}/material-receipts", {"count_status": "WAITS"}),
            ("cutting_board", sup, f"{day}/cutting-board", {"page_size": 100}),
            ("line_board", sup, f"{day}/line-board", {}),
            ("own_work", op, f"{day}/terminal/my-work", {}),
            ("operations", sup, f"{day}/batches/{plants[0].batch().pk}/operations", {}),
        ):
            with CaptureQueriesContext(connection) as seen:
                who.get(path, **query)
            out["statements"][name] = len(seen)
            out[name] = _latency(lambda w=who, p=path, q=query: w.get(p, **q), ITERATIONS)  # type: ignore[misc]
        _record("phase07_lists_of_batches", out)
        for name, n in out["statements"].items():
            assert n <= 90, (name, n)  # never one per batch and lot
            assert out[name]["p95_ms"] <= BUDGET_MS, name
