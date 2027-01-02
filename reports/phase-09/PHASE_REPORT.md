# PHASE REPORT — PHASE_09 Finished Goods & Dispatch (DRAFT)

```
PROJECT: Aleekhan
PHASE: PHASE_09 (انبار محصول، ارسال جزئی و بستن سریال)
COMMIT SHA: PENDING. This draft describes f0f48e49 (09.7c). Full CI: PENDING (section 5a).
BRANCH/PR: claude/project-thread-3syo2e (PR only after Gate acceptance)
STATUS: PARTIAL — built ahead of the formal start, which is PENDING; every review verdict is advisory. Not ready for the Gate (section 7)
TIME OF REPORT (UTC): 2027-01-02, draft of step 09.8
IMPLEMENTER: Claude Code (aleekhan-implementer); verification and step reports by the orchestrator; machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0; no private source read in PHASE_09; merged: PHASE_08 at beea2c7c (with PHASE_07 612dd5e9 and PHASE_06 up to 0063). After this draft: PHASE_08 at 56c992fe in 53943732 (0810, 0811; notes §44)
```

The word PENDING marks every place that is written again after: the formal start, the merges of newer PHASE_07 and PHASE_08, step 09.7d (cancel of a count), the
permission matrix with DEC-019, and the full CI. Paths that start with `step-` are under `reports/phase-09/`.

## 1. Purpose & acceptance IDs
PHASE_09 takes the goods that QC released into the finished goods store, sends them to the customer in parts, and closes the serial when its full quantity has left:
- receipt with a count, discrepancies, an append-only stock ledger, moves, blocked goods, blind periodic counts;
- Rahkaran sales issues (typed, read only towards Rahkaran), shipment plans, match by a second person, pick, departure, result at the customer, correction, reconcile;
- returns of five origins (refused, after acceptance, wrong departure, wrong receipt, wrong grade) through quarantine and QC;
- closing and re-opening of a serial, and the delivery states of the serial and its order; planning and material separation count only what is still owed;
- pages 26 and 27; changes on pages 29 and 33.

Acceptance (`TRACE_MAP.md` §3): FG-01 and FG-02 (both P0) are DONE in tests. The four clauses of the Gate sentence passed once together on `f0f48e49`: 5 passed
(`step-8/logs/gate_sentence.log`). The general Gate conditions are **not** met: DEC-019 (P0) is open, no permission matrix exists, no full CI ran, PHASE_07 and PHASE_08 are not accepted.

## 2. Actual changes (whole phase)
- **DB:** migrations 0900–0910, temporary numbers (PENDING renumbering); 0900 depends on `0811_phase08_matrix_v82` since 53943732, on 0809 in the state described here (PENDING: changes with the merges). 16 tables.
  - `0900_phase09_dispatch_core`, `0901_phase09_dispatch_core_guards`, `0902_phase09_dispatch_core_rollback_guard`: locations, sales documents, shipments (5 tables).
  - `0903_phase09_fg_stock`, `0904_phase09_fg_stock_guards`, `0905_phase09_fg_stock_rollback_guard`: receipts, discrepancies, ledger, balances, counts (6 tables).
  - `0906_phase09_delivery`, `0907_phase09_delivery_guards`, `0908_phase09_delivery_rollback_guard`: picks, proofs, returns, closeout (5 tables).
  - `0909_phase09_delivery_status`: delivery states of serial and order; replaces functions of PHASE_02, 05, 06 and 07; brings older departures along.
  - `0910_phase09_frozen_allocations`: two guards of PHASE_05 (0047) accept repeated planned work of a machine that is out of use.
  - Nothing is seeded, no permission either. PENDING: a migration of 09.7d and the seed of the matrix.
- **Engine:** `backend/platform_core/dispatch/` (rules, commands, refusals, partners, services), `backend/platform_core/commercial/fulfilment.py`; changes in `backend/platform_core/planning/`.
- **API:** `backend/platform_core/api/phase09/`: 51 operations on 44 paths (`docs/api/planned/phase-09.yaml`), 7 with a fresh second factor. In the product all answer 403.
  `docs/api/openapi-draft.yaml` is unchanged: PENDING merge of the fragment, and of the texts for PHASE_02 and PHASE_05 in the notes §35, §37, §41.
- **UI:** `frontend/src/pages/FinishedGoodsPage.tsx` (26), `frontend/src/pages/DispatchPage.tsx` (27) with their dialogs; pages 29 and 33 show what has left and the lowest quantity.
- **Integration:** calls into PHASE_02, 07 and 08 in one transaction; events in the outbox. No import, no job, no consumer: staging, retries and backoff do not apply as built.
- **Security / ops:** checklist, privacy tests, `no-store`, drill and rehearsal with PHASE_09 rows, roles check, perf.

| Step | Commit(s) | Review | Verdict (advisory) | Rework |
|---|---|---|---|---|
| 09.1 Discovery & Contract | `eeca1c2` | `step-1/REVIEW.md` | PASS (round 4) | 1 |
| 09.2 Database, A / B | `3147ab4` / `becc236` | `step-2/REVIEW.md`, `step-2b/REVIEW.md` | PASS / PASS | 0 / 1 |
| 09.3 Domain Engine, A / B | `f1c1a4c` / `dc310d4e` | `step-3/REVIEW.md`, `step-3b/REVIEW.md` | PASS / PASS | 0 |
| 09.4 Backend/API, A / B | `b705da7` / `a8bbd92a` | `step-4/REVIEW.md`, `step-4b/REVIEW.md` | PASS / PASS | 0 |
| 09.5 UI, A / B | `e50c8bc` / `043be848` | `step-5/REVIEW.md`, `step-5b/REVIEW.md` | PASS / PASS | 0 |
| 09.6 Integration and follow-ups b – e | `4973ebb9`, `76a7b43c`, `aebcb80e`, `0f9ed872`, `4eaac57c` | `step-6/REVIEW.md`, `step-6b/REVIEW.md`, `step-6c/REVIEW.md`, `step-6d/REVIEW.md`, `step-6e/REVIEW.md` | PASS (each) | 0 |
| 09.7 Security & Ops and follow-ups b, c | `350c4b9b`, `cef90330`, `a60e8af9`, `f0f48e49` | `step-7/REVIEW.md`, `step-7b/REVIEW.md`, `step-7c/REVIEW.md` | PASS (each) | 0 |
| 09.7d cancel of a count | PENDING | PENDING | PENDING | PENDING |
| 09.8 Report & Review | PENDING | PENDING | PENDING | PENDING |

## 3. Data integrity
- **Never more than ordered, never more than released:** judged by the engine and again by the database under row locks; race tests with two connections: 169 passed (`step-7-merge2/logs/03-p09-races.log`).
- **Ledger is evidence:** append-only; balances are written only by triggers; the application role has no UPDATE or DELETE on it: roles check passed=487 failed=0 (`step-7/logs/03_roles_check.log`).
- **No reversal in place (DEC-129):** a wrong departure or receipt goes back through quarantine and QC.
- **Idempotency:** each write carries a key; the same message again answers the stored result and posts nothing (FG-02).
- **Four eyes:** who entered a document does not match it; who counted does not approve. Exception that is open: the manager corrects his own delivery result (REV-1904).
- **Serial and order:** the state follows the quantities in the same transaction; a forgotten step is refused at the commit.
- **Dates:** stored in UTC; the day of a departure is that of Tehran. Quantities are whole pieces.
- **No private data:** everything is synthetic.

## 4. Security evidence
- **Permissions:** none seeded; every operation answers 403 in the product, and a test fails if the pick or departure permission appears before DEC-019 is approved. The test
  "every role × every operation" does not exist and cannot before the matrix (PENDING).
- **Privacy:** the receiver is stored masked and shown in one answer; no contact data or price in the contract; the book stock is hidden from who counts a place (DEC-188, PROVISIONAL).
  **Open:** the production answers of PHASE_07 still tell the received quantity (REV-1961).
- **Scans:** secret scan with history, licences, pip-audit, npm audit: PASS (`step-7/logs/06_security_scan.log`), before `350c4b9b`. PENDING repeat in the full CI.
- **DB roles:** the check has not run since 0910 replaced two functions. PENDING repeat.
- **Checklist:** `docs/security/PHASE_09_SECURITY_CHECKLIST.md`, findings F-1 to F-10; the three signature rows are blank.

## 5. Test evidence
Newest run per group. They ran on different states (`TRACE_MAP.md`, Evidence sets), so together they do not prove one commit.

| Group | Result | Log |
|---|---|---|
| Gate sentence | 5 passed | `step-8/logs/gate_sentence.log` |
| Engines, status, delivery planning, rules | 388 passed | `step-7-merge2/logs/01-p09-engine.log` |
| Races | 169 passed | `step-7-merge2/logs/03-p09-races.log` |
| Schema | 155 passed | `step-7-merge2/logs/04-p09-schema.log` |
| API, privacy, contracts | 191 passed | `step-7-merge2/logs/05-p09-api.log` |
| Blind count, privacy, contract, delivery flows | 72 passed | `step-7c/logs/30-orch-blind-privacy-contract.log` |
| Migrations of PHASE_09 with 0910 | 13 passed | `step-6d/logs/02_phase09_migrations.log` |
| Migrations of PHASE_03 / 04 / 05 / 06 | 5 passed / 4 passed and 5 passed (two parts) / 5 passed / 9 passed | `step-7-merge2/logs/1003-migrations.log`, `step-7-merge2/logs/1004a-migrations.log`, `step-7-merge2/logs/1004b-migrations.log`, `step-7-merge2/logs/1005-migrations.log`, `step-7-merge2/logs/1006-migrations.log` |
| Planning | 106 passed; 57 passed after REV-1966 | `step-7c/logs/31-orch-planning.log`, `step-7c/logs/36-orch-rev1966.log` |
| PHASE_08 products / PHASE_07 | 170 passed / 126 passed | `step-7-merge2/logs/06-p08-product.log`, `step-7-merge2/logs/09-p07.log` |
| Matrices and events | 65 passed | `step-7-merge2/logs/07-matrix-events.log` |
| vitest, whole frontend | 409 passed | `step-7c/logs/34-orch-vitest.log` |
| E2E PHASE_09; backend down | 23 passed; 1 passed | `step-7c/logs/40-orch-e2e-phase09.log` |
| E2E PHASE_07 / PHASE_02 | 36 passed / 10 passed | `step-6/logs/65_orch_e2e_phase07.log`, `step-6b/logs/41-orch-e2e-phase02.log` |
| Drill / rehearsal | PASS / PASS (failures: 0) | `step-7-merge2/logs/12-drill.log`, `step-7-merge2/logs/13-rehearsal.log` |
| Perf of phases 05 and 09 | 4 passed | `step-7c/logs/35-orch-perf.log` |

**Caveats (honest):**
- Failed runs are kept in git and explained in the step reports: stale expectations, a fixture, a changed tree, time limits.
- On the state this draft describes (`f0f48e49`) three tests were **red**, as they had been since `cef90330` (also on `a60e8af9`): they compare the views of the engine with the contract and did not know `hidden_by_count`. They are in `test_phase09_stock_engine.py`, `test_phase09_delivery_engine.py` and `test_phase09_engine_services.py` (`step-7d/REPORT.md`). Only the tests were wrong. The 388 passed above is older than that change. They are green since `afc5c925`: `step-7d/logs/30-orch-all-a.log` (366 passed, 1 failed: the third one, before its correction), `31-orch-all-b.log` (317 passed), `32-orch-races.log` (172 passed), `33-orch-rerun.log` (1 passed).
- `step-6c/logs/08_static_final.log` ends with exit=1: a mypy error in a file of step 09.7 that was being written in the same tree. The later static runs are clean (`step-6d/logs/09_static.log`, `step-7c/logs/09_ruff_mypy.log`).
- The mutation runs are of 09.2 to 09.4; 0909, 0910, the blind count and the planning changes had none.
- The fixes of REV-1901, 1905, 1906, 1911 … 1915, 1921 … 1923, 1925 … 1932, 1965 and 1966 were checked by the orchestrator, not by a second independent review.

**Perf (`step-7/logs/02_perf_phase09.json`, technical default, synthetic, no SLA):** 1,440 shipments and 11,361 ledger entries; slowest read `listReceivableReleases`, p95 539.5 ms, budget 5,000 ms.

**Skipped / not run:** golden tests from private files (not on this machine); the other E2E suites on the last state; real phones and Edge; anything that needs a staging server.
There is no skipped or expected-to-fail test in the PHASE_09 files.

### 5a. Full CI (DEC-083)
PENDING. No log shows a complete run of `bash tools/ci_local.sh` on a PHASE_09 state (only its security stage, in 09.7). It has to run on one clean commit after the merges, 09.7d and the renumbering.

## 6. Demo / UI snapshots
- Screenshots at 1440 / 1180 / 768 / 390 from the real backend: `step-5/screenshots/`, `step-5b/screenshots/`, `step-6/screenshots/`, `step-6b/screenshots/`, `step-7c/screenshots/` (hidden quantities).
  They show different builds. PENDING: one set on the final commit.
- Fidelity (DEC-061): the newest enforced run passed (`step-7c/logs/41-orch-fidelity.log`, 2 passed), without figures in the log. The last figures in git (`step-5b/fidelity/BASELINE.md`, modified tree on `8a68ba5f`):
  page 26 97.1 / 96.4 / 96.7 / 95.6, page 27 96.3 / 95.6 / 96.0 / 95.4. PENDING: new baseline on the final commit, all pages.
- The mockups of pages 26 and 27 are DRAFT and exist for 1440 only. Labels that are not built: «افزودن نمونه», «فاکتور», «صدور فاکتور».
- Nothing is ready for a hands-on test by the employer: without the matrix nobody sees the pages.

## 7. Issues / decisions
- **Before a Gate packet can be written:** formal start; Gates of PHASE_07 and PHASE_08; DEC-019; the matrix with its seed and grid test; merges; 09.7d; renumbering; texts of CHANGELOG, ERD, event catalogue and contract; full CI; REV-1961.
- **Decisions:** table in `TRACE_MAP.md` §8. Approved: DEC-020, 107, 108, 109, 125 … 132, 148, 155, 157. **Open: DEC-019 (P0).** **Provisional: DEC-188.**
  The status file and log of this branch are older than the answers to DEC-155 and DEC-157 and do not have DEC-188; the newer log is on `claude/project-thread-gezt1z`. PENDING merge.
- **Questions for the employer that have no rule:** found pieces (N9-16, card not sent); correcting one's own entry; how late an entry may be; personal data in reasons and how long proofs are kept; old picks;
  six order questions of 09.6; when past work leaves the plan and what "started" means; cancel of a count (PENDING 09.7d).
- **Open findings:** REV-1902 (P2), REV-1961 (P2), REV-1904 (P3; P2 as F-3), REV-1903 (P3), REV-1955 (P3, shared helper), REV-0978 (b) (P3). No P0 or P1.
- **Known limits:**
  - Events of a departure do not ask planning for a new schedule; a stored run is refused as stale.
  - No list of decisions on blocked goods: the id is typed by hand, and no page shows it. Quality asks `free_in_store` and `blocked_pieces_gone` since 09.7e (notes §44).
  - A document in conflict, an old pick and an open return are reported to nobody; no scheduled comparison of ledger and balance (F-9).
  - `getFgSummary`, `listReceivableReleases` and `listFgCounts` cost more with more releases or counts; measure with real numbers before the pilot (F-7).
  - Orders that were half delivered before the go-live are entered with the remaining quantity (DEC-109): add it to the pilot checklist.

## 8. Rollback
- **Before PHASE_09 data:** `python manage.py migrate platform_core 0811_phase08_matrix_v82`, then revert the commits. Round trips: `test_phase09_migrations.py`, rehearsal (failures: 0). PENDING: the target changes with the merges.
- **Refusals by design:** 0902, 0905 and 0908 while their rows exist, 0909 while a serial or order is in a delivery state; all say `PHASE09_ROLLBACK_REFUSED`. Then the way back is a restore (`docs/ops/ROLLBACK.md` §3g, `docs/ops/BACKUP_RESTORE.md` §12).
- **0910 is never refused;** after its reverse new planning runs fail while a retired machine has planned past work.
- **Without a revert:** `FG_COUNT_HIDES_STOCK = False` ends DEC-188. While no permission is seeded, nobody can write PHASE_09 data.
- **This report only:** remove `TRACE_MAP.md`, `PHASE_REPORT.md` and `step-8/`.

## 9. Review request
PENDING. Not submitted: this is a draft.

## 10. Next step (proposal only)
Finish 09.7d, merge PHASE_07 and PHASE_08 after their PASS, connect REV-1961, renumber, run the full CI, then write this report again. Gate decision: employer only (never defaulted, DEC-068).
