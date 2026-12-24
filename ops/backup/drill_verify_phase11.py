#!/usr/bin/env python3
# ruff: noqa: S608 - the statements are built from the fixed texts of this file only
"""Verify the PHASE_11 invariants of a (restored / rolled-forward) drill database (PHASE_11 / 11.7).

Read-only plain SELECTs over the connected database (libpq env, ``PGDATABASE``); refuses any database whose
name does not start with ``aleekhan_drill_`` / ``test_aleekhan_drill_``. Prints ONE JSON object (counts and
check results only) and exits 1 if any check fails. It needs no key: whether the texts open is the check of
``drill_phase11.py read``.

* a published rule or layout was approved by a person who is none of its authors, is one per scope, and a
  version that was put back is a new version of the same owner;
* a published rule has golden cases;
* every text of the assistant is sealed (``AKE1``) and names its key, and a deleted text leaves nothing: no
  text, no placeholder;
* an answered question has a source, no tool left the closed list, and what was spent fits the ceiling;
* the assistant is on only with its decisions, a provider and a ceiling;
* a field was retired by the approved request of one person and the decision of another, who is no author of
  the field; a tool of the assistant was allowed by a person who did not propose it;
* every guard of ``phase11_guards.txt`` (trigger, check, foreign key, unique rule) is there by its name and
  works; one that is missing is named. After a change of the migrations: ``--guards > phase11_guards.txt``.

``VERIFY_EXPECT_PHASE11=0``: no row is demanded (a database without the PHASE_11 seed).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Final

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aleekhan.settings")

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

_REVISIONS = """
    (SELECT id, rule_id AS owner, status, author_ids, decided_by_id, published_by_id, restored_from_id,
            revision_no, 'R' AS kind FROM platform_rule_revision
      UNION ALL
     SELECT id, layout_id, status, author_ids, decided_by_id, published_by_id, restored_from_id,
            revision_no, 'L' FROM platform_form_layout_revision)"""
_TEXTS = """
    (SELECT id, key_ref, text_deleted_at, title_ciphertext AS t FROM platform_ai_conversation
      UNION ALL SELECT id, key_ref, text_deleted_at, question_ciphertext FROM platform_ai_request
      UNION ALL SELECT id, key_ref, text_deleted_at, outbound_question_ciphertext FROM platform_ai_request
      UNION ALL SELECT id, key_ref, text_deleted_at, references_ciphertext FROM platform_ai_request
      UNION ALL SELECT id, key_ref, text_deleted_at, answer_ciphertext FROM platform_ai_request
      UNION ALL SELECT id, key_ref, text_deleted_at, text_ciphertext FROM platform_ai_action_proposal)"""

CHECKS: dict[str, str] = {
    "published_by_a_second_person": f"""
        SELECT NOT EXISTS (SELECT 1 FROM {_REVISIONS} r WHERE r.status IN ('PUBLISHED', 'SUPERSEDED')
           AND (r.decided_by_id IS NULL OR r.published_by_id IS NULL
                OR r.author_ids ? r.decided_by_id::text OR r.author_ids ? r.published_by_id::text))""",
    "one_publication_per_scope": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_rule_revision WHERE status = 'PUBLISHED'
                            GROUP BY rule_id, scope_level, scope_unit_id, scope_line_id, scope_product_id,
                                     scope_style_id HAVING count(*) > 1)
           AND NOT EXISTS (SELECT 1 FROM platform_form_layout_revision WHERE status = 'PUBLISHED'
                            GROUP BY layout_id HAVING count(*) > 1)""",
    "put_back_is_a_new_version_of_the_same_owner": f"""
        SELECT NOT EXISTS (SELECT 1 FROM {_REVISIONS} n JOIN {_REVISIONS} o ON o.id = n.restored_from_id
           WHERE o.owner <> n.owner OR o.kind <> n.kind OR o.revision_no >= n.revision_no)""",
    "published_rules_have_golden_cases": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_rule_revision r
           WHERE r.status IN ('PUBLISHED', 'SUPERSEDED') AND r.restored_from_id IS NULL
           AND NOT EXISTS (SELECT 1 FROM platform_rule_golden_case g WHERE g.revision_id = r.id))""",
    "every_text_is_sealed_and_names_its_key": f"""
        SELECT NOT EXISTS (SELECT 1 FROM {_TEXTS} x WHERE x.t IS NOT NULL
           AND (substring(x.t FROM 1 FOR 4) <> 'AKE1'::bytea OR octet_length(x.t) < 33 OR x.key_ref = ''))""",
    "a_deleted_text_leaves_nothing": f"""
        SELECT NOT EXISTS (SELECT 1 FROM {_TEXTS} x WHERE x.text_deleted_at IS NOT NULL AND x.t IS NOT NULL)
           AND NOT EXISTS (SELECT 1 FROM platform_ai_pseudonym p JOIN platform_ai_request r
                             ON r.id = p.request_id WHERE r.text_deleted_at IS NOT NULL)""",
    "an_answer_has_a_source": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_ai_request r WHERE r.state = 'ANSWERED'
           AND NOT EXISTS (SELECT 1 FROM platform_ai_source_reference s WHERE s.request_id = r.id))""",
    "spent_within_the_ceiling": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_ai_usage u JOIN platform_ai_budget b ON b.id = u.budget_id
           WHERE u.spent_amount + u.reserved_amount > b.ceiling_amount)""",
    "assistant_on_only_with_decisions_and_ceiling": """
        SELECT count(*) = 1 AND bool_and(state = 'OFF' OR (provider_key <> '' AND text_retention_days > 0
               AND provider_decision_id <> '' AND retention_decision_id <> ''
               AND EXISTS (SELECT 1 FROM platform_ai_budget))) FROM platform_ai_gateway""",
    "a_retirement_has_two_people": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_dynamic_field_retirement r
           JOIN platform_dynamic_field_definition d ON d.id = r.field_id
          WHERE r.status IN ('APPROVED', 'REJECTED')
            AND (r.decided_by_id IS NULL OR r.decided_by_id IN (r.created_by_id, d.created_by_id)
                 OR d.author_ids ? r.decided_by_id::text))""",
    "a_field_is_retired_exactly_by_its_approved_request": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_dynamic_field_definition d
           FULL JOIN (SELECT * FROM platform_dynamic_field_retirement WHERE status = 'APPROVED') r
                  ON r.field_id = d.id
           WHERE (d.status = 'RETIRED' OR r.id IS NOT NULL)
             AND (d.status IS DISTINCT FROM 'RETIRED' OR r.id IS NULL
                  OR d.retired_by_id <> r.decided_by_id))""",
    "a_tool_permission_has_two_people": """
        SELECT NOT EXISTS (SELECT 1 FROM platform_ai_tool_permission WHERE status <> 'PROPOSED'
            AND (decided_by_id IS NULL OR decided_by_id = proposed_by_id))""",
}
GUARD_LIST: Final = Path(__file__).with_name("phase11_guards.txt")
# name and state of every guard of the PHASE_11 tables, and of the PHASE_11 functions on other tables
GUARDS_SQL: Final = """
    WITH own AS (SELECT oid, relname FROM pg_class
                  WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND relname ~
                  '^platform_(rule_|form_layout|dynamic_field_|health_sample|runner_heartbeat|ai_)')
    SELECT 'trigger ' || c.relname || ' ' || t.tgname || ' ' || p.proname, t.tgenabled = 'O'
      FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_proc p ON p.oid = t.tgfoid
     WHERE NOT t.tgisinternal
       AND (t.tgrelid IN (SELECT oid FROM own) OR p.proname LIKE 'phase11!_%' ESCAPE '!')
    UNION ALL
    SELECT 'constraint ' || o.relname || ' ' || k.conname, k.convalidated
      FROM pg_constraint k JOIN own o ON o.oid = k.conrelid WHERE k.contype IN ('c', 'f', 'p', 'u', 'x')
    UNION ALL
    SELECT 'unique ' || o.relname || ' ' || i.relname, x.indisvalid
      FROM pg_index x JOIN own o ON o.oid = x.indrelid JOIN pg_class i ON i.oid = x.indexrelid
     WHERE x.indisunique AND NOT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conindid = x.indexrelid
                                            AND k.contype IN ('p', 'u', 'x'))"""
TABLES = (
    "platform_rule_definition",
    "platform_rule_revision",
    "platform_rule_golden_case",
    "platform_rule_simulation",
    "platform_form_layout",
    "platform_form_layout_revision",
    "platform_dynamic_field_definition",
    "platform_dynamic_field_retirement",
    "platform_dynamic_field_value",
    "platform_ai_conversation",
    "platform_ai_request",
    "platform_ai_tool_call",
    "platform_ai_source_reference",
    "platform_ai_tool_permission",
    "platform_ai_action_proposal",
    "platform_ai_budget",
    "platform_ai_usage",
)


def guards() -> dict[str, bool]:
    with connection.cursor() as cur:
        cur.execute(GUARDS_SQL)
        return {str(name): bool(works) for name, works in cur.fetchall()}


def broken_guards() -> list[str]:
    """The guards of the list that are missing or switched off."""
    wanted, found = GUARD_LIST.read_text(encoding="utf-8").split("\n"), guards()
    return sorted(g for g in wanted if g and not found.get(g, False))


def main() -> int:
    name = str(connection.settings_dict.get("NAME") or "")
    if not name.startswith(("aleekhan_drill_", "test_aleekhan_drill_")):
        print("drill_verify_phase11: refused (database must be [test_]aleekhan_drill_*)", file=sys.stderr)
        return 2
    if sys.argv[1:] == ["--guards"]:
        print("\n".join(sorted(guards())))
        return 0
    counts: dict[str, int] = {}
    checks: dict[str, bool] = {}
    with connection.cursor() as cur:
        cur.execute("SET default_transaction_read_only = on")
        for table in TABLES:
            cur.execute(f"SELECT count(*) FROM {table}")
            counts[table.removeprefix("platform_")] = int(cur.fetchone()[0])
        for key, sql in CHECKS.items():
            cur.execute(sql)
            checks[key] = bool(cur.fetchone()[0])
    broken = broken_guards()
    checks["guards_present_and_enabled"] = not broken
    if os.environ.get("VERIFY_EXPECT_PHASE11", "1") != "0":
        checks["every_table_has_rows"] = all(counts.values())
    status = "PASS" if all(checks.values()) else "FAIL"
    result: dict[str, Any] = {"status": status, "counts": counts, "checks": checks, "broken_guards": broken}
    print(json.dumps(result, sort_keys=True))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
