VERDICT: PASS
PHASE/STEP: PHASE_04 / 04.7 — Security & Ops  COMMIT: 8e0afd0 (8e0afd05a8dab3defd646e4bef887cf86a404dee)
REVIEWER: aleekhan-reviewer (independent, advisory while DEC-036 open) | 2026-12-17 | machine: cloud-vm, ALEEKHAN_PRIVATE_DIR not set
METHOD: clean worktree `git worktree add /tmp/rv047 8e0afd0` (removed afterwards); DEC-083 = related tests + review. Own throw-away DBs `test_rv047_a..d`, `aleekhan_roles_rv047`, drill prefix `aleekhan_drill_rv047`, rehearsal prefix `test_aleekhan_drill_rv047` (all dropped; `pg_database` / `pg_roles` checked empty afterwards). Ports 8000/5173 not used; /tmp/wt043fix not touched. Main tree not touched except this file.

## Re-run by the reviewer (on the commit, not on the implementer's worktree)
- New + touched tests: `pytest --create-db test_phase04_step7_privacy test_phase04_step7_pii test_phase04_step7_ops test_phase04_integration test_phase04_migrations` -> **53 passed**, exit 0.
- Regression (monitoring / fixture / conftest change): `pytest --create-db test_ops_monitoring test_phase01_step7_ops test_phase02_step7_ops test_phase03_step7_ops test_api_phase04_contract test_api_phase04_flows test_phase04_schema test_phase04_engine_services test_phase04_engine_pure test_phase04_privacy_grid test_phase04_gate_b_golden test_integration_events` -> **376 passed, 1 skipped** (Gate b golden: "ALEEKHAN_PRIVATE_DIR is not set on this machine (DEC-028; never faked)"), exit 0.
- `--reuse-db` fix: created a DB with `--reuse-db --create-db`, `manage.py flush --no-input` -> `platform_schema_meta=0, platform_role=0`; then `pytest --reuse-db test_phase04_schema test_phase04_engine_services test_phase04_step7_ops` -> **73 passed**. Claim reproduced.
- `ops/db/roles_check.sh` -> `roles check: passed=180 failed=0`, exit 0 (matches report).
- `ops/backup/drill.sh` -> `drill PASS`, PHASE_04 invariants before/after, counts identical, 0039-0045 recorded, `bom_dry_run.awaiting_decision=1` after restore.
- `ops/backup/rollback_rehearsal.sh` A-H -> `rehearsal PASS (failures: 0)`; G: 0045 reverse refused (PHASE04_ROLLBACK_REFUSED), schema == fresh head, forward clean; H: 0045/0044 reversed, refused at 0043, schema == fresh 0043, forward + invariants PASS.
- Perf `pytest -m perf test_perf_phase04.py` -> 4 passed; BOM aggregate p95 162.7 ms (521 nodes / 1000 lines), OPC validate p95 51.4 ms, budgets 5000 ms (TECHNICAL DEFAULT, not SLA). Same order as the report's numbers.
- `ruff check .` All checks passed; `ruff format --check` 593 files formatted; `mypy .` no issues in 386 files; `makemigrations --check --dry-run` No changes detected; `tools/secret_scan.py --history` findings=0 (1 allow-listed test literal).
- Checklist evidence: every `tests/<file>::<test>` and every repo path cited in `docs/security/PHASE_04_SECURITY_CHECKLIST.md` resolved to an existing file / `def` (script check, 0 missing).

## CHECKS
- R01 ✔ scope = phase line 24 (secret/dependency scan, privacy/permission tests, perf, backup/rollback, job monitoring, checklist). Only extras: stale-run sweep in `engineering/bom_workbook_import.py:303-316` (monitoring follow-up of 04.6) and test-infra reseed (`devtools/engine_fixtures.py:198-247`, `tests/conftest.py:73-87`) — both tied to ops/test isolation, no new feature, no migration.
- R02 ✔ no business rule invented: lease 30 min reused from `dxf_jobs.RUNNER_POLICY` (TECHNICAL DEFAULT), perf budgets labelled TECHNICAL_DEFAULT; DEC-081/082 marked PROVISIONAL in checklist §7.
- R03 ✔ no migration; rehearsal G/H + `test_phase04_migrations` re-run green; `grants.sql:90-92` REVOKE DELETE on column-map table verified by roles check (180/0).
- R04 ✔ (with REV-0471 P2) stale sweep uses `jobs.finish` (audited, state machine); drill invariant `validated_imports_have_a_succeeded_dry_run` PASS.
- R05 n/a no engine logic changed (OPC/BOM perf only).
- R06 ✔ OpenAPI change is description text only (`docs/api/openapi-draft.yaml:30958-30964`); contract tests 376-run green; role×operation grid for the 12 other roles in `test_phase04_step7_privacy.py` passed.
- R07 n/a no UI in this step.
- R08 ✔ secret scan 0, pip-audit runtime no known vulns (`logs/ci/11_security.log:68-69`), npm audit 0 (`:89`); PII marker test `test_phase04_step7_pii.py` (encrypted synthetic export, markers absent from evidence tables/logs/console) passed; committed logs grep: no home paths, e-mails or password values.
- R09 ✔ engineering writes job runs only via `jobs.service.finish`; `ops/monitoring.py:353-399` read-only SELECTs.
- R10 ✔ Rahkaran READ_ONLY + legacy BOM never applied asserted by `drill_verify_phase04.py` after restore and after rehearsal forward.
- R11 ✔ drill + rehearsal + roles + perf re-run green; `BOM_DRY_RUN_STALE` / `BOM_DRY_RUN_RETRY_NEEDED` in `job_status` and `outbox_status` (`test_phase04_step7_ops.py:118-154`).
- R12 ✔ (with REV-0472/0473 P3) all claims reproduced by the reviewer on the commit; implementer's CI ops/security logs were produced on a worktree whose `backend` tree id (406dcd2…) differs from the commit (288c14a…); `ops`/`tools` tree ids match. Reviewer re-run closes the gap.
- R13 ✔ CHANGELOG, JOB_MONITORING, BACKUP_RESTORE §9, ROLLBACK §3d, DB_ROLES, CI docs updated in the commit.
- R14 n/a — owner acceptance and checklist sign-off rows (employer / auditor / IT) left blank for the Gate, as required.

## ISSUES
- REV-0471 [P2] backend/platform_core/engineering/bom_workbook_import.py:303-316 — `_finish_stale_runs` is check-then-act without a lock/state filter at finish time: (a) two concurrent dry runs of the same import both select the same stale run; the second `jobs.finish` hits `JOB_MACHINE.assert_transition(FAILED, FAILED)` (`jobs/service.py:47-51,103`) and aborts the operator's run with an unhandled error; (b) a legitimately slow run (>30 min lease) is marked FAILED RUN_STALE by a second run, then its own `jobs.finish(ok=True)` raises after `_record` already committed VALIDATED -> import VALIDATED with no SUCCEEDED job (breaks drill invariant `validated_imports_have_a_succeeded_dry_run`). — repro: start run A, age it past the lease, call `dry_run_bom_import` twice concurrently; or let A finish after B swept it. — expected fix: finish only rows still RUNNING under `select_for_update(skip_locked)` / tolerate an already-final run (like `dxf_jobs.fail_stale_runs` re-check), and make the late `finish` of a swept run not raise. — regression test: concurrent sweep + late finish of a swept run.
- REV-0472 [P3] reports/phase-04/step-7/ — `REPORT.json` (handoff schema, CLAUDE.md loop step 5) missing again (repeat of REV-0464); `logs/pytest_step7_related.log` / `pytest_after_stale_sweep.log` do not record the command / file list, so "285 related" and "77 affected" cannot be matched to a test set. — fix: add REPORT.json and the commands in 04.8.
- REV-0473 [P3] reports/phase-04/step-7/logs/ci/ — ops/security stages ran on a dirty worktree (summary.md: 14 modified, 9 untracked; backend tree id ≠ commit). Also `tools/redact_paths.py` rewrites the word "root" in evidence (`12_ops.log:223` key shows `approved_bom_one_<user>_and_maker_checker`), corrupting an evidence key. — fix: the full CI before Gate (DEC-083) must run on the committed tree; narrow the redaction of "root" to path/account contexts.

## EMPLOYER ATTENTION
- گام 04.7 از نظر ممیز PASS است (مشورتی، تا تصویب DEC-036). ایراد مهم (P0/P1) نیست؛ یک ایراد P2 در هم‌زمانی بستن اجرای «گیر کرده» پیش‌خوانی BOM برای گام بعد ثبت شد.
- چک‌لیست امنیتی فاز ۴ امضای شما، ممیز و IT را در زمان Gate لازم دارد (ردیف‌ها خالی‌اند).
- DEC-081 و DEC-082 هنوز PROVISIONAL (پیش‌فرض DEC-068) هستند و باید در بستهٔ Gate تأیید یا اصلاح شوند.
- شواهد Gate B با منابع خصوصی فقط روی ماشین محل کار ممکن است (اینجا رد شد، جعل نشد).
