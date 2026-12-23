"""Would one more visible labour rate let a reader work out somebody's pay? (P10-D8, employer card of
2026-12-23 06:07 UTC; REV-1081.) Pure; decided once per run in ``labour_runs``.

**Model.** The reader knows the members, counts and minutes of every visible run, so rate x minutes gives him
the exact sum of the pay of its members (4 decimals of the rate are far finer than one pay value). Each
visible run is one linear equation. The runs are unsafe if some combination of them, not zero everywhere,
involves fewer than ``below`` PERSONS: for some set S of fewer than ``below`` persons,
rank(M) > rank(M without the columns of S). M only sums pay, so different minutes per person change nothing.

M is looked at in two ways, and the runs must be safe in both:

1. **Pay as if it had not changed**: one column per person, 1 for a member. Covers members that differ, also
   when pay changed in between.
2. **Pay changes known in proportion**: the entry of a person is the product of one unknown factor t_d per
   start day d of his later pay records. If somebody can know a general rise («20 % for all from day d»), the
   one person who did not get it, or got it alone, must not stand out. This also covers every pay record as
   an unknown of its own: an unsafe combination there has rational coefficients, and different records of a
   person have different products of free factors, so it cannot cancel here.

**Arithmetic.** Exact, modulo a prime of 127 bits that is drawn for every question, as are the factors t_d.
With fractions the numbers grow: 14 s for 300 people and 600 runs, under the lock of all writes. Measured here
(the slowest question, 300 people, monthly runs of 10 groups): 0.2 s after 3 years with groups of 30 and one
change a month, 2.8 s after 5 years; 5.9 s after 3 years with shared groups of 60 and three changes a month.
An unsafe case can only be missed if the prime divides one certain minor of M (at most 7 primes of this size
do for 300 people, out of more than 2^118) or if the factors hit a zero of one polynomial: together below
2^-100. The other error only hides a rate too much.

**Test.** In the reduced row echelon form the coefficients of a combination stand on the pivot columns, and
each column is one person. So a combination on fewer than 3 persons is one row with at most 2 entries, or two
rows that are proportional outside their pivots. For a threshold above 3 more rows would have to be combined;
that is not built, and every rate is hidden then (fail closed).

**Not covered** (packet P10-D8): a reader who knows some pay already, for example his own; guesses from
similar pay or an average; combinations of ``below`` or more persons, as decided.
"""

from __future__ import annotations

import datetime as dt
import secrets
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Final

BITS: Final = 127
BUILT_UP_TO: Final = 3

# one run: member -> start days of his pay records up to the one that was used, oldest first
type Members = Mapping[uuid.UUID, tuple[dt.date, ...]]
type Row = dict[uuid.UUID, int]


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


def _echelon(rows: Iterable[Row], p: int) -> list[Row]:
    """The rows of the reduced row echelon form, each without its pivot (which is 1). The person in the fewest
    rows is the pivot: that keeps the rows short."""
    todo = [dict(row) for row in rows]
    count = Counter(col for row in todo for col in row)
    form: dict[uuid.UUID, Row] = {}
    for row in todo:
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


def _unsafe(rows: Iterable[Row], below: int, p: int) -> bool:
    form = _echelon(rows, p)
    if any(1 + len(rest) < below for rest in form):
        return True
    if below < BUILT_UP_TO:
        return False
    shapes = [frozenset(_scaled(rest, rest[min(rest)], p).items()) for rest in form]
    return len(set(shapes)) < len(shapes)


def reveals(runs: Sequence[Members], *, below: int) -> bool:
    """``runs`` = the visible runs and the new one."""
    if below > BUILT_UP_TO:
        return True
    p = random_prime()
    if _unsafe((dict.fromkeys(run, 1) for run in {frozenset(run) for run in runs}), below, p):
        return True
    factors: dict[dt.date, int] = defaultdict(lambda: 2 + secrets.randbelow(p - 2))
    rows = []
    for run in {frozenset(run.items()) for run in runs}:
        row = {}
        for member, starts in run:
            value = 1
            for day in starts[1:]:
                value = value * factors[day] % p
            row[member] = value
        rows.append(row)
    return _unsafe(rows, below, p)
