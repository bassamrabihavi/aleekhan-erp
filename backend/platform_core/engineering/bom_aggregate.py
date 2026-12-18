"""Multilevel BOM aggregate (PHASE_04 / 04.3; BOM-02, INV-04-04, C-130). Pure functions, no database.

* A BOM revision is a tree: exactly one root (the PRODUCT, one output unit = one piece or one pair, DEC-058),
  every other node has one parent and a ``qty_per_parent`` (> 0).
* The quantity of a node per output unit is the product of ``qty_per_parent`` along its path to the root
  (:func:`path_quantities`).
* A line's ``net_qty`` is per one unit of its node; its waste is a fraction of the net (DEC-031 (a): ``gross =
  net x (1 + waste)``, basis FRACTION_OF_NET).
* The aggregate sums ``path_qty x net`` (and ``x (1 + waste)``) per (material, colour, finish, unit). Every
  line belongs to exactly one node and every node sits at exactly one place in the tree, so each occurrence
  counts once - no double count (BOM-02). Different units are never added (a unit change needs an approved
  conversion first, INV-04-08), and the four keys keep two colours of one leather apart.
* Arithmetic is exact :class:`~decimal.Decimal` (products of decimals); no float, no rounding inside.

An incomplete input (unknown net / waste, unresolved material, no unit) is refused with :class:`BomIncomplete`
naming the lines - the aggregate of a BOM that is not approvable is never shown as a number.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

ONE = Decimal(1)


class BomTreeInvalid(ValueError):
    """Not a tree with exactly one root (missing parent, cycle, two roots, non-positive quantity)."""


class BomIncomplete(ValueError):
    def __init__(self, problems: list[tuple[Any, str]]) -> None:
        super().__init__(f"{len(problems)} line problem(s)")
        self.problems = problems


@dataclass(frozen=True)
class NodeIn:
    id: Hashable
    parent_id: Hashable | None
    qty_per_parent: Decimal


@dataclass(frozen=True)
class LineIn:
    id: Hashable
    node_id: Hashable
    material_key: str | None  # resolved material id (text); None = UNRESOLVED / CONFLICT
    colour_id: str | None
    finish_id: str | None
    unit: str | None
    net_qty: Decimal | None  # None = unknown
    waste_rate: Decimal | None  # None = unknown (waste source UNKNOWN)


@dataclass(frozen=True)
class AggregateRow:
    material_key: str
    colour_id: str | None
    finish_id: str | None
    unit: str
    net_total: Decimal
    gross_total: Decimal
    line_count: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "material_id": self.material_key,
            "colour_id": self.colour_id,
            "finish_id": self.finish_id,
            "unit": self.unit,
            "net_total": _text(self.net_total),
            "gross_total": _text(self.gross_total),
            "line_count": self.line_count,
        }


def _text(d: Decimal) -> str:
    return "0" if d == 0 else format(d.normalize(), "f")


def path_quantities(nodes: Iterable[NodeIn]) -> dict[Hashable, Decimal]:
    """Quantity of every node per one output unit (product of ``qty_per_parent`` along the path)."""
    by_id: dict[Hashable, NodeIn] = {}
    for n in nodes:
        if n.id in by_id:
            raise BomTreeInvalid("duplicate node id")
        if n.qty_per_parent <= 0:
            raise BomTreeInvalid("qty_per_parent must be positive")
        by_id[n.id] = n
    roots = [n for n in by_id.values() if n.parent_id is None]
    if len(roots) != 1:
        raise BomTreeInvalid("a BOM tree has exactly one root")
    if roots[0].qty_per_parent != ONE:
        raise BomTreeInvalid("the root is one output unit")
    out: dict[Hashable, Decimal] = {}
    for start in by_id:
        chain: list[Hashable] = []
        cur: Hashable | None = start
        seen: set[Hashable] = set()
        while cur is not None and cur not in out:
            if cur in seen:
                raise BomTreeInvalid("cycle in the BOM tree")
            seen.add(cur)
            node = by_id.get(cur)
            if node is None:
                raise BomTreeInvalid("a parent node is missing")
            chain.append(cur)
            cur = node.parent_id
        base = out[cur] if cur is not None else ONE
        for nid in reversed(chain):
            node = by_id[nid]
            base = node.qty_per_parent if node.parent_id is None else base * node.qty_per_parent
            out[nid] = base
    return out


def line_problems(lines: Iterable[LineIn]) -> list[tuple[Any, str]]:
    """Problems that keep a line out of the aggregate (codes of ``phase04_refusals.R4``)."""
    problems: list[tuple[Any, str]] = []
    for ln in lines:
        if ln.material_key is None:
            problems.append((ln.id, "BOM_LINE_UNRESOLVED"))
        if ln.net_qty is None or ln.unit is None:
            problems.append((ln.id, "BOM_QUANTITY_UNKNOWN"))
        if ln.waste_rate is None:
            problems.append((ln.id, "WASTE_SOURCE_UNKNOWN"))
    return problems


def aggregate(
    nodes: Iterable[NodeIn], lines: Iterable[LineIn], *, multiplier: Decimal = ONE
) -> list[AggregateRow]:
    """Exploded requirement per (material, colour, finish, unit) for ``multiplier`` output units."""
    if multiplier <= 0:
        raise ValueError("multiplier must be positive")
    qty = path_quantities(nodes)
    lines = list(lines)
    problems = line_problems(lines)
    if problems:
        raise BomIncomplete(problems)
    acc: dict[tuple[str, str | None, str | None, str], list[Any]] = {}
    for ln in lines:
        if ln.node_id not in qty:
            raise BomTreeInvalid("a line names a node outside the tree")
        assert ln.material_key is not None and ln.unit is not None
        assert ln.net_qty is not None and ln.waste_rate is not None
        net = qty[ln.node_id] * ln.net_qty * multiplier
        gross = net * (ONE + ln.waste_rate)
        key = (ln.material_key, ln.colour_id, ln.finish_id, ln.unit)
        row = acc.setdefault(key, [Decimal(0), Decimal(0), 0])
        row[0] += net
        row[1] += gross
        row[2] += 1
    return [
        AggregateRow(k[0], k[1], k[2], k[3], v[0], v[1], v[2])
        for k, v in sorted(acc.items(), key=lambda kv: tuple(str(x) for x in kv[0]))
    ]


def expand_occurrences(nodes: Iterable[NodeIn], lines: Iterable[LineIn]) -> Mapping[Hashable, Decimal]:
    """Reference model for tests: walk the tree from the root and add each line once per path visit (the path
    quantity is carried down, never looked up) - must equal :func:`path_quantities` x net."""
    by_parent: dict[Hashable | None, list[NodeIn]] = {}
    for n in nodes:
        by_parent.setdefault(n.parent_id, []).append(n)
    lines_by_node: dict[Hashable, list[LineIn]] = {}
    for ln in lines:
        lines_by_node.setdefault(ln.node_id, []).append(ln)
    out: dict[Hashable, Decimal] = {}
    stack = [(r, r.qty_per_parent) for r in by_parent.get(None, [])]
    while stack:
        node, q = stack.pop()
        for ln in lines_by_node.get(node.id, []):
            assert ln.net_qty is not None
            out[ln.id] = out.get(ln.id, Decimal(0)) + q * ln.net_qty
        stack.extend((c, q * c.qty_per_parent) for c in by_parent.get(node.id, []))
    return out
