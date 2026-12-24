"""P10-D8 / REV-1081, -1241, -1242: which sets of visible labour rates give somebody's pay away
(``hr/disclosure``). Pure, SYNTHETIC pay; the definition with ranks is computed here a second time, exactly
and by brute force."""

from __future__ import annotations

import itertools
import random
import sys
import uuid
from collections.abc import Sequence
from fractions import Fraction

import pytest
from django.test import RequestFactory
from django.views.debug import ExceptionReporter

from platform_core.hr import disclosure
from platform_core.hr.disclosure import reveals

type Run = dict[uuid.UUID, float]
A, B, C, D, E, F, G, H = (uuid.UUID(int=n) for n in range(1, 9))
NAMES = dict(zip("ABCDEFGH", (A, B, C, D, E, F, G, H), strict=True))
PAY = {
    A: 1_310_000_000, B: 1_470_500_000, C: 1_655_000_000, D: 1_820_300_000,
    E: 2_140_000_000, F: 2_390_700_000, G: 2_770_000_000, H: 3_105_900_000,
}  # fmt: skip


def group(names: str, rise: float = 1, **own: float) -> Run:
    """``rise`` = new pay / old pay for everybody, ``own`` = for one person instead; whole rial."""
    return {NAMES[n]: float(round(PAY[NAMES[n]] * own.get(n, rise))) for n in names}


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


def by_definition(runs: Sequence[Run], below: int, *, real: bool) -> bool:
    """For some set S of fewer than ``below`` persons: rank(M) > rank(M without the columns of S). A column is
    a person, the entry his pay, or 1 with ``real=False``."""
    people = sorted({m for run in runs for m in run})
    matrix = [
        [Fraction(int(run[m]) if real else 1) if m in run else Fraction(0) for m in people] for run in runs
    ]
    full = rank(matrix)
    for some in itertools.combinations(people, min(below - 1, len(people))):
        kept = [n for n, m in enumerate(people) if m not in some]
        if full > rank([[row[n] for n in kept] for row in matrix]):
            return True
    return False


def seen(runs: Sequence[Run], below: int = 3) -> bool:
    """As the service does: each run is judged against the visible ones; hidden ones do not count. True: at
    least one of them was hidden."""
    visible: list[Run] = []
    for run in runs:
        if len(run) >= below and not reveals(visible, run, below=below):
            visible.append(run)
    return len(visible) < len(runs)


BASE = group("ABCDE")
SEVEN = group("ABCDEFG")
ATTACKS: dict[str, list[Run]] = {
    "one joiner": [BASE, group("ABCDEF")],
    "one leaver": [BASE, group("ABCD")],
    "two joiners": [BASE, group("ABCDEFG")],
    "one swapped for another": [BASE, group("ABCDF")],
    "one pay rise": [BASE, group("ABCDE", A=1.1)],
    "two pay rises": [BASE, group("ABCDE", A=1.1, B=1.2)],
    "a joiner while everybody gets a rise": [group("ABCD"), group("ABCDE", 1.2)],
    "a joiner while everybody gets another rise": [
        group("ABCD"), group("ABCDE", A=1.11, B=1.23, C=1.37, D=1.42),
    ],
    # REV-1241, -1242: the start day of a rise is no input any more, only the pay in the two runs
    "a general rise that one does not get": [SEVEN, group("ABCDEFG", 1.2, G=1)],
    "a general rise with another percentage for one": [SEVEN, group("ABCDEFG", 1.2, G=1.25)],
    "a general rise with another percentage for two": [SEVEN, group("ABCDEFG", 1.2, F=1.1, G=1.3)],
    # five of the same pay and one other person: any two different pays lie on one line
    "five of the same pay, one other gets no rise": [
        {**dict.fromkeys((A, B, C, D, E), 1e9), F: 2e9}, {**dict.fromkeys((A, B, C, D, E), 1.2e9), F: 2e9},
    ],
    "a slightly different percentage for one": [SEVEN, group("ABCDEFG", 1.2, G=1.201)],
    "two general rises, one person got one": [SEVEN, group("ABCDEFG", 1.2 * 1.15, G=1.15)],
    "a general cut that one does not get": [SEVEN, group("ABCDEFG", 0.9, G=1)],
    "a general rise and one leaver": [SEVEN, group("ABCDEF", 1.2)],
    "a general rise, one joiner, one other percentage": [group("ABCDEFG"), group("ABCDEFGH", 1.2, G=1.3)],
    # "10 % and 60 million", known to everybody; one does not get it
    "a rise with a fixed amount that one does not get": [
        SEVEN, {m: round(v * 1.1) + 6e7 if m != G else v for m, v in SEVEN.items()},
    ],
    "a fixed amount for all but one": [SEVEN, {m: v + 6e7 if m != G else v for m, v in SEVEN.items()}],
    "a rise in two groups that share all but one": [group("ABCDEFG"), group("BCDEFG", 1.2)],
    "two groups that share all but one": [group("ABCD"), group("BCD")],
    # A+B+C+D, E+F+G+H and A+..+G: no pair differs by fewer than 3 persons, the three give H
    "three runs": [group("ABCD"), group("EFGH"), group("ABCDEFG")],
    # rows 1 + 2 - 3 = 2 x D
    "three runs, one person twice": [group("ABCD"), group("DEFG"), group("ABCEFG")],
    # the third run after a general rise: 1.2 x (row 1 + row 2) - row 3 = 1.2 x H
    "three runs and a general rise": [group("ABCD"), group("EFGH"), group("ABCDEFG", 1.2)],
    # nobody joins or leaves; C did not get the rise: 1.2 x (row 1 + row 2) - row 3 = 0.2 x C
    "three runs, a rise that one did not get": [group("ABCD"), group("EFGH"), group("ABCDEFGH", 1.2, C=1)],
    # two known rises: D stands out in 1.32 x (row 1 + row 2 / 1.1) - row 3
    "three runs, a rise between each": [group("ABCD"), group("EFGH", 1.1), group("ABCDEFGH", 1.32, D=1.1)],
    "a group of two": [group("AB")],
}  # fmt: skip
SAFE: dict[str, list[Run]] = {
    "one run": [BASE],
    "the same run again": [BASE, BASE, BASE],
    "three people, no change": [group("ABC"), group("ABC")],
    "groups without a common member": [group("ABCD"), group("EFG")],
    "the same rise for everybody": [BASE, group("ABCDE", 1.2)],
    "the same rise for three people": [group("ABC"), group("ABC", 1.2)],
    "a general rise every year": [group("ABCDE", 1.2**n) for n in range(4)],
    "ten percent and a fixed amount for all": [BASE, {m: round(v * 1.1) + 6e7 for m, v in BASE.items()}],
    "three of eight more": [BASE, group("ABCDEFGH")],
    "three of eight more after a general rise": [BASE, group("ABCDEFGH", 1.2)],
    "three own pay rises": [group("ABCDEFG"), group("ABCDEFG", A=1.1, B=1.17, C=1.31)],
    "two groups and one general rise": [group("ABCD"), group("EFGH"), group("ABCD", 1.2), group("EFGH", 1.2)],
}  # fmt: skip


@pytest.mark.parametrize("name", ATTACKS)
def test_an_attack_is_seen_in_any_order(name: str) -> None:
    for order in itertools.permutations(ATTACKS[name]):
        assert seen(order), name


@pytest.mark.parametrize("name", SAFE)
def test_what_differs_by_three_persons_or_not_at_all_stays_visible(name: str) -> None:
    for order in itertools.permutations(SAFE[name]):
        assert not seen(order), name


def test_no_pair_of_the_three_run_attacks_is_unsafe_alone() -> None:
    names = [n for n in ATTACKS if n.startswith("three runs")]
    assert len(names) == 5
    for name in names:
        for pair in itertools.combinations(ATTACKS[name], 2):
            assert not seen(pair), name


@pytest.mark.parametrize("step", [1, 10_000, 100_000])
def test_rounding_of_the_raised_pay_hides_nobody_who_stands_out_and_no_general_rise(step: int) -> None:
    """The new pay is rounded up to ``step`` rial (100,000 rial is up to 0.008 % of these amounts)."""

    def raised(names: str, rise: float, **own: float) -> Run:
        return {m: float(-(-v // step) * step) for m, v in group(names, rise, **own).items()}

    assert not seen([SEVEN, raised("ABCDEFG", 1.2)])
    assert seen([SEVEN, raised("ABCDEFG", 1.2, G=1)])
    assert seen([SEVEN, raised("ABCDEFG", 1.2, G=1.21)])
    assert seen([group("ABCD"), group("EFGH"), raised("ABCDEFGH", 1.2, C=1)])
    assert not seen([group("ABCD"), raised("ABCD", 1.2), raised("ABCD", 1.44)])


def test_a_coarse_step_does_not_protect_the_one_who_stands_out() -> None:
    """Rounded up to 5 million: with the smallest width alone nearly everybody would stand out."""
    rows = {m: float(-(-v * 6 // 5 // 5_000_000) * 5_000_000) for m, v in SEVEN.items()}
    assert seen([SEVEN, {**rows, G: SEVEN[G]}])


def test_pay_of_zero_and_equal_pay_are_no_error() -> None:
    zero = {**BASE, A: 0.0}
    assert not seen([zero, zero]) and seen([BASE, zero])
    assert not seen([dict.fromkeys(BASE, 0.0), dict.fromkeys(BASE, 0.0)])
    assert not seen([dict.fromkeys(BASE, 1000.0), dict.fromkeys(BASE, 1200.0)])


def test_it_hides_at_least_what_the_definition_hides() -> None:
    """Random small worlds. What the definition calls unsafe, with members only or with the real pay as the
    entries, is always hidden. What is hidden besides must come from the comparison of two runs."""
    rnd = random.Random(20201)  # noqa: S311 - test data
    people = [uuid.UUID(int=n) for n in range(1, 11)]
    count = {True: 0, False: 0}
    for n in range(700):
        pay = {m: rnd.randint(10**7, 3 * 10**7) * 100 for m in people}  # x 1.1 and x 1.2 stay whole
        runs: list[Run] = []
        for step in range(rnd.randint(1, 3)):
            if step and n % 2:
                part = people if n % 4 == 1 else rnd.sample(people, rnd.randint(0, 9))
                pay = {m: v * 11 // 10 if m in part else v for m, v in pay.items()}
            for _ in range(rnd.randint(1, 2)):
                runs.append({m: float(pay[m]) for m in rnd.sample(people, rnd.randint(3, 9))})
        *visible, new = runs
        for below in (2, 3):
            got = reveals(visible, new, below=below)
            exact = any(by_definition(runs, below, real=real) for real in (False, True))
            pair = any(disclosure._stands_out(run, new, below) for run in visible)
            assert got is (exact or pair), runs
            count[got] += 1
    assert min(count.values()) > 100, count


def world(steps: Sequence[dict[str, float]], members: Sequence[str], step: int = 1) -> list[Run]:
    """``steps`` = per run the change of each class since the first run; the classes are A-C, D-F, G-H."""
    classes = {n: c for c in ("ABC", "DEF", "GH") for n in c}
    return [
        {NAMES[n]: float(-(-round((ord(n) - 60) * 10**9 * rise[classes[n]]) // step) * step) for n in names}
        for rise, names in zip(steps, members, strict=True)
    ]


REV_1246: list[dict[str, float]] = [
    {"ABC": 1, "DEF": 1, "GH": 1},
    {"ABC": 1, "DEF": 1.1, "GH": 1.1},
    {"ABC": 1, "DEF": 1.375, "GH": 1.21},
    {"ABC": 1.2, "DEF": 1.71875, "GH": 1.5125},
]


def test_different_percentages_in_several_steps_cancel_exactly() -> None:
    """REV-1246: products of percentages (1.1 x 1.25 = 1.375) are the same number for everybody."""
    runs = world(REV_1246, ["ABDEG", *["ABCDEFGH"] * 3])
    assert by_definition(runs, 3, real=True) and not by_definition(runs, 3, real=False)
    assert not any(disclosure._stands_out(run, runs[3], 3) for run in runs[:3])
    assert seen(runs) and not seen(runs[:3])


@pytest.mark.parametrize("step", [1, 10_000])
def test_random_groups_with_different_percentages_in_several_steps(step: int) -> None:
    """Never visible when the definition calls the unrounded pay unsafe, also when the pay is rounded up."""
    rnd = random.Random(1246)  # noqa: S311 - test data
    unsafe = late = 0
    for _ in range(2000):
        now = {"ABC": Fraction(1), "DEF": Fraction(1), "GH": Fraction(1)}
        steps: list[dict[str, float]] = []
        members: list[str] = []
        for n in range(rnd.randint(2, 5)):
            if n:
                now = {c: v * Fraction(rnd.choice((100, 110, 120, 125)), 100) for c, v in now.items()}
            steps.append({c: float(v) for c, v in now.items()})
            members.append("".join(sorted(rnd.sample("ABCDEFGH", rnd.randint(5, 8)))))
        exact, stored = world(steps, members), world(steps, members, step)
        got = reveals(stored[:-1], stored[-1], below=3)
        if by_definition(exact, 3, real=True):
            assert got, (steps, members)
            unsafe += 1
            late += len(exact) > 3
    assert unsafe > 200 and late > 100, (unsafe, late)


def test_many_different_rises_do_not_join_what_is_far_apart() -> None:
    """REV-1247: 160 other people have rises spread evenly between those of C (17 %) and the others (20 %)."""
    others = [uuid.UUID(int=n) for n in range(100, 300)]
    before = dict.fromkeys(others, 2e9)
    after = {m: 2e9 * (1.2 if n < 40 else 1.17 + 0.03 * (n - 40) / 160) for n, m in enumerate(others)}
    runs = [group("ABCD"), group("EFGH"), before, after, group("ABCDEFGH", 1.2, C=1.17)]
    assert not reveals(runs[:3], runs[3], below=3)
    assert reveals(runs[:4], runs[4], below=3)


@pytest.mark.parametrize("inside", ["_stands_out", "_changes", "_unsafe", "_recognised"])
def test_an_error_report_shows_no_pay(inside: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1248: Django's report of an error at any depth, with the variables of every frame."""

    def broken(*args: object, **_kw: object) -> None:
        raise RuntimeError("synthetic")

    # one level below: the frame of the function itself is in the report as well
    below = {
        "_stands_out": "abs",
        "_changes": "_recognised",
        "_unsafe": "_echelon",
        "_recognised": "_nearest",
    }
    monkeypatch.setattr(disclosure, below[inside], broken, raising=False)
    runs = [group("ABCD"), group("EFGH"), group("ABCDEFGH", 1.2)]
    try:
        reveals([group("ABCD")], group("ABCD", 1.1), below=3)
        reveals(runs[:2], runs[2], below=3)
    except RuntimeError:
        reporter = ExceptionReporter(RequestFactory().get("/"), *sys.exc_info())
    else:
        pytest.fail("no error")
    frames = reporter.get_traceback_frames()
    assert inside in {f["function"] for f in frames}
    ours = [f for f in frames if f["function"] not in ("broken", "test_an_error_report_shows_no_pay")]
    shown = repr([f["vars"] for f in ours])
    assert not [v for run in (*runs, group("ABCD", 1.1)) for v in run.values() if str(int(v)) in shown]


def test_accepted_limit_known_fixed_amounts_that_differ_per_person() -> None:
    """REV-1245, NOT covered: six get 20 % and an allowance for 0 to 3 children, G gets nothing. Whoever
    knows the percentage and the number of children can work out the pay of G."""
    children = {A: 0, B: 1, C: 2, D: 3, E: 0, F: 1}
    after = {m: v if m == G else v * 1.2 + children[m] * 9e7 for m, v in SEVEN.items()}
    assert not seen([SEVEN, after])


def test_a_threshold_that_is_not_built_hides_everything() -> None:
    assert reveals([], BASE, below=4)


def test_the_primes_are_primes() -> None:
    assert [n for n in range(5, 200, 2) if disclosure._is_prime(n)] == [
        n for n in range(5, 200, 2) if all(n % k for k in range(3, n, 2))
    ]
    p = disclosure.random_prime()
    assert p.bit_length() == disclosure.BITS and pow(3, p - 1, p) == 1


def test_the_comparison_stops_wherever_the_time_ends() -> None:
    """REV-1336: every part asks for the time again and again."""

    class Over(Exception):
        pass

    runs = [group("ABCD"), group("EFGH"), group("ABCDEFGH")]
    calls = 0

    def count() -> None:
        nonlocal calls
        calls += 1

    assert not reveals(runs[:2], runs[2], below=3, tick=count)
    assert calls == 2 + 3 + 3 + 3  # each visible run, the rows of check 1, the runs and the rows of check 2
    for last in range(calls):
        left = last

        def tick() -> None:
            nonlocal left
            if left == 0:
                raise Over
            left -= 1

        with pytest.raises(Over):
            reveals(runs[:2], runs[2], below=3, tick=tick)
