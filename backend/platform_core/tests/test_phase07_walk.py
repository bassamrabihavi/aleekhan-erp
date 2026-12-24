"""07.3 part B: one order from its release to its receipt through the services only, and the same commands
given to the services and to the bare engine (synthetic data, test doubles for the other phases)."""

from __future__ import annotations

import random
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools.engine_fixtures import with_role
from platform_core.engine.errors import AleekhanError
from platform_core.production import (
    approvals,
    floor,
    interfaces,
    lists,
    orders,
    policy,
    ports,
    reads,
    shifts,
    store,
)
from platform_core.production import models as m
from platform_core.production.book import Line, OrderBook, Outcome, Source
from platform_core.production.refusals import R7
from platform_core.production.route import check_release

from .phase07_calendar import daily_calendar, give_calendar
from .phase07_floor import Doubles, days_ago, doubles, figures, key, new_line, refuses
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, count, finish, fix, hand_in, pause, spoil, undo
from .test_phase07_guards import LINE
from .test_phase07_orders import WHY, uid
from .test_phase07_shifts import today

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db


def dispose(caller: Any, sub: Any, decision: Any, *parts: tuple[str, str, int]) -> Any:
    with transaction.atomic():
        return interfaces.apply_quality_disposition(
            caller,
            qc_submission_id=sub,
            disposition_id=decision,
            lines=[{"outcome": o, "source": s, "qty": n} for o, s, n in parts],
            idempotency_key=key(),
        )


def test_from_release_to_receipt(doubles: Doubles) -> None:
    p, qa, store_keeper = Plant(CHAIN), with_role("qa_inspector")[1], with_role("warehouse_officer")[1]
    calendar = daily_calendar()
    give_calendar(p.line, calendar)

    def open_day() -> m.ShiftInstance:
        return shifts.open_shift(p.sup, line_id=p.line.pk, business_date=today(), shift_id=calendar.pk)

    station = lists.create_station(p.pm, line_id=p.line.pk, code="SYN-ST", title_fa="ایستگاه ساختگی")
    p.running(6)
    shift = open_day()
    shifts.revise_shift_target(p.pm, shift.pk, target_person_min=Decimal(100), reason=WHY)
    batch = p.batch()

    # cut: a wrong number corrected, one unit lost and made again, one repaired
    a = begin(p, "cut", station_id=station.pk)
    undo(p, count(p, a, 6))
    a.refresh_from_db()
    a = floor.resume_activity(p.operator, a.pk, expected_version=pause(p, a).row_version)
    count(p, a, 4)
    lost = spoil(p, a, 1)
    ask = approvals.request_replacement(
        p.sup,
        batch.pk,
        scrap_entry_ids=[lost.pk],
        qty=1,
        needs_material=False,
        reason=WHY,
        idempotency_key=key(),
    )
    approvals.approve_replacement(p.pm, ask.pk, reason=WHY, expected_version=ask.row_version)
    repair = fix(p, a, 1)
    again = floor.start_rework_activity(p.operator, repair.pk, idempotency_key=key())
    finish(p, repair, 1)
    count(p, a, 1)
    for one in (a, again):
        one.refresh_from_db()
        floor.close_activity(p.operator, one.pk, expected_version=one.row_version)

    # Quality releases five and sends one back, which returns through the gate
    sub, first = hand_in(p, 6), uid()
    dispose(qa, sub.pk, first, ("RELEASED", "UNDECIDED", 5), ("REWORK", "UNDECIDED", 1))
    finish(p, m.ReworkOrder.objects.get(origin="QUALITY"), 1)
    sub2, second = m.QcSubmission.objects.get(submission_no=2), uid()
    dispose(qa, sub2.pk, second, ("RELEASED", "UNDECIDED", 1))
    a = begin(p, "pack")
    count(p, a, 6)

    # the store takes them in
    for s, d, n in ((sub, first, 5), (sub2, second, 1)):
        rel = ports.QcRelease(uid(), d, s.pk, batch.pk)
        doubles.releases[rel.qc_release_id] = rel
        assert reads.receivable_quantity(store_keeper, batch.pk) == (6 if n == 5 else 1)
        with transaction.atomic():
            interfaces.apply_fg_receipt(
                store_keeper,
                receipt_id=uid(),
                work_batch_id=batch.pk,
                qc_submission_id=s.pk,
                qc_release_id=rel.qc_release_id,
                qty=n,
                idempotency_key=key(),
            )
    assert reads.batch_status(store_keeper, batch.pk).status == "FG_RECEIVED"
    assert reads.open_wip(p.sup, line_id=p.line.pk) == []
    assert p.fresh().status == "COMPLETED"
    with refuses(R7.BATCH_HAS_OPEN_WORK):  # somebody still packs (REV-1009)
        orders.close_work_order(p.pm, p.order.pk, expected_version=p.order.row_version)
    a.refresh_from_db()
    floor.close_activity(p.operator, a.pk, expected_version=a.row_version)
    p.order = orders.close_work_order(p.pm, p.order.pk, expected_version=p.order.row_version)
    assert p.order.status == "CLOSED" and not p.order.close_reason

    shift.refresh_from_db()
    h = shifts.submit_handover(p.sup, shift.pk, expected_version=shift.row_version)
    days_ago(shift)
    open_day()
    assert h.line_count == 0
    assert shifts.decide_handover(p.sup, h.pk, accept=True, expected_version=h.row_version).same_person

    with refuses(R7.WORK_ORDER_CLOSED):
        approvals.request_line_split(
            p.sup,
            p.order.pk,
            opc_operation_ids=[p.ops["cut"].pk],
            shares=[{"line_id": p.line.pk, "qty": 1}, {"line_id": new_line().pk, "qty": 1}],
            reason=WHY,
            idempotency_key=key(),
        )


# ------------------------------------------------------------------------------------------- the same answers
class Pair:
    """Gives each command to the services and to a bare book; both must answer alike."""

    def __init__(self, seed: int) -> None:
        self.rng, self.p = random.Random(seed), Plant(LINE, 12).running(12)  # noqa: S311
        facts = LINE
        self.book = OrderBook(12, policy.IN_FORCE, check_release(facts, uom="PIECE").pairs)
        self.book.create_batch(12, facts)
        self.qa = with_role("qa_inspector")[1]
        self.work: dict[str, Any] = {}
        self.n = self.done = self.refused = 0

    def both(self, service: Callable[[], Any], engine: Callable[[str], Any]) -> None:
        self.n += 1
        answers: list[str] = []
        for call in (service, lambda: engine(f"k{self.n}")):
            try:
                with transaction.atomic():
                    call()
                answers.append("")
            except AleekhanError as exc:
                answers.append(exc.errors[0].code)
        assert answers[0] == answers[1], (self.n, answers)
        self.refused += bool(answers[0])
        self.done += not answers[0]

    def activity(self, name: str) -> Any:
        if name not in self.work:
            try:
                self.work[name] = begin(self.p, name)
            except AleekhanError as exc:
                assert exc.errors[0].code == str(R7.OUTPUT_EXCEEDS_INPUT)
        return self.work.get(name)

    def step(self) -> None:
        r, p, b = self.rng, self.p, self.book
        what = r.choice(
            ("make", "make", "make", "make", "scrap", "good", "fix", "finish", "submit", "decide", "undo")
        )
        one = b.batches[0]
        stations = [str(o.id) for o in LINE.ops if not o.gate and o.id in one.route.m]
        fed = [o for o in stations if one.input_limit(o) > one.intake(o)]
        n, name = r.choice((1, 1, 2, 4)), r.choice(fed if fed and r.random() < 0.8 else stations)
        s = store.Store(p.order.pk)
        if what in ("make", "scrap", "good", "fix"):
            a = self.activity(name)
            if a is None:
                return
            passed = r.choice(([], ["paint"], ["stamp"]))
            where = {"passed_operation_ids": p.op_ids(passed)}
            if what == "make":
                self.both(lambda: count(p, a, n), lambda k: b.output(0, name, n, key=k))
            elif what == "fix":
                self.both(lambda: fix(p, a, n), lambda k: b.station_rework(0, name, n, key=k))
            else:
                good = what == "good"
                self.both(
                    lambda: spoil(p, a, n, from_good=good, **where),
                    lambda k: b.scrap(0, name, n, key=k, from_good=good, passed=passed),
                )
        elif what == "finish" and b.reworks:
            i, lost = r.randrange(len(b.reworks)), r.randint(0, 1)
            w = m.ReworkOrder.objects.get(pk=s.reworks[i])
            self.both(
                lambda: finish(p, w, n - lost, lost),
                lambda k: b.complete_rework(i, returned=n - lost, scrapped=lost, key=k),
            )
        elif what == "submit":
            self.both(lambda: hand_in(p, n), lambda k: b.submit(0, "gate", n, key=k))
        elif what == "decide" and b.submissions:
            i, d = r.randrange(len(b.submissions)), uid()
            out = r.choice(("RELEASED", "RELEASED", "REWORK", "SCRAP", "HOLD"))
            line = Line(Outcome(out), Source.UNDECIDED, n)
            self.both(
                lambda: dispose(self.qa, s.submissions[i], d, (out, "UNDECIDED", n)),
                lambda _: b.apply_disposition(i, d, [line]),
            )
        elif what == "undo" and b.entries:
            i = r.randrange(len(b.entries))
            e = m.QuantityLedgerEntry.objects.get(pk=s.entries[i])
            self.both(lambda: undo(p, e, caller=p.pm), lambda k: b.reverse_entry(i, key=k))


@pytest.mark.parametrize("seed", range(6))
def test_services_and_engine_give_the_same_answers(doubles: Doubles, seed: int) -> None:
    pair = Pair(seed)
    for _ in range(60):
        pair.step()
        assert figures(pair.p.book, pair.p.names.__getitem__) == figures(pair.book)
    assert pair.done >= 10 and pair.refused >= 5
