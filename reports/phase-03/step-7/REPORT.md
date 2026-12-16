# PHASE_03 step 03.7 — Security & Ops

Machine: **cloud-vm** (Claude Code cloud session; Ubuntu 24.04, Python 3.12, PostgreSQL 16, Node 24.22). Implementer: `aleekhan-implementer`; verification run by the orchestrator on `e0db294` (all 13 `tools/ci_local.sh` stages). Aio-Prog (work-windows) still offline; work is on branch `claude/project-thread-gezt1z` ([PR 1](https://github.com/bassamrabihavi/aleekhan-erp/pull/1)).

## Inputs
`handoff/03_PHASE_PLAN/PHASE_03.md` (03.7: secret scan, dependency scan, privacy/permissions tests, perf, backup/rollback & job monitoring; security checklist signed). Precedent: PHASE_02 step 02.7. Owed items: REV-0324 (roles_check for PHASE_03 tables, from 03.2), REV-0362 (0038 reverse refusal test, from 03.6), 03.4 risk 1 (SimilarDiesView / DieCountsView scans measured).

## Scope delivered (`e0db294`)
- **Checklist** `docs/security/PHASE_03_SECURITY_CHECKLIST.md` (PHASE_02 format): §0 threat table for DXF upload/parse, tracker/cliche imports, die-code rule MFA API (DEC-071), DXF retry (DEC-073), outbox dispatcher + projection consumer, job runner; every item cites a test or log; PROVISIONAL DEC-069..073 and the open question "retry requires MFA?" listed; **sign-off rows blank for the employer at the Gate**.
- **Permissions** `test_phase03_step7_privacy.py`: matrix built from migration constants (0010, 0022, 0033 + 0038 v3.2 row) equals the migrated DB; every role (20) × every PHASE_03 HTTP operation (112): no grant → 403 ACCESS_DENIED, grant → never 401/ACCESS_DENIED/500, responses validated against OpenAPI; fresh-MFA check on 26 operations × holder roles (43 cases → 401 MFA_REQUIRED); retry asserted not MFA-flagged (current PROVISIONAL state).
- **PII/redaction** `test_phase03_step7_pii.py`: synthetic encrypted tracker workbook (password only from env), tracker dry-run/apply, cliche import, DXF runs ok/failed, HTTP retry, status commands; then every DB table, logs and stdout scanned: no password, private-dir path, absolute path or private markers; DXF summaries counts + hashes only.
- **Perf** `test_perf_phase03.py` (marker `perf`, synthetic, TECHNICAL DEFAULT budgets) wired into the perf stage (`perf_phase03.json`).
- **Job monitoring**: `ops/monitoring.py` `dxf_extraction_health()` (DXF_RUN_STALE, DXF_QUEUE_BACKLOG 15 min default, failed 24 h, awaiting retry) in `job_status` / `outbox_status` (JSON + text, `--fail-on warn`); dead-lettered projection event reports critical. Tests `test_phase03_step7_ops.py`.
- **REV-0362**: reversing 0038 refused (IntegrityError, stays at 0038) when attempt 2 exists; succeeds with attempt-1 rows only, rows kept, forward schema identical.
- **REV-0324**: `ops/db/roles_check.sh` extended to PHASE_03: DELETE refused on 22 tables, UPDATE+DELETE on 7 append-only tables, audit triggers not removable by the app role, trigger ↔ privilege match (29 tables), tracker import / DXF run / job + outbox commands work under the app role.
- **Defect found by REV-0324 and fixed (PHASE_01 module, for reviewer attention)**: `jobs/service.py` `_lock` used `select_for_update()` with `select_related("job_type")`, locking `platform_job_definition` too → "permission denied" under the least-privilege app role for DXF runs and PHASE_01 `run_housekeeping`. Fix `select_for_update(of=("self",))`. roles_check 127/129 before, 129/129 after.
- **Backup/rollback**: `drill_seed.seed_phase03()`, `drill_verify_phase03.py` (read-only invariants before dump and after restore); `rollback_rehearsal.sh` scenarios E (0038 reverse refused with attempt 2) and F (0038 reverses, 0037 reverse refused by job-run FK, schema = fresh 0037, forward + invariants).
- Docs: `JOB_MONITORING.md` runbook for `run_outbox_dispatcher`, `run_dxf_extractions`, `import_die_tracker`, `import_cliche_book` (schedule, retry, failure handling); `BACKUP_RESTORE.md` §8, `ROLLBACK.md` §3c, `DB_ROLES.md`, `CI.md`; CHANGELOG 03.7.
- **CI** (this report commit): GitHub job `timeout-minutes` 45 → 120. After the 03.6 lock fix, GitHub CI on PR 1 is green through lint … E2E on PostgreSQL 17 but was cut at 45 min during perf (run on `e0db294`).
- No new migrations.

## Evidence — orchestrator run on `e0db294` (`reports/phase-03/step-7/logs/`)
| Stage | Result | Log |
|---|---|---|
| lint | PASS | 01_lint.log |
| type (mypy strict) | PASS | 02_type.log |
| tools | PASS | 03_tools.log |
| unit/integration | PASS — 2340 passed, 7 skipped (private sources absent) | 04_unit.log |
| migration round-trip + makemigrations --check | PASS | 05_migration.log |
| API contract | PASS — 18 passed | 06_contract.log |
| authorization | PASS — 2461 passed | 07_authz.log |
| frontend | PASS — vitest 116/116, lint, typecheck, build | 08_frontend.log |
| E2E | PASS — 40 passed + backend-down 1 | 09_e2e.log |
| perf (PHASE_00/01/02/03) | PASS | 10_perf.log, perf_phase03.json |
| security: secret scan **full history (303 commits)**, lock check, pip-audit runtime, npm audit | PASS — 0 findings, 0 runtime vulnerabilities | 11_security.log, secret_scan.json, pip_audit_runtime.json |
| ops: roles_check (incl. PHASE_03), backup/restore drill, rollback rehearsal A–F | PASS — roles_check 129/129, drill PASS (dump sha256 9b13a804…), rehearsal failures 0 | 12_ops.log |
| artifacts: SBOMs, dist hashes | PASS | 13_artifacts.log |

PHASE_03 perf (cloud-vm, synthetic, TECHNICAL DEFAULT, not an SLA; `perf_phase03.json`):
| Area | Result | Budget |
|---|---|---|
| Tracker import 5000 register + 1200 supply + 2000 Rahkaran | dry-run 20.21 s, apply 12.45 s | 300 s |
| Die list / search / SimilarDiesView / counts (5000 dies) | p95 33.9 / 30.4 / 173.6 / 36.4 ms | 5000 ms |
| DieCountsView after large import | p95 211.8 ms | 5000 ms |
| Cliche import 3000 rows; list / search / conflicts / counts | 5.68 s; p95 36.6 / 44.5 / 215.6 / 36.9 ms | 300 s; 5000 ms |
| DXF runner 20 runs × 25 groups | 13.84 runs/s, 346 candidates/s | ≥ 0.2 runs/s |
| Outbox drain 2000 events | 283.1 events/s | ≥ 50 events/s |

## Not in this step / known limits
- DXF parsing runs inside the app process (no OS-level sandbox); recorded in the checklist as accepted risk with follow-up.
- No scheduler shipped; runbook documents cron-style schedules.
- Private golden evidence (REV-0361) still needs Aio-Prog.
- cloud-vm uses PostgreSQL 16 and a substitute Chromium build (see 03.6 report); GitHub CI on PG 17 to be linked once green with the new timeout.

## Risks / open
1. DEC-069..073 PROVISIONAL (DEC-068 default) — confirm at the Gate.
2. Retry without MFA (open question; recommendation: keep without MFA, audited only).
3. `jobs/service.py` change touches a PHASE_01 module (bug fix, PHASE_01 job tests 51 passed + full unit stage).
4. REV-0322 (owner cells question) still open from 03.2.
5. Reconcile Aio-Prog unpushed work and merge PR 1 before the Gate tag.

## Rollback
Revert `e0db294` and the report commit (no migrations; tests/docs/ops scripts and the one-line lock fix).
