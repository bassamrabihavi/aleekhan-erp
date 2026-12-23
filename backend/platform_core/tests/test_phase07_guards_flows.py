"""07.2: guards of split, merge, returned goods, Quality, rework and replacement, each named (synthetic data).

Every test breaks one rule and nothing else, so that a guard that is switched off is noticed."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import transaction
from django.db.models import F
from django.db.models.functions import Now

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.production import models as m
from platform_core.production.book import Line, Outcome, Source, SourceKind
from platform_core.production.status import OrderState, close_order, lost_after_receipt

from .phase07_mirror import as_uuid, check_now
from .test_phase07_guards import Shop, change, erase, refused, start

pytestmark = pytest.mark.django_db
TO_GATE = ("cut", "paint", "stamp", "close", "polish")


def at_gate(s: Shop, qty: int, batch: int = 0) -> int:
    s.make(*TO_GATE, qty=qty, batch=batch)
    sub = s.book.submit(batch, "gate", qty, key=s.key())
    s.save()
    return sub


def decide(s: Shop, sub: int, outcome: Outcome, qty: int, source: Source = Source.UNDECIDED) -> Any:
    d = s.book.apply_disposition(sub, f"d{s.key()}", [Line(outcome, source, qty)])
    s.save()
    return d


def returned(s: Shop, qty: int = 1) -> int:
    s.receive(qty)
    new = s.book.open_returned_goods(
        SourceKind.CUSTOMER_RETURN, "x", 0, Outcome.REWORK, returned_qty=qty, qty=qty, key="r"
    )
    s.save()
    return new


def link(s: Shop, kind: str, source: int, target: Any, qty: int, **over: Any) -> m.BatchLink:
    data = {"transaction": over.pop("transaction", None) or f7.posting(s.order)}
    return m.BatchLink.objects.create(
        kind=kind,
        work_order=s.order,
        source_batch=s.m.batches[source],
        target_batch=target if isinstance(target, m.WorkBatch) else s.m.batches[target],
        qty=qty,
        **data,
        **over,
    )


# ---------------------------------------------------------------------------------------- split and merge
def test_a_link_joins_live_standard_batches_of_an_open_order() -> None:
    s = Shop(4, 2, 1)
    refused("batch_link_merged", lambda: link(s, "MERGE", 0, 1, 2))
    s.book.merge(1, [0], key="m")
    s.save()
    refused("batch_link_live", lambda: link(s, "MERGE", 0, 1, 0))
    r = Shop(3, 2, 1)
    new = returned(r)
    refused("batch_link_batch_kind", lambda: link(r, "MERGE", new, 1, 1))
    refused("batch_link_returned", lambda: link(r, "RETURNED_GOODS", 1, new, 1))
    c = Shop(2, 1, 1)
    c.receive(1, 0)
    c.receive(1, 1)
    close_order(c.book, OrderState.COMPLETED, open_material_returns=False)
    c.save()
    refused("batch_link_order_open", lambda: link(c, "MERGE", 0, 1, 1))


def test_a_merged_batch_has_its_link_and_no_units() -> None:
    s = Shop(4, 2, 2)
    into = {"status": "MERGED", "planned_qty": 0, "merged_into": s.m.batches[1]}

    def split_away() -> None:  # the planned quantity is explained, the merge is not
        new, _ = f7.batch(s.order, 2, s.book.batches[0].route, s.m.ops)
        link(s, "SPLIT", 0, new, 2)
        change(s.m.batches[0], **into)()

    refused("batch_merge_link", split_away)
    s.make("cut", batch=0)

    def units_left() -> None:
        link(s, "MERGE", 0, 1, 2)
        change(s.m.batches[1], planned_qty=4)()
        change(s.m.batches[0], **into)()

    refused("batch_merged_empty", units_left)


def test_a_split_keeps_every_unit_and_names_an_approved_request() -> None:
    s = Shop(4)
    s.make("cut", qty=4)
    source = s.m.batches[0]

    def split(come_in: int, **over: Any) -> Callable[[], Any]:
        def act() -> None:
            p = f7.posting(s.order)
            new, rows = f7.batch(s.order, 1, s.book.batches[0].route, s.m.ops)
            link(s, "SPLIT", 0, new, 1, transaction=p, **over)
            s.entry("SPLIT_OUT", "cut", 1, "GOOD", None, transaction=p)
            if come_in:
                there = {"work_batch": new, "batch_operation": rows["cut"]}
                s.entry("SPLIT_IN", "cut", come_in, None, "GOOD", transaction=p, **there)
            change(source, planned_qty=F("planned_qty") - 1)()

        return act

    refused("batch_link_conserved", split(0))
    q = m.LineSplitRequest.objects.create(
        work_order=s.order, source_batch=source, reason="synthetic", requested_by=user()
    )
    for _ in range(2):
        m.LineSplitShare.objects.create(line_split_request=q, line=f5.line(), qty=2)
    m.LineSplitOperation.objects.create(line_split_request=q, opc_operation=s.m.ops["cut"])
    refused("line_split_approved", split(1, line_split_request=q))
    with transaction.atomic():
        split(1)()  # the same without the undecided request


def test_a_split_stays_whole_when_its_link_was_already_judged() -> None:
    """REV-0967: the rules of the link run again behind the last entry."""
    s = Shop(4)
    s.make("cut", qty=2)

    def split(*, judged: int, back: int) -> Callable[[], Any]:
        """``judged``: entries out (and in) after the link was judged; ``back``: units that come in."""

        def act() -> None:
            p = f7.posting(s.order)
            new, rows = f7.batch(s.order, 1, s.book.batches[0].route, s.m.ops)
            link(s, "SPLIT", 0, new, 1, transaction=p)
            change(s.m.batches[0], planned_qty=F("planned_qty") - 1)()
            check_now()  # nothing has moved yet: a split of units nobody worked on
            for _ in range(judged):
                s.entry("SPLIT_OUT", "cut", 1, "GOOD", None, transaction=p)
            if back:
                there = {"work_batch": new, "batch_operation": rows["cut"]}
                s.entry("SPLIT_IN", "cut", back, None, "GOOD", transaction=p, **there)

        return act

    refused("batch_link_conserved", split(judged=1, back=0))
    refused("batch_link_conserved", split(judged=0, back=1))
    refused("SPLIT_POINT_NOT_UNIFORM|ceiling", split(judged=2, back=2))
    with transaction.atomic():
        split(judged=1, back=1)()
        check_now()


def test_a_batch_with_units_is_not_cancelled() -> None:
    s = Shop(2)
    s.entry("OUTPUT", "cut", 1, None, "GOOD")  # the status was not written yet
    refused("cancelled_empty", change(s.m.batches[0], status="CANCELLED"))


# ------------------------------------------------------------------------------------------------- route
def test_route_rows_come_from_the_pinned_opc_and_a_used_section_stays() -> None:
    s = Shop(4)
    batch = s.m.batches[0]
    other = Shop()

    def reopened(act: Callable[[], Any]) -> Callable[[], Any]:
        def run() -> None:
            change(batch, route_frozen=False)()
            act()

        return run

    def row(**over: Any) -> Callable[[], Any]:
        data = {"route_position": 99, "uom_id": "PIECE", "units_per_output": 1, "is_counted": True}
        data |= {"is_quality_gate": False, "is_final_gate": False, "work_batch": batch}
        return lambda: m.BatchOperation.objects.create(**{**data, **over})

    refused("operation_opc", reopened(row(opc_operation=other.m.ops["cut"])))
    refused("operation_derived", reopened(row(opc_operation=s.m.ops["cut"], replaced_qty=1)))
    s.make("cut", "stamp")
    refused("section_unused", reopened(change(s.row("paint"), units_per_output=2)))
    s.make("cut")
    s.book.scrap(0, "paint", 1, key="x", passed=[])
    s.save()
    stood = m.BatchRouteEdge.objects.get(withdrawn_qty=1)
    refused("edge_unused", reopened(erase(stood)))


# ----------------------------------------------------------------------------------------------- quality
def test_a_decision_is_one_decision_about_units_that_are_left() -> None:
    s = Shop(4)
    one, two = at_gate(s, 2), at_gate(s, 1)
    d = decide(s, one, Outcome.RELEASED, 1)
    known = m.QcDispositionEntry.objects.get().disposition_id

    def line(sub: int, qty: int, disposition: uuid.UUID) -> Callable[[], Any]:
        row = s.m.submissions[sub]

        def act() -> None:
            e = s.entry("QC_RELEASE", "gate", qty, "QC_UNDECIDED", "QC_RELEASED", qc_submission=row)
            m.QcDispositionEntry.objects.create(
                qc_submission=row,
                disposition_id=disposition,
                line_no=2,
                outcome="RELEASED",
                source="UNDECIDED",
                qty=qty,
                ledger_entry=e,
            )

        return act

    refused("entry_left", line(two, 2, uuid.uuid4()))  # the gate has two, this submission only one
    refused("entry_whole", line(two, 1, known))
    refused("entry_whole", line(one, 1, known))  # later, in another transaction
    s.book.reverse_disposition(d.id, "back", "synthetic")
    s.save()
    refused("entry_live", line(one, 1, known))


def test_a_received_or_moved_decision_is_not_taken_back() -> None:
    s = Shop(3)
    sub = at_gate(s, 2)
    held = decide(s, sub, Outcome.HOLD, 1)
    decide(s, sub, Outcome.RELEASED, 1, Source.HELD)
    s.make("pack")
    released = decide(s, sub, Outcome.RELEASED, 1)
    s.make("pack")
    s.book.receive("r", 0, sub, released.id, "syn-release", 1)
    s.save()
    rows = {e.disposition_id: e for e in m.QcDispositionEntry.objects.all()}
    by_outcome = {(e.outcome, e.source): e for e in rows.values()}

    def back(e: m.QcDispositionEntry) -> Callable[[], Any]:
        return lambda: m.QcDispositionReversal.objects.create(
            reversal_id=uuid.uuid4(),
            disposition_id=e.disposition_id,
            qc_submission=e.qc_submission,
            reason="synthetic",
            transaction=f7.posting(s.order),
        )

    assert held is not None
    refused("reversal_units", back(by_outcome[("HOLD", "UNDECIDED")]))
    refused("reversal_received", back(by_outcome[("RELEASED", "UNDECIDED")]))


def test_a_submission_and_its_entry_are_the_same() -> None:
    s = Shop(4)
    s.make(*TO_GATE, qty=3)

    def submit(entry_qty: int, **over: Any) -> Callable[[], Any]:
        def act() -> None:
            p = f7.posting(s.order)
            row = m.QcSubmission.objects.create(
                work_batch=s.m.batches[0],
                batch_operation=s.row("gate"),
                is_final_gate=True,
                submission_no=1,
                submitted_qty=1,
                uom_id="PIECE",
                origin="FIRST",
                transaction=p,
            )
            s.entry(
                "QC_SUBMIT", "gate", entry_qty, None, "QC_UNDECIDED", qc_submission=row, transaction=p, **over
            )

        return act

    refused("submission_entry", submit(2))
    with transaction.atomic():
        submit(1)()


def test_a_receipt_starts_without_a_reversal() -> None:
    s = Shop(2)
    d = s.release()
    s.make("pack")
    p = f7.posting(s.order)
    undo = {"reversal_id": uuid.uuid4(), "reversal_reason": "synthetic", "reversal_transaction": p}
    refused(
        "receipt_new",
        lambda: m.FgReceiptMirror.objects.create(
            receipt_id=uuid.uuid4(),
            work_batch=s.m.batches[0],
            qc_submission=s.m.submissions[d.submission],
            qc_release_id=uuid.uuid4(),
            disposition_id=m.QcDispositionEntry.objects.get().disposition_id,
            qty=1,
            transaction=p,
            reversed_at=f7.T0,
            **undo,
        ),
    )


# ------------------------------------------------------------------------------------------------ rework
def test_a_rework_order_follows_its_units() -> None:
    s = Shop(4)
    s.make("cut")
    s.book.station_rework(0, "cut", 1, key="a")
    s.save()
    s.book.station_rework(0, "cut", 2, key="b")
    s.save()
    small, large = s.m.reworks
    data = {"batch_operation": s.row("cut"), "origin": "STATION", "qty": 1}
    refused("rework_order_derived", lambda: m.ReworkOrder.objects.create(**data, returned_qty=1))
    # three units are in REWORK, but this order has only one of them
    more = {"rework_order": small, "pass_kind": "REWORK"}
    refused("rework_order_open: ", lambda: s.entry("REWORK_RETURN", "cut", 2, "REWORK", "GOOD", **more))
    refused(
        "rework_order_entry",
        lambda: s.entry(
            "REWORK_OPEN", "cut", 2, None, "REWORK", rework_order=m.ReworkOrder.objects.create(**data)
        ),
    )
    alien = Shop()
    refused(
        "operation_opc",
        lambda: m.ReworkOperation.objects.create(rework_order=small, opc_operation=alien.m.ops["cut"]),
    )
    opening = m.QuantityLedgerEntry.objects.get(rework_order=small)
    take = {"reverses_entry": opening, "rework_order": small}
    s.entry("REVERSAL", "cut", 1, "REWORK", opening.from_bucket, **take)
    small.refresh_from_db()
    assert small.state == "CANCELLED"
    refused("rework_order_live", lambda: s.entry("REWORK_RETURN", "cut", 1, "REWORK", "GOOD", **more))
    refused("activity_rework_open", lambda: start(s, "cut", pass_kind="REWORK", rework_order=small))
    start(s, "cut", pass_kind="REWORK", rework_order=large)


def test_no_work_starts_in_a_merged_batch() -> None:
    s = Shop(4, 2, 2)
    s.book.merge(1, [0], key="m")
    s.save()
    refused("activity_batch_live", lambda: start(s, batch_operation=s.row("cut", 0)))


# ------------------------------------------------------------------------------------------- replacement
def ask(operation: m.BatchOperation, entry: Any) -> Callable[[], Any]:
    def act() -> None:
        q = m.ReplacementRequest.objects.create(
            batch_operation=operation, qty=1, needs_material=False, requested_by=user()
        )
        m.ReplacementScrap.objects.create(replacement_request=q, ledger_entry=entry, qty=1)

    return act


def test_replacement_belongs_to_a_live_standard_batch_of_an_open_order() -> None:
    s = Shop(4, 2, 2)
    s.make("cut", batch=0)
    s.book.scrap(0, "cut", 1, key="x", from_good=True, passed=[])
    s.save()
    scrap = s.m.entries[-1]
    s.book.merge(1, [0], key="m")
    s.save()
    refused("request_batch", ask(s.row("cut", 0), scrap))
    ask(s.row("cut", 1), scrap)()  # the batch that holds the units now

    r = Shop(1)
    r.receive()
    new = r.book.open_returned_goods(
        SourceKind.CUSTOMER_RETURN, "x", 0, Outcome.SCRAP, returned_qty=1, qty=1, key="r"
    )
    r.save()
    refused("request_batch", ask(r.row("gate", new), r.m.entries[-1]))

    c = Shop(2)
    c.receive()
    c.book.scrap(0, "cut", 1, key="x", passed=[])
    c.save()
    close_order(c.book, OrderState.COMPLETED, open_material_returns=False, short_reason="synthetic")
    c.save()
    refused("request_order_open", ask(c.row("cut"), c.m.entries[-1]))


def test_scrap_in_use_by_a_waiting_request_is_not_reversed() -> None:
    s = Shop(2)
    s.make("cut", qty=2)
    s.book.scrap(0, "cut", 1, key="x", from_good=True, passed=[])
    s.save()
    scrap = s.m.entries[-1]
    ask(s.row("cut"), scrap)()
    refused(
        "ledger_not_replaced", lambda: s.entry("REVERSAL", "cut", 1, "SCRAP", "GOOD", reverses_entry=scrap)
    )


# ------------------------------------------------------------ settled units of a reversed receipt
def wrong_receipt(good: int = 0, right: int = 3) -> tuple[Shop, str, Any]:
    """Six finished in one release, ``right`` and 6 - ``right`` received; the second receipt was wrong and is
    reversed, then ``good`` of its units are received again."""
    s = Shop(6)
    d = s.release(6)
    s.make("pack", qty=6)
    for name, qty in ((f"right{s.key()}", right), (f"wrong{s.key()}", 6 - right)):
        s.book.receive(name, 0, d.submission, d.id, "syn-release", qty)
        s.save()
    s.book.reverse_receipt(name, f"y{s.key()}", "synthetic")
    s.save()
    if good:
        s.book.receive(f"again{s.key()}", 0, d.submission, d.id, "syn-release", good)
        s.save()
    return s, name, d


def settle(s: Shop, receipt: str, qty: int, source: str = "q", total: int | None = None) -> int:
    new = s.book.open_returned_goods(
        SourceKind.RECEIPT_REVERSED,
        source,
        0,
        Outcome.REWORK,
        returned_qty=total or qty,
        qty=qty,
        key=s.key(),
        source_receipt=receipt,
    )
    s.save()
    return new


def settled_row(s: Shop, receipt: Any, qty: int = 1, **over: Any) -> Callable[[], Any]:
    data = {"returned_qty": qty, "receipt_id": as_uuid((str(s.order.pk), receipt)), **over}
    source = data.pop("source", s.m.batches[0])
    return lambda: f7.returned_goods(source, uuid.uuid4(), qty=qty, **data)


def take_back(s: Shop, d: Any) -> Callable[[], Any]:
    return lambda: m.QcDispositionReversal.objects.create(
        reversal_id=uuid.uuid4(),
        disposition_id=as_uuid(d.id),
        qc_submission=s.m.submissions[d.submission],
        reason="synthetic",
        transaction=f7.posting(s.order),
    )


def test_a_settlement_names_a_reversed_receipt_of_its_batch() -> None:
    s, wrong, _ = wrong_receipt()
    right = next(r.id for r in s.book.receipts.values() if r.reversal is None)
    refused("settled_reversed", settled_row(s, right))
    refused("settled_receipt", settled_row(s, "nobody"))
    refused("settled_qty", settled_row(s, wrong, 4))
    refused("settled_qty", settled_row(s, wrong, 1, returned_qty=4))
    first = s.m.batches[settle(s, wrong, 2)]
    refused("settled_qty", settled_row(s, wrong, 2))  # another source id, the same receipt
    refused("settled_receipt", settled_row(s, wrong, source=first))  # a receipt of the other batch
    refused("ck_production_work_batch_source_receipt", lambda: _without_receipt(s))
    refused("ck_production_work_batch_source_receipt", lambda: _with_receipt(s, wrong))
    refused("work_batch_frozen", change(first, source_receipt_id=as_uuid((str(s.order.pk), right))))


def _row(s: Shop, **over: Any) -> Any:
    return f7.batch(
        s.order,
        1,
        s.book.batches[-1].route,
        s.m.ops,
        **{
            "batch_kind": "RETURNED_GOODS",
            "source_id": uuid.uuid4(),
            "returned_qty": 1,
            "source_work_batch": s.m.batches[0],
            "opening_key": str(uuid.uuid4()),
            "status": "REWORK",
            **over,
        },
    )


def _without_receipt(s: Shop) -> Any:
    return _row(s, source_kind="RECEIPT_REVERSED")


def _with_receipt(s: Shop, receipt: str) -> Any:
    return _row(s, source_kind="STORE_BLOCKED", source_receipt_id=as_uuid((str(s.order.pk), receipt)))


def test_settled_units_are_gone_for_their_old_release() -> None:
    s, wrong, d = wrong_receipt(good=1)
    refused("settled_released", settled_row(s, wrong, 3))  # one of the three was received again
    settle(s, wrong, 1)  # three received by right, one again, one settled: one is left
    refused("settled_released", settled_row(s, wrong, 2))

    def receive(qty: int) -> Callable[[], Any]:
        return lambda: m.FgReceiptMirror.objects.create(
            receipt_id=uuid.uuid4(),
            work_batch=s.m.batches[0],
            qc_submission=s.m.submissions[d.submission],
            qc_release_id=uuid.uuid4(),
            disposition_id=as_uuid(d.id),
            qty=qty,
            transaction=f7.posting(s.order),
        )

    refused("RECEIPT_EXCEEDS_RELEASED", receive(2))
    refused("fg_receipt_finished", lambda: s.entry("SCRAP", "pack", 2, "GOOD", "SCRAP"))
    refused("reversal_received", take_back(s, d))
    end = {"status": "CLOSED", "closed_by": user(), "closed_at": Now()}
    refused("SETTLED", change(s.order, **end))
    settle(s, wrong, 1, "other")
    with transaction.atomic():  # four received and two settled are all six
        change(s.order, **end)()
        check_now()


def test_dec_146_an_order_that_lost_goods_after_a_wrong_receipt_closes_with_a_reason() -> None:
    s, wrong, _ = wrong_receipt()
    b = settle(s, wrong, 3)
    end = {"status": "CLOSED", "closed_by": user(), "closed_at": Now()}
    change(s.order, **end)  # built only: units in rework are not lost yet
    s.book.complete_rework(0, scrapped=2, key="lost")
    s.save()
    assert (s.book.batches[b].attainable, lost_after_receipt(s.book)) == (1, 2)
    refused("short_reason", change(s.order, **end))
    with transaction.atomic():
        change(s.order, **end, close_reason="synthetic")()
        check_now()


@pytest.mark.parametrize("settle_first", [True, False])
def test_a_new_release_record_of_the_same_disposition_is_received(settle_first: bool) -> None:
    """Quality writes a new release for the recounted good part: another ``qc_release_id``, the original
    disposition and submission. The end is the same in both orders."""
    s, wrong, d = wrong_receipt()
    if settle_first:
        settle(s, wrong, 1)
    s.book.receive("good", 0, d.submission, d.id, "syn-release-2", 2)
    s.save()
    if not settle_first:
        settle(s, wrong, 1)
    rows = m.FgReceiptMirror.objects.filter(work_batch=s.m.batches[0])
    again = rows.get(qc_release_id=as_uuid("syn-release-2"))
    first = rows.get(receipt_id=as_uuid((str(s.order.pk), wrong)))
    assert first.qc_release_id != again.qc_release_id
    assert (first.disposition_id, first.qc_submission_id) == (again.disposition_id, again.qc_submission_id)
    assert (s.book.net_received(0), s.book.settled(0), s.book.receivable(0)) == (5, 1, 0)
    batch, back = (m.WorkBatch.objects.get(pk=b.pk) for b in s.m.batches)
    assert (batch.status, back.status, back.planned_qty) == ("FG_RECEIVED", "REWORK", 1)
    refused("settled_released", settled_row(s, wrong))


def test_a_release_with_nothing_but_settled_units_is_not_taken_back() -> None:
    s, wrong, d = wrong_receipt(right=1)
    one = next(r.id for r in s.book.receipts.values() if r.reversal is None)
    s.book.reverse_receipt(one, "y", "synthetic")
    s.save()
    settle(s, wrong, 1)
    assert s.book.net_received(0) == 0
    refused("reversal_received", take_back(s, d))
    s.book.scrap(0, "pack", 5, key=s.key(), from_good=True)  # all but the settled one
    s.save()
    refused("fg_receipt_finished", lambda: s.entry("SCRAP", "pack", 1, "GOOD", "SCRAP"))


def test_no_settlement_after_the_release_was_taken_back() -> None:
    s = Shop(2)
    name = s.receive(1)
    s.book.reverse_receipt(name, "y", "synthetic")
    s.save()
    packed = next(e.id for e in s.book.entries if e.op == "pack")
    s.book.reverse_entry(packed, key=s.key())
    s.save()
    s.book.reverse_disposition(next(iter(s.book.dispositions)), "v", "synthetic")
    s.save()
    refused("settled_release: DISPOSITION_REVERSED", settled_row(s, name))


def test_no_split_of_a_batch_with_settled_units() -> None:
    s = Shop(6)
    name = s.receive(2)
    s.book.reverse_receipt(name, "y", "synthetic")
    s.save()
    settle(s, name, 1)

    def split() -> None:
        s.book.settled = lambda *_a, **_k: 0  # type: ignore[method-assign]
        s.book.split(0, 1, (), key="x")
        s.m.sync(s.book)

    refused("link_split", split)
