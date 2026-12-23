# PHASE_06 step 06.4 — Backend / API

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.4
COMMIT SHA: 5e6b1a5 (rework 1; first b82ce5d)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE; verified by the orchestrator and reviewed: VERDICT PASS (R2, commit 5e6b1a5), `reports/phase-06/step-4/REVIEW.md`
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read; every test value SYNTHETIC)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
This step adds the HTTP API for the PHASE_06 operations on top of the 06.3 engine. It covers:
- permission per action (matrix v6.0, DEC-094 APPROVED, migration 0054; GLOBAL record scope, so BOLA answers 404);
- fresh MFA step-up on the 7 MFA permissions;
- per-principal rate limit;
- ETag / If-Match (`row_version`) and Idempotency-Key replay;
- cursor pagination, request id, and problem+json carrying the R6 refusal reasons.

Acceptance cases exercised through the API:
- WH-01: the same file gives the same batch, and the stale banner appears on snapshot lists and availability.
- WH-02: no negative location on a move.
- WH-03: quarantine lots are not available.
- WH-04: only Warehouse posts a receipt.
- WH-05: raw cells keep the formula and its cached value, the price column is never stored, and raw cells are gated by DEC-101.
- Security: role × operation grid, maker ≠ checker on QA release, Supply never posts a receipt, QA release is never done by Warehouse.

## 2. Actual changes
- `backend/platform_core/api/phase06/` (new):
  - `common.py`: `Phase06View`, `can`, `expect_version`, `query_int`, `key_of`.
  - `bodies.py`: `PHASE06_BODIES`, 25 request specs.
  - `serializers.py`.
  - Views: `import_views.py` (profiles, batches, findings, staging rows, raw cells, snapshots, reconciliations), `stock_views.py` (locations, lots, ledgers, availability, receipts, moves, returns, opening balances, cycle counts), `reservation_views.py` (QA holds, lot grade, separations, reservations, GAP cases, requirement run read).
  - `urls.py`: 62 routes.
- `backend/platform_core/api/urls.py` includes the phase06 URLs. `api/views.py` sets `CONTRACT_VERSION = "0.17.0-draft"`.
- `backend/platform_core/engine/rules.py`: the registry `_APPROVED_RULE_DECISIONS` now holds **DEC-015** with the label `PROVISIONAL (DEC-068 default) option (a)`. This follows DECISION_LOG 2026-12-22 12:31 UTC and is reversible: removing the line closes every DEC-015 gate again.
- `backend/platform_core/warehouse/gates.py`: `DECISION_STATE["DEC-015"] = "PROVISIONAL"` (REV-0636). New helpers `is_open(decision)` and `closed_decisions(operation)`.
- `docs/api/openapi-draft.yaml` moves from 0.16.0-draft to **0.17.0-draft**. Operation split:
  - **63 operations IMPLEMENTED**: the planned markers are removed and each operation is described.
  - **18 operations stay PLANNED** with `x-aleekhan-planned-reason` (over 40 characters each):
    - 13 supply operations: suppliers, requisitions (list / create / get / approve / cancel), supply orders (list / create / get / cancel), ETA, delivery notice. The supply engine of DEC-104 does not exist yet.
    - `listRequirementRuns` / `startRequirementRun`: no input assembly from the database.
    - `validateImportBatch`: the import validates in one step.
    - `requestErpAdjustment`: no task-engine path.
    - `updateWarehouseLocation`: no rename / move rule.
  - Each routed operation carries these markers:
    - `x-aleekhan-decided-by: [DEC-094]`;
    - `x-aleekhan-blocked-by` = the CLOSED engine gates;
    - `x-aleekhan-provisional-by: [DEC-015]` where DEC-015 gates it;
    - `x-aleekhan-recommended-option` for the P1 / P2 decisions not yet asked (DEC-099 / 100 / 102 / 103 / 105).
  - `x-aleekhan-pending-proposal` is removed. The `implemented_phase06` conventions replace `planned_phase06`, and `phase06_refusal_reasons` is the full engine catalogue.
  - Schema changes:
    - `RawCellPage` is now offset / limit / next_offset; the `offset` (≥ 0) and `limit` (1..100) params are added.
    - New `SnapshotBanner` (threshold_hours, threshold_basis incl. TECHNICAL_DEFAULT, flags incl. SAME_AS_OF, blocked_by_decisions); new `SnapshotFlag` and `SnapshotThresholdBasis`.
    - New `WarehouseAvailability` and `ImportFindingList`.
    - Responses aligned to the engine: no `row_version` on a receipt; reservation `suspended`; separation-line `bom_qty`; lot balance `reserved_qty`.
  - Problem responses added: 404 on POST and record operations, 409 on mutating and gated operations.
  - Validation: 465 paths, 570 operations.
- Tests:
  - New `test_api_phase06_contract.py` (111 tests) and `test_api_phase06_flows.py` (8 DB flows).
  - `test_api_contract_planned_phase06.py` removed with `git rm`.
  - Updated: `test_engine_rules_state.py` (the registry holds only the PROVISIONAL DEC-015), `test_phase06_engine_pure.py` and `test_phase06_engine_services.py` (closed-registry cases close DEC-015 explicitly; the contract conventions are now `implemented_phase06`), `test_phase06_matrix.py` (it points at the new contract module; the WITHHELD rationale is limited to the 06.1-era gates DEC-015/016/017), and the version asserts in the phase03/04/05 contract tests.
  - **REV-0637**: the receipt replay test now covers changing `owner_kind` + `owner_customer_id`, `supply_order_line_id` and `supply_order_id`. Each gives 422 `IDEMPOTENCY_PAYLOAD_MISMATCH` and nothing is written.
- Docs: `docs/api/API_RUNTIME.md` §24, `CHANGELOG.md` (06.4).

## 3. Data integrity
- Migration `0056_phase06_unlotted_opening` (DEC-095 (c), section 6a); otherwise no schema change. Every write goes through the 06.3 engine (`unit_of_work`, which handles audit and outbox).
- The five postings (receipt, move, return, opening, issue) pass the HTTP Idempotency-Key to the engine as its idempotency key, so a replay is one effect.
- Other POSTs use the stored-response replay (`Idempotent-Replayed: true`). Another body under the same key gives 422.
- Actions on an existing record need If-Match. Reserve and issue lock the separation's `row_version` via `expect_version` inside the write transaction.
- No price / tax / cost field in any PHASE_06 schema (contract test). The price column of the workbook is never in any response (flow test).

## 4. Verification (logs in `reports/phase-06/step-4/logs/`, redacted with `tools/redact_paths.py --in-place`)
| Check | Outcome | Log |
|---|---|---|
| ruff check + format --check (backend) | PASS: all checks passed, files already formatted (re-run after the last edit) | `ruff.log` |
| mypy (strict, backend) | PASS: no issues in 491 source files | `mypy.log` |
| makemigrations --check --dry-run | PASS: no changes detected | `makemigrations_check.log` |
| openapi-spec-validator | PASS: valid 3.1.0, 0.17.0-draft, 465 paths, 570 operations | `openapi_validate.log` |
| contract tests (test_api_contract, _contract_planned, phase01..06_contract) | PASS: 1196 passed | `pytest_contract.log` |
| route parity + flows + engine (pure / services / races) + rules state + matrix | 4626 passed, 1 failed (`test_phase06_matrix` WITHHELD rationale; test-only fix, see re-run) | `pytest_phase06.log` |
| test_phase06_matrix.py re-run after the fix | PASS: 8 passed | `pytest_phase06_matrix_rerun.log` |

## 5. Security evidence
- Every routed operation uses `ScopedPermission` with exactly its contract permission (routing-parity test).
- The seeded permissions, MFA flags and holders equal matrix v6.0. The five WITHHELD permissions are held by nobody (DB test).
- Role × operation grid for 12 roles: a non-holder gets 403 and a holder gets past the permission gate. Every response is validated against the contract.
- Flows:
  - 401 without a session or without fresh MFA (QA release, count approve, profile approve, snapshot account, raw cells).
  - 403 where SoD forbids it: Supply posting a receipt, Warehouse releasing a QA hold, the hold applier releasing (`SELF_APPROVAL_FORBIDDEN` / `APPROVER_IS_MAKER`).
  - 404 for an unknown record or reference.
  - 412 / 428 for a missing or stale If-Match; 422 for a replay with another body.
  - 429 on the rate limit with Retry-After; the request id is echoed.
- Rahkaran stays read only: the import reads a CLEAN xlsx document revision whose sha256 must match, and nothing is written outward.

## 6. Decisions & questions
- DEC-094 APPROVED: `x-aleekhan-decided-by`.
- **DEC-095 APPROVED option (c)** (employer, 2026-12-22 13:33 UTC) is opened in the rule registry (section 6a).
- **DEC-015 (a) PROVISIONAL (DEC-068 default)** is opened in the rule registry.
  - Usable through DEC-015 alone: `getWarehouseAvailability`, `postMaterialReturn`, `approveCountAdjustment`, `releaseQualityHold`, `issueSeparation`.
  - Still 409 `RULE_NOT_APPROVED`:
    - DEC-016: `accountSourceSnapshot`, `createReconciliation`.
    - DEC-017: `postMaterialReceipt`, `reserveSeparation`.
    - (DEC-095 was here; it is APPROVED option (c) since 13:33 UTC - see section 6a.)
    - DEC-096: `setLotGrade`, `reserveSeparation`.
    - DEC-097: `reserveSeparation`.
    - DEC-098: `closeGapCase`, `cancelGapCase`.
    - DEC-101: `listRawCells`.
  - A later employer answer wins; removing the registry line reverts it.
- The recommended options of P1 / P2 decisions not yet asked are used, labelled "not yet asked", never as APPROVED:
  - DEC-099 (a): lots start in QUARANTINE.
  - DEC-100 / 103: profile and unit mapping.
  - DEC-102: reconciliation / count variance handling.
  - DEC-105: return as remnant.
- Question for the orchestrator / employer: the five WITHHELD permissions stay granted to nobody (matrix v6.0). So `postMaterialReturn`, `issueSeparation`, `releaseQualityHold` and `postOpeningBalance` answer 403 to every real user even where the rule gate is open. A matrix v6.1 grant (with its own decision) is needed to make them usable. It was not done here.

## 6a. DEC-095 option (c) APPROVED - unlotted opening now, physical counts in waves
Employer card 2026-12-22 13:33 UTC (DECISION_LOG.csv; `control/decisions/DEC-094_PHASE06_PACKET.md`, DEC-095
section). The employer chose (c), not the recommended (a).

What is built:
- **Registry and state.** `engine/rules._APPROVED_RULE_DECISIONS["DEC-095"]` is "APPROVED option (c) ...".
  `gates.DECISION_STATE["DEC-095"] = "APPROVED"` and `gates.PROVISIONAL["DEC-095"]` describes (c).
  - `postOpeningBalance` stays gated by DEC-015 (PROVISIONAL, open) and DEC-095 (now open).
  - Accounting a snapshot stays gated by DEC-016, which is closed. So on real data the unlotted opening can run only
    after DEC-016 is decided.
- **SNAPSHOT_UNLOTTED** (`postings._post_unlotted_opening`) takes `source_snapshot_id` and `location_id`:
  - The snapshot must be ACCOUNTED. The poster must not be the person who accounted it (maker != checker,
    `APPROVER_IS_MAKER`).
  - The location must be an ACTIVE location of kind WAREHOUSE. This is how "no place" is expressed: the stock has
    no zone, rack or bin.
  - Per material, the closing figures of all its lines are summed (`pure.unlotted_totals`). This covers every
    store line of that material.
  - A material is left out **as a whole** (never a partial total) if any line is DISPUTED or not usable, if a
    balance is not OK or missing, if a line is in another unit (never converted, DEC-017), if the total is <= 0,
    or if the material already has ledger entries (no double count).
  - UNMATCHED lines are ignored; an import never creates a material.
  - The exclusions are counted per cause and listed by material id in the audit record
    `warehouse.stock_transaction.unlotted_opening`.
  - One `UNLOTTED` lot is created per material (lot_no `UNLOTTED`). It starts in QUARANTINE with an
    INCOMING_QUARANTINE hold, like every opening lot (DEC-099 (a)). One OPENING entry naming the snapshot is posted.
  - This happens once for the whole system: a second attempt gets `OPENING_BALANCE_EXISTS`. An advisory lock and
    the DB UNIQUE both enforce this.
  - Idempotent (same key + same body replays; another body gives 422). Audit and outbox use
    `warehouse.stock_transaction.opening_posted`.
- **Eligibility.**
  - `pure.lot_refusal` refuses an UNLOTTED lot for any line with a grade requirement (`LOT_GRADE_INELIGIBLE`). An
    ungraded line can use it.
  - `setLotGrade` refuses an UNLOTTED lot. The DB CHECK forbids a grade, expiry, customer owner or receipt on it.
  - `recordCountLine` refuses to count the unlotted lot itself; the rolls are counted instead.
  - Reserving stays gated anyway by DEC-017, DEC-096 and DEC-097.
- **Wave replacement** (`postings._replace_group` + `pure.replacement_plan`) uses an APPROVED OPENING count that
  names `scope_material_ids` and **no single place**. It is posted by someone other than the count's approver.
  - (Rework cycle 1, REV-0641) The per-material stock lock of the group is taken, then the replacement is refused
    `COUNT_STALE` (nothing written) if any ledger entry of a group material was recorded after the count was
    submitted; only then every balance of the group is read under row locks.
  - Every (lot, location) ends at exactly its counted quantity:
    - lots registered by the count open (OPENING);
    - other lots of the group move by their difference (COUNT_ADJUSTMENT_IN / _OUT);
    - the UNLOTTED lot is closed out by COUNT_ADJUSTMENT_OUT. It is never deleted and stays as a zero-balance lot.
  - The group total afterwards equals the counted total, never unlotted + counted. A later wave of the same group is
    again the truth.
  - Reserved stock is never uncovered (`RESERVED_STOCK_NOT_FREE`).
  - Any other opening count (no material scope, or one place) keeps the (a) behaviour: new lots only. It is refused
    with `STATE_NOT_ALLOWED` while a counted material still holds unlotted stock.
- **Migration `0056_phase06_unlotted_opening`.** The 0051 schema cannot express a durable "unlotted" flag: a
  lot-number convention is not a flag, and a receipt could reuse the number. It also cannot express "one per
  material", or the ledger rule that keeps the two kinds of opening apart. The migration adds:
  - `lot_kind` value `UNLOTTED` (value CHECK re-created);
  - `uq_warehouse_material_lot_one_unlotted` (partial UNIQUE);
  - `ck_warehouse_material_lot_unlotted_shape` (no grade, expiry, customer, receipt or order line);
  - trigger `trg_warehouse_stock_ledger_a_unlotted` / `phase06_ledger_unlotted_guard()`. A snapshot OPENING goes only
    into an UNLOTTED lot and an UNLOTTED lot opens only from a snapshot, once. No receipt, count gain or remnant goes
    into it.
  - Reverse is refused (`PHASE06_UNLOTTED_ROLLBACK_REFUSED`) while an UNLOTTED lot exists. Otherwise it restores
    0055 exactly (tested). Nothing is seeded.
  - Head pins moved to 0056: `engine/events.SCHEMA_MIGRATION_HEAD`, event catalogue golden, phase03/04/05/06
    migration tests.
- **Contract (0.17.0-draft, same step).**
  - `postOpeningBalance`: no `x-aleekhan-blocked-by`; `x-aleekhan-decided-by: [DEC-094, DEC-095]`;
    `x-aleekhan-provisional-by: [DEC-015]`; description of (c).
  - `OpeningBalanceMethod` description; `OpeningBalanceRequest.location_id`; `LotKind` gains `UNLOTTED`.
  - `StockLedgerEntry.source_snapshot_id`; `StockPostingResult.entry_count` / `lot_count`. The lists stay capped at
    200, which a large unlotted opening exceeds.
  - Convention `implemented_phase06.opening_rule`; `blocked_by_decisions` no longer lists `postOpeningBalance`.
- **Tests.**
  - pure: `unlotted_totals` exclusions, unlotted eligibility, a replacement-plan example, and a **hypothesis property
    test** (300 examples). For any unlotted and lotted balances and any count: total after = counted, every pair =
    its count, unlotted = 0, no negative, every entry passes the book check, and re-applying is a no-op.
  - services: the unlotted opening (required fields, maker != checker, WAREHOUSE-level only, ACCOUNTED only,
    exclusions, replay, 422, once, not counted, no grade); a graded line never gets the unlotted lot while an
    ungraded one does; group replacement (a place count is refused, 13 -> 9 = counted, replay, once per count, a
    second wave -> 4); a reserved unlotted lot is refused; DB guards of 0056.
  - races: two unlotted openings -> one lot; two replacements of one group -> (since rework cycle 1) the second is
    `COUNT_STALE` and the group ends at the first count.
  - API flow: 403 / 401 / 403 SoD / 400 / 201 / replay / 422 / 409, then a group count through HTTP (12 unlotted ->
    9 counted).
  - contract test of the (c) markers.
  - migrations: 0056 reverse / forward, and reverse refused with an UNLOTTED lot.

Verification of the DEC-095 (c) change (logs `reports/phase-06/step-4/logs/dec095c_*.log`, redacted):
| Check | Outcome | Log |
|---|---|---|
| ruff check + format --check (backend) | PASS: all checks passed, 492 files formatted | `dec095c_ruff.log` |
| mypy (strict) | PASS: no issues in 492 source files | `dec095c_mypy.log` |
| makemigrations --check --dry-run | PASS: no changes detected | `dec095c_makemigrations_check.log` |
| openapi-spec-validator | PASS: 3.1.0, 0.17.0-draft, 465 paths, 570 operations | `dec095c_openapi_validate.log` |
| test_phase06_engine_pure / _services / _races, test_phase06_matrix / _migrations / _schema / _db_races, test_api_phase06_flows, test_engine_rules_state, test_integration_events, test_authz_route_parity | 4695 passed, 1 failed | `dec095c_pytest_phase06.log` |
| test_phase06_schema re-run | PASS: 25 passed | `dec095c_pytest_phase06_schema_rerun.log` |
| all contract tests (first run) | 1195 passed, 2 failed | `dec095c_pytest_contract.log` |
| all contract tests + test_api_phase06_flows (re-run after the fixes) | PASS: 1207 passed | `dec095c_pytest_contract_rerun.log` |
| test_phase03 / 04 / 05_migrations (head pins moved to 0056) | PASS: 19 passed | `dec095c_pytest_head_pin_migrations.log` |

Notes on the failures:
- The one failure in the phase06 run was in `test_phase06_schema`. It read the PHASE_06 permissions from
  `x-aleekhan-step` markers, which the earlier 06.4 contract work removed. The fix is test-only: the test now reads
  them from the `implemented_phase06` tags.
- The two failures in the first contract run were:
  - the markers test did not know `x-aleekhan-decided-by`;
  - `ReceiptLineRequest.lot_kind` shared `LotKind`, which now includes UNLOTTED. It now has its own enum (LOT, ROLL,
    REMNANT), so receipts accept the same values as before.

Open points / questions (DEC-095 (c)):
- **Q1 - "place" waves.** The unlotted lot has no place, so a single-place count cannot know how much of the
  material's Rahkaran total it replaces. Implemented safe behaviour: only a material-group count (no single place)
  replaces, and a place count is refused while its materials still hold unlotted stock. If the employer wants
  place-by-place waves, he must say how a place count reduces the unlotted lot.
- **Q2 - QUARANTINE.** Unlotted lots start in QUARANTINE with a hold (DEC-099 (a), as for counted opening lots), so
  QA must release each material's unlotted lot before it can be reserved. Should Rahkaran opening stock instead start
  RELEASED?
- **Q3 - truth semantics (engineering choice PENDING the employer, REV-0642).** A group count also corrects existing
  received lots of the group to their counted quantity, and sets every uncounted (lot, place) of the group to 0
  (COUNT_ADJUSTMENT_OUT with the count id). This is the "count = truth" reading of "the sum after replacement equals
  the counted quantity"; it is NOT part of the DEC-095 (c) approval and is asked in section 8 (Q3). Since rework
  cycle 1 a movement recorded after the count was submitted makes the replacement `COUNT_STALE` (REV-0641); a
  receipt after the replacement stays on top of the counted stock.
- **Q4 - once-only unlotted opening (engineering choice PENDING the employer, REV-0643).** See section 8.
- `warehouse.opening.post` is still WITHHELD (held by nobody, matrix v6.0). The unlotted opening answers 403 to every
  real user until a matrix v6.1 grant (with its own decision).
- The posting response lists at most 200 entries and lots. `entry_count` / `lot_count` give the totals, and the
  stock ledger list shows all of them.

## 7. Risks / open
- (Rework cycle 1) The group count's "count = truth" for received lots and uncounted (lot, place) pairs (REV-0642)
  and the once-only unlotted opening (REV-0643) are engineering choices pending the employer (section 8, Q3 / Q4);
  both are reversible (the count's entries are mirrored by reversals; removing the once-check is a code change only).
- (Rework cycle 1) The normal count approval (`approve_count`) checks `COUNT_STALE` before it takes the stock lock;
  today the audit chain lock serialises it, so it is safe. Taking `lock_materials` before that check too is
  proposed (out of scope of REV-0641).
- `createImportBatch` checks the import permission, not a document-read permission on the document revision (same precedent as the BOM import).
- Engine functions with no route (no contract operation): `gaps.allocate_receipt`, `postings.reverse_entry`, `register_count_lot`, `reconciliation.cancel_reconciliation`.
- The stale banner names only the current ACCOUNTED snapshot. A STAGED snapshot does not appear in it (by design, WH-01).

## 8. Employer questions (DEC-095 (c) follow-ups; ask one at a time, each with its recommendation)
| # | Question | Built now (safe default, reversible) | Recommendation |
|---|---|---|---|
| Q1 | Waves by place: may a wave count one place (zone / rack / bin) instead of a material group? An unlotted lot has no place, so a place count cannot know which part of the Rahkaran total it replaces. | Only a material-group count (no single place) replaces; a place count is refused while its materials hold unlotted stock. | Group-only waves (a whole material group at once). |
| Q2 | Unlotted opening lots start in QUARANTINE with a hold until QA releases them (DEC-099 (a), not yet asked)? | QUARANTINE + INCOMING_QUARANTINE hold, like every opening lot. | Keep QUARANTINE (ask with DEC-099); a bulk QA release is a later UX need, not a rule change. |
| Q3 | Group count = truth: does a group count also correct already-received lots to their counted quantity and set every uncounted (lot, place) of the group to 0? (REV-0642) | Yes, with COUNT_ADJUSTMENT entries naming the count; refused `COUNT_STALE` if anything moved after the count was submitted (REV-0641). | Yes (count = truth), only while nothing moved since submit (as built). |
| Q4 | Once-only unlotted opening: it runs once for the whole system; a material left out (data problem, other unit, zero, earlier entries) or created later enters only by a physical count. (REV-0643) | Once for the system (`OPENING_BALANCE_EXISTS`). | Keep "once"; excluded materials wait for their physical count. The alternative (per material, only while it has no ledger entry) would need its own rule. |

## 9. Rollback
Revert the 06.4 commit (rework cycle 1: migration 0057 reverses by dropping `scope_entry_mark` and its CHECK; a
group count submitted before that has no mark after a new forward and is refused `COUNT_STALE` - count again).
Migration 0056 reverses cleanly while no UNLOTTED lot exists (refused otherwise, nothing
deleted); to close DEC-095 without a revert, remove its line from `engine/rules._APPROVED_RULE_DECISIONS`. To close DEC-015 again without a revert, remove its line from `engine/rules._APPROVED_RULE_DECISIONS` and set `gates.DECISION_STATE["DEC-015"]` back.

## Out of scope / proposed
- Matrix v6.1 grants for the WITHHELD permissions, which need a decision.
- Supply engine for DEC-104 (suppliers, requisitions, supply orders, ETA, delivery notices) and its 13 operations.
- Requirement-run input assembly from the database, then `listRequirementRuns` / `startRequirementRun`.
- Routes or contract operations for receipt-to-GAP allocation, ledger reversal, count lot registration and reconciliation cancel.
- Location rename / move rule (`updateWarehouseLocation`), batch re-validation, ERP adjustment task.
- UI pages (step 06.5+).
- (Rework cycle 1) Take `lock_materials` in `approve_count` before its `COUNT_STALE` line check (today covered by the audit chain lock).
- (Rework cycle 1) Record Q3 / Q4 in `control/decisions/DECISION_LOG` as DEC-095 sub-questions with their recommendations (orchestrator; control/ is out of bounds for the implementer).

## Rework cycle 1 (REVIEW R1 = REWORK, 2026-12-22)
Not committed by the implementer; COMMIT SHA is set by the orchestrator.

- **REV-0641 [P1] fixed.** `postings._replace_group` now refuses `COUNT_STALE` (field `cycle_count_id`, nothing
  written) when any ledger entry of a group material was recorded after the count was submitted.
  - Snapshot point: `submit_count` stores `CycleCount.scope_entry_mark` = the number of ledger entries of the group
    materials, under the group's stock lock, for a material-group OPENING count (`_is_group_wave`). The ledger is
    append-only (0052), so every later receipt, issue, return, move, reversal or count adjustment of a group
    material changes the number, whatever its `recorded_at` (a timestamp check would miss a transaction that started
    before the submit and committed after it). A count without a mark is stale.
  - Locking choice: a per-material transaction advisory lock (`w6common.lock_materials`, key space 60641, 256 stripes
    by `uuid % 256`, ascending order). Taken in `postings._post`, the only place that writes ledger entries (receipt,
    move, return, reversal, count approval, both openings, and the issue in `separations._issue`), and by the group
    submit and the replacement. Under READ COMMITTED the statements after the wait see every posting that held the
    lock first, including one whose lot and balance rows did not exist yet (no phantom). Not `MaterialItem FOR
    UPDATE`: every lot / ledger insert takes FOR KEY SHARE on the material row, so a row lock would wait on (and could
    deadlock with) in-flight receipts and block PHASE_04 master-data edits; the replacement's former `MaterialItem
    FOR UPDATE` is removed. Stripes keep the unlotted opening of a whole snapshot (thousands of materials) at <= 256
    locks. Reversal and return take the stock lock before their lot lock (one order). Note: the audit chain lock
    that every unit of work takes first already serialises writers; the stock lock keeps the invariant local to the
    stock code (proven separately by a race test where only the stock lock is held).
  - Docstring fixed ("as it was when the count was submitted"; later receipts wait and stay on top).
  - Migration `0057_phase06_count_entry_mark`: `warehouse_cycle_count.scope_entry_mark bigint NULL` +
    `ck_warehouse_cycle_count_scope_entry_mark` (NULL, or >= 0 on a submitted count). Reversible (drops both).
    Head pins moved to 0057: `engine/events.SCHEMA_MIGRATION_HEAD`, `tests/golden/event_catalogue.golden.json`,
    phase03 / 04 / 05 / 06 migration tests, `test_phase06_matrix`.
- **REV-0642 [P2] labelled, behaviour unchanged.** Group count = truth for received lots and uncounted (lot, place)
  pairs is marked as an engineering choice pending the employer in section 6a Q3, section 7, section 8 Q3,
  `gates.PROVISIONAL["DEC-095"]`, the `_replace_group` docstring and the `postOpeningBalance` description.
  DECISION_LOG is not edited by the implementer (control/ is out of bounds): the orchestrator should record it as a
  DEC-095 sub-question with its recommendation.
- **REV-0643 [P3] documented.** The once-only unlotted opening is a pending question (section 8 Q4, the
  `_post_unlotted_opening` / `post_opening_balance` docstrings, `gates.PROVISIONAL["DEC-095"]`, API_RUNTIME §24).
- Tests added / changed:
  - `test_phase06_engine_services.py`: `test_rev0641_a_movement_after_the_count_makes_the_wave_stale_writing_nothing`
    [receipt, issue, return, move, reversal] (COUNT_STALE, audit / outbox / ledger counts unchanged, no entry of the
    count, balances unchanged); control `test_rev0641_without_a_later_movement_the_same_wave_replaces_the_group`;
    `test_rev0641_a_receipt_after_the_replacement_stays` (the reviewer's probe: 9 counted + 3 later = 12; receipt
    between count and replacement -> COUNT_STALE, 14 kept).
  - `test_phase06_engine_races.py` (two real connections, wait proven by `pg_blocking_pids`):
    `test_a_receipt_in_flight_makes_the_replacement_wait_and_then_stale` (13 kept, nothing of the count),
    `test_a_receipt_waits_for_the_replacement_and_stays` (12), `test_every_posting_waits_for_the_material_stock_lock_itself`
    (a session holding only the stock lock blocks a receipt), and `test_two_replacements_of_one_group_the_second_is_stale`
    (replaces the old "ends at the second count": the second count was submitted before the first replacement moved
    the group, so it is stale; group = 6).
  - `test_phase06_migrations.py`: `test_0057_reverse_drops_the_count_entry_mark_and_forward_restores_it`.
- Contract text only (no schema change): `postOpeningBalance` description names COUNT_STALE and the pending
  questions; OpenAPI still valid (0.17.0-draft, 465 paths).

Verification of rework cycle 1 (machine cloud-vm, PG 16 at 127.0.0.1:5432, `ALEEKHAN_ENV=test`, unique
`test_rw064_*` DBs with `--create-db`, none left afterwards (checked in pg_database); logs `logs/rw1_*.log`, redacted):
| Check | Outcome | Log |
|---|---|---|
| ruff check . + ruff format --check . (repo) | All checks passed; 782 files already formatted | `rw1_ruff.log` |
| mypy platform_core | Success: no issues in 485 source files | `rw1_mypy.log` |
| makemigrations --check --dry-run | No changes detected | `rw1_makemigrations_check.log` |
| openapi-spec-validator | valid, 0.17.0-draft, 465 paths | `rw1_openapi_validate.log` |
| test_phase06_engine_pure + _services | 128 passed | `rw1_pytest_pure_services.log` |
| test_phase06_engine_races | 12 passed | `rw1_pytest_races.log` |
| test_phase06_migrations + test_phase06_matrix | 14 passed | `rw1_pytest_migrations_matrix.log` |
| test_api_phase06_flows + test_api_phase06_contract | 122 passed | `rw1_pytest_flows_contract.log` |
| test_integration_events + test_api_phase06_contract (after the golden head + contract text edits) | 129 passed | `rw1_pytest_events_contract.log` |
| test_phase03 / 04 / 05_migrations (head pins moved to 0057) | 19 passed (35 min) | `rw1_pytest_head_pin_migrations.log` |
| test_integration_events -k schema_migration_head (before the golden edit) | 1 passed | `rw1_pytest_schema_head.log` |
