"""07.3 part B: shifts, handover, the factory's lists and the commands that still wait (synthetic data)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.db import IntegrityError, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, ErrorCode, MfaRequired, NotFound, VersionConflict
from platform_core.engineering import phase04_reference as ref
from platform_core.production import floor, lists, shifts, waiting
from platform_core.production import models as m
from platform_core.production.refusals import GATE_REASON, R7
from platform_core.resources.models import CalendarShift

from .phase07_calendar import daily_calendar, give_calendar
from .phase07_floor import Doubles, as_owner, days_ago, doubles, new_line, refuses, settle, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, count, fix, undo
from .test_phase07_orders import WHY, rows, sent, uid

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db
TEHRAN = ZoneInfo("Asia/Tehran")
DAY = dt.timedelta(days=1)


def today() -> dt.date:
    return db_now().astimezone(TEHRAN).date()


class Hall:
    def __init__(self) -> None:
        self.p = Plant(CHAIN).running(6)
        self.shift: CalendarShift = daily_calendar()
        give_calendar(self.p.line, self.shift)

    def open(self, day: dt.date | None = None, **over: Any) -> m.ShiftInstance:
        given: dict[str, Any] = {
            "line_id": self.p.line.pk,
            "business_date": day or today(),
            "shift_id": self.shift.pk,
        }
        return shifts.open_shift(over.pop("caller", self.p.sup), **{**given, **over})

    def submit(self, s: m.ShiftInstance, **over: Any) -> m.ShiftHandover:
        given: dict[str, Any] = {"expected_version": s.row_version, "note": "synthetic"}
        return shifts.submit_handover(over.pop("caller", self.p.sup), s.pk, **{**given, **over})

    def decide(self, h: m.ShiftHandover, accept: bool = True, **over: Any) -> m.ShiftHandover:
        given: dict[str, Any] = {"expected_version": h.row_version}
        caller = over.pop("caller", self.p.sup)
        return shifts.decide_handover(caller, h.pk, accept=accept, **{**given, **over})


@pytest.fixture
def hall(doubles: Doubles) -> Hall:
    return Hall()


# ------------------------------------------------------------------------------------------- open and target
def test_the_window_of_a_shift_comes_from_the_calendar(hall: Hall) -> None:
    s = hall.open()
    start = dt.datetime.combine(today(), dt.time(0, 0), tzinfo=TEHRAN)
    assert (s.status, s.supervisor_id) == ("OPEN", hall.p.sup.user_id)
    assert s.planned_start_at == start
    assert s.planned_end_at == start + dt.timedelta(hours=23, minutes=59)  # breaks stay inside
    assert s.calendar_revision_id == hall.shift.calendar_revision_id
    assert sent("production.shift.opened", shift_instance_id=s.pk, line_id=hall.p.line.pk) == 1
    before = rows()
    with refuses(R7.SHIFT_ALREADY_OPEN):
        hall.open()
    with pytest.raises(NotFound):
        hall.open(caller=supervisor(new_line()))
    with pytest.raises(AccessDenied):
        hall.open(caller=hall.p.operator)
    with refuses(R7.INVALID):
        hall.open(shift_id=uid())
    with refuses(R7.INVALID):
        hall.open(db_now())
    other = new_line()  # no calendar at all
    with refuses(R7.CALENDAR_NOT_APPROVED):
        hall.open(line_id=other.pk, caller=supervisor(other))
    assert rows() == before


def test_an_opened_shift_lets_the_operator_correct_himself(hall: Hall) -> None:
    e = count(hall.p, begin(hall.p), 2)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        undo(hall.p, e)
    s = hall.open()
    undo(hall.p, e)
    hall.submit(s)
    late = count(hall.p, m.ProductionActivity.objects.get(), 1)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        undo(hall.p, late)


def test_the_target_in_person_minutes(hall: Hall) -> None:
    s = hall.open()

    def aim(n: Any, caller: Any = None, reason: str = WHY) -> m.ShiftTargetRevision:
        return shifts.revise_shift_target(caller or hall.p.pm, s.pk, target_person_min=n, reason=reason)

    one = aim(Decimal("100.5"))
    assert (one.revision_no, one.target_person_min, one.source) == (1, Decimal("100.5"), "ADJUSTED")
    before = rows()
    assert aim(Decimal("100.50")).pk == one.pk  # the same once more
    for wrong in (100, 100.5, "100", Decimal(-1), Decimal("NaN"), Decimal("0.00001"), Decimal(10) ** 11):
        with refuses(R7.INVALID):
            aim(wrong)
    with pytest.raises(AccessDenied):
        aim(Decimal(1), hall.p.sup)
    assert rows() == before
    assert aim(Decimal(90)).revision_no == 2
    assert sent("production.shift.target_revised", shift_instance_id=s.pk) == 2
    hall.submit(s)
    with refuses(R7.SHIFT_CLOSED):
        aim(Decimal(80))


# ------------------------------------------------------------------------------------------- handover
def test_the_next_supervisor_takes_over(hall: Hall) -> None:
    p, s = hall.p, hall.open()
    a = begin(p)
    count(p, a, 2)
    fix(p, a, 1)
    with pytest.raises(VersionConflict):
        hall.submit(s, expected_version=99)
    with pytest.raises(NotFound):
        hall.submit(s, caller=supervisor(new_line()))
    h = hall.submit(s)
    s.refresh_from_db()
    assert (s.status, h.status, h.given_by_id) == ("HANDOVER_PENDING", "SUBMITTED", p.sup.user_id)
    assert (h.open_activity_ids, h.open_downtime_ids, h.open_offline_conflict_count) == ([str(a.pk)], [], 0)
    figures = {
        x.batch_operation_id: (x.ready_qty, x.rework_open_qty, x.qc_undecided_qty, x.counted_qty)
        for x in m.ShiftHandoverLine.objects.filter(handover=h)
    }
    assert figures == {p.op("cut").pk: (3, 1, 0, None), p.op("gate").pk: (2, 0, 0, None)}
    with refuses(R7.STATE_NOT_ALLOWED):
        hall.submit(s)
    count(p, a, 1)  # running work goes on; the snapshot stays
    with refuses(R7.STATE_NOT_ALLOWED):  # the shift of the next working day is not open yet
        hall.decide(h)

    second = supervisor(p.line)
    days_ago(s)
    hall.open(caller=second)
    before = rows()
    with pytest.raises(AccessDenied):  # nobody else, not even who gave it
        hall.decide(h)
    with pytest.raises(AccessDenied):
        hall.decide(h, caller=p.pm)
    with pytest.raises(NotFound):
        hall.decide(h, caller=supervisor(new_line()))
    for counts in ([{"batch_operation_id": uid(), "counted_qty": 1}], [{"counted_qty": 1}], "x"):
        with refuses(R7.INVALID):
            hall.decide(h, caller=second, counts=counts)
    assert rows() == before
    cut = p.op("cut").pk
    done = hall.decide(
        h, False, caller=second, counts=[{"batch_operation_id": cut, "counted_qty": 0}], note="synthetic"
    )
    s.refresh_from_db()
    assert (done.status, done.received_by_id, done.same_person) == ("DISPUTED", second.user_id, False)
    assert s.status == "CLOSED"
    assert m.ShiftHandoverLine.objects.get(handover=h, batch_operation_id=cut).counted_qty == 0
    assert p.book.batches[0].out(p.ops["cut"].pk) == 3  # a dispute changes no quantity
    assert sent("production.shift.handover_submitted", handover_id=h.pk) == 1
    assert sent("production.shift.handed_over", status="DISPUTED") == 1
    with refuses(R7.STATE_NOT_ALLOWED):
        hall.decide(done, caller=second)


def test_giver_and_receiver_are_the_same_person(hall: Hall) -> None:
    s = hall.open()
    h = hall.submit(s)
    days_ago(s)
    hall.open()
    for wrong in (1, "true", None):  # not a boolean is not a dispute (REV-1007)
        with refuses(R7.INVALID):
            hall.decide(h, wrong)  # type: ignore[arg-type]
    done = hall.decide(h)
    assert (done.status, done.same_person) == ("ACCEPTED", True)


def _direct(s: m.ShiftInstance, h: m.ShiftHandover, receiver: Any) -> None:
    """The decision by SQL, without the service."""
    with transaction.atomic():
        m.ShiftHandover.objects.filter(pk=h.pk).update(
            status="ACCEPTED",
            received_by_id=receiver.user_id,
            same_person=receiver.user_id == h.given_by_id,
            decided_at=Now(),
        )
        m.ShiftInstance.objects.filter(pk=s.pk).update(status="CLOSED")
        settle()


def test_a_shift_is_opened_on_its_own_day_only(hall: Hall) -> None:
    """REV-1001, REV-1002: neither ahead nor afterwards, by the service or by SQL."""
    before = rows()
    for days in (1, 40, -1, -40):
        with refuses(R7.SHIFT_NOT_TODAY):
            hall.open(today() + days * DAY)
    assert rows() == before
    s = hall.open()
    with as_owner():
        m.ShiftInstance.objects.filter(pk=s.pk).update(status="CLOSED", business_date=today() - 5 * DAY)
    values = {f.attname: getattr(s, f.attname) for f in s._meta.concrete_fields}
    for days in (1, -1):
        row = m.ShiftInstance(**{**values, "id": uid(), "business_date": today() + days * DAY})
        with pytest.raises(IntegrityError, match="ck_production_shift_instance_today"), transaction.atomic():
            row.save(force_insert=True)
    m.ShiftInstance(**{**values, "id": uid()}).save(force_insert=True)


def test_nothing_is_handed_over_and_accepted_on_the_same_day(hall: Hall) -> None:
    """REV-1001: not even with a second shift on the line, and not by SQL."""
    s = hall.open()
    h = hall.submit(s)
    evening = daily_calendar(dt.time(23, 59), dt.time(4, 0))
    give_calendar(hall.p.line, evening)
    hall.shift = evening
    later = hall.open()
    assert later.planned_start_at > s.planned_start_at and later.business_date == s.business_date
    with refuses(R7.STATE_NOT_ALLOWED):  # its shift has not begun: it is not handed over either
        hall.submit(later)
    with refuses(R7.STATE_NOT_ALLOWED):
        hall.decide(h)
    with pytest.raises(IntegrityError, match="ck_production_shift_handover_receiver"):
        _direct(s, h, hall.p.sup)
    with as_owner():  # a shift of tomorrow, were there one, helps nobody today
        m.ShiftInstance.objects.filter(pk=later.pk).update(business_date=today() + DAY)
    with refuses(R7.STATE_NOT_ALLOWED):
        hall.decide(h)
    with pytest.raises(IntegrityError, match="ck_production_shift_handover_receiver"):
        _direct(s, h, hall.p.sup)


def test_a_shift_opened_by_mistake_is_withdrawn_by_the_same_person(hall: Hall) -> None:
    """The wrong supervisor opened today: the right one can still open it and receive."""
    first = hall.open()
    h = hall.submit(first)
    days_ago(first)
    right, wrong = supervisor(hall.p.line), hall.p.sup
    s = hall.open(caller=wrong)

    def back(caller: Any = wrong, **over: Any) -> m.ShiftInstance:
        s.refresh_from_db()
        given: dict[str, Any] = {"reason": WHY, "expected_version": s.row_version}
        return shifts.withdraw_shift(caller, s.pk, **{**given, **over})

    before = rows()
    for caller in (right, hall.p.pm, hall.p.operator):
        with pytest.raises(AccessDenied):
            back(caller)
    with pytest.raises(NotFound):
        back(supervisor(new_line()))
    with pytest.raises(VersionConflict):
        back(expected_version=99)
    with refuses(R7.REQUIRED):
        back(reason=" ")
    assert rows() == before
    assert back().status == "WITHDRAWN"
    assert sent("production.shift.withdrawn", shift_instance_id=s.pk) == 1
    with refuses(R7.STATE_NOT_ALLOWED):
        back()
    with refuses(R7.STATE_NOT_ALLOWED):  # nobody is the receiver now
        hall.decide(h, caller=wrong)
    e = count(hall.p, begin(hall.p), 1)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):  # no shift is open
        undo(hall.p, e)
    hall.open(caller=right)
    undo(hall.p, e)
    with pytest.raises(AccessDenied):
        hall.decide(h, caller=wrong)
    assert hall.decide(h, caller=right).received_by_id == right.user_id


def test_a_used_shift_is_not_withdrawn(hall: Hall) -> None:
    def back(s: m.ShiftInstance) -> None:
        s.refresh_from_db()
        shifts.withdraw_shift(hall.p.sup, s.pk, reason=WHY, expected_version=s.row_version)

    def by_sql(s: m.ShiftInstance, who: Any = None) -> None:
        with (
            pytest.raises(IntegrityError, match="ck_production_shift_instance_withdraw"),
            transaction.atomic(),
        ):
            by = who or hall.p.sup.user_id
            m.ShiftInstance.objects.filter(pk=s.pk).update(status="WITHDRAWN", updated_by_id=by)

    s = hall.open()
    by_sql(s, hall.p.pm.user_id)
    shifts.revise_shift_target(hall.p.pm, s.pk, target_person_min=Decimal(1), reason=WHY)
    with refuses(R7.STATE_NOT_ALLOWED):
        back(s)
    by_sql(s)
    h = hall.submit(s)
    with refuses(R7.STATE_NOT_ALLOWED):
        back(s)
    days_ago(s)
    now = hall.open()
    hall.decide(h)  # he received because he opened this one
    with refuses(R7.STATE_NOT_ALLOWED):
        back(now)
    by_sql(now)
    days_ago(now, 2)
    with refuses(R7.SHIFT_NOT_TODAY):
        back(now)


# ------------------------------------------------------------------------------------------- reasons
def test_the_list_of_reasons(hall: Hall) -> None:
    given: dict[str, Any] = {
        "kind": "PAUSE",
        "code": "SYN-A",
        "title_fa": "علت ساختگی",
        "outside_operator_control": True,
        "needs_machine": False,
    }
    row = lists.propose_reason_code(hall.p.sup, **given)
    assert (row.status, row.proposed_by_id) == ("PROPOSED", hall.p.sup.user_id)
    assert sent("production.reason_code.proposed", reason_code_id=row.pk) == 1
    a = begin(hall.p)
    with refuses(R7.REASON_CODE_NOT_ACTIVE):  # proposed is not approved
        floor.pause_activity(
            hall.p.operator, a.pk, reason_code_id=row.pk, expected_version=a.row_version, note=""
        )
    before = rows()
    with refuses(R7.CODE_ALREADY_USED):
        lists.propose_reason_code(hall.p.sup, **given)
    wrong: list[tuple[dict[str, Any], R7]] = [
        ({"kind": "OTHER"}, R7.INVALID),
        ({"code": "a b"}, R7.INVALID),
        ({"code": "SYN-A\n"}, R7.INVALID),
        ({"title_fa": " "}, R7.REQUIRED),
        ({"needs_machine": True}, R7.INVALID),
        ({"needs_machine": None}, R7.INVALID),
    ]
    for change, reason in wrong:
        with refuses(reason):
            lists.propose_reason_code(hall.p.sup, **{**given, "code": "SYN-B", **change})
    with pytest.raises(AccessDenied):
        lists.propose_reason_code(hall.p.operator, **given)
    with refuses(R7.STATE_NOT_ALLOWED):
        lists.retire_reason_code(hall.p.sup, row.pk, reason=WHY, expected_version=row.row_version)
    with pytest.raises(NotFound):
        lists.retire_reason_code(hall.p.sup, uid(), reason=WHY, expected_version=1)
    assert rows() == before
    old = f7.reason("PAUSE")
    old.refresh_from_db()
    with pytest.raises(VersionConflict):
        lists.retire_reason_code(hall.p.pm, old.pk, reason=WHY, expected_version=99)
    gone = lists.retire_reason_code(hall.p.pm, old.pk, reason=WHY, expected_version=old.row_version)
    assert gone.status == "RETIRED" and sent("production.reason_code.retired") == 1


# ------------------------------------------------------------------------------------------- stations
def test_stations(hall: Hall) -> None:
    engineer = with_role("engineering_officer")[1]
    kinds = [
        ref.create_operation_template(
            engineer,
            family="SHOE",
            operation_code=f"SYN-90{i}",
            title_fa="عملیات ساختگی",
            op_kind="MANUAL",
            provenance="PROPOSED",
        ).pk
        for i in (1, 2)
    ]
    given: dict[str, Any] = {
        "line_id": hall.p.line.pk,
        "code": "SYN-ST",
        "title_fa": "ایستگاه ساختگی",
        "operation_template_ids": kinds[:1],
    }
    st = lists.create_station(hall.p.pm, **given)
    assert begin(hall.p, station_id=st.pk).station_id == st.pk
    before = rows()
    with refuses(R7.CODE_ALREADY_USED):
        lists.create_station(hall.p.pm, **given)
    with pytest.raises(AccessDenied):
        lists.create_station(hall.p.sup, **given)
    for other in ({"line_id": uid()}, {"code": "x"}, {"operation_template_ids": [uid()]}):
        with refuses(R7.INVALID):
            lists.create_station(hall.p.pm, **{**given, "code": "SYN-S2", **other})

    def change(**new: Any) -> m.ProductionStation:
        st.refresh_from_db()
        return lists.update_station(hall.p.pm, st.pk, **{"expected_version": st.row_version, **new})

    assert change(title_fa=given["title_fa"], operation_template_ids=kinds[:1]).pk == st.pk  # nothing new
    with pytest.raises(VersionConflict):
        change(expected_version=99, status="INACTIVE")
    with refuses(R7.INVALID):
        change(status="GONE")
    assert rows() == before
    done = change(status="INACTIVE", operation_template_ids=kinds[1:])
    assert (done.status, done.title_fa) == ("INACTIVE", given["title_fa"])
    assert [x.operation_template_id for x in m.StationOperation.objects.filter(station=done)] == kinds[1:]
    for verb in ("created", "updated"):
        assert sent(f"production.station.{verb}", station_id=st.pk) == 1
    with refuses(R7.INVALID):  # no work starts at a station out of use
        begin(hall.p, station_id=st.pk)


# ------------------------------------------------------------------------------------------- waiting
def test_what_the_employer_has_not_decided(hall: Hall) -> None:
    nobody = with_role("warehouse_officer")[1]
    before, held = rows(), set()
    for command, (_, decision) in waiting.WAITING.items():
        answers = set()
        for caller in (hall.p.pm, hall.p.sup, with_role("maintenance_officer")[1], nobody):
            try:
                waiting.not_decided_yet(caller, command)
            except AccessDenied:
                answers.add("DENIED")
            except MfaRequired:
                raise
            except Exception as exc:
                assert exc.code == ErrorCode.RULE_NOT_APPROVED, exc  # type: ignore[attr-defined]
                assert exc.errors[0].code == str(GATE_REASON[decision])  # type: ignore[attr-defined]
                answers.add("WAITS")
        assert "DENIED" in answers, command
        if "WAITS" in answers:
            held.add(command)
    assert rows() == before
    assert held == {  # their permission has other, decided operations; the other commands nobody may call yet
        "acceptIssuedMaterial",
        "requestMaterialReturn",
        "cancelMaterialReturnRequest",
        "lookUpBundleLabel",
    }
