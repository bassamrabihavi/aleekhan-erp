"""PHASE_06 / 06.2 concurrency on PostgreSQL: two transactions on separate connections (WH-02, WH-03,
INV-06-01, INV-06-06, INV-06-07, Gate (c)).

The 0052 triggers lock in a fixed order: lot ``FOR SHARE`` -> separation line / reservation ``FOR UPDATE`` ->
balance rows ``FOR UPDATE`` in location order; a hold is an ``UPDATE`` of the lot row. Under READ COMMITTED
the second session therefore waits for the first and re-checks against its committed result -
deterministically (no sleep race): the wait is proven with ``pg_blocking_pids`` before the first session
commits.

* two reservations of the same stock: the second waits and is refused (RESERVATION_EXCEEDS_FREE_STOCK);
* two moves out of the same balance: the second waits and is refused (NEGATIVE_STOCK_REFUSED);
* a reservation and a move of the same stock: the move waits and is refused (RESERVED_STOCK_NOT_FREE);
* hold vs reservation, both orders: never a reservation on a held lot, never a hold over active reservations;
* two issues of one reservation: the second waits and is refused (ISSUE_EXCEEDS_RESERVATION);
* two opposite moves of one lot: the second waits, both succeed, no deadlock, exact balances;
* two receipt allocations to one GAP: the second waits and is refused (never below zero).
* GAP allocation vs reversal of the same receipt entry, both orders (REV-0611): the second waits on the lot
  row and is refused (RECEIPT_ALLOCATED_TO_GAP / not reversed RECEIPT entry).

Raw ORM inserts (no engine) so the DB guards are proven on their own. Synthetic data only; committed rows are
removed by the transactional flush (``audit_cleanup``)."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError
from django.db.models.functions import Now

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase06_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.warehouse.models import (
    GapCase,
    GapReceiptAllocation,
    LotBalance,
    MaterialLot,
    MaterialReservation,
    StockLedgerEntry,
)

D = Decimal


@pytest.fixture
def phase06_race(audit_cleanup: None) -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    f.ensure_phase06_catalogue()


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase06_race")]


def _bal(lt: MaterialLot, where: Any) -> tuple[Decimal, Decimal]:
    b = LotBalance.objects.get(lot=lt, location=where)
    return b.on_hand_qty, b.reserved_qty


def _refused(result: Any, rule: str) -> None:
    assert isinstance(result, IntegrityError), result
    assert rule in str(result), str(result)


def _two_demands(qty: str = "10") -> tuple[Any, Any, Any, Any, Any]:
    by = user()
    mat, _u = f.material()
    lt, where, _e = f.received_lot(qty, material=mat, by=by)
    _s1, ln1 = f.demand(mat, qty)
    _s2, ln2 = f.demand(mat, qty)
    return by, lt, where, ln1, ln2


def test_wh02_two_reservations_of_the_same_stock_second_waits_and_is_refused() -> None:
    _by, lt, where, ln1, ln2 = _two_demands("10")
    result = _second_session_waits_for_first(
        lambda: f.reserve(ln2, lt, where, "6"), lambda: f.reserve(ln1, lt, where, "6")
    )
    _refused(result, "RESERVATION_EXCEEDS_FREE_STOCK")
    assert _bal(lt, where) == (D("10"), D("6"))
    assert MaterialReservation.objects.filter(lot=lt).count() == 1


def test_gate_c_two_moves_out_of_one_balance_second_waits_and_is_refused() -> None:
    by = user()
    lt, a, _e = f.received_lot("10", by=by)
    b, c = f.bin_location(), f.bin_location()
    result = _second_session_waits_for_first(
        lambda: f.move(lt, a, c, "6", by), lambda: f.move(lt, a, b, "6", by)
    )
    _refused(result, "NEGATIVE_STOCK_REFUSED")
    assert _bal(lt, a) == (D("4"), D("0")) and _bal(lt, b) == (D("6"), D("0"))
    assert not LotBalance.objects.filter(lot=lt, location=c, on_hand_qty__gt=0).exists()


def test_reservation_first_then_a_move_of_the_same_stock_waits_and_is_refused() -> None:
    by, lt, where, ln1, _ln2 = _two_demands("10")
    result = _second_session_waits_for_first(
        lambda: f.move(lt, where, f.bin_location(), "6", by), lambda: f.reserve(ln1, lt, where, "6")
    )
    _refused(result, "RESERVED_STOCK_NOT_FREE")
    assert _bal(lt, where) == (D("10"), D("6"))


def test_wh03_hold_first_then_reservation_waits_and_is_refused() -> None:
    _by, lt, where, ln1, _ln2 = _two_demands("10")
    result = _second_session_waits_for_first(
        lambda: f.reserve(ln1, lt, where, "2"),
        lambda: MaterialLot.objects.filter(pk=lt.pk).update(quality_status="ON_HOLD"),
    )
    _refused(result, "LOT_ON_QUALITY_HOLD")
    assert not MaterialReservation.objects.filter(lot=lt).exists()
    assert _bal(lt, where) == (D("10"), D("0"))


def test_wh03_reservation_first_then_hold_waits_and_is_refused_until_suspended() -> None:
    _by, lt, where, ln1, _ln2 = _two_demands("10")
    hold: Callable[[], int] = lambda: MaterialLot.objects.filter(pk=lt.pk).update(quality_status="ON_HOLD")  # noqa: E731
    result = _second_session_waits_for_first(hold, lambda: f.reserve(ln1, lt, where, "2"))
    _refused(result, "ck_warehouse_material_lot_hold_suspends_reservations")
    assert MaterialLot.objects.get(pk=lt.pk).quality_status == "RELEASED"
    assert _bal(lt, where) == (D("10"), D("2"))


def test_two_issues_of_one_reservation_second_waits_and_is_refused() -> None:
    by, lt, where, ln1, _ln2 = _two_demands("10")
    res = f.reserve(ln1, lt, where, "6")
    result = _second_session_waits_for_first(lambda: f.issue(res, "4", by), lambda: f.issue(res, "4", by))
    _refused(result, "ISSUE_EXCEEDS_RESERVATION")
    res.refresh_from_db()
    assert (res.state, res.issued_qty) == ("PARTIALLY_ISSUED", D("4"))
    assert _bal(lt, where) == (D("6"), D("2"))


def test_two_opposite_moves_of_one_lot_serialise_without_deadlock() -> None:
    by = user()
    lt, a, _e = f.received_lot("10", by=by)
    b = f.bin_location()
    f.move(lt, a, b, "5", by)
    result = _second_session_waits_for_first(
        lambda: f.move(lt, b, a, "2", by), lambda: f.move(lt, a, b, "3", by)
    )
    assert isinstance(result, StockLedgerEntry), result
    assert _bal(lt, a) == (D("4"), D("0")) and _bal(lt, b) == (D("6"), D("0"))


def test_wh04_two_receipt_allocations_to_one_gap_second_waits_and_is_refused() -> None:
    by = user()
    mat, _u = f.material()
    sep, _ln = f.demand(mat, "10")
    gap = GapCase.objects.create(
        gap_no=f"SYN-GP-{f._n()}", serial_id=sep.serial_id, material=mat, qty_original=D("6"),
        qty_open=D("6"), uom_id=mat.base_uom_id, raised_by=by,
    )  # fmt: skip
    _l1, _w1, e1 = f.received_lot("5", material=mat, by=by)
    _l2, _w2, e2 = f.received_lot("5", material=mat, by=by)

    def alloc(e: StockLedgerEntry) -> GapReceiptAllocation:
        return f.allocate(gap, e, "4", by)

    result = _second_session_waits_for_first(lambda: alloc(e2), lambda: alloc(e1))
    _refused(result, "ck_warehouse_gap_receipt_allocation_within_gap")
    gap.refresh_from_db()
    assert gap.qty_open == D("2")
    GapCase.objects.filter(pk=gap.pk).update(
        state="CANCELLED", closed_by=by, closed_at=Now(), close_reason="synthetic"
    )


def _gap_with_receipt(qty: str = "6") -> tuple[Any, GapCase, MaterialLot, Any, StockLedgerEntry]:
    by = user()
    mat, _u = f.material()
    sep, _ln = f.demand(mat, "10")
    gap = GapCase.objects.create(
        gap_no=f"SYN-GP-{f._n()}", serial_id=sep.serial_id, material=mat, qty_original=D(qty),
        qty_open=D(qty), uom_id=mat.base_uom_id, raised_by=by,
    )  # fmt: skip
    lt, where, entry = f.received_lot(qty, material=mat, by=by)
    return by, gap, lt, where, entry


def _cancel(gap: GapCase, by: Any) -> None:
    GapCase.objects.filter(pk=gap.pk).update(
        state="CANCELLED", closed_by=by, closed_at=Now(), close_reason="synthetic"
    )


def test_rev0611_allocation_first_then_reversal_of_the_receipt_waits_and_is_refused() -> None:
    by, gap, lt, where, entry = _gap_with_receipt("6")

    def reverse() -> StockLedgerEntry:
        return f.post("REVERSAL", lt, "6", by, from_location=where, reverses_entry=entry, reason="synthetic")

    result = _second_session_waits_for_first(reverse, lambda: f.allocate(gap, entry, "4", by))
    _refused(result, "RECEIPT_ALLOCATED_TO_GAP")
    gap.refresh_from_db()
    assert gap.qty_open == D("2")
    assert not StockLedgerEntry.objects.filter(reverses_entry=entry).exists()
    assert _bal(lt, where) == (D("6"), D("0"))
    _cancel(gap, by)


def test_rev0611_reversal_first_then_allocation_of_the_receipt_waits_and_is_refused() -> None:
    by, gap, lt, where, entry = _gap_with_receipt("6")

    def reverse() -> StockLedgerEntry:
        return f.post("REVERSAL", lt, "6", by, from_location=where, reverses_entry=entry, reason="synthetic")

    result = _second_session_waits_for_first(lambda: f.allocate(gap, entry, "4", by), reverse)
    _refused(result, "ck_warehouse_gap_receipt_allocation_entry")
    gap.refresh_from_db()
    assert gap.qty_open == D("6")
    assert not GapReceiptAllocation.objects.filter(receipt_entry=entry).exists()
    assert _bal(lt, where) == (D("0"), D("0"))
    _cancel(gap, by)
