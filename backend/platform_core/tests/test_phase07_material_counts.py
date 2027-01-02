"""07.2 part B, review round 7: a shortage is counted once (REV-2141), a wrong count is corrected (REV-2142),
material that went back is no material (REV-2143), work beside an uncounted delivery (REV-2144), deliveries
from before the consumer (REV-2145), a late issue (REV-2147), a request after the return (REV-2148)."""

from __future__ import annotations

import io
import json
import random
import uuid
from collections import defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import DatabaseError, connection, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.devtools.engine_fixtures import with_role
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import NotFound, VersionConflict
from platform_core.identity.models import User
from platform_core.integration import dispatcher
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.production import batches, integration, material_counts, material_facts, materials, ports
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.warehouse import postings
from platform_core.warehouse.models import LotBalance, StockLedgerEntry
from platform_core.workflow.models import WorkTask

from .phase07_floor import Doubles, as_owner, days_ago, doubles, key, new_line, refuses, settle, supervisor
from .phase07_material import WHY, MaterialPlant, deliver_events, floor, more_batches, real_material
from .test_phase07_floor_services import begin, count, open_shift

__all__ = ["doubles", "floor"]
pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def corrections(monkeypatch: pytest.MonkeyPatch) -> None:
    """Option (a) of the card of 2027-01-02, not approved."""
    monkeypatch.setattr(materials, "RULES", replace(materials.RULES, wrong_count_corrected=True))


def correct(p: MaterialPlant, r: Any, qty: str, caller: Any = None, **over: Any) -> Any:
    r.refresh_from_db()
    given = {"accepted_qty": qty, "reason": WHY, "expected_version": r.row_version}
    return material_counts.correct_material_count(caller or p.pm, r.pk, **{**given, **over})


def pool(r: Any) -> material_facts.Delivery:
    rows = material_facts.deliveries([r.serial_id])[r.serial_id]
    return next(d for d in rows if d.receipt_id == r.pk)


# ------------------------------------------------------------------------- a shortage and its RETURN
# (REV-2141)
def test_the_warehouse_books_a_shortage_back_and_it_is_taken_off_once(floor: MaterialPlant) -> None:
    """Case 1 of the review: 10 issued, 8 arrived, the warehouse corrects its stock with a RETURN of 2."""
    r = floor.issue(0, "10")
    floor.accept(r, "8")
    assert floor.left(r) == 8
    floor.give_back("2")
    assert floor.left(r) == 8 and (pool(r).gone, pool(r).lot_back) == (D(2), D(0))
    floor.give_back("1")  # more than the shortage is material of the floor
    assert floor.left(r) == 7 and (pool(r).gone, pool(r).lot_back) == (D(2), D(1))


def test_the_shortage_is_issued_again_and_the_order_can_start(floor: MaterialPlant) -> None:
    """Case 2 of the review: the shortage is booked back and then issued again, this time really."""
    a, b = floor.issue(0, "12"), floor.issue(1, "3")
    floor.accept(a, "10")
    floor.accept(b, "3")
    floor.give_back("2")
    with refuses(R7.MATERIAL_NOT_ACCEPTED):
        begin(floor)
    c = floor.more(0, "2")
    floor.accept(c, "2")
    assert (floor.left(a), floor.left(c)) == (D(10), D(2))
    assert begin(floor).state == "RUNNING"
    floor.use(a, "10")
    floor.use(c, "2")
    assert floor.left(a) == floor.left(c) == 0


def test_a_return_before_the_issue_of_a_shortage_is_not_taken_for_it(floor: MaterialPlant) -> None:
    a = floor.issue(0, "5")
    floor.accept(a, "5")
    floor.give_back("2")
    b = floor.issue(0, "5")
    floor.accept(b, "3")  # short by 2, but the RETURN was there before this delivery
    assert (floor.left(a), floor.left(b), pool(a).lot_back) == (D(5), D(3), D(2))  # 6 of both together
    floor.use(a, "5")
    assert floor.left(b) == 1


def test_the_return_of_a_shortage_is_reversed(floor: MaterialPlant) -> None:
    r = floor.issue(0, "10")
    floor.accept(r, "8")
    e = floor.give_back("2")
    postings.reverse_entry(floor.who.caller, e.pk, reason=WHY)
    assert floor.left(r) == 8 and (pool(r).gone, pool(r).lot_back) == (D(0), D(0))


@dataclass
class Sums:
    """Plain sums beside the database. ``own``: usable less used, asked and answered, per delivery."""

    lot: dict[Any, int] = field(default_factory=dict)
    issued: dict[Any, Decimal] = field(default_factory=dict)
    counted: dict[Any, Decimal | None] = field(default_factory=dict)
    out: dict[Any, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    at: dict[Any, int] = field(default_factory=dict)
    loose: dict[Any, tuple[int, int, Decimal]] = field(default_factory=dict)  # entry -> (when, item, qty)

    def usable(self, r: Any) -> Decimal:
        n = self.counted[r]
        return D(0) if n is None else min(n, self.issued[r])

    def from_floor(self, i: int) -> Decimal:
        """A RETURN takes what never came before what lies here, and only of deliveries before it: the most
        that the returns up to any moment exceed what was missing until then."""
        worst = D(0)
        for when, item, _ in self.loose.values():
            if item == i:
                gone = sum((n for t, x, n in self.loose.values() if x == i and t <= when), D(0))
                rows = [r for r in self.lot if self.lot[r] == i and self.at[r] <= when]
                worst = max(worst, gone - sum((self.issued[r] - self.usable(r) for r in rows), D(0)))
        return worst

    def free(self, r: Any) -> Decimal:
        i = self.lot[r]
        pool = sum((self.usable(x) - self.out[x] for x in self.lot if self.lot[x] == i), D(0))
        return min(self.usable(r) - self.out[r], pool - self.from_floor(i))

    def taken_from_floor(self, i: int, counted: dict[Any, Decimal | None], back: Any = None) -> bool:
        """Would a RETURN be more than a shortage, with these counts or with this RETURN as well?"""
        also = {} if back is None else {None: back}
        return replace(self, counted=self.counted | counted, loose=self.loose | also).from_floor(i) > 0


@pytest.mark.parametrize("seed", range(10))
def test_random_mixes_equal_plain_sums(doubles: Doubles, corrections: None, seed: int) -> None:
    """Issue, late count, use, correction of a use, correction of a count, request, cancelling, answered and
    unasked returns and their reversal, over two items. Even seeds: the warehouse books back only shortages,
    so what is free is exactly what really lies on the floor; odd seeds: any return at any time."""
    rnd = random.Random(seed)  # noqa: S311
    honest = seed % 2 == 0
    with ports.connected(real_material(doubles)):
        p = MaterialPlant("6", "6", quantity=5)
        p.running(5)
        for i in (0, 1):
            p.stock(i)
        p.separate()
        p.measure(0, 1)
        s = Sums()
        rows: dict[Any, Any] = {}
        uses: list[tuple[Any, Any, Decimal]] = []
        asked: list[tuple[Any, Any, Decimal]] = []
        answered: list[tuple[Any, Any, Decimal]] = []
        gross: dict[int, Decimal] = defaultdict(Decimal)
        really = {0: D(0), 1: D(0)}  # on the floor
        seen: set[str] = set()
        clock = 0
        verbs = "issue issue count count use use undo recount ask cancel post loose loose reverse".split()
        for _ in range(80):
            clock += 1
            what, n, i = rnd.choice(verbs), D(rnd.randint(1, 5)) / 2, rnd.randint(0, 1)
            booked = sum((s.issued[x] for x in s.lot if s.lot[x] == i), D(0))
            counted = [x for x in rows if s.counted[x] is not None]
            if what == "issue" and booked + n <= 30:
                r = p.issue(i, str(n))
                rows[r.pk], s.lot[r.pk], s.issued[r.pk], s.counted[r.pk], s.at[r.pk] = r, i, n, None, clock
            elif what == "count" and (wait := [x for x in rows if s.counted[x] is None]):
                r = rnd.choice(wait)
                n = max(s.issued[r] + D(rnd.choice([0, 0, -1, -2, 1])) / 2, D(0))
                while honest and s.taken_from_floor(s.lot[r], {r: n}):
                    n = max(n - D("0.5"), D(0))  # what the warehouse booked back did not arrive
                p.accept(rows[r], str(n))
                s.counted[r] = n
                really[s.lot[r]] += s.usable(r)
            elif what in ("use", "ask") and counted:
                r = rnd.choice(counted)
                may = n <= s.free(r)
                try:
                    if what == "ask":
                        asked.append((p.ask_back(rows[r], str(n)), r, n))
                    else:
                        uses.append((p.use(rows[r], str(n)), r, n))
                    done = True
                except Exception as exc:
                    assert "left of this delivery" in str(exc), exc
                    done = False
                assert done == may, (what, n, s.free(r))
                if done:
                    s.out[r] += n
                    really[s.lot[r]] -= n
            elif what == "undo" and uses:
                c, r, n = uses.pop(rnd.randrange(len(uses)))
                materials.reverse_material_consumption(p.pm, c.pk, reason=WHY, idempotency_key=key())
                s.out[r] -= n
                really[s.lot[r]] += n
            elif what == "recount" and counted:
                r = rnd.choice(counted)
                before, n = s.counted[r], max(s.issued[r] + D(rnd.choice([0, -1, -2, -3, 1])) / 2, D(0))
                was = s.usable(r)
                if n == before or (honest and s.taken_from_floor(s.lot[r], {r: n})):
                    continue
                s.counted[r] = n
                # only a lower count is judged
                may = n >= (before or 0) or s.free(r) >= 0
                try:
                    correct(p, rows[r], str(n))
                    done = True
                except Exception as exc:
                    assert "CONSUMPTION_EXCEEDS_ACCEPTED" in repr(getattr(exc, "errors", exc)), exc
                    done = False
                assert done == may, (before, n)
                if done:
                    really[s.lot[r]] += s.usable(r) - was
                else:
                    s.counted[r] = before
            elif what == "cancel" and asked:
                q, r, n = asked.pop(rnd.randrange(len(asked)))
                materials.cancel_material_return(p.sup, q.pk, reason=WHY, expected_version=q.row_version)
                s.out[r] -= n
                really[s.lot[r]] += n
            elif what in ("post", "loose"):
                mine = [x for x in asked if s.lot[x[1]] == i]
                n = mine[0][2] if what == "post" and mine else D(rnd.choice(["0.3", "0.5", "1", "1.7"]))
                hit = next((x for x in mine if x[2] == n), None)
                if gross[i] + n > booked or (
                    honest and hit is None and s.taken_from_floor(i, {}, (clock, i, n))
                ):
                    continue
                e = p.give_back(str(n), i)
                gross[i] += n
                if hit is None:
                    s.loose[e.pk] = (clock, i, n)
                else:
                    asked.remove(hit)
                    answered.append((e.pk, hit[1], n))
            elif what == "reverse" and (answered or s.loose):
                if answered and rnd.random() < 0.5:
                    e, r, n = answered.pop(rnd.randrange(len(answered)))
                    s.out[r] -= n
                    really[s.lot[r]] += n
                else:
                    if not s.loose:
                        continue
                    e = rnd.choice(list(s.loose))
                    del s.loose[e]
                postings.reverse_entry(p.who.caller, e, reason=WHY)
            else:
                continue
            seen.add(what)
            want = {r: s.free(r) for r in rows if s.counted[r] is not None}
            assert materials.left(rows) == want, what
            if honest:
                for x in (0, 1):
                    mine = [r for r in want if s.lot[r] == x]
                    assert sum((s.usable(r) - s.out[r] for r in mine), D(0)) == really[x]
                    assert s.from_floor(x) == 0 and all(want[r] >= 0 for r in mine)
        assert {"issue", "count", "loose", "recount"} < seen and len(seen) > 6, seen
        for i in (0, 1):
            facts = [
                d for d in material_facts.deliveries([p.serial.pk])[p.serial.pk] if s.lot[d.receipt_id] == i
            ]
            assert {d.lot_back for d in facts} <= {s.from_floor(i)}
            loose = sum((n for _, x, n in s.loose.values() if x == i), D(0))
            assert sum((d.gone for d in facts), D(0)) + s.from_floor(i) == loose


# ----------------------------------------------------------------------------- a wrong count (REV-2142)
def test_correcting_a_count_waits_for_the_answer(floor: MaterialPlant) -> None:
    """Asked on 2027-01-02 and not approved: nothing changes, and a stranger still learns nothing."""
    r = floor.issue(0, "12")
    floor.accept(r, "2")
    assert materials.RULES.wrong_count_corrected is False
    for who in (floor.sup, floor.pm):
        with refuses(R7.MATERIAL_RULE_NOT_APPROVED):
            correct(floor, r, "12", who)
    with pytest.raises(NotFound):
        correct(floor, r, "12", supervisor(new_line()))
    assert material_counts.corrected_by([r]) == {r.pk: None}
    assert not m.MaterialCountCorrection.objects.exists()


def test_a_wrong_count_is_corrected_and_the_first_one_stays(floor: MaterialPlant, corrections: None) -> None:
    r = floor.issue(0, "12")
    with refuses(R7.MATERIAL_NOT_ACCEPTED):
        correct(floor, r, "12")
    b = floor.issue(1, "3")
    floor.accept(b, "3")
    floor.accept(r, "2", difference_note="ساختگی")  # typed wrongly: the order would be stuck
    with refuses(R7.MATERIAL_NOT_ACCEPTED):
        begin(floor)
    for wrong, reason in (({"reason": ""}, R7.REQUIRED), ({"accepted_qty": "-1"}, R7.INVALID)):
        with refuses(reason):
            correct(floor, r, "12", **wrong)
    with refuses(R7.INVALID, field="accepted_qty"):
        correct(floor, r, "2")
    with pytest.raises(VersionConflict):
        correct(floor, r, "12", expected_version=99)
    tasks = WorkTask.objects.filter(related_id=str(r.pk))
    assert tasks.count() == 1
    done = correct(floor, r, "12")
    assert (done.state, done.accepted_qty, done.difference_note) == ("ACCEPTED", 12, "")
    assert done.accepted_by_id == floor.sup.user_id  # who counted stays
    assert tasks.count() == 2
    correct(floor, r, "11.5")
    first, second = m.MaterialCountCorrection.objects.order_by("correction_no")
    assert (first.qty_before, first.note_before, first.qty_after, first.reason) == (2, "ساختگی", 12, WHY)
    assert (second.correction_no, second.qty_before, second.qty_after) == (2, 12, D("11.5"))
    audit = AuditEvent.objects.filter(action="production.material.correct_count").order_by("chain_seq").last()
    assert audit is not None and audit.reason == WHY and audit.actor_id == floor.pm.user_id
    assert OutboxEvent.objects.filter(event_type="production.material.count_corrected").count() == 2
    correct(floor, r, "12")
    assert begin(floor).state == "RUNNING"


def test_whose_turn_a_correction_is(floor: MaterialPlant, corrections: None) -> None:
    shift = open_shift(floor)
    r = floor.issue(0, "12")
    floor.accept(r, "11")

    def turn() -> Any:
        return material_counts.corrected_by([m.ProductionMaterialReceipt.objects.get(pk=r.pk)])[r.pk]

    assert turn() == "LINE"
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        correct(floor, r, "12", floor.pm)
    for nobody in (floor.operator, supervisor(new_line())):
        with pytest.raises(NotFound):
            correct(floor, r, "12", nobody)
    assert correct(floor, r, "12", floor.sup).state == "ACCEPTED"
    days_ago(shift)
    assert turn() == "PRODUCTION_MANAGER"
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        correct(floor, r, "11", floor.sup)
    assert correct(floor, r, "11", floor.pm).state == "DISPUTED"


def test_a_correction_never_goes_below_what_was_used_or_sent_back(
    floor: MaterialPlant, corrections: None
) -> None:
    r = floor.issue(0, "12")
    floor.accept(r, "12")
    floor.use(r, "4")
    q = floor.ask_back(r, "3")
    for n in ("6.999999", "0"):
        with refuses(R7.CONSUMPTION_EXCEEDS_ACCEPTED):
            correct(floor, r, n)
    assert correct(floor, r, "7").accepted_qty == 7 and floor.left(r) == 0
    floor.give_back("3")
    q.refresh_from_db()
    assert q.status == "POSTED"
    with refuses(R7.CONSUMPTION_EXCEEDS_ACCEPTED):
        correct(floor, r, "6")
    correct(floor, r, "12")
    assert floor.left(r) == 5


def test_who_issued_the_material_does_not_correct_its_count(floor: MaterialPlant, corrections: None) -> None:
    r = floor.issue(0, "12")
    floor.accept(r, "11")
    with as_owner():
        StockLedgerEntry.objects.filter(pk=r.stock_ledger_entry_id).update(recorded_by_id=floor.pm.user_id)
    with refuses(R7.RECEIVER_IS_SENDER):
        correct(floor, r, "12")


def test_a_count_of_a_closed_order_stays(floor: MaterialPlant, corrections: None) -> None:
    r = floor.issue(0, "12")
    floor.accept(r, "11")
    close(floor)
    with refuses(R7.WORK_ORDER_CLOSED):
        correct(floor, r, "12")


def test_the_database_lets_a_count_change_only_with_its_correction(floor: MaterialPlant) -> None:
    r = floor.issue(0, "12")
    floor.accept(r, "12")
    floor.use(r, "5")
    rows = m.ProductionMaterialReceipt.objects.filter(pk=r.pk)

    def row(**over: Any) -> None:
        given = {"correction_no": 1, "qty_before": D(12), "qty_after": D(8), "reason": WHY}
        m.MaterialCountCorrection.objects.create(
            material_receipt=r, corrected_by_id=floor.pm.user_id, **{**given, **over}
        )

    def refused(match: str) -> Any:
        return pytest.raises(DatabaseError, match=match)

    with refused("_corrected"), transaction.atomic():
        rows.update(accepted_qty=8, state="DISPUTED")
    for over in ({"correction_no": 2}, {"qty_before": D(11)}):
        with refused("_before"), transaction.atomic():
            row(**over)
    with refused("_applied"), transaction.atomic():
        row()
        settle()
    with refused("_corrected"), transaction.atomic():
        row()
        rows.update(accepted_qty=9, state="DISPUTED")
    with refused("_lowered"), transaction.atomic():
        row(qty_after=D(4))
        rows.update(accepted_qty=4, state="DISPUTED")
    row()
    rows.update(accepted_qty=8, state="DISPUTED")
    settle()
    for act in ("UPDATE", "DELETE"):
        with pytest.raises(DatabaseError), transaction.atomic():
            found = m.MaterialCountCorrection.objects.all()
            found.update(reason="other") if act == "UPDATE" else found.delete()


def close(p: MaterialPlant) -> None:
    """Without the long way through Quality and the store."""
    with as_owner():
        m.WorkOrder.objects.filter(pk=p.order.pk).update(
            status="CLOSED", closed_by=p.pm.user_id, closed_at="2030-01-01T00:00Z"
        )


# ------------------------------------------------------------- material that went back (REV-2143, REV-2149)
def both(p: MaterialPlant) -> tuple[Any, Any]:
    a, b = p.issue(0, "12"), p.issue(1, "3")
    p.accept(a, "12")
    p.accept(b, "3")
    return a, b


def facts(p: MaterialPlant) -> material_facts.OrderMaterial:
    return material_facts.read([p.order.pk])[p.order.pk]


@pytest.mark.parametrize("asked", [True, False])
def test_when_everything_went_back_before_the_work_nothing_starts(floor: MaterialPlant, asked: bool) -> None:
    both(floor)
    assert facts(floor).traced
    a = m.ProductionMaterialReceipt.objects.get(stock_ledger_entry__material=floor.items[0])
    if asked:
        q = floor.ask_back(a, "12")
        with refuses(R7.MATERIAL_NOT_ACCEPTED):  # it is packed for the way back
            begin(floor)
        assert q.status == "OPEN"
    floor.give_back("12")
    with refuses(R7.MATERIAL_NOT_ACCEPTED):
        begin(floor)
    assert not facts(floor).traced


def test_another_lot_instead_of_the_one_that_went_back_is_the_trace() -> None:
    """Facts only: the lot that went back is no lot of the batch, neither for a hold nor for the trace."""
    batch, item, old, new = (uuid.uuid4() for _ in range(4))

    def delivery(lot: uuid.UUID, answered: int) -> material_facts.Delivery:
        return material_facts.Delivery(
            entry_id=uuid.uuid4(), lot_id=lot, receipt_id=uuid.uuid4(), waits=False, issued=D(12),
            usable=D(12), used=D(0), asked=D(0), answered=D(answered), gone=D(0), lot_back=D(0),
            material_id=item, lot_kind="RECEIVED",
        )  # fmt: skip

    a, b = delivery(old, 12), delivery(new, 0)
    assert a.receipt_id and b.receipt_id
    named = {a.receipt_id: {batch}, b.receipt_id: {batch}}
    live = {batch: material_facts.Batch(batch, 6, False)}
    x = material_facts.OrderMaterial(6, {item: (D(12), "M")}, [a, b], live, named)
    assert x.went_back(a) and x.at_hand(batch) == [b]
    assert x.enough(batch) and x.has_all(batch) and x.traced
    x = replace(x, deliveries=[a])
    assert not x.enough(batch) and not x.has_all(batch) and not x.traced
    begun = replace(x, batches={batch: material_facts.Batch(batch, 6, True)})
    assert begun.enough(batch) and begun.has_all(batch) and not begun.traced


def test_a_part_that_went_back_stops_the_start_and_the_rest_of_it_does_not(floor: MaterialPlant) -> None:
    a, _ = both(floor)
    floor.give_back("0.5")
    with refuses(R7.MATERIAL_NOT_ACCEPTED):  # less than the order needs
        begin(floor)
    del a


def test_left_over_material_goes_back_and_the_work_goes_on(floor: MaterialPlant) -> None:
    a, _ = both(floor)
    act = begin(floor)
    count(floor, act, 2)
    floor.use(a, "11")
    floor.ask_back(a, "1")
    floor.give_back("1")
    state = ports.material_states([floor.batch().pk])[floor.batch().pk]
    assert state.accepted is True and facts(floor).traced


# ------------------------------------------------------------------ beside an uncounted delivery (REV-2144)
def test_work_goes_on_beside_a_later_delivery_and_the_order_does_not_close(
    floor: MaterialPlant, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = floor.issue(0, "12")
    with refuses(R7.MATERIAL_NOT_ACCEPTED):  # the first one is counted before the first start
        begin(floor)
    floor.accept(first, "12")
    b = floor.issue(1, "3")
    with refuses(R7.MATERIAL_NOT_ACCEPTED):
        begin(floor)
    floor.accept(b, "3")
    later = floor.more(0, "0.5", deliver=False)  # also before its event arrives
    port = materials.OwnMaterial()
    assert ports.material_states([floor.batch().pk])[floor.batch().pk].uncounted
    act = begin(floor)
    assert act.state == "RUNNING" and "MATERIAL_NOT_COUNTED" in act.warnings
    assert port.uncounted(floor.order.pk) and not facts(floor).traced
    materials.issued(RequestContext(Actor.system()), later.transaction_id)
    monkeypatch.setattr(materials, "RULES", replace(materials.RULES, uncounted_stops_start=True))
    assert ports.material_accepted(floor.batch().pk) is False  # the strict reading, one word
    monkeypatch.undo()
    floor.accept(m.ProductionMaterialReceipt.objects.get(stock_ledger_entry=later), "0.5")
    assert not port.uncounted(floor.order.pk) and facts(floor).traced


# ------------------------------------------------------------ deliveries from before the consumer (REV-2145)
def run(*args: str) -> dict[str, Any]:
    out = io.StringIO()
    call_command("take_over_material_issues", "--json", *args, stdout=out)
    found: dict[str, Any] = json.loads(out.getvalue())
    return found


def test_old_issues_are_taken_over_once_without_an_effect_on_stock(
    floor: MaterialPlant, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = [floor.issue(0, "5", deliver=False), floor.issue(0, "7", deliver=False)]
    gone = floor.issue(1, "1", deliver=False)
    assert run() == {
        "dry_run": True, "to_take_over": 0, "open_order": 0, "closed_order": 0, "no_order": 0,
        "on_the_way": 3, "made": 0,
    }  # fmt: skip
    # as on the day the consumer was switched on: the events were acknowledged without it
    with monkeypatch.context() as before:
        before.setattr(integration, "issued", lambda ctx, transaction_id: [])
        deliver_events()
    stock = list(LotBalance.objects.order_by("pk").values_list("pk", "on_hand_qty", "reserved_qty"))
    ledger = StockLedgerEntry.objects.count()
    look = run()
    assert (look["to_take_over"], look["open_order"], look["made"]) == (3, 3, 0)
    assert not m.ProductionMaterialReceipt.objects.exists()
    status = io.StringIO()
    call_command("job_status", "--json", stdout=status)
    seen = json.loads(status.getvalue())
    assert "MATERIAL_DELIVERY_MISSING" in seen["reasons"] and seen["material_deliveries"]["open_order"] == 3

    it = with_role("it_ops")[0]
    who = ("--apply", "--user", it.username, "--reason", WHY)
    for bad in (
        who[:1],
        who[:3],
        ("--apply", "--user", User.objects.get(pk=floor.sup.user_id).username, "--reason", WHY),
    ):
        with pytest.raises(CommandError):
            run(*bad)
    assert not m.ProductionMaterialReceipt.objects.exists()
    assert run(*who)["made"] == 3
    assert run(*who) == {**look, "dry_run": False, "to_take_over": 0, "open_order": 0}
    assert {r.stock_ledger_entry_id for r in m.ProductionMaterialReceipt.objects.all()} == {
        e.pk for e in (*old, gone)
    }
    assert set(m.ProductionMaterialReceipt.objects.values_list("state", flat=True)) == {"PENDING"}
    assert list(LotBalance.objects.order_by("pk").values_list("pk", "on_hand_qty", "reserved_qty")) == stock
    assert StockLedgerEntry.objects.count() == ledger and not WorkTask.objects.exists()
    audit = AuditEvent.objects.filter(action="production.material.take_over").order_by("chain_seq").first()
    assert audit is not None and (audit.actor_id, audit.reason, (audit.after or {})["made"]) == (
        it.pk,
        WHY,
        3,
    )
    status = io.StringIO()
    call_command("job_status", "--json", stdout=status)
    assert "MATERIAL_DELIVERY_MISSING" not in json.loads(status.getvalue())["reasons"]
    r = m.ProductionMaterialReceipt.objects.get(stock_ledger_entry=old[0])
    assert floor.accept(r, "5").state == "ACCEPTED"


# --------------------------------------------------------- a closed order, a request afterwards (2147, 2148)
def statuses(*rows: Any) -> list[str]:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT phase07_material_count_status(x) "
            "FROM unnest(%s::uuid[]) WITH ORDINALITY AS t(x, n) ORDER BY n",
            [[r.pk for r in rows]],
        )
        return [s for (s,) in cur.fetchall()]


def test_an_issue_for_a_closed_order_is_told_to_who_issued_it(floor: MaterialPlant) -> None:
    a, b = floor.issue(0, "5"), floor.issue(0, "1")
    floor.accept(a, "5")
    c = floor.issue(0, "2")
    floor.give_back("2")
    assert statuses(a, b, c) == ["COUNTED", "WAITS", "WENT_BACK"]
    assert not WorkTask.objects.exists()
    close(floor)
    late = floor.issue(0, "3")
    assert statuses(a, late) == ["COUNTED", "ORDER_CLOSED"]
    with refuses(R7.WORK_ORDER_CLOSED):
        floor.accept(late, "3")
    (task,) = WorkTask.objects.all()
    assert (task.assignee_user_id, task.related_id) == (floor.who.user.pk, str(late.pk))


def test_a_request_written_after_the_return_is_joined_to_it(floor: MaterialPlant) -> None:
    r = floor.issue(0, "12")
    floor.accept(r, "12")
    e = floor.give_back("3")
    other = floor.give_back("2")
    q = floor.ask_back(r, "3")
    row = m.MaterialReturnRequest.objects.select_related("material_receipt__stock_ledger_entry").get(pk=q.pk)
    assert floor.left(r) == 4 and materials.unanswered([row]) == {q.pk: e.pk}  # taken off twice

    def join(entry: Any, caller: Any = None, v: int | None = None) -> Any:
        q.refresh_from_db()
        return materials.join_material_return(
            caller or floor.sup, q.pk, stock_ledger_entry_id=entry, expected_version=v or q.row_version
        )

    for wrong in (other.pk, r.stock_ledger_entry_id, uuid.uuid4()):
        with refuses(R7.INVALID, field="stock_ledger_entry_id"):
            join(wrong)
    with pytest.raises(NotFound):
        join(e.pk, supervisor(new_line()))
    with pytest.raises(VersionConflict):
        join(e.pk, v=99)
    done = join(e.pk)
    assert (done.status, done.posted_entry_id, floor.left(r)) == ("POSTED", e.pk, D(7))
    with refuses(R7.STATE_NOT_ALLOWED):
        join(e.pk)
    second = floor.ask_back(r, "3")
    row = m.MaterialReturnRequest.objects.select_related("material_receipt__stock_ledger_entry").get(
        pk=second.pk
    )
    assert materials.unanswered([row]) == {}
    q = second
    with refuses(R7.INVALID):  # it answers another one already
        join(e.pk)


# --------------------------------------------------------------------------------- one page, one read (2150)
def test_the_number_of_statements_does_not_grow(doubles: Doubles) -> None:
    with ports.connected(real_material(doubles)):
        p = MaterialPlant("2", "0.5")
        p.running(1)
        for i in (0, 1):
            p.stock(i)
        p.separate()
        r = p.issue(0, "12")
        p.accept(r, "12")
        with CaptureQueriesContext(
            connection,
        ) as one:
            ports.material_states([p.batch().pk])
        for _ in range(3):
            more_batches(p, 1)
        batch = batches.create_batch(
            p.sup, p.order.pk, planned_qty=2, line_id=p.line.pk, idempotency_key=key()
        )
        p.issue(1, "0.5", deliver=False)
        dispatcher.drain()
        q = MaterialPlant("1")
        q.running(2, 2)
        pks = list(m.WorkBatch.objects.values_list("pk", flat=True))
        assert len(pks) == 7 and batch.pk in pks
        with CaptureQueriesContext(connection) as many:
            states = ports.material_states(pks)
        assert set(states) == set(pks) and len(many) <= len(one) <= 10, (len(one), len(many))
