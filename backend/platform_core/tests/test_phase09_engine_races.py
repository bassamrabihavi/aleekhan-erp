"""PHASE_09 / 09.3 part A (work-ahead): engine commands on two real connections. The second command is proven
to WAIT for the first (``pg_blocking_pids``) and then judged by the committed result.

Every race runs twice. ``chain``: as in the product, where the audit chain lock already puts the commands one
after the other. ``rows``: without that first lock, so that only the row locks order them. The result has to
be the same. SYNTHETIC values only."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.commands import Outcome
from platform_core.dispatch.models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
)
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import documents, locations, shipments
from platform_core.engine import uow
from platform_core.engine.errors import AleekhanError
from platform_core.models import OutboxEvent

from .phase09_world import NOTE, YEAR, World, codes, pairs, world
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase06_db_races import phase06_race as phase06_race  # pytest fixture
from .threads import run_concurrently

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase06_race")]


@pytest.fixture(params=["chain", "rows"])
def w(request: pytest.FixtureRequest, phase06_race: None, monkeypatch: pytest.MonkeyPatch) -> World:
    out = world()
    if request.param == "rows":  # the lock is still taken when an audit row is written, after the row locks
        monkeypatch.setattr(uow, "acquire_chain_lock", lambda _using: None)
    return out


def _race(first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    return _second_session_waits_for_first(second, first)


def _is(result: Any, reason: R9) -> None:
    assert codes(result) == [reason.value], result


def _state(obj: Any) -> str:
    return str(type(obj)._default_manager.get(pk=obj.pk).state)


def _match(w: World, who: Any, sh: DispatchShipment, *dls: Any) -> Callable[[], Outcome]:
    lines, version = pairs(sh, *dls), sh.row_version
    return lambda: w.call(shipments.match_shipment_document, who, sh, lines=lines, expected_version=version)


def _enter(
    w: World, who: Any, ln: CustomerOrderLine, qty: int = 10, no: str = "syn-1"
) -> Callable[[], Outcome]:
    lines = [{"line_no": 1, "serial_id": ln.serial_id, "qty": qty}]
    customer = ln.order.customer_id
    return lambda: w.call(
        documents.enter_sales_document,
        who,
        fiscal_year=YEAR,
        document_no=no,
        customer_id=customer,
        lines=lines,
    )


def test_two_matches_never_overdraw_one_document_line(w: World) -> None:
    (ln,) = f9.order_lines()
    dl, a, b = w.document(ln, 5), w.shipment((ln, 3)), w.shipment((ln, 3))
    result = _race(_match(w, w.wo, a, dl), _match(w, w.wo2, b, dl))
    _is(result, R9.DOCUMENT_QTY_EXCEEDED)
    assert (_state(a), _state(b), f9.drawn(dl)) == ("DOCUMENT_MATCHED", "DRAFT", 3)
    assert OutboxEvent.objects.filter(event_type="dispatch.shipment.document_matched").count() == 1


def test_gate_three_and_seven_matched_at_the_same_time(w: World) -> None:
    (ln,) = f9.order_lines()
    dl, a, b = w.document(ln, 10), w.shipment((ln, 3)), w.shipment((ln, 7))
    result = _race(_match(w, w.wo, a, dl), _match(w, w.wo2, b, dl))
    assert isinstance(result, Outcome), result
    assert f9.drawn(dl) == 10
    # the document changed its state once, so it says so once
    assert OutboxEvent.objects.filter(event_type="dispatch.sales_document.matched").count() == 1


def test_match_against_the_cancellation_of_its_document(w: World) -> None:
    (ln,) = f9.order_lines()
    dl, sh = w.document(ln), w.shipment((ln, 3))
    doc = dl.sales_document
    cancel = documents.cancel_sales_document
    result = _race(lambda: w.call(cancel, w.co, doc, reason=NOTE), _match(w, w.wo, sh, dl))
    _is(result, R9.SALES_DOCUMENT_NOT_VALID)
    assert (_state(doc), _state(sh)) == ("CANCELLED", "DRAFT")

    dl = w.document(ln)
    doc = dl.sales_document
    version = doc.row_version
    # its first match raises the version of the document
    late = _race(
        _match(w, w.wo, sh, dl), lambda: w.call(cancel, w.co, doc, reason=NOTE, expected_version=version)
    )
    assert isinstance(late, AleekhanError) and str(late.code) == "VERSION_CONFLICT", late
    assert (_state(doc), _state(sh)) == ("MATCHED", "DOCUMENT_MATCHED")


def test_cancellation_of_a_document_that_a_second_shipment_starts_to_use(w: World) -> None:
    """The document is MATCHED already, so the second match does not raise its version: the lock decides."""
    (ln,) = f9.order_lines()
    dl, a, b = w.document(ln), w.shipment((ln, 3)), w.shipment((ln, 3))
    _match(w, w.wo, a, dl)()
    w.call(shipments.cancel_shipment, w.wo, a, reason=NOTE)
    doc = DispatchSalesDocument.objects.get(pk=dl.sales_document_id)
    late = _race(
        _match(w, w.wo, b, dl), lambda: w.call(documents.cancel_sales_document, w.co, doc, reason=NOTE)
    )
    _is(late, R9.SALES_DOCUMENT_IN_USE)
    assert _state(doc) == "MATCHED"


def test_match_against_cancel_of_the_same_shipment(w: World) -> None:
    (ln,) = f9.order_lines()
    dl, sh = w.document(ln), w.shipment((ln, 3))
    result = _race(
        lambda: w.call(shipments.cancel_shipment, w.co, sh, reason=NOTE, expected_version=1),
        _match(w, w.wo, sh, dl),
    )
    assert isinstance(result, AleekhanError) and str(result.code) == "VERSION_CONFLICT", result
    assert (_state(sh), f9.drawn(dl)) == ("CANCELLED", 0)


def test_two_plans_never_exceed_the_order(w: World) -> None:
    (ln,) = f9.order_lines()
    result = _race(lambda: w.shipment((ln, 6)), lambda: w.shipment((ln, 6), who=w.co))
    _is(result, R9.SHIP_EXCEEDS_ORDER)
    assert [sl.qty for sl in DispatchShipmentLine.objects.all()] == [6]
    assert DispatchShipment.objects.count() == 1  # the refused one left no header


def test_a_plan_waits_for_a_change_of_its_order_line(w: World) -> None:
    """PHASE_02 locks the order line that it changes."""
    (ln,) = f9.order_lines()

    def hold() -> None:
        CustomerOrderLine.objects.select_for_update(no_key=True).get(pk=ln.pk)

    result = _race(hold, lambda: w.shipment((ln, 6)))
    assert isinstance(result, DispatchShipment), result


@pytest.mark.parametrize("qty", [10, 9])
def test_one_number_entered_twice_at_the_same_time(w: World, qty: int) -> None:
    (ln,) = f9.order_lines()
    result = _race(_enter(w, w.co, ln), _enter(w, w.co2, ln, qty))
    if qty == 10:
        assert isinstance(result, Outcome) and result.unchanged, result
    else:
        assert isinstance(result, Outcome) and result.refusal is R9.ERP_DOCUMENT_CONFLICT, result
        assert DispatchSalesDocument.objects.get().state == "CONFLICT"
    assert DispatchSalesDocument.objects.count() == DispatchSalesDocumentLine.objects.count() == 1
    assert OutboxEvent.objects.filter(event_type="dispatch.sales_document.entered").count() == 1


@pytest.mark.parametrize("qty", [10, 9])
def test_a_number_entered_again_while_it_is_cancelled(w: World, qty: int) -> None:
    """REV-0963: after the wait the first document is CANCELLED, so the number is free for any content."""
    (ln,) = f9.order_lines()
    doc = DispatchSalesDocument.objects.get(pk=_enter(w, w.co, ln)().id)
    cancel = documents.cancel_sales_document
    result = _race(lambda: w.call(cancel, w.co, doc, reason=NOTE), _enter(w, w.co2, ln, qty))
    assert isinstance(result, Outcome) and not result.unchanged and result.refusal is None, result
    assert result.id != doc.pk and result.warnings == ("NUMBER_OF_CANCELLED_DOCUMENT",)
    assert (_state(doc), result.state) == ("CANCELLED", "ENTERED")


def test_a_document_written_by_another_module_at_the_same_time(w: World) -> None:
    """The import of PHASE_12 will write rows as well. The unique number decides, the content is compared."""
    (ln,) = f9.order_lines()

    def written() -> None:
        doc = f9.document(ln.order.customer, by=user(), document_no="SYN-1", document_no_raw="SYN-1")
        f9.document_line(doc, ln, 10)

    result = _race(written, _enter(w, w.co, ln))
    assert isinstance(result, Outcome) and result.unchanged, result
    assert DispatchSalesDocument.objects.count() == 1


def test_the_same_key_twice_writes_once(w: World) -> None:
    (ln,) = f9.order_lines()
    key = uuid.uuid4()
    lines = [{"serial_id": ln.serial_id, "qty": 2}]
    customer = ln.order.customer_id

    def create() -> Any:
        return w.call(shipments.create_shipment, w.wo, customer_id=customer, lines=lines, idempotency_key=key)

    result = _race(create, create)
    assert isinstance(result, Outcome) and result.replayed, result
    assert DispatchShipment.objects.count() == 1


def test_one_location_code_twice(w: World) -> None:
    def create() -> Any:
        return w.call(locations.create_location, w.wm, code="SYN-R", name_fa=NOTE, kind="STORAGE")

    _is(_race(create, create), R9.CODE_ALREADY_EXISTS)
    assert FgLocation.objects.count() == 1


def test_several_lines_in_opposite_order_never_deadlock(w: World) -> None:
    """Three serials on three documents, every shipment names them in another order, all steps at once."""
    lines = f9.order_lines(3)
    docs = {ln.serial_id: w.document(ln) for ln in lines}
    for turn in range(3):
        orders = [lines, lines[::-1], [lines[1], lines[2], lines[0]], [lines[2], lines[0], lines[1]]]
        ships = [w.shipment(*[(ln, 1) for ln in order]) for order in orders]
        spare = w.shipment(*[(ln, 1) for ln in lines])
        steps: list[Callable[[], Any]] = [
            _match(w, (w.wo, w.wo2)[i % 2], sh, *[docs[sl.serial_id] for sl in f9.sh_lines(sh)])
            for i, sh in enumerate(ships)
        ]
        steps.append(lambda o=orders[1]: w.shipment(*[(ln, 1) for ln in o]))  # type: ignore[misc]
        steps.append(
            lambda o=orders[3], s=spare: w.call(  # type: ignore[misc]
                shipments.update_shipment, w.co, s, lines=[{"serial_id": ln.serial_id, "qty": 2} for ln in o]
            )
        )
        results = run_concurrently(lambda i, todo=steps: todo[i](), len(steps))  # type: ignore[misc]
        assert not [r for r in results if isinstance(r, BaseException)], results
        assert {f9.drawn(dl) for dl in docs.values()} == {4}, turn
        for sh in DispatchShipment.objects.exclude(state="CANCELLED"):
            w.call(shipments.cancel_shipment, w.wo, sh, reason=NOTE)
        assert {f9.drawn(dl) for dl in docs.values()} == {0}
