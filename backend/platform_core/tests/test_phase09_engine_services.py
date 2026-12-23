"""PHASE_09 / 09.3 part A (work-ahead): use cases on the test database, no HTTP. Commands go through
``World.do``: audit and event written, person named, replay without a second effect, changed argument 422.
Permissions exist only through the seed of ``phase09_world``. SYNTHETIC values only."""

from __future__ import annotations

import inspect
import random
import re
import uuid
from collections import Counter
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection, transaction
from django.db.models import Sum
from django.test.utils import CaptureQueriesContext

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.devtools.phase02_engine import holder
from platform_core.dispatch import commands
from platform_core.dispatch.commands import DB_RULES
from platform_core.dispatch.models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
)
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import documents, locations, reads, shipments
from platform_core.engine.errors import AleekhanError
from platform_core.identity.models import Permission
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent

from .phase09_world import COMMANDS, GUARD, NOTE, TABLES, YEAR, World, codes, pairs, refused, rows, world
from .test_api_contract_planned_phase09 import fragment
from .test_phase09_schema import _new_order_version

pytestmark = pytest.mark.django_db
SCHEMAS = fragment()["components"]["schemas"]


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def ln() -> CustomerOrderLine:
    return f9.order_lines()[0]


def _doc(ln: CustomerOrderLine, **over: Any) -> dict[str, Any]:
    line = {"line_no": 1, "serial_id": ln.serial_id, "qty": 10}
    return {
        "fiscal_year": YEAR,
        "document_no": "syn-12",
        "customer_id": ln.order.customer_id,
        "lines": [line],
        **over,
    }


def _plan(ln: CustomerOrderLine, qty: Any = 3, **over: Any) -> dict[str, Any]:
    return {
        "customer_id": ln.order.customer_id,
        "lines": [{"serial_id": ln.serial_id, "qty": qty}],
        **over,
    }


def _state(obj: Any) -> str:
    return str(type(obj)._default_manager.get(pk=obj.pk).state)


def _matched(w: World, ln: CustomerOrderLine, qty: int = 3, dl: Any = None) -> DispatchShipment:
    sh = w.shipment((ln, qty))
    w.do(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, dl or w.document(ln)))
    return sh


# ------------------------------------------------------------------------------------------- access
def _attempts(w: World, ln: CustomerOrderLine) -> dict[str, tuple[list[Any], dict[str, Any]]]:
    """One valid call of every command."""
    dl, sh, loc = f9.document_for(ln), f9.shipment_for(ln, 1), f9.location()
    ready = f9.match(f9.shipment_for(ln, 1), [f9.document_for(ln)])
    return {
        "createFgLocation": ([], {"code": "SYN-1", "name_fa": NOTE, "kind": "STORAGE"}),
        "updateFgLocation": ([loc], {"status": "RETIRED"}),
        "enterSalesDocument": ([], _doc(ln)),
        "cancelSalesDocument": ([f9.document_for(ln).sales_document], {"reason": NOTE}),
        "createShipment": ([], _plan(ln, 1)),
        "updateShipment": ([f9.shipment_for(ln, 1)], {"planned_date": "2030-01-01"}),
        "matchShipmentDocument": ([sh], {"lines": pairs(sh, dl)}),
        "reopenShipmentDraft": ([ready], {"reason": NOTE}),
        "cancelShipment": ([f9.shipment_for(ln, 1)], {"reason": NOTE}),
    }


MAY = {  # planned roles of the contract
    "createFgLocation": {"wm"},
    "updateFgLocation": {"wm"},
    "enterSalesDocument": {"co", "both"},
    "cancelSalesDocument": {"co", "both"},
    "createShipment": {"co", "wo", "both"},
    "updateShipment": {"co", "wo", "both"},
    "matchShipmentDocument": {"wo", "both"},
    "reopenShipmentDraft": {"co", "wo", "both"},
    "cancelShipment": {"co", "wo", "both"},
}


@pytest.mark.parametrize("operation", sorted(COMMANDS))
def test_a_command_is_open_to_its_roles_only(w: World, ln: CustomerOrderLine, operation: str) -> None:
    args, kw = _attempts(w, ln)[operation]
    fn = COMMANDS[operation]
    for name in ("co", "wo", "wm", "both", "nobody"):
        if name not in MAY[operation]:
            refused(lambda n=name: w.call(fn, getattr(w, n), *args, **kw), code="ACCESS_DENIED")  # type: ignore[misc]
    refused(lambda: w.call(fn, w.unit, *args, **kw), code="NOT_FOUND")  # the action, but not this record
    for name in sorted(MAY[operation]):
        with transaction.atomic():
            w.do(fn, getattr(w, name), *args, **kw)
            transaction.set_rollback(True)


def test_the_permission_is_asked_before_the_arguments(w: World) -> None:
    for fn in COMMANDS.values():
        blank = {
            p: None
            for p in inspect.signature(fn).parameters
            if p not in ("caller", "idempotency_key", "request_id")
        }
        refused(
            lambda f=fn, b=blank: f(w.nobody.caller, **b, idempotency_key=None),  # type: ignore[misc]
            code="ACCESS_DENIED",
        )


def test_nobody_holds_these_permissions_in_the_product(ln: CustomerOrderLine) -> None:
    """Without the test seed the permissions do not exist: 403 for every command and read."""
    assert not Permission.objects.filter(action__regex=r"^(fg|dispatch)\.").exists()
    who = holder("commercial_officer", "warehouse_officer", "warehouse_manager", "owner_admin")
    out = World.__new__(World)
    for operation, (args, kw) in _attempts(out, ln).items():
        refused(lambda o=operation, a=args, k=kw: out.call(COMMANDS[o], who, *a, **k), code="ACCESS_DENIED")  # type: ignore[misc]
    sh = f9.shipment_for(ln, 1)
    for read in _reads(sh, f9.document_for(ln).sales_document).values():
        refused(lambda r=read: r(who.caller), code="ACCESS_DENIED")  # type: ignore[misc]


def _reads(sh: DispatchShipment, doc: DispatchSalesDocument) -> dict[str, Callable[[Any], Any]]:
    return {
        "listFgLocations": reads.list_locations,
        "listSalesDocuments": reads.list_sales_documents,
        "getSalesDocument": lambda c: reads.get_sales_document(c, doc.pk),
        "listShipments": reads.list_shipments,
        "getShipment": lambda c: reads.get_shipment(c, sh.pk),
        "listOpenCommitments": reads.list_open_commitments,
        "checkShipmentEligibility": lambda c: reads.check_shipment_eligibility(c, sh.pk),
    }


def test_reads_are_403_without_the_permission_and_empty_or_404_outside_the_scope(
    w: World, ln: CustomerOrderLine
) -> None:
    f9.location()
    sh, doc = f9.shipment_for(ln), f9.document_for(ln).sales_document
    for name, read in _reads(sh, doc).items():
        refused(lambda r=read: r(w.nobody.caller), code="ACCESS_DENIED")  # type: ignore[misc]
        assert read(w.wo.caller), name
        if name.startswith("list"):
            assert read(w.unit.caller) == [], name
        else:
            refused(lambda r=read: r(w.unit.caller), code="NOT_FOUND")  # type: ignore[misc]
    refused(lambda: reads.get_shipment(w.wo.caller, uuid.uuid4()), code="NOT_FOUND")
    refused(lambda: reads.get_sales_document(w.wo.caller, "x"), R9.INVALID)


def test_key_and_version_are_required(w: World, ln: CustomerOrderLine) -> None:
    sh = f9.shipment_for(ln)
    cancel = shipments.cancel_shipment

    def call(**kw: Any) -> Any:
        return w.call(cancel, w.wo, sh, reason=NOTE, **kw)

    refused(lambda: call(idempotency_key=None), code="IDEMPOTENCY_KEY_REQUIRED")
    refused(lambda: call(idempotency_key="x"), R9.INVALID)
    refused(lambda: call(expected_version=None), code="PRECONDITION_REQUIRED")
    refused(lambda: call(expected_version=sh.row_version + 1), code="VERSION_CONFLICT")
    refused(lambda: call(expected_version=True), R9.INVALID)
    refused(
        lambda: cancel(
            w.wo.caller, uuid.uuid4(), reason=NOTE, expected_version=1, idempotency_key=uuid.uuid4()
        ),
        code="NOT_FOUND",
    )


def test_a_refused_command_does_not_use_up_its_key(w: World, ln: CustomerOrderLine) -> None:
    key = uuid.uuid4()
    first = w.shipment((ln, 8))
    refused(
        lambda: w.call(shipments.create_shipment, w.wo, **_plan(ln, 3), idempotency_key=key),
        R9.SHIP_EXCEEDS_ORDER,
    )
    w.do(shipments.cancel_shipment, w.wo, first, reason=NOTE)
    assert w.call(shipments.create_shipment, w.wo, **_plan(ln, 3), idempotency_key=key).state == "DRAFT"


def test_a_key_belongs_to_one_person_and_one_operation(w: World, ln: CustomerOrderLine) -> None:
    key = uuid.uuid4()
    a = w.call(shipments.create_shipment, w.wo, **_plan(ln, 1), idempotency_key=key)
    b = w.call(shipments.create_shipment, w.wo2, **_plan(ln, 1), idempotency_key=key)
    assert a.id != b.id and not b.replayed
    sh = DispatchShipment.objects.get(pk=a.id)
    refused(
        lambda: w.call(shipments.cancel_shipment, w.wo, sh, reason=NOTE, idempotency_key=key),
        code="IDEMPOTENCY_KEY_REUSED",
    )


def test_a_command_inside_an_outer_transaction_rolls_back_with_it(w: World, ln: CustomerOrderLine) -> None:
    before = rows()
    with pytest.raises(RuntimeError), transaction.atomic():
        w.call(shipments.create_shipment, w.wo, **_plan(ln))
        raise RuntimeError("SYNTHETIC")
    assert rows() == before


# ------------------------------------------------------------------------------------------- locations
def test_location_life(w: World) -> None:
    out = w.do(locations.create_location, w.wm, code=" syn-a1 ", name_fa=f" {NOTE} ", kind="QUARANTINE")
    loc = FgLocation.objects.get(pk=out.id)
    assert (loc.code, loc.name_fa, loc.kind, loc.status) == ("SYN-A1", NOTE, "QUARANTINE", "ACTIVE")
    w.do(locations.update_location, w.wm, loc, name_fa="نام ساختگی")
    w.do(locations.update_location, w.wm, loc, status="ACTIVE", name_fa="نام دوم")
    refused(lambda: w.call(locations.update_location, w.wm, loc), R9.REQUIRED)
    w.do(locations.update_location, w.wm, loc, status="RETIRED", name_fa="نام سوم")
    assert (loc.name_fa, loc.status) == ("نام سوم", "RETIRED")
    for change in ({"status": "ACTIVE"}, {"name_fa": NOTE}, {"status": "RETIRED"}):
        refused(lambda c=change: w.call(locations.update_location, w.wm, loc, **c), R9.STATE_NOT_ALLOWED)  # type: ignore[misc]
    events = OutboxEvent.objects.filter(aggregate_id=str(loc.pk)).order_by("id")
    assert [e.event_type for e in events] == [
        f"fg.location.{v}" for v in ("created", "updated", "updated", "retired")
    ]
    names = [NOTE, "نام ساختگی", "نام دوم", "نام سوم"]
    audit = AuditEvent.objects.filter(resource_id=str(loc.pk)).order_by("resource_version")
    assert [(a.after or {})["name_fa"] for a in audit] == names  # REV-0957
    assert [(a.before or {}).get("name_fa") for a in audit] == [None, *names[:-1]]


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        ({"code": " "}, R9.REQUIRED),
        ({"code": "x" * 33}, R9.INVALID),
        ({"name_fa": None}, R9.REQUIRED),
        ({"name_fa": "x" * 101}, R9.INVALID),
        ({"kind": "OTHER"}, R9.INVALID),
        ({"code": "ß" * 32}, R9.INVALID),  # longer in capital letters (REV-0951)
        ({"code": "\u200b\u200b"}, R9.INVALID),
        ({"code": "syn-used"}, R9.CODE_ALREADY_EXISTS),
    ],
)
def test_location_refusals(w: World, over: dict[str, Any], reason: R9) -> None:
    f9.location(code="SYN-USED")
    data = {"code": "SYN-B", "name_fa": NOTE, "kind": "STORAGE", **over}
    by = [GUARD] if reason is R9.CODE_ALREADY_EXISTS else []  # the unique code decides, also in a race
    refused(lambda: w.call(locations.create_location, w.wm, **data), reason, *by)


# ------------------------------------------------------------------------------------------- sales documents
def test_fg02_the_same_document_twice_is_one_record(w: World, ln: CustomerOrderLine) -> None:
    out = w.do(documents.enter_sales_document, w.co, **_doc(ln, document_no=" syn 0012 "))
    doc = DispatchSalesDocument.objects.get(pk=out.id)
    assert (doc.document_no, doc.document_no_raw, doc.source, doc.state) == (
        "SYN0012",
        "syn 0012",
        "MANUAL",
        "ENTERED",
    )
    assert doc.entered_by_id == doc.updated_by_id == w.co.pk and not out.unchanged

    before, keys = rows()[:-1], IdempotencyRecord.objects.count()
    events, audit = OutboxEvent.objects.count(), AuditEvent.objects.count()
    # another person types it again, with Persian digits: the same record, nothing added but the kept answer
    again = _doc(ln, document_no="SYN ۰۰۱۲", fiscal_year="۱۳۰۰")
    key = uuid.uuid4()
    same = w.call(documents.enter_sales_document, w.co2, **again, idempotency_key=key)
    assert same.id == out.id and same.unchanged and not same.replayed
    assert rows()[:-1] == before and IdempotencyRecord.objects.count() == keys + 1
    assert (OutboxEvent.objects.count(), AuditEvent.objects.count()) == (events, audit)
    replay = w.call(documents.enter_sales_document, w.co2, **again, idempotency_key=key)
    assert replay.replayed and replay.unchanged and replay.id == out.id
    refused(
        lambda: w.call(documents.enter_sales_document, w.co2, **_doc(ln), idempotency_key=key),
        code="IDEMPOTENCY_KEY_REUSED",
    )


def test_line_order_and_line_numbers(w: World) -> None:
    a, b = f9.order_lines(2)
    lines = [
        {"line_no": 2, "serial_id": str(b.serial_id), "qty": 4},
        {"line_no": 1, "serial_id": a.serial_id, "qty": 3},
    ]
    out = w.do(documents.enter_sales_document, w.co, **_doc(a, lines=lines))
    again = w.call(documents.enter_sales_document, w.co, **_doc(a, lines=lines[::-1]))
    assert again.id == out.id and again.unchanged  # the order of the message does not matter
    view = reads.get_sales_document(w.co.caller, out.id)
    assert [(x["line_no"], x["serial_id"], x["qty"], x["drawn_qty"]) for x in view["lines"]] == [
        (1, a.serial_id, 3, 0),
        (2, b.serial_id, 4, 0),
    ]


@pytest.mark.parametrize("change", ["qty", "serial", "line_no", "one_more", "customer"])
@pytest.mark.parametrize("state", ["ENTERED", "MATCHED"])
def test_other_content_under_the_same_number_stops_the_first_document(
    w: World, state: str, change: str
) -> None:
    """DEC-148: nothing is entered and the first record is stopped, with a trace of what was refused."""
    a, b = f9.order_lines(2)
    enter = documents.enter_sales_document
    out = w.call(enter, w.co, **_doc(a))
    doc = DispatchSalesDocument.objects.get(pk=out.id)
    dl = DispatchSalesDocumentLine.objects.get(sales_document=doc)
    sh = f9.shipment_for(a, 3)
    if state == "MATCHED":
        f9.match(sh, [dl])
    row = {"line_no": 1, "serial_id": a.serial_id, "qty": 10}
    other = {
        "qty": _doc(a, lines=[{**row, "qty": 9}]),
        "serial": _doc(a, lines=[{**row, "serial_id": b.serial_id}]),
        "line_no": _doc(a, lines=[{**row, "line_no": 2}]),
        "one_more": _doc(a, lines=[row, {"line_no": 2, "serial_id": b.serial_id, "qty": 1}]),
        "customer": _doc(f9.order_lines()[0]),
    }[change]
    again = w.do(enter, w.co2, **other)  # audit, event, replay and changed arguments are checked by ``do``
    assert (again.id, again.state, again.refusal) == (doc.pk, "CONFLICT", R9.ERP_DOCUMENT_CONFLICT)
    doc.refresh_from_db()
    assert (doc.state, doc.updated_by_id) == ("CONFLICT", w.co2.pk)
    assert DispatchSalesDocument.objects.count() == DispatchSalesDocumentLine.objects.count() == 1
    entry = AuditEvent.objects.get(action="dispatch.sales_document.conflict")
    lines = [{**x, "serial_id": str(x["serial_id"])} for x in other["lines"]]
    assert entry.before == {"state": state} and entry.after == {
        "state": "CONFLICT",
        "refused": {"customer_id": str(other["customer_id"]), "lines": lines},
    }
    # from now on every other content is refused without a write, the same content gives the stopped record
    refused(lambda: w.call(enter, w.co, **other), R9.ERP_DOCUMENT_CONFLICT)
    same = w.call(enter, w.co2, **_doc(a))
    assert (same.id, same.unchanged, same.state, same.refusal) == (doc.pk, True, "CONFLICT", None)
    # the way out: free the shipment, cancel the document, enter the right one
    if state == "MATCHED":
        found = reads.check_shipment_eligibility(w.wo.caller, sh.pk)["findings"]
        assert R9.SALES_DOCUMENT_NOT_VALID.value in [f["reason"] for f in found]
        cancel = documents.cancel_sales_document
        refused(lambda: w.call(cancel, w.co, doc, reason=NOTE), R9.SALES_DOCUMENT_IN_USE)
        w.do(shipments.reopen_shipment_draft, w.wo, sh, reason=NOTE)
    w.do(documents.cancel_sales_document, w.co, doc, reason=NOTE)
    assert w.do(enter, w.co, **other).warnings == ("NUMBER_OF_CANCELLED_DOCUMENT",)


def test_similar_and_cancelled_numbers_are_a_warning(w: World) -> None:
    ln, other = f9.order_lines()[0], f9.order_lines()[0]  # two customers
    enter = documents.enter_sales_document
    old = w.call(enter, w.co, **_doc(ln, document_no="syn-7"))
    w.call(enter, w.co, **_doc(other, document_no="syn-8"))
    assert old.warnings == ()
    # leading zero counts only at the start of the number, as DocumentKey.resembles says
    first = w.call(enter, w.co, **_doc(ln, document_no="0045"))
    zero = w.do(enter, w.co, **_doc(ln, document_no="45"))
    year = w.call(enter, w.co, **_doc(ln, document_no="45", fiscal_year="1301"))
    foreign = w.call(enter, w.co, **_doc(other, document_no="045"))
    assert first.warnings == () and foreign.warnings == ()  # another customer
    assert zero.warnings == year.warnings == ("SIMILAR_NUMBER",)
    view = reads.get_sales_document(w.wo.caller, zero.id)
    assert set(view["similar_document_ids"]) == {first.id, year.id}
    # on one page with every other document each keeps to its own customer and its own number
    alike = {
        v["sales_document_id"]: set(v["similar_document_ids"])
        for v in reads.list_sales_documents(w.wo.caller)
    }
    assert alike[zero.id] == {first.id, year.id} and alike[foreign.id] == alike[old.id] == set()

    doc = DispatchSalesDocument.objects.get(pk=old.id)
    w.do(documents.cancel_sales_document, w.co2, doc, reason=NOTE)
    new = w.do(
        enter, w.co, **_doc(other, document_no="syn-7")
    )  # the number is free, also for another customer
    assert new.id != old.id and new.warnings == ("NUMBER_OF_CANCELLED_DOCUMENT",)
    assert reads.get_sales_document(w.wo.caller, new.id)["similar_document_ids"] == [old.id]
    assert reads.get_sales_document(w.wo.caller, old.id)["similar_document_ids"] == []
    assert w.call(enter, w.co2, **_doc(other, document_no="syn-7")).warnings == new.warnings


_ROW = {"line_no": 1, "serial_id": "SERIAL", "qty": 1}


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        ({"fiscal_year": "130"}, R9.INVALID),
        ({"fiscal_year": None}, R9.REQUIRED),
        ({"document_no": "\u200f"}, R9.INVALID),
        ({"document_no": "\u3164\u2800"}, R9.INVALID),
        ({"document_no": "x" * 65}, R9.INVALID),
        ({"document_no": "1\x00"}, R9.INVALID),
        ({"document_no": 12}, R9.INVALID),
        ({"customer_id": "x"}, R9.INVALID),
        ({"lines": []}, R9.REQUIRED),
        ({"lines": [_ROW, _ROW]}, R9.INVALID),
        ({"lines": [{**_ROW, "qty": 0}]}, R9.INVALID),
        ({"lines": [{**_ROW, "qty": 1.0}]}, R9.INVALID),
        ({"lines": [{**_ROW, "line_no": 0}]}, R9.INVALID),
        ({"lines": [{**_ROW, "price": 1}]}, R9.INVALID),
        ({"lines": [{**_ROW, "serial_id": "OTHER"}]}, R9.DOCUMENT_SERIAL_MISMATCH),
    ],
)
def test_document_refusals(w: World, ln: CustomerOrderLine, over: dict[str, Any], reason: R9) -> None:
    ids = {"SERIAL": ln.serial_id, "OTHER": f9.order_lines()[0].serial_id}
    data = _doc(ln, **over)
    data["lines"] = [{**r, "serial_id": ids.get(r["serial_id"], r["serial_id"])} for r in data["lines"]]
    refused(lambda: w.call(documents.enter_sales_document, w.co, **data), reason)


def test_unknown_customer_or_serial_is_404(w: World, ln: CustomerOrderLine) -> None:
    gone = [{"line_no": 1, "serial_id": uuid.uuid4(), "qty": 1}]
    for over in ({"customer_id": uuid.uuid4()}, {"lines": gone}):
        refused(
            lambda o=over: w.call(documents.enter_sales_document, w.co, **_doc(ln, **o)),  # type: ignore[misc]
            code="NOT_FOUND",
        )


@pytest.mark.parametrize("case", ["customer", "serial", "foreign"])
def test_content_that_could_not_be_entered_does_not_stop_the_first_document(
    w: World, ln: CustomerOrderLine, case: str
) -> None:
    """REV-0960: the new content is checked before the known number is judged."""
    enter = documents.enter_sales_document
    pk = w.call(enter, w.co, **_doc(ln)).id
    serial = f9.order_lines()[0].serial_id if case == "foreign" else uuid.uuid4()
    bad = {"customer_id": uuid.uuid4()} if case == "customer" else {"lines": [{**_ROW, "serial_id": serial}]}
    attempt = lambda: w.call(enter, w.co2, **_doc(ln, **bad))  # noqa: E731
    if case == "foreign":
        refused(attempt, R9.DOCUMENT_SERIAL_MISMATCH)
    else:
        refused(attempt, code="NOT_FOUND")
    doc = DispatchSalesDocument.objects.get(pk=pk)
    assert (doc.state, doc.row_version) == ("ENTERED", 1)
    assert not AuditEvent.objects.filter(action="dispatch.sales_document.conflict").exists()


def test_a_document_is_cancelled_only_while_no_live_shipment_uses_it(w: World, ln: CustomerOrderLine) -> None:
    dl = w.document(ln)
    doc = dl.sales_document
    sh = _matched(w, ln, 3, dl)
    cancel = documents.cancel_sales_document
    refused(lambda: w.call(cancel, w.co, doc, reason=NOTE), R9.SALES_DOCUMENT_IN_USE)
    refused(lambda: w.call(cancel, w.co, doc, reason="no"), R9.REQUIRED)
    w.do(shipments.reopen_shipment_draft, w.wo, sh, reason=NOTE)
    out = w.do(cancel, w.co2, doc, reason=NOTE)
    assert out.state == "CANCELLED" and (doc.cancel_reason, doc.updated_by_id) == (NOTE, w.co2.pk)
    refused(lambda: w.call(cancel, w.co, doc, reason=NOTE), R9.STATE_NOT_ALLOWED)


def test_a_cancelled_shipment_does_not_hold_its_document(w: World, ln: CustomerOrderLine) -> None:
    dl = w.document(ln)
    w.do(shipments.cancel_shipment, w.wo, _matched(w, ln, 3, dl), reason=NOTE)
    out = w.do(documents.cancel_sales_document, w.co, dl.sales_document, reason=NOTE)
    assert out.state == "CANCELLED"


def test_a_conflict_ends_in_a_cancellation(w: World, ln: CustomerOrderLine) -> None:
    dl = w.document(ln)
    doc = f9.step(dl.sales_document, w.co.user, "CONFLICT")
    sh = w.shipment((ln, 1))
    refused(
        lambda: w.call(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, dl)),
        R9.SALES_DOCUMENT_NOT_VALID,
    )
    assert w.do(documents.cancel_sales_document, w.co2, doc, reason=NOTE).state == "CANCELLED"


# ------------------------------------------------------------------------------------------- shipment plans
def test_create_and_change_a_draft(w: World) -> None:
    a, b = f9.order_lines(2)
    lines = [{"serial_id": b.serial_id, "qty": 2}, {"serial_id": a.serial_id, "qty": 3}]
    out = w.do(shipments.create_shipment, w.co, **_plan(a, lines=lines, planned_date="2030-02-01"))
    sh = DispatchShipment.objects.get(pk=out.id)
    assert sh.state == "DRAFT" and sh.shipment_no.startswith("SH-") and len(sh.shipment_no) == 18
    assert [(x.line_no, x.serial_id, x.order_line_id, x.qty) for x in f9.sh_lines(sh)] == [
        (1, b.serial_id, b.pk, 2),
        (2, a.serial_id, a.pk, 3),
    ]
    update = shipments.update_shipment
    w.do(update, w.wo, sh, planned_date="2030-03-01")
    assert str(sh.planned_date) == "2030-03-01" and len(f9.sh_lines(sh)) == 2
    seen = AuditEvent.objects.get(action="dispatch.shipment.update")
    assert ((seen.before or {})["planned_date"], (seen.after or {})["planned_date"]) == (
        "2030-02-01",
        "2030-03-01",
    )
    # only the lines: the version still rises, so a second editor with the old version is refused
    old = sh.row_version
    w.do(update, w.wo2, sh, lines=[{"serial_id": a.serial_id, "qty": 10}])
    assert str(sh.planned_date) == "2030-03-01" and sh.updated_by_id == w.wo2.pk
    assert [(x.line_no, x.serial_id, x.qty) for x in f9.sh_lines(sh)] == [(1, a.serial_id, 10)]
    refused(
        lambda: w.call(update, w.wo, sh, planned_date="2030-04-01", expected_version=old),
        code="VERSION_CONFLICT",
    )
    refused(lambda: w.call(update, w.wo, sh), R9.REQUIRED)
    refused(lambda: w.call(update, w.wo, sh, lines=[]), R9.REQUIRED)
    refused(lambda: w.call(update, w.wo, sh, planned_date="soon"), R9.INVALID)


def test_all_drafts_of_a_serial_together_stay_within_the_order(w: World, ln: CustomerOrderLine) -> None:
    def create(*q: int) -> Any:
        lines = [{"serial_id": ln.serial_id, "qty": x} for x in q]
        return w.call(shipments.create_shipment, w.wo, **_plan(ln, lines=lines))

    refused(lambda: create(11), R9.SHIP_EXCEEDS_ORDER)
    refused(lambda: create(6, 5), R9.SHIP_EXCEEDS_ORDER)  # two lines of one serial are summed
    first = DispatchShipment.objects.get(pk=create(3, 4).id)
    refused(lambda: create(4), R9.SHIP_EXCEEDS_ORDER)
    create(3)
    change = shipments.update_shipment
    more = [{"serial_id": ln.serial_id, "qty": 8}]
    refused(lambda: w.call(change, w.wo, first, lines=more), R9.SHIP_EXCEEDS_ORDER)
    w.do(change, w.wo, first, lines=[{"serial_id": ln.serial_id, "qty": 7}])  # its own old lines do not count


def test_plan_refusals(w: World, ln: CustomerOrderLine) -> None:
    other = f9.order_lines()[0]
    create = shipments.create_shipment
    mixed = [{"serial_id": x.serial_id, "qty": 1} for x in (ln, other)]
    for over, reason in (
        ({"lines": mixed}, R9.INVALID),
        ({"customer_id": other.order.customer_id}, R9.INVALID),
        ({"lines": []}, R9.REQUIRED),
        ({"lines": [{"serial_id": ln.serial_id, "qty": True}]}, R9.INVALID),
        ({"lines": [{"serial_id": ln.serial_id, "qty": 1, "actual_grade": "A"}]}, R9.INVALID),
        ({"planned_date": "2030-13-01"}, R9.INVALID),
    ):
        refused(lambda o=over: w.call(create, w.wo, **_plan(ln, **o)), reason)  # type: ignore[misc]
    for gone in ({"customer_id": uuid.uuid4()}, {"lines": [{"serial_id": uuid.uuid4(), "qty": 1}]}):
        refused(lambda g=gone: w.call(create, w.wo, **_plan(ln, **g)), code="NOT_FOUND")  # type: ignore[misc]


def test_a_matched_or_cancelled_shipment_is_not_changed(w: World, ln: CustomerOrderLine) -> None:
    sh, change = _matched(w, ln), {"planned_date": "2030-01-01"}
    refused(lambda: w.call(shipments.update_shipment, w.wo, sh, **change), R9.STATE_NOT_ALLOWED)
    w.do(shipments.cancel_shipment, w.wo, sh, reason=NOTE)
    refused(lambda: w.call(shipments.update_shipment, w.wo, sh, **change), R9.STATE_NOT_ALLOWED)


# ------------------------------------------------------------------------------------------- match
def test_gate_three_and_seven_of_ten_with_one_document(w: World, ln: CustomerOrderLine) -> None:
    """FG-01 as far as planning goes: one document of 10 serves 3 and 7, then nothing more fits. That the
    goods left and the serial closed is part B."""
    dl = w.document(ln, 10)
    three = _matched(w, ln, 3, dl)
    assert f9.drawn(dl) == 3 and _state(dl.sales_document) == "MATCHED"
    seven = _matched(w, ln, 7, dl)
    assert f9.drawn(dl) == 10
    refused(lambda: w.shipment((ln, 1)), R9.SHIP_EXCEEDS_ORDER)
    # FG-02: the document arrives once more; it is the same record and draws nothing
    doc = dl.sales_document
    again = _doc(ln, document_no=doc.document_no)
    same = w.call(documents.enter_sales_document, w.co2, **again)
    assert same.id == doc.pk and same.unchanged and f9.drawn(dl) == 10
    (row,) = reads.list_open_commitments(w.wo.caller, serial_id=ln.serial_id)
    assert (row["ordered_qty"], row["planned_qty"]) == (10, 10)
    assert "outstanding_qty" in row["not_available"] and "outstanding_qty" not in row
    ln.serial.refresh_from_db()
    assert ln.serial.status == "ALLOCATED"  # no delivery status without a departure
    matched = OutboxEvent.objects.filter(event_type="dispatch.sales_document.matched")
    assert matched.count() == 1 and matched.get().aggregate_id == str(
        doc.pk
    )  # only its first match changes it
    assert {three.state, seven.state} == {"DOCUMENT_MATCHED"}


def test_the_matcher_did_not_enter_the_document(w: World) -> None:
    """Also when only one of several documents is his own, and for whoever holds both roles."""
    a, b = f9.order_lines(2)
    mine, theirs = w.document(b, who=w.both), w.document(a)
    sh = w.shipment((a, 1), (b, 1), who=w.both)
    match = shipments.match_shipment_document
    refused(lambda: w.call(match, w.both, sh, lines=pairs(sh, theirs, mine)), R9.APPROVER_IS_MAKER)
    out = w.do(match, w.wo, sh, lines=pairs(sh, theirs, mine))
    assert out.state == "DOCUMENT_MATCHED" and sh.document_matched_by_id == w.wo.pk
    for dl in (mine, theirs):
        dl.sales_document.refresh_from_db()
        assert dl.sales_document.matched_by_id == w.wo.pk


def test_match_refusals(w: World) -> None:
    a, b = f9.order_lines(2)
    stranger = f9.order_lines()[0]
    da, db, other = w.document(a, 4), w.document(b), w.document(stranger)
    sh, foreign = w.shipment((a, 5), (b, 1)), w.shipment((b, 1))
    good = pairs(sh, da, db)

    def match(lines: Any) -> Any:
        return w.call(shipments.match_shipment_document, w.wo, sh, lines=lines)

    refused(lambda: match(good), R9.DOCUMENT_QTY_EXCEEDED)
    refused(lambda: match(good[1:]), R9.ERP_DOCUMENT_REQUIRED)
    refused(lambda: match(good + pairs(foreign, db)), R9.INVALID)
    refused(lambda: match([good[0], good[0]]), R9.INVALID)
    refused(lambda: match([]), R9.REQUIRED)
    refused(lambda: match(pairs(sh, db, da)), R9.DOCUMENT_SERIAL_MISMATCH)
    refused(lambda: match(pairs(sh, other, db)), R9.DOCUMENT_SERIAL_MISMATCH)
    unknown = [{**good[0], "document_line_id": uuid.uuid4()}, good[1]]
    refused(lambda: match(unknown), code="NOT_FOUND")
    w.do(documents.cancel_sales_document, w.co, da.sales_document, reason=NOTE)
    refused(lambda: match(good), R9.SALES_DOCUMENT_NOT_VALID)
    match(pairs(sh, w.document(a), db))
    refused(lambda: match(good), R9.STATE_NOT_ALLOWED)


def test_what_another_shipment_drew_is_not_left(w: World, ln: CustomerOrderLine) -> None:
    dl = w.document(ln, 5)
    _matched(w, ln, 3, dl)
    sh = w.shipment((ln, 3))
    refused(
        lambda: w.call(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, dl)),
        R9.DOCUMENT_QTY_EXCEEDED,
    )
    assert f9.drawn(dl) == 3


def test_two_lines_on_one_document_line_are_summed(w: World, ln: CustomerOrderLine) -> None:
    small, sh = w.document(ln, 5), w.shipment((ln, 3), (ln, 3))
    match = shipments.match_shipment_document
    refused(lambda: w.call(match, w.wo, sh, lines=pairs(sh, small, small)), R9.DOCUMENT_QTY_EXCEEDED)
    w.do(match, w.wo, sh, lines=pairs(sh, small, w.document(ln, 3)))
    assert f9.drawn(small) == 3


def test_an_order_line_changed_after_the_plan(w: World, ln: CustomerOrderLine) -> None:
    """C9-8: PHASE_02 may lower or cancel a line that a plan uses. The next step refuses."""
    dl, sh = w.document(ln), w.shipment((ln, 6))
    who = w.wo.caller

    def match() -> Any:
        return w.call(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, dl))

    def found() -> set[str]:
        return {f["reason"] for f in reads.check_shipment_eligibility(who, sh.pk)["findings"]}

    with transaction.atomic():
        _new_order_version(ln, quantity=5)
        refused(match, R9.SHIP_EXCEEDS_ORDER)
        assert "SHIP_EXCEEDS_ORDER" in found()
        _new_order_version(ln, status="CANCELLED", cancel_reason="syn")
        refused(match, R9.SERIAL_NOT_SHIPPABLE)
        refused(lambda: w.shipment((ln, 1)), R9.SERIAL_NOT_SHIPPABLE)
        assert "SERIAL_NOT_SHIPPABLE" in found()
        assert reads.list_open_commitments(who) == []
        transaction.set_rollback(True)


def test_reopen_and_cancel_give_the_quantities_back(w: World, ln: CustomerOrderLine) -> None:
    dl = w.document(ln)
    sh = _matched(w, ln, 10, dl)
    reopen, cancel = shipments.reopen_shipment_draft, shipments.cancel_shipment
    for bad, why in ((None, R9.REQUIRED), (" x ", R9.REQUIRED), ("x" * 501, R9.INVALID)):
        refused(lambda b=bad: w.call(reopen, w.co, sh, reason=b), why)  # type: ignore[misc]
    w.do(reopen, w.co, sh, reason=NOTE)
    assert (sh.state, sh.reopen_reason, sh.document_matched_by_id, f9.drawn(dl)) == ("DRAFT", NOTE, None, 0)
    assert [x.document_line_id for x in f9.sh_lines(sh)] == [None]
    assert _state(dl.sales_document) == "MATCHED"  # stays matched and frozen (strict reading of 09.2)
    refused(lambda: w.call(reopen, w.co, sh, reason=NOTE), R9.STATE_NOT_ALLOWED)
    w.do(shipments.match_shipment_document, w.wo2, sh, lines=pairs(sh, dl))
    assert sh.document_matched_by_id == w.wo2.pk and f9.drawn(dl) == 10
    w.do(cancel, w.wo, sh, reason=NOTE)
    assert f9.drawn(dl) == 0
    refused(lambda: w.call(cancel, w.wo, sh, reason=NOTE), R9.STATE_NOT_ALLOWED)
    refused(lambda: w.call(reopen, w.wo, sh, reason=NOTE), R9.STATE_NOT_ALLOWED)
    _matched(w, ln, 10, dl)


# ------------------------------------------------------------------------------------------- traces
def test_every_touched_row_names_the_person_of_the_command(w: World) -> None:
    """REV-0948, by the rows: also those that the database writes in the same step."""
    a, b = f9.order_lines(2)
    da, db = w.document(a), w.document(b, who=w.co2)
    sh = w.shipment((a, 1), (b, 1), who=w.co)

    def people() -> dict[str, set[Any]]:
        return {m.__name__: set(m._default_manager.values_list("updated_by", flat=True)) for m in TABLES[1:]}

    assert people()["DispatchSalesDocument"] == {w.co.pk, w.co2.pk}
    w.do(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, da, db))
    assert set(map(tuple, people().values())) == {(w.wo.pk,)}
    w.do(shipments.reopen_shipment_draft, w.wo2, sh, reason=NOTE)
    after = people()
    assert after.pop("DispatchSalesDocument") == {w.wo.pk}  # not touched by the way back
    assert set(map(tuple, after.values())) == {(w.wo2.pk,)}


def test_audit_and_events_carry_no_content(w: World, ln: CustomerOrderLine) -> None:
    dl = w.document(ln, no="SYN-SECRET-77")
    sh = _matched(w, ln, 3, dl)
    w.do(shipments.cancel_shipment, w.wo, sh, reason=NOTE)
    ours = AuditEvent.objects.filter(resource_type__startswith="dispatch.")
    assert ours.count() == 5
    for row in ours:
        kept = {"state", "planned_date", "lines"} if row.resource_type == "dispatch.shipment" else {"state"}
        assert set(row.before or {}) | set(row.after or {}) == kept
        assert row.actor_id in {w.co.pk, w.wo.pk} and row.resource_id
    assert ours.get(action="dispatch.shipment.cancel").reason == NOTE
    text = repr([e.payload for e in OutboxEvent.objects.all()]) + repr(list(ours.values()))
    customer = ln.order.customer
    for secret in ("SECRET", customer.display_name_fa, customer.customer_no, ln.serial.serial_number):
        assert secret not in text


def test_the_audit_keeps_what_was_matched(w: World, ln: CustomerOrderLine) -> None:
    """REV-0950: the way back to DRAFT clears the links, a changed DRAFT loses its lines."""
    dl = w.document(ln)
    sh = w.shipment((ln, 3))
    first = f9.sh_lines(sh)[0]
    line = {"id": str(first.pk), "serial_id": str(ln.serial_id), "qty": 3, "document_line_id": None}
    linked = {**line, "document_line_id": str(dl.pk)}
    w.do(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, dl))
    w.do(shipments.reopen_shipment_draft, w.wo, sh, reason=NOTE)
    w.do(shipments.update_shipment, w.wo, sh, lines=[{"serial_id": ln.serial_id, "qty": 2}])
    second = {**line, "id": str(f9.sh_lines(sh)[0].pk), "qty": 2}
    w.do(shipments.match_shipment_document, w.wo2, sh, lines=pairs(sh, dl))
    w.do(shipments.cancel_shipment, w.wo, sh, reason=NOTE)
    seen = [
        (a.action.rpartition(".")[2], (a.before or {}).get("lines"), (a.after or {}).get("lines"))
        for a in AuditEvent.objects.filter(resource_id=str(sh.pk)).order_by("resource_version")
    ]
    matched_again = {**second, "document_line_id": str(dl.pk)}
    assert seen == [
        ("create", None, [line]),
        ("match_document", None, [linked]),
        ("reopen", [linked], None),
        ("update", [line], [second]),
        ("match_document", None, [matched_again]),
        ("cancel", [matched_again], None),
    ]


def test_the_reason_of_a_cancelled_document_is_in_its_audit_row(w: World, ln: CustomerOrderLine) -> None:
    doc = w.document(ln).sales_document
    w.do(documents.cancel_sales_document, w.co, doc, reason=NOTE)
    assert AuditEvent.objects.get(action="dispatch.sales_document.cancel").reason == NOTE


def test_the_engine_leaves_the_http_key_to_the_api_layer(w: World) -> None:
    key = uuid.uuid4()
    w.call(locations.create_location, w.wm, code="SYN-K", name_fa=NOTE, kind="STORAGE", idempotency_key=key)
    assert IdempotencyRecord.objects.count() == 1 and not IdempotencyRecord.objects.filter(key=key).exists()


# ------------------------------------------------------------------------------------------- reads
def test_views_are_the_contract_minus_what_is_not_available(w: World, ln: CustomerOrderLine) -> None:
    dl = w.document(ln)
    sh = _matched(w, ln, 3, dl)
    f9.location()
    who = w.wo.caller

    def fields(name: str) -> set[str]:
        return set(SCHEMAS[name]["properties"])

    assert set(reads.list_locations(who)[0]) == fields("FgLocation")
    doc = reads.get_sales_document(who, dl.sales_document_id)
    assert set(doc) == fields("SalesDocument") - {"warnings"}  # only in the answer of enterSalesDocument
    assert set(doc["lines"][0]) == fields("SalesDocumentLine")
    view = reads.get_shipment(who, sh.pk)
    assert view == reads.list_shipments(who)[0] and set(view) == fields("Shipment")
    line = view["lines"][0]
    assert not set(line) & set(line["not_available"])
    assert set(line) | set(line["not_available"]) == fields("ShipmentLine")
    (row,) = reads.list_open_commitments(who)
    gaps = set(row.pop("not_available"))
    assert gaps == {
        "in_transit_qty",
        "delivered_qty",
        "net_shipped_qty",
        "outstanding_qty",
        "dispatchable_qty",
    }
    assert not gaps & set(row)
    assert set(row) == fields("OpenCommitment") - {"quantities", "dispatchable_qty", "not_available"}
    check = reads.check_shipment_eligibility(who, sh.pk)
    assert set(check) == fields("EligibilityResult")


def test_eligibility_is_never_ok_and_names_what_it_did_not_check(w: World, ln: CustomerOrderLine) -> None:
    dl, sh = w.document(ln), w.shipment((ln, 3))
    who = w.wo.caller

    def found() -> set[str]:
        out = reads.check_shipment_eligibility(who, sh.pk)
        assert out["eligible"] is False and out["warnings"] == []
        assert {"QC_RELEASE", "GRADE", "STOCK", "LOCATION"} <= set(out["not_checked"])
        assert all(f["shipment_line_id"] == f9.sh_lines(sh)[0].pk for f in out["findings"])
        return {f["reason"] for f in out["findings"]}

    # the synthetic order is confirmed, not released, and its serial not in production
    assert found() == {"SERIAL_NOT_SHIPPABLE", "ERP_DOCUMENT_REQUIRED"}
    w.do(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, dl))
    assert found() == {"SERIAL_NOT_SHIPPABLE"}
    with transaction.atomic():
        CustomerOrder.objects.filter(pk=ln.order_id).update(
            status="ON_HOLD", status_before_hold="CONFIRMED", hold_reason="synthetic hold", current_version=2
        )
        assert found() == {"SERIAL_NOT_SHIPPABLE", "ORDER_ON_HOLD"}
        (line,) = reads.get_shipment(who, sh.pk)["lines"]
        assert line["document_state"] == "MATCHED"
        f9.step(dl.sales_document, w.co.user, "CONFLICT")
        assert "SALES_DOCUMENT_NOT_VALID" in found()
        (line,) = reads.get_shipment(who, sh.pk)["lines"]
        assert line["document_state"] == "CONFLICT"
        transaction.set_rollback(True)


def test_lists_filter_order_and_page(w: World) -> None:
    a, b = f9.order_lines(2)
    c = f9.order_lines()[0]
    one, two, three = w.shipment((a, 1)), w.shipment((b, 1)), w.shipment((c, 1))
    w.do(shipments.cancel_shipment, w.wo, two, reason=NOTE)
    who = w.wo.caller

    def ids(**kw: Any) -> list[Any]:
        return [s["shipment_id"] for s in reads.list_shipments(who, **kw)]

    assert ids() == [three.pk, two.pk, one.pk]
    assert ids(limit=1, offset=1) == [two.pk]
    assert ids(serial_id=str(a.serial_id)) == [one.pk]
    assert ids(customer_id=a.order.customer_id) == [two.pk, one.pk]
    assert ids(state="CANCELLED") == [two.pk] and ids(state="PICKED") == []
    for bad in (
        {"limit": 0},
        {"limit": 101},
        {"limit": True},
        {"offset": -1},
        {"state": "GONE"},
        {"serial_id": "x"},
    ):
        refused(lambda k=bad: ids(**k), R9.INVALID)  # type: ignore[misc]
    da = w.document(a)
    w.document(c)
    assert [d["sales_document_id"] for d in reads.list_sales_documents(who, serial_id=a.serial_id)] == [
        da.sales_document_id
    ]
    assert len(reads.list_open_commitments(who)) == 3
    assert {r["serial_id"] for r in reads.list_open_commitments(who, customer_id=a.order.customer_id)} == {
        a.serial_id,
        b.serial_id,
    }


@pytest.mark.parametrize("status", ["CANCELLED", "DELIVERED", "CLOSED"])
def test_a_finished_serial_is_no_open_commitment(w: World, ln: CustomerOrderLine, status: str) -> None:
    """Written by later phases; the row is only prepared here, without the guards of PHASE_02."""
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("ALTER TABLE identity_serial DISABLE TRIGGER USER")
        cur.execute(
            "UPDATE identity_serial SET status = %s, cancelled_at = now(), cancel_reason = 'syn' "
            "WHERE id = %s",
            [status, str(ln.serial_id)],
        )
        assert reads.list_open_commitments(w.wo.caller) == []
        transaction.set_rollback(True)
    assert len(reads.list_open_commitments(w.wo.caller)) == 1


def test_a_list_takes_the_same_number_of_queries_for_more_rows(w: World) -> None:
    for ln in f9.order_lines(4):
        _matched(w, ln, 1)
    for read in (reads.list_shipments, reads.list_sales_documents, reads.list_open_commitments):
        counts = []
        for limit in (1, 4):
            with CaptureQueriesContext(connection) as seen:
                assert len(read(w.wo.caller, limit=limit)) == limit
            counts.append(len(seen))
        assert counts[0] == counts[1], read


# ------------------------------------------------------------------------------------------- locks
def test_a_match_locks_in_the_agreed_order(w: World) -> None:
    """Shipment, order lines, documents, document lines; every kind in id order, before the first write."""
    lines = f9.order_lines(3)
    docs = [w.document(ln) for ln in lines]
    sh = w.shipment(*[(ln, 1) for ln in lines])
    with CaptureQueriesContext(connection) as seen:
        w.call(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, *docs))
    ours = [q["sql"] for q in seen.captured_queries if re.search(r'"(dispatch|commercial)_', q["sql"])]
    locks = [q for q in ours if q.endswith("FOR NO KEY UPDATE")]
    assert [re.search(r'FROM "(\w+)"', q).group(1) for q in locks] == [  # type: ignore[union-attr]
        "dispatch_shipment",
        "commercial_customer_order_line",
        "dispatch_sales_document",
        "dispatch_sales_document_line",
    ]
    assert all('ORDER BY "' in q and '"."id" ASC' in q for q in locks)
    assert max(ours.index(q) for q in locks) < next(i for i, q in enumerate(ours) if q.startswith("UPDATE"))


def test_a_plan_locks_all_its_order_lines_first(w: World) -> None:
    a, b, c = f9.order_lines(3)
    sh = w.shipment((a, 1), (b, 1))
    with CaptureQueriesContext(connection) as seen:
        w.call(shipments.update_shipment, w.wo, sh, lines=[{"serial_id": c.serial_id, "qty": 1}])
    locks = [q["sql"] for q in seen.captured_queries if q["sql"].endswith("FOR NO KEY UPDATE")]
    assert len(locks) == 2 and '"dispatch_shipment"' in locks[0]
    assert all(str(x.pk).replace("-", "") in locks[1].replace("-", "") for x in (a, b, c))


# ------------------------------------------------------------------------------------------- database rules
@pytest.mark.parametrize("rule", sorted(DB_RULES))
def test_a_rule_name_of_the_database_becomes_its_reason(rule: str) -> None:
    with pytest.raises(AleekhanError) as exc, commands.db_guard(), connection.cursor() as cur:
        cur.execute(
            "DO $$ BEGIN RAISE EXCEPTION '" + rule + ": syn 12' USING ERRCODE='check_violation'; END $$"
        )
    assert codes(exc.value) == [DB_RULES[rule].value] and "syn" not in str(exc.value)
    with pytest.raises(AleekhanError) as exc, commands.db_guard(), connection.cursor() as cur:
        cur.execute("DO $$ BEGIN RAISE EXCEPTION 'ck_syn_other: x' USING ERRCODE='check_violation'; END $$")
    assert codes(exc.value) == ["CK_SYN_OTHER"]


def test_the_database_refuses_the_same_when_the_engine_does_not_look(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guards behind the checks give the same reasons, so a gap or a race never ends in a 500."""
    a, b = f9.order_lines(2)
    da, mine = w.document(a, 4), w.document(b, who=w.both)
    conflict = f9.step(w.document(a).sales_document, w.co.user, "CONFLICT")
    dc = DispatchSalesDocumentLine.objects.get(sales_document=conflict)
    sh, one = w.shipment((a, 5)), w.shipment((b, 1))
    in_use = _matched(w, b, 1, w.document(b))
    used = f9.sh_lines(in_use)[0].document_line
    monkeypatch.setattr(shipments, "_check_match", lambda *_a: None)
    match = shipments.match_shipment_document

    def try_(who: Any, s: Any, dl: Any) -> Callable[[], Any]:
        return lambda: w.call(match, who, s, lines=pairs(s, dl))

    refused(try_(w.wo, sh, da), GUARD, R9.DOCUMENT_QTY_EXCEEDED)
    refused(try_(w.wo, sh, mine), GUARD, R9.DOCUMENT_SERIAL_MISMATCH)
    refused(try_(w.wo, sh, dc), GUARD, R9.SALES_DOCUMENT_NOT_VALID)
    refused(try_(w.both, one, mine), GUARD, R9.APPROVER_IS_MAKER)
    monkeypatch.setattr(shipments, "planned", lambda ids: Counter())
    refused(lambda: w.shipment((a, 6)), GUARD, R9.SHIP_EXCEEDS_ORDER)
    assert used is not None
    monkeypatch.setattr(documents, "DispatchShipmentLine", type("Blind", (), {"objects": _Nothing()}))
    refused(
        lambda: w.call(documents.cancel_sales_document, w.co, used.sales_document, reason=NOTE),
        GUARD,
        R9.SALES_DOCUMENT_IN_USE,
    )


class _Nothing:
    """A manager that finds no shipment line."""

    def filter(self, **_kw: Any) -> _Nothing:
        return self

    exclude = filter

    def exists(self) -> bool:
        return False


# ------------------------------------------------------------------------------------------- property
@pytest.mark.parametrize("seed", range(4))
def test_any_sequence_of_steps_keeps_the_sums(w: World, seed: int) -> None:
    """INV-09-05 / -06 for plans: whatever is tried, plans stay within the order, draws within the document,
    and ``drawn_qty`` is exactly what live matched lines take."""
    rnd = random.Random(seed)  # noqa: S311 - a repeatable test sequence
    lines = f9.order_lines(2)
    docs = [w.document(ln, qty) for ln in lines for qty in (4, 10)]
    ships: list[DispatchShipment] = []
    done: Counter[str] = Counter()
    for _ in range(45):
        act = rnd.choice(
            ["create", "create", "match", "match", "match", "reopen", "cancel", "update", "document"]
        )
        asked = [(ln, rnd.randint(1, 7)) for ln in rnd.sample(lines, rnd.randint(1, 2))]
        try:
            if act == "create" or not ships:
                ships.append(w.shipment(*asked))
            elif act == "document":
                w.call(documents.cancel_sales_document, w.co, rnd.choice(docs).sales_document, reason=NOTE)
            else:
                sh = rnd.choice(ships)
                if act == "match":
                    chosen = [
                        rnd.choice([d for d in docs if d.serial_id == sl.serial_id]) for sl in f9.sh_lines(sh)
                    ]
                    w.call(shipments.match_shipment_document, w.wo, sh, lines=pairs(sh, *chosen))
                elif act == "update":
                    new = [{"serial_id": ln.serial_id, "qty": q} for ln, q in asked]
                    w.call(shipments.update_shipment, w.wo, sh, lines=new)
                else:
                    fn = shipments.reopen_shipment_draft if act == "reopen" else shipments.cancel_shipment
                    w.call(fn, w.wo, sh, reason=NOTE)
            done[act] += 1
        except AleekhanError as exc:
            assert exc.http_status == 409 and not codes(exc)[0].startswith("CK_"), (act, codes(exc))
        for ln in lines:
            plans = DispatchShipmentLine.objects.filter(serial=ln.serial).exclude(shipment__state="CANCELLED")
            assert (plans.aggregate(s=Sum("qty"))["s"] or 0) <= 10
        for dl in DispatchSalesDocumentLine.objects.all():
            live = DispatchShipmentLine.objects.filter(document_line=dl, shipment__state="DOCUMENT_MATCHED")
            assert dl.drawn_qty == (live.aggregate(s=Sum("qty"))["s"] or 0) <= dl.qty
    assert done["create"] and done["match"], done


def test_a_person_without_an_active_account_does_nothing(w: World, ln: CustomerOrderLine) -> None:
    u = person(status="DISABLED")
    give_role(u, "warehouse_officer")
    who = type(w.wo)(u, w.wo.caller.__class__(user_id=u.pk))
    refused(lambda: w.call(shipments.create_shipment, who, **_plan(ln)), code="ACCESS_DENIED")
