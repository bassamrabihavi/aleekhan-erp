"""PHASE_09 / 09.7 performance evidence (marker ``perf``; run with ``pytest -m perf``). SYNTHETIC data only.

Same conventions as ``test_perf_phase01`` .. ``test_perf_phase06``: real PostgreSQL test database, in-process
Django test client (no proxy, no gunicorn). The times describe the machine that ran them
(``ALEEKHAN_MACHINE``); every budget is a TECHNICAL DEFAULT guard against a gross regression, not an SLA.
``ALEEKHAN_PERF_OUT=<file>`` writes the numbers as JSON. Permissions exist only through the test seed.

One world for all measurements (building it takes minutes), made with the row builders, so every trigger runs:

* :data:`SERIALS` serials of 10 pieces. A third has left in ten shipments of one piece (one answered by the
  customer, one piece asked back), a third in three (the rest is planned, and a second release has a
  discrepancy), a third waits with three plans and a second release that the store has not received;
* :data:`MOVES` moves in the stock ledger, :data:`COUNTS` submitted counts of other locations.

1. every list (the first page of 50), both summaries, one shipment, its eligibility and a closeout: p95, and
   the number of queries for a page of 5 and of 50. It is the same, except for the two lists of the
   integration notes s.31 that ask once more per batch and per waiting count;
2. pick, departure and customer receipt over HTTP under this volume: p95, and the queries of a departure of
   one and of five lines.
"""

from __future__ import annotations

import functools
import time
import uuid
from typing import Any, Final

import pytest
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.engine_fixtures import network as set_network
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.models import DispatchShipment
from platform_core.dispatch.stock_models import FgStockLedgerEntry
from platform_core.engine.context import db_now

from .phase09_api import call, cl, ok
from .phase09_delivery_world import Depot, depot, ordered, with_package
from .test_perf_phase01 import RATES, _latency, _record

pytestmark = [pytest.mark.perf]
SERIALS: Final = 240
MOVES: Final = 10_000
COUNTS: Final = 60
ITERATIONS: Final = 15
P95_BUDGET_MS: Final = 5000.0  # TECHNICAL DEFAULT, same guard as PHASE_05 and PHASE_06
SMALL, FULL = 5, 50
# one query more per row that it concerns (integration notes s.31, gaps)
GROWS: Final = {"listReceivableReleases", "listFgCounts"}
# of any read whose number does not grow. The summary asks for the permission once per table: 66 at any volume
MAX_QUERIES: Final = 70
MAX_PER_LINE: Final = 25  # of a departure, for one more line with its own serial, document, release and pick


class Volume:
    """What the module docstring says; :attr:`ready` are matched shipments whose goods lie in the store."""

    def __init__(self, w: Depot) -> None:
        self.w, self.by = w, user()
        self.ready: list[tuple[DispatchShipment, Any, Any]] = []
        self.gone = 0
        kind = f2.product_type()
        group = f2.category(kind)
        for i in range(SERIALS):
            goods = p8.Goods(grades=w.goods.grades, ordered=_ordered_product(kind, group, i), standard=False)
            goods.spec = goods._standard(None, False)
            rec, loc = f9.in_store(goods, goods.released(10))
            dl = f9.document_for(goods.line, 10)
            departures = (10, 3, 0)[i % 3]
            for n in range(departures):
                sh = f9.shipped(goods, rec, loc, 1, dl)
                self.gone += 1
                if n == 0:
                    f9.deliver(sh, 1)
                    if departures == 10:
                        f9.authorize("AFTER_ACCEPTANCE", f9.sh_lines(sh)[0], 1)
            if departures < 10:
                f9.shipment_for(goods.line, 2)
                f9.matched_shipment(goods.line, 2, dl)
            if departures == 3:  # one piece fewer than released, in the last count: a discrepancy
                f9.receive(goods, goods.released(5), 4, location=loc, final_count=True)
            if departures == 0:
                self.ready.append((f9.matched_shipment(goods.line, 3, dl), rec, loc))
                goods.tell(goods.released(5).disposition)  # released and packed, not received
        for _ in range(COUNTS):
            f9.counted(f9.location(), w.rec, 0)
        there, back = w.a, w.b
        moves = [
            FgStockLedgerEntry(
                transaction_id=uuid.uuid4(), kind="MOVE", qc_release=w.rec, serial_id=w.rec.serial_id, qty=1,
                from_location=there if n % 2 == 0 else back, to_location=back if n % 2 == 0 else there,
                reason=f9.REASON, recorded_by=self.by,
            )
            for n in range(MOVES)
        ]  # fmt: skip
        FgStockLedgerEntry.objects.bulk_create(moves, batch_size=1000)
        p8.settle()
        with connection.cursor() as cur:
            cur.execute("ANALYZE")


def _ordered_product(kind: Any, group: Any, i: int) -> Any:
    """A confirmed line of 10 of a product of its own, all of one type (only 100 types have a number)."""
    made = f2.style(f2.product(kind, f"{i + 1:04d}"), group)
    revision = f2.style_revision(made)
    order, _lines, _by = f2.validated_order(chain=(made, revision), required_quality_requirement="A+")
    f2.confirm_order(order.pk, user())
    return with_package(CustomerOrderLine.objects.select_related("order", "serial").get(order=order))


def _queries(c: Any, name: str, record: Any, data: dict[str, Any] | None) -> int:
    with CaptureQueriesContext(connection) as seen:
        ok(call(c, name, record, data), name)
    return len(seen)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)
def test_perf_phase09_reads_and_departure(settings: Any) -> None:
    set_network(settings)
    w = depot()
    t0 = time.perf_counter()
    v = Volume(w)
    built = round(time.perf_counter() - t0, 1)
    c, counter = cl(w.wm), cl(w.wo)
    here = w.count(w.a)
    _reads(c, counter, v, here)
    _departures(v, built)


def _reads(c: Any, counter: Any, v: Volume, here: Any) -> None:
    lists = (
        "listFgLocations", "listReceivableReleases", "listFgReceipts", "listFgDiscrepancies", "listFgStock",
        "listFgLedger", "listFgCounts", "listOpenCommitments", "listSalesDocuments", "listShipments",
        "listReturns",
    )  # fmt: skip
    results: dict[str, Any] = {}
    for name in lists:
        small = _queries(c, name, None, {"page_size": SMALL})
        full = _queries(c, name, None, {"page_size": FULL})
        items = len(ok(call(c, name, None, {"page_size": FULL}), name)["items"])
        stats = _latency(functools.partial(call, c, name, None, {"page_size": FULL}), ITERATIONS)
        assert items == FULL, (name, items)  # or a page of 50 proves nothing
        results[name] = {**stats, "items": items, "queries_page_5": small, "queries_page_50": full}
        assert stats["p95_ms"] <= P95_BUDGET_MS, (name, stats)
        if name in GROWS:
            assert full - small <= FULL - SMALL, (name, small, full)
        else:
            assert small == full <= MAX_QUERIES, (name, small, full)
    sh = v.ready[0][0]
    for who, name, record in (
        (c, "getFgSummary", None),
        (c, "getDispatchSummary", None),
        (c, "getShipment", sh),
        (c, "checkShipmentEligibility", sh),
        (c, "getSerialCloseout", v.w.rec.serial_id),
        (counter, "listFgCountGoods", here),
    ):
        used = _queries(who, name, record, None)
        stats = _latency(functools.partial(call, who, name, record), ITERATIONS)
        results[name] = {**stats, "queries": used}
        assert stats["p95_ms"] <= P95_BUDGET_MS, (name, stats)
        assert used <= MAX_QUERIES, (name, used)
    _record(
        "phase09_reads",
        {
            "iterations": ITERATIONS,
            "budget_p95_ms": P95_BUDGET_MS,
            "serials": SERIALS + 1,
            "shipments": DispatchShipment.objects.count(),
            "departed": v.gone,
            "ledger_entries": FgStockLedgerEntry.objects.count(),
            **results,
        },
    )


def _departures(v: Volume, built: float) -> None:
    w, wo = v.w, cl(v.w.wo)
    times: dict[str, list[float]] = {"pickShipment": [], "dispatchShipment": [], "confirmCustomerReceipt": []}
    used: dict[str, set[int]] = {name: set() for name in times}

    def step(name: str, sh: DispatchShipment, data: dict[str, Any]) -> None:
        t0 = time.perf_counter()
        with CaptureQueriesContext(connection) as seen:
            ok(call(wo, name, sh, data), name)
        times[name].append((time.perf_counter() - t0) * 1000)
        used[name].add(len(seen))

    for sh, rec, loc in v.ready[:ITERATIONS]:
        step("pickShipment", sh, {"lines": w.goods_for(sh, (rec, loc, 3))})
        step("dispatchShipment", sh, {"left_at": db_now()})
        step("confirmCustomerReceipt", sh, w.said(sh, 3))
    one = max(used["dispatchShipment"])

    lines, stored, standard = ordered(5), [], None
    for ln in lines:
        goods = p8.Goods(grades=w.goods.grades, ordered=with_package(ln), standard=False)
        standard = goods.spec = standard or goods._standard(None, False)  # one standard for one customer
        stored.append(f9.in_store(goods, goods.released(10)))
    docs = f9.document(lines[0].order.customer)
    rows = [f9.document_line(docs, ln, 10, no) for no, ln in enumerate(lines, 1)]
    five = f9.shipment(lines[0].order.customer)
    for no, ln in enumerate(lines, 1):
        f9.shipment_line(five, ln, 1, no)
    f9.match(five, rows)
    f9.pick(five, [(sl, *place, 1) for sl, place in zip(f9.sh_lines(five), stored, strict=True)])
    with CaptureQueriesContext(connection) as seen:
        ok(call(wo, "dispatchShipment", five, {"left_at": db_now()}), "dispatchShipment")
    per_line = (len(seen) - one) / 4
    out: dict[str, Any] = {}
    for name, ms in times.items():
        ms.sort()
        p95 = round(ms[max(0, int(0.95 * len(ms)) - 1)], 1)
        out[name] = {"n": len(ms), "p50_ms": round(ms[len(ms) // 2], 1), "p95_ms": p95,
                     "max_ms": round(ms[-1], 1), "queries_max": max(used[name])}  # fmt: skip
        assert p95 <= P95_BUDGET_MS, (name, p95)
        assert max(used[name]) - min(used[name]) <= 2, (name, used[name])  # nothing grows with the volume
    assert per_line <= MAX_PER_LINE, per_line
    _record(
        "phase09_departure",
        {"budget_p95_ms": P95_BUDGET_MS, "world_build_s": built, "queries_five_lines": len(seen),
         "queries_per_more_line": per_line, **out},
    )  # fmt: skip
