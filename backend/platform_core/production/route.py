"""Route graph of one batch: multipliers, predecessors, shared-unit sections and the release checks.

**What an edge means.** ``p -> s``: the units that leave ``p`` go on into ``s``. ``m`` = units of an
operation per output unit (BOM path quantity of its part; 1 without a part = the output unit itself). ``m(p)
= n x m(s)`` builds ``n`` pieces into one, ``m(s) = n x m(p)`` cuts one unit into ``n`` pieces. Any other
ratio is refused.

**Two operations after one another's common predecessor** (REV-0915) either work on *different* pieces (body
and handle cut from one strip) or on *the same* physical unit (edge paint and stamping of one body, in any
order):

* different pieces: a loss on one branch leaves the pieces of the other branch usable; min / max are exact;
* same unit: a unit lost on one branch is lost for all of them. Such a place must be a **section**: one
  fork, two or more plain chains with the same multiplier, one join. A loss inside it names where the unit
  stood on every other branch; it is *withdrawn* there (:meth:`Route.allowance`, ``book``). Everything else of
  this kind is refused.

The BOM tree decides: same part, or one part inside the other, or both inside something that was already put
together. A route ends in exactly one operation: with several, counts cannot tell how many units passed *all*.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise
from typing import Final

from platform_core.engine.errors import FieldError

from .refusals import R7, refuse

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
    OPERATION_WITHOUT_PART = "OPERATION_WITHOUT_PART"  # counted as whole output units: is that so?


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
    for p in order:
        for s in succ[p]:
            if m[p] % m[s] and m[s] % m[p]:
                _stop(R7.PART_RATIO_NOT_WHOLE, [p, s], "one quantity is a whole multiple of the other")
        for s in order:
            inside = node[s] != node[p] and parts.contains(node[p], node[s])
            if after(p, s) and inside and m[s] != m[p]:
                _stop(R7.OPERATION_ON_BUILT_IN_PART, [s, p], "one of several parts already built in")

    linked = {o.id: o.node is not None for o in ops}
    shared = _shared_pairs(order, node, linked, parts, behind)
    sections = _sections(order, m, pred, succ, frozenset(o.id for o in ops if o.gate), shared, after)
    place = {o: (sec, i) for sec in sections for i, br in enumerate(sec.branches) for o in br}
    for a, b in shared:
        same = a in place and b in place and place[a][0] is place[b][0] and place[a][1] != place[b][1]
        if not same:
            _stop(R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED, [a, b], "parallel work on the same unit")
    gates = frozenset(o.id for o in ops if o.gate)
    return Route(order, m, pred, succ, gates, final, sinks[0], sections, place)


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


def _shared_pairs(
    order: Sequence[OpId],
    node: Mapping[OpId, NodeId | None],
    linked: Mapping[OpId, bool],
    parts: _Parts,
    behind: Mapping[OpId, int],
) -> list[tuple[OpId, OpId]]:
    """Pairs of parallel operations that work on the same physical unit (operations as bit sets)."""
    before = {a: sum(1 << j for j, c in enumerate(order) if behind[c] >> i & 1) for i, a in enumerate(order)}
    holds = {n: sum(1 << j for j, c in enumerate(order) if parts.contains(node[c], n)) for n in node.values()}
    out: list[tuple[OpId, OpId]] = []
    for i, a in enumerate(order):
        for j in range(i + 1, len(order)):
            b = order[j]
            if behind[a] >> j & 1:  # topological order: b is never before a
                continue
            common = before[a] & before[b]
            if not common:  # they never were one unit before
                if node[a] == node[b]:
                    _stop(R7.OPERATION_UNIT_UNCLEAR, [a, b], "two starts on one part: name the parts")
                continue
            whole = common & holds[node[a]] & holds[node[b]]  # already put together before both
            if not whole:
                if not parts.contains(node[a], node[b]) and not parts.contains(node[b], node[a]):
                    continue  # different pieces
                if not linked[a] and not linked[b]:
                    _stop(R7.OPERATION_UNIT_UNCLEAR, [a, b], "two parallel operations without a part")
            out.append((a, b))
    return out


def _sections(
    order: Sequence[OpId],
    m: Mapping[OpId, int],
    pred: Mapping[OpId, tuple[OpId, ...]],
    succ: Mapping[OpId, tuple[OpId, ...]],
    gates: frozenset[OpId],
    shared: Sequence[tuple[OpId, OpId]],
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
        if len(joins) == 1 and not gates & set(inner) and all(m[o] == m[fork] for o in inner):
            out.append(Section(fork, joins.pop(), tuple(branches)))
    return tuple(out)


@dataclass(frozen=True)
class ReleaseCheck:
    """Result of :func:`check_release`: what the releasing person confirms."""

    multipliers: Mapping[OpId, int]
    sections: tuple[Section, ...]
    warnings: tuple[tuple[Warning7, tuple[Hashable, ...]], ...]


def _choices(facts: RouteFacts) -> list[dict[OpId, Decision]]:
    """Every alternative at least once, the other groups at their first member. The choice of a batch itself
    is checked again by :func:`build_route` before its first quantity."""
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


def check_release(facts: RouteFacts, *, uom: str) -> ReleaseCheck:
    """The route and quantity checks of ``releaseWorkOrder``; raises the first refusal."""
    for n in facts.nodes:
        if n.cut_qty is not None and n.cut_qty != n.path_qty:
            refuse(R7.CUT_QTY_MISMATCH, field=f"node:{n.id}", detail="BOM and cut quantity differ")
    routes = [build_route(facts, c) for c in _choices(facts)]
    by_id = {o.id: o for o in facts.ops}
    pieces = {n.id for n in facts.nodes if n.parent is not None}
    multipliers = {o: q for r in reversed(routes) for o, q in r.m.items()}
    warnings: list[tuple[Warning7, tuple[Hashable, ...]]] = []
    if uom == "PAIR":
        even = {by_id[o].node: None for o, q in multipliers.items() if q % 2 == 0}
        if even:
            warnings.append((Warning7.LEFT_RIGHT_NOT_SEPARATE, tuple(even)))
    loose = {
        o: None
        for r in routes
        for o in r.order
        if by_id[o].node is None and (not r.pred[o] or any(by_id[x].node in pieces for x in r.behind(o)))
    }
    if loose:
        warnings.append((Warning7.OPERATION_WITHOUT_PART, tuple(loose)))
    return ReleaseCheck(multipliers, routes[0].sections, tuple(warnings))


def single_gate_route(gate: OpId) -> Route:
    """The route of a RETURNED_GOODS batch: the final gate only, which is also its last operation."""
    return Route((gate,), {gate: 1}, {gate: ()}, {gate: ()}, frozenset({gate}), gate, gate)
