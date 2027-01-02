#!/usr/bin/env python3
"""Verify the PHASE_09 invariants of a (restored / rolled-forward) drill database (PHASE_09 / 09.7).

Read-only plain SELECTs over the connected database (libpq env, ``PGDATABASE``); refuses any database whose
name does not start with ``aleekhan_drill_`` / ``test_aleekhan_drill_``. Prints ONE JSON object (counts and
check results only - no id, no name, no number of a document) and exits 1 if any check fails.

Checks (INV-09-01 ledger is the truth, -05 never more than ordered, -06 a document line is never overdrawn,
-07 the serial follows its quantities, C9-11 masked receiver, the second person, DEC-019 nobody has a right):

* every balance equals the sum of its ledger entries, of a release and of a return; nothing is negative, and
  what is picked is exactly the living picks;
* a departed shipment has one DISPATCH entry per pick and the picks are the quantity of its lines;
* no serial has more pieces gone than ordered; the last closing row and the status of the serial agree; the
  status of every serial and order is the one that the quantities give (the function of 0909);
* document matched, discrepancy answered and count decided by another person than the maker;
* a name of a receiver is stored in no other form than one letter and ``***`` per word;
* no permission of this phase exists. **To be replaced by the matrix when it is seeded.**

``VERIFY_SCOPE=stock`` (rollback rehearsal scenario N: nothing was picked and nothing has left) requires no
delivery rows.

Usage: python ops/backup/drill_verify_phase09.py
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
    "release_balances_equal_the_ledger": """
        SELECT EXISTS (SELECT 1 FROM fg_stock_balance WHERE qc_release_id IS NOT NULL)
           AND NOT EXISTS (
            SELECT 1 FROM fg_stock_balance b
             WHERE b.qc_release_id IS NOT NULL AND b.on_hand_qty <> coalesce((
                -- RETURN_RELEASED names the new release, but leaves the place of the return
                SELECT sum(CASE WHEN e.to_location_id = b.location_id THEN e.qty ELSE 0 END)
                     - sum(CASE WHEN e.from_location_id = b.location_id AND e.kind <> 'RETURN_RELEASED'
                                THEN e.qty ELSE 0 END)
                  FROM fg_stock_ledger e WHERE e.qc_release_id = b.qc_release_id), 0))""",
    "return_balances_equal_the_ledger": """
        SELECT NOT EXISTS (
            SELECT 1 FROM fg_stock_balance b
             WHERE b.return_id IS NOT NULL AND b.on_hand_qty <> coalesce((
                SELECT sum(CASE WHEN e.kind = 'RETURN_IN' AND e.to_location_id = b.location_id
                                THEN e.qty ELSE 0 END)
                     - sum(CASE WHEN e.kind NOT IN ('RETURN_IN', 'RECEIPT_RETURN')
                                 AND e.from_location_id = b.location_id THEN e.qty ELSE 0 END)
                  FROM fg_stock_ledger e WHERE e.return_id = b.return_id), 0))""",
    "no_negative_stock_and_picked_equals_the_living_picks": """
        SELECT NOT EXISTS (
            SELECT 1 FROM fg_stock_balance b
             WHERE b.on_hand_qty < 0 OR b.picked_qty < 0 OR b.picked_qty > b.on_hand_qty
                OR b.picked_qty <> coalesce((
                    SELECT sum(p.qty) FROM dispatch_pick p
                      JOIN dispatch_shipment_line l ON l.id = p.shipment_line_id
                      JOIN dispatch_shipment s ON s.id = l.shipment_id
                     WHERE p.qc_release_id = b.qc_release_id AND p.location_id = b.location_id
                       AND p.freed_at IS NULL AND s.state = 'PICKED'), 0))""",
    "a_departure_posts_every_pick_once": """
        SELECT NOT EXISTS (
            SELECT 1 FROM dispatch_shipment_line l JOIN dispatch_shipment s ON s.id = l.shipment_id
             WHERE s.dispatched_at IS NOT NULL
               AND (l.qty <> (SELECT coalesce(sum(p.qty), 0) FROM dispatch_pick p
                               WHERE p.shipment_line_id = l.id AND p.freed_at IS NULL)
                 OR l.qty <> (SELECT coalesce(sum(e.qty), 0) FROM fg_stock_ledger e
                               WHERE e.shipment_line_id = l.id AND e.kind = 'DISPATCH')))
           AND NOT EXISTS (SELECT 1 FROM fg_stock_ledger WHERE kind = 'DISPATCH'
                            GROUP BY pick_id HAVING count(*) > 1)""",
    "never_more_gone_than_ordered_and_no_document_overdrawn": """
        SELECT NOT EXISTS (
            SELECT 1 FROM identity_serial s, LATERAL phase09_serial_facts(s.id) f
             WHERE f.ordered IS NOT NULL AND f.in_transit + f.delivered > f.ordered)
           AND NOT EXISTS (SELECT 1 FROM dispatch_sales_document_line
                            WHERE drawn_qty < 0 OR drawn_qty > qty
                               OR drawn_qty <> phase09_document_line_drawn(id))""",
    "serial_order_and_closing_history_follow_the_quantities": """
        SELECT NOT EXISTS (SELECT 1 FROM identity_serial s
                            WHERE phase09_delivery_status(s.id) IS NOT NULL
                              AND phase09_delivery_status(s.id) <> s.status)
           AND NOT EXISTS (SELECT 1 FROM commercial_customer_order o
                            WHERE o.status <> 'ON_HOLD' AND phase09_order_delivery(o.id) IS NOT NULL
                              AND phase09_order_delivery(o.id) <> o.status)
           AND NOT EXISTS (
            SELECT 1 FROM (SELECT DISTINCT ON (serial_id) serial_id, action FROM dispatch_serial_closeout
                            ORDER BY serial_id, seq DESC) c
              JOIN identity_serial s ON s.id = c.serial_id
             WHERE (c.action = 'CLOSE') <> (s.status = 'CLOSED'))""",
    "documents_discrepancies_and_counts_decided_by_another_person": """
        SELECT EXISTS (SELECT 1 FROM fg_count WHERE state = 'APPROVED')
           AND NOT EXISTS (SELECT 1 FROM dispatch_sales_document WHERE matched_by_id = entered_by_id)
           AND NOT EXISTS (SELECT 1 FROM dispatch_shipment s
                             JOIN dispatch_shipment_line l ON l.shipment_id = s.id
                             JOIN dispatch_sales_document_line dl ON dl.id = l.document_line_id
                             JOIN dispatch_sales_document d ON d.id = dl.sales_document_id
                            WHERE s.document_matched_by_id = d.entered_by_id)
           AND NOT EXISTS (SELECT 1 FROM fg_receipt_discrepancy
                            WHERE state = 'RESOLVED' AND resolution <> 'RECEIPT_RETURNED'
                              AND resolved_by_id = counted_by_id)
           AND NOT EXISTS (SELECT 1 FROM fg_count c
                            WHERE c.decided_by_id IN (c.created_by_id, c.submitted_by_id)
                               OR EXISTS (SELECT 1 FROM fg_count_line l
                                           WHERE l.count_id = c.id AND l.counted_by_id = c.decided_by_id))""",
    "cancelled_counts_by_their_starter_and_without_a_line": """
        SELECT NOT EXISTS (SELECT 1 FROM fg_count c
                            WHERE c.state = 'CANCELLED'
                              AND (c.cancelled_by_id IS DISTINCT FROM c.created_by_id
                                   OR c.cancel_reason IS NULL
                                   OR EXISTS (SELECT 1 FROM fg_count_line l WHERE l.count_id = c.id)))""",
    "the_receiver_is_stored_masked_only": r"""
        SELECT NOT EXISTS (SELECT 1 FROM dispatch_delivery_proof
                            WHERE receiver_name_masked !~ '^\S\*{3}( \S\*{3})*$')""",
    "nobody_has_a_right_of_this_phase": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_permission WHERE action ~ '^(fg|dispatch)[.]')
           AND NOT EXISTS (SELECT 1 FROM platform_role_permission
                            WHERE permission_action ~ '^(fg|dispatch)[.]')""",
}
COUNTS: dict[str, str] = {
    "locations": "SELECT count(*) FROM fg_location",
    "receipts": "SELECT count(*) FROM fg_receipt",
    "discrepancies": "SELECT count(*) FROM fg_receipt_discrepancy",
    "ledger_entries": "SELECT count(*) FROM fg_stock_ledger",
    "balances": "SELECT count(*) FROM fg_stock_balance",
    "counts_approved": "SELECT count(*) FROM fg_count WHERE state = 'APPROVED'",
    "count_lines": "SELECT count(*) FROM fg_count_line",
    "sales_documents": "SELECT count(*) FROM dispatch_sales_document",
    "sales_document_lines": "SELECT count(*) FROM dispatch_sales_document_line",
    "shipments": "SELECT count(*) FROM dispatch_shipment",
    "departed_shipments": "SELECT count(*) FROM dispatch_shipment WHERE dispatched_at IS NOT NULL",
    "picks": "SELECT count(*) FROM dispatch_pick",
    "picked_and_waiting": "SELECT count(*) FROM dispatch_shipment WHERE state = 'PICKED'",
    "proofs": "SELECT count(*) FROM dispatch_delivery_proof",
    "masked_receivers": "SELECT count(*) FROM dispatch_delivery_proof WHERE receiver_name_masked IS NOT NULL",
    "returns": "SELECT count(*) FROM dispatch_return",
    "return_outcomes": "SELECT count(*) FROM dispatch_return_outcome",
    "closing_rows": "SELECT count(*) FROM dispatch_serial_closeout",
    "serials_closed": "SELECT count(*) FROM identity_serial WHERE status = 'CLOSED'",
    "serials_partly_delivered": "SELECT count(*) FROM identity_serial WHERE status = 'PARTIALLY_DELIVERED'",
}
ONLY_WITH_DELIVERY = {
    "departed_shipments", "picks", "picked_and_waiting", "proofs", "masked_receivers", "returns",
    "return_outcomes", "closing_rows", "serials_closed", "serials_partly_delivered",
}  # fmt: skip


def main() -> int:
    name = str(connection.settings_dict.get("NAME") or "")
    if not name.startswith(("aleekhan_drill_", "test_aleekhan_drill_")):
        print("drill_verify_phase09: refused (database must be [test_]aleekhan_drill_*)", file=sys.stderr)
        return 2
    scope = os.environ.get("VERIFY_SCOPE", "full")
    out: dict[str, Any] = {"counts": {}, "checks": {}, "scope": scope}
    with connection.cursor() as cur:
        for key, sql in COUNTS.items():
            cur.execute(sql)
            out["counts"][key] = int(cur.fetchone()[0])
        for key, sql in CHECKS.items():
            cur.execute(sql)
            out["checks"][key] = bool(cur.fetchone()[0])
    optional = ONLY_WITH_DELIVERY if scope == "stock" else set()
    out["counts_nonzero"] = all(v > 0 for k, v in out["counts"].items() if k not in optional)
    out["status"] = "PASS" if all(out["checks"].values()) and out["counts_nonzero"] else "FAIL"
    print(json.dumps(out, sort_keys=True))
    return 0 if out["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
