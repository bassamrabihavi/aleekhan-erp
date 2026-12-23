"""07.2: the database accepts exactly what the engine accepts (synthetic data).

Random commands of ``phase07_world.Player`` are written into the tables step by step. After every accepted
step all figures are compared. For a step the engine refuses because of a quantity rule, the same step is
made by an engine without rules and written too: the database must refuse it by itself."""

from __future__ import annotations

import copy
import os
import random
from collections import Counter
from itertools import product
from types import SimpleNamespace
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction

from platform_core.devtools import phase07_factories as f7
from platform_core.engine.errors import AleekhanError
from platform_core.production import book as book_mod
from platform_core.production import machines, status
from platform_core.production.book import MOVES, REVERSIBLE, Bucket, Kind
from platform_core.production.route import check_release

from .phase07_mirror import Mirror
from .phase07_shop import bom_is_valid, random_floor
from .phase07_world import Player, random_route, rng

pytestmark = pytest.mark.django_db

STEPS = 70
SCALE = int(os.environ.get("PHASE07_PROPERTY_SCALE", "1"))
FIRST = int(os.environ.get("PHASE07_FIRST_SEED", "0"))  # to run several parts at the same time
SEEDS = range(FIRST, FIRST + 40 * SCALE)
FLOORS = range(FIRST, FIRST + 20 * SCALE)
TOTAL: Counter[str] = Counter()


def snapshot(p: Player) -> Player:
    """The player before a step: own book and own random state."""
    q = copy.copy(p)
    q.r, q.book = copy.copy(p.r), copy.copy(p.book)
    for k, v in vars(p.book).items():
        if isinstance(v, (list, dict, set)):
            setattr(q.book, k, copy.copy(v))
    q.book.batches = [b.snapshot() for b in p.book.batches]
    q.accepted, q.refused = Counter(p.accepted), Counter(p.refused)
    return q


def without_rules(before: Player, monkeypatch: pytest.MonkeyPatch) -> Player | None:
    """The refused step again, by an engine that checks no quantity rule."""
    with monkeypatch.context() as m:
        m.setattr(book_mod, "RULES", {})
        return before if before.step() else None


def valid_route(r: Any) -> Any:
    """A route as the generator of the world writes it. In its BOM only the product has parts below it, as
    engineering allows it (never a cut part)."""
    made = random_route(r, small=True)
    assert {n.parent for n in made.nodes.values()} == {None, "root"}
    return made


def floor_route(r: random.Random) -> Any:
    """A route written about a random process (``phase07_shop``) that an honest person can release: parts,
    assemblies and unnamed operations as an engineer mixes them, with sections of the new unit rule."""
    while True:
        floor: Any = random_floor(r)
        assert bom_is_valid(floor)
        try:
            asked = f7.statement(floor.facts)
        except AleekhanError:
            continue
        if f7.STATEMENT == "pairs":
            found: Any = check_release(floor.facts, uom="PIECE")
            honest = set(asked) == set(floor.true_pairs(found.separate))
        else:
            honest = set(asked) <= set(floor.material_steps)
        if honest and len(floor.ops) <= 12:
            return SimpleNamespace(facts=floor.facts, **{f7.STATEMENT: asked})


@pytest.mark.parametrize("seed", SEEDS)
def test_random_runs_give_the_same_figures_and_refusals(seed: int, monkeypatch: pytest.MonkeyPatch) -> None:
    r = rng(seed)
    run(valid_route(r), r, monkeypatch)


@pytest.mark.parametrize("seed", FLOORS)
def test_random_processes_give_the_same_figures_and_refusals(
    seed: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = rng(10_000 + seed)
    run(floor_route(r), r, monkeypatch)


def run(made: Any, r: random.Random, monkeypatch: pytest.MonkeyPatch) -> None:
    p = Player(made, r.randint(2, 8), r)
    m = Mirror(p.book, p.made.facts)
    m.attempt(p.book)
    m.compare(p.book)
    for _ in range(STEPS):
        before = snapshot(p)
        if p.step():
            m.attempt(p.book)
            m.compare(p.book)
            TOTAL["accepted"] += 1
            continue
        wrong = without_rules(before, monkeypatch)
        if wrong is not None:
            with pytest.raises(DatabaseError, match="ck_production") as stop:
                m.attempt(wrong.book)
            TOTAL[str(stop.value).split(":")[0]] += 1
            TOTAL["refused"] += 1
    m.compare(p.book)
    settle_and_close(p, m)


ACTIONS = (
    "decide_replacement",
    "request_replacement",
    "complete_rework",
    "apply_disposition",
    "submit",
    "output",
    "receive",
)


def one_by_one(book: Any, m: Mirror) -> None:
    """``Player.finish`` makes many actions in a row: write each as its own transaction, as a service does.
    (Written together, a batch could go from PLANNED to QC_RELEASED, which no single action can.)"""
    inside = False

    def written(act: Any) -> Any:
        def run(*args: Any, **kwargs: Any) -> Any:
            nonlocal inside
            if inside:  # an action of the engine that uses another one
                return act(*args, **kwargs)
            inside = True
            try:
                result = act(*args, **kwargs)
            finally:
                inside = False
            m.attempt(book)
            return result

        return run

    for name in ACTIONS:
        setattr(book, name, written(getattr(book, name)))


def settle_and_close(p: Player, m: Mirror) -> None:
    """Finish everything, close the order; then only a reversed receipt opens it again."""
    one_by_one(p.book, m)
    p.finish()
    p.receive_all()
    m.compare(p.book)
    status.close_order(p.book, m.state, open_material_returns=False)
    m.attempt(p.book)
    assert m.state == status.OrderState.CLOSED
    if p.book.receipts:
        last = [x.id for x in p.book.receipts.values() if x.reversal is None][-1]
        try:
            p.book.reverse_receipt(last, "last", "synthetic")
        except AleekhanError:
            return
        m.attempt(p.book)
        m.compare(p.book)


def test_the_runs_meant_something() -> None:
    """Runs after the seeds in the same process; skipped when a single seed was chosen."""
    if TOTAL["accepted"] < 500:
        pytest.skip("only with the whole file")
    print(dict(TOTAL))
    assert TOTAL["refused"] >= 200, TOTAL
    assert {
        "ck_production_quantity_ledger_edge",
        "ck_production_quantity_ledger_ceiling",
        "ck_production_fg_receipt_finished",
        "ck_production_wip_balance_qty_nonneg",
    } <= set(TOTAL), TOTAL


def test_the_move_check_is_the_table_of_the_engine() -> None:
    allowed: set[tuple[str, Any, Any]] = {(k, a, b) for k, pairs in MOVES.items() for a, b in pairs}
    disposed = {Kind.QC_RELEASE, Kind.QC_REWORK, Kind.QC_SCRAP, Kind.QC_HOLD}
    allowed |= {(Kind.REVERSAL, b, a) for k in REVERSIBLE | disposed for a, b in MOVES[k]}
    allowed.discard((Kind.REVERSAL, Bucket.QC_UNDECIDED, Bucket.REWORK))  # rework back into Quality stays
    with connection.cursor() as cur:
        cur.execute(
            "SELECT pg_get_expr(conbin, conrelid) FROM pg_constraint"
            " WHERE conname = 'ck_production_quantity_ledger_move'"
        )
        (rule,) = cur.fetchone()
        ends = [None, *Bucket]
        for kind, a, b in product(Kind, ends, ends):
            cur.execute(
                f"SELECT {rule} FROM (SELECT %s::varchar AS kind, %s::varchar AS from_bucket,"  # noqa: S608
                " %s::varchar AS to_bucket) t",
                [str(kind), a and str(a), b and str(b)],
            )
            assert cur.fetchone() == (((kind, a, b) in allowed),), (kind, a, b)


def test_the_lifecycles_are_the_machines_of_the_engine() -> None:
    guards = f7.migration("phase07_db_guards")
    mine = {t: set(edges) for (t, _), edges in guards.LIFECYCLES.items()}
    for name, edges in machines.EDGES.items():
        if name == "production_material_receipt":  # part B
            assert name not in mine
            continue
        assert mine[name] == set(edges), name
    assert set(mine) - set(machines.EDGES) == {
        "production_bundle",
        "production_station",
        "production_terminal_device",
        "maintenance_instrument",
    }


def test_nothing_is_left_in_a_refused_step() -> None:
    r = rng(3)
    p = Player(valid_route(r), 4, r)
    m = Mirror(p.book, p.made.facts)
    m.attempt(p.book)
    with pytest.raises(DatabaseError), transaction.atomic():
        f7.posting(m.order, posting_key="")
    m.compare(p.book)
