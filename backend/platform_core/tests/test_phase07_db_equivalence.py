"""07.2: the database accepts exactly what the engine accepts (synthetic data).

Random commands of ``phase07_world.Player`` are written into the tables step by step. After every accepted
step all figures are compared. For a step the engine refuses because of a quantity rule, the same step is
made by an engine without rules and written too: the database must refuse it by itself."""

from __future__ import annotations

import copy
from collections import Counter
from itertools import product
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction

from platform_core.devtools import phase07_factories as f7
from platform_core.engine.errors import AleekhanError
from platform_core.production import book as book_mod
from platform_core.production import machines, status
from platform_core.production.book import MOVES, REVERSIBLE, Bucket, Kind

from .phase07_mirror import Mirror
from .phase07_world import Player, random_route, rng

pytestmark = pytest.mark.django_db

STEPS = 70
SEEDS = range(40)
TOTAL: Counter[str] = Counter()


def without_rules(before: Player, monkeypatch: pytest.MonkeyPatch) -> Player | None:
    """The refused step again, by an engine that checks no quantity rule."""
    with monkeypatch.context() as m:
        m.setattr(book_mod, "RULES", {})
        return before if before.step() else None


@pytest.mark.parametrize("seed", SEEDS)
def test_random_runs_give_the_same_figures_and_refusals(seed: int, monkeypatch: pytest.MonkeyPatch) -> None:
    r = rng(seed)
    p = Player(random_route(r, small=True), r.randint(2, 8), r)
    m = Mirror(p.book, p.made.facts)
    m.attempt(p.book)
    m.compare(p.book)
    for _ in range(STEPS):
        before = copy.deepcopy(p)
        if p.step():
            m.attempt(p.book)
            m.compare(p.book)
            TOTAL["accepted"] += 1
            continue
        wrong = without_rules(before, monkeypatch)
        if wrong is not None:
            with pytest.raises(DatabaseError, match="ck_production"):
                m.attempt(wrong.book)
            TOTAL["refused"] += 1
    m.compare(p.book)
    settle_and_close(p, m)


def settle_and_close(p: Player, m: Mirror) -> None:
    """Finish everything, close the order; then only a reversed receipt opens it again."""
    p.finish()
    m.attempt(p.book)
    p.receive_all()
    m.attempt(p.book)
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
    assert TOTAL["refused"] >= 50, TOTAL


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
    p = Player(random_route(r, small=True), 4, r)
    m = Mirror(p.book, p.made.facts)
    m.attempt(p.book)
    with pytest.raises(DatabaseError), transaction.atomic():
        f7.posting(m.order, posting_key="")
    m.compare(p.book)
