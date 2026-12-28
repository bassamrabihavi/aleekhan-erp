# PHASE REPORT — PHASE_06 Warehouse, Supply & ERP Snapshot

```
PROJECT: Aleekhan
PHASE: PHASE_06 (انبار مواد، راهکاران، تفکیک و GAP)
COMMIT SHA: 887d637 (06.8 rework 1, the last code commit). Full CI: 13/13 stages PASS on 887d637, clean worktree (section 5a). Later commits change only `control/` (DEC-155, DEC-156 PROVISIONAL defaults from PHASE_08/09) and these reports.
BRANCH/PR: claude/project-thread-gezt1z (PR only after Gate acceptance)
STATUS: COMPLETE — all ten PHASE_06 P0 decisions APPROVED by the employer; full CI 13/13 PASS on 887d637 (section 5a); the only Gate precondition left is the employer's own Gate acceptance (section 7)
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer); verification and reports by the orchestrator; machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0; PHASE_05 Gate accepted 2026-12-22; PHASE_06 started 2026-12-22 05:46 UTC (employer card); no private source read in PHASE_06; DECISION_LOG up to 2026-12-24 (employer final approval 08:23 UTC, DEC-152 11:35 UTC)
```

## 1. Purpose & acceptance IDs
PHASE_06 builds the material warehouse and the read-only Rahkaran snapshot on top of PHASE_02 (orders, serials) and
PHASE_04 (material master, approved unit conversions, released BOM / package):
- Rahkaran stock workbook import (profiles with four-eyes mapping revisions, raw cells with formula text and cached
  value, staging, validation, dated snapshot accepted by the warehouse manager, stale banner), reconciliation of the
  snapshot against the ledger;
- locations, lots, QA quarantine / holds / lot grade, append-only stock ledger, receipts, moves, issues, returns,
  reversals, blind cycle counts, opening balance (DEC-095 (c): unlotted Rahkaran totals now, physical counts in waves);
- separation (جداسازی) from the released BOM, reservation of specific lots per serial, issue, GAP cases that close only
  by allocated warehouse receipts;
- requirement formula (net requirement) and the supply schema (requisitions, supply orders, ETA history);
- warehouse input consumer over PHASE_02 / 04 / 05 events with a conflict (input-need) queue and freshness (06.6);
- pages 18, 19, 20, 24 (PHASE_06 part), 43 (PHASE_06 part), 44 (PHASE_06 part), 49.

Acceptance (`TRACE_MAP.md` §3): WH-01 … WH-05 (all P0) are DONE, and since the 06.8 wiring their operations are open
(no implemented PHASE_06 operation answers 409 `RULE_NOT_APPROVED`; `step-8/logs/docs_final_openapi_count.log`).
PLAN-01 is PARTIAL (formula only; the run is PLANNED). Gate items G-a … G-e: DONE (`TRACE_MAP.md` §4). Pages: 30
pages × 4 widths ≥ 95 % on 887d637, minimum 95.20 = page 16 @768 (§6). Full CI (DEC-083): 13/13 PASS on 887d637 (§5a).

## 2. Actual changes (whole phase)
- **DB:** migrations 0051–0061.
  - `0051_phase06_schema`: 27 tables (`warehouse_*`, `supply_*`, `integration_*`) (`step-2/REPORT.md` §2).
  - `0052_phase06_db_guards`: 22 `phase06_*` functions, 128 triggers, view `supply_order_line_received_v`
    (counts from `step-2/REPORT.md` §2); rework 1 in place (REV-0611: an allocated receipt is never reversed).
  - `0053_phase06_rollback_guard`: seeds nothing; reverse refused while PHASE_06 rows exist.
  - `0054_dec094_matrix_v60`: matrix v6.0 (DEC-094 APPROVED): 37 permissions, five new roles
    (`warehouse_officer`, `warehouse_manager`, `qa_inspector`, `supply_manager`, `data_integration_officer`, no user
    assigned, DEC-003), 130 grants; five permissions WITHHELD; owner exception 26 → 31 pairs.
  - `0055_phase06_snapshot_same_as_of` (06.3 rework): a same-date export is accepted and flagged `SAME_AS_OF`.
  - `0056_phase06_unlotted_opening` (06.4, DEC-095 (c)): `UNLOTTED` lot kind, one per material.
  - `0057_phase06_count_entry_mark` (06.4 rework, REV-0641): count = stale if anything moved after submit.
  - `0058_phase06_integration` (06.6): `warehouse_input_signal` (append-only) and `warehouse_input_need`.
  - `0059_phase06_profile_revision_decision_guard` (06.6, PHASE_08 request).
  - `0060_dec015_matrix_v61` (06.8, after DEC-015): matrix v6.1 grants `warehouse.issue.post` (warehouse_officer,
    warehouse_manager) and `warehouse.opening.post` (owner_admin, warehouse_manager), the DEC-094 cells; owner exception
    31 → 32 pairs (`WIRING.md` §3).
  - `0061_dec017_matrix_v62` (06.8, after DEC-017 / DEC-098): matrix v6.2 grants `warehouse.receipt.post`
    (warehouse_officer, warehouse_manager) and adds `warehouse.gap.cancel` for warehouse_manager only (DEC-098 (a));
    still WITHHELD: `supply.requirement.run` (operation PLANNED) and `qa.material_hold.release` (PHASE_08 quality
    manager, DEC-143) (`WIRING.md` «Final wiring», «Gap fixes»).
- **Engine:** `backend/platform_core/warehouse/` (`gates`, `pure`, `postings`, `holds`, `separations`, `gaps`,
  `snapshots`, `machines`, `refusals`, `w6common`, `integration`, `reads`), `integration/phase06_import.py`,
  `integration/reconciliation.py`, `supply/requirements.py`, `material/exact_factors.py` (06.8); refusal golden
  `tests/golden/phase06_refusals.golden.json`; 52 PHASE_06 event types in 06.3 + 4 in 06.6 (`step-3/REPORT.md` §2,
  `step-6/REPORT.md` §2); price / tax words in the redaction deny-list. 06.8: every approved P0 is in
  `engine/rules._APPROVED_RULE_DECISIONS` (9 entries + DEC-094 matrix); `allocate_receipt` with auto-close at
  `qty_open = 0`; management command `propose_exact_unit_factors` (DEC-017 (b): ft → m 0.3048 and ft² → m² 0.09290304
  as PROPOSED rows, a second person approves).
- **API:** contract 0.15.0-draft → 0.16.0 (06.1) → 0.17.0 (06.4) → 0.18.0 (06.6) → 0.19.0 (06.8 decision wiring) →
  **0.20.0-draft** (06.8 final wiring): **87 PHASE_06 operations on 74 paths, 69 implemented, 18 kept PLANNED with a
  reason, 0 implemented operations with `x-aleekhan-blocked-by`** (`step-8/logs/docs_final_openapi_count.log`). New in
  06.8: `allocateGapReceipt` (`POST /warehouse/gaps/{id}/allocate-receipt`) and `listGapReceiptCandidates`. 06.8
  rework 1 → **0.21.0-draft** (REV-1100): the six PHASE_05 `x-aleekhan-provisional-by` markers became
  `x-aleekhan-decided-by`; no operation, path or schema change. Permission
  per action, fresh MFA, ETag / If-Match, Idempotency-Key (full-payload replay check, REV-0632), cursor pagination,
  request id, rate limit, problem+json. Shared hardening REV-0956 (`7a48187`): lone surrogate / NUL in a JSON body, a
  NUL cursor and JSON deeper than 64 levels answer 400 instead of 500 (`WIRING.md` «Hardening»).
- **UI:** `StockPage` (49), `SeparationPage` (18), `GapPage` (19), `RequirementsPage` (20), `MaterialQaPage` (24),
  `ImportsPage` (43), `ReconciliationPage` (44); one gating table `frontend/src/api/phase06.ts`; real calls for
  receipt, return, opening, reserve, issue, GAP allocation and cancel, lot grade, raw cells, snapshot accounting,
  reconciliation; stale banner; PLANNED operations shown as «هنوز در دسترس نیست» with the contract reason; unknown values
  «نامشخص» / «—»; no price anywhere; Persian RTL at 1440 / 1180 / 768 / 390. `000b4cc`: page 24 / 18 / 16 styling for
  the fidelity margin (`WIRING.md` «Fidelity fix»).
- **Integration (06.6):** consumer `warehouse.material_inputs`, retries with backoff, dead letter → lost input +
  global need, import retry on transient SQLSTATEs, Rahkaran conflict items in the PHASE_00 queue, public read
  `warehouse.reads.lot_quality_status`.
- **Security / ops (06.7):** `docs/security/PHASE_06_SECURITY_CHECKLIST.md`; privacy / permission grid; REV-0661,
  REV-0662, REV-0663 (`tools/run_logged.sh`); `job_status` block `warehouse_inputs`; grants for 0058; drill + rehearsal
  K / L; perf. 06.8: `roles_check.sh` and `drill_verify_phase06.py` know 0060 / 0061.

Details per step are in `step-1..7/REPORT.md` and, for 06.8, `step-8/WIRING.md`.

| Step | Commit(s) | Review | Verdict | Rework |
|---|---|---|---|---|
| 06.1 Discovery & Contract | `1880982` | `step-1/REVIEW.md` | PASS | 0 |
| 06.2 Database | `3d3ef04`, rework `ba9fbb5` | `step-2/REVIEW.md` (R1 REWORK REV-0611..0613 → R2 PASS) | PASS | 1 |
| 06.3 Domain Engine | `b309221`, rework `3afb13d` | `step-3/REVIEW.md` (R1 REWORK REV-0631..0635 → R2 PASS) | PASS | 1 |
| 06.4 Backend/API | `b82ce5d`, rework `5e6b1a5` | `step-4/REVIEW.md` (R1 REWORK REV-0641..0643 → R2 PASS) | PASS | 1 |
| 06.5 UI | `b7b5cf2`, rework `b19b437` | `step-5/REVIEW.md` (R1 REWORK REV-0651..0654 → R2 PASS) | PASS | 1 |
| 06.6 Integration | `53b24f7` | `step-6/REVIEW.md` | PASS | 0 |
| 06.7 Security & Ops | `8e328ce` | `step-7/REVIEW.md` | PASS | 0 |
| 06.8 Report & Review (+ decision wiring) | `90c3aa3`, `a987678`, `9d3177b`, `1cc482f`, `7a48187`, `809b72a`, `c3a92cc`, `6161e15`, `38cac85`, `38b24a9`, `000b4cc` (code), `887d637` (06.8 rework 1, code + docs); report commit by the orchestrator | `step-8/REVIEW.md` (pending) | — | — |

Decision commits are in `git log` (for example `afacf80`, employer final approval of all PROVISIONAL items).

## 3. Data integrity
- **No negative stock, no double reservation (Gate c, WH-02):** pure `Book` pre-check, then the 0052 triggers
  (`phase06_ledger_post`, `phase06_reservation_guard`) and the CHECKs on balances; real two-connection race tests;
  per-material stock lock (REV-0641).
- **Ledger is evidence:** append-only ledger, balances written only by triggers, no DELETE on PHASE_06 tables for the
  app role; an ISSUE is corrected by a RETURN, never a REVERSAL; a receipt allocated to a GAP is never reversed
  (REV-0611).
- **Idempotency:** every posting carries its key; same key + same full payload = replay, another payload = 422
  `IDEMPOTENCY_PAYLOAD_MISMATCH` and nothing written (REV-0632, REV-0637); the GAP allocation replays the same way
  (`test_api_phase06_flows.py::test_receipt_allocation_lowers_a_gap_and_closes_it_at_zero`).
- **Snapshot (WH-01, DEC-016 (c)):** only from a VALIDATED Rahkaran batch, accepted by a warehouse manager who is not
  the uploader after the totals check, never older than the accounted one, same date flagged; one accounted snapshot per
  batch; stale banner with its threshold basis (24 h TECHNICAL_DEFAULT, labelled).
- **Raw cells (WH-05, Gate a, DEC-101 (a)):** value, type, formula text and cached value stored, never evaluated,
  immutable; normalised value separate; `IGNORED_SENSITIVE` (price) columns never stored or staged.
- **GAP (WH-04, DEC-098 (a)):** falls only by allocations of real warehouse receipts of the same material, unit and
  exact grade / owner (DEC-096 (a)); closes automatically at zero in the same transaction; supply never posts stock;
  cancel only by the warehouse manager with a reason.
- **Opening (DEC-095 (c)):** one `UNLOTTED` lot per material from an accounted snapshot, once system-wide; a group
  count replaces it (total = counted, never unlotted + counted); `COUNT_STALE` if anything moved after the count.
- **Unit conversion (DEC-017 (b)):** only approved conversions are used; exact factors are proposals until a second
  person approves (`backend/platform_core/tests/test_dec017_exact_factor_proposals.py`); no factor invented.
- **Integration:** signals append-only, UNIQUE per (event, delivery); one OPEN need per target under concurrency; the
  consumer never changes another module's row; nothing is auto-repaired.
- **Codes and dates:** material / serial / BOM are FKs to the existing `varchar(14)` tables; all codes text (a numeric
  code cell is a row error); timestamps UTC.
- **No private data:** everything synthetic (`SYN-…`, year 2030); no factory value seeded.

## 4. Security evidence
- **Permissions:** matrix v6.0 (DEC-094 APPROVED) → v6.1 (0060) → v6.2 (0061), seeded with no user; every other role
  refused every PHASE_06 operation; WITHHELD operations (`supply.requirement.run`, `qa.material_hold.release`)
  refused to every role; fresh MFA over HTTP; maker ≠ checker on profile revision, snapshot accounting, count approval,
  opening, QA release, lot grade, reconciliation sign-off, unit-factor approval; Supply never posts a receipt,
  Warehouse never releases QA; GAP cancel only by the warehouse manager (`test_phase06_step7_privacy.py`,
  `test_api_phase06_contract.py`, `test_phase06_matrix.py`).
- **Field privacy:** blind count figures only for count approvers; raw cells and formula text only for
  `integration.raw_cell.read` holders; no price / tax / cost column; S1 event payloads (no quantity, code, name, grade
  or price).
- **Scans (full CI security stage on 887d637, `step-8/logs/ci_final/11_security.log`):** PASS: secret scan
  findings=0 (720 history commits scanned); runtime lock matches the venv; licences packages=32 pass=30 reviewed=2
  fail=0; pip-audit runtime lock no known vulnerabilities; npm audit 0 vulnerabilities. Unchanged policy items: the psycopg LGPL-3.0 reviewed
  exception still needs the auditor's sign-off; the dev/QA venv audit (`pip` 24.0) is informational, not a gate.
- **DB roles:** full CI ops stage on 887d637: `roles_check.sh` passed=292 failed=0 (`step-8/logs/ci_final/12_ops.log`);
  the earlier separate check of the read-first fix gave the same 292 / 0 (`step-8/logs/rolescheck_fix.log`, history).
- **Rahkaran read only:** drill invariant `rahkaran_stock_source_read_only` true after restore; invariant
  `matrix_v60_withheld_granted_to_nobody` true (final full CI ops stage on 887d637, `step-8/logs/ci_final/12_ops.log`; the 06.7 run `step-7/logs/ci/12_ops.log` is history).
- **Hardening REV-0956:** 30 new tests; the same HTTP tests fail with the fix stashed (8 failed)
  (`step-8/logs/hardening_new_tests.log`, `hardening_before_fix.log`).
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
| 06.8 decision wiring (`WIRING.md` §5) | pytest A–D (related), drill invariant probe | 142 passed + 2 failed (pin fixes, re-run 2 passed); 907; 147; 305 passed | `step-8/logs/wiring_pytest_a_…`, `wiring_pytest_a2_…`, `wiring_pytest_b_…`, `wiring_pytest_c_…`, `wiring_pytest_d_…`, `wiring_drill_invariant_probe.log` |
| 06.8 UI wiring (`WIRING.md` §7) | vitest; E2E phase06; fidelity 7 pages | 211 passed; 12 + 1 passed; 2 passed | `step-8/logs/uiwiring_vitest.log`, `uiwiring_e2e_phase06.log`, `uiwiring_fidelity_p06.log` |
| 06.8 hardening REV-0956 | new tests; before fix; envelope + contract | 30 passed; 8 failed (shows the bug); 1314 passed | `step-8/logs/hardening_new_tests.log`, `hardening_before_fix.log`, `hardening_envelope_contract.log` |
| 06.8 final wiring | pytest A–D; vitest; E2E phase06; fidelity 7 pages | 145; 916; 164; 333 passed; 219 passed; 12 + 1 passed; 2 passed | `step-8/logs/final_wiring_*.log` |
| 06.8 gap fixes | pytest A / B / C then re-runs; vitest; E2E; fidelity page 19 | 181 + 5 failed → 41; 5456 + 1 failed → 10; 86 + 1 failed → 87 passed; 221 passed; 12 + 1 passed; 2 passed | `step-8/logs/gapfix_*.log` |
| 06.8 GAP allocation | pytest A / A2, B + 1 failed → B2; vitest; E2E; fidelity page 19 | 5483; 12; 200 + 1 failed → 44 passed; 223 passed; 12 + 1 passed; 2 passed | `step-8/logs/gapalloc_*.log` |
| 06.8 fidelity fix (`000b4cc`) | lint; typecheck; vitest; E2E phase06 + phase04; enforced fidelity 30 pages | exit 0; exit 0; 225 passed; 19 + 1 passed; 2 passed, exit 0 | `step-8/logs/fidfix_lint.log`, `fidfix_typecheck.log`, `fidfix_vitest.log`, `fidfix_e2e_phase06_phase04.log`, `fidfix_fidelity_all30.log` |

**Caveats (honest):**
- The failures above were stale test expectations or a check in a new test, found inside the step, fixed in the same
  step and re-run; none is open. Each 06.8 wiring check ran on the related tests only (DEC-083); the whole suite runs
  in the final full CI (§5a, 887d637).
- The 06.7 CI security / ops stages ran on a tree with a test-only delta (REV-0671); the full CI of §5a supersedes them.
- Full CI: 13/13 PASS on 887d637 (§5a).

**Perf (06.7, `step-7/logs/perf_phase06.json`, TECHNICAL DEFAULT budgets, synthetic, not an SLA):** lots list p95
26.6 ms (5 000 lots), ledger 26.4 ms, availability (one unpaged list of 5 000 balances) 812.9 ms, import of a 5 000-row
workbook 16.61 s (budget 300 s). Perf stage of the final full CI on 887d637: 3 passed (`step-8/logs/ci_final/10_perf.log`).

**Skipped / not run:** no PHASE_06 golden test from private sources was run: cloud-vm has no `ALEEKHAN_PRIVATE_DIR`;
the golden import uses a synthetic workbook created by the test. No real Rahkaran export or XLSM was read.

### 5a. Full CI (DEC-083)
`bash tools/ci_local.sh`, all 13 stages PASS, exit 0, on ONE commit `887d637` (clean worktree; the artifacts stage
records `commit 887d6371747162e3404f0dc8940853c7fe6c80f6, modified tracked files: 0`). Batch 1 ran lint, type, tools,
unit; batch 2 ran migration through artifacts. Machine cloud-vm. Evidence: `step-8/logs/ci_final/summary.tsv` and one
log per stage (these files replace the earlier `ci_final` contents).

| Stage | Result | Log |
|---|---|---|
| lint | ruff: All checks passed; 824 files already formatted | `step-8/logs/ci_final/01_lint.log` |
| type | mypy: no issues found in 513 source files | `step-8/logs/ci_final/02_type.log` |
| tools | Ran 52 tests, OK | `step-8/logs/ci_final/03_tools.log` |
| unit | 3486 passed, 8 skipped, 26 deselected (skips: 7 private golden files not on cloud-vm, 1 clamd not configured) | `step-8/logs/ci_final/04_unit.log` |
| migration | ROUNDTRIP OK (schema diff empty); makemigrations: No changes detected | `step-8/logs/ci_final/05_migration.log` |
| contract | OpenAPI 3.1.0 0.21.0-draft valid; 20 passed | `step-8/logs/ci_final/06_contract.log` |
| authz | 4631 passed | `step-8/logs/ci_final/07_authz.log` |
| frontend | vitest 19 files, 229 passed; build OK | `step-8/logs/ci_final/08_frontend.log` |
| e2e | 68 passed + backend-down 1 passed | `step-8/logs/ci_final/09_e2e.log` |
| perf | 3 passed | `step-8/logs/ci_final/10_perf.log` |
| security | secret scan findings=0; licences packages=32 pass=30 reviewed=2 fail=0; pip-audit runtime lock clean; npm audit 0 | `step-8/logs/ci_final/11_security.log` |
| ops | roles passed=292 failed=0; backup / restore drill PASS; rollback rehearsal A–L PASS (failures: 0) | `step-8/logs/ci_final/12_ops.log` |
| artifacts | commit 887d637, modified tracked files 0; SBOM python (pip-audit CycloneDX) and frontend; dist hashed | `step-8/logs/ci_final/13_artifacts.log` |

Commits after 887d637 change only `control/` (decision log / addendum for DEC-155 and DEC-156, PROVISIONAL defaults
from PHASE_08 / PHASE_09, and the rendered status files) and these reports; no code changed after the CI. Earlier
CI runs (`38cac85` batch 1, `07013c9` batch 2, the 06.7 stages) are history only; this run supersedes them.

The mapping is in `TRACE_MAP.md`.

## 6. Demo / UI snapshots
- Screenshots from the real-backend E2E at 1440 / 1180 / 768 / 390: `reports/phase-06/step-5/screenshots/phase06-*`
  (28 PNG: stock, separation, gap, requirements, qa-materials, imports, reconciliation) and the backend-down screenshot.
  They show the 06.5 state; the 06.8 E2E runs are in the logs above.
- **Fidelity (DEC-061, ≥ 95 % at every width, no exception; weights and threshold unchanged):**
  - **Final (supersedes the runs below):** enforced run (`FIDELITY_ENFORCE=1`) on `887d637`, clean working tree: all
    30 pages pass at all 4 widths (≥ 95); lowest page 16 @768 = 95.20 (`step-8/fidelity_final_887/BASELINE.md`,
    `baseline.json`, `run_tail.log` rc=0).
  - PHASE_06 pages on 887d637 (1440 / 1180 / 768 / 390, min): 18 96.43 / 95.49 / 95.64 / 95.27 (95.27); 19 95.80 / 95.48 /
    95.95 / 95.34 (95.34); 20 95.75 / 95.64 / 95.35 / 95.65 (95.35); 24 96.41 / 95.99 / 95.84 / 95.96 (95.84); 43 97.75 /
    98.29 / 95.39 / 96.25 (95.39); 44 96.74 / 97.52 / 97.54 / 97.55 (96.74); 49 97.68 / 95.33 / 96.00 / 95.54 (95.33).
    Page 03 (PHASE_05 phone fix, REV-1101): 97.08 / 97.07 / 96.68 / 96.21.
  - History, superseded by the 887d637 run: the enforced 30-page run on `07013c9` failed one cell, page 24 @390 =
    94.999 (`step-8/fidelity_final/BASELINE.md`, `run_tail.log` rc=1); after the fix in `000b4cc` (`WIRING.md`
    «Fidelity fix») a run on `07013c9` plus the three frontend files that became `000b4cc` passed with minimum 95.17
    (page 05 @390) (`step-8/logs/fidfix_fidelity_all30_BASELINE.md`, `_baseline.json`).
- **UAT (DEC-152, employer 2026-12-24 11:35 UTC):** the employer's hands-on tests move to the pilot. Claude runs the UAT
  steps; hands-on testing of the PHASE_06 pages is done by Claude through the E2E `frontend/e2e/phase06.spec.ts`
  (12 tests, real backend, synthetic data; `step-8/logs/fidfix_e2e_phase06_phase04.log`; final full CI e2e stage on 887d637:
  68 + 1 passed, `step-8/logs/ci_final/09_e2e.log`).
  This is not employer UAT and is never recorded as an employer PASS. The Gate still needs the employer's own
  acceptance. Persian summary: `GATE_PACKET_FA.md` §7.

## 7. Issues / decisions
- **Gate precondition left:** only the employer's own Gate acceptance (never defaulted, DEC-068; DEC-152 does not
  replace it).
- **PHASE_06 P0 decisions, all APPROVED by the employer** (`control/PROJECT_STATUS.json`, `control/decisions/DECISION_LOG.md`):

  | Decision | Option | Date (UTC) | Meaning |
  |---|---|---|---|
  | DEC-094 | (a) | 2026-12-22 | matrix v6.0 with the new warehouse / QA / supply / data-integration roles |
  | DEC-095 | (c) | 2026-12-22 | opening from Rahkaran totals as one UNLOTTED lot per material, then counts in waves |
  | DEC-015 | (a) | 2026-12-23 | two separate figures (Rahkaran snapshot vs ledger), no negative stock |
  | DEC-016 | (c) | 2026-12-23 | warehouse manager accepts each export after the totals check; same date flagged; missing items only counted |
  | DEC-097 | (a) | 2026-12-23 | warehouse reserves specific lots per serial; system suggests nearest expiry, then oldest |
  | DEC-096 | (a) | 2026-12-24 | exact match only until the material grade list exists |
  | DEC-098 | (a) | 2026-12-24 | a GAP closes only by a warehouse receipt; warehouse manager may cancel with a reason |
  | DEC-017 | (b) | 2026-12-24 | units from the Rahkaran files; exact factors proposed, a second person approves |
  | DEC-101 | (a) | 2026-12-24 | every imported cell kept unchanged; formula text for three roles only; never run |
  | DEC-106 | (a) | 2026-12-24 | net requirement: gross need minus free eligible stock and open POs, no double count |

- **Provisional items:** all employer-facing provisional items were approved by the employer on 2026-12-24 08:23 UTC
  (`DECISION_LOG.md`); 06.8 rework 1 (REV-1100, contract 0.21.0-draft) brought the contract, code and UI labels in line.
  Parts never defaulted stay open: the DEC-014 FastTrack limit and freeze period (FastTrack approval stays closed),
  the DEC-088 parameter values and DEC-034 overtime (not counted until its rule is given); the DEC-016 snapshot age
  is a labelled TECHNICAL_DEFAULT. DEC-144 (a) is PROVISIONAL since 14:44 UTC as a PHASE_11 default; it does not
  affect PHASE_06. The 08:23 message did not cover the PHASE_06 Gate.
- **To confirm with the Gate acceptance (built, no DEC record of their own):** the 06.2 engineering choices (QA release
  / grade with MFA + business approval + four-eyes; an ISSUE corrected by a RETURN; DB guards that follow the
  recommended options); DEC-095 (c) follow-ups Q1–Q4 (`step-4/REPORT.md` §8; DECISION_LOG says "pending employer");
  mockup sign-off of pages 18 / 19 / 20 / 24 / 43 / 44 / 49 (DEC-061; no sign-off record); security checklist
  signatures and the psycopg LGPL exception (auditor).
- **P1 / P2 decisions still open that touch PHASE_06** (status file): DEC-099 OPEN (QA quarantine of incoming material;
  the PHASE_08 DEC-151 already says every material needs a recorded inspection before release), DEC-100 OPEN (browser
  upload and import profiles), DEC-102 OPEN (closing differences), DEC-103 OPEN (price confidentiality; no price is
  built), DEC-104 OPEN (suppliers and purchase follow-up), DEC-105 OPEN (P2: leather roll, remnant, FEFO), DEC-033
  PROPOSED (tool supply). No implemented operation is gated by them (`WIRING.md` «Final wiring»).
- **Known limits and follow-ups (`WIRING.md` open-point lists):**
  - Still PLANNED (no route): `startRequirementRun` / `listRequirementRuns` (input assembly not built); the 13 supply
    operations of DEC-104; `validateImportBatch`, `requestErpAdjustment`, `updateWarehouseLocation`; `reverseEntry` has
    no route.
  - DEC-017 (b): only ft → m and ft² → m² are pre-filled; the inverse m → ft is not (not an exact decimal); a rounded
    factor or a manual row needs the employer's choice.
  - No material lookup for warehouse roles: a first receipt of a material that has no lot yet cannot be picked in the
    receipt dialog (proposal: a narrow lookup for `warehouse.receipt.post` holders).
  - `closeGapCase` (and in practice `warehouse.gap.close`) is now redundant: a covered GAP is already CLOSED; it is gone
    from the page-19 UI; deprecating it needs a contract and matrix decision.
  - DEC-016 (c) is APPROVED, but the allowed snapshot age is still owed by the employer (24 h TECHNICAL_DEFAULT,
    labelled); the banner says so.
  - `qa.material_hold.release` and `qa.material_grade.set` belong to the PHASE_08 quality manager (DEC-143, DEC-151);
    release stays WITHHELD on this branch; grade set stays with `qa_inspector` until PHASE_08 matrix 8.0.
  - GAP event schemas `receipt_allocated` / `closed` were amended in v1 in place (no consumer outside the repo known).
  - Contract 0.20.0-draft was amended in place in the gap fixes; 06.8 rework 1 bumped it to 0.21.0-draft (REV-1100).
  - `docs/db/ERD.md` row of 0061 does not yet name `warehouse.gap.cancel`.
  - Supply engine not built; no UI for input freshness and the input-need queue (API only, 06.6);
    `getWarehouseAvailability` is one unpaged list; no bound on workbook cell count (REV-0674); Rahkaran conflict items
    are not closed automatically when a snapshot is superseded; page 24 inspections are PHASE_08; page 44 «نیازمند QA»
    has no contract field; page 19 priority has no approved rule.
- **Open review items (all P3; no P0 / P1 / P2 open):** REV-0601, REV-0603, REV-0614, REV-0656 (margins on 887d637: 95.84 on
  page 24 and 95.20 on page 16 @768), REV-0671 (superseded by §5a, 887d637), REV-0672, REV-0673, REV-0674.
- **Carried to staging / production:** break-glass, TLS / CSP / encrypted backups, artifact signing, scheduler on
  staging, worker isolation, RPO / RTO (checklist §8).
- **Private sources:** PHASE_06 discovery questions that need the Rahkaran export, warehouse workbook, count sheet,
  unit list and supplier list (`docs/discovery/PHASE_06_DECISION_INPUTS.md` §6) are to be read on Aio-Prog.

## 8. Rollback
- **Before production data:** `python manage.py migrate platform_core 0050_phase05_integration` (round trips in
  `test_phase06_migrations.py` and `test_phase06_matrix.py` (0060, 0061), rehearsal K / L in `step-7/logs/ci/rollback/`
  and again in the final full CI ops stage on 887d637, failures 0, `step-8/logs/ci_final/12_ops.log`), then revert the
  PHASE_06 commits.
- **Refusals by design (no silent delete):**
  - 0058 refused while a warehouse input signal or need exists (`PHASE06_INTEGRATION_ROLLBACK_REFUSED`);
  - 0056 refused while an UNLOTTED lot exists (`PHASE06_UNLOTTED_ROLLBACK_REFUSED`);
  - 0054 refused while a user holds a v6.0 role (`PHASE06_MATRIX_ROLLBACK_REFUSED`);
  - 0053 refused while any PHASE_06 row exists (`PHASE06_ROLLBACK_REFUSED`).
  - 0060 / 0061 reverse only their grants (and the 0061 catalogue row) and are not refused while users hold roles
    (`WIRING.md` §3).
  With PHASE_06 data the way back is restore from backup (`docs/ops/ROLLBACK.md` §3f, `docs/ops/BACKUP_RESTORE.md`
  §11).
- **Rule switches without a revert:** removing a line in `engine/rules._APPROVED_RULE_DECISIONS` closes that
  decision's gates again.
- **06.8 report only:** revert the report commit (no code, no migration).

## 9. Review request
The 06.8 review covers this report, `PHASE_REPORT.json`, `TRACE_MAP.md`, `GATE_PACKET_FA.md`, `step-8/REPORT.md`,
`step-8/WIRING.md` and the final full CI on 887d637 (§5a). Gate decision: employer only (never defaulted,
DEC-068).

## 10. Next step (proposal only)
After the 06.8 review: the employer's Gate decision for PHASE_06. PR and merge only after Gate acceptance.
