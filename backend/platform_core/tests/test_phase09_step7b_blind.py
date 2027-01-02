"""PHASE_09 / 09.7b (F-2, NOTES §42): while a count is OPEN, whoever started it or counted in it reads no
quantity of the counted place and no sum that tells it, in any answer. Real sessions, real PostgreSQL,
SYNTHETIC goods.

``wo`` starts, ``wo2`` counts, ``wm`` decides and had no hand in it. Seven pieces lie in ``a``, and no other
quantity of the world is seven, so the number itself is looked for in the raw answers."""

from __future__ import annotations

import re
from typing import Any, Final

import pytest
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.services import counts, stock
from platform_core.dispatch.stock_models import FgCount, FgReceipt, FgReceiptDiscrepancy

from .phase09_api import READS, call, check, cl, ok, refused
from .phase09_delivery_world import Depot, depot

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
FLAG: Final = "hidden_by_count"
SEVEN: Final = re.compile(r'"(?!row_version|line_no|seq)\w+":\s*7\s*[,}\]]')
NOW: Final = {"as_of", "checked_at"}
# the row of ``rec`` itself and what hides with it: operation -> the fields that are null for a counter
HIDES: Final[dict[str, set[str]]] = {
    "listFgStock": {"on_hand_qty", "picked_qty", "dispatchable_qty"},
    "listFgReceipts": {"released_qty", "counted_qty"},
    "getFgReceipt": {"released_qty", "counted_qty"},
    "listFgLedger": {"qty"},
    "listFgDiscrepancies": {"released_qty", "counted_qty"},
    "listReceivableReleases": {"released_qty", "received_qty", "receivable_qty"},
    "getFgSummary": {"receivable_qty", "dispatchable_qty"},
    "listOpenCommitments": {"dispatchable_qty"},
    "listShipments": {"qty"},
    "getShipment": {"qty"},
    "listReturns": {"qty", "counted_qty"},
    "getReturn": {"qty", "counted_qty"},
}


@pytest.fixture
def w() -> Depot:
    """``rec``: 8 of 10 received in ``b``, 7 moved to ``a``, 2 of them picked. A second release is short by
    one and lies in ``a`` too. One piece left, came back, was good and went to ``a``."""
    w = depot(stored=0)
    w.receive(8, loc=w.b)
    w.move(7, w.b, w.a)
    w.second = w.release(4)  # type: ignore[attr-defined]
    w.receive(3, rec=w.second, loc=w.a, final=True)  # type: ignore[attr-defined]
    w.picked = w.pick(w.plan(2))  # type: ignore[attr-defined]
    sent = w.gone(1, None, (w.rec, w.b, 1))
    w.deliver(sent, 1)
    w.home = w.count_in(w.back(sent, 1), 1)  # type: ignore[attr-defined]
    w.judged(w.home, ("RELEASED", 1, w.rec))  # type: ignore[attr-defined]
    w.close(w.home)  # type: ignore[attr-defined]
    return w


def asked(w: Any) -> dict[str, Any]:
    """Every read that has a quantity, with its record."""
    records = {
        "getFgReceipt": FgReceipt.objects.get(qc_release=w.rec),
        "getShipment": w.picked,
        "getReturn": w.home,
    }
    return {op: records.get(op) for op in HIDES}


def leaves(a: Any, b: Any, path: tuple[Any, ...] = ()) -> list[tuple[tuple[Any, ...], Any, Any]]:
    """Where two answers of the same shape differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        assert a.keys() == b.keys(), path
        return [x for k in a if k not in NOW for x in leaves(a[k], b[k], (*path, k))]
    if isinstance(a, list) and isinstance(b, list):
        assert len(a) == len(b), path  # no row is missing
        return [x for i, (p, q) in enumerate(zip(a, b, strict=True)) for x in leaves(p, q, (*path, i))]
    return [] if a == b else [(path, a, b)]


def start(w: Depot, loc: FgLocation | None = None, *, line: bool = True) -> FgCount:
    c = w.count(loc)
    if line:
        w.call(counts.record_count_line, w.wo2, c, **w.line(5))
    c.refresh_from_db()
    return c


def read(who: Any, w: Any) -> dict[str, Any]:
    c = cl(who)
    return {op: call(c, op, record) for op, record in asked(w).items()}


def test_every_read_hides_the_place_from_its_counters_and_from_nobody_else(w: Depot) -> None:
    before = {op: ok(r, op) for op, r in read(w.wo, w).items()}
    assert all(FLAG in str(x) for x in before.values())
    count = start(w)
    others = read(w.wm, w)
    assert sum(bool(SEVEN.search(r.content.decode())) for r in others.values()) >= 2  # stock and ledger
    for op, r in others.items():
        assert leaves(before[op], ok(r, op)) == [], op
    for counter in (w.wo, w.wo2):
        for op, r in read(counter, w).items():
            seen, found = ok(r, op), leaves(ok(others[op], op), check(r, op))
            assert not SEVEN.search(r.content.decode()), (op, r.content)
            flags = [x for x in found if x[0][-1] == FLAG]
            values = [x for x in found if x[0][-1] != FLAG]
            assert {n for _p, _a, n in flags} == {count.count_no} and {x[0][-1] for x in values} == HIDES[op]
            assert all(was is not None and now is None for _p, was, now in values), (
                op
            )  # null, never another number
            # every row with a null says why
            assert {p[:-1] for p, *_ in values} <= {p[:-1] for p, *_ in flags} | {
                (*p[:-1], k, i) for p, *_ in flags for k in ("outcomes",) for i in range(9)
            }
            assert seen  # valid against the contract
    w.call(counts.submit_count, w.wo2, count)
    for counter in (w.wo, w.wo2):
        for op, r in read(counter, w).items():
            assert leaves(before[op], ok(r, op)) == [], op


def test_every_read_is_covered(w: Depot) -> None:
    """The reads without an entry in ``HIDES`` have no quantity of the store."""
    assert set(READS) - set(HIDES) == {
        "checkShipmentEligibility",  # reasons only
        "getDispatchSummary",  # numbers of shipments
        "getFgCount",  # below
        "listFgCounts",
        "getSalesDocument",  # what the paper says
        "listSalesDocuments",
        "getSerialCloseout",  # what has left
        "listFgCountGoods",  # blind by contract
        "listFgLocations",  # no sum
    }
    start(w)
    for op, record in (("checkShipmentEligibility", w.picked), ("getSerialCloseout", w.rec.serial_id)):  # type: ignore[attr-defined]
        other, counter = (ok(call(cl(x), op, record), op) for x in (w.wm, w.wo))
        assert leaves(other, counter) == []


def test_what_stays_and_the_sums_that_do_not(w: Depot) -> None:
    """Of the other place of the same release only the free pieces are hidden; its history is hidden, because
    it tells the rest. A release that does not lie here is untouched."""
    far, free = FgLocation.objects.get(pk=w.b.pk), w.release(2)
    w.receive(2, rec=free, loc=far)
    count = start(w)
    wo = cl(w.wo)
    rows = ok(call(wo, "listFgStock"), "listFgStock")["items"]
    at = {(r["qc_release_id"], r["location_id"]): r for r in rows}
    assert at[str(free.pk), str(far.pk)]["dispatchable_qty"] is not None
    assert at[str(free.pk), str(far.pk)][FLAG] is None
    here = at[str(w.rec.pk), str(w.a.pk)]
    assert (here["on_hand_qty"], here["picked_qty"], here["dispatchable_qty"]) == (None, None, None)
    assert here[FLAG] == count.count_no and here["blocked_reasons"] == []
    ledger = ok(call(wo, "listFgLedger"), "listFgLedger")["items"]
    assert all((e["qty"] is None) == (e["qc_release_id"] != str(free.pk)) for e in ledger)
    assert all(e["kind"] and e["recorded_at"] for e in ledger)  # the row stays


def test_the_rest_of_the_release_in_another_place(w: Depot) -> None:
    """One piece of ``rec`` more goes back to ``b``: it is shown, without the sum."""
    w.move(1, w.a, w.b)
    start(w)
    rows = ok(call(cl(w.wo), "listFgStock", None, {"location_id": w.b.pk}), "listFgStock")["items"]
    (r,) = [x for x in rows if x["qc_release_id"] == str(w.rec.pk)]
    assert (r["on_hand_qty"], r["picked_qty"], r["dispatchable_qty"]) == (1, 0, None) and r[FLAG]


def test_writes_answer_without_the_number_and_are_not_blocked(w: Depot) -> None:
    """The warehouse goes on in the place during the count, also through the person who counts it."""
    start(w)
    wo, other, more = cl(w.wo), cl(w.both), w.release(5)
    for who, shown in ((wo, False), (other, True)):
        for src, dst in ((w.a, w.b), (w.b, w.a)):
            (e,) = ok(call(who, "moveFgStock", None, w.moving(1, src, dst)), "moveFgStock", 201)["entries"]
            assert (e["qty"] == 1 and e[FLAG] is None) if shown else (e["qty"] is None and e[FLAG])
        r = ok(call(who, "postFgReceipt", None, w.receipt(1, rec=more)), "postFgReceipt", 201)
        assert r["counted_qty"] == (1 if shown else None) and r["released_qty"] == (5 if shown else None)
        receipt = FgReceipt.objects.get(pk=r["receipt_id"])
        r = ok(
            call(who, "matchReceiptDocument", receipt, {"erp_document_ref": f"SYN-{shown}"}),
            "matchReceiptDocument",
        )
        assert r["counted_qty"] == (1 if shown else None)
        sh = w.plan(1)
        r = ok(call(who, "pickShipment", sh, {"lines": w.goods_for(sh)}), "pickShipment")
        (line,) = r["lines"]
        assert line["qty"] == 1 and line["picks"][0]["qty"] == (1 if shown else None)
    # a refusal says that there is less, not how much
    r = call(wo, "moveFgStock", None, w.moving(9, w.a, w.b))
    refused(r, "moveFgStock", 409, "STATE_TRANSITION_NOT_ALLOWED", "STOCK_NOT_AVAILABLE")
    assert not re.search(
        r":\s*\d+\s*[,}]", r.content.decode().replace('"status": 409', "").replace('"status":409', "")
    )


def test_returned_goods_in_a_counted_quarantine_are_shown(w: Depot) -> None:
    """REV-1962: they have no release, so no count can count them, and the return can be closed. Goods of a
    release in the same place stay hidden."""
    w.move(2, w.a, w.q)
    sent = w.gone(3)
    w.deliver(sent, 3)
    r = w.count_in(w.back(sent, 3), 3)
    w.judged(r, ("RELEASED", 2, w.rec), ("SCRAP", 1, w.rec))
    start(w, w.q, line=False)
    manager, c = cl(w.wm), cl(w.wo)
    query = {"location_id": w.q.pk}
    assert ok(call(c, "getReturn", r), "getReturn") == ok(call(manager, "getReturn", r), "getReturn")
    rows = {x["return_id"]: x for x in ok(call(c, "listFgStock", None, query), "listFgStock")["items"]}
    assert (rows[str(r.pk)]["on_hand_qty"], rows[str(r.pk)][FLAG]) == (3, None)
    assert rows[None]["on_hand_qty"] is None and rows[None]["qc_release_id"] == str(w.rec.pk)
    goods = ok(call(c, "listFgCountGoods", FgCount.objects.get(state="OPEN")), "listFgCountGoods")["items"]
    assert [g["qc_release_id"] for g in goods] == [str(w.rec.pk)]  # what the count can count
    parts = ok(call(c, "getReturn", r), "getReturn")["decided_parts"]
    places = {"RELEASED": str(w.b.pk)}
    given = [{**x, "to_location_id": places.get(x["disposition"])} for x in parts]
    done = ok(call(c, "closeReturn", r, {"outcomes": given}), "closeReturn")
    assert done["state"] == "CLOSED" and done[FLAG] is None and sum(x["qty"] for x in done["outcomes"]) == 3
    entries = ok(call(c, "listFgLedger"), "listFgLedger")["items"]
    of = {e["kind"]: e for e in entries if e["return_id"] == str(r.pk)}
    assert {k: e["qty"] for k, e in of.items()} == {"RETURN_IN": 3, "RETURN_RELEASED": 2, "RETURN_SCRAP": 1}
    assert all(e["qty"] is None for e in entries if e["qc_release_id"] == str(w.rec.pk))


def test_the_good_part_of_a_return_is_hidden_where_it_lies(w: Depot) -> None:
    """Closed into ``a`` by the counter of ``a`` himself, and moved there later from another place."""
    sent = w.gone(4)
    w.deliver(sent, 4)
    one, two = (w.count_in(w.back(sent, 2), 2) for _ in range(2))
    for r in (one, two):
        w.judged(r, ("RELEASED", 2, w.rec))
    w.close(two, outcomes=w.outcomes(two, w.b))
    start(w)
    c = cl(w.wo)
    assert ok(call(c, "getReturn", two), "getReturn")["qty"] == 2
    done = ok(call(c, "closeReturn", one, {"outcomes": w.outcomes(one)}), "closeReturn")
    new = w.new_release(two)
    w.call(stock.move_stock, w.both, **w.moving(1, w.b, w.a, qc_release_id=new.pk))
    for seen in (done, ok(call(c, "getReturn", two), "getReturn")):
        assert (seen["qty"], seen["counted_qty"]) == (None, None)
        assert [x["qty"] for x in seen["outcomes"]] == [None]
        assert seen[FLAG]
    entries = ok(call(c, "listFgLedger"), "listFgLedger")["items"]
    mine = [e for e in entries if e["return_id"] in (str(one.pk), str(two.pk))]
    assert len(mine) == 4 and all(e["qty"] is None and e[FLAG] for e in mine)


def test_another_count_of_the_place_is_hidden_and_his_own_is_not(w: Depot) -> None:
    old = w.counted(6)  # started by wo, counted by wo2
    with_rights = w.all
    c = cl(with_rights)
    assert ok(call(c, "getFgCount", old), "getFgCount")["lines"][0]["counted_qty"] == 6
    mine = FgCount.objects.get(
        pk=ok(call(c, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)["count_id"]
    )
    (line,) = ok(call(c, "recordFgCountLine", mine, w.line(5)), "recordFgCountLine")["lines"]
    assert (line["counted_qty"], line[FLAG]) == (5, None)
    (line,) = ok(call(c, "getFgCount", old), "getFgCount")["lines"]
    assert (line["counted_qty"], line["expected_qty"], line[FLAG]) == (None, None, mine.count_no)
    (line,) = ok(call(cl(w.wm), "getFgCount", old), "getFgCount")["lines"]
    assert (line["counted_qty"], line["expected_qty"], line[FLAG]) == (6, 7, None)
    ok(call(c, "submitFgCount", mine), "submitFgCount")
    assert ok(call(c, "getFgCount", old), "getFgCount")["lines"][0]["counted_qty"] == 6


def test_a_cancelled_count_hides_nothing_any_more(w: Depot) -> None:
    """09.7d: and a second count of the same place still does."""
    before = {op: ok(r, op) for op, r in read(w.wo, w).items()}
    first, second = start(w, line=False), start(w, line=False)
    for count, hidden in ((first, True), (second, False)):
        ok(call(cl(w.wo), "cancelFgCount", count, {"reason": "SYNTHETIC"}), "cancelFgCount")
        for op, r in read(w.wo, w).items():
            assert bool(leaves(before[op], ok(r, op))) == hidden, op


def test_one_switch_gives_the_former_answers(w: Depot) -> None:
    start(w)
    with override_settings(FG_COUNT_HIDES_STOCK=False):
        for op, r in read(w.wo, w).items():
            assert leaves(ok(call(cl(w.wm), op, asked(w)[op]), op), ok(r, op)) == [], op
        assert all(x[FLAG] is None for x in ok(call(cl(w.wo), "listFgStock"), "listFgStock")["items"])


@pytest.mark.parametrize("counting", [True, False])
def test_the_cost_is_bounded(w: Depot, counting: bool) -> None:
    """One query for everybody, at most two more for a counter, and not one per row."""
    if counting:
        start(w)
    c = cl(w.wo)
    for op in sorted(HIDES):
        record = asked(w)[op]
        sizes: list[dict[str, Any] | None] = (
            [{"page_size": n} for n in (1, 50)] if op.startswith("list") else [None]
        )
        used: dict[tuple[bool, int], int] = {}
        for on in (False, True):
            for i, size in enumerate(sizes):
                with override_settings(FG_COUNT_HIDES_STOCK=on), CaptureQueriesContext(connection) as sql:
                    ok(call(c, op, record, size), op)
                used[on, i] = len(sql)
        more = [used[True, i] - used[False, i] for i in range(len(sizes))]
        assert all(1 <= n <= (3 if counting else 1) for n in more), (op, used)  # also on the longer page


def test_the_discrepancy_answer_hides_it_too(w: Depot) -> None:
    """A manager who counts and answers the discrepancy of goods in the place."""
    w.call(counts.start_count, w.all, location_id=w.a.pk)
    d = FgReceiptDiscrepancy.objects.get()
    data = {"resolution": "CONFIRMED_MISSING", "reason": "SYNTHETIC"}
    r = ok(call(cl(w.all), "resolveFgDiscrepancy", d, data), "resolveFgDiscrepancy")
    assert (r["released_qty"], r["counted_qty"], r["state"]) == (None, None, "RESOLVED") and r[FLAG]
