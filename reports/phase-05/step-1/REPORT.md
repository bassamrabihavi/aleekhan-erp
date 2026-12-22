# PHASE_05 step 05.1 — Discovery & Contract

```
PROJECT: Aleekhan
PHASE: PHASE_05
STEP: 05.1
COMMIT SHA: 00e560a (set by orchestrator at commit; base 94fe727)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (documents + planned contract); private-source facts PENDING (see 7)
TIME OF REPORT (UTC): 2026-12-19
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Discovery and contract for planning, capacity and scheduling: Season / Month / Week program, Demand, Forecast,
Commit, Shift, Skill, Machine, Calendar, CapacityScenario, ScheduleVersion, scenario solver run (async, timeout /
cancel), Gantt, resource transfer approvals, unknown-standard warnings, downtime / capacity read model (pages 3, 30,
31, 32, 33 shared with PHASE_02, 51 shared with PHASE_07). Acceptance traced in `docs/discovery/PHASE_05_DISCOVERY.md`
§1 / §7: PLAN-01 … PLAN-04, TIME-01 (consumer side), the TC08–14 / TC19 / TC24 planning cases, the page QA rows in the
29_36 and 45_52 page catalogues, and the Gate items (a) zero person / machine overlap, (b) WHAT_IF separate from
Commit, (c) resource transfer effect on both lines, (d) safe timeout / cancel, (e) unapproved data never creates a firm
commitment. Out of scope: `x-aleekhan-conventions.out_of_scope_phase_05` (stock / free-reserved meaning and MRP —
PHASE_06; operator terminal / WIP execution — PHASE_07; payroll / HR / cost; any write to Rahkaran or legacy workbooks).

**Private-source gap (honest statement):** this step ran on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`. No planning
workbook (PRD.Form / listGH / season program), shift roster, machine list, time-study sheet or Rahkaran export was read.
Nothing here is derived from their contents; where the handoff catalogue or `PLANNING_EXTRACTION_SUMMARY.md` describes
them, that is cited. No factory number (shift times, breaks, headcount, SWU value, machine count) is invented; the only
SWU figure used is the handoff proposal (60 standard person-minutes) and it is cited as a proposal. Questions that need
the files are in `PHASE_05_DECISION_INPUTS.md` §6 (groups E–G, for the work machine).

## 2. Actual changes
New:
- `docs/discovery/PHASE_05_DISCOVERY.md` — scope per entity, conflicts **C-146 … C-200 (55)**, decided vs open,
  ownership, interfaces to PHASE_02 (orders / serials / styles), PHASE_03 (die / tool availability), PHASE_04
  (released BOM / OPC, published time standards: unknown standard → warning in WHAT_IF, block for firm commit), events,
  Gate trace, out-of-scope list, UI sign-off request for pages 3 / 30 / 31 / 32 / 51.
- `docs/discovery/PHASE_05_DECISION_INPUTS.md` — DEC-012, DEC-013, DEC-034, DEC-014, DEC-015 / 016 / 017 / 033 and the
  DEC-011 method-sheet dependency: inputs, options a/b/c with consequences, recommendation, what each blocks; new
  proposals **N5-1 … N5-10**; §6 questions (A–D employer, E–G work machine / private sources); §8 blocking table.
- `docs/discovery/PHASE_05_DECISION_PACKET_DRAFT.md` — employer-facing packet text in suggested asking order
  (recommended options reversible and approval-gated; asked-time placeholders for the orchestrator).
- `backend/platform_core/tests/test_api_contract_planned_phase05.py` — 11 tests pinning the planned contract.
- `reports/phase-05/step-1/` — this report, REPORT.json, `logs/`.

Modified:
- `docs/api/openapi-draft.yaml` 0.12.0-draft → **0.13.0-draft**, additive only (checked programmatically: every
  pre-existing path, component, tag and convention entry is equal after parsing; `git diff --patience` shows 2
  changed lines: `version` and `summary`). Adds **99 planned operations on 76 paths** (planning-program 19,
  planning-capacity 24, planning-schedule 13, resources 30, maintenance 13; `x-aleekhan-step: '05.4'`), 113 schemas,
  22 parameters, 5 tags, a 0.13.0 description paragraph, `x-aleekhan-conventions.planned_phase05` and
  `out_of_scope_phase_05`.
- `backend/platform_core/api/views.py` — `CONTRACT_VERSION = "0.13.0-draft"`.
- `backend/platform_core/tests/test_api_phase04_contract.py` — "nothing is planned" relaxed to "no PHASE_04 path is
  planned"; version 0.13.0-draft. `test_api_phase03_contract.py` — version assertion 0.13.0-draft.
- `docs/discovery/CONFLICTS.md` (pointer section), `DATA_TABLE.md` (PHASE_05 tables + **INV-05-01 … INV-05-20**),
  `STATE_TRANSITIONS.md` §8 (ProgramVersion, Demand / Forecast, CapacityScenario WHAT_IF → COMMIT_CANDIDATE, solver
  run incl. TIMED_OUT / CANCELLED, ScheduleVersion, Commit, resource transfer, calendar revision, not-specified list),
  `MOCK_UI_BINDING.md` §10 (pages 3 / 30 / 31 / 32 / 33 / 51 + catalogue → 0.13.0 mapping), `RISKS.md`
  **R-77 … R-94 (18)**, `docs/security/PERMISSION_MATRIX_DRAFT.md` §13 (PROPOSED v5.0, not seeded),
  `docs/api/API_RUNTIME.md` §20, `CHANGELOG.md`. All append-only (0 deleted lines per `git diff --numstat`).

No migration, no engine / solver / view / UI code, no fixture, no real data.

Contract facts for 05.4: blocked (409 `RULE_NOT_APPROVED`): `approveCalendarRevision` (DEC-013, DEC-034),
`applyScenarioRun` (DEC-013), `approveFastTrackRequest` (DEC-014). Pending a proposal (`x-aleekhan-pending-proposal`):
`applyScenarioRun` (N5-2), `createWorkforceMember` / `proposeMemberSkill` / `approveMemberSkill` /
`recordPlannedAbsence` (N5-3), `registerMachine` / `approveMachineSlots` (N5-4), `applyForecastConsumption` (N5-6),
`approveProgramVersion` (N5-7), `approveResourceTransfer` (N5-8). MFA permissions (9): `planning.program.approve`,
`planning.scenario.approve`, `planning.schedule.apply`, `planning.transfer.approve`, `planning.estimate.approve`,
`planning.fasttrack.approve`, `resource.calendar.approve`, `resource.skill.approve`, `maintenance.machine.approve`.
Side-effect-free POSTs: `previewForecastConsumption`, `screenCapacity`. `startScenarioRun` returns 202 (async job);
only `applyScenarioRun` produces a ScheduleVersion (WHAT_IF never commits).

## 3. Data integrity (design only, no DDL in this step)
Planned in DATA_TABLE: exclusion constraints for person / machine slot overlap (Gate a), immutable approved versions,
scenario results isolated from committed schedule (Gate b), transfer recorded as one transaction touching both lines
(Gate c), solver run states with timeout never reported as OPTIMAL and cancel leaving no partial write (Gate d),
firm commit only from approved inputs — unknown / unpublished standard → `unverified_constraints`, no commitment
(Gate e), forecast consumption idempotent (dedup), `null` = unknown (never 0), product codes `Code14`; every write
idempotent + audit + outbox (INV-05-01 … 20).

## 4. Security evidence
- Every planned operation requires the session and a proposed permission; none public (contract test). No role holds
  a PHASE_05 permission until matrix v5.0 is decided (N5-1).
- Business approvals carry MFA step-up; one MFA flag per permission (contract test).
- No cost / price / salary / wage / SWU property in any PHASE_05 schema; WorkforceMember limited to a pinned field set
  (no HR / personal data) (contract test).
- Secret scan (working tree incl. untracked): 0 findings — `logs/secret_scan.txt`. Logs contain no absolute home paths.

## 5. Test evidence (`reports/phase-05/step-1/logs/`; run on cloud-vm, Python 3.12)
| Command | Result | Log |
|---|---|---|
| `ruff check .` + `ruff format --check .` | PASS (630 files formatted) | `ruff.txt` |
| `mypy .` (strict, backend) | PASS (388 source files) | `mypy.txt` |
| `DJANGO_SETTINGS_MODULE=aleekhan.settings_test manage.py makemigrations --check --dry-run` | PASS "No changes detected" (warning: DB auth unavailable, history check skipped) | `makemigrations-check.txt` |
| OpenAPI validation (ci_local contract stage command) | PASS: 3.1.0, 0.13.0-draft, 393 paths, 485 operations | `openapi-validate.txt` |
| `pytest -q platform_core/tests/test_api_contract_planned_phase05.py` | 11 passed | `pytest-contract-planned-phase05.txt` |
| `pytest -q` contract files (contract, contract_planned*, phase01–04 contract) `-k "not django_db"` | 75 passed, 833 deselected (DB-backed, NOT run) | `pytest-contract-static-all.txt` |
| `pytest -q platform_core/tests/test_api_contract.py` (full) | 16 passed, 2 errors — DB credentials not available on this VM (environment, not code) | `pytest-contract-db-not-available.txt` |
| `python3 tools/secret_scan.py` | PASS (findings=0) | `secret_scan.txt` |

Not run: DB-backed tests (incl. the edited `test_api_phase03_contract.py` / `test_api_phase04_contract.py` DB cases —
local PostgreSQL 16 started but no credentials available; the orchestrator should rerun them in its environment), full
backend suite, frontend lint / vitest, E2E, Playwright (no UI change), migration round-trip (no migration), golden
tests (no private sources on this machine — not faked).

## 6. Demo
Nothing for the employer to try in this step (documents + planned contract). `GET /api/v1/version` reports
`contract_version: 0.13.0-draft` after deploy.

## 7. Issues / decisions
- **DEC-013 (P0)** recommendation (a); truly blocking for firm commit / ScheduleVersion apply and the Gate.
  **DEC-034** (a), carried through DEC-013 (shift pattern values asked from the employer, not invented).
- **DEC-012** recommendation (b) as provisional default, (a) on the production manager's word; not blocking the build,
  linked to the Gate; question whether it moves to PHASE_07.
- **DEC-014** (a): FastTrack WHAT_IF-only until rule values exist; partly blocking (PLAN-04).
- **DEC-015 / 016 / 017 / 033**: PHASE_06 scope, not blocking PHASE_05 (gross requirement only, flagged
  `unverified_constraints`); DEC-017 mechanism already settled by DEC-058 / DEC-076.
- **DEC-011** is approved but the method sheet is unsigned → no PUBLISHED standard exists → no firm commitment on real
  data (C-169 / R-77); blocking in practice for Gate (e) evidence.
- New proposals N5-1 … N5-10 need DEC ids (next free: DEC-084). Recommendation (a) each. Blocking 05.2:
  N5-1 / 2 / 3 / 4 / 6 / 8; not blocking: N5-5 (firm commit only), N5-7, N5-9, N5-10.
- Private-source facts §6 E–G must be read on the work machine.
- UI mockups for pages 3 / 30 / 31 / 32 / 51 not signed off (DISCOVERY §8).

## 8. Rollback
Docs / contract / tests only: revert the step commit. No data, no migration.

## 9. Review request
PASS requested. Check: additivity of the OpenAPI change (`git diff --diff-algorithm=patience --stat`), the blocked /
pending / MFA sets in `test_api_contract_planned_phase05.py`, that WHAT_IF never yields a firm commit in the contract,
that no recommendation activates a rule without an approver, that no factory number is invented, and that no
private-source content appears.

## 10. Next step (proposal only)
05.2 Database after N5-1 / N5-3 / N5-4 answers (or their PROVISIONAL defaults under DEC-068); DEC-013 / DEC-034 asked
now because firm commit and the Gate depend on them; §6 E–G facts read on the work machine.
