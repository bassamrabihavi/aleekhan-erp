#!/usr/bin/env python3
"""Verify the PHASE_06 invariants of a (restored / rolled-forward) drill database (PHASE_06 / 06.7).

Read-only plain SELECTs over the connected database (libpq env, ``PGDATABASE``); refuses any database whose
name does not start with ``aleekhan_drill_`` / ``test_aleekhan_drill_``. Prints ONE JSON object (counts and
check results only - no value, no label, no code, no hash) and exits 1 if any check fails.

Checks (INV-06-01 ledger is the truth, no negative stock / no reservation beyond stock, WH-01 single snapshot
per file, WH-05 raw cells, DEC-103 (a) sensitive columns never stored, DEC-016 Rahkaran read-only, maker !=
checker on profile revisions and counts, 06.6 staging, DEC-094 matrix v6.0):

* every lot balance equals the sum of its ledger entries (in to the location - out of it) and no balance is
  negative or reserved beyond its stock;
* the Rahkaran stock source stays READ_ONLY; one batch per file hash; every snapshot belongs to a VALIDATED
  batch of that source; raw cells exist and none of them carries the synthetic price header (the
  IGNORED_SENSITIVE column is never stored, while the header cells of the mapped columns are);
* every APPROVED import-profile revision and every APPROVED count was decided by another person than its
  maker / counter;
* every warehouse input signal points to an outbox event; OPEN input needs point to a signal;
* matrix v6.0: 37 permissions, the WITHHELD permissions granted to nobody (06.8 matrix v6.1 = 0060 and
  v6.2 = 0061: the two still withheld - requirement run, and the QA release until the quality matrix 0803 is
  applied, then to the quality manager alone; issue / opening exactly to their
  section-14 holders once 0060 is applied, receipt once 0061 is applied; the DEC-098 (a) GAP cancel row
  of 0061 held by warehouse_manager only), no warehouse role releases a QA hold.

``VERIFY_EXPECT_SIGNALS=0`` does not require warehouse input signals. ``VERIFY_SCOPE=stock`` (rollback
rehearsal scenario L: builder rows only, no import, no count, no v6.0 holder) runs the stock, read-only and
matrix checks and requires only locations, lots, balances and ledger entries.

Usage: python ops/backup/drill_verify_phase06.py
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
    "lot_balances_equal_the_ledger": """
        SELECT EXISTS (SELECT 1 FROM warehouse_lot_balance)
           AND NOT EXISTS (
            SELECT 1 FROM warehouse_lot_balance b
             WHERE b.on_hand_qty <> coalesce((
                SELECT sum(CASE WHEN e.to_location_id = b.location_id THEN e.qty ELSE 0 END)
                     - sum(CASE WHEN e.from_location_id = b.location_id THEN e.qty ELSE 0 END)
                  FROM warehouse_stock_ledger e
                 WHERE e.lot_id = b.lot_id
                   AND (e.to_location_id = b.location_id OR e.from_location_id = b.location_id)), 0))""",
    "no_negative_stock_and_no_reservation_beyond_stock": """
        SELECT NOT EXISTS (SELECT 1 FROM warehouse_lot_balance
                            WHERE on_hand_qty < 0 OR reserved_qty < 0 OR reserved_qty > on_hand_qty)""",
    "rahkaran_stock_source_read_only": """
        SELECT EXISTS (SELECT 1 FROM platform_integration_source
                        WHERE code = 'rahkaran_excel' AND direction = 'READ_ONLY')
           AND NOT EXISTS (SELECT 1 FROM platform_integration_source WHERE direction <> 'READ_ONLY')""",
    "one_rahkaran_batch_per_file_and_snapshots_of_validated_batches": """
        SELECT EXISTS (SELECT 1 FROM warehouse_source_snapshot)
           AND NOT EXISTS (SELECT 1 FROM platform_import_batch b
                             JOIN platform_integration_source s ON s.id = b.source_id
                            WHERE s.code = 'rahkaran_excel'
                            GROUP BY b.file_sha256 HAVING count(*) > 1)
           AND NOT EXISTS (SELECT 1 FROM warehouse_source_snapshot n
                             JOIN platform_import_batch b ON b.id = n.import_batch_id
                            WHERE b.status <> 'VALIDATED' OR b.source_id <> n.source_id)""",
    "raw_cells_kept_and_the_sensitive_column_never_stored": """
        SELECT EXISTS (SELECT 1 FROM integration_source_cell WHERE raw_value LIKE 'کد کالا%')
           AND NOT EXISTS (SELECT 1 FROM integration_source_cell
                            WHERE raw_value LIKE 'قیمت%' OR coalesce(cached_value, '') LIKE 'قیمت%')""",
    "profile_revisions_and_counts_decided_by_another_person": """
        SELECT EXISTS (SELECT 1 FROM integration_import_profile_revision WHERE status = 'APPROVED')
           AND NOT EXISTS (SELECT 1 FROM integration_import_profile_revision
                            WHERE status = 'APPROVED'
                              AND (decided_by_id IS NULL OR decided_by_id = proposed_by_id))
           AND EXISTS (SELECT 1 FROM warehouse_cycle_count WHERE status = 'APPROVED')
           AND NOT EXISTS (SELECT 1 FROM warehouse_cycle_count
                            WHERE status = 'APPROVED'
                              AND (approved_by_id IS NULL OR approved_by_id = created_by_id))""",
    "input_signals_point_to_outbox_events_and_needs_to_signals": """
        SELECT NOT EXISTS (SELECT 1 FROM warehouse_input_signal s
                            WHERE NOT EXISTS (SELECT 1 FROM platform_outbox_event e
                                               WHERE e.event_id = s.source_event_id))
           AND NOT EXISTS (SELECT 1 FROM warehouse_input_need n
                            WHERE NOT EXISTS (SELECT 1 FROM warehouse_input_signal s
                                               WHERE s.id = n.signal_id))""",
    "matrix_v60_withheld_granted_to_nobody": """
        SELECT (SELECT count(*) FROM platform_permission
                 WHERE decision_id = 'DEC-094' AND matrix_version = '6.0') = 37
           AND NOT EXISTS (SELECT 1 FROM platform_role_permission
                            WHERE permission_action = 'supply.requirement.run')
           -- the release of a hold: to nobody; to the quality manager alone once 0803 is applied (DEC-143)
           AND (SELECT coalesce(string_agg(r.code, ',' ORDER BY r.code), '')
                  FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id
                 WHERE rp.permission_action = 'qa.material_hold.release')
               = CASE WHEN EXISTS (SELECT 1 FROM django_migrations
                                    WHERE app = 'platform_core' AND name = '0803_phase08_matrix_v80')
                      THEN 'quality_manager' ELSE '' END
           -- 06.8 matrix v6.1 (0060, DEC-015 (a)): issue / opening granted exactly to their
           -- section-14 holders
           -- once 0060 is applied, to nobody before it
           AND (SELECT coalesce(string_agg(rp.permission_action || ':' || r.code, ','
                                           ORDER BY rp.permission_action, r.code), '')
                  FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id
                 WHERE rp.permission_action IN ('warehouse.issue.post', 'warehouse.opening.post'))
               = CASE WHEN EXISTS (SELECT 1 FROM django_migrations
                                    WHERE app = 'platform_core' AND name = '0060_dec015_matrix_v61')
                      THEN 'warehouse.issue.post:warehouse_manager,warehouse.issue.post:warehouse_officer,'
                           || 'warehouse.opening.post:owner_admin,warehouse.opening.post:warehouse_manager'
                      ELSE '' END
           -- 06.8 final wiring, matrix v6.2 (0061, DEC-017 (b)): the receipt granted exactly to its
           -- section-14 holders once 0061 is applied, to nobody before it
           AND (SELECT coalesce(string_agg(r.code, ',' ORDER BY r.code), '')
                  FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id
                 WHERE rp.permission_action = 'warehouse.receipt.post')
               = CASE WHEN EXISTS (SELECT 1 FROM django_migrations
                                    WHERE app = 'platform_core' AND name = '0061_dec017_matrix_v62')
                      THEN 'warehouse_manager,warehouse_officer'
                      ELSE '' END
           -- 0061 also splits the GAP cancel off the close (DEC-098 (a)): warehouse.gap.cancel exists and is
           -- held by warehouse_manager only once 0061 is applied; neither row nor grant before it
           AND (SELECT coalesce(string_agg(r.code, ',' ORDER BY r.code), '')
                  FROM platform_role_permission rp JOIN platform_role r ON r.id = rp.role_id
                 WHERE rp.permission_action = 'warehouse.gap.cancel')
               = CASE WHEN EXISTS (SELECT 1 FROM django_migrations
                                    WHERE app = 'platform_core' AND name = '0061_dec017_matrix_v62')
                      THEN 'warehouse_manager'
                      ELSE '' END
           AND (SELECT count(*) FROM platform_permission WHERE action = 'warehouse.gap.cancel')
               = CASE WHEN EXISTS (SELECT 1 FROM django_migrations
                                    WHERE app = 'platform_core' AND name = '0061_dec017_matrix_v62')
                      THEN 1 ELSE 0 END
           AND NOT EXISTS (SELECT 1 FROM platform_role_permission rp
                             JOIN platform_role r ON r.id = rp.role_id
                            WHERE r.code IN ('warehouse_officer', 'warehouse_manager')
                              AND rp.permission_action IN ('qa.material_hold.release',
                                                           'qa.material_grade.set'))""",
}
COUNTS: dict[str, str] = {
    "locations": "SELECT count(*) FROM warehouse_location",
    "lots": "SELECT count(*) FROM warehouse_material_lot",
    "lot_balances": "SELECT count(*) FROM warehouse_lot_balance",
    "ledger_entries": "SELECT count(*) FROM warehouse_stock_ledger",
    "count_adjustments": "SELECT count(*) FROM warehouse_stock_ledger WHERE kind LIKE 'COUNT_ADJUSTMENT%'",
    "quality_holds_active": "SELECT count(*) FROM warehouse_quality_hold WHERE status = 'ACTIVE'",
    "cycle_counts_approved": "SELECT count(*) FROM warehouse_cycle_count WHERE status = 'APPROVED'",
    "import_profiles": "SELECT count(*) FROM integration_import_profile",
    "profile_revisions_approved": (
        "SELECT count(*) FROM integration_import_profile_revision WHERE status = 'APPROVED'"
    ),
    "rahkaran_batches": (
        "SELECT count(*) FROM platform_import_batch b "
        "JOIN platform_integration_source s ON s.id = b.source_id WHERE s.code = 'rahkaran_excel'"
    ),
    "raw_cells": "SELECT count(*) FROM integration_source_cell",
    "source_snapshots_staged": "SELECT count(*) FROM warehouse_source_snapshot WHERE status = 'STAGED'",
    "snapshot_lines": "SELECT count(*) FROM warehouse_source_snapshot_line",
    "rahkaran_conflicts_open": (
        "SELECT count(*) FROM platform_conflict_item c "
        "JOIN platform_integration_source s ON s.id = c.source_id "
        "WHERE s.code = 'rahkaran_excel' AND c.status = 'OPEN'"
    ),
    "input_signals": "SELECT count(*) FROM warehouse_input_signal",
    "phase06_events": (
        "SELECT count(*) FROM platform_outbox_event WHERE event_type ~ '^(warehouse|qa)\\.' "
        "OR event_type LIKE 'integration.%'"
    ),
}
OPTIONAL_WITHOUT_SIGNALS = {"input_signals"}
STOCK_SCOPE_CHECKS = {
    "lot_balances_equal_the_ledger",
    "no_negative_stock_and_no_reservation_beyond_stock",
    "rahkaran_stock_source_read_only",
    "matrix_v60_withheld_granted_to_nobody",
}
STOCK_SCOPE_COUNTS = {"locations", "lots", "lot_balances", "ledger_entries"}


def main() -> int:
    name = str(connection.settings_dict.get("NAME") or "")
    if not name.startswith(("aleekhan_drill_", "test_aleekhan_drill_")):
        print("drill_verify_phase06: refused (database must be [test_]aleekhan_drill_*)", file=sys.stderr)
        return 2
    expect_signals = os.environ.get("VERIFY_EXPECT_SIGNALS", "1") != "0"
    scope = os.environ.get("VERIFY_SCOPE", "full")
    out: dict[str, Any] = {"counts": {}, "checks": {}, "expect_signals": expect_signals, "scope": scope}
    with connection.cursor() as cur:
        for key, sql in COUNTS.items():
            cur.execute(sql)
            out["counts"][key] = int(cur.fetchone()[0])
        for key, sql in CHECKS.items():
            if scope == "stock" and key not in STOCK_SCOPE_CHECKS:
                continue
            cur.execute(sql)
            out["checks"][key] = bool(cur.fetchone()[0])
    optional = set() if expect_signals else OPTIONAL_WITHOUT_SIGNALS
    if scope == "stock":
        optional = set(COUNTS) - STOCK_SCOPE_COUNTS
    out["counts_nonzero"] = all(v > 0 for k, v in out["counts"].items() if k not in optional)
    out["status"] = "PASS" if all(out["checks"].values()) and out["counts_nonzero"] else "FAIL"
    print(json.dumps(out, sort_keys=True))
    return 0 if out["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
