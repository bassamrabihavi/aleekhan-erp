"""PHASE_06 / 06.3 domain engine - use cases on the test database (no HTTP): the single rule switch (every
gated operation answers 409 RULE_NOT_APPROVED and writes nothing while DEC-015 / 016 / 017 / 106 are open),
receipts only by Warehouse (Gate d), QUARANTINE + QA four-eyes release (DEC-099 (a)), moves / returns /
reversals / counts / opening (DEC-095 / DEC-102 (a)), idempotent replays, separation from the released BOM
(BOM-02), reservation without double reservation and issue (WH-02), quality holds suspending reservations,
GAP lifecycle closed only by receipts (DEC-098 (a)), the Rahkaran workbook import (raw cells + formula text
kept, price column never stored; WH-05), snapshot accounting gated by DEC-016 and its stale banner UNKNOWN
without a configured threshold (WH-01), reconciliation (differences only, never adjusts), requirement run
(gated). Every mutation writes audit + a catalogued outbox event; every catalogued PHASE_06 event type is
asserted by name in this file. Every value is SYNTHETIC."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from platform_core.devtools import phase06_factories as f6
from platform_core.engine.errors import AleekhanError
from platform_core.engine.events import CATALOGUE
from platform_core.integration import phase06_import as imp
from platform_core.integration import reconciliation as recon
from platform_core.integration.models import ImportBatch, StagingRow
from platform_core.integration.phase06_models import (
    ErpReconciliation,
    ImportProfileRevision,
    ReconciliationFinding,
    SourceCell,
)
from platform_core.material.models import MaterialItem
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.supply import requirements
from platform_core.supply.material_models import RequirementRow
from platform_core.warehouse import gaps, holds, postings, separations, snapshots
from platform_core.warehouse.models import (
    CycleCount,
    GapCase,
    LotBalance,
    MaterialLot,
    MaterialReservation,
    QualityHold,
    SeparationLine,
    SourceSnapshot,
    SourceSnapshotLine,
    StockLedgerEntry,
    WarehouseLocation,
)
from platform_core.warehouse.pure import NetInput
from platform_core.warehouse.refusals import R6, REASON_CODE

from . import phase06_world as w
from .phase06_world import T0, People

pytestmark = pytest.mark.django_db
D = Decimal
STOCK, SNAP = R6.STOCK_RULE_NOT_APPROVED, R6.SNAPSHOT_RULE_NOT_APPROVED


# ---------------------------------------------------------------------------------------------- helpers
def refused(fn: Callable[[], Any], reason: R6 | None = None, *, code: str | None = None) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    expected = code or str(REASON_CODE[R6(str(reason))])
    assert str(exc.value.code) == expected, (exc.value.code, exc.value.errors)
    if reason is not None:
        assert reason.value in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


def emitted(event: str, **payload: Any) -> OutboxEvent:
    qs = OutboxEvent.objects.filter(event_type=event)
    for k, v in payload.items():
        qs = qs.filter(**{f"payload__{k}": v})
    ev = qs.order_by("-id").first()
    assert ev is not None, (event, payload)
    assert AuditEvent.objects.filter(resource_type=ev.aggregate_type, resource_id=ev.aggregate_id).exists()
    return ev


def bal(lt: MaterialLot, loc: WarehouseLocation) -> tuple[Decimal, Decimal]:
    b = LotBalance.objects.filter(lot=lt, location=loc).first()
    return (b.on_hand_qty, b.reserved_qty) if b else (D(0), D(0))


def _sid(res: imp.ImportResult) -> uuid.UUID:
    assert res.snapshot_id is not None
    return res.snapshot_id


def counts() -> tuple[int, int, int]:
    return AuditEvent.objects.count(), OutboxEvent.objects.count(), StockLedgerEntry.objects.count()


@pytest.fixture
def p() -> People:
    w.catalogue()
    w.grant_withheld()
    return w.people()


@pytest.fixture
def gates_open(monkeypatch: pytest.MonkeyPatch) -> None:
    w.open_rules(monkeypatch, *w.ALL_GATES)


def receive(p: People, mat: MaterialItem, q: str, loc: WarehouseLocation, **line: Any) -> tuple[Any, Any]:
    return postings.post_receipt(
        p.who.caller,
        received_at=T0,
        lines=[
            {
                "material_id": mat.pk,
                "lot_no": f"SYN-L-{uuid.uuid4().hex[:6]}",
                "lot_kind": "LOT",
                "qty": q,
                "uom": mat.base_uom_id,
                "to_location_id": loc.pk,
                **line,
            }
        ],
        idempotency_key=uuid.uuid4(),
    )


def release_lot(p: People, lt: MaterialLot) -> None:
    h = QualityHold.objects.get(lot=lt, status="ACTIVE")
    holds.release_quality_hold(
        p.qa.caller, h.pk, disposition="RELEASE", note="آزادسازی ساختگی", expected_version=h.row_version
    )


def released_lot(p: People, q: str = "10", loc: WarehouseLocation | None = None, mat: Any = None) -> Any:
    loc = loc or w.bin_()
    mat = mat or w.stock_material()[0]
    _rc, res = receive(p, mat, q, loc)
    lt = res.lots[0]
    release_lot(p, lt)
    lt.refresh_from_db()
    return lt, loc, res.entries[0]


# ---------------------------------------------------------------------------------------------- the switch
def test_every_gated_operation_answers_rule_not_approved_and_writes_nothing(p: People) -> None:
    """One switch (engine/rules registry, empty in production): 409 RULE_NOT_APPROVED naming the decision."""
    lt, loc, entry = f6.received_lot("5", by=p.who.user)
    x = uuid.uuid4()
    before = counts()
    calls: list[tuple[Callable[[], Any], R6]] = [
        (lambda: w_receipt(p, lt.material, loc), R6.STOCK_RULE_NOT_APPROVED),
        (
            lambda: postings.post_return(
                p.who.caller, lot_id=lt.pk, serial_id=x, qty_="1", uom=lt.uom_id, to_location_id=loc.pk,
                as_remnant=False, reason="برگشت ساختگی",
            ),
            R6.STOCK_RULE_NOT_APPROVED,
        ),
        (
            lambda: postings.post_opening_balance(
                p.whm.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=x
            ),
            R6.STOCK_RULE_NOT_APPROVED,
        ),
        (lambda: postings.reverse_entry(p.who.caller, entry.pk, reason="اصلاح ساختگی"), STOCK),
        (lambda: postings.approve_count(p.whm.caller, x, expected_version=1), R6.STOCK_RULE_NOT_APPROVED),
        (
            lambda: holds.release_quality_hold(
                p.qa.caller, x, disposition="RELEASE", note="ساختگی", expected_version=1
            ),
            R6.STOCK_RULE_NOT_APPROVED,
        ),
        (lambda: separations.reserve_separation(p.who.caller, x), R6.STOCK_RULE_NOT_APPROVED),
        (
            lambda: separations.issue_separation(p.who.caller, x, items=[{"reservation_id": x, "qty": "1"}]),
            R6.STOCK_RULE_NOT_APPROVED,
        ),
        (lambda: snapshots.stock_availability(p.who.caller, lt.material_id), R6.STOCK_RULE_NOT_APPROVED),
        (lambda: snapshots.account_snapshot(p.whm.caller, x, expected_version=1), SNAP),
        (lambda: recon.create_reconciliation(p.who.caller, x), R6.STOCK_RULE_NOT_APPROVED),
        (
            lambda: requirements.start_requirement_run(p.supo.caller, rows=[], demand_as_of=T0),
            R6.STOCK_RULE_NOT_APPROVED,
        ),
    ]  # fmt: skip
    for fn, reason in calls:
        exc = refused(fn, reason, code="RULE_NOT_APPROVED")
        assert exc.decision_id in {"DEC-015", "DEC-016"}
    assert counts() == before


def w_receipt(p: People, mat: MaterialItem, loc: WarehouseLocation) -> Any:
    return receive(p, mat, "1", loc)


def test_partially_opened_switch_still_blocks_by_the_next_decision(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    w.open_rules(monkeypatch, "DEC-015")
    mat, _u = w.stock_material()
    exc = refused(lambda: receive(p, mat, "1", w.bin_()), R6.UOM_RULE_NOT_APPROVED, code="RULE_NOT_APPROVED")
    assert exc.decision_id == "DEC-017"
    exc = refused(
        lambda: requirements.start_requirement_run(p.supo.caller, rows=[], demand_as_of=T0),
        R6.UOM_RULE_NOT_APPROVED,
        code="RULE_NOT_APPROVED",
    )
    w.open_rules(monkeypatch, "DEC-015", "DEC-017")
    exc = refused(
        lambda: requirements.start_requirement_run(p.supo.caller, rows=[], demand_as_of=T0),
        R6.REQUIREMENT_RULE_NOT_APPROVED,
        code="RULE_NOT_APPROVED",
    )
    assert exc.decision_id == "DEC-106"


# ---------------------------------------------------------------------------------------------- Gate (d)
def test_only_warehouse_posts_receipts_and_only_qa_releases(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    loc = w.bin_()
    sup = p.supo.caller
    refused(
        lambda: postings.post_receipt(sup, received_at=T0, lines=[{"material_id": mat.pk}]),
        R6.RECEIPT_NOT_BY_SUPPLY,
    )
    _rc, res = receive(p, mat, "4", loc)
    h = QualityHold.objects.get(lot=res.lots[0])
    refused(
        lambda: holds.release_quality_hold(
            p.whm.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
        ),
        R6.QA_RELEASE_NOT_BY_WAREHOUSE,
    )


# ---------------------------------------------------------------------------------------------- receipts
def test_receipt_lots_start_in_quarantine_and_the_key_replays(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    loc = w.bin_()
    k = uuid.uuid4()
    line = {
        "material_id": mat.pk, "lot_no": "SYN-L-R1", "lot_kind": "ROLL", "qty": "12.5",
        "uom": mat.base_uom_id,
        "to_location_id": loc.pk, "nominal_qty": "12", "usable_qty": "11.5",
    }  # fmt: skip
    rc, res = postings.post_receipt(p.who.caller, received_at=T0, lines=[line], idempotency_key=k)
    lt = res.lots[0]
    assert lt.quality_status == "QUARANTINE" and lt.lot_kind == "ROLL" and lt.usable_qty == D("11.5")
    assert QualityHold.objects.get(lot=lt).kind == "INCOMING_QUARANTINE"
    assert bal(lt, loc) == (D("12.5"), D(0))
    emitted("warehouse.receipt.posted", id=str(rc.pk))
    emitted("warehouse.stock_transaction.received", id=str(res.transaction_id), kind="RECEIPT")
    before = counts()
    rc2, res2 = postings.post_receipt(p.who.caller, received_at=T0, lines=[line], idempotency_key=k)
    assert rc2.pk == rc.pk and res2.replayed and counts() == before  # nothing written, no event
    refused(
        lambda: postings.post_receipt(
            p.who.caller, received_at=T0, lines=[{**line, "qty": "3"}], idempotency_key=k
        ),
        R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
    )
    other = w.stock_material()[1]
    refused(lambda: receive(p, mat, "1", loc, uom=other.code), R6.UOM_CONVERSION_MISSING)
    refused(lambda: receive(p, mat, 1.5, loc), R6.QUANTITY_FORMAT)  # type: ignore[arg-type]


def test_qa_release_is_four_eyes_and_reject_lot_rejects_every_hold(p: People, gates_open: None) -> None:
    lt, _loc, _e = released_lot(p)
    emitted("qa.material_hold.released")
    emitted("warehouse.material_lot.status_changed", id=str(lt.pk), quality_status="RELEASED")
    h = holds.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason="توقف ساختگی")
    emitted("qa.material_hold.applied", id=str(h.pk))
    refused(
        lambda: holds.release_quality_hold(
            p.qa.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
        ),
        R6.APPROVER_IS_MAKER,
    )
    holds.release_quality_hold(
        p.qa2.caller, h.pk, disposition="REJECT_LOT", note="رد ساختگی", expected_version=h.row_version
    )
    lt.refresh_from_db()
    assert lt.quality_status == "REJECTED"
    emitted("qa.material_hold.lot_rejected", id=str(h.pk))
    refused(lambda: holds.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason="ساختگی"), R6.LOT_REJECTED)


def test_lot_grade_is_set_by_another_person_than_the_lot_creator(p: People, gates_open: None) -> None:
    lt, _loc, _e = released_lot(p)
    lt2 = holds.set_lot_grade(p.qa.caller, lt.pk, grade_text="SYN-G1", expected_version=lt.row_version)
    assert lt2.grade_text == "SYN-G1"
    ev = emitted("warehouse.material_lot.grade_set", id=str(lt.pk))
    assert "SYN-G1" not in str(ev.payload)  # the grade never travels in an event


# ---------------------------------------------------------------------------------------------- moves etc.
def test_move_conserves_quantity_refuses_negative_and_reserved_stock(p: People, gates_open: None) -> None:
    lt, a, _e = released_lot(p, "10")
    b = w.bin_()
    k = uuid.uuid4()
    mv = {"lot_id": lt.pk, "qty_": "4", "uom": lt.uom_id, "from_location_id": a.pk, "to_location_id": b.pk}
    res = postings.move_stock(p.who.caller, **mv, reason="جابه‌جایی ساختگی", idempotency_key=k)
    assert bal(lt, a)[0] + bal(lt, b)[0] == D(10) and bal(lt, b) == (D(4), D(0))
    emitted("warehouse.stock_transaction.moved", id=str(res.transaction_id))
    again = postings.move_stock(p.who.caller, **mv, reason="جابه‌جایی ساختگی", idempotency_key=k)
    assert again.replayed and bal(lt, b) == (D(4), D(0))
    refused(
        lambda: postings.move_stock(p.who.caller, **{**mv, "qty_": "7"}, reason="ساختگی"),
        R6.NEGATIVE_STOCK_REFUSED,
    )
    _sep, ln = f6.demand(lt.material, "5")
    f6.reserve(ln, lt, a, "5")
    refused(lambda: postings.move_stock(p.who.caller, **mv, reason="ساختگی"), R6.RESERVED_STOCK_NOT_FREE)
    assert bal(lt, a) == (D(6), D(5))
    refused(
        lambda: postings.move_stock(p.who.caller, **{**mv, "uom": "PIECE"}, reason="ساختگی"), R6.UOM_MISMATCH
    )


def test_reversal_mirrors_once_and_issue_is_never_reversed(p: People, gates_open: None) -> None:
    lt, a, rec = released_lot(p, "3")
    res = postings.reverse_entry(p.who.caller, rec.pk, reason="ثبت اشتباه ساختگی")
    assert res.entries[0].kind == "REVERSAL" and bal(lt, a) == (D(0), D(0))
    emitted("warehouse.stock_transaction.reversed", id=str(res.transaction_id))
    refused(
        lambda: postings.reverse_entry(p.who.caller, rec.pk, reason="دوباره ساختگی"),
        R6.ENTRY_ALREADY_REVERSED,
    )
    refused(
        lambda: postings.reverse_entry(p.who.caller, res.entries[0].pk, reason="ساختگی"), R6.STATE_NOT_ALLOWED
    )


def test_locations_create_and_retire_only_when_empty(p: People, gates_open: None) -> None:
    wh = postings.create_location(p.who.caller, code="SYN-WH-1", name_fa="انبار ساختگی", kind="WAREHOUSE")
    emitted("warehouse.location.created", id=str(wh.pk))
    zone = postings.create_location(
        p.who.caller, code="SYN-Z-1", name_fa="ناحیه ساختگی", kind="ZONE", parent_id=wh.pk
    )
    lt, _a, _e = released_lot(p, "1", loc=zone)
    refused(
        lambda: postings.retire_location(p.who.caller, zone.pk, expected_version=zone.row_version),
        R6.LOCATION_NOT_EMPTY,
    )
    empty = postings.create_location(
        p.who.caller, code="SYN-Z-2", name_fa="ناحیه ساختگی ۲", kind="ZONE", parent_id=wh.pk
    )
    postings.retire_location(p.who.caller, empty.pk, expected_version=empty.row_version)
    emitted("warehouse.location.retired", id=str(empty.pk), status="RETIRED")
    refused(lambda: released_lot(p, "1", loc=empty), R6.LOCATION_NOT_ACTIVE)
    assert lt.pk


# ---------------------------------------------------------------------------------------------- counts
def test_cycle_count_variance_posts_only_by_an_approver_who_counted_nothing(
    p: People, gates_open: None
) -> None:
    lt, a, _e = released_lot(p, "10")
    c = postings.start_count(p.who.caller, kind="CYCLE", scope_location_id=a.pk)
    emitted("warehouse.cycle_count.started", id=str(c.pk))
    postings.record_count_line(
        p.who2.caller, c.pk, material_id=lt.material_id, location_id=a.pk, counted_qty="8", uom=lt.uom_id,
        lot_id=lt.pk,
    )  # fmt: skip
    emitted("warehouse.cycle_count.line_recorded", id=str(c.pk))
    c.refresh_from_db()
    c = postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)
    emitted("warehouse.cycle_count.submitted", id=str(c.pk))
    refused(
        lambda: postings.approve_count(p.who2.caller, c.pk, expected_version=c.row_version),
        code="ACCESS_DENIED",
    )
    assert CycleCount.objects.get(pk=c.pk).status == "SUBMITTED"
    c2, res = postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version, note="تأیید ساختگی")
    assert res is not None and res.entries[0].kind == "COUNT_ADJUSTMENT_OUT" and bal(lt, a) == (D(8), D(0))
    emitted("warehouse.cycle_count.approved", id=str(c.pk))
    emitted("warehouse.stock_transaction.count_adjusted", id=str(res.transaction_id))
    refused(
        lambda: postings.approve_count(p.whm2.caller, c.pk, expected_version=c2.row_version),
        R6.COUNT_NOT_SUBMITTED,
    )


def test_count_approver_counter_maker_and_stale_count(p: People, gates_open: None) -> None:
    lt, a, _e = released_lot(p, "10")
    c = postings.start_count(p.whm.caller, kind="AD_HOC")
    postings.record_count_line(
        p.whm2.caller, c.pk, material_id=lt.material_id, location_id=a.pk, counted_qty="11", uom=lt.uom_id,
        lot_id=lt.pk,
    )  # fmt: skip
    c.refresh_from_db()
    c = postings.submit_count(p.whm.caller, c.pk, expected_version=c.row_version)
    refused(
        lambda: postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version),
        R6.APPROVER_IS_MAKER,
    )
    refused(
        lambda: postings.approve_count(p.whm2.caller, c.pk, expected_version=c.row_version),
        R6.COUNT_APPROVER_IS_COUNTER,
    )
    b = w.bin_()
    postings.move_stock(
        p.who.caller, lot_id=lt.pk, qty_="1", uom=lt.uom_id, from_location_id=a.pk, to_location_id=b.pk,
        reason="جابه‌جایی ساختگی",
    )  # fmt: skip
    third = w.holder_whm()
    refused(
        lambda: postings.approve_count(third.caller, c.pk, expected_version=c.row_version), R6.COUNT_STALE
    )
    postings.reject_count(third.caller, c.pk, expected_version=c.row_version, reason="شمارش دوباره ساختگی")
    emitted("warehouse.cycle_count.rejected", id=str(c.pk))
    c3 = postings.start_count(p.who.caller, kind="CYCLE")
    refused(
        lambda: postings.submit_count(p.who.caller, c3.pk, expected_version=c3.row_version), R6.COUNT_EMPTY
    )
    postings.cancel_count(p.who.caller, c3.pk, expected_version=c3.row_version, reason="لغو ساختگی")
    emitted("warehouse.cycle_count.cancelled", id=str(c3.pk))


def test_opening_balance_from_an_approved_opening_count_once(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    a = w.bin_()
    c = postings.start_count(p.who.caller, kind="OPENING")
    lt = postings.register_count_lot(
        p.who.caller, c.pk, material_id=mat.pk, lot_no="SYN-OP-1", lot_kind="LOT"
    )
    emitted("warehouse.cycle_count.lot_registered", id=str(c.pk))
    assert lt.quality_status == "QUARANTINE"
    postings.record_count_line(
        p.who2.caller, c.pk, material_id=mat.pk, location_id=a.pk, counted_qty="7", uom=mat.base_uom_id,
        lot_id=lt.pk,
    )  # fmt: skip
    c.refresh_from_db()
    c = postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)
    c, res = postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version)
    assert res is None and bal(lt, a) == (D(0), D(0))  # an OPENING count posts nothing at approval
    refused(
        lambda: postings.post_opening_balance(
            p.whm.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=c.pk
        ),
        R6.APPROVER_IS_MAKER,
    )
    k = uuid.uuid4()
    op = postings.post_opening_balance(
        p.whm2.caller,
        method="PHYSICAL_COUNT",
        reason="افتتاحیه ساختگی",
        cycle_count_id=c.pk,
        idempotency_key=k,
    )
    assert bal(lt, a) == (D(7), D(0))
    emitted("warehouse.stock_transaction.opening_posted", id=str(op.transaction_id))
    assert postings.post_opening_balance(
        p.whm2.caller,
        method="PHYSICAL_COUNT",
        reason="افتتاحیه ساختگی",
        cycle_count_id=c.pk,
        idempotency_key=k,
    ).replayed
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=c.pk
        ),
        R6.OPENING_BALANCE_EXISTS,
    )
    exc = refused(
        lambda: postings.post_opening_balance(p.whm2.caller, method="SNAPSHOT_UNLOTTED", reason="ساختگی"),
        R6.OPENING_RULE_NOT_APPROVED,
        code="RULE_NOT_APPROVED",
    )
    assert exc.decision_id == "DEC-095"


# ---------------------------------------------------------------------------------------------- separation
def test_separation_reserve_issue_return_without_double_reservation(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    ser = w.released_demand(p.po, [(mat, "1.5")], quantity=2)  # needs 3
    sep = separations.create_separation(p.po.caller, serial_id=ser.pk)
    emitted("warehouse.separation.created", id=str(sep.pk), line_count=1)
    (line,) = SeparationLine.objects.filter(separation=sep)
    assert line.required_qty == D(3) and line.conversion_check == "NOT_NEEDED"
    refused(lambda: separations.create_separation(p.po.caller, serial_id=ser.pk), R6.SEPARATION_ALREADY_OPEN)
    a = w.bin_()
    lt1, _l, _e = released_lot(p, "2", loc=a, mat=mat)
    lt2, _l, _e = released_lot(p, "5", loc=a, mat=mat)
    separations.reserve_separation(p.who.caller, sep.pk)
    emitted("warehouse.separation.reserved", id=str(sep.pk), reservation_count=2, shortage_line_count=0)
    emitted("warehouse.reservation.created", separation_id=str(sep.pk))
    assert bal(lt1, a) == (D(2), D(2)) and bal(lt2, a) == (D(5), D(1))
    before = counts()
    separations.reserve_separation(p.who.caller, sep.pk)  # converging: nothing more is reserved
    assert bal(lt2, a) == (D(5), D(1)) and counts()[2] == before[2]
    line.refresh_from_db()
    assert line.state == "RESERVED"
    refused(
        lambda: separations.reserve_separation(
            p.who.caller, sep.pk,
            picks=[{"separation_line_id": line.pk, "lot_id": lt2.pk, "location_id": a.pk, "qty": "1"}],
        ),
        R6.RESERVATION_EXCEEDS_REQUIREMENT,
    )  # fmt: skip
    r1 = MaterialReservation.objects.get(separation=sep, lot=lt1)
    r2 = MaterialReservation.objects.get(separation=sep, lot=lt2)
    refused(
        lambda: separations.issue_separation(
            p.who.caller, sep.pk, items=[{"reservation_id": r2.pk, "qty": "2"}]
        ),
        R6.ISSUE_EXCEEDS_RESERVATION,
    )
    k = uuid.uuid4()
    items = [{"reservation_id": r1.pk, "qty": "2"}]
    res = separations.issue_separation(p.who.caller, sep.pk, items=items, idempotency_key=k)
    emitted("warehouse.stock_transaction.issued", id=str(res.transaction_id))
    assert separations.issue_separation(p.who.caller, sep.pk, items=items, idempotency_key=k).replayed
    assert bal(lt1, a) == (D(0), D(0))
    separations.issue_separation(p.who.caller, sep.pk, items=[{"reservation_id": r2.pk, "qty": "1"}])
    sep.refresh_from_db()
    assert sep.status == "CLOSED"
    emitted("warehouse.separation.closed", id=str(sep.pk))
    summary = separations.separation_summary(sep.pk)
    assert summary["lines"][0]["issued"] == "3" and summary["issued_total"] == "3"
    ret = postings.post_return(
        p.who.caller, lot_id=lt1.pk, serial_id=ser.pk, qty_="0.5", uom=lt1.uom_id, to_location_id=a.pk,
        as_remnant=True, reason="باقیمانده ساختگی", remnant_usable_qty="0.4",
    )  # fmt: skip
    remnant = ret.lots[0]
    assert (
        remnant.lot_kind == "REMNANT"
        and remnant.parent_lot_id == lt1.pk
        and bal(remnant, a) == (D("0.5"), D(0))
    )
    emitted("warehouse.stock_transaction.returned", id=str(ret.transaction_id))
    refused(
        lambda: postings.post_return(
            p.who.caller, lot_id=lt1.pk, serial_id=ser.pk, qty_="1.6", uom=lt1.uom_id, to_location_id=a.pk,
            as_remnant=False, reason="برگشت ساختگی",
        ),
        R6.RETURN_EXCEEDS_ISSUE,
    )  # fmt: skip


def test_reservation_refuses_held_ineligible_lots_and_holds_suspend_reservations(
    p: People, gates_open: None
) -> None:
    mat, _u = w.stock_material()
    a = w.bin_()
    lt, _l, _e = released_lot(p, "5", loc=a, mat=mat)
    sep, line = f6.demand(mat, "4")
    pick = [{"separation_line_id": line.pk, "lot_id": lt.pk, "location_id": a.pk, "qty": "4"}]
    q_lot = receive(p, mat, "4", a)[1].lots[0]
    refused(
        lambda: separations.reserve_separation(p.who.caller, sep.pk, picks=[{**pick[0], "lot_id": q_lot.pk}]),
        R6.LOT_IN_QUARANTINE,
    )
    refused(
        lambda: separations.reserve_separation(p.who.caller, sep.pk, picks=[{**pick[0], "qty": "4.5"}]),
        R6.RESERVATION_EXCEEDS_REQUIREMENT,
    )
    separations.reserve_separation(p.who.caller, sep.pk, picks=pick)
    r = MaterialReservation.objects.get(separation=sep)
    h = holds.apply_quality_hold(p.who.caller, lot_id=lt.pk, reason="توقف ساختگی")
    r.refresh_from_db()
    assert r.suspended_at is not None
    emitted("warehouse.reservation.suspended", id=str(r.pk))
    refused(
        lambda: separations.issue_separation(
            p.who.caller, sep.pk, items=[{"reservation_id": r.pk, "qty": "1"}]
        ),
        R6.RESERVATION_SUSPENDED,
    )
    refused(
        lambda: separations.release_reservation(
            p.who.caller, r.pk, reason="ساختگی", expected_version=r.row_version
        ),
        R6.RESERVATION_SUSPENDED,
    )
    holds.release_quality_hold(
        p.qa.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
    )
    r.refresh_from_db()
    assert r.suspended_at is None
    emitted("warehouse.reservation.resumed", id=str(r.pk))
    separations.release_reservation(
        p.who.caller, r.pk, reason="آزادسازی ساختگی", expected_version=r.row_version
    )
    emitted("warehouse.reservation.released", id=str(r.pk))
    assert bal(lt, a) == (D(5), D(0))
    sep.refresh_from_db()
    separations.cancel_separation(p.who.caller, sep.pk, reason="لغو ساختگی", expected_version=sep.row_version)
    emitted("warehouse.separation.cancelled", id=str(sep.pk))


def test_partially_issued_reservation_closes_on_cancel(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    a = w.bin_()
    lt, _l, _e = released_lot(p, "5", loc=a, mat=mat)
    sep, line = f6.demand(mat, "4")
    separations.reserve_separation(
        p.who.caller,
        sep.pk,
        picks=[{"separation_line_id": line.pk, "lot_id": lt.pk, "location_id": a.pk, "qty": "4"}],
    )
    r = MaterialReservation.objects.get(separation=sep)
    separations.issue_separation(p.who.caller, sep.pk, items=[{"reservation_id": r.pk, "qty": "1"}])
    sep.refresh_from_db()
    separations.cancel_separation(p.who.caller, sep.pk, reason="لغو ساختگی", expected_version=sep.row_version)
    emitted("warehouse.reservation.closed", id=str(r.pk))
    assert bal(lt, a) == (D(4), D(0))


# ---------------------------------------------------------------------------------------------- GAP
def test_gap_closes_only_by_receipts_and_is_never_reopened(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    sep, line = f6.demand(mat, "6")
    separations.reserve_separation(p.who.caller, sep.pk)
    line.refresh_from_db()
    assert line.state == "SHORTAGE"
    refused(
        lambda: gaps.raise_gap(
            p.who.caller, serial_id=sep.serial_id, material_id=mat.pk, qty_="7", uom=mat.base_uom_id,
            separation_line_id=line.pk,
        ),
        R6.GAP_EXCEEDS_SHORTAGE,
    )  # fmt: skip
    g = gaps.raise_gap(
        p.who.caller, serial_id=sep.serial_id, material_id=mat.pk, qty_="6", uom=mat.base_uom_id,
        separation_line_id=line.pk,
    )  # fmt: skip
    emitted("warehouse.gap_case.raised", id=str(g.pk), state="OPEN")
    g = gaps.refer_gap(p.who.caller, g.pk, expected_version=g.row_version)
    emitted("warehouse.gap_case.referred", id=str(g.pk))
    refused(
        lambda: gaps.close_gap(p.who.caller, g.pk, expected_version=g.row_version), R6.GAP_UNCONFIRMED_RECEIPT
    )
    a = w.bin_()
    _rc, res = receive(p, mat, "4", a)
    e1 = res.entries[0]
    gaps.allocate_receipt(p.who.caller, g.pk, receipt_entry_id=e1.pk, qty_="4")
    emitted("warehouse.gap_case.receipt_allocated", id=str(g.pk))
    refused(lambda: postings.reverse_entry(p.who.caller, e1.pk, reason="ساختگی"), R6.RECEIPT_ALLOCATED_TO_GAP)
    _rc, res2 = receive(p, mat, "5", a)
    refused(lambda: gaps.allocate_receipt(p.who.caller, g.pk, receipt_entry_id=res2.entries[0].pk, qty_="3"),
            R6.GAP_ALLOCATION_EXCEEDS)  # fmt: skip
    gaps.allocate_receipt(p.who.caller, g.pk, receipt_entry_id=res2.entries[0].pk, qty_="2")
    g.refresh_from_db()
    assert g.qty_open == 0
    g = gaps.close_gap(p.who.caller, g.pk, expected_version=g.row_version, note="بسته شد ساختگی")
    emitted("warehouse.gap_case.closed", id=str(g.pk), state="CLOSED")
    refused(lambda: gaps.refer_gap(p.who.caller, g.pk, expected_version=g.row_version), R6.GAP_ALREADY_CLOSED)
    refused(
        lambda: gaps.cancel_gap(p.who.caller, g.pk, expected_version=g.row_version, reason="ساختگی"),
        R6.GAP_ALREADY_CLOSED,
    )
    g2 = gaps.raise_gap(
        p.who.caller, serial_id=sep.serial_id, material_id=mat.pk, qty_="1", uom=mat.base_uom_id
    )
    gaps.cancel_gap(p.who.caller, g2.pk, expected_version=g2.row_version, reason="لغو ساختگی")
    emitted("warehouse.gap_case.cancelled", id=str(g2.pk))
    assert GapCase.objects.get(pk=g2.pk).state == "CANCELLED"


# ---------------------------------------------------------------------------------------------- import
def _profile(p: People) -> Any:
    prof = imp.create_import_profile(
        p.dio.caller, code="syn_rahkaran_stock", name_fa="پروفایل ساختگی", target="RAHKARAN_STOCK_SNAPSHOT"
    )
    emitted("integration.import_profile.created", id=str(prof.pk))
    rev = imp.propose_profile_revision(
        p.dio.caller,
        prof.pk,
        sheet_name=w.SHEET,
        header_row=2,
        header_mappings=w.mapping(),
        unit_declarations=[{"source_label": w.UNIT_LABEL, "uom": UNIT_CODE[0]}],
        change_reason="نگاشت ساختگی",
    )
    emitted("integration.import_profile_revision.proposed", id=str(rev.pk))
    return prof, rev


UNIT_CODE: list[str] = []


def _approve(p: People, rev: ImportProfileRevision) -> None:
    refused(
        lambda: imp.decide_profile_revision(
            p.dio.caller, rev.pk, approve=True, expected_version=rev.row_version
        ),
        code="ACCESS_DENIED",
    )
    imp.decide_profile_revision(p.whm.caller, rev.pk, approve=True, expected_version=rev.row_version)
    emitted("integration.import_profile_revision.approved", id=str(rev.pk))
    emitted("integration.import_profile.activated", id=str(rev.profile_id))


@pytest.fixture
def stock_world(p: People) -> dict[str, Any]:
    known, unit = w.stock_material()
    UNIT_CODE[:] = [unit.code]
    known2 = MaterialItem.objects.create(
        code="0012", canonical_name_fa="ماده ساختگی صفردار", base_uom=unit, material_kind="LEATHER",
        status="IMPORTED_UNVERIFIED",
    )  # fmt: skip
    return {"known": known, "known2": known2, "unit": unit}


def _rows(known: MaterialItem, known2: MaterialItem) -> list[list[Any]]:
    return [
        [known.code, "نام ساختگی یک", w.UNIT_LABEL, "SYN-ST", 5, 3, 2, ("=", 6), 1234],
        ["0012", "نام ساختگی دو", w.UNIT_LABEL, "SYN-ST", 0, 4, 1, 3, 99],
        ["SYN-NOT-IN-MASTER", "نام ساختگی سه", w.UNIT_LABEL, "SYN-ST", 1, 0, 0, 2, 7],
    ]


def test_synthetic_golden_import_keeps_raw_cells_and_formulas_and_never_the_price(
    p: People, stock_world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """GOLDEN (synthetic workbook created by this test; «داده ساختگی»): the exact cells, staging rows and
    snapshot lines an import produces."""
    known, known2 = stock_world["known"], stock_world["known2"]
    prof, rev = _profile(p)
    refused(
        lambda: imp.import_stock_workbook(
            p.dio.caller,
            prof.pk,
            content=w.synthetic_stock_workbook([]),
            original_name="syn.xlsx",
            source_as_of=T0,
        ),
        R6.PROFILE_NOT_APPROVED,
    )
    _approve(p, rev)
    content = w.synthetic_stock_workbook(_rows(known, known2))
    res = imp.import_stock_workbook(
        p.dio.caller, prof.pk, content=content, original_name="syn-stock.xlsx", source_as_of=T0
    )
    assert res.created and res.batch.status == "VALIDATED" and res.snapshot_id is not None
    emitted("platform.integration.source_cells_stored", batch_id=str(res.batch.pk))
    cells = {c.cell_ref: c for c in SourceCell.objects.filter(batch=res.batch)}
    # WH-05: the formula text and its cached value side by side, raw value untouched; leading zeros kept
    h3 = cells["H3"]
    assert (h3.cell_type, h3.formula_text, h3.cached_value, h3.raw_value) == (
        "FORMULA",
        "=E3+F3-G3",
        "6",
        None,
    )
    assert h3.normalized_value == "6"
    assert (cells["A4"].raw_value, cells["A4"].cell_type) == ("0012", "STRING")
    assert cells["E3"].raw_value == "5" and cells["E3"].cell_type == "NUMBER"
    assert not any(ref.startswith("I") for ref in cells)  # price column: never stored
    assert len(cells) == 1 + 8 + 3 * 8  # title + mapped headers + 3 rows x 8 mapped columns
    staged = list(StagingRow.objects.filter(batch=res.batch).order_by("row_number"))
    assert [r.row_number for r in staged] == [3, 4, 5]
    assert all("IGNORED_SENSITIVE" not in r.payload and "1234" not in str(r.payload) for r in staged)
    assert staged[0].payload["closing_qty"] == {"v": "6", "ref": "H3", "t": "FORMULA"}
    snap = SourceSnapshot.objects.get(pk=_sid(res))
    assert (snap.status, snap.line_count, snap.unmatched_line_count, snap.balance_mismatch_count) == (
        "STAGED", 3, 1, 1,
    )  # fmt: skip
    lines = {ln.item_code_text: ln for ln in SourceSnapshotLine.objects.filter(snapshot=snap)}
    assert lines[known.code].match_status == "MATCHED" and lines[known.code].balance_check == "OK"
    assert lines["0012"].material_id == known2.pk and lines["0012"].closing_qty == D(3)
    assert lines["SYN-NOT-IN-MASTER"].match_status == "UNMATCHED"
    assert lines["SYN-NOT-IN-MASTER"].balance_check == "MISMATCH"
    assert snap.control_totals == [
        {"uom_label": w.UNIT_LABEL, "uom": stock_world["unit"].code, "row_count": 3, "opening_total": "6",
         "inbound_total": "7", "outbound_total": "3", "closing_total": "11"},
    ]  # fmt: skip
    emitted("warehouse.source_snapshot.staged", id=str(snap.pk))
    # WH-01: the same file is the same batch and the same snapshot
    before = (ImportBatch.objects.count(), SourceSnapshot.objects.count(), SourceCell.objects.count())
    again = imp.import_stock_workbook(
        p.dio.caller, prof.pk, content=content, original_name="copy.xlsx", source_as_of=T0
    )
    assert not again.created and again.batch.pk == res.batch.pk and again.snapshot_id == snap.pk
    assert (ImportBatch.objects.count(), SourceSnapshot.objects.count(), SourceCell.objects.count()) == before
    # raw cells only with integration.raw_cell.read
    assert any(c["formula_text"] == "=E3+F3-G3" for c in imp.raw_cells(p.dio.caller, res.batch.pk))
    refused(lambda: imp.raw_cells(p.who.caller, res.batch.pk), code="ACCESS_DENIED")
    # nothing about a price in audit / outbox
    assert not AuditEvent.objects.filter(after__icontains="1234").exists()


def test_profile_revisions_reject_and_retire_with_four_eyes(p: People, stock_world: dict[str, Any]) -> None:
    prof, rev1 = _profile(p)
    _approve(p, rev1)

    def propose() -> ImportProfileRevision:
        return imp.propose_profile_revision(
            p.dio.caller, prof.pk, sheet_name=w.SHEET, header_row=2, header_mappings=w.mapping(),
            unit_declarations=[], change_reason="نسخه بعدی ساختگی",
        )  # fmt: skip

    rev2 = propose()
    refused(propose, R6.STATE_NOT_ALLOWED)  # one PROPOSED revision at a time
    refused(
        lambda: imp.decide_profile_revision(
            p.whm.caller, rev2.pk, approve=False, expected_version=rev2.row_version
        ),
        R6.REQUIRED,
    )
    imp.decide_profile_revision(
        p.whm.caller, rev2.pk, approve=False, expected_version=rev2.row_version, reason="نادرست ساختگی"
    )
    emitted("integration.import_profile_revision.rejected", id=str(rev2.pk))
    rev3 = propose()
    imp.decide_profile_revision(p.whm2.caller, rev3.pk, approve=True, expected_version=rev3.row_version)
    emitted("integration.import_profile_revision.retired", id=str(rev1.pk))
    assert ImportProfileRevision.objects.get(pk=rev1.pk).status == "RETIRED"
    prof.refresh_from_db()
    assert prof.current_revision_id == rev3.pk


def test_import_refuses_unmapped_headers_missing_sheet_and_unreadable_files_writing_nothing(
    p: People, stock_world: dict[str, Any]
) -> None:
    prof, rev = _profile(p)
    _approve(p, rev)
    before = ImportBatch.objects.count()
    bad = w.synthetic_stock_workbook([], headers=(*w.HEADERS[:-1], "ستون ناشناخته"))
    refused(
        lambda: imp.import_stock_workbook(
            p.dio.caller, prof.pk, content=bad, original_name="b.xlsx", source_as_of=T0
        ),
        R6.HEADER_NOT_MAPPED,
    )
    refused(
        lambda: imp.import_stock_workbook(
            p.dio.caller, prof.pk, content=b"not a workbook", original_name="b.xlsx", source_as_of=T0
        ),
        R6.WORKBOOK_UNREADABLE,
    )
    import io

    import openpyxl

    book = openpyxl.Workbook()
    assert book.active is not None
    book.active.title = "Other"
    buf = io.BytesIO()
    book.save(buf)
    refused(
        lambda: imp.import_stock_workbook(
            p.dio.caller, prof.pk, content=buf.getvalue(), original_name="b.xlsx", source_as_of=T0
        ),
        R6.SHEET_NOT_FOUND,
    )
    assert ImportBatch.objects.count() == before
    price_not_sensitive = {"source_header": "قیمت واحد ساختگی", "target_field": "IGNORED"}
    refused(
        lambda: imp.propose_profile_revision(
            p.dio.caller, prof.pk, sheet_name=w.SHEET, header_row=2,
            header_mappings=[*w.mapping()[:-1], price_not_sensitive],
            unit_declarations=[], change_reason="ساختگی",
        ),
        R6.MAPPING_INVALID,
    )  # fmt: skip


def _imported(
    p: People, prof: Any, known: MaterialItem, known2: MaterialItem, as_of: dt.datetime
) -> SourceSnapshot:
    rows = _rows(known, known2)[:2]
    rows[0][4] = as_of.day  # a different file per instant
    rows[0][7] = ("=", as_of.day + 1)
    res = imp.import_stock_workbook(
        p.dio.caller,
        prof.pk,
        content=w.synthetic_stock_workbook(rows),
        original_name="s.xlsx",
        source_as_of=as_of,
    )
    return SourceSnapshot.objects.get(pk=_sid(res))


def test_snapshot_accounting_is_gated_dated_four_eyes_and_never_older(
    p: People, stock_world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    known, known2 = stock_world["known"], stock_world["known2"]
    prof, rev = _profile(p)
    _approve(p, rev)
    s1 = _imported(p, prof, known, known2, T0)
    refused(lambda: snapshots.account_snapshot(p.whm.caller, s1.pk, expected_version=s1.row_version),
            R6.SNAPSHOT_RULE_NOT_APPROVED, code="RULE_NOT_APPROVED")  # fmt: skip
    status = snapshots.snapshot_status(p.who.caller)
    assert status["freshness"] == "UNKNOWN" and status["snapshot_id"] is None
    w.open_rules(monkeypatch, "DEC-016")
    s1 = snapshots.account_snapshot(p.whm.caller, s1.pk, expected_version=s1.row_version)
    emitted("warehouse.source_snapshot.accounted", id=str(s1.pk))
    status = snapshots.snapshot_status(p.who.caller)
    # WH-01 stale banner: the allowed age is not configured (DEC-016) -> UNKNOWN, never a default number
    assert status == {
        "snapshot_id": str(s1.pk), "as_of": T0.isoformat(), "freshness": "UNKNOWN",
        "threshold_configured": False, "blocked_by_decisions": ["DEC-016"],
    }  # fmt: skip
    older = _imported(p, prof, known, known2, T0 - dt.timedelta(days=1))
    refused(
        lambda: snapshots.account_snapshot(p.whm.caller, older.pk, expected_version=older.row_version),
        R6.SNAPSHOT_OLDER_THAN_CURRENT,
    )
    snapshots.reject_snapshot(
        p.whm.caller, older.pk, expected_version=older.row_version, reason="قدیمی ساختگی"
    )
    emitted("warehouse.source_snapshot.rejected", id=str(older.pk))
    newer = _imported(p, prof, known, known2, T0 + dt.timedelta(days=1))
    snapshots.account_snapshot(p.whm2.caller, newer.pk, expected_version=newer.row_version)
    s1.refresh_from_db()
    assert s1.status == "SUPERSEDED" and s1.superseded_by_id == newer.pk
    emitted("warehouse.source_snapshot.superseded", id=str(s1.pk))
    undated_res = imp.import_stock_workbook(
        p.dio.caller, prof.pk, content=w.synthetic_stock_workbook(_rows(known, known2)[1:2]),
        original_name="u.xlsx", source_as_of=None,
    )  # fmt: skip
    undated = SourceSnapshot.objects.get(pk=_sid(undated_res))
    refused(
        lambda: snapshots.account_snapshot(p.whm.caller, undated.pk, expected_version=undated.row_version),
        R6.SNAPSHOT_AS_OF_MISSING,
    )


def test_uploader_never_accounts_his_snapshot(
    p: People, stock_world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The DB CHECK (accounted_not_uploader) and the engine agree: a person holding both permissions is
    refused APPROVER_IS_MAKER."""
    from platform_core.devtools.engine_fixtures import give_role

    w.open_rules(monkeypatch, "DEC-016")
    give_role(p.dio.user, "warehouse_manager")
    prof, rev = _profile(p)
    imp.decide_profile_revision(p.whm.caller, rev.pk, approve=True, expected_version=rev.row_version)
    s = _imported(p, prof, stock_world["known"], stock_world["known2"], T0)
    refused(
        lambda: snapshots.account_snapshot(p.dio.caller, s.pk, expected_version=s.row_version),
        R6.APPROVER_IS_MAKER,
    )


def test_reconciliation_lists_differences_only_and_never_adjusts(
    p: People, stock_world: dict[str, Any], gates_open: None
) -> None:
    known, known2 = stock_world["known"], stock_world["known2"]
    prof, rev = _profile(p)
    _approve(p, rev)
    a = w.bin_()
    released_lot(p, "6", loc=a, mat=known)  # equal to the export's closing 6 -> no finding
    released_lot(p, "1", loc=a, mat=known2)  # export says 3 -> finding
    rows = _rows(known, known2)
    rows[2][5] = 1  # balanced unmatched row: 1 + 1 - 0 = 2
    res = imp.import_stock_workbook(
        p.dio.caller, prof.pk, content=w.synthetic_stock_workbook(rows),
        original_name="r.xlsx", source_as_of=T0,
    )  # fmt: skip
    s = SourceSnapshot.objects.get(pk=_sid(res))
    s = snapshots.account_snapshot(p.whm.caller, s.pk, expected_version=s.row_version)
    ledger_before = StockLedgerEntry.objects.count()
    r = recon.create_reconciliation(p.who.caller, s.pk)
    emitted("integration.reconciliation.created", id=str(r.pk), finding_count=2)
    f = {
        x.entity_reference.split(" / ")[0]: x for x in ReconciliationFinding.objects.filter(reconciliation=r)
    }
    assert set(f) == {"0012", "SYN-NOT-IN-MASTER"}
    assert (f["0012"].erp_value, f["0012"].operational_value, f["0012"].difference) == (D(3), D(1), D(2))
    assert f["SYN-NOT-IN-MASTER"].material_id is None and f["SYN-NOT-IN-MASTER"].difference is None
    assert StockLedgerEntry.objects.count() == ledger_before  # nothing adjusted
    refused(
        lambda: recon.sign_off(p.whm.caller, r.pk, expected_version=r.row_version), R6.FINDINGS_STILL_OPEN
    )
    for x in f.values():

        def adjust(x: ReconciliationFinding = x) -> Any:
            return recon.decide_finding(
                p.who.caller, x.pk, resolution_type="ERP_ADJUSTMENT_REQUESTED", note="ساختگی",
                expected_version=x.row_version,
            )  # fmt: skip

        refused(adjust, R6.INVALID)
        recon.decide_finding(
            p.who.caller,
            x.pk,
            resolution_type="COUNT_REQUESTED",
            note="شمارش ساختگی",
            expected_version=x.row_version,
        )
    emitted("integration.reconciliation_finding.decided", reconciliation_id=str(r.pk))
    r.refresh_from_db()
    creator = r.created_by_id
    assert creator == p.who.user.pk
    give_whm = w.holder_whm()
    recon.sign_off(give_whm.caller, r.pk, expected_version=r.row_version)
    emitted("integration.reconciliation.signed_off", id=str(r.pk), status="SIGNED_OFF")
    r2 = recon.create_reconciliation(p.whm.caller, s.pk)
    refused(
        lambda: recon.sign_off(p.whm.caller, r2.pk, expected_version=r2.row_version), R6.SIGNER_IS_CREATOR
    )
    recon.cancel_reconciliation(p.whm.caller, r2.pk, expected_version=r2.row_version, reason="لغو ساختگی")
    emitted("integration.reconciliation.cancelled", id=str(r2.pk))
    assert ErpReconciliation.objects.get(pk=r2.pk).status == "CANCELLED"


def test_stock_availability_shows_free_of_released_lots_beside_the_snapshot_banner(
    p: People, gates_open: None
) -> None:
    mat, _u = w.stock_material()
    a = w.bin_()
    lt, _l, _e = released_lot(p, "5", loc=a, mat=mat)
    receive(p, mat, "2", a)  # quarantine: on hand but never free
    _sep, line = f6.demand(mat, "3")
    f6.reserve(line, lt, a, "3")
    view = snapshots.stock_availability(p.who.caller, mat.pk)
    free = {(b["quality_status"], b["on_hand_qty"]): b["free_qty"] for b in view["balances"]}
    assert free == {("RELEASED", "5"): "2", ("QUARANTINE", "2"): "0"}
    assert view["snapshot"]["freshness"] == "UNKNOWN"


# ---------------------------------------------------------------------------------------------- requirement
def test_requirement_run_stores_the_net_rows_when_its_gates_open(p: People, gates_open: None) -> None:
    mat, unit = w.stock_material()
    rows = [NetInput(mat.pk, unit.code, None, D(10), D(2), D(3), D(1), D(4))]
    run = requirements.start_requirement_run(p.supo.caller, rows=rows, demand_as_of=T0)
    (row,) = RequirementRow.objects.filter(run=run)
    assert row.net_qty == D(3) and row.forecast_consumed_qty == D(2)
    emitted("supply.requirement_run.computed", id=str(run.pk), row_count=1)
    refused(
        lambda: requirements.start_requirement_run(p.who.caller, rows=rows, demand_as_of=T0),
        code="ACCESS_DENIED",
    )


# ---------------------------------------------------------------------------------------------- catalogue
def test_every_catalogued_phase06_event_is_asserted_in_this_file() -> None:
    src = Path(__file__).read_text(encoding="utf-8")
    phase06 = [
        s.event_type
        for s in map(CATALOGUE.get, CATALOGUE.event_types)
        if s is not None
        and (
            s.producer in {"platform_core.warehouse"}
            or s.event_type.startswith(("integration.import_profile", "integration.reconciliation"))
            or s.event_type in {"platform.integration.source_cells_stored", "supply.requirement_run.computed"}
        )
    ]
    assert len(phase06) >= 50
    missing = [e for e in phase06 if f'emitted("{e}"' not in src]
    assert missing == [], missing


def test_no_phase06_event_payload_carries_a_quantity_code_name_or_price() -> None:
    for s in map(CATALOGUE.get, CATALOGUE.event_types):
        assert s is not None
        if s.producer == "platform_core.warehouse" or s.event_type.startswith("integration."):
            fields = set(s.versions[max(s.versions)])
            assert not fields & {"qty", "quantity", "lot_no", "item_code", "name_fa", "grade_text", "price"}
