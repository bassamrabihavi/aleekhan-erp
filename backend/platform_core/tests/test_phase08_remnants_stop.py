"""DEC-170 (APPROVED (a), employer card 2027-01-02 07:26 UTC; REV-1390): the remnants in the store stop with
the lot that they were cut from, until each of them is inspected and decided again. In the service, in the
database, in the same transaction. Committed rows, so that before and after a stop are different times.
Synthetic data only."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.phase01_factories import user
from platform_core.models import AuditEvent
from platform_core.quality.refusals import R8
from platform_core.warehouse import holds as wh
from platform_core.warehouse import postings, separations
from platform_core.warehouse.models import (
    LotBalance,
    MaterialLot,
    MaterialReservation,
    QualityHold,
    StockLedgerEntry,
    WarehouseLocation,
)
from platform_core.warehouse.refusals import R6

from . import phase06_world as w6
from .phase01_api import body, if_match, post, session_client
from .phase08_world import NOTE, World, refused, world
from .test_phase08_count_raises_lot import approve, counted, holds
from .test_phase08_lot_inspection import decide, inspect, refused6, release, status

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db")]
Lot = tuple[MaterialLot, WarehouseLocation]


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def p(w: World, monkeypatch: pytest.MonkeyPatch) -> w6.People:
    with transaction.atomic():
        w6.grant_withheld()
        w6.open_rules(monkeypatch, *w6.ALL_GATES)
        return w6.people()


def received(w: World, qty: str = "10") -> Lot:
    """Received into quarantine, inspected, released."""
    with transaction.atomic():
        lt, h = lf.quarantined(qty)
    decide(w, inspect(w, lt), h)
    return lt, LotBalance.objects.get(lot=lt).location


def cut(parent: MaterialLot, qty: str = "4") -> Lot:
    with transaction.atomic():
        return f6.received_lot(
            qty, material=parent.material, lot_kind="REMNANT", parent_lot=parent, usable_qty=Decimal(1)
        )[:2]


def empty(p: w6.People, piece: MaterialLot, at: WarehouseLocation) -> StockLedgerEntry:
    """A count finds nothing of it any more."""
    approve(p, counted(p, piece, {at: "0"}))
    return StockLedgerEntry.objects.get(lot=piece, kind="COUNT_ADJUSTMENT_OUT")


def stop(p: w6.People, lt: MaterialLot, kind: str = "QUALITY_HOLD") -> QualityHold:
    return wh.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason=NOTE, kind=kind)


def rejected(w: World, p: w6.People, lt: MaterialLot) -> None:
    """Without a hold in between that would stop the remnants first."""
    h = stop(p, lt)
    for x in MaterialLot.objects.filter(parent_lot=lt, quality_status="ON_HOLD"):
        decide(w, inspect(w, x), holds(x)[0])
    release(w.a, h, "REJECT_LOT")


def test_remnants_of_every_depth_stop_with_a_held_lot_and_their_reservations_wait(
    w: World, p: w6.People
) -> None:
    lt, _at = received(w)
    (piece, _p1), (gone, at_gone) = cut(lt), cut(lt)
    small, _p2 = cut(piece, "2")
    other = received(w)[0]
    empty(p, gone, at_gone)
    with transaction.atomic():
        sep, line = f6.demand(lt.material, "14")
    separations.reserve_separation(p.who.caller, sep.pk)
    mine = {r.lot_id: r for r in MaterialReservation.objects.filter(separation_line=line)}
    assert piece.pk in mine or small.pk in mine
    audits = AuditEvent.objects.filter(action="qa.material_hold.apply").count()

    first = stop(p, lt)
    assert [status(x) for x in (lt, piece, small, gone, other)] == ["ON_HOLD"] * 3 + ["RELEASED"] * 2
    assert len(holds(piece)) == len(holds(small)) == 1 and holds(gone) == []
    assert {h.applied_by_id for h in (*holds(piece), *holds(small))} == {p.qa.user.pk}
    assert AuditEvent.objects.filter(action="qa.material_hold.apply").count() == audits + 3
    for r in mine.values():
        r.refresh_from_db()
        assert r.suspended_by_hold_id == (holds(MaterialLot.objects.get(pk=r.lot_id))[0].pk)

    # the lot itself is free again: what was cut from it is not
    decide(w, inspect(w, lt), first)
    assert [status(x) for x in (lt, piece, small)] == ["RELEASED", "ON_HOLD", "ON_HOLD"]
    refused6(lambda: release(w.a, holds(piece)[0]), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")
    decide(w, inspect(w, piece), holds(piece)[0])
    assert [status(x) for x in (piece, small)] == ["RELEASED", "ON_HOLD"]
    if piece.pk in mine:
        mine[piece.pk].refresh_from_db()
        assert mine[piece.pk].suspended_at is None


def test_the_remnant_of_a_lot_that_nobody_ever_inspected_is_inspected_too(w: World, p: w6.People) -> None:
    """INTERIM rule 7 frees such a lot from the inspection, DEC-170 does not free what stopped with it."""
    with transaction.atomic():
        lt = f6.received_lot("5")[0]
    piece, _at = cut(lt)
    h = stop(p, lt)
    release(w.a, h)
    refused6(lambda: release(w.a, holds(piece)[0]), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")


def test_a_rejected_lot_stops_its_remnants_again_and_who_rejected_it_does_not_free_them(
    w: World, p: w6.People
) -> None:
    lt, _at = received(w)
    piece, _p = cut(lt)
    rejected(w, p, lt)  # the remnant was inspected and free before the rejection
    assert (status(lt), status(piece)) == ("REJECTED", "ON_HOLD")
    (h,) = holds(piece)
    assert h.applied_by_id == w.a.user.pk
    refused6(lambda: release(w.a2, h), R6.LOT_INSPECTION_REQUIRED, "PARENT_STOPPED_LATER")
    i = inspect(w, piece)
    refused6(lambda: decide(w, i, h), R6.APPROVER_IS_MAKER)
    decide(w, i, h, by=w.a2)
    assert (status(lt), status(piece)) == ("REJECTED", "RELEASED")


def test_an_inspection_from_before_the_stop_does_not_free_a_remnant_that_stood_already(
    w: World, p: w6.People
) -> None:
    lt, _at = received(w)
    piece, _p = cut(lt)
    own = stop(p, piece)
    i = inspect(w, piece)
    stop(p, lt)
    assert [h.pk for h in holds(piece)] == [own.pk]  # no second hold
    refused(lambda: decide(w, i, own), R8.INSPECTION_OUTDATED, at="disposition")
    decide(w, i, own, "KEEP_ON_HOLD")
    decide(w, inspect(w, piece), own)
    assert status(piece) == "RELEASED"


@pytest.mark.parametrize("what", ["hold", "reject"])
def test_the_database_refuses_a_stop_past_a_free_remnant(
    w: World, p: w6.People, what: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    lt, _at = received(w)
    piece, _p = cut(lt)
    h = None
    if what == "reject":
        h = stop(p, lt)
        decide(w, inspect(w, piece), holds(piece)[0])
    monkeypatch.setattr(wh, "_stop_remnants", lambda *_a: None)
    before = status(lt)
    with pytest.raises(IntegrityError, match="ck_warehouse_material_lot_remnants_stopped"):
        stop(p, lt) if h is None else release(w.a, h, "REJECT_LOT")
    assert (status(lt), status(piece)) == (before, "RELEASED")


def test_a_remnant_that_comes_back_after_the_stop_does_not_arrive_free(w: World, p: w6.People) -> None:
    lt, at = received(w)
    with transaction.atomic():
        sep, line = f6.demand(lt.material, "3")
    separations.reserve_separation(p.who.caller, sep.pk)
    res = MaterialReservation.objects.get(separation_line=line)
    separations.issue_separation(p.who.caller, sep.pk, items=[{"reservation_id": res.pk, "qty": "3"}])
    stop(p, lt)

    def back(qty: str) -> MaterialLot:
        out = postings.post_return(
            p.who.caller, lot_id=lt.pk, serial_id=sep.serial_id, qty_=qty, uom=lt.uom_id,
            to_location_id=at.pk, as_remnant=True, reason=NOTE, remnant_usable_qty=qty,
        )  # fmt: skip
        return MaterialLot.objects.get(pk=out.lots[0].pk)

    piece = back("1")
    assert status(piece) == "QUARANTINE" and len(holds(piece)) == 1
    release(w.a, holds(lt)[0], "REJECT_LOT")
    assert status(back("1")) == "QUARANTINE"
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_material_lot_remnant_of_released"),
        transaction.atomic(),
    ):
        MaterialLot.objects.create(
            material=lt.material, lot_no=f"SYN-{uuid.uuid4().hex[:8]}", lot_kind="REMNANT", parent_lot=lt,
            uom_id=lt.uom_id, quality_status="RELEASED", created_by=user(), updated_by=user(),
        )  # fmt: skip


def test_an_empty_remnant_gets_no_hold_and_no_stock_while_it_is_free(w: World, p: w6.People) -> None:
    lt, _at = received(w)
    (a, at_a), (b, at_b) = cut(lt), cut(lt)
    lost = empty(p, a, at_a)
    empty(p, b, at_b)
    stop(p, lt)
    assert (status(a), status(b)) == ("RELEASED", "RELEASED")
    approve(p, counted(p, b, {at_b: "1"}))  # found after all
    assert status(b) == "ON_HOLD"
    refused6(lambda: postings.reverse_entry(p.whm.caller, lost.pk, reason=NOTE), R6.LOT_ON_QUALITY_HOLD)
    stop(p, a)
    postings.reverse_entry(p.whm.caller, lost.pk, reason=NOTE)
    assert status(a) == "ON_HOLD" and LotBalance.objects.get(lot=a).on_hand_qty == 4


def test_a_remnant_that_was_inspected_after_the_stop_takes_stock_again(w: World, p: w6.People) -> None:
    lt, _at = received(w)
    piece, at = cut(lt)
    stop(p, lt)
    decide(w, inspect(w, piece), holds(piece)[0])
    lost = empty(p, piece, at)
    postings.reverse_entry(p.whm.caller, lost.pk, reason=NOTE)  # its own inspection is newer than the stop
    assert status(piece) == "RELEASED"


def test_a_count_that_holds_the_lot_stops_its_remnants_too(w: World, p: w6.People) -> None:
    """DEC-162 puts the lot on hold; DEC-170 knows no exception for the reason of a hold."""
    lt, at = received(w)
    piece, _p = cut(lt)
    approve(p, counted(p, lt, {at: "12"}))
    assert (status(lt), status(piece)) == ("ON_HOLD", "ON_HOLD")
    assert holds(piece)[0].applied_by_id == p.whm.user.pk


def pair(p: w6.People, w: World, *, lot_first: bool) -> tuple[Lot, Lot]:
    """A released lot and its remnant, the one or the other with the lower id (the ids are random)."""
    for _ in range(60):
        lt, at = received(w)
        piece, place = cut(lt)
        if (lt.pk < piece.pk) is lot_first:
            return (lt, at), (piece, place)
    raise AssertionError("60 random pairs in the same order")


@pytest.mark.parametrize("http", [False, True])
@pytest.mark.parametrize("lot_first", [True, False])
def test_rev1410_a_count_that_raises_a_lot_and_its_remnant_holds_each_once(
    w: World, p: w6.People, lot_first: bool, http: bool
) -> None:
    (lt, at), (piece, place) = pair(p, w, lot_first=lot_first)
    other, far = received(w)  # another line of the same count
    c = postings.start_count(p.who.caller, kind="AD_HOC")
    for x, where, found in ((lt, at, "12"), (piece, place, "5"), (other, far, "11")):
        postings.record_count_line(
            p.who2.caller, c.pk, material_id=x.material_id, location_id=where.pk, counted_qty=found,
            uom=x.uom_id, lot_id=x.pk,
        )  # fmt: skip
    c.refresh_from_db()
    c = postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)
    if http:
        r = post(
            session_client(p.whm.user),
            f"/warehouse/cycle-counts/{c.pk}/approve",
            {},
            **if_match(c.row_version),
        )
        assert (r.status_code, body(r)["status"]) == (200, "APPROVED"), r.content
    else:
        approve(p, c)
    for x, qty in ((lt, 12), (piece, 5), (other, 11)):
        assert (status(x), len(holds(x))) == ("ON_HOLD", 1)
        assert sum(b.on_hand_qty for b in LotBalance.objects.filter(lot=x)) == qty


def test_rev1413_a_piece_of_a_remnant_that_was_empty_at_the_stop_does_not_start_free(
    w: World, p: w6.People
) -> None:
    """No service cuts a remnant from a remnant today; the rule holds for every writer, at any depth."""
    lt, _at = received(w)
    piece, place = cut(lt)
    empty(p, piece, place)
    stop(p, lt)
    assert status(piece) == "RELEASED"
    before = MaterialLot.objects.count()
    with pytest.raises(IntegrityError, match="ck_warehouse_material_lot_remnant_of_released"):
        cut(piece, "2")
    assert MaterialLot.objects.count() == before
    # inspected and released after the stop: what is cut from it now is free again
    good, _g = cut(received(w)[0])
    assert good.parent_lot_id is not None
    stop(p, MaterialLot.objects.get(pk=good.parent_lot_id))
    decide(w, inspect(w, good), holds(good)[0])
    assert status(cut(good, "1")[0]) == "RELEASED"


def test_a_lot_without_remnants_as_before(w: World, p: w6.People) -> None:
    lt, _at = received(w)
    n = QualityHold.objects.count()
    stop(p, lt)
    assert QualityHold.objects.count() == n + 1
    with connection.cursor() as cur:
        cur.execute("SELECT public.phase08_lot_stopped_at(%s)", [lt.pk])
        assert cur.fetchone() == (None,)
