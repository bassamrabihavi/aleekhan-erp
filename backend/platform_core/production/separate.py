"""The question a person answers when a work order is released (REV-0951): which pieces are separate pieces.

A count cannot see whether two parallel operations work on two pieces or on one piece that came in ready made.
Where the route does not decide it, the engine counts *separate pieces*, and a person confirms every such
place:

* ``PARALLEL``: from ``first`` and from ``second`` on, until both come together, no physical piece is worked
  on by both sides. Pairs that already count as one unit (``one_unit``) are left out of the statement;
* ``PIECES``: one operation works on several pieces of a product (2 handles); until ``second`` puts them
  together (or ``first``, the pair is stored in the order of the ids) they are loose, never parts of one
  piece.

One line stands for two whole branches and is stored as the pair of their first operations.
:func:`separate_lines` chooses the lines so that together they state every separation that any route of the
work order uses, and so that no line can be left out:

*Complete.* The pairs are visited in route order. A pair that no earlier line covers becomes a line, and a
line covers itself. *Irredundant.* A line covers only pairs that lie behind it on both sides, which come
later in the same order; so nothing chosen later covers an earlier line, and an earlier one would have
stopped it."""

from __future__ import annotations

from collections.abc import Collection, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

type OpId = Hashable
type Pair = tuple[OpId, OpId]


class SeparateKind(StrEnum):
    PARALLEL = "PARALLEL"
    PIECES = "PIECES"


def in_id_order(a: OpId, b: OpId) -> Pair:
    """As stored: the smaller id first (for a UUID the text has the order of the value)."""
    return (a, b) if str(a) <= str(b) else (b, a)


@dataclass(frozen=True)
class SeparateLine:
    """One statement. ``first_operations`` belong to the side of ``first``, ``second_operations`` to
    ``second``; for ``PIECES`` one side is only the operation that puts the pieces together."""

    kind: SeparateKind
    first: OpId
    second: OpId
    first_operations: tuple[OpId, ...]
    second_operations: tuple[OpId, ...]
    one_unit: tuple[Pair, ...] = ()  # of these operations, counted as one unit anyway

    @property
    def pair(self) -> Pair:
        return self.first, self.second


@dataclass(frozen=True)
class Separations:
    """What the count of all routes of one work order uses, and the lines that state it."""

    pairs: frozenset[frozenset[OpId]]  # parallel operations counted as working on separate pieces
    pieces: frozenset[OpId]  # operations with several pieces of one product
    lines: tuple[SeparateLine, ...]

    def needed(self, pairs: Iterable[Pair], pieces: Collection[OpId]) -> tuple[list[Pair], list[Pair]]:
        """For one route: the lines it relies on, and what no line states."""
        wanted = {frozenset(p) for p in pairs}
        many = set(pieces)
        unknown = [in_id_order(*p) for p in wanted - self.pairs] + [(o, o) for o in many - self.pieces]
        used = [
            x.pair
            for x in self.lines
            if (
                many & {*x.first_operations, *x.second_operations}
                if x.kind == SeparateKind.PIECES
                else any(frozenset((a, b)) in wanted for a in x.first_operations for b in x.second_operations)
            )
        ]
        return used, sorted(unknown, key=str)


def _bits(mask: int) -> Iterable[int]:
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def separate_lines(
    order: Sequence[OpId],
    succ: Mapping[OpId, Collection[OpId]],
    pairs: Iterable[Pair],
    pieces: Collection[OpId],
) -> Separations:
    """``order``, ``succ``: every operation of the OPC with its dependencies, nothing skipped, so that a line
    also holds for a batch that leaves an optional operation out."""
    at = {o: i for i, o in enumerate(order)}
    behind = [0] * len(order)  # an operation and everything after it
    for i in range(len(order) - 1, -1, -1):
        behind[i] = 1 << i
        for s in succ[order[i]]:
            behind[i] |= behind[at[s]]
    used = [0] * len(order)
    for a, b in pairs:
        used[at[a]] |= 1 << at[b]
        used[at[b]] |= 1 << at[a]
    left = list(used)
    lines: list[SeparateLine] = []

    def add(kind: SeparateKind, i: int, j: int, side_i: int, side_j: int, but: tuple[Pair, ...] = ()) -> None:
        a, b = (i, side_i), (j, side_j)
        if in_id_order(order[i], order[j])[0] != order[i]:
            a, b = b, a
        lines.append(
            SeparateLine(
                kind,
                order[a[0]],
                order[b[0]],
                tuple(order[x] for x in _bits(a[1])),
                tuple(order[x] for x in _bits(b[1])),
                but,
            )
        )

    for i in range(len(order)):
        while later := left[i] >> i:
            j = i + (later & -later).bit_length() - 1
            # both sides until they come together; operations that take part in no separation are not shown
            one, two = behind[i] & ~behind[j], behind[j] & ~behind[i]
            one = sum(1 << x for x in _bits(one) if used[x] & two)
            two = sum(1 << x for x in _bits(two) if used[x] & one)
            for x in _bits(one):
                left[x] &= ~two
            for x in _bits(two):
                left[x] &= ~one
            but = tuple(in_id_order(order[x], order[y]) for x in _bits(one) for y in _bits(two & ~used[x]))
            add(SeparateKind.PARALLEL, i, j, one, two, but)
    many = sum(1 << at[o] for o in set(pieces))
    todo = many
    while todo:
        i = next(iter(_bits(todo)))
        region = behind[i] & many
        together = next(iter(_bits(behind[i] & ~many)))  # the final gate counts whole products
        add(SeparateKind.PIECES, i, together, region, 1 << together)
        todo &= ~region
    return Separations(
        frozenset(
            frozenset((order[i], order[j])) for i in range(len(order)) for j in _bits(used[i] >> i << i)
        ),
        frozenset(pieces),
        tuple(lines),
    )
