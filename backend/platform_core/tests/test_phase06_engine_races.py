"""PHASE_06 / 06.3 engine concurrency on PostgreSQL: the same use case from two connections (WH-02, Gate (c),
idempotency). The first call runs in an open transaction of this connection; the second runs on another
connection, is proven to WAIT for the first (``pg_blocking_pids``: the audit chain lock of the unit of work /
the 0052 row locks) and then decides on the first one's committed result under READ COMMITTED - never a
double reservation, never negative stock, never a duplicate posting, never a 500.

* two reservation runs for the same stock: the second finds no free stock (SHORTAGE, nothing reserved) and
  explicit picks are refused INSUFFICIENT_AVAILABLE_STOCK;
* the same receipt with the same idempotency key twice: one receipt, one entry, the second call replays;
* two moves out of one balance: the second is refused NEGATIVE_STOCK_REFUSED;
* two issues of one reservation: the second is refused ISSUE_EXCEEDS_RESERVATION;
* a quality hold and a reservation of the same lot: the reservation is refused LOT_ON_QUALITY_HOLD;
* two GAP allocations of one receipt entry: the second is refused GAP_ALLOCATION_EXCEEDS;
* a count approval after a concurrent move: refused COUNT_STALE;
* DEC-095 (c): two unlotted openings from the accounted snapshot - the second is refused
  OPENING_BALANCE_EXISTS (one UNLOTTED lot per material); two replacements of the same material group - the
  second waits, sees the first and is refused COUNT_STALE (REV-0641: its count no longer describes the group);
  a receipt in flight makes a replacement wait and then COUNT_STALE; a receipt behind a replacement waits and
  stays; a posting waits for the per-material stock lock alone (not only for the audit chain lock).

Synthetic data only; committed rows are removed by the transactional flush (``audit_cleanup``)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.engine.errors import AleekhanError
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.warehouse import gaps, holds, postings, separations
from platform_core.warehouse.models import (
    LotBalance,
    MaterialLot,
    MaterialReceipt,
    MaterialReservation,
    QualityHold,
    SeparationLine,
    StockLedgerEntry,
)
from platform_core.warehouse.refusals import R6

from . import phase06_world as w
from .phase06_world import T0, People

D = Decimal


@pytest.fixture
def p(audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> People:
    w.catalogue()
    w.grant_withheld()
    w.open_rules(monkeypatch, *w.ALL_GATES)
    return w.people()


pytestmark = pytest.mark.django_db(transaction=True)


def _refused(result: Any, reason: R6) -> None:
    assert isinstance(result, AleekhanError), result
    assert reason.value in [e.code for e in result.errors], (result.code, result.errors)


def _race(first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    return _second_session_waits_for_first(second, first)


def _released(p: People, q: str, mat: Any = None, loc: Any = None) -> tuple[Any, Any, Any]:
    mat = mat or w.stock_material()[0]
    loc = loc or w.bin_()
    _rc, res = postings.post_receipt(
        p.who.caller,
        received_at=T0,
        lines=[{"material_id": mat.pk, "lot_no": f"SYN-{uuid.uuid4().hex[:6]}", "lot_kind": "LOT", "qty": q,
                "uom": mat.base_uom_id, "to_location_id": loc.pk}],
    )  # fmt: skip
    lt = res.lots[0]
    h = QualityHold.objects.get(lot=lt)
    with transaction.atomic():
        lf.cleared(lt)  # DEC-151
        holds.release_quality_hold(
            p.qm.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
        )
    return lt, loc, res.entries[0]


def _bal(lt: Any, loc: Any) -> tuple[Decimal, Decimal]:
    b = LotBalance.objects.get(lot=lt, location=loc)
    return b.on_hand_qty, b.reserved_qty


def test_two_reservation_runs_never_reserve_the_same_stock_twice(p: People) -> None:
    lt, loc, _e = _released(p, "10")
    s1, _l1 = f6.demand(lt.material, "10")
    s2, l2 = f6.demand(lt.material, "10")
    result = _race(
        lambda: separations.reserve_separation(p.who.caller, s1.pk),
        lambda: separations.reserve_separation(p.who2.caller, s2.pk),
    )
    assert not isinstance(result, BaseException), result
    assert _bal(lt, loc) == (D(10), D(10))
    assert not MaterialReservation.objects.filter(separation=s2).exists()
    assert SeparationLine.objects.get(pk=l2.pk).state == "SHORTAGE"
    pick = [{"separation_line_id": l2.pk, "lot_id": lt.pk, "location_id": loc.pk, "qty": "1"}]
    s3, l3 = f6.demand(lt.material, "1")
    lt2, loc2, _e = _released(p, "1", mat=lt.material)
    result = _race(
        lambda: separations.reserve_separation(
            p.who.caller, s3.pk,
            picks=[{"separation_line_id": l3.pk, "lot_id": lt2.pk, "location_id": loc2.pk, "qty": "1"}],
        ),
        lambda: separations.reserve_separation(
            p.who2.caller, s2.pk, picks=[{**pick[0], "lot_id": lt2.pk, "location_id": loc2.pk}]
        ),
    )  # fmt: skip
    _refused(result, R6.INSUFFICIENT_AVAILABLE_STOCK)
    assert _bal(lt2, loc2) == (D(1), D(1))


def test_same_receipt_key_twice_posts_once(p: People) -> None:
    mat, _u = w.stock_material()
    loc = w.bin_()
    k = uuid.uuid4()
    line = {"material_id": mat.pk, "lot_no": "SYN-RACE-1", "lot_kind": "LOT", "qty": "3",
            "uom": mat.base_uom_id, "to_location_id": loc.pk}  # fmt: skip

    def post(c: Any) -> Any:
        return postings.post_receipt(c, received_at=T0, lines=[line], idempotency_key=k)

    result = _race(lambda: post(p.who.caller), lambda: post(p.who2.caller))
    assert not isinstance(result, BaseException), result
    rc, res = result
    assert res.replayed
    assert StockLedgerEntry.objects.filter(idempotency_key=k).count() == 1
    assert MaterialReceipt.objects.filter(pk=rc.pk).count() == 1
    assert MaterialLot.objects.filter(lot_no="SYN-RACE-1").count() == 1


def test_two_moves_out_of_one_balance_never_go_negative(p: People) -> None:
    lt, a, _e = _released(p, "10")
    b, c = w.bin_(), w.bin_()

    def mv(caller: Any, to: Any) -> Any:
        return postings.move_stock(
            caller, lot_id=lt.pk, qty_="6", uom=lt.uom_id, from_location_id=a.pk, to_location_id=to.pk,
            reason="جابه‌جایی ساختگی",
        )  # fmt: skip

    result = _race(lambda: mv(p.who.caller, b), lambda: mv(p.who2.caller, c))
    _refused(result, R6.NEGATIVE_STOCK_REFUSED)
    assert _bal(lt, a) == (D(4), D(0)) and _bal(lt, b) == (D(6), D(0))
    assert not LotBalance.objects.filter(lot=lt, location=c, on_hand_qty__gt=0).exists()


def test_two_issues_of_one_reservation(p: People) -> None:
    lt, a, _e = _released(p, "5")
    sep, line = f6.demand(lt.material, "5")
    separations.reserve_separation(p.who.caller, sep.pk)
    r = MaterialReservation.objects.get(separation=sep)

    def issue(caller: Any) -> Any:
        return separations.issue_separation(caller, sep.pk, items=[{"reservation_id": r.pk, "qty": "5"}])

    result = _race(lambda: issue(p.who.caller), lambda: issue(p.who2.caller))
    assert isinstance(result, AleekhanError), result
    assert {e.code for e in result.errors} & {"ISSUE_EXCEEDS_RESERVATION", "STATE_NOT_ALLOWED"}
    assert _bal(lt, a) == (D(0), D(0))
    assert StockLedgerEntry.objects.filter(reservation=r, kind="ISSUE").count() == 1
    assert line.pk


def test_hold_then_reservation_of_the_same_lot(p: People) -> None:
    lt, a, _e = _released(p, "5")
    sep, line = f6.demand(lt.material, "5")
    pick = [{"separation_line_id": line.pk, "lot_id": lt.pk, "location_id": a.pk, "qty": "5"}]
    result = _race(
        lambda: holds.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason="توقف ساختگی"),
        lambda: separations.reserve_separation(p.who.caller, sep.pk, picks=pick),
    )
    _refused(result, R6.LOT_ON_QUALITY_HOLD)
    assert _bal(lt, a) == (D(5), D(0))


def test_two_gap_allocations_of_one_receipt(p: People) -> None:
    lt, a, entry = _released(p, "4")
    sep1, _l1 = f6.demand(lt.material, "1")
    sep2, _l2 = f6.demand(lt.material, "1")
    g1 = gaps.raise_gap(p.who.caller, serial_id=sep1.serial_id, material_id=lt.material_id, qty_="3",
                        uom=lt.uom_id)  # fmt: skip
    g2 = gaps.raise_gap(p.who.caller, serial_id=sep2.serial_id, material_id=lt.material_id, qty_="3",
                        uom=lt.uom_id)  # fmt: skip
    result = _race(
        lambda: gaps.allocate_receipt(p.who.caller, g1.pk, receipt_entry_id=entry.pk, qty_="3"),
        lambda: gaps.allocate_receipt(p.who2.caller, g2.pk, receipt_entry_id=entry.pk, qty_="3"),
    )
    _refused(result, R6.GAP_ALLOCATION_EXCEEDS)
    assert a.pk


def test_count_approval_after_a_concurrent_move_is_stale(p: People) -> None:
    lt, a, _e = _released(p, "10")
    c = postings.start_count(p.who.caller, kind="CYCLE")
    postings.record_count_line(
        p.who2.caller, c.pk, material_id=lt.material_id, location_id=a.pk, counted_qty="9", uom=lt.uom_id,
        lot_id=lt.pk,
    )  # fmt: skip
    c.refresh_from_db()
    c = postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)
    b = w.bin_()
    result = _race(
        lambda: postings.move_stock(
            p.who.caller, lot_id=lt.pk, qty_="1", uom=lt.uom_id, from_location_id=a.pk, to_location_id=b.pk,
            reason="جابه‌جایی ساختگی",
        ),
        lambda: postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version),
    )  # fmt: skip
    _refused(result, R6.COUNT_STALE)
    assert _bal(lt, a) == (D(9), D(0))


# ------------------------------------------------------------------------------------------- DEC-095 (c)
def _snap(p: People, mat: Any, closing: str) -> Any:
    return w.accounted_snapshot([w.SnapLine(mat, closing, opening=closing)], uploader=p.dio, accountant=p.whm)


def _unlotted(p: People, who: Any, snap: Any, root: Any) -> Any:
    return postings.post_opening_balance(
        who.caller, method="SNAPSHOT_UNLOTTED", reason="افتتاحیه ساختگی", source_snapshot_id=snap.pk,
        location_id=root.pk, idempotency_key=uuid.uuid4(),
    )  # fmt: skip


def test_two_unlotted_openings_post_one_unlotted_lot(p: People) -> None:
    mat, _u = w.stock_material()
    snap, root = _snap(p, mat, "10"), w.warehouse_root()
    third = w.holder_whm()
    result = _race(lambda: _unlotted(p, p.whm2, snap, root), lambda: _unlotted(p, third, snap, root))
    _refused(result, R6.OPENING_BALANCE_EXISTS)
    (lt,) = MaterialLot.objects.filter(material=mat, lot_kind="UNLOTTED")
    assert _bal(lt, root) == (D(10), D(0))
    assert StockLedgerEntry.objects.filter(lot=lt).count() == 1


def _approved_group_count(p: People, mat: Any, loc: Any, q: str) -> Any:
    c = postings.start_count(p.who.caller, kind="OPENING", scope_material_ids=[mat.pk])
    lt = postings.register_count_lot(
        p.who.caller, c.pk, material_id=mat.pk, lot_no=f"SYN-W-{uuid.uuid4().hex[:6]}", lot_kind="ROLL"
    )
    postings.record_count_line(
        p.who2.caller, c.pk, material_id=mat.pk, location_id=loc.pk, counted_qty=q, uom=mat.base_uom_id,
        lot_id=lt.pk,
    )  # fmt: skip
    c.refresh_from_db()
    c = postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)
    c, _r = postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version)
    return c


def _replace(p: People, c: Any) -> Any:
    return postings.post_opening_balance(
        p.whm2.caller, method="PHYSICAL_COUNT", reason="جایگزینی ساختگی", cycle_count_id=c.pk,
        idempotency_key=uuid.uuid4(),
    )  # fmt: skip


def _receipt(p: People, mat: Any, q: str, loc: Any) -> Any:
    return postings.post_receipt(
        p.who.caller,
        received_at=T0,
        lines=[{"material_id": mat.pk, "lot_no": f"SYN-{uuid.uuid4().hex[:6]}", "lot_kind": "LOT", "qty": q,
                "uom": mat.base_uom_id, "to_location_id": loc.pk}],
        idempotency_key=uuid.uuid4(),
    )  # fmt: skip


def _total(mat: Any) -> Decimal:
    return sum((x.on_hand_qty for x in LotBalance.objects.filter(lot__material=mat)), D(0))


def test_two_replacements_of_one_group_the_second_is_stale(p: People) -> None:
    """Both counts were submitted before either replacement: the first replacement moves the group's stock,
    so the second count no longer describes it -> COUNT_STALE (REV-0641), the group stays at the first
    count (never counted twice, never negative)."""
    mat, _u = w.stock_material()
    snap, root = _snap(p, mat, "10"), w.warehouse_root()
    _unlotted(p, p.whm2, snap, root)
    a, b = w.bin_(), w.bin_()
    c1, c2 = _approved_group_count(p, mat, a, "6"), _approved_group_count(p, mat, b, "4")
    result = _race(lambda: _replace(p, c1), lambda: _replace(p, c2))
    _refused(result, R6.COUNT_STALE)
    balances = list(LotBalance.objects.filter(lot__material=mat))
    assert all(x.on_hand_qty >= 0 for x in balances)
    assert _total(mat) == D(6)
    assert sum((x.on_hand_qty for x in balances if x.location_id == a.pk), D(0)) == D(6)
    assert not StockLedgerEntry.objects.filter(cycle_count=c2).exists()


def test_a_receipt_in_flight_makes_the_replacement_wait_and_then_stale(p: People) -> None:
    """REV-0641 race: a receipt of a group material is in flight (its lot and balance rows do not exist for
    the other session yet) when the replacement starts. The replacement waits, then sees the receipt and is
    refused COUNT_STALE; the receipt stays (10 unlotted + 3 received, nothing of the count posted)."""
    mat, _u = w.stock_material()
    snap, root = _snap(p, mat, "10"), w.warehouse_root()
    _unlotted(p, p.whm2, snap, root)
    a = w.bin_()
    c = _approved_group_count(p, mat, a, "9")
    result = _race(lambda: _receipt(p, mat, "3", a), lambda: _replace(p, c))
    _refused(result, R6.COUNT_STALE)
    assert _total(mat) == D(13)
    assert not StockLedgerEntry.objects.filter(cycle_count=c).exists()
    assert StockLedgerEntry.objects.filter(material=mat, kind="RECEIPT").count() == 1


def test_a_receipt_waits_for_the_replacement_and_stays(p: People) -> None:
    """REV-0641 race, the other order: the replacement holds the group; a concurrent receipt of the same
    material waits and is then posted on top of the counted stock (9 counted + 3 received = 12)."""
    mat, _u = w.stock_material()
    snap, root = _snap(p, mat, "10"), w.warehouse_root()
    _unlotted(p, p.whm2, snap, root)
    a = w.bin_()
    c = _approved_group_count(p, mat, a, "9")
    result = _race(lambda: _replace(p, c), lambda: _receipt(p, mat, "3", a))
    assert not isinstance(result, BaseException), result
    assert _total(mat) == D(12)
    (unl,) = MaterialLot.objects.filter(material=mat, lot_kind="UNLOTTED")
    assert _bal(unl, root) == (D(0), D(0))


def test_every_posting_waits_for_the_material_stock_lock_itself(p: People) -> None:
    """REV-0641: the stock lock is taken by the posting path itself, not only by the audit chain lock: a
    session that holds only ``lock_materials`` of a material (no unit of work, no chain lock) makes a
    receipt of that material wait; the receipt posts after it."""
    from platform_core.warehouse.w6common import lock_materials

    mat, _u = w.stock_material()
    a = w.bin_()
    result = _race(lambda: lock_materials([mat.pk]), lambda: _receipt(p, mat, "3", a))
    assert not isinstance(result, BaseException), result
    assert _total(mat) == D(3)
