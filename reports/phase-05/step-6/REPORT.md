# PHASE_05 step 05.6 — Integration

```
PROJECT: Aleekhan
PHASE: PHASE_05
STEP: 05.6
COMMIT SHA: 43a6b4f
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-21
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification per DEC-083 (related tests)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no golden test of this step needs it)
```

## 1. Purpose
PHASE_05.md 05.6: only the planning-relevant sources and events, with staging, retries, backoff, compensation,
freshness and a conflict queue. No direct change to another module. Also in scope: scheduling the capacity solver
worker (05.4 review) and the open review items REV-0537, REV-0539, REV-0551, REV-0552 and REV-0554.

## 2. Actual changes
- **Consumer `planning.input_freshness`** (`planning/integration.py`, registered in `integration/dispatcher.py`).
  - Subscribes to these upstream events:
    - PHASE_02: order released / changed / cancelled, serial cancelled / snapshot added.
    - PHASE_03: tool receipt / move, die / jig / cliche revision approved / superseded, supplier promise.
    - PHASE_04: package released / superseded, time standard published / superseded / revalidation flagged.
  - Writes only Planning tables:
    - one `planning_input_signal` row per event (staging, append-only, UNIQUE (event, delivery));
    - when the COMMITTED schedule version is hit, one `planning_repair_need` per (version, reason, serial) (the
      conflict queue; partial UNIQUE while OPEN).
  - Never edits a committed schedule, commitment or operation instance.
  - Reads other modules read-only.
- **Idempotency and delivery.** The inbox (`process_once`) and the signal UNIQUE make redelivery a no-op. A
  concurrent raise of the same need is absorbed by a savepoint and the UNIQUE constraint (race test with 4 threads
  gives 1 need). Retries use exponential backoff from `INTEGRATION_POLICY`, then dead letter.
- **Compensation.** A dead-lettered event becomes a `DEAD_LETTERED` GLOBAL signal, and freshness reads
  `INPUT_UNKNOWN` until a replay. For events that can invalidate the committed schedule, the need
  `INPUT_DELIVERY_FAILED` is raised. Nothing is ever auto-repaired: the planner starts a REPAIR scenario, or resolves
  or dismisses the need with a reason.
- **Carry-over.** `apply.apply_scenario_run` closes the OPEN needs of the superseded version (`VERSION_SUPERSEDED`)
  and re-raises those that still apply (`carried_from`).
- **Freshness read model.** Covers the committed version and any scenario run: signals since commit or snapshot,
  open needs, undelivered and dead-lettered upstream events.
- **API: contract 0.15.0-draft, 4 new operations.**
  - `GET /planning/input-freshness`: no-store, optional `scenario_run_id`.
  - `GET /planning/repair-needs` and `GET /planning/repair-needs/{id}`: ETag.
  - `POST /planning/repair-needs/{id}/resolve`: `planning.scenario.manage`, If-Match and Idempotency-Key.
  - No new permission.
  - The OpenAPI file validates.
- **Events.** Added `planning.repair_need.{raised,resolved,dismissed}`. The catalogue now has 306 types and its
  golden file was regenerated. Schema head is 0050.
- **Migration `0050_phase05_integration`.**
  - Constraints and indexes are inside the CreateModel options; FK names follow the G40 renaming.
  - Triggers: append-only on signals; touch, no-delete, terminal, immutable and lifecycle on needs.
  - Reverse is refused while rows exist (`PHASE05_INTEGRATION_ROLLBACK_REFUSED`).
- **Solver worker scheduling.**
  - `ops/jobs/run_capacity_solves.sh`: flock single pass, `--status` / `--stale-only`, exit 2 on a bad argument.
  - systemd templates (TECHNICAL DEFAULT, every minute): `ops/systemd/aleekhan-{capacity-solves,outbox-dispatcher}.{service,timer}`.
  - New `job_status` block `capacity_solve` with reasons `CAPACITY_SOLVE_STALE`, `CAPACITY_SOLVE_BACKLOG` (15 min)
    and `PLANNING_INPUT_LOST`.
- **Review items.**
  - REV-0537: `workforce/roster.py` (record / cancel absence) and `maintenance/register.py` (record / update /
    release / cancel downtime) check the line scope again on the locked row. New race tests
    (`test_phase05_line_scope_races.py`) cover this.
  - REV-0539: `demand_buckets` treats a ledger row whose order no longer matches as stale. It is not subtracted:
    remaining and total are recomputed. New fields `consumed_stale` / `consumption_stale`; in the API,
    `forecast_consumed_stale_qty`, `consumption_stale` and the WARNING `CONSUMPTION_STALE`.
  - REV-0551: `phase05-helpers.ts` scrolls to the top before each screenshot.
  - REV-0552: a Gantt bar paints its label only when it fits (`phase05Gantt.ts` `barLabelFits`), using the class
    `gbar--compact`. The accessible name and tooltip keep the full text, so the truncated "0" is gone at 1440.
  - REV-0554: `phase05_world.approved_policy()` reuses or creates the next APPROVED TimePolicy revision, and the
    `phase05-seed.ts` monkeypatch is removed.
- **Docs.** `docs/integration/README.md` §13, `docs/integration/EVENT_CATALOGUE.md`, `docs/ops/JOB_MONITORING.md`
  "05.6 additions", `docs/api/API_RUNTIME.md` §22.

## 3. Verification (logs in `logs/`, redacted)
Environment for all commands: PG 127.0.0.1:5432 (`PGHOST/PGPORT/PGUSER=postgres`), `ALEEKHAN_ENV=test`, venv
`.venv`, node `/opt/node24/bin`, `PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb`.

| Command | Result | Log |
|---|---|---|
| `ruff check . && ruff format --check .` | pass (701 files formatted) | `ruff.log` |
| `cd backend && mypy .` | pass (444 files) | `mypy.log` |
| `manage.py makemigrations --check --dry-run` | No changes detected | `makemigrations_check.log` |
| `python -m openapi_spec_validator docs/api/openapi-draft.yaml` | OK | `openapi_validate.log` |
| `ALEEKHAN_TEST_DB_NAME=test_s56_full pytest --create-db` with phase05 (all) + api phase05 + api phase03/04 contract + api contract (+planned) + integration_* + phase03 integration jobs + phase04 integration + phase03/04 migrations + phase03/04 schema + ops monitoring + phase01-04 step7 ops | **1137 passed, 2 failed** (stale HEAD constant in `test_phase03_migrations.py`; REV-0524 event count 62 → 65). Both fixed. | `pytest_backend_related.log` |
| rerun of the 2 fixed tests (the REV-0524 test + all of `test_phase03_migrations.py`), `--reuse-db` | **6 passed** | `pytest_rerun_fixed.log` |
| `pytest` api phase02/03/04 flows + phase03 engine services + perf phase03 (these drain the dispatcher, which now has the planning consumer) | **89 passed**, 5 deselected (perf marker) | `pytest_dispatch_consumers_other_phases.log` |
| `npm run lint` | pass (after moving `barLabelFits` out of a component module: react-refresh rule) | `lint.log` |
| `npm run typecheck` | pass | `typecheck.log` |
| `npm test` (vitest) | 14 files, **175 passed** (+1 narrow-bar test) | `vitest.log` |
| `E2E_DB=aleekhan_e2e_p56run E2E_STEP=phase-05/step-6 npm run e2e` | real backend **56 passed**; backend-down 1 passed | `e2e.log`, `screenshots/` |
| `E2E_DB=aleekhan_e2e_p56fid FIDELITY_ENFORCE=1 FIDELITY_OUT=../reports/phase-05/step-6/fidelity npm run fidelity` | 2 passed, rc=0; **all 23 pages ≥ 95% at all 4 widths** (lowest is page 16 at 768 with 95.0, unchanged; PHASE_05 pages 96.2–98.8) | `fidelity.log`, `fidelity/BASELINE.md` |

The related run includes the new tests:
- `test_phase05_integration.py` (12): wiring, cancelled serial and idempotency, freshness, retry/backoff, dead letter
  + compensation + replay, carry-over, package supersede, resolve engine + HTTP contract, DB guards, race,
  job_status, ops script.
- `test_phase05_line_scope_races.py` (4).
- 0050 round trip and refusal in `test_phase05_migrations.py` (+2).
- 0050 triggers in `test_phase05_schema.py`; the schema conventions also run over the new tables.
- REV-0539 in engine services and API flows.
- The event catalogue golden.

## 4. Open / gaps
- Tool availability is not a solver constraint in PHASE_05 (C-167). Tool signals only mark freshness and never raise a
  repair need.
- Consumption reversal is still undecided (DEC-089). Stale ledger rows are flagged and excluded from the remaining
  forecast; they are never reversed.
- There is no UI yet for freshness or the repair-need queue (proposed for a later step; the API exists). The page 31
  banner was not changed.
- The "different route" branch of package supersede is tested by monkeypatching `current_route`; the full builder
  path for a re-released package with another OPC revision is not exercised.
- The systemd units are templates (TECHNICAL DEFAULT, every minute); IT has to confirm them on staging. Celery (ADR D4)
  is still not wired.
- Freshness has no ETag (dynamic, no-store) by design.

## 5. Rollback
`migrate platform_core 0049_dec084_matrix_v50` (refused while a signal or repair need exists), then revert the 05.6
commit.
