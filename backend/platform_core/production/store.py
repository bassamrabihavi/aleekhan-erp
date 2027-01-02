"""The :class:`~.book.OrderBook` of a work order, read from the tables and written back (07.3 part B).

A service holds the locks (``p7common.once``), loads the book, calls the engine, and :meth:`Store.save` writes
what the engine did: new batches with their route, links, submissions, rework orders, ledger entries with
their withdrawal and disposition lines, receipts, and the states that follow. The order of writing is that of
``docs/db/PHASE_07_ERD.md`` section 4. No rule is decided here; the guards of 0701 check the same rules again
underneath.

The engine numbers its things; the lists of this class translate a number into the id of the row. Operations
are called by the id of their OPC operation in every batch.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.engine.context import db_now
from platform_core.engineering.bom_aggregate import BomTreeInvalid, NodeIn, path_quantities
from platform_core.engineering.bom_models import BomNode
from platform_core.engineering.opc_models import OpcDependency, OpcOperation

from . import ports, status
from .book import (
    Batch,
    BatchKind,
    Bucket,
    Disposition,
    Entry,
    Kind,
    Line,
    OrderBook,
    Outcome,
    Receipt,
    Replacement,
    RequestState,
    Rework,
    Source,
    SourceKind,
    Submission,
)
from .models import (
    BatchLink,
    BatchOperation,
    BatchRouteEdge,
    FgReceiptMirror,
    LedgerWithdrawal,
    LineSplitOperation,
    LineSplitRequest,
    LineSplitShare,
    ProductionActivity,
    ProductionPosting,
    QcDispositionEntry,
    QcDispositionReversal,
    QcSubmission,
    QuantityLedgerEntry,
    ReplacementAllowance,
    ReplacementRequest,
    ReplacementScrap,
    ReworkOrder,
    WipBalance,
    WorkBatch,
    WorkOrder,
    WorkOrderSeparatePair,
)
from .p7common import doc_number, policy_in_force
from .refusals import R7, refuse
from .route import Decision, NodeFacts, OpFacts, Route, RouteFacts, build_route, single_gate_route
from .status import OrderState

NUMBER: Final = {BatchKind.STANDARD: "WB", BatchKind.RETURNED_GOODS: "RG"}


# ------------------------------------------------------------------------------------------- route facts
def read_route_facts(opc_revision_id: uuid.UUID, bom_revision_id: uuid.UUID) -> RouteFacts:
    """The pinned OPC and BOM as the engine reads them."""
    rows = list(BomNode.objects.filter(bom_revision_id=bom_revision_id).order_by("sort_order", "pk"))
    try:
        qty = (
            path_quantities([NodeIn(n.pk, n.parent_node_id, n.qty_per_parent) for n in rows]) if rows else {}
        )
    except BomTreeInvalid:
        refuse(R7.INVALID, field="nodes", detail="the BOM is not one tree")
    nodes = tuple(
        NodeFacts(
            n.pk,
            n.parent_node_id,
            qty[n.pk],
            None if n.cut_qty_per_unit is None else Decimal(n.cut_qty_per_unit),
        )
        for n in rows
    )
    ops = tuple(
        OpFacts(o.pk, o.op_kind, o.bom_node_id, o.quality_gate, o.optional, o.alternative_group)
        for o in OpcOperation.objects.filter(opc_revision_id=opc_revision_id).order_by("seq_label", "pk")
    )
    deps = OpcDependency.objects.filter(opc_revision_id=opc_revision_id).order_by("pk")
    return RouteFacts(ops, tuple(deps.values_list("predecessor_id", "successor_id")), nodes)


@lru_cache(maxsize=64)
def _pinned_facts(opc_revision_id: uuid.UUID, bom_revision_id: uuid.UUID) -> RouteFacts:
    """Only for released orders: the pinned revisions are approved and never change."""
    return read_route_facts(opc_revision_id, bom_revision_id)


@lru_cache(maxsize=256)
def _route(facts: RouteFacts, decisions: frozenset[tuple[uuid.UUID, Decision]]) -> Route:
    return build_route(facts, dict(decisions))


def _id(value: Any) -> Any:
    """The engine calls its ids only hashable; those of the services are UUIDs."""
    assert value is None or isinstance(value, uuid.UUID)
    return value


@dataclass
class Info:
    """What the engine does not know of an entry: who works, when, why."""

    activity: ProductionActivity | None = None
    reason_code_id: uuid.UUID | None = None
    defect_code: str | None = None
    note: str = ""
    occurred_at: dt.datetime | None = None
    bundle_id: uuid.UUID | None = None
    outside_shift: bool = False
    link_reason: str = ""
    line_split_request_id: uuid.UUID | None = None
    decision_reasons: Mapping[uuid.UUID, str] = field(default_factory=dict)  # of a route decision
    lines: Mapping[uuid.UUID, uuid.UUID] = field(default_factory=dict)  # operation -> line, of a new batch
    opening_key: str | None = None  # of a returned-goods batch
    batch_id: uuid.UUID | None = None  # of the one new batch, so that a repetition finds it
    request_id: uuid.UUID | None = None  # the same for the one new replacement request
    needs_material: bool = False  # of a replacement request
    request_reason: str = ""
    decision_reason: str = ""


class Store:
    """Use only behind the locks of the order and of all its batches."""

    def __init__(self, order_id: uuid.UUID) -> None:
        self.order = WorkOrder.objects.get(pk=order_id)
        if self.order.opc_revision_id is None or self.order.bom_revision_id is None:
            refuse(R7.STATE_NOT_ALLOWED, field="status", detail="the work order is not released")
        self.facts = _pinned_facts(self.order.opc_revision_id, self.order.bom_revision_id)
        pairs = WorkOrderSeparatePair.objects.filter(work_order=self.order)
        self.book = OrderBook(
            self.order.quantity,
            policy_in_force(),
            pairs.values_list("first_operation_id", "second_operation_id"),
        )
        self.batches: list[WorkBatch] = []
        self.rows: list[dict[Any, BatchOperation]] = []  # by OPC operation
        self.entries: list[uuid.UUID] = []
        self.submissions: list[uuid.UUID] = []
        self.reworks: list[uuid.UUID] = []
        self.requests: list[uuid.UUID] = []
        self._load()
        self._remember()

    # ------------------------------------------------------------------------------------------ reading
    def _load(self) -> None:
        book = self.book
        book.closed = self.order.status == OrderState.CLOSED
        self.batches = list(WorkBatch.objects.filter(work_order=self.order).order_by("created_at", "pk"))
        number = {b.pk: i for i, b in enumerate(self.batches)}
        self.rows = [{} for _ in self.batches]
        self._place: dict[uuid.UUID, tuple[int, uuid.UUID]] = {}
        ops = BatchOperation.objects.filter(work_batch__work_order=self.order).order_by("route_position")
        for o in ops:
            self.rows[number[o.work_batch_id]][o.opc_operation_id] = o
            self._place[o.pk] = (number[o.work_batch_id], o.opc_operation_id)
        for i, b in enumerate(self.batches):
            book.batches.append(self._batch(i, b, number))
        for op_id, bucket, qty in WipBalance.objects.filter(
            batch_operation__work_batch__work_order=self.order
        ).values_list("batch_operation_id", "bucket", "qty"):
            i, op = self._place[op_id]
            book.batches[i].stock[(op, Bucket(bucket))] = qty
        self._edges: dict[uuid.UUID, tuple[uuid.UUID, uuid.UUID]] = {}
        for e in BatchRouteEdge.objects.filter(work_batch__work_order=self.order):
            batch, p = self._place[e.predecessor_id]
            edge = (p, self._place[e.successor_id][1])
            self._edges[e.pk] = edge
            if e.withdrawn_qty:
                book.batches[batch].withdrawn[edge] = e.withdrawn_qty
            if e.replaced_withdrawn_qty:
                book.batches[batch].replaced_withdrawn[edge] = e.replaced_withdrawn_qty
        self._load_quality(number)
        self._load_entries(number)
        self._load_dispositions()
        self._load_requests()
        subs = {pk: i for i, pk in enumerate(self.submissions)}
        for r in FgReceiptMirror.objects.filter(work_batch__work_order=self.order).order_by(
            "received_at", "pk"
        ):
            undone = None if r.reversal_id is None else (r.reversal_id, r.reversal_reason or "")
            book.receipts[r.receipt_id] = Receipt(
                r.receipt_id,
                number[r.work_batch_id],
                subs[r.qc_submission_id],
                r.disposition_id,
                r.qc_release_id,
                r.qty,
                undone,
            )

    def _batch(self, i: int, b: WorkBatch, number: Mapping[uuid.UUID, int]) -> Batch:
        rows = self.rows[i]
        common: dict[str, Any] = {
            "merged_into": None if b.merged_into_id is None else number[b.merged_into_id],
            "source_kind": SourceKind(b.source_kind),
            "source_id": b.source_id,
            "source_batch": None if b.source_work_batch_id is None else number[b.source_work_batch_id],
            "returned_qty": b.returned_qty,
            "source_receipt": b.source_receipt_id,
        }
        if b.batch_kind == BatchKind.RETURNED_GOODS:
            (gate,) = rows
            out = Batch(i, BatchKind.RETURNED_GOODS, b.planned_qty, single_gate_route(gate), **common)
        else:
            chosen: dict[Any, Decision] = {
                o: Decision(r.route_decision) for o, r in rows.items() if r.route_decision
            }
            route = _route(self.facts, frozenset(chosen.items()))
            out = Batch(i, BatchKind.STANDARD, b.planned_qty, route, self.facts, chosen, **common)
        for o, r in rows.items():
            if r.replaced_qty:
                out.replaced[o] = r.replaced_qty
        return out

    def _load_quality(self, number: Mapping[uuid.UUID, int]) -> None:
        known: dict[uuid.UUID, int] = {}
        rows = list(
            QcSubmission.objects.filter(work_batch__work_order=self.order).order_by(
                "batch_operation_id", "submission_no"
            )
        )
        for i, s in enumerate(rows):
            known[s.pk] = i
        for i, s in enumerate(rows):
            self.submissions.append(s.pk)
            self.book.submissions.append(
                Submission(
                    i,
                    number[s.work_batch_id],
                    self._place[s.batch_operation_id][1],
                    s.submission_no,
                    s.submitted_qty,
                    s.origin,
                    None if s.parent_submission_id is None else known[s.parent_submission_id],
                    SourceKind(s.source_kind),
                    s.source_id,
                    s.is_final_gate,
                )
            )
        reworks = ReworkOrder.objects.filter(batch_operation__work_batch__work_order=self.order)
        for i, w in enumerate(reworks.order_by("created_at", "pk")):
            batch, op = self._place[w.batch_operation_id]
            self.reworks.append(w.pk)
            self.book.reworks.append(
                Rework(
                    i,
                    batch,
                    op,
                    w.origin,
                    w.qty,
                    None if w.qc_submission_id is None else known[w.qc_submission_id],
                    w.returned_qty,
                    w.scrapped_qty,
                    w.work_started,
                    w.state == "CANCELLED",
                )
            )

    def _load_entries(self, number: Mapping[uuid.UUID, int]) -> None:
        stood: dict[uuid.UUID, list[tuple[int, tuple[uuid.UUID, uuid.UUID]]]] = defaultdict(list)
        for entry, edge, branch in LedgerWithdrawal.objects.filter(
            ledger_entry__work_batch__work_order=self.order
        ).values_list("ledger_entry_id", "route_edge_id", "section_branch"):
            stood[entry].append((branch, self._edges[edge]))
        subs = {pk: i for i, pk in enumerate(self.submissions)}
        reworks = {pk: i for i, pk in enumerate(self.reworks)}
        disposed = dict(
            QcDispositionEntry.objects.filter(qc_submission_id__in=self.submissions).values_list(
                "ledger_entry_id", "disposition_id"
            )
        )
        known: dict[uuid.UUID, int] = {}
        rows = QuantityLedgerEntry.objects.filter(work_batch__work_order=self.order)
        # by number, not by time: ``recorded_at`` is the start of a transaction that may have waited
        for i, e in enumerate(rows.order_by("work_batch_id", "entry_no")):
            known[e.pk] = i
            back = None if e.reverses_entry_id is None else known[e.reverses_entry_id]
            first = e.pk if e.reverses_entry_id is None else e.reverses_entry_id
            self.entries.append(e.pk)
            self.book.entries.append(
                Entry(
                    i,
                    number[e.work_batch_id],
                    self._place[e.batch_operation_id][1],
                    Kind(e.kind),
                    e.qty,
                    None if e.from_bucket is None else Bucket(e.from_bucket),
                    None if e.to_bucket is None else Bucket(e.to_bucket),
                    None if e.rework_order_id is None else reworks[e.rework_order_id],
                    None if e.qc_submission_id is None else subs[e.qc_submission_id],
                    disposed.get(first),
                    back,
                    tuple(edge for _, edge in sorted(stood.get(first, ()), key=lambda x: x[0])),
                )
            )
            if back is not None:
                self.book.reversed.add(back)

    def _load_dispositions(self) -> None:
        subs = {pk: i for i, pk in enumerate(self.submissions)}
        known = {pk: i for i, pk in enumerate(self.entries)}
        lines: dict[uuid.UUID, list[QcDispositionEntry]] = defaultdict(list)
        rows = QcDispositionEntry.objects.filter(qc_submission_id__in=self.submissions)
        for row in rows.order_by("disposition_id", "line_no"):
            lines[row.disposition_id].append(row)
        for d, parts in lines.items():
            entries = tuple(known[p.ledger_entry_id] for p in parts)
            reworks = (self.book.entries[e].rework for e in entries)
            self.book.dispositions[d] = Disposition(
                d,
                subs[parts[0].qc_submission_id],
                tuple(Line(Outcome(p.outcome), Source(p.source), p.qty, p.defect_code) for p in parts),
                entries,
                tuple(r for r in reworks if r is not None),
            )
        for back in QcDispositionReversal.objects.filter(qc_submission_id__in=self.submissions):
            self.book.disposition_reversals[back.disposition_id] = (back.reversal_id, back.reason)

    def _load_requests(self) -> None:
        known = {pk: i for i, pk in enumerate(self.entries)}
        takes: dict[uuid.UUID, list[tuple[int, int]]] = defaultdict(list)
        mine = ReplacementRequest.objects.filter(batch_operation__work_batch__work_order=self.order)
        for t in ReplacementScrap.objects.filter(replacement_request__in=mine):
            takes[t.replacement_request_id].append((known[t.ledger_entry_id], t.qty))
        for i, q in enumerate(mine.order_by("created_at", "pk")):
            batch, op = self._place[q.batch_operation_id]
            self.requests.append(q.pk)
            self.book.replacements.append(
                Replacement(
                    i,
                    batch,
                    op,
                    tuple(sorted(takes[q.pk])),
                    q.requested_by_id,
                    RequestState(q.status),
                    q.decided_by_id,
                )
            )

    # ------------------------------------------------------------------------------------------ look-ups
    def batch_no(self, work_batch_id: uuid.UUID) -> int:
        """The number of a batch in the book."""
        found = next((i for i, b in enumerate(self.batches) if b.pk == work_batch_id), None)
        if found is None:
            refuse(R7.INVALID, field="work_batch_id", detail="not a batch of this work order")
        return found

    def place(self, batch_operation_id: uuid.UUID) -> tuple[int, uuid.UUID]:
        """(batch number, OPC operation) of a batch operation."""
        if batch_operation_id not in self._place:
            refuse(R7.INVALID, field="batch_operation_id", detail="not an operation of this work order")
        return self._place[batch_operation_id]

    def number(self, known: list[uuid.UUID], pk: uuid.UUID, *, field: str) -> int:
        if pk not in known:
            refuse(R7.INVALID, field=field, detail="not a record of this work order")
        return known.index(pk)

    def split_covers(self, op: uuid.UUID, shares: Mapping[uuid.UUID, int]) -> bool:
        """P07-INV-07: one APPROVED request names the operation and holds every line with enough planned
        quantity (REV-0961, REV-0962)."""
        asked = LineSplitRequest.objects.filter(
            work_order=self.order,
            status="APPROVED",
            pk__in=LineSplitOperation.objects.filter(opc_operation_id=op).values("line_split_request_id"),
        )
        for request in asked:
            given = dict(
                LineSplitShare.objects.filter(line_split_request=request).values_list("line_id", "qty")
            )
            if all(given.get(line, 0) >= qty for line, qty in shares.items()):
                return True
        return False

    def check_lines(self, wanted: Mapping[tuple[int, uuid.UUID], uuid.UUID | None]) -> None:
        """May the operations stand on these lines? ``wanted``: (batch, operation) -> line, over what is
        stored. The planned quantities are those of the book."""
        for op in {o for _, o in wanted}:
            shares: dict[uuid.UUID, int] = defaultdict(int)
            for b in self.book.batches:
                live = b.kind == BatchKind.STANDARD and b.merged_into is None
                if not live or (b.id < len(self.batches) and self.batches[b.id].status == "CANCELLED"):
                    continue
                row = self.rows[b.id].get(op) if b.id < len(self.rows) else None
                line = wanted.get((b.id, op), None if row is None else row.line_id)
                performed = op in b.route.m or (row is not None and row.state != "SKIPPED")
                if line is not None and performed:
                    shares[line] += b.planned
            if len(shares) > 1:
                line, *others = shares
                covered = self.split_covers(op, shares)
                status.check_line(self.book.policy, line, others, split_approved=covered)

    # ------------------------------------------------------------------------------------------ writing
    def _remember(self) -> None:
        self._planned = [b.planned for b in self.book.batches]
        self._request_states = [q.state for q in self.book.replacements]
        self._merged = [b.merged_into is not None for b in self.book.batches]
        self._decisions = [dict(b.decisions) for b in self.book.batches]
        self._disposed = set(self.book.dispositions)
        self._undone = set(self.book.disposition_reversals)
        self._receipts = {i: r.reversal is not None for i, r in self.book.receipts.items()}

    def save(self, posting: ProductionPosting, info: Info | None = None) -> None:
        """Everything the engine did since the last call, in one posting."""
        self.posting, self.info, self.by_id = posting, info or Info(), posting.recorded_by_id
        self.now = db_now()
        fresh = self._save_batches()
        self._save_routes(fresh)
        self._save_links(fresh)
        self._save_quality()
        self._save_entries()
        self._save_receipts()
        self._save_requests()
        self.save_states()
        self._remember()

    def save_requests(self, by_id: uuid.UUID, info: Info | None = None) -> None:
        """Replacement requests and their decisions: they move no unit, so there is no posting."""
        self.info, self.by_id = info or Info(), by_id
        self._save_requests()
        self.save_states()
        self._remember()

    def save_route(self, by_id: uuid.UUID, info: Info) -> None:
        """A route decision: it moves no unit, so there is no posting."""
        self.info, self.by_id = info, by_id
        self._save_routes([])
        self.save_states()
        self._remember()

    def _save_batches(self) -> list[int]:
        fresh = list(range(len(self.batches), len(self.book.batches)))
        for i in fresh:
            b = self.book.batches[i]
            data: dict[str, Any] = {} if self.info.batch_id is None else {"id": self.info.batch_id}
            if b.kind == BatchKind.RETURNED_GOODS:
                assert b.source_batch is not None
                data |= {
                    "source_kind": str(b.source_kind),
                    "source_id": b.source_id,
                    "returned_qty": b.returned_qty,
                    "source_work_batch": self.batches[b.source_batch],
                    "source_receipt_id": b.source_receipt,
                    "opening_key": self.info.opening_key,
                }
            row = WorkBatch.objects.create(
                batch_no=doc_number(NUMBER[b.kind]),
                batch_kind=str(b.kind),
                work_order=self.order,
                serial_id=self.order.serial_id,
                opc_revision_id=_id(self.order.opc_revision_id),
                planned_qty=b.planned,
                status=str(status.batch_state(self.book, b.id)),
                created_by_id=self.posting.recorded_by_id,
                **data,
            )
            self.batches.append(row)
            self.rows.append({})
        return fresh

    def _save_routes(self, fresh: list[int]) -> None:
        for i, b in enumerate(self.book.batches):
            if i in fresh:
                self._write_route(i)
            elif b.decisions != self._decisions[i]:
                WorkBatch.objects.filter(pk=self.batches[i].pk).update(route_frozen=False)
                self._write_route(i)

    def _uom(self, op: uuid.UUID, units_per_output: int) -> str:
        """Pieces, unless the operation works on the output unit itself (a pair)."""
        facts = {o.id: o for o in self.facts.ops}
        root = next((n.id for n in self.facts.nodes if n.parent is None), None)
        whole = units_per_output == 1 and facts[op].node in (None, root)
        return str(self.order.uom_id) if whole else "PIECE"

    def _write_route(self, i: int) -> None:
        """The rows and steps of the engine's route in batch ``i``, then frozen."""
        b, batch, rows = self.book.batches[i], self.batches[i], self.rows[i]
        route = b.route
        by_id = {o.id: o for o in self.facts.ops}
        listed: list[Any] = list(route.order)
        if b.kind == BatchKind.STANDARD:
            listed += [o.id for o in self.facts.ops if o.id not in route.m]
        like = b.source_batch if b.source_batch is not None else self._split_from(i)
        values: dict[Any, dict[str, Any]] = {}
        for at, o in enumerate(listed):
            chosen = b.decisions.get(o)
            counted = by_id[o].kind != "SETUP"
            skipped = (o not in route.m and counted) or chosen == Decision.SKIP
            values[o] = {
                "route_position": at,
                "units_per_output": route.m.get(o, 1),
                "route_decision": None if chosen is None else str(chosen),
            }
            old = rows.get(o)
            values[o]["state"] = (
                "SKIPPED" if skipped else "OPEN" if old is None or old.state == "SKIPPED" else old.state
            )
            if o in self.info.decision_reasons:
                values[o]["route_decision_reason"] = self.info.decision_reasons[o]
            elif old is None and like is not None and b.kind == BatchKind.STANDARD:
                values[o]["route_decision_reason"] = self.rows[like][o].route_decision_reason
            if old is None:
                before = self.rows[like].get(o) if like is not None and b.kind == BatchKind.STANDARD else None
                rows[o] = BatchOperation.objects.create(
                    work_batch=batch,
                    opc_operation_id=o,
                    uom_id=self._uom(o, route.m.get(o, 1)),
                    is_counted=counted,
                    is_quality_gate=by_id[o].gate,
                    is_final_gate=o == route.final,
                    line_id=self.info.lines.get(o, None if before is None else before.line_id),
                    station_id=None if before is None else before.station_id,
                    created_by_id=self.by_id,
                    # state and decision belong together and are set below, when the steps are known
                    **{**values[o], "route_position": 5000 + at, "state": "OPEN", "route_decision": None},
                )
                self._place[rows[o].pk] = (i, o)
        for shift in (10_000, 0):  # the positions are unique, so they move in two steps
            for o in listed:
                place = route.place.get(o)
                change = {"route_position": shift + values[o]["route_position"]}
                if not shift:
                    change = {
                        **values[o],
                        "section_fork": None if place is None else rows[place[0].fork],
                        "section_branch": None if place is None else place[1],
                    }
                BatchOperation.objects.filter(pk=rows[o].pk).update(**change)
        self._write_edges(i, route)
        WorkBatch.objects.filter(pk=batch.pk).update(route_frozen=True)
        batch.refresh_from_db()
        for row in rows.values():
            row.refresh_from_db()

    def _split_from(self, i: int) -> int | None:
        """The batch a new STANDARD batch was split from: the one whose planned quantity fell."""
        fell = [j for j, n in enumerate(self._planned) if self.book.batches[j].planned < n]
        return fell[0] if fell and i >= len(self._planned) else None

    def _write_edges(self, i: int, route: Route) -> None:
        rows = self.rows[i]
        wanted: dict[tuple[Any, Any], tuple[Any, int | None]] = {e: (None, None) for e in route.edges()}
        for section in route.sections:
            for branch in range(len(section.branches)):
                for e in section.edges(branch):
                    wanted[e] = (section.fork, branch)
        for old in BatchRouteEdge.objects.filter(work_batch=self.batches[i]):
            key = (self._place[old.predecessor_id][1], self._place[old.successor_id][1])
            fork, branch_no = wanted.get(key, (None, None))
            fork_id = None if fork is None else rows[fork].pk
            if key in wanted and (old.section_fork_id, old.section_branch) == (fork_id, branch_no):
                del wanted[key]
            else:
                old.delete()
                self._edges.pop(old.pk, None)
        for (p, s), (fork, branch_no) in wanted.items():
            row = BatchRouteEdge.objects.create(
                work_batch=self.batches[i],
                predecessor=rows[p],
                successor=rows[s],
                section_fork=None if fork is None else rows[fork],
                section_branch=branch_no,
            )
            self._edges[row.pk] = (p, s)

    def _save_links(self, fresh: list[int]) -> None:
        for b in self.book.batches:
            old = 0 if b.id in fresh else self._planned[b.id]
            if b.id in fresh:
                if b.source_batch is not None:
                    self._link("RETURNED_GOODS", b.source_batch, b.id, b.planned)
            elif b.merged_into is not None and not self._merged[b.id]:
                self._link("MERGE", b.id, b.merged_into, old)
            elif b.planned < old:
                self._link("SPLIT", b.id, fresh[0], old - b.planned)

    def _link(self, kind: str, source: int, target: int, qty: int) -> None:
        BatchLink.objects.create(
            kind=kind,
            work_order=self.order,
            source_batch=self.batches[source],
            target_batch=self.batches[target],
            qty=qty,
            transaction=self.posting,
            line_split_request_id=self.info.line_split_request_id if kind == "SPLIT" else None,
            reason=self.info.link_reason,
        )

    def _save_quality(self) -> None:
        for s in self.book.submissions[len(self.submissions) :]:
            row = self.rows[s.batch][s.op]
            new = QcSubmission.objects.create(
                work_batch=self.batches[s.batch],
                batch_operation=row,
                is_final_gate=s.is_final_gate,
                submission_no=s.no,
                submitted_qty=s.qty,
                uom_id=row.uom_id,
                origin=s.origin,
                parent_submission_id=None if s.parent is None else self.submissions[s.parent],
                source_kind=str(s.source_kind),
                source_id=_id(s.source_id),
                transaction=self.posting,
            )
            self.submissions.append(new.pk)
        of = {r: d.id for d in self.book.dispositions.values() for r in d.rework}
        for w in self.book.reworks[len(self.reworks) :]:
            order = ReworkOrder.objects.create(
                batch_operation=self.rows[w.batch][w.op],
                origin=w.origin,
                qty=w.qty,
                qc_submission_id=None if w.submission is None else self.submissions[w.submission],
                disposition_id=_id(of.get(w.id)),
                created_by_id=self.posting.recorded_by_id,
            )
            self.reworks.append(order.pk)
        for d, (reversal, reason) in self.book.disposition_reversals.items():
            if d not in self._undone:
                QcDispositionReversal.objects.create(
                    reversal_id=_id(reversal),
                    disposition_id=_id(d),
                    qc_submission_id=self.submissions[self.book.dispositions[d].submission],
                    reason=reason,
                    transaction=self.posting,
                )

    def _save_entries(self) -> None:
        line = {
            e: (d, n)
            for d in self.book.dispositions.values()
            if d.id not in self._disposed
            for n, e in enumerate(d.entries)
        }
        for e in self.book.entries[len(self.entries) :]:
            row = self.rows[e.batch][e.op]
            rework = e.kind in (Kind.REWORK_RETURN, Kind.REWORK_SCRAP)
            old = None
            if e.reverses is not None:
                old = QuantityLedgerEntry.objects.get(pk=self.entries[e.reverses])
            decided = line.get(e.id)
            own = self.info.activity is not None and self.info.activity.batch_operation_id == row.pk
            new = QuantityLedgerEntry.objects.create(
                transaction=self.posting,
                work_batch=self.batches[e.batch],
                batch_operation=row,
                kind=str(e.kind),
                pass_kind=old.pass_kind if old is not None else "REWORK" if rework else "FIRST",
                qty=e.qty,
                uom_id=row.uom_id,
                from_bucket=None if e.frm is None else str(e.frm),
                to_bucket=None if e.to is None else str(e.to),
                activity=self.info.activity if own else None if old is None else old.activity,
                bundle_id=self.info.bundle_id,
                rework_order_id=None if e.rework is None else self.reworks[e.rework],
                qc_submission_id=None if e.submission is None else self.submissions[e.submission],
                reason_code_id=self.info.reason_code_id
                if e.kind in (Kind.SCRAP, Kind.REWORK_OPEN, Kind.REWORK_SCRAP)
                else None,
                defect_code=self.info.defect_code
                if decided is None
                else decided[0].lines[decided[1]].defect_code,
                note=self.info.note,
                reverses_entry=old,
                occurred_at=self.info.occurred_at or self.now,
                outside_shift=self.info.outside_shift,
                recorded_by_id=self.posting.recorded_by_id,
            )
            self.entries.append(new.pk)
            if e.reverses is None:
                self._save_withdrawal(new, e)
            if decided is not None:
                d, n = decided
                QcDispositionEntry.objects.create(
                    qc_submission_id=self.submissions[d.submission],
                    disposition_id=_id(d.id),
                    line_no=n + 1,
                    outcome=str(d.lines[n].outcome),
                    source=str(d.lines[n].source),
                    qty=e.qty,
                    defect_code=d.lines[n].defect_code,
                    ledger_entry=new,
                )

    def _save_withdrawal(self, new: QuantityLedgerEntry, e: Entry) -> None:
        rows = self.rows[e.batch]
        for p, s in e.withdrawn:
            edge = BatchRouteEdge.objects.get(predecessor=rows[p], successor=rows[s])
            assert edge.section_branch is not None
            LedgerWithdrawal.objects.create(
                ledger_entry=new, route_edge=edge, section_branch=edge.section_branch
            )

    def _save_receipts(self) -> None:
        for r in self.book.receipts.values():
            if r.id not in self._receipts:
                FgReceiptMirror.objects.create(
                    receipt_id=_id(r.id),
                    work_batch=self.batches[r.batch],
                    qc_submission_id=self.submissions[r.submission],
                    qc_release_id=_id(r.release),
                    disposition_id=_id(r.disposition),
                    qty=r.qty,
                    transaction=self.posting,
                )
            elif r.reversal is not None and not self._receipts[r.id]:
                FgReceiptMirror.objects.filter(receipt_id=_id(r.id)).update(
                    reversal_id=r.reversal[0],
                    reversal_reason=r.reversal[1],
                    reversal_transaction=self.posting,
                    reversed_at=Now(),
                )

    def _save_requests(self) -> None:
        for q in self.book.replacements[len(self.requests) :]:
            given = {} if self.info.request_id is None else {"id": self.info.request_id}
            row = ReplacementRequest.objects.create(
                **given,
                batch_operation=self.rows[q.batch][q.op],
                qty=sum(n for _, n in q.takes),
                needs_material=self.info.needs_material,
                reason=self.info.request_reason,
                requested_by_id=_id(q.requested_by),
            )
            for e, n in q.takes:
                ReplacementScrap.objects.create(
                    replacement_request=row, ledger_entry_id=self.entries[e], qty=n
                )
            self.requests.append(row.pk)
            self._request_states.append(RequestState.REQUESTED)
        for q in self.book.replacements:
            old = self._request_states[q.id]
            if q.state == old:
                continue
            mine = ReplacementRequest.objects.filter(pk=self.requests[q.id])
            if old == RequestState.REQUESTED:
                approved = q.state != RequestState.REJECTED
                if approved:
                    self._save_allowance(q)
                mine.update(
                    status="APPROVED" if approved else "REJECTED",
                    decided_by_id=_id(q.decided_by),
                    decided_at=Now(),
                    decision_reason=self.info.decision_reason,
                    updated_at=Now(),
                )
            if q.state == RequestState.CANCELLED:
                mine.update(
                    status="CANCELLED", cancelled_by_id=self.by_id, cancelled_at=Now(), updated_at=Now()
                )

    def _save_allowance(self, q: Replacement) -> None:
        """What the approval adds to each operation, kept with the request (it is frozen by the decision)."""
        b = self.book.current(q.batch)
        for op, n in self.book.adds(q.id).items():
            ReplacementAllowance.objects.create(
                replacement_request_id=self.requests[q.id],
                batch_operation=self.rows[b.id][op],
                qty=n,
            )

    # ------------------------------------------------------------------------------------------ states
    def _material_ready(self) -> set[int]:
        """Batches with accepted material. It is asked only while nothing was made, for all of them at once;
        once accepted it stays accepted."""
        early = {
            i: self.batches[i]
            for i, b in enumerate(self.book.batches)
            if b.kind == BatchKind.STANDARD and b.merged_into is None and not any(b.stock.values())
        }
        ready = {i for i, row in early.items() if row.status == "MATERIAL_READY"}
        ask = {i: row.pk for i, row in early.items() if i not in ready}
        states = ports.material_states(list(ask.values())) if ask else {}
        return ready | {i for i, pk in ask.items() if states[pk].accepted is True}

    def save_states(self) -> None:
        """Batch, operation and order states follow from the quantities; also called by commands that post
        nothing. A CLOSED order that opens again does so before its batches change."""
        stored = OrderState(self.order.status)
        new = status.order_state(self.book, stored)
        reopened = stored == OrderState.CLOSED and new != stored
        if reopened:
            self._order_state(new)
        self._save_operation_states()
        ready = self._material_ready()
        for i, b in enumerate(self.book.batches):
            row = self.batches[i]
            follows = status.batch_state(self.book, b.id, material_accepted=i in ready)
            state = "CANCELLED" if row.status == "CANCELLED" else str(follows)
            merged = None if b.merged_into is None else self.batches[b.merged_into].pk
            if (row.status, row.planned_qty, row.merged_into_id) != (state, b.planned, merged):
                WorkBatch.objects.filter(pk=row.pk).update(
                    status=state, planned_qty=b.planned, merged_into_id=merged, updated_at=Now()
                )
                row.refresh_from_db()
        if not reopened and new != stored:
            self._order_state(new)

    def _order_state(self, new: OrderState) -> None:
        WorkOrder.objects.filter(pk=self.order.pk).update(status=str(new), updated_at=Now())
        self.order.refresh_from_db()

    def _save_operation_states(self) -> None:
        """OPEN until work starts; DONE when everything that can still come has left the operation."""
        started: set[uuid.UUID] | None = None
        for b in self.book.batches:
            if b.merged_into is not None:
                continue
            can = b.potential()
            for o in b.route.order:
                row = self.rows[b.id][o]
                if b.intake(o) == 0:
                    if started is None:
                        started = self._worked_on()
                    new = "IN_PROGRESS" if row.pk in started else "OPEN"
                else:
                    new = "DONE" if b.out(o) == can[o] else "IN_PROGRESS"
                self._operation_state(row, new)

    def _worked_on(self) -> set[uuid.UUID]:
        acts = ProductionActivity.objects.filter(batch_operation__work_batch__work_order=self.order)
        return set(acts.values_list("batch_operation_id", flat=True))

    def _operation_state(self, row: BatchOperation, new: str) -> None:
        """Step by step along the edges of the machine (OPEN -> IN_PROGRESS -> DONE and back)."""
        ladder = ("OPEN", "IN_PROGRESS", "DONE")
        at, to = ladder.index(row.state), ladder.index(new)
        while at != to:
            at += 1 if to > at else -1
            BatchOperation.objects.filter(pk=row.pk).update(state=ladder[at], updated_at=Now())
        if row.state != new:
            row.refresh_from_db()
