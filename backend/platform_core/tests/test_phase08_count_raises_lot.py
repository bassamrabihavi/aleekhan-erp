"""PHASE_08 / 08.4c (WORK-AHEAD): an approved count that adds quantity to a released material lot puts the
whole lot on hold until a new inspection is recorded and decided (DEC-162). PROVISIONAL (option a) by the
2-hour rule DEC-068, no decision of the employer. Synthetic data only."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import holder
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.quality.refusals import R8
from platform_core.quality.services import lots
from platform_core.warehouse import holds as wh
from platform_core.warehouse import ports, postings, separations
from platform_core.warehouse.models import (
    CycleCount,
    LotBalance,
    MaterialLot,
    MaterialReservation,
    QualityHold,
    StockLedgerEntry,
    WarehouseLocation,
)
from platform_core.warehouse.refusals import R6

from . import phase06_world as w6
from .phase08_world import NOTE, World, refused, world
from .test_phase08_lot_inspection import decide, inspect, refused6, release, settle, start, status
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db
Places = dict[WarehouseLocation, str]


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def p(w: World, monkeypatch: pytest.MonkeyPatch) -> w6.People:
    w6.grant_withheld()
    w6.open_rules(monkeypatch, *w6.ALL_GATES)
    return w6.people()


def released(w: World, qty: str = "10") -> tuple[MaterialLot, WarehouseLocation]:
    """Received into quarantine, inspected, released."""
    lt, h = lf.quarantined(qty)
    decide(w, inspect(w, lt), h)
    assert status(lt) == "RELEASED"
    return lt, LotBalance.objects.get(lot=lt).location


def counted(p: w6.People, lt: MaterialLot, found: Places, by: Any = None) -> CycleCount:
    c = postings.start_count(p.who.caller, kind="AD_HOC")
    for place, qty in found.items():
        postings.record_count_line(
            p.who2.caller, c.pk, material_id=lt.material_id, location_id=place.pk, counted_qty=qty,
            uom=lt.uom_id, lot_id=lt.pk,
        )  # fmt: skip
    c.refresh_from_db()
    return postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)


def approve(p: w6.People, c: CycleCount) -> None:
    postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version)
    settle()


def holds(lt: MaterialLot) -> list[QualityHold]:
    return list(QualityHold.objects.filter(lot=lt, status="ACTIVE"))


def test_a_released_lot_that_got_more_waits_for_a_new_inspection(w: World, p: w6.People) -> None:
    lt, place = released(w)
    sep, line = f6.demand(lt.material, "3")
    separations.reserve_separation(p.who.caller, sep.pk)
    mine = MaterialReservation.objects.get(separation_line=line)
    assert mine.suspended_at is None
    c = counted(p, lt, {place: "12"})
    last = OutboxEvent.objects.count(), AuditEvent.objects.count()
    approve(p, c)
    assert status(lt) == "ON_HOLD"
    (h,) = holds(lt)
    assert (h.kind, h.applied_by_id) == ("QUALITY_HOLD", p.whm.user.pk)
    mine.refresh_from_db()
    assert mine.suspended_by_hold_id == h.pk
    # S1: what tells of it holds no quantity and no name
    told = [e.payload for e in OutboxEvent.objects.order_by("created_at", "pk")[last[0] :]]
    assert any(str(h.pk) in json.dumps(t, default=str) for t in told)
    for t in told:
        assert lt.lot_no not in json.dumps(t, default=str) and h.reason not in json.dumps(
            t, default=str, ensure_ascii=False
        )

    # the inspection from before the count does not free it, a new one that is decided does
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_OUTDATED")
    again = inspect(w, lt)
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_WAITS")
    decide(w, again, h)
    assert status(lt) == "RELEASED" and holds(lt) == []


def test_who_approved_the_count_does_not_free_the_lot(w: World, p: w6.People) -> None:
    lt, place = released(w)
    c = counted(p, lt, {place: "11"})
    both = holder("warehouse_manager", "quality_manager")
    postings.approve_count(both.caller, c.pk, expected_version=c.row_version)
    settle()
    (h,) = holds(lt)
    i = inspect(w, lt)
    refused6(lambda: decide(w, i, h, by=both), R6.APPROVER_IS_MAKER)


@pytest.mark.parametrize("found", ["10", "9", "0"])
def test_a_count_that_confirms_or_lowers_changes_nothing(w: World, p: w6.People, found: str) -> None:
    lt, place = released(w)
    approve(p, counted(p, lt, {place: found}))
    assert (status(lt), holds(lt)) == ("RELEASED", [])


def test_the_places_of_a_lot_are_added_up(w: World, p: w6.People) -> None:
    """Pieces that lie at another place than the books say are no surplus; two surpluses are one hold."""
    lt, a = released(w)
    b = w6.bin_()
    approve(p, counted(p, lt, {a: "6", b: "4"}))
    assert (status(lt), holds(lt)) == ("RELEASED", [])
    approve(p, counted(p, lt, {a: "7", b: "5"}))
    assert status(lt) == "ON_HOLD" and len(holds(lt)) == 1


def test_only_the_lot_that_got_more(w: World, p: w6.People) -> None:
    (more, a), (less, b) = released(w), released(w)
    c = postings.start_count(p.who.caller, kind="AD_HOC")
    for lt, place, qty in ((more, a, "11"), (less, b, "9")):
        postings.record_count_line(
            p.who2.caller, c.pk, material_id=lt.material_id, location_id=place.pk, counted_qty=qty,
            uom=lt.uom_id, lot_id=lt.pk,
        )  # fmt: skip
    c.refresh_from_db()
    approve(p, postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version))
    assert (status(more), status(less)) == ("ON_HOLD", "RELEASED")


def test_a_lot_that_is_not_released_gets_no_second_hold(w: World, p: w6.People) -> None:
    lt, h = lf.quarantined()
    place = LotBalance.objects.get(lot=lt).location
    i = inspect(w, lt)
    approve(p, counted(p, lt, {place: "12"}))
    assert (status(lt), [x.pk for x in holds(lt)]) == ("QUARANTINE", [h.pk])
    refused(lambda: decide(w, i, h), R8.INSPECTION_OUTDATED, at="disposition")  # as before (0807)


def test_a_lot_that_never_was_in_quarantine_nor_inspected_stays_free(w: World, p: w6.People) -> None:
    """INTERIM rule 7 of the integration notes, section 34. Once somebody inspected it, the rule applies."""
    lt, place, _e = f6.received_lot("5")
    approve(p, counted(p, lt, {place: "6"}))
    assert (status(lt), holds(lt)) == ("RELEASED", [])
    h = wh.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason=NOTE)
    decide(w, inspect(w, lt), h)
    assert status(lt) == "RELEASED"
    approve(p, counted(p, lt, {place: "7"}))
    assert status(lt) == "ON_HOLD"


def remnant(parent: MaterialLot, qty: str = "2") -> tuple[MaterialLot, WarehouseLocation]:
    piece, place, _e = f6.received_lot(
        qty, material=parent.material, lot_kind="REMNANT", parent_lot=parent, usable_qty=Decimal(1)
    )
    return piece, place


@pytest.mark.parametrize("depth", [1, 2])
def test_a_remnant_follows_the_lot_that_it_was_cut_from(w: World, p: w6.People, depth: int) -> None:
    """REV-1380: PROVISIONAL, part of DEC-162."""
    lt, _place = released(w)
    parent = lt
    for _ in range(depth):
        (piece, at), parent = remnant(parent), parent
        parent, sibling = piece, remnant(parent)[0]
    approve(p, counted(p, piece, {at: "2"}))
    assert (status(piece), holds(piece)) == ("RELEASED", [])
    approve(p, counted(p, piece, {at: "500"}))
    assert (status(piece), status(lt), status(sibling)) == ("ON_HOLD", "RELEASED", "RELEASED")
    (h,) = holds(piece)
    # neither the inspection of the parent nor another person lifts it, in the service or beside it
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")
    with pytest.raises(IntegrityError, match="ck_warehouse_quality_hold_inspected"), transaction.atomic():
        lf.lift(h, user())
    decide(w, inspect(w, piece), h)
    assert (status(piece), holds(piece)) == ("RELEASED", [])


def test_a_hold_on_a_remnant_for_another_reason_needs_an_inspection_too(w: World, p: w6.People) -> None:
    piece, _at = remnant(released(w)[0])
    h = wh.apply_quality_hold(p.qa.caller, lot_id=piece.pk, reason=NOTE)
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "INSPECTION_MISSING")


# REV-1391: each condition of ``phase08_lot_under_inspection`` alone, seen from a remnant
def test_the_inspection_of_the_parent_alone_is_enough(w: World, p: w6.People) -> None:
    """The parent never was in quarantine, and the remnant was cut before anybody inspected it."""
    lt, _place, _e = f6.received_lot("5")
    piece, at = remnant(lt)
    h = wh.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason=NOTE)
    decide(w, inspect(w, lt), h)
    assert not QualityHold.objects.filter(lot=lt, kind="INCOMING_QUARANTINE").exists()
    approve(p, counted(p, piece, {at: "3"}))
    assert status(piece) == "ON_HOLD"


def test_the_quarantine_of_the_parent_alone_is_enough(w: World, p: w6.People) -> None:
    """Old rows: the parent was released from quarantine without an inspection."""
    lt, _place, _e = f6.received_lot("5")
    with connection.cursor() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        lf.lift(lf.hold(lt), user())
        cur.execute("SET LOCAL session_replication_role = origin")
    assert status(lt) == "RELEASED"
    piece, at = remnant(lt)
    approve(p, counted(p, piece, {at: "3"}))
    assert status(piece) == "ON_HOLD"


def test_a_cancelled_inspection_of_the_parent_counts_for_nothing(w: World, p: w6.People) -> None:
    lt, _place, _e = f6.received_lot("5")
    piece, at = remnant(lt)
    h = wh.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason=NOTE)
    w.do(lots.cancel_lot_inspection, w.m, start(w, lt), reason=NOTE)
    release(w.a, h)  # no inspection is asked for the parent either
    approve(p, counted(p, piece, {at: "3"}))
    assert (status(lt), status(piece), holds(piece)) == ("RELEASED", "RELEASED", [])


def test_a_remnant_of_a_free_lot_stays_free(w: World, p: w6.People) -> None:
    """INTERIM rule 7."""
    piece, at = remnant(f6.received_lot("5")[0])
    approve(p, counted(p, piece, {at: "6"}))
    assert (status(piece), holds(piece)) == ("RELEASED", [])
    h = wh.apply_quality_hold(p.qa.caller, lot_id=piece.pk, reason=NOTE)
    release(w.a, h)
    assert status(piece) == "RELEASED"


def test_a_lot_released_from_quarantine_before_the_inspection_rule(w: World, p: w6.People) -> None:
    """Old rows: released from quarantine when 0807 did not exist, so without any inspection."""
    lt, place, _e = f6.received_lot("5")
    with connection.cursor() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        lf.lift(lf.hold(lt), user())
        cur.execute("SET LOCAL session_replication_role = origin")
    approve(p, counted(p, lt, {place: "6"}))
    (h,) = holds(lt)
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED)


def test_the_opening_count_of_a_material_follows_the_rule(w: World, p: w6.People) -> None:
    lt, place = released(w)
    c = postings.start_count(p.who.caller, kind="OPENING", scope_material_ids=[lt.material_id])
    postings.record_count_line(
        p.who2.caller, c.pk, material_id=lt.material_id, location_id=place.pk, counted_qty="12",
        uom=lt.uom_id, lot_id=lt.pk,
    )  # fmt: skip
    c.refresh_from_db()
    approve(p, postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version))
    assert status(lt) == "RELEASED"  # the approval of an opening count posts nothing
    postings.post_opening_balance(
        p.whm2.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=c.pk
    )
    settle()
    assert (status(lt), len(holds(lt))) == ("ON_HOLD", 1)


def test_without_quality_nothing_is_added(w: World, p: w6.People) -> None:
    lt, place = released(w)
    c = counted(p, lt, {place: "12"})
    with ports.connected(None):
        refused6(
            lambda: postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version),
            R6.LOT_INSPECTION_REQUIRED,
            "not connected",
        )
    c.refresh_from_db()
    assert (c.status, LotBalance.objects.get(lot=lt).on_hand_qty) == ("SUBMITTED", Decimal(10))


def test_the_database_refuses_a_surplus_without_a_hold(
    w: World, p: w6.People, monkeypatch: pytest.MonkeyPatch
) -> None:
    lt, place = released(w)
    c = counted(p, lt, {place: "12"})
    # the service that forgot its part
    monkeypatch.setattr(wh, "hold_raised_lots", lambda *a: None)
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_stock_ledger_count_raise_held"),
        transaction.atomic(),
    ):
        approve(p, c)

    # and any other writer: one more entry of a count that was approved
    c = counted(p, lt, {place: "10"})
    approve(p, c)

    def direct(kind: str, **at: Any) -> StockLedgerEntry:
        return f6.post(kind, lt, "1", user(), cycle_count_id=c.pk, reason="SYN", **at)

    with (
        pytest.raises(IntegrityError, match="ck_warehouse_stock_ledger_count_raise_held"),
        transaction.atomic(),
    ):
        direct("COUNT_ADJUSTMENT_IN", to_location=place)
        settle()
    with connection.cursor() as cur:
        cur.execute("SELECT count(*) FROM phase08_lots_raised_by_count(%s)", [uuid.uuid4()])
        assert cur.fetchone() == (0,)
