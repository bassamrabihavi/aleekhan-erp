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
import functools
import uuid
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.phase01_factories import user as p6user
from platform_core.engine import rules
from platform_core.engine.context import db_now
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
from platform_core.warehouse import gaps, gates, holds, postings, separations, snapshots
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
from platform_core.warehouse.pure import NetInput, freshness
from platform_core.warehouse.refusals import GATE_REASON, R6, REASON_CODE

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
    lf.cleared(lt)  # DEC-151
    holds.release_quality_hold(
        p.qm.caller, h.pk, disposition="RELEASE", note="آزادسازی ساختگی", expected_version=h.row_version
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
def test_every_gated_operation_answers_rule_not_approved_and_writes_nothing(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One switch (engine/rules registry): with every gate closed, 409 RULE_NOT_APPROVED naming the decision.
    06.4: the production registry opens DEC-015 (PROVISIONAL, DEC-068 default), so the test closes it."""
    w.open_rules(monkeypatch)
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
                p.qm.caller, x, disposition="RELEASE", note="ساختگی", expected_version=1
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
    h = holds.apply_quality_hold(p.both.caller, lot_id=lt.pk, reason="توقف ساختگی")
    emitted("qa.material_hold.applied", id=str(h.pk))
    refused(
        lambda: holds.release_quality_hold(
            p.both.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
        ),
        R6.APPROVER_IS_MAKER,
    )
    holds.release_quality_hold(
        p.qm.caller, h.pk, disposition="REJECT_LOT", note="رد ساختگی", expected_version=h.row_version
    )
    lt.refresh_from_db()
    assert lt.quality_status == "REJECTED"
    emitted("qa.material_hold.lot_rejected", id=str(h.pk))
    refused(lambda: holds.apply_quality_hold(p.qa.caller, lot_id=lt.pk, reason="ساختگی"), R6.LOT_REJECTED)


def test_lot_grade_is_set_by_another_person_than_the_lot_creator(p: People, gates_open: None) -> None:
    lt, _loc, _e = released_lot(p)
    lt2 = holds.set_lot_grade(p.qm.caller, lt.pk, grade_text="SYN-G1", expected_version=lt.row_version)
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


def test_opening_balance_from_an_approved_opening_count_once(
    p: People, gates_open: None, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    before = counts()
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="افتتاحیه دیگر ساختگی", cycle_count_id=c.pk,
            idempotency_key=k,
        ),
        R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
    )  # fmt: skip
    assert counts() == before
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=c.pk
        ),
        R6.OPENING_BALANCE_EXISTS,
    )
    # DEC-095 (c) APPROVED: SNAPSHOT_UNLOTTED is built and names its snapshot and location
    refused(
        lambda: postings.post_opening_balance(p.whm2.caller, method="SNAPSHOT_UNLOTTED", reason="ساختگی"),
        R6.REQUIRED,
    )
    w.open_rules(monkeypatch, *(d for d in w.ALL_GATES if d != "DEC-095"))
    for method in ("PHYSICAL_COUNT", "SNAPSHOT_UNLOTTED"):
        exc = refused(
            lambda m=method: postings.post_opening_balance(p.whm2.caller, method=m, reason="ساختگی"),  # type: ignore[misc]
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
    assert remnant.quality_status == "RELEASED"  # as its parent
    holds.apply_quality_hold(p.qa.caller, lot_id=lt1.pk, reason="توقف ساختگی")
    held = postings.post_return(
        p.who.caller, lot_id=lt1.pk, serial_id=ser.pk, qty_="0.25", uom=lt1.uom_id, to_location_id=a.pk,
        as_remnant=True, reason="باقیمانده ساختگی", remnant_usable_qty="0.2",
    ).lots[0]  # fmt: skip
    h = QualityHold.objects.get(lot=held)
    refused(  # DEC-151: a remnant of a held lot is no way round the inspection
        lambda: holds.release_quality_hold(
            p.qm.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
        ),
        R6.LOT_INSPECTION_REQUIRED,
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
    lf.cleared(lt)  # DEC-151: the lot came through the quarantine
    holds.release_quality_hold(
        p.qm.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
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
    # a role without warehouse.receipt.post never allocates (06.8 GAP allocation: allocating is receiving)
    refused(lambda: gaps.allocate_receipt(p.qa.caller, g.pk, receipt_entry_id=res2.entries[0].pk, qty_="2"),
            code="ACCESS_DENIED")  # fmt: skip
    gaps.allocate_receipt(p.who.caller, g.pk, receipt_entry_id=res2.entries[0].pk, qty_="2")
    g.refresh_from_db()
    # DEC-098 (a): qty_open 0 -> CLOSED automatically by the allocation, the event names the receipt
    assert g.qty_open == 0 and g.state == "CLOSED" and g.closed_by_id == p.who.user.pk
    rid2 = str(res2.entries[0].receipt_id)
    emitted("warehouse.gap_case.closed", id=str(g.pk), state="CLOSED", receipt_id=rid2)
    # the manual close is redundant now: a closed GAP answers GAP_ALREADY_CLOSED
    refused(lambda: gaps.close_gap(p.who.caller, g.pk, expected_version=g.row_version), R6.GAP_ALREADY_CLOSED)
    refused(lambda: gaps.refer_gap(p.who.caller, g.pk, expected_version=g.row_version), R6.GAP_ALREADY_CLOSED)
    refused(
        lambda: gaps.cancel_gap(p.whm.caller, g.pk, expected_version=g.row_version, reason="ساختگی"),
        R6.GAP_ALREADY_CLOSED,
    )
    g2 = gaps.raise_gap(
        p.who.caller, serial_id=sep.serial_id, material_id=mat.pk, qty_="1", uom=mat.base_uom_id
    )
    # DEC-098 (a) / matrix v6.2: only the warehouse manager cancels (warehouse.gap.cancel), with a reason
    refused(
        lambda: gaps.cancel_gap(p.who.caller, g2.pk, expected_version=g2.row_version, reason="لغو ساختگی"),
        code="ACCESS_DENIED",
    )
    for blank in ("", "  ", "ab"):
        refused(
            functools.partial(
                gaps.cancel_gap, p.whm.caller, g2.pk, expected_version=g2.row_version, reason=blank
            ),
            code="VALIDATION_FAILED",
        )
    assert GapCase.objects.get(pk=g2.pk).state == "OPEN"
    gaps.cancel_gap(p.whm.caller, g2.pk, expected_version=g2.row_version, reason="لغو ساختگی")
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
    # raw cells: showing them is gated by DEC-101 (06.3 R1, REV-0631; APPROVED (a) and open in the production
    # registry since the 06.8 final wiring), then only integration.raw_cell.read
    assert gates.is_open("DEC-101")
    w.open_rules(monkeypatch)
    exc = refused(lambda: imp.raw_cells(p.dio.caller, res.batch.pk), R6.RAW_CELL_RULE_NOT_APPROVED)
    assert exc.decision_id == "DEC-101"
    w.open_rules(monkeypatch, "DEC-101")
    assert any(c["formula_text"] == "=E3+F3-G3" for c in imp.raw_cells(p.dio.caller, res.batch.pk))
    refused(lambda: imp.raw_cells(p.who.caller, res.batch.pk), code="ACCESS_DENIED")
    # REV-0635: offset >= 0, 1 <= limit <= 100 (400 VALIDATION_FAILED, never a queryset error)
    page = imp.raw_cells(p.dio.caller, res.batch.pk, limit=5, offset=2)
    assert len(page) == 5
    assert page == imp.raw_cells(p.dio.caller, res.batch.pk, limit=100)[2:7]
    for bad in (
        {"offset": -1},
        {"limit": -1},
        {"limit": 0},
        {"limit": 101},
        {"offset": "1"},
        {"limit": True},
    ):
        exc = refused(lambda b=bad: imp.raw_cells(p.dio.caller, res.batch.pk, **b), R6.INVALID)  # type: ignore[misc]
        assert exc.errors[0].field == next(iter(bad)), bad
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
    p: People, prof: Any, known: MaterialItem, known2: MaterialItem, as_of: dt.datetime, variant: int = 0
) -> SourceSnapshot:
    rows = _rows(known, known2)[:2]
    rows[0][4] = as_of.day  # a different file per instant
    rows[1][4], rows[1][7] = variant, 3 + variant  # same instant, other (balanced) file: DEC-016 (c)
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
    # 06.8: DEC-016 (c) is APPROVED and open in the production registry; removing its line closes the gate
    production = rules.APPROVED_RULE_DECISIONS
    assert rules.is_rule_approved("DEC-016")
    w.open_rules(monkeypatch, *(d for d in production if d != "DEC-016"))
    refused(lambda: snapshots.account_snapshot(p.whm.caller, s1.pk, expected_version=s1.row_version),
            R6.SNAPSHOT_RULE_NOT_APPROVED, code="RULE_NOT_APPROVED")  # fmt: skip
    status = snapshots.snapshot_status(p.who.caller)
    assert status["freshness"] == "UNKNOWN" and status["snapshot_id"] is None
    monkeypatch.setattr(rules, "APPROVED_RULE_DECISIONS", production)  # the reviewed registry again
    s1 = snapshots.account_snapshot(p.whm.caller, s1.pk, expected_version=s1.row_version)
    emitted("warehouse.source_snapshot.accounted", id=str(s1.pk))
    status = snapshots.snapshot_status(p.who.caller)
    # WH-01 stale banner (06.3 R1, REV-0634): the allowed age is not configured (DEC-016 (c) APPROVED, the
    # employer has not given the number) -> the source's labelled TECHNICAL_DEFAULT (0006: 24 h), never
    # presented as decided; the banner keeps naming DEC-016 as the decision that owes the number
    tech = dt.timedelta(hours=24)
    assert status == {
        "snapshot_id": str(s1.pk), "as_of": T0.isoformat(),
        "freshness": str(freshness(T0, tech, db_now())), "threshold_hours": "24",
        "threshold_basis": "TECHNICAL_DEFAULT", "threshold_configured": False, "flags": [],
        "blocked_by_decisions": ["DEC-016"],
    }  # fmt: skip
    assert freshness(T0 - dt.timedelta(hours=25), tech, T0) == "STALE"
    assert freshness(T0 - dt.timedelta(hours=24), tech, T0) == "FRESH"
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
    # DEC-016 (c) (06.3 R1, REV-0634; DB rule 0055): a second export with the SAME date is accepted and
    # flagged, never refused; it supersedes the current one
    newer = SourceSnapshot.objects.get(pk=newer.pk)
    same = _imported(p, prof, known, known2, T0 + dt.timedelta(days=1), variant=1)
    assert same.pk != newer.pk and same.as_of == newer.as_of
    assert snapshots.snapshot_flags(same) == ["SAME_AS_OF"]
    same = snapshots.account_snapshot(p.whm.caller, same.pk, expected_version=same.row_version)
    newer.refresh_from_db()
    assert same.status == "ACCOUNTED" and newer.status == "SUPERSEDED" and newer.superseded_by_id == same.pk
    audit = AuditEvent.objects.filter(action="warehouse.source_snapshot.account", resource_id=str(same.pk))
    after = audit.get().after
    assert after is not None and after["flags"] == ["SAME_AS_OF"]
    assert snapshots.snapshot_status(p.who.caller)["flags"] == ["SAME_AS_OF"]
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
    # 06.6: the input-need events are asserted by the integration tests (outbox row + payload there)
    integ = (Path(__file__).parent / "test_phase06_integration.py").read_text(encoding="utf-8")
    missing = [
        e
        for e in phase06
        if f'emitted("{e}"' not in src
        and not (e.startswith("warehouse.input_need.") and f'event_type="{e}"' in integ)
    ]
    assert missing == [], missing


def test_no_phase06_event_payload_carries_a_quantity_code_name_or_price() -> None:
    for s in map(CATALOGUE.get, CATALOGUE.event_types):
        assert s is not None
        if s.producer == "platform_core.warehouse" or s.event_type.startswith("integration."):
            fields = set(s.versions[max(s.versions)])
            assert not fields & {"qty", "quantity", "lot_no", "item_code", "name_fa", "grade_text", "price"}


# ---------------------------------------------------------------------------------------------- 06.3 R1
# REV-0631: every operation the DEC-094 packet lists as "blocked while open" is gated by its own decision.
def _graded_demand(mat: MaterialItem, q: str = "2") -> tuple[Any, SeparationLine]:
    ser, pkg = f6.serial_with_package()
    sep = f6.separation(ser, pkg, p6user(), required_grade_text="SYN-GRADE-A")
    return sep, f6.separation_line(sep, mat, q)


def _packet_calls(p: People, lt: MaterialLot, graded_sep: Any) -> list[tuple[str, Callable[[], Any], str]]:
    x = uuid.uuid4()
    return [
        ("setLotGrade", lambda: holds.set_lot_grade(
            p.qm.caller, lt.pk, grade_text="SYN-G", expected_version=lt.row_version), "DEC-096"),
        ("closeGapCase", lambda: gaps.close_gap(p.who.caller, x, expected_version=1, note="ساختگی"),
         "DEC-098"),
        ("cancelGapCase", lambda: gaps.cancel_gap(
            p.whm.caller, x, expected_version=1, reason="لغو ساختگی"), "DEC-098"),
        ("listRawCells", lambda: imp.raw_cells(p.dio.caller, x), "DEC-101"),
        ("postOpeningBalance", lambda: postings.post_opening_balance(
            p.whm.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=x), "DEC-095"),
        ("reserveSeparation", lambda: separations.reserve_separation(p.who.caller, x), "DEC-097"),
        ("reserveSeparation (graded line)", lambda: separations.reserve_separation(
            p.who.caller, graded_sep.pk), "DEC-096"),
    ]  # fmt: skip


def test_r1_every_packet_blocked_operation_is_refused_by_its_own_decision_writing_nothing(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    lt, _loc, _e = f6.received_lot("5", by=p.who.user)
    graded_sep, _line = _graded_demand(lt.material)
    grade_before = lt.grade_text
    before = counts()
    # 1) an empty registry (06.4 production opens DEC-015 and DEC-095): every call answers 409
    # RULE_NOT_APPROVED, nothing written
    w.open_rules(monkeypatch)
    for name, fn, _own in _packet_calls(p, lt, graded_sep):
        exc = refused(fn, code="RULE_NOT_APPROVED")
        assert exc.decision_id in gates.OPERATION_GATES[name.split(" ")[0]], name
    assert counts() == before
    # 2) every OTHER gate open: each call is refused naming exactly its own packet decision
    for name, fn, own in _packet_calls(p, lt, graded_sep):
        w.open_rules(monkeypatch, *(d for d in w.ALL_GATES if d != own))
        exc = refused(fn, GATE_REASON[own], code="RULE_NOT_APPROVED")
        assert exc.decision_id == own, name
    assert counts() == before
    lt.refresh_from_db()
    assert lt.grade_text == grade_before  # the reviewer probe: no grade written with the gate closed
    assert not MaterialReservation.objects.filter(separation=graded_sep).exists()


def test_r1_opening_only_dec015_does_not_open_the_unasked_dec095_096_097_rules(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    lt, _loc, _e = f6.received_lot("5", by=p.who.user)
    graded_sep, _line = _graded_demand(lt.material)
    calls = {name: fn for name, fn, _own in _packet_calls(p, lt, graded_sep)}
    before = counts()
    w.open_rules(monkeypatch, "DEC-015")
    assert refused(calls["postOpeningBalance"], R6.OPENING_RULE_NOT_APPROVED).decision_id == "DEC-095"
    assert refused(calls["setLotGrade"], R6.GRADE_RULE_NOT_APPROVED).decision_id == "DEC-096"
    assert refused(calls["reserveSeparation"], R6.UOM_RULE_NOT_APPROVED).decision_id == "DEC-017"
    w.open_rules(monkeypatch, "DEC-015", "DEC-017")  # the decisions being asked / of the contract
    assert refused(calls["reserveSeparation"], R6.RESERVATION_RULE_NOT_APPROVED).decision_id == "DEC-097"
    w.open_rules(monkeypatch, "DEC-015", "DEC-017", "DEC-097")
    for name in ("reserveSeparation", "reserveSeparation (graded line)"):
        assert refused(calls[name], R6.GRADE_RULE_NOT_APPROVED).decision_id == "DEC-096", name
    assert counts() == before


def test_production_registry_opens_the_approved_decisions_and_keeps_the_others_closed(
    p: People,
) -> None:
    """06.8 final wiring: with the reviewed registry (no monkeypatch) every PHASE_06 P0 decision is open -
    DEC-015 (a), DEC-016 (c), DEC-095 (c), DEC-097 (a), DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a),
    DEC-106 (a); every operation and every conditional gate passes its rule gate. A graded reservation now
    reaches the DEC-096 (a) exact-match rule: the ungraded lot never serves the graded line (no reservation),
    and the refusal, if any, is a business one - never RULE_NOT_APPROVED."""
    opened = {
        "DEC-015",
        "DEC-016",
        "DEC-095",
        "DEC-097",
        "DEC-096",
        "DEC-098",
        "DEC-017",
        "DEC-101",
        "DEC-106",
    }
    # DEC-011 (PHASE_04 time-study method sheet, signed 2026-12-24; not a PHASE_06 gate) and the decisions of
    # PHASE_07 (work ahead) are in the registry too: the exact list is in test_engine_rules_state
    assert opened | {"DEC-011"} <= set(rules.APPROVED_RULE_DECISIONS)
    for op in gates.OPERATION_GATES:
        assert gates.closed_decisions(op) == [], op
        gates.require_operation(op)
    for condition in gates.CONDITIONAL_GATES:
        gates.require_condition(condition)
    lt, _loc, _e = f6.received_lot("5", by=p.who.user)
    graded_sep, _line = _graded_demand(lt.material)
    try:
        separations.reserve_separation(p.who.caller, graded_sep.pk)
    except AleekhanError as exc:
        assert str(exc.code) != "RULE_NOT_APPROVED", exc
    assert not MaterialReservation.objects.filter(separation=graded_sep, lot=lt).exists()


def test_r1_packet_and_contract_pending_p0_decisions_are_all_gated() -> None:
    """The DEC-094 packet's "What is blocked while open" (P0, not yet decided) -> the engine operation and
    the decision that gates it; the contract's ``pending_new_decisions`` (N6-n = DEC-(093+n)) of P0
    decisions are covered too."""
    packet = {
        "DEC-095": {"postOpeningBalance"},
        "DEC-096": {"setLotGrade", "reserveSeparation"},
        "DEC-097": {"reserveSeparation"},
        "DEC-098": {"closeGapCase"},
        "DEC-101": {"listRawCells"},
        "DEC-106": {"startRequirementRun"},
        "DEC-016": {"accountSourceSnapshot", "createReconciliation"},
    }
    for decision, ops in packet.items():
        for op in ops:
            assert decision in gates.OPERATION_GATES[op], (decision, op)
    # 06.8: DEC-015 (a) / DEC-016 (c) APPROVED - still the gates of their operations (the registry opens them)
    assert "DEC-096" in gates.OPERATION_GATES["reserveSeparation"]  # reserving for a graded order
    p0 = {"DEC-095", "DEC-096", "DEC-097", "DEC-098", "DEC-101", "DEC-106"}
    from . import openapi_contract as oc

    # 06.4: the contract names the gates per operation (blocked = closed, provisional = DEC-068 default;
    # 06.8: none provisional any more)
    impl = oc.spec()["x-aleekhan-conventions"]["implemented_phase06"]
    named: dict[str, set[str]] = {}
    for key in ("blocked_by_decisions", "provisional_operations"):
        for op, decs in impl[key].items():
            named.setdefault(op, set()).update(decs)
    # DEC-095 (c) (06.4), DEC-015 (a) and DEC-016 (c) (06.8) are APPROVED: the contract names them by
    # x-aleekhan-decided-by
    decided = {
        o["operationId"]: set(o.get("x-aleekhan-decided-by", []))
        for item in oc.spec()["paths"].values()
        for o in item.values()
        if isinstance(o, dict) and "operationId" in o
    }
    assert decided["postOpeningBalance"] == {"DEC-094", "DEC-015", "DEC-095"}
    assert decided["accountSourceSnapshot"] == {"DEC-094", "DEC-016"}
    assert decided["createReconciliation"] == {"DEC-094", "DEC-015", "DEC-016"}
    assert impl["provisional_operations"] == {}
    # 06.8: DEC-097 (a) APPROVED; final wiring: DEC-017 (b) and DEC-096 (a) as well
    assert decided["reserveSeparation"] == {"DEC-094", "DEC-015", "DEC-017", "DEC-096", "DEC-097"}
    assert decided["setLotGrade"] == {"DEC-094", "DEC-096"}
    assert decided["closeGapCase"] == decided["cancelGapCase"] == {"DEC-094", "DEC-098"}
    assert decided["allocateGapReceipt"] == {"DEC-094", "DEC-096", "DEC-098"}  # 06.8 GAP allocation
    assert decided["listRawCells"] == {"DEC-094", "DEC-101"}
    assert decided["startRequirementRun"] == {"DEC-015", "DEC-017", "DEC-106"}  # PLANNED (not routed)
    assert impl["blocked_by_decisions"] == {}
    for decision, ops in packet.items():
        for op in ops:
            if op not in impl["planned_operations"]:
                assert decision in named.get(op, set()) | decided[op], (decision, op)
    for op, decs in named.items():
        assert decs <= set(gates.OPERATION_GATES[op]), op
        assert decs & p0 <= set(gates.OPERATION_GATES[op]), op


# REV-0632: a replay compares the full canonical request; any other field under the same key -> 422.
def test_r1_receipt_replay_with_any_other_field_is_a_payload_mismatch(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    loc, loc2 = w.bin_(), w.bin_()
    k = uuid.uuid4()
    line = {
        "material_id": mat.pk, "lot_no": "SYN-L-K1", "lot_kind": "ROLL", "qty": "4", "uom": mat.base_uom_id,
        "to_location_id": loc.pk, "nominal_qty": "4", "usable_qty": "3.5", "physical_tag": "SYN-T1",
        "expiry_date": dt.date(2031, 1, 1),
    }  # fmt: skip
    head: dict[str, Any] = {"received_at": T0, "external_ref": "SYN-REF-1", "note": "ورود ساختگی"}
    rc, _res = postings.post_receipt(p.who.caller, lines=[line], idempotency_key=k, **head)
    before = counts()
    _rc2, again = postings.post_receipt(p.who.caller, lines=[dict(line)], idempotency_key=k, **head)
    assert again.replayed and _rc2.pk == rc.pk and counts() == before
    # the same instant in another time zone is the same request
    tehran = dt.timezone(dt.timedelta(hours=3, minutes=30))
    assert postings.post_receipt(
        p.who.caller, lines=[line], idempotency_key=k, **{**head, "received_at": T0.astimezone(tehran)}
    )[1].replayed
    changes: list[tuple[dict[str, Any], dict[str, Any]]] = [
        ({"lot_no": "SYN-L-K2"}, {}),  # the reviewer probe
        ({"lot_kind": "LOT"}, {}),
        ({"qty": "5"}, {}),
        ({"to_location_id": loc2.pk}, {}),
        ({"nominal_qty": "5"}, {}),
        ({"usable_qty": "3"}, {}),
        ({"physical_tag": "SYN-T2"}, {}),
        ({"expiry_date": dt.date(2031, 2, 1)}, {}),
        ({}, {"received_at": T0 + dt.timedelta(seconds=1)}),
        ({}, {"external_ref": "SYN-REF-2"}),
        ({}, {"note": "ورود دیگر ساختگی"}),
        # REV-0637: owner, customer, supply order and supply order line are part of the canonical request too
        # (synthetic ids: the replay guard answers before any reference is resolved)
        ({"owner_kind": "CUSTOMER_SUPPLIED", "owner_customer_id": uuid.uuid4()}, {}),
        ({"supply_order_line_id": uuid.uuid4()}, {}),
        ({}, {"supply_order_id": uuid.uuid4()}),
    ]
    for line_change, head_change in changes:
        refused(
            lambda lc=line_change, hc=head_change: postings.post_receipt(  # type: ignore[misc]
                p.who.caller, lines=[{**line, **lc}], idempotency_key=k, **{**head, **hc}
            ),
            R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
        )
    refused(
        lambda: postings.post_receipt(
            p.who.caller, lines=[line, {**line, "lot_no": "SYN-L-K3"}], idempotency_key=k, **head
        ),
        R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
    )
    assert counts() == before
    assert not MaterialLot.objects.filter(lot_no__in=["SYN-L-K2", "SYN-L-K3"]).exists()


def test_r1_move_return_reversal_issue_replays_compare_every_field(p: People, gates_open: None) -> None:
    mat, _u = w.stock_material()
    a, b, c = w.bin_(), w.bin_(), w.bin_()
    lt, _l, _e = released_lot(p, "10", loc=a, mat=mat)
    lt_other, _l, _e = released_lot(p, "10", loc=a, mat=mat)
    # move: lot, quantity, from, to, reason
    k = uuid.uuid4()
    mv = {"lot_id": lt.pk, "qty_": "2", "uom": lt.uom_id, "from_location_id": a.pk, "to_location_id": b.pk}
    postings.move_stock(p.who.caller, **mv, reason="جابه‌جایی ساختگی", idempotency_key=k)
    before = counts()
    assert postings.move_stock(p.who.caller, **mv, reason="جابه‌جایی ساختگی", idempotency_key=k).replayed
    for change in (
        {"lot_id": lt_other.pk},
        {"qty_": "1"},
        {"to_location_id": c.pk},
        {"reason": "دیگر ساختگی"},
    ):
        kw = {**mv, "reason": "جابه‌جایی ساختگی", **change}
        refused(
            lambda kw=kw: postings.move_stock(p.who.caller, **kw, idempotency_key=k),  # type: ignore[misc]
            R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
        )
    # a key of one kind is never replayed as another kind
    refused(
        lambda: postings.reverse_entry(p.who.caller, _e.pk, reason="اصلاح ساختگی", idempotency_key=k),
        R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
    )
    assert counts() == before
    # reversal: the entry and the reason
    k = uuid.uuid4()
    lt_r, _l, rec = released_lot(p, "1", loc=a, mat=mat)
    _lt_r2, _l, rec2 = released_lot(p, "1", loc=a, mat=mat)
    postings.reverse_entry(p.who.caller, rec.pk, reason="ثبت اشتباه ساختگی", idempotency_key=k)
    before = counts()
    assert postings.reverse_entry(
        p.who.caller, rec.pk, reason="ثبت اشتباه ساختگی", idempotency_key=k
    ).replayed
    for eid, why in ((rec2.pk, "ثبت اشتباه ساختگی"), (rec.pk, "دلیل دیگر ساختگی")):
        refused(
            lambda e=eid, r=why: postings.reverse_entry(p.who.caller, e, reason=r, idempotency_key=k),  # type: ignore[misc]
            R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
        )
    assert counts() == before
    # issue: the separation, the items, the note
    ser = w.released_demand(p.po, [(mat, "2")], quantity=2)  # needs 4
    sep = separations.create_separation(p.po.caller, serial_id=ser.pk)
    (line,) = SeparationLine.objects.filter(separation=sep)
    separations.reserve_separation(
        p.who.caller, sep.pk,
        picks=[{"separation_line_id": line.pk, "lot_id": lt_other.pk, "location_id": a.pk, "qty": "4"}],
    )  # fmt: skip
    r = MaterialReservation.objects.get(separation=sep)
    k = uuid.uuid4()
    items = [{"reservation_id": r.pk, "qty": "2"}]
    separations.issue_separation(p.who.caller, sep.pk, items=items, note="صدور ساختگی", idempotency_key=k)
    before = counts()
    assert separations.issue_separation(
        p.who.caller, sep.pk, items=items, note="صدور ساختگی", idempotency_key=k
    ).replayed
    for its, note in (
        ([{"reservation_id": r.pk, "qty": "1"}], "صدور ساختگی"),
        (items, "یادداشت دیگر ساختگی"),
    ):
        refused(
            lambda i=its, n=note: separations.issue_separation(  # type: ignore[misc]
                p.who.caller, sep.pk, items=i, note=n, idempotency_key=k
            ),
            R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
        )
    assert counts() == before
    # return: lot, serial, quantity, place, remnant flag / usable quantity, reason
    k = uuid.uuid4()
    ret = {
        "lot_id": lt_other.pk, "serial_id": ser.pk, "qty_": "0.5", "uom": lt_other.uom_id,
        "to_location_id": a.pk, "as_remnant": True, "remnant_usable_qty": "0.4", "reason": "باقیمانده ساختگی",
    }  # fmt: skip
    postings.post_return(p.who.caller, **ret, idempotency_key=k)
    before = counts()
    assert postings.post_return(p.who.caller, **ret, idempotency_key=k).replayed
    for change in (
        {"lot_id": lt.pk}, {"qty_": "0.25"}, {"to_location_id": b.pk}, {"as_remnant": False},
        {"remnant_usable_qty": "0.3"}, {"reason": "دلیل دیگر ساختگی"}, {"serial_id": uuid.uuid4()},
    ):  # fmt: skip
        refused(
            lambda kw={**ret, **change}: postings.post_return(  # type: ignore[misc]
                p.who.caller, **kw, idempotency_key=k
            ),
            R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
        )
    assert counts() == before
    assert lt_r.pk  # the reversed lot keeps its history (nothing else written)


# ---------------------------------------------------------------------------------------------- DEC-095 (c)
# APPROVED option (c) by the employer (2026-12-22 13:33 UTC): unlotted opening from the accounted Rahkaran
# totals now, physical counts of material groups in waves (every figure below is SYNTHETIC).
def _unlotted_world(p: People) -> dict[str, Any]:
    m1, _u = w.stock_material()  # two store lines, both OK -> 4 + 6 = 10
    m2, _u = w.stock_material()  # one MISMATCH line -> excluded as a whole
    m3, _u = w.stock_material()  # a line in another unit -> excluded (never converted)
    m4, _u = w.stock_material()  # already has stock entries -> excluded (no double count)
    m5, _u = w.stock_material()  # zero total -> excluded
    other = w.stock_material()[1]
    receive(p, m4, "2", w.bin_())
    snap = w.accounted_snapshot(
        [
            w.SnapLine(m1, "4", opening="4"),
            w.SnapLine(m1, "6", opening="1", inbound="7", outbound="2"),
            w.SnapLine(m2, "9", opening="1"),
            w.SnapLine(m3, "3", opening="3", uom=other.code),
            w.SnapLine(m4, "5", opening="5"),
            w.SnapLine(m5, "0"),
            w.SnapLine(None, "8", opening="8"),
        ],
        uploader=p.dio,
        accountant=p.whm,
    )
    return {"m1": m1, "m2": m2, "m3": m3, "m4": m4, "m5": m5, "snap": snap, "root": w.warehouse_root()}


def _unlotted(p: People, x: dict[str, Any], *, by: Any = None, key: uuid.UUID | None = None) -> Any:
    return postings.post_opening_balance(
        (by or p.whm2).caller,
        method="SNAPSHOT_UNLOTTED",
        reason="افتتاحیه ساختگی از مانده راهکاران",
        source_snapshot_id=x["snap"].pk,
        location_id=x["root"].pk,
        idempotency_key=key,
    )


def test_dec095c_unlotted_opening_from_the_accounted_snapshot_once(p: People, gates_open: None) -> None:
    x = _unlotted_world(p)
    snap, root = x["snap"], x["root"]
    base: dict[str, Any] = {"method": "SNAPSHOT_UNLOTTED", "reason": "افتتاحیه ساختگی از مانده راهکاران"}
    refused(lambda: postings.post_opening_balance(p.whm2.caller, **base, location_id=root.pk), R6.REQUIRED)
    refused(
        lambda: postings.post_opening_balance(p.whm2.caller, **base, source_snapshot_id=snap.pk),
        R6.REQUIRED,
    )
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller,
            **base,
            source_snapshot_id=snap.pk,
            location_id=root.pk,
            cycle_count_id=uuid.uuid4(),
        ),
        R6.INVALID,
    )
    # maker != checker: the snapshot's accountant does not post the opening from it
    refused(lambda: _unlotted(p, x, by=p.whm), R6.APPROVER_IS_MAKER)
    # no place inside the warehouse: a BIN is refused, a WAREHOUSE-level location is required
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, **base, source_snapshot_id=snap.pk, location_id=w.bin_().pk
        ),
        R6.INVALID,
    )
    staged = w.accounted_snapshot([w.SnapLine(x["m1"], "1", opening="1")], uploader=p.dio, accountant=p.whm,
                                  account=False)  # fmt: skip
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, **base, source_snapshot_id=staged.pk, location_id=root.pk
        ),
        R6.STATE_NOT_ALLOWED,
    )
    k = uuid.uuid4()
    res = _unlotted(p, x, key=k)
    assert [lt.material_id for lt in res.lots] == [x["m1"].pk]
    (lt,) = res.lots
    assert (lt.lot_kind, lt.lot_no, lt.quality_status, lt.grade_text) == (
        "UNLOTTED",
        "UNLOTTED",
        "QUARANTINE",
        None,
    )
    assert QualityHold.objects.filter(lot=lt, kind="INCOMING_QUARANTINE", status="ACTIVE").exists()
    (e,) = res.entries
    assert (e.kind, e.qty, e.to_location_id, e.source_snapshot_id, e.cycle_count_id) == (
        "OPENING", D(10), root.pk, snap.pk, None,
    )  # fmt: skip
    assert bal(lt, root) == (D(10), D(0))
    emitted("warehouse.stock_transaction.opening_posted", id=str(res.transaction_id), kind="OPENING")
    audit = AuditEvent.objects.get(action="warehouse.stock_transaction.unlotted_opening")
    after = audit.after
    assert after is not None
    assert after["excluded_by_cause"] == {
        "BALANCE_NOT_OK": 1, "UNIT_DIFFERS": 1, "HAS_STOCK_ENTRIES": 1, "ZERO_TOTAL": 1,
    }  # fmt: skip
    assert set(after["excluded_material_ids"]) == {str(x[n].pk) for n in ("m2", "m3", "m4", "m5")}
    # idempotent replay; another payload under the same key -> 422, nothing written
    before = counts()
    again = _unlotted(p, x, key=k)
    assert again.replayed and again.transaction_id == res.transaction_id and counts() == before
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="SNAPSHOT_UNLOTTED", reason="دلیل دیگر ساختگی", source_snapshot_id=snap.pk,
            location_id=root.pk, idempotency_key=k,
        ),
        R6.IDEMPOTENCY_PAYLOAD_MISMATCH,
    )  # fmt: skip
    # once for the system
    refused(lambda: _unlotted(p, x), R6.OPENING_BALANCE_EXISTS)
    assert counts() == before
    # the unlotted lot is never counted itself and carries no grade
    c = postings.start_count(p.who.caller, kind="OPENING", scope_material_ids=[x["m1"].pk])
    refused(
        lambda: postings.record_count_line(
            p.who.caller, c.pk, material_id=x["m1"].pk, location_id=root.pk, counted_qty="10",
            uom=x["m1"].base_uom_id, lot_id=lt.pk,
        ),
        R6.INVALID,
    )  # fmt: skip
    lt.refresh_from_db()
    refused(
        lambda: holds.set_lot_grade(p.qm.caller, lt.pk, grade_text="SYN-G", expected_version=lt.row_version),
        R6.STATE_NOT_ALLOWED,
    )


def test_dec095c_unlotted_lot_never_serves_a_graded_line(p: People, gates_open: None) -> None:
    x = _unlotted_world(p)
    (lt,) = _unlotted(p, x).lots
    h = QualityHold.objects.get(lot=lt)
    refused(  # DEC-151: the opening stock is no exception
        lambda: holds.release_quality_hold(
            p.qm.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
        ),
        R6.LOT_INSPECTION_REQUIRED,
    )
    lf.cleared(lt)
    holds.release_quality_hold(
        p.qm.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
    )
    graded, gline = _graded_demand(x["m1"], "3")
    separations.reserve_separation(p.who.caller, graded.pk)
    assert not MaterialReservation.objects.filter(separation_line=gline).exists()
    refused(
        lambda: separations.reserve_separation(
            p.who.caller, graded.pk,
            picks=[{"separation_line_id": gline.pk, "lot_id": lt.pk, "location_id": x["root"].pk,
                    "qty": "3"}],
        ),
        R6.LOT_GRADE_INELIGIBLE,
    )  # fmt: skip
    plain, pline = f6.demand(x["m1"], "3")
    separations.reserve_separation(p.who.caller, plain.pk)
    r = MaterialReservation.objects.get(separation_line=pline)
    assert (r.lot_id, r.qty) == (lt.pk, D(3))


def _group_count(p: People, mats: list[MaterialItem], lines: list[tuple[Any, Any, Any, str]]) -> CycleCount:
    """An APPROVED OPENING count of the material group ``mats`` (no single place); ``lines`` = (material,
    location, lot or None = register a new lot, counted)."""
    c = postings.start_count(p.who.caller, kind="OPENING", scope_material_ids=[m.pk for m in mats])
    for mat, loc, lot, q in lines:
        lt = lot or postings.register_count_lot(
            p.who.caller, c.pk, material_id=mat.pk, lot_no=f"SYN-W-{uuid.uuid4().hex[:6]}", lot_kind="ROLL"
        )
        postings.record_count_line(
            p.who2.caller, c.pk, material_id=mat.pk, location_id=loc.pk, counted_qty=q, uom=mat.base_uom_id,
            lot_id=lt.pk,
        )  # fmt: skip
    c.refresh_from_db()
    c = postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)
    c, _res = postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version)
    return c


def _material_total(mat: MaterialItem) -> Decimal:
    return sum((b.on_hand_qty for b in LotBalance.objects.filter(lot__material=mat)), D(0))


def test_dec095c_group_count_replaces_the_unlotted_opening_never_unlotted_plus_counted(
    p: People, gates_open: None
) -> None:
    x = _unlotted_world(p)
    m1, root = x["m1"], x["root"]
    (unl,) = _unlotted(p, x).lots
    a = w.bin_()
    _rc, rres = receive(p, m1, "3", a)  # a receipt after the opening (a real lot of the group)
    (rlot,) = rres.lots
    assert _material_total(m1) == D(13)
    # a count of one place (or without the group) is refused while the material holds unlotted stock
    c_place = postings.start_count(p.who.caller, kind="OPENING", scope_location_id=a.pk)
    nl = postings.register_count_lot(
        p.who.caller, c_place.pk, material_id=m1.pk, lot_no="SYN-PL-1", lot_kind="ROLL"
    )
    postings.record_count_line(
        p.who2.caller, c_place.pk, material_id=m1.pk, location_id=a.pk, counted_qty="5", uom=m1.base_uom_id,
        lot_id=nl.pk,
    )  # fmt: skip
    c_place.refresh_from_db()
    c_place = postings.submit_count(p.who.caller, c_place.pk, expected_version=c_place.row_version)
    c_place, _r = postings.approve_count(p.whm.caller, c_place.pk, expected_version=c_place.row_version)
    before = counts()
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=c_place.pk
        ),
        R6.STATE_NOT_ALLOWED,
    )
    assert counts() == before
    # the group count: two new rolls (6 at a, 1 at the root) and the received lot found with 2
    c = _group_count(p, [m1], [(m1, a, None, "6"), (m1, root, None, "1"), (m1, a, rlot, "2")])
    refused(
        lambda: postings.post_opening_balance(
            p.whm.caller, method="PHYSICAL_COUNT", reason="افتتاحیه ساختگی", cycle_count_id=c.pk
        ),
        R6.APPROVER_IS_MAKER,
    )
    k = uuid.uuid4()
    res = postings.post_opening_balance(
        p.whm2.caller,
        method="PHYSICAL_COUNT",
        reason="جایگزینی ساختگی",
        cycle_count_id=c.pk,
        idempotency_key=k,
    )
    kinds = sorted((e.kind, e.qty) for e in res.entries)
    assert kinds == [
        ("COUNT_ADJUSTMENT_OUT", D(1)), ("COUNT_ADJUSTMENT_OUT", D(10)), ("OPENING", D(1)), ("OPENING", D(6)),
    ]  # fmt: skip
    assert all(e.cycle_count_id == c.pk and e.source_snapshot_id is None for e in res.entries)
    assert bal(unl, root) == (D(0), D(0)) and bal(rlot, a) == (D(2), D(0))
    assert _material_total(m1) == D(9)  # = counted (6 + 1 + 2), never 10 unlotted + 9 counted
    assert MaterialLot.objects.filter(pk=unl.pk, lot_kind="UNLOTTED").exists()  # closed out, never deleted
    emitted("warehouse.stock_transaction.opening_posted", id=str(res.transaction_id))
    before = counts()
    again = postings.post_opening_balance(
        p.whm2.caller,
        method="PHYSICAL_COUNT",
        reason="جایگزینی ساختگی",
        cycle_count_id=c.pk,
        idempotency_key=k,
    )
    assert again.replayed and counts() == before
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="جایگزینی ساختگی", cycle_count_id=c.pk
        ),
        R6.OPENING_BALANCE_EXISTS,
    )
    # a later wave of the same group is again the truth: the group ends at the new counted total
    c2 = _group_count(p, [m1], [(m1, a, None, "4")])
    postings.post_opening_balance(
        p.whm2.caller, method="PHYSICAL_COUNT", reason="موج دوم ساختگی", cycle_count_id=c2.pk
    )
    assert _material_total(m1) == D(4)
    assert all(b.on_hand_qty >= 0 for b in LotBalance.objects.filter(lot__material=m1))


def test_dec095c_replacement_never_uncovers_reserved_unlotted_stock(p: People, gates_open: None) -> None:
    x = _unlotted_world(p)
    m1, root = x["m1"], x["root"]
    (unl,) = _unlotted(p, x).lots
    h = QualityHold.objects.get(lot=unl)
    lf.cleared(unl)  # DEC-151
    holds.release_quality_hold(
        p.qm.caller, h.pk, disposition="RELEASE", note="ساختگی", expected_version=h.row_version
    )
    _sep, line = f6.demand(m1, "4")
    f6.reserve(line, unl, root, "4")
    c = _group_count(p, [m1], [(m1, w.bin_(), None, "7")])
    before = counts()
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="جایگزینی ساختگی", cycle_count_id=c.pk
        ),
        R6.RESERVED_STOCK_NOT_FREE,
    )
    assert counts() == before and bal(unl, root) == (D(10), D(4))


def test_dec095c_db_keeps_the_unlotted_lot_shape_and_the_two_openings_apart(
    p: People, gates_open: None
) -> None:
    """0056 underneath the engine: one UNLOTTED lot per material, no grade on it, an opening from a snapshot
    only into an UNLOTTED lot, no count gain into it."""
    from django.db import IntegrityError, transaction

    x = _unlotted_world(p)
    (unl,) = _unlotted(p, x).lots
    with pytest.raises(IntegrityError, match="uq_warehouse_material_lot_one_unlotted"), transaction.atomic():
        f6.lot(x["m1"], p.who.user, quality="QUARANTINE", lot_kind="UNLOTTED", lot_no="UNLOTTED-2")
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_material_lot_unlotted_shape"),
        transaction.atomic(),
    ):
        f6.lot(
            x["m2"], p.who.user, quality="QUARANTINE", lot_kind="UNLOTTED", lot_no="UNLOTTED", grade_text="G"
        )
    plain = f6.lot(x["m2"], p.who.user)
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_stock_ledger_unlotted_opening"),
        transaction.atomic(),
    ):
        f6.post("OPENING", plain, "1", p.who.user, to_location=x["root"], source_snapshot=x["snap"])
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_stock_ledger_unlotted_opening"),
        transaction.atomic(),
    ):
        f6.post("OPENING", unl, "1", p.who.user, to_location=x["root"], source_snapshot=x["snap"])
    c = _group_count(p, [x["m2"]], [(x["m2"], x["root"], None, "1")])
    with (
        pytest.raises(IntegrityError, match="ck_warehouse_stock_ledger_unlotted_no_inflow"),
        transaction.atomic(),
    ):
        f6.post("COUNT_ADJUSTMENT_IN", unl, "1", p.who.user, to_location=x["root"], cycle_count=c)


# ------------------------------------------------------------ REV-0641: a wave never overwrites later stock
def _wave_after_world(p: People) -> dict[str, Any]:
    """The unlotted opening of m1 (10, QUARANTINE), a released lot ``lt`` (5 at a) of which a serial got 1
    (reserved 2, issued 1), a released lot ``lt2`` (2 at a), and an APPROVED group count of m1 (submitted
    after all of that): lt 4 + lt2 2 at a, a new roll 3 at b."""
    x = _unlotted_world(p)
    m1 = x["m1"]
    _unlotted(p, x)
    a, b = w.bin_(), w.bin_()
    lt, _l, _e = released_lot(p, "5", loc=a, mat=m1)
    lt2, _l, e2 = released_lot(p, "2", loc=a, mat=m1)
    ser = w.released_demand(p.po, [(m1, "1")], quantity=2)  # needs 2
    sep = separations.create_separation(p.po.caller, serial_id=ser.pk)
    separations.reserve_separation(
        p.who.caller, sep.pk,
        picks=[{"separation_line_id": SeparationLine.objects.get(separation=sep).pk, "lot_id": lt.pk,
                "location_id": a.pk, "qty": "2"}],
    )  # fmt: skip
    r = MaterialReservation.objects.get(separation=sep, lot=lt)
    separations.issue_separation(p.who.caller, sep.pk, items=[{"reservation_id": r.pk, "qty": "1"}])
    c = _group_count(p, [m1], [(m1, a, lt, "4"), (m1, a, lt2, "2"), (m1, b, None, "3")])
    assert c.scope_entry_mark == StockLedgerEntry.objects.filter(material=m1).count()
    return {**x, "a": a, "b": b, "lt": lt, "lt2": lt2, "e2": e2, "ser": ser, "sep": sep, "r": r, "c": c}


_AFTER_COUNT: dict[str, Callable[[People, dict[str, Any]], Any]] = {
    "receipt": lambda p, x: receive(p, x["m1"], "3", x["a"]),
    "issue": lambda p, x: separations.issue_separation(
        p.who.caller, x["sep"].pk, items=[{"reservation_id": x["r"].pk, "qty": "1"}]
    ),
    "return": lambda p, x: postings.post_return(
        p.who.caller,
        lot_id=x["lt"].pk,
        serial_id=x["ser"].pk,
        qty_="0.5",
        uom=x["lt"].uom_id,
        to_location_id=x["a"].pk,
        as_remnant=False,
        reason="برگشت ساختگی",
    ),
    "move": lambda p, x: postings.move_stock(
        p.who.caller,
        lot_id=x["lt2"].pk,
        qty_="1",
        uom=x["lt2"].uom_id,
        from_location_id=x["a"].pk,
        to_location_id=x["b"].pk,
        reason="جابه‌جایی ساختگی",
    ),
    "reversal": lambda p, x: postings.reverse_entry(p.who.caller, x["e2"].pk, reason="اصلاح ساختگی"),
}


@pytest.mark.parametrize("movement", sorted(_AFTER_COUNT))
def test_rev0641_a_movement_after_the_count_makes_the_wave_stale_writing_nothing(
    p: People, gates_open: None, movement: str
) -> None:
    """REV-0641: a receipt, issue, return, move or reversal of a group material recorded after the count was
    submitted -> COUNT_STALE, nothing written, the later movement stays (count again)."""
    x = _wave_after_world(p)
    _AFTER_COUNT[movement](p, x)
    stock_after = sorted(
        (str(b.lot_id), str(b.location_id), b.on_hand_qty, b.reserved_qty)
        for b in LotBalance.objects.filter(lot__material=x["m1"])
    )
    before = counts()
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="جایگزینی ساختگی", cycle_count_id=x["c"].pk,
            idempotency_key=uuid.uuid4(),
        ),
        R6.COUNT_STALE,
    )  # fmt: skip
    assert counts() == before
    assert not StockLedgerEntry.objects.filter(cycle_count=x["c"]).exists()
    assert stock_after == sorted(
        (str(b.lot_id), str(b.location_id), b.on_hand_qty, b.reserved_qty)
        for b in LotBalance.objects.filter(lot__material=x["m1"])
    )


def test_rev0641_without_a_later_movement_the_same_wave_replaces_the_group(
    p: People, gates_open: None
) -> None:
    """Control for the test above: the same world without a movement after the count posts (the stale
    refusal comes from the later movement only)."""
    x = _wave_after_world(p)
    res = postings.post_opening_balance(
        p.whm2.caller, method="PHYSICAL_COUNT", reason="جایگزینی ساختگی", cycle_count_id=x["c"].pk,
        idempotency_key=uuid.uuid4(),
    )  # fmt: skip
    assert res.entries and all(e.cycle_count_id == x["c"].pk for e in res.entries)
    assert _material_total(x["m1"]) == D(9)  # 4 + 2 + 3, the unlotted 10 closed out
    assert bal(x["lt"], x["a"]) == (D(4), D(1))  # the open reservation part stays covered


def test_rev0641_a_receipt_after_the_replacement_stays(p: People, gates_open: None) -> None:
    """The reviewer's probe in the right order: unlotted 10, a group count of 9, the replacement, then a
    receipt of 3 -> 12 (a later arrival is posted on top of the counted stock)."""
    x = _unlotted_world(p)
    m1 = x["m1"]
    _unlotted(p, x)
    a = w.bin_()
    c = _group_count(p, [m1], [(m1, a, None, "9")])
    postings.post_opening_balance(
        p.whm2.caller, method="PHYSICAL_COUNT", reason="جایگزینی ساختگی", cycle_count_id=c.pk
    )
    receive(p, m1, "3", a)
    assert _material_total(m1) == D(12)
    # and the reviewer's probe order (receipt between count and replacement) is refused, nothing lost
    c2 = _group_count(p, [m1], [(m1, a, None, "5")])
    receive(p, m1, "2", a)
    before = counts()
    refused(
        lambda: postings.post_opening_balance(
            p.whm2.caller, method="PHYSICAL_COUNT", reason="موج ساختگی", cycle_count_id=c2.pk
        ),
        R6.COUNT_STALE,
    )
    assert counts() == before and _material_total(m1) == D(14)
