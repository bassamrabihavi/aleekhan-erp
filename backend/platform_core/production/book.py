"""The quantity book of one work order: append-only entries between the buckets of each batch operation.

:class:`OrderBook` is what the services of 07.3 part B load under the batch locks (``locks.lock_order``),
call and then store the new entries of. Every action either succeeds as a whole or changes nothing. After
each action the :data:`RULES` are checked for every batch it touched; the DB triggers of 07.2 repeat them
underneath.

* intake(o) = all buckets of o; out(o) = GOOD, at a gate QC_RELEASED.
* **Edge rule**: ``intake(s) x m(p) <= (out(p) - withdrawn(p -> s)) x m(s)`` for every edge.
* **Ceiling**: ``intake(o) <= planned x m(o) + allowance(o)`` (``route.Route.allowance``).
* ``withdrawn(p -> s)``: units that stood between p and s when a *parallel* operation on the same physical
  unit scrapped them (REV-0915). They keep counting as made by p, but s can never take them. No ledger entry
  of their own: the scrap entry carries the edges (``Entry.withdrawn``).
* finished = min(released at the final gate, out of the last operation).

Every quantity is an ``int`` >= 1. Every posting has a permanent key: the same key with the same content
returns the first result, with other content it is refused.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Hashable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from copy import copy
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Any, Final

from .policy import Policy
from .refusals import R7, refuse
from .route import (
    Decision,
    Edge,
    OpId,
    Route,
    RouteFacts,
    build_route,
    ceil_div,
    require_separate_pieces,
    single_gate_route,
)
from .separate import Pair, in_id_order


class Bucket(StrEnum):
    GOOD = "GOOD"
    REWORK = "REWORK"
    SCRAP = "SCRAP"
    QC_UNDECIDED = "QC_UNDECIDED"
    QC_HELD = "QC_HELD"
    QC_RELEASED = "QC_RELEASED"


class Kind(StrEnum):
    OUTPUT = "OUTPUT"
    SCRAP = "SCRAP"
    REWORK_OPEN = "REWORK_OPEN"
    REWORK_RETURN = "REWORK_RETURN"
    REWORK_SCRAP = "REWORK_SCRAP"
    SPLIT_OUT = "SPLIT_OUT"
    SPLIT_IN = "SPLIT_IN"
    MERGE_OUT = "MERGE_OUT"
    MERGE_IN = "MERGE_IN"
    RETURN_IN = "RETURN_IN"
    QC_SUBMIT = "QC_SUBMIT"
    QC_RELEASE = "QC_RELEASE"
    QC_REWORK = "QC_REWORK"
    QC_SCRAP = "QC_SCRAP"
    QC_HOLD = "QC_HOLD"
    REVERSAL = "REVERSAL"


type Move = tuple[Bucket | None, Bucket | None]
_B = Bucket
_FREE: Final = (_B.GOOD, _B.QC_RELEASED)
_MERGED: Final = (_B.GOOD, _B.QC_RELEASED, _B.SCRAP)
# the (from, to) pairs of each kind = the CHECK of production_quantity_ledger (07.2); a REVERSAL is the mirror
# image of a reversible entry
MOVES: Final[Mapping[Kind, frozenset[Move]]] = MappingProxyType(
    {
        Kind.OUTPUT: frozenset({(None, _B.GOOD)}),
        Kind.SCRAP: frozenset({(None, _B.SCRAP), (_B.GOOD, _B.SCRAP)}),
        Kind.REWORK_OPEN: frozenset({(None, _B.REWORK)}),
        Kind.REWORK_RETURN: frozenset({(_B.REWORK, _B.GOOD), (_B.REWORK, _B.QC_UNDECIDED)}),
        Kind.REWORK_SCRAP: frozenset({(_B.REWORK, _B.SCRAP)}),
        Kind.SPLIT_OUT: frozenset((b, None) for b in _FREE),
        Kind.SPLIT_IN: frozenset((None, b) for b in _FREE),
        Kind.MERGE_OUT: frozenset((b, None) for b in _MERGED),
        Kind.MERGE_IN: frozenset((None, b) for b in _MERGED),
        Kind.RETURN_IN: frozenset({(None, _B.REWORK), (None, _B.SCRAP)}),
        Kind.QC_SUBMIT: frozenset({(None, _B.QC_UNDECIDED)}),
        Kind.QC_RELEASE: frozenset((b, _B.QC_RELEASED) for b in (_B.QC_UNDECIDED, _B.QC_HELD)),
        Kind.QC_REWORK: frozenset((b, _B.REWORK) for b in (_B.QC_UNDECIDED, _B.QC_HELD)),
        Kind.QC_SCRAP: frozenset((b, _B.SCRAP) for b in (_B.QC_UNDECIDED, _B.QC_HELD)),
        Kind.QC_HOLD: frozenset({(_B.QC_UNDECIDED, _B.QC_HELD)}),
    }
)
# what reverseProductionEntry accepts (discovery 7.3.2); REWORK_RETURN only at a station
REVERSIBLE: Final = frozenset(
    {Kind.OUTPUT, Kind.SCRAP, Kind.REWORK_OPEN, Kind.REWORK_RETURN, Kind.REWORK_SCRAP}
)
SCRAP_KINDS: Final = frozenset({Kind.SCRAP, Kind.REWORK_SCRAP, Kind.QC_SCRAP})  # may be replaced
_QC: Final = frozenset({Kind.QC_SUBMIT, Kind.QC_RELEASE, Kind.QC_REWORK, Kind.QC_SCRAP, Kind.QC_HOLD})


class BatchKind(StrEnum):
    STANDARD = "STANDARD"
    RETURNED_GOODS = "RETURNED_GOODS"


class SourceKind(StrEnum):
    ORDER = "ORDER"
    CUSTOMER_RETURN = "CUSTOMER_RETURN"
    STORE_BLOCKED = "STORE_BLOCKED"
    RECEIPT_REVERSED = "RECEIPT_REVERSED"  # its units were never net received: they are settled


class Outcome(StrEnum):
    RELEASED = "RELEASED"
    REWORK = "REWORK"
    SCRAP = "SCRAP"
    HOLD = "HOLD"


class Source(StrEnum):
    UNDECIDED = "UNDECIDED"
    HELD = "HELD"


_OUTCOME: Final[Mapping[Outcome, tuple[Kind, Bucket]]] = MappingProxyType(
    {
        Outcome.RELEASED: (Kind.QC_RELEASE, _B.QC_RELEASED),
        Outcome.REWORK: (Kind.QC_REWORK, _B.REWORK),
        Outcome.SCRAP: (Kind.QC_SCRAP, _B.SCRAP),
        Outcome.HOLD: (Kind.QC_HOLD, _B.QC_HELD),
    }
)
_SOURCE: Final = MappingProxyType({Source.UNDECIDED: _B.QC_UNDECIDED, Source.HELD: _B.QC_HELD})


@dataclass(frozen=True)
class Entry:
    id: int
    batch: int
    op: OpId
    kind: Kind
    qty: int
    frm: Bucket | None
    to: Bucket | None
    rework: int | None = None
    submission: int | None = None
    disposition: Hashable | None = None
    reverses: int | None = None
    withdrawn: tuple[Edge, ...] = ()  # one edge per parallel branch: where the scrapped units stood


@dataclass(frozen=True)
class Submission:
    id: int
    batch: int
    op: OpId
    no: int
    qty: int
    origin: str  # FIRST | REWORK
    parent: int | None
    source_kind: SourceKind
    source_id: Hashable | None
    is_final_gate: bool


@dataclass(frozen=True)
class Line:
    outcome: Outcome
    source: Source
    qty: int
    defect_code: str | None = None


@dataclass(frozen=True)
class Disposition:
    id: Hashable
    submission: int
    lines: tuple[Line, ...]
    entries: tuple[int, ...]
    rework: tuple[int, ...]

    @property
    def released(self) -> int:
        return sum(ln.qty for ln in self.lines if ln.outcome == Outcome.RELEASED)


class ReworkState(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class Rework:
    id: int
    batch: int
    op: OpId
    origin: str  # STATION | QUALITY | RETURNED_GOODS
    qty: int
    submission: int | None = None
    returned: int = 0
    scrapped: int = 0
    worked: bool = False  # an activity was started on it
    cancelled: bool = False

    @property
    def open_qty(self) -> int:
        return self.qty - self.returned - self.scrapped

    @property
    def state(self) -> ReworkState:
        if self.cancelled:
            return ReworkState.CANCELLED
        if self.open_qty == 0:
            return ReworkState.DONE
        return ReworkState.IN_PROGRESS if self.touched else ReworkState.OPEN

    @property
    def touched(self) -> bool:
        return self.worked or self.returned + self.scrapped > 0


class RequestState(StrEnum):
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class Replacement:
    id: int
    batch: int
    op: OpId
    takes: tuple[tuple[int, int], ...]  # (scrap entry, units), oldest entry first
    requested_by: Hashable
    state: RequestState = RequestState.REQUESTED
    decided_by: Hashable | None = None

    @property
    def live(self) -> bool:
        return self.state in (RequestState.REQUESTED, RequestState.APPROVED)


@dataclass(frozen=True)
class Receipt:
    id: Hashable
    batch: int
    submission: int
    disposition: Hashable
    release: Hashable
    qty: int
    reversal: tuple[Hashable, str] | None = None  # (reversal id, reason)


@dataclass
class Batch:
    id: int
    kind: BatchKind
    planned: int
    route: Route
    facts: RouteFacts | None = None  # None: the single gate of a RETURNED_GOODS batch
    decisions: Mapping[OpId, Decision] = field(default_factory=dict)
    source_kind: SourceKind = SourceKind.ORDER
    source_id: Hashable | None = None
    source_batch: int | None = None
    returned_qty: int | None = None
    source_receipt: Hashable | None = None  # the reversed receipt, for RECEIPT_REVERSED only
    merged_into: int | None = None
    stock: Counter[tuple[OpId, Bucket]] = field(default_factory=Counter)
    withdrawn: Counter[Edge] = field(default_factory=Counter)
    replaced: Counter[OpId] = field(default_factory=Counter)  # K: replaced units of the operation's own scrap
    replaced_withdrawn: Counter[Edge] = field(default_factory=Counter)  # Kw

    def snapshot(self) -> Batch:
        c = copy(self)
        c.stock, c.withdrawn = Counter(self.stock), Counter(self.withdrawn)
        c.replaced, c.replaced_withdrawn = Counter(self.replaced), Counter(self.replaced_withdrawn)
        return c

    # ---- figures
    def qty(self, op: OpId, bucket: Bucket) -> int:
        return self.stock[(op, bucket)]

    def intake(self, op: OpId) -> int:
        stock = self.stock
        return sum([stock[(op, b)] for b in Bucket])

    def out(self, op: OpId) -> int:
        return self.qty(op, Bucket.QC_RELEASED if op in self.route.gates else Bucket.GOOD)

    def allowance(self) -> dict[OpId, int]:
        return self.route.allowance(self.replaced, self.replaced_withdrawn)

    def ceilings(self) -> dict[OpId, int]:
        extra = self.allowance()
        return {o: self.planned * self.route.m[o] + extra[o] for o in self.route.order}

    def input_limit(self, op: OpId) -> int:
        """The largest intake ``op`` may have now (``input_limit_qty``)."""
        r = self.route
        given = ((self.out(p) - self.withdrawn[(p, op)]) * r.m[op] // r.m[p] for p in r.pred[op])
        return min((self.ceilings()[op], *given))

    def waiting(self, edge: Edge) -> int:
        """Units that left ``edge[0]`` and that ``edge[1]`` did not take yet."""
        p, s = edge
        used = ceil_div(self.intake(s) * self.route.m[p], self.route.m[s])
        return self.out(p) - self.withdrawn[edge] - used

    def complete_sets(self, edges: Collection[Edge]) -> int:
        """Output units for which everything that passes ``edges`` was made, used ones included: the scarcest
        part limits. For a handover ``edges`` are the steps that lead from other lines to the new one."""
        r = self.route
        return min((self.out(p) - self.withdrawn[(p, s)]) // r.m[p] for p, s in edges)

    @property
    def finished(self) -> int:
        return min(self.out(self.route.final), self.out(self.route.last))

    def potential(self) -> dict[OpId, int]:
        """What each operation can still give at most, without a new approval: units on hold, undecided or in
        rework count as possible."""
        r, caps, out = self.route, self.ceilings(), dict[OpId, int]()
        for o in r.order:
            given = ((out[p] - self.withdrawn[(p, o)]) * r.m[o] // r.m[p] for p in r.pred[o])
            out[o] = min((caps[o], *given)) - self.qty(o, Bucket.SCRAP)
        return out

    @property
    def attainable(self) -> int:
        return self.potential()[self.route.last]


class Rule(StrEnum):
    NEGATIVE = "NEGATIVE"  # P07-INV-01
    EDGE = "EDGE"  # P07-INV-02
    CEILING = "CEILING"  # P07-INV-02
    REPLACED = "REPLACED"  # P07-INV-15
    RECEIVED = "RECEIVED"  # P07-INV-16
    SENT_BACK = "SENT_BACK"  # P07-INV-17


def _negative(_: OrderBook, b: Batch) -> bool:
    return any(q < 0 for q in b.stock.values()) or any(q < 0 for q in b.withdrawn.values())


def _edge(_: OrderBook, b: Batch) -> bool:
    m = b.route.m
    return any(b.intake(s) * m[p] > (b.out(p) - b.withdrawn[(p, s)]) * m[s] for p, s in b.route.edges())


def _ceiling(_: OrderBook, b: Batch) -> bool:
    return any(b.intake(o) > cap for o, cap in b.ceilings().items())


def _replaced(_: OrderBook, b: Batch) -> bool:
    return any(k > b.qty(o, Bucket.SCRAP) for o, k in b.replaced.items()) or any(
        k > b.withdrawn[e] for e, k in b.replaced_withdrawn.items()
    )


def _received(book: OrderBook, b: Batch) -> bool:
    return book.dealt_with(b.id) > b.finished


def _sent_back(book: OrderBook, b: Batch) -> bool:
    return book.sent_back(b.id) > book.net_received(b.id)


# checked in this order; tests switch single rules off to prove that the invariants notice it
RULES: dict[Rule, Callable[[OrderBook, Batch], bool]] = {
    Rule.NEGATIVE: _negative,
    Rule.EDGE: _edge,
    Rule.CEILING: _ceiling,
    Rule.REPLACED: _replaced,
    Rule.RECEIVED: _received,
    Rule.SENT_BACK: _sent_back,
}
_REASON: Final[Mapping[Rule, R7]] = MappingProxyType(
    {
        Rule.NEGATIVE: R7.OUTPUT_EXCEEDS_INPUT,
        Rule.EDGE: R7.OUTPUT_EXCEEDS_INPUT,
        Rule.CEILING: R7.OUTPUT_EXCEEDS_INPUT,
        Rule.REPLACED: R7.SCRAP_USED_BY_REPLACEMENT,
        Rule.RECEIVED: R7.GOODS_ALREADY_RECEIVED,
        Rule.SENT_BACK: R7.RECEIPT_GOODS_SENT_BACK,
    }
)
_REVERSAL: Final = {
    Rule.NEGATIVE: R7.REVERSAL_BREAKS_NEXT_OPERATION,
    Rule.EDGE: R7.REVERSAL_BREAKS_NEXT_OPERATION,
}


def pieces(value: object, *, field: str = "qty", minimum: int = 1) -> int:
    """A whole number of pieces: an ``int``, never a bool, float or text."""
    if value is None:
        refuse(R7.REQUIRED, field=field)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        refuse(R7.QUANTITY_NOT_INTEGER, field=field, detail="whole pieces only")
    return value


class OrderBook:
    """All batches of one work order. Ids are numbers of the book; the services map them to their keys."""

    def __init__(self, quantity: int, policy: Policy, confirmed_pairs: Iterable[Pair] = ()) -> None:
        """``confirmed_pairs``: separate pieces (``separate``), stored with the work order at its release;
        none is assumed."""
        self.quantity = pieces(quantity)
        self.policy = policy
        self.confirmed_pairs = frozenset(in_id_order(*p) for p in confirmed_pairs)
        self.closed = False  # work order CLOSED: its shortage was accepted
        self.batches: list[Batch] = []
        self.entries: list[Entry] = []
        self.submissions: list[Submission] = []
        self.dispositions: dict[Hashable, Disposition] = {}
        self.disposition_reversals: dict[Hashable, tuple[Hashable, str]] = {}
        self.reworks: list[Rework] = []
        self.replacements: list[Replacement] = []
        self.receipts: dict[Hashable, Receipt] = {}
        self.reversed: set[int] = set()
        self.keys: dict[Hashable, tuple[Any, Any]] = {}

    # ------------------------------------------------------------------------------- atomic, idempotent
    @contextmanager
    def _atomic(self) -> Iterator[None]:
        before = {
            k: copy(v) for k, v in vars(self).items() if isinstance(v, (list, dict, set)) and k != "batches"
        }
        batches = [b.snapshot() for b in self.batches]
        try:
            yield
        except BaseException:
            vars(self).update(before)
            self.batches = batches
            raise

    def _once[T](self, key: Hashable, content: tuple[Any, ...], action: Callable[[], T]) -> T:
        """One effect per permanent key (P07-INV-05); a repeated key returns the first result."""
        if key is None or key == "":
            refuse(R7.REQUIRED, field="idempotency_key")
        if key in self.keys:
            first, result = self.keys[key]
            if first != content:
                refuse(R7.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
            kept: T = result
            return kept
        with self._atomic():
            result = action()
            self.keys[key] = (content, result)
        return result

    def _check(self, *batches: Batch, reasons: Mapping[Rule, R7] = _REASON) -> None:
        for b in batches:
            for rule, broken in RULES.items():
                if broken(self, b):
                    refuse(reasons.get(rule, _REASON[rule]), field="qty")

    # ------------------------------------------------------------------------------- look-ups
    def batch(self, batch: int) -> Batch:
        if isinstance(batch, bool) or not 0 <= batch < len(self.batches):
            refuse(R7.INVALID, field="work_batch_id")
        return self.batches[batch]

    def current(self, batch: int) -> Batch:
        """The batch that holds the units of ``batch`` now (follows merges)."""
        b = self.batch(batch)
        while b.merged_into is not None:
            b = self.batches[b.merged_into]
        return b

    def _live(self, batch: int, *, closed_ok: bool = False) -> Batch:
        """A batch that takes postings: not merged, and not a STANDARD batch of a CLOSED order (REV-0918)."""
        b = self.batch(batch)
        if b.merged_into is not None:
            refuse(R7.STATE_NOT_ALLOWED, field="work_batch_id", detail="the batch was merged")
        if self.closed and b.kind == BatchKind.STANDARD and not closed_ok:
            refuse(R7.WORK_ORDER_CLOSED, field="work_batch_id")
        return b

    def _station(self, b: Batch, op: OpId) -> None:
        if op not in b.route.m or op in b.route.gates:
            refuse(R7.INVALID, field="batch_operation_id", detail="not a counted station of this batch")

    def net_received(self, batch: int, submission: int | None = None, disposition: Hashable = None) -> int:
        return sum(
            r.qty
            for r in self.receipts.values()
            if r.batch == batch
            and r.reversal is None
            and submission in (None, r.submission)
            and disposition in (None, r.disposition)
        )

    def sent_back(self, batch: int) -> int:
        """Net received units of ``batch`` that came back as returned goods, rework and scrap together."""
        return sum(
            b.planned
            for b in self.batches
            if b.source_batch == batch and b.source_kind != SourceKind.RECEIPT_REVERSED
        )

    def settled(
        self,
        batch: int,
        submission: int | None = None,
        disposition: Hashable = None,
        receipt: Hashable = None,
    ) -> int:
        """Units of ``batch`` whose receipt was reversed and that Quality then sent to rework or scrap. They
        are not received and not receivable under the old release any more."""
        total = 0
        for b in self.batches:
            if b.source_kind == SourceKind.RECEIPT_REVERSED and b.source_batch == batch:
                r = self.receipts[b.source_receipt]
                if (
                    submission in (None, r.submission)
                    and disposition in (None, r.disposition)
                    and receipt in (None, r.id)
                ):
                    total += b.planned
        return total

    def dealt_with(self, batch: int, submission: int | None = None, disposition: Hashable = None) -> int:
        """Finished units that are gone for the old release: net received or settled (P07-INV-16)."""
        return self.net_received(batch, submission, disposition) + self.settled(
            batch, submission, disposition
        )

    def receivable(self, batch: int) -> int:
        """What finished goods may still receive (``receivable_quantity``)."""
        return self.batch(batch).finished - self.dealt_with(batch)

    def parts_of(self, submission: int) -> dict[Bucket, int]:
        """Where the units of a submission were decided to go, over dispositions not reversed (P07-INV-09)."""
        out = dict.fromkeys(Bucket, 0)
        out[_B.QC_UNDECIDED] = self.submissions[submission].qty
        for d in self.dispositions.values():
            if d.submission == submission and d.id not in self.disposition_reversals:
                for ln in d.lines:
                    out[_SOURCE[ln.source]] -= ln.qty
                    out[_OUTCOME[ln.outcome][1]] += ln.qty
        return out

    def creditable_first_pass(self, op: OpId) -> int:
        """Good units of ``op`` that arrived good at the first pass, less those the operation later found
        faulty, at most what the order plans. A unit that went through rework never counts, although its first
        arrival in GOOD may come after the rework: 8 good at once and 2 after rework are 8. Units moved by
        split or merge, sent back, or made again beyond the plan add nothing. When in doubt it is lower, never
        higher. DEC-113 (a), APPROVED: only first-pass good work earns.
        A quantity only; there is no credit figure here, the SWU number is not given."""
        total = planned = 0
        for b in self.batches:
            if b.kind == BatchKind.STANDARD and op in b.route.m:
                planned += b.planned * b.route.m[op]
        for e in self.entries:
            if e.id in self.reversed or e.op != op or self.batches[e.batch].kind != BatchKind.STANDARD:
                continue
            first = e.submission is not None and self.submissions[e.submission].origin == "FIRST"
            if e.kind == Kind.OUTPUT or (e.kind == Kind.QC_RELEASE and first):
                total += e.qty
            elif e.kind == Kind.SCRAP and e.frm == _B.GOOD:
                total -= e.qty
        return max(0, min(total, planned))

    # ------------------------------------------------------------------------------- batches and the route
    def create_batch(
        self, planned: int, facts: RouteFacts, decisions: Mapping[OpId, Decision] | None = None
    ) -> int:
        """A STANDARD batch. Split and merge conserve the sum; a SCRAPPED batch keeps its share (INV-04)."""
        n = pieces(planned)
        if self.closed:
            refuse(R7.WORK_ORDER_CLOSED)
        if self.batched + n > self.quantity:
            refuse(R7.BATCH_QTY_EXCEEDS_ORDER, field="planned_qty")
        route = build_route(facts, decisions)
        require_separate_pieces(facts, route, self.confirmed_pairs)
        return self._add(BatchKind.STANDARD, n, route, facts, dict(decisions or {}))

    @property
    def batched(self) -> int:
        return sum(b.planned for b in self.batches if b.kind == BatchKind.STANDARD)

    def _add(self, kind: BatchKind, planned: int, route: Route, *more: Any, **named: Any) -> int:
        self.batches.append(Batch(len(self.batches), kind, planned, route, *more, **named))
        return len(self.batches) - 1

    def decide_route(self, batch: int, op: OpId, decision: Decision) -> None:
        """EXECUTE or SKIP an optional operation or a member of an alternative group, before the first unit of
        the operation and of its section (REV-0933): a branch that joins later would not know the units its
        section lost before."""
        b = self._live(batch)
        if b.facts is None:
            refuse(R7.RETURN_BATCH_NOT_ALLOWED)
        decisions = {**b.decisions, op: decision}
        group = next((o.group for o in b.facts.ops if o.id == op), "")
        if group and decision == Decision.EXECUTE:  # the choice moves to this member
            others = [o.id for o in b.facts.ops if o.group == group and o.id != op]
            decisions = {o: d for o, d in decisions.items() if o not in others}
        route = build_route(b.facts, decisions)
        require_separate_pieces(b.facts, route, self.confirmed_pairs)
        changed = set(route.m) ^ set(b.route.m)
        changed |= {o for o in set(route.m) & set(b.route.m) if route.m[o] != b.route.m[o]}
        for section in set(route.sections) ^ set(b.route.sections):
            changed.update(o for branch in section.branches for o in branch)
        edges = {e for e, n in b.withdrawn.items() if n}
        kept = {e for s in route.sections for i in range(len(s.branches)) for e in s.edges(i)}
        if any(b.intake(o) for o in changed) or not edges <= kept:
            refuse(R7.STATE_NOT_ALLOWED, field="decision", detail="the operation or its section was used")
        with self._atomic():
            b = self.batches[batch]
            b.route, b.decisions = route, decisions
            self._check(b)

    # ------------------------------------------------------------------------------- posting
    def _post(  # one ledger entry; the balance changes only here
        self, b: Batch, op: OpId, kind: Kind, qty: int, frm: Bucket | None, to: Bucket | None, **refs: Any
    ) -> Entry:
        e = Entry(len(self.entries), b.id, op, kind, qty, frm, to, **refs)
        if frm is not None:
            b.stock[(op, frm)] -= qty
        if to is not None:
            b.stock[(op, to)] += qty
        for edge in e.withdrawn:
            b.withdrawn[edge] += qty if e.reverses is None else -qty
        self.entries.append(e)
        return e

    def _where(self, b: Batch, op: OpId, qty: int, passed: Collection[OpId] | None) -> tuple[Edge, ...]:
        """The edge of every parallel branch on which the scrapped units stood. ``passed`` = operations of the
        other branches the units had already passed; ``None`` = not stated, accepted only when all waiting
        units of a branch stand at one place. All units of one entry stood at the same place."""
        out: list[Edge] = []
        known: set[OpId] = set()
        for edges in b.route.other_branches(op):
            chain = [e[1] for e in edges[:-1]]
            known |= set(chain)
            if passed is None:
                filled = [e for e in edges if b.waiting(e) > 0]
                if len(filled) != 1 or b.waiting(filled[0]) < qty:
                    refuse(R7.UNIT_POSITION_UNCLEAR, field="passed_operation_ids")
                out.append(filled[0])
                continue
            done = [o in passed for o in chain]
            if any(later and not earlier for earlier, later in pairwise(done)):
                refuse(R7.UNIT_POSITION_UNCLEAR, field="passed_operation_ids", detail="a step is missing")
            edge = edges[sum(done)]
            if b.waiting(edge) < qty:
                refuse(R7.UNIT_POSITION_UNCLEAR, field="passed_operation_ids", detail="no such units there")
            out.append(edge)
        if passed is not None and set(passed) - known:
            refuse(R7.UNIT_POSITION_UNCLEAR, field="passed_operation_ids", detail="not a parallel operation")
        return tuple(out)

    def output(self, batch: int, op: OpId, qty: int, *, key: Hashable) -> int:
        def act() -> int:
            b = self._live(batch)
            self._station(b, op)
            e = self._post(b, op, Kind.OUTPUT, pieces(qty), None, _B.GOOD)
            self._check(b)
            return e.id

        return self._once(key, ("output", batch, op, qty), act)

    def scrap(
        self,
        batch: int,
        op: OpId,
        qty: int,
        *,
        key: Hashable,
        from_good: bool = False,
        passed: Collection[OpId] | None = None,
    ) -> int:
        """Units spoiled at ``op``; ``from_good``: counted as good before, not yet used by the next step."""

        def act() -> int:
            self.policy.require("DEC-115")
            b = self._live(batch)
            self._station(b, op)
            where = self._where(b, op, pieces(qty), passed)
            frm = _B.GOOD if from_good else None
            e = self._post(b, op, Kind.SCRAP, qty, frm, _B.SCRAP, withdrawn=where)
            self._check(b)
            return e.id

        return self._once(key, ("scrap", batch, op, qty, from_good, _frozen(passed)), act)

    # ------------------------------------------------------------------------------- rework
    def _open_rework(self, b: Batch, op: OpId, origin: str, qty: int, submission: int | None = None) -> int:
        self.reworks.append(Rework(len(self.reworks), b.id, op, origin, qty, submission))
        return len(self.reworks) - 1

    def station_rework(self, batch: int, op: OpId, qty: int, *, key: Hashable) -> int:
        """Units faulty at the station before they counted as good; returns the rework order."""

        def act() -> int:
            b = self._live(batch)
            self._station(b, op)
            rw = self._open_rework(b, op, "STATION", pieces(qty))
            self._post(b, op, Kind.REWORK_OPEN, qty, None, _B.REWORK, rework=rw)
            self._check(b)
            return rw

        return self._once(key, ("station_rework", batch, op, qty), act)

    def _rework(self, rework: int) -> Rework:
        if isinstance(rework, bool) or not 0 <= rework < len(self.reworks):
            refuse(R7.INVALID, field="rework_order_id")
        return self.reworks[rework]

    def start_rework(self, rework: int) -> None:
        rw = self._rework(rework)
        self._live(rw.batch)
        if rw.state not in (ReworkState.OPEN, ReworkState.IN_PROGRESS):
            refuse(R7.STATE_NOT_ALLOWED, field="rework_order_id")
        self.reworks[rework] = replace(rw, worked=True)

    def complete_rework(
        self,
        rework: int,
        *,
        returned: int = 0,
        scrapped: int = 0,
        key: Hashable,
        passed: Collection[OpId] | None = None,
    ) -> int | None:
        """Units come back (never new intake, WIP-03) or are scrapped. At a gate they go to Quality again: the
        new submission is returned."""

        def act() -> int | None:
            rw = self._rework(rework)
            back, lost = (pieces(q, minimum=0) for q in (returned, scrapped))
            b = self._live(rw.batch)
            if rw.cancelled or back + lost > rw.open_qty:
                refuse(R7.REWORK_EXCEEDS_OPEN, field="returned_qty")
            if back + lost == 0:
                refuse(R7.REQUIRED, field="returned_qty")
            if lost:
                self.policy.require("DEC-115")
                where = self._where(b, rw.op, lost, passed)
                self._post(
                    b, rw.op, Kind.REWORK_SCRAP, lost, _B.REWORK, _B.SCRAP, rework=rework, withdrawn=where
                )
            new = None
            if back:
                to = _B.GOOD
                if rw.op in b.route.gates:
                    to, new = _B.QC_UNDECIDED, self._submission(b, rw.op, back, "REWORK", rw.submission)
                self._post(b, rw.op, Kind.REWORK_RETURN, back, _B.REWORK, to, rework=rework, submission=new)
            self.reworks[rework] = replace(rw, returned=rw.returned + back, scrapped=rw.scrapped + lost)
            self._check(b)
            return new

        return self._once(key, ("complete_rework", rework, returned, scrapped, _frozen(passed)), act)

    # ------------------------------------------------------------------------------- quality
    def _submission(self, b: Batch, op: OpId, qty: int, origin: str, parent: int | None) -> int:
        no = 1 + sum(1 for s in self.submissions if s.batch == b.id and s.op == op)
        final = op == b.route.final
        self.submissions.append(
            Submission(
                len(self.submissions), b.id, op, no, qty, origin, parent, b.source_kind, b.source_id, final
            )
        )
        return len(self.submissions) - 1

    def submit(self, batch: int, gate: OpId, qty: int, *, key: Hashable) -> int:
        """The first submission of units at a quality gate."""

        def act() -> int:
            b = self._live(batch)
            if gate not in b.route.gates:
                refuse(R7.INVALID, field="batch_operation_id", detail="not a quality gate of this batch")
            if b.kind == BatchKind.RETURNED_GOODS:  # its units enter Quality only after their rework
                refuse(R7.SUBMISSION_EXCEEDS_READY, field="qty")
            sub = self._submission(b, gate, pieces(qty), "FIRST", None)
            self._post(b, gate, Kind.QC_SUBMIT, qty, None, _B.QC_UNDECIDED, submission=sub)
            ready = R7.SUBMISSION_EXCEEDS_READY
            self._check(b, reasons={Rule.EDGE: ready, Rule.CEILING: ready})
            return sub

        return self._once(key, ("submit", batch, gate, qty), act)

    def apply_disposition(self, submission: int, disposition: Hashable, lines: Sequence[Line]) -> Disposition:
        """``apply_quality_disposition``: idempotent for ever on the disposition id."""
        done = self.dispositions.get(disposition)
        if done is not None:
            if disposition in self.disposition_reversals:
                refuse(R7.DISPOSITION_REVERSED, field="disposition_id")
            if (done.submission, done.lines) != (submission, tuple(lines)):
                refuse(R7.DISPOSITION_CONTENT_DIFFERS, field="disposition_id")
            return done
        if isinstance(submission, bool) or not 0 <= submission < len(self.submissions):
            refuse(R7.INVALID, field="qc_submission_id")
        if not lines:
            refuse(R7.REQUIRED, field="lines")
        sub = self.submissions[submission]
        if self.batch(sub.batch).merged_into is not None:
            refuse(R7.DISPOSITION_EXCEEDS_UNDECIDED, field="lines")  # a merged batch has none left
        with self._atomic():
            b = self._live(sub.batch)
            entries: list[int] = []
            opened: list[int] = []
            left = self.parts_of(submission)
            for ln in lines:
                src, (kind, to) = _SOURCE[ln.source], _OUTCOME[ln.outcome]
                if src == to:
                    refuse(R7.INVALID, field="lines", detail="held units are not held again")
                left[src] -= pieces(ln.qty)
                if left[src] < 0:
                    refuse(R7.DISPOSITION_EXCEEDS_UNDECIDED, field="lines")
                rw = None
                if ln.outcome == Outcome.REWORK:
                    rw = self._open_rework(b, sub.op, "QUALITY", ln.qty, submission)
                    opened.append(rw)
                refs = {"submission": submission, "disposition": disposition, "rework": rw}
                entries.append(self._post(b, sub.op, kind, ln.qty, src, to, **refs).id)
            new = Disposition(disposition, submission, tuple(lines), tuple(entries), tuple(opened))
            self.dispositions[disposition] = new
            self._check(b)
        return new

    def reverse_disposition(self, disposition: Hashable, reversal: Hashable, reason: str) -> None:
        """``reverse_quality_disposition``: whole and once; the units go back where they came from."""
        d = self.dispositions.get(disposition)
        same_id = [x for x, (r, _) in self.disposition_reversals.items() if r == reversal]
        if same_id and (same_id != [disposition] or self.disposition_reversals[disposition][1] != reason):
            refuse(R7.DISPOSITION_CONTENT_DIFFERS, field="reversal_id")
        if same_id:
            return
        if d is None:
            refuse(R7.INVALID, field="disposition_id")
        if disposition in self.disposition_reversals:
            refuse(R7.DISPOSITION_REVERSED, field="disposition_id")
        sub = self.submissions[d.submission]
        if self.batch(sub.batch).merged_into is not None:
            refuse(R7.DISPOSITION_UNITS_MOVED)
        self._live(sub.batch)
        if self.dealt_with(sub.batch, disposition=disposition):
            refuse(R7.DISPOSITION_GOODS_RECEIVED)
        if any(self.reworks[r].touched for r in d.rework):
            refuse(R7.DISPOSITION_REWORK_STARTED)
        if any(self._taken(e) for e in d.entries):
            refuse(R7.SCRAP_USED_BY_REPLACEMENT)
        parts = self.parts_of(d.submission)
        for ln in d.lines:
            parts[_OUTCOME[ln.outcome][1]] -= ln.qty
        if min(parts.values()) < 0:  # held units were decided later
            refuse(R7.DISPOSITION_UNITS_MOVED)
        with self._atomic():
            b = self.batches[sub.batch]
            self.disposition_reversals[disposition] = (reversal, reason)
            for r in d.rework:
                self.reworks[r] = replace(self.reworks[r], cancelled=True)
            for i in d.entries:
                self._mirror(b, self.entries[i])
            moved = {Rule.NEGATIVE: R7.DISPOSITION_UNITS_MOVED, Rule.EDGE: R7.REVERSAL_BREAKS_NEXT_OPERATION}
            self._check(b, reasons=moved)

    # ------------------------------------------------------------------------------- undo
    def _mirror(self, b: Batch, e: Entry) -> Entry:
        self.reversed.add(e.id)
        return self._post(
            b,
            e.op,
            Kind.REVERSAL,
            e.qty,
            e.to,
            e.frm,
            rework=e.rework,
            submission=e.submission,
            disposition=e.disposition,
            reverses=e.id,
            withdrawn=e.withdrawn,
        )

    def _taken(self, entry: int) -> int:
        """Units of a scrap entry that REQUESTED or APPROVED replacements already use."""
        return sum(n for q in self.replacements if q.live for e, n in q.takes if e == entry)

    def reverse_entry(self, entry: int, *, key: Hashable) -> int:
        """``reverseProductionEntry`` (discovery 7.3.2). Who may do it and until when is DEC-117 (a) and
        is checked by the service: it knows the person, the shift and the reason."""

        def act() -> int:
            self.policy.require("DEC-117")
            if isinstance(entry, bool) or not 0 <= entry < len(self.entries):
                refuse(R7.INVALID, field="ledger_entry_id")
            e = self.entries[entry]
            at_gate = e.op in self.batches[e.batch].route.gates
            if e.kind in _QC or e.disposition is not None or (e.kind == Kind.REWORK_RETURN and at_gate):
                refuse(R7.QUALITY_ENTRY_NOT_REVERSIBLE)
            if e.kind not in REVERSIBLE or self.batches[e.batch].merged_into is not None:
                refuse(R7.ENTRY_NOT_REVERSIBLE)
            b = self._live(e.batch)
            if e.id in self.reversed:
                refuse(R7.ALREADY_REVERSED)
            if self._taken(e.id):
                refuse(R7.SCRAP_USED_BY_REPLACEMENT)
            if e.rework is not None:
                rw = self.reworks[e.rework]
                if e.kind == Kind.REWORK_OPEN:
                    if rw.touched:
                        refuse(R7.BATCH_HAS_OPEN_WORK, detail="the rework was started")
                    rw = replace(rw, cancelled=True)
                elif e.kind == Kind.REWORK_RETURN:
                    rw = replace(rw, returned=rw.returned - e.qty, worked=True)
                else:
                    rw = replace(rw, scrapped=rw.scrapped - e.qty, worked=True)
                self.reworks[e.rework] = rw
            new = self._mirror(b, e)
            self._check(b, reasons=_REVERSAL)
            return new.id

        return self._once(key, ("reverse_entry", entry), act)

    # ------------------------------------------------------------------------------- replacement
    def request_replacement(
        self, scrap_entries: Collection[int], qty: int, *, requested_by: Hashable, key: Hashable
    ) -> int:
        """Ask to make ``qty`` units again for scrap of one operation. Scrap of a batch merged since is
        replaced in the batch that took its units over."""

        def act() -> int:
            self.policy.require("DEC-115")
            n = pieces(qty)
            ids = sorted(set(scrap_entries))
            if not ids or ids[0] < 0 or ids[-1] >= len(self.entries):
                refuse(R7.INVALID, field="scrap_entry_ids")
            named = [self.entries[i] for i in ids]
            batches = {self.current(e.batch).id for e in named}
            if len(batches) > 1 or len({e.op for e in named}) > 1:
                refuse(R7.INVALID, field="scrap_entry_ids", detail="scrap of one operation of one batch")
            b = self._live(batches.pop())
            if b.kind == BatchKind.RETURNED_GOODS:
                refuse(R7.RETURN_BATCH_NOT_ALLOWED)
            if any(e.kind not in SCRAP_KINDS or e.id in self.reversed for e in named):
                refuse(R7.REPLACEMENT_EXCEEDS_SCRAP, field="scrap_entry_ids")
            takes, left = [], n
            for e in named:
                use = min(left, e.qty - self._taken(e.id))
                if use:
                    takes.append((e.id, use))
                left -= use
            if left:
                refuse(R7.REPLACEMENT_EXCEEDS_SCRAP, field="qty")
            new = Replacement(len(self.replacements), b.id, named[0].op, tuple(takes), requested_by)
            self.replacements.append(new)
            return new.id

        return self._once(key, ("request_replacement", _frozen(scrap_entries), qty, requested_by), act)

    def _count_replaced(self, b: Batch, q: Replacement, sign: int) -> None:
        for i, n in q.takes:
            b.replaced[q.op] += sign * n
            for edge in self.entries[i].withdrawn:
                b.replaced_withdrawn[edge] += sign * n

    def adds(self, replacement: int) -> dict[OpId, int]:
        """What a request adds to the allowance of each operation (``ReplacementRequest.allowances``): the
        figure of the cumulative totals with it minus without it."""
        q = self._request(replacement)
        b = self.current(q.batch).snapshot()
        if q.state == RequestState.APPROVED:
            self._count_replaced(b, q, -1)
        before = b.allowance()
        self._count_replaced(b, q, 1)
        return {o: n - before[o] for o, n in b.allowance().items() if n > before[o]}

    def _request(self, replacement: int) -> Replacement:
        if isinstance(replacement, bool) or not 0 <= replacement < len(self.replacements):
            refuse(R7.INVALID, field="replacement_request_id")
        return self.replacements[replacement]

    def decide_replacement(self, replacement: int, approve: bool, *, decided_by: Hashable) -> None:
        self.policy.require("DEC-115")
        q = self._request(replacement)
        b = self._live(self.current(q.batch).id)
        if q.state != RequestState.REQUESTED:
            refuse(R7.STATE_NOT_ALLOWED, field="status")
        if decided_by == q.requested_by:
            refuse(R7.APPROVER_IS_REQUESTER)
        state = RequestState.APPROVED if approve else RequestState.REJECTED
        with self._atomic():
            b = self.batches[b.id]
            self.replacements[q.id] = replace(q, state=state, decided_by=decided_by)
            if approve:
                self._count_replaced(b, q, 1)
            self._check(b)

    def cancel_replacement(self, replacement: int) -> None:
        """Take an approval back while nothing was made with it; the scrapped units stay scrapped."""
        q = self._request(replacement)
        b = self._live(self.current(q.batch).id)
        if q.state != RequestState.APPROVED:
            refuse(R7.STATE_NOT_ALLOWED, field="status")
        with self._atomic():
            b = self.batches[b.id]
            self.replacements[q.id] = replace(q, state=RequestState.CANCELLED)
            self._count_replaced(b, q, -1)
            self._check(b, reasons={Rule.CEILING: R7.REPLACEMENT_ALREADY_USED})

    # ------------------------------------------------------------------------------- split and merge
    def split(
        self,
        batch: int,
        qty: int,
        completed: Collection[OpId],
        *,
        key: Hashable,
        to_other_line: bool = False,
        line_split_approved: bool = False,
    ) -> int:
        """``qty`` output units that passed exactly ``completed`` go into a new batch (discovery 7.3.1)."""

        def act() -> int:
            b = self._live(batch)
            n, done, r = pieces(qty), set(completed), b.route
            if b.kind == BatchKind.RETURNED_GOODS or b.facts is None:
                refuse(R7.RETURN_BATCH_NOT_ALLOWED)
            if to_other_line:
                self.policy.require("DEC-114")
                if not line_split_approved:
                    refuse(R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL)
            if n >= b.planned:
                refuse(R7.SPLIT_TAKES_WHOLE_BATCH, field="qty")
            if done - set(r.m) or any(p not in done for o in done for p in r.pred[o]):
                refuse(R7.SPLIT_POINT_NOT_UNIFORM, field="completed_operation_ids")
            if done & r.from_final_gate() or self.dealt_with(b.id):
                refuse(R7.SPLIT_UNITS_NOT_FREE)
            new = self.batches[self._add(BatchKind.STANDARD, n, r, b.facts, dict(b.decisions))]
            b.planned -= n
            for o in r.order:
                if o in done:
                    bucket = _B.QC_RELEASED if o in r.gates else _B.GOOD
                    self._post(b, o, Kind.SPLIT_OUT, n * r.m[o], bucket, None)
                    self._post(new, o, Kind.SPLIT_IN, n * r.m[o], None, bucket)
            stay = R7.SPLIT_UNITS_NOT_FREE
            self._check(b, new, reasons={Rule.NEGATIVE: stay, Rule.EDGE: stay, Rule.CEILING: stay})
            return new.id

        content = ("split", batch, qty, _frozen(completed), to_other_line, line_split_approved)
        return self._once(key, content, act)

    def merge(
        self, target: int, others: Collection[int], *, key: Hashable, running: Collection[int] = ()
    ) -> None:
        """``others`` go into ``target``. ``running`` = batches with a running activity (known by the
        caller, as is that all stand on one line)."""

        def act() -> None:
            ids = sorted(set(others))
            if not ids or target in ids:
                refuse(R7.INVALID, field="other_batch_ids")
            t = self._live(target)
            sources = [self._live(i) for i in ids]
            for b in (t, *sources):
                if b.kind == BatchKind.RETURNED_GOODS:
                    refuse(R7.RETURN_BATCH_NOT_ALLOWED)
                busy = any(b.qty(o, x) for o in b.route.order for x in _NOT_FREE)
                late = any(b.intake(o) for o in b.route.from_final_gate())
                other_route = b.route.order != t.route.order or b.facts != t.facts
                if busy or late or other_route or b.id in running or self.dealt_with(b.id):
                    refuse(R7.MERGE_BATCH_NOT_FREE)
            for b in sources:
                for (o, bucket), n in list(b.stock.items()):
                    if n:
                        self._post(b, o, Kind.MERGE_OUT, n, bucket, None)
                        self._post(t, o, Kind.MERGE_IN, n, None, bucket)
                t.planned += b.planned
                t.withdrawn += b.withdrawn
                t.replaced += b.replaced
                t.replaced_withdrawn += b.replaced_withdrawn
                b.planned, b.merged_into = 0, t.id
                b.withdrawn, b.replaced, b.replaced_withdrawn = Counter(), Counter(), Counter()
            self._check(t, reasons=dict.fromkeys(Rule, R7.MERGE_BATCH_NOT_FREE))

        self._once(key, ("merge", target, _frozen(others)), act)

    # ------------------------------------------------------------------------------- finished goods
    def receive(
        self,
        receipt: Hashable,
        batch: int,
        submission: int,
        disposition: Hashable,
        release: Hashable,
        qty: int,
    ) -> None:
        """``apply_fg_receipt``: idempotent for ever on the receipt id. ``disposition`` is read from the
        release record of Quality by the service."""
        new = Receipt(receipt, batch, submission, disposition, release, pieces(qty))
        old = self.receipts.get(receipt)
        if old is not None:
            if old.reversal is not None:
                refuse(R7.RECEIPT_REVERSED, field="receipt_id")
            if old != new:
                refuse(R7.RECEIPT_CONTENT_DIFFERS, field="receipt_id")
            return
        d = self.dispositions.get(disposition)
        known = d is not None and d.submission == submission and disposition not in self.disposition_reversals
        if d is None or not known:
            refuse(R7.QC_RELEASE_UNKNOWN, field="qc_release_id")
        sub = self.submissions[submission]
        released = d.released
        if sub.batch != batch or not sub.is_final_gate or not released:
            refuse(R7.QC_RELEASE_UNKNOWN, field="qc_release_id")
        self._live(batch, closed_ok=True)  # nothing is receivable on a CLOSED order anyway
        if qty > released - self.dealt_with(batch, disposition=disposition):
            refuse(R7.RECEIPT_EXCEEDS_RELEASED, field="qty")
        with self._atomic():
            self.receipts[receipt] = new
            self._check(self.batches[batch], reasons={Rule.RECEIVED: R7.RECEIPT_EXCEEDS_FINISHED})

    def reverse_receipt(self, receipt: Hashable, reversal: Hashable, reason: str) -> None:
        """``reverse_fg_receipt``: whole and once. Allowed on a CLOSED order, which it opens again."""
        r = self.receipts.get(receipt)
        used = [x.id for x in self.receipts.values() if x.reversal is not None and x.reversal[0] == reversal]
        if used:
            if r is None or used != [receipt] or r.reversal != (reversal, reason):
                refuse(R7.RECEIPT_CONTENT_DIFFERS, field="reversal_id")
            return
        if r is None:
            refuse(R7.INVALID, field="receipt_id")
        if r.reversal is not None:
            refuse(R7.RECEIPT_REVERSED, field="receipt_id")
        with self._atomic():
            self.receipts[receipt] = replace(r, reversal=(reversal, reason))
            self._check(self.batches[r.batch])
            if self.batches[r.batch].kind == BatchKind.STANDARD:
                self.closed = False

    def open_returned_goods(
        self,
        source_kind: SourceKind,
        source_id: Hashable,
        source_batch: int,
        outcome: Outcome,
        *,
        returned_qty: int,
        qty: int,
        key: Hashable,
        source_receipt: Hashable = None,
    ) -> int:
        """``open_returned_goods_rework``: units that were received and came back, in a batch of their own.
        The order, its sums and its state stay as they are (also CLOSED). The caller holds the lock of the
        source batch.

        RECEIPT_REVERSED: the receipt was wrong and is reversed; Quality counted the goods again and sends
        some to rework or scrap. They are settled: never received again under their old release."""

        def act() -> int:
            n, total = pieces(qty), pieces(returned_qty, field="returned_qty")
            if source_kind == SourceKind.ORDER or outcome not in (Outcome.REWORK, Outcome.SCRAP):
                refuse(R7.INVALID, field="source_kind")
            source = self.batch(source_batch)
            same = [b for b in self.batches if (b.source_kind, b.source_id) == (source_kind, source_id)]
            if source_kind == SourceKind.RECEIPT_REVERSED:
                self._settle(source, source_receipt, total, n)
            elif source_receipt is not None:
                refuse(R7.INVALID, field="source_receipt_id", detail="only for a reversed receipt")
            if any(b.returned_qty != total for b in same) or sum(b.planned for b in same) + n > total:
                refuse(R7.RETURN_EXCEEDS_RETURNED_QTY, field="qty")
            gate = source.route.final
            new = self.batches[
                self._add(
                    BatchKind.RETURNED_GOODS,
                    n,
                    single_gate_route(gate),
                    source_kind=source_kind,
                    source_id=source_id,
                    source_batch=source_batch,
                    returned_qty=total,
                    source_receipt=source_receipt,
                )
            ]
            if outcome == Outcome.REWORK:
                rw = self._open_rework(new, gate, "RETURNED_GOODS", n)
                self._post(new, gate, Kind.RETURN_IN, n, None, _B.REWORK, rework=rw)
            else:
                self._post(new, gate, Kind.RETURN_IN, n, None, _B.SCRAP)
            self._check(source, new, reasons={Rule.SENT_BACK: R7.RETURN_EXCEEDS_RETURNED_QTY})
            return new.id

        content = ("returned", source_kind, source_id, source_batch, outcome, returned_qty, qty)
        return self._once(key, (*content, source_receipt), act)

    def _settle(self, source: Batch, receipt: Hashable, returned_qty: int, qty: int) -> None:
        """May ``qty`` units of a reversed receipt leave their old release? The sum per batch is a RULE."""
        if receipt is None:
            refuse(R7.REQUIRED, field="source_receipt_id")
        r = self.receipts.get(receipt)
        if r is None or r.batch != source.id:
            refuse(R7.INVALID, field="source_receipt_id", detail="no receipt of the source batch")
        if r.reversal is None:
            refuse(R7.STATE_NOT_ALLOWED, field="source_receipt_id", detail="the receipt is not reversed")
        if returned_qty > r.qty or self.settled(source.id, receipt=receipt) + qty > r.qty:
            refuse(R7.RETURN_EXCEEDS_RETURNED_QTY, field="qty")
        if r.disposition in self.disposition_reversals:  # the units are with Quality again
            refuse(R7.DISPOSITION_REVERSED, field="source_receipt_id")
        released = self.dispositions[r.disposition].released
        if qty > released - self.dealt_with(source.id, disposition=r.disposition):
            refuse(R7.GOODS_ALREADY_RECEIVED, field="qty")


_NOT_FREE: Final = (_B.REWORK, _B.QC_UNDECIDED, _B.QC_HELD)


def _frozen(ids: Iterable[Any] | None) -> frozenset[Any] | None:
    return None if ids is None else frozenset(ids)
