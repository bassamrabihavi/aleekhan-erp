# PHASE_05 step 05.7 — Security & Ops

```
PROJECT: Aleekhan
PHASE: PHASE_05
STEP: 05.7
COMMIT SHA: TBD (working tree on base 1223b9b, not committed by the implementer)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (pending orchestrator verification + review)
TIME OF REPORT (UTC): 2026-12-21
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification per DEC-083
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no golden test needs raw files in this step)
```

## 1. Scope
PHASE_05 secret / dependency / licence scan, threat analysis for planning, privacy and permission (route parity)
tests, perf, backup / rollback drill for 0046–0050, capacity_solve job monitoring, PHASE_05 security checklist
(signature rows blank for employer, auditor, IT). Open review items REV-0560, REV-0561 (fixed), REV-0525 (checked),
REV-0538 (decided by least privilege), REV-0553 (noted only).

## 2. Changes
- **REV-0560** `planning/integration.py::_lost_inputs`: an input event whose outbox dead letter was DISCARDED
  (audited `platform.outbox.discard`, owner only) no longer counts as lost; the repair need stays OPEN.
- **REV-0561** `ops/monitoring.py::capacity_solve_health` passes `using` to `_lost_inputs`.
- **REV-0538** `api/phase05/capacity_views.py`: `getAvailableCapacity` lists `persons` only for lines on which the
  caller also holds `resource.workforce.read` (matrix v5.0: owner_admin, planning_officer, planning_manager,
  production_manager, line_supervisor LINE scope). management_viewer / maintenance_officer get the line and
  machine totals plus a WARNING `PERSONS_NOT_VISIBLE`. UI (`ScenariosPage.tsx`) shows “—” + “نیاز به مجوز مشاهدهٔ
  نفرات”; OpenAPI description only (still 0.15.0-draft); Playwright `phase05.spec.ts` checks it.
- **REV-0525** already covered: `test_phase05_engine_races.py::test_no_lock_is_held_during_the_search` and
  `::test_result_write_waits_bounded_for_a_machine_lock_and_keeps_nothing` (no change).
- DB grants (`ops/db/grants.sql`): REVOKE UPDATE/DELETE on `planning_input_signal`, REVOKE DELETE on
  `planning_repair_need` (gap left by 05.6). `roles_check.sh` probes these, the matrix v5.0 draft-only guard,
  0050 trigger disable/drop, TRUNCATE, and runs the PHASE_05 runtime (`seed_phase05`, `run_capacity_solves`,
  `job_status`) as the app role.
- Ops: new `devtools/phase05_engine.py::seed_phase05` (synthetic, engine-driven: customer via number counter,
  material via synthetic Rahkaran import, approved package/BOM/OPC, roster, run → approve → apply, absence,
  downtime, input signals / repair need); `ops/backup/drill_verify_phase05.py`; `drill.sh` step [1e] + after-restore
  checks; `rollback_rehearsal.sh` scenarios I (0050 reverse refused with signals, DB stays at head) and J (0050 +
  0049 reverse, 0048 refuses, schema = fresh 0048, forward); scenario G now compares with a fresh 0045 reference
  (the empty PHASE_05 0050–0046 reverse runs first since head moved past 0045).
- systemd `aleekhan-capacity-solves.service`: MemoryMax=4G, CPUQuota=200%, TasksMax=64 (TECHNICAL DEFAULT).
- `tools/licence_check.py` + `tools/licence_policy.json` + `tools/tests/test_licence_check.py`; wired into the CI
  security stage. Licences recorded: ortools Apache-2.0, protobuf BSD-3-Clause, pandas BSD-3-Clause, absl-py
  Apache-2.0, immutabledict MIT, numpy BSD-3/0BSD/MIT/Zlib/CC0; psycopg / psycopg-binary LGPL-3.0-only = reviewed
  exception (dynamic use, needs auditor sign-off).
- Tests: `test_phase05_step7_privacy.py` (28), `test_phase05_step7_pii.py` (1), `test_phase05_step7_ops.py` (7),
  `test_perf_phase05.py` (3, marked `perf`).
- Docs: `docs/security/PHASE_05_SECURITY_CHECKLIST.md` (threat table: solver DoS limits, scenario spam / rate limit,
  MFA on approvals, SoD, line scope, minimal roster, capacity exposure; every cited test/path checked to exist);
  JOB_MONITORING, BACKUP_RESTORE §10, ROLLBACK §3e, DB_ROLES, CI, integration README §13, CHANGELOG.

## 3. Verification (`logs/`)
Env for all backend commands: `PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres ALEEKHAN_ENV=test`, venv `.venv`.
- CI `security` stage PASS (`ci/11_security.log`, `CI_APPEND=1`): secret scan findings=0; licence check
  packages=32 pass=30 reviewed=2 fail=0 (`ci/licences.json`); pip-audit runtime lock no known vulnerabilities;
  dev venv informational 12 findings in 1 package (pip, tooling, not shipped); npm audit 0.
- CI `ops` stage PASS in 1511 s (`ci/12_ops.log`; `ROLES_DB=aleekhan_roles_s57 DRILL_PREFIX=aleekhan_drill_s57
  REHEARSAL_PREFIX=test_aleekhan_drill_s57`): roles check passed=234 failed=0; drill PASS incl. PHASE_05
  invariants, identical counts, 0046–0050 recorded; rehearsal A–J failures 0.
  First ops run FAILED (log overwritten by the rerun; its summary row removed): drill PHASE_02 counter and PHASE_04
  Rahkaran-provenance invariants broken by the first `seed_phase05` (factory customer / material), rehearsal G
  compared with head instead of 0045, J seed arguments shifted by one. All three fixed, then the full rerun above.
- Related pytest, fresh DB (`ALEEKHAN_TEST_DB_NAME=test_s57_rel --create-db`, 18 files: step-7 privacy/pii/ops,
  phase05 integration / contract / flows / engine services / pure / races / db races / line scope races / migrations
  / schema, ops monitoring, phase01–04 step7 ops): 392 passed (`pytest_related.log`). Run before the final
  `phase05_engine.py` change; that module is only exercised by the ops scripts (rerun PASS above).
- Perf (`ALEEKHAN_TEST_DB_NAME=test_s57_perf ALEEKHAN_PERF_OUT=…/perf_phase05.json pytest -m perf`): 3 passed
  (`perf_phase05.log`, `perf_phase05.json`). Solver mid-size (3 lines, 5 days, 30 persons, 6 machines, 40 serials /
  160 ops): 30.0 s at the 30 s time limit, FEASIBLE, checker defects 0, 14 scheduled / 26 unscheduled (synthetic
  capacity is short; not a quality claim). Worker end-to-end 12 serials: 30.1 s SUCCEEDED (budget 120 s). List p95:
  scenarios 30.2 ms, runs 34.9, machines 30.6, downtimes 29.2, roster 25.2, capacity 300 persons × 31 days 375.5 ms
  (budget 5000 ms, TECHNICAL DEFAULT).
- ruff check / format --check clean, mypy 449 files clean, makemigrations --check --dry-run “No changes detected”
  (warning: no aleekhan_dev DB for the history check), tools unittest 52 OK.
- Frontend (`PATH=/opt/node24/bin`): lint exit 0, typecheck exit 0, vitest 175 passed; Playwright
  (`E2E_DB=aleekhan_e2e_p57run E2E_STEP=phase-05/step-7 npm run e2e`) 56 passed + backend-down 1 passed (`e2e.log`);
  fidelity (`FIDELITY_ENFORCE=1`) 23 pages × 4 widths all ≥ 95% (min 95.0% page 16 at 768) (`fidelity/BASELINE.md`).

## 4. Open
- REV-0553 (Gregorian datetime-local inputs) noted only, not changed.
- Proposed (out of scope): per-user cap on queued capacity runs (today: principal rate limit + one active run per
  scenario + horizon/time bounds).
- psycopg LGPL-3.0 exception, systemd resource limits and perf budgets are TECHNICAL DEFAULTS awaiting auditor /
  employer review. DEC-084 (matrix v5.0) still PROVISIONAL.
- Checklist signature rows blank (employer, auditor, IT).

## 5. Rollback
No migration. Revert the step commit; `ops/db/grants.sql` re-applied from the previous revision restores the
former grants.
