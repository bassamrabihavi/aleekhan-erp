# PHASE_05 step 05.4 — Backend / API

```
PROJECT: Aleekhan
PHASE: PHASE_05
STEP: 05.4
COMMIT SHA: 0a0b87a (not committed by the implementer; added by the orchestrator)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (pending orchestrator verification and review)
TIME OF REPORT (UTC): 2026-12-19T18:15Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read; every test value SYNTHETIC)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
HTTP API for the PHASE_05 operations over the 05.3 engine (pages 27 / 30–36 / 38 / 39 / 3 control tower): permission
per action (matrix v5.0, DEC-084 PROVISIONAL, migration 0049), fresh MFA step-up on the 9 approval permissions, line
record scope, per-principal rate limit, ETag / If-Match (`row_version`), Idempotency-Key replay, cursor pagination,
request id, problem+json with the R5 refusal reasons. Cases via API: PLAN-01 (aggregate demand, QA 30, REV-0536),
PLAN-02 (no overlap; machine retire / slot cut vs. the committed schedule), PLAN-03 (transfer effect on both lines),
PLAN-04 (FastTrack audited; approval closed, DEC-014), TC01 / TC12 (unknown = null, `NO_APPROVED_STANDARD` /
`CALENDAR_NOT_APPROVED`), TC14 (async run 202, time limit never OPTIMAL), Gate (d) WHAT_IF never applied, Gate (e)
unapproved data never a firm commitment, Security 1–4 (role × operation grid, maker ≠ checker, admin gets no business
approval, line supervisor limited to its line).

## 2. Actual changes
- `backend/platform_core/api/phase05/` (new): `common.py` (`Phase05View`, line filter / require_line, version / time
  / window (≤ 92 days) query helpers), `bodies.py` (`PHASE05_BODIES` incl. nested calendar content specs),
  `serializers.py`, `program_views.py`, `resource_views.py`, `maintenance_views.py`, `capacity_views.py`,
  `schedule_views.py`, `urls.py` (97 routes); `api/urls.py` includes it; `api/views.py` `CONTRACT_VERSION` =
  `0.14.0-draft`.
- Engine additions behind the routed operations (05.3 had no service for them):
  - `resources/lines.py` (line register: create / update, product types, calendar, org unit; no capacity figure),
    `workforce/roster.py` (roster entry = display label; skills propose / approve / reject / revoke; planned absences
    record / cancel; shift assignments create / end), `maintenance/register.py` (machines register / update / approve
    slots / retire; downtime record / update / release / cancel).
  - `resources/calendars.py`: `replace_calendar_content` (updateCalendarRevision replaces the sent sections of a DRAFT
    revision), `UNSET`; `planning/capacity.py`: `compute_available` (per line / person / machine and day);
    `planning/read_models.py` (bottlenecks, transfer effect, run impact, control tower).
  - `planning/programs.py`: `line_matches`, public `firm_demand()`, `demand_buckets` REV-0536 rewrite (see 3).
  - `planning/machines.py`: 7 state machines (line, member, skill, absence, shift assignment, machine, downtime);
    `planning/refusals.py`: 2 new reasons `MACHINE_IN_COMMITTED_SCHEDULE`, `PERIOD_OVERLAP` (both 409
    `STATE_TRANSITION_NOT_ALLOWED`, 42 reasons); `planning/p5common.py`: `line_record`, `authorize_line`.
  - `engine/events.py`: 20 new events (`resource.line.created|changed`, `workforce.member|skill|absence|
    shift_assignment.*`, `maintenance.machine|downtime.*`; producers `platform_core.workforce`,
    `platform_core.maintenance`), catalogue 283 → 303; S1 payloads (ids / codes only).
  - `management/commands/run_capacity_solves.py` (new): worker without Celery (ADR-001 D4 not wired) — fails stale
    leases (`runs.fail_stale_runs`, `RUN_STALE`) then runs queued runs (`runs.run_queued`); `--stale-only`,
    `--status` (queue JSON); exit 1 when a run failed.
- Contract `docs/api/openapi-draft.yaml` 0.13.0-draft → **0.14.0-draft**: 97 of 99 PHASE_05 operations implemented on
  74 paths (planning-program 18, planning-capacity 23, planning-schedule 13, resources 30, maintenance 13); validator
  393 paths / 485 operations (`logs/openapi_validate.log`). `x-aleekhan-conventions.implemented_phase05` replaces
  `planned_phase05` (+ `phase05_refusal_reasons` = `REASON_CODE`). Kept PLANNED (not routed) with
  `x-aleekhan-planned-reason`: `getProgramMaterialRequirements` (no approved forecast → material rule; PHASE_06 MRP,
  DEC-015), `screenCapacity` (no approved Level-A screening formula in the engine). Schema reshapes to the engine
  (not purely additive; nothing implemented before 05.4 changed except the version string): codes / titles lengths,
  `change_reason` on program / calendar revisions, `AggregateDemandRow` (+`forecast_line_id`, `firm_order_count`,
  `consumption_pending`), `ForecastConsumptionPreviewRow`, `LineInstance.org_unit_id`, calendar content
  (`CalendarRotationCrew`, `-` = off day), `WorkingWindowList` (+`crew_code`, `short_days`), `MachineCalendar` slots,
  `AvailableCapacity` (day / line / person / machine; replaces `AvailableCapacityRow`, `first_day` / `last_day`
  params, no ETag), `CapacityScenario` create (+`code`) / update (order lines, ARCHIVED), `TransferEffect` (engine
  shape), `ResourceAllocation.slot_no`, `OperationScheduleRow.operation_instance_id`, `ScheduleRepairRequest`
  (+`code` / `title_fa`, 201), `FastTrackCreateRequest` without `valid_until`, `ScheduleApplyRequest` removed (apply
  has no body), 404 on every record / POST operation. **05.2 gap closed:** `Commitment.schedule_version_id` is
  non-null in the contract (= DB `NOT NULL`).
- Docs: `API_RUNTIME.md` §21, `ERROR_CODES.md` (2 reasons), `EVENT_CATALOGUE.md` (303), goldens
  `event_catalogue.golden.json`, `phase05_refusals.golden.json` regenerated from code.
- Tests: `test_api_phase05_contract.py` (new, 184 tests), `test_api_phase05_flows.py` (new, 9 DB-backed flows),
  `test_phase05_engine_services.py` (+REV-0536 regression, +line / roster / machine service test; event coverage now
  `planning.` / `resource.` / `workforce.` / `maintenance.` = 62 events), version assert in
  `test_api_phase03_contract.py` / `test_api_phase04_contract.py`; `test_api_contract_planned_phase05.py` removed
  (successor = the new contract test; deletion staged in the index).
- `reports/phase-05/step-3/REPORT.md` §6 item 5 added (REV-0535, see 6).

## 3. Data integrity
- No migration (schema head `0049_dec084_matrix_v50` unchanged; `makemigrations --check`: no changes).
- Every write = one unit of work (audit `<resource>.<verb>` + catalogued outbox event), `If-Match` on state changes,
  `Idempotency-Key` on creating POSTs (PHASE_02/03 store; `startScenarioRun` passes the HTTP key to the engine
  idempotency key → one run per key). Overlaps refused in the service (`PERIOD_OVERLAP`) with the 05.2 EXCLUDE
  constraints as second line; a machine used in the future by the COMMITTED version is never retired / cut
  (`MACHINE_IN_COMMITTED_SCHEDULE`, 0047 triggers as second line).
- REV-0536: `demand_buckets.firm` = every firm order line matching the forecast line (product, unit, due date in the
  period, style / customer when named), also orders that found the line exhausted (no ledger row); `firm_orders` = their
  number; `consumption_pending` when a matching order has no ledger row while forecast remains (API WARNING
  `CONSUMPTION_NOT_APPLIED`, never silent). Regression: `test_rev0536_firm_counts_every_matching_order_even_after_the_
  line_is_exhausted` (forecast 10, three orders of 10 → firm 30, 3 orders, total 30).
- No money / SWU field (contract test); minutes stay person-min / machine-min; unknown = null.

## 4. Verification (logs in `reports/phase-05/step-4/logs/`, redacted with `tools/redact_paths.py --in-place`)
Environment: cloud-vm, Ubuntu, PostgreSQL at 127.0.0.1:5432 (user `postgres`, trust; `PGHOST` / `PGPORT` /
`PGUSER` exported), `ALEEKHAN_ENV=test`, unique `ALEEKHAN_TEST_DB_NAME=test_p054_*`, `--create-db`, venv `.venv`,
commands run from `backend/`. DEC-083: related tests only (no full suite run).

| Command | Result | Log |
|---|---|---|
| pytest `test_api_phase05_contract.py`, `test_api_phase05_flows.py`, `test_api_phase01..04_contract.py`, `test_api_contract.py`, `test_api_contract_planned.py`, `test_authz_route_parity.py` | **4983 passed**, 0 failed (640 s) | `pytest_api_contracts.log` |
| pytest `test_phase05_engine_pure.py`, `_engine_services.py`, `_engine_races.py`, `_db_races.py`, `_schema.py`, `_migrations.py`, `test_integration_events.py` | **105 passed**, 0 failed (131 s) | `pytest_phase05_engine.log` |
| `ruff check .` | All checks passed | `ruff_check.log` |
| `ruff format --check .` | 438 files already formatted | `ruff_format.log` |
| `mypy .` | no issues in 438 source files | `mypy.log` |
| `manage.py makemigrations --check --dry-run` | No changes detected | `makemigrations_check.log` |
| openapi-spec-validator on the draft | valid, 3.1.0, 0.14.0-draft, 393 paths, 485 operations | `openapi_validate.log` |

Not run (DEC-083 / out of scope): full `tools/ci_local.sh`, other phases' unit / flow tests, Playwright (no UI),
migration up/down (no migration).

## 5. Security evidence
- Role × operation HTTP grid over all PHASE_05 roles (`GRID_ROLES`, incl. `employee`, `management_viewer`,
  `owner_admin`, `line_supervisor`, `maintenance_officer`): 403 without the permission, seeded permissions / holders =
  matrix v5.0 (29 permissions).
- MFA: the 17 operations of the 9 approval permissions carry `x-aleekhan-mfa-step-up` = the seeded MFA flag of
  their permission (contract test, all 17); runtime 401 `MFA_REQUIRED` without fresh MFA asserted in the flows for
  `approveProgramVersion` and `applyScenarioRun` (not for each of the 17 operations).
- Maker ≠ checker on every approval (`SELF_APPROVAL_FORBIDDEN`); `owner_admin` gets no business approval beyond its
  explicit grants.
- Line scope (IDOR / BOLA): a line supervisor of another org unit gets 404 on records of a foreign line and empty
  lists; GLOBAL-only records (programs, calendars, scenarios, runs, commitments, control tower) are 404 / empty for a
  line-scoped caller.
- Privacy: roster entries carry a display label only; planning reads name persons by `member_id`; absences expose
  interval + kind (no reason); event payloads S1 (service test asserts no label / reason text in workforce payloads).
- Rate limit + request id on a PHASE_05 read (`ALEEKHAN_THROTTLE_RATES` override, 429 with problem+json).

## 6. Decisions & questions
Applied as in 05.3 (PROVISIONAL, DEC-068 default): DEC-084 … DEC-093 (a), DEC-013 / DEC-014 / DEC-034 (a), DEC-012
(b); marked per operation with `x-aleekhan-provisional-by` (12 operations). `approveCalendarRevision` follows the
engine (open under DEC-013 / DEC-034 (a) PROVISIONAL). Closed: `approveFastTrackRequest` → 409 `RULE_NOT_APPROVED`
(`FASTTRACK_RULE_NOT_APPROVED`, DEC-014; permission, MFA and body validated first, nothing written).
Items for the employer (reversible):
1. **Forecast-line overlap rule (REV-0535, from 05.3 rework 1):** forecast lines of one program version must not
   overlap (same product and unit, overlapping periods, overlapping style / customer; a line without style / customer
   overlaps every specific one) → `FORECAST_LINE_OVERLAP`. Effect on planners: "product X, any style, March" and
   "product X, style S, March 10–20" cannot coexist. Recommended: keep. Alternative: nested lines with an explicit
   split of each order across lines (needs a 05.2 schema change of the consumption ledger). Also added to the 05.3
   report §6 (item 5).
2. Aggregate demand semantics (REV-0536): `firm` = all matching firm orders (chosen over renaming the column).
   Recommended: keep.
3. Roster / absence / machine rules (DEC-086 / DEC-087 (a)): an absence may not overlap another recorded absence of
   the member; one active shift assignment per member at a time; approved skill validities of one class must not
   overlap. Recommended: keep.

## 7. Risks / open
- Line supervisor scope applies only to line-bound records; calendars / programs / scenarios / runs / commitments /
  control tower need a GLOBAL grant (a line supervisor sees none of them).
- `getChangeRequestImpact` capacity section (C-184, page 33) not filled (PHASE_02 operation unchanged).
- FastTrack impact recording (`fasttrack_impact`) is engine-only; no route in the contract.
- Celery not wired: `run_capacity_solves` must be scheduled by ops (cron / systemd timer) — no scheduler added.
- `getProgramMaterialRequirements`, `screenCapacity` stay PLANNED (reasons in the contract).
- `getWorkingWindows` crew filter is a query parameter (`crew_code`); rotation days `-` = off.
- Forecast line responses carry the line's own `row_version`, while `ETag` / `If-Match` of a line write is the
  program version's row version (documented in `versioned_children`).
- A stray 75-byte file `/pytest_phase05_engine.log` (outside the repo, from a mis-scoped shell command) could not be
  removed by the implementer (safety check); harmless, delete manually.

## 8. Rollback
No migration. Revert the step commit (contract back to 0.13.0-draft, goldens / docs back to 283 events / 40 reasons,
restore `test_api_contract_planned_phase05.py`).

## Out of scope / proposed
- 05.5 UI for the routed pages; ops scheduling of `run_capacity_solves`; C-184 capacity section of the change-request
  impact; Level-A screening and material requirements once rules are approved.
