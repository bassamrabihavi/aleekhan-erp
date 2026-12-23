VERDICT: PASS
PHASE/STEP: PHASE_06 / 06.7 — Security & Ops   COMMIT: 8e328ce (report sha fix in 7d3edf3: REPORT.md/.json only, `git diff --stat 8e328ce 7d3edf3`)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-23, cloud-vm, ALEEKHAN_PRIVATE_DIR not set (no golden test of this step needs raw files)

## Re-run by the reviewer (on the 8e328ce tree, /tmp/pg cluster, PG 16.15)
| Command | Result |
|---|---|
| pytest `--create-db -m "not perf"` test_phase06_step7_ops.py + test_phase06_step7_privacy.py (DB test_rev067a) | 37 passed in 120.7 s |
| pytest test_phase06_integration.py + test_ops_monitoring.py (test_rev067b) | 21 passed in 91.3 s |
| pytest test_phase06_migrations.py + test_phase05_step7_ops.py + test_phase06_matrix.py (test_rev067c) | 24 passed in 183.4 s |
| pytest `-m perf` test_perf_phase06.py (test_rev067p) | 3 passed in 86.8 s; p95 lots 25.5-29.9 ms, ledger 21.2 ms, availability 727.6 ms, 10-page walk 238 ms (consistent with report) |
| `bash ops/db/roles_check.sh` (ROLES_DB=aleekhan_roles_rev067) | rc=0, passed=290 failed=0; new 0058/0059 probes denied with "must be owner"/"permission denied", PHASE_06 runtime as app role PASS |
| `bash ops/backup/drill.sh` (DRILL_PREFIX=aleekhan_drill_rev067) | rc=0, drill PASS; PHASE_06 invariants after restore PASS, counts identical, 0051-0059 recorded, warehouse_inputs readable |
| `bash ops/backup/rollback_rehearsal.sh` A-L (REHEARSAL_PREFIX=test_aleekhan_drill_rev067) | rc=0, "rehearsal PASS (failures: 0)", K and L PASS; ~40 min |
| ruff check / ruff format --check | All checks passed / 805 files already formatted |
| mypy --strict platform_core (backend/) | no issues in 497 source files |
| python -m unittest discover -s tools/tests | 52 tests OK |
| tools/secret_scan.py --history | findings=0 PASS (1 allowlisted test literal) |
| bash -n run_logged.sh, drill.sh, rollback_rehearsal.sh | syntax ok |

Not re-run: the full backend suite and frontend (DEC-083; no frontend file in the diff, `git show --stat 8e328ce`). The implementer's 327-test related run (`logs/pytest_related.log`) carries an exact command header.

## CHECKS
- R01 ✔ The scope matches PHASE_06.md:24 (secret/dependency scan, privacy/permission tests, perf, backup/rollback, job monitoring, checklist) plus the carried REV-0661..0663. There is no migration and no frontend change (`git show --stat 8e328ce`, 156 files: backend/ops/docs/tools/reports).
- R02 ✔ No new business rule. The "material labels hidden" rule is reported as not found instead of being invented (REPORT.md §4, checklist §0). The 15 min backlog and the perf budgets are labelled TECHNICAL DEFAULT (monitoring.py `WAREHOUSE_INPUT_BACKLOG_WARN`, perf json `budget_basis`).
- R03 ✔ No schema change. grants.sql:131-135 adds REVOKE UPDATE,DELETE on warehouse_input_signal and DELETE on warehouse_input_need. Rollback rehearsal K (0059 reverses, 0058 refuses) and L (0059-0054 reverse, 0053 refuses `PHASE06_ROLLBACK_REFUSED`) pass on my re-run.
- R04 ✔ REV-0661: phase06_import.py `PendingImportFailure` + `import_failure_survives()` write exactly one FAILED audit row and one import_failed event after the rollback. Evidence: test_phase06_step7_ops.py:134 `_failures() == (1, 1)`, and a same-key retry gives 201 with no new failure row. REV-0662: `NOT_RETRIED_WHEN_NESTED={"40001"}`, ops test :225. The recorder never masks the original error (it logs codes only). ATOMIC_REQUESTS=False (settings.py:148), so the wrapper really is outermost.
- R05 n/a No engine algorithm change. The devtools seed `seed_phase06` is synthetic (year 2030, SYN codes, docstring label).
- R06 ✔ Every other seeded role is refused every PHASE_06 operation, WITHHELD ops are refused, MFA step-up is enforced over HTTP, route parity holds, and SoD (one person with both duties) is covered (test_phase06_step7_privacy.py:157-431, passed on re-run). The OpenAPI response of the 503 is validated (ops test :156).
- R07 n/a This is not a UI step. No UI page is in scope and no frontend file changed.
- R08 ✔ The secret scan is clean (re-run). The CI security stage shows pip-audit runtime clean, npm audit 0 and licences fail=0 with 2 reviewed (`logs/ci/11_security.log`, `licences.json`). The price sentinel is never stored or logged (privacy test :431). The new monitoring output has no ids, hashes or labels (ops test :288). Committed files contain no home paths, password values or xlsx/xlsm/csv files (grep over `git show --name-only 8e328ce`).
- R09 ✔ Monitoring is read-only SELECTs. The failure record goes through the existing `record_import_failure` unit of work in integration. The seed uses engine paths except for the DEC-017-gated receipt (builder ledger rows, documented).
- R10 ✔ Rahkaran stays read-only. Drill invariants `rahkaran_stock_source_read_only` and `raw_cells_kept_and_the_sensitive_column_never_stored` PASS after restore (re-run).
- R11 ✔ Drill and rehearsal re-run PASS. `job_status` has the `warehouse_inputs` block with WAREHOUSE_INPUT_LOST / BACKLOG / RAHKARAN_IMPORT_FAILED (ops tests :288, :336). Perf is within the technical budget (re-run).
- R12 ✔ Logs carry exact command headers (REV-0663 `tools/run_logged.sh`, e.g. `logs/pytest_related.log:1-10`). All key results were reproduced by me (table above). See REV-0671 for the tree mismatch of the CI logs.
- R13 ✔ CHANGELOG.md, docs/ops/{JOB_MONITORING,BACKUP_RESTORE,ROLLBACK,DB_ROLES,CI}.md and docs/security/PHASE_06_SECURITY_CHECKLIST.md are updated. The OpenAPI is unchanged (`logs/openapi_validate.log`).
- R14 n/a This is left to the employer at Gate time. The checklist signature rows for employer, auditor and IT are blank, as intended.

## ISSUES
- REV-0671 [P3] reports/phase-06/step-7/logs/ci/summary.md:9 — The CI security/ops stages ran on a worktree whose `backend` tree is 0224a15, but `git rev-parse 8e328ce:backend` = be70cb0. The only difference is platform_core/tests/test_schema.py (+3 lines, `git diff --stat 0224a15 8e328ce:backend`), so the runtime is identical, and the reviewer re-ran roles/drill/rehearsal on 8e328ce with PASS. Expected fix: in future steps, run the CI stages on the exact committed tree, or state the tree delta in the report. No regression test needed.
- REV-0672 [P3] backend/platform_core/integration/phase06_import.py `in_outer_transaction()` — This relies on Django's private `Atomic._from_testcase` attribute. A Django upgrade could silently change nested detection, and then the give-up record would be dropped or rolled back. Expected fix: add a unit test asserting the attribute exists on TestCase atomics, or a version pin note in the docs. Regression test: assert `in_outer_transaction()` is False under `django_db(transaction=False)` and True inside `transaction.atomic()`.
- REV-0673 [P3] reports/phase-06/step-7/logs/ci/rollback/*.sql — About 40 MB of full schema dumps are committed per step (05.7: 28 MB, 04.7: 17 MB) and the repo keeps growing. Expected fix: commit the diffs and SHA-256 of the dumps only, and keep the dumps as CI artifacts. No regression test needed.
- REV-0674 [P3] docs/security/PHASE_06_SECURITY_CHECKLIST.md §0 "Workbook import DoS" — Nothing caps the cell count or uncompressed size before the cells are held in memory. An xlsx is a zip, so a file under 50 MiB can expand much larger. The exposure is limited to the DIO/WHM/OA roles and the rate limit. The implementer already lists this as a proposal. Expected fix: a `MAX_CELLS` / uncompressed-size refusal before load, as a technical default. Regression test: a crafted oversized-sheet workbook is refused with no rows written.

No P0/P1/P2 issue is open.

## EMPLOYER ATTENTION
- چک‌لیست امنیتی فاز ۶ (docs/security/PHASE_06_SECURITY_CHECKLIST.md) هنوز امضای کارفرما، ممیز و IT را ندارد. باید در Gate امضا شود.
- قانون «پنهان بودن نام مواد از نقش‌های انبار» در ماتریس و قرارداد نیامده و پیاده هم نشده است. اگر چنین قانونی می‌خواهید، باید تصمیم تازه بگیرید (توصیهٔ ممیز: لازم نیست، چون انباردار برای کارش نام ماده را لازم دارد).
- پیشنهاد فنی: برای فایل اکسل ورودی سقف تعداد سلول گذاشته شود تا فایل‌های بسیار بزرگ سرور را کند نکنند. این پیشنهاد فنی است و قانون کسب‌وکار نیست.
- DEC-015 همچنان «PROVISIONAL (پیش‌فرض DEC-068)» است. تصمیم‌های DEC-016، DEC-017، DEC-033 و DEC-096 تا DEC-106 باز مانده‌اند و عملیات وابسته به آن‌ها در سیستم بسته است.
