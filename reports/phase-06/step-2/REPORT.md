# PHASE_06 step 06.2 — Database (schema, guards, rollback guard, matrix v6.0)

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.2
COMMIT SHA: ba9fbb5 (rework 1; first 3d3ef04)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE after rework cycle 1 (REV-0611 / REV-0612 / REV-0613); verified by the orchestrator and reviewed: VERDICT PASS (R2), `reports/phase-06/step-2/REVIEW.md`
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Database layer for the material warehouse, material purchasing follow-up, Rahkaran snapshot and GAP (ERD §11,
`PHASE_06_DISCOVERY.md` §7 INV-06-01 … INV-06-14, STATE_TRANSITIONS §9). Prepared at DB level: WH-01 (snapshot only
from a validated Rahkaran batch, not by the uploader, never older than the accounted one), WH-02 (no negative stock,
no double reservation, under real concurrency), WH-03 (reservation → issue only against the reservation, holds
suspend), WH-04 (GAP falls only through confirmed receipt allocations), WH-05 (raw cells and formulas kept,
immutable). DEC-094 (= N6-1, permission matrix v6.0) was **APPROVED (a)** by the employer on 2026-12-22 06:40 UTC
and is seeded by migration 0054; every other PHASE_06 decision (DEC-015 / 016 / 017 / 033, DEC-095 … DEC-106) is
**OPEN**: the schema supports the recommended option of each packet; nothing else is decided here. Engine, API and
UI are 06.3 – 06.5.

## 2. Actual changes
- Models: `backend/platform_core/warehouse/` (`common.py` vocabulary + CHECK helpers, `models.py` 15 tables),
  `supply/material_models.py` (7 tables), `integration/phase06_models.py` (5 tables); registered in
  `platform_core/models.py`; `ruff.toml` DJ001 per-file ignores (as for PHASE_04 / 05).
- Migrations:
  - `0051_phase06_schema` — 27 tables in 27 CreateModel; every CHECK / UNIQUE / partial UNIQUE / index inside the
    CreateModel `options`; only the circular FK `importprofile.current_revision` is an AddField + AddIndex +
    AddConstraint (30 operations).
  - `0052_phase06_db_guards` — 22 `phase06_*` functions (fixed `search_path`), 128 triggers on PHASE_06 tables,
    view `supply_order_line_received_v`, `fk_` / `uq_` / `ix_` renaming via the 0040 helpers. Full reverse SQL.
  - `0053_phase06_rollback_guard` — **seeds nothing** (no location, unit factor, grade, supplier, quantity;
    `rahkaran_excel` source from 0006 re-used; no job type; the matrix is 0054). Reverse refused
    (`PHASE06_ROLLBACK_REFUSED`) while any PHASE_06 row exists.
  - `0054_dec094_matrix_v60` — permission matrix v6.0 (DEC-094 (a) APPROVED), same pattern as
    `0049_dec084_matrix_v50` (`ROLES`, `MATRIX_VERSION` 6.0, `PREVIOUS_VERSIONS`, `PERMISSIONS` with
    `decision_id` DEC-094, `GRANTS`, reversible `seed` / `unseed`, RunSQL widening the owner BA exception of the
    three role guard functions from 26 to 31 pairs, reverse = the 0049 guard bodies byte-identically):
    37 permissions (8 MFA + BA + SoD), five BUSINESS roles `warehouse_officer`, `warehouse_manager`, `qa_inspector`,
    `supply_manager`, `data_integration_officer` (ACTIVE 6.0, **no user assigned**, DEC-003), re-used roles
    `owner_admin`, `management_viewer`, `planning_officer`, `production_manager`, `commercial_manager` (5.0 → 6.0)
    and `supply_officer` (4.0 → 6.0). 130 grants = the §14 cells minus `WITHHELD` (§7). Reverse refused
    (`PHASE06_MATRIX_ROLLBACK_REFUSED`) while a user holds a v6.0 role.
- Code: `engine/events.py` SCHEMA_MIGRATION_HEAD = 0054 (+ golden `event_catalogue.golden.json`); new
  `devtools/phase06_factories.py` (synthetic builders, T0 = 2030-04-01 UTC; a TEST-ONLY released technical package
  builder; `ensure_phase06_catalogue` re-creates matrix v6.0 after a transactional flush, also called from
  `engine_fixtures.ensure_catalogue`); `authz/policy.py` `OWNER_BA_ACTIONS` + the five PHASE_06 owner decisions
  (31, = the DB guard list).
- Tests: new `test_phase06_schema.py` (24), `test_phase06_db_races.py` (8, real concurrent transactions),
  `test_phase06_migrations.py` (3), `test_phase06_matrix.py` (8: permissions = planned PHASE_06 permissions with the
  same MFA flag, BA ⇒ MFA + SoD, WITHHELD = permissions whose every operation is blocked by a non-APPROVED decision,
  SoD pairs on §14 cells and grants, DB rows = seed constants, no assignment, owner BA = policy list and guard SQL,
  frozen ACTIVE roles, reverse of 0054 restores v5.0 + guard bodies, reverse refused while a v6.0 role is held);
  `test_schema.py` expects the PHASE_06 tables; leaf / head / catalogue expectations in
  `test_phase03_migrations.py`, `test_phase04_migrations.py`, `test_phase05_migrations.py` (new helper
  `without_v60`), `test_phase06_migrations.py`; matrix-v6.0 role / version / owner-BA expectations in
  `test_phase01_schema.py`, `test_phase01_step5_backend.py`, `test_phase01_authz_engine.py`,
  `test_phase01_step7_dec056_v13.py`, `test_api_phase02_integration_access.py`, `test_phase02_schema.py`,
  `test_phase02_step7_privacy.py`, `test_phase03_step7_privacy.py` (`expected_matrix_versions`),
  `test_phase03_schema.py` (31 owner pairs), `test_phase04_schema.py`, `test_phase05_schema.py`;
  `test_phase06_schema.py` seed test now asserts the v6.0 rows exist and no v6.0 role is held.
- 06.1 review P3: REV-0602 — `test_api_phase05_contract.py` asserts that the operations no longer PROVISIONAL
  (approveCalendarRevision, applyScenarioRun, applyForecastConsumption, createWorkforceMember, proposeMemberSkill,
  approveMemberSkill, recordPlannedAbsence) carry `x-aleekhan-decided-by` with the expected DEC ids; REV-0604 —
  rationale paragraph in `docs/discovery/PHASE_06_DISCOVERY.md` §10 (why moveStock / applyQualityHold /
  releaseReservation / cancelSeparation are not blocked by DEC-015; no location may go negative on a move).
- Ops: `ops/db/grants.sql` PHASE_06 section (REVOKE DELETE on 19 tables; UPDATE + DELETE on 8 append-only);
  `ops/db/roles_check.sh` PHASE_06 section, exclusion of the PHASE_06 `supply_*` tables from the PHASE_03 count and
  four 0054 probes (withheld receipt grant and QA-release grant to a warehouse role refused by
  `ck_role_permission_draft_only`, permission flags not updatable by the app role, 37 v6.0 rows / 0 assignments);
  `backend/scripts/db_roundtrip.sh` (`phase06_%` family, rollback-to-0050 check).
- Docs: `docs/db/ERD.md` §11 (+ 0054 row), `CHANGELOG.md` 06.2, `docs/security/PERMISSION_MATRIX_DRAFT.md` §14
  status **APPROVED v6.0** (withheld cells and QA SoD made explicit); `ruff.toml` RUF001 ignore for 0054 (Persian
  descriptions, as 0049).

## 3. Data integrity (DB guards)
| Guard | Kind | Proves |
|---|---|---|
| `phase06_ledger_post` (lot FOR SHARE, FOR UPDATE for a REVERSAL; balances FOR UPDATE ordered by location) | trigger | INV-06-01/02/03, WH-02: `NEGATIVE_STOCK_REFUSED`, `RESERVED_STOCK_NOT_FREE`, `ISSUE_EXCEEDS_RESERVATION`, reversal mirror, `RECEIPT_ALLOCATED_TO_GAP` (REV-0611) |
| `ck_warehouse_lot_balance_*` on_hand >= 0, reserved >= 0, reserved <= on_hand | CHECK | last line under the trigger |
| `phase06_balance_guard` | trigger | balances written only from the ledger / reservation triggers (trigger depth), never deleted |
| `phase06_reservation_guard` | trigger | WH-02/03: `RESERVATION_EXCEEDS_REQUIREMENT`, `RESERVATION_EXCEEDS_FREE_STOCK`, `LOT_ON_QUALITY_HOLD`, issued only by ISSUE |
| `phase06_hold_guard` / `phase06_lot_guard` | trigger | a hold suspends reservations; RELEASED again only without an ACTIVE hold |
| `phase06_separation_guard` | trigger | separation only on a RELEASED package of the serial's style revision, BOM = its released BOM revision; one OPEN per serial (partial UNIQUE) |
| `phase06_gap_guard` / `phase06_gap_allocation_guard` | trigger | WH-04: `qty_open` falls only through allocations of a non-reversed RECEIPT of the same material; the lot lock is taken before the "not reversed" check, so allocation and reversal of one receipt entry serialise (REV-0611) |
| `phase06_snapshot_guard` / `_line_guard` / `phase06_source_cell_guard` | trigger | WH-01 / WH-05: rahkaran_excel only, VALIDATED / APPLIED batch, not the uploader, `SNAPSHOT_OLDER_THAN_CURRENT`, raw cells immutable |
| append-only (8 tables), no-delete (19 tables), terminal / immutable / lifecycle / frozen / open-children | generic triggers | history is evidence |
| no new 14-digit column: serial / material / BOM are FKs to the existing `varchar(14)` + regex tables; every code / number / reference is text; location code and cell ref regex CHECKs | CHECK + schema test | R01 |
| no price / tax / cost column (DEC-103 proposal) | schema test | — |

## 4. Verification (logs in `reports/phase-06/step-2/logs/`, PG 16 local, DEC-083 related tests only)
Re-run on 2026-12-22 after adding 0054 (machine `cloud-vm`); every log below is from that run except row 8.
| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | `ruff check .` + `ruff format --check .` (backend) | PASS (464 files) | `01_ruff.log` |
| 2 | `mypy .` (backend) | PASS (464 files) | `02_mypy.log` |
| 3 | `manage.py makemigrations --check --dry-run` + `manage.py check` | PASS (No changes detected) | `03_makemigrations_check.log` |
| 4 | pytest related set (fresh `--create-db`, 28 files) | PASS: **4614 passed, 0 failed** (50 min) | `04_pytest_related.log` |
| 5 | SoD mutation: `warehouse.receipt.post` cell += supply_officer, qa_inspector | FAIL as expected (MATRIX case), PASS after restore (file byte-identical) | `06_mutation_sod.log` |
| 6 | fresh DB head (0054) → 0050 → head, pg_dump + catalogue diff | PASS: schema diff 0 lines, catalogue (permissions / roles / grants, 881 rows) diff 0 lines | `08_migrate_0050_roundtrip.log` |
| 7 | `ops/db/roles_check.sh` | PASS: **279 passed, 0 failed** (275 + 4 new 0054 probes) | `09_roles_check.log` |
| 8 | `backend/scripts/db_roundtrip.sh` (up → zero → up, rollbacks to 0050 / 0045 / 0043 / 0041 / 0029 / 0006) | PASS: ROUNDTRIP OK, schema diff EMPTY (36971 lines compared) | `10_db_roundtrip.log`, `roundtrip/schema_diff.txt`, `roundtrip/schema_sha256.txt` |
| 9 | REV-0602 mutation | from the first 06.2 run (not re-run; 0054 does not touch it) | `05_mutation_rev0602.log` |

### 4.1 Results
- `04_pytest_related.log`: **4614 passed, 0 failed**. Per-file counts (`--collect-only`, at the top of the log):
  `test_phase06_matrix.py` 8, `test_phase06_schema.py` 24, `test_phase06_db_races.py` 8,
  `test_phase06_migrations.py` 3, `test_schema.py` 5, `test_phase03_migrations.py` 5, `test_phase04_migrations.py` 9,
  `test_phase05_migrations.py` 5, privacy `test_phase01/02/03/04/05_step7_privacy.py` 24 / 24 / 28 / 23 / 28,
  `test_phase04_privacy_grid.py` 26, `test_api_contract_planned_phase06.py` 13, `test_api_phase05_contract.py` 188,
  `test_integration_events.py` 17, authz `test_phase01_authz_engine.py` 18, `test_authz_request_cache.py` 8,
  `test_authz_route_parity.py` 3933, and the edited expectation files `test_phase01_schema.py` 31,
  `test_phase01_step5_backend.py` 11, `test_phase01_step7_dec056_v13.py` 8,
  `test_api_phase02_integration_access.py` 11, `test_phase02_schema.py` 55, `test_phase03_schema.py` 32,
  `test_phase04_schema.py` 33, `test_phase05_schema.py` 36.
- `08_migrate_0050_roundtrip.log`: at head 37 v6.0 permissions, 5 v6.0 roles, 130 grants, 0 assignments, re-used roles
  6.0; at 0050: PHASE_06 tables 0, `phase06%` functions 0, v6.0 permissions / roles 0, re-used roles back to
  5.0 (supply_officer 4.0), owner guards without PHASE_06 actions; head again: schema and catalogue identical.
- `09_roles_check.log`: passed=279 failed=0.
- `10_db_roundtrip.log`: ROUNDTRIP OK; after rollback to 0050 PHASE_06 tables / functions / view 0 (dumps not kept,
  hashes in `roundtrip/schema_sha256.txt`).
- `03_makemigrations_check.log` contains a RuntimeWarning that the dev DB `aleekhan_dev` does not exist (history
  consistency check only); the result is "No changes detected".

- After the pytest / round-trip runs only docstrings changed (`warehouse/models.py`, `integration/phase06_models.py`,
  the docstrings of 0051 / 0053: "DEC-094 open" wording); rows 1 – 3 were re-run after those edits.

Not run (DEC-083): full unit suite, e2e / Playwright (no UI in 06.2), golden tests from factory files (no
`ALEEKHAN_PRIVATE_DIR` on this machine).

## 5. Security evidence
- Matrix v6.0 seeded with **no user assigned** (DEC-003): every PHASE_06 action stays denied until the owner assigns
  a role (`test_phase06_matrix.py`, `08_migrate_0050_roundtrip.log`, `09_roles_check.log`).
- Separation of duty pinned on the §14 cells and the DB grants: Supply roles hold no receipt / move / issue /
  opening posting; Warehouse roles hold no QA release or lot grade; no role holds receipt posting and QA release;
  supply_manager approves requisitions and does not create them; data_integration_officer holds no business
  approval; owner neither posts stock nor releases / grades (`test_phase06_matrix.py`, mutation `06_mutation_sod.log`).
- Every BA permission is MFA + SoD (DB CHECK `ck_permission_ba_is_sod_and_mfa`); the MFA set equals the 8 of the
  planned contract (`test_api_contract_planned_phase06.py::MFA_PERMISSIONS`).
- Only `owner_admin` among TECHNICAL roles may hold a PHASE_06 approval (31-pair exception; other TECHNICAL role
  refused); ACTIVE roles are frozen (`ck_role_permission_draft_only`), also for the app role (`roles_check.sh`).
- App role: no DELETE on 19 PHASE_06 tables, no UPDATE / DELETE on 8 append-only tables, no TRUNCATE of the ledger,
  no trigger disable / guard replace, no update of permission flags (`09_roles_check.log`).
- No private source read; fixtures synthetic; logs redacted with `tools/redact_paths.py --in-place`.

## 6. Decisions
- DEC-094 (= N6-1) **APPROVED (a)** 2026-12-22 06:40 UTC → seeded by 0054.
- OPEN: DEC-015, DEC-016, DEC-017, DEC-033, DEC-095 … DEC-106. The schema follows the recommended option of
  `control/decisions/DEC-094_PHASE06_PACKET.md`.
- **PROVISIONAL engineering choices of this step (confirm at the PHASE_06 Gate; REV-0612 / REV-0613; aligned with
  `control/decisions/DECISION_LOG.md`).** Reverse / change = a new migration (re-created `phase06_*` function or a new
  matrix version); no data change needed. Full table: `docs/discovery/PHASE_06_DISCOVERY.md` §4.1.
  1. Matrix v6.0 (0054): five WITHHELD grants (`warehouse.receipt.post`, `warehouse.issue.post`,
     `warehouse.opening.post`, `qa.material_hold.release`, `supply.requirement.run`; every operation blocked by
     DEC-015 / DEC-017) — already in DECISION_LOG.
  2. Matrix v6.0 (0054): `qa.material_hold.release` / `qa.material_grade.set` carry MFA + BA + four-eyes (SoD), the
     stricter reading of §14 — already in DECISION_LOG.
  3. DEC-016 (snapshot policy, OPEN): `ck_warehouse_source_snapshot_not_older` (`SNAPSHOT_OLDER_THAN_CURRENT`;
     contradicts option (b) "the last file always wins"), `ck_warehouse_source_snapshot_accounted_not_uploader`
     (maker ≠ checker, option (c); option (a) needs accounting by a system actor),
     `ck_warehouse_source_snapshot_superseded_by_newer`, `ck_warehouse_source_snapshot_batch_validated`,
     `ck_integration_reconciliation_snapshot_accounted`.
  4. DEC-102 / DEC-095 (counts / opening, OPEN): `ck_warehouse_cycle_count_approver_not_counter` (approver ≠ counter),
     `ck_warehouse_stock_ledger_count_approved` (COUNT / OPENING entries only from an APPROVED count),
     `ck_warehouse_stock_ledger_snapshot_accounted` (an OPENING from a snapshot names an ACCOUNTED one).
  5. DEC-098 (GAP, OPEN): `ck_warehouse_stock_ledger_reversal_allocated_receipt` (`RECEIPT_ALLOCATED_TO_GAP`,
     REV-0611): the safe blocked behaviour; re-opening a GAP on reversal is not built.
  6. DEC-104 (purchasing, OPEN): `ck_supply_order_line_requisition_approved`.
  7. Engineering: an ISSUE is corrected by a RETURN, never by a REVERSAL (`ck_warehouse_stock_ledger_reversal_kind`).
  - Not pinned: lot initial state (QUARANTINE or RELEASED both allowed until DEC-099).
  - Not PROVISIONAL (handoff P0 acceptance): WH-04 `GAP_UNCONFIRMED_RECEIPT` / close only at zero, WH-02 / Gate (c),
    WH-03, WH-05, WH-01 one accounted snapshot per batch.

## 7. Risks / open
- **Withheld grants (needs orchestrator confirmation).** The brief said "grants only for permissions whose operations
  are not blocked by other OPEN decisions — follow 0049". 0049 actually granted its BLOCKED rows (e.g.
  `planning.schedule.apply`, BLOCKED DEC-013; `planning.fasttrack.approve`, BLOCKED DEC-014) and left the refusal to
  the engine. 0054 follows the explicit instruction at permission level: the 5 permissions whose **every** planned
  operation is blocked (`x-aleekhan-blocked-by`, DEC-015 / DEC-017) are catalogue rows granted to nobody
  (`WITHHELD`): `warehouse.receipt.post`, `warehouse.issue.post`, `warehouse.opening.post`,
  `qa.material_hold.release`, `supply.requirement.run`; permissions with at least one unblocked operation are granted
  (their blocked operations must answer `RULE_NOT_APPROVED` in 06.3). PENDING proposals (N6-x = DEC-095 … 106) are
  not treated as blocking (as 0049 treated PENDING N5-x). Granting the withheld cells later = a new matrix version
  (v6.1) once DEC-015 / DEC-017 close; switching to the pure 0049 behaviour = `WITHHELD = {}` in 0054 before commit.
- **QA rows MFA + BA + SoD.** §14 lists `qa.material_hold.release` / `qa.material_grade.set` as "MFA, BA" only; the
  DB CHECK `ck_permission_ba_is_sod_and_mfa` forbids BA without SoD, so both carry SoD (stricter). The 06.3 engine
  must name the "maker" (release: the hold applier; grade: open with N6-3). Alternative would be MFA only (no BA).
- Owner column of `qa.material_hold.release` stays empty (§14 open question to the employer).
- Grade / owner / expiry eligibility, FIFO / FEFO, conversion factors, GAP policy, snapshot cut-off: 06.3 engine
  (DEC-015 / 016 / 017 / 033 / 095 … 106).
- An ISSUE is corrected by a RETURN entry, a REVERSAL of an ISSUE is refused; REMNANT_SPLIT is two entries.
- Lot initial state: QUARANTINE or RELEASED both allowed until DEC-099.
- The PROVISIONAL guards of §6 must appear in the PHASE_06 Gate packet (REV-0612); the orchestrator records them in
  DECISION_LOG (implementer does not edit `control/`).
- REV-0611 lock design relies on READ COMMITTED (the project default): after waiting on the lot row each later
  statement takes a new snapshot. Under REPEATABLE READ / SERIALIZABLE a session would instead have to retry on a
  serialization failure; no PHASE_06 code path uses a higher isolation level (06.3 must keep it so or retry).
- A REVERSAL now takes the lot row `FOR UPDATE` (other postings `FOR SHARE`): reversals of one lot serialise with each
  other and with allocations of its receipt; ordinary receipts / moves / issues are unaffected (they still share the
  lot row and serialise on the balance rows).
- PHASE_06 audit / outbox event types not yet in the catalogue (06.3); audit / outbox tables are re-used unchanged.
- Requirement rows are append-only but "insert only inside the run's transaction" is not enforced in the DB.

## 8. Rollback
`python manage.py migrate platform_core 0050_phase05_integration` (0054 refused while a user holds a v6.0 role,
0053 refused while PHASE_06 data exists), then revert the step commit. `migrate platform_core
0053_phase06_rollback_guard` removes only matrix v6.0. Proven by `test_phase06_migrations.py`, `test_phase06_matrix.py` and `db_roundtrip.sh`.

## 9. Rework cycle 1 (review R1 = `REVIEW.md`, VERDICT REWORK)
| Issue | Fix | Evidence |
|---|---|---|
| REV-0611 [P1] reversal of a GAP-allocated receipt; TOCTOU in the allocation guard | `0052_phase06_db_guards.py` **edited in place** (0051 – 0054 not yet on main / released; no 0055): `phase06_ledger_post` locks the lot `FOR UPDATE` for a REVERSAL (before reading the original) and refuses the reversal of a RECEIPT entry with any `warehouse_gap_receipt_allocation` (`ck_warehouse_stock_ledger_reversal_allocated_receipt: RECEIPT_ALLOCATED_TO_GAP`); `phase06_gap_allocation_guard` locks the receipt entry's lot `FOR UPDATE` BEFORE the "not reversed" check. No GAP re-open logic (DEC-098). | tests `test_phase06_schema.py::test_rev0611_receipt_allocated_to_a_gap_is_never_reversed_and_the_gap_stays_unchanged`, `test_phase06_db_races.py::test_rev0611_allocation_first_then_reversal_of_the_receipt_waits_and_is_refused`, `::test_rev0611_reversal_first_then_allocation_of_the_receipt_waits_and_is_refused`; mutation `logs/19_mutation_rev0611.log`: old 0052 → 3 failed; mutant B (only the lock moved back after the check) → the reversal-first race test fails; fixed → 3 passed |
| REV-0612 [P2] guards pinning an option of an OPEN decision | guards kept; listed as PROVISIONAL in §6 above and in `docs/discovery/PHASE_06_DISCOVERY.md` §4.1; ERD §11.2 updated; DECISION_LOG entry text handed to the orchestrator | doc only |
| REV-0613 [P3] §6 said "nothing PROVISIONAL" | §6 aligned with DECISION_LOG (withheld grants, QA BA + four-eyes) | doc only |

Rework verification (machine `cloud-vm`, PG 16 local, DEC-083 related tests only):
| # | Command | Outcome | Log |
|---|---|---|---|
| R1 | `ruff check .` + `ruff format --check .` (backend) | PASS (464 files) | `12_ruff_rw1.log` |
| R2 | `mypy .` | PASS (464 files) | `13_mypy_rw1.log` |
| R3 | `makemigrations --check --dry-run` | No changes detected (RuntimeWarning: dev DB absent) | `14_makemigrations_rw1.log` |
| R4 | pytest `--create-db` `test_phase06_schema.py`, `test_phase06_db_races.py`, `test_phase06_migrations.py`, `test_phase06_matrix.py`, `test_api_contract_planned_phase06.py` | **59 passed** | `15_pytest_phase06_rw1.log` |
| R5 | fresh DB head → `migrate platform_core 0050` → head, `pg_dump -s` A / B | PASS: 0051 – 0054 unapplied / re-applied, `phase06%` functions 0 at 0050, schema diff 0 lines (36 987 lines), new guard present at head | `16_migrate_0050_roundtrip_rw1.log` |
| R6 | `ops/db/roles_check.sh` | PASS: passed=279 failed=0 | `17_roles_check_rw1.log`, `roles_check_rw1/roles_check.json` |
| R7 | `backend/scripts/db_roundtrip.sh` (up → zero → partial rollbacks → up) | PASS: ROUNDTRIP OK, schema diff EMPTY (36 987 lines compared) | `18_db_roundtrip_rw1.log`, `roundtrip_rw1/schema_diff.txt` (0 bytes), `roundtrip_rw1/schema_sha256.txt` |
| R8 | REV-0611 mutation (old guard / mutant B / fixed) | old: 3 failed; mutant B: 1 failed, 2 passed; fixed: 3 passed | `19_mutation_rev0611.log` |

Not re-run: the 28-file related set of §4 (4614 passed, before the rework); the rework touches only two `phase06_*`
functions of 0052, whose tests are all in R4.
