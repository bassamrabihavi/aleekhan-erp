#!/usr/bin/env python3
"""Verify the PHASE_05 invariants of a (restored / rolled-forward) drill database (PHASE_05 / 05.7).

Read-only plain SELECTs over the connected database (libpq env, ``PGDATABASE``); refuses any database whose
name does not start with ``aleekhan_drill_`` / ``test_aleekhan_drill_``. Prints ONE JSON object (counts and
check results only - no value, no label, no code, no hash) and exits 1 if any check fails.

Checks (Gate (a) zero person / machine overlap, Gate (b) WHAT_IF output never committed, DEC-085 (a) no FIRM
commitment under a TECHNICAL_DEFAULT rule set, maker != checker on calendars / skills / runs, DEC-086 (a)
roster minimisation, 05.6 staging / repair-need queue, DEC-084 matrix v5.0):

* exactly one COMMITTED schedule version; its source run SUCCEEDED, was APPROVED by another person than its
  creator, is not a WHAT_IF kind, and its committed allocations / operation instances belong to it;
* no two committed allocations of one resource (kind, id, slot) overlap in time (the 0047 exclusion, checked
  again by SQL after the restore);
* every commitment of a version solved under a TECHNICAL_DEFAULT rule set is TENTATIVE (never FIRM);
* every APPROVED calendar revision and skill validity was decided by another person than its maker;
* no roster / absence column of an HR, contact or reason kind exists (no salary, phone, e-mail, national id,
  address, birth date, absence reason; the skill approver's ``decision_reason`` is maker-checker evidence);
* every planning input signal points to an outbox event; every repair need points to a schedule version and
  OPEN needs only to the COMMITTED one;
* matrix v5.0: 29 permissions, ``planning.schedule.apply`` held by ``planning_officer`` and
  ``planning_manager`` only; the ``capacity_solve`` job type exists.

``VERIFY_EXPECT_SIGNALS=0`` (the rollback rehearsal seed of scenario J: the outbox was not drained) does not
require signals / repair needs.

Usage: python ops/backup/drill_verify_phase05.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aleekhan.settings")

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

CHECKS: dict[str, str] = {
    "one_committed_version_from_an_approved_committable_run": """
        SELECT (SELECT count(*) FROM planning_schedule_version WHERE status = 'COMMITTED') = 1
           AND NOT EXISTS (SELECT 1 FROM planning_schedule_version v
                             JOIN planning_scenario_run r ON r.id = v.source_run_id
                            WHERE v.status = 'COMMITTED'
                              AND (r.state <> 'SUCCEEDED' OR r.approval_status <> 'APPROVED'
                                   OR r.decided_by_id IS NULL OR r.decided_by_id = r.created_by_id
                                   OR r.scenario_kind LIKE 'WHAT_IF%'))""",
    "what_if_output_never_committed": """
        SELECT NOT EXISTS (SELECT 1 FROM planning_schedule_version v
                             JOIN planning_scenario_run r ON r.id = v.source_run_id
                            WHERE r.scenario_kind LIKE 'WHAT_IF%')
           AND NOT EXISTS (SELECT 1 FROM planning_commitment c
                             JOIN planning_schedule_version v ON v.id = c.schedule_version_id
                             JOIN planning_scenario_run r ON r.id = v.source_run_id
                            WHERE r.scenario_kind LIKE 'WHAT_IF%')""",
    "committed_allocations_never_overlap_per_resource": """
        SELECT EXISTS (SELECT 1 FROM planning_committed_allocation)
           AND NOT EXISTS (SELECT 1 FROM planning_committed_allocation a
                             JOIN planning_committed_allocation b
                               ON a.resource_kind = b.resource_kind AND a.resource_id = b.resource_id
                              AND a.slot_no = b.slot_no AND a.schedule_version_id = b.schedule_version_id
                              AND a.id < b.id AND a.start_at < b.end_at AND b.start_at < a.end_at)""",
    "committed_rows_belong_to_their_version": """
        SELECT NOT EXISTS (SELECT 1 FROM planning_committed_allocation a
                             JOIN planning_operation_instance o ON o.id = a.operation_instance_id
                            WHERE o.schedule_version_id <> a.schedule_version_id)""",
    "no_firm_commitment_under_a_technical_default_rule_set": """
        SELECT EXISTS (SELECT 1 FROM planning_commitment)
           AND NOT EXISTS (SELECT 1 FROM planning_commitment c
                             JOIN planning_schedule_version v ON v.id = c.schedule_version_id
                             JOIN planning_scenario_run r ON r.id = v.source_run_id
                            WHERE r.rule_set_status = 'TECHNICAL_DEFAULT' AND c.firmness <> 'TENTATIVE')""",
    "calendars_and_skills_decided_by_another_person": """
        SELECT EXISTS (SELECT 1 FROM resource_calendar_revision WHERE status = 'APPROVED')
           AND NOT EXISTS (SELECT 1 FROM resource_calendar_revision
                            WHERE status = 'APPROVED'
                              AND (decided_by_id IS NULL OR decided_by_id = created_by_id))
           AND NOT EXISTS (SELECT 1 FROM workforce_skill_validity
                            WHERE status = 'APPROVED'
                              AND (decided_by_id IS NULL OR decided_by_id = proposed_by_id))""",
    "roster_and_absence_minimal": """
        SELECT NOT EXISTS (
            SELECT 1 FROM information_schema.columns
             WHERE table_schema = 'public'
               AND table_name IN ('workforce_member', 'workforce_planned_absence',
                                  'workforce_shift_assignment', 'workforce_skill_validity')
               AND column_name ~ ('(salary|wage|phone|mobile|email|national|address|birth|reason|contract'
                                  || '|personnel_no|performance)')
               -- the approver's decision note on a skill (maker-checker evidence), not an HR field
               AND NOT (table_name = 'workforce_skill_validity' AND column_name = 'decision_reason'))""",
    "signals_point_to_outbox_events": """
        SELECT NOT EXISTS (SELECT 1 FROM planning_input_signal s
                            WHERE NOT EXISTS (SELECT 1 FROM platform_outbox_event e
                                               WHERE e.event_id = s.source_event_id))""",
    "open_repair_needs_only_on_the_committed_version": """
        SELECT NOT EXISTS (SELECT 1 FROM planning_repair_need n
                             JOIN planning_schedule_version v ON v.id = n.schedule_version_id
                            WHERE n.status = 'OPEN' AND v.status <> 'COMMITTED')""",
    "matrix_v50_apply_by_planning_officer_and_manager_only": """
        SELECT (SELECT count(*) FROM platform_permission WHERE matrix_version = '5.0') = 29
           AND (SELECT string_agg(r.code, ',' ORDER BY r.code) FROM platform_role_permission rp
                  JOIN platform_role r ON r.id = rp.role_id
                 WHERE rp.permission_action = 'planning.schedule.apply')
               = 'planning_manager,planning_officer'""",
    "capacity_solve_job_type_seeded": """
        SELECT EXISTS (SELECT 1 FROM platform_job_definition WHERE job_type = 'capacity_solve')""",
}
COUNTS: dict[str, str] = {
    "lines": "SELECT count(*) FROM resource_line",
    "calendar_revisions_approved": (
        "SELECT count(*) FROM resource_calendar_revision WHERE status = 'APPROVED'"
    ),
    "calendar_shifts": "SELECT count(*) FROM resource_calendar_shift",
    "roster_entries": "SELECT count(*) FROM workforce_member",
    "shift_assignments": "SELECT count(*) FROM workforce_shift_assignment",
    "skills_approved": "SELECT count(*) FROM workforce_skill_validity WHERE status = 'APPROVED'",
    "planned_absences": "SELECT count(*) FROM workforce_planned_absence",
    "machines": "SELECT count(*) FROM maintenance_machine",
    "downtimes": "SELECT count(*) FROM maintenance_downtime",
    "programs": "SELECT count(*) FROM planning_program",
    "program_versions": "SELECT count(*) FROM planning_program_version",
    "forecast_lines": "SELECT count(*) FROM planning_forecast_line",
    "scenarios": "SELECT count(*) FROM planning_capacity_scenario",
    "scenario_runs_succeeded": "SELECT count(*) FROM planning_scenario_run WHERE state = 'SUCCEEDED'",
    "run_allocations": "SELECT count(*) FROM planning_resource_allocation",
    "violations": "SELECT count(*) FROM planning_constraint_violation",
    "schedule_versions": "SELECT count(*) FROM planning_schedule_version",
    "operation_instances": "SELECT count(*) FROM planning_operation_instance",
    "committed_allocations": "SELECT count(*) FROM planning_committed_allocation",
    "commitments": "SELECT count(*) FROM planning_commitment",
    "capacity_solve_job_runs": "SELECT count(*) FROM platform_job_run WHERE job_type = 'capacity_solve'",
    "input_signals": "SELECT count(*) FROM planning_input_signal",
    "repair_needs_open": "SELECT count(*) FROM planning_repair_need WHERE status = 'OPEN'",
    "phase05_events": (
        "SELECT count(*) FROM platform_outbox_event "
        "WHERE event_type ~ '^(planning|resource|workforce|maintenance)\\.'"
    ),
}
OPTIONAL_WITHOUT_SIGNALS = {"input_signals", "repair_needs_open"}


def main() -> int:
    name = str(connection.settings_dict.get("NAME") or "")
    if not name.startswith(("aleekhan_drill_", "test_aleekhan_drill_")):
        print("drill_verify_phase05: refused (database must be [test_]aleekhan_drill_*)", file=sys.stderr)
        return 2
    expect_signals = os.environ.get("VERIFY_EXPECT_SIGNALS", "1") != "0"
    out: dict[str, Any] = {"counts": {}, "checks": {}, "expect_signals": expect_signals}
    with connection.cursor() as cur:
        for key, sql in COUNTS.items():
            cur.execute(sql)
            out["counts"][key] = int(cur.fetchone()[0])
        for key, sql in CHECKS.items():
            cur.execute(sql)
            out["checks"][key] = bool(cur.fetchone()[0])
    optional = set() if expect_signals else OPTIONAL_WITHOUT_SIGNALS
    out["counts_nonzero"] = all(v > 0 for k, v in out["counts"].items() if k not in optional)
    out["status"] = "PASS" if all(out["checks"].values()) and out["counts_nonzero"] else "FAIL"
    print(json.dumps(out, sort_keys=True))
    return 0 if out["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
