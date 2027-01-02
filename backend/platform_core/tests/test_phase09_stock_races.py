"""PHASE_09 / 09.2 part B1 (WORK-AHEAD) on real transactions: what only a COMMIT, an earlier transaction or a
second connection can show. The second session waits for the release (or the location) and is judged against
the committed result. Synthetic data only; raw rows, no engine."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.stock_models import (
    FgCount,
    FgCountLine,
    FgReceipt,
    FgStockBalance,
    FgStockLedgerEntry,
)
from platform_core.engine.errors import AleekhanError
from platform_core.production.models import FgReceiptMirror
from platform_core.production.refusals import reason_of
from platform_core.quality.product_models import QualityReleaseRecord
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase06_db_races import phase06_race as phase06_race  # pytest fixture
from platform_core.tests.test_phase08_db_races import _refused
from platform_core.tests.test_phase08_db_races import phase08_race as phase08_race  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase08_race")]


def _world(received: int = 0, grades: Any = None) -> tuple[p.Goods, QualityReleaseRecord, FgLocation]:
    g = p.Goods(grades=grades)
    rec, loc = g.released(10), f.location()
    assert rec.disposition is not None
    g.tell(rec.disposition)
    if received:
        f.receive(g, rec, received, location=loc)
    return g, rec, loc


def test_a_receipt_without_its_entry_does_not_survive_the_commit() -> None:
    g, rec, loc = _world()
    with pytest.raises(IntegrityError, match="ck_fg_receipt_in_ledger"), transaction.atomic():
        f.receipt_row(rec, f.book_production(g, rec, 5), 5, location=loc)
    assert not FgReceipt.objects.exists() and not FgReceiptMirror.objects.exists()
    c = f.count(loc)
    f.receive(g, rec, 5, location=loc)
    f.count_line(c, rec, 4)
    f.submit_count(c)
    with pytest.raises(IntegrityError, match="ck_fg_count_posted"):
        f.decide_count(c)
    assert FgCount.objects.get(pk=c.pk).state == "SUBMITTED"


def test_production_books_in_the_same_transaction() -> None:
    """INV-09-13: a receipt that Production booked alone, earlier, never gets a row of ours."""
    g, rec, loc = _world()
    rid = f.book_production(g, rec, 5)  # committed
    with pytest.raises(IntegrityError, match="ck_fg_receipt_booked_in_production"), transaction.atomic():
        f.receipt_entry(f.receipt_row(rec, rid, 5, location=loc))
    f.receive(g, rec, 5, location=loc)


@pytest.mark.parametrize("level", ["REPEATABLE READ", "SERIALIZABLE"])
def test_sums_are_refused_outside_read_committed(level: str) -> None:
    g, rec, loc = _world(5)
    c = f.count(loc)
    f.count_line(c, rec, 5)
    submitted, empty = f.counted(loc, rec, 5), f.count(loc)
    other, by = f.location(), user()
    rid = uuid.uuid4()
    final = f.receive(g, rec, 1, location=loc, final_count=True)
    acts: tuple[Callable[[], Any], ...] = (
        lambda: f.receipt_row(rec, rid, 5, location=loc),
        lambda: f.move(rec, 1, loc, other),
        lambda: f.submit_count(c, by),
        lambda: f.cancel_count(empty),
        lambda: f.decide_count(submitted, by=by),
        lambda: f.discrepancy(rec, final.counted_by),
        lambda: f.step(other, by, "RETIRED"),
    )
    for act in acts:
        with pytest.raises(IntegrityError, match="ck_phase09_read_committed"), transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(f"SET TRANSACTION ISOLATION LEVEL {level}")
            act()


def test_two_receipts_never_exceed_the_release() -> None:
    g, rec, loc = _world()
    by, other = user(), user()
    result = _second_session_waits_for_first(
        lambda: f.receive(g, rec, 6, location=loc, by=by),
        lambda: f.receive(g, rec, 6, location=loc, by=other),
    )
    assert isinstance(result, AleekhanError), result
    assert reason_of(result) == "RECEIPT_EXCEEDS_RELEASED"
    assert (f.on_hand(rec, loc), FgReceipt.objects.count(), FgStockLedgerEntry.objects.count()) == (6, 1, 1)


def test_two_receipts_that_fit_are_both_counted() -> None:
    g, rec, loc = _world()
    by, other = user(), user()
    result = _second_session_waits_for_first(
        lambda: f.receive(g, rec, 4, location=loc, by=by),
        lambda: f.receive(g, rec, 6, location=loc, by=other),
    )
    assert isinstance(result, FgReceipt), result
    assert f.on_hand(rec, loc) == 10


def test_one_missing_piece_is_found_only_once() -> None:
    """Two counts in two places that both find it: the second one waits for the release and is refused."""
    _g, rec, a = _world(7)
    b, by = f.location(), user()
    f.approve_count(f.counted(a, rec, 6))
    here, there = f.counted(a, rec, 7), f.counted(b, rec, 1)
    result = _second_session_waits_for_first(
        lambda: f.approve_count(there, by), lambda: f.approve_count(here)
    )
    _refused(result, "ck_fg_stock_ledger_surplus_restores")
    assert (f.on_hand(rec, a), f.on_hand(rec, b)) == (7, 0)
    assert FgCount.objects.get(pk=there.pk).state == "SUBMITTED"


def test_a_receipt_waits_for_a_hold() -> None:
    g, rec, loc = _world()
    by = user()
    result = _second_session_waits_for_first(
        lambda: f.receive(g, rec, 5, location=loc, by=by), lambda: p.hold(rec)
    )
    _refused(result, "ck_fg_receipt_release_active")
    assert not FgStockBalance.objects.exists() and not FgReceiptMirror.objects.exists()


def test_a_retirement_and_a_posting_wait_for_each_other() -> None:
    g, rec, a = _world(5)
    b, c, by = f.location(), f.location(), user()
    result = _second_session_waits_for_first(
        lambda: f.step(b, by, "RETIRED"), lambda: f.move(rec, 2, a, b, recorded_by=by)
    )
    _refused(result, "ck_fg_location_empty_to_retire")
    result = _second_session_waits_for_first(
        lambda: f.move(rec, 2, a, c, recorded_by=by), lambda: f.step(c, by, "RETIRED")
    )
    _refused(result, "ck_fg_stock_ledger_to_location_active")
    d = f.location()
    result = _second_session_waits_for_first(
        lambda: f.receive(g, rec, 1, location=d, by=by), lambda: f.step(d, by, "RETIRED")
    )
    _refused(result, "ck_fg_receipt_location")
    e = f.location()
    result = _second_session_waits_for_first(
        lambda: f.count(e, created_by=by), lambda: f.step(e, by, "RETIRED")
    )
    _refused(result, "ck_fg_count_location")
    assert (f.on_hand(rec, a), f.on_hand(rec, b), f.on_hand(rec, c)) == (3, 2, 0)


def test_two_moves_never_take_the_same_piece() -> None:
    _g, rec, a = _world(5)
    b, by = f.location(), user()
    result = _second_session_waits_for_first(
        lambda: f.move(rec, 3, a, b, recorded_by=by), lambda: f.move(rec, 3, a, b, recorded_by=by)
    )
    _refused(result, "ck_fg_stock_balance_on_hand_nonneg")
    assert (f.on_hand(rec, a), f.on_hand(rec, b)) == (2, 3)


def test_a_count_is_judged_after_the_posting_it_waited_for() -> None:
    _g, rec, a = _world(5)
    b, by = f.location(), user()
    c = f.count(a)
    f.count_line(c, rec, 5)
    result = _second_session_waits_for_first(
        lambda: f.submit_count(c, by), lambda: f.move(rec, 1, a, b, recorded_by=by)
    )
    assert isinstance(result, FgCount), result
    assert c.pk and FgCount.objects.get(pk=c.pk).state == "SUBMITTED"
    with connection.cursor() as cur:
        cur.execute("SELECT expected_qty, variance_qty FROM fg_count_line WHERE count_id = %s", [c.pk])
        assert cur.fetchall() == [(4, 1)]
    f.decide_count(c, "REJECTED")
    c, approver = f.counted(a, rec, 4), user()
    result = _second_session_waits_for_first(
        lambda: f.approve_count(c, approver), lambda: f.move(rec, 1, a, b, recorded_by=by)
    )
    _refused(result, "ck_fg_count_stale")
    # a line that is added while the count is submitted
    c, other = f.counted(b, rec, 2), f.count(b)
    f.count_line(other, rec, 2)
    line_of, late = _g.released(2), user()
    result = _second_session_waits_for_first(
        lambda: f.count_line(other, line_of, 1, by=late), lambda: f.submit_count(other, by)
    )
    _refused(result, "ck_fg_count_line_open_only")


def test_a_first_line_and_the_cancel_of_its_count_wait_for_each_other() -> None:
    """0911: whoever comes first wins, in both orders; a cancelled count never has a line."""
    _g, rec, a = _world(5)
    c, by = f.count(a), user()
    result = _second_session_waits_for_first(
        lambda: f.cancel_count(c), lambda: f.count_line(c, rec, 5, by=by)
    )
    _refused(result, "ck_fg_count_cancel_without_lines")
    assert FgCount.objects.get(pk=c.pk).state == "OPEN" and FgCountLine.objects.filter(count=c).count() == 1
    d = f.count(a)
    result = _second_session_waits_for_first(
        lambda: f.count_line(d, rec, 5, by=by), lambda: f.cancel_count(d)
    )
    _refused(result, "ck_fg_count_line_open_only")
    assert FgCount.objects.get(pk=d.pk).state == "CANCELLED" and not FgCountLine.objects.filter(count=d)
