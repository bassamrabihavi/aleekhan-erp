# PHASE_06 step 06.7 — Security & Ops

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.7
COMMIT SHA: 8e328ce (worktree on 7411ffe0a19c84ee8919ca0e6f54013ab02efd71)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE; verified by the orchestrator and reviewed: VERDICT PASS, `reports/phase-06/step-7/REVIEW.md`
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification per DEC-083 (related tests)
MACHINE: cloud-vm (ALEEKHAN_MACHINE unset) — ALEEKHAN_PRIVATE_DIR NOT set (no golden test needs raw files in this step)
```

## 1. Scope
PHASE_06 secret / dependency / licence scan, threat analysis for warehouse / supply / Rahkaran import, permission
and field-privacy tests over every PHASE_06 operation (30 seeded roles, the five v6.0 roles of DEC-094, the five
WITHHELD permissions, MFA, four-eyes), perf on the heavy reads and a large synthetic workbook import, backup /
restore drill and rollback rehearsal for 0051–0059, job monitoring (`warehouse_inputs` block: consumer retries /
dead letters / lost inputs, import failures), PHASE_06 security checklist (signature rows blank for employer,
auditor, IT). Carry-over review items REV-0661 (P2), REV-0662 (P3), REV-0663 (P3) of `reports/phase-06/step-6/REVIEW.md`.
No new migration, no decision gate opened, Rahkaran stays read-only.

## 2. Changes
- **REV-0661** `integration/phase06_import.py`: when `import_stock_workbook_with_retry` gives up inside an outer
  transaction (the HTTP idempotency transaction), the failure record is attached to the exception as a
  `PendingImportFailure` instead of being written into the transaction that is about to roll back.
  `import_failure_survives()` (wrapping `write(...)` in `api/phase06/import_views.py::ImportBatchesView.post`)
  writes it as its own unit of work after the rollback, so a 503 leaves exactly one committed FAILED audit row and
  one `platform.integration.import_failed` event. A separate DB connection was rejected: the request transaction
  holds the audit-chain advisory lock, so a second connection writing audit would wait on it (deadlock). If the
  late record itself fails, codes only are logged and the original error is re-raised unchanged. Module docstring
  corrected (the "separate unit of work records" sentence described behaviour that did not exist).
  At top level (no outer transaction) the record is still written inline, as before.
- **REV-0662**: SQLSTATE 40001 is no longer retried inside an outer transaction (`NOT_RETRIED_WHEN_NESTED`): a
  savepoint retry would run inside the same aborted snapshot. The nested call gives up after one attempt (and the
  failure is recorded after the rollback, see above); only the top level retries 40001. 40P01 / lock timeouts are
  still retried on a savepoint (existing test `test_import_retry_inside_an_outer_transaction_uses_savepoints`).
- **REV-0663** `tools/run_logged.sh` (new): every step log starts with `# command:` (exact shell-quoted argv),
  `# cwd:`, the DB-selecting env vars (password only "set: yes/no"), start time; ends with exit code and end time;
  output passes through `tools/redact_paths.py`. All 06.7 pytest / static logs were produced with it.
- Job monitoring `ops/monitoring.py` + `management/commands/job_status.py`: new `warehouse_inputs` block (consumer
  undelivered / retrying / max attempts / dead letters, lost inputs, oldest undelivered age vs 15 min, open and
  delivery-failed needs, last signal; `import`: failures since last success, failures in 24 h, last failed /
  success time and attempts, retry max attempts). Counts on the `using` alias. Reasons `WAREHOUSE_INPUT_LOST`,
  `WAREHOUSE_INPUT_BACKLOG` (TECHNICAL DEFAULT 15 min), `RAHKARAN_IMPORT_FAILED`. Counts / ages / codes only.
- DB least privilege: `ops/db/grants.sql` REVOKE UPDATE, DELETE on `warehouse_input_signal`, DELETE on
  `warehouse_input_need` (06.6 gap: the baseline roles check on HEAD failed 2 checks, see section 3).
  `ops/db/roles_check.sh`: those tables in the probe lists; denied probes for the 0058 / 0059 triggers and guard
  function, TRUNCATE of signals; runs `seed_phase06` + `job_status --json` + `outbox_status --json` as the app role.
- Ops: `devtools/phase06_engine.py::seed_phase06` (new; synthetic, year 2030, through the engines: item import via
  the PHASE_04 path, DIO-proposed / WHM-approved profile, synthetic stock workbook with a price column mapped
  `IGNORED_SENSITIVE` imported through the retry wrapper, locations, two lots (receipt is gated by DEC-017: builder
  ledger rows), move, QA hold, blind count approved by another person, outbox drain through the warehouse
  consumer). `ops/backup/drill_verify_phase06.py` (new, read-only, 8 checks, 16 counts). `drill_seed.py`,
  `drill.sh` (step [1f] + after-restore: verifier, identical counts, 0051–0059 recorded, `warehouse_inputs` 0/0/1).
  `rollback_rehearsal.sh`: scenarios K (0059 reverses, 0058 refused `PHASE06_INTEGRATION_ROLLBACK_REFUSED`, schema
  = fresh 0058) and L (0059–0054 reverse, 0053 refused `PHASE06_ROLLBACK_REFUSED`, schema = fresh 0053, matrix v6.0
  removed then restored); scenarios A–J seed no PHASE_06 rows and drain without the warehouse consumer
  (`DRILL_WAREHOUSE_CONSUMER=0`); scenario I now compares with a fresh 0050 (head is 0059).
- `tools/ci_local.sh` perf stage also runs `test_perf_phase06.py` (`perf_phase06.json`).
- Tests (new): `test_phase06_step7_ops.py` (7), `test_phase06_step7_privacy.py` (30), `test_perf_phase06.py` (3,
  marker `perf`).
- Docs: `docs/security/PHASE_06_SECURITY_CHECKLIST.md` (new; every cited test / path checked to exist by script);
  `docs/ops/JOB_MONITORING.md` "06.7 additions", `BACKUP_RESTORE.md` §11, `ROLLBACK.md` §3f, `DB_ROLES.md`,
  `CI.md` (perf row, ops row, logged commands), `CHANGELOG.md`.

## 3. Verification (`logs/`)
Env for backend commands: `PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres ALEEKHAN_ENV=test`, venv `.venv`. Every
log under `logs/` (except `logs/ci/`, which has its own header) starts with the exact command line.
- Related pytest, fresh DB (`ALEEKHAN_TEST_DB_NAME=test_067_rel --create-db -m "not perf"`, 17 files: phase06
  step7 ops / privacy, integration, reads, api flows, api contract, matrix, migrations, engine services; ops
  monitoring; phase01–05 step7 ops; phase05 / phase04 integration): **327 passed** in 795.74 s
  (`pytest_related.log`).
- Perf (`ALEEKHAN_TEST_DB_NAME=test_067_perf ALEEKHAN_PERF_OUT=…/perf_phase06.json -m perf`): **3 passed**
  (`perf_phase06.log`, `perf_phase06.json`). Budgets are TECHNICAL DEFAULTS (5000 ms p95 per read, 300 s import),
  not SLA. Synthetic: 5 000 lots of one material (2 000 ON_HOLD), 5 000 ledger entries, 2 000 findings,
  5 000-row workbook. p95: lots newest 26.6 ms, `held=true` 26.0, `sort=expiry` 29.4, held=false + expiry sorted
  27.2, ledger 26.4, walk of 10 pages held + expiry 307.2 ms, availability (one unpaged list of 5 000 balances)
  812.9 ms; findings all 30.8 / open 31.5; import 5 000 rows 16.61 s (40 009 raw cells, 5 000 staged rows), staging
  first page 36.0, findings 29.5, raw cells last page 83.7. The perf file got one fix during the step (the
  availability item count read the wrong key, it showed 0); the numbers above are from the rerun after the fix.
- CI `security` stage PASS (`ci/11_security.log`, `CI_APPEND=1`, `PATH=/opt/node24/bin:$PATH`): secret scan
  findings=0 (tree + 489 history commits, 1 allowlisted test literal); runtime lock matches venv (26 packages);
  licence check packages=32 pass=30 reviewed=2 fail=0 (`ci/licences.json`); pip-audit runtime lock: no known
  vulnerabilities; dev/QA venv informational: 12 findings in 1 package (pip 24.0, tooling, not shipped); npm audit
  `--omit=dev` 0 vulnerabilities.
- CI `ops` stage PASS in 2714 s (`ci/12_ops.log`; `ROLES_DB=aleekhan_roles_s67 DRILL_PREFIX=aleekhan_drill_s67
  REHEARSAL_PREFIX=test_aleekhan_drill_s67`): roles check passed=290 failed=0 (`ci/roles/roles_check.json`); drill
  PASS (dump 291 ms, restore 2147 ms, total 111 s; PHASE_06 invariants before / after PASS, counts identical,
  `ci/drill/phase06_before.json` / `phase06_after.json`); rehearsal A–L failures 0 (`ci/rollback/`).
- Baseline on HEAD 7411ffe (clean checkout outside the repo, same ops stage; log not in the repo): roles check 2
  failed (`warehouse_input_need`, `warehouse_input_signal` privileges / probe lists — the 06.6 gap fixed here) and
  rehearsal scenario I failed 2 checks (0058 reverse refused first because the 06.6 consumer wrote warehouse signals
  while draining the PHASE_05 seed). Both pass with this step's changes (above).
- ruff check: all checks passed (`ruff_check.log`); ruff format --check: 805 files already formatted
  (`ruff_format.log`); mypy strict `platform_core` (from backend/): no issues in 497 files (`mypy.log`);
  makemigrations --check --dry-run: "No changes detected" (`makemigrations_check.log`, with `ALEEKHAN_ENV=dev`;
  warning: no `aleekhan_dev` DB for the history check); OpenAPI draft valid, unchanged (`openapi_validate.log`);
  tools unittest 52 OK (`tools_unittest.log`).
- Not run (DEC-083): full backend suite, frontend lint / vitest / Playwright / fidelity (no frontend file changed,
  no UI page in this step).
- Logs redacted with `python3 tools/redact_paths.py --in-place`; grep for home paths, password values and the
  price sentinel in `logs/`: none.

## 4. Open
- **Not found / proposed decision**: a field rule "material labels hidden from warehouse roles" (named in the
  brief as an example) exists neither in matrix v6.0 §14 nor in the contract; not implemented. The field-level
  rules that exist and are tested: blind count figures (count approvers only), raw cells / formula text
  (`integration.raw_cell.read`), the `IGNORED_SENSITIVE` price column (never stored). If wanted, the employer
  decides it as a new DEC.
- Proposed (out of scope): bound on the cell count / uncompressed size of an import workbook before the cells are
  held in memory (checklist 4.5); `getWarehouseAvailability` returns one unpaged list (812.9 ms p95 at 5 000
  balances, within the budget) - paging it is a contract change; record successful import retries (today only
  give-ups are visible); carried proposals: per-user cap on queued runs (05.7).
- Carried: psycopg LGPL-3.0 reviewed exception awaiting auditor; break-glass, TLS / CSP / encrypted backups,
  artifact signing, scheduler on staging, RPO / RTO on staging (checklist section 8).
- Decisions: DEC-015 PROVISIONAL (DEC-068 default); open and kept closed in code: DEC-016, DEC-017, DEC-033,
  DEC-096 – DEC-106. No decision opened by this step.
- Checklist signature rows blank (employer, auditor, IT).

## 5. Rollback
No migration. Revert the step commit; `ops/db/grants.sql` re-applied from the previous revision restores the
former grants (it only adds two REVOKEs).
