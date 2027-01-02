"""07.4 over HTTP: shifts, stops, the lists of the factory, boards and the reads of maintenance (synthetic
data; no figure of the factory)."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from typing import Any

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from platform_core.maintenance.models import Downtime
from platform_core.production import models as m
from platform_core.production.refusals import R7

from .phase07_api import WHY, Hall, Person, nothing_changes
from .phase07_calendar import daily_calendar, give_calendar
from .phase07_floor import Doubles, as_owner, days_ago, doubles, supervisor
from .test_phase07_floor_services import CHAIN, open_shift
from .test_phase07_guards import LINE
from .test_phase07_shifts import today

__all__ = ["doubles"]
pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
REASON = {"reason": WHY}
SHIFTS, STOPS, REASONS, STATIONS = (
    f"/production/{x}" for x in ("shifts", "downtimes", "reason-codes", "stations")
)
ZERO_HASH = "0" * 64
HOUR = dt.timedelta(hours=1)


def text(at: dt.datetime) -> str:
    return at.astimezone(dt.UTC).isoformat().replace("+00:00", "Z")


# =============================================================================================== shifts
def test_a_shift_its_targets_and_its_handover(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    calendar = daily_calendar()
    give_calendar(h.line, calendar)
    day = {"line_id": str(h.line.pk), "business_date": today().isoformat(), "shift_id": str(calendar.pk)}
    s = h.sup.whole(SHIFTS, day, other=h.other)
    assert (s["status"], s["targets"], s["handover_id"]) == ("OPEN", [], None)
    h.sup.refused(R7.SHIFT_ALREADY_OPEN, SHIFTS, day)
    path = f"{SHIFTS}/{s['shift_instance_id']}"

    target = {"target_person_min": "100.50", "reason": WHY}
    h.sup.do(f"{path}/targets", target, status=403)
    s = h.pm.whole(f"{path}/targets", target)
    assert [(t["revision_no"], t["target_person_min"], t["source"]) for t in s["targets"]] == [
        (1, "100.5", "ADJUSTED")
    ]
    with nothing_changes():  # REV-1026
        assert h.pm.do(f"{path}/targets", target)["targets"] == s["targets"]
    assert h.pm.do(f"{path}/targets", {**target, "target_person_min": "-1"}, status=400)
    s = h.pm.do(f"{path}/targets", {**target, "target_person_min": "90"})
    assert [t["revision_no"] for t in s["targets"]] == [1, 2]

    a = h.start("cut")
    h.make(a, 2)
    s = h.sup.get(path)
    given = h.sup.whole(f"{path}/handover", {"note": "ساختگی"}, v=s, other=h.other)
    assert given["open_activity_ids"] == [a["activity_id"]] and given["status"] == "SUBMITTED"
    lines = {x["batch_operation_id"]: x for x in given["wip_lines"]}
    gate = str(h.p.op("gate").pk)
    assert lines[gate] == {
        "batch_operation_id": gate,
        "batch_no": h.p.batch().batch_no,
        "serial_number": h.p.serial.serial_number,
        "operation_title_fa": h.p.op("gate").opc_operation.title_fa,
        "ready_qty": 2,
        "rework_open_qty": 0,
        "qc_undecided_qty": 0,
        "counted_qty": None,
    }
    s = h.sup.get(path)
    assert (s["status"], s["handover_id"]) == ("HANDOVER_PENDING", given["handover_id"])
    h.sup.refused(R7.STATE_NOT_ALLOWED, f"{path}/handover", {"note": ""}, v=s)
    h.pm.refused(R7.SHIFT_CLOSED, f"{path}/targets", {**target, "target_person_min": "80"})

    at = f"/production/shift-handovers/{given['handover_id']}"
    count = {"counts": [{"batch_operation_id": gate, "counted_qty": 1}], "note": ""}
    h.sup.refused(R7.STATE_NOT_ALLOWED, f"{at}/accept", {"counts": [], "note": ""}, v=given)
    for days in (1, -1):
        other_day = {**day, "business_date": (today() + dt.timedelta(days=days)).isoformat()}
        h.sup.refused(R7.SHIFT_NOT_TODAY, SHIFTS, other_day)
    days_ago(m.ShiftInstance.objects.get())
    h.sup.do(SHIFTS, day)
    h.pm.do(f"{at}/accept", {"counts": [], "note": ""}, v=given, status=403)  # not the next supervisor
    done = h.sup.whole(f"{at}/dispute", count, v=given, other=h.other)
    assert (done["status"], done["same_person"]) == ("DISPUTED", True)
    assert {x["counted_qty"] for x in done["wip_lines"]} == {1, None}
    assert h.pm.get(at) == done and h.pm.get(path)["status"] == "CLOSED"
    h.other.get(at, 404)
    h.other.get(path, 404)
    assert h.other.get(SHIFTS)["items"] == []
    assert len(h.pm.get(SHIFTS, line_id=str(h.line.pk))["items"]) == 2
    before = (today() - dt.timedelta(days=1)).isoformat()
    assert [x["shift_instance_id"] for x in h.pm.get(SHIFTS, business_date=before)["items"]] == [
        s["shift_instance_id"]
    ]


def test_the_supervisor_finds_the_shift_he_opens() -> None:
    """07.5: ``openShift`` needs the id of the calendar shift."""
    h, plan = Hall(CHAIN), "/production/shift-plan"
    mine = {"line_id": str(h.line.pk)}
    assert h.sup.get(plan, line_id=mine["line_id"]) == {
        "line_id": str(h.line.pk),
        "business_date": today().isoformat(),
        "calendar_approved": False,
        "shifts": [],
    }
    calendar = daily_calendar()
    give_calendar(h.line, calendar)
    (entry,) = h.sup.get(plan, line_id=mine["line_id"])["shifts"]
    assert (entry["shift_id"], entry["title_fa"]) == (str(calendar.pk), calendar.title_fa)
    assert entry["shift_instance_id"] is None
    s = h.sup.do(SHIFTS, {**mine, "business_date": today().isoformat(), "shift_id": entry["shift_id"]})
    (entry,) = h.sup.get(plan, line_id=mine["line_id"])["shifts"]
    assert {k: entry[k] for k in ("shift_instance_id", "planned_start_at", "planned_end_at")} == {
        k: s[k] for k in ("shift_instance_id", "planned_start_at", "planned_end_at")
    }
    h.other.get(plan, 404, line_id=mine["line_id"])
    h.op.get(plan, 403, line_id=mine["line_id"])
    h.sup.get(plan, 400)


def test_a_shift_opened_by_mistake_goes_back(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    calendar = daily_calendar()
    give_calendar(h.line, calendar)
    day = {"line_id": str(h.line.pk), "business_date": today().isoformat(), "shift_id": str(calendar.pk)}
    s = h.sup.do(SHIFTS, day)
    path = f"{SHIFTS}/{s['shift_instance_id']}/withdraw"
    h.op.do(path, {"reason": WHY}, v=s, status=403)
    h.pm.do(path, {"reason": WHY}, v=s, status=403)  # only who opened it
    done = h.sup.whole(path, {"reason": WHY}, v=s, other=h.other)
    assert done["status"] == "WITHDRAWN"
    h.sup.refused(R7.STATE_NOT_ALLOWED, path, {"reason": WHY}, v=done)
    s = h.pm.do(SHIFTS, day)  # the right person opens it
    h.sup.refused(R7.SHIFT_ALREADY_OPEN, SHIFTS, day)
    board = h.sup.get("/production/line-board", line_id=str(h.line.pk))
    assert {r["shift_instance_id"] for r in board["items"]} == {s["shift_instance_id"]}


def test_the_terminal_names_the_shift_and_the_own_entries(doubles: Doubles) -> None:
    """07.5: an operator reads neither shifts nor the ledger; his page gives him both, of himself only."""
    h, work = Hall(CHAIN).running(6), "/production/terminal/my-work"
    out = h.op.get(work)
    assert out["line"] == {"line_id": str(h.line.pk), "code": h.line.code, "title_fa": h.line.title_fa}
    assert (out["shift"], out["recent_entries"], out["recent_truncated"]) == (None, [], False)
    calendar = daily_calendar()
    give_calendar(h.line, calendar)
    day = {"line_id": str(h.line.pk), "business_date": today().isoformat(), "shift_id": str(calendar.pk)}
    s = h.sup.do(SHIFTS, day)
    a = h.start("cut")
    h.make(a, 2)
    h.op.do(
        f"/production/activities/{a['activity_id']}/scraps",
        {"qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)},
    )
    out = h.op.get(work)
    assert out["shift"] == {k: s[k] for k in ("shift_instance_id", "business_date", "planned_start_at",
                                              "planned_end_at", "status", "corrected_by",
                                              "line_corrects_until")}  # fmt: skip
    assert [(x["kind"], x["qty"], x["reversed"]) for x in out["recent_entries"]] == [
        ("SCRAP", 1, False),
        ("OUTPUT", 2, False),
    ]
    assert h.op.get(f"{SHIFTS}/{s['shift_instance_id']}/operator-performance")["rows"][0]["good_qty"] == 2
    wrong = out["recent_entries"][1]
    assert wrong["operation_title_fa"] == h.p.op("cut").opc_operation.title_fa
    h.op.do(
        f"/production/ledger-entries/{wrong['entry_id']}/reverse",
        {"reason": WHY},
        v=wrong["batch_operation_row_version"],
    )
    assert [x["reversed"] for x in h.op.get(work)["recent_entries"]] == [False, True]
    colleague = Person(h.p.person(h.line)[0]).get(work)
    assert colleague["shift"] == out["shift"] and colleague["recent_entries"] == []
    assert h.sup.get(work)["line"] is None  # nobody of the list of people


def test_presence_and_what_a_person_did(doubles: Doubles) -> None:
    """DEC-120 (c): himself, his supervisor, both managements; nobody else and no figure of pay."""
    h = Hall(CHAIN).running(6)
    calendar = daily_calendar()
    give_calendar(h.line, calendar)
    day = {"line_id": str(h.line.pk), "business_date": today().isoformat(), "shift_id": str(calendar.pk)}
    s = h.sup.do(SHIFTS, day)
    path, member = f"{SHIFTS}/{s['shift_instance_id']}", str(h.p.member.pk)
    entry = {"member_id": member, "present": True}
    h.op.do(f"{path}/presence", {"entries": [entry]}, v=s, status=403)
    h.sup.do(f"{path}/presence", {"entries": [{**entry, "reason": WHY}]}, v=s, status=400)
    p = h.sup.whole(f"{path}/presence", {"entries": [entry]}, v=s, other=h.other)
    assert p["entries"] == [entry] and p["row_version"] > s["row_version"]
    with nothing_changes():  # REV-1026
        assert h.sup.do(f"{path}/presence", {"entries": [entry]}, v=p) == p
    assert h.sup.get(path)["row_version"] == p["row_version"]

    # 07.5: who records the presence reads it again, and nobody else
    colleague = h.p.person(h.line, display_label="ساختگی دوم")[1]
    seen = h.sup.get(f"{path}/presence")
    assert {x["member_id"]: x["present"] for x in seen["people"]} == {member: True, str(colleague.pk): None}
    assert (seen["row_version"], seen["recorded_at"]) == (p["row_version"], p["recorded_at"])
    assert h.sup.last["ETag"] == f'"{p["row_version"]}"' and h.sup.last["Cache-Control"] == "no-store"
    assert [x["name_mark"] for x in seen["people"]] == [None, None]
    left = f5.member(home_line=h.line, display_label="ساختگی رفته")
    type(left).objects.filter(pk=left.pk).update(status="INACTIVE")
    assert h.pm.get(f"{path}/presence") == seen
    h.other.get(f"{path}/presence", 404)
    for role in ("operator_terminal", "management_viewer", "planning_manager"):
        h.person(role).get(f"{path}/presence", 403)

    # REV-1964: two people of the own line with one name, here and in the list of the people
    a_person, twin = h.p.person(h.line, display_label="ساختگی دوم")
    marks = {
        str(colleague.pk): User.objects.get(pk=colleague.user_id).username,
        str(twin.pk): User.objects.get(pk=a_person.user_id).username,
        member: None,
    }
    assert {x["member_id"]: x["name_mark"] for x in h.sup.get(f"{path}/presence")["people"]} == marks

    figures = f"{path}/operator-performance"
    h.op.get(figures, 404)  # he took no part yet
    a = h.start("cut")
    h.make(a, 2)
    (row,) = h.sup.get(figures)["rows"]
    assert (row["member_id"], row["good_qty"], row["scrap_qty"], row["rework_qty"]) == (member, 2, 0, 0)
    assert (row["earned_standard_person_min"], row["standard_state"]) == (None, "NOT_DECIDED")
    assert row["operation_title_fa"] == h.p.op("cut").opc_operation.title_fa
    assert row["group_work"] is False and row["excluded_stop_min"] == "0"
    for who in (h.op, h.pm, h.person("management_viewer")):
        assert [r["good_qty"] for r in who.get(figures)["rows"]] == [2]
        assert who.last["Cache-Control"] == "no-store"
    h.other.get(figures, 404)
    for role in ("planning_manager", "qa_inspector", "it_ops"):
        h.person(role).get(figures, 403)


# =============================================================================================== stops
def test_a_stop_of_the_line(doubles: Doubles) -> None:
    h, now = Hall(CHAIN).running(6), db_now()
    stop = {
        "line_id": str(h.line.pk),
        "station_id": None,
        "activity_id": None,
        "reason_code_id": str(f7.reason("LINE_STOP").pk),
        "machine_downtime_id": None,
        "started_at": text(now - dt.timedelta(seconds=1)),
    }
    d = h.sup.whole(STOPS, stop, other=h.other)
    assert (d["status"], d["recorded_by"]) == ("OPEN", str(h.p.sup.user_id))
    h.op.do(STOPS, stop, status=403)  # an operator pauses his own work only
    h.sup.refused(R7.REASON_CODE_NOT_ACTIVE, STOPS, {**stop, "reason_code_id": str(h.p.reasons["PAUSE"].pk)})
    path, end = f"{STOPS}/{d['production_downtime_id']}", {"ended_at": text(now)}
    d = h.sup.whole(f"{path}/resolve", end, v=d, other=h.other)
    assert (d["status"], d["ended_at"]) == ("RESOLVED", text(now))
    h.sup.refused(R7.STATE_NOT_ALLOWED, f"{path}/cancel", REASON, v=d)
    d = h.sup.do(STOPS, stop)
    path = f"{STOPS}/{d['production_downtime_id']}/cancel"
    assert h.sup.whole(path, REASON, v=d, other=h.other)["status"] == "CANCELLED"
    assert len(h.sup.get(STOPS)["items"]) == 2 and h.other.get(STOPS)["items"] == []
    assert len(h.pm.get(STOPS, status="CANCELLED", line_id=str(h.line.pk))["items"]) == 1


def test_a_stop_of_an_earlier_day_is_marked(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    at = days_ago(open_shift(h.p)).planned_start_at
    stop = {
        "line_id": str(h.line.pk),
        "station_id": None,
        "activity_id": None,
        "reason_code_id": str(f7.reason("LINE_STOP").pk),
        "machine_downtime_id": None,
        "started_at": text(at),
        "ended_at": text(at + dt.timedelta(minutes=5)),
        "late_reason": WHY,
    }
    h.sup.refused(R7.REVERSAL_WINDOW_CLOSED, STOPS, stop)
    h.pm.refused(R7.REQUIRED, STOPS, {k: v for k, v in stop.items() if k != "late_reason"}, status=400)
    h.pm.do(STOPS, {**stop, "late_reason": 5}, status=400)
    d = h.pm.whole(STOPS, stop)
    assert (d["status"], d["recorded_late"], d["late_reason"]) == ("RESOLVED", True, WHY)
    assert d["recorded_at"] > d["ended_at"] == stop["ended_at"]
    h.pm.refused(R7.STOP_OVERLAPS, STOPS, stop)
    (shown,) = h.sup.get(STOPS)["items"]
    assert shown == d
    now = h.sup.do(
        STOPS, {k: v for k, v in stop.items() if k not in ("started_at", "ended_at", "late_reason")}
    )
    assert (now["recorded_late"], now["late_reason"]) == (False, None)
    # entered wrongly: the production manager voids it, and the list still says everything
    assert d["voided_by"] is d["voided_at"] is d["void_reason"] is None
    path = f"{STOPS}/{d['production_downtime_id']}/void"
    h.sup.refused(R7.REVERSAL_WINDOW_CLOSED, path, REASON, v=d)
    h.other.do(path, REASON, v=d, status=404)
    h.pm.do(path, {}, v=d, status=400)
    gone = h.pm.whole(path, REASON, v=d, other=h.other)
    assert (gone["status"], gone["void_reason"]) == ("VOIDED", REASON["reason"])
    assert set(gone["voided_by"]) == {"user_id", "display_name"} and gone["voided_at"]
    same = ("started_at", "ended_at", "late_reason", "reason_code_id", "recorded_by", "recorded_at")
    assert {k: gone[k] for k in same} == {k: d[k] for k in same}
    h.pm.refused(R7.STATE_NOT_ALLOWED, path, REASON, v=gone)
    assert (
        h.sup.get(STOPS, status="VOIDED")["items"]
        == h.sup.get(STOPS, recorded_late="true")["items"]
        == [gone]
    )
    assert h.sup.get(STOPS, recorded_late="false")["items"] == [now]
    assert h.pm.do(STOPS, stop)["status"] == "RESOLVED"


def test_a_late_stop_says_when_it_counts_for_nobody(doubles: Doubles) -> None:
    """REV-2103: Maintenance released its machine before the stop began; the list says so, one query for
    all."""
    h = Hall(CHAIN)
    at = days_ago(open_shift(h.p)).planned_start_at
    needs = f7.reason("LINE_STOP", needs_machine=True, outside_operator_control=True)
    broken = Downtime.objects.create(
        machine=f5.machine(user(), home_line=h.line),
        kind="BREAKDOWN",
        reason_text=WHY,
        start_at=at,
        recorded_by=user(),
    )

    def late(start: int, **over: Any) -> Any:
        times = [text(at + dt.timedelta(minutes=start + x)) for x in (0, 5)]
        stop: dict[str, Any] = {"line_id": str(h.line.pk), "reason_code_id": str(f7.reason("LINE_STOP").pk)}
        stop |= dict.fromkeys(("station_id", "activity_id", "machine_downtime_id"))
        stop |= {"started_at": times[0], "ended_at": times[1], "late_reason": WHY}
        return h.pm.do(STOPS, {**stop, **over})

    named = {"reason_code_id": str(needs.pk), "machine_downtime_id": str(broken.pk)}
    early, mine, plain = late(0, **named), late(30, **named), late(60)
    assert early["counts_for_people"] is mine["counts_for_people"] is plain["counts_for_people"] is True
    with as_owner():
        Downtime.objects.filter(pk=broken.pk).update(
            status="RELEASED", actual_recovery_at=at + dt.timedelta(minutes=20), released_by=user()
        )
    with CaptureQueriesContext(connection) as seen:
        rows = {x["production_downtime_id"]: x for x in h.pm.get(STOPS)["items"]}
    assert [rows[x["production_downtime_id"]]["counts_for_people"] for x in (early, mine, plain)] == [
        True,
        False,
        True,
    ]
    assert sum('FROM "maintenance_downtime"' in q["sql"] for q in seen.captured_queries) == 0  # joined


def test_a_reason_is_proposed_by_one_and_approved_by_another(doubles: Doubles) -> None:
    h = Hall(CHAIN)
    new = {
        "kind": "LINE_STOP",
        "code": "SYN-POWER",
        "title_fa": "علت ساختگی",
        "outside_operator_control": True,
        "needs_machine": False,
    }
    r = h.sup.whole(REASONS, new)
    assert r["status"] == "PROPOSED"
    h.sup.refused(R7.CODE_ALREADY_USED, REASONS, new)
    path = f"{REASONS}/{r['reason_code_id']}"
    h.sup.do(f"{path}/approve", v=r, status=403)
    r = h.pm.whole(f"{path}/approve", v=r)
    assert r["status"] == "ACTIVE"
    r = h.sup.whole(f"{path}/retire", REASON, v=r)
    assert r["status"] == "RETIRED"
    h.pm.refused(R7.STATE_NOT_ALLOWED, f"{path}/approve", v=r)
    own = h.pm.do(REASONS, {**new, "code": "SYN-OWN"})
    h.pm.refused(R7.APPROVER_IS_REQUESTER, f"{REASONS}/{own['reason_code_id']}/approve", v=own, status=403)
    items = h.op.get(REASONS, kind="LINE_STOP")["items"]
    ours = [x for x in items if x["decision_id"] is None]
    assert [x["code"] for x in ours] == ["SYN-OWN", "SYN-POWER"] and all(x["proposed_by"] for x in ours)
    decided = [x for x in items if x["decision_id"] == "DEC-119"]  # the six of the employer (F-3)
    assert len(decided) == len(items) - 2 == 6
    assert {(x["proposed_by"], x["status"]) for x in decided} == {(None, "ACTIVE")}
    # the answer of 2026-12-30: only a quality problem is the operator's own
    assert [x["title_fa"] for x in decided if x["outside_operator_control"] is not True] == ["مشکل کیفیت"]
    five = [x for x in h.op.get(REASONS, kind="PAUSE")["items"] if x["decision_id"]]
    assert len(five) == 5 and {x["outside_operator_control"] for x in five} == {None}  # not asked
    for kind in ("SCRAP", "REWORK", "MATERIAL_WASTE"):  # not answered yet: none
        assert not [x for x in h.op.get(REASONS, kind=kind)["items"] if x["decision_id"]]
    given = {**new, "code": "SYN-OPEN", "outside_operator_control": None}
    h.pm.do(REASONS, given, status=400)  # only a decision may leave it open


def test_stations_of_a_line(doubles: Doubles) -> None:
    h = Hall(CHAIN)
    new = {
        "line_id": str(h.line.pk),
        "code": "SYN-1",
        "title_fa": "ایستگاه ساختگی",
        "operation_template_ids": [],
    }
    h.sup.do(STATIONS, new, status=403)
    s = h.pm.whole(STATIONS, new)
    h.pm.refused(R7.CODE_ALREADY_USED, STATIONS, new)
    path = f"{STATIONS}/{s['station_id']}"
    s = h.pm.whole(path, {"status": "INACTIVE", "title_fa": "نام تازه"}, v=s, method="patch")
    assert (s["status"], s["title_fa"], s["code"]) == ("INACTIVE", "نام تازه", "SYN-1")
    for same in ({}, {"title_fa": s["title_fa"]}, {"status": "INACTIVE"}):  # REV-1026
        with nothing_changes():
            assert h.pm.do(path, same, v=s, method="patch") == s
    assert h.sup.get(STATIONS, line_id=str(h.line.pk))["items"] == [s]
    assert h.other.get(STATIONS)["items"] == []


# =============================================================================================== boards
def test_the_terminal_shows_own_work_and_what_is_ready(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    path = "/production/terminal/my-work"
    out = h.op.get(path)
    (item,) = out["items"]
    assert item["batch_operation_id"] == str(h.p.op("cut").pk) and item["running_activity_id"] is None
    assert (item["done_qty"], item["remaining_qty"], item["start_blockers"]) == (0, 6, [])
    assert out["offline_capture_allowed"] is False and out["truncated"] is False
    a = h.start("cut")
    h.make(a, 4)
    first = h.op.get(path)["items"][0]
    assert (first["running_activity_id"], first["done_qty"], first["remaining_qty"]) == (
        a["activity_id"],
        4,
        2,
    )
    assert Person(h.p.person(h.other_line)[0]).get(path)["items"] == []
    assert h.sup.get(path)["items"] == []  # not in the list of people


def test_the_line_board_and_the_cutting_board(doubles: Doubles) -> None:
    h = Hall(LINE).running(4)
    h.make(h.start("cut"), 3)
    out = h.sup.get("/production/line-board")
    rows = {x["opc_operation_id"]: x for x in out["items"]}
    assert set(rows) == {str(h.p.ops[x].pk) for x in ("cut", "paint", "stamp")}
    cut = rows[str(h.p.ops["cut"].pk)]
    assert (cut["out_qty"], cut["wip_ready_qty"], cut["open_downtime_count"]) == (3, 1, 0)
    for x in out["items"]:
        assert (x["standard_state"], x["earned_standard_person_min"]) == ("NOT_DECIDED", None)
    for x in out["items"]:
        op = m.BatchOperation.objects.get(pk=x["batch_operation_id"])
        assert (x["operation_title_fa"], x["batch_no"]) == (op.opc_operation.title_fa, op.work_batch.batch_no)
        assert x["serial_number"] == h.p.serial.serial_number and x["line_code"] == h.line.code
    (empty,) = h.other.get("/production/line-board")["items"]
    assert (empty["line_id"], empty["work_batch_id"]) == (str(h.other_line.pk), None)
    assert h.other.get("/production/line-board", line_id=str(h.line.pk))["items"] == []
    m.ProductionDowntime.objects.create(
        line=h.line, reason_code=f7.reason("LINE_STOP"), started_at=db_now(), recorded_by_id=h.p.sup.user_id
    )
    board = h.pm.get("/production/line-board", line_id=str(h.line.pk))["items"]
    assert {x["open_downtime_count"] for x in board} == {1}

    cutting = h.sup.get("/production/cutting-board")
    (row,) = cutting["items"]
    assert (row["complete_sets_qty"], row["planned_qty"], row["transferred_qty"]) == (3, 4, 0)
    assert row["limiting_bom_node_id"] is None and row["start_blockers"] == [] and cutting["as_of"]
    assert h.other.get("/production/cutting-board")["items"] == []
    assert len(h.pm.get("/production/cutting-board", line_id=str(h.line.pk))["items"]) == 1


# ================================================================================ maintenance and devices
def test_maintenance_orders_and_instruments_are_read(doubles: Doubles) -> None:
    h, by = Hall(CHAIN), user()
    officer = h.person("maintenance_officer")
    machine = f5.machine(by, home_line=h.line)
    order = m.MaintenanceOrder.objects.create(
        order_no="SYN-MO", machine=machine, kind="REPAIR", description=WHY, opened_by=by
    )
    m.SparePartNeed.objects.create(maintenance_order=order, description="ساختگی", qty="2.5", uom=f4.uom())
    path = f"/maintenance/orders/{order.pk}"
    out = officer.get(path)
    assert (out["order_no"], out["spare_parts"][0]["qty"], out["status"]) == ("SYN-MO", "2.5", "OPEN")
    assert officer.get("/maintenance/orders", machine_id=str(machine.pk))["items"] == [out]
    assert h.sup.get(path) == out
    h.other.get(path, 404)
    assert h.other.get("/maintenance/orders")["items"] == []

    day = today()
    kept: dict[str, list[tuple[str, int | None]]] = {
        "SYN-NEW": [],
        "SYN-OK": [("PASS", 30)],
        "SYN-OLD": [("PASS", -1)],
        "SYN-BAD": [("PASS", 30), ("FAIL", None)],
    }
    for no, results in kept.items():
        tool = m.MeasuringInstrument.objects.create(instrument_no=no, title_fa="ساختگی")
        for i, (result, days) in enumerate(results):
            m.CalibrationRecord.objects.create(
                instrument=tool,
                calibrated_on=day - dt.timedelta(days=9 - i),
                result=result,
                valid_until=None if days is None else day + dt.timedelta(days=days),
                recorded_by=by,
            )
    page = officer.get("/maintenance/instruments")
    states = {x["instrument_no"]: x for x in page["items"]}
    # one read is enough to count what has no certificate, and "today" is that of the server
    assert {no: x["certificate_state"] for no, x in states.items()} == {
        "SYN-NEW": None,
        **dict.fromkeys(("SYN-OK", "SYN-OLD", "SYN-BAD"), "NONE"),
    }
    now = db_now()
    for path in ("/maintenance/instruments", "/maintenance/orders"):
        read = dt.datetime.fromisoformat(officer.get(path)["as_of"])
        assert now <= read <= db_now(), path
    assert {no: x["calibration_state"] for no, x in states.items()} == {
        "SYN-NEW": "NEVER_CALIBRATED",
        "SYN-OK": "VALID",
        "SYN-OLD": "EXPIRED",
        "SYN-BAD": "FAILED",
    }
    assert (
        states["SYN-BAD"]["calibration_valid_until"] is states["SYN-NEW"]["calibration_valid_until"] is None
    )
    assert states["SYN-OK"]["calibration_valid_until"] == (day + dt.timedelta(days=30)).isoformat()
    failed = officer.get("/maintenance/instruments", calibration_state="FAILED")["items"]
    assert [x["instrument_no"] for x in failed] == ["SYN-BAD"]


def test_the_maintenance_officer_works_over_http(doubles: Doubles) -> None:
    """DEC-124 (a): the six writes of page 51; Quality reads the instruments and writes nothing."""
    h, by, orders, tools = Hall(CHAIN), user(), "/maintenance/orders", "/maintenance/instruments"
    officer, quality = h.person("maintenance_officer"), h.person("qa_inspector")
    unit = {"scope_kind": "ORG_UNIT", "scope_unit": h.other_line.org_unit}
    elsewhere = Person(with_role("maintenance_officer", **unit)[1])
    machine = f5.machine(by, home_line=h.line)
    want = {
        "machine_id": str(machine.pk),
        "kind": "REPAIR",
        "machine_downtime_id": None,
        "due_on": None,
        "description": WHY,
    }
    o = officer.whole(orders, want, other=elsewhere)
    kept = m.MaintenanceOrder.objects.get(pk=o["maintenance_order_id"])
    assert dt.datetime.fromisoformat(o["opened_at"]) == kept.created_at
    assert (o["result_note"], o["cancellation_reason"], o["closed_at"]) == (None, None, None)
    part = {"material_id": None, "description": "ساختگی", "qty": "2.5", "uom": f4.uom().pk}
    path = f"{orders}/{o['maintenance_order_id']}"
    more = officer.whole(f"{path}/spare-part-needs", part, other=elsewhere)
    assert [x["qty"] for x in more["spare_parts"]] == ["2.5"] and more["row_version"] > o["row_version"]
    assert officer.get(orders, status="OPEN")["items"] == [more] == h.sup.get(orders)["items"]
    done = officer.whole(f"{path}/complete", {"result_note": WHY}, v=more, other=elsewhere)
    assert (
        done["status"] == "DONE" and done["closed_at"] and officer.get(orders, status="OPEN")["items"] == []
    )
    assert (done["result_note"], done["cancellation_reason"]) == (WHY, None)
    assert done["opened_at"] == o["opened_at"]
    officer.refused(R7.STATE_NOT_ALLOWED, f"{path}/spare-part-needs", part)
    second = officer.do(orders, want)
    gone = officer.whole(
        f"{orders}/{second['maintenance_order_id']}/cancel", {"reason": WHY}, v=second, other=elsewhere
    )
    assert gone["status"] == "CANCELLED"
    assert (gone["result_note"], gone["cancellation_reason"]) == (None, WHY)
    assert officer.get(orders, status="CANCELLED")["items"] == [gone]
    officer.refused(R7.INVALID, orders, {**want, "due_on": "2020-01-01"}, status=400)

    i = officer.whole(tools, {"instrument_no": "SYN-1", "title_fa": "ساختگی"}, other=elsewhere)
    assert (i["calibration_state"], i["calibration_valid_until"]) == ("NEVER_CALIBRATED", None)
    officer.refused(R7.CODE_ALREADY_USED, tools, {"instrument_no": "SYN-1", "title_fa": "ساختگی"})
    history = f"{tools}/{i['instrument_id']}/calibrations"
    day = today()
    paper = {
        "calibrated_on": day.isoformat(),
        "valid_until": (day + dt.timedelta(days=9)).isoformat(),
        "certificate_document_revision_id": None,
        "result": "PASS",
    }
    officer.refused(R7.INVALID, history, {**paper, "valid_until": None}, status=400)
    record = officer.whole(history, paper, other=elsewhere)
    for who in (officer, quality):
        assert who.get(history)["items"] == [record]
        assert who.get(tools, calibration_state="VALID")["items"][0]["instrument_id"] == i["instrument_id"]
    elsewhere.get(history, 404)
    h.sup.get(history, 403)
    for where, data in (
        (orders, want),
        (tools, {"instrument_no": "SYN-2", "title_fa": "x"}),
        (history, paper),
    ):
        quality.do(where, data, status=403)


def test_devices_and_waiting_entries_are_read_and_nothing_is_taken_offline(doubles: Doubles) -> None:
    h, now = Hall(CHAIN).running(6), db_now()
    a = h.start("cut")
    device = m.TerminalDevice.objects.create(device_no="SYN-D1", title_fa="ساختگی", line=h.line)
    (row,) = h.sup.get("/production/terminal-devices")["items"]
    assert (row["device_no"], row["status"]) == ("SYN-D1", "ACTIVE")
    assert h.other.get("/production/terminal-devices")["items"] == []
    with transaction.atomic():  # a conflict and its place in the queue belong together
        event = m.OfflineEvent.objects.create(
            device_event_id=uuid.uuid4(),
            device=device,
            device_seq=1,
            captured_by_id=h.p.operator.user_id,
            kind="OUTPUT",
            activity_id=a["activity_id"],
            payload={"qty": 2},
            payload_hash=ZERO_HASH,
            device_time=now,
            clock_offset_seconds=0,
            corrected_time=now,
            result="CONFLICT",
            reason="OUTPUT_EXCEEDS_INPUT",
        )
        m.OfflineConflict.objects.create(offline_event=event)
    path = "/production/offline-conflicts"
    (c,) = h.op.get(path, status="OPEN")["items"]
    assert (c["qty"], c["reason"], c["status"]) == (2, "OUTPUT_EXCEEDS_INPUT", "OPEN")
    assert h.sup.get(path)["items"] == [c]
    assert h.other.get(path)["items"] == Person(h.p.person(h.line)[0]).get(path)["items"] == []

    sync: dict[str, Any] = {
        "device_id": str(device.pk),
        "device_time_now": text(now),
        "events": [
            {
                "device_event_id": str(uuid.uuid4()),
                "device_seq": 2,
                "kind": "OUTPUT",
                "activity_id": a["activity_id"],
                "qty": 1,
                "device_time": text(now),
            }
        ],
    }
    h.op.refused(R7.OFFLINE_NOT_ALLOWED, "/production/offline-syncs", sync)
    assert m.OfflineEvent.objects.count() == 1 and not m.QuantityLedgerEntry.objects.exists()


def test_other_lists_and_boards_cost_the_same_for_many_rows(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(1)
    calendar, why = daily_calendar(), f7.reason("LINE_STOP")
    give_calendar(h.line, calendar)
    paths = (SHIFTS, STOPS, STATIONS, REASONS, "/production/line-board", "/production/batches",
             "/production/cutting-board")  # fmt: skip

    def add(n: int) -> None:
        when = today().isoformat()
        body = {"line_id": str(h.line.pk), "business_date": when, "shift_id": str(calendar.pk)}
        days_ago(m.ShiftInstance.objects.get(pk=h.sup.do(SHIFTS, body)["shift_instance_id"]), n + 1)
        m.ProductionDowntime.objects.create(
            line=h.line, reason_code=why, started_at=db_now(), recorded_by_id=h.p.sup.user_id
        )
        f7.reason("PAUSE")
        station = {"line_id": str(h.line.pk), "code": f"SYN-{n}", "title_fa": "ساختگی"}
        h.pm.do(STATIONS, {**station, "operation_template_ids": []})
        h.p.new_batch(1)

    def cost() -> list[int]:
        out = []
        for path in paths:
            h.sup.get(path)
            with CaptureQueriesContext(connection) as q:
                h.sup.get(path)
            out.append(len(q))
        return out

    add(0)
    few = cost()
    for n in (1, 2, 3):
        add(n)
    assert cost() == few and max(few) <= 45, few


def test_the_hall_board_names_no_person_and_no_order(doubles: Doubles) -> None:
    """DEC-121 (a)."""
    h, path = Hall(CHAIN).running(6), "/production/public-board"
    code = h.line.code

    def line(who: Person = h.pm) -> dict[str, Any]:
        out: dict[str, Any] = next(x for x in who.get(path)["lines"] if x["line_code"] == code)
        return out

    empty = h.pm.get(path)
    assert set(empty) == {"business_date", "shift_title_fa", "shift_start_at", "shift_end_at", "lines",
                          "as_of", "truncated"}  # fmt: skip
    assert (empty["shift_start_at"], empty["shift_end_at"]) == (None, None)
    assert h.pm.last["Cache-Control"] == "no-store"
    assert line() == {
        "line_code": code,
        "line_title_fa": h.line.title_fa,
        "state": "NO_SHIFT",
        "achievement_percent": None,
        "achievement_state": "NOT_DECIDED",
        "alert_codes": [],
    }
    shift = open_shift(h.p)
    assert line()["state"] == "RUNNING" and h.pm.get(path)["shift_title_fa"] == shift.shift.title_fa
    on = h.pm.get(path)  # REV-1064: the page needs no second read for the end of the shift
    assert on["shift_start_at"] == text(shift.planned_start_at)
    assert on["shift_end_at"] == text(shift.planned_end_at)
    stop = {
        "line_id": str(h.line.pk),
        "station_id": None,
        "activity_id": None,
        "reason_code_id": str(f7.reason("LINE_STOP").pk),
        "machine_downtime_id": None,
        "started_at": text(db_now()),
    }
    a = h.start("cut")
    d = h.sup.do(STOPS, {**stop, "activity_id": a["activity_id"]})
    assert (line()["state"], line()["alert_codes"]) == ("RUNNING", ["STOP_OPEN"])
    broken = Downtime.objects.create(
        machine=f5.machine(user(), home_line=h.line),
        kind="BREAKDOWN",
        reason_text=WHY,
        start_at=db_now(),
        recorded_by=user(),
    )
    h.sup.do(STOPS, {**stop, "machine_downtime_id": str(broken.pk)})  # REV-1041: the line itself runs
    assert (line()["state"], line()["alert_codes"]) == ("RUNNING", ["STOP_OPEN", "MACHINE_DOWN"])
    h.sup.do(STOPS, stop)
    assert line(h.sup)["state"] == "STOPPED"
    whole = json.dumps(h.pm.get(path))
    for hidden in (
        h.p.serial.serial_number,
        h.p.member.display_label,
        h.p.batch().batch_no,
        d["recorded_by"],
    ):
        assert str(hidden) not in whole
    assert code not in {x["line_code"] for x in h.other.get(path)["lines"]}  # a supervisor: his lines
    for role in ("operator_terminal", "qa_inspector", "management_viewer", "owner_admin"):
        h.person(role).get(path, 403)


# ============================================================================================ rework of 07.5
def test_now_is_the_clock_of_the_server(doubles: Doubles) -> None:
    """REV-1053: a device never sends its own time for a stop that begins or ends now."""
    h = Hall(CHAIN).running(6)
    open_shift(h.p)
    body = {"line_id": str(h.line.pk), "station_id": None, "activity_id": None,
            "reason_code_id": str(f7.reason("LINE_STOP").pk), "machine_downtime_id": None}  # fmt: skip
    before = db_now()
    d = h.sup.whole(STOPS, body, other=h.other)
    assert text(before) <= d["started_at"] <= text(db_now())
    done = h.sup.whole(f"{STOPS}/{d['production_downtime_id']}/resolve", {}, v=d, other=h.other)
    assert d["started_at"] < done["ended_at"] <= text(db_now()) and done["status"] == "RESOLVED"
    by_hand = {**body, "started_at": text(before - dt.timedelta(seconds=1))}
    assert h.sup.do(STOPS, by_hand)["started_at"] == by_hand["started_at"]
    h.sup.refused(R7.INVALID, STOPS, {**body, "started_at": text(db_now() + HOUR)}, status=400)


def test_every_waiting_handover_names_its_receiver(doubles: Doubles) -> None:
    """REV-1054: two days wait, with different receivers; each is offered to the right person only."""
    h = Hall(CHAIN).running(6)
    calendar = daily_calendar()
    give_calendar(h.line, calendar)
    day = {"line_id": str(h.line.pk), "business_date": today().isoformat(), "shift_id": str(calendar.pk)}
    ids = []
    for ago in (2, 1):
        s = h.sup.do(SHIFTS, day)
        h.sup.do(f"{SHIFTS}/{s['shift_instance_id']}/handover", {"note": ""}, v=s)
        days_ago(m.ShiftInstance.objects.get(pk=s["shift_instance_id"]), ago)
        ids.append(s["shift_instance_id"])

    def waiting() -> dict[str, Any]:
        rows = h.pm.get(SHIFTS, line_id=day["line_id"], status="HANDOVER_PENDING")["items"]
        return {x["shift_instance_id"]: x["receiver_user_id"] for x in rows}

    me = str(h.sup.caller.user_id)
    assert waiting() == {ids[0]: me, ids[1]: None}  # the next day is not opened yet
    h.pm.do(SHIFTS, day)
    assert waiting() == {ids[0]: me, ids[1]: str(h.pm.caller.user_id)}
    assert h.pm.get(f"{SHIFTS}/{ids[0]}")["receiver_shift_instance_id"] == ids[1]
    old = h.sup.get(f"{SHIFTS}/{ids[0]}")
    given = h.sup.get(f"/production/shift-handovers/{old['handover_id']}")
    at = f"/production/shift-handovers/{old['handover_id']}/accept"
    h.pm.do(at, {"counts": [], "note": ""}, v=given, status=403)
    h.sup.do(at, {"counts": [], "note": ""}, v=given)
    assert list(waiting()) == [ids[1]]
    assert h.sup.get(f"{SHIFTS}/{ids[0]}")["receiver_user_id"] is None
    h.pm.get(SHIFTS, 400, status="NO")


def test_an_absent_supervisor_is_replaced(doubles: Doubles) -> None:
    """DEC-161 (a): from the waiting day to the new name."""
    h = Hall(CHAIN)
    calendar = daily_calendar()
    give_calendar(h.line, calendar)
    away, mate = Person(supervisor(h.line)), Person(supervisor(h.line))
    day = {"line_id": str(h.line.pk), "business_date": today().isoformat(), "shift_id": str(calendar.pk)}
    first = h.sup.do(SHIFTS, day)
    assert (first["opened_by"], first["receiver_shift_instance_id"]) == (str(h.sup.caller.user_id), None)
    given = h.sup.do(f"{SHIFTS}/{first['shift_instance_id']}/handover", {"note": ""}, v=first)
    days_ago(m.ShiftInstance.objects.get())
    s = away.do(SHIFTS, day)
    old = str(away.caller.user_id)
    (row,) = h.pm.get(SHIFTS, line_id=day["line_id"], status="HANDOVER_PENDING")["items"]
    assert (row["receiver_user_id"], row["receiver_shift_instance_id"]) == (old, s["shift_instance_id"])

    path = f"{SHIFTS}/{row['receiver_shift_instance_id']}/supervisor"
    choice = h.pm.get(path)
    assert h.pm.last["ETag"] == f'"{choice["row_version"]}"'
    assert choice["supervisor"]["user_id"] == old and choice["replaced_user_id"] is None
    account = User.objects.get(pk=mate.caller.user_id)
    candidate = {"user_id": str(account.pk), "display_name": account.display_name, "name_mark": None}
    assert choice["candidates"] == [candidate]
    User.objects.filter(pk=old).update(display_name=account.display_name)  # REV-1964
    assert h.pm.get(path)["candidates"] == [{**candidate, "name_mark": account.username}]
    assert "name_mark" not in h.pm.get(path)["supervisor"]
    (waits,) = choice["waiting_handovers"]
    assert (waits["handover_id"], waits["given_by"]) == (given["handover_id"], str(h.sup.caller.user_id))
    mate.get(path, 403)
    h.other.get(path, 404)
    h.op.get(path, 403)
    h.pm.get(f"{SHIFTS}/{uuid.uuid4()}/supervisor", 404)

    def name(who: Person) -> dict[str, str]:
        return {"supervisor_user_id": str(who.caller.user_id), "reason": WHY}

    mate.do(path, name(mate), v=choice, status=403)
    h.pm.refused(R7.SUPERVISOR_HANDED_OVER, path, name(h.sup), v=choice, status=403)
    h.pm.refused(R7.SUPERVISOR_IS_MANAGER, path, name(h.pm), v=choice, status=403)
    h.pm.refused(R7.SUPERVISOR_NOT_OF_LINE, path, name(h.other), v=choice)
    for wrong in ({**name(mate), "reason": ""}, {"reason": WHY}, {**name(mate), "line_id": day["line_id"]}):
        h.pm.do(path, wrong, v=choice, status=400)
    done = h.pm.whole(path, name(mate), v=choice)
    assert done["supervisor_user_id"] == str(mate.caller.user_id) and done["opened_by"] == old
    assert done["supervisor_replaced_at"] is not None and WHY not in json.dumps(done, ensure_ascii=False)
    choice = h.pm.get(path)
    assert (choice["replaced_user_id"], choice["replace_reason"]) == (old, WHY)
    assert choice["replaced_by"] == str(h.pm.caller.user_id)

    at = f"/production/shift-handovers/{given['handover_id']}"
    for who in (away, h.pm):
        who.do(f"{at}/accept", {"counts": [], "note": ""}, v=given, status=403)
    assert mate.do(f"{at}/accept", {"counts": [], "note": ""}, v=given)["status"] == "ACCEPTED"
    h.pm.refused(R7.NO_HANDOVER_WAITS, path, name(away), v=h.pm.get(path))


def test_a_finished_batch_is_found_by_its_serial(doubles: Doubles) -> None:
    """REV-1059: the wrong last count of a finished batch stays correctable (DEC-117 (a))."""
    h, path = Hall(CHAIN).running(6), "/production/batches"
    serial = h.p.serial.serial_number
    found = h.pm.get(path, serial_number=serial[-6:])["items"]
    assert [(x["work_batch_id"], x["serial_number"]) for x in found] == [(str(h.p.batch().pk), serial)]
    assert h.pm.get(path, serial_number="999999999")["items"] == []
    assert h.other.get(path, serial_number=serial)["items"] == []
    for bad in ("12", "12a4", "۱۲۳۴", "1" * 15):
        h.pm.get(path, 400, serial_number=bad)
