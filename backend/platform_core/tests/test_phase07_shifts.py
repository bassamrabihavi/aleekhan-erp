"""07.3 part B: shifts, handover, the factory's lists and the commands that still wait (synthetic data)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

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
from .phase07_floor import Doubles, doubles, new_line, refuses, supervisor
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
    with refuses(R7.CALENDAR_NOT_APPROVED):
        hall.open(dt.date(2019, 1, 1))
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
    with refuses(R7.STATE_NOT_ALLOWED):  # tomorrow's shift is not open yet
        hall.decide(h)

    second = supervisor(p.line)
    hall.open(today() + DAY, caller=second)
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
    h = hall.submit(hall.open())
    hall.open(today() + DAY)
    done = hall.decide(h)
    assert (done.status, done.same_person) == ("ACCEPTED", True)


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
    before, held = rows(), 0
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
        held += "WAITS" in answers
    assert held >= 5 and rows() == before
