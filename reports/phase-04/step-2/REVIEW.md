VERDICT: PASS
PHASE/STEP: PHASE_04 / 04.2 — Database (schema, guards, seed)   COMMIT: 538826f (step commits 0566e60, 13bfc71, 538826f; report 0bd11ae)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-17T12:56Z, advisory while DEC-036 is open
METHOD: clean `git worktree add /tmp/rv042 538826f` (uncommitted 04.3 work in the main tree NOT reviewed);
throw-away PostgreSQL 16 cluster on 127.0.0.1:55432 (trust auth, no password); worktree and cluster removed afterwards.

## Reviewer re-runs (on 538826f)
| Command | Result |
|---|---|
| `ruff check .` / `ruff format --check .` | All checks passed / 522 files already formatted |
| `cd backend && mypy .` | Success: no issues found in 337 source files |
| `pytest platform_core/tests/test_phase04_schema.py` | 33 passed (121 s) |
| `pytest test_phase04_migrations.py test_phase03_step7_ops.py` | 7 passed (209 s) — incl. REV-0362 rework (538826f) and reverse-refused-with-data |
| `pytest test_schema.py test_integration_events.py` | 22 passed (175 s) — schema head pin = 0041 |
| `bash backend/scripts/db_roundtrip.sh` | up -> zero -> up: `schema diff: EMPTY (23960 lines compared)`, `ROUNDTRIP OK`, `makemigrations --check`: No changes detected (21m36s) |
| sha256 of my `schema_up_1.sql` vs committed `logs/migration/schema_up_1.sql` | identical: 83a973a7…c4 (also equals rework-1 evidence `logs/rework1_schema_diff.txt`) |

Not re-run by the reviewer (relied on committed logs, see REV-0423): full unit suite (`logs/rerun_538826f/04_unit.log`:
2384 passed, 7 skipped, exit 0), contract, e2e (`rerun_538826f/09_e2e.log` 40+1 passed), frontend, perf, security,
ops/roles_check (`logs/12_ops.log`, `roles/roles_check.json`). The Run-A unit/contract/e2e logs are correctly marked
`*.runA-invalid.log` and the reason (concurrent 04.3 edits in the same tree) is disclosed in REPORT.md §4.

## CHECKS
- R01 ✔ scope = DB only: diff 40010b9..538826f touches migrations 0039–0041, models, factories, grants/roles_check, ERD/DATA_TABLE/CHANGELOG, tests; only non-DB code change is `engine/events.py:46` schema-head pin (required by existing test). No API/UI/engine logic. No PHASE_04 permission seeded (`0041_phase04_seed_catalogue.py` docstring; `test_phase04_schema.py:248`).
- R02 ✔ seed = the 7 role codes of `handoff/08_UI_AND_UX/DESIGN_CATALOG_52/05_06_prd_listgh/DATA_MODEL.md` l.7; both sources `is_enabled=False`; 30-day staleness labelled `TECHNICAL_DEFAULT`; no waste/time/price values seeded; NULL = unknown (`time_models.py`, `bom_models.py`).
- R03 ✔ PK/FK/UNIQUE/CHECK/index named by convention (`test_phase04_schema.py:115,148`); migrate up/down/up reproduced (EMPTY diff); reverse refused while PHASE_04 rows exist (`0041…py` `unseed`, `PHASE04_ROLLBACK_REFUSED`; `test_phase04_migrations.py:139`); concurrency: OPC cycle guard under per-revision advisory lock (`0040…py` `phase04_opc_dependency_guard`) proven by `test_phase04_schema.py:625` (two threads A->B / B->A).
- R04 ✔ immutability/append-only/draft-only children/frozen decided revisions via 0040 triggers (`0040_phase04_db_guards.py:317-355`) + `grants.sql` REVOKE DELETE / UPDATE on correction table; audit+outbox written by the 04.3 engine in-transaction, same convention as PHASE_03 (`docs/db/ERD.md` §9.3, l.614-615) — no stock/serial writes in this step.
- R05 n/a (engine is 04.3); DB-level guards for RULE_NOT_APPROVED (`phase04_time_standard_guard`) and OPC_DEPENDENCY_CYCLE present.
- R06 n/a — no API in 04.2.
- R07 n/a — no UI in 04.2.
- R08 ✔ app role: no DDL, roles check 167/0 (`logs/12_ops.log`, `roles/roles_check.json`); secret scan + pip-audit in `logs/11_security.log`; DEC-080 no operator identity column enforced by test (`test_phase04_schema.py:173`); grep of diff 40010b9..538826f and of 0bd11ae for passwords / home paths: none found. No private source used (ALEEKHAN_PRIVATE_DIR not set, disclosed).
- R09 ✔ tables prefixed by owning module `engineering_*` / `material_*` (`test_phase04_schema.py:108`, ERD l.539); only cross-module write = seeding two disabled `integration_source` rows via migration (same precedent as 0032).
- R10 n/a — no import executed; provenance columns (`source_sheet`, `source_cell_ref`, `source_raw_value`, `source_formula`, `transform_rule_version`) exist and are immutable (`0040…py` `_PROV`).
- R11 ✔ reverse 0039 restructure cut migration tests 2377 s -> 470 s with identical schema (`logs/rework1_migration_timing.txt`, `rework1_schema_diff.txt`); backup drill / rollback rehearsal PASS in `logs/12_ops.log`.
- R12 ✔ reproduced lint/type/PHASE_04 tests/round trip myself (table above); committed Run-B logs exit 0 on a clean worktree of 538826f.
- R13 ✔ `docs/db/ERD.md` §9, `docs/discovery/DATA_TABLE.md`, `CHANGELOG.md`, event catalogue golden updated in 0566e60.
- R14 n/a — owner acceptance is the employer's, at Gate time.

## ISSUES (no P0/P1/P2)
- REV-0421 [P3] backend/platform_core/migrations/0041_phase04_seed_catalogue.py (docstring) and backend/platform_core/tests/test_phase04_schema.py:248 — text/test name say "DEC-074 OPEN"; DEC-074 was APPROVED 10:56 UTC. Migration is frozen (leave it); rename/re-word the test when 0042 seeds the matrix in 04.3 — regression test: none (naming only).
- REV-0422 [P3] 0040 `LIFECYCLES` (`engineering_time_observation`, `exclusion`) — an exclusion can still be requested/decided after the study is CLOSED and after a standard was drafted from it; the DB does not tie a standard to the sample set beyond the optional `sample_set_hash`. STATE_TRANSITIONS §7.5 does not forbid this, so not a defect of 04.2. Expected in 04.3: the engine fills `sample_set_hash` and refuses approval when the current included set differs — regression test required in 04.3.
- REV-0423 [P3] evidence — reviewer did not re-run the full 27-min unit suite, e2e, frontend, perf, security, ops; those rely on the committed logs (Run B for unit/contract/e2e; Run A at 13bfc71 for the rest, 538826f differs only in one test file). Acceptable for an advisory PASS; the 04.8 report must have one single full CI run on one commit.

## EMPLOYER ATTENTION
- گام ۰۴.۲ فقط پایگاه‌داده است؛ چیزی برای تست دستی شما ندارد. تأیید نهایی شما (R14) در زمان Gate فاز ۴ لازم است.
- نکته برای گام بعد (۰۴.۳): بعد از بسته شدن مطالعه زمان، حذف/استثنای یک مشاهده هنوز ممکن است؛ موتور باید جلوی تأیید استاندارد با نمونه تغییرکرده را بگیرد (REV-0422). اگر قاعده کسب‌وکار شما این است که بعد از بستن مطالعه هیچ استثنایی مجاز نیست، لطفاً اعلام کنید.
