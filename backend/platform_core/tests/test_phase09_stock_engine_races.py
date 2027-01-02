"""PHASE_09 / 09.3 part B, first half (work-ahead): stock commands on two real connections. The second
command is proven to WAIT for the first and is then judged by the committed result. Every race runs twice, as
in ``test_phase09_engine_races``: with the audit chain lock (``chain``) and with the row locks alone
(``rows``). SYNTHETIC values only."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db.models import Sum

from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.dispatch.commands import Outcome
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import counts, locations, receipts, stock
from platform_core.dispatch.stock_models import (
    FgCount,
    FgCountLine,
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from platform_core.engine import uow
from platform_core.engine.errors import AleekhanError
from platform_core.production.models import FgReceiptMirror, WorkBatch

from .phase09_stock_world import Shop, shop
from .phase09_world import NOTE, codes
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase06_db_races import phase06_race as phase06_race  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase06_race")]


@pytest.fixture(params=["chain", "rows"])
def w(request: pytest.FixtureRequest, phase06_race: None, monkeypatch: pytest.MonkeyPatch) -> Shop:
    out = shop()
    if request.param == "rows":  # the lock is still taken when an audit row is written, after the row locks
        monkeypatch.setattr(uow, "acquire_chain_lock", lambda _using: None)
    return out


def _race(first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    result = _second_session_waits_for_first(second, first)
    for b in FgStockBalance.objects.all():  # whatever won, the balances are the exact sums
        mine = FgStockLedgerEntry.objects.filter(qc_release=b.qc_release_id)
        into = mine.filter(to_location=b.location_id).aggregate(s=Sum("qty"))["s"] or 0
        out = mine.filter(from_location=b.location_id).aggregate(s=Sum("qty"))["s"] or 0
        assert b.on_hand_qty == into - out >= b.picked_qty >= 0
    return result


def _is(result: Any, *expected: R9 | str) -> None:
    assert isinstance(result, AleekhanError), result
    assert codes(result) == [str(r) for r in expected] or str(result.code) in expected, result


def test_two_receipts_never_exceed_the_release(w: Shop) -> None:
    _is(_race(lambda: w.receive(6), lambda: w.receive(6, w.wo2)), R9.RECEIPT_EXCEEDS_RELEASE)
    assert FgReceipt.objects.count() == FgReceiptMirror.objects.count() == 1 and w.on_hand(w.a) == 6


def test_two_receipts_that_fit_are_both_kept(w: Shop) -> None:
    result = _race(lambda: w.receive(6), lambda: w.receive(4, w.wo2, loc=w.b))
    assert isinstance(result, FgReceipt), result
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (6, 4)


def test_two_final_counts_open_one_discrepancy(w: Shop) -> None:
    result = _race(lambda: w.receive(3, final=True), lambda: w.receive(3, w.wo2, final=True))
    assert isinstance(result, FgReceipt), result
    assert FgReceiptDiscrepancy.objects.get().counted_qty == 3


def test_one_key_books_one_receipt(w: Shop) -> None:
    given = {**w.receipt(4), "idempotency_key": uuid.uuid4()}
    result = _race(*[lambda: w.call(receipts.post_receipt, w.wo, **given)] * 2)
    assert isinstance(result, Outcome) and result.replayed, result
    assert FgReceipt.objects.count() == 1 and w.on_hand(w.a) == 4


def test_a_receipt_against_a_hold_of_quality(w: Shop) -> None:
    _is(_race(lambda: p8.hold(w.rec), lambda: w.receive(1)), R9.QC_HOLD_ACTIVE)
    assert not FgReceiptMirror.objects.exists()


def test_the_same_pieces_move_once(w: Shop) -> None:
    w.receive(10)
    _is(_race(lambda: w.move(7, w.a, w.b), lambda: w.move(7, w.a, w.q)), R9.STOCK_NOT_AVAILABLE)
    assert (w.on_hand(w.a), w.on_hand(w.b), w.on_hand(w.q)) == (3, 7, 0)


def test_opposite_moves_wait_and_do_not_lock_each_other(w: Shop) -> None:
    w.receive(10)
    w.move(5, w.a, w.b)
    result = _race(lambda: w.move(2, w.a, w.b), lambda: w.move(4, w.b, w.a))
    assert isinstance(result, Outcome), result
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (7, 3)


def test_a_move_against_the_approval_of_a_count(w: Shop) -> None:
    w.receive(10)
    c = w.counted(8)
    approve = counts.approve_count
    _is(_race(lambda: w.move(1, w.a, w.b), lambda: w.call(approve, w.wm, c, reason=NOTE)), R9.COUNT_STALE)
    w.call(counts.reject_count, w.wm, c, reason=NOTE)
    c = w.counted(5)
    _is(
        _race(lambda: w.call(approve, w.wm, c, reason=NOTE), lambda: w.move(6, w.a, w.b)),
        R9.STOCK_NOT_AVAILABLE,
    )
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (5, 1)


def test_two_managers_decide_one_count_once(w: Shop) -> None:
    w.receive(10)
    c = w.counted(8)
    first = lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE)  # noqa: E731
    _is(_race(first, lambda: w.call(counts.reject_count, w.wm2, c, reason=NOTE)), "VERSION_CONFLICT")
    assert w.on_hand(w.a) == 8


def test_a_submit_does_not_close_over_an_unseen_line(w: Shop) -> None:
    second = w.release(3)
    c = w.count()
    w.call(counts.record_count_line, w.wo, c, **w.line(1))
    c.refresh_from_db()
    late = lambda: w.call(counts.submit_count, w.wo, c)  # noqa: E731
    line = w.line(2, second)
    _is(_race(lambda: w.call(counts.record_count_line, w.wo2, c, **line), late), "VERSION_CONFLICT")
    assert FgCountLine.objects.filter(count=c).count() == 2


def test_a_cancel_and_the_first_line_of_a_count(w: Shop) -> None:
    c, d = w.count(), w.count()

    def line(x: FgCount) -> Any:
        return w.call(counts.record_count_line, w.wo2, x, **w.line(1))

    def cancel(x: FgCount) -> Any:
        return w.call(counts.cancel_count, w.wo, x, reason=NOTE)

    _is(_race(lambda: line(c), lambda: cancel(c)), "VERSION_CONFLICT")
    _is(_race(lambda: cancel(d), lambda: line(d)), "VERSION_CONFLICT")
    c.refresh_from_db()
    d.refresh_from_db()
    assert (c.state, d.state) == ("OPEN", "CANCELLED")
    assert list(FgCountLine.objects.values_list("count", flat=True)) == [c.pk]


def test_a_location_is_retired_or_filled(w: Shop) -> None:
    retire = lambda: w.call(locations.update_location, w.wm, w.a, status="RETIRED")  # noqa: E731
    _is(_race(lambda: w.receive(1), retire), R9.LOCATION_NOT_EMPTY)
    w.move(1, w.a, w.b)
    _is(_race(retire, lambda: w.move(1, w.b, w.a)), R9.STATE_NOT_ALLOWED)
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (0, 1)


def test_blocked_goods_leave_once(w: Shop) -> None:
    w.receive(10)
    b = p8.blocked(p8.hold(w.rec), 3)
    given = {"qc_disposition_id": b.pk, "location_id": w.a.pk, "qty": 2}

    def issue() -> Outcome:
        return w.call(stock.issue_blocked_stock, w.wo, **given)

    _is(_race(issue, issue), R9.DISPOSITION_QTY_EXCEEDED)
    b.refresh_from_db()
    assert (b.issued_quantity, w.on_hand(w.a)) == (2, 8)
    assert WorkBatch.objects.filter(source_id=b.pk).aggregate(s=Sum("planned_qty"))["s"] == 2


def test_a_pick_against_a_move_of_the_same_pieces(w: Shop) -> None:
    w.receive(10)
    sh = f9.matched_shipment(w.goods.line, 8, f9.document_for(w.goods.line, 8))
    _is(_race(lambda: f9.pick_all(sh, w.rec, w.a), lambda: w.move(3, w.a, w.b)), R9.STOCK_NOT_AVAILABLE)
    assert w.on_hand(w.a) == 10


def test_two_answers_to_one_discrepancy(w: Shop) -> None:
    d = w.short(7)
    given = {"resolution": "CONFIRMED_MISSING", "reason": NOTE}
    answer = receipts.resolve_discrepancy
    _is(
        _race(lambda: w.call(answer, w.wm, d, **given), lambda: w.call(answer, w.wm2, d, **given)),
        "VERSION_CONFLICT",
    )
