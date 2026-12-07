VERDICT: PASS
PHASE/STEP: PHASE_03 / 03.2 — Database   COMMIT: ab40ec3 (step range 9817549..ab40ec3; evidence f4e9562)
Reviewer: aleekhan-reviewer (independent, read-only). Advisory until DEC-036 is APPROVED; the employer confirms.

## Reviewer re-runs (this session)
| Command | Result |
|---|---|
| `ruff check .` (repo root, .venv) | `All checks passed!` |
| `mypy .` (backend, strict) | `Success: no issues found in 270 source files` |
| `jsonschema.validate(REPORT.json, handoff/04_AGENT_WORKFLOW/REPORT_SCHEMA.json)` | VALID |
| `pytest test_phase03_schema.py test_phase03_migrations.py` | **not reproducible here**: all 31 DB tests error with `psycopg ConnectionTimeout` (no PostgreSQL / psql / pg_dump reachable from the reviewer sandbox). Not a code fault; the DB-backed claims rest on the committed orchestrator artifacts below. |

Committed evidence checked instead:
- `logs/orchestrator/pytest.xml`: tests=3238, failures=0, errors=0, skipped=2; contains all 31 `test_phase03_*` cases. Run timestamp 22:25:26 is after the last code commit ab40ec3 (22:24:57); no backend file changes after ab40ec3 (`git diff --stat ab40ec3 8b884ea -- backend` empty).
- Skips have reasons (clamd not configured; golden env var unset), and the golden harness was run separately: `pytest_golden_planning.log` "7 passed".
- `logs/orchestrator/roundtrip.log`: up 0001→0033, rollback zero, rollback to 0029 (0 PHASE_03 tables / functions / DEC-062 permissions, owner 2.2), up again, `schema diff: EMPTY (17740 lines compared)`, `ROUNDTRIP OK`; `schema_diff.txt` is 0 bytes. The dump has exactly 33 PHASE_03 tables.
- `logs/makemigrations_check.log`: "No changes detected".

## CHECKS
- R01 ✔ Scope = schema, guards, non-sensitive seed (two read-only sources, no data: 0032) and matrix v3.0 for PHASE_03 only. There is no engine, API routing or UI. The DEC-063 package release is refused at DB level (0031_phase03_db_guards.py:826-827). Seeding the matrix in 03.2 instead of "03.3/03.4" (DECISION_LOG.md:366) is a timing difference, not extra scope. Audit/outbox tables already exist from PHASE_01; their writes are deferred to 03.3 and declared in REPORT.md:53.
- R02 ✔ The rules trace to APPROVED decisions:
  - DEC-008 P+T+4+01/02+seq: engineering/models.py:903-940, DECISION_LOG.md:339.
  - Activation needs a full golden match and an activator ≠ creator: models.py:770-784. This is the DEC-005 / DEC-032 pattern.
  - DEC-009 disputed block: 0031:826-861 and 0031:898.
  - DEC-029 has no SoD: models.py:289; 0033:67.
  - DEC-064 toolroom: 0031:959-1094.
  - No literal prefix or T values are in Git. The tests use the labelled synthetic `SYN_PREFIX = "9999"` (devtools/phase03_factories.py:46), and test_phase03_schema.py:225 asserts that the rule table is empty after migrate.
  - The removal of the owner cells (cliche_artwork.approve, package.release) is a conservative deny-by-default reading, but it was not surfaced to the employer: REV-0322.
- R03 ✔ PK/FK/unique/check/index are present:
  - Partial uniques: one CURRENT_APPROVED DXF (models.py:298-302); one ACTIVE rule (738-742); the reuse key and one live code per die (882-891).
  - The 14-digit check is a Code14 string (892).
  - Migrations are reversible (roundtrip.log), and 0033 restores the 0022 guard bodies byte-identically (0033:162-176).
  - Concurrency relies on `FOR UPDATE`/`FOR SHARE` locks (0031:686, 942, 969, 1066) and unique constraints. No race test exists yet: REV-0323.
- R04 ✔ No double count:
  - A receipt stays within the requested quantity, under a lock on the request (0031:968-983).
  - A deferred constraint trigger checks that each receipt has exactly its copies plus RECEIVE movements (0031:991-1012).
  - Promise and movement sequences have no gaps (0031:947-950, 1067-1071).
  - Append-only evidence: grants.sql REVOKE UPDATE/DELETE.
  - Outbox/audit writes come in 03.3 (declared).
- R05 n/a — no engine in 03.2. The existing Planning golden harness still passes (pytest_golden_planning.log). The die-code rule activation is DB-gated by the golden match (models.py:770-784).
- R06 ✔ OpenAPI moved to 0.9.1-draft, and CONTRACT_VERSION moved with it (api/views.py:32).
  - Planned operations stay unrouted.
  - `x-aleekhan-decided-by` must name APPROVED decisions, and the RULE_NOT_APPROVED guards stay pinned (test_api_contract_planned_phase03.py:172-186).
  - Per-action permissions are seeded: 0033:64-148.
- R07 n/a — no UI in this step.
- R08 ✔ Security and privacy:
  - Grep of reports/phase-03/step-2 for private paths, user dirs, xlsx/xlsm names or passwords: only the table name `platform_password_history` matches. The junit hostname is `<host>`.
  - TECHNICAL owner BA exception: exactly 13 pairs, enforced by the DB guard (0033:154-176) and pinned by test_phase01_schema.py.
  - Trigger functions use `SET search_path = pg_catalog, pg_temp`, and none is SECURITY DEFINER.
  - `roles_check.sh` was not run for the new REVOKEs: REV-0324.
- R09 ✔ Each module has its own tables (engineering_/supply_/toolroom_/commercial_cliche_artwork_approval).
  - Guards only read other tables; there is no cross-module INSERT/UPDATE in 0031 (grep).
  - The engineering location projection is rebuilt from toolroom events (models.py:2014-2015).
  - The fabrication request is one aggregate with stage ownership (C-90, models.py:1902-1904).
- R10 ✔ (limited) — two read-only sources are registered with no data (0032). The tracker import keeps raw values, provenance and legacy exceptions, never corrected (models.py:942-964, 1034-1070). The import itself comes later.
- R11 n/a — no jobs or SLA in this step. Rollback is documented (REPORT.md:62, ERD §8).
- R12 ✔ CI artifacts are committed: pytest.xml, roundtrip dumps, ruff/mypy logs. The reviewer reproduced ruff, mypy and the schema validation; the DB re-run was blocked by the environment (see above). No mocked evidence.
- R13 ✔ ERD §8, DATA_TABLE, STATE_TRANSITIONS §6.11, PERMISSION_MATRIX §9 (APPROVED v3.0), EVENT_CATALOGUE head, OpenAPI and API_RUNTIME §16 are all updated in the diff. One factual slip: REV-0321.
- R14 n/a — owner acceptance is left to the employer at Gate time.

## ISSUES
- REV-0321 [P3] reports/phase-03/step-2/REPORT.md:12 — the report lists "die code rule revision + type segments + allocation". There is no allocation table: the schema dump has 33 tables and none is an allocation table, and `grep -i alloc` in engineering/models.py and 0031 finds nothing. The sequence comes from the unique `code` + reuse key. — Repro: `grep -c "CREATE TABLE public.engineering_.*alloc" logs/orchestrator/roundtrip/schema_up_1.sql` returns 0. — Fix: correct the wording in REPORT.md/REPORT.json. — Regression test: none.
- REV-0322 [P2] backend/platform_core/migrations/0033_dec062_matrix_v30.py:14-17 and docs/security/PERMISSION_MATRIX_DRAFT.md:286 — the 03.1 draft gave `owner_admin` (OA) a cell for `commercial.cliche_artwork.approve` and `engineering.package.release`. The implementer read the employer's "X only" as also removing those two owner cells, and calls this an "open question of 03.2". The question is not in REPORT.md "Risks / open", not in REPORT.json, and has no decision packet, so the employer will not see it. — Fix: add it to the report's open items and ask the employer one short question (keep deny-by-default until answered). — Regression test: if the answer changes the cells, a matrix version bump plus the existing exact-13-pair owner BA test.
- REV-0323 [P2] backend/platform_core/migrations/0031_phase03_db_guards.py:942,969,1066; tests/test_phase03_schema.py — the "within requested quantity", "contiguous promise/movement seq" and die-code issue uniqueness rules depend on row locks and unique indexes under concurrent transactions. No test runs two concurrent writers (`grep -i "thread|concurren|race" test_phase03_schema.py` finds nothing). — Fix: add DB race tests in 03.3 (engine) at the latest. Two parallel receipts against one request must never exceed the quantity, and two parallel die-code issues for the same reuse key must yield one code. — Regression test: required (concurrency, transactional DB test).
- REV-0324 [P3] ops/db/grants.sql:64-77 — new REVOKE DELETE / UPDATE on PHASE_03 tables, but `ops/db/roles_check.sh` was not run (REPORT.md:55). The runtime-role restriction is unverified for the new tables. — Fix: run roles_check.sh with the PHASE_03 tables in 03.7 (Security & Ops) and attach its log. — Regression test: roles_check covering at least one PHASE_03 append-only table.

Advisory to the orchestrator: the reviewer sandbox could not reach PostgreSQL. A second machine (or CI) re-run of `pytest platform_core/tests/test_phase03_*.py` and `scripts/db_roundtrip.sh` would make the DB evidence independently reproduced, not only committed.

## EMPLOYER ATTENTION
- طبق پاسخ شما «فقط» برای دو مجوز، مالک (owner_admin) فعلاً حق تأیید طرح کلیشه از طرف مشتری و انتشار بسته فنی را ندارد. آیا مالک هم مانند سایر تأییدهای مهندسی این دو حق را مستقیم داشته باشد؟ (پیش‌فرض فعلی: ندارد)
- کد ۱۴ رقمی تیغه تا وقتی مهندسی جدول کامل «نوع محصول → بخش T» را ندهد صادر نمی‌شود (DEC-008).
