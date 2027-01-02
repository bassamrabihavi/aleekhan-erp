"""PHASE_05 / 05.4 HTTP flows against PostgreSQL (real sessions, committed rows, no DB mock). Synthetic data
only (``SYN`` codes, synthetic people, orders, styles, shift times, skills and machines - never a factory
value). Covers the PHASE_05 pages through the HTTP layer with response-schema validation: matrix v5.0
(DEC-084 (a) APPROVED) on the decisive writes, fresh MFA on the approvals, maker != checker from the engine,
ETag / If-Match 412 on real records, idempotent replay (same response, ``Idempotent-Replayed``, one effect;
another body -> 422), validation 400, pagination, request id, rate limit, the LINE scope of the line
supervisor (BOLA: another line's record is 404), roster privacy (label only on the roster endpoints, ids in
every planning read, an absence without a reason), forecast consumption and aggregate demand (REV-0536),
the asynchronous solver run (202 + ``manage.py run_capacity_solves``), approve / apply (TENTATIVE
commitments only, DEC-085 (a)), the closed FastTrack approval (DEC-014) and the control tower.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import uuid
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import ensure_migration_seeds, give_role, person
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import Who
from platform_core.identity.models import User
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.planning import programs as prg
from platform_core.planning.models import CapacityScenario, ForecastConsumption, ScenarioRun

from . import openapi_contract as oc
from . import phase05_world as w5
from .phase01_api import body, code, get, idem, if_match, patch, post, session_client
from .phase05_world import H0, OpSpec, World

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
PL, RS, MT = "/planning", "/resources", "/maintenance"


# ---------------------------------------------------------------------------------------------- helpers
@pytest.fixture
def p() -> dict[str, Who]:
    ensure_migration_seeds()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    return w5.people()


def clients(p: dict[str, Who]) -> dict[str, Client]:
    return {k: session_client(v.user) for k, v in p.items()}


def holder(role: str, **scope: Any) -> User:
    u = person()
    give_role(u, role, **scope)
    return u


def fmt(tpl: str, ids: dict[str, Any] | None) -> str:
    return tpl.format(**{k: str(v) for k, v in (ids or {}).items()})


def call(
    c: Client, method: str, tpl: str, data: Any = None, *, ids: Any = None, params: Any = None, **h: Any
) -> Any:
    path = fmt(tpl, ids)
    if method == "get":
        return get(c, path, params, **h)
    if method == "patch":
        return patch(c, path, data, **h)
    return post(c, path, data, **h)


def ok(r: Any, tpl: str, method: str = "post", status: int = 200) -> dict[str, Any]:
    assert r.status_code == status, (method, tpl, r.status_code, r.content[:800])
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def refused(
    r: Any, tpl: str, method: str, status: int, top: str, reason: str | None = None
) -> dict[str, Any]:
    assert r.status_code == status and code(r) == top, (tpl, r.status_code, r.content[:800])
    if reason is not None:
        assert reason in [e["code"] for e in body(r)["errors"]], body(r)
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def etag(r: Any) -> int:
    return int(r["ETag"].strip('"'))


def wrote(action: str, event: str) -> None:
    assert AuditEvent.objects.filter(action=action).exists(), action
    assert OutboxEvent.objects.filter(event_type=event).exists(), event


def two_op_world(p: dict[str, Who], **kw: Any) -> World:
    """Two serials; op 10: skill K, 60 min; op 20: skill K + machine class MC (after 10). Synthetic."""
    specs = [
        OpSpec("10", skills=("K",)),
        OpSpec("20", kind="MACHINE", skills=("K",), machines=("MC",), machine_min="3", after=("10",)),
    ]
    w = w5.world(p, specs, machine_classes=("MC",), **kw)
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    w5.add_member(w, "B", "L1", skills=("K",))
    w5.add_machine(w, "M1", "L1", "MC")
    return w


def run_worker() -> dict[str, int]:
    out = io.StringIO()
    call_command("run_capacity_solves", stdout=out)
    stats: dict[str, int] = json.loads(out.getvalue().strip().splitlines()[-1])
    return stats


# ================================================================ programs / forecast (30, 32)
PRG, PRG1 = f"{PL}/programs", f"{PL}/programs/{{program_id}}"
VERS, VER = f"{PL}/programs/{{program_id}}/versions", f"{PL}/program-versions/{{program_version_id}}"
FLS, FL = f"{VER}/forecast-lines", f"{PL}/forecast-lines/{{forecast_line_id}}"


def test_program_versions_forecast_consumption_and_aggregate_demand(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    c = clients(p)
    style, _sr, order_lines = w5.released_demand(p, n=3)
    product = str(style.product_id)
    new = {"kind": "MONTH", "code": "PG-1409-1", "title_fa": "برنامه ساختگی", "period_start": "2030-03-01"}
    new["period_end"] = "2030-03-31"
    refused(call(c["viewer"], "post", PRG, new, **idem()), PRG, "post", 403, "ACCESS_DENIED")
    refused(
        call(c["po"], "post", PRG, {**new, "code": "12"}, **idem()), PRG, "post", 400, "VALIDATION_FAILED"
    )
    key = idem()
    r = call(c["po"], "post", PRG, new, **key)
    prog = ok(r, PRG, status=201)
    assert (
        prog["code"] == "PG-1409-1" and prog["current_version_id"] is None and etag(r) == prog["row_version"]
    )
    again = call(c["po"], "post", PRG, new, **key)
    assert ok(again, PRG, status=201) == prog and again["Idempotent-Replayed"] == "true"
    refused(
        call(c["po"], "post", PRG, {**new, "title_fa": "دیگر"}, **key),
        PRG,
        "post",
        422,
        "IDEMPOTENCY_KEY_REUSED",
    )
    assert AuditEvent.objects.filter(action="planning.program.create").count() == 1
    ok(call(c["po"], "post", PRG, {**new, "code": "PG-1409-2"}, **idem()), PRG, status=201)
    page = ok(call(c["viewer"], "get", PRG, params={"page_size": 1}), PRG, "get")
    assert len(page["items"]) == 1 and page["page"]["next_cursor"]
    ids = {"program_id": prog["program_id"]}
    v = ok(call(c["po"], "post", VERS, {}, ids=ids, **idem()), VERS, status=201)
    assert (v["version_no"], v["status"], v["forecast_line_count"]) == (1, "DRAFT", 0)
    vid = {"program_version_id": v["program_version_id"]}
    line = {"product_id": product, "quantity": "25", "period_start": "2030-03-01", "period_end": "2030-03-15"}
    r = call(c["po"], "post", FLS, line, ids=vid, **idem())
    fl = ok(r, FLS, status=201)
    assert fl["uom_code"] in ("PIECE", "PAIR") and etag(r) == v["row_version"] + 1  # versioned by the version
    lid = {"forecast_line_id": fl["forecast_line_id"]}
    refused(
        call(c["po"], "patch", FL, {"quantity": "20"}, ids=lid, **if_match(v["row_version"])),
        FL,
        "patch",
        412,
        "VERSION_CONFLICT",
    )
    r = call(c["po"], "patch", FL, {"quantity": "25.0"}, ids=lid, **if_match(etag(r)))
    assert ok(r, FL, "patch")["quantity"] == "25"
    lines = ok(call(c["viewer"], "get", FLS, ids=vid), FLS, "get")["items"]
    assert [x["forecast_line_id"] for x in lines] == [fl["forecast_line_id"]]
    r = call(c["po"], "post", f"{VER}/submit", ids=vid, **if_match(etag(r)))
    sub = ok(r, f"{VER}/submit")
    assert sub["status"] == "SUBMITTED"
    refused(
        call(c["po"], "post", f"{VER}/approve", {}, ids=vid, **if_match(etag(r))),
        f"{VER}/approve",
        "post",
        403,
        "ACCESS_DENIED",
    )
    nomfa = session_client(p["plm"].user, mfa=False)
    r2 = call(nomfa, "post", f"{VER}/approve", {}, ids=vid, **if_match(etag(r)))
    assert r2.status_code == 401 and code(r2) == "MFA_REQUIRED"
    r = call(c["plm"], "post", f"{VER}/approve", {"note": "تأیید ساختگی"}, ids=vid, **if_match(etag(r)))
    appr = ok(r, f"{VER}/approve")
    assert appr["status"] == "APPROVED" and appr["decided_by"] == str(p["plm"].user.pk)
    wrote("planning.program_version.approve", "planning.program_version.approved")
    assert (
        ok(call(c["viewer"], "get", PRG1, ids=ids), PRG1, "get")["current_version_id"]
        == v["program_version_id"]
    )
    # aggregate demand: 3 firm orders x 10 matching the line, nothing consumed yet (REV-0536)
    AD = f"{VER}/aggregate-demand"
    agg = ok(call(c["viewer"], "get", AD, ids=vid), AD, "get")
    (row,) = agg["rows"]
    assert (row["forecast_qty"], row["firm_qty"], row["firm_order_count"], row["forecast_consumed_qty"]) == (
        "25",
        "30",
        3,
        "0",
    )
    assert row["total_demand_qty"] == "55" and row["consumption_pending"] is True
    assert [x["code"] for x in agg["problems"]] == ["CONSUMPTION_NOT_APPLIED"]
    PV = f"{PL}/forecast-consumption/preview"
    prev = ok(call(c["viewer"], "post", PV, {"program_version_id": v["program_version_id"]}), PV)
    assert sorted(x["consumed_qty"] for x in prev["consumptions"]) == ["10", "10", "5"]
    assert prev["unmatched_order_line_ids"] == [] and len(prev["preview_hash"]) == 64
    CO = f"{VER}/consume"
    ver_now = etag(call(c["viewer"], "get", VER, ids=vid))
    refused(
        call(c["po"], "post", CO, {"preview_hash": "0" * 64}, ids=vid, **if_match(ver_now)),
        CO,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "CONSUMPTION_PREVIEW_STALE",
    )
    refused(
        call(c["po"], "post", CO, {"preview_hash": prev["preview_hash"]}, ids=vid, **if_match(ver_now + 5)),
        CO,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    applied = ok(
        call(c["po"], "post", CO, {"preview_hash": prev["preview_hash"]}, ids=vid, **if_match(ver_now)), CO
    )
    assert applied["preview_hash"] == prev["preview_hash"] and ForecastConsumption.objects.count() == 3
    wrote("planning.program_version.apply_consumption", "planning.program_version.consumption_applied")
    led = ok(call(c["viewer"], "get", f"{VER}/consumptions", ids=vid), f"{VER}/consumptions", "get")["items"]
    assert len(led) == 3 and {x["rule_version"] for x in led} == {"DEC-089-a-v1"}
    (row,) = ok(call(c["viewer"], "get", AD, ids=vid), AD, "get")["rows"]
    assert (row["forecast_consumed_qty"], row["forecast_remaining_qty"], row["total_demand_qty"]) == (
        "25",
        "0",
        "30",
    )
    assert row["consumption_pending"] is False
    assert {str(o.pk) for o in order_lines} == {x["order_line_id"] for x in led}
    # REV-0539: a consumed order that leaves the firm demand -> CONSUMPTION_STALE. REV-1947: the two
    # orders of 10 that stay cover 20 of the 25, also the 5 the third one had not found: total 25, not 30
    gone = next(x["order_line_id"] for x in led if x["consumed_qty"] == "10")
    real = prg._demand
    monkeypatch.setattr(prg, "_demand", lambda: [o for o in real() if str(o["order_line_id"]) != gone])
    agg = ok(call(c["viewer"], "get", AD, ids=vid), AD, "get")
    (row,) = agg["rows"]
    assert (row["firm_qty"], row["forecast_consumed_qty"], row["forecast_consumed_stale_qty"]) == (
        "20",
        "25",
        "5",
    )
    assert (row["forecast_remaining_qty"], row["total_demand_qty"], row["consumption_stale"]) == (
        "5",
        "25",
        True,
    )
    assert [x["code"] for x in agg["problems"]] == ["CONSUMPTION_STALE"]
    monkeypatch.undo()
    # a second version (change reason required), then rejected
    v2 = ok(
        call(
            c["po"],
            "post",
            VERS,
            {"based_on_version_id": v["program_version_id"], "change_reason": "بازنگری ساختگی"},
            ids=ids,
            **idem(),
        ),
        VERS,
        status=201,
    )
    assert v2["forecast_line_count"] == 1 and v2["change_reason"] == "بازنگری ساختگی"
    vid2 = {"program_version_id": v2["program_version_id"]}
    r = call(c["po"], "post", f"{VER}/submit", ids=vid2, **if_match(v2["row_version"]))
    ok(r, f"{VER}/submit")
    refused(
        call(c["plm"], "post", f"{VER}/reject", {"reason": "x"}, ids=vid2, **if_match(etag(r))),
        f"{VER}/reject",
        "post",
        400,
        "VALIDATION_FAILED",
    )
    rej = ok(
        call(c["plm"], "post", f"{VER}/reject", {"reason": "رد ساختگی"}, ids=vid2, **if_match(etag(r))),
        f"{VER}/reject",
    )
    assert rej["status"] == "REJECTED" and rej["decision_reason"] == "رد ساختگی"


def test_firm_demand_list_filters_and_pages(p: dict[str, Who]) -> None:
    c = clients(p)
    w = two_op_world(p)
    D = f"{PL}/demands"
    page = ok(call(c["viewer"], "get", D, params={"page_size": 1}), D, "get")
    assert len(page["items"]) == 1 and page["page"]["next_cursor"]
    rest = ok(
        call(c["viewer"], "get", D, params={"page_size": 1, "cursor": page["page"]["next_cursor"]}), D, "get"
    )
    assert len(rest["items"]) == 1 and rest["page"]["next_cursor"] is None
    every = page["items"] + rest["items"]
    assert {x["order_line_id"] for x in every} == {str(x) for x in w.order_line_ids}
    for x in every:
        assert x["committable"] is True and x["standard_coverage"] == {
            "operation_count": 2,
            "with_published_standard": 2,
        }
        assert x["technical_package_status"] == "RELEASED" and x["current_commitment_id"] is None
    assert ok(call(c["viewer"], "get", D, params={"committable": "false"}), D, "get")["items"] == []
    assert ok(call(c["viewer"], "get", D, params={"product_id": str(uuid.uuid4())}), D, "get")["items"] == []
    refused(call(c["viewer"], "get", D, params={"committable": "yes"}), D, "get", 400, "VALIDATION_FAILED")
    refused(call(c["viewer"], "get", D, params={"cursor": "tampered"}), D, "get", 400, "VALIDATION_FAILED")
    refused(call(session_client(holder("employee")), "get", D), D, "get", 403, "ACCESS_DENIED")


# ============================================================================== calendars / lines / roster
CALS, CAL = f"{RS}/calendars", f"{RS}/calendars/{{calendar_id}}"
REVS, REV = f"{CAL}/revisions", f"{RS}/calendar-revisions/{{calendar_revision_id}}"
LINES, LINE = f"{RS}/lines", f"{RS}/lines/{{line_id}}"
WF, MEM = f"{RS}/workforce", f"{RS}/workforce/{{member_id}}"


def _content() -> dict[str, Any]:
    shift = {
        "shift_code": "S1",
        "title_fa": "شیفت ساختگی",
        "start_local": "08:00",
        "end_local": "12:00",
        "crosses_midnight": False,
        "breaks": [{"start_local": "10:00", "end_local": "10:15", "counts_as_work": None}],
    }
    return {
        "shifts": [shift],
        "week_pattern": [{"iso_weekday": d, "shift_codes": ["S1"]} for d in range(1, 8)],
        "exceptions": [{"date": "2030-03-05", "kind": "HOLIDAY", "shift_codes": [], "note": "تعطیل ساختگی"}],
    }


def test_calendar_revision_content_approval_and_working_windows(p: dict[str, Who]) -> None:
    c = clients(p)
    cal = ok(
        call(
            c["pm"],
            "post",
            CALS,
            {"code": "SYN-CAL-1", "title_fa": "تقویم ساختگی", "scope_kind": "LINE"},
            **idem(),
        ),
        CALS,
        status=201,
    )
    refused(
        call(c["po"], "post", CALS, {"code": "SYN-CAL-2", "title_fa": "x", "scope_kind": "LINE"}, **idem()),
        CALS,
        "post",
        403,
        "ACCESS_DENIED",
    )
    cid = {"calendar_id": cal["calendar_id"]}
    r = call(c["pm"], "post", REVS, {"valid_from": "2030-03-01"}, ids=cid, **idem())
    rev = ok(r, REVS, status=201)
    rid = {"calendar_revision_id": rev["calendar_revision_id"]}
    bad = _content()
    bad["shifts"][0]["breaks"] = [{"start_local": "13:00", "end_local": "13:30", "counts_as_work": None}]
    refused(
        call(c["pm"], "patch", REV, bad, ids=rid, **if_match(etag(r))), REV, "patch", 400, "VALIDATION_FAILED"
    )
    refused(
        call(c["pm"], "patch", REV, {"shifts": [{"shift_code": "s1"}]}, ids=rid, **if_match(etag(r))),
        REV,
        "patch",
        400,
        "VALIDATION_FAILED",
    )
    r = call(c["pm"], "patch", REV, _content(), ids=rid, **if_match(etag(r)))
    body_ = ok(r, REV, "patch")
    assert body_["shifts"][0]["breaks"] == [
        {"start_local": "10:00", "end_local": "10:15", "counts_as_work": None}
    ]
    assert len(body_["week_pattern"]) == 7 and body_["rotation"] is None and len(body_["exceptions"]) == 1
    wrote("resource.calendar_revision.content_replaced", "resource.calendar_revision.content_changed")
    # rotation: crew A works S1 on day 1, off on day 2 ("-")
    r = call(
        c["pm"],
        "patch",
        REV,
        {"rotation": {"cycle_days": 2, "crews": [{"crew_code": "A", "shift_sequence": ["S1", "-"]}]}},
        ids=rid,
        **if_match(etag(r)),
    )
    assert ok(r, REV, "patch")["rotation"] == {
        "cycle_days": 2,
        "crews": [{"crew_code": "A", "shift_sequence": ["S1", "-"]}],
    }
    r = call(c["pm"], "patch", REV, {"rotation": None}, ids=rid, **if_match(etag(r)))
    assert ok(r, REV, "patch")["rotation"] is None
    WW = f"{REV}/working-windows"
    win = ok(
        call(
            c["viewer"],
            "get",
            WW,
            ids=rid,
            params={"from": "2030-03-04T00:00:00Z", "to": "2030-03-06T00:00:00Z"},
        ),
        WW,
        "get",
    )
    assert win["working_minutes"] == "225"  # 08:00-12:00 minus an undecided 15-minute break; 03-05 holiday
    assert [x["start_at"] for x in win["windows"]] == ["2030-03-04T04:30:00Z", "2030-03-04T06:45:00Z"]
    refused(
        call(c["viewer"], "get", WW, ids=rid, params={"from": "2030-03-04T00:00:00Z"}),
        WW,
        "get",
        400,
        "VALIDATION_FAILED",
    )
    r = call(c["pm"], "post", f"{REV}/submit", ids=rid, **if_match(etag(r)))
    assert ok(r, f"{REV}/submit")["status"] == "SUBMITTED"
    refused(
        call(c["pm"], "post", f"{REV}/approve", {}, ids=rid, **if_match(etag(r))),
        f"{REV}/approve",
        "post",
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "APPROVER_IS_MAKER",
    )
    appr = ok(call(c["pm2"], "post", f"{REV}/approve", {}, ids=rid, **if_match(etag(r))), f"{REV}/approve")
    assert appr["status"] == "APPROVED"
    wrote("resource.calendar_revision.approve", "resource.calendar_revision.approved")
    assert (
        ok(call(c["viewer"], "get", CAL, ids=cid), CAL, "get")["approved_revision_id"]
        == rev["calendar_revision_id"]
    )
    revs = ok(call(c["viewer"], "get", REVS, ids=cid), REVS, "get")["items"]
    assert [x["revision_no"] for x in revs] == [1]


def test_lines_roster_skills_absences_and_the_line_scope(p: dict[str, Who]) -> None:
    c = clients(p)
    cal, _rev = w5.approved_calendar(p["pm"].user, p["pm2"].user)
    unit = org_unit()
    l1 = ok(
        call(
            c["pm"],
            "post",
            LINES,
            {
                "code": "SYN-L1",
                "title_fa": "خط ساختگی SYN1",
                "calendar_id": str(cal.pk),
                "org_unit_id": str(unit.pk),
            },
            **idem(),
        ),
        LINES,
        status=201,
    )
    l2 = ok(
        call(
            c["pm"],
            "post",
            LINES,
            {"code": "SYN-L2", "title_fa": "خط ساختگی ۲", "calendar_id": str(cal.pk)},
            **idem(),
        ),
        LINES,
        status=201,
    )
    assert l1["org_unit_id"] == str(unit.pk)
    wrote("resource.line.create", "resource.line.created")
    refused(
        call(c["pm"], "post", LINES, {"code": "1L", "title_fa": "x"}, **idem()),
        LINES,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    lsup = session_client(holder("line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit))
    assert [x["line_id"] for x in ok(call(lsup, "get", LINES), LINES, "get")["items"]] == [l1["line_id"]]
    refused(call(lsup, "get", LINE, ids={"line_id": l2["line_id"]}), LINE, "get", 404, "NOT_FOUND")
    m1 = ok(
        call(
            c["pm"],
            "post",
            WF,
            {"display_label": "عضو ساختگی SYN1", "home_line_id": l1["line_id"], "crew_code": "A"},
            **idem(),
        ),
        WF,
        status=201,
    )
    m2 = ok(
        call(c["pm"], "post", WF, {"display_label": "عضو ساختگی ۲", "home_line_id": l2["line_id"]}, **idem()),
        WF,
        status=201,
    )
    assert set(m1) == {
        "member_id",
        "display_label",
        "user_id",
        "home_line_id",
        "crew_code",
        "status",
        "row_version",
    }
    wrote("workforce.member.create", "workforce.member.created")
    assert [x["member_id"] for x in ok(call(lsup, "get", WF), WF, "get")["items"]] == [m1["member_id"]]
    refused(call(lsup, "get", MEM, ids={"member_id": m2["member_id"]}), MEM, "get", 404, "NOT_FOUND")
    refused(call(c["viewer"], "get", WF), WF, "get", 403, "ACCESS_DENIED")  # labels: roster readers only
    r = call(
        c["pm"],
        "patch",
        MEM,
        {"display_label": "عضو ساختگی یک"},
        ids={"member_id": m1["member_id"]},
        **if_match(m1["row_version"]),
    )
    assert ok(r, MEM, "patch")["display_label"] == "عضو ساختگی یک"
    # shift assignment (one ACTIVE per member and period)
    SA = f"{RS}/shift-assignments"
    asg = {
        "member_id": m1["member_id"],
        "line_id": l1["line_id"],
        "calendar_id": str(cal.pk),
        "valid_from": "2030-03-01",
    }
    a1 = ok(call(c["pm"], "post", SA, asg, **idem()), SA, status=201)
    refused(
        call(c["pm"], "post", SA, {**asg, "valid_from": "2030-03-10"}, **idem()),
        SA,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "PERIOD_OVERLAP",
    )
    assert [x["shift_assignment_id"] for x in ok(call(lsup, "get", SA), SA, "get")["items"]] == [
        a1["shift_assignment_id"]
    ]
    # skills: proposed by the roster manager, approved by another approver (fresh MFA)
    k = f5.resource_class("SKILL")
    SK = f"{MEM}/skills"
    mid = {"member_id": m1["member_id"]}
    sk = ok(
        call(
            c["pm"],
            "post",
            SK,
            {"resource_class_id": str(k.pk), "skill_status": "TRAINED", "valid_from": "2030-03-01"},
            ids=mid,
            **idem(),
        ),
        SK,
        status=201,
    )
    sid = {"skill_validity_id": sk["skill_validity_id"]}
    AP = f"{RS}/member-skills/{{skill_validity_id}}/approve"
    refused(
        call(c["pm"], "post", AP, {}, ids=sid, **if_match(sk["row_version"])),
        AP,
        "post",
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "DECIDER_IS_PROPOSER",
    )
    r = call(c["pm2"], "post", AP, {}, ids=sid, **if_match(sk["row_version"]))
    assert ok(r, AP)["status"] == "APPROVED"
    RV = f"{RS}/member-skills/{{skill_validity_id}}/revoke"
    assert (
        ok(call(c["owner"], "post", RV, {"reason": "لغو ساختگی"}, ids=sid, **if_match(etag(r))), RV)["status"]
        == "REVOKED"
    )
    wrote("workforce.skill.revoke", "workforce.skill.revoked")
    # absences: the line supervisor of the member's line only; interval and kind - no reason accepted
    AB = f"{MEM}/absences"
    ab = {"start_at": "2030-03-04T05:00:00Z", "end_at": "2030-03-04T07:00:00Z", "kind": "TRAINING"}
    refused(
        call(lsup, "post", AB, {**ab, "reason": "x"}, ids=mid, **idem()), AB, "post", 400, "VALIDATION_FAILED"
    )
    a = ok(call(lsup, "post", AB, ab, ids=mid, **idem()), AB, status=201)
    assert set(a) == {"absence_id", "member_id", "start_at", "end_at", "kind", "status", "row_version"}
    refused(
        call(lsup, "post", AB, ab, ids={"member_id": m2["member_id"]}, **idem()), AB, "post", 404, "NOT_FOUND"
    )
    refused(
        call(c["pm"], "post", AB, ab, ids=mid, **idem()),
        AB,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "PERIOD_OVERLAP",
    )
    refused(call(c["owner"], "get", AB, ids=mid), AB, "get", 403, "ACCESS_DENIED")
    assert len(ok(call(lsup, "get", AB, ids=mid), AB, "get")["items"]) == 1
    # available capacity: APPROVED calendars only, the absence deducted; LINE scope filters the lines
    CA = f"{PL}/capacity/available"
    cap = ok(
        call(c["plm"], "get", CA, params={"first_day": "2030-03-04", "last_day": "2030-03-04"}), CA, "get"
    )
    (person,) = [x for x in cap["persons"] if x["member_id"] == m1["member_id"]]
    assert set(person) == {"member_id", "line_id", "assignment_id", "days"}  # ids only: no label
    assert person["days"] == [{"date": "2030-03-04", "minutes": "120"}]  # 240 - 120 absent
    assert {
        x["line_id"]
        for x in ok(
            call(lsup, "get", CA, params={"first_day": "2030-03-04", "last_day": "2030-03-04"}), CA, "get"
        )["lines"]
    } == {l1["line_id"]}
    refused(
        call(
            lsup,
            "get",
            CA,
            params={"first_day": "2030-03-04", "last_day": "2030-03-04", "line_id": l2["line_id"]},
        ),
        CA,
        "get",
        404,
        "NOT_FOUND",
    )
    refused(
        call(c["plm"], "get", CA, params={"first_day": "2030-03-04", "last_day": "2030-09-04"}),
        CA,
        "get",
        400,
        "VALIDATION_FAILED",
    )
    CX = f"{RS}/absences/{{absence_id}}/cancel"
    assert (
        ok(call(lsup, "post", CX, ids={"absence_id": a["absence_id"]}, **if_match(a["row_version"])), CX)[
            "status"
        ]
        == "CANCELLED"
    )
    wrote("workforce.absence.cancel", "workforce.absence.cancelled")
    END = f"{RS}/shift-assignments/{{shift_assignment_id}}/end"
    ended = ok(
        call(
            c["pm"],
            "post",
            END,
            {"valid_to": "2030-04-01", "reason": "پایان ساختگی"},
            ids={"shift_assignment_id": a1["shift_assignment_id"]},
            **if_match(a1["row_version"]),
        ),
        END,
    )
    assert ended["status"] == "ENDED"
    # GLOBAL-only records stay hidden from the line supervisor (list empty, object 404)
    assert ok(call(lsup, "get", f"{PL}/capacity-scenarios"), f"{PL}/capacity-scenarios", "get")["items"] == []


# ============================================================================================= machines (28)
MS, MAC = f"{MT}/machines", f"{MT}/machines/{{machine_id}}"
DTS, DT = f"{MT}/downtimes", f"{MT}/downtimes/{{downtime_id}}"


def test_machine_register_slots_downtime_and_release(p: dict[str, Who]) -> None:
    c = clients(p)
    mnt = session_client(holder("maintenance_officer"))
    cal, _rev = w5.approved_calendar(p["pm"].user, p["pm2"].user)
    unit = org_unit()
    line = f5.line(calendar=cal, org_unit_id=unit.pk)
    mc = f5.resource_class("MACHINE_CLASS")
    reg = {
        "code": "SYN-M1",
        "title_fa": "ماشین ساختگی",
        "resource_class_id": str(mc.pk),
        "home_line_id": str(line.pk),
        "shared": False,
        "slots_proposed": 2,
    }
    refused(call(c["pm"], "post", MS, reg, **idem()), MS, "post", 403, "ACCESS_DENIED")
    m = ok(call(mnt, "post", MS, reg, **idem()), MS, status=201)
    assert (m["slots_proposed"], m["slots_approved"], m["status"]) == (2, None, "IN_SERVICE")
    wrote("maintenance.machine.register", "maintenance.machine.registered")
    mid = {"machine_id": m["machine_id"]}
    AS = f"{MAC}/approve-slots"
    refused(
        call(mnt, "post", AS, {"slots": 2}, ids=mid, **if_match(m["row_version"])),
        AS,
        "post",
        403,
        "ACCESS_DENIED",
    )
    r = call(c["pm"], "post", AS, {"slots": 2}, ids=mid, **if_match(m["row_version"]))
    assert ok(r, AS)["slots_approved"] == 2
    wrote("maintenance.machine.approve_slots", "maintenance.machine.slots_approved")
    # downtime recorded by the line supervisor of the home line, released only by maintenance
    lsup = session_client(holder("line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit))
    started = (timezone.now() - dt.timedelta(hours=1)).replace(microsecond=0)
    d = {
        "machine_id": m["machine_id"],
        "kind": "BREAKDOWN",
        "reason_text": "خرابی ساختگی",
        "start_at": started.isoformat().replace("+00:00", "Z"),
    }
    other = session_client(holder("line_supervisor", scope_kind="ORG_UNIT", scope_unit=org_unit()))
    refused(call(other, "post", DTS, d, **idem()), DTS, "post", 404, "NOT_FOUND")
    dtm = ok(call(lsup, "post", DTS, d, **idem()), DTS, status=201)
    assert dtm["status"] == "OPEN"
    assert ok(call(c["viewer"], "get", MAC, ids=mid), MAC, "get")["status"] == "DOWN"
    did = {"downtime_id": dtm["downtime_id"]}
    r = call(
        lsup, "patch", DT, {"reason_text": "خرابی ساختگی - به‌روز"}, ids=did, **if_match(dtm["row_version"])
    )
    upd = ok(r, DT, "patch")
    RL = f"{DT}/release"
    now = timezone.now().replace(microsecond=0).isoformat().replace("+00:00", "Z")
    refused(
        call(lsup, "post", RL, {"actual_recovery_at": now}, ids=did, **if_match(upd["row_version"])),
        RL,
        "post",
        403,
        "ACCESS_DENIED",
    )
    rel = ok(call(mnt, "post", RL, {"actual_recovery_at": now}, ids=did, **if_match(upd["row_version"])), RL)
    assert rel["status"] == "RELEASED" and rel["actual_recovery_at"] == now
    assert ok(call(c["viewer"], "get", MAC, ids=mid), MAC, "get")["status"] == "IN_SERVICE"
    wrote("maintenance.downtime.release", "maintenance.downtime.released")
    listed = ok(
        call(c["viewer"], "get", DTS, params={"machine_id": m["machine_id"], "status": "RELEASED"}),
        DTS,
        "get",
    )
    assert [x["downtime_id"] for x in listed["items"]] == [dtm["downtime_id"]]
    MC = f"{MAC}/calendar"
    mcal = ok(
        call(
            c["viewer"],
            "get",
            MC,
            ids=mid,
            params={"from": "2030-03-04T00:00:00Z", "to": "2030-03-05T00:00:00Z"},
        ),
        MC,
        "get",
    )
    assert mcal["status"] == "OK" and mcal["slots"] == 2
    assert mcal["available_windows"] == [
        {"start_at": "2030-03-04T04:30:00Z", "end_at": "2030-03-04T08:30:00Z"}
    ]
    RT = f"{MAC}/retire"
    cur = ok(call(c["viewer"], "get", MAC, ids=mid), MAC, "get")
    assert (
        ok(
            call(mnt, "post", RT, {"reason": "بازنشستگی ساختگی"}, ids=mid, **if_match(cur["row_version"])), RT
        )["status"]
        == "RETIRED"
    )
    wrote("maintenance.machine.retire", "maintenance.machine.retired")


# ===================================================== scenarios / runs / apply (27, 31, 33, 3)
SCS, SC = f"{PL}/capacity-scenarios", f"{PL}/capacity-scenarios/{{scenario_id}}"
RUNS, RUN = f"{SC}/runs", f"{PL}/scenario-runs/{{run_id}}"


def _new_scenario(c: Client, w: World, kind: str) -> tuple[dict[str, Any], int]:
    data = {
        "code": f"SYN-SC-{uuid.uuid4().hex[:6].upper()}",
        "title_fa": "سناریوی ساختگی",
        "kind": kind,
        "horizon_from": H0.astimezone(dt.UTC).isoformat().replace("+00:00", "Z"),
        "horizon_to": (H0 + dt.timedelta(days=3)).astimezone(dt.UTC).isoformat().replace("+00:00", "Z"),
        "demand_scope": {"order_line_ids": [str(x) for x in w.order_line_ids]},
    }
    r = call(c, "post", SCS, data, **idem())
    out = ok(r, SCS, status=201)
    return out, etag(r)


@pytest.mark.parametrize(
    ("start", "end", "fields"),
    [
        ("2030-03-04T04:30:30Z", "2030-03-06T04:30:00Z", ["horizon_from"]),
        ("2030-03-04T04:30:00Z", "2030-03-06T04:30:00.5Z", ["horizon_to"]),
        ("2030-03-04T04:30:30Z", "2030-03-06T04:30:30Z", ["horizon_from", "horizon_to"]),
    ],
)
def test_rev1957_a_horizon_is_on_whole_minutes(
    p: dict[str, Who], start: str, end: str, fields: list[str]
) -> None:
    c, w = clients(p), two_op_world(p)
    before = CapacityScenario.objects.count()
    data = {
        "code": f"SYN-SC-{uuid.uuid4().hex[:6].upper()}",
        "title_fa": "سناریوی ساختگی",
        "kind": "COMMIT_CANDIDATE",
        "horizon_from": start,
        "horizon_to": end,
        "demand_scope": {"order_line_ids": [str(x) for x in w.order_line_ids]},
    }
    r = call(c["po"], "post", SCS, data, **idem())
    refused(r, SCS, "post", 400, "VALIDATION_FAILED", "INVALID")
    assert [x["field"] for x in body(r)["errors"]] == fields
    assert CapacityScenario.objects.count() == before
    whole = {**data, "horizon_from": "2030-03-04T04:30:00Z", "horizon_to": "2030-03-06T04:30:00Z"}
    ok(call(c["po"], "post", SCS, whole, **idem()), SCS, status=201)


def test_scenario_run_queue_approve_apply_commitments_and_control_tower(p: dict[str, Who]) -> None:
    c = clients(p)
    w = two_op_world(p)
    sc, ver = _new_scenario(c["po"], w, "COMMIT_CANDIDATE")
    assert sorted(sc["demand_scope"]["order_line_ids"]) == sorted(str(x) for x in w.order_line_ids)
    sid = {"scenario_id": sc["scenario_id"]}
    refused(
        call(c["po"], "post", RUNS, {}, ids=sid, **idem(**if_match(ver + 1))),
        RUNS,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    refused(
        call(c["po"], "post", RUNS, {"time_limit_seconds": 0}, ids=sid, **idem(**if_match(ver))),
        RUNS,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    key = idem(**if_match(ver))
    r = call(c["po"], "post", RUNS, {}, ids=sid, **key)
    run = ok(r, RUNS, status=202)
    assert run["state"] == "QUEUED" and run["solver_status"] is None and run["job_id"]
    again = call(c["po"], "post", RUNS, {}, ids=sid, **key)
    assert ok(again, RUNS, status=202) == run and again["Idempotent-Replayed"] == "true"
    assert ScenarioRun.objects.filter(scenario_id=sc["scenario_id"]).count() == 1
    refused(
        call(c["po"], "post", RUNS, {}, ids=sid, **idem(**if_match(ver))),
        RUNS,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "RUN_ALREADY_ACTIVE",
    )
    assert run_worker() == {"failed": 0, "picked": 1, "stale_failed": 0}
    rid = {"run_id": run["run_id"]}
    r = call(c["viewer"], "get", RUN, ids=rid)
    done = ok(r, RUN, "get")
    assert (done["state"], done["solver_status"], done["stop_reason"]) == (
        "SUCCEEDED",
        "OPTIMAL",
        "COMPLETED",
    )
    assert done["firm_commit_eligible"] is False
    assert [b["code"] for b in done["firm_commit_blockers"]] == ["RULE_SET_NOT_APPROVED"]
    AL = f"{RUN}/allocations"
    allocs = ok(call(c["viewer"], "get", AL, ids=rid, params={"page_size": 100}), AL, "get")["items"]
    assert len([a for a in allocs if a["resource_kind"] == "PERSON"]) == 4
    assert all("display_label" not in a for a in allocs)  # planning reads name a person by id only
    VI = f"{RUN}/violations"
    codes = sorted(
        {
            v["code"]
            for v in ok(call(c["viewer"], "get", VI, ids=rid, params={"page_size": 100}), VI, "get")["items"]
        }
    )
    assert "RULE_SET_TECHNICAL_DEFAULT" in codes
    IM = f"{RUN}/impact"
    impact = ok(call(c["viewer"], "get", IM, ids=rid), IM, "get")
    assert len(impact["commitments"]) == 2 and all(
        x["current_commitment_id"] is None for x in impact["commitments"]
    )
    AP = f"{RUN}/approve"
    refused(call(c["po"], "post", AP, {}, ids=rid, **if_match(etag(r))), AP, "post", 403, "ACCESS_DENIED")
    refused(
        call(c["plm"], "post", AP, {}, ids=rid, **if_match(etag(r))),
        AP,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "WARNINGS_NOT_ACKNOWLEDGED",
    )
    r = call(
        c["plm"],
        "post",
        AP,
        {"acknowledged_warning_codes": codes, "note": "تأیید ساختگی"},
        ids=rid,
        **if_match(etag(r)),
    )
    assert ok(r, AP)["approval_status"] == "APPROVED"
    APPLY = f"{RUN}/apply"
    nomfa = session_client(p["po"].user, mfa=False)
    r2 = call(nomfa, "post", APPLY, ids=rid, **idem(**if_match(etag(r))))
    assert r2.status_code == 401 and code(r2) == "MFA_REQUIRED"
    refused(
        call(c["plm"], "post", APPLY, ids=rid, **idem(**if_match(etag(r) + 9))),
        APPLY,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    v = ok(call(c["po"], "post", APPLY, ids=rid, **if_match(etag(r))), APPLY)
    assert v["status"] == "COMMITTED" and v["source_run_id"] == run["run_id"]
    wrote("planning.schedule_version.commit", "planning.schedule_version.committed")
    CM = f"{PL}/commitments"
    cms = ok(call(c["cm"], "get", CM), CM, "get")["items"]
    assert len(cms) == 2 and {x["firmness"] for x in cms} == {"TENTATIVE"}  # DEC-085 (a): never FIRM in 05.4
    assert {x["schedule_version_id"] for x in cms} == {v["schedule_version_id"]}
    one = ok(
        call(c["cm"], "get", f"{CM}/{{commitment_id}}", ids={"commitment_id": cms[0]["commitment_id"]}),
        f"{CM}/{{commitment_id}}",
        "get",
    )
    assert one == cms[0] or one["commitment_id"] == cms[0]["commitment_id"]
    OS = f"{PL}/operation-schedule"
    window = {"from": "2030-03-03T00:00:00Z", "to": "2030-03-08T00:00:00Z", "page_size": 100}
    ops = ok(call(c["viewer"], "get", OS, params=window), OS, "get")["items"]
    assert len(ops) == 4 and all(o["resource_ids"] and o["blocked_reason_codes"] == [] for o in ops)
    SV = f"{PL}/schedule-versions"
    assert [x["schedule_version_id"] for x in ok(call(c["viewer"], "get", SV), SV, "get")["items"]] == [
        v["schedule_version_id"]
    ]
    CT = f"{PL}/control-tower"
    tower = ok(call(c["viewer"], "get", CT), CT, "get")
    assert tower["schedule_version_id"] == v["schedule_version_id"]
    assert tower["commitment_counts"]["tentative"] == 2
    assert {u["section"] for u in tower["unavailable"]} == {"material_shortage", "wip_progress", "swu"}
    # repair: a REPAIR scenario on the COMMITTED version (the committed rows are never edited)
    RP = f"{SV}/{{schedule_version_id}}/repair"
    rep = ok(
        call(
            c["po"],
            "post",
            RP,
            {"trigger_kind": "MANUAL", "code": "SYN-REP-1", "title_fa": "ترمیم ساختگی"},
            ids={"schedule_version_id": v["schedule_version_id"]},
            **if_match(v["row_version"]),
        ),
        RP,
        status=201,
    )
    assert rep["kind"] == "REPAIR" and rep["base_schedule_version_id"] == v["schedule_version_id"]


def test_what_if_transfers_estimates_cancel_and_fasttrack(p: dict[str, Who]) -> None:
    c = clients(p)
    w = two_op_world(p)
    w5.add_line(w, "L2")
    sc, _ver = _new_scenario(c["po"], w, "WHAT_IF")
    sid = {"scenario_id": sc["scenario_id"]}
    TR = f"{SC}/transfers"
    tr = {
        "from_line_id": str(w.lines["L1"].pk),
        "to_line_id": str(w.lines["L2"].pk),
        "member_ids": [str(w.members["A"].pk)],
        "start_at": "2030-03-04T00:00:00Z",
        "end_at": "2030-03-05T00:00:00Z",
        "reason": "جابه‌جایی ساختگی",
    }
    t = ok(call(c["po"], "post", TR, tr, ids=sid, **idem()), TR, status=201)
    assert t["status"] == "PROPOSED" and t["donor_effect"] is None
    TA = f"{PL}/resource-transfers/{{transfer_id}}/approve"
    tid = {"transfer_id": t["transfer_id"]}
    refused(
        call(c["plm"], "post", TA, {}, ids=tid, **if_match(t["row_version"])),
        TA,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "TRANSFER_EFFECT_NOT_COMPUTED",
    )
    sc_now = ok(call(c["viewer"], "get", SC, ids=sid), SC, "get")
    r = call(c["po"], "post", RUNS, {}, ids=sid, **idem(**if_match(sc_now["row_version"])))
    run = ok(r, RUNS, status=202)
    assert run_worker()["picked"] == 1
    t = ok(call(c["viewer"], "get", TR, ids=sid), TR, "get")["items"][0]
    assert t["computed_by_run_id"] == run["run_id"] and t["donor_effect"]["line_id"] == str(w.lines["L1"].pk)
    assert t["net_effect"]["line_id"] is None
    assert (
        ok(call(c["plm"], "post", TA, {}, ids=tid, **if_match(t["row_version"])), TA)["status"] == "APPROVED"
    )
    # WHAT_IF output is never approved for commit
    rid = {"run_id": run["run_id"]}
    cur = ok(call(c["viewer"], "get", RUN, ids=rid), RUN, "get")
    refused(
        call(
            c["plm"],
            "post",
            f"{RUN}/approve",
            {"acknowledged_warning_codes": ["RULE_SET_TECHNICAL_DEFAULT"]},
            ids=rid,
            **if_match(cur["row_version"]),
        ),
        f"{RUN}/approve",
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "SCENARIO_NOT_COMMITTABLE",
    )
    rej = ok(
        call(
            c["plm"],
            "post",
            f"{RUN}/reject",
            {"reason": "رد ساختگی"},
            ids=rid,
            **if_match(cur["row_version"]),
        ),
        f"{RUN}/reject",
    )
    assert rej["approval_status"] == "REJECTED"
    # cancel a queued run (no worker pass): CANCELLED, never a partial plan
    sc_now = ok(call(c["viewer"], "get", SC, ids=sid), SC, "get")
    q = ok(
        call(c["po"], "post", RUNS, {}, ids=sid, **idem(**if_match(sc_now["row_version"]))), RUNS, status=202
    )
    CX = f"{RUN}/cancel"
    cx = ok(
        call(
            c["po"],
            "post",
            CX,
            {"reason": "لغو ساختگی"},
            ids={"run_id": q["run_id"]},
            **if_match(q["row_version"]),
        ),
        CX,
    )
    assert cx["state"] == "CANCELLED"
    # scenario scope / archive
    sc_now = ok(call(c["viewer"], "get", SC, ids=sid), SC, "get")
    r = call(
        c["po"],
        "patch",
        SC,
        {"order_line_ids": [str(w.order_line_ids[0])], "status": "ARCHIVED"},
        ids=sid,
        **if_match(sc_now["row_version"]),
    )
    arch = ok(r, SC, "patch")
    assert arch["status"] == "ARCHIVED" and arch["demand_scope"]["order_line_ids"] == [
        str(w.order_line_ids[0])
    ]
    # planning estimates live only in a WHAT_IF_UNVERIFIED scenario; approved by another holder
    un, _v = _new_scenario(c["po"], w, "WHAT_IF_UNVERIFIED")
    ES = f"{SC}/estimates"
    est = {
        "opc_operation_id": str(w.ops["10"].pk),
        "style_revision_id": str(w.style_rev.pk),
        "durations": {
            "person_min_per_unit": "5",
            "machine_min_per_unit": None,
            "setup_person_min_per_batch": None,
            "setup_machine_min_per_batch": None,
            "wait_calendar_min": None,
        },
        "confidence": "LOW",
        "basis_text": "برآورد ساختگی",
    }
    refused(
        call(c["po"], "post", ES, est, ids=sid, **idem()), ES, "post", 409, "STATE_TRANSITION_NOT_ALLOWED"
    )
    e = ok(call(c["po"], "post", ES, est, ids={"scenario_id": un["scenario_id"]}, **idem()), ES, status=201)
    assert e["durations"]["person_min_per_unit"] == "5" and e["durations"]["machine_min_per_unit"] is None
    EA = f"{PL}/estimates/{{estimate_id}}/approve"
    refused(
        call(c["owner"], "post", EA, {}, ids={"estimate_id": e["estimate_id"]}, **if_match(e["row_version"])),
        EA,
        "post",
        403,
        "ACCESS_DENIED",
    )
    assert (
        ok(
            call(
                c["plm"], "post", EA, {}, ids={"estimate_id": e["estimate_id"]}, **if_match(e["row_version"])
            ),
            EA,
        )["status"]
        == "APPROVED"
    )
    # FastTrack: requested; approval closed by DEC-014 (a); reject / withdraw work
    FT = f"{PL}/fasttrack-requests"
    serial = str(w.serials[0].pk)
    f = ok(
        call(c["cm"], "post", FT, {"serial_id": serial, "reason": "فوریت ساختگی"}, **idem()), FT, status=201
    )
    fid = {"fasttrack_request_id": f["fasttrack_request_id"]}
    FA = f"{FT}/{{fasttrack_request_id}}/approve"
    refused(
        call(c["plm"], "post", FA, {"impact_run_id": run["run_id"]}, ids=fid, **if_match(f["row_version"])),
        FA,
        "post",
        409,
        "RULE_NOT_APPROVED",
        "FASTTRACK_RULE_NOT_APPROVED",
    )
    FW = f"{FT}/{{fasttrack_request_id}}/withdraw"
    refused(
        call(c["po"], "post", FW, {"reason": "انصراف ساختگی"}, ids=fid, **if_match(f["row_version"])),
        FW,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
    )
    assert (
        ok(call(c["cm"], "post", FW, {"reason": "انصراف ساختگی"}, ids=fid, **if_match(f["row_version"])), FW)[
            "status"
        ]
        == "WITHDRAWN"
    )
    f2_ = ok(
        call(c["cm"], "post", FT, {"serial_id": serial, "reason": "فوریت ساختگی ۲"}, **idem()), FT, status=201
    )
    FR = f"{FT}/{{fasttrack_request_id}}/reject"
    rj = ok(
        call(
            c["plm"],
            "post",
            FR,
            {"reason": "رد ساختگی"},
            ids={"fasttrack_request_id": f2_["fasttrack_request_id"]},
            **if_match(f2_["row_version"]),
        ),
        FR,
    )
    assert rj["status"] == "REJECTED"
    assert len(ok(call(c["viewer"], "get", FT, params={"status": "REJECTED"}), FT, "get")["items"]) == 1


# ======================================================================== cross-cutting: rate limit, worker
@override_settings(
    ALEEKHAN_THROTTLE_RATES={
        "anon": "1000/min",
        "principal": "3/min",
        "health": "1000/min",
        "login_ip": "1000/min",
        "login_user": "1000/min",
    }
)
def test_rate_limit_and_request_id_on_a_phase05_read(p: dict[str, Who]) -> None:
    c = session_client(p["viewer"].user)
    L = f"{PL}/programs"
    rid = str(uuid.uuid4())
    r = call(c, "get", L, HTTP_X_REQUEST_ID=rid)
    assert r["X-Request-ID"] == rid and ok(r, L, "get")["items"] == []
    for _ in range(2):
        assert call(c, "get", L).status_code == 200
    r = call(c, "get", L)
    refused(r, L, "get", 429, "RATE_LIMITED")
    assert int(r["Retry-After"]) >= 1
    assert call(session_client(p["plm"].user), "get", L).status_code == 200  # its own bucket


def test_worker_command_status_and_stale_runs(p: dict[str, Who]) -> None:
    out = io.StringIO()
    call_command("run_capacity_solves", "--status", stdout=out)
    assert json.loads(out.getvalue()) == {"runs_by_state": {}}
    out = io.StringIO()
    call_command("run_capacity_solves", "--stale-only", stdout=out)
    assert json.loads(out.getvalue()) == {"picked": 0, "stale_failed": 0}
    assert run_worker() == {"failed": 0, "picked": 0, "stale_failed": 0}
