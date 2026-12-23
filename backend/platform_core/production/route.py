"""Route graph of one batch: multipliers, predecessors, shared-unit sections and the release checks.

**What an edge means.** ``p -> s``: the units that leave ``p`` go on into ``s``. ``m`` = units of an
operation per output unit (BOM path quantity of its part; 1 for a kit, a set and the output unit). ``m(p) = n
x m(s)`` builds ``n`` pieces into one, ``m(s) = n x m(p)`` cuts one unit into ``n`` pieces. Any other ratio
is refused.

**When do two parallel operations work on one physical unit?** (REV-0915, REV-0941 to 0943) What flows into an
operation stays in its unit, whatever part the operation names. So:

* a common earlier operation that made or joined something: **one unit**. A loss on one branch is a loss for
  all of them;
* only a common *kit* before them (material: an operation that names no part, before any work on a part):
  **separate pieces** when they hold different parts;
* no common operation: separate pieces.

**Separate pieces are confirmed by a person.** A part that came in ready made can be worked on by both, and an
operation that names no part may have cut it: the graph looks the same, and the losses would be counted apart
and too high. So the releasing person confirms every separation the count uses (:mod:`.separate`: parallel
branches, and several pieces of one product at one operation). Without exactly these pairs the release is
refused (:func:`check_release_confirmed`, ``SEPARATE_PIECES_NOT_CONFIRMED``); so is a batch whose choices need
another one. Who cannot confirm a pair lets engineering name the same part, or the assembly, on both sides:
then they count as one unit.

What is not certain counts as one unit. That is the lower reading, so no unit is counted
that does not exist; the release warns and names the operations (``COUNTED_AS_ONE_UNIT``).

One unit in parallel must be a **section**: one fork, two or more plain chains with the same multiplier, one
join. A loss inside it names where the unit stood on every other branch; it is *withdrawn* there
(:meth:`Route.allowance`, ``book``). Everything else of this kind is refused, and so is work on one of several
pieces of a unit (``m`` rises after something was made): losing two pieces is one or two units.

A route ends in exactly one operation: with several, counts cannot tell how many units passed *all*.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from itertools import combinations, islice, pairwise, product
from math import prod
from typing import Final

from platform_core.engine.errors import AleekhanError, FieldError

from .refusals import R7, reason_of, refuse
from .separate import Pair, SeparateLine, Separations, in_id_order, separate_lines

type OpId = Hashable
type NodeId = Hashable
type Edge = tuple[OpId, OpId]
type After = Callable[[OpId, OpId], bool]

NOT_IN_GRAPH: Final = frozenset({"SETUP"})  # time only, no pieces (P07-C-23); WAIT is passed with its pieces


class Decision(StrEnum):
    EXECUTE = "EXECUTE"
    SKIP = "SKIP"


class Warning7(StrEnum):
    """Shown for confirmation when a work order is released; never a refusal."""

    LEFT_RIGHT_NOT_SEPARATE = "LEFT_RIGHT_NOT_SEPARATE"  # a pair counted over one part with an even quantity
    COUNTED_AS_ONE_UNIT = "COUNTED_AS_ONE_UNIT"  # parallel operations; right or too low, never too high
    PART_WITHOUT_OPERATION = "PART_WITHOUT_OPERATION"  # parts no operation names: bought in, forgotten?
    OPERATION_WITHOUT_PART = "OPERATION_WITHOUT_PART"  # the unit was derived (``units``): is that so?


class UnitKind(StrEnum):
    """What an operation that names no part counts, derived from its place in the route."""

    KIT = "KIT"  # before any work on parts: the material of one output unit, nothing is made of it yet
    PART = "PART"  # the part of the operation before it (WAIT, or a single part is all there is so far)
    SET = "SET"  # what was made so far for one output unit, while other parts are still missing
    PRODUCT = "PRODUCT"  # the output unit


@dataclass(frozen=True)
class OpFacts:
    """One operation of the pinned OPC revision."""

    id: OpId
    kind: str = "MANUAL"
    node: NodeId | None = None
    gate: bool = False
    optional: bool = False
    group: str = ""


@dataclass(frozen=True)
class NodeFacts:
    """One BOM node; ``path_qty`` per output unit (``engineering.bom_aggregate.path_quantities``)."""

    id: NodeId
    parent: NodeId | None
    path_qty: Decimal
    cut_qty: Decimal | None = None  # PART.cut_qty_per_unit of the production sheet


@dataclass(frozen=True)
class RouteFacts:
    ops: tuple[OpFacts, ...]
    deps: tuple[Edge, ...]
    nodes: tuple[NodeFacts, ...] = ()


@dataclass(frozen=True)
class Section:
    """Parallel chains on the same physical units between ``fork`` and ``join``."""

    fork: OpId
    join: OpId
    branches: tuple[tuple[OpId, ...], ...]

    def edges(self, branch: int) -> tuple[Edge, ...]:
        path = (self.fork, *self.branches[branch], self.join)
        return tuple(pairwise(path))


def ceil_div(a: int, b: int) -> int:
    return -(-a // b)


@dataclass(frozen=True)
class Route:
    order: tuple[OpId, ...]  # topological
    m: Mapping[OpId, int]
    pred: Mapping[OpId, tuple[OpId, ...]]  # direct, without edges that a longer path already implies
    succ: Mapping[OpId, tuple[OpId, ...]]
    gates: frozenset[OpId]
    final: OpId
    last: OpId
    sections: tuple[Section, ...] = ()
    place: Mapping[OpId, tuple[Section, int]] = field(default_factory=dict)
    units: Mapping[OpId, UnitKind] = field(default_factory=dict)  # operations that name no part
    assumed: tuple[OpId, ...] = ()  # operations of sections that count as one unit without a statement
    apart: tuple[Pair, ...] = ()  # parallel operations counted as working on separate pieces

    @property
    def several(self) -> tuple[OpId, ...]:
        """Operations that work on several pieces of one output unit."""
        return tuple(o for o in self.order if self.m[o] > 1)

    def edges(self) -> Iterable[Edge]:
        return ((p, s) for s in self.order for p in self.pred[s])

    def other_branches(self, op: OpId) -> tuple[tuple[Edge, ...], ...]:
        """The edges of every other branch of the section ``op`` lies in; empty outside a section."""
        if op not in self.place:
            return ()
        section, mine = self.place[op]
        return tuple(section.edges(i) for i in range(len(section.branches)) if i != mine)

    def allowance(self, replaced: Mapping[OpId, int], withdrawn: Mapping[Edge, int]) -> dict[OpId, int]:
        """``allowance(o)`` = extra intake after approved replacements, one backward pass over the cumulative
        totals: ``K(o) + max over direct successors s of (ceil(allowance(s) x m(o) / m(s)) + Kw(o -> s))``.
        ``replaced`` = K, replaced losses that o itself took in; ``withdrawn`` = Kw, replaced units that stood
        between o and s when a parallel operation lost them."""
        out: dict[OpId, int] = dict.fromkeys(self.order, 0)
        if not any(replaced.values()) and not any(withdrawn.values()):
            return out
        for o in reversed(self.order):
            needs = [ceil_div(out[s] * self.m[o], self.m[s]) + withdrawn.get((o, s), 0) for s in self.succ[o]]
            out[o] = replaced.get(o, 0) + max(needs, default=0)
        return out

    def behind(self, op: OpId) -> frozenset[OpId]:
        """Every operation after ``op``."""
        out: set[OpId] = set()
        for o in self.order:
            if any(p == op or p in out for p in self.pred[o]):
                out.add(o)
        return frozenset(out)

    def from_final_gate(self) -> frozenset[OpId]:
        """The final gate and everything after it."""
        return self.behind(self.final) | {self.final}


def _stop(reason: R7, ops: Iterable[object], detail: str) -> None:
    """Refuse and name every operation concerned (nothing to refuse when the list is empty)."""
    names = [f"operation:{o}" for o in ops]
    if names:
        extra = tuple(FieldError(n, reason.value) for n in names[1:])
        refuse(reason, field=names[0], detail=detail, extra=extra)


def _performed(facts: RouteFacts, decisions: Mapping[OpId, Decision]) -> list[OpFacts]:
    by_id = {o.id: o for o in facts.ops}
    if len(by_id) != len(facts.ops):
        refuse(R7.INVALID, field="operations", detail="an operation is listed twice")
    if set(decisions) - set(by_id):
        refuse(R7.INVALID, field="decisions")
    fixed = [o for o in decisions if not by_id[o].optional and not by_id[o].group]
    _stop(R7.OPERATION_NOT_OPTIONAL, fixed, "only an optional or alternative operation is decided")
    skipped = {o for o, d in decisions.items() if d == Decision.SKIP}
    groups: dict[str, list[OpFacts]] = {}
    for op in facts.ops:
        if op.group:
            groups.setdefault(op.group, []).append(op)
    for members in groups.values():
        chosen = [o.id for o in members if decisions.get(o.id) == Decision.EXECUTE]
        left_out = all(o.optional and o.id in skipped for o in members)
        if len(chosen) != 1 and not left_out:
            _stop(R7.ALTERNATIVE_NOT_CHOSEN, [o.id for o in members], "choose exactly one of the group")
        skipped |= {o.id for o in members} - set(chosen)
    return [o for o in facts.ops if o.id not in skipped and o.kind not in NOT_IN_GRAPH]


def _bypass(facts: RouteFacts, keep: set[OpId]) -> dict[OpId, set[OpId]]:
    """Successors after the operations outside ``keep`` are taken out: predecessors feed the successors."""
    ids = {o.id for o in facts.ops}
    succ: dict[OpId, set[OpId]] = {o: set() for o in ids}
    for p, s in facts.deps:
        if p not in ids or s not in ids or p == s:
            refuse(R7.INVALID, field="dependencies")
        succ[p].add(s)
    for gone in ids - keep:
        behind = succ.pop(gone)
        for targets in succ.values():
            if gone in targets:
                targets.discard(gone)
                targets |= behind
    return succ


def _topological(ids: Sequence[OpId], succ: Mapping[OpId, set[OpId]]) -> tuple[OpId, ...]:
    open_preds = {o: 0 for o in ids}
    for targets in succ.values():
        for s in targets:
            open_preds[s] += 1
    ready = [o for o in ids if open_preds[o] == 0]
    out: list[OpId] = []
    while ready:
        o = ready.pop(0)
        out.append(o)
        for s in ids:  # input order keeps the result deterministic
            if s in succ[o]:
                open_preds[s] -= 1
                if open_preds[s] == 0:
                    ready.append(s)
    if len(out) != len(ids):
        refuse(R7.INVALID, field="dependencies", detail="the operations form a cycle")
    return tuple(out)


class _Parts:
    """The BOM tree as far as the route needs it. No part = the output unit = the root."""

    def __init__(self, nodes: Iterable[NodeFacts]) -> None:
        self.by_id = {n.id: n for n in nodes}
        roots = [n.id for n in self.by_id.values() if n.parent is None]
        if len(roots) > 1:
            refuse(R7.INVALID, field="nodes", detail="a BOM has one root")
        self.root = roots[0] if roots else None
        self.bit = {n: 1 << i for i, n in enumerate(self.by_id)} or {None: 1}
        self.all = (1 << len(self.bit)) - 1

    def of(self, op: OpFacts) -> NodeId | None:
        if op.node is not None and op.node not in self.by_id:
            refuse(R7.INVALID, field=f"operation:{op.id}", detail="unknown BOM node")
        return self.root if op.node is None else op.node

    def multiplier(self, op: OpFacts) -> int:
        if op.node is None:
            return 1
        q = self.by_id[op.node].path_qty
        if q <= 0 or q != q.to_integral_value():
            _stop(R7.NODE_QUANTITY_NOT_COUNTABLE, [op.id], "a counted part needs a whole quantity")
        return int(q)

    def contains(self, outer: NodeId | None, inner: NodeId | None) -> bool:
        """``inner`` is ``outer`` or a part of it."""
        seen = 0
        while inner != outer:
            if inner is None or seen > len(self.by_id):
                return False
            inner, seen = self.by_id[inner].parent, seen + 1
        return True

    def inside(self, node: NodeId | None) -> int:
        """The part and everything in it, as a bit set."""
        return sum(b for n, b in self.bit.items() if self.contains(node, n))


def build_route(facts: RouteFacts, decisions: Mapping[OpId, Decision] | None = None) -> Route:
    """The countable route after skipped operations are taken out. Refused when it cannot be counted
    exactly."""
    ops = _performed(facts, decisions or {})
    if not ops:
        refuse(R7.INVALID, field="operations", detail="a route needs an operation")
    parts = _Parts(facts.nodes)
    by_id = {o.id: o for o in ops}
    node = {o.id: parts.of(o) for o in ops}
    m = {o.id: parts.multiplier(o) for o in ops}
    full = _bypass(facts, set(by_id))
    order = _topological([o.id for o in ops], full)
    bit = {o: 1 << i for i, o in enumerate(order)}
    behind: dict[OpId, int] = {}  # everything after an operation, as a bit set
    for o in reversed(order):
        behind[o] = 0
        for s in full[o]:
            behind[o] |= bit[s] | behind[s]
    # an edge that a longer path already implies adds nothing to the edge rule nor to the allowance
    succ = {
        o: tuple(s for s in order if s in full[o] and not any(behind[x] & bit[s] for x in full[o] if x != s))
        for o in order
    }
    pred = {o: tuple(p for p in order if o in succ[p]) for o in order}

    def after(a: OpId, b: OpId) -> bool:
        return bool(behind[a] & bit[b])

    final = _final_gate(ops, order, m, node, parts, after)
    sinks = [o for o in order if not succ[o]]
    _stop(
        R7.FINAL_GATE_UNCLEAR,
        [o for o in sinks if o != final and not after(final, o)],
        "a last operation comes after the final gate",
    )
    if len(sinks) > 1:
        _stop(R7.LAST_OPERATION_UNCLEAR, sinks, "several last operations: put them in order or join them")
    u = _units(order, by_id, pred, behind, m, parts, final)
    m = {o: u[o].m for o in order}
    for p in order:
        for s in succ[p]:
            if m[p] % m[s] and m[s] % m[p]:
                _stop(R7.PART_RATIO_NOT_WHOLE, [p, s], "one quantity is a whole multiple of the other")
    _stop(R7.OPERATION_ON_BUILT_IN_PART, _work_on_pieces(u, succ), _PIECES)
    shared, apart = _parallel_pairs(order, u, behind, parts)
    gates = frozenset(o.id for o in ops if o.gate)
    sections = _sections(order, m, pred, succ, gates, shared, after)
    place = {o: (sec, i) for sec in sections for i, br in enumerate(sec.branches) for o in br}
    for (a, b), certain in shared.items():
        if a in place and b in place and place[a][0] is place[b][0] and place[a][1] != place[b][1]:
            continue
        if certain:
            _stop(R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED, [a, b], _GROUPS)
        _stop(R7.OPERATION_UNIT_UNCLEAR, [a, b], _JOIN)
    assumed: dict[OpId, None] = {}
    for sec in sections:
        inner = [o for br in sec.branches for o in br]
        nodes = {u[o].node for o in inner}
        over = u[sec.fork].node
        inside = over is not None and all(parts.contains(over, n) for n in nodes)
        stated = None not in nodes and (len(nodes) == 1 or inside)
        if not stated:
            assumed.update(dict.fromkeys(inner))
    units = {o: k for o in order if (k := u[o].kind) is not None}
    return Route(order, m, pred, succ, gates, final, sinks[0], sections, place, units, tuple(assumed), apart)


_PIECES: Final = (
    "several pieces of one unit: name the assembly when they are already fixed to it; when the earlier "
    "operation is only material that is cut into them, it names no part"
)
_JOIN: Final = (
    "one unit or separate pieces? Name the part each operation works on; when it is one piece, the same "
    "part (or the assembly) on both, and one joining operation behind them"
)
_GROUPS: Final = (
    "parallel work on the same unit needs one common operation directly before it and one joining "
    "operation behind it: add one when it is missing (for example the check of the part). When two "
    "parallel groups follow each other, put a joining step (for example a check) between them, or put the "
    "operations in order"
)
_STARTS: Final = (
    "two starts on one part: when both work on the same piece, let one common operation (for example the "
    "check of that part) come before both and name the part on it, or put them in order; otherwise name "
    "different parts"
)


@dataclass(frozen=True)
class _Unit:
    """What one operation works on. ``node``: the part named by engineering, or kept by a WAIT; ``None``: a
    kit or what was made so far. ``holds``: every part that came into it, as a bit set (for a kit 0;
    everything when it is not known; the product without what is worked on beside it)."""

    node: NodeId | None
    m: int
    holds: int
    kind: UnitKind | None = None  # None: engineering named the part


def _units(
    order: Sequence[OpId],
    by_id: Mapping[OpId, OpFacts],
    pred: Mapping[OpId, tuple[OpId, ...]],
    behind: Mapping[OpId, int],
    stated: Mapping[OpId, int],
    parts: _Parts,
    final: OpId,
) -> dict[OpId, _Unit]:
    """The unit of every operation. Without a named part, in this order:

    1. the final gate, and everything after it or after an operation that names the whole product: the
       output unit;
    2. a WAIT takes the unit of the operations before it when they all work on one part;
    3. no work on a part before it, but after it (and before the final gate): a kit;
    4. what was made so far for one output unit; the output unit when no part is missing."""
    bit = {o: 1 << i for i, o in enumerate(order)}
    # work on parts that lead to the final gate; a box used at packing says nothing about the product
    named = sum(bit[o] for o in order if by_id[o].node not in (None, parts.root) and behind[o] & bit[final])
    exists = [final, *(o for o in order if by_id[o].node == parts.root and parts.root is not None)]
    out: dict[OpId, _Unit] = {}
    for o in order:
        op, first = by_id[o], [out[p] for p in pred[o]]
        came = 0
        for x in first:
            came |= x.holds
        material = not first or any(x.kind == UnitKind.KIT for x in first)
        if op.node is not None:
            own = parts.inside(op.node) if material else parts.bit[op.node]  # an assembly out of a kit
            out[o] = _Unit(op.node, stated[o], came | own)
            continue
        if o == final or any(behind[e] & bit[o] for e in exists):
            past = sum(bit[p] for p in order if behind[p] & bit[o])
            aside = 0  # parts that only come in later, for example a box at packing
            for other in order:
                if by_id[other].node not in (None, parts.root) and not (past | behind[o]) & bit[other]:
                    aside |= parts.inside(by_id[other].node)
            out[o] = _Unit(parts.root, 1, parts.all & ~(aside & ~came), UnitKind.PRODUCT)
            continue
        before = sum(bit[p] for p in order if behind[p] & bit[o]) & named
        later = behind[o] & named
        if later and not before:
            out[o] = _Unit(None, 1, 0, UnitKind.KIT)
        elif op.kind == "WAIT" and first and len({x.node for x in first}) == 1 and first[0].node is not None:
            out[o] = _Unit(first[0].node, first[0].m, came, UnitKind.PART)
        else:
            missing = later or named & ~before
            kind = UnitKind.SET if missing else UnitKind.PRODUCT
            out[o] = _Unit(None, 1, parts.all if material else came, kind)
    return out


def _work_on_pieces(
    units: Mapping[OpId, _Unit], succ: Mapping[OpId, tuple[OpId, ...]]
) -> tuple[OpId, OpId] | tuple[()]:
    """The first operation that works on one of several pieces of a unit, and the one that made the unit."""
    for p, targets in succ.items():
        for s in targets:
            if units[s].m > units[p].m and units[p].kind != UnitKind.KIT:
                return s, p
    return ()


def _final_gate(
    ops: Sequence[OpFacts],
    order: Sequence[OpId],
    m: Mapping[OpId, int],
    node: Mapping[OpId, NodeId | None],
    parts: _Parts,
    after: After,
) -> OpId:
    gates = [o for o in ops if o.gate]
    ends = [g for g in gates if not any(after(g.id, h.id) for h in gates)]
    if len(ends) != 1:
        _stop(R7.FINAL_GATE_UNCLEAR, [g.id for g in ends] or [order[-1]], "exactly one final quality gate")
    g = ends[0]
    if g.optional or g.group or m[g.id] != 1 or node[g.id] != parts.root:
        _stop(R7.FINAL_GATE_UNCLEAR, [g.id], "the final gate is fixed and counts output units")
    return g.id


def _parallel_pairs(
    order: Sequence[OpId],
    units: Mapping[OpId, _Unit],
    behind: Mapping[OpId, int],
    parts: _Parts,
) -> tuple[dict[Pair, bool], tuple[Pair, ...]]:
    """Pairs of parallel operations: those that count as one physical unit (True when they certainly share
    something made before, or name the same part; False when it is not stated), and those that count as
    working on separate pieces."""
    u = [units[o] for o in order]
    before = [sum(1 << j for j, c in enumerate(order) if behind[c] >> i & 1) for i in range(len(order))]
    made = sum(1 << j for j, x in enumerate(u) if x.kind != UnitKind.KIT)

    def holds(i: int, other: int) -> int:
        """The parts of operation i; for a kit those named after it, but not after ``other``."""
        if u[i].kind != UnitKind.KIT:
            return u[i].holds
        own = behind[order[i]] & ~behind[order[other]]
        out = 0
        for j, x in enumerate(u):
            if own >> j & 1 and x.node not in (None, parts.root):
                out |= x.holds
        return out

    shared: dict[Pair, bool] = {}
    apart: list[Pair] = []
    for i, a in enumerate(order):
        for j in range(i + 1, len(order)):
            b = order[j]
            if behind[a] >> j & 1:  # topological order: b is never before a
                continue
            common = before[i] & before[j]
            if common & made:
                shared[(a, b)] = True
                continue
            one, two = holds(i, j), holds(j, i)
            if not common and (one & two or not (one or two)):  # they never were one unit before
                _stop(R7.OPERATION_UNIT_UNCLEAR, [a, b], _STARTS)
            if common and (one & two or not (one and two)):
                shared[(a, b)] = u[i].node is not None and u[i].node == u[j].node
            else:
                apart.append((a, b))
    return shared, tuple(apart)


def _sections(
    order: Sequence[OpId],
    m: Mapping[OpId, int],
    pred: Mapping[OpId, tuple[OpId, ...]],
    succ: Mapping[OpId, tuple[OpId, ...]],
    gates: frozenset[OpId],
    shared: Collection[tuple[OpId, OpId]],
    after: After,
) -> tuple[Section, ...]:
    """Every fork whose branches share a unit and have the countable shape. What is left out is refused
    later."""
    pairs = set(shared)
    out: list[Section] = []
    for fork in order:
        group: list[OpId] = []
        for s in succ[fork]:
            if any((s, t) in pairs or (t, s) in pairs for t in succ[fork]):
                group.append(s)
        if len(group) < 2 or any(m[s] != m[fork] for s in group):
            continue
        branches: list[tuple[OpId, ...]] = []
        joins: set[OpId] = set()
        for start in group:
            chain = [start]
            others = [t for t in group if t != start]
            while len(succ[chain[-1]]) == 1:
                nxt = succ[chain[-1]][0]
                if any(after(t, nxt) for t in others):
                    joins.add(nxt)
                    break
                chain.append(nxt)
            else:
                joins |= {None, start}  # a branch that forks again: no single join
            branches.append(tuple(chain))
        inner = [o for br in branches for o in br]
        one_unit = all(
            (a, b) in pairs or (b, a) in pairs
            for i, br in enumerate(branches)
            for a in br
            for other in branches[i + 1 :]
            for b in other
        )
        plain = one_unit and not gates & set(inner) and all(m[o] == m[fork] for o in inner)
        if len(joins) == 1 and plain:
            out.append(Section(fork, joins.pop(), tuple(branches)))
    return tuple(out)


type Choice = Mapping[OpId, Decision]
MAX_CHOICES: Final = 64  # skip combinations tried at release; technical bound, no factory value


@dataclass(frozen=True)
class RefusedChoice:
    """A permitted choice of a batch that has no countable route."""

    decisions: Choice
    reason: str
    operations: tuple[str, ...]  # ``operation:<id>`` as in the refusal


@dataclass(frozen=True)
class ReleaseCheck:
    """Result of :func:`check_release`: what the releasing person confirms."""

    multipliers: Mapping[OpId, int]
    sections: tuple[Section, ...]
    warnings: tuple[tuple[Warning7, tuple[Hashable, ...]], ...]
    units: Mapping[OpId, UnitKind] = field(default_factory=dict)  # derived units, to be confirmed
    refused_choices: tuple[RefusedChoice, ...] = ()  # a batch may not choose these
    all_choices_tried: bool = True  # False: more combinations than ``MAX_CHOICES``
    separate: tuple[SeparateLine, ...] = ()  # to be confirmed at release, over all choices tried

    @property
    def pairs(self) -> tuple[Pair, ...]:
        """What is confirmed and stored, the smaller id first."""
        return tuple(x.pair for x in self.separate)


def _choices(facts: RouteFacts) -> list[dict[OpId, Decision]]:
    """Every alternative at least once, the other groups at their first member, nothing optional skipped."""
    groups: dict[str, list[OpId]] = {}
    for o in facts.ops:
        if o.group:
            groups.setdefault(o.group, []).append(o.id)
    first = {members[0]: Decision.EXECUTE for members in groups.values()}
    out = [first]
    for members in groups.values():
        for other in members[1:]:
            out.append({**{k: v for k, v in first.items() if k != members[0]}, other: Decision.EXECUTE})
    return out


def _skips(facts: RouteFacts) -> tuple[list[dict[OpId, Decision]], bool]:
    """Every combination of alternatives and skipped operations while there are at most ``MAX_CHOICES``.
    Otherwise the first ``MAX_CHOICES`` in this order: one skipped, all skipped, two skipped, three ..., with
    the first alternatives. The second value says whether every combination is in the list."""
    single = [o.id for o in facts.ops if o.optional and not o.group]
    groups: dict[str, list[OpFacts]] = {}
    for o in facts.ops:
        if o.group:
            groups.setdefault(o.group, []).append(o)
    slots: list[list[dict[OpId, Decision]]] = [[{}, {o: Decision.SKIP}] for o in single]
    for members in groups.values():
        slot = [{o.id: Decision.EXECUTE} for o in members]
        if all(o.optional for o in members):
            slot.append({o.id: Decision.SKIP for o in members})
        slots.append(slot)
    if prod(len(x) for x in slots) <= MAX_CHOICES:
        return [{k: v for part in combo for k, v in part.items()} for combo in product(*slots)], True
    base = [x[0] for x in slots]
    can_skip = [i for i, x in enumerate(slots) if Decision.SKIP in x[-1].values()]
    sizes = [n for n in (1, len(can_skip), *range(2, len(can_skip))) if n]
    picks = islice((c for n in sizes for c in combinations(can_skip, n)), MAX_CHOICES)
    out = []
    for pick in picks:
        chosen = [slots[i][-1] if i in pick else part for i, part in enumerate(base)]
        out.append({k: v for part in chosen for k, v in part.items()})
    return out, False


def check_release(facts: RouteFacts, *, uom: str) -> ReleaseCheck:
    """The route and quantity checks of ``releaseWorkOrder``; raises the first refusal of a route in which
    nothing optional is skipped. Choices with skipped operations that cannot be counted are reported
    (``refused_choices``): the work order may be released, a batch that chooses one is refused."""
    for n in facts.nodes:
        if n.cut_qty is not None and n.cut_qty != n.path_qty:
            refuse(R7.CUT_QTY_MISMATCH, field=f"node:{n.id}", detail="BOM and cut quantity differ")
    for c in _choices(facts):
        build_route(facts, c)
    routes, failed, complete, found = _all_routes(facts)
    by_id = {o.id: o for o in facts.ops}
    multipliers = {o: q for r in reversed(routes) for o, q in r.m.items()}
    warnings: list[tuple[Warning7, tuple[Hashable, ...]]] = []
    if uom == "PAIR":
        even = {
            by_id[o].node: None for o, q in multipliers.items() if q % 2 == 0 and by_id[o].node is not None
        }
        if even:
            warnings.append((Warning7.LEFT_RIGHT_NOT_SEPARATE, tuple(even)))
    units = {o: k for r in reversed(routes) for o, k in r.units.items()}
    loose = {
        o: None
        for r in routes
        for o, k in r.units.items()
        if k in (UnitKind.KIT, UnitKind.SET)
        or not r.pred[o]
        or (k == UnitKind.PART and by_id[o].kind != "WAIT")
    }
    if loose:
        warnings.append((Warning7.OPERATION_WITHOUT_PART, tuple(loose)))
    if assumed := dict.fromkeys(o for r in routes for o in r.assumed):
        warnings.append((Warning7.COUNTED_AS_ONE_UNIT, tuple(assumed)))
    if unnamed := _without_operation(facts):
        warnings.append((Warning7.PART_WITHOUT_OPERATION, unnamed))
    return ReleaseCheck(
        multipliers, routes[0].sections, tuple(warnings), units, failed, complete, found.lines
    )


def _without_operation(facts: RouteFacts) -> tuple[NodeId, ...]:
    """Parts of the BOM that no operation names, neither themselves nor by an assembly they belong to."""
    parts = _Parts(facts.nodes)
    named = {o.node for o in facts.ops} - {None, parts.root}
    above = {n.parent for n in facts.nodes}
    return tuple(
        n.id
        for n in facts.nodes
        if n.id not in above and n.id != parts.root and not any(parts.contains(x, n.id) for x in named)
    )


@lru_cache(maxsize=16)
def _all_routes(facts: RouteFacts) -> tuple[tuple[Route, ...], tuple[RefusedChoice, ...], bool, Separations]:
    """The routes of every choice tried, what was refused, and every separation they use."""
    routes: list[Route] = []
    failed: list[RefusedChoice] = []
    first = _choices(facts)
    skips, complete = _skips(facts)
    for i, choice in enumerate([*first, *skips]):
        try:
            routes.append(build_route(facts, choice))
        except AleekhanError as exc:
            if i >= len(first):
                names = tuple(e.field for e in exc.errors)
                failed.append(RefusedChoice(choice, reason_of(exc), names))
    ids = {o.id for o in facts.ops if o.kind not in NOT_IN_GRAPH}
    succ = _bypass(facts, ids)
    order = _topological([o.id for o in facts.ops if o.id in ids], succ)
    found = separate_lines(
        order, succ, {p for r in routes for p in r.apart}, {o for r in routes for o in r.several}
    )
    return tuple(routes), tuple(failed), complete, found


_SEPARATE: Final = (
    "confirm exactly the listed pairs: the two sides never work on the same physical piece, and several "
    "pieces of one product are loose until they are put together. If that is not true, name the same "
    "part, or the assembly, on both sides, or put the operations in order"
)


def _stop_pairs(pairs: Iterable[Pair]) -> None:
    names = [f"pair:{a}:{b}" for a, b in pairs]
    if names:
        extra = tuple(FieldError(n, R7.SEPARATE_PIECES_NOT_CONFIRMED.value) for n in names[1:])
        refuse(R7.SEPARATE_PIECES_NOT_CONFIRMED, field=names[0], detail=_SEPARATE, extra=extra)


def check_release_confirmed(facts: RouteFacts, *, uom: str, confirmed_pairs: Iterable[Pair]) -> ReleaseCheck:
    """:func:`check_release` for the release command itself: ``confirmed_pairs`` are exactly the derived ones,
    in any order. Every pair that is missing or too many is named."""
    found = check_release(facts, uom=uom)
    confirmed = tuple(dict.fromkeys(in_id_order(*p) for p in confirmed_pairs))
    missing = [p for p in found.pairs if p not in confirmed]
    _stop_pairs([*missing, *(p for p in confirmed if p not in found.pairs)])
    return found


def require_separate_pieces(facts: RouteFacts, route: Route, confirmed_pairs: Collection[Pair]) -> None:
    """For the route a batch chose: every separation it uses is stated by a confirmed pair. More choices can
    exist than the release tried; one that needs another separation is refused."""
    used, unknown = _all_routes(facts)[3].needed(route.apart, route.several)
    _stop_pairs([*(p for p in used if p not in confirmed_pairs), *unknown])


def single_gate_route(gate: OpId) -> Route:
    """The route of a RETURNED_GOODS batch: the final gate only, which is also its last operation."""
    return Route((gate,), {gate: 1}, {gate: ()}, {gate: ()}, frozenset({gate}), gate, gate)
