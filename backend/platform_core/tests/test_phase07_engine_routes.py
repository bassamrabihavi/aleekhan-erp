"""PHASE_07 / 07.3 part A - which parallel operations work on one unit (REV-0941 to 0944), checked against
routes written from the physical process (``phase07_shop``). "Too high" is an AssertionError of the oracle.
Every route, part and quantity is SYNTHETIC."""

from __future__ import annotations

import os
import random
from collections import Counter
from collections.abc import Callable, Hashable, Sequence
from dataclasses import replace
from types import SimpleNamespace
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
from platform_core.production.separate import SeparateKind, in_id_order, separate_lines

from .phase07_shop import (
    FAMILIES,
    READY,
    ROUTES,
    SEPARATE,
    Op,
    Shop,
    Shopfloor,
    bom_is_valid,
    cut,
    floor,
    judge,
    random_floor,
    random_process,
    tail,
)

SCALE = int(os.environ.get("PHASE07_PROPERTY_SCALE", "1"))
RUNS = range(15 * SCALE)
UNCLEAR, PIECES = f"REFUSED:{R7.OPERATION_UNIT_UNCLEAR}", f"REFUSED:{R7.OPERATION_ON_BUILT_IN_PART}"
UNTRUE = f"REFUSED:{R7.SEPARATE_PIECES_NOT_CONFIRMED}"
GROUPS = f"REFUSED:{R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED}"
# route number -> (as the reviewer wrote it, with a BOM that lists only parts an operation works on)
OTHER_THAN_RIGHT = {
    "16": ("LOW", "LOW"),
    "17": ("LOW", "LOW"),
    "23": (PIECES, PIECES),
    "26": (PIECES, PIECES),
    "35": (PIECES, PIECES),
    "41": (UNTRUE, UNTRUE),  # the start cuts the body, and both work on it
    "42": (UNTRUE, UNTRUE),
}


def expected(name: str) -> tuple[str, str]:
    number = " ".join(name.split(",")[0].split()[:2])
    return OTHER_THAN_RIGHT.get(number if "corrected" in number else name[:2], ("RIGHT", "RIGHT"))


def warnings(facts: Any) -> dict[Warning7, tuple[Any, ...]]:
    return dict(check_release(facts, uom="PIECE").warnings)


def test_every_bom_is_one_that_engineering_accepts() -> None:
    for name, f in [
        *ROUTES.items(),
        *READY.items(),
        *SEPARATE.items(),
        *((n, x) for n, pair in FAMILIES.items() for x in pair),
    ]:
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


def spoil_at(f: Shopfloor, one: str, two: str) -> Shop:
    """10 products up to two parallel operations; a different unit is spoiled at each.
    Every pair is confirmed, true or not."""
    shop = Shop(f, 10, random.Random(1))  # noqa: S311 - synthetic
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
    right = ROUTES["26 corrected, the assembly is named"].facts
    book = OrderBook(10, RECOMMENDED, check_release(right, uom="PIECE").pairs)
    b = book.create_batch(10, right)
    for o, n in (("cb", 10), ("ch", 20), ("fix", 10)):
        book.output(b, o, n, key=o)
    book.scrap(b, "eh", 1, key="A")
    book.scrap(b, "eh", 1, key="B")
    assert book.batches[b].attainable == 8


EIGHT = ("01", "05", "08", "11", "21", "30", "32", "33")


@pytest.mark.parametrize("number", EIGHT)
def test_rev_0952_a_part_without_an_operation_is_a_warning(number: str) -> None:
    """Refused before; the parts are bought in or forgotten, which says nothing about the operations named."""
    f = by_number(number)
    named = {o.part for o in f.ops}
    nobody = tuple(n for n in f.bom if n not in named and f.bom[n][0] == "root")
    assert warnings(f.facts).get(Warning7.PART_WITHOUT_OPERATION, ()) == nobody
    assert nobody
    assert judge(f, RUNS) == "RIGHT"


def test_rev_0944_a_low_count_names_the_parallel_operations_and_the_parts() -> None:
    seen = warnings(ROUTES["16 no part named anywhere"].facts)
    assert set(seen[Warning7.COUNTED_AS_ONE_UNIT]) == {"b", "l"}


def test_a_cutting_step_that_names_no_part_is_not_released() -> None:
    """``mat`` cuts the zip and nobody writes it; the body is fixed to that zip while the zip is worked on."""
    f = floor(
        {"body": ("root", 1), "zip": ("root", 1)},
        Op("mat", None, gives={"zip": 1}),
        Op("on", "body", "mat", "zip"),
        Op("end", "zip", "mat", "zip"),
        Op("asm", None, "on end", "zip:on,end", {}, {"bag": 1}),
        *tail("asm", "bag"),
    )
    assert judge(f, RUNS) == UNTRUE and judge(f.named(mat="zip"), RUNS) == "RIGHT"
    shop = spoil_at(f, "on", "end")
    assert (shop.b.attainable, shop.possible()) == (9, 8)  # the price of a false statement


@pytest.mark.parametrize(
    ("number", "one", "two", "correct"),
    [
        ("50", "pb", "gl", {"gl": "body"}),
        ("51", "pb", "gl", {"fz": "body", "gl": "body"}),
        ("52", "fz", "gl", {"fz": "body", "gl": "body"}),
        ("53", "pb", "gl", None),
        ("58", "PCK-030", "PCK-040", None),
    ],
)
def test_rev_0951_work_on_one_ready_made_piece_is_not_released(
    number: str, one: str, two: str, correct: dict[str, str] | None
) -> None:
    """Nothing is cut or joined at the start, and still both operations work on one body. An honest person
    does not confirm the pair; whoever does gets 9 instead of 8. Naming the same part on both, or on the
    start, counts one unit."""
    f = by_number(number, READY)
    lines = check_release(f.facts, uom=f.uom).separate
    untrue = [x for x in lines if x.pair not in f.true_pairs(lines)]
    assert len(untrue) == 1
    assert {one, two} <= {*untrue[0].first_operations, *untrue[0].second_operations}
    with pytest.raises(AleekhanError) as exc:
        check_release_confirmed(f.facts, uom=f.uom, confirmed_pairs=f.true_pairs(lines))
    a, b = untrue[0].pair
    assert [(e.field, e.code) for e in exc.value.errors] == [
        (f"pair:{a}:{b}", R7.SEPARATE_PIECES_NOT_CONFIRMED)
    ]
    assert "name the same part" in str(exc.value.detail)
    assert judge(f, RUNS) == UNTRUE
    shop = spoil_at(f, one, two)
    assert (shop.b.attainable, shop.possible()) == (9, 8)
    if number == "53":  # two starts: the same name alone is refused and says what is missing
        with pytest.raises(AleekhanError) as exc:
            check_release(f.named(gl="body").facts, uom=f.uom)
        assert "one common operation" in str(exc.value.detail)
        first = Op("chk", "body", gives={"body": 1})
        ops = (first, *(replace(o, preds="chk") if not o.preds else o for o in f.ops))
        right = replace(f, ops=ops, stock={})
    elif number == "58":  # the slots are cut between the start and PCK-030: the body gets its own check
        with pytest.raises(AleekhanError) as exc:
            check_release(f.named(**{"PCK-030": "body"}).facts, uom=f.uom)
        assert "one common operation directly before it" in str(exc.value.detail)
        body = Op("PCK-012", "body", "PCK-010", "body")
        new = {"PCK-030": "PCK-012 PCK-020-slot", "PCK-040": "PCK-012"}
        moved = [replace(o, preds=new[o.id], hand="body:PCK-012") if o.id in new else o for o in f.ops]
        right = replace(f, ops=(moved[0], body, *moved[1:]))
    else:
        right = f.named(**(correct or {}))
    assert judge(right, RUNS) == "RIGHT"
    shop = spoil_at(right, one, two)
    assert (shop.b.attainable, shop.possible()) == (8, 8)


@pytest.mark.parametrize("name", SEPARATE)
def test_common_cutting_and_real_separate_pieces_are_confirmed_and_right(name: str) -> None:
    assert judge(SEPARATE[name], RUNS) == "RIGHT"


def test_several_pieces_of_a_ready_made_product_are_not_loose() -> None:
    """A bag comes in with both handles on. "Paint handle" counts 2 per bag; a handle of bag A and one of
    bag B spoiled are two bags, not one. No parallel operation is there, so the line is about the
    pieces."""
    f = floor(
        {"body": ("root", 1), "handle": ("root", 2)},
        Op("chk", None, gives={"bag0": 1}),
        Op("paint", "handle", "chk", "bag0"),
        Op("asm", None, "paint", "bag0:paint", {}, {"bag": 1}),
        *tail("asm", "bag"),
    )
    (line,) = check_release(f.facts, uom="PIECE").separate
    assert (line.kind, line.pair) == (SeparateKind.PIECES, ("asm", "paint"))
    assert f.true_pairs([line]) == [] and judge(f, RUNS) == UNTRUE
    book = OrderBook(10, RECOMMENDED, [line.pair])
    b = book.create_batch(10, f.facts)
    book.output(b, "chk", 10, key="c")
    book.scrap(b, "paint", 1, key="A")
    book.scrap(b, "paint", 1, key="B")
    assert book.batches[b].attainable == 9  # the price of a false statement: 8 bags are left
    assert judge(f.named(paint=None), RUNS) == "RIGHT"


def test_the_confirmed_pairs_are_exactly_the_derived_ones() -> None:
    f = FAMILIES["BAG parallel"][0]
    lines = check_release(f.facts, uom=f.uom).separate
    by_pair = {x.pair: x for x in lines}
    pairs = tuple(by_pair)
    kit, handle = ("BAG-020", "BAG-060-zip"), ("BAG-030-handle", "BAG-070")
    assert pairs == (
        kit,
        ("BAG-030-body", "BAG-030-handle"),
        ("BAG-030-body", "BAG-030-front"),
        ("BAG-030-front", "BAG-030-handle"),
        handle,
    )
    assert "BAG-050" in by_pair[kit].first_operations and by_pair[kit].second_operations == ("BAG-060-zip",)
    assert by_pair[handle].kind == SeparateKind.PIECES

    def differs(*confirmed: tuple[str, str]) -> list[str]:
        with pytest.raises(AleekhanError) as exc:
            check_release_confirmed(f.facts, uom=f.uom, confirmed_pairs=confirmed)
        assert {e.code for e in exc.value.errors} == {R7.SEPARATE_PIECES_NOT_CONFIRMED}
        return [e.field for e in exc.value.errors]

    turned = [(b, a) for a, b in reversed(pairs)]  # the order says nothing
    assert check_release_confirmed(f.facts, uom=f.uom, confirmed_pairs=turned).pairs == pairs
    assert differs() == [f"pair:{a}:{b}" for a, b in pairs]
    assert differs(*pairs[1:]) == ["pair:BAG-020:BAG-060-zip"]
    assert differs(*pairs, ("x", "BAG-070")) == ["pair:BAG-070:x"]
    # a batch is checked as well, whatever it chose
    book = OrderBook(4, RECOMMENDED, pairs[1:])
    skip: dict[Hashable, Decision] = {"BAG-020": Decision.SKIP}
    for choice in ({}, skip):
        with pytest.raises(AleekhanError) as exc:
            book.create_batch(4, f.facts, choice)
        assert exc.value.errors[0].field == "pair:BAG-020:BAG-060-zip"
    book = OrderBook(4, RECOMMENDED, pairs)
    b = book.create_batch(4, f.facts, {"BAG-020": Decision.SKIP})
    book.decide_route(b, "BAG-020", Decision.EXECUTE)


def test_a_choice_that_makes_two_branches_parallel_on_their_own_needs_its_pair() -> None:
    """Gluing the parts together is optional. Without it body and lining work are counted apart: the
    release asks for it, and a batch that skips the gluing is refused without the pair."""
    f = floor(
        {"body": ("root", 1), "lining": ("root", 1)},
        Op("mat", None),
        Op("glue", "root", "mat", flags="O"),
        Op("pb", "body", "glue"),
        Op("gl", "lining", "glue"),
        Op("asm", None, "pb gl"),
        *tail("asm", "bag"),
    )
    assert check_release(f.facts, uom="PIECE").pairs == (("gl", "pb"),)
    book = OrderBook(4, RECOMMENDED)
    b = book.create_batch(4, f.facts)  # glued: one unit, no statement is used
    with pytest.raises(AleekhanError) as exc:
        book.decide_route(b, "glue", Decision.SKIP)
    assert exc.value.errors[0].code == R7.SEPARATE_PIECES_NOT_CONFIRMED


def test_a_choice_beyond_those_tried_is_refused_when_it_needs_another_pair() -> None:
    """More than 64 combinations: only leaving out exactly these two of eight makes the branches separate."""
    free = [Op(f"free{i}", None, f"free{i - 1}" if i else "mat", flags="O") for i in range(6)]
    f = floor(
        {"body": ("root", 1), "lining": ("root", 1)},
        Op("mat", None),
        *free,
        Op("g1", "root", "free5", flags="O"),
        Op("g2", "root", "g1", flags="O"),
        Op("pb", "body", "g2"),
        Op("gl", "lining", "g2"),
        Op("asm", None, "pb gl"),
        *tail("asm", "bag"),
    )
    choice: dict[Hashable, Decision] = {"g1": Decision.SKIP, "g2": Decision.SKIP}
    found = check_release(f.facts, uom="PIECE")
    assert not found.all_choices_tried
    with pytest.raises(AleekhanError) as exc:
        OrderBook(4, RECOMMENDED).create_batch(4, f.facts, choice)
    assert exc.value.errors[0].field == "pair:gl:pb"
    # the same when the release did not come across it at all
    route = build_route(f.facts, choice)
    none = separate_lines(["pb", "gl"], {"pb": [], "gl": []}, [], [])
    assert none.needed(route.apart, route.several) == ([], [("gl", "pb")])


def _implied(order: Sequence[Any], succ: Any, found: Any) -> set[frozenset[Any]]:
    """Every pair the lines state, read from the lines alone."""
    return {
        frozenset((a, b))
        for x in found.lines
        if x.kind == SeparateKind.PARALLEL
        for a in x.first_operations
        for b in x.second_operations
        if in_id_order(a, b) not in x.one_unit
    }


@pytest.mark.parametrize("seed", range(120 * SCALE))
def test_the_lines_state_every_separation_and_none_can_be_left_out(seed: int) -> None:
    """Over arbitrary graphs and arbitrary sets of parallel pairs, more than real routes can have."""
    r = random.Random(seed)  # noqa: S311 - synthetic
    n = r.randint(2, 14)
    ids = [f"{r.random():.6f}" for _ in range(n)]
    p = r.choice([0.1, 0.2, 0.4])
    succ = {a: [b for b in ids[i + 1 :] if r.random() < p] for i, a in enumerate(ids[:-1])}
    succ = {a: s or [ids[-1]] for a, s in succ.items()} | {ids[-1]: []}
    after: dict[str, set[str]] = {}
    for a in reversed(ids):
        after[a] = set(succ[a]).union(*(after[s] for s in succ[a]))
    parallel = [(a, b) for i, a in enumerate(ids) for b in ids[i + 1 :] if b not in after[a]]
    used = [x for x in parallel if r.random() < 0.8]
    many = {a for a in ids[:-1] if r.random() < 0.3}
    graph: Any = succ
    found = separate_lines(ids, graph, used, many)
    assert _implied(ids, succ, found) == set(map(frozenset, used))
    assert len({x.pair for x in found.lines}) == len(found.lines)
    assert all(str(x.first) < str(x.second) for x in found.lines)
    loose = [x for x in found.lines if x.kind == SeparateKind.PIECES]
    stated = [set(x.first_operations + x.second_operations) & many for x in loose]
    assert set().union(*stated) == many
    for i, x in enumerate(found.lines):
        rest = replace(found, lines=found.lines[:i] + found.lines[i + 1 :])
        if x.kind == SeparateKind.PARALLEL:
            assert _implied(ids, succ, rest) < _implied(ids, succ, found)
            assert not {*x.first_operations} & {*x.second_operations}
    assert all(set().union(*stated[:i], *stated[i + 1 :]) < many for i in range(len(stated)))


@pytest.mark.parametrize("name", [*ROUTES, *FAMILIES])
def test_the_lines_of_a_route_state_what_its_count_uses(name: str) -> None:
    """Two parallel operations are either one unit in a section, or an operation of a confirmed line."""
    f = ROUTES.get(name) or FAMILIES[name][0]
    if expected(name)[0] == PIECES:
        return
    route, found = build_route(f.facts), check_release(f.facts, uom=f.uom)
    stated = _implied((), {}, replace_lines(found))
    behind = {o: route.behind(o) for o in route.order}
    for i, a in enumerate(route.order):
        assert route.m[a] == 1 or any(
            a in x.first_operations + x.second_operations
            for x in found.separate
            if x.kind == SeparateKind.PIECES
        )
        for b in route.order[i + 1 :]:
            if b in behind[a]:
                continue
            section = a in route.place and b in route.place and route.place[a][0] is route.place[b][0]
            assert section != (frozenset((a, b)) in stated), (a, b)


def replace_lines(found: Any) -> Any:
    return SimpleNamespace(lines=found.separate)


def test_two_parallel_groups_after_one_another_need_a_joining_step() -> None:
    f = floor(
        {"body": ("root", 1)},
        cut("cb", "body"),
        *(Op(o, "body", "cb", "body") for o in ("a", "b")),
        *(Op(o, "body", "a b", "body:a,b") for o in ("c", "d")),
        Op("asm", None, "c d", "body:c,d", {}, {"bag": 1}),
        *tail("asm", "bag"),
    )
    with pytest.raises(AleekhanError) as exc:
        check_release(f.facts, uom="PIECE")
    assert exc.value.errors[0].code == R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED
    assert "put a joining step (for example a check) between them" in str(exc.value.detail)
    ops = []
    for o in f.ops:
        if o.id == "c":
            ops.append(Op("check", "body", "a b", "body:a,b"))
        ops.append(replace(o, preds="check", hand="body:check") if o.id in ("c", "d") else o)
    assert judge(replace(f, ops=tuple(ops)), RUNS) == "RIGHT"


def test_rev_0953_attainable_can_be_too_high_on_the_way_but_finished_never() -> None:
    """Zip and handles go on one body in parallel, 5 bodies and 4 sets of each. If the zips go on bodies 1
    to 4 and the handles on 2 to 5, only 3 bags can be made, and no count shows it."""
    f = floor(
        {"body": ("root", 1), "zip": ("root", 1), "handle": ("root", 1)},
        *(cut(f"c{n[0]}", n) for n in ("body", "zip", "handle")),
        Op("z", "zip", "cb cz", "body", {"zip": 1}),
        Op("h", "handle", "cb ch", "body", {"handle": 1}),
        Op("asm", None, "z h", "body:z,h", {}, {"bag": 1}),
        *tail("asm", "bag"),
    )
    assert judge(f, RUNS) == "RIGHT"  # who takes bodies that passed the other branch first has no mix
    over = 0
    for seed in range(40 * SCALE):
        r = random.Random(seed)  # noqa: S311 - synthetic
        shop = Shop(f, 5, r, first_marked=False)
        for o in ("cz", "ch"):
            assert shop.act(o, good=False)
        for _ in range(60):
            shop.act(r.choice(shop.order), good=True)
            real = shop.possible()
            assert shop.b.finished == shop.done <= real
            over += shop.b.attainable > real
        shop.drain()
        assert shop.b.finished == shop.done <= 4
    assert over, "the mix never happened"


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
    assert set(seen) <= {"RIGHT", "LOW", UNCLEAR, UNTRUE, GROUPS}, seen


@pytest.mark.parametrize("part", range(4))
@pytest.mark.parametrize("ready", ["", "kit", "stock"])
def test_the_reviewers_processes_with_an_honest_person_are_never_too_high(ready: str, part: int) -> None:
    """REV-0951. The person answers from the objects, not from the engine. Without ready-made pieces
    nothing is refused as untrue; with them, a pair is untrue again and again, and only then."""
    n = 60 * SCALE
    seen: Counter[str] = Counter()
    for seed in range(part * n, part * n + n):
        f = random_process(random.Random(seed), ready)  # noqa: S311 - synthetic
        assert bom_is_valid(f)
        seen[judge(f, range(4))] += 1
    assert seen["RIGHT"] > n / 2, seen
    assert seen["LOW"] <= n / 20, seen
    assert (seen[UNTRUE] > 0) == bool(ready), seen
    assert ready or not seen[UNCLEAR], seen
    assert set(seen) <= {"RIGHT", "LOW", UNCLEAR, UNTRUE, GROUPS}, seen


@pytest.mark.parametrize("ready", ["kit", "stock"])
def test_the_question_is_needed(ready: str) -> None:
    """Whoever confirms everything gets counts that are too high."""
    high = 0
    for seed in range(120):
        try:
            judge(random_process(random.Random(seed), ready), range(4), careless=True)  # noqa: S311
        except AssertionError:
            high += 1
    assert high


# ------------------------------------------------------------------------------- mutations
def siblings_are_forgotten(mp: pytest.MonkeyPatch) -> None:
    """REV-0941 to 0943: two different named parts are always two units."""
    old = route_mod._parallel_pairs

    def blind(order: Any, units: Any, *rest: Any) -> Any:
        def differ(a: Any, b: Any) -> bool:
            return None not in (units[a].node, units[b].node) and units[a].node != units[b].node

        shared, apart = old(order, units, *rest)
        moved = tuple(p for p in shared if differ(*p))
        return {p: x for p, x in shared.items() if p not in moved}, (*apart, *moved)

    mp.setattr(route_mod, "_parallel_pairs", blind)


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


def pieces_of_a_unit_are_accepted(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(route_mod, "_work_on_pieces", lambda *_: ())


def by_number(number: str, routes: dict[str, Shopfloor] = ROUTES) -> Shopfloor:
    return next(x for n, x in routes.items() if n.startswith(number))


MUTATIONS: list[tuple[Callable[[pytest.MonkeyPatch], None], Shopfloor]] = [
    *((siblings_are_forgotten, by_number(n)) for n in ("02", "36", "38")),  # REV-0941, 0942, 0943
    (unnamed_work_makes_nothing, by_number("26").named(fix=None)),
    (pieces_of_a_unit_are_accepted, by_number("26")),
]


@pytest.mark.parametrize(("mutation", "f"), MUTATIONS)
def test_a_switched_off_rule_is_noticed(mutation: Any, f: Shopfloor, monkeypatch: pytest.MonkeyPatch) -> None:
    assert judge(f, RUNS, careless=True) in ("RIGHT", PIECES)
    mutation(monkeypatch)
    monkeypatch.setattr(route_mod, "_all_routes", route_mod._all_routes.__wrapped__)  # nothing from before
    with pytest.raises(AssertionError):
        judge(f, RUNS, careless=True)
