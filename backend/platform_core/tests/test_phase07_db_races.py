"""07.2: two sessions on the same work order (separate connections, committed rows).

A posting locks its work order first, so the second session waits - proven with ``pg_blocking_pids`` before
the first commits - and is then judged against the committed result."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.db import DatabaseError, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.production import models as m
from platform_core.production.book import Outcome, SourceKind

from .phase07_mirror import as_uuid
from .phase07_reversal import taken_back
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase07_guards import Shop


@pytest.fixture
def phase07_race(audit_cleanup: None) -> None:
    ensure_catalogue()


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase07_race")]


def _whole(act: Callable[[], Any]) -> Callable[[], Any]:
    def run() -> Any:
        with transaction.atomic():
            return act()

    return run


def _refused(result: Any, rule: str) -> None:
    assert isinstance(result, DatabaseError), result
    assert rule in str(result), str(result)


def _sum(*rows: m.BatchOperation) -> int:
    return sum(b.qty for b in m.WipBalance.objects.filter(batch_operation__in=rows))


def test_two_sessions_post_the_last_unit() -> None:
    s = Shop(1)

    def last() -> Any:
        return s.entry("OUTPUT", "cut", 1, None, "GOOD")

    result = _second_session_waits_for_first(_whole(last), last)
    _refused(result, "ceiling")
    assert _sum(s.row("cut")) == 1
    assert m.QuantityLedgerEntry.objects.count() == 1


def test_two_sessions_take_the_same_unit_for_the_next_operation() -> None:
    s = Shop(2)
    s.make("cut")

    def paint() -> Any:
        return s.entry("OUTPUT", "paint", 1, None, "GOOD")

    _refused(_second_session_waits_for_first(_whole(paint), paint), "ledger_edge")
    assert _sum(s.row("paint")) == 1


def test_the_same_posting_key_counts_once() -> None:
    s = Shop(2)

    def send() -> Any:
        return s.entry("OUTPUT", "cut", 1, None, "GOOD", transaction=f7.posting(s.order, posting_key="k"))

    _refused(_second_session_waits_for_first(_whole(send), send), "uq_production_posting_key")
    assert _sum(s.row("cut")) == 1


@pytest.mark.parametrize("same_receipt", [True, False])
def test_a_released_unit_is_received_once(same_receipt: bool) -> None:
    s = Shop(2)
    released = 2 if same_receipt else 1
    s.release(released)
    s.make("pack", qty=released)
    submission = m.QcSubmission.objects.get()
    disposition = m.QcDispositionEntry.objects.get().disposition_id

    def receive(name: str) -> Callable[[], Any]:
        return lambda: m.FgReceiptMirror.objects.create(
            receipt_id=as_uuid(name),
            work_batch=s.m.batches[0],
            qc_submission=submission,
            qc_release_id=as_uuid("syn-release"),
            disposition_id=disposition,
            qty=1,
            transaction=f7.posting(s.order),
        )

    second = "a" if same_receipt else "b"
    result = _second_session_waits_for_first(_whole(receive(second)), receive("a"))
    _refused(result, "uq_production_fg_receipt" if same_receipt else "RECEIPT")
    assert m.FgReceiptMirror.objects.count() == 1


def test_two_batches_are_locked_in_opposite_order_without_a_deadlock() -> None:
    s = Shop(4, 2, 2)

    def cut(*batches: int) -> Callable[[], Any]:
        def act() -> None:
            p = f7.posting(s.order)
            for b in batches:
                s.entry("OUTPUT", "cut", 1, None, "GOOD", batch=b, transaction=p)

        return act

    assert _second_session_waits_for_first(_whole(cut(1, 0)), cut(0, 1)) is None
    assert [_sum(s.row("cut", b)) for b in (0, 1)] == [2, 2]


def test_a_posting_waits_for_the_close_of_its_order_and_is_refused() -> None:
    from platform_core.production import status

    s = Shop(1)
    s.receive()
    s.m.sync(s.book)
    assert s.m.state is status.OrderState.COMPLETED

    def close() -> None:
        change = {"status": "CLOSED", "closed_by": user(), "closed_at": Now()}
        m.WorkOrder.objects.filter(pk=s.order.pk).update(**change)

    result = _second_session_waits_for_first(_whole(lambda: f7.posting(s.order) and _late(s)), close)
    _refused(result, "WORK_ORDER_CLOSED")


def _late(s: Shop) -> Any:
    return s.entry("SCRAP", "pack", 1, "GOOD", "SCRAP")


def test_a_posting_of_an_earlier_transaction_takes_no_entry() -> None:
    s = Shop(2)
    with transaction.atomic():
        p = f7.posting(s.order)
    with pytest.raises(DatabaseError, match="same_transaction"), transaction.atomic():
        s.entry("OUTPUT", "cut", 1, None, "GOOD", transaction=p)


def test_two_orders_open_the_same_returned_unit() -> None:
    first, second = Shop(1), Shop(1)
    for s in (first, second):
        s.receive()
    source = as_uuid((str(first.order.pk), "x"))  # as the mirror names it

    def opened() -> None:
        kind = SourceKind.CUSTOMER_RETURN
        first.book.open_returned_goods(kind, "x", 0, Outcome.REWORK, returned_qty=1, qty=1, key="r")
        first.save()

    # the orders are different, therefore only the lock of the source stands between them
    again = _whole(lambda: f7.returned_goods(second.m.batches[0], source, returned_qty=1, qty=1))
    _refused(_second_session_waits_for_first(again, opened), "RETURN_EXCEEDS_RETURNED_QTY")
    assert m.WorkBatch.objects.filter(source_id=source).count() == 1


def test_the_units_of_a_reversed_receipt_are_settled_or_received_again_not_both() -> None:
    """Receipt row without a lock of its own: the batch stands between the sessions, whoever comes first."""
    for first_settles in (True, False):
        s = Shop(1)
        name = s.receive()
        d = next(iter(s.book.dispositions.values()))
        s.book.reverse_receipt(name, f"y{s.key()}", "synthetic")
        s.save()
        receipt = as_uuid((str(s.order.pk), name))

        def settle(s: Shop = s, name: str = name) -> None:
            s.book.open_returned_goods(
                SourceKind.RECEIPT_REVERSED, f"q{s.key()}", 0, Outcome.REWORK,
                returned_qty=1, qty=1, key=s.key(), source_receipt=name,
            )  # fmt: skip
            s.save()

        def settle_row(s: Shop = s, receipt: Any = receipt) -> Any:
            source = as_uuid(("other", s.key()))
            return f7.returned_goods(s.m.batches[0], source, returned_qty=1, qty=1, receipt_id=receipt)

        def receive(s: Shop = s, d: Any = d) -> Any:
            return m.FgReceiptMirror.objects.create(
                receipt_id=as_uuid(("again", s.key())),
                work_batch=s.m.batches[0],
                qc_submission=s.m.submissions[d.submission],
                qc_release_id=as_uuid("syn-release"),
                disposition_id=as_uuid(d.id),
                qty=1,
                transaction=f7.posting(s.order),
            )

        if first_settles:
            result = _second_session_waits_for_first(_whole(receive), settle)
            _refused(result, "RECEIPT_EXCEEDS_RELEASED")
        else:
            result = _second_session_waits_for_first(_whole(settle_row), receive)
            _refused(result, "GOODS_ALREADY_RECEIVED")
        used = m.FgReceiptMirror.objects.filter(work_batch=s.m.batches[0], reversal_id=None).count()
        used += m.WorkBatch.objects.filter(source_receipt_id=receipt).count()
        assert used == 1


def test_two_sessions_settle_the_same_receipt_or_settle_against_its_reversal() -> None:
    for reversal_first in (False, True):
        s = Shop(1)
        name = s.receive()
        receipt = as_uuid((str(s.order.pk), name))
        undo = {"reversal_reason": "synthetic", "reversed_at": Now()}

        def reverse(s: Shop = s, undo: Any = undo) -> None:
            post = f7.posting(s.order)
            rows, again = m.FgReceiptMirror.objects.filter(work_batch=s.m.batches[0]), as_uuid(("y", s.key()))
            taken_back(lambda: rows.update(reversal_id=again, reversal_transaction=post, **undo))

        def settle(s: Shop = s, name: str = name) -> None:
            s.book.open_returned_goods(
                SourceKind.RECEIPT_REVERSED, "q", 0, Outcome.SCRAP,
                returned_qty=1, qty=1, key=s.key(), source_receipt=name,
            )  # fmt: skip
            s.save()

        def settle_row(s: Shop = s, receipt: Any = receipt) -> Any:
            source = as_uuid(("other", s.key()))
            return f7.returned_goods(s.m.batches[0], source, returned_qty=1, qty=1, receipt_id=receipt)

        if reversal_first:  # the waiting settlement sees the reversal; only its missing link is refused
            result = _second_session_waits_for_first(_whole(settle_row), reverse)
            _refused(result, "return_opened")
        else:
            s.book.reverse_receipt(name, "y", "synthetic")
            s.save()
            _refused(_second_session_waits_for_first(_whole(settle_row), settle), "settled_qty")


def test_two_sessions_take_two_lines_without_a_split() -> None:
    s = Shop(4, 2, 2)
    m.BatchOperation.objects.filter(pk__in=[s.row("cut", 0).pk, s.row("cut", 1).pk]).update(line=None)

    def take(batch: int, line: Any) -> Callable[[], Any]:
        def act() -> None:
            f7.posting(s.order)  # any lock of the order; the guard takes it as well
            m.BatchOperation.objects.filter(pk=s.row("cut", batch).pk).update(line=line)

        return act

    _refused(_second_session_waits_for_first(_whole(take(1, f5.line())), take(0, s.m.line)), "P07-INV-07")
    assert m.BatchOperation.objects.get(pk=s.row("cut", 1).pk).line_id is None


def test_work_starts_while_its_operation_moves_to_another_line() -> None:
    s = Shop(2)
    other = f5.line()
    station = m.ProductionStation.objects.create(line=s.m.line, code="SYN-1", title_fa="syn")

    def moved() -> None:
        f7.posting(s.order)
        m.BatchOperation.objects.filter(pk=s.row("cut").pk).update(line=other)

    def start() -> Any:
        return m.ProductionActivity.objects.create(
            batch_operation=s.row("cut"), pass_kind="FIRST", started_at=f7.T0, station=station
        )

    _refused(_second_session_waits_for_first(_whole(start), moved), "activity_line")
    assert not m.ProductionActivity.objects.exists()
