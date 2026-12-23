"""P10-D8 / REV-1081: which sets of visible labour rates give somebody's pay away (``hr/disclosure``). Pure;
the definition with ranks is computed here a second time, exactly and by brute force."""

from __future__ import annotations

import datetime as dt
import itertools
import random
import uuid
from collections.abc import Sequence
from fractions import Fraction

import pytest

from platform_core.hr import disclosure
from platform_core.hr.disclosure import Members, reveals

D0, D1, D2 = (dt.date(2020, n, 1) for n in (1, 2, 3))
A, B, C, D, E, F, G, H = (uuid.UUID(int=n) for n in range(1, 9))


def group(*members: uuid.UUID, **raised: Sequence[dt.date]) -> Members:
    """``raised``: name of the person -> start days of the later pay records."""
    names = dict(zip("ABCDEFGH", (A, B, C, D, E, F, G, H), strict=True))
    later = {names[k]: tuple(v) for k, v in raised.items()}
    return {m: (D0, *later.get(m, ())) for m in members}


def rank(rows: list[list[Fraction]]) -> int:
    rows, found = [r[:] for r in rows], 0
    for col in range(len(rows[0]) if rows else 0):
        at = next((n for n in range(found, len(rows)) if rows[n][col]), None)
        if at is None:
            continue
        rows[found], rows[at] = rows[at], rows[found]
        for n in range(found + 1, len(rows)):
            k = rows[n][col] / rows[found][col]
            rows[n] = [x - k * y for x, y in zip(rows[n], rows[found], strict=True)]
        found += 1
    return found


def by_definition(runs: Sequence[Members], below: int, *, records: bool) -> bool:
    """For some set S of fewer than ``below`` persons: rank(M) > rank(M without the columns of S). A column is
    a pay record of a person, or with ``records=False`` the person."""
    columns = sorted({(m, s[-1] if records else D0) for run in runs for m, s in run.items()})
    matrix = [
        [Fraction(int(c in {(m, s[-1] if records else D0) for m, s in run.items()})) for c in columns]
        for run in runs
    ]
    full = rank(matrix)
    people = sorted({m for m, _s in columns})
    for some in itertools.combinations(people, min(below - 1, len(people))):
        kept = [n for n, (m, _s) in enumerate(columns) if m not in some]
        if full > rank([[row[n] for n in kept] for row in matrix]):
            return True
    return False


BASE = group(A, B, C, D, E)
ATTACKS: dict[str, list[Members]] = {
    "one joiner": [BASE, group(A, B, C, D, E, F)],
    "one leaver": [BASE, group(A, B, C, D)],
    "two joiners": [BASE, group(A, B, C, D, E, F, G)],
    "one swapped for another": [BASE, group(A, B, C, D, F)],
    "one pay rise": [BASE, group(A, B, C, D, E, A=[D1])],
    "two pay rises": [BASE, group(A, B, C, D, E, A=[D1], B=[D2])],
    "a joiner while everybody gets a rise": [
        group(A, B, C, D), group(A, B, C, D, E, A=[D1], B=[D1], C=[D1], D=[D1]),
    ],
    "everybody but one gets the same rise": [BASE, group(A, B, C, D, E, A=[D1], B=[D1], C=[D1], D=[D1])],
    "two groups that share all but one": [group(A, B, C, D), group(B, C, D)],
    # A+B+C+D, E+F+G+H and A+..+G: no pair differs by fewer than 3 persons, the three give H
    "three runs": [group(A, B, C, D), group(E, F, G, H), group(A, B, C, D, E, F, G)],
    # rows 1 + 2 - 3 = 2 x D
    "three runs, one person twice": [group(A, B, C, D), group(D, E, F, G), group(A, B, C, E, F, G)],
    "a group of two": [group(A, B)],
}  # fmt: skip
SAFE: dict[str, list[Members]] = {
    "one run": [BASE],
    "the same run again": [BASE, BASE, BASE],
    "groups without a common member": [group(A, B, C, D), group(E, F, G)],
    "the same rise for everybody": [BASE, group(A, B, C, D, E, **{k: [D1] for k in "ABCDE"})],
    "three of eight more": [BASE, group(A, B, C, D, E, F, G, H)],
    "three pay rises": [BASE, group(A, B, C, D, E, A=[D1], B=[D1], C=[D2])],
}


@pytest.mark.parametrize("name", ATTACKS)
def test_an_attack_is_seen_in_any_order(name: str) -> None:
    for order in itertools.permutations(ATTACKS[name]):
        assert reveals(order, below=3), name


@pytest.mark.parametrize("name", SAFE)
def test_what_differs_by_three_persons_or_not_at_all_stays_visible(name: str) -> None:
    for order in itertools.permutations(SAFE[name]):
        assert not reveals(order, below=3), name


def test_no_pair_of_the_three_run_attacks_is_unsafe_alone() -> None:
    for name in ("three runs", "three runs, one person twice"):
        for pair in itertools.combinations(ATTACKS[name], 2):
            assert not reveals(pair, below=3), name


def test_it_hides_at_least_what_the_definition_hides() -> None:
    """Random small worlds. Without pay changes both are the same question; with changes the record columns
    alone are weaker, because they do not know that a rise can be known (module docstring)."""
    rnd = random.Random(20201)  # noqa: S311 - test data
    people = [uuid.UUID(int=n) for n in range(1, 11)]
    seen = {True: 0, False: 0}
    for n in range(500):
        starts = {m: [D0] for m in people}
        runs: list[Members] = []
        for day in (D0, D1, D2)[: rnd.randint(1, 3)]:
            if day != D0 and n % 2:
                for m in rnd.sample(people, rnd.randint(0, 6)):
                    starts[m].append(day)
            for _ in range(rnd.randint(1, 2)):
                runs.append({m: tuple(starts[m]) for m in rnd.sample(people, rnd.randint(3, 9))})
        for below in (2, 3):
            got = reveals(runs, below=below)
            plain = by_definition(runs, below, records=False)
            if n % 2:
                assert got or not (plain or by_definition(runs, below, records=True)), runs
            else:
                assert got is plain, runs
            seen[got] += 1
    assert min(seen.values()) > 100, seen


def test_a_threshold_that_is_not_built_hides_everything() -> None:
    assert reveals([BASE], below=4)


def test_the_primes_are_primes() -> None:
    assert [n for n in range(5, 200, 2) if disclosure._is_prime(n)] == [
        n for n in range(5, 200, 2) if all(n % k for k in range(3, n, 2))
    ]
    p = disclosure.random_prime()
    assert p.bit_length() == disclosure.BITS and pow(3, p - 1, p) == 1
