"""PHASE_09 / 09.4 (work-ahead), locations, documents and plans; keys and versions of every operation. The
store and the delivery have files of their own (``test_api_phase09_store_flows``, ``…_delivery_flows``).

Real HTTP requests against PostgreSQL, every response checked against ``docs/api/planned/phase-09.yaml``. The
rules themselves are proven in ``test_phase09_engine_*``; here: that they arrive over HTTP with the right
status, reason, version, warning and stored answer. SYNTHETIC values only."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.api.logging import JsonFormatter
from platform_core.api.phase09.common import plain
from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase09_factories as f9
from platform_core.dispatch.commands import ACTION
from platform_core.dispatch.models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    FgLocation,
)
from platform_core.dispatch.services import reads
from platform_core.identity.models import RolePermission
from platform_core.models import AuditEvent, OutboxEvent

from .phase01_api import API, body, idem
from .phase09_api import (
    ON_A_RECORD,
    WRITES,
    Unchanged,
    call,
    cl,
    document,
    doer,
    everything,
    match,
    matched,
    ok,
    plan,
    refused,
    url,
)
from .phase09_delivery_world import depot
from .phase09_world import NOTE, World, world
from .threads import run_concurrently

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def ln() -> CustomerOrderLine:
    return f9.order_lines()[0]


def _doc(out: dict[str, Any]) -> DispatchSalesDocument:
    return DispatchSalesDocument.objects.get(pk=out["sales_document_id"])


def _line(out: dict[str, Any]) -> DispatchSalesDocumentLine:
    return DispatchSalesDocumentLine.objects.get(sales_document=out["sales_document_id"])


def _sh(out: dict[str, Any]) -> DispatchShipment:
    return DispatchShipment.objects.get(pk=out["shipment_id"])


# ------------------------------------------------------------------------------------------- the Gate case
def test_gate_three_and_seven_of_ten_over_http(w: World, ln: CustomerOrderLine) -> None:
    """One document of 10, two shipments of 3 and 7, no eleventh; the document is read fresh although its
    version stays the same (notes s.12)."""
    co, wo = cl(w.co), cl(w.wo)
    doc = ok(call(co, "enterSalesDocument", None, document(ln, 10)), "enterSalesDocument", 201)
    dl = _line(doc)
    three = ok(call(co, "createShipment", None, plan(ln, 3)), "createShipment", 201)
    seven = ok(call(wo, "createShipment", None, plan(ln, 7)), "createShipment", 201)
    r = call(co, "createShipment", None, plan(ln, 1))
    refused(r, "createShipment", 409, "STATE_TRANSITION_NOT_ALLOWED", "SHIP_EXCEEDS_ORDER")

    out = ok(call(wo, "matchShipmentDocument", _sh(three), match(_sh(three), dl)), "matchShipmentDocument")
    assert out["state"] == "DOCUMENT_MATCHED" and out["row_version"] > three["row_version"]
    assert out["lines"][0]["document_line_id"] == str(dl.pk)
    first = call(co, "getSalesDocument", _doc(doc))
    seen = ok(first, "getSalesDocument")
    assert (seen["state"], seen["lines"][0]["drawn_qty"], seen["matched_by"]) == ("MATCHED", 3, str(w.wo.pk))

    ok(call(wo, "matchShipmentDocument", _sh(seven), match(_sh(seven), dl)), "matchShipmentDocument")
    again = call(co, "getSalesDocument", _doc(doc), HTTP_IF_NONE_MATCH=first["ETag"])
    fresh = ok(again, "getSalesDocument")
    assert again["ETag"] == first["ETag"] and fresh["lines"][0]["drawn_qty"] == 10

    r = call(co, "cancelSalesDocument", _doc(doc), {"reason": NOTE})
    refused(r, "cancelSalesDocument", 409, "STATE_TRANSITION_NOT_ALLOWED", "SALES_DOCUMENT_IN_USE")
    back = ok(call(co, "reopenShipmentDraft", _sh(three), {"reason": NOTE}), "reopenShipmentDraft")
    assert back["state"] == "DRAFT" and back["lines"][0]["document_line_id"] is None
    gone = ok(call(co, "cancelShipment", _sh(seven), {"reason": NOTE}), "cancelShipment")
    assert gone["state"] == "CANCELLED"
    left = ok(call(co, "getSalesDocument", _doc(doc)), "getSalesDocument")
    assert left["lines"][0]["drawn_qty"] == 0
    end = ok(call(co, "cancelSalesDocument", _doc(doc), {"reason": NOTE}), "cancelSalesDocument")
    assert end["state"] == "CANCELLED"


# ----------------------------------------------------------------------------------------- keys and versions
def test_the_same_key_gives_the_same_answer_once() -> None:
    """Every write. The same key with another body, or for another record when there is no body: 422."""
    w = depot()
    given = everything(w)
    for operation in WRITES:
        record, data = given[operation]
        c = cl(doer(w, operation))
        headers = idem()
        if record is not None:
            record.refresh_from_db()
            headers["HTTP_IF_MATCH"] = f'"{record.row_version}"'
        audit = AuditEvent.objects.count()
        first = call(c, operation, record, data, **headers)
        out = ok(first, operation, first.status_code)
        assert first.status_code in (200, 201) and AuditEvent.objects.count() > audit
        entry = AuditEvent.objects.order_by("-chain_seq").first()
        assert entry is not None and str(entry.request_id) == first["X-Request-ID"] and entry.session_id
        with Unchanged():
            again = call(c, operation, record, data, **headers)
            assert ok(again, operation, first.status_code) == out and again["Idempotent-Replayed"] == "true"
            assert again.get("ETag") == first.get("ETag")
            other = (record, _changed(data)) if data else (uuid.uuid4(), data)
            refused(call(c, operation, *other, **headers), operation, 422, "IDEMPOTENCY_KEY_REUSED")


def _changed(data: dict[str, Any]) -> dict[str, Any]:
    """Another request of the same shape."""
    for rows in ("lines", "outcomes"):
        if rows in data:
            first = data[rows][0]
            change = {"qty": 9} if "qty" in first else {"shipment_line_id": uuid.uuid4()}
            return {**data, rows: [{**first, **change}]}
    for key, value in {
        "reason": "SYN other",
        "name_fa": "SYN other",
        "status": "ACTIVE",
        "planned_date": "2030-01-02",
        "erp_document_ref": "SYN-FG-2",
        "left_at": "2030-01-02T00:00:00Z",
        "counted_qty": 7,
        "qty": 7,
        "location_id": uuid.uuid4(),
    }.items():
        if key in data:
            return {**data, key: value}
    raise AssertionError(data)


def test_a_refusal_is_the_stored_answer_of_its_key(w: World, ln: CustomerOrderLine) -> None:
    """As in the whole API (REV-0012): after a refusal the client sends a new key."""
    c, headers = cl(w.co), idem()
    full = f9.shipment_for(ln, 10)
    r = call(c, "createShipment", None, plan(ln, 1), **headers)
    refused(r, "createShipment", 409, "STATE_TRANSITION_NOT_ALLOWED", "SHIP_EXCEEDS_ORDER")
    ok(call(c, "cancelShipment", full, {"reason": NOTE}), "cancelShipment")
    again = call(c, "createShipment", None, plan(ln, 1), **headers)
    assert again["Idempotent-Replayed"] == "true" and body(again) == body(r)
    ok(call(c, "createShipment", None, plan(ln, 1)), "createShipment", 201)


def test_a_stale_version_is_412() -> None:
    w = depot()
    given = everything(w)
    with Unchanged():
        for operation in ON_A_RECORD:
            record, data = given[operation]
            record.refresh_from_db()
            c = cl(doer(w, operation))
            r = call(c, operation, record, data, HTTP_IF_MATCH=f'"{record.row_version + 1}"')
            refused(r, operation, 412, "VERSION_CONFLICT")


def test_two_requests_at_once(w: World, ln: CustomerOrderLine) -> None:
    """The same key: one record. Two matches of one document line of 5: one gets it, the other is refused."""
    data, headers = plan(ln, 1), idem()
    clients = [cl(w.co), cl(w.co)]
    both = run_concurrently(lambda i: call(clients[i], "createShipment", None, data, **headers), 2)
    assert DispatchShipment.objects.count() == 1
    for r in both:
        if r.status_code == 409:  # the first was still running
            refused(r, "createShipment", 409, "IDEMPOTENCY_IN_PROGRESS")
        else:
            ok(r, "createShipment", 201)
    assert 201 in {r.status_code for r in both}

    dl = f9.document_for(ln, 5)
    plans = [f9.shipment_for(ln, 3), f9.shipment_for(ln, 3)]
    clients = [cl(w.wo), cl(w.wo2)]
    both = run_concurrently(
        lambda i: call(clients[i], "matchShipmentDocument", plans[i], match(plans[i], dl)), 2
    )
    assert sorted(r.status_code for r in both) == [200, 409], [r.content for r in both]
    lost = next(r for r in both if r.status_code == 409)
    refused(lost, "matchShipmentDocument", 409, "STATE_TRANSITION_NOT_ALLOWED", "DOCUMENT_QTY_EXCEEDED")
    assert f9.drawn(dl) == 3


# ------------------------------------------------------------------------------------------- sales documents
def test_fg02_the_same_document_again_is_200_and_other_content_409(w: World, ln: CustomerOrderLine) -> None:
    operation, data = "enterSalesDocument", document(ln, 10, no="SYN-7")
    first = ok(call(cl(w.co), operation, None, data), operation, 201)
    assert first["warnings"] == [] and first["entered_by"] == str(w.co.pk)
    second, headers = cl(w.co2), idem()
    events = OutboxEvent.objects.count()
    again = ok(call(second, operation, None, {**data, "document_no": " syn-7 "}, **headers), operation)
    assert again == first and OutboxEvent.objects.count() == events
    # an accepted write leaves one audit row, here one that says that nothing was done
    entry = AuditEvent.objects.order_by("-chain_seq").first()
    assert entry is not None and entry.action == "dispatch.sales_document.repeat"
    assert (entry.resource_id, entry.scope) == (first["sales_document_id"], {"effect": "none"})
    r = call(second, operation, None, {**data, "document_no": " syn-7 "}, **headers)
    assert ok(r, operation) == first and r["Idempotent-Replayed"] == "true"
    other, headers = document(ln, 9, no="SYN-7"), idem()
    conflict = (operation, 409, "STATE_TRANSITION_NOT_ALLOWED", "ERP_DOCUMENT_CONFLICT")
    out = refused(call(second, operation, None, other, **headers), *conflict)
    assert out["errors"][0]["field"] == "document_no"
    with Unchanged():
        r = call(second, operation, None, other, **headers)
        assert refused(r, *conflict) == out and r["Idempotent-Replayed"] == "true"
        refused(call(second, operation, None, other), *conflict)
    assert OutboxEvent.objects.filter(event_type="dispatch.sales_document.conflicted").count() == 1
    kept = ok(call(cl(w.co), "getSalesDocument", _doc(first)), "getSalesDocument")
    assert kept == {**kept, "state": "CONFLICT", "lines": first["lines"]}  # DEC-148: stopped


def test_warnings_are_in_the_answer(w: World, ln: CustomerOrderLine) -> None:
    c, operation = cl(w.co), "enterSalesDocument"
    old = ok(call(c, operation, None, document(ln, no="SYN9")), operation, 201)
    ok(call(c, "cancelSalesDocument", _doc(old), {"reason": NOTE}), "cancelSalesDocument")
    near = ok(call(c, operation, None, document(ln, no="0SYN9")), operation, 201)
    assert near["warnings"] == []
    data, headers = document(ln, no="SYN9"), idem()
    out = ok(call(c, operation, None, data, **headers), operation, 201)
    assert out["warnings"] == ["NUMBER_OF_CANCELLED_DOCUMENT", "SIMILAR_NUMBER"]
    assert set(out["similar_document_ids"]) == {old["sales_document_id"], near["sales_document_id"]}
    assert ok(call(c, operation, None, data, **headers), operation, 201) == out  # stored with the answer
    assert ok(call(c, operation, None, data), operation)["warnings"] == out["warnings"]  # and at a repeat
    seen = ok(call(c, "getSalesDocument", _doc(out)), "getSalesDocument")
    assert "warnings" not in seen and seen["similar_document_ids"] == out["similar_document_ids"]


# ---------------------------------------------------------------------------------- before anything has left
def test_a_plan_shows_that_nothing_is_picked_or_delivered(w: World, ln: CustomerOrderLine) -> None:
    c = cl(w.wo)
    sh = matched(w, ln, 3)
    f9.cancel(f9.shipment_for(ln, 2))
    line = ok(call(c, "getShipment", sh), "getShipment")["lines"][0]
    assert ok(call(c, "listShipments", None, {"state": "DOCUMENT_MATCHED"}), "listShipments")["items"][0][
        "lines"
    ] == [line]
    assert line["actual_grades"] == [] == line["picks"] and line["qty"] == 3
    assert (line["received_qty"], line["refused_qty"], line["lost_qty"]) == (0, 0, 0)
    (row,) = ok(call(c, "listOpenCommitments"), "listOpenCommitments")["items"]
    assert (row["ordered_qty"], row["planned_qty"]) == (10, 3)
    assert row["quantities"] == {
        "ordered_qty": 10,
        "in_transit_qty": 0,
        "delivered_qty": 0,
        "net_shipped_qty": 0,
        "outstanding_qty": 10,
    }
    out = ok(call(c, "checkShipmentEligibility", sh), "checkShipmentEligibility")
    assert out["eligible"] is False and out["checked_at"].endswith("Z")
    assert out["not_checked"] == []
    assert out["findings"] == [
        {"shipment_line_id": line["shipment_line_id"], "reason": reason}
        for reason in ("SERIAL_NOT_SHIPPABLE", "STOCK_NOT_AVAILABLE")
    ]
    # the answer is the view of the engine, nothing added and nothing changed
    assert line == plain(reads.get_shipment(w.wo.caller, sh.pk))["lines"][0]
    assert row == {**plain(reads.list_open_commitments(w.wo.caller))[0], "hidden_by_count": None}


# ------------------------------------------------------------------------------------------- lists
def test_lists_page_by_cursor_in_the_order_of_the_engine(w: World) -> None:
    lines = f9.order_lines(3)
    for ln in lines:
        f9.location()
        matched(w, ln, 1)
    c, who = cl(w.wo), w.wo.caller
    for operation, key, read in (
        ("listFgLocations", "location_id", reads.list_locations),
        ("listSalesDocuments", "sales_document_id", reads.list_sales_documents),
        ("listShipments", "shipment_id", reads.list_shipments),
        ("listOpenCommitments", "order_line_id", reads.list_open_commitments),
    ):
        expected = [str(x[key]) for x in read(who)]
        assert len(expected) == 3, operation
        got, cursor = [], None
        for _ in range(3):
            page = ok(
                call(c, operation, None, {"page_size": 1, **({"cursor": cursor} if cursor else {})}),
                operation,
            )
            assert page["page"]["page_size"] == 1 and len(page["items"]) == 1
            got.append(page["items"][0][key])
            cursor = page["page"]["next_cursor"]
        assert got == expected and cursor is None, operation
        everything = ok(call(c, operation), operation)
        assert [x[key] for x in everything["items"]] == expected
        assert everything["page"] == {"page_size": 25, "next_cursor": None}
        for bad in ({"cursor": "tampered"}, {"cursor": "x" * 513}, {"page_size": 0}, {"page_size": 101}):
            refused(call(c, operation, None, bad), operation, 400, "VALIDATION_FAILED")
        counts = []
        for size in (1, 3):
            with CaptureQueriesContext(connection) as seen:
                ok(call(c, operation, None, {"page_size": size}), operation)
            counts.append(len(seen))
        assert counts[0] == counts[1], operation


def test_rows_of_one_moment_are_neither_lost_nor_repeated(w: World) -> None:
    """The cursor holds a time; rows with the same time are told apart by their id."""
    cust = f9.order_lines()[0].order.customer
    made = [f9.shipment(cust) for _ in range(5)]
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE dispatch_shipment DISABLE TRIGGER USER")
        cur.execute("UPDATE dispatch_shipment SET created_at = '2030-01-01T00:00:00Z'")
        cur.execute("ALTER TABLE dispatch_shipment ENABLE TRIGGER USER")
    got, cursor = [], None
    while True:
        query = {"page_size": 2, **({"cursor": cursor} if cursor else {})}
        page = ok(call(cl(w.wo), "listShipments", None, query), "listShipments")
        got += [x["shipment_id"] for x in page["items"]]
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    assert got == sorted(str(s.pk) for s in made)


def test_filters(w: World) -> None:
    a, b = f9.order_lines()[0], f9.order_lines()[0]
    one, two = matched(w, a, 1), f9.shipment_for(b, 1)
    c = cl(w.wo)

    def ids(operation: str, key: str, **query: Any) -> list[str]:
        return [x[key] for x in ok(call(c, operation, None, query), operation)["items"]]

    def shipped(**query: Any) -> list[str]:
        return ids("listShipments", "shipment_id", **query)

    assert shipped(serial_id=a.serial_id) == [str(one.pk)] == shipped(state="DOCUMENT_MATCHED")
    assert shipped(customer_id=b.order.customer_id) == [str(two.pk)]
    assert shipped(serial_id=a.serial_id, state="DRAFT") == [] == shipped(serial_id=uuid.uuid4())
    assert len(ids("listSalesDocuments", "sales_document_id", serial_id=a.serial_id)) == 1
    assert ids("listSalesDocuments", "sales_document_id", serial_id=b.serial_id) == []
    for query in ({"serial_id": b.serial_id}, {"customer_id": b.order.customer_id}):
        assert ids("listOpenCommitments", "order_line_id", **query) == [str(b.pk)]
    for operation, query in (
        ("listShipments", {"state": "GONE"}),
        ("listShipments", {"serial_id": "x"}),
        ("listShipments", {"customer_id": "x"}),
        ("listSalesDocuments", {"serial_id": ""}),
        ("listOpenCommitments", {"customer_id": "1"}),
    ):
        out = refused(call(c, operation, None, query), operation, 400, "VALIDATION_FAILED")
        assert [e["field"] for e in out["errors"]] == list(query)


# ------------------------------------------------------------------------------------------- refusals
def test_every_reason_arrives_with_its_code_and_without_content(w: World, ln: CustomerOrderLine) -> None:
    """Reason and code as in the contract; no number, quantity or name in a refusal."""
    other = f9.order_lines()[0]
    co, wo, wm, both = cl(w.co), cl(w.wo), cl(w.wm), cl(w.both)
    dl, small = f9.document_for(ln, 10), f9.document_for(ln, 1)
    foreign, dead = f9.document_for(other), f9.document_for(ln)
    f9.cancel(dead.sales_document)
    sh, done = f9.shipment_for(ln, 3), matched(w, ln, 1)
    twin = f9.shipment(ln.order.customer)
    f9.shipment_line(twin, ln, 1, 1)
    f9.shipment_line(twin, ln, 1, 2)
    loc = f9.location(code="SYN-FG-TAKEN")
    used = DispatchSalesDocument.objects.get(state="MATCHED")
    own = ok(call(both, "enterSalesDocument", None, document(ln)), "enterSalesDocument", 201)
    own_line = _line(own)
    taken = document(ln, 9, no="SYN-SECRET-4711")
    ok(call(co, "enterSalesDocument", None, taken), "enterSalesDocument", 201)
    m, (first, _second) = "matchShipmentDocument", f9.sh_lines(twin)
    half = {"lines": [{"shipment_line_id": str(first.pk), "document_line_id": str(dl.pk)}]}
    new_loc = {"code": loc.code, "name_fa": NOTE, "kind": "STORAGE"}
    mixed = document(ln, 7, no="SYN-SECRET-4712") | {"customer_id": str(other.order.customer_id)}
    changed = {**taken, "lines": [{**taken["lines"][0], "qty": 8}]}
    cases: list[tuple[str, Any, str, Any, Any]] = [
        ("ERP_DOCUMENT_REQUIRED", wo, m, twin, half),
        ("ERP_DOCUMENT_CONFLICT", co, "enterSalesDocument", None, changed),  # stopped before, see below
        ("DOCUMENT_QTY_EXCEEDED", wo, m, sh, match(sh, small)),
        ("DOCUMENT_SERIAL_MISMATCH", wo, m, sh, match(sh, foreign)),
        ("DOCUMENT_SERIAL_MISMATCH", co, "enterSalesDocument", None, mixed),
        ("SHIP_EXCEEDS_ORDER", co, "createShipment", None, plan(ln, 10)),
        ("SALES_DOCUMENT_NOT_VALID", wo, m, sh, match(sh, dead)),
        ("SALES_DOCUMENT_IN_USE", co, "cancelSalesDocument", used, {"reason": NOTE}),
        ("APPROVER_IS_MAKER", both, m, sh, match(sh, own_line)),
        ("STATE_NOT_ALLOWED", co, "updateShipment", done, {"planned_date": "2030-01-01"}),
        ("STATE_NOT_ALLOWED", co, "reopenShipmentDraft", sh, {"reason": NOTE}),
        ("CODE_ALREADY_EXISTS", wm, "createFgLocation", None, new_loc),
        ("REQUIRED", wm, "updateFgLocation", loc, {}),
        ("REQUIRED", co, "updateShipment", sh, {}),
        ("REQUIRED", co, "cancelShipment", sh, {"reason": "   "}),
        ("INVALID", co, "createShipment", None, plan(other) | {"customer_id": str(ln.order.customer_id)}),
    ]
    codes = {"APPROVER_IS_MAKER": (403, "SELF_APPROVAL_FORBIDDEN")}
    for reason in ("DOCUMENT_SERIAL_MISMATCH", "CODE_ALREADY_EXISTS", "REQUIRED", "INVALID"):
        codes[reason] = (400, "VALIDATION_FAILED")
    refused(  # the first conflict is the one that writes
        call(co, "enterSalesDocument", None, changed),
        "enterSalesDocument",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "ERP_DOCUMENT_CONFLICT",
    )
    with Unchanged():
        for reason, c, operation, record, data in cases:
            r = call(c, operation, record, data)
            refused(r, operation, *codes.get(reason, (409, "STATE_TRANSITION_NOT_ALLOWED")), reason)
            text = r.content.decode()
            assert not [x for x in ("SECRET", loc.code, NOTE, ln.serial.serial_number) if x in text], text
    # an unknown customer, serial or document line in a body is 404
    for operation, record, data in (
        ("createShipment", None, plan(ln, 1) | {"customer_id": str(uuid.uuid4())}),
        ("createShipment", None, plan(ln, 1) | {"lines": [{"serial_id": str(uuid.uuid4()), "qty": 1}]}),
        ("enterSalesDocument", None, document(ln) | {"customer_id": str(uuid.uuid4())}),
    ):
        refused(call(co, operation, record, data), operation, 404, "NOT_FOUND")
    gone = {"lines": [{**match(sh, dl)["lines"][0], "document_line_id": str(uuid.uuid4())}]}
    refused(call(wo, m, sh, gone), m, 404, "NOT_FOUND")


def test_a_wrong_body_is_400_with_its_field(w: World, ln: CustomerOrderLine) -> None:
    doc, shp = document(ln), plan(ln)
    loc = {"code": "SYN-1", "name_fa": NOTE, "kind": "STORAGE"}
    line = shp["lines"][0]
    cases: list[tuple[str, Any, str]] = [
        ("createFgLocation", {**loc, "kind": "SHELF"}, "kind"),
        ("createFgLocation", {**loc, "code": 12}, "code"),
        ("createFgLocation", {**loc, "name_fa": "SYN\x00"}, "name_fa"),
        ("createFgLocation", {**loc, "name_fa": "SYN\ud800"}, "name_fa"),
        ("createFgLocation", {**loc, "\ud800": "\ud800"}, "body"),
        ("createFgLocation", ["SYN"], "body"),
        ("enterSalesDocument", {**doc, "state": "MATCHED"}, "state"),
        ("enterSalesDocument", {**doc, "entered_by": str(w.wo.pk)}, "entered_by"),
        ("enterSalesDocument", {**doc, "fiscal_year": "13"}, "fiscal_year"),
        ("enterSalesDocument", {**doc, "document_no": "\u200c"}, "document_no"),
        ("enterSalesDocument", {**doc, "lines": []}, "lines"),
        ("enterSalesDocument", {**doc, "lines": doc["lines"] * 2}, "lines"),
        ("createShipment", {**shp, "planned_date": None}, "planned_date"),
        ("createShipment", {**shp, "planned_date": "2030-02-30"}, "planned_date"),
        ("createShipment", {**shp, "lines": [{**line, "qty": 0}]}, "lines[0].qty"),
        ("createShipment", {**shp, "lines": [{**line, "qty": 1.5}]}, "lines[0].qty"),
        ("createShipment", {**shp, "lines": [{**line, "qty": True}]}, "lines[0].qty"),
        ("createShipment", {**shp, "lines": [{**line, "serial_id": "x\ud800"}]}, "lines"),
        ("createShipment", {**shp, "lines": [line] * 201}, "lines"),
    ]
    with Unchanged():
        for operation, data, field in cases:
            r = call(cl(w.wm if operation == "createFgLocation" else w.co), operation, None, data)
            out = refused(r, operation, 400, "VALIDATION_FAILED")
            assert [e["field"] for e in out["errors"]] == [field], (operation, out)
        c = cl(w.co)
        for raw, kind in ((b"{", "application/json"), (json.dumps(shp).encode(), "text/plain")):
            r = c.post(API + url("createShipment"), raw, content_type=kind, **idem())
            refused(r, "createShipment", 400, "VALIDATION_FAILED")


# ------------------------------------------------------------------------------------------- other
def test_a_new_draft_and_its_change(w: World) -> None:
    a, b = f9.order_lines(2)
    c = cl(w.co)
    sh = ok(call(c, "createShipment", None, plan(a, 2, planned_date="2030-01-05")), "createShipment", 201)
    assert (sh["state"], sh["planned_date"], sh["dispatched_at"]) == ("DRAFT", "2030-01-05", None)
    r = call(c, "updateShipment", _sh(sh), {"lines": plan(b, 4)["lines"]})
    out = ok(r, "updateShipment")
    assert out["planned_date"] == "2030-01-05" and out["row_version"] > sh["row_version"]
    assert [(x["serial_id"], x["qty"]) for x in out["lines"]] == [(str(b.serial_id), 4)]
    assert ok(call(c, "getShipment", _sh(sh)), "getShipment") == out
    wm = cl(w.wm)
    loc = ok(
        call(wm, "createFgLocation", None, {"code": "syn-a", "name_fa": NOTE, "kind": "QUARANTINE"}),
        "createFgLocation",
        201,
    )
    assert (loc["code"], loc["status"], loc["row_version"]) == ("SYN-A", "ACTIVE", 1)
    row = FgLocation.objects.get(pk=loc["location_id"])
    assert (
        ok(call(wm, "updateFgLocation", row, {"name_fa": "SYN B"}), "updateFgLocation")["name_fa"] == "SYN B"
    )
    assert (
        ok(call(wm, "updateFgLocation", row, {"status": "RETIRED"}), "updateFgLocation")["status"]
        == "RETIRED"
    )


def test_a_writer_without_the_read_permission_still_gets_his_answer(w: World, ln: CustomerOrderLine) -> None:
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER USER")
        RolePermission.objects.filter(
            permission_id=ACTION["getShipment"], role__code="commercial_officer"
        ).delete()
        cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER USER")
    c = cl(w.co)
    sh = ok(call(c, "createShipment", None, plan(ln)), "createShipment", 201)
    refused(call(c, "getShipment", _sh(sh)), "getShipment", 403, "ACCESS_DENIED")


def test_the_log_has_no_content(w: World, ln: CustomerOrderLine) -> None:
    lines: list[str] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(self.format(record))

    keep = Keep()
    keep.setFormatter(JsonFormatter())
    log = logging.getLogger("aleekhan")
    log.addHandler(keep)
    level = log.level
    log.setLevel(logging.DEBUG)
    try:
        c = cl(w.co)
        ok(call(c, "enterSalesDocument", None, document(ln, 7, no="SYN-SECRET-1")), "enterSalesDocument", 201)
        call(c, "enterSalesDocument", None, document(ln, 8, no="SYN-SECRET-1"))
        call(c, "createShipment", None, plan(ln, 11))
    finally:
        log.removeHandler(keep)
        log.setLevel(level)
    assert len(lines) >= 3 and "SECRET" not in "".join(lines), lines
    assert all("qty" not in x and str(ln.serial_id) not in x for x in lines)
