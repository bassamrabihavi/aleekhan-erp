"""07.4 over HTTP: work at the stations, rework, Quality hand-over, replacement, transfers, and one order from
its release to its receipt (synthetic data, test doubles for the other phases)."""

from __future__ import annotations

import uuid
from dataclasses import replace
from typing import Any

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.authz.policy import Caller
from platform_core.identity.models import User
from platform_core.production import interfaces, ports
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.production.start import Hold
from platform_core.workforce.models import WorkforceMember

from .phase07_api import WHY, Hall, Person
from .phase07_calendar import daily_calendar, give_calendar
from .phase07_floor import Doubles, days_ago, doubles, key, new_line
from .test_api_phase07_orders import pairs
from .test_phase07_floor_services import CHAIN, open_shift
from .test_phase07_guards import LINE
from .test_phase07_own_line import lend
from .test_phase07_shifts import today
from .test_phase07_walk import dispose

__all__ = ["doubles"]
pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
REASON = {"reason": WHY}
ACT = "/production/activities"
MY_WORK = "/production/terminal/my-work"


def of(a: dict[str, Any], verb: str) -> str:
    return f"{ACT}/{a['activity_id']}/{verb}"


def test_an_activity_from_start_to_close(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    start = f"{h.operation('cut')}/activities"
    me = {"member_ids": [str(h.p.member.pk)]}
    a = h.op.whole(start, me, other=h.other)
    assert (a["state"], a["warnings"]) == ("RUNNING", ["PLAN_NOT_COMMITTED"])
    assert [x["member_id"] for x in a["participants"]] == [str(h.p.member.pk)]
    h.op.refused(R7.OUTPUT_EXCEEDS_INPUT, f"{h.operation('pack')}/activities", {"member_ids": []})
    doubles.hold = Hold.ON_HOLD
    h.op.refused(R7.BATCH_ON_QUALITY_HOLD, start, {"member_ids": []})
    doubles.hold = Hold.CLEAR

    pause = {"reason_code_id": str(h.p.reasons["PAUSE"].pk)}
    h.op.refused(R7.STATE_NOT_ALLOWED, of(a, "resume"), v=a)
    h.op.refused(R7.REASON_CODE_NOT_ACTIVE, of(a, "pause"), {"reason_code_id": str(uuid.uuid4())}, v=a)
    a = h.op.whole(of(a, "pause"), pause, v=a, other=h.other)
    assert a["state"] == "PAUSED" and a["participants"][0]["to_at"] is not None
    a = h.op.whole(of(a, "resume"), v=a, other=h.other)
    a = h.op.whole(of(a, "close"), v=a, other=h.other)
    assert a["state"] == "CLOSED" and a["closed_at"]
    h.op.refused(R7.STATE_NOT_ALLOWED, of(a, "close"), v=a)


def test_a_helper_of_another_line_is_found_and_checked_before_the_start(
    doubles: Doubles, caplog: pytest.LogCaptureFixture
) -> None:
    """DEC-160: what the supervisor reads before he starts for somebody else."""
    h = Hall(CHAIN).running(6)
    guest, member = h.p.person(h.other_line, display_label="SYN کمکی خط دیگر")
    path, needs = f"/production/lines/{h.line.pk}/helpers", f"{h.operation('cut')}/start-needs"
    with caplog.at_level("INFO", logger="aleekhan.access"):
        out = h.sup.get(path, q="كمكي")
    row = {
        "member_id": str(member.pk),
        "display_label": "SYN کمکی خط دیگر",
        "home_line_id": str(h.other_line.pk),
        "home_line_title_fa": h.other_line.title_fa,
        "busy": False,
        "name_mark": None,
    }
    assert out == {"items": [row], "truncated": False} and h.sup.last["Cache-Control"] == "no-store"
    (told,) = [r for r in caplog.records if r.name == "aleekhan.access"]
    assert told.__dict__["path"].endswith(path) and "كمكي" not in str(told.__dict__)

    n = h.sup.get(needs, member_ids=f"{member.pk},{h.p.member.pk}")
    assert n["people"] == [{"member_id": str(x), "skill_approved": True} for x in (member.pk, h.p.member.pk)]
    assert (n["skill_needed"], n["machine_classes"]) == (False, [])
    for who, status in ((h.other, 404), (h.op, 404), (Person(guest), 404), (h.pm, 403)):
        who.get(path, status, q="كمكي")
        who.get(needs, status)
    h.sup.get(path, 400)
    h.sup.get(path, 400, q="ک")
    h.sup.get(path, 400, q="a\x00b")  # REV-1942
    assert h.sup.last.json()["errors"][0] == {"field": "q", "code": "INVALID"}
    twin, _ = h.p.person(h.line, display_label="SYN کمکی خط دیگر")  # of the own line, so not in the answer
    marked = {**row, "name_mark": User.objects.get(pk=guest.user_id).username}
    assert h.sup.get(path, q="کمکی")["items"] == [marked]
    WorkforceMember.objects.filter(user_id=twin.user_id).update(status="INACTIVE")
    User.objects.filter(pk=twin.user_id).update(status="DISABLED")
    for bad in ("x", f"{member.pk},", f"{member.pk},{member.pk}", str(uuid.uuid4())):
        h.sup.get(needs, 400, member_ids=bad)
    h.sup.get(needs, 400, rework_order_id=str(uuid.uuid4()))
    a = h.sup.do(f"{h.operation('cut')}/activities", {"member_ids": [str(member.pk)]})
    assert h.sup.get(path, q="کمکی")["items"] == [{**row, "busy": True}]
    h.sup.do(of(a, "close"), v=a)


def test_people_are_seen_on_the_own_line_or_only_as_oneself(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    colleague, member = h.p.person(h.line)
    mate = Person(colleague)
    a = h.sup.do(f"{h.operation('cut')}/activities", {"member_ids": [str(h.p.member.pk)]})
    b = mate.do(f"{h.operation('cut')}/activities", {"member_ids": []})
    assert {x["activity_id"] for x in h.sup.get(ACT)["items"]} == {a["activity_id"], b["activity_id"]}
    assert [x["activity_id"] for x in mate.get(ACT)["items"]] == [b["activity_id"]]
    mate.do(of(a, "close"), v=a, status=404)
    assert h.other.get(ACT)["items"] == []
    assert len(h.sup.get(ACT, line_id=str(h.line.pk), state="RUNNING")["items"]) == 2
    # several people on one work: the colleague sees himself only
    m.ActivityParticipant.objects.create(
        activity_id=a["activity_id"],
        member=member,
        from_at=m.ActivityParticipant.objects.first().from_at,  # type: ignore[union-attr]
    )
    both = {x["activity_id"]: x["participants"] for x in mate.get(ACT)["items"]}[a["activity_id"]]
    assert [x["member_id"] for x in both] == [str(member.pk)]
    whole = {x["activity_id"]: x["participants"] for x in h.sup.get(ACT)["items"]}[a["activity_id"]]
    assert len(whole) == 2


def test_good_units_scrap_and_undo(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    a = h.start("cut")
    r = h.op.whole(of(a, "outputs"), {"good_qty": 4}, other=h.other)
    (entry,), op = r["entries"], r["batch_operation"]
    assert (entry["kind"], entry["qty"], entry["to_bucket"], op["out_qty"]) == ("OUTPUT", 4, "GOOD", 4)
    h.op.refused(R7.OUTPUT_EXCEEDS_INPUT, of(a, "outputs"), {"good_qty": 3})
    for bad in (0, -1, 1.5, "2"):
        assert h.op.do(of(a, "outputs"), {"good_qty": bad}, status=400)["code"] == "VALIDATION_FAILED"

    lost = {"qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)}
    r = h.op.whole(of(a, "scraps"), lost, other=h.other)
    assert (r["batch_operation"]["scrap_qty"], r["entries"][0]["from_bucket"]) == (1, None)
    r = h.op.do(of(a, "scraps"), {**lost, "from_good": True})
    assert (r["batch_operation"]["out_qty"], r["entries"][0]["from_bucket"]) == (3, "GOOD")
    h.op.refused(R7.REASON_CODE_NOT_ACTIVE, of(a, "scraps"), {**lost, "reason_code_id": str(uuid.uuid4())})

    back = f"/production/ledger-entries/{r['entries'][0]['entry_id']}/reverse"
    h.op.refused(R7.REVERSAL_WINDOW_CLOSED, back, REASON, v=op)  # no shift is open
    open_shift(h.p)
    assert h.op.do(back, REASON, v=op["row_version"] + 50, status=412)["code"] == "VERSION_CONFLICT"
    h.other.do(back, REASON, v=1, status=404)
    out = h.op.whole(back, REASON, v=r["batch_operation"])
    assert out["entries"][0]["kind"] == "REVERSAL" and out["batch_operation"]["out_qty"] == 4
    h.op.refused(R7.ALREADY_REVERSED, back, REASON, v=out["batch_operation"])
    ledger = f"{h.batch()}/ledger-entries"
    rows = h.sup.get(ledger)["items"]
    assert [x["kind"] for x in rows] == ["REVERSAL", "SCRAP", "SCRAP", "OUTPUT"]
    page = h.sup.get(ledger, page_size=3)
    assert len(page["items"]) == 3
    rest = h.sup.get(ledger, page_size=3, cursor=page["page"]["next_cursor"])
    assert page["items"] + rest["items"] == rows
    h.other.get(ledger, 404)
    h.op.get(ledger, 403)


def test_rework_at_the_station(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    a = h.start("cut")
    h.make(a, 3)
    give = {"qty": 2, "reason_code_id": str(h.p.reasons["REWORK"].pk)}
    w = h.op.whole(of(a, "station-reworks"), give, other=h.other)
    assert (w["origin"], w["qty"], w["state"]) == ("STATION", 2, "OPEN")
    path = f"/production/rework-orders/{w['rework_order_id']}"
    h.op.refused(R7.OUTPUT_EXCEEDS_INPUT, of(a, "station-reworks"), {**give, "qty": 9})
    plan = {"work_operation_ids": [str(h.p.ops["cut"].pk)]}
    w = h.sup.whole(f"{path}/plan", plan, v=w, other=h.other)
    assert w["work_operation_ids"] == plan["work_operation_ids"]
    again = h.op.whole(f"{path}/activities", {"member_ids": []}, other=h.other)
    assert again["pass_kind"] == "REWORK" and again["rework_order_id"] == w["rework_order_id"]
    w = h.sup.get(path)
    assert w["state"] == "IN_PROGRESS" and h.sup.last["ETag"] == f'"{w["row_version"]}"'
    done = {"returned_qty": 1, "scrapped_qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)}
    h.sup.refused(R7.REWORK_EXCEEDS_OPEN, f"{path}/complete", {**done, "returned_qty": 5}, v=w)
    w = h.sup.whole(f"{path}/complete", done, v=w, other=h.other)
    assert (w["state"], w["returned_qty"], w["scrapped_qty"]) == ("DONE", 1, 1)
    batch = str(h.p.batch().pk)
    assert h.sup.get("/production/rework-orders", work_batch_id=batch, state="DONE")["items"] == [w]
    assert h.other.get("/production/rework-orders")["items"] == []
    h.other.get(path, 404)


def test_quality_hand_over_shows_the_decisions(doubles: Doubles) -> None:
    h, qa = Hall(CHAIN).running(6), None
    inspector = h.person("qa_inspector")
    qa = inspector.caller
    h.make(h.start("cut"), 5)
    path = f"{h.operation('gate')}/qc-submissions"
    s = h.sup.whole(path, {"submitted_qty": 5}, other=h.other)
    assert (s["undecided_qty"], s["is_final_gate"], s["origin"], s["row_version"]) == (5, True, "FIRST", 1)
    h.sup.refused(R7.SUBMISSION_EXCEEDS_READY, path, {"submitted_qty": 1})
    pk, d1, d2 = uuid.UUID(s["qc_submission_id"]), uuid.uuid4(), uuid.uuid4()
    dispose(qa, pk, d1, ("RELEASED", "UNDECIDED", 2), ("HOLD", "UNDECIDED", 2))
    dispose(qa, pk, d2, ("REWORK", "HELD", 1))
    one = f"/production/qc-submissions/{pk}"
    s = inspector.get(one)
    amounts = [s[f"{k}_qty"] for k in ("undecided", "released", "rework", "scrap", "held")]
    assert amounts == [1, 2, 1, 0, 1] and s["row_version"] == 3 and len(s["dispositions"]) == 3
    with transaction.atomic():
        interfaces.reverse_quality_disposition(
            qa, disposition_id=d2, reversal_id=uuid.uuid4(), reason=WHY, idempotency_key=key()
        )
    s = inspector.get(one)
    assert (s["held_qty"], s["rework_qty"], s["row_version"]) == (2, 0, 4)
    assert [bool(d["reversal_id"]) for d in s["dispositions"]] == [False, False, True]
    assert inspector.get("/production/qc-submissions", work_batch_id=str(h.p.batch().pk))["items"] == [s]
    h.other.get(one, 404)
    assert h.other.get("/production/qc-submissions")["items"] == []


def test_replacement_of_scrap(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    a = h.start("cut")
    lost = h.op.do(of(a, "scraps"), {"qty": 2, "reason_code_id": str(h.p.reasons["SCRAP"].pk)})
    ask = {"scrap_entry_ids": [lost["entries"][0]["entry_id"]], "qty": 1, "needs_material": False, **REASON}
    path = f"{h.batch()}/replacement-requests"
    r = h.sup.whole(path, ask, other=h.other)
    assert (r["status"], r["allowances"]) == ("REQUESTED", [])
    h.sup.refused(R7.REPLACEMENT_EXCEEDS_SCRAP, path, {**ask, "qty": 9})
    at = f"/production/replacement-requests/{r['replacement_request_id']}"
    h.sup.do(f"{at}/approve", REASON, v=r, status=403)
    r = h.pm.whole(f"{at}/approve", REASON, v=r)
    assert r["status"] == "APPROVED" and [x["qty"] for x in r["allowances"]] == [1]
    r = h.pm.whole(f"{at}/cancel", REASON, v=r)
    assert r["status"] == "CANCELLED"
    h.pm.refused(R7.STATE_NOT_ALLOWED, f"{at}/reject", REASON, v=r)
    second = h.sup.do(path, ask)
    at = f"/production/replacement-requests/{second['replacement_request_id']}"
    assert h.pm.whole(f"{at}/reject", REASON, v=second)["status"] == "REJECTED"
    assert len(h.sup.get("/production/replacement-requests")["items"]) == 2
    assert h.other.get("/production/replacement-requests")["items"] == []


def test_handing_over_to_another_line(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    b = h.pm.get(h.batch())
    move = {
        "line_id": str(h.other_line.pk),
        "batch_operation_ids": [str(h.p.op(x).pk) for x in ("gate", "pack")],
    }
    b = h.pm.whole(f"{h.batch()}/assign-line", move, v=b)
    h.make(h.start("cut"), 4)
    path = f"{h.batch()}/transfers"
    third = Person(h.p.person(h.line)[0])
    third.do(path, {"to_line_id": str(h.other_line.pk), "qty": 1}, status=403)
    t = h.sup.whole(path, {"to_line_id": str(h.other_line.pk), "qty": 3})
    assert (t["status"], t["proposed_qty"], t["received_qty"]) == ("PROPOSED", 3, None)
    h.sup.refused(R7.COMPLETE_SETS_EXCEEDED, path, {"to_line_id": str(h.other_line.pk), "qty": 9})
    at = f"/production/batch-transfers/{t['batch_transfer_id']}"
    h.sup.do(f"{at}/receive", {"received_qty": 3}, v=t, status=404)  # not his line
    gate = f"{h.operation('gate')}/qc-submissions"
    h.other.refused(R7.TRANSFER_NOT_RECEIVED, gate, {"submitted_qty": 1})
    t = h.other.whole(f"{at}/receive", {"received_qty": 3}, v=t)
    assert t["status"] == "ACCEPTED"
    h.sup.refused(R7.STATE_NOT_ALLOWED, f"{at}/withdraw", REASON, v=t)
    h.other.do(gate, {"submitted_qty": 3})
    t = h.sup.do(path, {"to_line_id": str(h.other_line.pk), "qty": 1})
    at = f"/production/batch-transfers/{t['batch_transfer_id']}"
    assert h.sup.whole(f"{at}/withdraw", REASON, v=t, other=h.other)["status"] == "WITHDRAWN"
    for who in (h.sup, h.other, h.pm):
        assert len(who.get("/production/batch-transfers")["items"]) == 2


def test_a_wrong_count_goes_back_and_is_counted_again(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    move = {
        "line_id": str(h.other_line.pk),
        "batch_operation_ids": [str(h.p.op(x).pk) for x in ("gate", "pack")],
    }
    h.pm.do(f"{h.batch()}/assign-line", move, v=h.pm.get(h.batch()))
    h.make(h.start("cut"), 5)
    open_shift(h.p, h.other_line)
    path, all_of = f"{h.batch()}/transfers", "/production/batch-transfers"
    t = h.sup.do(path, {"to_line_id": str(h.other_line.pk), "qty": 5})
    assert (t["corrected_by"], t["received_at"], t["recount_of"]) == (None, None, None)
    at = f"{all_of}/{t['batch_transfer_id']}"
    t = h.other.do(f"{at}/receive", {"received_qty": 5}, v=t)
    assert (t["corrected_by"], t["batch_no"]) == ("LINE", h.p.batch().batch_no)
    assert (t["from_line_title_fa"], t["to_line_title_fa"]) == (h.line.title_fa, h.other_line.title_fa)
    h.other.do(f"{h.operation('gate')}/qc-submissions", {"submitted_qty": 2})
    back = f"{at}/send-back"
    h.pm.refused(R7.REVERSAL_WINDOW_CLOSED, back, REASON, v=t)
    h.op.do(back, REASON, v=t, status=404)
    h.other.do(back, {"reason": ""}, v=t, status=400)
    t = h.other.whole(back, REASON, v=t, other=h.sup)
    assert (t["status"], t["proposed_qty"], t["received_qty"], t["sent_back_qty"]) == ("SENT_BACK", 5, 5, 3)
    assert (t["send_back_reason"], t["sent_back_by"]) == (REASON["reason"], str(h.other.caller.user_id))
    assert (t["recounted_by_transfer_id"], t["corrected_by"]) == (None, None)
    waits = {"line_id": str(h.line.pk), "status": "SENT_BACK"}
    assert [x["batch_transfer_id"] for x in h.sup.get(all_of, 200, **waits)["items"]] == [
        t["batch_transfer_id"]
    ]
    n = h.sup.do(path, {"to_line_id": str(h.other_line.pk), "qty": 2})
    assert n["recount_of"] == t["batch_transfer_id"]
    seen = h.other.get(all_of, line_id=str(h.other_line.pk), status="SENT_BACK")["items"][0]
    assert seen["recounted_by_transfer_id"] == n["batch_transfer_id"]
    h.other.do(f"{all_of}/{n['batch_transfer_id']}/receive", {"received_qty": 2}, v=n)
    assert h.other.get(all_of, line_id=str(new_line().pk))["items"] == []
    h.other.get(all_of, 400, status="GONE")
    h.other.refused(R7.TRANSFER_NOT_RECEIVED, f"{h.operation('gate')}/qc-submissions", {"submitted_qty": 3})
    h.other.do(f"{h.operation('gate')}/qc-submissions", {"submitted_qty": 2})


def test_lists_of_the_floor_cost_the_same_for_many_rows(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    a = h.start("cut")
    give = {"qty": 1, "reason_code_id": str(h.p.reasons["REWORK"].pk)}
    lost = {"qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)}
    qc = f"{h.operation('gate')}/qc-submissions"
    paths = (ACT, f"{h.batch()}/ledger-entries", "/production/rework-orders", "/production/qc-submissions",
             "/production/replacement-requests")  # fmt: skip

    def add() -> None:
        h.start("cut")
        h.make(a, 1)
        h.op.do(of(a, "station-reworks"), give)
        r = h.op.do(of(a, "scraps"), lost)
        ask = {"scrap_entry_ids": [r["entries"][0]["entry_id"]], "qty": 1, "needs_material": False, **REASON}
        h.sup.do(f"{h.batch()}/replacement-requests", ask)
        h.sup.do(qc, {"submitted_qty": 1})

    def cost() -> list[int]:
        out = []
        for path in paths:
            h.sup.get(path)
            with CaptureQueriesContext(connection) as q:
                h.sup.get(path)
            out.append(len(q))
        return out

    add()
    few = cost()
    add()
    assert cost() == few and max(few) <= 40, few


def test_from_release_to_receipt_over_http(doubles: Doubles) -> None:
    """What has an operation goes through HTTP. The decisions of Quality and the receipts of the store have
    none in this phase: they come through the services, as PHASE_08 and PHASE_09 will call them."""
    h = Hall(CHAIN)
    qa, store = h.person("qa_inspector"), h.person("warehouse_officer")
    calendar = daily_calendar()
    give_calendar(h.line, calendar)

    def day() -> dict[str, Any]:
        when = today().isoformat()
        body = {"line_id": str(h.line.pk), "business_date": when, "shift_id": str(calendar.pk)}
        out: dict[str, Any] = h.sup.do("/production/shifts", body)
        return out

    o = h.pm.do("/production/work-orders", {"serial_id": str(h.p.serial.pk)})
    order = f"/production/work-orders/{o['work_order_id']}"
    confirmed = pairs(h.pm.get(f"{order}/route-check"))
    o = h.pm.do(f"{order}/release", {"confirmed_separate_pairs": confirmed}, v=o)
    h.p.order = m.WorkOrder.objects.get(pk=o["work_order_id"])
    shift = day()
    b = h.sup.do(f"{order}/batches", {"planned_qty": 6, "line_id": str(h.line.pk)})
    batch = uuid.UUID(b["work_batch_id"])
    a = h.start("cut")
    h.p.serial.refresh_from_db()
    assert h.p.serial.status == "IN_PRODUCTION"
    h.make(a, 5)
    lost = h.op.do(of(a, "scraps"), {"qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)})
    ask = {"scrap_entry_ids": [lost["entries"][0]["entry_id"]], "qty": 1, "needs_material": False, **REASON}
    r = h.sup.do(f"{h.batch()}/replacement-requests", ask)
    h.pm.do(f"/production/replacement-requests/{r['replacement_request_id']}/approve", REASON, v=r)
    h.make(a, 1)
    h.op.do(of(a, "close"), v=a)
    s = h.sup.do(f"{h.operation('gate')}/qc-submissions", {"submitted_qty": 6})
    released = uuid.uuid4()
    dispose(qa.caller, uuid.UUID(s["qc_submission_id"]), released, ("RELEASED", "UNDECIDED", 6))
    a = h.start("pack")
    h.make(a, 6)
    h.op.do(of(a, "close"), v=a)
    b = store.get(h.batch())
    assert (b["finished_qty"], b["receivable_qty"], b["status"]) == (6, 6, "QC_RELEASED")
    h.pm.refused(R7.WORK_ORDER_NOT_SETTLED, f"{order}/close", REASON, v=h.pm.get(order))

    rel = ports.QcRelease(uuid.uuid4(), released, uuid.UUID(s["qc_submission_id"]), batch)
    doubles.releases[rel.qc_release_id] = rel
    with transaction.atomic():
        interfaces.apply_fg_receipt(
            store.caller,
            receipt_id=uuid.uuid4(),
            work_batch_id=batch,
            qc_submission_id=rel.qc_submission_id,
            qc_release_id=rel.qc_release_id,
            qty=6,
            idempotency_key=key(),
        )
    b = store.get(h.batch())
    assert (b["fg_received_qty"], b["receivable_qty"], b["status"]) == (6, 0, "FG_RECEIVED")
    for by in (
        "serial_ids",
        "qc_release_ids",
    ):  # DEC-188: who counts there does not read it, nobody else is affected
        counter = Counter(store.caller.user_id, by)
        with ports.connected(replace(doubles.ports, stock_count=counter)):
            for row in (store.get(h.batch()), *store.get("/production/batches")["items"]):
                assert (row["fg_received_qty"], row["receivable_qty"], row["finished_qty"]) == (None, None, 6)
            assert h.pm.get(h.batch())["fg_received_qty"] == 6
        assert counter.asked == {"serial_ids": {h.p.serial.pk}, "qc_release_ids": {rel.qc_release_id}}
    done = h.pm.get(f"{order}/progress")
    assert (done["released_by_quality_qty"], done["short_qty"]) == (6, 0)
    o = h.pm.get(order)
    assert o["status"] == "COMPLETED"
    o = h.pm.whole(f"{order}/close", REASON, v=o)
    assert o["status"] == "CLOSED"
    h.sup.refused(R7.WORK_ORDER_CLOSED, f"{h.batch()}/replacement-requests", ask)

    shift = h.sup.get(f"/production/shifts/{shift['shift_instance_id']}")
    given = h.sup.do(f"/production/shifts/{shift['shift_instance_id']}/handover", {"note": ""}, v=shift)
    days_ago(m.ShiftInstance.objects.get())
    day()
    at = f"/production/shift-handovers/{given['handover_id']}/accept"
    assert h.sup.do(at, {"counts": [], "note": ""}, v=given)["same_person"] is True


class Counter:
    """What PHASE_09 will connect: everything asked for is hidden from one person, by serial or by release."""

    def __init__(self, user: uuid.UUID, by: str) -> None:
        self.user, self.by, self.asked = user, by, dict[str, set[uuid.UUID]]()

    def hidden_goods(self, caller: Caller, **of: Any) -> ports.HiddenGoods:
        self.asked = {k: set(v) for k, v in of.items()}
        return ports.HiddenGoods(**{self.by: frozenset(of[self.by])} if caller.user_id == self.user else {})


def test_a_route_with_a_section_asks_where_the_lost_unit_stood(doubles: Doubles) -> None:
    h = Hall(LINE).running(4)
    h.make(h.start("cut"), 2)
    paint, stamp = h.start("paint"), h.start("stamp")
    h.make(stamp, 1)
    lost = {"qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)}
    h.op.refused(R7.UNIT_POSITION_UNCLEAR, of(paint, "scraps"), lost)
    passed = [str(h.p.op("stamp").pk)]
    h.op.do(of(paint, "scraps"), {**lost, "passed_operation_ids": passed})
    rows = {x["batch_operation_id"]: x for x in h.sup.get(f"{h.batch()}/operations")["items"]}
    assert rows[str(h.p.op("close").pk)]["withdrawn_qty"] == 1


def test_who_recorded_an_entry_is_not_shown_to_everybody(doubles: Doubles) -> None:
    """REV-1027, DEC-120 (c): the ledger says who recorded only to him and to who may see his figures."""
    h = Hall(CHAIN).running(6)
    there = [str(h.p.op(x).pk) for x in ("gate", "pack")]
    move = {"line_id": str(h.other_line.pk), "batch_operation_ids": there}
    h.pm.do(f"{h.batch()}/assign-line", move, v=h.pm.get(h.batch()))
    r = h.make(h.start("cut"), 3)
    operator, taker = str(h.p.operator.user_id), str(h.other.caller.user_id)
    assert [e["recorded_by"] for e in r["entries"]] == [operator]
    t = h.sup.do(f"{h.batch()}/transfers", {"to_line_id": str(h.other_line.pk), "qty": 3})
    h.other.do(f"/production/batch-transfers/{t['batch_transfer_id']}/receive", {"received_qty": 3}, v=t)
    h.other.do(f"{h.operation('gate')}/qc-submissions", {"submitted_qty": 3})

    def seen(who: Person) -> dict[str, set[Any]]:
        out: dict[str, set[Any]] = {}
        for e in who.get(f"{h.batch()}/ledger-entries")["items"]:
            out.setdefault(e["kind"], set()).add(e["recorded_by"])
        return out

    assert seen(h.pm) == {"OUTPUT": {operator}, "QC_SUBMIT": {taker}}
    assert seen(h.sup) == {"OUTPUT": {operator}, "QC_SUBMIT": {None}}
    assert seen(h.other) == {"OUTPUT": {None}, "QC_SUBMIT": {taker}}
    assert seen(h.person("qa_inspector")) == {"OUTPUT": {None}, "QC_SUBMIT": {None}}


@pytest.mark.parametrize("bad", ["\x00", "\ud800", "x\udfffy"])
def test_a_text_the_database_cannot_keep_is_refused(doubles: Doubles, bad: str) -> None:
    """REV-1028: refused by the one body parser (REV-0956)."""
    h = Hall(CHAIN).running(6)
    a, broken = h.start("cut"), f"synthetic {bad} text"
    lost = {"qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)}
    order = h.pm.get(h.order)
    for who, path, data, v, field in (
        (h.pm, f"{h.order}/hold", {"reason": broken}, order, "reason"),
        (h.op, of(a, "scraps"), {**lost, "defect_code": broken}, None, "defect_code"),
    ):
        out = who.do(path, data, v=v, status=400)
        assert [(e["field"], e["code"]) for e in out["errors"]] == [(field, "INVALID")]


# ------------------------------------------------------------------------------------------- page 23
def test_the_terminal_offers_the_own_lines_and_says_why_the_rest_is_off(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    who, member = h.p.person(h.other_line)
    helper, cut = Person(who), str(h.p.op("cut").pk)
    path = f"{h.operation('cut')}/activities"
    assert helper.get(MY_WORK)["items"] == []
    before = m.ProductionActivity.objects.count()
    helper.refused(R7.LINE_NOT_OWN, path, {"member_ids": []})
    assert m.ProductionActivity.objects.count() == before
    a = h.sup.do(path, {"member_ids": [str(member.pk)]})
    of = f"/production/activities/{a['activity_id']}"
    (item,) = helper.get(MY_WORK)["items"]
    assert (item["running_activity_id"], item["start_blockers"]) == (a["activity_id"], ["LINE_NOT_OWN"])
    h.make(a, 1, helper)
    a = helper.do(f"{of}/pause", {"reason_code_id": str(h.p.reasons["PAUSE"].pk)}, v=a)
    helper.refused(R7.LINE_NOT_OWN, f"{of}/resume", v=a)
    a = h.sup.do(f"{of}/resume", v=a)
    helper.do(f"{of}/close", v=a)
    assert helper.get(MY_WORK)["items"] == []
    lend(member, h.line)
    (item,) = helper.get(MY_WORK)["items"]  # now it is offered, and may be started
    assert (item["batch_operation_id"], item["start_blockers"]) == (cut, [])
    assert helper.get(MY_WORK)["line"]["line_id"] == str(h.other_line.pk)
    helper.do(path, {"member_ids": []}, status=201)


def test_the_terminal_of_a_person_without_a_home_line(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    a = h.start("cut")
    WorkforceMember.objects.filter(pk=h.p.member.pk).update(home_line=None)
    out = h.op.get(MY_WORK)
    assert out["line"] is None and out["items"][0]["start_blockers"][0] == "PERSON_HAS_NO_LINE"
    h.op.refused(R7.PERSON_HAS_NO_LINE, f"{h.operation('cut')}/activities", {"member_ids": []})
    h.make(a, 1)  # what runs is counted
    lend(h.p.member, h.line)
    out = h.op.get(MY_WORK)
    assert (
        out["line"]["line_id"] == str(h.line.pk)
        and "PERSON_HAS_NO_LINE" not in out["items"][0]["start_blockers"]
    )
