"""PHASE_09 / 09.3 part B, first half (work-ahead): the stock side on the test database, no HTTP. Commands go
through ``World.do``: audit and event written, person named, replay without a second effect, every changed
argument 422. Permissions exist only through the seed of ``phase09_world``. SYNTHETIC values only."""

from __future__ import annotations

import inspect
import uuid
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from django.db import connection
from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase02_engine import holder
from platform_core.dispatch import partners, production_port
from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import counts, locations, receipts, stock, stock_reads
from platform_core.dispatch.stock_models import (
    FgCount,
    FgCountLine,
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from platform_core.identity.models import Permission, RolePermission
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.product_identity.models import Serial
from platform_core.production import ports
from platform_core.production.models import FgReceiptMirror, WorkBatch
from platform_core.quality.product_models import QualityBlockedGoodsDisposition, QualityReleaseRecord

from .phase09_stock_world import HAND_OVER, STOCK_COMMANDS, Shop, shop
from .phase09_world import GUARD, NOTE, codes, engine_fields, refused
from .test_api_contract_planned_phase09 import fragment
from .test_phase09_delivery_schema import _triggers_off

pytestmark = pytest.mark.django_db
SCHEMAS = fragment()["components"]["schemas"]


@pytest.fixture
def w() -> Shop:
    return shop()


def events(*types: str) -> list[OutboxEvent]:
    return list(OutboxEvent.objects.filter(event_type__in=types).order_by("created_at", "pk"))


def audit(action: str) -> AuditEvent:
    return AuditEvent.objects.filter(action=action).latest("occurred_at")


def entries(**by: Any) -> list[tuple[str, int]]:
    return list(FgStockLedgerEntry.objects.filter(**by).order_by("recorded_at").values_list("kind", "qty"))


# ======================================================================================== receipt
def test_a_receipt_is_booked_in_production_and_in_the_store(w: Shop) -> None:
    out = w.do(receipts.post_receipt, w.wo, **w.receipt(6))
    r = FgReceipt.objects.get(pk=out.id)
    assert (r.counted_qty, r.final_count, r.counted_by_id, r.location_id) == (6, False, w.wo.pk, w.a.pk)
    assert r.receipt_no.startswith("FR-") and out.state == "RECEIVED"
    mirror = FgReceiptMirror.objects.get(receipt_id=r.pk)
    assert (mirror.qty, mirror.qc_release_id, mirror.reversal_id) == (6, w.rec.pk, None)
    assert entries(receipt=r) == [("RECEIPT", 6)] and w.on_hand(w.a) == 6
    (e,) = events("fg.receipt.confirmed")
    assert e.payload == {
        "id": str(r.pk),
        "qc_release_id": str(w.rec.pk),
        "serial_id": str(w.rec.serial_id),
        "work_batch_id": str(w.rec.work_batch_id),
    }
    told = audit("fg.receipt.post").after
    assert told is not None and told["counted_qty"] == 6 and told["receipt_no"] == r.receipt_no
    assert not FgReceiptDiscrepancy.objects.exists()


def test_the_rest_may_follow_and_never_more_than_released(w: Shop) -> None:
    w.receive(6)
    refused(lambda: w.receive(5), R9.RECEIPT_EXCEEDS_RELEASE)
    w.receive(4, w.wo2, loc=w.b, final=True)
    refused(lambda: w.receive(1), R9.RECEIPT_EXCEEDS_RELEASE)
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (6, 4)
    assert not FgReceiptDiscrepancy.objects.exists()  # nothing is missing


def test_the_good_output_of_the_batch_is_a_limit_too(w: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    """Released at the gate, but the last operation gave fewer pieces."""
    late = w.release(5, pack=False)
    w.receive(10)
    assert partners.receivable(late) == 0 and partners.number("public.phase08_receivable(%s)", late.pk) == 5
    refused(lambda: w.receive(1, rec=late), R9.RECEIPT_EXCEEDS_RELEASE)
    # the same when another command was faster than our check: the reason of Production is translated
    monkeypatch.setattr(partners, "receivable", lambda _r: 99)
    refused(lambda: w.receive(1, rec=late), R9.RECEIPT_EXCEEDS_RELEASE)
    refused(lambda: w.receive(1), R9.RECEIPT_EXCEEDS_RELEASE)


def test_only_goods_of_an_active_release_come_in(w: Shop) -> None:
    held = p8.hold(w.rec)
    refused(lambda: w.receive(1), R9.QC_HOLD_ACTIVE)
    p8.lift(held)
    w.rec.refresh_from_db()
    p8.withdraw(w.rec)
    refused(lambda: w.receive(1), R9.QC_RELEASE_NOT_ACTIVE)


def test_goods_of_a_return_are_not_received(w: Shop) -> None:
    w.receive(10)
    r = f9.send_receipt_back(w.goods, FgReceipt.objects.get(), by=w.wm.user)
    f9.count_back(r, 10, by=w.wo2.user)
    f9.reinspect(w.goods, r, [("RELEASED", 10, w.rec, "A+")])
    again = QualityReleaseRecord.objects.get(customer_return_id=r.pk)
    refused(lambda: w.receive(1, rec=again), R9.STATE_NOT_ALLOWED)
    assert again.pk not in {x["qc_release_id"] for x in stock_reads.list_receivable_releases(w.wo.caller)}


def test_a_receipt_needs_an_active_storage(w: Shop) -> None:
    refused(lambda: w.receive(1, loc=w.q), R9.LOCATION_IN_QUARANTINE)
    f9.step(w.b, w.wm.user, "RETIRED")
    refused(lambda: w.receive(1, loc=w.b), R9.STATE_NOT_ALLOWED)


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("counted_qty", 0, R9.INVALID),
        ("counted_qty", None, R9.REQUIRED),
        ("counted_qty", "3", R9.INVALID),
        ("final_count", None, R9.REQUIRED),
        ("final_count", 1, R9.INVALID),
        ("location_id", "x", R9.INVALID),
        ("qc_release_id", None, R9.REQUIRED),
    ],
)
def test_the_shape_of_a_receipt(w: Shop, field: str, value: Any, reason: R9) -> None:
    given = {**w.receipt(3), field: value}
    exc = refused(lambda: w.call(receipts.post_receipt, w.wo, **given), reason)
    assert exc.errors[0].field == field


def test_unknown_release_and_location_are_404(w: Shop) -> None:
    for field in ("qc_release_id", "location_id"):
        given = {**w.receipt(3), field: uuid.uuid4()}
        refused(lambda g=given: w.call(receipts.post_receipt, w.wo, **g), code="NOT_FOUND")  # type: ignore[misc]


def test_a_final_count_that_is_short_opens_one_discrepancy(w: Shop) -> None:
    w.receive(4)
    out = w.do(receipts.post_receipt, w.wo2, **w.receipt(3, final=True))
    d = FgReceiptDiscrepancy.objects.get()
    assert (d.released_qty, d.counted_qty, d.counted_by_id, d.state) == (10, 7, w.wo2.pk, "OPEN")
    (e,) = events("fg.discrepancy.opened")
    assert e.payload["id"] == str(d.pk) and e.payload["state"] == "OPEN"
    assert stock_reads.get_receipt(w.wo.caller, out.id)["state"] == "DISCREPANCY"
    w.receive(1, final=True)  # still short: the open one stays, with the numbers of its opening
    d.refresh_from_db()
    assert FgReceiptDiscrepancy.objects.count() == 1 and d.counted_qty == 7


# ======================================================================================== Rahkaran number
def test_the_document_number_is_recorded_once(w: Shop) -> None:
    r = w.receive(6)
    out = w.do(receipts.match_receipt_document, w.wo2, r, erp_document_ref="  SYN-77  ")
    r.refresh_from_db()
    assert (r.erp_document_ref, r.erp_matched_by_id, out.state) == ("SYN-77", w.wo2.pk, "ERP_MATCHED")
    assert r.erp_matched_at is not None
    assert "SYN-77" not in str(events("fg.receipt.document_matched")[0].payload)
    match = receipts.match_receipt_document
    refused(lambda: w.call(match, w.wo, r, erp_document_ref="SYN-78"), R9.STATE_NOT_ALLOWED)


@pytest.mark.parametrize(("ref", "reason"), [("", R9.REQUIRED), (None, R9.REQUIRED), ("x" * 65, R9.INVALID)])
def test_the_document_number_is_a_text(w: Shop, ref: Any, reason: R9) -> None:
    r = w.receive(6)
    refused(lambda: w.call(receipts.match_receipt_document, w.wo, r, erp_document_ref=ref), reason)


# ======================================================================================== discrepancy
def test_a_discrepancy_is_answered_by_somebody_who_did_not_count(w: Shop) -> None:
    f9.location()
    w.receive(2, w.all)
    d = w.short(5)
    given = {"resolution": "CONFIRMED_MISSING", "reason": NOTE}
    resolve = receipts.resolve_discrepancy
    refused(lambda: w.call(resolve, w.all, d, **given), R9.APPROVER_IS_MAKER)  # counted another receipt of it
    out = w.do(resolve, w.wm, d, **given)
    d.refresh_from_db()
    assert (d.state, d.resolution, d.reason, d.resolved_by_id) == (
        "RESOLVED",
        "CONFIRMED_MISSING",
        NOTE,
        w.wm.pk,
    )
    assert out.state == "RESOLVED" and w.on_hand(w.a) == 7  # it moves no stock
    assert events("fg.discrepancy.resolved")[0].payload["state"] == "RESOLVED"
    refused(lambda: w.call(resolve, w.wm2, d, **given), R9.STATE_NOT_ALLOWED)


def test_found_goods_are_received_first(w: Shop) -> None:
    d = w.short(7)
    found = {"resolution": "GOODS_FOUND", "reason": NOTE}
    refused(lambda: w.call(receipts.resolve_discrepancy, w.wm, d, **found), R9.GOODS_NOT_RECEIVED)
    w.receive(3)
    w.do(receipts.resolve_discrepancy, w.wm, d, **found)
    assert w.on_hand(w.a) == 10


@pytest.mark.parametrize(
    ("resolution", "why", "reason"),
    [
        ("RECEIPT_RETURNED", NOTE, R9.INVALID),  # the system's own answer
        ("LOST", NOTE, R9.INVALID),
        (None, NOTE, R9.REQUIRED),
        ("RECOUNTED", "", R9.REQUIRED),
    ],
)
def test_the_answer_of_a_discrepancy(w: Shop, resolution: Any, why: str, reason: R9) -> None:
    d = w.short()
    refused(lambda: w.call(receipts.resolve_discrepancy, w.wm, d, resolution=resolution, reason=why), reason)


# ======================================================================================== move
def test_goods_move_and_the_sum_stays(w: Shop) -> None:
    w.receive(10)
    out = w.do(stock.move_stock, w.wo, **w.moving(4, w.a, w.b))
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (6, 4)
    (e,) = events("fg.stock.moved")
    assert e.payload == {
        "id": str(out.id),
        "qc_release_id": str(w.rec.pk),
        "serial_id": str(w.rec.serial_id),
        "kind": "MOVE",
        "from_location_id": str(w.a.pk),
        "to_location_id": str(w.b.pk),
    }
    posted = stock_reads.get_posting(w.wo.caller, "moveFgStock", out.id)
    assert [(x["kind"], x["qty"], x["reason"]) for x in posted["entries"]] == [("MOVE", 4, NOTE)]
    refused(lambda: stock_reads.get_posting(w.nobody.caller, "moveFgStock", out.id), code="ACCESS_DENIED")
    refused(lambda: stock_reads.get_posting(w.wo.caller, "moveFgStock", uuid.uuid4()), code="NOT_FOUND")


def test_only_what_lies_there_and_is_not_picked_moves(w: Shop) -> None:
    w.receive(10)
    refused(lambda: w.move(11, w.a, w.b), R9.STOCK_NOT_AVAILABLE)
    refused(lambda: w.move(1, w.b, w.a), R9.STOCK_NOT_AVAILABLE)
    dl = f9.document_for(w.goods.line, 8)
    f9.pick_all(f9.matched_shipment(w.goods.line, 8, dl), w.rec, w.a)
    refused(lambda: w.move(3, w.a, w.b), R9.STOCK_NOT_AVAILABLE)
    w.move(2, w.a, w.b)
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (8, 2)


def test_quarantine_is_left_only_while_the_release_is_active(w: Shop) -> None:
    w.receive(10)
    w.move(3, w.a, w.q)
    held = p8.hold(w.rec)
    w.move(2, w.a, w.q)  # into quarantine is always possible
    w.move(1, w.a, w.b)  # and between storages; held goods stay counted
    refused(lambda: w.move(1, w.q, w.a), R9.QC_HOLD_ACTIVE)
    p8.lift(held)
    w.move(5, w.q, w.a)
    assert (w.on_hand(w.a), w.on_hand(w.b), w.on_hand(w.q)) == (9, 1, 0)


def test_the_targets_and_the_serial_of_a_move(w: Shop) -> None:
    w.receive(10)
    other = f9.order_lines()[0].serial_id
    move = stock.move_stock
    refused(lambda: w.call(move, w.wo, **w.moving(1, w.a, w.b, serial_id=other)), R9.INVALID)
    refused(lambda: w.move(1, w.a, w.a), R9.INVALID)
    refused(lambda: w.call(move, w.wo, **w.moving(1, w.a, w.b, reason=None)), R9.REQUIRED)
    refused(lambda: w.call(move, w.wo, **w.moving(0, w.a, w.b)), R9.INVALID)
    f9.step(w.b, w.wm.user, "RETIRED")
    refused(lambda: w.move(1, w.a, w.b), R9.STATE_NOT_ALLOWED)
    for field in ("qc_release_id", "from_location_id", "to_location_id"):
        given = w.moving(1, w.a, w.q, **{field: uuid.uuid4()})
        refused(lambda g=given: w.call(move, w.wo, **g), code="NOT_FOUND")  # type: ignore[misc]


# ======================================================================================== blocked goods
def _blocked(w: Shop, qty: int = 3, kind: str = "SCRAP") -> QualityBlockedGoodsDisposition:
    w.receive(10)
    b: QualityBlockedGoodsDisposition = p8.blocked(p8.hold(w.rec), qty, kind)
    p8.settle()
    return b


def _issue(w: Shop, b: Any, qty: int, who: Any = None, loc: Any = None) -> Any:
    given = {"qc_disposition_id": b.pk, "location_id": (loc or w.a).pk, "qty": qty}
    return w.call(stock.issue_blocked_stock, who or w.wo, **given)


@pytest.mark.parametrize("kind", ["REWORK", "SCRAP"])
def test_blocked_goods_leave_in_parts_and_production_gets_exactly_them(w: Shop, kind: str) -> None:
    b = _blocked(w, 3, kind)
    first = w.do(stock.issue_blocked_stock, w.wo, qc_disposition_id=b.pk, location_id=w.a.pk, qty=2)
    b.refresh_from_db()
    assert (b.state, b.issued_quantity, w.on_hand(w.a), first.state) == ("OPEN", 2, 8, f"ISSUE_{kind}")
    refused(lambda: _issue(w, b, 2), R9.DISPOSITION_QTY_EXCEEDED)
    _issue(w, b, 1)
    b.refresh_from_db()
    assert (b.state, b.issued_quantity, w.on_hand(w.a)) == ("ISSUED", 3, 7)
    refused(lambda: _issue(w, b, 1), R9.STATE_NOT_ALLOWED)
    made = WorkBatch.objects.filter(source_kind="STORE_BLOCKED", source_id=b.pk)
    assert sorted(made.values_list("planned_qty", flat=True)) == [1, 2]
    assert entries(blocked_disposition=b) == [(f"ISSUE_{kind}", 2), (f"ISSUE_{kind}", 1)]
    e = events("fg.stock.issued_blocked")[0]
    assert (e.payload["qc_disposition_id"], e.payload["kind"]) == (str(b.pk), f"ISSUE_{kind}")
    assert set(e.payload) == {
        "id", "qc_release_id", "serial_id", "kind", "qc_disposition_id", "from_location_id",
    }  # fmt: skip


def test_blocked_goods_leave_only_from_where_they_are(w: Shop) -> None:
    b = _blocked(w)
    refused(lambda: _issue(w, b, 1, loc=w.b), R9.STOCK_NOT_AVAILABLE)
    refused(lambda: _issue(w, b, 0), R9.INVALID)
    ghost = {"qc_disposition_id": uuid.uuid4(), "location_id": w.a.pk, "qty": 1}
    refused(lambda: w.call(stock.issue_blocked_stock, w.wo, **ghost), code="NOT_FOUND")


def test_an_ended_decision_is_not_posted_out(w: Shop) -> None:
    b = _blocked(w)
    _issue(w, b, 1)
    b.refresh_from_db()
    f9.step(b, w.wm.user, "ENDED", ended_by=w.wm.user, ended_at=Now(), end_reason=NOTE)
    refused(lambda: _issue(w, b, 1), R9.STATE_NOT_ALLOWED)


def test_the_right_to_hand_over_is_needed_too(w: Shop) -> None:
    """Production asks for it (notes s.34). Matrix 8.1 gives it to the planned roles of this command."""
    product = RolePermission.objects.filter(permission_id=HAND_OVER).exclude(role__matrix_version="99.0")
    assert {"warehouse_officer", "warehouse_manager"} <= set(product.values_list("role__code", flat=True))
    b = _blocked(w)
    with connection.cursor() as cur:  # TEST-ONLY: the role loses the right
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER USER")
        RolePermission.objects.filter(permission_id=HAND_OVER, role__code="warehouse_officer").delete()
    refused(lambda: _issue(w, b, 1), code="ACCESS_DENIED")


# ======================================================================================== counts
def test_a_count_is_blind_and_posts_its_difference_with_a_reason(w: Shop) -> None:
    w.receive(10)
    started = w.do(counts.start_count, w.wo, location_id=w.a.pk)
    c = FgCount.objects.get(pk=started.id)
    assert c.count_no.startswith("FC-") and c.created_by_id == w.wo.pk
    w.do(counts.record_count_line, w.wo2, c, **w.line(8))
    seen = stock_reads.get_count(w.wo2.caller, c.pk)
    assert [(x["counted_qty"], x["expected_qty"]) for x in seen["lines"]] == [(8, None)]
    assert seen["uncounted_release_ids"] is None
    w.do(counts.submit_count, w.wo2, c)
    seen = stock_reads.get_count(w.wo2.caller, c.pk)
    assert [(x["counted_qty"], x["expected_qty"]) for x in seen["lines"]] == [(8, 10)]
    assert seen["uncounted_release_ids"] == [] and w.on_hand(w.a) == 10  # nothing is posted yet
    refused(lambda: w.call(counts.approve_count, w.wm, c), R9.REQUIRED)
    w.do(counts.approve_count, w.wm, c, reason=NOTE)
    assert w.on_hand(w.a) == 8 and entries(count_line__count=c) == [("COUNT_OUT", 2)]
    c.refresh_from_db()
    assert (c.state, c.decided_by_id, c.decision_reason) == ("APPROVED", w.wm.pk, NOTE)
    (e,) = events("fg.stock.adjusted")
    assert set(e.payload) == {"id", "count_id", "location_id"} and e.payload["count_id"] == str(c.pk)
    told = audit("fg.stock.adjust")
    assert told.reason == NOTE and told.after == {"differences": {str(w.rec.pk): -2}}
    kinds = ["started", "line_recorded", "submitted", "approved"]
    assert [x.event_type for x in events(*[f"fg.count.{k}" for k in kinds])] == [
        f"fg.count.{k}" for k in kinds
    ]


def test_a_count_without_a_difference_needs_no_reason(w: Shop) -> None:
    w.receive(10)
    c = w.counted(10)
    w.do(counts.approve_count, w.wm, c)
    assert not events("fg.stock.adjusted") and entries(count_line__count=c) == []


def test_nobody_who_had_a_hand_in_the_count_decides(w: Shop) -> None:
    w.receive(10)
    starter, counter, submitter = (holder("warehouse_officer", "warehouse_manager") for _ in range(3))
    c = FgCount.objects.get(pk=w.call(counts.start_count, starter, location_id=w.a.pk).id)
    w.call(counts.record_count_line, counter, c, **w.line(9))
    c.refresh_from_db()
    w.call(counts.submit_count, submitter, c)
    c.refresh_from_db()
    for who in (starter, counter, submitter):
        for fn in (counts.approve_count, counts.reject_count):
            refused(lambda f=fn, x=who: w.call(f, x, c, reason=NOTE), R9.APPROVER_IS_MAKER)  # type: ignore[misc]
    w.call(counts.approve_count, w.wm, c, reason=NOTE)


def test_a_rejected_count_posts_nothing(w: Shop) -> None:
    w.receive(10)
    c = w.counted(8)
    refused(lambda: w.call(counts.reject_count, w.wm, c, reason=""), R9.REQUIRED)
    w.do(counts.reject_count, w.wm, c, reason=NOTE)
    assert w.on_hand(w.a) == 10
    c.refresh_from_db()
    refused(lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.STATE_NOT_ALLOWED)


def test_who_started_a_count_by_mistake_cancels_it_before_the_first_line(w: Shop) -> None:
    w.receive(10)
    c = w.count()
    for reason, code in ((None, R9.REQUIRED), ("", R9.REQUIRED), ("xx", R9.REQUIRED)):
        refused(lambda r=reason: w.call(counts.cancel_count, w.wo, c, reason=r), code)  # type: ignore[misc]
    for who in (w.wo2, w.all):  # the same right, another person
        refused(lambda x=who: w.call(counts.cancel_count, x, c, reason=NOTE), R9.STATE_NOT_ALLOWED)  # type: ignore[misc]
    before = FgStockLedgerEntry.objects.count()
    w.do(counts.cancel_count, w.wo, c, reason=NOTE)
    c.refresh_from_db()
    assert (c.state, c.cancelled_by_id, c.cancel_reason) == ("CANCELLED", w.wo.pk, NOTE)
    assert c.cancelled_at and c.submitted_by_id is c.decided_by_id is None
    assert FgStockLedgerEntry.objects.count() == before and w.on_hand(w.a) == 10
    (e,) = events("fg.count.cancelled")
    assert e.payload == {"id": str(c.pk), "location_id": str(w.a.pk), "state": "CANCELLED"}
    told = audit("fg.count.cancel")
    assert (told.before, told.after, told.reason) == ({"state": "OPEN"}, {"state": "CANCELLED"}, NOTE)
    for who, fn, given in (  # the state is final
        (w.wo, counts.cancel_count, {"reason": NOTE}),
        (w.wo, counts.record_count_line, w.line(9)),
        (w.wm, counts.reject_count, {"reason": NOTE}),
    ):
        refused(lambda x=who, f=fn, g=given: w.call(f, x, c, **g), R9.STATE_NOT_ALLOWED)  # type: ignore[misc]
    refused(lambda: w.call(counts.submit_count, w.wo, c), R9.STATE_NOT_ALLOWED)
    w.correct_stock(8)  # the place is free
    assert w.on_hand(w.a) == 8


def test_a_count_with_a_line_takes_the_normal_way(w: Shop) -> None:
    w.receive(10)
    c = w.count()
    w.do(counts.record_count_line, w.wo2, c, **w.line(0))  # also a line that says: nothing found
    refused(lambda: w.call(counts.cancel_count, w.wo, c, reason=NOTE), R9.STATE_NOT_ALLOWED)
    w.do(counts.submit_count, w.wo, c)
    refused(lambda: w.call(counts.cancel_count, w.wo, c, reason=NOTE), R9.STATE_NOT_ALLOWED)
    w.do(counts.reject_count, w.wm, c, reason=NOTE)
    assert FgCount.objects.get().state == "REJECTED" and w.on_hand(w.a) == 10


def test_lines_are_written_only_while_open_and_corrected_by_their_counter(w: Shop) -> None:
    w.receive(10)
    c = w.count()
    refused(lambda: w.call(counts.submit_count, w.wo, c), R9.COUNT_EMPTY)
    refused(lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.STATE_NOT_ALLOWED)
    w.do(counts.record_count_line, w.wo2, c, **w.line(8))
    refused(lambda: w.call(counts.record_count_line, w.wo, c, **w.line(9)), R9.STATE_NOT_ALLOWED)
    w.do(counts.record_count_line, w.wo2, c, **w.line(0))  # nothing found is an answer
    assert audit("fg.count.record_line").before == {"state": "OPEN", "counted_qty": 8}
    assert FgCountLine.objects.get(count=c).counted_qty == 0
    w.call(counts.submit_count, w.wo, c)
    c.refresh_from_db()
    refused(lambda: w.call(counts.record_count_line, w.wo2, c, **w.line(8)), R9.STATE_NOT_ALLOWED)
    refused(lambda: w.call(counts.submit_count, w.wo2, c), R9.STATE_NOT_ALLOWED)


def test_the_shape_of_a_count_line(w: Shop) -> None:
    c = w.count()
    for over, reason in (
        ({"counted_qty": -1}, R9.INVALID),
        ({"counted_qty": None}, R9.REQUIRED),
        ({"serial_id": uuid.uuid4()}, R9.INVALID),
    ):
        given = {**w.line(1), **over}
        refused(lambda g=given: w.call(counts.record_count_line, w.wo, c, **g), reason)  # type: ignore[misc]
    ghost = {**w.line(1), "qc_release_id": uuid.uuid4()}
    refused(lambda: w.call(counts.record_count_line, w.wo, c, **ghost), code="NOT_FOUND")


def test_a_count_has_at_most_the_lines_of_the_contract(w: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    assert SCHEMAS["FgCount"]["properties"]["lines"]["maxItems"] == counts.MAX_COUNT_LINES
    monkeypatch.setattr(counts, "MAX_COUNT_LINES", 0)
    c = w.count()
    refused(lambda: w.call(counts.record_count_line, w.wo, c, **w.line(1)), R9.INVALID)


def test_goods_that_nobody_counted_are_named_and_not_posted(w: Shop) -> None:
    second = w.release(4)
    w.receive(10)
    w.receive(4, rec=second)
    c = w.count()
    w.call(counts.record_count_line, w.wo2, c, **w.line(10))
    c.refresh_from_db()
    out = w.do(counts.submit_count, w.wo2, c)
    assert out.warnings == ("STOCK_NOT_COUNTED",)
    assert stock_reads.get_count(w.wm.caller, c.pk)["uncounted_release_ids"] == [second.pk]
    w.call(counts.approve_count, w.wm, c)
    assert w.on_hand(w.a, second) == 4
    assert stock_reads.get_count(w.wm.caller, c.pk)["uncounted_release_ids"] is None


def test_a_count_is_stale_when_the_stock_changed(w: Shop) -> None:
    w.receive(10)
    c = w.counted(8)
    w.move(1, w.a, w.b)
    refused(lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.COUNT_STALE)
    w.call(counts.reject_count, w.wm, c, reason=NOTE)


def test_a_surplus_only_puts_back_what_a_count_took_out(w: Shop) -> None:
    w.receive(8)
    c = w.counted(9)  # one piece that nobody received
    refused(lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.COUNT_SURPLUS_NOT_RECEIVED)
    w.call(counts.reject_count, w.wm, c, reason=NOTE)
    w.correct_stock(6)
    w.correct_stock(7)
    assert w.on_hand(w.a) == 7
    c = w.counted(9)
    refused(lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.COUNT_SURPLUS_NOT_RECEIVED)
    w.call(counts.reject_count, w.wm, c, reason=NOTE)
    w.correct_stock(8)
    assert w.on_hand(w.a) == 8


def test_picked_goods_are_not_counted_away(w: Shop) -> None:
    w.receive(10)
    dl = f9.document_for(w.goods.line, 8)
    f9.pick_all(f9.matched_shipment(w.goods.line, 8, dl), w.rec, w.a)
    c = w.counted(7)
    refused(lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.STOCK_NOT_AVAILABLE)
    w.call(counts.reject_count, w.wm, c, reason=NOTE)
    w.correct_stock(8)


def test_only_an_active_location_is_counted(w: Shop) -> None:
    f9.step(w.b, w.wm.user, "RETIRED")
    refused(lambda: w.call(counts.start_count, w.wo, location_id=w.b.pk), R9.STATE_NOT_ALLOWED)
    refused(lambda: w.call(counts.start_count, w.wo, location_id=uuid.uuid4()), code="NOT_FOUND")


# ======================================================================================== location
def test_a_location_with_goods_is_not_retired(w: Shop) -> None:
    w.receive(3)
    retire = {"status": "RETIRED"}
    refused(lambda: w.call(locations.update_location, w.wm, w.a, **retire), R9.LOCATION_NOT_EMPTY)
    w.call(locations.update_location, w.wm, w.a, name_fa="انبار ساختگی")
    w.move(3, w.a, w.b)
    w.a.refresh_from_db()
    w.do(locations.update_location, w.wm, w.a, **retire)
    assert FgLocation.objects.get(pk=w.a.pk).status == "RETIRED"


# ======================================================================================== permission, key,
# version
def _made(w: Shop) -> dict[str, tuple[Any, ...]]:
    """One record per command that takes one."""
    d = w.short(9)
    c = w.counted(9)
    return {
        "matchReceiptDocument": (FgReceipt.objects.get(),),
        "resolveFgDiscrepancy": (d,),
        "recordFgCountLine": (c,),
        "submitFgCount": (c,),
        "cancelFgCount": (c,),
        "approveFgCount": (c,),
        "rejectFgCount": (c,),
    }


def _arguments(fn: Any) -> dict[str, Any]:
    names = inspect.signature(fn).parameters
    return {p: None for p in names if p not in ("caller", "idempotency_key", "request_id")}


def test_the_permission_is_asked_first_and_the_scope_before_the_record(w: Shop) -> None:
    for fn in STOCK_COMMANDS.values():
        blank = _arguments(fn)
        for who, code in ((w.nobody, "ACCESS_DENIED"), (w.unit, "NOT_FOUND")):
            refused(
                lambda f=fn, b=blank, x=who: f(x.caller, **b, idempotency_key=None),  # type: ignore[misc]
                code=code,
            )


def test_roles_are_those_of_the_contract(w: Shop) -> None:
    """The officer counts and moves, the manager decides, and neither can do the other's part."""
    decide = {"resolveFgDiscrepancy", "approveFgCount", "rejectFgCount"}
    for name, fn in STOCK_COMMANDS.items():
        who = w.wo if name in decide else w.wm
        blank = _arguments(fn)
        refused(
            lambda f=fn, b=blank, x=who: f(x.caller, **b, idempotency_key=None),  # type: ignore[misc]
            code="ACCESS_DENIED",
        )


def test_the_deciding_commands_ask_for_a_fresh_second_factor(w: Shop) -> None:
    tired = holder("warehouse_officer", "warehouse_manager", mfa=False)
    made = _made(w)
    for name in ("resolveFgDiscrepancy", "approveFgCount", "rejectFgCount"):
        fn = STOCK_COMMANDS[name]
        blank = {k: None for k in _arguments(fn)}
        refused(
            lambda f=fn, b=blank: f(tired.caller, **b, idempotency_key=uuid.uuid4()),  # type: ignore[misc]
            code="MFA_REQUIRED",
        )
    assert made


def test_key_and_version_are_required(w: Shop) -> None:
    made = _made(w)
    for name, fn in STOCK_COMMANDS.items():
        blank = _arguments(fn)
        refused(
            lambda f=fn, b=blank: f(w.all.caller, **b, idempotency_key=None),  # type: ignore[misc]
            code="IDEMPOTENCY_KEY_REQUIRED",
        )
        if name not in made:
            continue
        given = {**_good(w, name)}
        obj = made[name][0]
        for version, code in ((None, "PRECONDITION_REQUIRED"), (99, "VERSION_CONFLICT")):
            refused(
                lambda f=fn, g=given, v=version, o=obj: w.call(f, w.all, o, **g, expected_version=v),  # type: ignore[misc]
                code=code,
            )


def _good(w: Shop, name: str) -> dict[str, Any]:
    return {
        "matchReceiptDocument": {"erp_document_ref": "SYN-1"},
        "resolveFgDiscrepancy": {"resolution": "RECOUNTED", "reason": NOTE},
        "recordFgCountLine": w.line(1),
        "submitFgCount": {},
        "cancelFgCount": {"reason": NOTE},
        "approveFgCount": {"reason": NOTE},
        "rejectFgCount": {"reason": NOTE},
    }[name]


def test_nobody_holds_these_permissions_in_the_product() -> None:
    new = {"fg.receipt.post", "fg.receipt.match_document", "fg.discrepancy.resolve", "fg.stock.move"}
    new |= {"fg.stock.issue_blocked", "fg.count.manage", "fg.count.approve"}
    assert not Permission.objects.filter(action__in=new).exists()
    assert not RolePermission.objects.filter(permission_id__in=new).exists()
    someone = holder("warehouse_officer", "warehouse_manager", "owner_admin")
    for fn in STOCK_COMMANDS.values():
        refused(
            lambda f=fn: f(someone.caller, **_arguments(f), idempotency_key=uuid.uuid4()),  # type: ignore[misc]
            code="ACCESS_DENIED",
        )


# ======================================================================================== the guard behind
def test_the_database_guard_refuses_with_the_same_reason(w: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    """The check of the engine is switched off; the rule of 0904 still speaks, with a reason and never a
    500."""
    w.receive(10)
    with monkeypatch.context() as m:
        m.setattr(stock, "_there", lambda *_a: None)
        refused(lambda: w.move(11, w.a, w.b), R9.STOCK_NOT_AVAILABLE, GUARD)
    with monkeypatch.context() as m:
        m.setattr(counts, "_checked", lambda *_a: None)
        c = w.counted(11)
        refused(
            lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.COUNT_SURPLUS_NOT_RECEIVED, GUARD
        )
        w.move(1, w.a, w.b)
        refused(lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE), R9.COUNT_STALE, GUARD)
        w.call(counts.reject_count, w.wm, c, reason=NOTE)
    with monkeypatch.context() as m:
        c = w.count()
        w.call(counts.record_count_line, w.wo, c, **w.line(9))
        m.setattr(counts, "FgCountLine", SimpleNamespace(objects=FgCountLine.objects.none()))
        refused(lambda: w.call(counts.cancel_count, w.wo, c, reason=NOTE), R9.STATE_NOT_ALLOWED, GUARD)
    held = p8.hold(w.rec)
    w.move(1, w.a, w.q)
    with monkeypatch.context() as m:
        m.setattr(stock, "release_state", lambda *_a: None)
        refused(lambda: w.move(1, w.q, w.a), R9.QC_HOLD_ACTIVE, GUARD)
    b = p8.blocked(held, 1)
    with monkeypatch.context() as m:
        m.setattr(stock, "Sum", lambda _f: Sum("qty") * 0)
        _issue(w, b, 1)
        b.refresh_from_db()
        assert b.state == "ISSUED"


# ======================================================================================== reads
def _reads(w: Shop, receipt: FgReceipt, count: FgCount) -> dict[str, Any]:
    r = stock_reads
    return {
        "listReceivableReleases": r.list_receivable_releases,
        "listFgReceipts": r.list_receipts,
        "getFgReceipt": lambda c: r.get_receipt(c, receipt.pk),
        "listFgDiscrepancies": r.list_discrepancies,
        "listFgStock": r.list_stock,
        "listFgLedger": r.list_ledger,
        "listFgCounts": r.list_counts,
        "getFgCount": lambda c: r.get_count(c, count.pk),
    }


SCHEMA_OF = {
    "listReceivableReleases": "ReceivableRelease",
    "listFgReceipts": "FgReceipt",
    "getFgReceipt": "FgReceipt",
    "listFgDiscrepancies": "FgDiscrepancy",
    "listFgStock": "FgStockRow",
    "listFgLedger": "FgLedgerEntry",
    "listFgCounts": "FgCount",
    "getFgCount": "FgCount",
}


def test_reads_have_the_shape_of_the_contract_and_keep_the_scope(w: Shop) -> None:
    w.short(7)
    receipt, c = FgReceipt.objects.get(), w.counted(7)
    for name, read in _reads(w, receipt, c).items():
        refused(lambda r=read: r(w.nobody.caller), code="ACCESS_DENIED")  # type: ignore[misc]
        got = read(w.co.caller)
        view = got[0] if name.startswith("list") else got
        assert set(view) == engine_fields(SCHEMAS[SCHEMA_OF[name]]), name
        assert view["row_version"] >= 1 if "row_version" in view else True
        if name.startswith("list"):
            assert read(w.unit.caller) == [], name
        else:
            refused(lambda r=read: r(w.unit.caller), code="NOT_FOUND")  # type: ignore[misc]
    line = stock_reads.get_count(w.co.caller, c.pk)["lines"][0]
    assert set(line) == engine_fields(SCHEMAS["FgCountLine"])
    summary = stock_reads.get_summary(w.co.caller)
    assert set(summary) == engine_fields(SCHEMAS["FgSummary"])
    refused(lambda: stock_reads.get_summary(w.nobody.caller), code="ACCESS_DENIED")
    empty = stock_reads.get_summary(w.unit.caller)
    assert {v for k, v in empty.items() if k != "as_of"} == {0}


def test_filters_of_the_lists(w: Shop) -> None:
    w.receive(6)
    w.receive(1, loc=w.b)
    r, me = stock_reads, w.wo.caller
    serial, other = w.rec.serial_id, uuid.uuid4()
    for read, n in (
        (r.list_receipts, 2),
        (r.list_stock, 2),
        (r.list_ledger, 2),
        (r.list_receivable_releases, 1),
    ):
        assert (len(read(me, serial_id=serial)), read(me, serial_id=other)) == (n, [])
        assert len(read(me, limit=1)) == 1 and read(me, offset=n) == []
        refused(lambda f=read: f(me, serial_id="x"), R9.INVALID)  # type: ignore[misc]
        refused(lambda f=read: f(me, limit=101), R9.INVALID)  # type: ignore[misc]
    assert [x["on_hand_qty"] for x in r.list_stock(me, location_id=w.b.pk)] == [1]
    assert r.list_receipts(me, state="ERP_MATCHED") == []
    refused(lambda: r.list_receipts(me, state="LOST"), R9.INVALID)


def test_the_state_of_a_receipt_is_derived(w: Shop) -> None:
    r = w.receive(6)
    me = w.wo.caller

    def state() -> str:
        got = stock_reads.get_receipt(me, r.pk)["state"]
        assert [x["receipt_id"] for x in stock_reads.list_receipts(me, state=got)][-1] == r.pk
        return str(got)

    assert state() == "RECEIVED"
    w.call(receipts.match_receipt_document, w.wo, r, erp_document_ref="SYN-1")
    assert state() == "ERP_MATCHED"
    w.receive(1, final=True)
    assert state() == "DISCREPANCY"  # an open discrepancy wins over the document
    d = FgReceiptDiscrepancy.objects.get()
    w.call(receipts.resolve_discrepancy, w.wm, d, resolution="CONFIRMED_MISSING", reason=NOTE)
    assert state() == "ERP_MATCHED"
    f9.send_receipt_back(w.goods, r, by=w.wm.user)
    assert state() == "RETURNED"


def test_what_can_be_received(w: Shop) -> None:
    second = w.release(4)
    w.receive(6)
    me = w.wo.caller

    def seen() -> dict[Any, tuple[int, int, int, str]]:
        keys = ("released_qty", "received_qty", "receivable_qty", "release_state")
        return {
            x["qc_release_id"]: tuple(x[k] for k in keys) for x in stock_reads.list_receivable_releases(me)
        }

    assert seen() == {w.rec.pk: (10, 6, 4, "ACTIVE"), second.pk: (4, 0, 4, "ACTIVE")}
    assert stock_reads.get_summary(me)["receivable_qty"] == 8
    p8.hold(second)
    assert seen()[second.pk] == (4, 0, 0, "ON_HOLD")  # shown, not receivable
    assert stock_reads.get_summary(me)["receivable_qty"] == 4
    w.receive(4)
    assert set(seen()) == {second.pk}


def _row(w: Shop, loc: FgLocation) -> tuple[int, list[str]]:
    (x,) = stock_reads.list_stock(w.wo.caller, location_id=loc.pk)
    return x["dispatchable_qty"], x["blocked_reasons"]


def test_what_may_leave_and_why_not(w: Shop) -> None:
    w.receive(10)
    w.move(2, w.a, w.q)
    assert (_row(w, w.a), _row(w, w.q)) == ((8, []), (0, ["LOCATION_IN_QUARANTINE"]))
    assert stock_reads.get_summary(w.wo.caller)["dispatchable_qty"] == 8
    held = p8.hold(w.rec)
    assert _row(w, w.a) == (0, ["QC_HOLD_ACTIVE"])
    assert stock_reads.get_summary(w.wo.caller)["dispatchable_qty"] == 0
    p8.lift(held)
    dl = f9.document_for(w.goods.line, 5)
    f9.pick_all(f9.matched_shipment(w.goods.line, 5, dl), w.rec, w.a)
    assert _row(w, w.a) == (3, []) and stock_reads.get_summary(w.wo.caller)["dispatchable_qty"] == 3


def test_facts_of_other_phases_keep_goods_here(w: Shop) -> None:
    """Facts that the owner of the table would refuse here are written past its triggers (TEST-ONLY)."""
    w.receive(10)
    order = CustomerOrder.objects.filter(pk=w.goods.line.order_id)
    line = CustomerOrderLine.objects.filter(pk=w.goods.line.pk)
    serial = Serial.objects.filter(pk=w.rec.serial_id)
    cases: list[tuple[Any, dict[str, Any], str]] = [
        (order, {"required_quality_requirement": None}, "GRADE_NOT_ELIGIBLE"),
        (serial, {"status": "CLOSED"}, "SERIAL_NOT_SHIPPABLE"),
        (order, {"status": "CLOSED"}, "SERIAL_NOT_SHIPPABLE"),
        (line, {"status": "CANCELLED", "cancel_reason": NOTE}, "SERIAL_NOT_SHIPPABLE"),
    ]
    for rows, change, reason in cases:
        before = rows.values(*change).get()
        _triggers_off(rows.model._meta.db_table)
        rows.update(**change)
        assert _row(w, w.a) == (0, [reason]), change
        assert stock_reads.get_summary(w.wo.caller)["dispatchable_qty"] == 0
        rows.update(**before)
    assert _row(w, w.a) == (10, [])
    f9.unreceived_alone(w.goods, FgReceipt.objects.get().pk)  # only a gap of the guards (REV-0977)
    assert _row(w, w.a) == (0, ["STOCK_NOT_AVAILABLE"])


def test_goods_under_a_return_are_shown_and_do_not_leave(w: Shop) -> None:
    w.receive(10)
    r = f9.send_receipt_back(w.goods, FgReceipt.objects.get(), by=w.wm.user)
    f9.count_back(r, 10, by=w.wo2.user)
    rows = [x for x in stock_reads.list_stock(w.wo.caller) if x["return_id"]]
    assert [(x["return_id"], x["qc_release_id"], x["on_hand_qty"]) for x in rows] == [(r.pk, None, 10)]
    assert (rows[0]["dispatchable_qty"], rows[0]["blocked_reasons"]) == (0, ["RETURN_NOT_REINSPECTED"])
    assert stock_reads.get_summary(w.wo.caller)["total_receipts"] == 0  # sent back: no receipt any more


def test_the_summary(w: Shop) -> None:
    r = w.receive(6)
    w.receive(1, final=True)
    w.call(receipts.match_receipt_document, w.wo, r, erp_document_ref="SYN-1")
    got = stock_reads.get_summary(w.wo.caller)
    as_of = got.pop("as_of")
    assert got == {
        "receivable_qty": 3,
        "dispatchable_qty": 7,
        "open_discrepancies": 1,
        "receipts_today": 2,
        "matched_receipts": 1,
        "total_receipts": 2,
    }
    start, now = stock_reads._today()
    assert as_of <= now and now - start < timedelta(days=1)
    assert start.utcoffset() == timedelta(hours=3, minutes=30)  # the day of Tehran


# ======================================================================================== golden sums
def test_golden_sums_of_a_whole_path(w: Shop) -> None:
    """Released 10 + 4. Every step is a command; the balances are the exact sums of the ledger at every
    point."""
    second = w.release(4)
    steps = [
        (lambda: w.receive(6), (6, 0, 0, 0)),
        (lambda: w.receive(3, final=True), (9, 0, 0, 0)),
        (lambda: w.receive(4, rec=second, loc=w.b), (9, 0, 0, 4)),
        (lambda: w.move(2, w.a, w.b), (7, 2, 0, 4)),
        (lambda: w.correct_stock(6), (6, 2, 0, 4)),
        (lambda: w.move(1, w.b, w.q), (6, 1, 1, 4)),
        (lambda: w.correct_stock(7), (7, 1, 1, 4)),
        (lambda: w.receive(1), (8, 1, 1, 4)),
    ]
    for no, (act, expected) in enumerate(steps):
        act()  # type: ignore[no-untyped-call]
        got = (w.on_hand(w.a), w.on_hand(w.b), w.on_hand(w.q), w.on_hand(w.b, second))
        assert got == expected, no
        for b in FgStockBalance.objects.all():
            mine = FgStockLedgerEntry.objects.filter(qc_release=b.qc_release_id)
            into = mine.filter(to_location=b.location_id).aggregate(s=Sum("qty"))["s"] or 0
            out = mine.filter(from_location=b.location_id).aggregate(s=Sum("qty"))["s"] or 0
            assert b.on_hand_qty == into - out
    booked = FgReceiptMirror.objects.filter(reversal_id=None).aggregate(s=Sum("qty"))["s"]
    received = FgReceipt.objects.aggregate(s=Sum("counted_qty"))["s"]
    assert booked == received == 14 == sum(got)
    assert stock_reads.get_summary(w.wo.caller)["dispatchable_qty"] == 13  # one lies in quarantine


# ======================================================================================== ports
def test_the_store_answers_production(w: Shop) -> None:
    assert ports.receipt_rights() == ports.ReceiptRights("fg.receipt.post", "fg.receipt.return")
    w.receive(10)
    dl = f9.document_for(w.goods.line, 6)
    sh = f9.pick_all(f9.matched_shipment(w.goods.line, 6, dl), w.rec, w.a)
    f9.depart(sh)
    f9.deliver(sh, received=6)
    r = f9.authorize("AFTER_ACCEPTANCE", f9.sh_lines(sh)[0], 3)
    assert ports.customer_return(r.pk) is None  # authorised, not counted
    f9.count_back(r, 2)
    assert ports.customer_return(r.pk) == ports.CustomerReturn(r.pk, w.rec.serial_id, 2)
    assert ports.customer_return(uuid.uuid4()) is None


def test_the_port_waits_for_the_integration(w: Shop) -> None:
    """Without it a receipt is refused as a whole. ``connect`` changes nothing but its own port."""
    quality = ports._connected.quality
    with ports.connected(ports.Ports(quality=quality)):
        exc = refused(lambda: w.receive(1), code="STATE_TRANSITION_NOT_ALLOWED")
        assert codes(exc) == ["INTERFACE_NOT_CONNECTED"]
        production_port.connect()
        assert isinstance(ports._connected.finished_goods, production_port.FinishedGoodsOfProduction)
        assert ports._connected.quality is quality
        w.receive(1)


def test_a_wrong_receipt_is_no_customer_return(w: Shop) -> None:
    w.receive(10)
    r = f9.send_receipt_back(w.goods, FgReceipt.objects.get(), by=w.wm.user)
    f9.count_back(r, 10, by=w.wo2.user)
    assert ports.customer_return(r.pk) is None


def test_free_in_store_for_quality(w: Shop) -> None:
    assert partners.free_in_store(w.rec.pk) == 0 == partners.free_in_store(uuid.uuid4())
    w.receive(10)
    dl = f9.document_for(w.goods.line, 6)
    sh = f9.pick_all(f9.matched_shipment(w.goods.line, 4, dl), w.rec, w.a)
    assert partners.free_in_store(w.rec.pk) == 6
    f9.depart(sh)  # without a permit: Quality alone does not see this
    assert partners.free_in_store(w.rec.pk) == 6
    b = p8.blocked(p8.hold(w.rec), 2)
    assert partners.free_in_store(w.rec.pk) == 4
    _issue(w, b, 2)
    assert partners.free_in_store(w.rec.pk) == 4 and w.on_hand(w.a) == 4


def test_every_update_of_the_ledger_is_refused(w: Shop) -> None:
    w.receive(1)
    with connection.cursor() as cur, pytest.raises(Exception, match="append"):
        cur.execute("UPDATE fg_stock_ledger SET qty = 2")
