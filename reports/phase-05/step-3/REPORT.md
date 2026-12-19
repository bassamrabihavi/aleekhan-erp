# PHASE_05 step 05.3 — Domain Engine

```
PROJECT: Aleekhan
PHASE: PHASE_05
STEP: 05.3
COMMIT SHA: 2bee979 (not committed by the implementer; added by the orchestrator)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (pending orchestrator verification and review)
TIME OF REPORT (UTC): 2026-12-19T16:45Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read; every test value SYNTHETIC)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Service layer (no HTTP / UI) of PHASE_05: programs, forecast lines and DEC-089 (a) forecast consumption, calendar
revisions, the capacity read model (APPROVED calendars only), scenarios / scope / repair / resource transfers /
planning estimates, solver runs through the `capacity_solve` job (OR-Tools CP-SAT, ADR-001), run approval, apply ->
COMMITTED schedule version + commitments, FastTrack. Gate (PHASE_05.md): (a) zero person / machine overlap, (d) WHAT_IF
separate from commit, (c) transfer effect on both lines, (b) timeout / cancel safe, (e) unapproved data never makes a
firm commitment. Acceptance cases: PLAN-01 (zero double demand count: QA 30), PLAN-02 (shared machine scheduled twice
is rejected: solver NoOverlap per machine slot + independent checker + DB guard), PLAN-03 (donor effect calculated and
approved), PLAN-04 (FastTrack: audit yes; "no starvation" not testable while approval is closed, see 7). 05.2 review
items closed here: REV-0524 (event catalogue), REV-0525 (short result transaction + lock-wait test).

## 2. Actual changes
- `backend/platform_core/planning/`
  - `refusals.py` — `R5` refusal reasons (38) -> stable top-level codes (`REASON_CODE`, `REASON_DECISION`), run
    diagnostics `Violation` (17) with owner module and Persian message.
  - `p5common.py` — authorize / text / quantity (text, int, Decimal only) / interval (aware, UTC) / maker != checker /
    `record5` (audit `<resource>.<verb>` + catalogued outbox `<resource>.<event>`).
  - `machines.py` — 10 state machines equal to the 0047 `LIFECYCLES` (asserted).
  - `calendar_windows.py` (pure) — Asia/Tehran wall time -> UTC windows: shifts (midnight crossing), breaks
    (`counts_as_work` NULL/False excluded), week pattern, crew rotation (cycle from `valid_from`), exceptions
    (HOLIDAY / CLOSURE / SHORT_DAY / EXTRA_DAY).
  - `capacity.py` — calendar loading, downtime / absence cuts, `available_minutes` (per line / person / machine and
    day; basis `APPROVED_CALENDARS_ONLY`; uncovered day = `None`, never a number).
  - `programs.py` — programs, versions (one open per program, copy lineage, approve supersedes), forecast lines (unit =
    product type unit, DEC-058), pure `match_consumption`, `preview_consumption` / `apply_consumption` (hash-checked,
    `RULE_VERSION` DEC-089-a-v1), `demand_buckets` (firm + remaining forecast).
  - `snapshot.py` — run input snapshot from the DB (demand ∩ scope, RELEASED package OPC pins, PUBLISHED standards
    only, estimates only in WHAT_IF_UNVERIFIED, eligible lines, persons / skills / machines / windows, frozen
    operations of the COMMITTED version, transfers with moved minutes), canonical hash; `TECHNICAL_DEFAULT_RULE_SET`.
  - `solver.py` (pure) — CP-SAT model (optional intervals per line / person / machine slot, NoOverlap per resource,
    frozen intervals fixed, lexicographic objective: unscheduled > FastTrack late > late > tardiness > moves > ends),
    solve in a helper thread with cancel polling, single worker, seed 5303; `check_plan` independent checker;
    `map_status` (TC14).
  - `runs.py` — `start_scenario_run` (idempotency key, one active run per scenario, job enqueue), `cancel_scenario_run`,
    `execute_run` (job start, RUNNING, search outside any transaction, checker, `_write_result` = one transaction with
    `SET LOCAL lock_timeout`), `run_queued` / `fail_stale_runs`, `decide_scenario_run`, `firm_blockers`, `run_summary`,
    transfer effects.
  - `apply.py` — `apply_scenario_run` (kind / state / plan / approval / calendars APPROVED / snapshot rebuilt with the
    stored `as_of` hashes equal / frozen operations unchanged; supersede version + commitments; TENTATIVE unless
    eligible), `run_commitment_impact`.
  - `scenarios.py` — create / scope / archive / repair, transfers (donor-line assignment and machine home checked),
    planning estimates.
  - `fasttrack.py` — request / impact / read impact / withdraw / decide (approve -> `RULE_NOT_APPROVED` DEC-014).
- `backend/platform_core/resources/calendars.py` — calendar, revision (copy from parent), shift / break / weekday /
  rotation / exception edits while DRAFT, submit, decide (approve supersedes overlapping APPROVED revisions).
- `backend/platform_core/jobs/service.py` — `cancel_for_owner` (same lifecycle as `request_cancel`, called by the owner
  module after its own permission check).
- `backend/platform_core/engine/events.py` — 42 PHASE_05 event types (producers `platform_core.planning` /
  `platform_core.resources`); golden `tests/golden/event_catalogue.golden.json` regenerated additively (241 -> 283);
  `docs/integration/EVENT_CATALOGUE.md` rows + count + schema head.
- Tests: `tests/test_phase05_engine_pure.py` (24), `tests/test_phase05_engine_services.py` (16),
  `tests/test_phase05_engine_races.py` (2, transactional), helper `tests/phase05_world.py`; goldens
  `phase05_refusals.golden.json`, `phase05_solver_syn.golden.json` (hand-computed SYN optimum).
- Dependency: `ortools==9.15.6755` in `backend/requirements.txt`; `requirements.lock` regenerated with
  `tools/lock_runtime.py` (+absl-py 2.5.1, immutabledict 4.3.1, ortools, pandas 3.1.2, protobuf 6.33.6,
  python-dateutil 4.0.0; `tzdata` unconditional). All released >= 14 days before 2026-12-19.
- Docs: `docs/engine/ERROR_CODES.md` PHASE_05 section, `docs/adr/ADR-001.md` 05.3 note under the deviation table
  (D4 / D6), `CHANGELOG.md` 05.3.
- No migration (schema head stays `platform_core.0049_dec084_matrix_v50`), no API view, no UI.

## 3. Data integrity
- Every write: one unit of work (chain lock first, then business row locks), audit + catalogued outbox event; no-op
  paths use `unit_of_work_or_nothing` (no empty audit). State changes need `expected_version` (412 on stale).
- Idempotency: run start by `idempotency_key` (replay = same run; other scenario = `IDEMPOTENCY_PAYLOAD_MISMATCH`;
  concurrent insert -> replay), apply replay returns the applied version without a second write, consumption apply
  only with the current preview hash (a replay with an old hash is refused `CONSUMPTION_PREVIEW_STALE`).
- REV-0525: the CP-SAT search runs with no open transaction and no row lock (proven from a second connection with
  `FOR UPDATE NOWAIT` during the search); the result (violations, allocations, run row, transfer effects) is one
  transaction with `lock_timeout` (TECHNICAL DEFAULT 5000 ms); a lock wait beyond it ends the run FAILED
  `RESOURCE_LOCK_TIMEOUT` with nothing kept (proven with a blocked second session, `pg_blocking_pids`).
- Gate (a): the plan is re-checked by `check_plan` before writing (defect -> FAILED `RESOURCE_DOUBLE_BOOKED`, nothing
  written); the services test additionally checks the written rows with SQL (no overlapping pair per resource / slot).
- 05.2 gaps closed: consumption period match (due date inside the forecast period; no due date -> no consumption),
  frozen carry-over (`FROZEN_OPERATION_MOVED` at apply), transfer members on the donor line for the whole period
  (`TRANSFER_MEMBER_NOT_ON_DONOR_LINE`) and machines homed on the donor line, TOOL / RACK requirements not modelled
  (`TOOL_CAPACITY_NOT_MODELLED` warning, `TOOL_PROMISE` label, no TOOL / RACK allocation written).

## 4. Verification (logs in `reports/phase-05/step-3/logs/`, PG local, DEC-083 related tests only)
Environment for every pytest / manage.py command below (REV-0534): run from `backend/` with
`ALEEKHAN_ENV=test` and `ALEEKHAN_TEST_DB_NAME=test_<unique>` (the name **must** start with `test_` - conftest
guard), PostgreSQL via `PGHOST` / `PGPORT` / `PGUSER`, and `--create-db`; without them every DB test errors.
| Command | Outcome | Log |
|---|---|---|
| pip install --dry-run --no-deps -r requirements.lock (PyPI), import `cp_model` | PASS | `00_dependency_ortools.log` |
| `ruff check .` + `ruff format --check .` (repo) | PASS (671 files) | `01_ruff.log` |
| `mypy platform_core conftest.py aleekhan` (strict) | PASS (421 files) | `02_mypy.log` |
| `manage.py makemigrations --check --dry-run` + `check` | PASS (no changes) | `03_makemigrations_check.log` |
| pytest engine pure (24) + services (16) + races (2) + `test_integration_events.py` (17), fresh test DB | 59 passed | `04_pytest_engine_events.log` |
| pytest `test_phase05_schema.py`, `test_phase05_db_races.py`, `test_phase01_params_jobs*.py` | 64 passed | `05_pytest_phase05_schema_races_jobs.log` |
| pytest `test_phase05_migrations.py` | 3 passed | `06_pytest_phase05_migrations.log` |
| `pip-audit -r backend/requirements.lock --no-deps --disable-pip --strict` | PASS (no known vulnerabilities) | `07_pip_audit_runtime.log` |

Not run (DEC-083 scope): full unit suite, API / E2E / perf, migration round-trip (no migration in this step), golden
tests from private sources (none exist for PHASE_05; no `ALEEKHAN_PRIVATE_DIR` on this machine).

Gate trace: (a) `test_property_every_plan_has_zero_person_and_machine_overlap`, `test_solver_golden_syn_instance_*`,
`test_checker_finds_double_booking_*`, `test_gate_a_run_through_the_job_*`; (b) `test_gate_b_cancel_*`,
`test_gate_b_time_limit_*`, `test_tc14_status_mapping_*`, `test_cancel_before_and_during_the_search_*`, races file;
(c) `test_gate_c_resource_transfer_effect_on_both_lines`; (d) `test_gate_d_what_if_is_never_approved_*`; (e)
`test_gate_e_unapproved_inputs_never_make_a_run_firm_eligible`, `test_gate_e_apply_commits_*_tentative_commitments_only`,
`test_unknown_time_standard_blocks_*`. QA 30: `test_qa30_*`, `test_program_versions_lifecycle_and_qa30_*`. Every PHASE_05
event asserted by name: `test_every_phase05_catalogued_event_has_a_service_test`.

## 5. Security evidence
- Permission checked first in every use case (matrix v5.0; 403 / 404 / 401 MFA as configured); tests: viewer refused
  on scenario create, engineering officer refused on capacity read, apply refused for the viewer.
- Maker != checker: program version, calendar revision, run (scenario creator never decides), transfer, estimate,
  FastTrack (DB CHECKs as second line).
- Event payloads S1 only (ids / codes / counts / hashes); no person label, quantity, time or free text in events.
- Runtime dependency scan clean (`07_pip_audit_runtime.log`); licence scan remains for 05.7.

## 6. Decisions & questions
Applied PROVISIONAL (DEC-068 default, as given): DEC-084 … DEC-093 (a), DEC-013 / DEC-014 / DEC-034 (a), DEC-012 (b).
Safe blocked behaviour where values are missing:
- DEC-088 (solver rule values: objective weights, time limit, freeze window, FastTrack cap): not approved -> every run
  uses the labelled TECHNICAL DEFAULT rule set -> `firm_commit_eligible` is always false -> **all commitments are
  TENTATIVE** (DEC-085 (a)); freeze window 0 (the frozen carry-over is proven with a test-only SYN freeze window).
- DEC-014: FastTrack approval refused `RULE_NOT_APPROVED`; FastTrack only simulated in WHAT_IF.
- DEC-013: SHORT_DAY reduced hours not modelled -> the day / shift is excluded with `CALENDAR_SHORT_DAY_UNSPECIFIED`.
Questions for the employer / Production (assumptions in the code, reversible):
1. Elapsed time of an operation: elapsed = machine minutes for machine operations, else person minutes
   (`setup + per-unit × quantity`; a NULL setup = no setup step); all assigned persons are held for the whole
   elapsed time (crew size does not shorten it). Confirm or give the crew rule.
2. Calendar approval supersedes every overlapping APPROVED revision; because the superseded revision's dates are
   frozen (05.2 guard), days it covered outside the new revision lose their approved calendar (reported uncovered,
   never invented). Should a new revision instead be allowed only from the old one's start, or should 05.2 allow
   closing `valid_to`?
3. Alternative operation groups: all members are scheduled (no choice rule); optional operations are skipped.
4. Apply supersedes all current commitments; a serial not in the applied plan keeps none (the schedule version is
   the whole schedule). Rework 1 (REV-0532): a scenario **with a demand scope** can no longer be applied while an
   order line outside its scope holds a current commitment (`APPLY_SCOPE_INCOMPLETE`) - recommended: keep this
   refusal; alternative (needs your confirmation): carry out-of-scope committed operations over unchanged.
5. (REV-0535, added in 05.4) Rework 1 (REV-0531): forecast lines of one program version must not overlap - same
   product and unit, overlapping periods (inclusive dates) and overlapping style / customer scopes (a line without
   style / customer overlaps every style / customer-specific line in the same period) -> `FORECAST_LINE_OVERLAP`.
   This changes how planners enter forecasts (e.g. "product X, any style, March" and "product X, style S, March 10-20"
   cannot coexist). Recommended: keep (an order line matches at most one forecast line, so nothing is counted twice).
   Alternative: allow nested lines with an explicit multi-line split of each order (needs a 05.2 schema change of
   the consumption ledger).

## 7. Risks / open
- Celery / Redis not wired (ADR-001 D4): the worker entry point is `planning.runs.run_queued()`; no scheduler or
  management command calls it yet (proposed for 05.4 / ops).
- No heuristic fallback solver; timeout returns the best feasible plan (`TIME_LIMIT`) or no plan.
- AT_RISK commitment status is not computed (only ON_TRACK / LATE).
- PLAN-04 "no starvation" cannot be tested while FastTrack approval is closed.
- HARD diagnostics (e.g. `NO_APPROVED_STANDARD`, `CAPACITY_INSUFFICIENT`) do not block run approval; the affected
  serials are simply not committed. Confirm this is acceptable.
- Skills must be valid for the whole run horizon (a skill expiring inside the horizon is not used at all).
- Transfer `late_serials` per line is approximate (serials with any operation on the line).

## 8. Rollback
Revert the step commit (no migration; schema head unchanged). Removing `ortools` from `requirements.txt` and
re-running `tools/lock_runtime.py` restores the previous lock.

## Out of scope / proposed
- 05.4: API views, `x-aleekhan-permission` wiring, a management command / job runner hook for `run_queued`.
- 05.7: licence scan of ortools / protobuf / pandas; perf smoke of the solver.

## Rework 1 (REV-0531 .. REV-0534)
Fixes (orchestrator-chosen, reversible, no employer rule invented; no migration):
- **REV-0531 (P1, PLAN-01 double count)** - chosen option (1) of the review: forecast lines of one program version
  must not overlap (same product and unit, overlapping inclusive periods, overlapping style and customer scopes;
  an empty style / customer overlaps every one). New refusal `FORECAST_LINE_OVERLAP` (VALIDATION_FAILED) on
  `add_forecast_line` / `update_forecast_line` (version row locked, so concurrent edits serialise), on
  `submit_program_version` and on `preview_consumption` / `apply_consumption` (lines copied from a version written
  before the check). The pure matcher `match_consumption` raises if given overlapping lines. With one line per
  scope an order line matches at most one line, consumes `min(order, remaining)`, and the excess is firm only;
  `demand_buckets` uses pure `bucket_total` = `firm + max(0, forecast - consumed)` = `max(firm, forecast)` per line.
  A multi-line split (option 2) would need a 05.2 schema change and was not done.
- **REV-0532 (P2)** - `apply_scenario_run` refuses `APPLY_SCOPE_INCOMPLETE` (STATE_TRANSITION_NOT_ALLOWED) when the
  scenario has a demand scope and an order line that holds a current (non-superseded) commitment, is still released
  demand, is outside the scope and not carried by the snapshot as frozen. Unscoped scenarios are unchanged. Pure
  helper `apply.uncovered_commitments`. (`snapshot._demand_rows` renamed `demand_rows`, reused by apply.)
- **REV-0533 (P3)** - `execute_run`: when `_to_running` finds the run no longer QUEUED after `jobs.start`, the job is
  closed at once (`_close_job_cancelled`: CANCEL_REQUESTED -> CANCELLED, or RUNNING -> FAILED `CANCELLED_BY_OWNER`);
  a job cancelled between the worker's read and `jobs.start` is handled as a queued cancel. Test seam
  `RunHooks.after_job_start`.
- **REV-0534 (P3)** - section 4 now states the required environment.

Files: `backend/platform_core/planning/{programs,apply,runs,refusals,snapshot}.py`,
`backend/platform_core/tests/{test_phase05_engine_pure,test_phase05_engine_services}.py`,
`backend/platform_core/tests/golden/phase05_refusals.golden.json` (+2 reasons, additive),
`docs/engine/ERROR_CODES.md`, `CHANGELOG.md`.

Regression tests: `test_rev0531_overlapping_forecast_lines_are_detected_and_never_matched` (reviewer repro, pure),
`test_rev0531_non_overlapping_lines_count_the_excess_once_as_firm` (1100, order above line, QA 30 10000),
`test_property_consumption_never_exceeds_forecast_or_order` (rewritten on non-overlapping lines: per line consumed =
min(forecast, firm), firm + remaining = max(firm, forecast)), `test_consumption_matches_*` (customer line moved to
May so it does not overlap), service `test_rev0531_overlapping_forecast_lines_are_refused_and_the_excess_counts_once`
(add / update / submit refused; forecast 15 + orders 10 + 10 -> consumed 15, total 20), service
`test_rev0532_scoped_apply_never_drops_commitments_outside_its_scope` (reviewer repro: refused, both commitments and
Y's operations untouched), `test_gate_b_cancel_*` extended with a cancel injected between job start and RUNNING
(run CANCELLED, never started; job CANCELLED).

Verification (implementer, `cloud-vm`; env `ALEEKHAN_ENV=test`, `ALEEKHAN_TEST_DB_NAME=test_rw0531*_<pid>`,
`--create-db`, PG 127.0.0.1:5432; logs in `logs/rework1/`):
| Command | Outcome | Log |
|---|---|---|
| `ruff check .` + `ruff format --check .` + `mypy platform_core conftest.py aleekhan` (backend) | PASS (422 formatted, 421 files) | `01_ruff_mypy.log` |
| `manage.py makemigrations --check --dry-run` | No changes detected | `02_makemigrations_check.log` |
| pytest engine pure + services + races + `test_integration_events.py` + `test_phase05_schema.py` + `test_phase05_db_races.py` | 100 passed | `03_pytest_engine.log` |
| pytest `test_phase05_migrations.py` + `test_phase01_params_jobs*.py` | 30 passed | `04_pytest_migrations_jobs.log` |
