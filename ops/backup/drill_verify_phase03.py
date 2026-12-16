#!/usr/bin/env python3
"""Verify the PHASE_03 invariants of a (restored / rolled-forward) drill database (PHASE_03 / 03.7).

Read-only plain SELECTs over the connected database (libpq env, ``PGDATABASE``); refuses any database whose
name does not start with ``aleekhan_drill_`` / ``test_aleekhan_drill_``. Prints ONE JSON object (counts and
check results only - no value, no name, no code, no hash) and exits 1 if any check fails.

Checks (T12 all-or-nothing publication, DEC-073 (a) attempt chain of 0038, REV-0334 / REV-0336 of 0037,
DEC-009 cliche conflicts):

* every SUCCEEDED extraction run published exactly ``candidate_count`` candidates and has a SUCCEEDED
  ``dxf_extraction`` job run; every FAILED run has an error code and no candidate;
* attempt chain: attempt 1 has no predecessor; attempt n > 1 continues a FAILED run of the same artifact,
  bytes, rule and parser version with attempt n - 1; at most 3 attempts; one re-queue per failed run;
* an APPLIED die-tracker batch with entries; its register rows carry the row number and the formula flag
  (0037); LEGACY registry codes are 14 ASCII digits;
* every ACTIVE die-code rule read its golden run from an APPLIED tracker batch whose hash equals the rule's
  source hash, with every formula row matched and nothing skipped (0037 activation CHECK);
* every OPEN cliche conflict has at least two DISPUTED variants;
* the ``dxf_extraction`` job type exists.

``VERIFY_EXPECT_RETRY=0`` (the rollback rehearsal seed without the attempt 2) does not require a re-queued
run.

Usage: python ops/backup/drill_verify_phase03.py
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
    "succeeded_runs_published_their_candidates": """
        SELECT NOT EXISTS (SELECT 1 FROM engineering_dxf_extraction_run r
                            WHERE r.state = 'SUCCEEDED'
                              AND (r.candidate_count IS DISTINCT FROM (
                                       SELECT count(*) FROM engineering_die_candidate c
                                        WHERE c.extraction_run_id = r.id)
                                   OR NOT EXISTS (SELECT 1 FROM platform_job_run j
                                                   WHERE j.id = r.job_run_id AND j.job_type = 'dxf_extraction'
                                                     AND j.state = 'SUCCEEDED')))""",
    "failed_runs_published_nothing": """
        SELECT NOT EXISTS (SELECT 1 FROM engineering_dxf_extraction_run r
                            WHERE r.state = 'FAILED'
                              AND (r.error_code = '' OR EXISTS (SELECT 1 FROM engineering_die_candidate c
                                                                 WHERE c.extraction_run_id = r.id)))""",
    "attempt_chain_valid": """
        SELECT NOT EXISTS (SELECT 1 FROM engineering_dxf_extraction_run r
                             LEFT JOIN engineering_dxf_extraction_run p ON p.id = r.retry_of_id
                            WHERE r.attempt_no NOT BETWEEN 1 AND 3
                               OR (r.attempt_no = 1 AND r.retry_of_id IS NOT NULL)
                               OR (r.attempt_no > 1 AND (p.id IS NULL OR p.state <> 'FAILED'
                                   OR p.dxf_artifact_id <> r.dxf_artifact_id
                                   OR p.source_sha256 <> r.source_sha256
                                   OR p.rule_version <> r.rule_version OR p.parser_version <> r.parser_version
                                   OR p.attempt_no <> r.attempt_no - 1)))
           AND NOT EXISTS (SELECT retry_of_id FROM engineering_dxf_extraction_run
                            WHERE retry_of_id IS NOT NULL GROUP BY retry_of_id HAVING count(*) > 1)""",
    "tracker_batch_applied_with_register_rows": """
        SELECT EXISTS (SELECT 1 FROM platform_import_batch b
                         JOIN platform_integration_source s ON s.id = b.source_id
                        WHERE s.code = 'legacy_die_tracker_xlsx' AND b.status = 'APPLIED'
                          AND EXISTS (SELECT 1 FROM engineering_die_tracker_entry e
                                       WHERE e.import_batch_id = b.id AND e.source_row_no IS NOT NULL
                                         AND e.formula_built IS NOT NULL))""",
    "legacy_codes_are_14_digits": """
        SELECT NOT EXISTS (SELECT 1 FROM engineering_die_code WHERE code !~ '^[0-9]{14}$')""",
    "active_rule_golden_from_applied_tracker_batch": """
        SELECT EXISTS (SELECT 1 FROM engineering_die_code_rule_revision WHERE status = 'ACTIVE')
           AND NOT EXISTS (SELECT 1 FROM engineering_die_code_rule_revision r
                             LEFT JOIN platform_import_batch b ON b.id = r.golden_batch_id
                            WHERE r.status = 'ACTIVE'
                              AND (b.id IS NULL OR b.status <> 'APPLIED'
                                   OR b.file_sha256 <> r.source_workbook_sha256
                                   OR r.golden_source_sha256 <> r.source_workbook_sha256
                                   OR r.golden_skipped <> 0
                                   OR r.golden_matched <> r.golden_total))""",
    "open_cliche_conflicts_have_variants": """
        SELECT EXISTS (SELECT 1 FROM engineering_cliche_conflict WHERE status = 'OPEN')
           AND NOT EXISTS (SELECT 1 FROM engineering_cliche_conflict c
                            WHERE c.status = 'OPEN'
                              AND (SELECT count(*) FROM engineering_cliche_conflict_variant v
                                    JOIN engineering_cliche x ON x.id = v.cliche_id
                                   WHERE v.conflict_id = c.id AND x.status = 'DISPUTED') < 2)""",
    "dxf_extraction_job_type_seeded": """
        SELECT EXISTS (SELECT 1 FROM platform_job_definition WHERE job_type = 'dxf_extraction')""",
}
COUNTS: dict[str, str] = {
    "dxf_artifacts": "SELECT count(*) FROM engineering_dxf_artifact",
    "extraction_runs": "SELECT count(*) FROM engineering_dxf_extraction_run",
    "runs_succeeded": "SELECT count(*) FROM engineering_dxf_extraction_run WHERE state = 'SUCCEEDED'",
    "runs_failed": "SELECT count(*) FROM engineering_dxf_extraction_run WHERE state = 'FAILED'",
    "runs_requeued": "SELECT count(*) FROM engineering_dxf_extraction_run WHERE attempt_no > 1",
    "die_candidates": "SELECT count(*) FROM engineering_die_candidate",
    "dxf_job_runs": "SELECT count(*) FROM platform_job_run WHERE job_type = 'dxf_extraction'",
    "tracker_entries": "SELECT count(*) FROM engineering_die_tracker_entry",
    "die_codes": "SELECT count(*) FROM engineering_die_code",
    "rules_active": "SELECT count(*) FROM engineering_die_code_rule_revision WHERE status = 'ACTIVE'",
    "cliches": "SELECT count(*) FROM engineering_cliche",
    "cliche_conflicts": "SELECT count(*) FROM engineering_cliche_conflict",
    "phase03_events": (
        "SELECT count(*) FROM platform_outbox_event WHERE event_type ~ '^(engineering|toolroom|supply)\\.'"
    ),
}


def main() -> int:
    name = str(connection.settings_dict.get("NAME") or "")
    if not name.startswith(("aleekhan_drill_", "test_aleekhan_drill_")):
        print("drill_verify_phase03: refused (database must be [test_]aleekhan_drill_*)", file=sys.stderr)
        return 2
    expect_retry = os.environ.get("VERIFY_EXPECT_RETRY", "1") != "0"
    out: dict[str, Any] = {"counts": {}, "checks": {}, "expect_retry": expect_retry}
    with connection.cursor() as cur:
        for key, sql in COUNTS.items():
            cur.execute(sql)
            out["counts"][key] = int(cur.fetchone()[0])
        for key, sql in CHECKS.items():
            cur.execute(sql)
            out["checks"][key] = bool(cur.fetchone()[0])
    optional = set() if expect_retry else {"runs_requeued"}
    out["counts_nonzero"] = all(v > 0 for k, v in out["counts"].items() if k not in optional)
    out["status"] = "PASS" if all(out["checks"].values()) and out["counts_nonzero"] else "FAIL"
    print(json.dumps(out, sort_keys=True))
    return 0 if out["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
