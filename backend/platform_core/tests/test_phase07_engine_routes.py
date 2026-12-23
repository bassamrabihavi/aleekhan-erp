"""PHASE_07 / 07.3 part A - which parallel operations work on one unit (REV-0941 to 0944), checked against
routes written from the physical process (``phase07_shop``). "Too high" is an AssertionError of the oracle.
Every route, part and quantity is SYNTHETIC."""

from __future__ import annotations

import os
import random
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

import pytest

from platform_core.engine.errors import AleekhanError
from platform_core.production import route as route_mod
from platform_core.production.book import OrderBook
from platform_core.production.policy import RECOMMENDED
from platform_core.production.refusals import R7
from platform_core.production.route import (
    Decision,
    UnitKind,
    Warning7,
    build_route,
    check_release,
    check_release_confirmed,
)

from .phase07_shop import (
    FAMILIES,
    ROUTES,
    Op,
    Shop,
    Shopfloor,
    bom_is_valid,
    cut,
    floor,
    judge,
    random_floor,
    tail,
)

SCALE = int(os.environ.get("PHASE07_PROPERTY_SCALE", "1"))
RUNS = range(15 * SCALE)
UNCLEAR, PIECES = f"REFUSED:{R7.OPERATION_UNIT_UNCLEAR}", f"REFUSED:{R7.OPERATION_ON_BUILT_IN_PART}"
NO_KIT = f"REFUSED:{R7.KIT_NOT_CONFIRMED}"
# route number -> (as the reviewer wrote it, with a BOM that lists only parts an operation works on)
OTHER_THAN_RIGHT = {
    **dict.fromkeys(("01", "05", "08", "11", "21", "30", "32", "33"), (UNCLEAR, "RIGHT")),
    "03": ("LOW", "RIGHT"),
    "29": ("LOW", "RIGHT"),
    "16": ("LOW", "LOW"),
    "17": ("LOW", "LOW"),
    "23": (PIECES, PIECES),
    "26": (PIECES, PIECES),
    "35": (PIECES, PIECES),
    "23 corrected": (UNCLEAR, "RIGHT"),
    "41": (NO_KIT, NO_KIT),  # the start cuts the body: nobody can confirm it as a kit
    "42": (NO_KIT, NO_KIT),
}


def expected(name: str) -> tuple[str, str]:
    number = " ".join(name.split(",")[0].split()[:2])
    return OTHER_THAN_RIGHT.get(number if "corrected" in number else name[:2], ("RIGHT", "RIGHT"))


def warnings(facts: Any) -> dict[Warning7, tuple[Any, ...]]:
    return dict(check_release(facts, uom="PIECE").warnings)


def test_every_bom_is_one_that_engineering_accepts() -> None:
    for name, f in [*ROUTES.items(), *((n, x) for n, pair in FAMILIES.items() for x in pair)]:
        assert bom_is_valid(f), name
    assert all(bom_is_valid(random_floor(random.Random(n))) for n in range(500))  # noqa: S311
    nested = floor({"body": ("root", 1), "zip": ("body", 1)}, cut("cb", "body"), *tail("cb", "body"))
    assert not bom_is_valid(nested)  # the check itself works


@pytest.mark.parametrize("name", ROUTES)
def test_the_reviewers_routes(name: str) -> None:
    f = ROUTES[name]
    if name[:2] in ("41", "42"):
        assert judge(f.named(cb="body"), RUNS) == "RIGHT"  # what engineering writes
    if name[:2] not in ("41", "42"):  # there the body is in the BOM and nobody names it: that is the case
        assert judge(f.only_used_parts(), RUNS) == expected(name)[1]
    assert judge(f, RUNS) == expected(name)[0]


@pytest.mark.parametrize("name", FAMILIES)
def test_the_family_routes_of_tc_01_are_released_and_counted_right(name: str) -> None:
    full, short = FAMILIES[name]
    found = check_release(full.facts, uom=full.uom)
    assert found.refused_choices == () and found.all_choices_tried
    assert Warning7.COUNTED_AS_ONE_UNIT not in dict(found.warnings)
    assert found.units[full.ops[0].id] == (UnitKind.PRODUCT if "line" in name else UnitKind.KIT)
    assert len(found.sections) == (name == "POCKET parallel")
    # a batch that skips the optional steps has the route that was written without them
    skipped = build_route(full.facts, {o.id: Decision.SKIP for o in full.ops if "O" in o.flags})
    plain = build_route(short.facts)
    assert (dict(skipped.m), dict(skipped.pred), skipped.sections) == (
        dict(plain.m),
        dict(plain.pred),
        plain.sections,
    )
    assert judge(full, RUNS) == judge(short, RUNS) == "RIGHT"


def spoil_at(f: Shopfloor, one: str, two: str, kits: Sequence[str] | None = None) -> Shop:
    """10 products up to two parallel operations; a different unit is spoiled at each."""
    shop = Shop(f, 10, random.Random(1), kits)  # noqa: S311 - synthetic
    for o in shop.order:
        if o in (one, two):
            break
        for _ in range(shop.b.ceilings()[o]):
            assert shop.act(o, good=True)
    assert shop.act(one, good=False) and shop.act(two, good=False)
    return shop


@pytest.mark.parametrize(
    ("name", "one", "two"),
    [
        ("02", "paint", "zend"),  # REV-0941: zip fixed on the body, then work on both
        ("13", "polish", "punch"),
        ("20", "eb", "eh"),
        ("36", "z", "t"),  # REV-0942: an assembly without a part before
        ("38", "z", "t"),  # REV-0943: both fixed on the cut body
        ("40", "paint", "zend"),
        ("41", "z", "t"),
        ("42", "z", "t"),
    ],
)
def test_ten_bags_one_spoiled_at_each_of_two_parallel_operations_are_eight(
    name: str, one: str, two: str
) -> None:
    f = by_number(name)
    shop = spoil_at(f.named(cb="body") if name in ("41", "42") else f, one, two)
    shop.drain()
    assert shop.done == shop.b.finished == shop.b.attainable == 8


def test_two_handles_of_two_bags_are_two_bags() -> None:
    """REV-0941, one line: a handle of bag A and one of bag B spoiled after both were fixed. By the piece this
    is not countable, by the assembly it is."""
    f = ROUTES["26 two handles on the body, then handle work"]
    with pytest.raises(AleekhanError) as exc:
        check_release(f.facts, uom="PIECE")
    assert [e.field for e in exc.value.errors] == ["operation:eh", "operation:fix"]
    assert "name the assembly" in str(exc.value.detail)
    book = OrderBook(10, RECOMMENDED)  # no kit in this route

    b = book.create_batch(10, ROUTES["26 corrected, the assembly is named"].facts)
    for o, n in (("cb", 10), ("ch", 20), ("fix", 10)):
        book.output(b, o, n, key=o)
    book.scrap(b, "eh", 1, key="A")
    book.scrap(b, "eh", 1, key="B")
    assert book.batches[b].attainable == 8


def test_a_refused_split_names_the_operations_and_the_parts_to_complete() -> None:
    with pytest.raises(AleekhanError) as exc:
        check_release(ROUTES["05 paint and stamp in parallel, lining"].facts, uom="PIECE")
    fields = {e.field for e in exc.value.errors}
    assert {x for x in fields if x.startswith("node:")} == {"node:handle", "node:zip"}
    assert len({x for x in fields if x.startswith("operation:")}) == 2


def test_rev_0944_a_low_count_names_the_parallel_operations_and_the_parts() -> None:
    seen = warnings(ROUTES["16 no part named anywhere"].facts)
    assert set(seen[Warning7.COUNTED_AS_ONE_UNIT]) == {"b", "l"}
    seen = warnings(ROUTES["03 the same from a kit"].facts)
    assert set(seen[Warning7.PART_WITHOUT_OPERATION]) == {"lining", "handle"}


def test_a_cutting_step_that_names_no_part_is_not_released_as_a_kit() -> None:
    """``mat`` cuts the zip and nobody writes it; the body is fixed to that zip while the zip is worked on.
    The graph is the one of an ordinary kit. Whoever confirms it says something untrue and gets 9 instead of
    8; whoever does not is told which operation needs its part."""
    f = floor(
        {"body": ("root", 1), "zip": ("root", 1)},
        Op("mat", None, gives={"zip": 1}),
        Op("on", "body", "mat", "zip"),
        Op("end", "zip", "mat", "zip"),
        Op("asm", None, "on end", "zip:on,end", {}, {"bag": 1}),
        *tail("asm", "bag"),
    )
    found = check_release(f.facts, uom="PIECE")
    assert found.kits == ("mat",) and f.material_steps == ()
    assert "mat" in dict(found.warnings)[Warning7.OPERATION_WITHOUT_PART]
    with pytest.raises(AleekhanError) as exc:
        check_release_confirmed(f.facts, uom="PIECE", confirmed_kits=[])
    assert [(e.field, e.code) for e in exc.value.errors] == [("operation:mat", R7.KIT_NOT_CONFIRMED)]
    assert judge(f, RUNS) == NO_KIT and judge(f.named(mat="zip"), RUNS) == "RIGHT"
    shop = spoil_at(f, "on", "end", kits=["mat"])
    assert (shop.b.attainable, shop.possible()) == (9, 8)  # the price of a false statement


def test_the_confirmed_kits_are_exactly_the_derived_ones() -> None:
    f = FAMILIES["BAG parallel"][0]
    kits = ("BAG-010", "BAG-020")

    def differs(*confirmed: str) -> list[str]:
        with pytest.raises(AleekhanError) as exc:
            check_release_confirmed(f.facts, uom=f.uom, confirmed_kits=confirmed)
        assert {e.code for e in exc.value.errors} == {R7.KIT_NOT_CONFIRMED}
        return [e.field for e in exc.value.errors]

    assert check_release_confirmed(f.facts, uom=f.uom, confirmed_kits=kits[::-1]).kits == kits
    assert differs() == ["operation:BAG-010", "operation:BAG-020"]
    assert differs("BAG-010") == ["operation:BAG-020"]
    assert differs(*kits, "BAG-070", "unknown") == ["operation:BAG-070", "operation:unknown"]
    # a batch is checked as well: more choices can exist than the release tried
    book = OrderBook(4, RECOMMENDED, ["BAG-010"])
    with pytest.raises(AleekhanError) as exc:
        book.create_batch(4, f.facts)
    assert exc.value.errors[0].field == "operation:BAG-020"
    b = book.create_batch(4, f.facts, {"BAG-020": Decision.SKIP})
    with pytest.raises(AleekhanError) as exc:
        book.decide_route(b, "BAG-020", Decision.EXECUTE)
    assert exc.value.errors[0].code == R7.KIT_NOT_CONFIRMED


# ------------------------------------------------------------------------------- random physical processes
def play_random(seeds: range) -> Counter[str]:
    seen: Counter[str] = Counter()
    for seed in seeds:
        seen[judge(random_floor(random.Random(seed)), range(4))] += 1  # noqa: S311 - synthetic
    return seen


@pytest.mark.parametrize("part", range(4))  # four parts, so that a long run can use several cores
def test_random_processes_are_never_counted_too_high(part: int) -> None:
    n = 150 * SCALE
    seen = play_random(range(part * n, part * n + n))
    assert seen["RIGHT"] > n / 2, seen  # it is no promise about an empty set
    assert seen["LOW"] < n / 20, seen
    assert seen[NO_KIT] > n / 100, seen
    assert set(seen) <= {"RIGHT", "LOW", UNCLEAR, NO_KIT, f"REFUSED:{R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED}"}, (
        seen
    )


# ------------------------------------------------------------------------------- mutations
def siblings_are_forgotten(mp: pytest.MonkeyPatch) -> None:
    """REV-0941 to 0943: two different named parts are always two units."""
    old = route_mod._shared_pairs

    def blind(order: Any, units: Any, *rest: Any) -> Any:
        def apart(a: Any, b: Any) -> bool:
            return None not in (units[a].node, units[b].node) and units[a].node != units[b].node

        return {p: x for p, x in old(order, units, *rest).items() if not apart(*p)}

    mp.setattr(route_mod, "_shared_pairs", blind)


def unnamed_work_makes_nothing(mp: pytest.MonkeyPatch) -> None:
    """An operation without a part is always only material."""
    old = route_mod._units

    def blind(*args: Any) -> Any:
        kit = UnitKind.KIT
        return {
            o: replace(u, kind=kit, holds=0) if u.kind in (UnitKind.SET, UnitKind.PRODUCT) else u
            for o, u in old(*args).items()
        }

    mp.setattr(route_mod, "_units", blind)


def missing_parts_are_not_noticed(mp: pytest.MonkeyPatch) -> None:
    """A kit is believed although a part of the BOM is named nowhere."""
    old = route_mod._shared_pairs
    mp.setattr(route_mod, "_shared_pairs", lambda *a: {p: x for p, x in old(*a).items() if not x})


def pieces_of_a_unit_are_accepted(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(route_mod, "_work_on_pieces", lambda *_: ())


def by_number(number: str) -> Shopfloor:
    return next(x for n, x in ROUTES.items() if n.startswith(number))


MUTATIONS: list[tuple[Callable[[pytest.MonkeyPatch], None], Shopfloor]] = [
    *((siblings_are_forgotten, by_number(n)) for n in ("02", "36", "38")),  # REV-0941, 0942, 0943
    (unnamed_work_makes_nothing, by_number("26").named(fix=None)),
    (missing_parts_are_not_noticed, by_number("41")),  # helps when a person confirmed too much
    (pieces_of_a_unit_are_accepted, by_number("26")),
]


@pytest.mark.parametrize(("mutation", "f"), MUTATIONS)
def test_a_switched_off_rule_is_noticed(mutation: Any, f: Shopfloor, monkeypatch: pytest.MonkeyPatch) -> None:
    assert judge(f, RUNS, careless=True) in ("RIGHT", PIECES)
    mutation(monkeypatch)
    with pytest.raises(AssertionError):
        judge(f, RUNS, careless=True)
