#!/usr/bin/env python3
"""Verify the PHASE_04 invariants of a (restored / rolled-forward) drill database (PHASE_04 / 04.7).

Read-only plain SELECTs over the connected database (libpq env, ``PGDATABASE``); refuses any database whose
name does not start with ``aleekhan_drill_`` / ``test_aleekhan_drill_``. Prints ONE JSON object (counts and
check results only - no value, no name, no code, no hash) and exits 1 if any check fails.

Checks (DEC-076 (a) Rahkaran read-only import, BOM-01 / BOM-02 tree and lines, DEC-010 (a) OPC DAG, TC02 /
INV-04-11 append-only observations, DEC-031 (a) dry run only, DEC-074 (a) matrix v4.0):

* the Rahkaran item source is READ_ONLY and has an APPLIED batch; every material item of the
  ``rahkaran_item`` namespace points to a batch of that source and a staging row;
* every APPROVED BOM revision has exactly one root (PRODUCT), was decided by another person than its maker,
  and every line of it is RESOLVED with a net quantity, a unit and a stated waste source;
* every APPROVED OPC revision was decided by another person than its maker and its dependency graph is acyclic
  (no operation reaches itself);
* every observation belongs to a study, has an observer and no operator identity column exists; corrections
  are numbered 1..n per observation without a gap;
* the legacy BOM source has no APPLIED batch (apply closed); every column map belongs to a VALIDATED import
  whose batch is VALIDATED, and every VALIDATED import has a SUCCEEDED ``bom_import_dry_run`` job run;
* matrix v4.0: 25 PHASE_04 permissions, the publish of a time standard held by ``production_manager`` only
  before matrix v6.3 (0062, DEC-011 signed sheet item 5: planning publishes) and by ``planning_manager`` only
  once 0062 is applied;
* the ``bom_import_dry_run`` job type exists.

``VERIFY_EXPECT_MAP=0`` (the rollback rehearsal seed without a dry run) does not require a column map.

Usage: python ops/backup/drill_verify_phase04.py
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
    "rahkaran_source_read_only_and_applied": """
        SELECT EXISTS (SELECT 1 FROM platform_integration_source s
                         JOIN platform_import_batch b ON b.source_id = s.id
                        WHERE s.code = 'rahkaran_item_list_xlsx' AND s.direction = 'READ_ONLY'
                          AND b.status = 'APPLIED')""",
    "rahkaran_items_have_provenance": """
        SELECT EXISTS (SELECT 1 FROM material_item WHERE code_namespace = 'rahkaran_item')
           AND NOT EXISTS (SELECT 1 FROM material_item m
                             LEFT JOIN platform_import_batch b ON b.id = m.import_batch_id
                             LEFT JOIN platform_integration_source s ON s.id = b.source_id
                            WHERE m.code_namespace = 'rahkaran_item'
                              AND (s.code IS DISTINCT FROM 'rahkaran_item_list_xlsx'
                                   OR m.staging_row_id IS NULL))""",
    "approved_bom_one_root_and_maker_checker": """
        SELECT EXISTS (SELECT 1 FROM engineering_bom_revision WHERE status = 'APPROVED')
           AND NOT EXISTS (SELECT 1 FROM engineering_bom_revision r
                            WHERE r.status = 'APPROVED'
                              AND (r.decided_by_id IS NULL OR r.decided_by_id = r.created_by_id
                                   OR (SELECT count(*) FROM engineering_bom_node n
                                        WHERE n.bom_revision_id = r.id AND n.parent_node_id IS NULL
                                          AND n.node_kind = 'PRODUCT') <> 1))""",
    "approved_bom_lines_complete": """
        SELECT NOT EXISTS (SELECT 1 FROM engineering_bom_line l
                             JOIN engineering_bom_revision r ON r.id = l.bom_revision_id
                            WHERE r.status = 'APPROVED'
                              AND (l.resolution <> 'RESOLVED' OR l.material_id IS NULL OR l.net_qty IS NULL
                                   OR l.qty_uom_id IS NULL OR l.waste_source = 'UNKNOWN'))""",
    "approved_opc_acyclic_and_maker_checker": """
        WITH RECURSIVE reach(start_id, op_id, depth) AS (
            SELECT d.predecessor_id, d.successor_id, 1 FROM engineering_opc_dependency d
              JOIN engineering_opc_revision r ON r.id = d.opc_revision_id WHERE r.status = 'APPROVED'
            UNION
            SELECT reach.start_id, d.successor_id, reach.depth + 1 FROM reach
              JOIN engineering_opc_dependency d ON d.predecessor_id = reach.op_id
             WHERE reach.depth < 1000)
        SELECT EXISTS (SELECT 1 FROM engineering_opc_revision WHERE status = 'APPROVED')
           AND NOT EXISTS (SELECT 1 FROM reach WHERE start_id = op_id)
           AND NOT EXISTS (SELECT 1 FROM engineering_opc_revision
                            WHERE status = 'APPROVED'
                              AND (decided_by_id IS NULL OR decided_by_id = created_by_id))""",
    "observations_in_studies_without_operator_identity": """
        SELECT EXISTS (SELECT 1 FROM engineering_time_observation)
           AND NOT EXISTS (SELECT 1 FROM engineering_time_observation o
                             LEFT JOIN engineering_time_study s ON s.id = o.time_study_id
                            WHERE s.id IS NULL OR o.observer_id IS NULL)
           AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                            WHERE table_name = 'engineering_time_observation'
                              AND column_name ~ 'operator_(id|name|code)|personnel|employee')""",
    "corrections_numbered_without_gap": """
        SELECT EXISTS (SELECT 1 FROM engineering_time_observation_correction)
           AND NOT EXISTS (SELECT observation_id FROM engineering_time_observation_correction
                            GROUP BY observation_id
                           HAVING min(sequence_no) <> 1 OR max(sequence_no) <> count(*))""",
    "legacy_bom_never_applied": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_import_batch b
                             JOIN platform_integration_source s ON s.id = b.source_id
                            WHERE s.code = 'legacy_bom_xlsx' AND b.status = 'APPLIED')
           AND NOT EXISTS (SELECT 1 FROM engineering_bom_import WHERE state = 'APPLIED')""",
    "column_maps_on_validated_imports": """
        SELECT NOT EXISTS (SELECT 1 FROM engineering_bom_import_column_map m
                             JOIN engineering_bom_import i ON i.id = m.bom_import_id
                             JOIN platform_import_batch b ON b.id = m.import_batch_id
                            WHERE i.state <> 'VALIDATED' OR b.status <> 'VALIDATED'
                               OR b.file_sha256 <> i.source_sha256)""",
    "validated_imports_have_a_succeeded_dry_run": """
        SELECT NOT EXISTS (SELECT 1 FROM engineering_bom_import i
                            WHERE i.state = 'VALIDATED'
                              AND NOT EXISTS (
                                  SELECT 1 FROM platform_job_run j
                                   WHERE j.job_type = 'bom_import_dry_run' AND j.state = 'SUCCEEDED'
                                     AND j.task_key LIKE 'bom_import_dry_run:' || i.id::text || ':%'))""",
    "matrix_v40_publish_by_one_role_only": """
        SELECT (SELECT count(*) FROM platform_permission WHERE matrix_version = '4.0') = 25
           AND (SELECT string_agg(r.code, ',' ORDER BY r.code) FROM platform_role_permission rp
                  JOIN platform_role r ON r.id = rp.role_id
                 WHERE rp.permission_action = 'engineering.time_standard.publish')
               = CASE WHEN EXISTS (SELECT 1 FROM django_migrations
                                    WHERE app = 'platform_core' AND name = '0062_dec011_matrix_v63')
                      THEN 'planning_manager' ELSE 'production_manager' END""",
    "bom_dry_run_job_type_seeded": """
        SELECT EXISTS (SELECT 1 FROM platform_job_definition WHERE job_type = 'bom_import_dry_run')""",
}
COUNTS: dict[str, str] = {
    "material_items": "SELECT count(*) FROM material_item",
    "material_uoms": "SELECT count(*) FROM material_uom",
    "rahkaran_batches_applied": (
        "SELECT count(*) FROM platform_import_batch b "
        "JOIN platform_integration_source s ON s.id = b.source_id "
        "WHERE s.code = 'rahkaran_item_list_xlsx' AND b.status = 'APPLIED'"
    ),
    "bom_revisions_approved": "SELECT count(*) FROM engineering_bom_revision WHERE status = 'APPROVED'",
    "bom_nodes": "SELECT count(*) FROM engineering_bom_node",
    "bom_lines": "SELECT count(*) FROM engineering_bom_line",
    "opc_revisions_approved": "SELECT count(*) FROM engineering_opc_revision WHERE status = 'APPROVED'",
    "opc_operations": "SELECT count(*) FROM engineering_opc_operation",
    "opc_dependencies": "SELECT count(*) FROM engineering_opc_dependency",
    "time_studies": "SELECT count(*) FROM engineering_time_study",
    "time_observations": "SELECT count(*) FROM engineering_time_observation",
    "observation_corrections": "SELECT count(*) FROM engineering_time_observation_correction",
    "bom_imports": "SELECT count(*) FROM engineering_bom_import",
    "column_maps": "SELECT count(*) FROM engineering_bom_import_column_map",
    "dry_run_job_runs": "SELECT count(*) FROM platform_job_run WHERE job_type = 'bom_import_dry_run'",
    "phase04_events": (
        "SELECT count(*) FROM platform_outbox_event WHERE event_type ~ '^material\\.' "
        "OR event_type ~ '^engineering\\.(bom|opc|time|material_role|bom_import|bom_column_map)'"
    ),
}


def main() -> int:
    name = str(connection.settings_dict.get("NAME") or "")
    if not name.startswith(("aleekhan_drill_", "test_aleekhan_drill_")):
        print("drill_verify_phase04: refused (database must be [test_]aleekhan_drill_*)", file=sys.stderr)
        return 2
    expect_map = os.environ.get("VERIFY_EXPECT_MAP", "1") != "0"
    out: dict[str, Any] = {"counts": {}, "checks": {}, "expect_map": expect_map}
    with connection.cursor() as cur:
        for key, sql in COUNTS.items():
            cur.execute(sql)
            out["counts"][key] = int(cur.fetchone()[0])
        for key, sql in CHECKS.items():
            cur.execute(sql)
            out["checks"][key] = bool(cur.fetchone()[0])
    optional = set() if expect_map else {"column_maps", "dry_run_job_runs"}
    out["counts_nonzero"] = all(v > 0 for k, v in out["counts"].items() if k not in optional)
    out["status"] = "PASS" if all(out["checks"].values()) and out["counts_nonzero"] else "FAIL"
    print(json.dumps(out, sort_keys=True))
    return 0 if out["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
