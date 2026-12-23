# PHASE REPORT — PHASE_06 Warehouse, Supply & ERP Snapshot

```
PROJECT: Aleekhan
PHASE: PHASE_06 (انبار مواد، راهکاران، تفکیک و GAP)
COMMIT SHA: pending-orchestrator (Gate candidate). Last code commit = 06.7 `8e328ce`; HEAD at the time of writing `79df309` adds only control / review files: `git diff --stat 8e328ce HEAD -- backend frontend ops tools docs` is empty (`step-8/logs/phase_diff.log`). The 06.8 report commit adds only reports.
BRANCH/PR: claude/project-thread-gezt1z (PR only after Gate acceptance)
STATUS: COMPLETE (documents) — Gate NOT recordable yet: seven PHASE_06 P0 decisions are OPEN (section 7); full CI: CI_RESULT_PENDING
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer); verification and reports by the orchestrator; machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0; PHASE_05 Gate accepted 2026-12-22; PHASE_06 started 2026-12-22 05:46 UTC (employer card); no private source read in PHASE_06; DECISION_LOG up to 2026-12-23 11:20 UTC
```

## 1. Purpose & acceptance IDs
PHASE_06 builds the material warehouse and the read-only Rahkaran snapshot on top of PHASE_02 (orders, serials) and
PHASE_04 (material master, approved unit conversions, released BOM / package):
- Rahkaran stock workbook import (profiles with four-eyes mapping revisions, raw cells with formula text and cached
  value, staging, validation, dated snapshot, stale banner), reconciliation of the snapshot against the ledger;
- locations, lots, QA quarantine / holds / lot grade, append-only stock ledger, moves, returns, reversals, blind
  cycle counts, opening balance (DEC-095 (c): unlotted Rahkaran totals now, physical counts in waves);
- separation (جداسازی) from the released BOM, reservation and issue, GAP cases;
- requirement formula (net requirement) and the supply schema (requisitions, supply orders, ETA history);
- warehouse input consumer over PHASE_02 / 04 / 05 events with a conflict (input-need) queue and freshness (06.6);
- pages 18, 19, 20, 24 (PHASE_06 part), 43 (PHASE_06 part), 44 (PHASE_06 part), 49.

Acceptance (`TRACE_MAP.md` §3): WH-01 … WH-05 (all P0) are DONE as invariants (engine + DB + tests). Real-data use of
several of them stays closed by OPEN P0 decisions: snapshot accounting (DEC-016), reservation (DEC-017 / 096 / 097),
GAP close / cancel (DEC-098), raw-cell display (DEC-101), requirement run (DEC-106). Gate items G-a … G-e: DONE as
mechanisms (`TRACE_MAP.md` §4). Pages: 30 pages × 4 widths ≥ 95 % (§6). Full CI on one commit (DEC-083):
**CI_RESULT_PENDING**.

## 2. Actual changes (whole phase)
- **DB:** migrations 0051–0059.
  - `0051_phase06_schema`: 27 tables (`warehouse_*`, `supply_*`, `integration_*`) (`step-2/REPORT.md` §2).
  - `0052_phase06_db_guards`: 22 `phase06_*` functions, 128 triggers, view `supply_order_line_received_v`
    (counts from `step-2/REPORT.md` §2); rework 1 in place (REV-0611: an allocated receipt is never reversed).
  - `0053_phase06_rollback_guard`: seeds nothing; reverse refused while PHASE_06 rows exist.
  - `0054_dec094_matrix_v60`: matrix v6.0 (DEC-094 APPROVED): 37 permissions, five new roles
    (`warehouse_officer`, `warehouse_manager`, `qa_inspector`, `supply_manager`, `data_integration_officer`, no user
    assigned, DEC-003), 130 grants; five permissions WITHHELD (granted to nobody); owner exception 26 → 31 pairs.
  - `0055_phase06_snapshot_same_as_of` (06.3 rework): a same-date export is accepted and flagged `SAME_AS_OF`.
  - `0056_phase06_unlotted_opening` (06.4, DEC-095 (c)): `UNLOTTED` lot kind, one per material.
  - `0057_phase06_count_entry_mark` (06.4 rework, REV-0641): count = stale if anything moved after submit.
  - `0058_phase06_integration` (06.6): `warehouse_input_signal` (append-only) and `warehouse_input_need`.
  - `0059_phase06_profile_revision_decision_guard` (06.6, PHASE_08 request).
- **Engine:** `backend/platform_core/warehouse/` (`gates`, `pure`, `postings`, `holds`, `separations`, `gaps`,
  `snapshots`, `machines`, `refusals`, `w6common`, `integration`, `reads`), `integration/phase06_import.py`,
  `integration/reconciliation.py`, `supply/requirements.py`; refusal golden `tests/golden/phase06_refusals.golden.json`;
  52 PHASE_06 event types in 06.3 + 4 in 06.6 (`step-3/REPORT.md` §2, `step-6/REPORT.md` §2); price / tax words in the
  redaction deny-list.
- **API:** contract 0.15.0-draft → 0.16.0 (06.1, 81 planned, additive) → 0.17.0 (06.4) → **0.18.0-draft** (06.6, +4
  operations): **85 PHASE_06 operations on 72 paths, 67 implemented, 18 kept PLANNED with a reason** (13 supply
  operations waiting for DEC-104, `listRequirementRuns` / `startRequirementRun`, `validateImportBatch`,
  `requestErpAdjustment`, `updateWarehouseLocation`); 8 implemented operations carry `x-aleekhan-blocked-by` and answer
  409 `RULE_NOT_APPROVED` (`step-8/logs/openapi_phase06_count.log`). Permission per action, fresh MFA, ETag / If-Match,
  Idempotency-Key (full-payload replay check, REV-0632), cursor pagination, request id, rate limit, problem+json.
- **UI:** `StockPage` (49), `SeparationPage` (18), `GapPage` (19), `RequirementsPage` (20), `MaterialQaPage` (24),
  `ImportsPage` (43), `ReconciliationPage` (44); stale banner; gated actions show «در انتظار تصمیم DEC-xxx»; PLANNED
  operations shown as «هنوز در دسترس نیست» with the contract reason; unknown values «نامشخص» / «—»; no price anywhere;
  cursor paging (REV-0651); Persian RTL at 1440 / 1180 / 768 / 390.
- **Integration (06.6):** consumer `warehouse.material_inputs`, retries with backoff, dead letter → lost input +
  global need, import retry on transient SQLSTATEs, Rahkaran conflict items in the PHASE_00 queue, public read
  `warehouse.reads.lot_quality_status`.
- **Security / ops (06.7):** `docs/security/PHASE_06_SECURITY_CHECKLIST.md`; privacy / permission grid; REV-0661
  (give-up record survives the 503), REV-0662, REV-0663 (`tools/run_logged.sh`); `job_status` block
  `warehouse_inputs`; grants for 0058; drill + rehearsal K / L; perf.

Details per step are in `step-1..7/REPORT.md`. Source diff of the phase: `git diff 0e67a4c HEAD -- backend frontend`
= 129 files, +47003 / −1598 (`step-8/logs/phase_diff.log`; `0e67a4c` = PHASE_06 start).

| Step | Commit(s) | Review | Verdict | Rework |
|---|---|---|---|---|
| 06.1 Discovery & Contract | `1880982` | `step-1/REVIEW.md` | PASS | 0 |
| 06.2 Database | `3d3ef04`, rework `ba9fbb5` | `step-2/REVIEW.md` (R1 REWORK REV-0611..0613 → R2 PASS) | PASS | 1 |
| 06.3 Domain Engine | `b309221`, rework `3afb13d` | `step-3/REVIEW.md` (R1 REWORK REV-0631..0635 → R2 PASS) | PASS | 1 |
| 06.4 Backend/API | `b82ce5d`, rework `5e6b1a5` | `step-4/REVIEW.md` (R1 REWORK REV-0641..0643 → R2 PASS) | PASS | 1 |
| 06.5 UI | `b7b5cf2`, rework `b19b437` | `step-5/REVIEW.md` (R1 REWORK REV-0651..0654 → R2 PASS) | PASS | 1 |
| 06.6 Integration | `53b24f7` | `step-6/REVIEW.md` | PASS | 0 |
| 06.7 Security & Ops | `8e328ce` | `step-7/REVIEW.md` | PASS | 0 |
| 06.8 Report & Review | pending-orchestrator | `step-8/REVIEW.md` (pending) | — | — |

Decision commits: `11a0ed3` (DEC-095 APPROVED (c)), `4397150` (DEC-015 PROVISIONAL), `79df309` (DEC-015 APPROVED).

## 3. Data integrity
- **No negative stock, no double reservation (Gate c, WH-02):** pure `Book` pre-check, then the 0052 triggers
  (`phase06_ledger_post`, `phase06_reservation_guard`) and the CHECKs on balances; real two-connection race tests;
  per-material stock lock (REV-0641).
- **Ledger is evidence:** append-only ledger, balances written only by triggers, no DELETE on PHASE_06 tables for the
  app role; an ISSUE is corrected by a RETURN, never a REVERSAL; a receipt allocated to a GAP is never reversed
  (REV-0611).
- **Idempotency:** every posting carries its key; same key + same full payload = replay, another payload = 422
  `IDEMPOTENCY_PAYLOAD_MISMATCH` and nothing written (REV-0632, REV-0637).
- **Snapshot (WH-01):** only from a VALIDATED Rahkaran batch, accounted by someone other than the uploader, never older
  than the accounted one, same date flagged; one accounted snapshot per batch; stale banner with its threshold basis.
- **Raw cells (WH-05, Gate a):** value, type, formula text and cached value stored, never evaluated, immutable;
  normalised value separate; `IGNORED_SENSITIVE` (price) columns never stored or staged.
- **GAP (WH-04):** falls only by allocations of real warehouse receipts; closes only at zero; supply never posts stock.
- **Opening (DEC-095 (c)):** one `UNLOTTED` lot per material from an accounted snapshot, once system-wide; a group
  count replaces it (total = counted, never unlotted + counted); `COUNT_STALE` if anything moved after the count.
- **Integration:** signals append-only, UNIQUE per (event, delivery); one OPEN need per target under concurrency; the
  consumer never changes another module's row; nothing is auto-repaired.
- **Codes and dates:** material / serial / BOM are FKs to the existing `varchar(14)` tables; all codes text (a numeric
  code cell is a row error); timestamps UTC.
- **No private data:** everything synthetic (`SYN-…`, year 2030); no factory value seeded.

## 4. Security evidence
- **Permissions:** matrix v6.0 (DEC-094 APPROVED) seeded with no user; every other role refused every PHASE_06
  operation; WITHHELD operations refused to every role; fresh MFA over HTTP; maker ≠ checker on profile revision,
  snapshot accounting, count approval, opening, QA release, lot grade, reconciliation sign-off; Supply never posts a
  receipt, Warehouse never releases QA (`test_phase06_step7_privacy.py`, `test_api_phase06_contract.py`,
  `test_phase06_matrix.py`).
- **Field privacy:** blind count figures only for count approvers; raw cells only for `integration.raw_cell.read`
  (and closed by DEC-101); no price / tax / cost column; S1 event payloads (no quantity, code, name, grade or price).
- **Scans (06.7, `step-7/logs/ci/11_security.log`):** secret scan findings=0; licence check packages=32 pass=30
  reviewed=2 fail=0 (psycopg LGPL-3.0 reviewed exception, auditor sign-off needed); pip-audit runtime no known
  vulnerabilities; npm audit `--omit=dev` 0.
- **DB roles:** `roles_check.sh` passed=290 failed=0 (`step-7/logs/ci/12_ops.log`; reviewer re-run 290 / 0).
- **Rahkaran read only:** drill invariant `rahkaran_stock_source_read_only` PASS after restore.
- **Checklist:** `docs/security/PHASE_06_SECURITY_CHECKLIST.md` (STRIDE table + sections 1–8). Sign-off rows blank.

## 5. Test evidence
Per step (every number from the cited log; paths relative to `reports/phase-06/`):

| Step | Evidence | Result | Log |
|---|---|---|---|
| 06.1 | planned contract; DB contract files 03–06 (orchestrator) | 13 passed; 746 passed | `step-1/logs/pytest-contract-planned-phase06.txt`, `pytest-contract-db-after-marker-fix.log` |
| 06.2 | related set (28 files); orchestrator | 4614 passed; 48 passed | `step-2/logs/04_pytest_related.log`, `11_orchestrator_verify.log` |
| 06.2 | rework 1: phase06 files; roles; round trip; mutation; orchestrator | 59 passed; passed=279 failed=0; ROUNDTRIP OK; old 3 failed / fixed 3 passed; 35 passed | `step-2/logs/15_…`, `17_…`, `18_…`, `19_mutation_rev0611.log`, `20_…` |
| 06.3 | engine; orchestrator | 114 passed; 131 passed | `step-3/logs/04_pytest_phase06_engine.log`, `07_orchestrator_verify.log` |
| 06.3 | rework 1: engine + events + redaction; schema / matrix / migrations / contract; orchestrator | 252 passed; 59 passed; 123 passed | `step-3/logs/11_…`, `12_…`, `14_orchestrator_verify_rw1.log` |
| 06.4 | contract; route parity + flows + engine; orchestrator | 1196 passed; 4626 passed + 1 failed (test-only fix, re-run 8 passed); 496 passed | `step-4/logs/pytest_contract.log`, `pytest_phase06.log`, `pytest_phase06_matrix_rerun.log`, `orchestrator_verify.log` |
| 06.4 | DEC-095 (c): phase06 set; contract re-run | 4695 passed + 1 failed (test-only fix, re-run 25 passed); 1207 passed | `step-4/logs/dec095c_pytest_phase06.log`, `dec095c_pytest_phase06_schema_rerun.log`, `dec095c_pytest_contract_rerun.log` |
| 06.4 | rework 1: orchestrator; DB re-run | 177 passed; 57 passed | `step-4/logs/rw1_orchestrator_verify.log`, `rw2_orchestrator_db_rerun.log` |
| 06.5 | rework R1: vitest; E2E real backend; fidelity | 192 passed; 11 passed + backend-down 1 passed; 2 passed (30 pages ≥ 95 %) | `step-5/logs/rework1_vitest.log`, `rework1_e2e.log`, `rework1_fidelity.log` |
| 06.6 | related r1 / fix / r2; orchestrator; vitest; fidelity page 49 | 1285 passed + 1 failed → 142 passed → 1290 passed; 54 passed; 194 passed; rc=0 | `step-6/logs/pytest_related_r1.log`, `pytest_rerun_fixed.log`, `pytest_related_r2.log`, `orch_pytest_core.log`, `vitest_all.log`, `fidelity_page49.log` |
| 06.7 | related; perf; tools; CI security + ops stages | 327 passed; 3 passed; 52 OK; PASS / PASS (roles 290 / 0, drill PASS, rehearsal A–L failures 0) | `step-7/logs/pytest_related.log`, `perf_phase06.log`, `tools_unittest.log`, `ci/summary.md` |

**Caveats (honest):**
- The 06.4 / 06.6 failures above were stale test expectations found inside the step, fixed in the same step and re-run;
  none is open.
- The 06.7 CI security / ops stages ran on a worktree whose `backend` tree differs from `8e328ce` by
  `tests/test_schema.py` only (REV-0671); the reviewer re-ran roles / drill / rehearsal on `8e328ce` with PASS.
- The 06.5 fidelity BASELINE was measured on `6810efe` plus the uncommitted rework (its header lists the files).
- The full CI on one clean commit closes these: CI_RESULT_PENDING.

**Perf (06.7, `step-7/logs/perf_phase06.json`, TECHNICAL DEFAULT budgets, synthetic, not an SLA):** lots list p95
26.6 ms (5 000 lots), ledger 26.4 ms, availability (one unpaged list of 5 000 balances) 812.9 ms, import of a 5 000-row
workbook 16.61 s (budget 300 s).

**Skipped / not run:** no PHASE_06 golden test from private sources was run: cloud-vm has no `ALEEKHAN_PRIVATE_DIR`;
the golden import uses a synthetic workbook created by the test. No real Rahkaran export or XLSM was read.

### 5a. Full CI on one commit (DEC-083)
**CI_RESULT_PENDING.** Run: `bash tools/ci_local.sh` (13 stages) by the orchestrator in a separate worktree; result
folder, stage table, unit counts and skips to be filled in from the CI summary.

The mapping is in `TRACE_MAP.md`.

## 6. Demo / UI snapshots
- Screenshots from the real-backend E2E at 1440 / 1180 / 768 / 390: `reports/phase-06/step-5/screenshots/phase06-*`
  (28 PNG: stock, separation, gap, requirements, qa-materials, imports, reconciliation) and the backend-down screenshot.
- Fidelity (DEC-061, threshold 95.0 at every width, weights unchanged): `reports/phase-06/step-5/fidelity/BASELINE.md`,
  30 pages, all ≥ 95 %. PHASE_06 pages (1440 / 1180 / 768 / 390, from `step-5/REPORT.md` §8): 18 96.3 / 95.4 / 95.4 /
  95.3; 19 96.1 / 95.8 / 95.6 / 95.2; 20 95.5 / 95.5 / 95.2 / 95.4; 24 95.9 / 95.4 / 95.8 / 95.1; 43 97.7 / 98.3 / 95.4 /
  96.3; 44 96.8 / 97.5 / 97.6 / 97.5; 49 97.6 / 95.4 / 96.0 / 95.6. Lowest earlier page: 16 @768 95.0. Reviewer re-run:
  `step-5/REVIEW.md` (page 24 @390 95.04, REV-0656). Page 49 again in `step-6/fidelity/BASELINE.md` (same values).
- UAT how-to for the employer: `reports/phase-06/GATE_PACKET_FA.md` §7.

## 7. Issues / decisions
- **Gate preconditions (open):**
  - **P0 decisions OPEN** (`python3 control/tools/status.py brief`, 2026-12-23): DEC-016 (snapshot validity and
    reimport; being asked now), DEC-017 (unit conversion table), DEC-096 (lot eligibility: grade, owner, attribute),
    DEC-097 (reservation and allocation rule), DEC-098 (GAP lifecycle and close), DEC-101 (raw Excel cells and
    formulas), DEC-106 (net requirement rule). The Gate cannot be recorded until these are APPROVED. Until then their
    operations stay closed in code (409 `RULE_NOT_APPROVED`, nothing written).
  - **Full CI (§5a):** CI_RESULT_PENDING.
  - **Security checklist signatures** (employer, auditor, IT) blank; psycopg LGPL exception (auditor).
  - **Mockup sign-off** of pages 18 / 19 / 20 / 24 / 43 / 44 / 49 (DEC-061): no sign-off record; all seven are
    `approved=False` in `UI_PAGE_PHASE_MAP.csv`.
- **APPROVED P0 decisions of PHASE_06:** DEC-094 (a) (matrix v6.0, 2026-12-22 06:40 UTC); DEC-095 (c) (unlotted
  opening now, counts in waves, 2026-12-22 13:33 UTC; not the recommended (a)); DEC-015 (a) (two separate figures,
  no negative stock; employer card 2026-12-23 10:32 UTC, confirms the PROVISIONAL default of 2026-12-22 12:31 UTC).
- **PROVISIONAL / not yet asked, employer to confirm or change at the Gate:**
  - 06.2 engineering choices (DECISION_LOG 2026-12-22, REV-0612): five WITHHELD grants; QA release / grade with MFA +
    BA + four-eyes; DB guards that follow the recommended option of an open decision (DEC-016 snapshot rules, DEC-102 /
    DEC-095 count rules, DEC-098 no reversal of an allocated receipt, DEC-104 order line needs an approved
    requisition); an ISSUE is corrected by a RETURN.
  - DEC-095 (c) follow-ups Q1–Q4 (`step-4/REPORT.md` §8): group-only waves; unlotted lots start in QUARANTINE; group
    count = truth; unlotted opening once.
  - DEC-016 sub-questions (`step-3/REVIEW.md`): same-date export accepted and flagged (built) or refused; allowed age =
    labelled 24 h TECHNICAL_DEFAULT until a value is given.
  - P1 / P2 recommended options used behind labels, not asked: DEC-099 (lots start in QUARANTINE), DEC-100 (upload
    against an approved profile), DEC-102 (count / reconciliation handling), DEC-103 (no price), DEC-105 (remnant
    lot). DEC-033 PROPOSED; DEC-104 not asked (supply engine not built).
  - Input-need resolution by holders of `warehouse.reservation.confirm` (`step-6/REVIEW.md`).
- **Known gaps:**
  - **WITHHELD after DEC-015:** matrix v6.0 withholds five permissions because DEC-015 / DEC-017 were open. DEC-015 is
    now APPROVED, so three of them (`warehouse.issue.post`, `warehouse.opening.post`, `qa.material_hold.release`) no
    longer have an open decision behind them; `warehouse.receipt.post` and `supply.requirement.run` still wait for
    DEC-017. All five are still granted to nobody: issue, return, opening and QA release answer 403 to every real user.
    Granting them is a matrix v6.1 change that needs its own employer decision (not done).
  - **Stale DEC-015 label in code:** `engine/rules.py` and `warehouse/gates.py` `DECISION_STATE` still label DEC-015
    "PROVISIONAL (DEC-068 default)"; the behaviour is the same (gate open), the text is stale.
  - Supply engine (suppliers, requisitions, supply orders, ETA, delivery notice) not built: 13 operations PLANNED
    (DEC-104 not asked). Requirement run: no input assembly from the DB; PLANNED + WITHHELD + DEC-017 / DEC-106.
  - No UI for input freshness and the input-need queue (API only, 06.6).
  - Warehouse roles lack `material.master.read`: materials shown by short id on PHASE_06 pages.
  - `getWarehouseAvailability` is one unpaged list (812.9 ms p95 at 5 000 balances; paging = contract change).
  - No bound on workbook cell count / uncompressed size before load (REV-0674, proposal).
  - Rahkaran conflict items are not closed automatically when a snapshot is superseded.
  - Page 24 inspections / sampling are PHASE_08; page 44 «نیازمند QA» has no contract field; page 19 priority has no
    approved rule.
  - The field rule "material labels hidden from warehouse roles" exists neither in the matrix nor the contract
    (`step-7/REPORT.md` §4); not built.
- **Open review items (all P3; no P0 / P1 / P2 open):** REV-0601 (06.1 diff figure), REV-0603 (ruff file count
  note), REV-0614 (0052 edited in place after push), REV-0656 (fidelity margins at the edge), REV-0671 (CI stage tree
  delta), REV-0672 (private Django attribute in `in_outer_transaction`), REV-0673 (rollback dumps in the repo),
  REV-0674 (workbook cell bound). Closed in later steps: REV-0602, 0604, 0636, 0637, 0655, 0661 (P2), 0662, 0663.
- **Carried to staging / production:** break-glass, TLS / CSP / encrypted backups, artifact signing, scheduler on
  staging, worker isolation, RPO / RTO (checklist §8).
- **Private sources:** PHASE_06 discovery questions that need the Rahkaran export, warehouse workbook, count sheet,
  unit list and supplier list (`docs/discovery/PHASE_06_DECISION_INPUTS.md` §6) are to be read on Aio-Prog.

## 8. Rollback
- **Before production data:** `python manage.py migrate platform_core 0050_phase05_integration` (round trips in
  `test_phase06_migrations.py`, `step-2/logs/18_db_roundtrip_rw1.log`, rehearsal K / L in `step-7/logs/ci/rollback/`),
  then revert the PHASE_06 commits.
- **Refusals by design (no silent delete):**
  - 0058 refused while a warehouse input signal or need exists (`PHASE06_INTEGRATION_ROLLBACK_REFUSED`);
  - 0056 refused while an UNLOTTED lot exists (`PHASE06_UNLOTTED_ROLLBACK_REFUSED`);
  - 0054 refused while a user holds a v6.0 role (`PHASE06_MATRIX_ROLLBACK_REFUSED`);
  - 0053 refused while any PHASE_06 row exists (`PHASE06_ROLLBACK_REFUSED`).
  With PHASE_06 data the way back is restore from backup (`docs/ops/ROLLBACK.md` §3f, `docs/ops/BACKUP_RESTORE.md`
  §11).
- **Rule switches without a revert:** removing a line in `engine/rules._APPROVED_RULE_DECISIONS` closes that
  decision's gates again (DEC-015, DEC-095).
- **06.8 only:** revert the report commit (no code, no migration).

## 9. Review request
The 06.8 review covers this report, `PHASE_REPORT.json`, `TRACE_MAP.md`, `GATE_PACKET_FA.md`, `step-8/REPORT.md` and
the full CI result once it is in `step-8/logs/`. Gate decision: employer only (never defaulted, DEC-068), and only
after the seven P0 decisions are APPROVED.

## 10. Next step (proposal only)
Ask DEC-016 (now), then DEC-017, DEC-096, DEC-097, DEC-098, DEC-101, DEC-106 one at a time; a matrix v6.1 decision for
the WITHHELD grants; then the employer's Gate decision. PR and merge only after Gate acceptance.
