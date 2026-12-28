"""REV of 07.3 part B, round 5: two sessions in the commands of the floor (separate connections, committed
rows). The second session starts while the first is still open and is proven to wait for it."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from functools import partial
from typing import Any

import pytest
from django.db import transaction
from django.db.models import Sum

from platform_core.devtools import phase07_factories as f7
from platform_core.engine.errors import AleekhanError
from platform_core.production import (
    approvals,
    batches,
    downtimes,
    floor,
    interfaces,
    ports,
    shifts,
    standin,
    transfers,
)
from platform_core.production import models as m
from platform_core.production.refusals import R7, reason_of

from .phase06_world import catalogue
from .phase07_calendar import daily_calendar, give_calendar
from .phase07_floor import Doubles, cancel_line, days_ago, key, new_line, supervisor
from .phase07_plant import Plant
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase07_approvals import Two
from .test_phase07_floor_services import CHAIN, begin, count, finish, fix, hand_in, open_shift, spoil, undo
from .test_phase07_orders import WHY
from .test_phase07_shifts import today
from .test_phase07_walk import dispose

pytestmark = pytest.mark.django_db(transaction=True)
Act = Callable[[], Any]
uid = uuid.uuid4


@pytest.fixture
def world(audit_cleanup: None) -> Iterator[Doubles]:
    catalogue()
    f7.ensure_phase07_catalogue()
    doubles = Doubles()
    with ports.connected(doubles.ports):
        yield doubles


def tx[T](act: Callable[[], T]) -> T:
    with transaction.atomic():
        return act()


@pytest.fixture
def plant(world: Doubles) -> Plant:
    return tx(lambda: Plant(CHAIN).running(6))


def race(first: Act, second: Act) -> str:
    """What the second session is told; "" when it did its work."""
    result = _second_session_waits_for_first(partial(tx, second), first)
    if isinstance(result, AleekhanError):
        return reason_of(result)
    assert not isinstance(result, BaseException), result
    return ""


def balanced() -> None:
    """Every balance is the sum of its ledger, and none is negative."""
    seen: dict[tuple[Any, str], int] = {}
    for e in m.QuantityLedgerEntry.objects.all():
        for bucket, sign in ((e.from_bucket, -1), (e.to_bucket, 1)):
            if bucket:
                at = (e.batch_operation_id, bucket)
                seen[at] = seen.get(at, 0) + sign * e.qty
    held = {(w.batch_operation_id, w.bucket): w.qty for w in m.WipBalance.objects.all()}
    assert {k: n for k, n in held.items() if n} == {k: n for k, n in seen.items() if n}
    assert all(n >= 0 for n in held.values())


def test_the_last_unit_is_counted_once(plant: Plant) -> None:
    a = tx(lambda: begin(plant))
    tx(lambda: count(plant, a, 5))
    one = partial(count, plant, a, 1)
    assert race(one, one) == R7.OUTPUT_EXCEEDS_INPUT
    balanced()


def test_the_last_unit_is_good_or_spoiled(plant: Plant) -> None:
    a = tx(lambda: begin(plant))
    tx(lambda: count(plant, a, 5))
    assert race(partial(spoil, plant, a, 1), partial(count, plant, a, 1)) == R7.OUTPUT_EXCEEDS_INPUT
    balanced()


def test_the_same_key_counts_once_and_never_other_content(plant: Plant) -> None:
    a, k = tx(lambda: begin(plant)), key()
    again = partial(count, plant, a, 2, idempotency_key=k)
    assert race(again, again) == ""
    assert m.QuantityLedgerEntry.objects.aggregate(n=Sum("qty"))["n"] == 2
    k = key()
    first, other = (partial(count, plant, a, n, idempotency_key=k) for n in (1, 2))
    assert race(first, other) == R7.IDEMPOTENCY_PAYLOAD_MISMATCH
    balanced()


def test_undo_and_the_hand_over_to_quality(plant: Plant) -> None:
    a = tx(lambda: begin(plant))
    e = tx(lambda: count(plant, a, 3))
    calendar = tx(daily_calendar)
    tx(lambda: give_calendar(plant.line, calendar))
    day: dict[str, Any] = {"line_id": plant.line.pk, "business_date": today(), "shift_id": calendar.pk}
    tx(lambda: shifts.open_shift(plant.sup, **day))
    assert race(partial(hand_in, plant, 3), partial(undo, plant, e)) == R7.REVERSAL_BREAKS_NEXT_OPERATION
    balanced()


def test_an_undo_first_leaves_nothing_to_hand_in(plant: Plant) -> None:
    e = tx(lambda: count(plant, begin(plant), 3))
    back = partial(undo, plant, e, caller=plant.pm)
    assert race(back, partial(hand_in, plant, 3)) == R7.SUBMISSION_EXCEEDS_READY
    assert race(partial(count, plant, m.ProductionActivity.objects.get(), 1), back) == R7.ALREADY_REVERSED
    balanced()


def test_closed_work_is_not_counted(plant: Plant) -> None:
    a = tx(lambda: begin(plant))
    end = partial(floor.close_activity, plant.operator, a.pk, expected_version=a.row_version)
    assert race(end, partial(count, plant, a, 1)) == R7.STATE_NOT_ALLOWED


def test_the_line_changes_or_the_work_starts(plant: Plant) -> None:
    batch, far = plant.batch(), tx(new_line)
    move = partial(
        batches.assign_batch_line,
        plant.pm,
        batch.pk,
        line_id=far.pk,
        batch_operation_ids=plant.op_ids(["cut"]),
        expected_version=batch.row_version,
        reason=WHY,
    )
    assert race(partial(begin, plant), move) == R7.BATCH_HAS_OPEN_WORK


def test_a_split_and_an_output_share_the_units(plant: Plant) -> None:
    a, batch = tx(lambda: begin(plant)), plant.batch()
    split = partial(
        batches.split_batch,
        plant.sup,
        batch.pk,
        qty=2,
        completed_operation_ids=[],
        reason=WHY,
        expected_version=batch.row_version,
        idempotency_key=key(),
    )
    assert race(split, partial(count, plant, a, 5)) == R7.OUTPUT_EXCEEDS_INPUT  # 4 are left here
    balanced()


def test_rework_ends_once(plant: Plant) -> None:
    a = tx(lambda: begin(plant))
    w = tx(lambda: fix(plant, a, 1))
    assert race(partial(finish, plant, w, 1), partial(finish, plant, w, 0, 1)) in (
        R7.REWORK_EXCEEDS_OPEN,
        "VERSION_CONFLICT",
    )
    balanced()


def test_scrap_is_replaced_once_or_taken_back(plant: Plant) -> None:
    a = tx(lambda: begin(plant))
    lost = tx(lambda: spoil(plant, a, 1))
    ask = partial(
        approvals.request_replacement,
        plant.sup,
        plant.batch().pk,
        scrap_entry_ids=[lost.pk],
        qty=1,
        needs_material=False,
        reason=WHY,
    )
    first, second = (partial(ask, idempotency_key=key()) for _ in range(2))
    assert race(first, second) == R7.REPLACEMENT_EXCEEDS_SCRAP
    assert race(partial(count, plant, a, 1), partial(undo, plant, lost, caller=plant.pm)) == (
        R7.SCRAP_USED_BY_REPLACEMENT
    )


def test_the_last_set_is_taken_in_once(world: Doubles) -> None:
    """The limit of a handover lives in the services only: two sessions at the receiving line."""
    two = tx(Two)
    p = two.p
    for name in ("cut", "paint"):
        tx(partial(lambda n: count(p, begin(p, n), 5), name))
    tx(lambda: two.take(two.give(3), 3))
    stamp = tx(lambda: begin(p, "stamp", caller=two.worker))
    tx(lambda: count(p, stamp, 2, caller=two.worker))
    one = partial(count, p, stamp, 1, caller=two.worker)
    assert race(one, one) == R7.TRANSFER_NOT_RECEIVED
    balanced()


def test_a_handover_and_the_undo_of_its_units(world: Doubles) -> None:
    """REV-1003, both orders: accepted first, the undo is refused; undone first, nothing is accepted."""
    two = tx(Two)
    p = two.p
    tx(lambda: count(p, begin(p, "cut"), 6))
    paint = tx(lambda: begin(p, "paint"))
    one, two_more = tx(lambda: count(p, paint, 3)), tx(lambda: count(p, paint, 3))
    t = tx(lambda: two.give(6))
    version = m.BatchTransfer.objects.get(pk=t.pk).row_version
    take = partial(transfers.receive_transfer, two.taker, t.pk, received_qty=6, expected_version=version)
    assert race(partial(undo, p, one, caller=p.pm), take) == R7.COMPLETE_SETS_EXCEEDED
    tx(lambda: count(p, paint, 3))
    assert race(take, partial(undo, p, two_more, caller=p.pm)) == R7.UNITS_HANDED_OVER
    balanced()


def test_a_wrong_count_goes_back_once_and_is_not_used_meanwhile(world: Doubles) -> None:
    """DEC-158: sending back against itself, against the use of the units, and the new
    count against another one."""
    two = tx(Two)
    p = two.p
    for name in ("cut", "paint"):
        tx(partial(lambda n: count(p, begin(p, n), 6), name))
    t = tx(lambda: two.take(two.give(6), 6))
    stamp = tx(lambda: begin(p, "stamp", caller=two.worker))

    def back(t: m.BatchTransfer) -> Act:
        version = m.BatchTransfer.objects.get(pk=t.pk).row_version
        act = partial(transfers.send_back_transfer, p.pm, t.pk, reason=WHY, expected_version=version)
        return act

    # used first: only the rest goes back
    assert race(partial(count, p, stamp, 2, caller=two.worker), back(t)) == ""
    t.refresh_from_db()
    assert (t.status, t.sent_back_qty) == ("SENT_BACK", 4)
    # the new count, by two sessions
    give = partial(two.give, 4)
    assert race(give, give) == R7.STATE_NOT_ALLOWED
    n = m.BatchTransfer.objects.get(recount_of=t)
    tx(lambda: two.take(n, 4))
    # sent back first: nothing is left to use; and never twice
    again = back(n)
    assert race(again, partial(count, p, stamp, 1, caller=two.worker)) == R7.TRANSFER_NOT_RECEIVED
    n = tx(lambda: two.take(give(), 4))
    again = back(n)
    assert race(again, again) == "VERSION_CONFLICT"
    assert m.BatchTransfer.objects.filter(status="SENT_BACK").count() == 3
    balanced()


def test_a_late_stop_is_recorded_once(plant: Plant, world: Doubles) -> None:
    """DEC-159: two sessions, the same time of the same line."""
    day = tx(lambda: days_ago(open_shift(plant), 2))
    cause = tx(lambda: f7.reason("LINE_STOP"))

    def late(minute: int) -> Act:
        at = day.planned_start_at + timedelta(minutes=minute)
        return partial(
            downtimes.start_downtime,
            plant.pm,
            line_id=plant.line.pk,
            reason_code_id=cause.pk,
            started_at=at,
            ended_at=at + timedelta(minutes=10),
            late_reason=WHY,
        )

    assert race(late(0), late(5)) == R7.STOP_OVERLAPS
    assert race(late(20), late(30)) == ""
    assert m.ProductionDowntime.objects.count() == 3


def test_a_late_stop_is_voided_once_and_its_time_is_free_afterwards(plant: Plant, world: Doubles) -> None:
    """Register entry "Late stop entered wrongly": two sessions; one against a new stop of that time."""
    at = tx(lambda: days_ago(open_shift(plant), 2)).planned_start_at
    cause = tx(lambda: f7.reason("LINE_STOP"))
    late = partial(
        downtimes.start_downtime,
        plant.pm,
        line_id=plant.line.pk,
        reason_code_id=cause.pk,
        started_at=at,
        ended_at=at + timedelta(minutes=10),
        late_reason=WHY,
    )
    d = tx(late)
    void = partial(downtimes.void_downtime, plant.pm, d.pk, reason=WHY, expected_version=d.row_version)
    assert race(void, void) == "VERSION_CONFLICT"
    e = tx(late)
    again = partial(downtimes.void_downtime, plant.pm, e.pk, reason=WHY, expected_version=e.row_version)
    # whoever is first: the new one is refused while the wrong one still counts, or it finds its time free
    assert race(again, late) in ("", R7.STOP_OVERLAPS)
    counted = m.ProductionDowntime.objects.filter(status="RESOLVED").count()
    assert counted <= 1 and m.ProductionDowntime.objects.filter(status="VOIDED").count() == 2


def test_the_store_takes_a_release_once_and_packing_spoils_nothing_received(
    plant: Plant, world: Doubles
) -> None:
    from platform_core.devtools.engine_fixtures import with_role

    tx(lambda: count(plant, begin(plant), 2))
    sub, d = tx(lambda: hand_in(plant, 2)), uid()
    dispose(tx(lambda: with_role("qa_inspector")[1]), sub.pk, d, ("RELEASED", "UNDECIDED", 2))
    pack = tx(lambda: begin(plant, "pack"))
    tx(lambda: count(plant, pack, 2))
    rel = ports.QcRelease(uid(), d, sub.pk, plant.batch().pk)
    world.releases[rel.qc_release_id] = rel
    keeper = tx(lambda: with_role("warehouse_officer")[1])

    def receive() -> Any:
        return interfaces.apply_fg_receipt(
            keeper,
            receipt_id=uid(),
            work_batch_id=rel.work_batch_id,
            qc_submission_id=sub.pk,
            qc_release_id=rel.qc_release_id,
            qty=2,
            idempotency_key=key(),
        )

    assert race(receive, partial(spoil, plant, pack, 1, from_good=True)) == R7.GOODS_ALREADY_RECEIVED
    assert race(partial(begin, plant, "cut"), receive) == R7.RECEIPT_EXCEEDS_RELEASED
    balanced()


def test_a_shift_is_opened_once_and_not_withdrawn_after_its_handover(plant: Plant) -> None:
    calendar = tx(daily_calendar)
    tx(lambda: give_calendar(plant.line, calendar))
    mate = tx(lambda: supervisor(plant.line))
    day: dict[str, Any] = {"line_id": plant.line.pk, "business_date": today(), "shift_id": calendar.pk}
    assert race(partial(shifts.open_shift, plant.sup, **day), partial(shifts.open_shift, mate, **day)) == (
        R7.SHIFT_ALREADY_OPEN
    )
    s = m.ShiftInstance.objects.get()
    hand = partial(shifts.submit_handover, plant.sup, s.pk, expected_version=s.row_version)
    back = partial(shifts.withdraw_shift, plant.sup, s.pk, reason=WHY, expected_version=s.row_version)
    assert race(hand, back) == "VERSION_CONFLICT"


def test_replacing_a_supervisor_and_the_decision_on_the_handover(plant: Plant) -> None:
    """Packet part 4, question 6, both orders and two managers at once."""
    calendar = tx(daily_calendar)

    def waiting() -> tuple[m.ShiftHandover, m.ShiftInstance, list[Any]]:
        """A line of its own: yesterday handed over, today opened by the first of three supervisors."""
        line = tx(new_line)
        tx(lambda: give_calendar(line, calendar))
        giver, *people = [tx(lambda: supervisor(line)) for _ in range(4)]
        day: dict[str, Any] = {"line_id": line.pk, "business_date": today(), "shift_id": calendar.pk}
        first = tx(lambda: shifts.open_shift(giver, **day))
        h = tx(lambda: shifts.submit_handover(giver, first.pk, expected_version=first.row_version))
        tx(lambda: days_ago(first))
        return h, tx(lambda: shifts.open_shift(people[0], **day)), people

    def named(s: m.ShiftInstance, who: Any) -> Act:
        given = {"supervisor_user_id": who.user_id, "reason": WHY, "expected_version": s.row_version}
        return partial(standin.replace_supervisor, plant.pm, s.pk, **given)

    def decided(h: m.ShiftHandover, who: Any) -> Act:
        return partial(shifts.decide_handover, who, h.pk, accept=True, expected_version=h.row_version)

    h, s, (away, mate, third) = waiting()
    assert race(named(s, mate), decided(h, away)) == "ACCESS_DENIED"  # named first: the old one is out
    s.refresh_from_db()
    assert race(named(s, third), named(s, away)) == "VERSION_CONFLICT"
    tx(decided(h, third))
    h.refresh_from_db()
    assert (h.status, h.received_by_id) == ("ACCEPTED", third.user_id)
    h, s, (away, mate, _) = waiting()
    assert race(decided(h, away), named(s, mate)) == R7.NO_HANDOVER_WAITS  # decided first: nothing to do
    s.refresh_from_db()
    assert (s.supervisor_id, s.replaced_supervisor_id) == (away.user_id, None)


def test_the_cancelled_customer_order_and_the_first_start(plant: Plant) -> None:
    """REV-1016: whoever comes first; the other one is refused, never both."""
    assert race(partial(cancel_line, plant.serial.pk, plant.pm), partial(begin, plant)) == R7.SERIAL_CANCELLED
    assert not m.ProductionActivity.objects.exists()
    second = tx(lambda: Plant(CHAIN).running(6))
    assert (
        race(partial(begin, second), partial(cancel_line, second.serial.pk, second.pm)) == "STATE_NOT_ALLOWED"
    )
    second.serial.refresh_from_db()
    assert second.serial.status == "IN_PRODUCTION"
