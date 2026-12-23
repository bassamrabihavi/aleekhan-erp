# PHASE_09 step 09.2 — Database, part A (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_09 (NOT formally started)
STEP: 09.2, part A only
COMMIT SHA: 528aef7 (first version dbc940b, rework 3147ab4) (base 5640843)
BRANCH/PR: claude/project-thread-3syo2e
STATUS: PARTIAL by design - the five tables that need PHASE_02 only
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and limits
Database layer of finished goods locations, sales documents and shipment plans. Touched at DB level: FG-01 (one document of 10 for shipments
of 3 and 7), FG-02 (a document exists once and never posts stock), INV-09-06, INV-09-05 as far as plans go.
- **Work-ahead.** A PASS of this step is no phase start. `control/PROJECT_STATUS.json`, the lock and the shared registers were not touched.
- **Not built (part B):** receipt, discrepancy, ledger, balance, count, pick, delivery proof, return, closeout. They wait for the QC release
  record of PHASE_08.
- **Fails closed:** the database refuses PICKED and every later state (`ck_dispatch_shipment_pick_not_provable`).
- Nothing is seeded. Migration names are temporary (`PHASE_09_INTEGRATION_NOTES.md` §2).

## 2. Actual changes
- Models: `backend/platform_core/dispatch/models.py`, registered in `platform_core/models.py`.
- Migrations: `0900_phase09_dispatch_core` (5 CreateModel), `0901_phase09_dispatch_core_guards` (11 `phase09_*` functions, 30 triggers, FK
  names), `0902_phase09_dispatch_core_rollback_guard` (reverse refused, `PHASE09_ROLLBACK_REFUSED`, while a row exists).
- Tests: `phase09_names.py` (all migration names), `test_phase09_schema.py` (36), `test_phase09_db_races.py` (9),
  `test_phase09_migrations.py` (3); factories `devtools/phase09_factories.py`.
- Existing files: `engine/events.py` and `event_catalogue.golden.json` (migration head); head / table expectations in `test_schema.py`,
  `test_phase03/04/05/06_migrations.py`, `test_phase06_matrix.py`; `ops/db/grants.sql`, `ops/db/roles_check.sh`,
  `backend/scripts/db_roundtrip.sh`, `ruff.toml`.
- New: `docs/discovery/PHASE_09_INTEGRATION_NOTES.md`.

## 3. Data integrity
| Table | Key constraints |
|---|---|
| `fg_location` | UNIQUE(code); code and kind immutable; ACTIVE → RETIRED |
| `dispatch_sales_document` | UNIQUE(fiscal_year, document_no) except CANCELLED; number must be in normalised form; matched_by ≠ entered_by; only the author corrects it, only while ENTERED; MATCHED only through a shipment; not cancelled while a live shipment uses it |
| `dispatch_sales_document_line` | UNIQUE(document, line_no); qty > 0; 0 ≤ drawn ≤ qty; drawn = exact sum of live matched lines, any other value refused; serial's customer = document's customer |
| `dispatch_shipment` | UNIQUE(shipment_no); edges = `SHIPMENT_MACHINE` (test); reason for cancel and reopen; terminal states stay |
| `dispatch_shipment_line` | UNIQUE(shipment, line_no); qty > 0; received + refused + lost ≤ qty; written only in DRAFT; serial, order line and customer agree; Σ of not cancelled lines of a serial ≤ ordered quantity |

Match: at least one line; each names a document line of the same serial and customer with enough left; the matcher did not enter the document
and is the person of the statement. Locks: shipment → order lines → documents → document lines, each kind in id order.
No hard delete of locations, documents or shipments. No audit or outbox event types here (09.3), as in 06.2 and 08.2.

## 4. Verification (`reports/phase-09/step-2/logs/`, PostgreSQL 16.16 local, related tests only, DEC-083)
| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | `ruff check .`, `ruff format --check .` | PASS, 815 files | `01_ruff.log` |
| 2 | `mypy .` | PASS, 514 files | `02_mypy.log` |
| 3 | `makemigrations --check --dry-run`, `check` | PASS, no changes | `03_makemigrations_check.log` |
| 4 | `tools/secret_scan.py` | PASS, 0 findings | `04_secret_scan.log` |
| 5 | pytest: new schema, race and migration tests, both PHASE_09 pure / contract files | PASS, 96 passed | `05_pytest_phase09.log` |
| 6 | pytest: `test_schema`, `test_integration_events` | first run 21 passed, **1 failed** (§5); `test_schema` after the fix: 5 passed | `06a_…first_run.log`, `06b_…rerun.log` |
| 7 | pytest: PHASE_03 – 06 migration tests, PHASE_06 matrix | PASS, 5 + 9 + 22 = 36 passed | `07a_`, `07b_`, `07c_pytest_migrations_*.log` |
| 8 | head → 0059 → head | PASS: equal to a fresh 0059 schema, 0 lines; head equal, 0 of 38640 lines | `08_migrate_roundtrip.log` |
| 9 | `ops/db/roles_check.sh` | **287 passed, 2 failed**: both are PHASE_06 (§5); all PHASE_09 probes passed | `09_roles_check.log` |
| 10 | `backend/scripts/db_roundtrip.sh` | PASS, ROUNDTRIP OK, schema diff empty | `10_db_roundtrip.log`, `roundtrip/` |
| 11 | mutation: each of the 30 triggers dropped, row locks removed in 6 places | PASS, 36 of 36 detected | `11_mutation.log` |
| 14 | the unchanged base commit: `test_schema`, `roles_check.sh` | the same 1 + 2 failures without this step | `14_base_commit_same_failures.log` |

After runs 8 and 11 only test files changed (type corrections, no assertion).
Row 11: removing the order-line and document-line locks of the match together is detected, but by the order-line test. The document-line
lock alone is a second safety: every match of one document line already waits for the same order line.
Not run: full suite, frontend, Playwright (no UI), golden tests (no factory file is used here).

## 5. Failures that were there before this step (PHASE_06 / 06.6)
Migration 0058 added `warehouse_input_signal` and `warehouse_input_need`, but three places were not updated:
1. `test_schema.py` did not expect them. **Fixed here** (two lines), because this step changes the same list.
2. `ops/db/grants.sql` leaves the app role DELETE (and UPDATE on the append-only table) on both. The triggers still refuse it.
3. The lists of `ops/db/roles_check.sh` do not name them.

Points 2 and 3 are **not** fixed: they are rights of PHASE_06, whose security step 06.7 is running. `roles_check.sh` stays red until then.

## 6. Security evidence
- App role: no DELETE on three tables, cannot disable a trigger, replace the part A stop, drop the quantity CHECK or truncate; the path
  document → two matches → reopen → cancel runs as that role (`09_roles_check.log`).
- No permission is seeded and no operation is routed: nobody can use these tables through the platform.
- No price, address, telephone or receiver column (test). Synthetic data only; logs pass through `tools/redact_paths.py`.

## 7. Strict readings and deviations from the discovery text
1. Drafts count: all not cancelled plans of a serial together stay within the ordered quantity. §7.1 compares only the lines of one shipment.
2. Only the author corrects an ENTERED document. Else somebody could change it and then match it.
3. A document stays MATCHED and frozen after its shipments are reopened or cancelled.
4. CONFLICT ends only in CANCELLED; the discovery does not say how a conflict is resolved.
5. A retired location does not come back, although the contract accepts ACTIVE.
6. A cancelled order line is neither planned nor matched.
7. Columns added to §5: `cancel_reason` (document, shipment), `reopen_reason`, `document_matched_by/at` (shipment). The document keeps only its
   first matcher, so each shipment names its own.
8. `document_line_id` is set in the transaction of the match and cleared by the way back. A DRAFT that names one is refused at COMMIT.

## 8. Risks and open questions
- Solved by the orchestrator after the handover: a cancelled document frees its number (partial UNIQUE, tested).
- PHASE_02 may reduce or cancel an order line that a shipment uses (C9-8). The next match refuses it; an existing match stays until part B.
- The database knows only the person a statement names, and only the form of `document_no`, not that it came from the raw text.
- What part B must add: `PHASE_09_INTEGRATION_NOTES.md` §6.
- PHASE_07 and PHASE_08 also add migrations after their PHASE_06 base: re-point 0900 at the merge.

## 9. Rollback
`python manage.py migrate platform_core 0059_phase06_profile_revision_decision_guard` (refused while a row exists), then revert the commit.

## 10. Rework after review round 1 (advisory PASS at dbc940b)
| Issue | Done |
|---|---|
| REV-0941 | a sales document line is never deleted (trigger and grants); its author corrects it, or the document is cancelled and entered again |
| REV-0942 | plans and shipment transitions are refused in any isolation level but READ COMMITTED (tested for the other two) |
| REV-0943 | `DocumentKey` maps the Arabic kaf / yeh to the Persian ones and changes only a-z; the CHECK refuses the same characters |
| REV-0944 | the freed number of a CANCELLED document is written into INV-09-06 as our default, with a warning to the user |
| REV-0945 | the logs of §11 replace the failed and partial ones |
| REV-0946 | every row names its creator and an UPDATE without a person is refused (`ck_…_creator_named`, `ck_…_actor_named`) |
| REV-0947 (round 2) | both document guards refuse any other isolation level too |
| REV-0948 | an UPDATE that omits `updated_by` keeps the old person: rule for the 09.3 engine, integration notes §7 |
| REV-0949 | INV-09-06 corrected |

## 11. Final checks by the orchestrator (2026-12-23, code of 528aef7 unless noted; they replace the results of §5)
| Check | Outcome | Log |
|---|---|---|
| ruff, format, mypy (514 files), `makemigrations --check`, secret scan | PASS | `26_orch_static.log` |
| PHASE_09 tests | 99 passed | `20_orch_phase09.log` |
| `test_schema`, integration events, PHASE_06 matrix | 30 passed | `21_orch_related.log` |
| PHASE_03, 04, 05 + 06 migration tests | 5 + 9 + 14 passed; run on 3147ab4, the later edit changed only the bodies of two guard functions | `22_…`, `23_…`, `27_…` |
| `db_roundtrip.sh` | PASS, schema diff empty | `24_orch_db_roundtrip.log` |
| mutation check | 46 of 46 detected | `11_mutation.log` |
| `roles_check.sh` | 288 passed, 2 failed: two PHASE_06 tables of migration 0058, fixed by PHASE_06 in its 06.7 | `25_orch_roles_check.log` |
