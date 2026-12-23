"""07.4: the figures and the start blockers of the lists are those of the engine and of a real start
(synthetic data)."""

from __future__ import annotations

import random
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection, transaction
from django.db.models import F

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.production import boards, handed, preview
from platform_core.production import figures as fig
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.production.store import Store
from platform_core.toolroom.models import ToolInstance

from .phase07_floor import Doubles, doubles, new_line
from .phase07_plant import Plant
from .test_phase07_approvals import Two
from .test_phase07_floor_services import (
    BLOCKERS,
    CHAIN,
    _hold_order,
    _need,
    begin,
    count,
    finish,
    fix,
    hand_in,
    spoil,
)
from .test_phase07_guards import LINE

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db
OPERATIONS = m.BatchOperation.objects.select_related("work_batch__work_order__technical_package")


def shown(p: Plant) -> dict[Any, tuple[str, ...]]:
    ops = list(OPERATIONS.filter(work_batch__work_order=p.order))
    return preview.start_blockers(p.pm, ops, fig.operation_figures({o.work_batch_id for o in ops}))


def same_as_a_start(p: Plant, by_line: dict[Any, Any] | None = None) -> set[str]:
    """Every operation: what is shown is what a start refuses, or it starts. Returns the reasons seen."""
    seen = set()
    blockers = shown(p)
    for i in range(m.WorkBatch.objects.filter(work_order=p.order).count()):
        for name in p.ops:
            op = p.op(name, i)
            answer: tuple[str, ...] = ()
            try:
                with transaction.atomic():
                    begin(p, name, batch=i, caller=(by_line or {}).get(op.line_id, p.operator))
                    transaction.set_rollback(True)
            except AleekhanError as exc:
                answer = tuple(e.code for e in exc.errors)
                assert answer, exc  # a refusal of the person would compare nothing
            if answer == (str(R7.OPERATION_HAS_NO_LINE),):  # the start stops at once, the list goes on
                assert blockers[op.pk][0] == answer[0]
            else:
                assert blockers[op.pk] == answer, name
            seen |= set(answer)
    return seen


def _tool(p: Plant, d: Doubles) -> None:
    _, rev = f3.approved_die(user(), user())
    _need(p, "TOOL_KIND", die_revision=rev)


CHANGES: list[Callable[[Plant, Doubles], Any]] = [c for r, c in BLOCKERS if r != R7.SKILL_NOT_APPROVED]


@pytest.mark.parametrize("change", [lambda p, d: None, _tool, *CHANGES])
def test_blockers_are_those_of_a_start(doubles: Doubles, change: Callable[[Plant, Doubles], Any]) -> None:
    p = Plant(CHAIN).running(4)
    count(p, begin(p), 2)
    change(p, doubles)
    assert str(R7.OUTPUT_EXCEEDS_INPUT) in same_as_a_start(p)


def test_a_usable_die_opens_the_start(doubles: Doubles) -> None:
    p = Plant(CHAIN).running(4)
    _, rev = f3.approved_die(user(), user())
    _need(p, "TOOL_KIND", die_revision=rev)
    cut = p.op("cut").pk
    assert shown(p)[cut] == (str(R7.TOOL_NOT_READY),)
    with connection.cursor() as cur:  # one die in the toolroom, without the whole purchase before it
        cur.execute("SET LOCAL session_replication_role = replica")
        ToolInstance.objects.create(
            tool_kind="DIE",
            tool_id=rev.die_id,
            die=rev.die,
            receipt_id=uuid.uuid4(),
            received_condition="AVAILABLE",
            condition="AVAILABLE",
            location=f3.location(),
        )
        cur.execute("SET LOCAL session_replication_role = origin")
    assert shown(p)[cut] == () and str(R7.TOOL_NOT_READY) not in same_as_a_start(p)


def test_an_operation_without_a_line_or_skipped(doubles: Doubles) -> None:
    p = Plant(LINE).running()
    skip = {"opc_operation_id": p.ops["polish"].pk, "decision": "SKIP", "reason": "synthetic"}
    p.new_batch(4, route_decisions=[skip])
    m.BatchOperation.objects.filter(pk=p.op("pack").pk).update(line=None)
    seen = same_as_a_start(p)
    assert str(R7.STATE_NOT_ALLOWED) in seen


@pytest.mark.parametrize("seed", range(4))
def test_figures_and_handed_over_units_follow_random_work(doubles: Doubles, seed: int) -> None:
    """Random postings on every operation of two batches."""
    rng, p = random.Random(seed), Plant(LINE, 9).running(6, 3)  # noqa: S311
    passed = [[], ["paint"], ["stamp"]]
    work: dict[Any, Any] = {}
    for _ in range(40):
        i, name, n = rng.randrange(2), rng.choice(list(p.ops)), rng.choice((1, 1, 2, 3))
        what = rng.choice(("count", "count", "count", "spoil", "fix", "hand_in", "finish"))
        try:
            with transaction.atomic():
                if what == "hand_in":
                    hand_in(p, n)
                elif what == "finish":
                    w = m.ReworkOrder.objects.filter(returned_qty__lt=F("qty")).order_by("pk").first()
                    if w is not None:
                        finish(p, w, 1)
                else:
                    if (i, name) not in work:
                        work[i, name] = begin(p, name, batch=i)
                    more = (
                        {"passed_operation_ids": p.op_ids(rng.choice(passed), i)} if what == "spoil" else {}
                    )
                    {"count": count, "spoil": spoil, "fix": fix}[what](p, work[i, name], n, **more)
        except AleekhanError:
            continue
    s = Store(p.order.pk)
    pks = [b.pk for b in s.batches]
    seen, sums = fig.operation_figures(pks), fig.batch_sums(pks)
    assert any(f.out for f in seen.values())
    for f in seen.values():
        i, o = s.place(f.batch_operation_id)
        b = s.book.batches[i]
        assert (f.limit, f.intake, f.out, f.units_per_output) == (
            b.input_limit(o),
            b.intake(o),
            b.out(o),
            b.route.m[o],
        )
        assert f.first == (not b.route.pred[o]) and f.is_final == (o == b.route.final)
        lost = [b.withdrawn.get((x, o), 0) for x in b.route.pred[o]]
        assert f.withdrawn == max(lost, default=0)
    for i, pk in enumerate(pks):
        b = s.book.batches[i]
        assert (sums[pk].attainable, sums[pk].finished) == (b.attainable, b.finished)
        assert sums[pk].receivable == s.book.receivable(i)
    same_as_a_start(p)


def test_handed_over_units_are_those_of_the_transfer(doubles: Doubles) -> None:
    two = Two()
    p = two.p

    def compare() -> set[int]:
        s, ops = Store(p.order.pk), list(OPERATIONS.filter(work_batch__work_order=p.order))
        got, left = preview.handed_over(ops), {}
        for o in ops:
            i, _ = s.place(o.pk)
            n = handed.handed_left(s, i, o)
            if n is not None:
                left[o.pk] = n
        assert got == left
        return set(left.values())

    assert compare() == {0}
    count(p, begin(p, "cut"), 3)
    count(p, begin(p, "paint"), 3)
    t = two.give(2)
    assert compare() == {0}
    two.take(t, 2)
    assert 2 in compare()
    same_as_a_start(p, {two.far.pk: two.worker})


def test_the_line_board_says_when_it_is_cut(doubles: Doubles, monkeypatch: pytest.MonkeyPatch) -> None:
    p = Plant(CHAIN).running(4, 2)
    lines = [p.line, new_line()]
    rows, more = boards.line_board(lines, db_now())
    assert [r.ready for r in rows] == [4, 2, 0] and not more
    monkeypatch.setattr(boards, "MAX_ROWS", 2)
    rows, more = boards.line_board(lines, db_now())
    assert len(rows) == 2 and more
    _hold_order(p, doubles)
    assert len(boards.line_board(lines, db_now())[0]) == 2


def test_boards_compute_only_what_they_show(doubles: Doubles, monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1030: behind the end of a list no figure is read; the shown rows are the same."""
    p = Plant(CHAIN, 8).running(*[1] * 8)
    whole, mine = boards.line_board([p.line], db_now())[0], boards.my_work(p.operator)[0]
    asked: list[Any] = []
    real = fig.operation_figures

    def reads(ids: Any) -> Any:
        asked.extend(ids)
        return real(ids)

    monkeypatch.setattr(boards, "operation_figures", reads)
    for name in ("MAX_ROWS", "MAX_WORK", "STEP"):
        monkeypatch.setattr(boards, name, 2)
    assert boards.line_board([p.line], db_now()) == (whole[:2], True)
    assert len(asked) == len(set(asked)) == 4
    asked.clear()
    assert boards.my_work(p.operator) == (mine[:2], True)
    assert len(asked) == len(set(asked)) == 4
    monkeypatch.setattr(boards, "MAX_ROWS", 500)
    assert boards.line_board([p.line, new_line()], db_now())[0][:8] == whole
