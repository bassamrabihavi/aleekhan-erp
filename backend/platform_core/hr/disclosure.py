"""Would one more visible labour rate let a reader work out somebody's pay? (P10-D8, employer card of
2026-12-23 06:07 UTC; REV-1081, -1241 to -1249.) Pure; decided once per run in ``labour_runs``. It works on
the real pay, which is in memory only: no message, result or log of this module holds a value or a person.

**Model.** The reader knows the members, counts and minutes of every visible run, so rate x minutes gives him
the exact sum of the pay of its members (4 decimals of the rate are far finer than one pay value). He may also
know how much pay was raised. The new run is unsafe if at least one and fewer than ``below`` PERSONS stand
out in one of three checks:

1. **Members only** (several runs). Each run is one equation with 1 for every member, as if pay had never
   changed. Unsafe: some combination of the runs, not zero everywhere, involves fewer than ``below`` persons:
   rank(M) > rank(M without the columns of S) for some set S of fewer than ``below`` persons.
2. **Real changes** (several runs). The same with the real change of the pay of each person as the entry: pay
   in this run / his first pay. A combination that cancels the pay of everybody outside S must cancel these
   numbers, whatever the reader knows. So start days, unchanged later records and different percentages need
   no cases of their own. :func:`_changes` recognises each change from run to run, equal ones as the same
   number in spite of rounding, and multiplies these numbers exactly.
3. **The new run against each visible one** (:func:`_stands_out`), with more room for rounding. If one rule
   explains the pay of the common members except a few, these few and the joiners and leavers stand out.
   Rules: one ratio for all («20 %»), or a ratio and a fixed amount («10 % and 5 million»). When a rule
   explains everybody and nobody joined or left, nobody stands out.

**Rounding.** A raised pay is a rounded one, and the step is not known: a whole rial, or twelve months rounded
to 10,000 rial each, which is 0.01 % of a yearly pay of 1.2 billion. So two values agree up to 1 rial each and
0.02 % (0.01 % on either side). Check 3 is repeated with 0.1 % and, for one ratio, 1 %: with a coarser step
nearly everybody would seem to stand out, and the one who really does would be missed. Each width is asked on
its own and one «unsafe» is enough, so more room only hides more.

**Hidden without need** (the review measured two runs of random groups): with 3 or 4 common members nearly any
change without one common ratio is explained for all but one or two of them by some rule. With 20 % for all
and allowances that differ per person, 95 % of the groups of 5, 61 % of 7 and 27 % of 10 are hidden. One
percentage for all is never hidden.

**Arithmetic** of 1 and 2: exact, modulo a prime of 127 bits that is drawn for every question. With fractions
the numbers grow (14 s for 300 people and 600 runs).
For given entries an unsafe case is missed only if the prime divides one certain minor of M: below 2^-100.
The entries of check 2 can be wrong, see "Not covered". In the reduced row echelon form the coefficients of a
combination stand on the pivot columns, and each column is one person. So a combination on fewer than 3
persons is one row with at most 2 entries, or two rows that are proportional outside their pivots. A threshold
above 3 is not built: every rate is hidden then (fail closed).

**Time** of one question, 300 people, monthly runs of 10 groups, slowest of all, without decrypting: separate
groups of 30, 0.24 s after 3 years and 1.9 s after 5; groups of 60 that share people, 3.0 s after 3 years.

**Not covered** (packet, "Built in 10.3b"):

* a reader who knows some pay already, for example his own;
* a rise with fixed amounts that differ per person («20 % and an allowance per child»), REV-1245: whoever
  knows the percentage, the allowances and who gets them can work out the pay of the one who got nothing. No
  rule covers a reader who knows the rise of everybody else, except hiding far more rates;
* fixed amounts in a rise when three or more runs are combined: checks 1 and 2 know ratios only;
* rounding coarser than 0.02 % when three or more runs are combined;
* recognising the changes can fail (REV-1301): when four or more runs are combined, people are missing in some
  of them and pay is rounded coarsely or the rises are no percentages of at most two decimals (8/7), equal
  changes may get different numbers. The review found 1 miss in 3000 random worlds with pay rounded up to
  120,000 rial and 3 in 3000 with such rises; none in 6000 with ordinary percentages;
* differences below 0.02 %: nobody stands out by them;
* results that are not exact: an average, similar pay, or a combination of ``below`` or more persons of whom
  most are known roughly.
"""

from __future__ import annotations

import secrets
import uuid
from bisect import bisect_left, insort
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from operator import itemgetter
from typing import Final

from django.views.decorators.debug import sensitive_variables

BITS: Final = 127
BUILT_UP_TO: Final = 3
RIAL: Final = 1.0
SAME: Final = 2e-4  # relative; see "Rounding"
RATIO_WIDTHS: Final = (SAME, 1e-3, 1e-2)
LINE_WIDTHS: Final = (SAME, 1e-3)
_FINE: Final = 10**12

# one run: member -> his pay in it, in rial. A float is exact to 16 digits, far below SAME.
type Members = Mapping[uuid.UUID, float]
type Row = dict[uuid.UUID, int]
type Tick = Callable[[], None]  # called again and again; raises when the time is over


def _is_prime(n: int) -> bool:
    """Miller-Rabin, 64 random rounds; ``n`` is odd and large."""
    odd, twos = n - 1, 0
    while odd % 2 == 0:
        odd, twos = odd // 2, twos + 1
    for _ in range(64):
        x = pow(2 + secrets.randbelow(n - 3), odd, n)
        if x in (1, n - 1):
            continue
        for _ in range(twos - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def random_prime() -> int:
    while True:
        n = secrets.randbits(BITS) | 1 << (BITS - 1) | 1
        if _is_prime(n):
            return n


def _subtract(row: Row, factor: int, other: Row, p: int) -> None:
    for col, value in other.items():
        left = (row.get(col, 0) - factor * value) % p
        if left:
            row[col] = left
        else:
            row.pop(col, None)


def _scaled(row: Row, by: int, p: int) -> Row:
    inverse = pow(by, -1, p)
    return {c: v * inverse % p for c, v in row.items()}


def _echelon(rows: Iterable[Row], p: int, tick: Tick) -> list[Row]:
    """The rows of the reduced row echelon form, each without its pivot (which is 1). The person in the fewest
    rows is the pivot: that keeps the rows short."""
    todo = [dict(row) for row in rows]
    count = Counter(col for row in todo for col in row)
    form: dict[uuid.UUID, Row] = {}
    for row in todo:
        tick()
        for col in [c for c in row if c in form]:  # a row of the form has no other pivot column
            _subtract(row, row.pop(col), form[col], p)
        if not row:
            continue
        pivot = min(row, key=lambda col: (count[col], col))
        row = _scaled(row, row.pop(pivot), p)
        for other in form.values():
            if pivot in other:
                _subtract(other, other.pop(pivot), row, p)
        form[pivot] = row
    return list(form.values())


def _unsafe(rows: Iterable[Row], below: int, p: int, tick: Tick) -> bool:
    form = _echelon(rows, p, tick)
    if any(1 + len(rest) < below for rest in form):
        return True
    if below < BUILT_UP_TO:
        return False
    shapes = [frozenset(_scaled(rest, rest[min(rest)], p).items()) for rest in form]
    return len(set(shapes)) < len(shapes)


# a recognised change: its size, and the same number modulo the prime
type Factor = tuple[float, int]


def _nearest(value: float, known: Sequence[Factor]) -> Factor | None:
    """The one of the sorted ``known`` closest to ``value``, if it is equal to it but for rounding."""
    at = bisect_left(known, value, key=itemgetter(0))
    near = [f for f in known[max(at - 1, 0) : at + 1] if abs(f[0] - value) <= SAME * value]
    return min(near, key=lambda f: abs(f[0] - value)) if near else None


def _recognised(value: float, seen: Sequence[Factor], found: Sequence[Factor], p: int) -> Factor:
    """A change of pay as one number for everybody who has it. In this order: what somebody else got between
    the same two runs (``seen``; so one step of 37.5 % equals 10 % and then 25 %), a whole percentage, a
    change found before, a tenth or hundredth of a percent, the number itself. Its distance to the number is
    at most SAME, so no chain of nearly equal changes can join two that are far apart (REV-1247)."""
    if (same := _nearest(value, seen)) is not None:
        return same
    steps, whole = _FINE, max(round(value * _FINE), 1)
    for coarse in (10_000, 1000, 100):
        near = round(value * coarse)
        if near and abs(near - value * coarse) <= SAME / 2 * value * coarse:
            steps, whole = coarse, near
    if steps != 100 and (same := _nearest(value, found)) is not None:
        return same
    return whole / steps, whole * pow(steps, -1, p) % p


@sensitive_variables()
def _changes(runs: Sequence[Members], p: int, tick: Tick) -> list[Row]:
    """The entries of check 2: pay / first pay of the person, modulo ``p``. They are products of the
    recognised changes from run to run, not rounded products, so 1.1 x 1.25 and 1.375 cancel exactly
    (REV-1246)."""
    size: list[dict[uuid.UUID, float]] = []  # per run: pay / first pay, as recognised
    entry: list[Row] = []
    last: dict[uuid.UUID, tuple[int, float]] = {}  # the latest run of a person before, and his pay in it
    found: list[Factor] = []
    for n, run in enumerate(runs):
        tick()
        sizes: dict[uuid.UUID, float] = {}
        row: Row = {}
        between: dict[int, list[Factor]] = {}
        # those seen in the latest run first: their small steps explain the larger ones of the others. The
        # rounding of a high pay is the smallest
        order = [(-last[m][0] if m in last else 1, -pay, m) for m, pay in run.items() if pay > 0]
        for _seen, minus, m in sorted(order):
            if m not in last:
                sizes[m], row[m] = 1.0, 1
                continue
            before, old = last[m]
            if before not in between:
                then = entry[before]
                pairs = {(row[q], then[q]): sizes[q] / size[before][q] for q in row if q in then}
                between[before] = sorted([(x, a * pow(b, -1, p) % p) for (a, b), x in pairs.items()])
            got = _recognised(-minus / old, between[before], found, p)
            for new, known in ((got, between[before]), (got, found)):
                if new not in known:
                    insort(known, new)
            sizes[m], row[m] = size[before][m] * got[0], entry[before][m] * got[1] % p
        last.update({m: (n, run[m]) for m in row})
        size.append(sizes)
        entry.append(row)
    return entry


@sensitive_variables()
def _stands_out(old: Members, new: Members, below: int) -> bool:
    """Check 3. At most ``below`` - 1 = 2 persons may stand out for a «yes», so among any 3 common members one
    follows the rule: 3 candidates are enough for a ratio. For a line one of the 3 lowest and one of the 3
    highest follow it."""
    apart = len(old.keys() ^ new.keys())
    if apart >= below:
        return False
    points = sorted([(old[m], new[m]) for m in old.keys() & new.keys()])

    def unsafe(ratio: float, fixed: float, widths: Sequence[float]) -> tuple[bool, bool]:
        """Is it unsafe at some width; does the rule explain everything at the smallest?"""
        off = [0] * len(widths)
        for a, b in points:
            rule = ratio * a + fixed
            gap = abs(b - rule) - RIAL * (1 + abs(ratio))
            for n, width in enumerate(widths):
                off[n] += gap > width * max(b, abs(rule))
        return any([1 <= apart + n < below for n in off]), apart + off[0] == 0

    found = False
    # the ratio of a high pay is the least rounded one
    raised = [(a, b) for a, b in points if a > 0][-BUILT_UP_TO:]
    for a, b in [(1.0, 1.0), *raised]:
        bad, all_explained = unsafe(b / a, 0.0, RATIO_WIDTHS)
        if all_explained:
            return False
        found = found or bad
    # two or three different old pays lie on some line by chance or always; four do not
    enough = len({a for a, _b in points}) > BUILT_UP_TO
    for a, b in points[:BUILT_UP_TO]:
        for a2, b2 in points[-BUILT_UP_TO:]:
            if a2 > a:
                slope = (b2 - b) / (a2 - a)
                bad, all_explained = unsafe(slope, b - slope * a, LINE_WIDTHS)
                if all_explained and enough:
                    return False
                found = found or bad
    return found


@sensitive_variables()
def reveals(visible: Sequence[Members], new: Members, *, below: int, tick: Tick = lambda: None) -> bool:
    if below > BUILT_UP_TO:
        return True
    for run in visible:  # no generator: an error report would show its variables (REV-1248)
        tick()
        if _stands_out(run, new, below):
            return True
    p = random_prime()
    if _unsafe(
        [dict.fromkeys(run, 1) for run in {frozenset(run) for run in (*visible, new)}], below, p, tick
    ):
        return True
    rows = {frozenset(row.items()) for row in _changes([*visible, new], p, tick)}
    return _unsafe([dict(row) for row in rows], below, p, tick)
