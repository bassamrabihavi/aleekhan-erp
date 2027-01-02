"""PHASE_09 / 09.4 part B (work-ahead), the store over HTTP: receipts, discrepancies, moves, blocked goods,
blind counts, lists and figures. Every response is checked against ``docs/api/planned/phase-09.yaml``; the
rules themselves are proven in ``test_phase09_stock_engine*``. SYNTHETIC values only."""

from __future__ import annotations

import itertools
import re
import uuid
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase02_engine import holder
from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.services import stock_reads
from platform_core.dispatch.stock_models import (
    FgCount,
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockLedgerEntry,
)
from platform_core.production.models import FgReceiptMirror

from .phase01_api import idem
from .phase09_api import Unchanged, call, cl, ok, refused, url
from .phase09_stock_world import Shop, shop
from .phase09_world import NOTE

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
CONFLICT, BAD, MAKER = "STATE_TRANSITION_NOT_ALLOWED", "VALIDATION_FAILED", "SELF_APPROVAL_FORBIDDEN"


@pytest.fixture
def w() -> Shop:
    return shop()


def items(c: Any, operation: str, **query: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = ok(call(c, operation, None, query), operation)["items"]
    return out


# ------------------------------------------------------------------------------------------- receipts
def test_a_short_receipt_and_its_discrepancy(w: Shop) -> None:
    """QC released 10, the store counts 7 and nothing more comes (DEC-126)."""
    wo, wm = cl(w.wo), cl(w.wm)
    (row,) = items(wo, "listReceivableReleases")
    assert (row["released_qty"], row["received_qty"], row["receivable_qty"]) == (10, 0, 10)
    r = call(wo, "postFgReceipt", None, w.receipt(11))
    refused(r, "postFgReceipt", 400, BAD, "RECEIPT_EXCEEDS_RELEASE")
    got = ok(call(wo, "postFgReceipt", None, w.receipt(7, final=True)), "postFgReceipt", 201)
    assert (got["state"], got["counted_qty"], got["counted_by"]) == ("DISCREPANCY", 7, str(w.wo.pk))
    assert got["counted_at"].endswith("Z") and FgReceiptMirror.objects.get().qty == 7
    assert items(wo, "listFgReceipts", state="DISCREPANCY") == [got]

    (d,) = items(wm, "listFgDiscrepancies")
    assert (d["released_qty"], d["counted_qty"], d["state"], d["resolution"]) == (10, 7, "OPEN", None)
    short, name = FgReceiptDiscrepancy.objects.get(), "resolveFgDiscrepancy"
    answer = {"resolution": "GOODS_FOUND", "reason": NOTE}
    refused(call(wm, name, short, answer), name, 409, CONFLICT, "GOODS_NOT_RECEIVED")
    by_system = {**answer, "resolution": "RECEIPT_RETURNED"}  # only the system says that
    refused(call(wm, name, short, by_system), name, 400, BAD)
    done = ok(call(wm, name, short, {**answer, "resolution": "CONFIRMED_MISSING"}), name)
    assert (done["state"], done["resolved_by"], done["reason"]) == ("RESOLVED", str(w.wm.pk), NOTE)

    receipt, name = FgReceipt.objects.get(), "matchReceiptDocument"
    assert ok(call(wo, "getFgReceipt", receipt), "getFgReceipt")["state"] == "RECEIVED"
    matched = ok(call(wo, name, receipt, {"erp_document_ref": " SYN-77 "}), name)
    assert (matched["state"], matched["erp_document_ref"]) == ("ERP_MATCHED", "SYN-77")
    assert matched["row_version"] > got["row_version"]
    refused(call(wo, name, receipt, {"erp_document_ref": "SYN-78"}), name, 409, CONFLICT, "STATE_NOT_ALLOWED")
    figures = ok(call(wm, "getFgSummary"), "getFgSummary")
    assert figures.pop("hidden_by_count") is None
    assert {k: v for k, v in figures.items() if k != "as_of"} == {
        "receivable_qty": 3,
        "dispatchable_qty": 7,
        "open_discrepancies": 0,
        "receipts_today": 1,
        "matched_receipts": 1,
        "total_receipts": 1,
    }


def test_who_counted_does_not_answer_his_own_discrepancy(w: Shop) -> None:
    c, name = cl(w.all), "resolveFgDiscrepancy"
    ok(call(c, "postFgReceipt", None, w.receipt(7, final=True)), "postFgReceipt", 201)
    d = FgReceiptDiscrepancy.objects.get()
    r = call(c, name, d, {"resolution": "RECOUNTED", "reason": NOTE})
    refused(r, name, 403, MAKER, "APPROVER_IS_MAKER")


def test_held_goods_are_shown_and_not_received(w: Shop) -> None:
    p8.hold(w.rec)
    wo, name = cl(w.wo), "postFgReceipt"
    (row,) = items(wo, "listReceivableReleases")
    assert (row["release_state"], row["receivable_qty"]) == ("ON_HOLD", 0)
    refused(call(wo, name, None, w.receipt(1)), name, 409, CONFLICT, "QC_HOLD_ACTIVE")


# ------------------------------------------------------------------------------------------- moves
def test_goods_move_and_quarantine_is_no_storage(w: Shop) -> None:
    w.receive(10)
    wo, name = cl(w.wo), "moveFgStock"
    r = call(wo, name, None, w.moving(4, w.a, w.b))
    out = ok(r, name, 201)
    (entry,) = out["entries"]
    assert "ETag" not in r and entry["transaction_id"] == out["transaction_id"]
    assert (entry["kind"], entry["qty"], entry["recorded_by"]) == ("MOVE", 4, str(w.wo.pk))
    refused(call(wo, name, None, w.moving(5, w.b, w.a)), name, 409, CONFLICT, "STOCK_NOT_AVAILABLE")
    refused(call(wo, name, None, w.moving(1, w.a, w.a)), name, 400, BAD, "INVALID")
    ok(call(wo, name, None, w.moving(1, w.a, w.q)), name, 201)
    rows = {x["location_id"]: x for x in items(wo, "listFgStock", serial_id=w.rec.serial_id)}
    assert [rows[str(x.pk)]["on_hand_qty"] for x in (w.a, w.b, w.q)] == [5, 4, 1]
    kept = rows[str(w.q.pk)]
    assert (kept["dispatchable_qty"], kept["blocked_reasons"]) == (0, ["LOCATION_IN_QUARANTINE"])
    assert [x["kind"] for x in items(wo, "listFgLedger")] == ["MOVE", "MOVE", "RECEIPT"]
    wm = cl(w.wm)
    r = call(wm, "updateFgLocation", w.a, {"status": "RETIRED"})
    refused(r, "updateFgLocation", 409, CONFLICT, "LOCATION_NOT_EMPTY")


def test_blocked_goods_need_the_decision_of_quality_and_the_store(w: Shop) -> None:
    """The planned role alone hands them over (notes s.34); who decides for Quality does not."""
    w.receive(10)
    b, name = p8.blocked(p8.hold(w.rec), 3), "issueBlockedStock"
    given = {"qc_disposition_id": b.pk, "location_id": w.a.pk, "qty": 2}
    with Unchanged():
        refused(call(cl(holder("quality_manager")), name, None, given), name, 403, "ACCESS_DENIED")
    c = cl(w.wo)
    (entry,) = ok(call(c, name, None, given), name, 201)["entries"]
    assert (entry["kind"], entry["qty"], entry["to_location_id"]) == ("ISSUE_SCRAP", 2, None)
    refused(call(c, name, None, given), name, 400, BAD, "DISPOSITION_QTY_EXCEEDED")
    ok(call(c, name, None, {**given, "qty": 1}), name, 201)
    refused(call(c, name, None, {**given, "qty": 1}), name, 409, CONFLICT, "STATE_NOT_ALLOWED")


# ------------------------------------------------------------------------------------------- counts
def _expected(view: dict[str, Any]) -> list[Any]:
    return [line["expected_qty"] for line in view["lines"]]


def test_a_count_never_tells_its_counters_what_the_books_say(w: Shop) -> None:
    """The books say 10, the counters find 9. ``wo`` starts, ``wo2`` counts and submits, ``wm`` decides."""
    w.receive(10)
    wo, wo2, wm = cl(w.wo), cl(w.wo2), cl(w.wm)
    c = ok(call(wo, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    count = FgCount.objects.get(pk=c["count_id"])
    refused(call(wo, "submitFgCount", count), "submitFgCount", 409, CONFLICT, "COUNT_EMPTY")
    seen = [ok(call(wo2, "recordFgCountLine", count, w.line(9)), "recordFgCountLine")]
    r = call(wo, "recordFgCountLine", count, w.line(8))  # only its counter corrects a line
    refused(r, "recordFgCountLine", 409, CONFLICT, "STATE_NOT_ALLOWED")
    # nobody sees it while the count is open, also not the manager
    open_one = ok(call(wm, "getFgCount", count), "getFgCount")
    assert _expected(open_one) == [None] and open_one["uncounted_release_ids"] is None

    seen.append(ok(call(wo2, "submitFgCount", count), "submitFgCount"))
    assert seen[-1]["state"] == "SUBMITTED"
    assert _expected(ok(call(wm, "getFgCount", count), "getFgCount")) == [10]
    assert [_expected(x) for x in items(wm, "listFgCounts")] == [[10]]

    name = "approveFgCount"
    refused(call(wm, name, count, {}), name, 400, BAD, "REQUIRED")
    done = ok(call(wm, name, count, {"reason": NOTE}), name)
    assert (done["state"], done["decided_by"], _expected(done)) == ("APPROVED", str(w.wm.pk), [10])
    assert w.on_hand(w.a) == 9 and items(wm, "listFgLedger")[0]["kind"] == "COUNT_OUT"
    for who in (wo, wo2, cl(w.co)):  # and afterwards the counters still do not see it, nor who cannot decide
        seen += [ok(call(who, "getFgCount", count), "getFgCount"), *items(who, "listFgCounts")]
    assert len(seen) == 8 and all(_expected(x) == [None] for x in seen)


def test_a_manager_who_counted_is_a_counter(w: Shop) -> None:
    w.receive(10)
    c, other = cl(w.all), cl(w.wm2)
    ok(call(c, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    count = FgCount.objects.get()
    ok(call(c, "recordFgCountLine", count, w.line(9)), "recordFgCountLine")
    assert _expected(ok(call(c, "submitFgCount", count), "submitFgCount")) == [None]
    assert _expected(ok(call(c, "getFgCount", count), "getFgCount")) == [None]
    for name in ("approveFgCount", "rejectFgCount"):
        refused(call(c, name, count, {"reason": NOTE}), name, 403, MAKER, "APPROVER_IS_MAKER")
    assert _expected(ok(call(other, "getFgCount", count), "getFgCount")) == [10]
    # rejected: the location is counted again, so the quantity stays unknown to the counter
    ok(call(other, "rejectFgCount", count, {"reason": NOTE}), "rejectFgCount")
    assert _expected(ok(call(c, "getFgCount", count), "getFgCount")) == [None] and w.on_hand(w.a) == 10
    # and who only started a count is one of its counters too
    ok(call(c, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    count = FgCount.objects.get(state="OPEN")
    for name, data in (("recordFgCountLine", w.line(9)), ("submitFgCount", None)):
        ok(call(cl(w.wo), name, count, data), name)
    assert _expected(ok(call(c, "getFgCount", count), "getFgCount")) == [None]


def test_a_count_started_by_mistake_is_cancelled_and_stays_readable(w: Shop) -> None:
    """09.7d: by its starter, before the first line, with a reason; one key cancels once."""
    w.receive(10)
    wo, name = cl(w.wo), "cancelFgCount"
    c = ok(call(wo, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    assert (c["started_by"], c["cancelled_by"], c["cancelled_at"], c["cancel_reason"]) == (
        str(w.wo.pk),
        None,
        None,
        None,
    )
    count = FgCount.objects.get()
    refused(call(wo, name, count, {}), name, 400, BAD, "REQUIRED")
    refused(call(cl(w.co), name, count, {"reason": NOTE}), name, 403, "ACCESS_DENIED")
    for who in (w.wo2, w.all):
        r = call(cl(who), name, count, {"reason": NOTE})
        refused(r, name, 409, CONFLICT, "STATE_NOT_ALLOWED")
    done = ok(call(wo, name, count, {"reason": NOTE}), name)
    assert (done["state"], done["cancelled_by"], done["cancel_reason"]) == ("CANCELLED", str(w.wo.pk), NOTE)
    assert done["cancelled_at"] and done["lines"] == [] and done["uncounted_release_ids"] is None
    for who in (w.wm, w.co):  # everybody who reads counts
        assert ok(call(cl(who), "getFgCount", count), "getFgCount") == done
        assert items(cl(who), "listFgCounts") == [done]
    assert ok(call(wo, "listFgCounts", None, {"state": "CANCELLED"}), "listFgCounts")["items"] == [done]
    for step, data in (("recordFgCountLine", w.line(9)), ("submitFgCount", None), (name, {"reason": NOTE})):
        refused(call(wo, step, count, data), step, 409, CONFLICT, "STATE_NOT_ALLOWED")
    refused(call(wo, "listFgCountGoods", count), "listFgCountGoods", 409, CONFLICT, "STATE_NOT_ALLOWED")
    again = ok(call(wo, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    count = FgCount.objects.get(pk=again["count_id"])
    ok(call(wo, "recordFgCountLine", count, w.line(9)), "recordFgCountLine")
    refused(call(wo, name, count, {"reason": NOTE}), name, 409, CONFLICT, "STATE_NOT_ALLOWED")


def test_an_open_count_hides_what_an_older_count_of_the_place_knew(w: Shop) -> None:
    """REV-1914: two counts of one location. Who counts it now must not read the books in the other count."""
    w.receive(10)
    ok(call(cl(w.wo), "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    first = FgCount.objects.get()
    for name, data in (("recordFgCountLine", w.line(9)), ("submitFgCount", None)):
        ok(call(cl(w.wo2), name, first, data), name)
    c = cl(w.all)
    assert _expected(ok(call(c, "getFgCount", first), "getFgCount")) == [10]
    ok(call(c, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    assert _expected(ok(call(c, "getFgCount", first), "getFgCount")) == [None]
    assert all(_expected(x) in ([], [None]) for x in items(c, "listFgCounts"))
    assert _expected(ok(call(cl(w.wm2), "getFgCount", first), "getFgCount")) == [10]


def test_the_counts_that_wait_are_found_behind_newer_ones(w: Shop) -> None:
    """REV-1922: the alert of page 26 asks for one state; the list alone is cut at its newest page."""
    w.receive(10)
    count, wo, name = w.counted(9), cl(w.wo), "listFgCounts"
    ok(call(wo, "startFgCount", None, {"location_id": w.b.pk}), "startFgCount", 201)
    newest = ok(call(wo, name, None, {"page_size": 1}), name)
    assert newest["items"][0]["state"] == "OPEN" and newest["page"]["next_cursor"]
    waiting = ok(call(wo, name, None, {"state": "SUBMITTED"}), name)
    assert [c["count_id"] for c in waiting["items"]] == [str(count.pk)]
    assert _expected(waiting["items"][0]) == [None]  # the filter does not lift the blindness
    assert ok(call(wo, name, None, {"state": "REJECTED"}), name)["items"] == []
    refused(call(wo, name, None, {"state": "DONE"}), name, 400, BAD)


def test_unreadable_input_is_400_and_never_500(w: Shop) -> None:
    """REV-1912, REV-1913: a body nested too deeply, a cursor with a NUL."""
    path, deep = "/api/v1" + url("startFgCount"), "[" * 20_000 + "]" * 20_000
    r = cl(w.wo).post(path, deep, content_type="application/json", **idem())
    refused(r, "startFgCount", 400, BAD)
    assert not FgCount.objects.exists()
    r = call(cl(w.wo), "listFgStock", None, {"cursor": "cD0lMDA="})
    assert [e["code"] for e in refused(r, "listFgStock", 400, BAD)["errors"]] == ["INVALID_CURSOR"]


def test_a_count_is_stale_when_goods_moved_and_names_what_nobody_counted(w: Shop) -> None:
    w.receive(8)
    second = w.release(2)
    w.receive(2, rec=second)
    count = w.counted(8)
    wm, name = cl(w.wm), "approveFgCount"
    seen = ok(call(wm, "getFgCount", count), "getFgCount")
    assert seen["uncounted_release_ids"] == [str(second.pk)]
    w.move(1, w.a, w.b)
    refused(call(wm, name, count, {"reason": NOTE}), name, 409, CONFLICT, "COUNT_STALE")


# ------------------------------------------------------------------------------------------- lists
def _three_of_each(w: Shop) -> None:
    """Receipts, open and answered discrepancies, rows, entries, counts and goods to receive: three each."""
    releases = [w.rec, w.release(4), w.release(5)]
    for rec, place in zip(releases, (w.b, w.a, w.a), strict=True):
        w.receive(2, rec=rec, loc=place, final=True)
    middle = FgReceiptDiscrepancy.objects.get(qc_release=releases[1])
    f9.resolve(middle, by=w.wm.user)
    for place in (w.a, w.b, w.q):
        w.count(place)


def test_lists_page_by_cursor_in_the_order_of_the_engine(w: Shop) -> None:
    _three_of_each(w)
    c, who, r = cl(w.wm), w.wm.caller, stock_reads
    for name, key, read, more in (
        ("listReceivableReleases", "qc_release_id", r.list_receivable_releases, 1),
        ("listFgReceipts", "receipt_id", r.list_receipts, 0),
        ("listFgDiscrepancies", "discrepancy_id", r.list_discrepancies, 0),
        ("listFgStock", "qc_release_id", r.list_stock, 0),
        ("listFgLedger", "entry_id", r.list_ledger, 0),
        ("listFgCounts", "count_id", r.list_counts, 0),
    ):
        expected = [str(x[key]) for x in read(who)]
        assert len(set(expected)) == 3, name
        got, cursor = [], None
        for _ in range(3):
            query = {"page_size": 1, **({"cursor": cursor} if cursor else {})}
            page = ok(call(c, name, None, query), name)
            got += [x[key] for x in page["items"]]
            cursor = page["page"]["next_cursor"]
        assert got == expected and cursor is None, name
        assert [x[key] for x in items(c, name)] == expected, name
        for bad in ({"cursor": "tampered"}, {"cursor": "x" * 513}, {"page_size": 0}, {"page_size": 101}):
            refused(call(c, name, None, bad), name, 400, BAD)
        used = []
        for size in (1, 3):
            with CaptureQueriesContext(connection) as seen:
                ok(call(c, name, None, {"page_size": size}), name)
            used.append(len(seen))
        # the good output of a batch is asked per batch: here all goods come from one
        assert used[1] - used[0] <= more and used[1] <= 40, (name, used)
    assert [x["state"] for x in items(c, "listFgDiscrepancies")] == ["OPEN", "OPEN", "RESOLVED"]


def test_stock_of_several_serials_pages_by_serial_number(w: Shop) -> None:
    w.receive(2)
    for _ in range(3):
        goods = f9.shippable(p8.Goods(grades=w.goods.grades))
        rec = goods.released(2, "A+")
        assert rec.disposition is not None
        goods.tell(rec.disposition)
        for place in (w.a, w.b):
            w.receive(1, rec=rec, loc=place)
    c, name, got, cursor = cl(w.wo), "listFgStock", [], None
    while True:
        query = {"page_size": 2, **({"cursor": cursor} if cursor else {})}
        page = ok(call(c, name, None, query), name)
        got += [(x["serial_number"], x["location_id"]) for x in page["items"]]
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    assert got == [(x["serial_number"], str(x["location_id"])) for x in stock_reads.list_stock(w.wo.caller)]
    assert len(set(got)) == 7 and [n for n, _place in got] == sorted(n for n, _place in got)


def test_the_queries_of_a_page_of_submitted_counts(w: Shop) -> None:
    """One query more for each count that waits for a decision: the goods that nobody counted."""
    w.receive(10)
    c, used = cl(w.wm), []
    for _ in range(3):
        w.counted(10)
        with CaptureQueriesContext(connection) as seen:
            items(c, "listFgCounts")
        used.append(len(seen))
    assert [b - a for a, b in itertools.pairwise(used)] == [1, 1], used


def test_filters(w: Shop) -> None:
    w.receive(6, final=True)
    w.receive(1, loc=w.b)
    c = cl(w.co)
    lists = ("listReceivableReleases", "listFgReceipts", "listFgDiscrepancies", "listFgStock", "listFgLedger")
    for name in lists:
        assert items(c, name, serial_id=w.rec.serial_id) and items(c, name, serial_id=uuid.uuid4()) == []
        out = refused(call(c, name, None, {"serial_id": "x"}), name, 400, BAD)
        assert [e["field"] for e in out["errors"]] == ["serial_id"]
    assert [x["on_hand_qty"] for x in items(c, "listFgStock", location_id=w.b.pk)] == [1]
    assert items(c, "listFgReceipts", state="RETURNED") == []
    refused(call(c, "listFgReceipts", None, {"state": "LOST"}), "listFgReceipts", 400, BAD)
    refused(call(c, "listFgStock", None, {"location_id": ""}), "listFgStock", 400, BAD)


# ------------------------------------------------------------------------------------------- refusals
INTERNAL = re.compile(
    r"\b(ck|uq|trg|fk)_|public\.|phase0\d|platform_core|Traceback|SELECT |fg_stock|dispatch_|quality_"
)


def test_a_refusal_has_its_reason_and_no_internal_name(w: Shop) -> None:
    w.receive(7, final=True)
    receipt, d = FgReceipt.objects.get(), FgReceiptDiscrepancy.objects.get()
    retired = f9.location()
    FgLocation.objects.filter(pk=retired.pk).update(status="RETIRED", updated_by_id=w.wm.pk)
    wo, wm = cl(w.wo), cl(w.wm)
    gone, post, move = uuid.uuid4(), "postFgReceipt", "moveFgStock"
    one = w.receipt(1)
    cases: list[tuple[Any, str, Any, Any, int, str, tuple[str, ...]]] = [
        (wo, post, None, {**one, "location_id": w.q.pk}, 409, CONFLICT, ("LOCATION_IN_QUARANTINE",)),
        (wo, post, None, {**one, "location_id": retired.pk}, 409, CONFLICT, ("STATE_NOT_ALLOWED",)),
        (wo, post, None, {**one, "qc_release_id": gone}, 404, "NOT_FOUND", ()),
        (wo, post, None, {**one, "location_id": gone}, 404, "NOT_FOUND", ()),
        (wo, move, None, w.moving(1, w.a, retired), 409, CONFLICT, ("STATE_NOT_ALLOWED",)),
        (wo, move, None, w.moving(1, w.a, w.b, serial_id=gone), 400, BAD, ("INVALID",)),
        (wo, move, None, w.moving(1, w.a, w.b, qc_release_id=gone), 404, "NOT_FOUND", ()),
        (wo, "startFgCount", None, {"location_id": retired.pk}, 409, CONFLICT, ("STATE_NOT_ALLOWED",)),
        (wo, "matchReceiptDocument", receipt, {"erp_document_ref": " \u200c"}, 400, BAD, ("INVALID",)),
        (
            wm,
            "resolveFgDiscrepancy",
            d,
            {"resolution": "RECOUNTED", "reason": "   "},
            400,
            BAD,
            ("REQUIRED",),
        ),
        # a wrong shape never reaches the engine
        (wo, post, None, {**one, "counted_qty": 0}, 400, BAD, ()),
        (wo, post, None, {**one, "counted_qty": 1.5}, 400, BAD, ()),
        (wo, post, None, {**one, "counted_qty": 1_000_001}, 400, BAD, ()),
        (wo, post, None, {**one, "final_count": "yes"}, 400, BAD, ()),
        (wo, post, None, {**one, "actual_grade": "A+"}, 400, BAD, ()),
        (wo, post, None, {**one, "counted_by": w.wo2.pk}, 400, BAD, ()),
        (wo, "matchReceiptDocument", receipt, {"erp_document_ref": "9" * 65}, 400, BAD, ()),
        (wm, "resolveFgDiscrepancy", d, {"resolution": "LOST", "reason": NOTE}, 400, BAD, ()),
    ]
    with Unchanged():
        for c, name, record, data, status, code, reasons in cases:
            r = call(c, name, record, data)
            out = refused(r, name, status, code, *reasons)
            text = r.content.decode()
            assert not INTERNAL.search(text) and NOTE not in text and str(w.rec.pk) not in text, out


def test_a_receipt_is_posted_once_for_its_key(w: Shop) -> None:
    c, headers, name = cl(w.wo), idem(), "postFgReceipt"
    first = ok(call(c, name, None, w.receipt(4), **headers), name, 201)
    with Unchanged():
        again = call(c, name, None, w.receipt(4), **headers)
        assert ok(again, name, 201) == first and again["Idempotent-Replayed"] == "true"
        refused(call(c, name, None, w.receipt(5), **headers), name, 422, "IDEMPOTENCY_KEY_REUSED")
    assert FgStockLedgerEntry.objects.count() == 1 and w.on_hand(w.a) == 4


# ------------------------------------------------------------------------------------------- the blind list
def test_the_counter_gets_the_goods_of_the_place_and_no_quantity(w: Shop) -> None:
    """REV-1924, the rest: the list is the same for 10, 9 and 1 pieces, and nothing in it tells them apart."""
    other = w.release(2)
    w.receive(10)
    w.receive(2, rec=other, loc=w.b)
    wo, name = cl(w.wo), "listFgCountGoods"
    ok(call(wo, "startFgCount", None, {"location_id": w.a.pk}), "startFgCount", 201)
    count = FgCount.objects.get()
    number = w.rec.serial.serial_number
    goods = {"serial_id": str(w.rec.serial_id), "serial_number": number, "qc_release_id": str(w.rec.pk)}
    goods["actual_grade"] = w.rec.grade.code
    for moved in (0, 1, 8):
        if moved:
            ok(call(wo, "moveFgStock", None, w.moving(moved, w.a, w.b)), "moveFgStock", 201)
        got = ok(call(wo, name, count), name)
        assert (
            got["items"] == [goods] and set(got) == {"items", "page"} and "ETag" not in call(wo, name, count)
        )
    # found here, but the books have it elsewhere
    found = ok(call(wo, name, count, {"serial_number": number}), name)["items"]
    assert {x["qc_release_id"] for x in found} == {str(w.rec.pk), str(other.pk)}
    assert all(set(x) == set(goods) for x in found)
    assert ok(call(wo, name, count, {"serial_number": "999999999"}), name)["items"] == []
    for bad in ("", "0", "12x", "1" + chr(0)):
        refused(call(wo, name, count, {"serial_number": bad}), name, 400, BAD, "INVALID")
    # page by page
    first = ok(call(wo, name, count, {"serial_number": number, "page_size": 1}), name)
    more = {"serial_number": number, "page_size": 1, "cursor": first["page"]["next_cursor"]}
    assert first["items"] + ok(call(wo, name, count, more), name)["items"] == found
    # the last piece leaves the place: nothing to look for; and not after the submit, and not for a reader
    ok(call(wo, "moveFgStock", None, w.moving(1, w.a, w.b)), "moveFgStock", 201)
    assert ok(call(wo, name, count), name)["items"] == []
    refused(call(cl(w.co), name, count), name, 403, "ACCESS_DENIED")
    refused(call(wo, name, uuid.uuid4()), name, 404, "NOT_FOUND")
    for step, data in (("recordFgCountLine", w.line(0)), ("submitFgCount", None)):
        ok(call(wo, step, count, data), step)
    refused(call(wo, name, count), name, 409, CONFLICT, "STATE_NOT_ALLOWED")


def test_every_record_of_the_store_names_its_serial(w: Shop) -> None:
    number = w.rec.serial.serial_number
    wo, wm = cl(w.wo), cl(w.wm)
    ok(call(wo, "postFgReceipt", None, w.receipt(7, final=True)), "postFgReceipt", 201)
    (d,) = items(wo, "listFgDiscrepancies")
    r = call(
        wm,
        "resolveFgDiscrepancy",
        FgReceiptDiscrepancy.objects.get(),
        {"resolution": "RECOUNTED", "reason": NOTE},
    )
    solved = ok(r, "resolveFgDiscrepancy")
    moved = ok(call(wo, "moveFgStock", None, w.moving(1, w.a, w.b)), "moveFgStock", 201)["entries"]
    w.counted(6)
    lines = [ln for c in items(wo, "listFgCounts") for ln in c["lines"]]
    seen = [d, solved, *moved, *items(wo, "listFgLedger"), *lines]
    assert len(seen) == 6 and {x["serial_number"] for x in seen} == {number}
