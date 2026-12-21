# PHASE REPORT — PHASE_05 Planning & Finite Capacity

```
PROJECT: Aleekhan
PHASE: PHASE_05 (تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی)
COMMIT SHA: 7a6348b11862e76a49f441e9a524e33b8d2449a5 (Gate candidate commit 7a6348b: the 05.7 code commit 62fdf31 plus reports / control and two test-only fixes found by the full CI (6752075: three stale test expectations for the v5.0 roles/versions of 0049 and the 0050 tables; 7a6348b: E2E seed helpers retry the MFA enrolment confirm across a TOTP step boundary). No application code changed after 62fdf31: `git diff --stat 62fdf31 7a6348b -- backend frontend ops tools docs` = 3 test files, 3 e2e helpers, 1 ERD row (`step-8/logs/code_diff_62fdf31_7a6348b.log`)). The 05.8 report / docs commit adds only reports, CHANGELOG and one ERD row.
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE — GATE PENDING (employer) after the 05.8 review; Gate preconditions open (section 7)
TIME OF REPORT (UTC): 2026-12-21
IMPLEMENTER: Claude Code (aleekhan-implementer); verification and reports by the orchestrator; machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0; PHASE_04 Gate accepted 2026-12-18; PHASE_05 started 2026-12-19 10:52 UTC as PROVISIONAL (DEC-068 default); no private source read in PHASE_05; DECISION_LOG up to 2026-12-21 (REV-0538 / REV-0560 entry)
```

## 1. Purpose & acceptance IDs
PHASE_05 builds demand, commitment, capacity scenarios and scheduling on top of PHASE_02 (orders, serials) and
PHASE_04 (released BOM / OPC, time standards):
- programs (season / month / week) with versions, forecast lines and forecast consumption by firm orders (DEC-089 (a));
- factory calendar revisions (shifts, breaks, week pattern, crew rotation, exceptions) with maker ≠ checker approval
  (DEC-013 / DEC-034 (a)); capacity read model from APPROVED calendars only;
- lines, a minimal planning roster (display label, home line, crew, skills, planned absences; DEC-086), machines with
  approved parallel slots and downtime (DEC-087);
- capacity scenarios (WHAT_IF, WHAT_IF_UNVERIFIED, COMMIT_CANDIDATE, REPAIR), resource transfers (DEC-091), planning
  estimates (WHAT_IF_UNVERIFIED only), solver runs through the cancellable `capacity_solve` job (OR-Tools CP-SAT,
  independent checker), run approval, apply → COMMITTED schedule version + commitments, FastTrack (simulation only);
- planning input consumer (freshness, repair-need queue) over PHASE_02 / 03 / 04 events (05.6);
- pages 3, 30, 31, 32, 51 (PHASE_05 part) and a calendar editor; page 33 unchanged (C-184 capacity section not built).

Acceptance: PLAN-01, PLAN-02, PLAN-03 DONE; PLAN-04 PARTIAL (audit yes; "no starvation" not testable while FastTrack
approval is closed, DEC-014); TIME-01 consumer side DONE (`TRACE_MAP.md` §5). Gate items (a)–(d) DONE on synthetic data;
(e) DONE as a refusal (no firm commitment is possible today), see §7. Pages 3 / 30 / 31 / 32 / 51: 23 pages × 4 widths
≥ 95 % (§5, §6). The single full CI on one commit (DEC-083): **CI 13/13 PASS on 7a6348b (unit 3060 passed / 8 skipped with reason / 0 failed; frontend 175; e2e 56+1; logs/ci_7a6348b/summary.md)**.

## 2. Actual changes (whole phase)
- **DB:** migrations 0046–0050, all reversible on an empty PHASE_05 dataset; reverses with business rows are refused by
  design (§8).
  - `0046_phase05_schema`: 33 tables (`planning_*`, `resources_*`, `workforce_*`, `maintenance_*`), constraints and
    indexes inside the CreateModel options.
  - `0047_phase05_db_guards`: `phase05_*` functions (24 at the first 05.2 commit), 147 triggers, 6 btree_gist
    exclusion constraints (Gate (a)), view `planning_demand_v` (counts from `step-2/REPORT.md` §2); rework 1 (REV-0521 / REV-0522): `phase05_allocation_resource_check` (machine slots ≤
    approved slots, machine row `FOR SHARE`).
  - `0048_phase05_seed_catalogue`: job type `capacity_solve` only (no factory number seeded).
  - `0049_dec084_matrix_v50`: matrix v5.0 (DEC-084 PROVISIONAL): 29 permissions, roles `planning_manager`,
    `maintenance_officer`, `line_supervisor` (no user assigned, DEC-003); owner exception 19 → 26 pairs.
  - `0050_phase05_integration` (05.6): `planning_input_signal` (append-only staging) and `planning_repair_need`
    (conflict queue).
- **Engine:** `backend/platform_core/planning/` (`programs`, `scenarios`, `runs`, `apply`, `fasttrack`, `capacity`,
  `snapshot`, `solver`, `calendar_windows`, `machines`, `refusals`, `p5common`, `read_models`, `integration`),
  `resources/calendars.py`, `resources/lines.py`, `workforce/roster.py`, `maintenance/register.py`; 42 refusal reasons
  (05.4); event catalogue 241 → 306 types (42 in 05.3, 20 in 05.4, 3 in 05.6); dependency `ortools==9.15.6755`.
- **API:** contract 0.12.0-draft → 0.13.0-draft (99 planned, 05.1, additive) → 0.14.0-draft (97 routed, 05.4) →
  **0.15.0-draft** (+4 freshness / repair-need operations, 05.6): **103 PHASE_05 operations on 80 paths, 101 routed,
  2 kept PLANNED with a reason** (`getProgramMaterialRequirements` — PHASE_06 / DEC-015; `screenCapacity` — no
  approved Level-A formula) (`step-8/logs/openapi_phase05_count.log`). Permission per action, fresh MFA on 17
  operations of 9 approval permissions, line record scope, ETag / If-Match, Idempotency-Key, cursor pagination,
  request id, rate limit, problem+json. Closed: `approveFastTrackRequest` → 409 `RULE_NOT_APPROVED` (DEC-014).
  - **Contract note:** 0.14.0 reshaped several 0.13.0 planned schemas to the engine (not purely additive; no client
    used them before 05.4; list in `step-4/REPORT.md` §2). 0.15.0 is additive.
- **Worker / ops:** `manage.py run_capacity_solves` (05.4; Celery not wired, ADR-001 D4), `ops/jobs/run_capacity_solves.sh`
  (flock single pass), systemd templates `ops/systemd/aleekhan-{capacity-solves,outbox-dispatcher}.{service,timer}`
  (TECHNICAL DEFAULT, every minute; MemoryMax=4G, CPUQuota=200 %, TasksMax=64), `job_status` block `capacity_solve`
  (`CAPACITY_SOLVE_STALE`, `CAPACITY_SOLVE_BACKLOG`, `PLANNING_INPUT_LOST`).
- **UI:** `PlanningTowerPage` (3), `ProgramsPage` (30), `SchedulePage` (31, accessible Gantt), `ScenariosPage` (32),
  `MachinesPage` (51), `CalendarsPage`; WHAT_IF output in its own zone labelled «تعهد نمی‌سازد»; TENTATIVE / FIRM chips;
  unknown values «نامشخص»; closed actions disabled with their reason; Persian RTL; 1440 / 1180 / 768 / 390.
- **Security / ops:** `docs/security/PHASE_05_SECURITY_CHECKLIST.md`; privacy / PII / perf tests; `tools/licence_check.py`
  in the CI security stage; drill + rollback rehearsal I / J for 0046–0050; roles check 234 / 0.

Details per step are in `step-1..7/REPORT.md`. Source diff of the phase: `git diff 94fe727 7a6348b -- backend frontend`
= 128 files, +46726 / −760 (123 files +46684 / −755 to 7d87c8a) (`step-8/logs/phase_diff.log`).

| Step | Commit(s) | Review | Verdict | Rework |
|---|---|---|---|---|
| 05.1 Discovery & Contract | `00e560a` | `step-1/REVIEW.md` | PASS | 0 |
| 05.2 Database | `8b3beb5`, rework `91c13f1` | `step-2/REVIEW.md` (R1 REWORK REV-0521..0524 → R2 PASS) | PASS | 1 |
| 05.3 Domain Engine | `2bee979`, rework `64c71cc` | `step-3/REVIEW.md` (R1 REWORK REV-0531..0534 → R2 PASS) | PASS | 1 |
| 05.4 Backend/API | `0a0b87a` | `step-4/REVIEW.md` | PASS | 0 |
| 05.5 UI | `816ff6e` | `step-5/REVIEW.md` | PASS | 0 |
| 05.6 Integration | `43a6b4f` | `step-6/REVIEW.md` | PASS | 0 |
| 05.7 Security & Ops | `62fdf31` | `step-7/REVIEW.md` | PASS | 0 |
| 05.8 Report & Review | report / docs commit (orchestrator) | `step-8/REVIEW.md` (pending) | — | — |

Decision commits: `a13517a` (DEC-084..093 registered), `739afc0` (PROVISIONAL), `7d87c8a` (REV-0538 / REV-0560 logged).
The commits recorded in `control/PROJECT_STATUS.json` are the PASS commits (05.2 `91c13f1`, 05.3 `64c71cc`).

## 3. Data integrity
- **WHAT_IF never commits (Gate (b)):** only `applyScenarioRun` of an APPROVED, SUCCEEDED COMMIT_CANDIDATE / REPAIR run
  creates a ScheduleVersion; DB CHECK + trigger (`ck_planning_scenario_run_applied_committable`,
  `phase05_schedule_version_guard`); run approval never by the scenario creator.
- **Zero overlap (Gate (a)):** CP-SAT NoOverlap per person and machine slot, the independent checker `check_plan` before
  writing and at apply, and 6 exclusion constraints in the DB (committed allocations, run allocations, calendar
  windows, skills, absences, shift assignments); machine slots bounded by approved slots (REV-0521); retire vs.
  committed allocation serialised (REV-0522).
- **No firm commitment from unapproved data (Gate (e)):** `phase05_commitment_guard` allows FIRM only from an eligible
  run with PUBLISHED standards and a RELEASED package; estimates exist only in WHAT_IF_UNVERIFIED; while DEC-088 values
  are missing every run uses the labelled TECHNICAL DEFAULT rule set → `firm_commit_eligible` is false → **every
  commitment is TENTATIVE**; unverified constraints always include MATERIAL / QUALITY_HOLD / WIP_PROGRESS.
- **Demand counted once (PLAN-01):** consumption ledger append-only, Σ ≤ forecast under a row lock; forecast lines of
  one version may not overlap (`FORECAST_LINE_OVERLAP`, REV-0531); firm = every matching order (REV-0536); a ledger row
  whose order no longer matches is flagged stale, never subtracted (REV-0539).
- **Safe timeout / cancel (Gate (d)):** time limit → TIME_LIMIT + FEASIBLE / UNKNOWN + gap, never OPTIMAL; cancel
  QUEUED / RUNNING / after the search keeps nothing; stale lease → FAILED `RUN_STALE`; the search runs with no open
  transaction, the result is one short transaction with `lock_timeout` (REV-0525).
- **Scoped apply:** a scoped scenario cannot drop other orders' commitments (`APPLY_SCOPE_INCOMPLETE`, REV-0532).
- **Integration:** signals append-only and UNIQUE per (event, delivery); one OPEN need per (version, reason, serial)
  under concurrency; the committed schedule is never edited by the consumer; dead letter → `INPUT_UNKNOWN` until replay
  or an owner's audited discard (REV-0560).
- **Unknown is never 0:** an uncovered day has `None` minutes; missing standards → `NO_APPROVED_STANDARD`; no SWU /
  cost / salary column (DEC-012 (b)).
- **No private data:** everything synthetic (`SYN-…`, T0 = 2030-03-01 UTC); no factory number seeded.

## 4. Security evidence
- **Permissions:** matrix v5.0 (DEC-084 PROVISIONAL) = seed of 29 permissions; every role × every PHASE_05 operation over
  HTTP (`test_phase05_step7_privacy.py`, `test_api_phase05_contract.py::test_role_by_operation_grid_of_matrix_v5`);
  route parity; fresh MFA over HTTP on every MFA operation; maker ≠ checker; owner has no business approval beyond the
  26 explicit pairs; line supervisor limited to its line (404 on foreign records), re-checked on the locked row
  (REV-0537).
- **Privacy:** roster has a display label only (no HR / contact / salary / reason column); per-person capacity only for
  roster readers (REV-0538); event payloads S1 (ids / codes); `test_phase05_step7_pii.py`; no export (CSV injection
  N/A).
- **Final log:** signals append-only; no DELETE on 18 + 2 PHASE_05 tables for the app role (`ops/db/grants.sql`).
- **Scans (05.7, `step-7/logs/ci/11_security.log`):** secret scan findings=0; licence check packages=32 pass=30
  reviewed=2 fail=0 (psycopg LGPL-3.0 = reviewed exception, auditor sign-off needed); pip-audit runtime no known
  vulnerabilities; npm audit 0.
- **DB roles:** `roles_check.sh` passed=234 failed=0 incl. 0049 / 0050 objects and the PHASE_05 runtime as the app role
  (`step-7/logs/ci/12_ops.log`; reviewer re-run 234 / 0).
- **Checklist:** `docs/security/PHASE_05_SECURITY_CHECKLIST.md` (STRIDE threat table + sections 1–8). Sign-off rows blank
  for the Gate.

## 5. Test evidence
Per step (every number from the cited log; paths relative to `reports/phase-05/`):

| Step | Evidence | Result | Log |
|---|---|---|---|
| 05.1 | planned contract / static contract files | 11 passed / 75 passed, 833 deselected (DB) | `step-1/logs/pytest-contract-planned-phase05.txt`, `pytest-contract-static-all.txt` |
| 05.1 | contract files with PostgreSQL (orchestrator) | 908 passed | `step-1/logs/orchestrator-pytest-contract-db.log` |
| 05.2 | schema / migrations / matrix sets | 35 passed; 16 passed + 1 failed → fixed, 1 passed; 229 passed; 922 passed + 1 failed → fixed, 11 passed | `step-2/logs/04_…`, `05_…`, `05b_…`, `06_…`, `07_…`, `07b_…` |
| 05.2 | roles check / db round trip | 222 / 0; ROUNDTRIP OK | `step-2/logs/09_roles_check.log`, `10_db_roundtrip.log` |
| 05.2 | orchestrator related pytest | 139 passed | `step-2/logs/orch_02_pytest.log` |
| 05.2 | rework 1 | 40 passed; ROUNDTRIP OK, schema diff EMPTY; roles 223 / 0; mutation without `FOR SHARE`: 2 failed (expected) | `step-2/logs/rework1/03_…`, `05_…`, `06_…`, `04_mutation_no_for_share.log` |
| 05.3 | engine / schema / migrations | 59 passed; 64 passed; 3 passed; orchestrator 96 passed | `step-3/logs/04_…`, `05_…`, `06_…`, `orch_02_pytest.log` |
| 05.3 | rework 1 | 100 passed; 30 passed | `step-3/logs/rework1/03_pytest_engine.log`, `04_pytest_migrations_jobs.log` |
| 05.4 | API contract files / engine files | 4983 passed; 105 passed; orchestrator 4141 passed | `step-4/logs/pytest_api_contracts.log`, `pytest_phase05_engine.log`, `orch_02_pytest.log` |
| 05.5 | vitest / E2E real backend / fidelity | 174 passed; 56 passed + backend-down 1; 2 passed (23 pages ≥ 95 %) | `step-5/logs/vitest.log`, `e2e.log`, `fidelity.log`; orchestrator `orch_02_vitest.log`, `orch_03_e2e.log` |
| 05.6 | related backend | 1137 passed, 2 failed → fixed, rerun 6 passed; other-phase consumers 89 passed (5 deselected perf); orchestrator 343 passed | `step-6/logs/pytest_backend_related.log`, `pytest_rerun_fixed.log`, `pytest_dispatch_consumers_other_phases.log`, `orch_02_pytest.log` |
| 05.6 | vitest / E2E / fidelity | 175 passed; 56 + 1 passed; 2 passed | `step-6/logs/vitest.log`, `e2e.log`, `fidelity.log` |
| 05.7 | CI security + ops stages | PASS / PASS (roles 234 / 0, drill PASS, rehearsal failures 0) | `step-7/logs/ci/summary.md`, `11_security.log`, `12_ops.log` |
| 05.7 | related / perf / orchestrator / tools | 392 passed; 3 passed; 57 passed; 52 OK | `step-7/logs/pytest_related.log`, `perf_phase05.log`, `orch_02_pytest.log`, `tools_unittest.log` |
| 05.7 | vitest / E2E / fidelity | 175 passed; 56 + 1 passed; 2 passed (23 pages ≥ 95 %) | `step-7/logs/vitest.log`, `e2e.log`, `fidelity.log`, `fidelity/BASELINE.md` |

**Caveat (honest):** the 05.5 / 05.6 / 05.7 fidelity runs and the 05.7 CI security / ops stages were measured on the
step's parent commit plus the uncommitted step work (each `BASELINE.md` / `summary.md` lists the modified files). The
full CI on one clean commit closes this.

**Perf (05.7, `step-7/logs/perf_phase05.json`, TECHNICAL DEFAULT budgets, synthetic, not an SLA):** solver mid-size (3
lines, 5 days, 30 persons, 6 machines, 40 serials / 160 operations) 30.0 s at the 30 s limit, FEASIBLE, 0 checker
defects, 14 scheduled / 26 unscheduled (synthetic capacity is short; not a quality claim); worker end-to-end 12 serials
30.1 s SUCCEEDED; list p95 25–35 ms; capacity 300 persons × 31 days p95 375.5 ms.

**Skipped / not run:** no PHASE_05 golden test needs private sources (none exists for PHASE_05). The private golden
tests of earlier phases skip on cloud-vm (no `ALEEKHAN_PRIVATE_DIR`), never faked.

**Environment:** cloud-vm, PostgreSQL 16 (server 160015 in `perf_phase05.json`), Chromium 158.0.8127.88, node v24.22.3,
Python 3.12.

### 5a. Full CI on one commit (DEC-083)
**CI 13/13 PASS on 7a6348b (unit 3060 passed / 8 skipped with reason / 0 failed; frontend 175; e2e 56+1; logs/ci_7a6348b/summary.md).** Run: `bash tools/ci_local.sh` on `7a6348b` in a clean detached worktree; the result
goes to `reports/phase-05/step-8/logs/ci_7a6348b/` (`summary.md`, `summary.tsv`, one log per stage). Stage results, unit
counts, skips with reasons and the worktree check: all 13 stages PASS (exit 0); unit 3060 passed / 8 skipped / 0 failed (skips: 5 + 1 + 1 private golden files not on this machine, 1 clamd not configured; each with its reason in `04_unit.log`); frontend 14 files / 175 tests; e2e 56 + 1 passed; worktree at the end = exactly the commit (0 modified tracked files). An earlier full run on 7d87c8a found 3 stale unit expectations and 1 e2e seed race; both were root-caused and fixed (6752075, 7a6348b) before this run.

The mapping is in `TRACE_MAP.md`.

## 6. Demo / UI snapshots
- Screenshots of the PHASE_05 views at 1440 / 1180 / 768 / 390 from the real-backend E2E: `reports/phase-05/step-7/screenshots/phase05-*` (24 PNG: tower, programs, scenario-whatif, schedule, calendar, machines), also in `step-5/` and `step-6/` (REV-0551 / REV-0552 fixed in 05.6).
- Fidelity (DEC-061, threshold 95.0 at every width, weights unchanged): `reports/phase-05/step-7/fidelity/BASELINE.md`:
  all 23 pages ≥ 95 % at all four widths; PHASE_05 pages: 03 96.9 / 97.0 / 96.5 / 96.2; 30 97.9 / 98.4 / 97.6 / 98.5;
  31 97.2 / 97.9 / 98.3 / 98.8; 32 96.9 / 97.1 / 97.4 / 97.6; 51 96.8 / 97.6 / 97.8 / 97.4 (1440 / 1180 / 768 / 390);
  lowest cell page 16 @768 95.0. Same picture in `step-5/fidelity/BASELINE.md` (reviewer re-run in `step-5/REVIEW.md`)
  and `step-6/fidelity/BASELINE.md`. Shots: `step-7/fidelity/shots/` (46 JPG, 23 pages × 1440 / 390).
- The employer's hands-on UAT is described in `reports/phase-05/UAT_HOWTO_FA.md` (to be added with `status.py test-add`
  after the 05.8 PASS).

## 7. Issues / decisions
- **Gate preconditions (open):**
  - **Full CI (§5a)** on one commit (DEC-083): done, 13/13 PASS on 7a6348b.
  - **Firm commitment:** no FIRM commitment is possible on real data until (1) the factory calendar values are entered
    and approved (DEC-013 / DEC-034; asked in chat 2026-12-21, answers pending), (2) the solver rule values are approved
    (DEC-088: objective order, time limit, freeze window, FastTrack cap), and (3) time standards are published, which
    needs the signed DEC-011 method sheet. Gate (e) is met as "unapproved data never makes a firm commitment"; a
    positive FIRM path is proven only at the DB guard level on synthetic data.
  - **Mockup sign-off of pages 3 / 30 / 31 / 32 / 51** (DEC-061; requested in `docs/discovery/PHASE_05_DISCOVERY.md` §8):
    no sign-off record in `docs/ui/MOCKUP_SIGNOFF.md` or the decision log.
  - Security checklist signatures (employer, auditor, IT); psycopg LGPL exception (auditor).
- **PROVISIONAL (DEC-068 default), employer to confirm or change:**
  - PHASE_05 start (2026-12-19 10:52 UTC).
  - DEC-084 … DEC-093 option (a), DEC-013 / DEC-014 / DEC-034 option (a), DEC-012 option (b) — card 2026-12-19 11:38 UTC,
    applied 13:42 UTC (`control/decisions/DEC-084_PHASE05_PACKET.md`).
  - REV-0538 (per-person capacity only for `resource.workforce.read` holders) and REV-0560 (an owner's audited discard of a
    dead letter clears `PLANNING_INPUT_LOST`, the repair need stays OPEN) — implemented in 05.7, logged 2026-12-21.
  - Engineering choices put to the employer in the step reviews (reversible): forecast lines of one version must not
    overlap (REV-0531 / REV-0535); scoped apply refused while out-of-scope commitments exist (REV-0532); aggregate `firm`
    = all matching orders (REV-0536); roster rules (no overlapping absences / shift assignments / same-class skills);
    05.3 §6 questions 1–4 (crew rule for elapsed time, calendar supersede, alternative operation groups, apply
    supersedes all commitments).
- **Closed by the approved / provisional options (refused explicitly, not gaps):** FastTrack approval (DEC-014,
  `RULE_NOT_APPROVED`); material requirements (DEC-015, PHASE_06); Level-A screening (no approved formula); SWU (DEC-012
  (b)); frozen-horizon rule (DEC-088 / N5-5, chip «تصویب نشده»); time-standard approve / publish (DEC-011).
- **Known gaps:**
  - `SHORT_DAY` calendar exceptions: reduced hours not specified → the day / shift is excluded
    (`CALENDAR_SHORT_DAY_UNSPECIFIED`).
  - Celery / Redis not wired (ADR-001 D4): the worker is `run_capacity_solves` + the ops script; the systemd units are
    templates IT must confirm on staging (Aio-Prog is Windows: the worker is run by hand / a scheduled task there).
  - No UI for the repair-need queue and input freshness (API only, 05.6); page 31 banner unchanged.
  - Page 33: the C-184 capacity section of `getChangeRequestImpact` is not built (page unchanged).
  - REV-0553: native `datetime-local` inputs show Gregorian dates with Latin digits (also earlier phases).
  - AT_RISK commitment status not computed; no heuristic fallback solver; tool / rack capacity not modelled
    (`TOOL_CAPACITY_NOT_MODELLED`, C-167); consumption reversal undecided (DEC-089, stale rows flagged only);
    `fasttrack_impact` has no route; skills must cover the whole horizon.
  - Per-user cap on queued capacity runs: proposed only (today: rate limit + one active run per scenario + bounds).
- **Open review items (P3):** REV-0526 (no more in-place migration edits once 0046–0050 reach a pilot DB), REV-0553,
  REV-0563 of 05.6 (package supersede "different route" tested by monkeypatch), REV-0540 (stray file outside the repo),
  REV-0501 / REV-0502 (log notes). No P0 / P1 open (P1 REV-0521, REV-0531 closed).
- **Carried to staging / production:** break-glass, TLS / CSP / encrypted backups, artifact signing, scheduler on staging,
  worker isolation, RPO / RTO.
- **Private sources:** PHASE_05 has no private-source golden. `PHASE_05_DECISION_INPUTS.md` §6 E–G (planning workbook,
  shift roster, machine list) would be read on Aio-Prog. PHASE_03 / PHASE_04 follow-ups are still owed on Aio-Prog:
  REV-0361 private golden, REV-0382 Edge measure of pages 10 / 12, PHASE_04 Gate (b) BOM / DXF golden, PHASE_04 UAT
  T-005 (no result yet).

## 8. Rollback
- **Before production data:** `python manage.py migrate platform_core 0045_phase04_integration` (round trips in
  `test_phase05_migrations.py`, `step-2/logs/10_db_roundtrip.log`, rehearsal I / J in `step-7/logs/ci/rollback/`), then
  revert the PHASE_05 commits. `ortools` is removed by reverting `requirements.txt` and re-running `tools/lock_runtime.py`.
- **Refusals by design (no silent delete):**
  - 0050 refused while a planning signal or repair need exists (`PHASE05_INTEGRATION_ROLLBACK_REFUSED`);
  - 0049 refused while a user holds `planning_manager`, `maintenance_officer` or `line_supervisor`
    (`PHASE05_MATRIX_ROLLBACK_REFUSED`);
  - 0048 refused while any PHASE_05 row or `capacity_solve` job run exists (`PHASE05_ROLLBACK_REFUSED`).
  The way back with PHASE_05 data is restore from backup (`docs/ops/ROLLBACK.md` §3e, `docs/ops/BACKUP_RESTORE.md` §10;
  rehearsal I / J).
- **05.8 only:** revert the report / docs commit (no code, no migration).

## 9. Review request
The 05.8 review covers this report, `PHASE_REPORT.json`, `TRACE_MAP.md`, `UAT_HOWTO_FA.md`, `GATE_PACKET_FA.md`,
`step-8/REPORT.md` and the CHANGELOG / ERD additions, and the full CI result once it is in `step-8/logs/`. Gate decision:
employer (never defaulted, DEC-068).

## 10. Next step (proposal only)
After the full CI result, the 05.8 review and the employer's Gate decision: PHASE_06, as the employer starts it.
