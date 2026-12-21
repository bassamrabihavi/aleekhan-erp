VERDICT: PASS
PHASE/STEP: PHASE_05 / 05.6 (Integration)  COMMIT: 43a6b4f (branch claude/project-thread-gezt1z; later commits 39cd578/077b13c only touch status files, REPORT sha and orchestrator logs, verified with `git diff 43a6b4f HEAD --stat`)
REVIEWER: aleekhan-reviewer (fresh context, read-only), 2026-12-21, cloud-vm (ALEEKHAN_PRIVATE_DIR not set; no golden test of this step needs it)

## Reproduced by reviewer
- `ruff check . && ruff format --check .`: All checks passed, 702 files already formatted
- `cd backend && mypy .`: Success, no issues in 444 source files
- `manage.py makemigrations --check --dry-run`: No changes detected
- `python -m openapi_spec_validator docs/api/openapi-draft.yaml`: OK
- `pytest --create-db` (DB test_rev56a): test_phase05_integration, test_phase05_line_scope_races, test_phase05_migrations, test_phase05_schema: **57 passed** (169.98 s)
- `pytest --create-db` (DB test_rev56b): phase05 engine services/pure, api phase05 flows+contract, api phase03/04 contract, api contract (+planned), integration_consumers/events/freshness_conflicts, phase03 integration jobs, phase04 integration, phase03/04 migrations: **908 passed** (1399 s)
- frontend `npm run lint` pass; `npm run typecheck` pass; `npm test`: 14 files, **175 passed**
- E2E/fidelity not re-run (time); evidence checked instead: `logs/e2e.log`, `logs/fidelity.log`, 243 screenshots in `screenshots/`, phase05-schedule-1440 reviewed visually (compact Gantt bars, no truncated "0" label: REV-0552 fixed)

## CHECKS
- R01 ✔ Scope matches PHASE_05.md:23 (only relevant sources/events; staging, retry/backoff, compensation, freshness, conflict queue). Extras are listed carry-over review items (REV-0537/0539/0551/0552/0554) and solver scheduling from the 05.4 review. No UI added for the new API (declared gap, REPORT §4).
- R02 ✔ No invented business rule. Tool availability is freshness-only (C-167). Stale consumption is flagged, not reversed (DEC-089 open, programs.py demand_buckets docstring). Timers/backlog 15 min are marked TECHNICAL DEFAULT (ops/monitoring.py CAPACITY_QUEUE_BACKLOG_WARN).
- R03 ✔ 0050: PK/FK PROTECT, UNIQUE (source_event_id, delivery), partial UNIQUE OPEN need NULLS NOT DISTINCT, CHECKs for closed/decided/dismissed/superseded, indexes. Triggers: append-only, no-delete, terminal, immutable, lifecycle. Reverse refused with rows. Round trip + refusal tested (test_phase05_migrations, passed).
- R04 ✔ Need raise in savepoint + UNIQUE (planning/integration.py `_raise_need`); 4-thread race gives one need (test_concurrent_consumers_raise_one_open_need_per_version_reason_and_serial, passed). Audit + outbox events via record5/unit_of_work. Inbox dedupe + signal UNIQUE make redelivery a no-op. Committed schedule is never edited.
- R05 ✔ No solver change. Carry-over in apply.apply_scenario_run is deterministic (ordered by created_at, id) and tested (test_a_new_committed_version_closes_the_old_needs..., passed). Event catalogue golden regenerated and passing.
- R06 ✔ 4 operations in openapi-draft 0.15.0 (validator OK, contract tests passed). Resolve: planning.scenario.manage + If-Match + Idempotency-Key (integration_views.py ResolveRepairNeedView). Reads: planning.schedule.read; run freshness requires planning.scenario.read (403/404 asserted in test_phase05_integration.py:554-557). Replay returns same body; stale version 409; no permission 403 (lines 568-578).
- R07 ✔ (limited) No new page. Gantt label fix (frontend/src/pages/phase05Gantt.ts barLabelFits + vitest), screenshots at 4 widths exist for every phase05 page; fidelity log reports all pages >= 95%.
- R08 ✔ No secrets or private data in the diff or reports (grep for password/secret in reports/phase-05/step-6 only finds "PGPASSWORD set: no" and auth endpoint paths). Monitoring outputs counts and codes only. REV-0537: line scope checked again on the locked row (workforce/roster.py, maintenance/register.py); 4 race tests passed. systemd units use EnvironmentFile outside the repo, NoNewPrivileges.
- R09 ✔ Consumer writes only planning_input_signal / planning_repair_need; reads commercial/engineering tables read-only (integration.py `_order_serials`, `_package`, `current_route`). roster/register/programs are PHASE_05 modules.
- R10 ✔ Staging (append-only signals), retry with exponential backoff, then dead letter, then compensation (DEAD_LETTERED signal + INPUT_DELIVERY_FAILED need), replay restores freshness (test_dead_letter_records_the_lost_input..., passed). Stale flag: freshness states + CONSUMPTION_STALE warning. See REV-0560 for the discard path.
- R11 ✔ ops/jobs/run_capacity_solves.sh (flock single pass, exit 2 on bad arg; test_ops_script_runs_one_worker_pass_at_a_time passed). job_status block capacity_solve with STALE/BACKLOG/INPUT_LOST (test_job_status_reports..., passed). Units are templates; IT must confirm on staging.
- R12 ✔ Reviewer re-ran 57 + 908 backend tests and 175 vitest tests, all green. E2E against a real backend per e2e.log (56 passed). Not mocked.
- R13 ✔ docs/integration/README.md §13, EVENT_CATALOGUE.md, docs/ops/JOB_MONITORING.md "05.6 additions", docs/api/API_RUNTIME.md §22, OpenAPI updated.
- R14 n/a Employer acceptance happens at Gate time.

## ISSUES
- REV-0560 [P2] backend/platform_core/planning/integration.py `_lost_inputs` (used by `input_freshness` and ops/monitoring.py `capacity_solve_health`). Problem: a lost input only clears when a PROCESSED signal of the same event exists. If the owner discards the dead letter (`manage.py outbox_dead_letter discard`, a supported 01.7 action), the event is never processed. Freshness then stays `INPUT_UNKNOWN` forever and `job_status --fail-on warn` raises `PLANNING_INPUT_LOST` forever, with no way to clear it. docs/integration/README.md §13 and JOB_MONITORING.md only mention replay. Repro: dead-letter a subscribed event (as in test_dead_letter_records_the_lost_input...), then `outbox.discard_dead_letter` instead of replay, then call `input_freshness()`: state is still INPUT_UNKNOWN. Expected fix: exclude events whose outbox row is DISCARDED, or add an explicit audited acknowledge with a reason. Document the discard path. Regression test required: discard leads to freshness leaving INPUT_UNKNOWN (or acknowledged), and PLANNING_INPUT_LOST clears.
- REV-0561 [P3] backend/platform_core/ops/monitoring.py `capacity_solve_health(using=...)`: `planning_inputs_lost=_lost_inputs()` ignores `using` and queries the default DB, unlike the other counts. Expected fix: pass `using` through. Regression test optional.
- REV-0562 [P3] reports/phase-05/step-6/screenshots: the footer build stamp reads bd319e9 (the parent commit), because the screenshots were taken before the commit. Note it in the report, or stamp with the working-tree state, so evidence is traceable.
- REV-0563 [P3] The "different route" branch of package supersede is covered only through a monkeypatch of `current_route` (declared in REPORT §4). Add a builder-level test when the package re-release flow is available.

## EMPLOYER ATTENTION
- گام ۰۵.۶ صف «نیاز به ترمیم برنامه» و وضعیت تازگی ورودی‌ها را فقط در API ساخته است و هنوز صفحه‌ای برای آن نیست. باید تصمیم بگیرید که نمایش آن در صفحه ۳۱ در کدام گام انجام شود.
- اگر رویدادی را که از دست رفته (dead letter) دور بیندازید، وضعیت تازگی برای همیشه «نامعلوم» می‌ماند (REV-0560). باید تصمیم بگیرید که دور انداختن رویداد، هشدار را پاک کند یا نیاز به تأیید جداگانه با ذکر دلیل داشته باشد.
- برگشت مصرف پیش‌بینی (DEC-089) هنوز باز است. فعلاً مصرف‌های نامعتبر فقط علامت می‌خورند و برگشت داده نمی‌شوند.
- زمان‌بندی systemd (هر یک دقیقه) پیش‌فرض فنی است و IT باید آن را روی محیط staging تأیید کند.
