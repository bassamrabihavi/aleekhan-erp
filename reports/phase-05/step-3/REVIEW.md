VERDICT: REWORK
PHASE/STEP: PHASE_05 / 05.3 — Domain Engine   COMMIT: 2bee979 (later e960977 / 36b249f only add orchestrator logs, report sha, status)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-19, machine without ALEEKHAN_PRIVATE_DIR (no private source used or needed)

## Reproduced verification (reviewer's own runs)
- `ruff check . && ruff format --check .` (backend) -> "All checks passed!", "422 files already formatted".
- `mypy platform_core conftest.py aleekhan` -> "Success: no issues found in 421 source files".
- `ALEEKHAN_ENV=test manage.py makemigrations --check --dry-run` -> "No changes detected" (no migration in this step; schema head unchanged).
- `ALEEKHAN_ENV=test ALEEKHAN_TEST_DB_NAME=test_rev053_audit_<pid> pytest test_phase05_engine_pure.py test_phase05_engine_services.py test_phase05_engine_races.py test_integration_events.py test_phase05_schema.py test_phase05_db_races.py test_phase05_migrations.py test_phase01_params_jobs*.py --create-db` -> **126 passed in 163.78s** (= 59 + 64 + 3 claimed in logs 04/05/06). Note: the run needs `ALEEKHAN_ENV=test` and a `test_` DB-name prefix (conftest guard); without them every DB test errors - the report's commands should state this.
- `07_pip_audit_runtime.log` -> "No known vulnerabilities found", rc=0 (not re-run: network; log accepted as evidence for SCA only).

## CHECKS
- R01 ✔ Scope = 05.3 service layer only: no views/URLs/UI/migration (`git show --stat 2bee979`: planning/*.py, resources/calendars.py, jobs/service.py `cancel_for_owner`, events, tests, docs). API deferred to 05.4 as per PHASE_05.md.
- R02 ✘ Rules follow DATA_TABLE / STATE_TRANSITIONS and PROVISIONAL DEC-084..093 (DECISION_LOG.csv:122 for DEC-089); unknown values (DEC-088/013/014) are blocked or labelled TECHNICAL DEFAULT (`snapshot.py:112`, `fasttrack.py` decide refuses). But DEC-089 (a) "oldest first ... beyond the forecast it counts once as firm" is implemented as "first matching line only" -> PLAN-01 double count (REV-0531); and apply of a scoped scenario silently drops out-of-scope commitments (REV-0532, undisclosed consequence of report Q4).
- R03 ✔ No schema change; DB guards of 05.2 exercised (126 passed incl. `test_phase05_db_races.py`, migrations 3 passed). Result write is one transaction with `SET LOCAL lock_timeout` (`runs.py:482-484`); search outside any transaction proven by `test_no_lock_is_held_during_the_search` (passed).
- R04 ✘ Audit + catalogued outbox on every write (`p5common.record5`, `test_every_phase05_catalogued_event_has_a_service_test` passed); idempotent run start / apply replay (`runs.py:178-221`, `apply.py:141-144`). Gap: forecast demand double count (REV-0531, PLAN-01 P0 acceptance).
- R05 ✔ CP-SAT model with NoOverlap per resource across lines (`solver.py:214-215`, keyed `("PERSON",pid)` / `("MACHINE",mid,slot)`), independent `check_plan` (`solver.py:449-531`) run before write (`runs.py:415-420`), TIME_LIMIT never OPTIMAL (`map_status`), fixed seed / 1 worker, SYN golden `phase05_solver_syn.golden.json`, property test; unresolved DEC-088 keeps every run non-firm (`firm_blockers`).
- R06 ✔ (service level) every public use case with a caller calls `authorize` first (AST scan of planning/*.py and resources/calendars.py: all True); maker≠checker (`runs.py:686-691` creator never decides); expected_version on state changes. OpenAPI / HTTP n/a until 05.4.
- R07 n/a — no UI in 05.3.
- R08 ✔ Event payloads ids/codes/counts only (`apply.py:319-327`, `_commitment_event`); no secret/password/PII in diff (`git show 2bee979 | grep -iE "password|secret|ALEEKHAN_SRC"` -> only `import secrets` for a synthetic code); test data labelled SYNTHETIC (`phase05_world.py:1`); pip-audit clean (log 07). Licence scan deferred to 05.7 (stated).
- R09 ✔ planning only reads other modules' tables (grep of `.objects.create/update/bulk_create` on non-planning models in planning/: none); job cancel through `jobs.service.cancel_for_owner`; calendars written by `resources/calendars.py` (owner module).
- R10 n/a — no integration/import in this step.
- R11 ✔ (step level) bounded lock wait -> FAILED `RESOURCE_LOCK_TIMEOUT` with nothing kept (`test_result_write_waits_bounded_for_a_machine_lock_and_keeps_nothing` passed); cancel/timeout safe (Gate b tests passed); stale lease -> FAILED. No scheduler wired (D4 open, disclosed).
- R12 ✔ Reproduced 126 passed on a fresh DB with real PostgreSQL; logs in `reports/phase-05/step-3/logs/` match.
- R13 ✔ CHANGELOG, `docs/engine/ERROR_CODES.md`, `docs/integration/EVENT_CATALOGUE.md` (283 types, additive diff - no removed entries), ADR-001 05.3 note, requirements.txt/lock pinned with rationale.
- R14 n/a — owner acceptance is the employer's at Gate time.

Gate trace (PHASE_05.md): (a) zero overlap - evidenced; (b) timeout/cancel - evidenced; (c) transfer effect both lines - `test_gate_c_resource_transfer_effect_on_both_lines` passed; (d) WHAT_IF separate - `apply.py:146-149`, `runs.py:697-702` + test; (e) unapproved data never firm - TECHNICAL DEFAULT rule set forces TENTATIVE + test. PLAN-02/03 evidenced; PLAN-04 "no starvation" untestable while DEC-014 closed (disclosed, acceptable); PLAN-01 NOT fully met (REV-0531).

## ISSUES
- REV-0531 [P1] backend/platform_core/planning/programs.py:471-493 (and `demand_buckets` :585-617) — PLAN-01 double demand count. `match_consumption` lets an order consume from only the first matching forecast line (`break` at :493) even when its quantity exceeds that line's remaining and another matching line of the same version/period/product still has forecast. The excess is then counted as firm AND left in the other line's remaining forecast. — repro (pure, no DB): forecast A (product P, style NULL, Mar 2030, qty 100, older) + forecast B (product P, style S, same period, qty 1000); order line style S, due 2030-03-10, qty 500 -> `match_consumption` returns one row `A 100`; B stays 1000; `demand_buckets` total = 500 + 0 + 1000 = 1500 instead of 1100 (400 counted twice). Same with two same-scope lines when a first order partly drains line A. — expected fix (choose one, keep reversible, record in REPORT §6): (1) refuse a forecast line whose scope (product, overlapping period, style/customer incl. NULL wildcard) overlaps another line of the same version (`FORECAST_LINE_OVERLAP`) so at most one line can ever match; or (2) if the order exceeds the matched line's remaining and another candidate exists, refuse/flag the preview row (`CONSUMPTION_SPLIT_NOT_SUPPORTED`) instead of silently under-consuming; a multi-line split would need a 05.2 schema change (`uq_planning_forecast_consumption_once`) and an employer confirmation. — regression test required: pure test with the repro above (no double count, i.e. Σ demand = 1100 or the case refused) + service test through `preview_consumption`/`apply_consumption`/`demand_buckets`.
- REV-0532 [P2] backend/platform_core/planning/apply.py:250-259 with snapshot.py:231-235 — applying a COMMIT_CANDIDATE scenario that has a scope (`ScenarioOrderLine` rows) supersedes the commitments of every serial outside the scope and writes a ScheduleVersion without their operations (only frozen ones are carried; freeze window is 0 by default), so a partial-scope apply silently drops other customers' schedule and commitments. Report §6 Q4 asks the general question but does not disclose the scope interaction. — repro: two released order lines X, Y; apply a run of an unscoped scenario (both committed); create a COMMIT_CANDIDATE scenario scoped to X, run, approve, apply -> Y has no current commitment and no operation in the COMMITTED version. — expected fix: refuse apply (or run start) of a scoped committable scenario while current commitments exist outside the scope (`SCOPE_DROPS_COMMITMENTS`), or carry out-of-scope committed operations as fixed intervals; list it in REPORT §6 for the employer. — regression test required: the repro above asserting refusal (or carry-over) and that Y's commitment is untouched.
- REV-0533 [P3] backend/platform_core/planning/runs.py:393-397 — `jobs.start` is called before `_to_running`; if the run left QUEUED meanwhile (cancel committed between the read at :386 and :397) the job can stay RUNNING until the lease expires. — repro: hook between job start and `_to_running` cancelling the run. — expected fix: on `_to_running` returning False call `jobs.finish_if_open(job_id, ok=False, error_code="CANCELLED_BY_OWNER")` (or move the run transition first). — regression test: small test with a cancel injected before `_to_running`.
- REV-0534 [P3] reports/phase-05/step-3/REPORT.md §4 — the commands omit the required environment (`ALEEKHAN_ENV=test`, `ALEEKHAN_TEST_DB_NAME` must start with `test_`); a reviewer following the table literally gets 70 errors. — expected fix: state the env in §4. — regression test: none.

## EMPLOYER ATTENTION
- یک ایراد مهم در شمارش تقاضا پیدا شد (REV-0531): اگر برای یک محصول و یک دوره دو ردیف پیش‌بینی باشد، بخشی از سفارش ممکن است دوبار شمرده شود. برنامه‌نویس باید اصلاح کند؛ فعلاً تصمیمی از شما لازم نیست.
- پرسش برای بعد (همراه گزارش اصلاح): اگر برنامه فقط برای بخشی از سفارش‌ها اجرا و ثبت شود، تعهد بقیه سفارش‌ها نباید بی‌صدا حذف شود (REV-0532). پیشنهاد: سیستم اجازه ثبت چنین برنامه‌ای را ندهد.
- چهار پرسش بخش ۶ گزارش (زمان عملیات با چند نفر، جایگزینی تقویم، گروه‌های جایگزین، تعهدِ سفارش‌های خارج از برنامه) هنوز پاسخ شما را لازم دارند.

---

# Re-review R2 (after Rework 1)
VERDICT: PASS
PHASE/STEP: PHASE_05 / 05.3 — Domain Engine   COMMIT: 64c71cc (4abba94 = status only)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-19, no ALEEKHAN_PRIVATE_DIR (not needed)

## Reproduced verification (reviewer's own runs)
- backend: `ruff check . && ruff format --check . && mypy platform_core conftest.py aleekhan` -> "All checks passed!", "422 files already formatted", "Success: no issues found in 421 source files".
- `ALEEKHAN_ENV=test manage.py makemigrations --check --dry-run` -> "No changes detected" (no migration in the rework).
- `ALEEKHAN_ENV=test ALEEKHAN_TEST_DB_NAME=test_rev053r2_<pid> PGHOST=127.0.0.1 PGUSER=postgres pytest test_phase05_engine_pure.py test_phase05_engine_services.py test_phase05_engine_races.py test_integration_events.py test_phase05_schema.py test_phase05_db_races.py test_phase05_migrations.py test_phase01_params_jobs*.py --create-db` -> **130 passed in 151.58s** (= 100 + 30 in `logs/rework1/03`, `04`).
- `git show 64c71cc | grep -iE "password|secret|ALEEKHAN_SRC"` -> no match.

## Previous issues
- REV-0531 [P1] CLOSED — option (1): `programs.py` `lines_overlap` / `first_overlap` (+ `_refuse_overlap`, `_refuse_overlapping_version`); refused `FORECAST_LINE_OVERLAP` on add (`programs.py:350`), update (`:397`, version row locked by `_draft_version` -> `lock()` `:213`, so concurrent edits serialise), submit (`:446`) and preview/apply (`_preview` `:579-585`, used by both `:613` and `:628`); pure matcher raises on overlapping input (`:543`). NULL style/customer treated as wildcard overlap; inclusive dates; same product+unit. Reviewer repro is now refused (pure `test_rev0531_overlapping_forecast_lines_are_detected_and_never_matched`, service `test_rev0531_overlapping_forecast_lines_are_refused_and_the_excess_counts_once`: total 25 not 40); non-overlap case totals 1100 (`test_rev0531_non_overlapping_lines_count_the_excess_once_as_firm`); property test rewritten (consumed = min(forecast, firm), bucket = max(firm, forecast)). All passed.
- REV-0532 [P2] CLOSED — `apply.py` `_refuse_incomplete_scope` called after the stale-hash check inside the apply transaction; refuses `APPLY_SCOPE_INCOMPLETE` when (held ∩ released demand) − scope − snapshot-covered ≠ ∅; unscoped scenarios unaffected; frozen carried lines count as covered. `CommitmentStatus` has only ON_TRACK/AT_RISK/LATE/SUPERSEDED (`models.py:1066-1070`), so `exclude(SUPERSEDED)` = current. Reviewer repro test asserts refusal, no new version, v1 still COMMITTED, both commitments and Y's operations untouched (passed). Disclosed in REPORT §6 with recommendation.
- REV-0533 [P3] CLOSED — `runs.py` `execute_run`: `jobs.start` failure on a just-cancelled job handled as queued cancel; `_to_running` False -> `_close_job_cancelled(job)`; seam `RunHooks.after_job_start`; `test_gate_b_cancel_*` extended (run CANCELLED with `started_at` None, job CANCELLED with `finished_at`) passed.
- REV-0534 [P3] CLOSED — REPORT §4 now states `ALEEKHAN_ENV=test`, `test_` DB prefix, PG env, `--create-db`; following it I reproduced 130 passed.

## CHECKS
- R01 ✔ Rework touches only planning/*.py, tests, golden, ERROR_CODES.md, CHANGELOG, report (`git show --stat 64c71cc`); no views/UI/migration.
- R02 ✔ No new business value invented: overlap refusal is a technical integrity guard chosen among the review's options and disclosed (REPORT "Rework 1"); scope-apply refusal disclosed in §6 with a reversible alternative. (See REV-0535 for a disclosure nit.)
- R03 ✔ No schema change (makemigrations "No changes detected"); 05.2 DB guards/migrations tests pass (130 passed).
- R04 ✔ PLAN-01 double count removed (tests above); apply stays one transaction, refusal before any write (`apply.py` `_refuse_incomplete_scope` before `_plan_from_run`); audit/outbox unchanged (`test_every_phase05_catalogued_event_has_a_service_test` passed).
- R05 ✔ Solver/checker untouched by rework; Gate a–e tests still pass.
- R06 ✔ New code paths sit inside already-authorized use cases (`authorize(caller, MANAGE)` before `_refuse_overlap`; apply path authorized earlier); no new public entry points.
- R07 n/a — no UI.
- R08 ✔ No secrets/PII in diff; refusal details are generic text; test data SYNTHETIC.
- R09 ✔ apply reads `planning_demand_v` via `snapshot.demand_rows` (planning-owned view); job closing via `jobs.service` (`checkpoint`, `finish_if_open`).
- R10 n/a — no integration.
- R11 ✔ Cancel race now closes the job immediately (REV-0533 test).
- R12 ✔ Reproduced 130 passed on a fresh PostgreSQL test DB; matches logs/rework1.
- R13 ✔ ERROR_CODES.md (40 reasons, 2 additive), golden additive, CHANGELOG entry.
- R14 n/a — owner acceptance at Gate time (employer).

## ISSUES (non-blocking)
- REV-0535 [P3] reports/phase-05/step-3/REPORT.md §6 — the new restriction "forecast lines of one version must not overlap (a line without style/customer blocks any style/customer-specific line in the same period)" changes how planners enter forecasts but is only described in the "Rework 1" section, not listed in §6 as an item for the employer. — expected fix: add it to §6 / Gate packet with recommendation (keep) and the alternative (multi-line split, needs 05.2 schema change). — regression test: none.
- REV-0536 [P3] backend/platform_core/planning/programs.py:553-555 and `demand_buckets` :670-680 — an order that matches a forecast line already fully consumed gets no ledger row, so it is absent from that line's `firm` in `demand_buckets` (bucket shows max(forecast, ledger firm), not max(forecast, all matching firm)). Not a double count (firm demand still comes from `planning_demand_v` for the solver) and pre-existing, but the bucket view under-states firm for that scope. — expected fix (05.4 when the read model is exposed): either compute bucket `firm` from all orders matching the line's scope, or label the column "firm consumed against forecast". — regression test: service test with three orders on one exhausted line asserting the chosen semantics.

## EMPLOYER ATTENTION
- اصلاحات هر چهار ایراد قبلی انجام و توسط من بازآزمایی شد (۱۳۰ تست موفق). نیاز به اقدام فوری شما نیست.
- قاعده جدید برای تأیید شما (در بسته Gate): در یک نسخه برنامه، دو ردیف پیش‌بینی برای یک محصول، دوره هم‌پوشان و مدل/مشتری هم‌پوشان مجاز نیست (ردیف بدون مدل با هر مدلی هم‌پوشان است). پیشنهاد: همین بماند.
- اجرای برنامه برای بخشی از سفارش‌ها، وقتی سفارش‌های دیگر تعهد دارند، رد می‌شود. پیشنهاد: همین بماند.
