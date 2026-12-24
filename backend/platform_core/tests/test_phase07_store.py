"""07.3 part B: what ``production.store`` writes is what it reads again (synthetic data).

Random commands of ``phase07_world.Player`` run on the book that the store loaded from the tables. After every
accepted step the change is written, the deferred rules judge it, and a freshly loaded book must have the same
figures. The tables themselves were compared with the engine in ``test_phase07_db_equivalence``."""

from __future__ import annotations

import os
import uuid
from collections import Counter
from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.production import status, store
from platform_core.production.book import Kind
from platform_core.production.models import FgReceiptMirror, ProductionActivity, WorkBatch, WorkOrder

from .phase07_floor import Floor, figures, settle
from .phase07_reversal import taken_back
from .phase07_world import Player, check_ledger, random_route, rng

pytestmark = pytest.mark.django_db

SCALE = int(os.environ.get("PHASE07_PROPERTY_SCALE", "1"))
SPACE = uuid.UUID(int=77)
IDS = {
    "apply_disposition": (1,),
    "reverse_disposition": (0, 1),
    "receive": (0, 3, 4),
    "reverse_receipt": (0, 1),
    "open_returned_goods": (1,),
}


class Named:
    """The book for a player who names records by text; the tables want UUIDs."""

    def __init__(self, book: Any, salt: str, people: dict[str, Any], after: Any = None) -> None:
        self._book, self._salt, self._people, self._after = book, salt, people, after

    def _id(self, x: Any) -> Any:
        return uuid.uuid5(SPACE, self._salt + x) if isinstance(x, str) else x

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._book, name)
        if not callable(found):
            return found

        def call(*args: Any, **named: Any) -> Any:
            mine = [self._id(a) if i in IDS.get(name, ()) else a for i, a in enumerate(args)]
            for k in ("requested_by", "decided_by"):
                if k in named:
                    named[k] = self._people[named[k]].pk
            out = found(*mine, **named)
            if self._after is not None and ("key" in named or name == "apply_disposition"):
                self._after()
            return out

        return call


TOTAL: Counter[str] = Counter()


@pytest.mark.parametrize("seed", range(24 * SCALE))
def test_a_stored_book_is_read_again_as_it_was(seed: int) -> None:
    r = rng(30_000 + seed)
    quantity = r.randint(3, 6)
    first = quantity if r.random() < 0.6 else r.randint(1, quantity)
    floor = Floor(random_route(r, small=True).facts, quantity, *(n for n in (first, quantity - first) if n))
    p = Player.__new__(Player)
    p.r, p.made, p.n = r, None, 0  # type: ignore[assignment]
    p.actions = Player.AFTER_RELEASE if seed % 2 else Player.ACTIONS
    p.accepted, p.refused = Counter(), Counter()
    people = {"syn-a": user(), "syn-b": user()}
    actor = user()

    def save(s: store.Store, worked: frozenset[int] = frozenset()) -> None:
        kinds = {str(e.kind) for e in s.book.entries[len(s.entries) :]}
        reason = "SCRAP" if "SCRAP" in kinds else "REWORK" if "REWORK_OPEN" in kinds else None

        def write() -> None:
            posting = f7.posting(floor.order, actor)
            info = store.Info(
                reason_code_id=None if reason is None else floor.reasons[reason].pk,
                opening_key=posting.posting_key,
                decision_reason="synthetic",
                lines={o.pk: floor.line.pk for o in floor.ops.values()},
            )
            s.save(posting, info)
            for w in s.book.reworks:
                if w.worked and w.id not in worked and w.returned + w.scrapped == 0:  # work on it began
                    act = ProductionActivity.objects.create(
                        batch_operation=s.rows[w.batch][w.op],
                        pass_kind="REWORK",
                        rework_order_id=s.reworks[w.id],
                        started_at=f7.T0,
                    )
                    ProductionActivity.objects.filter(pk=act.pk).update(state="CLOSED", closed_at=f7.T0)
            settle()

        rows = FgReceiptMirror.objects.filter(work_batch__work_order=floor.order, reversal_id__isnull=False)
        back = rows.count() < sum(x.reversal is not None for x in s.book.receipts.values())
        with transaction.atomic():
            if back:
                taken_back(write)
            else:
                write()

    if seed % 2:  # all units are released; the steps stay around the finished goods. One store, many postings
        s = floor.load()
        p.book = Named(s.book, str(floor.order.pk), people, after=lambda: save(s))  # type: ignore[assignment]
        p.finish()
    for _ in range(60):
        s = floor.load()
        p.book = Named(s.book, str(floor.order.pk), people)  # type: ignore[assignment]
        worked = frozenset(w.id for w in s.book.reworks if w.worked)
        if p.step() is None:
            continue
        wanted = figures(s.book)
        save(s, worked)
        again = floor.load()
        assert figures(again.book) == wanted
        check_ledger(again.book)
        for i, b in enumerate(again.book.batches):
            row = WorkBatch.objects.get(pk=again.batches[i].pk)
            assert row.status == str(status.batch_state(again.book, i)), b
        order = WorkOrder.objects.get(pk=floor.order.pk)
        assert order.status == str(status.order_state(again.book, status.OrderState(order.status)))
    TOTAL.update(p.accepted)


def test_the_runs_did_every_kind_of_step() -> None:
    if not TOTAL:
        pytest.skip("runs only behind the random runs")
    missing = set(Player.ACTIONS) - set(TOTAL)
    assert not missing, (missing, TOTAL)


def test_uom_and_positions_of_a_new_batch() -> None:
    from .test_phase07_guards import LINE

    floor = Floor(LINE, 6, 6)
    rows = [floor.op(n) for n in ("setup", "cut", "paint", "stamp", "close", "polish", "gate", "pack")]
    assert {r.uom_id for r in rows} == {"PIECE"}
    assert [r.is_final_gate for r in rows] == [False] * 6 + [True, False]
    assert not rows[0].is_counted and rows[0].state == "OPEN"
    assert {r.section_branch for r in rows[2:4]} == {0, 1} and rows[2].section_fork_id == rows[1].pk
    assert {r.line_id for r in rows} == {floor.line.pk}
    floor.make("cut", qty=2)
    assert floor.stock() == {("cut", "GOOD"): 2}
    assert floor.batch().status == "WORK_IN_PROGRESS" and floor.op("cut").state == "IN_PROGRESS"
    assert [e.kind for e in floor.book.entries] == [Kind.OUTPUT]
