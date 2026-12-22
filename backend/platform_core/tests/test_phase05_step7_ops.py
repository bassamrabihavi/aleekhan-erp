"""PHASE_05 / 05.7 Security & Ops regressions. Synthetic world only (``phase05_world``, year 2030).

* REV-0560: a planning input lost to a dead letter and then DISCARDED by the owner (the audited, terminal
  ``outbox.discard_dead_letter`` - reason mandatory) no longer counts as a lost input: freshness leaves
  ``INPUT_UNKNOWN``, ``PLANNING_INPUT_LOST`` clears in ``job_status``; the business consequence stays visible
  (the ``INPUT_DELIVERY_FAILED`` repair need stays OPEN -> ``REPAIR_NEEDED``; the DEAD_LETTERED signal row
  stays, append-only). A dead letter that is neither replayed nor discarded still alarms.
* REV-0561: ``capacity_solve_health(using=...)`` passes ``using`` to the lost-input count.
* Job monitoring privacy: the ``capacity_solve`` block of ``job_status`` (JSON + text) carries counts, ages
  and machine error codes only - no scenario code / title, no roster label, no id.
* Solver DoS / scenario spam: ``startScenarioRun`` is rate limited per principal like every endpoint (429
  ``RATE_LIMITED`` + ``Retry-After``; the throttled request queues nothing); the worker template bounds the
  pass (systemd ``MemoryMax`` / ``CPUQuota`` / ``TasksMax``, oneshot, no new privileges).
* The PHASE_05 event families are listed by ``outbox_status``; the ops scripts cover migrations 0046-0050
  (drill, rehearsal scenarios I / J, roles check of the 0050 tables, grants).
"""

from __future__ import annotations

import io
import json
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.test import override_settings

from platform_core.devtools.phase02_engine import Who
from platform_core.engine import outbox as ob
from platform_core.engine.outbox import OutboxPolicy
from platform_core.integration import dispatcher
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.ops import monitoring
from platform_core.ops.monitoring import capacity_solve_health, capacity_solve_verdict, event_families
from platform_core.planning import integration as integ
from platform_core.planning.integration_models import PlanningInputSignal
from platform_core.planning.models import ScenarioRun

from .phase01_api import code, post, session_client
from .test_phase05_integration import _committed_world, _needs, _order_event, _scenario
from .test_phase05_integration import p as p  # pytest fixture

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
REPO = Path(__file__).resolve().parents[3]


def _dead_letter(w: Any, monkeypatch: pytest.MonkeyPatch) -> uuid.UUID:
    import datetime as dt

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("SYNTHETIC permanent failure")

    monkeypatch.setattr(integ, "affected", boom)
    ev = _order_event(w, "changed", change_request_id=str(uuid.uuid4()), kind="DUE_DATE")
    policy = OutboxPolicy(
        max_attempts=1, base_delay=dt.timedelta(milliseconds=1), max_delay=dt.timedelta(seconds=1)
    )
    assert dispatcher.drain(policy=policy).dead_lettered == 1
    monkeypatch.undo()
    return ev


def _job_status() -> dict[str, Any]:
    out = io.StringIO()
    call_command("job_status", "--json", stdout=out)
    body: dict[str, Any] = json.loads(out.getvalue())
    return body


# --------------------------------------------------------------------------------------- REV-0560 / 0561
def test_a_discarded_dead_letter_clears_the_lost_input_but_keeps_the_repair_need(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    w, v = _committed_world(p)
    ev = _dead_letter(w, monkeypatch)
    assert integ.input_freshness()["state"] == "INPUT_UNKNOWN"
    assert "PLANNING_INPUT_LOST" in _job_status()["reasons"]
    # the owner discards the dead letter (server console path: audited, reason mandatory)
    owner = p["owner"].caller.context(None)
    ob.discard_dead_letter(owner, ev, reason="رویداد ساختگی دور انداخته شد؛ برنامه‌ریز بررسی می‌کند")
    assert OutboxEvent.objects.get(event_id=ev).delivery_status == "DISCARDED"
    assert AuditEvent.objects.filter(action="platform.outbox.discard", resource_id=str(ev)).count() == 1
    fr = integ.input_freshness()
    assert fr["delivery"]["lost_inputs"] == 0
    assert fr["state"] == "REPAIR_NEEDED"  # the consequence is still the planner's: the need stays OPEN
    (need,) = _needs(status="OPEN")
    assert (need.reason, need.schedule_version_id) == ("INPUT_DELIVERY_FAILED", v.pk)
    assert PlanningInputSignal.objects.filter(source_event_id=ev, delivery="DEAD_LETTERED").count() == 1
    h = capacity_solve_health()
    assert (h.planning_inputs_lost, h.open_repair_needs) == (0, 1)
    assert "PLANNING_INPUT_LOST" not in capacity_solve_verdict(h)
    assert "PLANNING_INPUT_LOST" not in _job_status()["reasons"]


def test_a_dead_letter_neither_replayed_nor_discarded_still_alarms(
    p: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    w, _v = _committed_world(p)
    ev = _dead_letter(w, monkeypatch)
    assert OutboxEvent.objects.get(event_id=ev).delivery_status == "DEAD_LETTER"
    assert integ._lost_inputs() == 1
    assert capacity_solve_health().planning_inputs_lost == 1
    assert integ.input_freshness()["state"] == "INPUT_UNKNOWN"


def test_capacity_solve_health_passes_using_to_the_lost_input_count(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    real = integ._lost_inputs

    def spy(using: str = "default") -> int:
        seen.append(using)
        return real(using)

    monkeypatch.setattr(integ, "_lost_inputs", spy)
    capacity_solve_health(using="default")
    assert seen == ["default"]
    src = Path(monitoring.__file__).read_text(encoding="utf-8")
    assert "planning_inputs_lost=_lost_inputs(using)" in src


# --------------------------------------------------------------------------------- monitoring privacy
def test_capacity_solve_block_carries_counts_and_codes_only(p: dict[str, Who]) -> None:
    w, _v = _committed_world(p)
    body = _job_status()["capacity_solve"]
    assert set(body) == {
        "queued",
        "running",
        "stale_running",
        "failed_24h",
        "oldest_queued_age_seconds",
        "last_succeeded_at",
        "lease_seconds",
        "backlog_warn_seconds",
        "planning_inputs_lost",
        "open_repair_needs",
    }
    assert body["last_succeeded_at"] is not None and body["queued"] == 0
    text = io.StringIO()
    call_command("job_status", stdout=text)
    blob = json.dumps(body) + text.getvalue()
    uuid_re = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
    assert not uuid_re.search(json.dumps(body))
    run = ScenarioRun.objects.select_related("scenario").first()
    assert run is not None
    for secret in (run.scenario.code, run.scenario.title_fa, *(m.display_label for m in w.members.values())):
        assert secret not in blob
    fam = event_families()
    for family in ("planning", "resource", "workforce", "maintenance"):
        assert family in fam, family


# ----------------------------------------------------------------------------- solver DoS: rate limit
@override_settings(
    ALEEKHAN_THROTTLE_RATES={
        "anon": "1000/min",
        "principal": "2/min",
        "health": "1000/min",
        "login_ip": "1000/min",
        "login_user": "1000/min",
    }
)
def test_scenario_run_starts_are_rate_limited_per_principal(p: dict[str, Who]) -> None:
    from .test_phase05_integration import _world

    w = _world(p)
    plm = session_client(p["plm"].user)
    scs = [_scenario(w, "WHAT_IF") for _ in range(3)]
    before = ScenarioRun.objects.count()
    answers = []
    for sc in scs:
        r = post(
            plm,
            f"/planning/capacity-scenarios/{sc.pk}/runs",
            {},
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            HTTP_IF_MATCH=f'"{sc.row_version}"',
        )
        answers.append(r)
    assert [r.status_code for r in answers[:2]] == [202, 202], [r.content[:200] for r in answers]
    assert answers[2].status_code == 429 and code(answers[2]) == "RATE_LIMITED"
    assert int(answers[2]["Retry-After"]) > 0
    assert ScenarioRun.objects.count() == before + 2  # the throttled request queued nothing


# ----------------------------------------------------------------------------------- ops artefacts
def test_worker_template_bounds_the_solver_pass() -> None:
    unit = (REPO / "ops" / "systemd" / "aleekhan-capacity-solves.service").read_text(encoding="utf-8")
    for line in (
        "Type=oneshot",
        "NoNewPrivileges=yes",
        "MemoryMax=4G",
        "CPUQuota=200%",
        "TasksMax=64",
        "TimeoutStartSec=45min",
    ):
        assert re.search(rf"^{re.escape(line)}$", unit, re.MULTILINE), line
    assert "Password" not in unit and "PGPASSWORD" not in unit  # the connection comes from EnvironmentFile


def test_ops_scripts_cover_the_phase05_migrations() -> None:
    drill = (REPO / "ops" / "backup" / "drill.sh").read_text(encoding="utf-8")
    assert "drill_verify_phase05.py" in drill and "0046-0050" in drill
    rehearsal = (REPO / "ops" / "backup" / "rollback_rehearsal.sh").read_text(encoding="utf-8")
    markers = ("scenario I", "scenario J", "PHASE05_INTEGRATION_ROLLBACK_REFUSED", "PHASE05_ROLLBACK_REFUSED")
    for marker in markers:
        assert marker in rehearsal, marker
    roles = (REPO / "ops" / "db" / "roles_check.sh").read_text(encoding="utf-8")
    assert "planning_repair_need" in roles and "planning_input_signal" in roles
    assert "seed_phase05" in roles and "run_capacity_solves" in roles
    grants = (REPO / "ops" / "db" / "grants.sql").read_text(encoding="utf-8")
    assert re.search(r"REVOKE UPDATE, DELETE ON planning_input_signal FROM", grants)
    assert re.search(r"REVOKE DELETE ON planning_repair_need FROM", grants)
