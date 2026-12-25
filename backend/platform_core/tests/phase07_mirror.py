"""Writes what the pure engine did into the PHASE_07 tables and compares both (07.2).

After an action of the engine :meth:`Mirror.sync` writes the difference of the book as one database
transaction would, checks the deferred rules, and :meth:`Mirror.compare` compares every figure."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.production import status
from platform_core.production.book import BatchKind, Bucket, Kind, OrderBook, RequestState
from platform_core.production.models import (
    BatchLink,
    BatchOperation,
    BatchRouteEdge,
    FgReceiptMirror,
    LedgerWithdrawal,
    ProductionActivity,
    QcDispositionEntry,
    QcDispositionReversal,
    QcSubmission,
    QuantityLedgerEntry,
    ReplacementRequest,
    ReplacementScrap,
    ReworkOrder,
    WipBalance,
    WorkBatch,
    WorkOrder,
)
from platform_core.production.route import RouteFacts

from .phase07_reversal import taken_back

SPACE = uuid.UUID(int=7)


def as_uuid(value: object) -> uuid.UUID:
    return uuid.uuid5(SPACE, str(value))


def check_now() -> None:
    """The deferred rules, as at COMMIT."""
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")


class Mirror:
    def __init__(self, book: OrderBook, facts: RouteFacts) -> None:
        self.order, self.ops = f7.released_order(facts, book.quantity)
        self.line = f5.line()  # every operation is done here unless a test moves it
        self.people = {"syn-a": user(), "syn-b": user(), "operator": user()}
        self.reasons = {"SCRAP": f7.reason("SCRAP"), "REWORK_OPEN": f7.reason("REWORK")}
        self.batches: list[WorkBatch] = []
        self.rows: list[dict[Any, BatchOperation]] = []
        self.entries: list[QuantityLedgerEntry] = []
        self.submissions: list[QcSubmission] = []
        self.reworks: list[ReworkOrder] = []
        self.requests: list[ReplacementRequest] = []
        self.dispositions: set[Any] = set()
        self.reversals: set[Any] = set()
        self.receipts: dict[Any, bool] = {}
        self.planned: list[int] = []
        self.states: list[str] = []
        self.request_states: list[RequestState] = []
        self.worked: set[int] = set()
        self.state = status.OrderState.RELEASED

    def _lists(self) -> dict[str, Any]:
        return {k: v for k, v in vars(self).items() if isinstance(v, (list, dict, set))}

    def attempt(self, book: OrderBook) -> None:
        """``sync`` as a whole or not at all (savepoint and memory)."""
        before = {k: v.copy() for k, v in self._lists().items()}
        state = self.state
        try:
            with transaction.atomic():
                self.sync(book)
        except BaseException:
            vars(self).update(before)
            self.state = state
            raise

    # ------------------------------------------------------------------------------------------ writing
    def sync(self, book: OrderBook) -> None:
        back = any(r.reversal is not None and not self.receipts.get(r.id) for r in book.receipts.values())
        if back:
            taken_back(lambda: self._sync(book))
        else:
            self._sync(book)

    def _sync(self, book: OrderBook) -> None:
        self.post = f7.posting(self.order, self.people["operator"])
        fresh = self._batches(book)
        self._links(book, fresh)
        self._submissions_and_rework(book)
        for d, (reversal, reason) in book.disposition_reversals.items():
            if d not in self.reversals:
                self.reversals.add(d)
                QcDispositionReversal.objects.create(
                    reversal_id=as_uuid(reversal),
                    disposition_id=as_uuid(d),
                    qc_submission=self.submissions[book.dispositions[d].submission],
                    reason=reason,
                    transaction=self.post,
                )
        self._entries(book)
        self._requests(book)
        self._receipts(book)
        self._states(book)
        check_now()

    def _batches(self, book: OrderBook) -> list[int]:
        fresh = []
        for b in book.batches[len(self.batches) :]:
            over: dict[str, Any] = {"status": str(status.batch_state(book, b.id))}
            if b.kind == BatchKind.RETURNED_GOODS:
                assert b.source_batch is not None
                over |= {
                    "batch_kind": "RETURNED_GOODS",
                    "source_kind": str(b.source_kind),
                    "source_id": as_uuid((str(self.order.pk), b.source_id)),
                    "returned_qty": b.returned_qty,
                    "source_work_batch": self.batches[b.source_batch],
                    "source_receipt_id": b.source_receipt and as_uuid((str(self.order.pk), b.source_receipt)),
                    "opening_key": f"syn-{uuid.uuid4()}",
                }
            row, rows = f7.batch(self.order, b.planned, b.route, self.ops, self.line, **over)
            self.batches.append(row)
            self.rows.append(rows)
            self.planned.append(b.planned)
            self.states.append(over["status"])
            fresh.append(b.id)
        return fresh

    def _links(self, book: OrderBook, fresh: list[int]) -> None:
        old = self.planned.copy()
        for b in book.batches:
            merged = b.merged_into is not None and self.states[b.id] != "MERGED"
            if merged:
                assert b.merged_into is not None
                self._link("MERGE", b.id, b.merged_into, old[b.id])
            elif b.planned < old[b.id]:
                self._link("SPLIT", b.id, fresh[0], old[b.id] - b.planned)
            elif b.id in fresh and b.source_batch is not None:
                self._link("RETURNED_GOODS", b.source_batch, b.id, b.planned)
            self.planned[b.id] = b.planned

    def _link(self, kind: str, source: int, target: int, qty: int) -> None:
        BatchLink.objects.create(
            kind=kind,
            work_order=self.order,
            source_batch=self.batches[source],
            target_batch=self.batches[target],
            qty=qty,
            transaction=self.post,
        )

    def _submissions_and_rework(self, book: OrderBook) -> None:
        for s in book.submissions[len(self.submissions) :]:
            self.submissions.append(
                QcSubmission.objects.create(
                    work_batch=self.batches[s.batch],
                    batch_operation=self.rows[s.batch][s.op],
                    is_final_gate=s.is_final_gate,
                    submission_no=s.no,
                    submitted_qty=s.qty,
                    uom_id="PIECE",
                    origin=s.origin,
                    parent_submission=None if s.parent is None else self.submissions[s.parent],
                    source_kind=str(s.source_kind),
                    source_id=self.batches[s.batch].source_id,
                    transaction=self.post,
                )
            )
        of = {r: d.id for d in book.dispositions.values() for r in d.rework}
        for w in book.reworks[len(self.reworks) :]:
            self.reworks.append(
                ReworkOrder.objects.create(
                    batch_operation=self.rows[w.batch][w.op],
                    origin=w.origin,
                    qty=w.qty,
                    qc_submission=None if w.submission is None else self.submissions[w.submission],
                    disposition_id=as_uuid(of[w.id]) if w.id in of else None,
                )
            )
        for w in book.reworks:
            if w.worked and w.id not in self.worked and w.returned + w.scrapped < w.qty:
                if not ReworkOrder.objects.get(pk=self.reworks[w.id].pk).work_started and not any(
                    e.rework == w.id for e in book.entries[len(self.entries) :]
                ):
                    act = ProductionActivity.objects.create(
                        batch_operation=self.rows[w.batch][w.op],
                        pass_kind="REWORK",
                        rework_order=self.reworks[w.id],
                        started_at=f7.T0,
                    )
                    ProductionActivity.objects.filter(pk=act.pk).update(state="CLOSED", closed_at=f7.T0)
                self.worked.add(w.id)

    def _entries(self, book: OrderBook) -> None:
        line = {e: (d, i) for d in book.dispositions.values() for i, e in enumerate(d.entries)}
        for e in book.entries[len(self.entries) :]:
            rows = self.rows[e.batch]
            rework = e.kind in (Kind.REWORK_RETURN, Kind.REWORK_SCRAP)
            old = None if e.reverses is None else self.entries[e.reverses]
            row = QuantityLedgerEntry.objects.create(
                transaction=self.post,
                work_batch=self.batches[e.batch],
                batch_operation=rows[e.op],
                kind=str(e.kind),
                pass_kind=old.pass_kind if old is not None else "REWORK" if rework else "FIRST",
                qty=e.qty,
                uom_id="PIECE",
                from_bucket=None if e.frm is None else str(e.frm),
                to_bucket=None if e.to is None else str(e.to),
                rework_order=None if e.rework is None else self.reworks[e.rework],
                qc_submission=None if e.submission is None else self.submissions[e.submission],
                reason_code=self.reasons.get(str(e.kind)),
                reverses_entry=old,
                occurred_at=f7.T0,
                recorded_by=self.people["operator"],
            )
            self.entries.append(row)
            if e.reverses is None:
                for p, s in e.withdrawn:
                    edge = BatchRouteEdge.objects.get(predecessor=rows[p], successor=rows[s])
                    assert edge.section_branch is not None
                    LedgerWithdrawal.objects.create(
                        ledger_entry=row, route_edge=edge, section_branch=edge.section_branch
                    )
            if e.id in line:
                d, i = line[e.id]
                QcDispositionEntry.objects.create(
                    qc_submission=self.submissions[d.submission],
                    disposition_id=as_uuid(d.id),
                    line_no=i + 1,
                    outcome=str(d.lines[i].outcome),
                    source=str(d.lines[i].source),
                    qty=e.qty,
                    ledger_entry=row,
                )

    def _requests(self, book: OrderBook) -> None:
        self._decisions(book)  # a rejected request frees its scrap for the new ones
        for q in book.replacements[len(self.requests) :]:
            row = ReplacementRequest.objects.create(
                batch_operation=self.rows[q.batch][q.op],
                qty=sum(n for _, n in q.takes),
                needs_material=False,
                requested_by=self.people["syn-a"],
            )
            for e, n in q.takes:
                ReplacementScrap.objects.create(replacement_request=row, ledger_entry=self.entries[e], qty=n)
            self.requests.append(row)
            self.request_states.append(RequestState.REQUESTED)
        self._decisions(book)

    def _decisions(self, book: OrderBook) -> None:
        for q in book.replacements[: len(self.requests)]:
            old = self.request_states[q.id]
            if q.state == old:
                continue
            mine = ReplacementRequest.objects.filter(pk=self.requests[q.id].pk)
            if old == RequestState.REQUESTED:
                first = "REJECTED" if q.state == RequestState.REJECTED else "APPROVED"
                mine.update(
                    status=first,
                    decided_by=self.people["syn-b"],
                    decided_at=Now(),
                    decision_reason="synthetic",
                )
            if q.state == RequestState.CANCELLED:
                mine.update(status="CANCELLED", cancelled_by=self.people["syn-b"], cancelled_at=Now())
            self.request_states[q.id] = q.state

    def _receipts(self, book: OrderBook) -> None:
        for r in book.receipts.values():
            if r.id not in self.receipts:
                FgReceiptMirror.objects.create(
                    receipt_id=as_uuid((str(self.order.pk), r.id)),
                    work_batch=self.batches[r.batch],
                    qc_submission=self.submissions[r.submission],
                    qc_release_id=as_uuid(r.release),
                    disposition_id=as_uuid(r.disposition),
                    qty=r.qty,
                    transaction=self.post,
                )
                self.receipts[r.id] = False
            if r.reversal is not None and not self.receipts[r.id]:
                FgReceiptMirror.objects.filter(receipt_id=as_uuid((str(self.order.pk), r.id))).update(
                    reversal_id=as_uuid((str(self.order.pk), r.reversal[0])),
                    reversal_reason=r.reversal[1],
                    reversal_transaction=self.post,
                    reversed_at=Now(),
                )
                self.receipts[r.id] = True

    def _states(self, book: OrderBook) -> None:
        now = status.order_state(book, self.state)
        opened = now != self.state and self.state == status.OrderState.CLOSED
        if opened:  # before its batches change again
            self._order_state(now)
        for b in book.batches:
            new = str(status.batch_state(book, b.id))
            planned = WorkBatch.objects.get(pk=self.batches[b.id].pk).planned_qty
            if new != self.states[b.id] or planned != b.planned:
                WorkBatch.objects.filter(pk=self.batches[b.id].pk).update(
                    status=new,
                    planned_qty=b.planned,
                    merged_into=None if b.merged_into is None else self.batches[b.merged_into],
                )
                self.states[b.id] = new
        if not opened and now != self.state:
            self._order_state(now)

    def _order_state(self, new: status.OrderState) -> None:
        change: dict[str, Any] = {"status": str(new)}
        if new == status.OrderState.CLOSED:
            change |= {"closed_by": self.people["syn-b"], "closed_at": Now(), "close_reason": "synthetic"}
        WorkOrder.objects.filter(pk=self.order.pk).update(**change)
        self.state = new

    def close(self, reason: str) -> None:
        """The stored order closed with this reason, judged at once."""
        WorkOrder.objects.filter(pk=self.order.pk).update(
            status="CLOSED", closed_by=self.people["syn-b"], closed_at=Now(), close_reason=reason
        )
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")

    # ---------------------------------------------------------------------------------------- comparing
    def compare(self, book: OrderBook) -> None:
        stock = {
            (w.batch_operation_id, w.bucket): w.qty
            for w in WipBalance.objects.filter(batch_operation__work_batch__work_order=self.order)
        }
        ops = {o.pk: o for o in BatchOperation.objects.filter(work_batch__work_order=self.order)}
        edges = {
            (e.predecessor_id, e.successor_id): e
            for e in BatchRouteEdge.objects.filter(work_batch__work_order=self.order)
        }
        for b in book.batches:
            rows = self.rows[b.id]
            extra = b.allowance()
            for o in b.route.order:
                row = ops[rows[o].pk]
                for bucket in Bucket:
                    assert stock.get((row.pk, str(bucket)), 0) == b.qty(o, bucket), (b.id, o, bucket)
                assert (row.replaced_qty, row.replacement_qty) == (b.replaced[o], extra[o]), (b.id, o)
            for p, s in b.route.edges():
                e = edges[(rows[p].pk, rows[s].pk)]
                assert e.withdrawn_qty == b.withdrawn[(p, s)]
                assert e.replaced_withdrawn_qty == b.replaced_withdrawn[(p, s)]
            with connection.cursor() as cur:
                cur.execute(
                    "SELECT phase07_finished(%s), phase07_attainable(%s), phase07_net_received(%s)",
                    [self.batches[b.id].pk] * 3,
                )
                assert cur.fetchone() == (b.finished, b.attainable, book.net_received(b.id)), b.id
        with connection.cursor() as cur:
            cur.execute("SELECT phase07_lost_after_receipt(%s)", [self.order.pk])
            assert cur.fetchone() == (status.lost_after_receipt(book),), "DEC-146"
        saved = {w.pk: w for w in ReworkOrder.objects.filter(pk__in=[w.pk for w in self.reworks])}
        for w in book.reworks:
            mine = saved[self.reworks[w.id].pk]
            figures = (mine.returned_qty, mine.scrapped_qty, mine.state)
            assert figures == (w.returned, w.scrapped, str(w.state))
