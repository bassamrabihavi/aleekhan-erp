"""Employer, 2026-12-24 14:07:36 UTC (register entry "DEC-154" (a)): when nobody hands a
shift over, only the production manager corrects its entries once its calendar day (Asia/Tehran) has ended;
the late handover stays possible. Synthetic data only."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from functools import partial
from typing import Any

import pytest
from django.db.models import F

from platform_core.devtools import phase07_factories as f7
from platform_core.engine.context import db_now
from platform_core.planning.calendar_windows import TEHRAN, local_day
from platform_core.production import downtimes, floor, shiftread, shifts
from platform_core.production import models as m
from platform_core.production.policy import CorrectedBy, corrected_by, line_corrects_until
from platform_core.production.refusals import R7

from .phase07_api import WHY, Hall
from .phase07_floor import as_owner, days_ago, doubles, key, new_line, refuses
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, count, open_shift, plant, undo

__all__ = ["doubles", "plant"]

LINE, MANAGER = CorrectedBy.LINE, CorrectedBy.PRODUCTION_MANAGER
TICK, DAY = dt.timedelta(microseconds=1), dt.timedelta(days=1)


def tehran(day: dt.date, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(hour, minute), tzinfo=TEHRAN)


# ------------------------------------------------------------------------------------------- the rule
def test_the_day_ends_at_midnight_of_the_factory() -> None:
    day = dt.date(2026, 12, 24)
    end = tehran(day, 16)
    until = line_corrects_until(day, end)
    assert until == dt.datetime(2026, 12, 24, 20, 30, tzinfo=dt.UTC)  # 00:00 in Tehran, not in UTC
    for now, who in (
        (tehran(day, 8), LINE),
        (end, LINE),  # after the shift, before the end of the day
        (until - TICK, LINE),
        (until, MANAGER),
        (until + DAY, MANAGER),
    ):
        assert corrected_by("OPEN", day, end, now) == who
        for status in ("HANDOVER_PENDING", "CLOSED", "WITHDRAWN"):  # handed over: at once, on any day
            assert corrected_by(status, day, end, now) == MANAGER


def test_a_shift_past_midnight_keeps_the_line_until_its_end() -> None:
    day = dt.date(2026, 12, 24)
    end = tehran(day + DAY, 6)
    assert line_corrects_until(day, end) == end
    assert corrected_by("OPEN", day, end, end - TICK) == LINE
    assert corrected_by("OPEN", day, end, end) == MANAGER
    # a window that ends exactly at midnight is no such shift
    assert line_corrects_until(day, tehran(day + DAY, 0)) == tehran(day + DAY, 0)


@pytest.mark.django_db
def test_one_page_of_entries_reads_the_shifts_once(plant: Plant, django_assert_num_queries: Any) -> None:
    here, far = plant.line.pk, new_line()
    s = open_shift(plant)
    now = s.planned_start_at + TICK
    moments = [
        (here, s.planned_start_at),
        (here, s.planned_end_at),  # its end no longer belongs to it
        (here, s.planned_start_at - TICK),
        (far.pk, now),
        (None, now),
    ]
    with django_assert_num_queries(1):
        assert shiftread.turns_of(moments, now) == [LINE, MANAGER, MANAGER, MANAGER, MANAGER]
    for line, at in moments:
        assert shiftread.turns_of([(line, at)], now) == [shiftread.turn_of(shiftread.shift_of(line, at), now)]
    with django_assert_num_queries(0):
        assert shiftread.turns_of([], now) == []


# ------------------------------------------------------------------------------------------- the services
def at(monkeypatch: pytest.MonkeyPatch, moment: dt.datetime) -> None:
    monkeypatch.setattr(floor, "db_now", lambda: moment)


@pytest.mark.django_db
def test_on_both_sides_of_the_end_of_the_day(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    s = open_shift(plant)
    until = line_corrects_until(s.business_date, s.planned_end_at)
    a = begin(plant)
    mine, his, late = (count(plant, a, 1) for _ in range(3))

    at(monkeypatch, until - TICK)  # the last moment of the day: the line as before, the manager not yet
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        undo(plant, mine, caller=plant.pm)
    k = key()
    back = undo(plant, mine, idempotency_key=k)
    undo(plant, his, caller=plant.sup)

    at(monkeypatch, until)  # the first moment after it
    before = m.QuantityLedgerEntry.objects.count()
    for caller in (plant.operator, plant.sup):
        with refuses(R7.REVERSAL_WINDOW_CLOSED):
            undo(plant, late, caller=caller)
    assert undo(plant, mine, idempotency_key=k).pk == back.pk  # what was done in time is only repeated
    assert m.QuantityLedgerEntry.objects.count() == before
    assert undo(plant, late, caller=plant.pm).reverses_entry_id == late.pk


@pytest.mark.django_db
def test_the_late_handover_stays_possible_and_changes_nobodys_turn(plant: Plant) -> None:
    """With the real clock: a shift of yesterday that is still open, and the entries of yesterday."""
    s, a = open_shift(plant), begin(plant)
    first, second = count(plant, a, 1), count(plant, a, 1)
    days_ago(s)
    with as_owner():
        m.QuantityLedgerEntry.objects.filter(pk__in=[first.pk, second.pk]).update(
            occurred_at=F("occurred_at") - DAY
        )
    s.refresh_from_db()
    assert s.status == "OPEN" and s.business_date == local_day(db_now()) - DAY
    for caller in (plant.operator, plant.sup):
        with refuses(R7.REVERSAL_WINDOW_CLOSED):
            undo(plant, first, caller=caller)
    undo(plant, first, caller=plant.pm)
    assert shifts.submit_handover(plant.sup, s.pk, expected_version=s.row_version).status == "SUBMITTED"
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        undo(plant, second, caller=plant.sup)
    undo(plant, second, caller=plant.pm)


# ------------------------------------------------------------------------------------------- REV-1182
@pytest.mark.django_db
def test_presence_stops_and_targets_belong_to_the_day_too(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """«ثبت‌های آن روز»: on both sides of the end of the day of a shift nobody handed over."""
    s = open_shift(plant)
    s.refresh_from_db()
    until = line_corrects_until(s.business_date, s.planned_end_at)
    cause = f7.reason("LINE_STOP").pk

    def now(moment: dt.datetime) -> None:
        for module in (shifts, downtimes):
            monkeypatch.setattr(module, "db_now", lambda: moment)

    def there(yes: bool, caller: Any) -> None:
        s.refresh_from_db()
        given = [{"member_id": plant.member.pk, "present": yes}]
        shifts.record_presence(caller, s.pk, entries=given, expected_version=s.row_version)

    def stop(caller: Any) -> m.ProductionDowntime:
        at = s.planned_start_at + TICK
        return downtimes.start_downtime(caller, line_id=plant.line.pk, reason_code_id=cause, started_at=at)

    def cancel(d: m.ProductionDowntime, caller: Any) -> None:
        downtimes.cancel_downtime(caller, d.pk, reason=WHY, expected_version=d.row_version)

    def target(n: int, caller: Any) -> None:
        shifts.revise_shift_target(caller, s.pk, target_person_min=Decimal(n), reason=WHY)

    now(until - TICK)  # as before, for the production manager as well
    there(True, plant.sup)
    there(False, plant.pm)
    target(100, plant.pm)
    cancel(stop(plant.pm), plant.sup)
    runs, other = stop(plant.sup), stop(plant.sup)

    now(until)
    before = m.ProductionDowntime.objects.count(), m.ShiftPresence.objects.get().present
    acts: tuple[Any, ...] = (partial(there, True), stop, partial(cancel, runs))
    for act in acts:
        with refuses(R7.REVERSAL_WINDOW_CLOSED):
            act(plant.sup)
    assert (m.ProductionDowntime.objects.count(), m.ShiftPresence.objects.get().present) == before
    ended = downtimes.resolve_downtime(plant.sup, runs.pk, ended_at=until, expected_version=runs.row_version)
    assert ended.status == "RESOLVED"  # the line ends its stop whenever it runs again
    there(True, plant.pm)
    target(90, plant.pm)
    cancel(other, plant.pm)
    with refuses(R7.REQUIRED):  # recorded late now, with a reason (test_phase07_late_stops)
        stop(plant.pm)


@pytest.mark.django_db
def test_a_stop_outside_every_shift_belongs_to_its_own_day(plant: Plant) -> None:
    at = db_now()
    end = tehran(local_day(at) + DAY, 0)
    assert not shiftread.day_over_at(plant.line.pk, at, end - TICK)
    assert shiftread.day_over_at(plant.line.pk, at, end)


# ------------------------------------------------------------------------------------------- over HTTP
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache", "doubles")
def test_the_answers_say_whose_turn_it_is() -> None:
    h = Hall(CHAIN).running(6)
    s = open_shift(h.p)
    act = h.start("cut")
    made = h.make(act, 2)
    entry = made["entries"][0]
    path, ledger = f"/production/shifts/{s.pk}", f"{h.batch()}/ledger-entries"
    until = line_corrects_until(s.business_date, s.planned_end_at).isoformat().replace("+00:00", "Z")
    shown, terminal = h.sup.get(path), h.op.get("/production/terminal/my-work")
    for x in (shown, terminal["shift"]):
        assert (x["corrected_by"], x["line_corrects_until"]) == ("LINE", until)
    assert entry["corrected_by"] == h.sup.get(ledger)["items"][0]["corrected_by"] == "LINE"

    days_ago(s)
    with as_owner():
        m.QuantityLedgerEntry.objects.update(occurred_at=F("occurred_at") - DAY)
    late = h.sup.get("/production/shifts", line_id=str(h.line.pk), status="OPEN")["items"][0]
    assert (late["status"], late["corrected_by"]) == ("OPEN", "PRODUCTION_MANAGER")
    assert h.sup.get(ledger)["items"][0]["corrected_by"] == "PRODUCTION_MANAGER"
    back, op = f"/production/ledger-entries/{entry['entry_id']}/reverse", made["batch_operation"]
    for who in (h.op, h.sup):
        who.refused(R7.REVERSAL_WINDOW_CLOSED, back, {"reason": WHY}, v=op, key=uuid.uuid4())
    out = h.pm.whole(back, {"reason": WHY}, v=op, other=h.other)
    assert out["entries"][0]["kind"] == "REVERSAL"
    given = h.sup.do(f"{path}/handover", {"note": ""}, v=late)
    assert given["status"] == "SUBMITTED"
    assert h.sup.get(path)["corrected_by"] == "PRODUCTION_MANAGER"
