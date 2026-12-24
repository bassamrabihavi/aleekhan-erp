# PHASE_10 / 10.3g — merge of PHASE_06 (a421e26, migrations up to 0061, matrix v6.2); REV-1401, REV-1402
1. IDENTITY: branch `claude/project-thread-nqm510`, **merge of a421e26 into 55604e3, staged, not committed**. No lock, no status change. Synthetic data only.
2. SCOPE: the merge; migrations 1001 to 1006 on top of 0061; silent breaks; REV-1401 and REV-1402 of `step-3f/REVIEW.md` (and the half sentence of REV-1403).
3. CONFLICTS (22 files). "Both" = both texts stand, PHASE_06 first.

| File | Solution |
|---|---|
| `authz/policy.py` (2) | both: `warehouse.opening.post` (0060) and the two pay decisions (1005); comment: **34** approvals of the owner |
| `engine/events.py`, `golden/event_catalogue.golden.json` | event types of both; head `1006_phase10_jobs`; note text of both |
| `management/commands/job_status.py` (5) | both blocks, both verdicts. One loop variable of PHASE_10 renamed: it had the name of a variable of PHASE_06 (found by mypy) |
| `test_api_phase02_integration_access.py`, `test_phase01_schema.py`, `test_phase01_step5_backend.py`, `test_phase01_step7_dec056_v13.py` | role versions at the head: owner 10.1, viewer 10.0; warehouse roles 6.2; approvals of both |
| `test_phase01_authz_engine.py`, `test_schema.py` | both lists |
| `test_phase03_schema.py`, `test_phase03_step7_privacy.py`, `test_phase05_schema.py` | versions of 0060, 0061, then 1004, 1005; owner approvals 34 |
| `test_phase03_migrations.py`, `test_phase04_migrations.py`, `test_phase05_migrations.py`, `test_phase06_migrations.py` | head 1006; grants and permissions of 0060, 0061, 1004, 1005 all taken into account |
| `test_phase06_matrix.py` (4) | PHASE_06's stricter form (kind, status, version and decision of each role); `_version()` also knows 1004 and 1005; 32 -> 34 approvals |
| `docs/api/API_RUNTIME.md`, `docs/ops/DB_ROLES.md`, `ops/db/roles_check.sh` | both sections |
| `tools/ci_local.sh` | performance stages of both, one after the other |

   No check of PHASE_06 was dropped or loosened; `warehouse/`, `integration/`, `openapi-draft.yaml` and its other tests are those of a421e26.
4. MIGRATIONS: no new one. 0058, 0059, 0061 touch nothing that 1001 to 1006 replace. **0060 does**, so two lines of data had to change besides the dependency:
   - 1001: depends on `0061_dec017_matrix_v62`; one leaf, 1006.
   - 1004: `PREVIOUS_VERSIONS` of the owner 6.0 -> 6.1 (else its reverse would have left the owner on 6.0).
   - 1005: the three owner guards are built from the bodies of 0060, not 0054 (32 -> 34 pairs). With 0054 the guards would have lost
     `warehouse.opening.post` on the way up, and the reverse would have restored a guard older than 0061.
   - Reverse tested: schema, roles and grants are those of 0061, guard bodies byte-identical to 0060.
   - A database that already has the old 1001 to 1006 on 0057 must be made new (test databases only; nothing is deployed).
5. SILENT BREAKS (no conflict in git)
   - Fixed: `ops/backup/phase10_drill.sh` went down to 0057, which would have undone PHASE_06 too: now 0061.
   - Better now: deep JSON, NUL and lone surrogates are 400 for PHASE_10 too (shared parser of 06.8); REV-1125 is closed.
   - Checked, nothing to do: idempotency and throttling were changed by PHASE_10 only; no event that PHASE_06 changed has a consumer in costing;
     grants of the tables of 0058 and of all functions (`roles_check.sh`: 384 passed, 0 failed).
   - Costing reads approved unit factors itself; the opening of DEC-017 changes nothing there.
6. REVIEW ITEMS
   - REV-1401: the day is compared in the database: 3 queries for any number of future days (100 days: 12 ms; 521 ms before, measured by the reviewer).
   - REV-1402: every word of `q` must be part of some name or number; product type and category are searched; Persian and Arabic digits work. Order:
     product name, style name (Persian alphabet, collation `fa-x-icu`), id. The cursor is still the last id; its names are read again, so
     a row that left the list meanwhile still marks its place.
7. TEST EVIDENCE: table below. Not run: full suite, engine and flow tests of phases 01 to 05, performance tests, e2e.
8. KNOWN LIMITS
   - If somebody renames a product or style while another person turns pages, a row may be missed or shown twice.
   - `fa-x-icu` needs a PostgreSQL built with ICU.
   - The hint text of the owner guard counts only the decisions up to PHASE_06, not the two of PHASE_10. Text only.
   - `step-7` evidence and the security checklist (3.3) still name 0057 as the lower end; the new drill log is here.
9. ROLLBACK: `git merge --abort`, or revert the merge commit.
10. REVIEW REQUEST: 1004 and 1005 against 0060; `test_phase06_matrix.py`; `_page_by_name`.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | clean |
| `pytest_conflicted_files_schema_events_contract.log` | conflicted files of phases 01 to 05, schema, events, contract | 305 passed |
| `pytest_migrations_03_04.log`, `pytest_migrations_05_06.log` | migration round trips of phases 03 to 06 | 14 passed, 14 passed |
| `pytest_schema_matrix_jobs_one_failure_summary.log` | schema, matrix, jobs of PHASE_10; matrix of PHASE_06 | **1 failed**, 113 passed: my new assertion read a hash instead of the function text |
| `pytest_phase10_schema_and_bases_rerun.log` | the corrected file and the bases | 62 passed |
| `pytest_phase10.log` | all other PHASE_10 tests | 396 passed |
| `pytest_bases_outdated_contract.log` | REV-1401, REV-1402, contract | 59 passed |
| `pytest_phase06_ops_hardening.log` | all other PHASE_06 tests, 06.8 hardening, DEC-017, monitoring, step-7 ops of 01 to 05, imports, rules | 521 passed |
| `roles_check.log` | `ops/db/roles_check.sh` | 384 passed, 0 failed |
| `phase10_drill.log`, `drill.log`, `rollback_rehearsal.log` | the three drills | 32, 34 and 98 checks passed, 0 failed |
| `frontend.log` | typecheck, lint, unit tests after the merge | clean, 351 passed |
| `perf.json` | temporary probe | see 6 |

## Orchestrator's own checks (2026-12-24, before the merge commit)
ruff, format, mypy, makemigrations clean (`logs/orch_static.log`); 57 and 92 tests passed (`logs/orch_1.log`, `orch_3.log`); the 14 migration tests of phases 05 and 06 passed (`logs/orch_mig_0.log` to `_2.log`). A first run of those 14 was cut off by my own time limit and is not counted.
