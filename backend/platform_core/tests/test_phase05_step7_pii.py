"""PHASE_05 / 05.7: roster and absence data stay where they belong (DEC-086 (a), INV-05-14, R-38, DEC-060).

Same approach as the PHASE_02..04 PII tests: a PHASE_05 run with random synthetic markers, then every row of
every public table (``row_to_json``), every log record, every console output and the HTTP read responses are
searched.

The run: a synthetic world (released order, approved OPC, published synthetic standards, a line with an
APPROVED calendar); a roster entry whose display label is renamed through the engine to a marker; a planned
absence of that person (kind and interval only - no reason field exists); a downtime with a reason text
marker; a COMMIT_CANDIDATE run queued over HTTP, executed by the worker command (``run_capacity_solves``),
approved by another person and applied; an upstream change consumed by the 05.6 input consumer; then the
capacity / allocation / schedule / control-tower / freshness reads of every capacity-reading role and the
monitoring commands (``job_status``, ``outbox_status``, ``run_capacity_solves --status``).

Markers and where they may appear:

* the person's display label: only ``workforce_member`` (the roster row) and the roster responses
  (``/resources/workforce``) of a holder of ``resource.workforce.read``; never in an audit value, outbox
  payload, idempotency record, job run, run snapshot / allocation / violation, committed row, signal / repair
  need, log record, console output or another response;
* the downtime reason text: only ``maintenance_downtime`` and the downtime responses
  (``/maintenance/downtimes``), plus the audit row of that use case (``reason`` - the audited justification of
  a maintenance decision, not personal data);
* the person's member id: never in a log record or the console output (monitoring prints counts only).
"""

from __future__ import annotations

import datetime as dt
import io
import logging
import uuid
from typing import Any

import pytest
from django.core.management import call_command

from platform_core.devtools.phase02_engine import Who
from platform_core.integration import dispatcher
from platform_core.maintenance import register as mreg
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.planning import apply as apply_mod
from platform_core.planning import runs
from platform_core.planning.models import ScenarioRun
from platform_core.workforce import roster
from platform_core.workforce.models import WorkforceMember

from .phase01_api import get, post, session_client, with_roles
from .phase05_world import TEHRAN
from .test_phase03_step7_pii import _tables, _word
from .test_phase05_integration import _order_event, _scenario, _world
from .test_phase05_integration import p as p  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
EVIDENCE_TABLES = (
    "platform_audit_event",
    "platform_outbox_event",
    "platform_idempotency_record",
    "platform_job_run",
    "planning_scenario_run",
    "planning_resource_allocation",
    "planning_constraint_violation",
    "planning_operation_instance",
    "planning_committed_allocation",
    "planning_commitment",
    "planning_input_signal",
    "planning_repair_need",
)
ALLOWED: dict[str, set[str]] = {
    "label": {"workforce_member"},
    "downtime_reason": {"maintenance_downtime", "platform_audit_event"},
}
READS = (
    "/planning/capacity/available?first_day=2030-03-04&last_day=2030-03-06",
    "/planning/operation-schedule?from=2030-03-03T20:30:00Z&to=2030-03-07T20:30:00Z",
    "/planning/control-tower",
    "/planning/input-freshness",
    "/planning/repair-needs",
    "/planning/schedule-versions",
    "/planning/commitments",
    "/maintenance/machines",
)


def test_roster_label_and_absence_never_leave_their_place(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    caplog.set_level(logging.DEBUG)
    m = {"label": f"SYN{_word()}", "downtime_reason": f"SYN{_word()}"}
    w = _world(p)
    pm, plm, po = p["pm"], p["plm"], p["po"]
    member = w.members["A"]
    member = roster.update_member(
        pm.caller, member.pk, expected_version=member.row_version, display_label=f"نفر {m['label']}"
    )
    roster.record_absence(
        pm.caller,
        member.pk,
        start_at=dt.datetime(2030, 3, 5, 8, 0, tzinfo=TEHRAN),
        end_at=dt.datetime(2030, 3, 5, 10, 0, tzinfo=TEHRAN),
        kind="PLANNED_LEAVE",
    )
    mreg.record_downtime(
        pm.caller,
        machine_id=w.machines["M1"].pk,
        kind="PLANNED_SERVICE",
        reason_text=f"سرویس {m['downtime_reason']}",
        start_at=dt.datetime(2030, 3, 20, 8, 0, tzinfo=TEHRAN),
        estimated_recovery_at=dt.datetime(2030, 3, 20, 9, 0, tzinfo=TEHRAN),
    )
    dispatcher.drain()

    # a run queued over HTTP, executed by the worker command, approved by another person, applied
    sc = _scenario(w, "COMMIT_CANDIDATE")
    c_plm = session_client(plm.user)
    r = post(
        c_plm,
        f"/planning/capacity-scenarios/{sc.pk}/runs",
        {},
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        HTTP_IF_MATCH=f'"{sc.row_version}"',
    )
    assert r.status_code == 202, r.content[:300]
    console = io.StringIO()
    call_command("run_capacity_solves", stdout=console)
    run = ScenarioRun.objects.get(scenario=sc)
    assert run.state == "SUCCEEDED", (run.state, run.error_code)
    run = runs.decide_scenario_run(
        p["plm2"].caller, run.pk, approve=True, expected_version=run.row_version, acknowledge_warnings=True
    )
    apply_mod.apply_scenario_run(po.caller, run.pk, expected_version=run.row_version)
    _order_event(w, "changed", change_request_id=str(uuid.uuid4()), kind="DUE_DATE")
    dispatcher.drain()

    # reads by every capacity / schedule reading role, the roster read by a holder
    bodies: dict[str, str] = {}
    for role in (
        "owner_admin",
        "management_viewer",
        "planning_officer",
        "planning_manager",
        "production_manager",
        "maintenance_officer",
    ):
        c = session_client(with_roles(role))
        for path in READS:
            resp = get(c, path)
            assert resp.status_code in (200, 403), (role, path, resp.status_code, resp.content[:200])
            bodies[f"{role} {path}"] = resp.content.decode("utf-8")
    c_pm = session_client(pm.user)
    roster_body = get(c_pm, "/resources/workforce").content.decode("utf-8")
    downtimes_body = get(c_pm, "/maintenance/downtimes").content.decode("utf-8")
    assert get(session_client(with_roles("management_viewer")), "/resources/workforce").status_code == 403

    call_command("job_status", stdout=console)
    call_command("job_status", "--json", stdout=console)
    call_command("outbox_status", stdout=console)
    call_command("run_capacity_solves", "--status", stdout=console)

    # the evidence tables are populated, so the scan below is meaningful
    assert AuditEvent.objects.filter(action__startswith="workforce.").count() >= 2
    assert OutboxEvent.objects.filter(event_type__startswith="workforce.absence").exists()
    assert OutboxEvent.objects.filter(event_type="planning.schedule_version.committed").exists()
    assert WorkforceMember.objects.filter(display_label__contains=m["label"]).count() == 1

    tables = _tables()
    logs = "\n".join(f"{rec.getMessage()} {rec.__dict__}" for rec in caplog.records)
    out = console.getvalue()
    assert "capacity_solve" in out
    for name, value in m.items():
        found = {t for t, text in tables.items() if value in text}
        allowed = ALLOWED[name]
        assert found <= allowed, f"marker {name} found in {sorted(found - allowed)}"
        assert found, f"marker {name} was not stored at all (the scan would prove nothing)"
        if name == "label":
            assert not found & set(EVIDENCE_TABLES), name
        assert value not in logs, f"marker {name} found in the log records"
        assert value not in out, f"marker {name} found in the console output"
        leaked = [k for k, text in bodies.items() if value in text]
        assert leaked == [], f"marker {name} found in the responses {leaked}"
    # the downtime reason is audited as the justification of the maintenance decision, nothing else
    audit_hits = [
        a.action
        for a in AuditEvent.objects.all()
        if m["downtime_reason"] in f"{a.before} {a.after} {a.scope} {a.reason}"
    ]
    assert set(audit_hits) <= {"maintenance.downtime.record"}, audit_hits
    # the roster read of a holder shows the label (pseudonym allowed, DEC-086 (a)); downtimes show the reason
    assert m["label"] in roster_body
    assert m["downtime_reason"] in downtimes_body
    # the member id is an id, but monitoring output and logs never list person ids
    assert str(member.pk) not in out and str(member.pk) not in logs
