"""PHASE_09 / 09.2 part A (WORK-AHEAD) concurrency on PostgreSQL: two transactions on separate connections.
The second session waits for a row lock of the first and is judged against the committed result (READ
COMMITTED). Synthetic data only; raw rows, no engine."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase09_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.models import DispatchSalesDocument, DispatchShipment, DispatchShipmentLine
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase06_db_races import phase06_race as phase06_race  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase06_race")]


def _refused(result: Any, rule: str) -> None:
    assert isinstance(result, IntegrityError), result
    assert rule in str(result), str(result)


def _state(sh: DispatchShipment) -> str:
    return DispatchShipment.objects.get(pk=sh.pk).state


def test_two_matches_never_overdraw_one_document_line() -> None:
    (ln,) = f.order_lines()
    dl, a, b = f.document_for(ln, 5), f.shipment_for(ln, 3), f.shipment_for(ln, 3)
    by, other = user(), user()
    result = _second_session_waits_for_first(lambda: f.match(b, [dl], by), lambda: f.match(a, [dl], other))
    _refused(result, "ck_dispatch_shipment_document_quantity")
    assert (_state(a), _state(b), f.drawn(dl)) == ("DOCUMENT_MATCHED", "DRAFT", 3)


@pytest.mark.parametrize("level", ["REPEATABLE READ", "SERIALIZABLE"])
def test_sums_are_refused_outside_read_committed(level: str) -> None:
    """REV-0942: with an old snapshot a sum misses what was committed while the session waited."""
    (ln,) = f.order_lines()
    dl, sh, by = f.document_for(ln), f.shipment_for(ln), user()
    empty, doc = f.shipment(ln.order.customer), dl.sales_document
    acts: tuple[Callable[[], Any], ...] = (
        lambda: f.shipment_line(empty, ln, 1),
        lambda: f.match(sh, [dl], by),
        lambda: f.cancel(sh, by),
        lambda: f.document_line(doc, ln, no=2),
        lambda: f.cancel(doc, by),  # REV-0947: the match of another session would be missed
    )
    for act in acts:
        with pytest.raises(IntegrityError, match="ck_phase09_read_committed"), transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(f"SET TRANSACTION ISOLATION LEVEL {level}")
            act()
    f.match(sh, [dl], by)
    assert f.drawn(dl) == 1


def test_two_matches_that_fit_are_both_counted() -> None:
    (ln,) = f.order_lines()
    dl, a, b = f.document_for(ln, 10), f.shipment_for(ln, 3), f.shipment_for(ln, 7)
    by, other = user(), user()
    result = _second_session_waits_for_first(lambda: f.match(b, [dl], by), lambda: f.match(a, [dl], other))
    assert isinstance(result, DispatchShipment), result
    assert f.drawn(dl) == 10


def test_a_match_and_a_give_back_leave_the_exact_sum() -> None:
    (ln,) = f.order_lines()
    dl, a, b = f.document_for(ln, 10), f.shipment_for(ln, 3), f.shipment_for(ln, 4)
    by, other = user(), user()
    f.match(a, [dl], by)
    result = _second_session_waits_for_first(lambda: f.cancel(a, other), lambda: f.match(b, [dl], by))
    assert isinstance(result, DispatchShipment), result
    assert f.drawn(dl) == 4
    c = f.shipment_for(ln, 6)
    result = _second_session_waits_for_first(lambda: f.match(c, [dl], by), lambda: f.reopen(b, other))
    assert isinstance(result, DispatchShipment), result
    assert f.drawn(dl) == 6


def test_a_match_waits_for_the_cancellation_of_its_document() -> None:
    (ln,) = f.order_lines()
    dl, sh, by, other = f.document_for(ln), f.shipment_for(ln), user(), user()
    result = _second_session_waits_for_first(
        lambda: f.match(sh, [dl], by), lambda: f.cancel(dl.sales_document, other)
    )
    _refused(result, "ck_dispatch_shipment_document_usable")
    assert (_state(sh), f.drawn(dl)) == ("DRAFT", 0)


def test_a_cancellation_waits_for_the_match_of_its_document() -> None:
    (ln,) = f.order_lines()
    dl, sh, by, other = f.document_for(ln), f.shipment_for(ln), user(), user()
    result = _second_session_waits_for_first(
        lambda: f.cancel(dl.sales_document, other), lambda: f.match(sh, [dl], by)
    )
    _refused(result, "ck_dispatch_sales_document_in_use")
    assert DispatchSalesDocument.objects.get(pk=dl.sales_document_id).state == "MATCHED"


def test_a_document_line_added_during_a_match_waits_and_is_refused() -> None:
    (ln,) = f.order_lines()
    dl, sh, by = f.document_for(ln), f.shipment_for(ln), user()
    result = _second_session_waits_for_first(
        lambda: f.document_line(dl.sales_document, ln, no=2), lambda: f.match(sh, [dl], by)
    )
    _refused(result, "ck_dispatch_sales_document_line_frozen")


def test_two_shipments_never_plan_more_than_the_order_of_one_serial() -> None:
    (ln,) = f.order_lines()
    a, b = f.shipment(ln.order.customer), f.shipment(ln.order.customer)
    result = _second_session_waits_for_first(
        lambda: f.shipment_line(b, ln, 6), lambda: f.shipment_line(a, ln, 6)
    )
    _refused(result, "ck_dispatch_shipment_line_within_order")
    assert [sl.qty for sl in DispatchShipmentLine.objects.filter(order_line=ln)] == [6]


def test_a_line_added_during_a_match_waits_and_is_refused() -> None:
    a, b = f.order_lines(2)
    dl, sh, by = f.document_for(a), f.shipment_for(a), user()
    result = _second_session_waits_for_first(
        lambda: f.shipment_line(sh, b, no=2), lambda: f.match(sh, [dl], by)
    )
    _refused(result, "ck_dispatch_shipment_line_draft_only")


def test_a_match_waits_for_a_change_of_the_order_line() -> None:
    """PHASE_02 locks the order line it changes; the match reads the quantity only after that."""
    (ln,) = f.order_lines()
    dl, sh, by = f.document_for(ln), f.shipment_for(ln), user()
    result = _second_session_waits_for_first(
        lambda: f.match(sh, [dl], by),
        lambda: CustomerOrderLine.objects.select_for_update(no_key=True).get(pk=ln.pk),
    )
    assert isinstance(result, DispatchShipment), result
