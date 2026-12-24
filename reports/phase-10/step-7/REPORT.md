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

## Second round (2026-12-24, on ee9929b, not committed): REV-1337 to 1340, REV-1287
| Finding | Done |
|---|---|
| REV-1337 | Checklist T2 names all accounts that can read all pay: owner, HR officers, HR managers. T3 says plainly that whoever holds the owner's account can reset password and MFA of others and so change pay alone. Both are **ACCEPT?**, open for the employer; nothing was accepted for him |
| REV-1338 | The read-only role has no SELECT on `platform_idempotency_record`: no command, job or report reads it with that role. Role checks extended, also: the labour rate computed from pay is in no table that role may read |
| REV-1339 | The drill compares the whole schema (tables, indexes, constraints, views, functions, triggers, owners, rights). The search for pay fails when `pg_restore` fails, searches text and hex, and must find what is known to be there; a damaged dump and a planted value are refused. The read-only role is tried on 12 tables and views, also the costing ones |
| REV-1340 | Tried: `pg_dump` with the read-only role stops with "permission denied". New `ops/db/backup_role.sql`: a role that reads everything and writes nothing; the drill takes its dump with it |
| REV-1287 | `PHASE_10_EVENTS.md`: outdated estimates and inactive customers are refused by the engine (10.3d) |
| REV-1336 | Checklist T15 and the runbook follow 10.3e: calculation outside the write lock, one at a time, 20 s, 6 a minute, other writes wait 0.25 s at most. **Items 6 and 9 above about the lock describe the state before 10.3e** |

Checklist 2.3, T4 and T12 are no longer provisional (employer, 2026-12-24 08:23 UTC). That approval covers the rules, not the risks marked ACCEPT?.

| Check | Result | Log |
|---|---|---|
| `ops/db/roles_check.sh` | 348 passed, 0 failed | `r2_roles_check.log` |
| `ops/backup/phase10_drill.sh`, first run | **1 failed**, 28 passed: the new schema comparison. 440 lines differed, all because PostgreSQL writes the cast in "= ANY (list)" differently after a restore; same meaning. The script now brings both to one form | `r2_drill_first_run_one_failure.log` |
| the same, second run | 29 passed, 0 failed; 43,832 schema lines equal | `r2_drill.log`, `r2_drill/` |
| pytest security, ops of 05.7, HR races, matrix | **1 failed**, 53 passed: our own test listed the tables closed to the read-only role without the new one | `r2_pytest_one_failure.log` |
| pytest security after correcting the test | 5 passed | `r2_pytest_security_after_the_fix.log` |
| ruff, format, mypy, makemigrations --check | clean (one long line corrected) | `r2_static.log` |

Found: a restored database also loses its owner and connect rights, so every role may connect until they are set again; now in `BACKUP_RESTORE.md` step 4.
Not run: full suite, frontend, `drill.sh` and `rollback_rehearsal.sh` of all phases.
Changed outside the given files: one test of this step (`test_phase10_step7_security.py`), because it pins the list in `grants.sql`.
Open: acceptance of T2, T3, T4, T6, T8, T11; who, other than the owner, reviews the pay log and the resets; IT creates the backup role.

## Orchestrator's own checks of the second round (2026-12-24)
Drill 29 passed, 0 failed (`logs/orch_r2_drill.log`); database roles 348 passed, 0 failed (`logs/orch_r2_roles.log`); labour and security tests
38 passed (`logs/orch_r2_pytest.log`); ruff, format, mypy clean. REV-1359 is fixed in the same commit: `LABOUR_DATA_PENDING` is not kept for the
idempotency key.

## Third round (2026-12-24, on 7a083de, not committed): REV-1341 to 1344
| Finding | Done |
|---|---|
| REV-1341 | `ops/db/backup_role.sql` gives SELECT on the tables, views and sequences of this one database, also on those of later migrations, instead of `pg_read_all_data`. No password hashes, no temporary tables, no large objects, read-only transactions by default. It can be run again and for a second database. **The narrow role is enough:** the dump taken with it restores with equal rows and equal schema |
| REV-1342 | Role checks and drill try to write with the role; every attempt is refused by a missing right, not only by the read-only setting. The drill also tries a second database |
| REV-1343 | T8 says that a superuser can also change pay past the three stages and switch off the protecting triggers, and names the holder of the backup role. Still ACCEPT? |
| REV-1344 | `roles.sql`: the REVOKE now works for later functions. `grants.sql`: PUBLIC may execute none of our functions, the app role all except those with owner rights. All 348 earlier role checks of all phases still pass |

| Check | Result | Log |
|---|---|---|
| `roles_check.sh`, first run | **1 failed**, 370 passed: the new check wrote the dump to `/dev/null` as a file, which `pg_dump` refuses | `r3_roles_check_first_run_one_failure.log` |
| `roles_check.sh`, second run | 371 passed, 0 failed | `r3_roles_check.log` |
| `phase10_drill.sh`, first run | **1 failed**, 31 passed: temporary tables were allowed in the restored database, because the drill skipped the step of the restore guide that sets the rights of the database again. The drill now does it | `r3_drill_first_run_one_failure.log` |
| `phase10_drill.sh`, second run | 32 passed, 0 failed | `r3_drill.log` |
| pytest security of this step, ops of 05.7 | 12 passed | `r3_pytest_security_ops.log` |
| ruff, format, mypy, makemigrations --check | clean | `r3_static.log` |

Limits: the dump holds no passwords of the roles, so a new server needs them from the secret store. The backup role can still connect to a database that lets
PUBLIC connect, as every role can. The 188 functions of the extension `btree_gist` stay open to PUBLIC; they have no owner rights. A dump now carries the
withdrawn right to create large objects, so a restore needs a cluster admin (it did before, because of the owners).
A database made with the old `roles.sql` needs its last two statements once; no server exists yet.
Not run: full suite, frontend, `drill.sh` and `rollback_rehearsal.sh` of all phases.

Orchestrator, third round (2026-12-24): roles 371 passed, 0 failed (`logs/orch_r3_roles.log`); drill 32 passed, 0 failed (`logs/orch_r3_drill.log`).

REV-1345 to 1347 fixed by the orchestrator (2026-12-24): `ON ROUTINE` (tried with a procedure), the old cluster-wide right is taken back (tried), the full command in the docs. Roles 371 passed, 0 failed (`logs/orch_r4_roles.log`); drill 32 passed, 0 failed (`logs/orch_r4_drill.log`).
