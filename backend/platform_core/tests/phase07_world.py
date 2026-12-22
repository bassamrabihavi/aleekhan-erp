"""Synthetic PHASE_07 routes and two independent checkers for the pure production engine (07.3 part A).

* :func:`random_route` - a random route with multipliers, joins, cut-apart strips, sub-assemblies, sections
  (parallel work on one unit), middle gates, a final gate and packing. The generator knows which operations
  share a unit; it does not ask the engine.
* :func:`check_ledger` - recomputes every quantity invariant from the append-only entries, with its own
  formulas.
* :class:`World` - the unit-level oracle (REV-0915): every physical piece is an object that stands
  somewhere, is built in, or is lost. It knows nothing of the counting rules.

Every operation, part, quantity and person is SYNTHETIC."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from platform_core.engine.errors import AleekhanError
from platform_core.production.book import (
    Batch,
    BatchKind,
    Bucket,
    Kind,
    Line,
    OrderBook,
    Outcome,
    RequestState,
    ReworkState,
    Source,
    SourceKind,
)
from platform_core.production.policy import RECOMMENDED
from platform_core.production.route import NodeFacts, OpFacts, RouteFacts

B = Bucket


def rng(seed: int) -> random.Random:
    return random.Random(seed)  # noqa: S311 - reproducible synthetic runs, not crypto


# ------------------------------------------------------------------------------------------- random routes
@dataclass
class Made:
    """A generated route and what the generator knows about it."""

    ops: list[OpFacts] = field(default_factory=list)
    deps: list[tuple[str, str]] = field(default_factory=list)
    nodes: dict[str, NodeFacts] = field(default_factory=dict)
    m: dict[str, int] = field(default_factory=dict)
    sections: list[tuple[str, list[list[str]]]] = field(default_factory=list)  # (fork, branches)

    @property
    def facts(self) -> RouteFacts:
        return RouteFacts(tuple(self.ops), tuple(self.deps), tuple(self.nodes.values()))

    def part(self, parent: str, m: int) -> str:
        name = f"part{len(self.nodes)}"
        self.nodes[name] = NodeFacts(name, parent, Decimal(m))
        return name

    def op(
        self, node: str | None, preds: list[str], *, gate: bool = False, kind: str = "", silent: bool = False
    ) -> str:
        """``silent``: engineering did not name the part; the generator still knows it."""
        name = f"op{len(self.ops)}"
        kind = kind or ("QC" if gate else "MANUAL")
        self.ops.append(OpFacts(name, kind, None if silent else node, gate))
        self.m[name] = 1 if node is None else int(self.nodes[node].path_qty)
        self.deps += [(p, name) for p in preds]
        return name

    def steps(self, r: random.Random, node: str | None, ends: list[str], n: int, gates: bool) -> list[str]:
        """n further steps on one part; a section leaves several ends, which the next step joins."""
        for _ in range(n):
            if len(ends) == 1 and r.random() < 0.45:
                fork = ends[0]
                branches = []
                for _ in range(r.choice([2, 2, 3])):
                    chain = [self.op(node, [fork])]
                    if r.random() < 0.35:
                        wait = r.random() < 0.4
                        chain.append(self.op(node, [chain[-1]], kind="WAIT" if wait else "", silent=wait))
                    branches.append(chain)
                self.sections.append((fork, branches))
                ends = [c[-1] for c in branches]
            elif r.random() < 0.15:
                ends = [self.op(node, ends, kind="WAIT", silent=True)]
            elif node and self.nodes[node].path_qty == 1 and r.random() < 0.15:
                ends = [self.op(node, ends, silent=True)]
            else:
                ends = [self.op(node, ends, gate=gates and r.random() < 0.3)]
        return ends

    def make_part(self, r: random.Random, parent: str, m: int, depth: int) -> list[str]:
        node = self.part(parent, m)
        if depth and r.random() < 0.4:  # built from smaller parts
            preds = [
                p
                for _ in range(r.randint(1, 2))
                for p in self.make_part(r, node, m * r.randint(1, 2), depth - 1)
            ]
        elif r.random() < 0.4:  # cut from a strip
            strip = self.part("root", r.choice([d for d in range(1, m + 1) if m % d == 0]))
            preds = [self.op(strip, [])]
        else:
            preds = []
        return self.steps(r, node, [self.op(node, preds)], r.randint(0, 2 if depth else 1), gates=True)


def random_route(r: random.Random, *, small: bool = False) -> Made:
    """``small`` = few operations, so that a random run gets as far as packing and receipts."""
    made = Made()
    made.nodes["root"] = NodeFacts("root", None, Decimal(1))
    parts, most, depth = (r.randint(1, 2), 3, 0) if small else (r.randint(1, 3), 4, 1)
    kit = r.random() < 0.5  # one or two preparations of the whole kit before any part is made (REV-0932)
    prep = made.op(None, []) if kit else ""
    if kit and r.random() < 0.3:
        prep = made.op(None, [prep], kind=r.choice(["WAIT", "MANUAL"]))
    ends = [e for _ in range(parts) for e in made.make_part(r, "root", r.randint(1, most), depth)]
    if r.random() < 0.3 and not small:  # one strip gives pieces for two different parts
        strip = made.op(made.part("root", 1), [])
        ends += [made.op(made.part("root", r.randint(1, 3)), [strip]) for _ in range(2)]
    if kit:
        fed = {s for _, s in made.deps}
        made.deps += [(prep, o.id) for o in made.ops if o.id not in fed and o.node is not None]  # type: ignore[misc]
    ends = [made.op(None, ends)]
    ends = made.steps(r, None, ends, 0 if small else r.randint(0, 2), gates=False)
    ends = [made.op(None, ends, gate=True)]
    ends = made.steps(r, None, ends, r.choice([0, 1, 1, 2]), gates=False)
    box = made.op(made.part("root", 1), []) if r.random() < 0.3 else None  # joins at packing only
    if len(ends) > 1 or box:
        made.op(None, ends + ([box] if box else []))
    return made


# ------------------------------------------------------------------------------- which pieces are one unit
class PartsView:
    """Decides from the parts alone what each operation holds in its hands and which parallel operations
    hold the same thing (REV-0932). Written from the shop-floor meaning, never asks the engine; ``glued``
    is the reading of an unnamed operation between works on parts: put together, or only a set."""

    def __init__(self, facts: RouteFacts, edges: Collection[tuple[Any, Any]], *, glued: bool) -> None:
        self.glued = glued
        ops = {o.id: o for o in facts.ops}
        self.pred: dict[Any, list[Any]] = {o: [p for p, s in edges if s == o] for o in ops}
        self.succ: dict[Any, list[Any]] = {o: [s for p, s in edges if p == o] for o in ops}
        self.past = {o: self.reach(o, self.pred) for o in ops}
        self.future = {o: self.reach(o, self.succ) for o in ops}
        self.last_gate = next(o for o in ops if ops[o].gate and not any(ops[x].gate for x in self.future[o]))
        up = {n.id: n.parent for n in facts.nodes}
        self.qty = {n.id: int(n.path_qty) for n in facts.nodes}
        self.root = next((n for n in up if up[n] is None), "output unit")
        self.trees: dict[Any, set[Any]] = {n: {x for x in up if n in self.line(up, x)} for n in up}
        self.trees.setdefault(self.root, {self.root})
        self.part: dict[Any, Any] = {}  # operation -> the part in hand, "kit", or None = made so far
        self.hands: dict[Any, set[Any]] = {}
        self.sure: dict[Any, bool] = {}
        while len(self.part) < len(ops):
            for o in ops:
                if o not in self.part and all(p in self.part for p in self.pred[o]):
                    self.look(ops, o)
        self.m = {o: 1 if n in (None, "kit") else self.qty.get(n, 1) for o, n in self.part.items()}

    @staticmethod
    def reach(o: Any, step: dict[Any, list[Any]]) -> set[Any]:
        out: set[Any] = set()
        todo = list(step[o])
        while todo:
            x = todo.pop()
            if x not in out:
                out.add(x)
                todo += step[x]
        return out

    @staticmethod
    def line(up: dict[Any, Any], n: Any) -> list[Any]:
        out = [n]
        while up[out[-1]] is not None:
            out.append(up[out[-1]])
        return out

    def look(self, ops: dict[Any, OpFacts], o: Any) -> None:
        def on_part(x: Any) -> bool:
            return ops[x].node not in (None, self.root) and self.last_gate in self.future[x]

        given, self.sure[o] = ops[o].node, True
        before = any(on_part(x) for x in self.past[o])
        after = any(on_part(x) for x in self.future[o])
        finished = o == self.last_gate or any(
            x == self.last_gate or (ops[x].node == self.root) for x in self.past[o]
        )
        came = {self.part[p] for p in self.pred[o]}
        only = next(iter(came)) if len(came) == 1 else None
        if only == "kit":
            only = None
        if given is None and not finished and only is not None:
            if ops[o].kind == "WAIT" or (before and after and self.qty.get(only, 1) == 1):
                given = only
        if given is None and finished:
            given = self.root
        if given is not None:
            # a pocket has its zip in it only after the zip was brought in
            brought = set().union(*(self.hands[p] for p in self.pred[o])) & self.trees[given]
            self.part[o] = given
            self.hands[o] = set(self.trees[given]) if given == self.root else {given} | brought
        elif after and not before:
            self.part[o], self.hands[o] = "kit", set()
        else:
            self.part[o] = None
            self.hands[o] = (
                set().union(*(self.hands[p] for p in self.pred[o])) if before else set(self.trees[self.root])
            )
            self.sure[o] = self.glued or not after

    def one_unit(self, a: Any, b: Any) -> bool:
        """Parallel operations a and b: does a loss at one take the unit away from the other?"""
        shared = self.past[a] & self.past[b]
        if a in self.past[b] or b in self.past[a] or not shared or "kit" in (self.part[a], self.part[b]):
            return False
        if self.hands[a] & self.hands[b]:
            return True
        for c in shared - {x for x in shared if self.part[x] == "kit"}:
            if self.part[c] is None:  # made so far: glued together or only lying together
                both = self.hands[a] & self.hands[c] and self.hands[b] & self.hands[c]
                together = self.sure[c] and bool(both)
            else:
                together = self.hands[a] | self.hands[b] <= self.trees[self.part[c]]
            if together or (self.part[c] == self.root):
                return True
        return False

    def sections(self) -> list[tuple[Any, list[list[Any]]]]:
        out = []
        for fork, nexts in self.succ.items():
            group = [a for a in nexts if any(self.one_unit(a, b) for b in nexts if b != a)]
            chains = []
            for a in group:
                chain = [a]
                while not all(b in self.past[self.succ[chain[-1]][0]] for b in group):
                    assert len(self.succ[chain[-1]]) == 1, "a branch forks again"
                    chain.append(self.succ[chain[-1]][0])
                chains.append(chain)
            if chains:
                out.append((fork, chains))
        return out

    def pairs(self) -> set[frozenset[Any]]:
        return {frozenset((a, b)) for a in self.part for b in self.part if a != b and self.one_unit(a, b)}


def made_from(facts: RouteFacts, edges: Collection[tuple[Any, Any]]) -> Made:
    """A route for :class:`World` whose units and sections come from :class:`PartsView`, not from the engine.
    ``edges``: the direct ones (what a longer path implies is left out)."""
    view, other = (PartsView(facts, edges, glued=g) for g in (True, False))
    assert view.pairs() == other.pairs(), (
        "accepted although it depends on what an operation without a part is"
    )
    sections = view.sections()
    inside = {
        frozenset((a, b))
        for _, chains in sections
        for i, one in enumerate(chains)
        for two in chains[i + 1 :]
        for a in one
        for b in two
    }
    assert view.pairs() == inside, "one unit in parallel outside a section, or different units inside one"
    return Made(list(facts.ops), list(edges), {str(n.id): n for n in facts.nodes}, view.m, sections)


# ------------------------------------------------------------------------------------------- invariants
def live_requests(book: OrderBook, state: RequestState = RequestState.APPROVED) -> list[Any]:
    return [q for q in book.replacements if q.state == state]


def holder(book: OrderBook, batch: int) -> int:
    into = book.batches[batch].merged_into
    return batch if into is None else holder(book, into)


def ledger_totals(book: OrderBook) -> tuple[Any, Any]:
    """Buckets and withdrawn units from the entries alone (never from the balances of the book)."""
    stock: Counter[tuple[int, Any, Bucket]] = Counter()
    lost: Counter[tuple[int, Any]] = Counter()
    for e in book.entries:
        if e.frm is not None:
            stock[(e.batch, e.op, e.frm)] -= e.qty
        if e.to is not None:
            stock[(e.batch, e.op, e.to)] += e.qty
        for edge in e.withdrawn:
            lost[(holder(book, e.batch), edge)] += e.qty if e.reverses is None else -e.qty
    return stock, lost


def need(b: Batch, k: Any, kw: Any, o: Any) -> int:
    """allowance(o), written as a recursion of its own: what must additionally enter o."""
    best = 0
    for s in b.route.succ[o]:
        q, rest = divmod(need(b, k, kw, s) * b.route.m[o], b.route.m[s])
        best = max(best, q + bool(rest) + kw[(o, s)])
    return int(k[o]) + best


def check_ledger(book: OrderBook) -> None:
    stock, lost = ledger_totals(book)
    assert all(q >= 0 for q in stock.values()), "INV-01 negative bucket"
    assert all(q >= 0 for q in lost.values()), "INV-19 negative withdrawal"
    kinds: Counter[Any] = Counter()
    undone = [e.reverses for e in book.entries if e.reverses is not None]
    assert len(undone) == len(set(undone)), "INV-08 reversed twice"
    for e in book.entries:
        kinds[(e.kind, e.op)] += e.qty
    for (kind, op), n in kinds.items():
        if kind == Kind.SPLIT_OUT:
            assert kinds[(Kind.SPLIT_IN, op)] == n, "INV-06"
        if kind == Kind.MERGE_OUT:
            assert kinds[(Kind.MERGE_IN, op)] == n, "INV-06"
    k: dict[int, Counter[Any]] = defaultdict(Counter)
    kw: dict[int, Counter[Any]] = defaultdict(Counter)
    for q in live_requests(book):
        for entry, n in q.takes:
            e = book.entries[entry]
            k[holder(book, e.batch)][e.op] += n
            for edge in e.withdrawn:
                kw[holder(book, e.batch)][edge] += n
            assert entry not in undone, "INV-15 scrap of an approved replacement was undone"
    standard = [b for b in book.batches if b.kind == BatchKind.STANDARD]
    assert sum(b.planned for b in standard) <= book.quantity, "INV-04"
    received: Counter[int] = Counter()
    per_disposition: Counter[Any] = Counter()
    for rec in book.receipts.values():
        if rec.reversal is None:
            received[rec.batch] += rec.qty
            per_disposition[rec.disposition] += rec.qty
    for d_id, n in per_disposition.items():
        d = book.dispositions[d_id]
        assert d_id not in book.disposition_reversals, "INV-16 received from a reversed decision"
        assert n <= sum(x.qty for x in d.lines if x.outcome == Outcome.RELEASED), "INV-16 above released"
    for b in book.batches:
        r = b.route
        take = {o: sum(stock[(b.id, o, x)] for x in B) for o in r.order}
        out = {o: stock[(b.id, o, B.QC_RELEASED if o in r.gates else B.GOOD)] for o in r.order}
        for o in r.order:
            assert take[o] <= b.planned * r.m[o] + need(b, k[b.id], kw[b.id], o), "INV-02 ceiling"
            assert k[b.id][o] <= stock[(b.id, o, B.SCRAP)], "INV-15"
            for p in r.pred[o]:
                assert take[o] * r.m[p] <= (out[p] - lost[(b.id, (p, o))]) * r.m[o], "INV-02 edge"
        done = min(out[r.last], out[r.final])
        assert out[r.last] <= b.planned, "INV-03"
        assert b.finished == done <= b.attainable <= max(b.planned, 0), "finished / attainable"
        assert received[b.id] <= done, "INV-16 received above finished"
        back = sum(x.planned for x in book.batches if x.source_batch == b.id)
        assert back <= received[b.id], "INV-17"
        for sec in r.sections:  # every branch has lost the same units
            losses = {
                sum(stock[(b.id, o, B.SCRAP)] for o in br) + sum(lost[(b.id, e)] for e in sec.edges(i))
                for i, br in enumerate(sec.branches)
            }
            assert len(losses) == 1, "INV-19"
        for g in r.gates:
            check_gate(book, b, g, stock)
    ops = {o for b in standard for o in b.route.m}
    for o in ops:
        most = max(b.route.m[o] for b in standard if o in b.route.m) * book.quantity
        assert 0 <= book.creditable_first_pass(o) <= most, "INV-05"


def check_gate(book: OrderBook, b: Batch, gate: Any, stock: Any) -> None:
    """INV-09: the units of the submissions are where the decisions put them."""
    total: Counter[Bucket] = Counter()
    for s in book.submissions:
        if s.batch != b.id or s.op != gate:
            continue
        parts = book.parts_of(s.id)
        assert min(parts.values()) >= 0 and sum(parts.values()) == s.qty, "INV-09"
        total.update({x: q for x, q in parts.items() if q})
    moved: Counter[Any] = Counter()
    for e in book.entries:
        if (
            e.batch == b.id
            and e.op == gate
            and e.kind
            in (
                Kind.SPLIT_OUT,
                Kind.SPLIT_IN,
                Kind.MERGE_OUT,
                Kind.MERGE_IN,
            )
        ):
            moved[e.to or e.frm] += e.qty if e.to else -e.qty
    for x in (B.QC_UNDECIDED, B.QC_HELD):
        assert stock[(b.id, gate, x)] == total[x] + moved[x], f"INV-09 {x}"
    # released units may be split off; a decision on them is then no longer reversed below what is left
    assert stock[(b.id, gate, B.QC_RELEASED)] == total[B.QC_RELEASED] + moved[B.QC_RELEASED], "INV-09 REL"
    open_rework = sum(
        w.open_qty for w in book.reworks if w.batch == b.id and w.op == gate and not w.cancelled
    )
    assert stock[(b.id, gate, B.REWORK)] == open_rework, "rework orders and bucket"


# ------------------------------------------------------------------------------------------- unit oracle
class Piece:
    """One physical thing. In a section the same object waits once per branch."""

    __slots__ = ("lost", "slots")

    def __init__(self) -> None:
        self.lost = False
        self.slots: dict[Any, int] = {}  # edge -> pieces still to be cut from it there


class World:
    """Plays honest shop-floor actions on physical pieces and tells the engine what happened, unit by unit."""

    def __init__(self, made: Made, planned: int, r: random.Random) -> None:
        self.r, self.made, self.planned = r, made, planned
        self.book = OrderBook(planned, RECOMMENDED)
        self.id = self.book.create_batch(planned, made.facts)
        self.n = 0
        ids = [o.id for o in made.ops]
        self.succ = {o: [s for p, s in made.deps if p == o] for o in ids}
        self.pred = {o: [p for p, s in made.deps if s == o] for o in ids}
        self.gates = {o.id for o in made.ops if o.gate}
        self.home: dict[Any, tuple[str, list[list[str]], int]] = {}
        self.ends: dict[Any, tuple[str, list[list[str]]]] = {}
        for fork, branches in made.sections:
            for i, chain in enumerate(branches):
                for o in chain:
                    self.home[o] = (fork, branches, i)
            self.ends[self.succ[branches[0][-1]][0]] = (fork, branches)
        self.wait: dict[Any, list[Piece]] = {e: [] for e in made.deps}
        self.whole: list[tuple[Any, list[Piece]]] = []  # good units nobody touched yet: (operation, pieces)
        self.rework: list[tuple[int, Any, Piece | None]] = []
        self.done = 0  # whole products that left the last operation
        self.last = next(o for o in ids if not self.succ[o])
        self.gate_units: Counter[tuple[int, Source]] = Counter()

    def key(self) -> int:
        self.n += 1
        return self.n

    @property
    def b(self) -> Batch:
        return self.book.batches[self.id]

    # ---- physics
    def ratio(self, p: Any, s: Any) -> tuple[int, int]:
        """(pieces of p for one s, pieces of s out of one p)"""
        a, b = self.made.m[p], self.made.m[s]
        return (a // b, 1) if a >= b else (1, b // a)

    def ready(self, o: Any) -> dict[Any, list[Piece]]:
        """What stands in front of o. The end of a section offers only pieces that passed every branch."""
        out = {p: self.wait[(p, o)] for p in self.pred[o]}
        if o in self.ends:
            tails = [c[-1] for c in self.ends[o][1]]
            both = set.intersection(*({id(x) for x in out[t]} for t in tails))
            for t in tails:
                out[t] = sorted((x for x in out[t] if id(x) in both), key=id)
        return {p: sorted(x, key=lambda y: y.slots[(p, o)]) for p, x in out.items()}  # opened strips first

    def can_make(self, o: Any) -> int:
        """Units of o that are physically possible now (a start is limited only by permission)."""
        least = 10**6
        for p, stock in self.ready(o).items():
            many, cut = self.ratio(p, o)
            least = min(least, sum(x.slots[(p, o)] for x in stock) if cut > 1 else len(stock) // many)
        return least

    def take(self, o: Any) -> Piece | None:
        """Take the material of one unit; returns the shared piece when o lies inside a section."""
        mine = None
        ready = self.ready(o)
        shared_tail = {c[-1] for c in self.ends[o][1]} if o in self.ends else set()
        for p, stock in ready.items():
            many, cut = self.ratio(p, o)
            if p in shared_tail:  # the same physical pieces at the end of every branch
                stock = ready[next(t for t in self.pred[o] if t in shared_tail)]
            for x in stock[:many]:
                x.slots[(p, o)] -= 1
                if x.slots[(p, o)] == 0:
                    self.wait[(p, o)].remove(x)
                if o in self.home and (p == self.home[o][0] or p in self.home):
                    mine = x
                self.whole = [w for w in self.whole if x not in w[1] or w[0] in self.home]
            assert cut == 1 or many == 1
        return mine

    def give(self, o: Any, mine: Piece | None) -> None:
        """One good unit leaves o."""
        if o == self.last:
            self.done += 1
        out: list[Piece] = []
        fork = next((s for s in self.made.sections if s[0] == o), None)
        first = {c[0] for c in fork[1]} if fork else set()
        common = Piece()
        for s in self.succ[o]:
            x = mine if mine is not None else common if s in first else Piece()
            x.slots[(o, s)] = self.ratio(o, s)[1]
            self.wait[(o, s)].append(x)
            out.append(x)
        self.whole.append((o, out))

    def place(self, x: Piece, chain: list[str], fork: str) -> list[str] | None:
        """The operations of a branch the piece passed, or None while it is inside one of them."""
        path = [fork, *chain, self.succ[chain[-1]][0]]
        for i in range(len(path) - 1):
            e = (path[i], path[i + 1])
            if x in self.wait[e]:
                return chain[:i] if x.slots[e] == self.ratio(*e)[1] else None
        return None

    def elsewhere(self, o: Any, x: Piece | None) -> list[str] | None:
        """What the piece passed on the other branches; None = it cannot be scrapped here now."""
        if o not in self.home or x is None:
            return []
        fork, branches, i = self.home[o]
        out: list[str] = []
        for j, chain in enumerate(branches):
            if j != i:
                at = self.place(x, chain, fork)
                if at is None:
                    return None
                out += at
        return out

    def lose(self, x: Piece | None) -> None:
        if x is not None:
            x.lost = True
            for stock in self.wait.values():
                if x in stock:
                    stock.remove(x)
            self.whole = [w for w in self.whole if x not in w[1]]

    # ---- actions; every one is honest, so the engine must accept it while the plan allows a new unit
    def room(self, o: Any, less: Collection[Any] = ()) -> int:
        cap = self.b.ceilings()[o] - (1 if o in less else 0)
        return min(self.can_make(o), cap - self.b.intake(o))

    def work(self, o: Any, how: str, less: Collection[Any] = ()) -> bool:
        if self.room(o, less) < 1:
            return False
        if how == "scrap" and o in self.home:
            chain_pred = next(p for p in self.pred[o] if p == self.home[o][0] or p in self.home)
            x = self.ready(o)[chain_pred][0]
            if self.elsewhere(o, x) is None:
                how = "good"
        mine = self.take(o)
        if o in self.gates:
            sub = self.book.submit(self.id, o, 1, key=self.key())
            self.gate_units[(sub, Source.UNDECIDED)] += 1
        elif how == "good":
            self.book.output(self.id, o, 1, key=self.key())
            self.give(o, mine)
        elif how == "scrap":
            passed = self.elsewhere(o, mine)
            self.book.scrap(self.id, o, 1, key=self.key(), passed=passed)
            self.lose(mine)
        else:
            self.rework.append((self.book.station_rework(self.id, o, 1, key=self.key()), o, mine))
        return True

    def finish_rework(self, i: int, good: bool) -> None:
        rw, o, x = self.rework[i]
        passed = self.elsewhere(o, x)
        if not good and passed is None:
            good = True
        del self.rework[i]
        if good:
            sub = self.book.complete_rework(rw, returned=1, key=self.key())
            if sub is None:
                self.give(o, x)
            else:
                self.gate_units[(sub, Source.UNDECIDED)] += 1
        else:
            self.book.complete_rework(rw, scrapped=1, key=self.key(), passed=passed)
            self.lose(x)

    def decide(self, sub: int, source: Source, outcome: Outcome) -> None:
        gate = self.book.submissions[sub].op
        self.gate_units[(sub, source)] -= 1
        d = self.book.apply_disposition(sub, f"d{self.key()}", [Line(outcome, source, 1)])
        if outcome == Outcome.RELEASED:
            self.give(gate, None)
        elif outcome == Outcome.HOLD:
            self.gate_units[(sub, Source.HELD)] += 1
        elif outcome == Outcome.REWORK:
            self.rework.append((d.rework[0], gate, None))

    def spoil_good(self) -> None:
        """A unit that counted as good is found faulty before anybody used it."""
        i = self.r.randrange(len(self.whole))
        o, out = self.whole[i]
        whole = all(x in self.wait[(o, s)] for s, x in zip(self.succ[o], out, strict=True))
        passed = self.elsewhere(o, out[0] if out and o in self.home else None)
        untouched = all(
            x.slots[(o, s)] == self.ratio(o, s)[1] for s, x in zip(self.succ[o], out, strict=True)
        )
        if o in self.gates or not whole or not untouched or passed is None:
            return
        self.book.scrap(self.id, o, 1, key=self.key(), from_good=True, passed=passed)
        del self.whole[i]
        self.done -= o == self.last
        for x in out:
            self.lose(x)

    def step(self) -> None:
        r, x = self.r, self.r.random()
        waiting = [k for k, n in self.gate_units.items() if n]
        if x < 0.12 and self.rework:
            self.finish_rework(r.randrange(len(self.rework)), r.random() < 0.6)
        elif x < 0.35 and waiting:
            sub, source = r.choice(waiting)
            choice = [Outcome.RELEASED] * 5 + [Outcome.REWORK, Outcome.SCRAP]
            self.decide(sub, source, r.choice(choice + [Outcome.HOLD] * (source == Source.UNDECIDED)))
        elif x < 0.42 and self.whole:
            self.spoil_good()
        elif x < 0.47:
            self.replace(r.random() < 0.8)
        else:
            caps = self.b.ceilings()
            open_ops = [
                o.id for o in self.made.ops if caps[o.id] > self.b.intake(o.id) and self.can_make(o.id)
            ]
            if open_ops:
                self.work(r.choice(open_ops), r.choice(["good"] * 6 + ["scrap", "rework"]))

    def replace(self, approve: bool) -> bool:
        named = {e for q in self.book.replacements if q.live for e, _ in q.takes}
        free = [e for e in self.book.entries if e.to == B.SCRAP and e.id not in named]
        if free:
            e = self.r.choice(free)
            q = self.book.request_replacement([e.id], e.qty, requested_by="syn-a", key=self.key())
            self.book.decide_replacement(q, approve, decided_by="syn-b")
        return bool(free)

    def drain(self, less: Collection[Any] = ()) -> None:
        """Finish everything that is still possible, without further loss or permission."""
        going = True
        while going:
            going = False
            while self.rework:
                self.finish_rework(0, good=True)
            for (sub, source), n in list(self.gate_units.items()):
                for _ in range(n):
                    self.decide(sub, source, Outcome.RELEASED)
                    going = True
            for o in self.made.ops:
                while self.work(o.id, "good", less):
                    going = True

    # ---- comparison
    def compare(self) -> None:
        b = self.b
        assert b.finished == self.done, "finished differs from the whole products"
        caps = b.ceilings()
        for e in self.made.deps:
            full = self.ratio(*e)[1]
            stand = sum(1 for x in self.wait[e] if x.slots[e] == full)
            assert b.waiting(e) == stand, f"waiting units differ at {e}"
        for o in self.made.ops:
            most = b.input_limit(o.id) - b.intake(o.id)
            real = min(self.can_make(o.id), caps[o.id] - b.intake(o.id))
            # at the end of a section counts cannot see that different units passed different branches
            assert most == real or (o.id in self.ends and most >= real), f"room differs at {o.id}"


# ------------------------------------------------------------------------------------------- random postings
class Player:
    """Random commands on a whole work order: legal and illegal ones, all kinds, several batches."""

    def __init__(self, made: Made, quantity: int, r: random.Random) -> None:
        self.r, self.made = r, made
        self.book = OrderBook(quantity, RECOMMENDED)
        self.n = 0
        self.accepted: Counter[str] = Counter()
        self.refused: Counter[str] = Counter()
        first = quantity if r.random() < 0.7 else r.randint(1, quantity)
        for q in (first, quantity - first):
            if q:
                self.book.create_batch(q, made.facts)

    def key(self) -> int:
        self.n += 1
        return self.n

    ACTIONS = (
        *["output"] * 9,
        *["submit"] * 5,
        *["decide"] * 6,
        *["scrap"] * 2,
        "station_rework",
        *["rework_done"] * 3,
        *["undo"] * 2,
        "undecide",
        *["replace"] * 3,
        "unreplace",
        "split",
        "merge",
        *["receive"] * 2,
        "unreceive",
        "returned",
    )

    def step(self) -> str | None:
        name = self.r.choice(self.ACTIONS)
        try:
            ran = getattr(self, name)()
        except AleekhanError as exc:
            self.refused[exc.errors[0].code] += 1
            return None
        if ran is False:
            return None
        self.accepted[name] += 1
        return name

    def some(self, *, gate: bool, room: bool = True) -> tuple[Batch, Any]:
        b = self.r.choice(self.book.batches)
        ops = [o for o in b.route.order if (o in b.route.gates) == gate]
        if room and b.merged_into is None and self.r.random() < 0.85:
            ops = [o for o in ops if b.input_limit(o) > b.intake(o)] or ops
        return b, self.r.choice(ops) if ops else b.route.last

    def amount(self, b: Batch, o: Any) -> int:
        most = max(1, b.input_limit(o) - b.intake(o)) if b.merged_into is None else 1
        return self.r.randint(1, most + (self.r.random() < 0.1))

    def output(self) -> None:
        b, o = self.some(gate=False)
        self.book.output(b.id, o, self.amount(b, o), key=self.key())

    def scrap(self) -> None:
        b, o = self.some(gate=False)
        r = self.r
        self.book.scrap(
            b.id, o, r.randint(1, 2), key=self.key(), from_good=r.random() < 0.4, passed=self.passed(b, o)
        )

    def passed(self, b: Batch, o: Any) -> list[Any] | None:
        if self.r.random() < 0.3:
            return None
        out = []
        for edges in b.route.other_branches(o):
            out += [e[1] for e in edges[: self.r.randrange(len(edges))]]
        return out

    def station_rework(self) -> None:
        b, o = self.some(gate=False)
        self.book.station_rework(b.id, o, self.r.randint(1, 2), key=self.key())

    def rework_done(self) -> bool | None:
        work = [w for w in self.book.reworks if w.state in (ReworkState.OPEN, ReworkState.IN_PROGRESS)]
        if not work:
            return False
        w = self.r.choice(work)
        if self.r.random() < 0.2:
            self.book.start_rework(w.id)
            return None
        lost = self.r.randint(0, w.open_qty) if self.r.random() < 0.4 else 0
        back = self.r.randint(0, w.open_qty - lost)
        where = self.passed(self.book.batches[w.batch], w.op)
        self.book.complete_rework(w.id, returned=back, scrapped=lost, key=self.key(), passed=where)
        return None

    def submit(self) -> None:
        b, o = self.some(gate=True)
        self.book.submit(b.id, o, self.amount(b, o), key=self.key())

    def decide(self) -> bool | None:
        subs = [
            s
            for s in self.book.submissions
            if sum(self.book.parts_of(s.id)[x] for x in (B.QC_UNDECIDED, B.QC_HELD))
        ]
        if not subs:
            return False
        s = self.r.choice(subs)
        parts = self.book.parts_of(s.id)
        lines = []
        for source, x in ((Source.UNDECIDED, B.QC_UNDECIDED), (Source.HELD, B.QC_HELD)):
            left = parts[x]
            for outcome in self.r.sample([Outcome.RELEASED] * 3 + list(Outcome), 2):
                if left and not (source == Source.HELD and outcome == Outcome.HOLD):
                    q = self.r.randint(1, left)
                    left -= q
                    lines.append(Line(outcome, source, q))
        self.book.apply_disposition(s.id, f"d{self.key()}", lines)
        return None

    def undecide(self) -> bool | None:
        if not self.book.dispositions:
            return False
        d = self.r.choice(list(self.book.dispositions))
        self.book.reverse_disposition(d, f"x{self.key()}", "synthetic")
        return None

    def undo(self) -> bool | None:
        if not self.book.entries:
            return False
        recent = self.book.entries[-12:] if self.r.random() < 0.7 else self.book.entries
        self.book.reverse_entry(self.r.choice(recent).id, key=self.key())
        return None

    def replace(self) -> bool | None:
        scrap = [e for e in self.book.entries if e.to == B.SCRAP and e.id not in self.book.reversed]
        if not scrap:
            return False
        e = self.r.choice(scrap)
        q = self.book.request_replacement(
            [e.id], self.r.randint(1, e.qty), requested_by="syn-a", key=self.key()
        )
        if self.r.random() < 0.9:
            self.book.decide_replacement(q, self.r.random() < 0.9, decided_by="syn-b")
        return None

    def unreplace(self) -> bool | None:
        if not self.book.replacements:
            return False
        q = self.r.choice(self.book.replacements)
        if q.state == RequestState.REQUESTED:
            self.book.decide_replacement(q.id, False, decided_by="syn-b")
        else:
            self.book.cancel_replacement(q.id)
        return None

    def split(self) -> None:
        b = self.r.choice(self.book.batches)
        done: set[Any] = set()
        for o in b.route.order:
            if set(b.route.pred[o]) <= done and self.r.random() < 0.7:
                done.add(o)
        self.book.split(b.id, self.r.randint(1, max(1, b.planned // 2)), done, key=self.key())

    def merge(self) -> bool | None:
        if len(self.book.batches) < 2:
            return False
        a, b = self.r.sample(self.book.batches, 2)
        self.book.merge(a.id, [b.id], key=self.key())
        return None

    def receive(self) -> bool | None:
        ds = [
            d
            for d in self.book.dispositions.values()
            if self.book.submissions[d.submission].is_final_gate
            and any(x.outcome == Outcome.RELEASED for x in d.lines)
        ]
        if not ds:
            return False
        d = self.r.choice(ds)
        batch = self.book.submissions[d.submission].batch
        n = self.r.randint(1, max(1, self.book.receivable(batch)))
        self.book.receive(f"r{self.key()}", batch, d.submission, d.id, "syn-release", n)
        return None

    def unreceive(self) -> bool | None:
        if not self.book.receipts:
            return False
        rec = self.r.choice(list(self.book.receipts))
        self.book.reverse_receipt(rec, f"y{self.key()}", "synthetic")
        return None

    def returned(self) -> bool | None:
        got = [b for b in self.book.batches if self.book.net_received(b.id)]
        if not got:
            return False
        b = self.r.choice(got)
        total = self.r.randint(1, 3)
        self.book.open_returned_goods(
            self.r.choice([SourceKind.CUSTOMER_RETURN, SourceKind.STORE_BLOCKED]),
            f"src{self.r.randint(0, 5)}",
            b.id,
            self.r.choice([Outcome.REWORK, Outcome.SCRAP]),
            returned_qty=total,
            qty=self.r.randint(1, total),
            key=self.key(),
        )
        return None

    # ---- to the end: is the plan still reachable and can the order close?
    def finish(self) -> None:
        book = self.book
        for q in live_requests(book, RequestState.REQUESTED):
            book.decide_replacement(q.id, False, decided_by="syn-b")
        used = Counter({i: 0 for i in range(len(book.entries))})
        for q in live_requests(book):
            used.update(dict(q.takes))
        for e in list(book.entries):
            open_units = e.qty - used[e.id]
            if e.kind in (Kind.SCRAP, Kind.REWORK_SCRAP, Kind.QC_SCRAP) and e.id not in book.reversed:
                if open_units and book.batches[e.batch].kind == BatchKind.STANDARD:
                    q2 = book.request_replacement([e.id], open_units, requested_by="syn-a", key=self.key())
                    book.decide_replacement(q2, True, decided_by="syn-b")
        going = True
        while going:
            going = False
            for w in list(book.reworks):
                if w.state in (ReworkState.OPEN, ReworkState.IN_PROGRESS):
                    book.complete_rework(w.id, returned=w.open_qty, key=self.key())
                    going = True
            for s in list(book.submissions):
                parts = book.parts_of(s.id)
                lines = [
                    Line(Outcome.RELEASED, src, parts[x])
                    for src, x in ((Source.UNDECIDED, B.QC_UNDECIDED), (Source.HELD, B.QC_HELD))
                    if parts[x]
                ]
                if lines:
                    book.apply_disposition(s.id, f"d{self.key()}", lines)
                    going = True
            for i in range(len(book.batches)):
                b = book.batches[i]
                if b.merged_into is not None or b.kind != BatchKind.STANDARD:
                    continue
                for o in b.route.order:
                    q3 = b.input_limit(o) - b.intake(o)
                    if q3 > 0:
                        (book.submit if o in b.route.gates else book.output)(b.id, o, q3, key=self.key())
                        going = True

    def receive_all(self) -> None:
        for d in list(self.book.dispositions.values()):
            s = self.book.submissions[d.submission]
            if s.is_final_gate and d.id not in self.book.disposition_reversals:
                free = sum(x.qty for x in d.lines if x.outcome == Outcome.RELEASED)
                n = min(
                    free - self.book.net_received(s.batch, disposition=d.id), self.book.receivable(s.batch)
                )
                if n > 0:
                    self.book.receive(f"r{self.key()}", s.batch, s.id, d.id, "syn-release", n)
