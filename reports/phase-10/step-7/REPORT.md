# PHASE_10 / 10.7 — security and operations (part without PHASE_07 and 09)
1. IDENTITY: working tree on `b20be78`, **not committed**. Ahead of the formal start; no lock, no status change. Cloud machine, no private
   sources; synthetic data only.
2. SCOPE: threats, rights in the database, backup, restore, rollback, performance, scans, job monitoring, checklist. The changes of step 10.3d
   (`costing/`, `hr/disclosure.py`, API documents) were being made at the same time and are **not** in these checks: tests and database
   scripts ran on a copy of `b20be78` plus the files of this step. Exception: the secret, licence and package scan ran on the working tree.
3. CHANGES
   - `ops/db/grants.sql`: the application role has no DELETE on 20 tables of the phase and no UPDATE on 9 append-only ones.
     `ops/db/phase10_role_checks.sh` checks it, with a check that no table was forgotten.
   - New `ops/backup/phase10_drill.sh`, `phase10_seed.py`, `phase10_verify.py`: restore, keys, rollback.
   - New tests `test_phase10_step7_security.py` (5) and `test_perf_phase10.py` (5).
   - `docs/security/PHASE_10_SECURITY_CHECKLIST.md`: **prepared, not signed**.
   - `docs/ops/PHASE_10_JOBS.md`: lock, backup of pay, rollback.
   - Shared files, small additions: `tools/ci_local.sh`, `backend/scripts/db_roundtrip.sh` (`phase10`), `docs/ops/DB_ROLES.md`,
     `docs/ops/BACKUP_RESTORE.md`, `docs/db/PHASE_10_TABLES.md`.
4. MIGRATIONS: none.
5. TEST EVIDENCE (logs in `logs/`)

| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations --check | pass; mypy first found 4 errors in the two new test files, corrected | `static.log` |
| Privacy, permissions, contract, disclosure, HR | 146 passed | `pytest_1_privacy_permissions.log` |
| Labour, jobs, schema, ops of 05.7 | 119 passed | `pytest_2_labour_jobs_schema_ops.log` |
| Performance | 5 passed | `perf.log`, `perf_phase10.json` |
| Database roles, all phases | 345 passed, 0 failed | `roles_check.log` |
| PHASE_10 drill | 27 passed, 0 failed | `drill.log`, `drill/` |
| Migrations up, down, up, all phases | schemas equal | `db_roundtrip.log` |
| Secrets, licences, known vulnerabilities (the network was available) | none found | `ci/` |
| Tests of the tools | 52 passed | `tools_unittest.log` |

   Earlier runs that failed, without a kept log; all were mistakes in the new scripts and tests, not in the product: drill 5 of 27, roles 1 of 345, one
   performance test, two security test runs. The first round trip was cut off by my time limit. The tool tests fail 2 of 52 with the system
   Python, which lacks the project packages.
6. MEASURED (300 people; in process, synthetic, this machine; no promise)
   - Pages of 100 rows: p95 between 48 and 140 ms. Estimate with 261 lines: 0.12 s. 300 pay changes: 3.2 s. 500 certificates: 4.4 s.
   - **Labour rate run: 0.3 s with groups of 30, 3 to 4 s with groups of 60 (3 and 5 years of runs). Every other write of the platform
     waits for that time** (up to 3.8 s in the logged run; in one of the three cases the other write came first and did not wait).
     Nothing in the system limits the duration. A write that waits more than 30 s fails.
7. FOUND
   - After a restore the settings of the database roles are missing, so there is no statement timeout: now a step in the restore guide.
   - A refused rollback has already removed 1006: no approved pay change takes effect until `migrate` runs again. In the runbook.
8. OWN CHOICES: a drill of its own instead of longer shared ones; limits of the performance tests are technical, against gross regressions.
9. NOT RUN: full suite, frontend, `drill.sh` and `rollback_rehearsal.sh` of all phases, the changed `ci_local.sh` as a whole (syntax only;
   its two new commands ran by themselves), anything on a server.
10. MERGE LATER into shared files: `docs/ops/ROLLBACK.md`, `JOB_MONITORING.md`, `CI.md`, `CHANGELOG.md`, `PERMISSION_MATRIX_DRAFT.md`.
11. OPEN: the risks marked **ACCEPT?** (T2, T4, T6, T8, T11) and section 4 of the checklist; repeat the tests after 10.3d is committed.
12. ROLLBACK: revert the changes and run the earlier `grants.sql` again (it grants everything first, so the withdrawn rights return).

Committed as `b13b285`.

Orchestrator, own runs on the combined code `e1a8bbe`: costing and contract 140 passed, security / jobs / HR / matrix / labour 119 passed, frontend lint, types, 268 unit tests and build ok; restore drill and role check see `step-7/logs/orch_*_combined.log`.
