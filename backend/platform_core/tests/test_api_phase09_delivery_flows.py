"""PHASE_09 / 09.4 part B (work-ahead), the delivery over HTTP: the Gate story, what the customer says and its
correction, every origin of a return, the closing of a serial. Every response is checked against
``docs/api/planned/phase-09.yaml``; the rules themselves are proven in ``test_phase09_delivery_engine*``. The
decisions of QC come from the services of PHASE_08. SYNTHETIC values only."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.api.logging import JsonFormatter
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import holder
from platform_core.dispatch.delivery_models import DispatchReturn
from platform_core.dispatch.models import DispatchShipment
from platform_core.dispatch.services import delivery_reads
from platform_core.dispatch.stock_models import FgReceipt, FgStockLedgerEntry
from platform_core.engine.context import db_now
from platform_core.identity.models import RolePermission
from platform_core.models import OutboxEvent

from . import openapi_contract as oc
from . import test_api_phase05_flows as planning
from .phase01_api import get, idem, session_client
from .phase09_api import Unchanged, call, cl, document, match, ok, plan, refused
from .phase09_delivery_world import Depot, depot
from .phase09_world import NOTE
from .test_api_phase09_store_flows import BAD, CONFLICT, INTERNAL, MAKER, items
from .threads import run_concurrently

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
NAME = "سارا رضایی"  # SYNTHETIC receiver
MASKED = "س*** ر***"


@pytest.fixture
def w() -> Depot:
    return depot()


def _sh(out: dict[str, Any]) -> DispatchShipment:
    return DispatchShipment.objects.get(pk=out["shipment_id"])


def _left() -> int:
    return sum(FgStockLedgerEntry.objects.filter(kind="DISPATCH").values_list("qty", flat=True))


def _closeout(c: Any, w: Depot) -> tuple[tuple[int, int, int, int], list[tuple[str, str]]]:
    """In transit, delivered, outstanding, open returns; and the history."""
    out = ok(call(c, "getSerialCloseout", w.rec.serial_id), "getSerialCloseout")
    n = out["quantities"]
    seen = (n["in_transit_qty"], n["delivered_qty"], n["outstanding_qty"], out["open_returns"])
    return seen, [(h["action"], h["cause"]) for h in out["history"]]


# ------------------------------------------------------------------------------------------- the Gate story
def test_gate_three_then_seven_of_ten(w: Depot) -> None:
    """10 ordered, 10 in the store. The document and the departure are sent again and add nothing; a hold of
    QC stops the pick and the departure; the serial closes with the last piece that leaves (DEC-020)."""
    co, wo = cl(w.co), cl(w.wo)
    paper = document(w.ln, 10, no="SYN-GATE")
    doc = ok(call(co, "enterSalesDocument", None, paper), "enterSalesDocument", 201)
    dl = type("Line", (), {"pk": doc["lines"][0]["document_line_id"]})

    def planned(qty: int) -> DispatchShipment:
        sh = _sh(ok(call(co, "createShipment", None, plan(w.ln, qty)), "createShipment", 201))
        ok(call(wo, "matchShipmentDocument", sh, match(sh, dl)), "matchShipmentDocument")
        return sh

    def check(sh: DispatchShipment) -> dict[str, Any]:
        return ok(call(wo, "checkShipmentEligibility", sh), "checkShipmentEligibility")

    three = planned(3)
    line = ok(call(wo, "pickShipment", three, {"lines": w.goods_for(three)}), "pickShipment")["lines"][0]
    (p,) = line["picks"]
    assert p == {
        "qc_release_id": str(w.rec.pk),
        "location_id": str(w.a.pk),
        "qty": 3,
        "hidden_by_count": None,
    }
    assert line["actual_grades"] == ["A+"] and _left() == 0
    seen = check(three)
    assert seen["eligible"] and seen["findings"] == [] == seen["not_checked"]
    assert [x["warning"] for x in seen["warnings"]] == ["RAHKARAN_RECEIPT_MISSING"]

    three.refresh_from_db()
    message, name = {"left_at": db_now()}, "dispatchShipment"
    headers = idem(HTTP_IF_MATCH=f'"{three.row_version}"')
    gone = ok(call(wo, name, three, message, **headers), name)
    assert (gone["state"], gone["dispatched_by"], gone["warnings"]) == (
        "DISPATCHED", str(w.wo.pk), ["RAHKARAN_RECEIPT_MISSING"],
    )  # fmt: skip
    assert (_left(), w.on_hand(w.a)) == (3, 7) and _closeout(co, w) == ((3, 0, 7, 0), [])

    with Unchanged():  # the same departure again: same key, new key, new version
        again = call(wo, name, three, message, **headers)
        assert ok(again, name) == gone and again["Idempotent-Replayed"] == "true"
        stale = {**headers, **idem()}
        refused(call(wo, name, three, message, **stale), name, 412, "VERSION_CONFLICT")
        refused(call(wo, name, three, message), name, 409, CONFLICT, "STATE_NOT_ALLOWED")
    events = OutboxEvent.objects.filter(event_type__regex=r"^(fg|dispatch)\.").count()
    twice = ok(call(cl(w.co2), "enterSalesDocument", None, paper), "enterSalesDocument")  # the same document
    assert twice["sales_document_id"] == doc["sales_document_id"] and twice["lines"][0]["drawn_qty"] == 3
    assert OutboxEvent.objects.filter(event_type__regex=r"^(fg|dispatch)\.").count() == events
    assert (_left(), w.on_hand(w.a)) == (3, 7)

    seven = planned(7)
    held, goods = p8.hold(w.rec), {"lines": w.goods_for(seven)}
    refused(call(wo, "pickShipment", seven, goods), "pickShipment", 409, CONFLICT, "QC_HOLD_ACTIVE")
    p8.lift(held)
    ok(call(wo, "pickShipment", seven, goods), "pickShipment")
    held = p8.hold(w.rec)
    figures = ok(call(co, "getDispatchSummary"), "getDispatchSummary")
    assert (figures["open_shipments"], figures["quality_blocked_shipments"]) == (1, 1)
    assert not check(seven)["eligible"]
    refused(call(wo, name, seven, {"left_at": db_now()}), name, 409, CONFLICT, "QC_HOLD_ACTIVE")
    assert _left() == 3
    p8.lift(held)
    ok(call(wo, name, seven, {"left_at": db_now()}), name)
    assert (_left(), w.on_hand(w.a)) == (10, 0)
    assert _closeout(co, w) == ((10, 0, 0, 0), [("CLOSE", "DISPATCHED")])
    assert items(co, "listOpenCommitments") == []
    r = call(co, "createShipment", None, plan(w.ln, 1))
    refused(r, "createShipment", 409, CONFLICT, "SHIP_EXCEEDS_ORDER")
    figures = ok(call(co, "getDispatchSummary"), "getDispatchSummary")
    assert (figures["open_shipments"], figures["complete_shipments"], figures["partial_shipments"]) == (
        0,
        2,
        0,
    )


def test_two_departures_at_once(w: Depot) -> None:
    sh = w.pick(w.plan(3))
    clients, name = [cl(w.wo), cl(w.wo2)], "dispatchShipment"
    given, version = {"left_at": db_now()}, f'"{sh.row_version}"'
    both = run_concurrently(lambda i: call(clients[i], name, sh, given, HTTP_IF_MATCH=version), 2)
    assert sorted(r.status_code for r in both) == [200, 412], [r.content for r in both]
    assert _left() == 3


def test_a_late_departure_says_why(w: Depot) -> None:
    """The real time is kept (N9-15). The match of the document was two days ago (TEST-ONLY)."""
    sh = w.pick(w.plan(3))
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE dispatch_shipment DISABLE TRIGGER USER")
        cur.execute(
            "UPDATE dispatch_shipment SET document_matched_at = document_matched_at - interval '2 days'"
        )
        cur.execute("ALTER TABLE dispatch_shipment ENABLE TRIGGER USER")
    wo, name, then = cl(w.wo), "dispatchShipment", db_now() - timedelta(days=1)
    with Unchanged():
        refused(call(wo, name, sh, {"left_at": then}), name, 400, BAD, "REQUIRED")
        refused(call(wo, name, sh, {"left_at": db_now() + timedelta(hours=1)}), name, 400, BAD, "INVALID")
        for wrong in ("2030-01-01T10:00:00+03:30", "2030-01-01", 5, None):
            refused(call(wo, name, sh, {"left_at": wrong}), name, 400, BAD)
    out = ok(call(wo, name, sh, {"left_at": then, "late_entry_reason": NOTE}), name)
    assert out["late_entry_reason"] == NOTE and out["dispatched_at"] == then.isoformat().replace(
        "+00:00", "Z"
    )


# ------------------------------------------------------------------------------------------- customer receipt
def test_the_name_of_the_receiver_is_shown_masked_in_one_place(w: Depot) -> None:
    """C9-11: ``getShipment`` for who records deliveries. No other answer, no stored answer, no log."""
    sh, name = w.gone(10), "confirmCustomerReceipt"
    file = f8.clean_file(w.co.user, sensitivity="S2")
    lines: list[str] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(self.format(record))

    keep, log = Keep(), logging.getLogger("aleekhan")
    keep.setFormatter(JsonFormatter())
    log.addHandler(keep)
    co = cl(w.co)
    try:
        given = {**w.said(sh, 6), "receiver_name": NAME, "proof_document_revision_id": file.pk}
        answers = [call(co, name, sh, given)]
        out = ok(answers[0], name)
        refused(call(co, name, sh, {**given, "receiver_name": NAME * 20}), name, 400, BAD)
    finally:
        log.removeHandler(keep)
    assert out["delivery"] == {
        "received_on": w.today(),
        "document_revision_id": str(file.pk),
        "receiver_name_masked": None,
        "corrected": False,
    }
    answers += [call(co, "listShipments"), call(cl(holder("qa_inspector")), "getShipment", sh)]
    for r in answers:
        assert "***" not in r.content.decode() and NAME[:4] not in r.content.decode()
    # REV-1911: who reads everywhere and may record deliveries of one org unit only
    u = person()
    give_role(u, "qa_inspector")
    give_role(u, "commercial_officer", scope_kind="ORG_UNIT", scope_unit=org_unit())
    seen = ok(call(session_client(u), "getShipment", sh), "getShipment")
    assert seen["delivery"]["receiver_name_masked"] is None
    for who in (co, cl(w.wm)):
        seen = ok(call(who, "getShipment", sh), "getShipment")
        assert seen["delivery"]["receiver_name_masked"] == MASKED
    assert lines and not [x for x in lines if NAME[:4] in x or "***" in x]
    with connection.cursor() as cur:
        for table in ("platform_audit_event", "platform_outbox_event", "platform_idempotency_record"):
            seen_in = f"SELECT count(*) FROM {table} t WHERE t::text LIKE ANY(%s)"  # noqa: S608
            cur.execute(seen_in, [["%سارا%", "%س***%"]])
            assert cur.fetchone() == (0,), table


def test_refused_and_lost_goods_are_owed_again(w: Depot) -> None:
    sh, co, name = w.gone(10), cl(w.co), "confirmCustomerReceipt"
    old = f'"{sh.row_version}"'
    out = ok(call(co, name, sh, w.said(sh, 6)), name)
    assert (out["state"], out["lines"][0]["received_qty"]) == ("DISPATCHED", 6)
    with Unchanged():
        r = call(co, name, sh, w.said(sh, 7), HTTP_IF_MATCH=old)  # an answer that he has not seen
        refused(r, name, 412, "VERSION_CONFLICT")
        refused(call(co, name, sh, w.said(sh, 5)), name, 400, BAD, "RECEIPT_QTY_MISMATCH")
        refused(call(co, name, sh, w.said(sh, 11)), name, 400, BAD, "RECEIPT_QTY_MISMATCH")
        tomorrow = {**w.said(sh, 7), "received_on": "2099-01-01"}
        refused(call(co, name, sh, tomorrow), name, 400, BAD, "INVALID")
        foreign = {**w.said(sh, 7), "proof_document_revision_id": f8.clean_file(w.wo.user).pk}
        refused(call(co, name, sh, foreign), name, 404, "NOT_FOUND")
    out = ok(call(co, name, sh, w.said(sh, 7, 2, 1)), name)
    assert out["state"] == "RETURN_PENDING"
    (back,) = items(co, "listReturns")
    assert (back["origin"], back["qty"], back["state"]) == ("REFUSED", 2, "AUTHORIZED")
    assert _closeout(co, w) == ((0, 7, 3, 1), [("CLOSE", "DISPATCHED"), ("REOPEN", "GOODS_REFUSED")])
    (row,) = items(co, "listOpenCommitments")
    assert row["quantities"]["outstanding_qty"] == 3
    wm, name = cl(w.wm), "reconcileShipment"
    refused(call(wm, name, sh), name, 409, CONFLICT, "SHIPMENT_HAS_OPEN_RETURN")


def test_the_manager_corrects_a_result(w: Depot) -> None:
    """DEC-155: other totals with a reason, never below what is used and never after RECONCILED."""
    sh, co, wm, name = w.gone(10), cl(w.co), cl(w.wm), "correctCustomerReceipt"

    def right(*totals: int) -> dict[str, Any]:
        return {**w.said(sh, *totals), "reason": NOTE}

    refused(call(wm, name, sh, right(5)), name, 409, CONFLICT, "STATE_NOT_ALLOWED")  # nothing to correct
    ok(call(co, "confirmCustomerReceipt", sh, w.said(sh, 7, 2, 1)), "confirmCustomerReceipt")
    refused(call(co, name, sh, right(10)), name, 403, "ACCESS_DENIED")
    refused(call(wm, name, sh, w.said(sh, 10)), name, 400, BAD, "REQUIRED")
    refused(call(cl(w.wm, mfa=False), name, sh, right(10)), name, 401, "MFA_REQUIRED")
    out = ok(call(wm, name, sh, right(10)), name)
    assert (out["state"], out["delivery"]["corrected"]) == ("CUSTOMER_RECEIVED", True)
    assert [out["lines"][0][k] for k in ("received_qty", "refused_qty", "lost_qty")] == [10, 0, 0]
    assert [x["state"] for x in items(co, "listReturns")] == ["CANCELLED"]
    assert _closeout(co, w)[1][-1] == ("CLOSE", "RESULT_CORRECTED")
    r = w.count_in(w.back(sh, 4), 4)
    refused(call(wm, name, sh, right(3)), name, 400, BAD, "RETURN_EXCEEDS_DELIVERED")
    w.judged(r, ("SCRAP", 4, w.rec))
    w.close(r)
    done = ok(call(wm, "reconcileShipment", sh), "reconcileShipment")
    assert done["state"] == "RECONCILED"
    refused(call(wm, name, sh, right(9)), name, 409, CONFLICT, "STATE_NOT_ALLOWED")


# ------------------------------------------------------------------------------------------- returns
def _opened(w: Depot, origin: str) -> tuple[dict[str, Any], Any]:
    """A return of four pieces of this origin, opened over HTTP, and who has to count it."""
    co, wm = cl(w.co), cl(w.wm)
    if origin == "RECEIPT_ENTRY_ERROR":
        receipt, name = FgReceipt.objects.get(), "returnFgReceipt"
        out = ok(call(wm, name, receipt, {"reason": NOTE}), name)
        assert ok(call(co, "getFgReceipt", receipt), "getFgReceipt")["state"] == "RETURNED"
        refused(call(wm, name, receipt, {"reason": NOTE}), name, 409, CONFLICT, "RECEIPT_ALREADY_RETURNED")
        return out, w.wo2
    if origin == "GRADE_ERROR":
        name, given = "returnWronglyGradedStock", {"qc_release_id": w.rec.pk, "reason": NOTE}
        refused(call(wm, name, None, given), name, 409, CONFLICT, "STATE_NOT_ALLOWED")  # QC holds it first
        p8.hold(w.rec)
        return ok(call(wm, name, None, given), name, 201), w.wo
    sh = w.gone(4)
    if origin == "REFUSED":
        ok(call(co, "confirmCustomerReceipt", sh, w.said(sh, 0, 4)), "confirmCustomerReceipt")
        return items(co, "listReturns")[0], w.wo
    if origin == "AFTER_ACCEPTANCE":
        w.deliver(sh, 4)
    name = "authorizeReturn"
    refused(call(co, name, None, w.asked(sh, 5, origin)), name, 400, BAD, "RETURN_EXCEEDS_DELIVERED")
    return ok(call(co, name, None, w.asked(sh, 4, origin)), name, 201), w.wo


@pytest.mark.parametrize(
    "origin", ["REFUSED", "AFTER_ACCEPTANCE", "DISPATCH_ENTRY_ERROR", "RECEIPT_ENTRY_ERROR", "GRADE_ERROR"]
)
def test_every_origin_goes_through_quarantine_and_quality(origin: str) -> None:
    """Four pieces come back, three are found: one good, one to rework, one scrap."""
    w = depot(stored=4)
    opened, who = _opened(w, origin)
    assert (opened["origin"], opened["qty"], opened["state"]) == (origin, 4, "AUTHORIZED")
    r, c = DispatchReturn.objects.get(pk=opened["return_id"]), cl(who)
    found = {"counted_qty": 3, "location_id": w.q.pk}
    name = "receiveReturn"
    refused(call(c, name, r, {**found, "counted_qty": 5}), name, 400, BAD, "RETURN_EXCEEDS_DELIVERED")
    refused(call(c, name, r, {**found, "location_id": w.a.pk}), name, 400, BAD, "INVALID")
    got = ok(call(c, name, r, found), name)
    r.refresh_from_db()
    assert (got["state"], got["counted_qty"], got["received_by"]) == (
        "RECEIVED_IN_QUARANTINE",
        3,
        str(who.pk),
    )
    (row,) = items(c, "listFgStock", location_id=w.q.pk)
    assert (row["return_id"], row["qc_release_id"], row["actual_grade"]) == (str(r.pk), None, None)
    assert (row["dispatchable_qty"], row["blocked_reasons"]) == (0, ["RETURN_NOT_REINSPECTED"])
    move = w.moving(1, w.q, w.a)
    why = "QC_HOLD_ACTIVE" if origin == "GRADE_ERROR" else "STOCK_NOT_AVAILABLE"
    refused(call(c, "moveFgStock", None, move), "moveFgStock", 409, CONFLICT, why)

    name = "closeReturn"
    guess = {"disposition": "SCRAP", "qty": 3, "new_qc_release_id": None, "to_location_id": None}
    refused(call(c, name, r, {"outcomes": [guess]}), name, 409, CONFLICT, "RETURN_NOT_REINSPECTED")
    w.judged(r, ("RELEASED", 1, w.rec), ("REWORK", 1, w.rec), ("SCRAP", 1, w.rec))
    parts = ok(call(c, "getReturn", r), "getReturn")["decided_parts"]  # what page 27 fills in
    assert sorted(p["disposition"] for p in parts) == ["RELEASED", "REWORK", "SCRAP"]
    refused(call(c, name, r, {"outcomes": [guess]}), name, 400, BAD, "DISPOSITION_QTY_EXCEEDED")
    outcomes = [{**p, "to_location_id": w.a.pk if p["disposition"] == "RELEASED" else None} for p in parts]
    done = ok(call(c, name, r, {"outcomes": outcomes}), name)
    assert (done["state"], len(done["outcomes"]), done["decided_parts"]) == ("CLOSED", 3, [])
    assert items(c, "listFgStock", location_id=w.q.pk) == []
    new = w.new_release(r)
    (row,) = [x for x in items(c, "listFgStock") if x["qc_release_id"] == str(new.pk)]
    assert (row["on_hand_qty"], row["dispatchable_qty"]) == (1, 1)
    refused(call(c, name, r, {"outcomes": outcomes}), name, 409, CONFLICT, "STATE_NOT_ALLOWED")
    w.balances_are_exact()


def test_who_sent_a_receipt_back_does_not_count_it(w: Depot) -> None:
    name = "receiveReturn"
    c = cl(w.all)
    r = ok(call(c, "returnFgReceipt", FgReceipt.objects.get(), {"reason": NOTE}), "returnFgReceipt")
    row = DispatchReturn.objects.get(pk=r["return_id"])
    given = {"counted_qty": 10, "location_id": w.q.pk}
    refused(call(c, name, row, given), name, 403, MAKER, "APPROVER_IS_MAKER")


def test_the_good_part_of_a_wrong_receipt_needs_the_right_to_receive(w: Depot) -> None:
    r = w.count_in(w.send_back(FgReceipt.objects.get()), 10)
    outcomes, name = w.judged(r, ("RELEASED", 10, w.rec)), "closeReturn"
    with connection.cursor() as cur:  # TEST-ONLY: the role loses the right
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER USER")
        RolePermission.objects.filter(permission_id="fg.receipt.post").delete()
        cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER USER")
    with Unchanged():
        refused(call(cl(w.wo), name, r, {"outcomes": outcomes}), name, 403, "ACCESS_DENIED")


def test_a_return_that_does_not_come(w: Depot) -> None:
    sh, co, wo = w.gone(10), cl(w.co), cl(w.wo)
    w.deliver(sh, 8, 1)
    accepted, refusal = w.back(sh, 2), w.refusal()
    name = "cancelReturn"
    refused(call(co, name, refusal, {"reason": NOTE}), name, 409, CONFLICT, "STATE_NOT_ALLOWED")
    assert ok(call(co, name, accepted, {"reason": NOTE}), name)["state"] == "CANCELLED"
    nothing = {"counted_qty": 0, "location_id": w.q.pk}
    out = ok(call(wo, "receiveReturn", refusal, nothing), "receiveReturn")
    assert (out["state"], out["counted_qty"], out["outcomes"]) == ("CLOSED", 0, [])


# ------------------------------------------------------------------------------------------- reads
def test_returns_page_in_the_order_of_the_engine(w: Depot) -> None:
    sh = w.gone(10)
    w.deliver(sh, 10)
    counted = [w.count_in(w.back(sh, 1), 1) for _ in range(3)]
    for r in counted:
        w.judged(r, ("SCRAP", 1, w.rec))
    c, name = cl(w.co), "listReturns"
    expected = [str(x["return_id"]) for x in delivery_reads.list_returns(w.co.caller)]
    got, cursor, used = [], None, []
    while True:
        query = {"page_size": 1, **({"cursor": cursor} if cursor else {})}
        page = ok(call(c, name, None, query), name)
        got += [x["return_id"] for x in page["items"]]
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    assert got == expected and len(got) == 3
    for operation in (name, "listShipments", "listFgStock", "listOpenCommitments"):
        for size in (1, 3):
            with CaptureQueriesContext(connection) as seen:
                ok(call(c, operation, None, {"page_size": size}), operation)
            used.append(len(seen))
        assert used[-1] == used[-2] and used[-1] <= 40, (operation, used)
    assert items(c, name, serial_id=uuid.uuid4()) == []
    refused(call(c, name, None, {"serial_id": "x"}), name, 400, BAD)
    refused(call(c, name, None, {"cursor": "tampered"}), name, 400, BAD)


def test_the_closeout_shows_the_stored_status_and_has_no_etag(w: Depot) -> None:
    c, name = cl(w.co), "getSerialCloseout"
    r = call(c, name, w.rec.serial_id)
    assert "ETag" not in r and ok(r, name)["serial_status"] == "IN_PRODUCTION"
    w.gone(10)
    assert ok(call(c, name, w.rec.serial_id), name)["serial_status"] == "CLOSED"


def test_the_firm_demand_shows_what_is_owed_and_the_state_of_its_order(w: Depot) -> None:
    c, path = session_client(holder("planning_officer").user), "/planning/demands"

    def shown() -> list[tuple[str, str]]:
        body = planning.ok(planning.call(c, "get", path), path, "get")
        return [(x["quantity"], x["order_status"]) for x in body["items"]]

    assert shown() == [("10", "RELEASED_TO_PLAN")]
    dl = w.document(w.ln, 10)
    w.gone(3, dl)
    assert shown() == [("7", "PARTIAL_FULFILLED")]
    w.gone(7, dl)
    assert shown() == []


# ------------------------------------------------------------------------------------------- refusals
def test_a_refusal_has_its_reason_and_no_internal_name(w: Depot) -> None:
    second = w.release(2)  # released and never received
    sh, picked, draft = w.plan(3), w.pick(w.plan(1)), w.shipment((w.ln, 1))
    co, wo, gone, pick = cl(w.co), cl(w.wo), uuid.uuid4(), "pickShipment"
    (line,) = w.goods_for(sh)
    (good,) = line["picks"]

    def take(**over: Any) -> dict[str, Any]:
        return {"lines": [{**line, "picks": [{**good, **over}]}]}

    late = {"left_at": db_now() - timedelta(days=3), "late_entry_reason": NOTE}
    cases: list[tuple[Any, str, Any, Any, int, str, tuple[str, ...]]] = [
        (wo, pick, sh, take(qty=2), 400, BAD, ("PICK_INCOMPLETE",)),
        (wo, pick, sh, take(location_id=w.b.pk), 409, CONFLICT, ("STOCK_NOT_AVAILABLE",)),
        (wo, pick, sh, take(location_id=w.q.pk), 409, CONFLICT, ("LOCATION_IN_QUARANTINE",)),
        (wo, pick, sh, take(qc_release_id=second.pk), 409, CONFLICT, ("STOCK_NOT_AVAILABLE",)),
        (wo, pick, sh, take(qc_release_id=gone), 404, "NOT_FOUND", ()),
        (wo, pick, sh, {"lines": [{**line, "shipment_line_id": gone}]}, 400, BAD, ("INVALID",)),
        (wo, pick, sh, {"lines": [line, line]}, 400, BAD, ("INVALID",)),
        (wo, pick, draft, {"lines": w.goods_for(draft)}, 409, CONFLICT, ("STATE_NOT_ALLOWED",)),
        (wo, "dispatchShipment", sh, {"left_at": db_now()}, 409, CONFLICT, ("STATE_NOT_ALLOWED",)),
        (wo, "dispatchShipment", picked, late, 400, BAD, ("INVALID",)),
        (co, "confirmCustomerReceipt", picked, w.said(picked, 1), 409, CONFLICT, ("STATE_NOT_ALLOWED",)),
        (co, "authorizeReturn", None, w.asked(picked, 1), 409, CONFLICT, ("STATE_NOT_ALLOWED",)),
        (co, "authorizeReturn", None, {**w.asked(sh, 1), "shipment_line_id": gone}, 404, "NOT_FOUND", ()),
        (cl(w.wm), "returnFgReceipt", FgReceipt.objects.get(), {"reason": NOTE}, 409, CONFLICT,
         ("STOCK_NOT_AVAILABLE",)),
        # a wrong shape never reaches the engine
        (wo, pick, sh, take(qty=0), 400, BAD, ()),
        (wo, pick, sh, take(actual_grade="A+"), 400, BAD, ()),
        (wo, pick, sh, {"lines": [{**line, "picks": []}]}, 400, BAD, ()),
        (wo, pick, sh, {"lines": [{**line, "picks": [good] * 51}]}, 400, BAD, ()),
        (wo, "dispatchShipment", picked, {"left_at": db_now(), "qty": 1}, 400, BAD, ()),
        (co, "authorizeReturn", None, w.asked(picked, 1, "REFUSED"), 400, BAD, ()),
        (co, "confirmCustomerReceipt", picked, w.said(picked, -1), 400, BAD, ()),
    ]  # fmt: skip
    with Unchanged():
        for c, name, record, data, status, code, reasons in cases:
            r = call(c, name, record, data)
            refused(r, name, status, code, *reasons)
            text = r.content.decode()
            assert not INTERNAL.search(text) and NOTE not in text and str(w.rec.pk) not in text, text


# ------------------------------------------------------------------------------------------- 09.6
def test_the_order_says_how_many_pieces_have_left(w: Depot) -> None:
    """REV-1945: the lowest quantity the line can still get, for everybody who may read the order. Without
    goods outside the answer is exactly the one of PHASE_02."""
    path = "/commercial/customer-orders/{order_id}"
    c = session_client(holder("planning_officer").user)
    assert call(c, "getSerialCloseout", w.rec.serial_id).status_code == 403  # no right of the delivery

    def line(doc: dict[str, Any] | None = None) -> dict[str, Any]:
        r = get(c, path.replace("{order_id}", str(w.ln.order_id)))
        assert r.status_code == 200, r.content
        oc.validate_response(path, "get", r, doc)
        (ln,) = r.json()["lines"]
        return dict(ln)

    assert "shipped_qty" not in line()
    dl = w.document(w.ln, 10)
    gone = w.gone(3, dl)
    ours = oc.spec_with_phase09()
    assert line(ours)["shipped_qty"] == 3
    w.deliver(gone, 3)
    back = w.back(gone, 1)
    assert line(ours)["shipped_qty"] == 3  # on its way back
    w.count_in(back, 1)
    assert line(ours)["shipped_qty"] == 2  # counted: one is owed again
    w.gone(7, dl)
    assert line(ours)["shipped_qty"] == 9


def test_a_return_names_its_serial(w: Depot) -> None:
    sh = w.gone(3)
    w.deliver(sh, 3)
    r, number = w.back(sh, 1), w.rec.serial.serial_number
    wo = cl(w.wo)
    one = ok(call(wo, "getReturn", r), "getReturn")
    assert one["serial_number"] == number and items(wo, "listReturns") == [one]
