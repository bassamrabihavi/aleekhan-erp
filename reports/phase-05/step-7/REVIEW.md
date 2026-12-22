VERDICT: PASS
PHASE/STEP: PHASE_05 / 05.7 — Security & Ops   COMMIT: 62fdf31 (branch claude/project-thread-gezt1z; later commits f47e6a5, 471cbf7 touch only reports/control)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-21, cloud-vm (ALEEKHAN_PRIVATE_DIR not set; no golden test of this step needs raw files)

Re-run by the reviewer (not copied from the report):
- pytest `--create-db` (ALEEKHAN_TEST_DB_NAME=test_rev57_a): test_phase05_step7_privacy/pii/ops + test_ops_monitoring -> 40 passed (166 s).
- pytest `--create-db` (test_rev57_b): test_phase05_integration, test_api_phase05_contract, test_api_phase05_flows, test_phase05_engine_races, test_phase05_migrations, test_phase04_step7_ops -> 223 passed (430 s). This also covers the final `phase05_engine.py` revision, which the implementer's pytest_related.log predates.
- `ops/db/roles_check.sh` (ROLES_DB=aleekhan_roles_rev57) -> passed=234 failed=0, rc=0. It includes the new probes "DELETE planning_repair_need", "UPDATE/DELETE/TRUNCATE planning_input_signal", and "DISABLE/DROP 0050 trigger", all refused, plus the PHASE_05 runtime run as the app role.
- ruff check: all passed. ruff format --check: 449 files already formatted. mypy: no issues in 449 files.
- tools unittest: 52 OK. `tools/licence_check.py`: packages=32 pass=30 reviewed=2 fail=0.
- frontend: lint exit 0, typecheck exit 0, vitest 175 passed.
- Not re-run (evidence taken from logs): drill and rollback rehearsal A–J (logs/ci/12_ops.log "rehearsal PASS (failures: 0)", drill/phase05_after.json status PASS), Playwright e2e (logs/e2e.log real-backend rc=0, backend-down rc=0), fidelity, perf (perf_phase05.log 3 passed).

CHECKS:
- R01 ✔ Scope matches PHASE_05.md 05.7 (secret/dependency scan, privacy/permission tests, perf, backup/rollback, job monitoring, checklist). Code changes are limited to the open review items REV-0538/0560/0561 (capacity_views.py:90-113, integration.py:467-493, monitoring.py:476) plus ops/test/doc files. Nothing touches other phases' business logic.
- R02 ✔ No new business rule. The two behaviour choices were the options proposed in earlier reviews: REV-0538 (step-4 REVIEW: "only holders of workforce read") and REV-0560 (step-6 REVIEW, option "exclude DISCARDED"). Both are disclosed as reversible in PHASE_05_SECURITY_CHECKLIST.md §7. Missing decision-log entry: see REV-0562. Perf budgets and systemd limits are labelled TECHNICAL DEFAULT, not SLA.
- R03 ✔ No migration (makemigrations --check: "No changes detected"). Grants were tightened (grants.sql:114-115) and verified by the reviewer's roles_check run. Rollback rehearsal I/J covers 0050/0049 reverse refusal and forward (logs/ci/rollback/phase05_I.json, phase05_J_forward.json).
- R04 ✔ `planning_input_signal` is append-only and `planning_repair_need` has no hard delete for the app role (roles_check PASS lines). A discard leaves the DEAD_LETTERED signal row and keeps the OPEN repair need (test_phase05_step7_ops.py::test_a_discarded_dead_letter_clears_the_lost_input_but_keeps_the_repair_need, passed). The discard is audited `platform.outbox.discard`, asserted in the same test.
- R05 n/a No engine algorithm change. The solver perf evidence reports FEASIBLE at the time limit with 0 checker defects (perf_phase05.json) and makes no quality claim.
- R06 ✔ The OpenAPI description was updated for PERSONS_NOT_VISIBLE (openapi-draft.yaml, getAvailableCapacity). The role x operation grid, route parity and MFA step-up tests passed (test_phase05_step7_privacy.py:76-207). Field-level least privilege: test_per_person_capacity_only_with_the_roster_read_right (all 7 capacity holders + LINE-scoped supervisor) passed.
- R07 ✔ ScenariosPage.tsx shows "—" + "نیاز به مجوز مشاهدهٔ نفرات" (honest state, not a zero). e2e phase05.spec.ts:354-357 asserts it for the viewer. Screenshots at 1440/1180/768/390 are in reports/phase-05/step-7/screenshots/.
- R08 ✔ Secret scan: worktree [] and history [] (one allowlisted test literal) in logs/ci/secret_scan.json. pip-audit runtime: no known vulnerabilities. npm audit: 0. Licence policy with the psycopg LGPL exception marked REVIEW. Threat table in PHASE_05_SECURITY_CHECKLIST.md §0. Reviewer grep of the 83 committed log/json files: no email, no password value, no private-dir path. PGPASSWORD appears only as "set: no (value never printed)". Phone-like digit runs are UUID fragments of request_id.
- R09 ✔ The `_lost_inputs` change reads OutboxEvent (platform-owned) but does not write it. The consumer still writes planning tables only. seed_phase05 writes through each module's engine (devtools/phase05_engine.py docstring; drill invariants PASS).
- R10 ✔ Discard path documented (docs/integration/README.md §13, JOB_MONITORING.md). Stale flag: freshness leaves INPUT_UNKNOWN for REPAIR_NEEDED after discard. A dead letter that is neither replayed nor discarded still alarms (test_a_dead_letter_neither_replayed_nor_discarded_still_alarms, passed).
- R11 ✔ systemd capacity-solves limits are MemoryMax=4G, CPUQuota=200%, TasksMax=64 (TECHNICAL DEFAULT). Drill with PHASE_05 invariants: PASS. Rehearsal A–J: failures 0. job_status capacity_solve block emits counts/codes only (test_capacity_solve_block_carries_counts_and_codes_only, passed). `using` is passed through (REV-0561, monitoring.py:476, test passed).
- R12 ✔ Reproduced as listed above (263 backend tests, roles 234/0, lint/type, vitest 175). E2E runs against a real backend (e2e.log, throw-away DB aleekhan_e2e_p57run). The report openly discloses the first failed ops run and that pytest_related predates the last seed change.
- R13 ✔ CHANGELOG, docs/ops (BACKUP_RESTORE §10, ROLLBACK §3e, JOB_MONITORING, DB_ROLES, CI), docs/integration README §13, OpenAPI description and the security checklist were updated in the commit.
- R14 n/a Owner acceptance is left to the employer at Gate time. Checklist sign-off rows are intentionally blank.

ISSUES:
- REV-0562 [P2] control/decisions/DECISION_LOG.md / .csv. Problem: REV-0538 (per-person capacity hidden from management_viewer / maintenance_officer) and REV-0560 (an owner's discard of a dead letter clears PLANNING_INPUT_LOST / INPUT_UNKNOWN) were open employer questions in the step-4 and step-6 reviews. They are now implemented with the recommended option, but neither is recorded in the decision log as PROVISIONAL (DEC-068 default), as CLAUDE.md requires. Today they appear only in PHASE_05_SECURITY_CHECKLIST.md §7 as "without a new decision". Repro: `grep -n "0538\|0560" control/decisions/DECISION_LOG.md` returns nothing. Expected fix (orchestrator, no code): record both as PROVISIONAL (DEC-068 default), reversible, and list them in the PHASE_05 Gate packet. Regression test: none (tests already exist for the chosen behaviour). Does not block this step.
- REV-0563 [P3] backend/platform_core/planning/integration.py:545. `input_freshness` calls `_lost_inputs()` on the default DB. That matches the rest of that function (`_undelivered` is also default-only), so it is not a bug today. Note only: if a `using` parameter is ever added to `input_freshness`, pass it through. No test required.
- Carried, no change: REV-0553 [P3] (Gregorian datetime-local inputs) is still open, as the report states.

EMPLOYER ATTENTION:
- دو انتخاب این گام به‌صورت پیش‌فرض و برگشت‌پذیر اعمال شده و باید تأیید یا رد کنید:
  (۱) مدیریت و نگهداری فقط جمع ظرفیت هر خط را می‌بینند و ظرفیت هر نفر را نمی‌بینند (REV-0538).
  (۲) اگر مالک یک رویداد از دست رفته را با ذکر دلیل دور بیندازد، هشدار «ورودی گم‌شده» پاک می‌شود، ولی مورد «نیاز به اصلاح» برای برنامه‌ریز باز می‌ماند (REV-0560).
- استفاده از درایور psycopg با مجوز LGPL به‌عنوان استثنای بررسی‌شده ثبت شده است. ممیز باید آن را در Gate تأیید کند.
- ردیف‌های امضای چک‌لیست امنیتی (کارفرما، ممیز، IT) خالی است و در Gate پر می‌شود.
- محدودیت‌های منابع حل‌کننده (۴ گیگ حافظه، ۲ هسته) و بودجه‌های کارایی پیش‌فرض فنی‌اند. IT باید آن‌ها را روی سرور staging تأیید کند.
