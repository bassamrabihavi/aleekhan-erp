"""PHASE_07 / 07.3 part A - properties of the pure quantity engine on random synthetic routes (no database).

* unit-level oracle (REV-0915): every physical piece is tracked; the figures of the engine (finished,
  attainable, waiting units, room, allowance) are compared with what is really there after every single step;
* random commands, legal and illegal, on a whole work order: every invariant is recomputed from the
  append-only entries after each accepted step, a refused step changes nothing, every state change is a listed
  edge, and at the end the plan is reachable and the order can close;
* arbitrary graphs: what the release check accepts is counted exactly, the rest is refused;
* mutation checks: with one rule switched off the checkers must notice.

``PHASE07_PROPERTY_SCALE`` multiplies the number of runs (default 1)."""

from __future__ import annotations

import os
import random
from collections import Counter
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from platform_core.engine.errors import AleekhanError
from platform_core.production import book as book_mod
from platform_core.production import machines, status
from platform_core.production import route as route_mod
from platform_core.production.book import Batch, OrderBook, Rule
from platform_core.production.route import NodeFacts, build_route

from .phase07_world import Made, Player, World, check_ledger, random_route, rng

SCALE = int(os.environ.get("PHASE07_PROPERTY_SCALE", "1"))
SEEDS = st.integers(min_value=0, max_value=2**32 - 1)


# ------------------------------------------------------------------------------------------- the oracle
def played(seed: int, steps: int = 50) -> World:
    r = rng(seed)
    w = World(random_route(r, small=r.random() < 0.4), r.randint(1, 5), r)
    w.compare()
    for _ in range(steps):
        w.step()
        w.compare()
    return w


def replace_all(w: World) -> None:
    while w.replace(True):
        pass


def check_against_units(seed: int) -> None:
    w = played(seed)
    found = {(s.fork, frozenset(s.branches)) for s in w.b.route.sections}
    assert found == {(f, frozenset(map(tuple, br))) for f, br in w.made.sections}
    check_ledger(w.book)
    can = w.b.attainable
    w.drain()
    w.compare()
    assert w.done == can, "attainable is exactly what can still be made"

    w = played(seed)
    replace_all(w)
    assert w.b.attainable == w.planned, "with all scrap replaced the plan is reachable"
    caps = w.b.ceilings()
    spare = [o for o, n in w.b.allowance().items() if n and w.b.intake(o) < caps[o]]
    w.drain()
    w.compare()
    assert w.done == w.planned == w.b.finished
    if spare:  # one unit less at any one operation and the plan is out of reach: nothing is allowed too much
        w = played(seed)
        replace_all(w)
        w.drain(less=[rng(seed).choice(spare)])
        assert w.done < w.planned, "the allowance is larger than needed"


@settings(max_examples=60 * SCALE, deadline=None)
@given(SEEDS)
def test_engine_agrees_with_individual_physical_units(seed: int) -> None:
    check_against_units(seed)


# ------------------------------------------------------------------------------------------- whole orders
def state_of(book: OrderBook) -> tuple[Any, ...]:
    batches = [
        (b.planned, b.merged_into, +b.stock, +b.withdrawn, +b.replaced, +b.replaced_withdrawn)
        for b in book.batches
    ]
    return (
        batches,
        len(book.entries),
        list(book.submissions),
        dict(book.dispositions),
        dict(book.disposition_reversals),
        list(book.reworks),
        list(book.replacements),
        dict(book.receipts),
        set(book.reversed),
        len(book.keys),
        book.closed,
    )


def play_order(seed: int, steps: int = 110) -> Player:
    r = rng(seed)
    p = Player(random_route(r, small=True), r.randint(2, 8), r)
    order = status.OrderState.RELEASED
    states: dict[int, str] = {}

    def follow() -> None:
        nonlocal order
        now = status.order_state(p.book, order)
        assert now == order or machines.MACHINES["production_work_order"].can(order, now), (order, now)
        order = now
        for b in p.book.batches:
            new = status.batch_state(p.book, b.id)
            old = states.get(b.id, "")
            edge = f"{old}>{new}"
            assert old == new or edge in EDGES, edge
            states[b.id] = new

    follow()
    for _ in range(steps):
        before = state_of(p.book) if r.random() < 0.25 else None
        kept = list(p.book.entries)
        if p.step():
            check_ledger(p.book)
            follow()
        elif before is not None:
            assert state_of(p.book) == before, "a refused command changed something"
        assert p.book.entries[: len(kept)] == kept, "INV-08 an entry was changed"
    return p


EDGES = set(machines.EDGES["production_work_batch"])


def settle(p: Player) -> None:
    p.finish()
    check_ledger(p.book)
    standard = [b for b in p.book.batches if b.kind == book_mod.BatchKind.STANDARD]
    assert sum(b.finished for b in standard) == p.book.quantity, "the plan is reachable"
    p.receive_all()
    check_ledger(p.book)
    status.close_order(p.book, status.OrderState.IN_PROGRESS, open_material_returns=False)
    assert status.order_state(p.book, status.OrderState.COMPLETED) == status.OrderState.CLOSED


@settings(max_examples=250 * SCALE, deadline=None)
@given(SEEDS)
def test_all_invariants_hold_after_every_step_and_the_order_can_close(seed: int) -> None:
    settle(play_order(seed))


def test_the_random_player_really_does_everything() -> None:
    """Fixed seeds: every kind of command is accepted often enough to mean something."""
    seen: Counter[str] = Counter()
    refused: Counter[str] = Counter()
    for seed in range(60):
        p = play_order(seed)
        seen += p.accepted
        refused += p.refused
    assert set(seen) == set(Player.ACTIONS) and min(seen.values()) >= 5, seen
    assert len(refused) >= 20, refused


# ------------------------------------------------------------------------------------------- arbitrary graphs
def arbitrary(r: random.Random) -> Made:
    """Any acyclic graph over a few parts, most of them nonsense: the release check has to sort them out."""
    made = Made()
    made.nodes["root"] = NodeFacts("root", None, Decimal(1))
    a = made.part("root", r.randint(1, 2))
    made.part(a, int(made.nodes[a].path_qty) * r.randint(1, 2))
    made.part("root", r.randint(1, 3))
    n = r.randint(3, 6)
    for i in range(n):
        earlier = [f"op{j}" for j in range(i)]
        preds = r.sample(earlier, min(len(earlier), r.choice([0, 1, 1, 1, 2, 2])))
        node = None if i >= n - 2 else r.choice([None, *made.nodes])
        made.op(node, preds, gate=i == n - 2)
    return made


@settings(max_examples=400 * SCALE, deadline=None)
@given(SEEDS)
def test_an_accepted_graph_is_counted_exactly_and_the_rest_is_refused(seed: int) -> None:
    r = rng(seed)
    made = arbitrary(r)
    try:
        route = build_route(made.facts)
    except AleekhanError as exc:
        assert exc.errors, "a refusal names its reason"
        return
    behind = {o: route.behind(o) for o in route.order}
    node = {o.id: o.node or "root" for o in made.ops}
    for a in route.order:
        for b in route.order:
            if a == b or a in behind[b] or b in behind[a] or node[a] != node[b]:
                continue
            together = route.place.get(a), route.place.get(b)
            assert together[0] and together[1] and together[0][0] is together[1][0], "one part, no section"
            assert together[0][1] != together[1][1]
    # play it with the direct edges the engine kept: every figure must match the physical units
    made.deps = [(str(p), str(s)) for p, s in route.edges()]
    made.sections = [(str(s.fork), [[str(o) for o in br] for br in s.branches]) for s in route.sections]
    w = World(made, r.randint(1, 4), r)
    for _ in range(30):
        w.step()
        w.compare()
    can = w.b.attainable
    w.drain()
    assert w.done == can


# ------------------------------------------------------------------------------------------- mutations
def _never(_book: OrderBook, _batch: Batch) -> bool:
    return False


def off(rule: Rule) -> Callable[[pytest.MonkeyPatch], None]:
    return lambda mp: mp.setitem(book_mod.RULES, rule, _never)


def blind_to_shared_units(mp: pytest.MonkeyPatch) -> None:
    """The rule before REV-0915: parallel operations on one unit are counted like different parts."""
    mp.setattr(route_mod, "_shared_pairs", lambda *_: [])
    mp.setattr(OrderBook, "_where", lambda *_: ())


def loss_not_mirrored(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(OrderBook, "_where", lambda *_: ())


def replacement_ignores_other_branches(mp: pytest.MonkeyPatch) -> None:
    old = route_mod.Route.allowance
    mp.setattr(route_mod.Route, "allowance", lambda self, k, kw: old(self, k, {}))


def allowance_not_rounded_up(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(route_mod, "ceil_div", lambda a, b: a // b)


def finished_is_released(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(Batch, "finished", property(lambda self: self.out(self.route.final)))


def scrap_in_use_can_be_undone(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(OrderBook, "_taken", lambda *_: 0)


def receipts_not_seen_by_decisions(mp: pytest.MonkeyPatch) -> None:
    old = OrderBook.net_received

    def blind(self: OrderBook, batch: int, submission: Any = None, disposition: Any = None) -> int:
        return old(self, batch) if disposition is None else 0

    mp.setattr(OrderBook, "net_received", blind)


def split_and_merge_at_the_final_gate(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(route_mod.Route, "from_final_gate", lambda self: frozenset())


def merge_with_open_units(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(book_mod, "_NOT_FREE", ())


# Alone these two cannot be noticed, other checks refuse first: a used scrap entry is refused by ``_taken``,
# and good units below zero break the edge rule or, at the last operation, the received quantity. The DB
# repeats them.
SECOND_NET = {Rule.REPLACED, Rule.NEGATIVE}
MUTATIONS: dict[str, Callable[[pytest.MonkeyPatch], None]] = {
    **{f"without {r}": off(r) for r in Rule if r not in SECOND_NET},
    **{
        f.__name__: f
        for f in (
            blind_to_shared_units,
            loss_not_mirrored,
            replacement_ignores_other_branches,
            allowance_not_rounded_up,
            finished_is_released,
            scrap_in_use_can_be_undone,
            receipts_not_seen_by_decisions,
            split_and_merge_at_the_final_gate,
            merge_with_open_units,
        )
    },
}


@pytest.mark.parametrize("name", MUTATIONS)
def test_a_switched_off_rule_is_noticed(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def run(seed: int) -> None:
        settle(play_order(seed))
        if seed % 3 == 0:
            check_against_units(seed)

    MUTATIONS[name](monkeypatch)
    for seed in range(400):
        try:
            run(seed)
        except (AssertionError, AleekhanError):  # an honest action that is refused is a finding as well
            monkeypatch.undo()
            run(seed)  # the same run is clean with all rules on
            return
    pytest.fail(f"nothing noticed: {name}")
