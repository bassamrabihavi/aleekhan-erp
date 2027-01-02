"""A count that two lines confirmed and that was wrong (DEC-158 (a), PROVISIONAL): the
receiver sends back what he did not use, the sender counts again, the receiver counts anew. Synthetic data."""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

import pytest
from django.db import DatabaseError, transaction
from django.db.models.functions import Now

from platform_core.devtools.engine_fixtures import give_role, with_role
from platform_core.engine.errors import AccessDenied, NotFound, VersionConflict
from platform_core.models import AuditEvent
from platform_core.production import batches, p7common, policy, transfers
from platform_core.production import models as m
from platform_core.production.refusals import R7, SEND_BACK
from platform_core.production.start import Hold

from .phase07_floor import Doubles, as_owner, days_ago, doubles, key, new_line, refuses
from .test_phase07_approvals import Two, two
from .test_phase07_floor_services import begin, count, open_shift, undo
from .test_phase07_orders import WHY, rows, sent

__all__ = ["doubles", "two"]
pytestmark = pytest.mark.django_db


def made(two: Two, n: int) -> None:
    for name in ("cut", "paint"):
        count(two.p, begin(two.p, name), n)


def back(two: Two, t: m.BatchTransfer, **over: Any) -> m.BatchTransfer:
    t.refresh_from_db()
    given: dict[str, Any] = {"reason": WHY, "expected_version": t.row_version}
    return transfers.send_back_transfer(over.pop("caller", two.taker), t.pk, **{**given, **over})


def accepted(two: Two, n: int) -> m.BatchTransfer:
    """``n`` sets made, handed over and accepted, in an opened shift of the receiving line."""
    made(two, n)
    open_shift(two.p, two.far)
    return two.take(two.give(n), n)


def test_sent_back_counted_again_and_received_anew(two: Two) -> None:
    p = two.p
    t = accepted(two, 5)
    first = (t.proposed_qty, t.received_qty, t.received_by_id, t.decided_at)
    done = back(two, t)
    assert (done.status, done.sent_back_qty, done.send_back_reason) == ("SENT_BACK", 5, WHY)
    assert (done.sent_back_by_id, done.sent_back_at is not None) == (two.taker.user_id, True)
    assert (done.proposed_qty, done.received_qty, done.received_by_id, done.decided_at) == first
    assert sent("production.transfer.sent_back", batch_transfer_id=t.pk, status="SENT_BACK") == 1
    told = AuditEvent.objects.get(action="production.transfer.send_back")
    assert told.after is not None and told.before == {"status": "ACCEPTED"} and told.reason == WHY
    assert (told.after["proposed_qty"], told.after["received_qty"], told.after["sent_back_qty"]) == (5, 5, 5)

    with refuses(R7.TRANSFER_NOT_RECEIVED):  # nothing is here until it is counted anew
        begin(p, "stamp", caller=two.worker)
    with refuses(R7.STATE_NOT_ALLOWED):
        back(two, t)
    wrong = m.QuantityLedgerEntry.objects.get(batch_operation=p.op("paint"))
    undo(p, wrong, caller=p.pm)  # the sender's line may correct its entry again
    count(p, m.ProductionActivity.objects.get(batch_operation=p.op("paint")), 3)
    with refuses(R7.COMPLETE_SETS_EXCEEDED):
        two.give(4)
    n = two.give(3)
    assert n.recount_of_id == t.pk
    assert two.take(n, 3).status == "ACCEPTED"
    stamp = begin(p, "stamp", caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):  # 3 in all, not 5 + 3
        count(p, stamp, 4, caller=two.worker)
    count(p, stamp, 3, caller=two.worker)
    count(p, m.ProductionActivity.objects.get(batch_operation=p.op("paint")), 2)
    assert two.give(2).recount_of_id is None  # counted again once; this one is new


def test_only_what_was_not_used_goes_back(two: Two) -> None:
    p, t = two.p, accepted(two, 5)
    stamp = begin(p, "stamp", caller=two.worker)
    used = count(p, stamp, 2, caller=two.worker)
    assert back(two, t).sent_back_qty == 3
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        count(p, stamp, 1, caller=two.worker)
    with refuses(R7.COMPLETE_SETS_EXCEEDED):  # 5 made, 2 of them stay with the other line
        two.give(4)
    n = two.take(two.give(2), 2)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        count(p, stamp, 3, caller=two.worker)
    count(p, stamp, 2, caller=two.worker)
    before = rows()
    with refuses(R7.TRANSFER_UNITS_USED):
        back(two, n)
    assert rows() == before
    undo(p, used, caller=two.taker)  # taken back by the receiving line: unused again, of the new count
    assert back(two, n).sent_back_qty == 2


def left_behind(two: Two) -> tuple[m.BatchTransfer, Any]:
    """5 accepted, 2 used, 3 sent back; then the receiving line takes its entry of 2 back."""
    p, t = two.p, accepted(two, 5)
    stamp = begin(p, "stamp", caller=two.worker)
    used = count(p, stamp, 2, caller=two.worker)
    assert back(two, t).sent_back_qty == 3
    undo(p, used, caller=two.taker)
    return t, stamp


def test_sent_back_first_and_undone_later_goes_with_the_next_count(two: Two) -> None:
    """REV-1216: nothing stays on the receiving line for good, and every quantity stays right."""
    p, (t, stamp) = two.p, left_behind(two)
    n = two.take(two.give(3), 3)
    assert n.recount_of_id == t.pk
    count(p, stamp, 1, caller=two.worker)  # one of the five is used after all
    done = back(two, n)
    assert (done.received_qty, done.sent_back_qty) == (3, 4)  # its own three, less the used one, and the two
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        count(p, stamp, 1, caller=two.worker)
    with refuses(R7.COMPLETE_SETS_EXCEEDED):  # 5 made, 1 of them stays
        two.give(5)
    again = two.take(two.give(4), 4)
    assert again.recount_of_id == n.pk
    count(p, stamp, 4, caller=two.worker)
    with refuses(R7.TRANSFER_UNITS_USED):
        back(two, again)


def test_what_was_left_behind_may_also_be_used(two: Two) -> None:
    p, (_t, stamp) = two.p, left_behind(two)
    count(p, stamp, 2, caller=two.worker)
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        count(p, stamp, 1, caller=two.worker)
    n = two.take(two.give(3), 3)
    assert back(two, n).sent_back_qty == 3  # the rest is used: only the new count goes back


def test_undone_first_everything_goes_back_at_once(two: Two) -> None:
    p, t = two.p, accepted(two, 5)
    used = count(p, begin(p, "stamp", caller=two.worker), 2, caller=two.worker)
    undo(p, used, caller=two.taker)
    assert back(two, t).sent_back_qty == 5
    assert two.give(5).recount_of_id == t.pk


def test_a_dispute_or_a_withdrawal_leaves_the_new_count_open(two: Two) -> None:
    t = back(two, accepted(two, 4))
    assert two.take(two.give(4), 3).status == "DISPUTED"
    n = two.give(4)
    assert n.recount_of_id == t.pk
    transfers.withdraw_transfer(two.p.sup, n.pk, reason=WHY, expected_version=n.row_version)
    n = two.take(two.give(3), 3)
    assert n.recount_of_id == t.pk
    assert back(two, n).sent_back_qty == 3  # wrong once more
    assert two.give(4).recount_of_id == n.pk


def test_two_counts_sent_back_are_counted_again_one_by_one(two: Two) -> None:
    made(two, 5)
    open_shift(two.p, two.far)
    one, other = two.take(two.give(2), 2), two.take(two.give(3), 3)
    count(two.p, begin(two.p, "stamp", caller=two.worker), 1, caller=two.worker)
    assert back(two, other).sent_back_qty == 3
    assert back(two, one).sent_back_qty == 1  # one of the five was used
    assert two.take(two.give(2), 2).recount_of_id == other.pk
    assert two.take(two.give(2), 2).recount_of_id == one.pk


def test_who_may_not_and_what_is_refused(two: Two, doubles: Doubles) -> None:
    t = accepted(two, 3)
    before = rows()
    with pytest.raises(NotFound):  # neither the sender nor a third line
        back(two, t, caller=two.p.sup)
    with pytest.raises(NotFound):
        back(
            two,
            t,
            caller=with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=new_line().org_unit)[1],
        )
    with pytest.raises(NotFound):  # an operator corrects his own entries only
        back(two, t, caller=two.worker)
    with pytest.raises(AccessDenied):
        back(two, t, caller=with_role("maintenance_officer")[1])
    with pytest.raises(VersionConflict):
        back(two, t, expected_version=99)
    for reason in (None, "", "  a "):
        with refuses(R7.REQUIRED):
            back(two, t, reason=reason)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):  # the turn of the line
        back(two, t, caller=two.p.pm)
    assert rows() == before
    doubles.hold = Hold.ON_HOLD  # a hold keeps goods where they are; a wrong count is corrected
    assert back(two, t).status == "SENT_BACK"
    with refuses(R7.BATCH_ON_QUALITY_HOLD):
        two.give(3)


def test_who_handed_over_does_not_send_back(two: Two) -> None:
    user, both = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=two.p.line.org_unit)
    give_role(user, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=two.far.org_unit)
    made(two, 1)
    open_shift(two.p, two.far)
    t = two.take(two.give(1, caller=both), 1)
    with refuses(R7.RECEIVER_IS_SENDER):
        back(two, t, caller=both)


def test_an_open_handover_and_a_disputed_one_are_not_sent_back(two: Two) -> None:
    made(two, 2)
    t = two.give(2)
    with refuses(R7.STATE_NOT_ALLOWED):
        back(two, t)
    with refuses(R7.STATE_NOT_ALLOWED):
        back(two, two.take(t, 1))


def test_after_the_day_only_the_production_manager(two: Two) -> None:
    """DEC-154, with the shift of the receiving line that holds the count."""
    made(two, 3)
    s = open_shift(two.p, two.far)
    t = two.take(two.give(3), 3)
    days_ago(s)
    with as_owner():
        m.BatchTransfer.objects.filter(pk=t.pk).update(decided_at=s.planned_start_at)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        back(two, t)
    assert back(two, t, caller=two.p.pm).status == "SENT_BACK"


def test_a_count_outside_every_shift_is_the_production_managers(two: Two) -> None:
    made(two, 1)
    t = two.take(two.give(1), 1)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        back(two, t)
    assert back(two, t, caller=two.p.pm).status == "SENT_BACK"


def test_a_part_split_off_shares_the_count(two: Two) -> None:
    p, t = two.p, accepted(two, 4)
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
    count(p, begin(p, "stamp", caller=two.worker, batch=part), 1, caller=two.worker)
    assert back(two, t).sent_back_qty == 3
    with refuses(R7.TRANSFER_NOT_RECEIVED):
        begin(p, "stamp", caller=two.worker)
    n = two.give(2)
    assert n.recount_of_id == t.pk
    two.take(n, 2)
    count(p, begin(p, "stamp", caller=two.worker), 2, caller=two.worker)


def test_one_line_of_the_policy_switches_it_off(two: Two, monkeypatch: pytest.MonkeyPatch) -> None:
    sent_back = back(two, accepted(two, 4))
    n = two.take(two.give(2), 2)
    assert policy.PROVISIONAL[SEND_BACK] == "a"
    monkeypatch.setattr(p7common, "IN_FORCE", policy.Policy(MappingProxyType(dict(policy.APPROVED.options))))
    with refuses(R7.SEND_BACK_RULE_NOT_APPROVED):
        back(two, n)
    assert (sent_back.status, two.give(2).status) == ("SENT_BACK", "PROPOSED")  # what was done stays


def test_the_database_keeps_the_first_figures_and_one_new_count(two: Two) -> None:
    t = accepted(two, 3)
    by = {"sent_back_by_id": two.taker.user_id, "sent_back_at": Now(), "send_back_reason": WHY}

    def refused(name: str, **values: Any) -> None:
        with pytest.raises(DatabaseError, match=name), transaction.atomic():
            m.BatchTransfer.objects.filter(pk=t.pk).update(**values)

    refused("first_count", received_qty=2)
    refused("first_count", status="SENT_BACK", sent_back_qty=1, note="other", **by)
    refused("ck_production_batch_transfer_sent_back", status="SENT_BACK")
    refused("ck_production_batch_transfer_sent_back", status="SENT_BACK", sent_back_qty=4, **by)
    refused("ck_production_batch_transfer_sent_back", status="SENT_BACK", sent_back_qty=0, **by)
    by["send_back_reason"] = ""
    refused("ck_production_batch_transfer_sent_back", status="SENT_BACK", sent_back_qty=1, **by)
    by |= {"send_back_reason": WHY, "sent_back_by_id": t.proposed_by_id}
    refused("sent_back_by_other", status="SENT_BACK", sent_back_qty=1, **by)

    def again(**over: Any) -> m.BatchTransfer:
        given: dict[str, Any] = {
            "work_batch": two.p.batch(),
            "from_line_id": t.from_line_id,
            "to_line_id": t.to_line_id,
            "proposed_qty": 3,
            "proposed_by_id": two.p.sup.user_id,
            "recount_of": t,
        }
        with transaction.atomic():
            return m.BatchTransfer.objects.create(**given | over)

    with pytest.raises(DatabaseError, match="transfer_recount"):  # not sent back
        again()
    back(two, t)
    with pytest.raises(DatabaseError, match=r"terminal|not allowed"), transaction.atomic():
        m.BatchTransfer.objects.filter(pk=t.pk).update(send_back_reason="another")
    with pytest.raises(DatabaseError, match="transfer_recount"):  # other lines
        again(to_line_id=new_line().pk)
    n = two.take(again(), 3)
    assert n.status == "ACCEPTED"
    with pytest.raises(DatabaseError, match="uq_production_batch_transfer_recount"):
        again()


def test_the_database_knows_how_much_was_left_behind(two: Two) -> None:
    """REV-1216: at most the count itself and what the counts sent back before left there."""
    left_behind(two)
    n = two.take(two.give(3), 3)
    by = {"sent_back_by_id": two.taker.user_id, "sent_back_at": Now(), "send_back_reason": WHY}
    rows_ = m.BatchTransfer.objects.filter(pk=n.pk)
    name = "ck_production_batch_transfer_sent_back"
    with pytest.raises(DatabaseError, match=name), transaction.atomic():
        rows_.update(status="SENT_BACK", sent_back_qty=6, **by)
    rows_.update(status="SENT_BACK", sent_back_qty=5, **by)
