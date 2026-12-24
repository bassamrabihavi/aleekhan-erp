"""07.3 part B: line split, replacement of scrap, handover between lines (synthetic data)."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools.engine_fixtures import give_role, with_role
from platform_core.engine.errors import AccessDenied, NotFound, VersionConflict
from platform_core.production import approvals, batches, floor, interfaces, transfers
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.production.start import Hold

from .phase07_floor import Doubles, doubles, key, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, count, fix, hand_in, spoil, undo
from .test_phase07_guards import LINE
from .test_phase07_orders import WHY, rows, sent, uid

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    return Plant(CHAIN).running(6)


# ------------------------------------------------------------------------------------------- line split
def ask(p: Plant, other: Any, **over: Any) -> m.LineSplitRequest:
    given: dict[str, Any] = {
        "opc_operation_ids": [p.ops["cut"].pk],
        "shares": [{"line_id": p.line.pk, "qty": 4}, {"line_id": other.pk, "qty": 2}],
        "reason": WHY,
        "idempotency_key": key(),
    }
    caller = over.pop("caller", p.sup)
    return approvals.request_line_split(caller, p.order.pk, **{**given, **over})


def decide(r: m.LineSplitRequest, caller: Any, approve: bool = True, **over: Any) -> m.LineSplitRequest:
    r.refresh_from_db()
    given: dict[str, Any] = {"reason": WHY, "expected_version": r.row_version}
    return approvals.decide_line_split(caller, r.pk, approve=approve, **{**given, **over})


def test_one_order_on_two_lines_needs_the_planning_manager(plant: Plant) -> None:
    other, k = new_line(), key()
    planner = with_role("planning_manager")[1]
    r = ask(plant, other, idempotency_key=k)
    assert r.status == "REQUESTED" and sent("production.line_split.requested", status="REQUESTED") == 1
    before = rows()
    assert ask(plant, other, idempotency_key=k).pk == r.pk
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        ask(plant, other, idempotency_key=k, reason="synthetic other")
    with pytest.raises(NotFound):
        ask(plant, other, caller=supervisor(other))
    with pytest.raises(AccessDenied):
        ask(plant, other, caller=plant.operator)
    one = {"line_id": plant.line.pk, "qty": 4}
    for shares, reason in (
        ([one], R7.INVALID),
        ([one, one], R7.INVALID),
        ([one, {"line_id": other.pk, "qty": 3}], R7.BATCH_QTY_EXCEEDS_ORDER),
        ([one, {"line_id": uid(), "qty": 1}], R7.INVALID),
        ([one, {"line_id": other.pk, "qty": 0}], R7.QUANTITY_NOT_INTEGER),
    ):
        with refuses(reason):
            ask(plant, other, shares=shares)
    with refuses(R7.INVALID):
        ask(plant, other, opc_operation_ids=[uid()])
    with pytest.raises(AccessDenied):
        decide(r, plant.pm)
    with pytest.raises(VersionConflict):
        decide(r, planner, expected_version=99)
    assert rows() == before
    done = decide(r, planner)
    assert (done.status, done.decided_by_id) == ("APPROVED", planner.user_id)
    assert sent("production.line_split.decided", status="APPROVED") == 1
    with refuses(R7.STATE_NOT_ALLOWED):
        decide(r, planner, approve=False)

    # what it is for: units that were cut already move to the other line
    count(plant, begin(plant), 4)
    whole = plant.batch()
    part = batches.split_batch(
        plant.sup,
        whole.pk,
        qty=2,
        completed_operation_ids=[],
        reason=WHY,
        expected_version=whole.row_version,
        idempotency_key=key(),
        line_split_request_id=r.pk,
    )
    batches.assign_batch_line(
        plant.pm,
        part.pk,
        line_id=other.pk,
        batch_operation_ids=plant.op_ids(["cut"], part),
        expected_version=part.row_version,
        reason=WHY,
    )
    assert plant.op("cut", part).line_id == other.pk


def test_a_refused_and_a_withdrawn_split(plant: Plant) -> None:
    other, planner = new_line(), with_role("planning_manager")[1]
    r = decide(ask(plant, other), planner, approve=False)
    assert r.status == "REJECTED"
    w = ask(plant, other)
    back: dict[str, Any] = {"reason": WHY, "expected_version": w.row_version}
    with pytest.raises(AccessDenied):  # another supervisor of the same line
        approvals.withdraw_line_split(supervisor(plant.line), w.pk, **back)
    assert approvals.withdraw_line_split(plant.sup, w.pk, **back).status == "WITHDRAWN"
    assert sent("production.line_split.withdrawn", line_split_request_id=w.pk) == 1
    with refuses(R7.STATE_NOT_ALLOWED):
        decide(w, planner)
    with pytest.raises(NotFound):
        approvals.withdraw_line_split(plant.sup, uid(), **back)


# ------------------------------------------------------------------------------------------- replacement
def again(p: Plant, e: Any, n: Any, **over: Any) -> m.ReplacementRequest:
    given: dict[str, Any] = {
        "scrap_entry_ids": [e.pk],
        "qty": n,
        "needs_material": False,
        "reason": WHY,
        "idempotency_key": key(),
    }
    return approvals.request_replacement(over.pop("caller", p.sup), p.batch().pk, **{**given, **over})


def test_scrap_is_made_again_only_with_an_approval(plant: Plant) -> None:
    a = begin(plant)
    e, k = spoil(plant, a, 2), key()
    count(plant, a, 4)
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):
        count(plant, a, 1)
    q = again(plant, e, 2, idempotency_key=k, needs_material=True)
    assert (q.status, q.qty, q.needs_material, q.reason) == ("REQUESTED", 2, True, WHY)
    before = rows()
    assert again(plant, e, 2, idempotency_key=k, needs_material=True).pk == q.pk
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        again(plant, e, 1, idempotency_key=k)
    with refuses(R7.REPLACEMENT_EXCEEDS_SCRAP):
        again(plant, e, 1)
    with refuses(R7.INVALID):
        again(plant, e, 1, needs_material="no")
    with refuses(R7.INVALID):
        again(plant, e, 1, scrap_entry_ids=[uid()])
    with pytest.raises(NotFound):
        again(plant, e, 1, caller=supervisor(new_line()))
    with pytest.raises(AccessDenied):
        again(plant, e, 1, caller=plant.operator)
    decision: dict[str, Any] = {"reason": WHY, "expected_version": q.row_version}
    with pytest.raises(AccessDenied):
        approvals.approve_replacement(plant.sup, q.pk, **decision)
    with pytest.raises(NotFound):
        approvals.approve_replacement(plant.pm, uid(), **decision)
    with pytest.raises(VersionConflict):
        approvals.approve_replacement(plant.pm, q.pk, reason=WHY, expected_version=99)
    assert rows() == before
    ok = approvals.approve_replacement(plant.pm, q.pk, **decision)
    assert (ok.status, ok.decided_by_id) == ("APPROVED", plant.pm.user_id)
    for verb in ("requested", "approved"):
        assert sent(f"production.replacement.{verb}", replacement_request_id=q.pk) == 1
    count(plant, a, 2)
    with refuses(R7.REPLACEMENT_ALREADY_USED):
        approvals.cancel_replacement(plant.pm, q.pk, reason=WHY, expected_version=ok.row_version)


def test_a_refused_and_a_cancelled_replacement(plant: Plant) -> None:
    a = begin(plant)
    e = spoil(plant, a, 1)
    no = again(plant, e, 1)
    no = approvals.reject_replacement(plant.pm, no.pk, reason=WHY, expected_version=no.row_version)
    assert no.status == "REJECTED"
    q = again(plant, e, 1)
    q = approvals.approve_replacement(plant.pm, q.pk, reason=WHY, expected_version=q.row_version)
    q = approvals.cancel_replacement(plant.pm, q.pk, reason=WHY, expected_version=q.row_version)
    assert q.status == "CANCELLED" and sent("production.replacement.cancelled") == 1
    count(plant, a, 5)
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):
        count(plant, a, 1)


def test_who_asked_does_not_decide(plant: Plant) -> None:
    """The production manager may not ask; so one person with both roles is made here."""
    user, both = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=plant.line.org_unit)
    give_role(user, "production_manager")
    q = again(plant, spoil(plant, begin(plant), 1), 1, caller=both)
    with refuses(R7.APPROVER_IS_REQUESTER):
        approvals.approve_replacement(both, q.pk, reason=WHY, expected_version=q.row_version)


# ------------------------------------------------------------------------------------------- transfers
class Two:
    """Cut and paint on one line, everything after them on another."""

    def __init__(self) -> None:
        self.p = Plant(LINE)
        self.p.create()
        self.p.release()
        self.far = new_line()
        self.taker = supervisor(self.far)
        self.p.new_batch(6)
        names = ("stamp", "close", "polish", "gate", "pack")
        batch = self.p.batch()
        batches.assign_batch_line(
            self.p.pm,
            batch.pk,
            line_id=self.far.pk,
            batch_operation_ids=self.p.op_ids(names),
            expected_version=batch.row_version,
            reason=WHY,
        )
        self.worker, _ = self.p.person(self.far)

    def give(self, n: Any, **over: Any) -> m.BatchTransfer:
        given: dict[str, Any] = {"to_line_id": self.far.pk, "qty": n, "idempotency_key": key()}
        return transfers.propose_transfer(
            over.pop("caller", self.p.sup), self.p.batch().pk, **{**given, **over}
        )

    def take(self, t: m.BatchTransfer, n: Any, **over: Any) -> m.BatchTransfer:
        t.refresh_from_db()
        given: dict[str, Any] = {"received_qty": n, "expected_version": t.row_version}
        return transfers.receive_transfer(over.pop("caller", self.taker), t.pk, **{**given, **over})


@pytest.fixture
def two(doubles: Doubles) -> Two:
    return Two()


def test_a_line_takes_in_only_what_its_receiver_counted(two: Two) -> None:
    p, k = two.p, key()
    cut = begin(p, "cut")
    count(p, cut, 4)
    paint = begin(p, "paint")
    count(p, paint, 3)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        begin(p, "stamp", caller=two.worker)
    with refuses(R7.COMPLETE_SETS_EXCEEDED):  # 4 cut, 3 painted: 3 sets
        two.give(4)
    t = two.give(2, idempotency_key=k)
    assert (t.status, t.from_line_id, t.to_line_id, t.proposed_qty) == ("PROPOSED", p.line.pk, two.far.pk, 2)
    before = rows()
    assert two.give(2, idempotency_key=k).pk == t.pk
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        two.give(1, idempotency_key=k)
    with refuses(R7.STATE_NOT_ALLOWED):  # one open handover per batch
        two.give(1)
    with pytest.raises(NotFound):  # neither the sender nor a third line receives
        two.take(t, 2, caller=p.sup)
    with pytest.raises(AccessDenied):
        two.take(t, 2, caller=two.worker)
    with pytest.raises(VersionConflict):
        two.take(t, 2, expected_version=99)
    assert rows() == before
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        begin(p, "stamp", caller=two.worker)
    assert two.take(t, 2).status == "ACCEPTED"
    assert sent("production.transfer.received", status="ACCEPTED") == 1
    stamp = begin(p, "stamp", caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):  # 4 were cut, 2 came over
        count(p, stamp, 3, caller=two.worker)
    count(p, stamp, 1, caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        spoil(p, stamp, 2, caller=two.worker, passed_operation_ids=p.op_ids(["paint"]))
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        fix(p, stamp, 2, caller=two.worker)
    count(p, stamp, 1, caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        begin(p, "stamp", caller=two.worker)
    with refuses(R7.COMPLETE_SETS_EXCEEDED):  # 3 sets, 2 went
        two.give(2)
    two.take(two.give(1), 1)
    count(p, stamp, 1, caller=two.worker)


def test_a_dispute_hands_nothing_over(two: Two) -> None:
    for name in ("cut", "paint"):
        count(two.p, begin(two.p, name), 3)
    t = two.take(two.give(3), 2, note="synthetic")
    assert (t.status, t.received_qty, t.note) == ("DISPUTED", 2, "synthetic")
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        begin(two.p, "stamp", caller=two.worker)
    with refuses(R7.STATE_NOT_ALLOWED):
        two.take(t, 3)
    assert two.take(two.give(3), 3).status == "ACCEPTED"


def test_withdrawing_and_holding_a_handover(two: Two, doubles: Doubles) -> None:
    for name in ("cut", "paint"):
        count(two.p, begin(two.p, name), 3)
    t = two.give(3)
    back: dict[str, Any] = {"reason": WHY, "expected_version": t.row_version}
    with pytest.raises(NotFound):
        transfers.withdraw_transfer(two.taker, t.pk, **back)
    for hold, reason in ((Hold.ON_HOLD, R7.BATCH_ON_QUALITY_HOLD), (Hold.UNKNOWN, R7.QUALITY_HOLD_UNKNOWN)):
        doubles.hold = hold
        with refuses(reason):
            two.take(t, 3)
    assert transfers.withdraw_transfer(two.p.sup, t.pk, **back).status == "WITHDRAWN"
    assert sent("production.transfer.withdrawn", batch_transfer_id=t.pk) == 1
    with refuses(R7.QUALITY_HOLD_UNKNOWN):
        two.give(3)
    doubles.hold = Hold.CLEAR
    for hold, reason in ((Hold.ON_HOLD, R7.LOT_ON_QUALITY_HOLD), (Hold.UNKNOWN, R7.QUALITY_HOLD_UNKNOWN)):
        doubles.lot_holds = {uid(): hold}  # REV-1004
        with refuses(reason):
            two.give(3)
    doubles.lot_holds = {}
    with refuses(R7.INVALID):  # nothing leads to this line
        two.give(1, to_line_id=two.p.line.pk)
    with refuses(R7.INVALID):
        two.give(1, to_line_id=uid())
    with pytest.raises(NotFound):
        two.give(1, caller=supervisor(new_line()))
    with pytest.raises(NotFound):  # the receiver does not propose for the sender
        two.give(1, caller=two.taker)


def _move(p: Plant, names: Any, line: Any) -> None:
    batch = p.batch()
    batches.assign_batch_line(
        p.pm,
        batch.pk,
        line_id=line.pk,
        batch_operation_ids=p.op_ids(names),
        expected_version=batch.row_version,
        reason=WHY,
    )


def test_what_was_accepted_stays_with_the_receiver(two: Two) -> None:
    """REV-1003 (a): the sender neither takes it back nor scraps it, used already or not."""
    p = two.p
    count(p, begin(p, "cut"), 5)
    paint = begin(p, "paint")
    painted, more = count(p, paint, 3), count(p, paint, 1)
    two.take(two.give(3), 3)
    before = rows()
    with refuses(R7.UNITS_HANDED_OVER):
        undo(p, painted, caller=p.pm)
    with refuses(R7.UNITS_HANDED_OVER):
        spoil(p, paint, 2, from_good=True, passed_operation_ids=[])
    assert rows() == before
    undo(p, more, caller=p.pm)  # the fourth never left
    count(p, paint, 1)
    spoil(p, paint, 1, from_good=True, passed_operation_ids=[])
    with refuses(R7.UNITS_HANDED_OVER):
        spoil(p, paint, 1, from_good=True, passed_operation_ids=[])
    stamp = begin(p, "stamp", caller=two.worker)
    count(p, stamp, 3, caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        count(p, stamp, 1, caller=two.worker)


def test_steps_between_two_lines_stay_after_a_count(two: Two) -> None:
    """REV-1017: moved to a third line and back, the accepted units lost their protection."""
    p, third = two.p, new_line()
    names = ("stamp", "close", "polish", "gate", "pack")
    _move(p, ["pack"], third)  # nothing was counted between these two yet
    _move(p, ["pack"], two.far)
    count(p, begin(p, "cut"), 3)
    painted = count(p, begin(p, "paint"), 3)
    two.take(two.give(2), 2)
    before = rows()
    with refuses(R7.UNITS_HANDED_OVER):
        _move(p, names, third)
    with refuses(R7.UNITS_HANDED_OVER):
        undo(p, painted, caller=p.pm)
    assert rows() == before
    _move(p, ["pack"], third)  # a step inside the receiving line is free


def test_a_handover_is_checked_again_when_it_is_received(two: Two) -> None:
    """REV-1003 (b)."""
    p = two.p
    count(p, begin(p, "cut"), 3)
    painted = count(p, begin(p, "paint"), 3)
    t = two.give(3)
    undo(p, painted, caller=p.pm)
    before = rows()
    with refuses(R7.COMPLETE_SETS_EXCEEDED):
        two.take(t, 3)
    assert rows() == before
    count(p, m.ProductionActivity.objects.get(batch_operation=p.op("paint")), 3)
    assert two.take(t, 3).status == "ACCEPTED"  # the same number is there again


def test_an_open_handover_keeps_the_line_and_the_batch(two: Two) -> None:
    """REV-1003 (c)."""
    p, third = two.p, new_line()
    for name in ("cut", "paint"):
        a = begin(p, name)
        count(p, a, 4)
        a.refresh_from_db()
        floor.close_activity(p.operator, a.pk, expected_version=a.row_version)
    whole = p.batch()
    part = batches.split_batch(
        p.sup,
        whole.pk,
        qty=2,
        completed_operation_ids=p.op_ids(["cut", "paint"]),
        reason=WHY,
        expected_version=whole.row_version,
        idempotency_key=key(),
    )
    t = two.give(2)
    names = ("stamp", "close", "polish", "gate", "pack")

    def merge() -> Any:
        target = m.WorkBatch.objects.get(pk=part.pk)
        return batches.merge_batches(
            _both(p.line, two.far),
            target.pk,
            other_batch_ids=[whole.pk],
            reason=WHY,
            expected_version=target.row_version,
            idempotency_key=key(),
        )

    before = rows()
    with refuses(R7.STATE_NOT_ALLOWED):
        _move(p, names, third)
    with refuses(R7.STATE_NOT_ALLOWED):
        merge()
    assert rows() == before
    t.refresh_from_db()
    transfers.withdraw_transfer(p.sup, t.pk, reason=WHY, expected_version=t.row_version)
    merge()


def test_units_of_the_receiver_can_be_made_again_and_follow(two: Two, doubles: Doubles) -> None:
    """The receiving line spoils a set in a shared section; the approved replacement comes over as well."""
    p = two.p
    cut = begin(p, "cut")
    count(p, cut, 6)
    paint = begin(p, "paint")
    count(p, paint, 6)
    two.take(two.give(6), 6)
    stamp = begin(p, "stamp", caller=two.worker)
    lost = spoil(p, stamp, 1, caller=two.worker, passed_operation_ids=p.op_ids(["paint"]))
    ask = approvals.request_replacement(
        p.sup,
        p.batch().pk,
        scrap_entry_ids=[lost.pk],
        qty=1,
        needs_material=False,
        reason=WHY,
        idempotency_key=key(),
    )
    approvals.approve_replacement(p.pm, ask.pk, reason=WHY, expected_version=ask.row_version)
    count(p, cut, 1)
    count(p, paint, 1)
    two.take(two.give(1), 1)
    count(p, stamp, 6, caller=two.worker)


def test_quality_does_not_take_back_what_another_line_received(doubles: Doubles) -> None:
    """The gate stands on the sending line: released, handed over and counted there."""
    p, far = Plant(CHAIN).running(4), new_line()
    _move(p, ["pack"], far)
    count(p, begin(p), 4)
    qa, sub, d = with_role("qa_inspector")[1], hand_in(p, 4), uid()
    with transaction.atomic():
        interfaces.apply_quality_disposition(
            qa,
            qc_submission_id=sub.pk,
            disposition_id=d,
            lines=[{"outcome": "RELEASED", "source": "UNDECIDED", "qty": 4}],
            idempotency_key=key(),
        )
    t = transfers.propose_transfer(p.sup, p.batch().pk, to_line_id=far.pk, qty=4, idempotency_key=key())
    transfers.receive_transfer(supervisor(far), t.pk, received_qty=4, expected_version=t.row_version)
    with refuses(R7.UNITS_HANDED_OVER), transaction.atomic():
        interfaces.reverse_quality_disposition(
            qa, disposition_id=d, reversal_id=uid(), reason=WHY, idempotency_key=key()
        )


def test_the_sender_never_receives(two: Two) -> None:
    user, both = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=two.p.line.org_unit)
    give_role(user, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=two.far.org_unit)
    for name in ("cut", "paint"):
        count(two.p, begin(two.p, name), 1)
    t = two.give(1, caller=both)
    with refuses(R7.RECEIVER_IS_SENDER):
        two.take(t, 1, caller=both)


def test_a_split_after_the_handover_needs_no_second_one(two: Two) -> None:
    p = two.p
    for name in ("cut", "paint"):
        count(p, begin(p, name), 4)
    two.take(two.give(3), 3)
    whole = p.batch()
    part = batches.split_batch(
        p.sup,
        whole.pk,
        qty=2,
        completed_operation_ids=p.op_ids(["cut", "paint"]),
        reason=WHY,
        expected_version=whole.row_version,
        idempotency_key=key(),
    )
    count(p, begin(p, "stamp", caller=two.worker, batch=part), 2, caller=two.worker)
    rest = begin(p, "stamp", caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):  # 3 came over, 2 of them went on in the other batch
        count(p, rest, 2, caller=two.worker)
    count(p, rest, 1, caller=two.worker)
    with refuses(R7.COMPLETE_SETS_EXCEEDED):  # 4 made, 3 handed over
        two.give(2)
    two.take(two.give(1), 1)
    count(p, rest, 1, caller=two.worker)


def test_parts_from_two_lines(two: Two) -> None:
    """Paint stands on a third line: a set is here when both lines handed their part over."""
    p, third = two.p, new_line()
    painter = supervisor(third)
    batch = p.batch()
    batches.assign_batch_line(
        p.pm,
        batch.pk,
        line_id=third.pk,
        batch_operation_ids=p.op_ids(["paint"]),
        expected_version=batch.row_version,
        reason=WHY,
    )
    count(p, begin(p, "cut"), 4)
    paint_hand, _ = p.person(third)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        begin(p, "paint", caller=paint_hand)
    two.take(two.give(3, to_line_id=third.pk), 3, caller=painter)
    count(p, begin(p, "paint", caller=paint_hand), 3, caller=paint_hand)
    two.take(two.give(3), 3)  # what was cut goes on to the stamp
    count(p, begin(p, "stamp", caller=two.worker), 3, caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):  # the painted parts did not come over
        begin(p, "close", caller=two.worker)
    with refuses(R7.INVALID):  # two lines send, and this person answers for both
        two.give(2, caller=_both(p.line, third))
    two.take(two.give(2, caller=painter), 2)
    close = begin(p, "close", caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        count(p, close, 3, caller=two.worker)
    count(p, close, 2, caller=two.worker)


def _both(*lines: Any) -> Any:
    user, caller = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=lines[0].org_unit)
    for line in lines[1:]:
        give_role(user, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=line.org_unit)
    return caller
