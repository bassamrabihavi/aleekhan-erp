"""PHASE_09 / 09.3 part B, second half (work-ahead): pick, departure, delivery, returns and the closeout on
the test database, no HTTP. Commands go through ``World.do``: audit and event written, person named, replay
without a second effect, every changed argument 422. QC decides through the services of PHASE_08, so rework
and scrap reach Production. SYNTHETIC values only."""

from __future__ import annotations

import inspect
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.engine_fixtures import caller, give_role
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.dispatch import partners
from platform_core.dispatch.commands import DELIVERY_PERMISSION, Outcome
from platform_core.dispatch.delivery_models import (
    DispatchDeliveryProof,
    DispatchPick,
    DispatchReturn,
    DispatchReturnOutcome,
    DispatchSerialCloseout,
)
from platform_core.dispatch.models import (
    DispatchSalesDocument,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
)
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import (
    deliveries,
    delivery_reads,
    documents,
    reads,
    receipts,
    returns,
    shipments,
    stock,
    stock_reads,
)
from platform_core.dispatch.stock_models import (
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError, NotFound
from platform_core.identity.models import Permission, RolePermission
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.product_identity.models import Serial
from platform_core.production.models import FgReceiptMirror, WorkBatch
from platform_core.quality import product_models as q
from platform_core.quality.services import returns as quality_returns

from . import openapi_contract as oc
from .phase09_delivery_world import DELIVERY_COMMANDS, DELIVERY_READS, Depot, depot
from .phase09_world import GUARD, NOTE, YEAR, codes, engine_fields, pairs, permission, refused
from .test_api_contract_planned_phase09 import by_id, fragment
from .test_phase09_delivery_schema import _triggers_off, undone

pytestmark = pytest.mark.django_db
SCHEMAS = fragment()["components"]["schemas"]
NAME = "سارا رضایی"  # SYNTHETIC receiver


@pytest.fixture
def w() -> Depot:
    return depot()


def events(prefix: str = "dispatch.") -> list[str]:
    rows = OutboxEvent.objects.filter(event_type__startswith=prefix).order_by("created_at", "pk")
    return list(rows.values_list("event_type", flat=True))


def audit(action: str) -> Any:
    return AuditEvent.objects.filter(action=action).latest("occurred_at")


def line_of(sh: Any) -> DispatchShipmentLine:
    (sl,) = f9.sh_lines(sh)
    return sl


def results(sh: Any) -> tuple[int, int, int]:
    sl = line_of(sh)
    return sl.received_qty, sl.refused_qty, sl.lost_qty


def left(w: Depot) -> int:
    """What departures took out of the stock."""
    return FgStockLedgerEntry.objects.filter(kind="DISPATCH").aggregate(s=Sum("qty"))["s"] or 0


# ====================================================================== the Gate story
def test_golden_the_gate_story(w: Depot) -> None:
    """10 ordered: 3 leave, then 7 = closed, although nothing is confirmed (DEC-020). A repeated document and
    a repeated departure message post nothing. Refused, scrapped and sent back goods open the serial again;
    what replaces them closes it. Quantities: in transit, delivered, outstanding, open returns."""
    dl = w.document(w.ln, 10, no="SYN-GATE")
    three = w.pick(w.plan(3, dl))
    assert w.quantities() == (0, 0, 10, 0) and w.on_hand(w.a) == 10  # picked goods are still here
    key, version = uuid.uuid4(), three.row_version
    message = {"left_at": db_now().isoformat(), "idempotency_key": key, "expected_version": version}
    first = w.call(deliveries.dispatch_shipment, w.wo, three, **message)
    assert (w.quantities(), w.history(), left(w)) == ((3, 0, 7, 0), [], 3)

    # the same departure message again, with the same key, with a new key and with a new version
    again = w.call(deliveries.dispatch_shipment, w.wo, three, **message)
    assert again.replayed and again.as_body() == first.as_body()
    other = {**message, "idempotency_key": uuid.uuid4()}
    refused(lambda: w.call(deliveries.dispatch_shipment, w.wo, three, **other), code="VERSION_CONFLICT")
    refused(lambda: w.depart(three), R9.STATE_NOT_ALLOWED)
    # the same document again
    same = documents.enter_sales_document(
        w.co2.caller, fiscal_year=YEAR, document_no="SYN-GATE", customer_id=w.ln.order.customer_id,
        lines=[{"line_no": 1, "serial_id": w.rec.serial_id, "qty": 10}], idempotency_key=uuid.uuid4(),
    )  # fmt: skip
    assert same.unchanged and same.id == dl.sales_document_id
    assert left(w) == 3 and events().count("dispatch.shipment.dispatched") == 1

    seven = w.plan(7, dl)
    held = p8.hold(w.rec)  # QC holds the goods before the pick ...
    refused(lambda: w.pick(seven), R9.QC_HOLD_ACTIVE)
    p8.lift(held)
    w.pick(seven)
    held = p8.hold(w.rec)  # ... and between the pick and the departure
    refused(lambda: w.depart(seven), R9.QC_HOLD_ACTIVE)
    p8.lift(held)
    w.depart(seven)
    assert (w.quantities(), w.history(), left(w)) == ((10, 0, 0, 0), [("CLOSE", "DISPATCHED")], 10)
    assert reads.list_open_commitments(w.wo.caller) == []
    refused(lambda: w.shipment((w.ln, 1)), R9.SHIP_EXCEEDS_ORDER)

    steps: list[tuple[str, Callable[[], Any], tuple[int, int, int, int], tuple[str, str] | None]] = [
        ("1 of 3 refused", lambda: w.deliver(three, 2, 1), (7, 2, 1, 1), ("REOPEN", "GOODS_REFUSED")),
        ("it came back", lambda: w.count_in(w.refusal(), 1), (7, 2, 1, 1), None),
        ("QC: rework", lambda: w.judged(w.refusal(), ("REWORK", 1, w.rec)), (7, 2, 1, 1), None),
        ("posted", lambda: w.close(w.refusal()), (7, 2, 1, 0), None),
        ("a replacement leaves", lambda: w.gone(1, w.document(w.ln, 1), (spare, w.b, 1)), (8, 2, 0, 0),
         ("CLOSE", "DISPATCHED")),
        ("7 accepted", lambda: w.deliver(seven, 7), (1, 9, 0, 0), None),
        ("2 come back", lambda: back.append(w.back(seven, 2)), (1, 9, 0, 1), ("REOPEN", "RETURN_OPENED")),
        ("counted", lambda: w.count_in(back[0], 2), (1, 7, 2, 1), None),
        ("QC: one good, one scrap",
         lambda: w.judged(back[0], ("RELEASED", 1, w.rec), ("SCRAP", 1, w.rec)), (1, 7, 2, 1), None),
        ("posted", lambda: w.close(back[0]), (1, 7, 2, 0), None),
        ("the good one again", lambda: w.gone(1, more, (w.new_release(back[0]), w.a, 1)), (2, 7, 1, 0), None),
        ("a new one", lambda: w.gone(1, more, (spare, w.b, 1)), (3, 7, 0, 0), ("CLOSE", "DISPATCHED")),
    ]  # fmt: skip
    spare, back = w.release(2), []  # type: ignore[var-annotated]
    w.receive(2, rec=spare, loc=w.b)
    more = w.document(w.ln, 2)
    history = [("CLOSE", "DISPATCHED")]
    for name, act, quantities, row in steps:
        act()
        history += [row] if row else []
        assert (w.quantities(), w.history()) == (quantities, history), name
        w.balances_are_exact()
    w.reconcile(three)
    w.reconcile(seven)
    assert (w.on_hand(w.a), w.on_hand(w.b), w.on_hand(w.q)) == (0, 0, 0) and left(w) == 13
    serial = [e for e in events("dispatch.serial.") if not e.endswith("delivered")]
    assert serial == [f"dispatch.serial.{'closed' if a == 'CLOSE' else 'reopened'}" for a, _cause in history]


# ====================================================================== the status of PHASE_02
def _status(w: Depot) -> str:
    return str(delivery_reads.get_serial_closeout(w.wo.caller, w.rec.serial_id)["serial_status"])


def test_the_serial_follows_and_its_replacement_leaves(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    three = w.gone(3, dl)
    assert _status(w) == "PARTIALLY_DELIVERED"
    w.gone(7, dl)
    assert _status(w) == "CLOSED"
    w.deliver(three, 2, 1)
    assert _status(w) == "PARTIALLY_DELIVERED"
    r = w.count_in(w.refusal(), 1)
    w.judged(r, ("RELEASED", 1, w.rec))
    w.close(r)
    w.gone(1, w.document(w.ln, 1), (w.new_release(r), w.a, 1))
    assert _status(w) == "CLOSED"


def test_a_command_that_forgets_the_serial_is_refused_at_its_commit(
    w: Depot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Why REOPEN must put the status back: C9-14. The database asks for it, not only the services."""
    dl = w.document(w.ln, 10)
    three = w.gone(3, dl)
    w.gone(7, dl)
    p8.settle()
    monkeypatch.setattr(partners, "serial_delivery", lambda *_a: None)
    with pytest.raises(AleekhanError, match="ck_dispatch_serial_status_follows"):
        w.deliver(three, 2, 1)
    three.refresh_from_db()
    assert _status(w) == "CLOSED" and w.quantities() == (10, 0, 0, 0)


# ====================================================================== pick
def test_a_pick_takes_goods_from_several_places(w: Depot) -> None:
    w.move(4, w.a, w.b)
    sh = w.plan(7)
    lines = w.goods_for(sh, (w.rec, w.a, 5), (w.rec, w.b, 2))
    out = w.do(deliveries.pick_shipment, w.wo, sh, lines=lines)
    assert out.state == "PICKED" and events()[-1] == "dispatch.shipment.picked"
    assert sum(p["qty"] for p in audit("dispatch.shipment.pick").after["picks"]) == 7
    view = reads.get_shipment(w.wo.caller, sh.pk)["lines"][0]
    assert view["actual_grades"] == ["A+"] and sorted(p["qty"] for p in view["picks"]) == [2, 5]
    assert w.on_hand(w.a) + w.on_hand(w.b) == 10
    assert sum(FgStockBalance.objects.values_list("picked_qty", flat=True)) == 7


@pytest.mark.parametrize("command", [shipments.reopen_shipment_draft, shipments.cancel_shipment])
def test_a_picked_shipment_gives_its_goods_free(w: Depot, command: Any) -> None:
    dl = w.document(w.ln, 10)
    sh = w.pick(w.plan(10, dl))
    other = w.shipment
    refused(lambda: other((w.ln, 1)), R9.SHIP_EXCEEDS_ORDER)
    out = w.do(command, w.wo, sh, reason=NOTE)
    assert out.state in ("DRAFT", "CANCELLED")
    assert not DispatchPick.objects.filter(freed_at=None).exists() and f9.drawn(dl) == 0
    assert partners.free_in_store(w.rec.pk) == 10
    if out.state == "CANCELLED":
        w.gone(10, dl)


def _bad_picks(w: Depot, sl: Any) -> list[tuple[Any, R9]]:
    good = {"qc_release_id": w.rec.pk, "location_id": w.a.pk, "qty": sl.qty}
    line = {"shipment_line_id": sl.pk, "picks": [good]}
    return [
        (None, R9.REQUIRED),
        ([], R9.REQUIRED),
        ([{**line, "picks": []}], R9.REQUIRED),
        ([{**line, "picks": [{**good, "qty": sl.qty - 1}]}], R9.PICK_INCOMPLETE),
        ([{**line, "picks": [{**good, "qty": sl.qty + 1}]}], R9.PICK_INCOMPLETE),
        ([{**line, "picks": [{**good, "qty": 0}]}], R9.INVALID),
        ([{**line, "picks": [{**good, "qty": True}]}], R9.INVALID),
        ([{**line, "picks": [good, good]}], R9.INVALID),
        ([{**line, "picks": [good] * 51}], R9.INVALID),
        ([{**line, "picks": [{**good, "grade": "A+"}]}], R9.INVALID),
        ([line, line], R9.INVALID),
        ([line, {**line, "shipment_line_id": uuid.uuid4()}], R9.INVALID),
    ]


def test_the_shape_of_a_pick(w: Depot) -> None:
    sh = w.plan(3)
    for lines, reason in _bad_picks(w, line_of(sh)):
        refused(lambda x=lines: w.call(deliveries.pick_shipment, w.wo, sh, lines=x), reason)  # type: ignore[misc]
    for rec, loc in ((uuid.uuid4(), w.a.pk), (w.rec.pk, uuid.uuid4())):
        picks = [{"qc_release_id": rec, "location_id": loc, "qty": 3}]
        lines = [{"shipment_line_id": line_of(sh).pk, "picks": picks}]
        refused(lambda x=lines: w.call(deliveries.pick_shipment, w.wo, sh, lines=x), code="NOT_FOUND")  # type: ignore[misc]


def test_only_goods_that_are_here_and_free_are_picked(w: Depot) -> None:
    w.move(4, w.a, w.b)
    w.move(1, w.b, w.q)
    dl = w.document(w.ln, 10)
    sh = w.plan(6, dl)
    refused(lambda: w.pick(sh, (w.rec, w.b, 6)), R9.STOCK_NOT_AVAILABLE)
    refused(lambda: w.pick(sh, (w.rec, w.a, 5), (w.rec, w.q, 1)), R9.LOCATION_IN_QUARANTINE)
    first = w.pick(w.plan(4, dl))
    refused(lambda: w.pick(sh), R9.STOCK_NOT_AVAILABLE)  # 6 lie in a, 4 of them are picked
    w.call(shipments.cancel_shipment, w.wo, first, reason=NOTE)
    w.pick(sh)


def test_goods_for_rework_or_scrap_are_not_picked(w: Depot) -> None:
    held = p8.hold(w.rec)
    p8.blocked(held, 4)
    sh = w.plan(7)
    refused(lambda: w.pick(sh), R9.QC_HOLD_ACTIVE)
    # the hold cannot be lifted while the decision is open; the quantity counts on its own (past PHASE_08)
    _triggers_off("quality_release_record")
    _triggers_off("dispatch_pick")
    q.QualityReleaseRecord.objects.filter(pk=w.rec.pk).update(state="ACTIVE")
    refused(lambda: w.pick(sh), R9.STOCK_NOT_AVAILABLE)


def test_goods_of_another_serial_are_not_given_away(w: Depot) -> None:
    other = p8.Goods(grades=w.goods.grades)
    f9.shippable(other)
    rec, loc = f9.in_store(other, other.released(3))
    sh = w.plan(3)
    refused(lambda: w.pick(sh, (rec, loc, 3)), R9.INVALID)


def _facts(w: Depot) -> list[tuple[Any, dict[str, Any], R9]]:
    order = CustomerOrder.objects.filter(pk=w.ln.order_id)
    line = CustomerOrderLine.objects.filter(pk=w.ln.pk)
    release = q.QualityReleaseRecord.objects.filter(pk=w.rec.pk)
    withdrawn = {
        "state": "WITHDRAWN",
        "withdrawn_by": w.wm.user,
        "withdrawn_at": db_now(),
        "withdrawal_reason": NOTE,
    }
    on_hold = {"status_before_hold": "RELEASED_TO_PLAN", "hold_reason": NOTE}
    return [
        (order, {"status": "ON_HOLD", **on_hold}, R9.ORDER_ON_HOLD),
        (order, {"status": "CLOSED"}, R9.SERIAL_NOT_SHIPPABLE),
        (order, {"required_quality_requirement": None}, R9.GRADE_NOT_ELIGIBLE),
        (order, {"required_quality_requirement": "SYN-UNKNOWN"}, R9.GRADE_NOT_ELIGIBLE),
        (line, {"status": "CANCELLED", "cancel_reason": NOTE}, R9.SERIAL_NOT_SHIPPABLE),
        (line, {"quantity": 2}, R9.SHIP_EXCEEDS_ORDER),
        (Serial.objects.filter(pk=w.rec.serial_id), {"status": "CLOSED"}, R9.SERIAL_NOT_SHIPPABLE),
        (release, withdrawn, R9.QC_RELEASE_NOT_ACTIVE),
        (DispatchSalesDocument.objects.all(), {"state": "CONFLICT"}, R9.SALES_DOCUMENT_NOT_VALID),
    ]  # fmt: skip


def test_pick_and_departure_ask_the_same_facts(w: Depot) -> None:
    """INV-09-04: whatever became untrue between plan, pick and departure stops the goods, and the read shows
    the same reason. Facts of other phases are written past their guards (TEST-ONLY)."""
    sh = w.plan(3)

    def each(act: Callable[[], Any]) -> None:
        for rows, change, reason in _facts(w):
            before = rows.values(*change).get()
            _triggers_off(rows.model._meta.db_table)
            rows.update(**change)
            refused(act, reason)
            got = reads.check_shipment_eligibility(w.wo.caller, sh.pk)
            assert reason in [f["reason"] for f in got["findings"]] and not got["eligible"], change
            rows.update(**before)

    each(lambda: w.pick(sh))
    w.pick(sh)
    each(lambda: w.depart(sh))
    w.depart(sh)


# ====================================================================== departure
def test_the_day_of_a_departure_is_that_of_tehran(monkeypatch: pytest.MonkeyPatch) -> None:
    """Midnight in Tehran is 20:30 UTC."""
    sh = DispatchShipment(document_matched_at=datetime(2030, 1, 1, tzinfo=UTC))

    def entered(at: datetime, now: datetime) -> None:
        monkeypatch.setattr(deliveries, "db_now", lambda: now)
        deliveries._departure_time(sh, at, None)

    def utc(day: int, hour: int, minute: int) -> datetime:
        return datetime(2030, 1, day, hour, minute, tzinfo=UTC)

    entered(utc(1, 20, 35), utc(2, 20, 25))  # one day of Tehran, two of UTC
    refused(lambda: entered(utc(1, 20, 20), utc(1, 20, 40)), R9.REQUIRED)  # one of UTC, two of Tehran


def test_a_departure_takes_the_goods_out_and_says_so_once(w: Depot) -> None:
    sh = w.pick(w.plan(10))
    out = w.do(deliveries.dispatch_shipment, w.wo, sh, left_at=db_now().isoformat())
    assert out.state == "DISPATCHED" and out.warnings == ("RAHKARAN_RECEIPT_MISSING",)
    assert (sh.dispatched_by_id, sh.late_entry_reason) == (w.wo.pk, None)
    (entry,) = FgStockLedgerEntry.objects.filter(kind="DISPATCH")
    assert (entry.qty, entry.recorded_by_id, entry.shipment_line_id) == (10, w.wo.pk, line_of(sh).pk)
    assert w.on_hand(w.a) == 0 and events()[-3:] == [
        "dispatch.shipment.dispatched",
        "dispatch.serial.delivered",
        "dispatch.serial.closed",
    ]
    assert audit("dispatch.serial.close").after == {"seq": 1, "cause": "DISPATCHED"}


def test_a_known_rahkaran_receipt_gives_no_warning(w: Depot) -> None:
    w.call(receipts.match_receipt_document, w.wo, FgReceipt.objects.get(), erp_document_ref="SYN-1")
    sh = w.pick(w.plan(2))
    assert reads.check_shipment_eligibility(w.wo.caller, sh.pk)["warnings"] == []
    out = w.call(deliveries.dispatch_shipment, w.wo, sh, left_at=db_now().isoformat())
    assert out.warnings == ()


@pytest.mark.parametrize("value", ["2030-01-01T10:00:00", "2030-13-01T10:00:00Z", "", 5])
def test_the_time_of_a_departure_has_an_offset(w: Depot, value: Any) -> None:
    sh = w.pick(w.plan(1))
    refused(lambda: w.depart(sh, left_at=value), R9.INVALID)


def test_a_departure_keeps_its_real_time(w: Depot) -> None:
    """REV-0974, REV-0979: not before the match, not in the future, and another day needs a reason."""
    sh = w.pick(w.plan(1))
    now = db_now()
    refused(lambda: w.depart(sh, left_at=None), R9.REQUIRED)
    refused(lambda: w.depart(sh, left_at=(now + timedelta(minutes=5)).isoformat()), R9.INVALID)
    refused(lambda: w.depart(sh, left_at=(now - timedelta(days=3)).isoformat()), R9.INVALID)
    _triggers_off("dispatch_shipment")
    type(sh).objects.filter(pk=sh.pk).update(document_matched_at=now - timedelta(days=9))
    p8.settle()
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE dispatch_shipment ENABLE TRIGGER USER")
    late = (now - timedelta(days=2)).isoformat()
    exc = refused(lambda: w.depart(sh, left_at=late), R9.REQUIRED)
    assert [e.field for e in exc.errors] == ["late_entry_reason"]
    refused(lambda: w.depart(sh, left_at=late, late_entry_reason="  "), R9.REQUIRED)
    w.do(deliveries.dispatch_shipment, w.wo, sh, left_at=late, late_entry_reason=NOTE)
    assert sh.dispatched_at == now - timedelta(days=2) and sh.late_entry_reason == NOTE
    assert audit("dispatch.shipment.dispatch").reason == NOTE
    assert reads.get_shipment(w.wo.caller, sh.pk)["late_entry_reason"] == NOTE


def test_nothing_departs_that_is_not_picked(w: Depot) -> None:
    sh = w.plan(1)
    refused(lambda: w.depart(sh), R9.STATE_NOT_ALLOWED)
    gone = w.gone(2)
    refused(lambda: w.call(shipments.reopen_shipment_draft, w.wo, gone, reason=NOTE), R9.STATE_NOT_ALLOWED)


# ====================================================================== deviation permit
def _lower_grade(w: Depot, qty: int = 5, *, of: int = 5) -> Any:
    rec = w.goods.released(qty, "A", w.goods.permit("A", of))
    w.goods.tell(rec.disposition)
    w.receive(qty, rec=rec, loc=w.b)
    return rec


def test_a_lower_grade_leaves_only_under_its_permit(w: Depot) -> None:
    rec = _lower_grade(w)
    sh = w.gone(4, None, (rec, w.b, 4))
    (use,) = q.QualityDeviationPermitUse.objects.all()
    assert (use.quantity, use.entry_kind, use.shipment_line_id, use.release_record_id) == (
        4, "USE", line_of(sh).pk, rec.pk,
    )  # fmt: skip
    # a departure recorded by mistake gives the pieces back to the permit
    r = w.count_in(w.back(sh, 2, "DISPATCH_ENTRY_ERROR"), 2)
    w.judged(r, ("RELEASED", 2, rec))
    w.close(r)
    given = q.QualityDeviationPermitUse.objects.get(entry_kind="GIVE_BACK")
    assert given.quantity == 2


def test_an_ended_permit_stops_pick_and_departure(w: Depot) -> None:
    rec = _lower_grade(w)
    sh = w.plan(4)
    picked = w.pick(w.plan(1), (rec, w.b, 1))
    _triggers_off("quality_deviation_permit")
    of = type(rec.deviation_permit).objects.filter(pk=rec.deviation_permit_id)
    of.update(valid_to=db_now() - timedelta(hours=1))
    refused(lambda: w.pick(sh, (rec, w.b, 4)), R9.GRADE_NOT_ELIGIBLE)
    refused(lambda: w.depart(picked), R9.GRADE_NOT_ELIGIBLE)
    assert not q.QualityDeviationPermitUse.objects.exists()


def test_a_refusal_of_quality_at_the_use_becomes_ours(w: Depot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Another command was faster than our check: the reason of Quality is translated, nothing is written."""
    rec = _lower_grade(w)
    sh = w.pick(w.plan(4), (rec, w.b, 4))
    _triggers_off("dispatch_shipment")
    _triggers_off("quality_deviation_permit")
    of = type(rec.deviation_permit).objects.filter(pk=rec.deviation_permit_id)
    of.update(valid_to=db_now() - timedelta(hours=1))
    monkeypatch.setattr(deliveries, "_refuse_goods", lambda *_a: None)
    refused(lambda: w.depart(sh), R9.GRADE_NOT_ELIGIBLE)


# ====================================================================== customer receipt
def test_what_the_customer_received_grows_and_nothing_waits_for_it(w: Depot) -> None:
    sh = w.gone(10)
    out = w.do(deliveries.confirm_customer_receipt, w.co, sh, **w.said(sh, 4))
    assert out.state == "DISPATCHED" and w.quantities() == (6, 4, 0, 0)
    w.do(deliveries.confirm_customer_receipt, w.wo, sh, **w.said(sh, 10))
    assert sh.state == "CUSTOMER_RECEIVED" and w.quantities() == (0, 10, 0, 0)
    assert events("dispatch.shipment.")[-2:] == [
        "dispatch.shipment.delivery_recorded",
        "dispatch.shipment.customer_received",
    ]
    assert DispatchDeliveryProof.objects.filter(superseded_at=None).count() == 1
    assert w.history() == [("CLOSE", "DISPATCHED")]
    w.reconcile(sh)
    assert sh.state == "RECONCILED"


def test_refused_and_lost_goods_are_owed_again(w: Depot) -> None:
    sh = w.gone(10)
    w.do(deliveries.confirm_customer_receipt, w.co, sh, **w.said(sh, 5, 2, 1))
    assert (sh.state, w.quantities()) == ("RETURN_PENDING", (2, 5, 3, 1))
    r = w.refusal()
    assert (r.qty, r.state, r.reason, r.authorized_by_id) == (2, "AUTHORIZED", "REFUSED_BY_CUSTOMER", w.co.pk)
    assert w.history()[-1] == ("REOPEN", "GOODS_REFUSED")
    w.deliver(sh, 6, 3, 1)  # one more refusal gets a return of its own
    assert w.refusal().qty == 1 and w.quantities() == (0, 6, 4, 2)
    refused(lambda: w.reconcile(sh), R9.SHIPMENT_HAS_OPEN_RETURN)
    for one in DispatchReturn.objects.all():
        w.count_in(one, 0)
    assert w.reconcile(sh).state == "RECONCILED"


def test_a_loss_alone_opens_the_serial(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 9, 0, 1)
    assert (sh.state, w.history()[-1]) == ("RETURN_PENDING", ("REOPEN", "GOODS_LOST"))
    assert w.reconcile(sh).state == "RECONCILED"
    assert reads.list_open_commitments(w.wo.caller)[0]["quantities"]["outstanding_qty"] == 1


def test_the_totals_of_a_delivery(w: Depot) -> None:
    sh = w.gone(10)
    refused(lambda: w.deliver(sh, 8, 2, 1), R9.RECEIPT_QTY_MISMATCH)
    w.deliver(sh, 5, 1)
    for lower in ((4, 1), (5, 0)):
        refused(lambda t=lower: w.deliver(sh, *t), R9.RECEIPT_QTY_MISMATCH)  # type: ignore[misc]
    given = w.said(sh, 6, 1)
    for change, reason in (
        ({"received_on": None}, R9.REQUIRED),
        ({"received_on": "2030-1-1"}, R9.INVALID),
        ({"received_on": (db_now() + timedelta(days=2)).date().isoformat()}, R9.INVALID),
        ({"received_on": (db_now() - timedelta(days=2)).date().isoformat()}, R9.INVALID),
        ({"lines": []}, R9.REQUIRED),
        ({"lines": [*given["lines"], *given["lines"]]}, R9.INVALID),
        ({"lines": [{**given["lines"][0], "shipment_line_id": uuid.uuid4()}]}, R9.INVALID),
        ({"lines": [{**given["lines"][0], "lost_qty": -1}]}, R9.INVALID),
        ({"receiver_name": ""}, R9.REQUIRED),
        ({"receiver_name": "x" * 101}, R9.INVALID),
    ):
        body = {**given, **change}
        refused(lambda b=body: w.call(deliveries.confirm_customer_receipt, w.co, sh, **b), reason)  # type: ignore[misc]
    early = w.plan(1, w.document(w.ln, 1))
    refused(lambda: w.deliver(early, 1), R9.STATE_NOT_ALLOWED)


def test_the_receiver_is_stored_masked_and_named_nowhere_else(w: Depot) -> None:
    """C9-11: not in events, audit, stored answers or errors, and shown only to who records deliveries."""
    sh = w.gone(10)
    public = f8.clean_file(w.co.user, sensitivity="S1")
    refused(lambda: w.deliver(sh, 1, proof_document_revision_id=public.pk), R9.INVALID)
    file = f8.clean_file(w.co.user, sensitivity="S2")
    given = {**w.said(sh, 10), "receiver_name": NAME, "proof_document_revision_id": file.pk}
    w.do(deliveries.confirm_customer_receipt, w.co, sh, **given)
    proof = DispatchDeliveryProof.objects.get(superseded_at=None)
    assert proof.receiver_name_masked == "س*** ر***" and proof.document_revision_id == file.pk
    with connection.cursor() as cur:
        for table in ("platform_audit_event", "platform_outbox_event", "platform_idempotency_record"):
            seen_in = f"SELECT count(*) FROM {table} t WHERE t::text LIKE ANY(%s)"  # noqa: S608
            cur.execute(seen_in, [["%سارا%", "%س***%"]])
            assert cur.fetchone() == (0,), table
    seen = reads.get_shipment(w.co.caller, sh.pk)["delivery"]
    assert seen["receiver_name_masked"] == "س*** ر***" and not seen["corrected"]
    qa = holder("qa_inspector")
    assert reads.get_shipment(qa.caller, sh.pk)["delivery"]["receiver_name_masked"] is None
    assert reads.list_shipments(w.co.caller)[0]["delivery"]["receiver_name_masked"] is None


def test_the_file_is_clean_and_ones_own(w: Depot) -> None:
    sh = w.gone(10)
    file = f8.clean_file(holder("employee").user)
    for pk, code in ((uuid.uuid4(), "NOT_FOUND"), (file.pk, "NOT_FOUND")):
        refused(lambda x=pk: w.deliver(sh, 1, proof_document_revision_id=x), code=code)  # type: ignore[misc]
    refused(lambda: w.deliver(sh, 1, proof_document_revision_id="SYN"), R9.INVALID)
    unscanned = f8.clean_file(w.co.user, sensitivity="S2", clean=False)
    refused(lambda: w.deliver(sh, 1, proof_document_revision_id=unscanned.pk), R9.INVALID)


def test_nobody_answers_over_an_answer_that_he_has_not_seen(w: Depot) -> None:
    """Also when the state of the shipment stays."""
    sh = w.gone(10)
    seen = sh.row_version
    w.deliver(sh, 2)
    assert sh.state == "DISPATCHED"
    refused(lambda: w.deliver(sh, 3, expected_version=seen), code="VERSION_CONFLICT")


# ====================================================================== correction (DEC-155)
def test_the_manager_corrects_a_result_and_the_old_numbers_stay(w: Depot) -> None:
    sh = w.gone(10)
    refused(lambda: w.correct(sh, 5), R9.STATE_NOT_ALLOWED)  # nothing recorded yet
    w.deliver(sh, 7, 2, 1)
    refused(lambda: w.correct(sh, 10, who=w.co), code="ACCESS_DENIED")
    refused(lambda: w.correct(sh, 10, reason=None), R9.REQUIRED)
    out = w.do(deliveries.correct_customer_receipt, w.wm, sh, **w.said(sh, 10), reason=NOTE)
    assert out.state == "CUSTOMER_RECEIVED" and results(sh) == (10, 0, 0) and w.quantities() == (0, 10, 0, 0)
    assert w.refusal().state == "CANCELLED"
    assert w.history()[-1] == ("CLOSE", "RESULT_CORRECTED")
    old = DispatchDeliveryProof.objects.exclude(superseded_at=None).get()
    assert old.results_when_superseded is not None
    assert [(x["received_qty"], x["refused_qty"], x["lost_qty"]) for x in old.results_when_superseded] == [
        (7, 2, 1)
    ]
    row = audit("dispatch.shipment.correct_delivery")
    assert row.reason == NOTE and row.before["lines"][0]["received_qty"] == 7
    assert reads.get_shipment(w.wm.caller, sh.pk)["delivery"]["corrected"]


def test_a_correction_goes_both_ways(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    w.correct(sh, 6)
    assert (sh.state, w.quantities()) == ("DISPATCHED", (4, 6, 0, 0)) and len(w.history()) == 1
    w.correct(sh, 6, 1, 1)
    assert (sh.state, w.quantities()) == ("RETURN_PENDING", (2, 6, 2, 1))
    assert w.history()[-1] == ("REOPEN", "GOODS_REFUSED")
    w.correct(sh, 7, 0, 3)
    assert (sh.state, w.quantities()) == ("RETURN_PENDING", (0, 7, 3, 0)) and w.refusal().state == "CANCELLED"
    w.correct(sh, 7, 3, 0)
    assert (w.refusal().qty, w.quantities()) == (3, (0, 7, 3, 1))


def test_a_correction_keeps_what_is_used_already(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    sh = w.gone(10, dl)
    w.deliver(sh, 7, 2, 1)
    w.count_in(w.refusal(), 2)
    refused(lambda: w.correct(sh, 9, 1), R9.RETURN_EXCEEDS_DELIVERED)
    w.back(sh, 3)
    refused(lambda: w.correct(sh, 2, 2), R9.RETURN_EXCEEDS_DELIVERED)
    refused(lambda: w.correct(sh, 8, 3), R9.RECEIPT_QTY_MISMATCH)
    spare = w.release(3)
    w.receive(3, rec=spare, loc=w.b)
    w.gone(3, w.document(w.ln, 3), (spare, w.b, 3))
    refused(lambda: w.correct(sh, 8, 2), R9.SHIP_EXCEEDS_ORDER, GUARD)  # the lost piece is replaced


def test_after_reconciled_nothing_is_corrected(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    w.reconcile(sh)
    refused(lambda: w.correct(sh, 9), R9.STATE_NOT_ALLOWED)
    refused(lambda: w.deliver(sh, 10), R9.STATE_NOT_ALLOWED)


# ====================================================================== reconcile
def test_a_shipment_is_reconciled_when_every_piece_is_known(w: Depot) -> None:
    sh = w.gone(10)
    refused(lambda: w.reconcile(sh), R9.STATE_NOT_ALLOWED)
    w.deliver(sh, 8, 0, 1)
    refused(lambda: w.reconcile(sh), R9.RECEIPT_QTY_MISMATCH)
    w.deliver(sh, 9, 0, 1)
    assert w.do(deliveries.reconcile_shipment, w.wm, sh).state == "RECONCILED"
    assert events()[-1] == "dispatch.shipment.reconciled"


# ====================================================================== returns of a shipment
def test_accepted_goods_come_back_to_the_end(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    out = w.do(returns.authorize_return, w.co, **w.asked(sh, 4))
    r = DispatchReturn.objects.get(pk=out.id)
    sh.refresh_from_db()
    assert (sh.state, w.quantities()) == ("RETURN_PENDING", (0, 10, 0, 1))  # quantities change with the count
    assert w.history()[-1] == ("REOPEN", "RETURN_OPENED")
    w.do(returns.receive_return, w.wo, r, counted_qty=3, location_id=w.q.pk)
    assert (r.state, w.quantities(), w.on_hand(w.a)) == ("RECEIVED_IN_QUARANTINE", (0, 7, 3, 1), 0)
    (row,) = stock_reads.list_stock(w.wo.caller, location_id=w.q.pk)
    assert (row["on_hand_qty"], row["return_id"], row["dispatchable_qty"]) == (3, r.pk, 0)
    req = q.QualityReturnReinspection.objects.get(return_id=r.pk)
    assert (req.origin, req.counted_quantity, req.shipment_line_id) == ("AFTER_ACCEPTANCE", 3, line_of(sh).pk)
    refused(lambda: w.close(r, outcomes=[_part("SCRAP", 3)]), R9.RETURN_NOT_REINSPECTED)
    parts = w.judged(r, ("RELEASED", 1, w.rec), ("REWORK", 1, w.rec), ("SCRAP", 1, w.rec))
    w.do(returns.close_return, w.wo, r, outcomes=parts)
    assert (r.state, w.quantities()) == ("CLOSED", (0, 7, 3, 0))
    assert (w.on_hand(w.q), w.on_hand(w.a, w.new_release(r))) == (0, 1)
    made = WorkBatch.objects.filter(source_id=r.pk)
    assert sum(b.initial_qty for b in made) == 2 and {b.source_kind for b in made} == {"CUSTOMER_RETURN"}
    w.balances_are_exact()
    assert {o["disposition"] for o in delivery_reads.get_return(w.co.caller, r.pk)["outcomes"]} == {
        "RELEASED", "REWORK", "SCRAP",
    }  # fmt: skip
    # the fourth piece was not there: it may be authorised again
    assert w.back(sh, 1).qty == 1


def _part(kind: str, qty: int, release: Any = None, place: FgLocation | None = None) -> dict[str, Any]:
    return {
        "disposition": kind,
        "qty": qty,
        "new_qc_release_id": release and release.pk,
        "to_location_id": place and place.pk,
    }


@pytest.mark.parametrize("origin", ["REFUSED", "AFTER_ACCEPTANCE", "DISPATCH_ENTRY_ERROR"])
def test_a_count_of_zero_ends_the_return_without_quality(w: Depot, origin: str) -> None:
    dl = w.document(w.ln, 10)
    sh = w.gone(10, dl)
    if origin == "REFUSED":
        w.deliver(sh, 8, 2)
        r = w.refusal()
    else:
        w.deliver(sh, 5)
        r = w.back(sh, 2, origin)
    w.do(returns.receive_return, w.wo, r, counted_qty=0, location_id=w.q.pk)
    assert (r.state, r.counted_qty) == ("CLOSED", 0) and w.on_hand(w.q) == 0
    assert not q.QualityReturnReinspection.objects.exists() and f9.drawn(dl) == 10
    refusal = origin == "REFUSED"  # refused pieces that never arrived are still owed
    assert w.quantities() == ((0, 8, 2, 0) if refusal else (5, 5, 0, 0))
    assert w.history()[-1] == (("REOPEN", "GOODS_REFUSED") if refusal else ("CLOSE", "RETURN_CLOSED"))


def test_a_wrong_departure_and_the_same_document_again(w: Depot) -> None:
    """DEC-129: 4 of 10 never left. The count gives them back to the document, and they leave with it."""
    dl = w.document(w.ln, 10)
    sh = w.gone(10, dl)
    refused(lambda: w.back(sh, 11, "DISPATCH_ENTRY_ERROR"), R9.RETURN_EXCEEDS_DELIVERED)
    r = w.back(sh, 4, "DISPATCH_ENTRY_ERROR")
    refused(lambda: w.back(sh, 7, "DISPATCH_ENTRY_ERROR"), R9.RETURN_EXCEEDS_DELIVERED)
    assert f9.drawn(dl) == 10
    refused(lambda: w.deliver(sh, 7), R9.SHIPMENT_HAS_OPEN_RETURN)  # 4 are counted first
    w.do(returns.receive_return, w.wo, r, counted_qty=4, location_id=w.q.pk)
    assert (f9.drawn(dl), results(sh), w.quantities()) == (6, (0, 4, 0), (6, 0, 4, 1))
    w.judged(r, ("RELEASED", 4, w.rec))
    w.do(returns.close_return, w.wo, r, outcomes=w.outcomes(r))
    again = w.gone(4, dl, (w.new_release(r), w.a, 4))
    assert (f9.drawn(dl), w.quantities()) == (10, (10, 0, 0, 0))
    assert w.history()[-1] == ("CLOSE", "DISPATCHED")
    # the totals of the reads hold the counted pieces, and so do those of the requests
    refused(lambda: w.deliver(sh, 6), R9.RECEIPT_QTY_MISMATCH)
    w.deliver(sh, 6, 4)
    assert DispatchReturn.objects.count() == 1
    w.deliver(again, 4)
    w.reconcile(sh)


def test_what_can_come_back_of_a_line(w: Depot) -> None:
    sh = w.plan(5)
    refused(lambda: w.back(sh, 1), R9.STATE_NOT_ALLOWED)
    w.depart(w.pick(sh))
    refused(lambda: w.back(sh, 1), R9.RETURN_EXCEEDS_DELIVERED)
    w.deliver(sh, 5)
    refused(lambda: w.back(sh, 1, "DISPATCH_ENTRY_ERROR"), R9.RETURN_EXCEEDS_DELIVERED)
    w.back(sh, 3)
    refused(lambda: w.back(sh, 3), R9.RETURN_EXCEEDS_DELIVERED)
    good = w.asked(sh, 1)
    for change, reason in (
        ({"origin": "REFUSED"}, R9.INVALID),
        ({"origin": None}, R9.REQUIRED),
        ({"qty": 0}, R9.INVALID),
        ({"reason": "x"}, R9.REQUIRED),
    ):
        refused(lambda g={**good, **change}: w.call(returns.authorize_return, w.co, **g), reason)  # type: ignore[misc]
    unknown = {**good, "shipment_line_id": uuid.uuid4()}
    refused(lambda: w.call(returns.authorize_return, w.co, **unknown), code="NOT_FOUND")


def test_a_reconciled_shipment_still_takes_a_return(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    w.reconcile(sh)
    r = w.back(sh, 2)
    assert sh.state == "RECONCILED" and w.quantities()[3] == 1
    w.count_in(r, 0)
    assert w.history()[-1] == ("CLOSE", "RETURN_CLOSED")


def test_a_return_that_did_not_come_is_cancelled(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 5, 1)
    r = w.back(sh, 2)
    w.do(returns.cancel_return, w.co, r, reason=NOTE)
    assert r.state == "CANCELLED" and r.cancel_reason == NOTE and events()[-1] == "dispatch.return.cancelled"
    refused(lambda: w.call(returns.cancel_return, w.co, r, reason=NOTE), R9.STATE_NOT_ALLOWED)
    refused(lambda: w.call(returns.cancel_return, w.co, w.refusal(), reason=NOTE), R9.STATE_NOT_ALLOWED)
    wrong = w.back(sh, 1, "DISPATCH_ENTRY_ERROR")
    refused(lambda: w.call(returns.cancel_return, w.co, wrong, reason=NOTE), R9.STATE_NOT_ALLOWED)


def test_a_cancelled_return_closes_the_serial_again(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    w.call(returns.cancel_return, w.co, w.back(sh, 2), reason=NOTE)
    assert w.history()[-1] == ("CLOSE", "RETURN_CANCELLED")
    w.reconcile(sh)


def test_the_count_of_a_return(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    r = w.back(sh, 3)

    def count(**kw: Any) -> Any:
        given = {"counted_qty": 3, "location_id": w.q.pk, **kw}
        return w.call(returns.receive_return, w.wo, r, **given)

    refused(lambda: count(counted_qty=4), R9.RETURN_EXCEEDS_DELIVERED)
    refused(lambda: count(counted_qty=-1), R9.INVALID)
    refused(lambda: count(location_id=w.a.pk), R9.INVALID)
    refused(lambda: count(location_id=uuid.uuid4()), code="NOT_FOUND")
    f9.step(w.q, w.wm.user, "RETIRED")
    refused(count, R9.STATE_NOT_ALLOWED)
    w.q = f9.location(kind="QUARANTINE")
    w.count_in(r, 3)
    refused(lambda: w.count_in(r, 3), R9.STATE_NOT_ALLOWED)


def test_the_close_repeats_the_decision(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    r = w.count_in(w.back(sh, 3), 3)
    parts = w.judged(r, ("RELEASED", 2, w.rec), ("SCRAP", 1, w.rec))
    new = w.new_release(r)
    for wrong, reason in (
        ([], R9.REQUIRED),
        ([_part("RELEASED", 3, new, w.a)], R9.DISPOSITION_QTY_EXCEEDED),
        ([_part("RELEASED", 1, new, w.a), _part("SCRAP", 1)], R9.DISPOSITION_QTY_EXCEEDED),
        ([_part("RELEASED", 2, w.rec, w.a), _part("SCRAP", 1)], R9.DISPOSITION_QTY_EXCEEDED),
        ([_part("RELEASED", 2, new, w.a), _part("REWORK", 1)], R9.DISPOSITION_QTY_EXCEEDED),
        ([_part("RELEASED", 2, new), _part("SCRAP", 1)], R9.REQUIRED),
        ([_part("RELEASED", 2, new, w.a), _part("SCRAP", 1, None, w.a)], R9.INVALID),
        ([_part("RELEASED", 2, new, w.q), _part("SCRAP", 1)], R9.LOCATION_IN_QUARANTINE),
    ):
        refused(lambda x=wrong: w.close(r, outcomes=x), reason)  # type: ignore[misc]
    held = p8.hold(new)
    refused(lambda: w.close(r), R9.QC_HOLD_ACTIVE)
    p8.lift(held)
    # one good part may go into two places
    two = [_part("RELEASED", 1, new, w.a), _part("RELEASED", 1, new, w.b), _part("SCRAP", 1)]
    assert parts and w.close(r, outcomes=two).state == "CLOSED"
    assert (w.on_hand(w.a, new), w.on_hand(w.b, new)) == (1, 1)
    refused(lambda: w.close(r, outcomes=two), R9.STATE_NOT_ALLOWED)


def _asked(r: DispatchReturn) -> dict[str, int] | None:
    """The list that the request of the return holds at Quality."""
    given: dict[str, int] | None = q.QualityReturnReinspection.objects.get(return_id=r.pk).shipped_quantities
    return given


def _two_releases(w: Depot) -> tuple[q.QualityReleaseRecord, DispatchShipment]:
    """Seven left with one line and arrived: five under the first release, two under the second."""
    second = w.release(4)
    w.receive(4, rec=second, loc=w.b)
    sh = w.gone(7, None, (w.rec, w.a, 5), (second, w.b, 2))
    w.deliver(sh, 7)
    return second, sh


def test_the_request_says_what_left_under_each_release(w: Depot) -> None:
    """Notes section 34: the plain numbers of the line. They stay the same for every return of it, whatever
    was counted, decided or closed before; Quality subtracts at its decision."""
    second, sh = _two_releases(w)
    left = {str(w.rec.pk): 5, str(second.pk): 2}
    assert partners.shipped_with(line_of(sh).pk) == {w.rec.pk: 5, second.pk: 2}
    first = w.count_in(w.back(sh, 3), 2)
    named = q.QualityReturnNoticeRecord.objects.filter(notice__return_id=first.pk)
    assert {str(pk) for pk in named.values_list("release_record_id", flat=True)} == set(left)
    other = w.count_in(w.back(sh, 1), 1)  # nobody waits for the decision on the first one
    w.judged(first, ("SCRAP", 1, w.rec), ("SCRAP", 1, second))
    w.close(first)
    third = w.count_in(w.back(sh, 2), 2)
    assert [_asked(r) for r in (first, other, third)] == [left] * 3
    # another shipment of the same goods has its own numbers
    w.judged(other, ("RELEASED", 1, second))
    w.close(other)
    new = w.new_release(other)
    more = w.gone(1, None, (new, w.a, 1))
    w.deliver(more, 1)
    assert _asked(w.count_in(w.back(more, 1), 1)) == {str(new.pk): 1}


def test_the_list_goes_with_every_origin_of_shipped_goods_and_with_no_other(w: Depot) -> None:
    sh = w.gone(7)
    w.deliver(sh, 4, 2)
    wrong = w.count_in(w.back(sh, 1, "DISPATCH_ENTRY_ERROR"), 1)
    refused_ = w.count_in(w.refusal(), 2)
    accepted = w.count_in(w.back(sh, 4), 4)
    assert {r.origin for r in (wrong, refused_, accepted)} == {
        "DISPATCH_ENTRY_ERROR",
        "REFUSED",
        "AFTER_ACCEPTANCE",
    }
    assert [_asked(r) for r in (wrong, refused_, accepted)] == [{str(w.rec.pk): 7}] * 3
    second = w.release(4)
    receipt = w.receive(4, rec=second, loc=w.b)
    assert _asked(w.count_in(w.send_back(receipt), 4)) is None


def test_quality_decides_no_more_than_left_under_a_release(w: Depot) -> None:
    second, sh = _two_releases(w)
    r = w.count_in(w.back(sh, 3), 3)
    with pytest.raises(AleekhanError) as exc:
        w.judged(r, ("SCRAP", 3, second))
    assert codes(exc.value) == ["RETURN_QUANTITY_EXCEEDED"]
    assert not q.QualityReturnDisposition.objects.exists()


def test_the_numbers_of_a_line_stay_as_first_booked(w: Depot) -> None:
    """PHASE_08 notes section 31: it refuses a request that says another number for the same line. A wrong
    departure, a corrected result, a decision and the same goods on another line change nothing in it."""
    dl = w.document(w.ln, 10)
    second = w.release(4)
    w.receive(4, rec=second, loc=w.b)
    sh = w.gone(7, dl, (w.rec, w.a, 5), (second, w.b, 2))
    left = {w.rec.pk: 5, second.pk: 2}

    def asks(r: DispatchReturn) -> DispatchReturn:
        assert _asked(r) == {str(pk): n for pk, n in left.items()}
        assert partners.shipped_with(line_of(sh).pk) == left
        return r

    never_left = asks(w.count_in(w.back(sh, 1, "DISPATCH_ENTRY_ERROR"), 1))
    w.judged(never_left, ("RELEASED", 1, second))
    w.close(never_left)
    again = w.gone(1, dl, (w.new_release(never_left), w.a, 1))  # with a line of its own
    w.deliver(sh, 4, 2, 1)
    asks(w.count_in(w.refusal(), 1))
    w.correct(sh, 5, 2)  # the lost piece had arrived
    asks(w.count_in(w.back(sh, 1), 1))
    w.correct(sh, 3, 3, 1)  # and now a smaller number
    asks(w.count_in(w.refusal(), 1))
    asks(w.count_in(w.back(sh, 2), 2))
    assert partners.shipped_with(line_of(again).pk) == {w.new_release(never_left).pk: 1}


def _one_too_many(w: Depot) -> tuple[DispatchReturn, tuple[str, int, Any]]:
    """Two left under the second release and the first return of the line took both. The answer is another
    inspected return and a decision that gives the release a third piece."""
    second, sh = _two_releases(w)
    first, other = w.count_in(w.back(sh, 2), 2), w.count_in(w.back(sh, 1), 1)
    w.judged(first, ("SCRAP", 2, second))
    w.close(first)
    w.inspected(other)
    return other, ("SCRAP", 1, second)


def test_quality_counts_the_earlier_returns_of_the_line(w: Depot) -> None:
    """REV-1360: the numbers are gross, Quality subtracts. The goods wait for a decision that fits."""
    other, third = _one_too_many(w)
    with pytest.raises(AleekhanError) as exc:
        w.decided(other, third)
    assert codes(exc.value) == ["RETURN_QUANTITY_EXCEEDED"] and exc.value.detail != GUARD
    assert not q.QualityReturnDisposition.objects.filter(return_reinspection__return_id=other.pk).exists()
    refused(lambda: w.close(other, outcomes=[_part("SCRAP", 1)]), R9.RETURN_NOT_REINSPECTED)
    assert FgStockBalance.objects.get(goods_return=other).on_hand_qty == 1
    w.decided(other, ("SCRAP", 1, w.rec))
    assert w.close(other).state == "CLOSED"


def test_more_than_left_after_an_earlier_return_stays_in_quarantine(
    w: Depot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-0973: our own guard behind the two checks of Quality, which are switched off here (TEST-ONLY)."""
    other, third = _one_too_many(w)
    monkeypatch.setattr(quality_returns, "_within_shipped", lambda _q, _parts: None)
    with pytest.raises(AleekhanError) as exc:
        w.decided(other, third)  # their second check, in the database
    assert exc.value.detail == GUARD and codes(exc.value) == ["RETURN_QUANTITY_EXCEEDED"]
    _triggers_off("quality_return_disposition_part")
    w.decided(other, third)
    refused(lambda: w.close(other), R9.RETURN_EXCEEDS_DELIVERED, GUARD)


def test_what_quality_refuses_at_the_count_is_said_in_our_words(w: Depot) -> None:
    """Quality holds a return of the line that the store does not know (it cannot happen through our
    commands): first one that uses up the pieces, then one with another number for the line."""
    for qty, gross, reason in ((9, 10, R9.RETURN_EXCEEDS_DELIVERED), (1, 9, R9.STATE_NOT_ALLOWED)):
        with undone():
            sh = w.gone(10)
            w.deliver(sh, 10)
            r = w.back(sh, 2)
            w.plant.came_back(
                [w.rec], qty, "AFTER_ACCEPTANCE", shipped=[(w.rec.pk, gross)], line=line_of(sh).pk
            )
            refused(lambda r=r: w.count_in(r, 2), reason)  # type: ignore[misc]


def test_a_wrong_grade_is_counted_while_quality_holds_it(w: Depot) -> None:
    """The database of Quality keeps the hold until the decision (0805); behind it we refuse the count."""
    held = p8.hold(w.rec)
    out = w.call(returns.return_wrongly_graded_stock, w.wm, qc_release_id=w.rec.pk, reason=NOTE)
    r = DispatchReturn.objects.get(pk=out.id)
    with pytest.raises(IntegrityError, match="GRADED_RETURN_STILL_OPEN"):
        p8.lift(held)
    held = type(held).objects.get(pk=held.pk)
    _triggers_off("quality_product_hold")
    p8.lift(held)
    refused(lambda: w.count_in(r, 10), R9.STATE_NOT_ALLOWED)


# ====================================================================== wrong receipt
def test_a_wrong_receipt_goes_through_quarantine_and_comes_in_again(w: Depot) -> None:
    """Ten were entered, eight are there: six good, one to rework, one scrap."""
    rec = FgReceipt.objects.get()
    out = w.do(returns.return_receipt, w.wm, rec, reason=NOTE)
    r = DispatchReturn.objects.get(pk=out.id)
    assert (r.origin, r.qty, r.receipt_id, w.on_hand(w.a)) == ("RECEIPT_ENTRY_ERROR", 10, rec.pk, 0)
    mirror = FgReceiptMirror.objects.get(receipt_id=rec.pk)
    assert mirror.reversal_id == r.pk and events("fg.receipt.")[-1] == "fg.receipt.reversed"
    refused(lambda: w.send_back(rec), R9.RECEIPT_ALREADY_RETURNED)
    refused(lambda: w.count_in(r, 8, w.wm), code="ACCESS_DENIED")
    refused(lambda: w.count_in(r, 8, _also(w, "warehouse_officer")), R9.APPROVER_IS_MAKER)
    w.do(returns.receive_return, w.wo2, r, counted_qty=8, location_id=w.q.pk)
    parts = w.judged(r, ("RELEASED", 6, w.rec), ("REWORK", 1, w.rec), ("SCRAP", 1, w.rec))
    w.do(returns.close_return, w.wo, r, outcomes=parts)
    new = w.new_release(r)
    good = DispatchReturnOutcome.objects.get(disposition="RELEASED")
    again = FgReceiptMirror.objects.get(receipt_id=good.pk)  # Production books the good part again
    assert (again.qty, again.qc_release_id, again.reversal_id) == (6, new.pk, None)
    assert (w.on_hand(w.a, new), w.on_hand(w.q)) == (6, 0) and w.quantities() == (0, 0, 10, 0)
    w.gone(6, None, (new, w.a, 6))
    w.balances_are_exact()


def _also(w: Depot, role: str) -> Any:
    """The manager with one role more."""
    give_role(w.wm.user, role)
    return Who(w.wm.user, caller(w.wm.user))


def test_the_good_part_of_a_wrong_receipt_needs_the_right_to_receive(w: Depot) -> None:
    r = w.count_in(w.send_back(FgReceipt.objects.get()), 10)
    w.judged(r, ("RELEASED", 10, w.rec))
    officer = w.wo2
    with connection.cursor() as cur:  # TEST-ONLY: the role loses the right
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER USER")
        RolePermission.objects.filter(permission_id="fg.receipt.post").delete()
    refused(lambda: w.close(r, officer), code="ACCESS_DENIED")


def test_a_receipt_goes_back_only_whole_and_while_its_goods_are_here(w: Depot) -> None:
    rec = FgReceipt.objects.get()
    refused(lambda: w.send_back(rec, w.wo), code="ACCESS_DENIED")
    sh = w.pick(w.plan(1))
    refused(lambda: w.send_back(rec), R9.STOCK_NOT_AVAILABLE)  # one is picked
    w.call(shipments.cancel_shipment, w.wo, sh, reason=NOTE)
    decided = p8.blocked(p8.hold(w.rec), 1)
    refused(lambda: w.send_back(rec), R9.STOCK_NOT_AVAILABLE)  # agreed with PHASE_08
    assert not partners.blocked_pieces_gone(decided.pk)
    with pytest.raises(NotFound):
        partners.blocked_pieces_gone(uuid.uuid4())


def test_the_counter_of_a_receipt_does_not_send_it_back(w: Depot) -> None:
    second = w.release(2)
    mine = w.receive(2, w.all, rec=second, loc=w.b)
    refused(lambda: w.send_back(mine, w.all), R9.APPROVER_IS_MAKER)
    held = p8.hold(second)

    def grade(who: Any) -> Any:
        return w.call(returns.return_wrongly_graded_stock, who, qc_release_id=second.pk, reason=NOTE)

    refused(lambda: grade(w.all), R9.APPROVER_IS_MAKER)
    assert held and grade(w.wm).state == "AUTHORIZED"


def test_the_goods_of_a_blocked_decision_are_gone(w: Depot) -> None:
    """For ``endBlockedGoodsDisposition``: a piece that left before the decision cannot be posted out."""
    w.gone(7)
    decided = p8.blocked(p8.hold(w.rec), 3)
    assert not partners.blocked_pieces_gone(decided.pk)
    given = {"qc_disposition_id": decided.pk, "location_id": w.a.pk, "qty": 3}
    w.call(stock.issue_blocked_stock, w.wo, **given)
    assert partners.blocked_pieces_gone(decided.pk)


def test_an_open_decision_stops_every_receipt_of_the_release(w: Depot) -> None:
    """Agreed with PHASE_08: nobody can say whose pieces are blocked, however many others lie there."""
    second = w.release(10)
    four, _six = (w.receive(n, rec=second, loc=w.b) for n in (4, 6))
    p8.blocked(p8.hold(second), 1)
    assert partners.free_in_store(second.pk) == 9
    refused(lambda: w.send_back(four), R9.STOCK_NOT_AVAILABLE)


def test_a_receipt_is_judged_by_quantity_and_not_while_goods_wait(w: Depot) -> None:
    """Pieces cannot be told apart: two receipts of 5; what is left decides which can go back."""
    second = w.release(10)
    five, more = (w.receive(n, rec=second, loc=w.b) for n in (5, 5))
    sh = w.gone(4, None, (second, w.b, 4))
    w.deliver(sh, 4)
    r = w.count_in(w.back(sh, 1), 1)
    refused(lambda: w.send_back(five), R9.STOCK_NOT_AVAILABLE)  # one waits in a counted return
    w.judged(r, ("SCRAP", 1, second))
    w.close(r)
    w.send_back(five)
    refused(lambda: w.send_back(more), R9.STOCK_NOT_AVAILABLE)


def test_a_receipt_that_opened_a_discrepancy_takes_it_along(w: Depot) -> None:
    second = w.release(5)
    last = w.receive(3, rec=second, loc=w.b, final=True)
    d = FgReceiptDiscrepancy.objects.get(qc_release=second)
    w.send_back(last)
    d.refresh_from_db()
    assert (d.state, d.resolution, d.resolved_by_id) == ("RESOLVED", "RECEIPT_RETURNED", w.wm.pk)
    assert events("fg.discrepancy.")[-1] == "fg.discrepancy.resolved"


def test_a_discrepancy_stays_while_another_final_receipt_stands(w: Depot) -> None:
    second = w.release(5)
    first = w.receive(2, rec=second, loc=w.b, final=True)
    w.receive(1, rec=second, loc=w.b, final=True)
    w.send_back(first)
    assert FgReceiptDiscrepancy.objects.get(qc_release=second).state == "OPEN"


def test_nothing_found_of_a_wrong_receipt(w: Depot) -> None:
    r = w.send_back(FgReceipt.objects.get())
    w.do(returns.receive_return, w.wo, r, counted_qty=0, location_id=w.q.pk)
    assert r.state == "CLOSED" and q.QualityReturnNotice.objects.get().end_kind == "COUNT_ZERO"
    assert partners.receivable(w.rec) == 10  # the release is free again
    w.receive(10)


# ====================================================================== trigger of the reversal
def _settled(act: Callable[[], Any]) -> None:
    act()
    p8.settle()


def test_production_takes_no_receipt_back_without_our_return(w: Depot) -> None:
    """Agreed with PHASE_07 (2026-12-24): the rule waits for the commit."""
    receipt = FgReceipt.objects.get()
    with pytest.raises(IntegrityError, match="ck_dispatch_return_follows_reversal"), transaction.atomic():
        _settled(lambda: w.goods.unreceive(receipt.pk))
    # the second booking has the id of the outcome, which no return can name (REV-0977)
    r = w.count_in(w.send_back(receipt), 10)
    w.judged(r, ("RELEASED", 10, w.rec))
    w.close(r)
    booked = DispatchReturnOutcome.objects.get().pk
    with pytest.raises(IntegrityError, match="ck_dispatch_return_follows_reversal"), transaction.atomic():
        _settled(lambda: w.goods.unreceive(booked))


# ====================================================================== wrong grade
def test_wrongly_graded_goods_are_graded_again(w: Depot) -> None:
    """Three have left, seven lie in two places; one of them is not found."""
    w.gone(3)
    w.move(2, w.a, w.b)
    given = {"qc_release_id": w.rec.pk, "reason": NOTE}
    fn = returns.return_wrongly_graded_stock
    refused(lambda: w.call(fn, w.wm, **given), R9.STATE_NOT_ALLOWED)  # QC holds it first
    p8.hold(w.rec)
    out = w.do(fn, w.wm, **given)
    r = DispatchReturn.objects.get(pk=out.id)
    assert (r.origin, r.qty, w.on_hand(w.a), w.on_hand(w.b)) == ("GRADE_ERROR", 7, 0, 0)
    refused(lambda: w.call(fn, w.wm, **given), R9.STOCK_NOT_AVAILABLE)
    w.do(returns.receive_return, w.wo, r, counted_qty=6, location_id=w.q.pk)
    d = FgReceiptDiscrepancy.objects.get(goods_return=r)
    assert (d.released_qty, d.counted_qty, d.counted_by_id, d.state) == (7, 6, w.wo.pk, "OPEN")
    parts = w.judged(r, ("RELEASED", 4, w.rec), ("REWORK", 1, w.rec), ("SCRAP", 1, w.rec))
    w.do(returns.close_return, w.wo2, r, outcomes=parts)
    assert w.on_hand(w.a, w.new_release(r)) == 4 and w.quantities() == (3, 0, 7, 0)
    assert FgReceiptMirror.objects.get().reversal_id is None  # the receipt of the store stays
    w.balances_are_exact()


def test_picked_or_blocked_goods_are_put_back_first(w: Depot) -> None:
    sh = w.pick(w.plan(1))
    held = p8.hold(w.rec)
    given = {"qc_release_id": w.rec.pk, "reason": NOTE}
    fn = returns.return_wrongly_graded_stock
    refused(lambda: w.call(fn, w.wm, **given), R9.STOCK_NOT_AVAILABLE)
    w.call(shipments.reopen_shipment_draft, w.wo, sh, reason=NOTE)
    p8.blocked(held, 1)
    refused(lambda: w.call(fn, w.wm, **given), R9.STOCK_NOT_AVAILABLE)


# ====================================================================== permission, key, version
def _arguments(fn: Any) -> dict[str, Any]:
    names = inspect.signature(fn).parameters
    return {p: None for p in names if p not in ("caller", "idempotency_key", "request_id")}


def _blank(fn: Any, who: Any, key: uuid.UUID | None = None) -> Callable[[], Any]:
    return lambda: fn(who.caller, **_arguments(fn), idempotency_key=key)


def test_the_permission_is_asked_first_and_the_scope_before_the_record(w: Depot) -> None:
    for name, fn in DELIVERY_COMMANDS.items():
        refused(_blank(fn, w.nobody), code="ACCESS_DENIED")
        roles = set(by_id()[name]["x-aleekhan-planned-roles"])
        if roles & {"commercial_officer", "warehouse_officer", "warehouse_manager"}:
            refused(_blank(fn, w.unit), code="NOT_FOUND")


def test_roles_are_those_of_the_contract(w: Depot) -> None:
    people = {"commercial_officer": w.co, "warehouse_officer": w.wo, "warehouse_manager": w.wm}
    for name, fn in DELIVERY_COMMANDS.items():
        for role, who in people.items():
            allowed = role in by_id()[name]["x-aleekhan-planned-roles"]
            mfa = by_id()[name].get("x-aleekhan-mfa-step-up")
            code = "IDEMPOTENCY_KEY_REQUIRED" if allowed else "ACCESS_DENIED"
            refused(_blank(fn, who), code=code)
            if allowed and mfa:
                refused(_blank(fn, holder(role, mfa=False), uuid.uuid4()), code="MFA_REQUIRED")


def test_the_version_is_required_and_compared(w: Depot) -> None:
    dl = w.document(w.ln, 10)
    matched, picked = w.plan(1, dl), w.pick(w.plan(1, dl))
    sh = w.gone(4, dl)
    w.deliver(sh, 4)
    back = w.back(sh, 1)
    of: dict[str, tuple[Any, dict[str, Any]]] = {
        "pickShipment": (matched, {"lines": w.goods_for(matched)}),
        "dispatchShipment": (picked, {"left_at": db_now().isoformat()}),
        "confirmCustomerReceipt": (sh, w.said(sh, 4)),
        "correctCustomerReceipt": (sh, {**w.said(sh, 4), "reason": NOTE}),
        "reconcileShipment": (sh, {}),
        "returnFgReceipt": (FgReceipt.objects.get(), {"reason": NOTE}),
        "receiveReturn": (back, {"counted_qty": 1, "location_id": w.q.pk}),
        "closeReturn": (back, {"outcomes": [_part("SCRAP", 1)]}),
        "cancelReturn": (back, {"reason": NOTE}),
    }
    who = holder("warehouse_officer", "warehouse_manager", "commercial_officer")
    versioned = {n for n, f in DELIVERY_COMMANDS.items() if "expected_version" in _arguments(f)}
    assert set(of) == versioned

    def run(fn: Any, *args: Any, **kw: Any) -> Callable[[], Any]:
        return lambda: w.call(fn, who, *args, **kw)

    wrong: tuple[tuple[Any, str], ...] = (
        (None, "PRECONDITION_REQUIRED"),
        (99, "VERSION_CONFLICT"),
        ("1", "VALIDATION_FAILED"),
    )
    for name, (obj, given) in of.items():
        fn = DELIVERY_COMMANDS[name]
        for version, code in wrong:
            refused(run(fn, obj, **given, expected_version=version), code=code)
        refused(run(fn, uuid.uuid4(), **given, expected_version=1), code="NOT_FOUND")


def test_nobody_holds_these_permissions_in_the_product() -> None:
    new = set(DELIVERY_PERMISSION.values()) - {"dispatch.shipment.read"}
    assert not Permission.objects.filter(action__in=new).exists()
    someone = holder("warehouse_officer", "warehouse_manager", "commercial_manager", "owner_admin")
    for fn in [*DELIVERY_COMMANDS.values()]:
        refused(_blank(fn, someone, uuid.uuid4()), code="ACCESS_DENIED")


DEPARTURE = {"dispatch.shipment.pick", "dispatch.shipment.dispatch"}


def _seeded_departure() -> set[str]:
    """Where the product gives one of the two rights: the permission table after every migration, and every
    product file (seed, matrix) that names one; the engine only says which operation asks for it."""
    root = oc.REPO_ROOT / "backend" / "platform_core"
    found = {f"permission: {a}" for a in DEPARTURE if Permission.objects.filter(action=a).exists()}
    for path in root.rglob("*.py"):
        name = path.relative_to(root).as_posix()
        if name.startswith("tests/") or name == "dispatch/commands.py":
            continue
        text = path.read_text(encoding="utf-8")
        found |= {f"{name}: {a}" for a in DEPARTURE if a in text}
    return found


def test_the_departure_is_given_to_nobody_while_dec019_is_open() -> None:
    """REV-1901. It fails when a seed opens the pick or the departure before the employer approved DEC-019."""
    assert {DELIVERY_PERMISSION[x] for x in ("pickShipment", "dispatchShipment")} == DEPARTURE
    status = json.loads((oc.REPO_ROOT / "control" / "PROJECT_STATUS.json").read_text(encoding="utf-8"))
    (dec019,) = [d for d in status["decisions"] if d["id"] == "DEC-019"]
    if dec019["status"] != "APPROVED":
        assert _seeded_departure() == set(), "DEC-019 is not APPROVED: nobody may pick or dispatch (N9-4)"
    # the search is not blind
    permission("dispatch.shipment.pick")
    assert "permission: dispatch.shipment.pick" in _seeded_departure()


# ====================================================================== the guard behind
def test_the_database_refuses_with_the_same_reason(w: Depot, monkeypatch: pytest.MonkeyPatch) -> None:
    """The check of the engine is switched off; the rule of 0907 still speaks with a reason, never a 500."""
    dl = w.document(w.ln, 10)
    sh = w.plan(4, dl)
    big = w.plan(6, dl)
    held = p8.hold(w.rec)
    with monkeypatch.context() as m:
        m.setattr(deliveries, "_refuse_goods", lambda *_a: None)
        refused(lambda: w.pick(sh), R9.QC_RELEASE_NOT_ACTIVE, GUARD)
        p8.lift(held)
        refused(lambda: w.pick(sh, (w.rec, w.q, 4)), R9.STOCK_NOT_AVAILABLE)
        w.pick(sh)
        m.setattr(deliveries, "_in_stock", lambda *_a: None)
        w.move(1, w.a, w.b)
        refused(lambda: w.pick(big), R9.STOCK_NOT_AVAILABLE, GUARD)
        m.setattr(deliveries, "_departure_time", lambda *_a: None)
        future = (db_now() + timedelta(days=1)).isoformat()
        refused(lambda: w.depart(sh, left_at=future), R9.INVALID, GUARD)
    w.depart(sh)
    with monkeypatch.context() as m:
        m.setattr(returns, "_can_come_back", lambda *_a: 99)
        refused(lambda: w.back(sh, 1), R9.RETURN_EXCEEDS_DELIVERED, GUARD)
    with monkeypatch.context() as m:
        m.setattr(returns, "_pieces_are_here", lambda *_a: None)
        refused(lambda: w.send_back(FgReceipt.objects.get()), R9.STOCK_NOT_AVAILABLE, GUARD)


# ====================================================================== events and audit
def test_events_and_audit_name_ids_and_states_only(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 6, 1, 1, receiver_name=NAME)
    w.correct(sh, 7, 2, receiver_name=NAME)
    w.count_in(w.back(sh, 1), 0)
    schema = {"dispatch.shipment": {"id", "customer_id", "state"}, "dispatch.serial": {"id", "closeout_id"}}
    schema["dispatch.return"] = {"id", "serial_id", "state", "kind"}
    seen = OutboxEvent.objects.filter(event_type__startswith="dispatch.")
    for e in seen:
        resource = e.event_type.rpartition(".")[0]
        if resource in schema:
            assert set(e.payload) == schema[resource], e.event_type
    text = json.dumps([[a.before, a.after, a.reason] for a in AuditEvent.objects.all()], ensure_ascii=False)
    assert NAME not in text and "س***" not in text
    assert {
        "dispatch.shipment.return_pending", "dispatch.shipment.delivery_corrected",
        "dispatch.return.received",
        "dispatch.return.closed", "dispatch.serial.reopened",
    } <= {e.event_type for e in seen}  # fmt: skip


# ====================================================================== reads
def test_reads_have_the_shape_of_the_contract_and_keep_the_scope(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 9, 1)
    r = w.count_in(w.refusal(), 1)
    w.judged(r, ("RELEASED", 1, w.rec))
    of: dict[str, tuple[str, tuple[Any, ...]]] = {
        "listReturns": ("DispatchReturn", ()),
        "getReturn": ("DispatchReturn", (r.pk,)),
        "getSerialCloseout": ("SerialCloseout", (w.rec.serial_id,)),
        "getDispatchSummary": ("DispatchSummary", ()),
    }
    assert set(of) == set(DELIVERY_READS)
    for name, (schema, args) in of.items():
        read = DELIVERY_READS[name]
        refused(lambda f=read, a=args: f(w.nobody.caller, *a), code="ACCESS_DENIED")  # type: ignore[misc]
        got = read(w.co.caller, *args)
        view = got[0] if name.startswith("list") else got
        assert set(view) == engine_fields(SCHEMAS[schema]), name
        if name == "listReturns":
            assert read(w.unit.caller) == []
        elif name != "getDispatchSummary":
            refused(lambda f=read, a=args: f(w.unit.caller, *a), code="NOT_FOUND")  # type: ignore[misc]
            refused(lambda f=read: f(w.co.caller, uuid.uuid4()), code="NOT_FOUND")  # type: ignore[misc]
    view = reads.get_shipment(w.co.caller, sh.pk)
    assert set(view) == engine_fields(SCHEMAS["Shipment"])
    assert set(view["lines"][0]) == engine_fields(SCHEMAS["ShipmentLine"])
    assert set(view["delivery"]) == engine_fields(SCHEMAS["ShipmentDelivery"])
    (owed,) = reads.list_open_commitments(w.co.caller)
    assert set(owed) == engine_fields(SCHEMAS["OpenCommitment"])
    (part,) = delivery_reads.get_return(w.co.caller, r.pk)["decided_parts"]
    assert part == {"disposition": "RELEASED", "qty": 1, "new_qc_release_id": w.new_release(r).pk}
    assert delivery_reads.list_returns(w.co.caller, serial_id=uuid.uuid4()) == []
    assert len(delivery_reads.list_returns(w.co.caller, serial_id=w.rec.serial_id)) == 1
    closeout = delivery_reads.get_serial_closeout(w.co.caller, w.rec.serial_id)
    assert [h["net_shipped_qty"] for h in closeout["history"]] == [10, 9]


def test_a_commitment_says_what_is_owed_and_what_could_leave(w: Depot) -> None:
    w.move(2, w.a, w.q)
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    w.pick(w.plan(1, dl))
    (owed,) = reads.list_open_commitments(w.wo.caller)
    assert (owed["ordered_qty"], owed["planned_qty"], owed["dispatchable_qty"]) == (10, 4, 4)
    assert owed["quantities"]["outstanding_qty"] == 7
    line = CustomerOrderLine.objects.filter(pk=w.ln.pk)
    _triggers_off("commercial_customer_order_line")
    line.update(quantity=2)  # lowered below what has left: nothing is owed
    assert reads.list_open_commitments(w.wo.caller)[0]["quantities"]["outstanding_qty"] == 0


def test_a_closed_line_is_open_again_after_a_changed_order(w: Depot) -> None:
    """C9-8: the quantity is a fact of PHASE_02. The next command on the serial records the change."""
    sh = w.gone(10)
    assert reads.list_open_commitments(w.wo.caller) == []
    _triggers_off("commercial_customer_order_line")
    CustomerOrderLine.objects.filter(pk=w.ln.pk).update(quantity=12)
    assert reads.list_open_commitments(w.wo.caller)[0]["quantities"]["outstanding_qty"] == 2
    w.deliver(sh, 1)
    assert w.history()[-1] == ("REOPEN", "ORDER_QTY_CHANGED")
    CustomerOrderLine.objects.filter(pk=w.ln.pk).update(quantity=10)
    w.deliver(sh, 2)
    assert w.history()[-1] == ("CLOSE", "ORDER_QTY_CHANGED")


def test_each_serial_of_a_shipment_has_its_own_history(w: Depot) -> None:
    """One shipment, two serials: a command names its cause only for the serial that it changed."""
    other = f9.shippable(p8.Goods(grades=w.goods.grades))
    rec, loc = f9.in_store(other, other.released(10))
    _triggers_off("commercial_customer_order")
    _triggers_off("identity_serial")
    CustomerOrder.objects.filter(pk=other.line.order_id).update(customer=w.ln.order.customer_id)
    Serial.objects.filter(pk=other.serial.pk).update(customer=w.ln.order.customer_id)
    second = CustomerOrderLine.objects.select_related("order").get(pk=other.line.pk)
    sh = w.shipment((w.ln, 10), (second, 10))
    documents = [w.document(ln, 10) for ln in (w.ln, second)]
    w.call(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, *documents))
    one, two = f9.sh_lines(sh)
    refused(
        lambda: w.call(deliveries.pick_shipment, w.wo, sh, lines=_picks((one, w.rec, w.a))),
        R9.PICK_INCOMPLETE,
    )
    w.do(deliveries.pick_shipment, w.wo, sh, lines=_picks((two, rec, loc), (one, w.rec, w.a)))
    w.depart(sh)

    def last(serial: Any) -> tuple[str, str]:
        row = DispatchSerialCloseout.objects.filter(serial=serial).latest("seq")
        return row.action, row.cause

    assert last(w.ln.serial_id) == last(second.serial_id) == ("CLOSE", "DISPATCHED")
    _triggers_off("commercial_customer_order_line")
    CustomerOrderLine.objects.filter(pk=second.pk).update(quantity=12)
    asked = {"shipment_line_id": one.pk, "origin": "DISPATCH_ENTRY_ERROR", "qty": 1, "reason": NOTE}
    w.do(returns.authorize_return, w.co, **asked)
    assert last(w.ln.serial_id) == ("REOPEN", "RETURN_OPENED")
    assert last(second.serial_id) == ("REOPEN", "ORDER_QTY_CHANGED")


def _picks(*rows: tuple[Any, Any, Any]) -> list[dict[str, Any]]:
    """Ten pieces per line, each from one place."""
    return [
        {
            "shipment_line_id": sl.pk,
            "picks": [{"qc_release_id": rec.pk, "location_id": loc.pk, "qty": 10}],
        }
        for sl, rec, loc in rows
    ]


def test_eligibility_of_plans_and_picked_shipments(w: Depot) -> None:
    def check(sh: Any) -> tuple[bool, list[str], int]:
        got = reads.check_shipment_eligibility(w.wo.caller, sh.pk)
        assert got["not_checked"] == [] and set(got) == engine_fields(SCHEMAS["EligibilityResult"])
        return got["eligible"], [f["reason"] for f in got["findings"]], len(got["warnings"])

    draft = w.shipment((w.ln, 4))
    assert check(draft) == (False, ["ERP_DOCUMENT_REQUIRED"], 1)
    sh = w.plan(6)
    assert check(sh) == (True, [], 1)
    held = p8.hold(w.rec)
    assert check(sh) == (False, ["QC_HOLD_ACTIVE", "STOCK_NOT_AVAILABLE"], 0)
    p8.lift(held)
    w.pick(sh)
    assert check(sh) == (True, [], 1)
    w.depart(sh)
    assert check(sh) == (False, ["STATE_NOT_ALLOWED"], 0)


def test_the_summary_of_the_shipments(w: Depot) -> None:
    def seen() -> tuple[int, ...]:
        got = delivery_reads.get_dispatch_summary(w.co.caller)
        names = ("open_shipments", "complete_shipments", "partial_shipments", "quality_blocked_shipments")
        return tuple(got[n] for n in names)

    dl = w.document(w.ln, 10)
    assert seen() == (0, 0, 0, 0)
    three = w.gone(3, dl)
    rest = w.plan(7, dl)
    assert seen() == (1, 0, 1, 0)
    held = p8.hold(w.rec)
    assert seen() == (1, 0, 1, 1)
    p8.lift(held)
    w.depart(w.pick(rest))
    assert seen() == (0, 2, 0, 0)
    w.deliver(three, 2, 1)  # the serial is open again, so both shipments are partial
    assert seen() == (0, 0, 2, 0)
    empty = delivery_reads.get_dispatch_summary(w.unit.caller)
    assert (empty["open_shipments"], empty["complete_shipments"], empty["partial_shipments"]) == (0, 0, 0)


def test_the_answer_of_a_command_is_an_outcome(w: Depot) -> None:
    sh = w.pick(w.plan(1))
    out = w.call(deliveries.dispatch_shipment, w.wo, sh, left_at=db_now().isoformat())
    assert isinstance(out, Outcome) and out.id == sh.pk
