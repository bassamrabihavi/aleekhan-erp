# PHASE_05 step 05.2 — Database (schema, guards, seed, matrix v5.0)

```
PROJECT: Aleekhan
PHASE: PHASE_05
STEP: 05.2
COMMIT SHA: 8b3beb5 (not committed by the implementer)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (pending orchestrator verification and review)
TIME OF REPORT (UTC): 2026-12-19
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Database layer for planning and finite capacity (ERD §10, DATA_TABLE INV-05-01 … INV-05-20, STATE_TRANSITIONS §8).
Prepared at DB level: PLAN-02 / Gate (a) no person / machine overlap inside one committed schedule version (btree_gist
exclusion), Gate (b) a schedule version only from an APPROVED, SUCCEEDED, committable run with APPROVED calendars
(DEC-013), Gate (c) transfers (DEC-091), Gate (d) WHAT_IF output never committed (INV-05-03), Gate (e) FIRM
commitment guard (DEC-085), PLAN-04 FastTrack (one open request per serial, donor-impact run, maker ≠ checker),
TC14 solver status / stop reason (TIME_LIMIT, CANCELLED), INV-05-01 forecast consumption never exceeds the forecast.
Engine, API and UI are 05.3 – 05.5.

## 2. Actual changes
- Modules: `backend/platform_core/{planning,resources,workforce,maintenance}/` (`planning/common.py` vocabulary +
  CHECK helpers; models), registered in `platform_core/models.py`.
- Migrations:
  - `0046_phase05_schema` — 33 tables, 33 CreateModel; every CHECK / UNIQUE / partial UNIQUE / index inside the
    CreateModel `options` (no separate AddIndex / AddConstraint); only the two circular FKs
    (`capacityscenario.base_schedule_version`, `scenariorun.applied_schedule_version`) are AddFields followed by
    their index + CHECK (39 operations total).
  - `0047_phase05_db_guards` — 24 `phase05_*` functions (fixed `search_path`), 147 triggers on PHASE_05 tables,
    6 exclusion constraints, view `planning_demand_v`, `fk_` / `uq_` / `ix_` renaming via the 0040 helpers.
  - `0048_phase05_seed_catalogue` — job type `capacity_solve` only (cancellable, DEC-088). Reverse refused
    (`PHASE05_ROLLBACK_REFUSED`) while any PHASE_05 row or `capacity_solve` job run exists.
  - `0049_dec084_matrix_v50` — matrix v5.0 (DEC-084 PROVISIONAL): 29 permissions, BUSINESS roles
    `planning_manager` / `maintenance_officer` / `line_supervisor` (DRAFT → ACTIVE, **no user assigned**, DEC-003),
    §13 grants, re-used roles owner_admin / management_viewer / planning_officer / production_manager /
    commercial_manager → 5.0; owner BA exception 19 → 26 pairs (+7 PHASE_05 approvals). Reverse refused
    (`PHASE05_MATRIX_ROLLBACK_REFUSED`) while a user holds a v5.0 role; reverse restores the 0042 guard bodies.
- Code: `authz/policy.py` OWNER_BA_ACTIONS +7; `engine/events.py` SCHEMA_MIGRATION_HEAD = 0049 (+ golden
  `event_catalogue.golden.json`); `devtools/engine_fixtures.py` calls `ensure_phase05_catalogue`; new
  `devtools/phase05_factories.py` (synthetic builders, T0 = 2030-03-01 UTC).
- Tests: new `test_phase05_schema.py` (35), `test_phase05_migrations.py` (3); matrix-version / owner-BA / leaf
  expectations updated in `test_phase01_schema.py`, `test_phase01_authz_engine.py`, `test_phase01_step5_backend.py`,
  `test_phase01_step7_dec056_v13.py`, `test_phase02_schema.py`, `test_phase03_schema.py`, `test_phase04_schema.py`,
  `test_api_phase02_integration_access.py`, `test_phase03_migrations.py`, `test_phase04_migrations.py`,
  `test_schema.py`.
- Ops: `ops/db/grants.sql` PHASE_05 section (REVOKE DELETE on 18 tables; UPDATE + DELETE on 4 append-only tables);
  `ops/db/roles_check.sh` PHASE_05 section (the PHASE_04 draft-only count is now limited to `engineering_*`);
  `backend/scripts/db_roundtrip.sh` (`phase05_%` family, rollback-to-0045 check).
- Docs: `docs/db/ERD.md` §10, `CHANGELOG.md` 05.2, `ruff.toml` per-file ignores (DJ001 / RUF001 as for PHASE_04).

## 3. Data integrity (DB guards)
| Guard | Kind | Proves |
|---|---|---|
| `ex_planning_committed_allocation_overlap` (version, kind, resource, tstzrange) | EXCLUDE gist | Gate (a) / PLAN-02 |
| `ex_planning_resource_allocation_overlap` (run, kind, resource) | EXCLUDE gist | no overlap inside a run |
| `ex_` approved calendar revision windows, approved skills, recorded absences, active shift assignments | EXCLUDE gist | DEC-013 / DEC-086 |
| `phase05_schedule_version_guard` (committable kind, SUCCEEDED + APPROVED run, same hash / status / gap / approver, all calendars APPROVED), `uq_planning_schedule_version_one_committed`, superseded ⇒ sealed | trigger / partial UNIQUE / CHECK | Gate (b), INV-05-04 |
| `ck_planning_scenario_run_applied_committable` + trigger `..._applied_own_version` | CHECK / trigger | Gate (d): WHAT_IF never applied |
| `phase05_commitment_guard` (FIRM only from an eligible run, PUBLISHED standards, RELEASED package), unverified constraints always include MATERIAL / QUALITY_HOLD / WIP_PROGRESS | trigger / CHECK | Gate (e), DEC-085 |
| `phase05_forecast_consumption_guard` (row lock, Σ ≤ forecast, same unit, product / style / customer match) + append-only | trigger | INV-05-01, DEC-089 |
| run: one active per scenario, idempotency key UNIQUE, solver status / stop reason CHECKs (OPTIMAL ⇔ COMPLETED, TIME_LIMIT needs gap, CANCELLED reason), approver ≠ scenario creator, allocations only while RUNNING | CHECK / partial UNIQUE / trigger | TC14, DEC-088 |
| FastTrack: one open per serial, serial = order line serial, approval needs a SUCCEEDED donor-impact run, decider ≠ requester | partial UNIQUE / trigger / CHECK | PLAN-04, DEC-014 |
| machines: approved slots by another user, not RETIRED while used by the COMMITTED version | CHECK / trigger | DEC-087 |
| no-delete (18 tables), append-only (4), terminal states immutable, lifecycle edges, draft-only / open-only children | triggers + grants | audit trail |

No SWU / salary / cost / national id / phone / address column (tested); roster keeps display label, optional user,
home line, crew only (DEC-086); absence has no reason column. Nothing real seeded: no shift time, headcount, machine,
calendar, skill or SWU value (tables empty after migrate, tested).

## 4. Verification (logs in `reports/phase-05/step-2/logs/`, PG 16 local, DEC-083 related tests only)
| Command | Outcome | Log |
|---|---|---|
| `ruff check .` / `ruff format --check .` (backend) | PASS (404 files) | `01_ruff.log` |
| `mypy .` (backend) | PASS, 404 files | `02_mypy.log` |
| `manage.py makemigrations --check --dry-run`, `manage.py check` | No changes / no issues | `03_makemigrations_check.log` |
| `pytest test_phase05_schema.py --create-db` | 35 passed | `04_test_phase05_schema.log` |
| `pytest test_phase05_migrations.py test_phase04_migrations.py test_phase03_migrations.py` | 16 passed, 1 failed (phase03 0038 test: expected grants lacked v5.0) → fixed, rerun 1 passed | `05_test_migrations.log`, `05b_…rerun.log` |
| `pytest` schema / matrix / contract set (test_schema, phase01-04 schema, authz engine, integration events, api_contract, planned, planned_phase05) | 229 passed (after updating two v5.0 version expectations; first run 2 failed) | `06_test_schema_matrix_contract.log` |
| `pytest` matrix consumers + phase01-04 API contracts + phase04 privacy | 922 passed, 1 failed (step5 owner-BA set lacked the 7 PHASE_05 pairs) → fixed, file rerun 11 passed | `07_…log`, `07b_…rerun.log` |
| `manage.py migrate` fresh → `migrate platform_core 0045` → `migrate` | 53.2 s / 27.1 s / 16.2 s; 0 PHASE_05 tables / functions / view after reverse; pg_dump diff 0 lines | `08_migrate_roundtrip.log` |
| `ops/db/roles_check.sh` | 222 passed, 0 failed (incl. PHASE_05 grants: 22 guarded tables) | `09_roles_check.log` |
| `backend/scripts/db_roundtrip.sh` (full zero rollback + 0045 / 0041 / 0029 partial rollbacks) | ROUNDTRIP OK, schema diff EMPTY (30611 lines) | `10_db_roundtrip.log` |

Not run (DEC-083): the full unit suite, e2e / Playwright (no UI in 05.2), golden tests (no private sources on this
machine).

## 5. Security evidence
App role: no DELETE on 18 PHASE_05 tables, no UPDATE / DELETE on the 4 append-only tables, cannot disable triggers,
drop the overlap exclusion or replace guard functions (`09_roles_check.log`). Matrix v5.0 approvals carry MFA + BA +
SoD; no user assigned to any new role (tested). No secret in code or logs.

## 6. Decisions
DEC-084 … DEC-093 (N5-1 … N5-10 option (a)), DEC-013 / DEC-014 / DEC-034 (a), DEC-012 (b): all **PROVISIONAL
(DEC-068 default)** 2026-12-19 13:42 UTC; the schema is reversible. Matrix v5.0 (0049) is seeded under PROVISIONAL
DEC-084 — a different employer answer means a new matrix migration.

## 7. Risks / open
- `planning_commitment.schedule_version` is NOT NULL (stricter than the nullable field in the draft OpenAPI).
- DB does not check: consumption period match, frozen-window carry-over (FROZEN_OPERATION_MOVED), transfer
  members on the donor line, TOOL / RACK resource existence — engine (05.3).
- `SHORT_DAY` calendar exception window semantics are not specified (stored with an optional shift only).
- Positive FIRM path needs a RELEASED package + PUBLISHED standard; covered by 05.3 engine tests.
- PHASE_05 audit / outbox event types are not in the event catalogue yet (05.3 / 05.6, as in 04.2).

## 8. Rollback
`manage.py migrate platform_core 0045_phase04_integration` (0049 refused while a v5.0 role is held; 0048 refused
while PHASE_05 data exists), then revert the step commit. Proven by `test_phase05_migrations.py`,
`08_migrate_roundtrip.log`, `10_db_roundtrip.log`.

## Rework 1 (REVIEW.md VERDICT REWORK; uncommitted implementer changes, SHA added by the orchestrator)
Logs: `reports/phase-05/step-2/logs/rework1/` (paths redacted with `tools/redact_paths.py`). PG 16 local, throw-away
DBs only. 0047 / 0046 edited in place (not on main / production yet); constraints stay inside the CreateModel options.

| REV | Fix | Evidence |
|---|---|---|
| REV-0521 [P1] | New `phase05_allocation_resource_check(table, kind, id, slot)` called by both allocation guards (`phase05_allocation_guard`, `phase05_committed_allocation_guard`): PERSON = roster entry; MACHINE = machine in service read `FOR SHARE` and `slot_no <= coalesce(slots_approved, 1)` else `ck_<table>_machine_slot_approved: MACHINE_SLOT_NOT_APPROVED` (C-179). `phase05_machine_guard` also refuses lowering / clearing `slots_approved` below a slot used by a future COMMITTED allocation (`ck_maintenance_machine_slots_cover_schedule`). Similar gap for other kinds closed: CHECK `ck_<table>_slot_machine_only` (`resource_kind = 'MACHINE' OR slot_no = 1`) replaces `ck_<table>_person_one_slot`, so a person, tool copy or rack place is always one unit (INV-05-05). Reverse SQL drops the new function; `roles_check.sh` probes that the app role cannot replace it. | `test_phase05_schema.py`: run allocations — slot 2 refused on NULL slots, accepted after a second user approves 2, overlap on slot 2 refused, slot 3 refused, PERSON / TOOL / RACK slot 2 refused; committed allocations — slot 2 refused, self-approval refused by the existing CHECK, slot 2 accepted after approval by another user, slot 3 refused, TOOL slot 2 refused, `slots_approved` 2 -> 1 and -> NULL refused. Former line 708 now approves the slots first. `03_pytest_phase05.log`: 40 passed, rc=0. |
| REV-0522 [P2] | The machine read in the allocation guard is `FOR SHARE` (above), so retire / slot change (row UPDATE) and allocation insert serialise under READ COMMITTED. Lock order documented in `docs/db/ERD.md` §10.1. | New `test_phase05_db_races.py` (transactional, two connections, proven wait via `pg_blocking_pids`): retire first -> insert waits and is refused (`..._resource_exists`), machine RETIRED, no allocation; allocation first -> retire waits and is refused (`ck_maintenance_machine_retire_unused`). Mutation check: with `FOR SHARE` removed both tests fail ("the second session did not wait"), `04_mutation_no_for_share.log` (2 failed, rc=1; file restored afterwards). |
| REV-0523 [P3] | `docs/security/PERMISSION_MATRIX_DRAFT.md` §13 title / status: DEC-084 (a) PROVISIONAL (DEC-068 default) 2026-12-19 13:42 UTC, seeded in 05.2 by `0049_dec084_matrix_v50`; the original 05.1 text follows. | doc diff |
| REV-0524 [P3] | Deferred to 05.3 (PHASE_05 audit / outbox event types + event catalogue golden), as the review allows. | — |

Also: `CHANGELOG.md` 05.2 rework line; 0047 module docstring item 7.

Commands (real outcomes):
- `ruff check . && ruff format --check . && mypy .` (backend) -> All checks passed / 405 files formatted / no issues in 405 files, rc=0 (`01_lint_type.log`).
- `manage.py makemigrations --check --dry-run` -> No changes detected, rc=0 (`02_makemigrations_check.log`).
- `pytest test_phase05_schema.py test_phase05_migrations.py test_phase05_db_races.py --create-db` -> 40 passed, rc=0 (`03_pytest_phase05.log`).
- `backend/scripts/db_roundtrip.sh` -> schema diff EMPTY, ROUNDTRIP OK, rc=0 (`05_db_roundtrip.log`).
- `ops/db/roles_check.sh` -> passed=223 failed=0, rc=0 (`06_roles_check.log`; +1 probe for the new function).
- Not run: full suite (DEC-083 related tests only); PHASE_01..04 schema tests were not re-run (no change outside PHASE_05 tables / functions).
