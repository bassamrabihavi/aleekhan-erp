"""PHASE_08 / slice 1 (WORK-AHEAD): the commands of Quality against each other and against the services of
Production on PostgreSQL. The second session is proven to WAIT for the first (``pg_blocking_pids``) and
decides on the committed result. SYNTHETIC values; committed rows go with the transactional flush."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.production.models import QcDispositionEntry, WorkBatch
from platform_core.quality import product_models as q
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked, dispositions, goods, holds, inspections, records, returns

from .phase08_product_world import Plant, Store, file_for, receive, unreceive, with_store
from .phase08_world import NOTE, World, refused, world
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase06_db_races import phase06_race as phase06_race  # pytest fixture
from .test_phase08_db_races import phase08_race as phase08_race  # pytest fixture
from .threads import run_concurrently

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase08_race")]
Record = q.QualityReleaseRecord
Act = Callable[[], Any]


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def store(w: World) -> Iterator[Store]:
    with with_store() as s:
        yield s


@pytest.fixture
def plant(store: Store, w: World) -> Plant:
    with transaction.atomic():
        return Plant(w)


@pytest.fixture
def keeper(store: Store) -> Who:
    return holder("warehouse_officer")


def race(first: Act, second: Act) -> str:
    """What the second session is told; "" when it did its work."""
    result = _second_session_waits_for_first(second, first)
    if isinstance(result, AleekhanError):
        return result.errors[0].code if result.errors else str(result.code)
    if isinstance(result, BaseException):
        raise result
    return ""


def packed(plant: Plant, qty: int = 6, **kw: Any) -> Record:
    with transaction.atomic():
        rec = plant.released(qty, **kw)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
    return rec


def test_a_receipt_and_a_withdrawal(w: World, plant: Plant, keeper: Who) -> None:
    one, two = packed(plant), packed(plant)

    def withdraw(rec: Record) -> Any:
        return w.call(records.withdraw, w.a, rec, reason=NOTE)

    assert race(lambda: receive(one, 2, keeper), lambda: withdraw(one)) == R8.RELEASE_RECORD_IN_USE
    assert race(lambda: withdraw(two), lambda: receive(two, 2, keeper)) == "STATE_NOT_ALLOWED"
    assert goods.net_received(one.pk) == 2 and goods.net_received(two.pk) == 0


def test_a_receipt_and_a_hold(w: World, plant: Plant, keeper: Who) -> None:
    one, two = packed(plant), packed(plant)

    def hold(rec: Record) -> Any:
        return w.call(holds.apply_hold, w.o, release_record_id=rec.pk, reason=NOTE)

    assert race(lambda: hold(one), lambda: receive(one, 2, keeper)) != ""
    assert race(lambda: receive(two, 2, keeper), lambda: hold(two)) == ""  # held in the store then
    assert (goods.net_received(one.pk), goods.net_received(two.pk)) == (0, 2)


def test_a_receipt_and_a_reversal(w: World, plant: Plant, keeper: Who) -> None:
    rec = packed(plant)
    d = rec.disposition
    assert d is not None
    assert race(lambda: receive(rec, 1, keeper), lambda: plant.reverse(d)) == R8.DISPOSITION_IN_USE
    rec.refresh_from_db()
    assert rec.state == "ACTIVE"


def test_a_receipt_taken_back_and_a_correction(w: World, plant: Plant, keeper: Who) -> None:
    rec = packed(plant)
    receipt = receive(rec, 6, keeper)
    files = file_for(w.a)
    rows = [{"grade_id": plant.g.grades["A+"].pk, "quantity": 6}]

    def correct() -> Any:
        return w.call(
            records.correct, w.a, rec, reason=NOTE, replacements=rows, evidence_document_revision_ids=files
        )

    assert race(lambda: unreceive(receipt, keeper), correct) == ""  # it waited and saw the empty store
    assert Record.objects.get(replaces=rec).quantity == 6


def test_two_decisions_on_one_inspection(w: World, plant: Plant) -> None:
    with transaction.atomic():
        i = plant.inspect(plant.g.submission(6))
    parts = ("RELEASED", "UNDECIDED", 6, "A+")
    second = partial(plant.decide, i, parts, by=w.a2)
    assert race(lambda: plant.decide(i, parts), second) == "VERSION_CONFLICT"
    assert QcDispositionEntry.objects.count() == Record.objects.count() == 1


def test_the_same_decision_twice_is_booked_once(w: World, plant: Plant) -> None:
    with transaction.atomic():
        i = plant.inspect(plant.g.submission(6))
    key = uuid.uuid4()
    lines = plant.lines(("RELEASED", "UNDECIDED", 6, "A+"))
    act = partial(w.call, dispositions.decide, w.a, i, lines=lines, note=NOTE, idempotency_key=key)
    result = _second_session_waits_for_first(act, act)
    assert result.replayed
    assert QcDispositionEntry.objects.count() == q.QualityDisposition.objects.count() == 1


def test_two_inspections_of_one_submission(w: World, plant: Plant) -> None:
    with transaction.atomic():
        sub = plant.g.submission(6)
    start = partial(w.call, inspections.start_product_inspection, qc_submission_id=sub.pk)
    assert race(lambda: start(w.m), lambda: start(w.a)) == R8.INSPECTION_ALREADY_OPEN


def test_a_reversal_and_a_decision_on_its_held_pieces(w: World, plant: Plant) -> None:
    with transaction.atomic():
        sub = plant.g.submission(6)
        d = plant.decide(plant.inspect(sub), ("HOLD", "UNDECIDED", 6, None))
        i = plant.inspect(sub)
    later = partial(plant.decide, i, ("SCRAP", "HELD", 6, None), by=w.a2)
    assert race(lambda: plant.reverse(d), later) != ""
    assert goods.open_quantity(sub.pk) == (6, 0)


def test_rework_that_came_back_and_a_reversal(w: World, plant: Plant) -> None:
    with transaction.atomic():
        d = plant.decide(plant.inspect(plant.g.submission(6)), ("REWORK", "UNDECIDED", 6, None))

    def rework() -> None:
        with transaction.atomic():
            plant.g.rework(2)

    assert race(rework, lambda: plant.reverse(d)) == R8.DISPOSITION_IN_USE


def test_two_releases_under_one_permit(w: World, plant: Plant) -> None:
    with transaction.atomic():
        dp = plant.g.permit("A", 8)
        one, two = (plant.inspect(plant.g.submission(5)) for _ in range(2))
    part = ("RELEASED", "UNDECIDED", 5, "A")
    second = partial(plant.decide, two, part, by=w.a2, permit=dp)
    assert race(lambda: plant.decide(one, part, permit=dp), second) == R8.DEVIATION_QUANTITY_EXCEEDED


def test_a_hold_is_not_lifted_while_blocked_goods_are_decided(w: World, plant: Plant, keeper: Who) -> None:
    rec = packed(plant)
    receive(rec, 6, keeper)
    h = plant.hold(rec)
    decide = partial(
        w.call, blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=2, reason=NOTE
    )
    lift = partial(w.call, holds.release_hold, w.a2, h, note=NOTE)
    assert race(decide, lift) == "VERSION_CONFLICT"  # the decision raised the version of the hold
    h.refresh_from_db()
    refused(lambda: w.call(holds.release_hold, w.a2, h, note=NOTE), R8.BLOCKED_GOODS_STILL_OPEN)
    b = q.QualityBlockedGoodsDisposition.objects.get()

    def issue() -> str:
        with transaction.atomic():
            return blocked.goods_issued(w.o.caller, blocked_goods_disposition_id=b.pk, issued_quantity=2)

    assert race(issue, issue) == ""
    assert WorkBatch.objects.filter(source_id=b.pk).count() == 1  # told twice, sent once


def test_rev1341_goods_are_posted_out_while_the_rest_is_ended(w: World, plant: Plant, keeper: Who) -> None:
    rec = packed(plant)
    receive(rec, 6, keeper)
    h = plant.hold(rec)
    for first in ("issue", "end"):
        h.refresh_from_db()
        out = w.call(
            blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=2, reason=NOTE
        )
        b = q.QualityBlockedGoodsDisposition.objects.get(pk=out.id)

        def issue(b: Any = b) -> None:
            with transaction.atomic():
                blocked.goods_issued(w.o.caller, blocked_goods_disposition_id=b.pk, issued_quantity=1)

        end = partial(w.call, blocked.end_blocked, w.a2, b, reason=NOTE)
        if first == "issue":
            assert race(issue, end) == "VERSION_CONFLICT"
        else:
            assert race(end, issue) == R8.STATE_NOT_ALLOWED
        b.refresh_from_db()
        opened = WorkBatch.objects.filter(source_id=b.pk).count()
        assert (b.state, b.issued_quantity, opened) == (
            ("OPEN", 1, 1) if first == "issue" else ("ENDED", 0, 0)
        )


def test_rev1340_a_reversal_and_a_decision_on_the_open_inspection(w: World, plant: Plant) -> None:
    with transaction.atomic():
        sub = plant.g.submission(5)
        d = plant.decide(plant.inspect(sub), ("SCRAP", "UNDECIDED", 1, None))
        other = plant.inspect(sub)
    second = partial(plant.decide, other, ("RELEASED", "UNDECIDED", 4, "A+"))
    assert race(lambda: plant.reverse(d, by=w.a2), second) == "VERSION_CONFLICT"


def test_a_notice_and_a_withdrawal(w: World, plant: Plant) -> None:
    rec = packed(plant)
    back = uuid.uuid4()

    def announce() -> None:
        with transaction.atomic():
            returns.announce(w.o.caller, return_id=back, release_record_ids=[rec.pk], received_quantity=1)

    withdraw = partial(w.call, records.withdraw, w.a, rec, reason=NOTE)
    assert race(announce, withdraw) == R8.RELEASE_RECORD_IN_USE


def test_the_same_return_is_decided_once(w: World, plant: Plant, keeper: Who) -> None:
    rec = packed(plant)
    receive(rec, 6, keeper)
    back = plant.came_back([rec], 2)
    rows = [{"outcome": "RELEASED", "quantity": 2, "original_release_record_id": rec.pk,
             "grade_id": plant.g.grades["A+"].pk}]  # fmt: skip
    decide = partial(w.call, returns.decide_return, w.a, back, parts=rows, note=NOTE)
    assert race(decide, partial(decide, idempotency_key=uuid.uuid4())) == "VERSION_CONFLICT"
    assert Record.objects.filter(origin="CUSTOMER_RETURN").count() == 1


def test_rev1360_two_returns_of_one_shipment_line(w: World, plant: Plant, keeper: Who) -> None:
    """Commands of the engine wait for each other at the audit chain already; whoever writes past the engine
    waits at the lock of the line, which the last race holds alone."""
    a = packed(plant)
    receive(a, 6, keeper)
    line = uuid.uuid4()

    def ask(rec: Record, n: int, gross: int) -> uuid.UUID:
        back = uuid.uuid4()
        with transaction.atomic():
            returns.announce(w.o.caller, return_id=back, release_record_ids=[rec.pk], received_quantity=n)
            return returns.request_reinspection(
                w.o.caller,
                return_id=back,
                origin="REFUSED",
                counted_quantity=n,
                reason=NOTE,
                received_at=db_now(),
                shipment_line_id=line,
                shipped_quantities=[(rec.pk, gross)],
            )

    assert race(lambda: ask(a, 2, 3), lambda: ask(a, 2, 3)) == R8.RETURN_QUANTITY_EXCEEDED
    hold_line = partial(goods.sql, "SELECT public.phase08_lock_shipment_line(%s)", line)
    assert race(hold_line, lambda: ask(a, 1, 3)) == ""  # it waited, and there was room
    assert q.QualityReturnReinspection.objects.filter(shipment_line_id=line).count() == 2


def test_rev1360_a_decision_and_a_request_on_one_line(w: World, plant: Plant, keeper: Who) -> None:
    a, b = packed(plant), packed(plant)
    for rec in (a, b):
        receive(rec, 6, keeper)
    line, gross = uuid.uuid4(), [(a.pk, 3), (b.pk, 2)]
    with transaction.atomic():
        one = plant.came_back([a, b], 2, shipped=gross, line=line)
        two = plant.came_back([a, b], 2, shipped=gross, line=line)

    def decide(back: q.QualityReturnReinspection) -> Any:
        parts = [{"outcome": "RELEASED", "quantity": 2, "original_release_record_id": a.pk,
                  "grade_id": plant.g.grades["A+"].pk}]  # fmt: skip
        return w.call(returns.decide_return, w.a, back, parts=parts, note=NOTE)

    assert race(lambda: decide(one), lambda: decide(two)) == R8.RETURN_QUANTITY_EXCEEDED
    two.refresh_from_db()
    assert two.state != "DECIDED"


def test_everybody_at_once_meets_no_deadlock(w: World, plant: Plant, keeper: Who) -> None:
    """Free order, no staging: every call works or is refused with a reason of ours."""
    recs = [packed(plant, 4) for _ in range(3)]
    with transaction.atomic():
        sub = plant.g.submission(5)
        i = plant.inspect(sub)
    files = file_for(w.a)
    n = db_now()
    assert n

    def act(k: int) -> Any:
        rec = Record.objects.get(pk=recs[k % 3].pk)
        kind = k % 6
        if kind == 0:
            return receive(rec, 2, keeper)
        if kind == 1:
            return w.call(records.withdraw, w.a, rec, reason=NOTE)
        if kind == 2:
            return w.call(holds.apply_hold, w.o, release_record_id=rec.pk, reason=NOTE)
        if kind == 3:
            assert rec.disposition is not None
            return plant.reverse(rec.disposition)
        if kind == 4:
            return plant.decide(i, ("RELEASED", "UNDECIDED", 5, "A+"))
        rows = [{"grade_id": plant.g.grades["A+"].pk, "quantity": 4}]
        return w.call(
            records.correct, w.a, rec, reason=NOTE, replacements=rows, evidence_document_revision_ids=files
        )

    done = []
    for shift in range(3):
        done += run_concurrently(partial(lambda by, k: act(k * 5 + by), shift), 8)
    bad = [x for x in done if isinstance(x, BaseException) and not isinstance(x, AleekhanError)]
    assert not bad, bad
    assert any(not isinstance(x, BaseException) for x in done)
    booked = q.QualityDispositionLine.objects.count()
    assert QcDispositionEntry.objects.count() == booked
