VERDICT: PASS
PHASE/STEP: PHASE_05 / 05.4 — Backend/API   COMMIT: 0a0b87a (later commits 2124488, ae625db only touch control/* and reports/phase-05/step-4/{REPORT.*,logs/orch_*}; verified with `git diff --stat 0a0b87a HEAD`)
REVIEWER: aleekhan-reviewer (independent, read-only; machine cloud-vm, ALEEKHAN_PRIVATE_DIR not set, all test data synthetic)

## Re-run by the reviewer (logs in /tmp/rev054, not committed)
- `ruff check .` -> All checks passed; `ruff format --check .` -> 438 files already formatted; `mypy .` -> no issues in 438 source files; `manage.py makemigrations --check --dry-run` -> No changes detected.
- pytest (`--create-db`, ALEEKHAN_ENV=test, DB test_rev054b): test_api_phase05_contract, test_api_phase05_flows, test_phase05_engine_services, _engine_pure, _engine_races, _db_races, test_integration_events, test_authz_route_parity, test_api_contract, test_api_contract_planned -> **4180 passed, 0 failed** (333 s).
- pytest test_phase05_schema + test_phase05_migrations (DB test_rev054c) -> **38 passed**.
- openapi-spec-validator on docs/api/openapi-draft.yaml -> valid, 0.14.0-draft, 393 paths, 485 operations (matches logs/openapi_validate.log).

## CHECKS
- R01 Scope ✔ — diff limited to api/phase05/*, PHASE_05 engine services (resources/lines.py, workforce/roster.py, maintenance/register.py, calendars/capacity/read_models), contract, docs, tests; 2 operations kept PLANNED with reason (openapi-draft.yaml:19326, :21416) instead of inventing rules. step-3 REPORT §6 addendum is documentation only.
- R02 Source of truth ✔ — no new business numbers; MAX_WINDOW_DAYS / MAX_SPAN_DAYS = 92 labelled TECHNICAL DEFAULT (api/phase05/common.py:37, planning/capacity.py:54); FastTrack approval closed (schedule_views.py ApproveFastTrackView, DEC-014); new rules (PERIOD_OVERLAP on absences/skills/assignments, REV-0535/0536 semantics) surfaced to employer in REPORT §6 as PROVISIONAL items.
- R03 Database ✔ — no migration (head 0049 unchanged, makemigrations --check clean); overlaps refused in service with 05.2 EXCLUDE constraints as second line; test_phase05_schema/migrations 38 passed.
- R04 Transactions/ledger ✔ — every write through phase03 `write()` + engine unit_of_work (audit `<resource>.<verb>` + outbox via `record5`, planning/p5common.py); If-Match on state changes; startScenarioRun passes HTTP Idempotency-Key to engine (capacity_views.py RunsView.post), flow test asserts replay = same run, count == 1 (test_api_phase05_flows.py:787-793).
- R05 Engine ✔ — REV-0536 rewrite of demand_buckets (planning/programs.py) with regression test in test_phase05_engine_services.py; event/refusal goldens regenerated and asserted (test_integration_events passed); TC14 "time limit never OPTIMAL" and WHAT_IF never committed exercised in flows (test_api_phase05_flows.py:903+).
- R06 API ✔ — OpenAPI valid; permission per action via `required_action`/`write_action` + ScopedPermission (api/phase01/common.py:83-89, MFA step-up generic); record scope via `scoped`/`object_or_404` (GLOBAL) and `line_filter`/`require_line` (LINE); engine `authorize` defaults to GLOBAL_RECORD (product_identity/usecase.py:44) so a LINE-scoped grant cannot write GLOBAL-only records; ETag/If-Match, cursor pagination, request id, problem+json covered by contract test (184 tests) and phase01–04 contract tests still pass.
- R07 UI n/a — no UI in 05.4 (05.5).
- R08 Security ✔ — role x operation grid, SELF_APPROVAL_FORBIDDEN (flows :419, :557), MFA_REQUIRED runtime (flows :197, :852), line supervisor 404 on foreign line (flows :684-692), rate limit 429 (flows :1099); `git show 0a0b87a` grep for password/secret/national/phone/salary finds only privacy-policy text; event payloads ids only (roster.py `_a_payload`, `_m_payload`).
- R09 Module ownership ✔ — writes stay in planning/resources/workforce/maintenance owners; firm demand read via planning_demand_v (`programs._demand`), no write to commercial tables.
- R10 Integration n/a — 05.6.
- R11 Ops ✔ (partial, accepted for this step) — `run_capacity_solves` worker: fails stale leases, JSON counts only, exit 1 on failure (management/commands/run_capacity_solves.py); flow test test_worker_command_status_and_stale_runs passed. Scheduling (cron/systemd) left to 05.7/ops, declared in REPORT §7.
- R12 Tests/evidence ✔ — reviewer reproduced lint/type/tests above; implementer + orchestrator logs present in reports/phase-05/step-4/logs/ (pytest_api_contracts.log 4983 passed, orch_02_pytest.log 4141 passed). Full ci_local.sh not run (DEC-083), declared.
- R13 Docs ✔ — openapi-draft 0.14.0-draft, API_RUNTIME.md §21, ERROR_CODES.md (2 reasons), EVENT_CATALOGUE.md (303 events) updated in the commit.
- R14 Owner acceptance n/a — left to the employer at Gate time.

## ISSUES (none P0/P1)
- REV-0537 [P3] backend/platform_core/workforce/roster.py:334-340 (same pattern maintenance/register.py:316, :363, :409, :449) — line-scope authorization (`authorize_line`) reads the member's home line / the machine's line **before** the row lock; a concurrent `updateWorkforceMember` / `updateMachine` moving the record to another line can let a line supervisor of the old line record/cancel an absence or downtime on a record that is no longer in its line. Repro: two transactions, T1 PM PATCH member.home_line_id -> foreign line, T2 LSUP POST absence interleaved between the read and `lock()`. Expected fix: re-check `authorize_line` against the locked row's line inside the unit of work. Regression test: a race test (pattern of test_phase05_engine_races.py) asserting 404 after the move.
- REV-0538 [P3] backend/platform_core/api/phase05/capacity_views.py:60-95 — `getAvailableCapacity` returns per-person daily minutes (net of planned absences) to holders of `planning.capacity.read` who hold neither `resource.absence.read` nor `resource.workforce.read` (management_viewer, maintenance_officer). Persons are only `member_id` (no label), so exposure is indirect (absence existence per pseudonymous id). Expected: either confirm in the matrix (DEC-084) that this is intended or omit `persons` unless the caller holds `resource.workforce.read`. Regression test: grid test on the `persons` section per role.
- REV-0539 [P3] backend/platform_core/planning/programs.py demand_buckets — `consumed` comes from the ledger while `firm` comes from the current firm order view; an order consumed in the ledger and later cancelled / re-dated out of the period still reduces remaining forecast without appearing in `firm` (total under-states demand, no warning). Expected: flag such ledger rows (e.g. `consumption_stale`) or document as a 05.6/consumption-reversal item. Regression test: ledger row whose order no longer matches -> warning.
- REV-0540 [P3] housekeeping — REPORT §7 notes a stray file `/pytest_phase05_engine.log` outside the repo; delete it manually (not a repo artifact).

## EMPLOYER ATTENTION (کارفرما)
- قاعده عدم هم‌پوشانی خطوط پیش‌بینی (REV-0535): «محصول X هر استایل، اسفند» و «محصول X استایل S، ۱۰ تا ۲۰ اسفند» نمی‌توانند هم‌زمان باشند. پیشنهاد: حفظ شود. (موقت، DEC-068)
- معنای «تقاضای قطعی» در تقاضای تجمیعی = همه سفارش‌های قطعی منطبق (REV-0536). پیشنهاد: حفظ شود.
- قواعد نفرات: غیبت‌های یک نفر هم‌پوشانی ندارند؛ هر نفر در هر زمان یک تخصیص شیفت فعال؛ مهارت‌های تأییدشده یک کلاس هم‌پوشانی ندارند. پیشنهاد: حفظ شود.
- آیا مدیریت/نگهداری مجازند ظرفیت روزانه هر نفر (بدون نام) را ببینند؟ (REV-0538) پیشنهاد: فقط دارندگان مجوز مشاهده نفرات.
- اجرای حل‌کننده ظرفیت (run_capacity_solves) هنوز زمان‌بندی خودکار ندارد؛ در گام ۰۵.۷ تنظیم می‌شود.
