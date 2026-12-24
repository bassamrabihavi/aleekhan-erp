VERDICT: REWORK (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.2b, rework 1 and the merge of 1382cc0    COMMIT: 376003ff (parents 7660262, 1382cc0; d7d69b75 adds only the sha)
REVIEWER: aleekhan-reviewer, round 2 (independent, no source change), 2026-12-24. Synthetic data, no trigger switched off except to change the order's required grade (N3). ALEEKHAN_PRIVATE_DIR not set.

One P1 is left, REV-1310: the reversal of a QC decision does not look at what Production has already done with the pieces. It gives 20 active, and 20 shipped, pieces from 10 submitted.
The rest of the rework holds: every round 1 sequence is refused, and my own model found no other way in 240 random runs and 4 parallel runs. The merge and the migrations are clean.
No engine or port uses the tables yet, so no running data is wrong. The fix is one rule and its tests.

## A. EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1286 | Closed | 0803 `EXTRA_GRANTS`; my database at head: `qa.material_hold.release` is held by `quality_manager` only. HTTP test: inspector 403, who applied it 403, manager 200 |
| REV-1290 | Closed | Probes P1, P2, P2b and P6 refused (`ck_quality_release_record_named`); race test both ways passed |
| REV-1291 | Closed | P4, P5 and P12 refused; second open notice on one receipt blocks the count (N5) |
| REV-1292 | Closed | P3, P3b refused; N8, N9 refused beyond the record |
| REV-1293 | Closed | P7 refused. See REV-1313 for a dead end |
| REV-1294 | Closed | P8 refused |
| REV-1295 | Closed | Tests present and green; mutation log 10a read |
| REV-1296 | Closed | P9, P10 refused |
| REV-1297 | Closed, INTERIM | P11 refused |
| REV-1298 | Closed | `phase08_lock_batches`, code read; lock test passed. A real deadlock of two returns was not produced, and the report says so |
| REV-1299 | Closed | Later correction, whole; test passed |
| REV-1300 | Closed for this step | `apply_fg_receipt` refuses held, withdrawn, closed; joint test passed. The port is not connected. PHASE_07 has still to confirm the edit |

## B. ISSUES
- REV-1310 [P1] `backend/platform_core/migrations/0805_phase08_product_quality_guards.py`, `phase08_disposition_reversal_guard` — a decision can be reversed after its reworked pieces came back as a new submission and were released. The old submission is then open again. The same happens at a gate in the middle, after the pieces went on to the final gate.
  — repro (`/tmp/p08/rev2/test_new.py` N1, `test_n1b.py`), each step accepted:
  (a) submit 10, REWORK 10, booked in Production, rework completed: submission 2; release 10. Reverse the first decision, release 10 again on submission 1: 20 ACTIVE from 10.
  (b) the same with grade A and a permit of 20: 10 + 10 permit uses accepted, 20 shipped from 10.
  (c) middle gate releases 10, final gate releases 10, middle decision reversed and the 10 scrapped: 10 usable and 10 scrapped from 10.
  — what limits it: Production's engine refuses its own reversal (`reverse_disposition`, run: refused) and the second receipt. The agreement puts both reversals in one transaction, but nothing in the database asks for Production's.
    The facts are visible (`production_rework_order.disposition_id`, `returned_qty`, `work_started`; `production_qc_disposition_reversal`), so this is not a case that only another phase can refuse. Same class as REV-1290, therefore P1.
  — expected fix: at commit, a reversal of a decision that Production has booked needs Production's reversal of the same decision with the same id. That covers rework, later operations and replaced scrap together.
  — regression test required: (a), (b), (c), the allowed case (both reversals in one transaction), and a rework step in the conservation test.
- REV-1311 [P2] `tests/test_phase08_product_rework.py`, `World`; `REPORT.md` §4 and §10 — the conservation test and the claim are wider than what is tested. Rework never comes back in it, and `reverse` takes REWORK out of the "gone" count, so it cannot see REV-1310.
  "Not decided" and "rest" are read from `phase08_open_quantity` and `phase08_record_balance`, the functions under test. — expected fix: add the rework step; count both from the lines and rows; correct the text of the report. — regression test required: the test itself.
- REV-1312 [P2] `docs/discovery/PHASE_08_INTEGRATION_NOTES.md` §24 — the new facts for PHASE_09 are written, but not where that phase looks. Its branch (8de112d7) already has tables 0900 - 0902 and a list "what PHASE_08 announced", `PHASE_09_INTEGRATION_NOTES.md` §26. The two duties themselves are already in its own Discovery: shipping only from stock (INV-09-03, -04) and `returnFgReceipt`
  "only while all its goods are still in stock and unpicked" (§7.4). They are not built yet. What is wrong or missing there:
  (a) its point 5, "received + closed ≤ quantity", is no longer enough: returned, blocked and wrongly received pieces count too, so it must use `release_facts(...).receivable_quantity`;
  (b) 0804 and 0805 changed in place: databases that merged 6190f9e must be created again. "PHASE_09 has no tables" (`REPORT.md` §4) is true for this branch only.
  — expected fix: send both points to PHASE_09 and note in §24 that they were sent. — regression test required: in PHASE_09.
- REV-1313 [P3] 0805, `phase08_returnable` — two dead ends; no wrong sum.
  (a) GRADE_ERROR return counted, then the receipt taken back: the return cannot be decided any more, although the notes say an undecided return keeps its room (N2: refused, `part_of_record`). Way out only by lifting the hold and receiving again.
  (b) a record with a permit, the order later asks for the lower grade: the permit use is refused, the goods ship without one, and then no customer return is possible (N3: refused, `counted`). Not reachable today, the order has no such step.
  — expected fix: (a) write it in §24 for `returnFgReceipt` (goods of a counted return are in quarantine, not in stock), or refuse it; (b) let PHASE_09 book the use, or accept the return. — regression test required: both.
- REV-1314 [P3] `frontend/src/api/phase06.ts`, `MaterialQaPage.tsx`, `openapi-draft.yaml`, `PHASE_06_SECURITY_CHECKLIST.md` — still say that the hold release is granted to nobody; since 0803 this is wrong. Declared in notes §19, not done. — expected fix: change the four together before the branch goes to users. — regression test required: `phase06.gating.test.ts`.

## C. THE QUESTIONS OF THE BRIEF
**Counting.** Own walker with its own count (raw tables and shipped pieces, no `phase08_*` function for the sums), with returns in stages, two records in one return and notices that end with zero: seeds 1000 - 1239, 0 violations. Four sessions at a time on the same records,
4 runs: total exactly 20 of 20 each time, permits kept, 14 to 17 deadlocks per run (my raw statements do not all lock the batch first; declared in notes §24).

**Does the conservation test test the database?** Mostly yes. Refusals and rows come from PostgreSQL, and three rules that I weakened (blocked goods not counted, named record withdrawn, wrong receipt not counted) each turned it red. Limits: REV-1311.

**"Only PHASE_09 can refuse two cases."** Right for both: a shipment without a permit leaves no row here, and a receipt taken back does not say that its goods left. It is not the whole list: REV-1310 is a third case, and the database can refuse it.
Blocking or returning goods without a permit that never left the store also depends on the stock ledger; notes §24 says that. Visibility: PHASE_09 has both duties in its own Discovery (§7.4, INV-09-03, -04); one outdated point, REV-1312.

**The merge.** I repeated the automatic merge and compared: 15 conflicts, all resolved with both sides kept. Nothing of `control/` or `handoff/` differs from 1382cc0.
- No check of another phase is weaker. The test edits follow the merged matrices. `test_phase06_engine_services.py` now compares only the decisions that PHASE_06 asks for, which is right after the merge.
- `production/ports.py`, `interfaces.py`: two fields with defaults and two added refusals, before the old checks, which all stay. A repeated call for a known receipt still answers as before. Safe; PHASE_07 confirms.
- `production.batch.read` for `quality_manager`: needed, because `_batch()` refuses his disposition otherwise. It only reads; it also opens the line board and the cutting board. `qa_inspector` has the same since 7.0. DEC-143 does not name it: tell the employer with the matrix.

**Migrations.** Own round trip head → 0703 → head: 0 lines of difference in the schema (39133 lines) and in roles, grants and permissions, also against a fresh 0703. `roles_check.sh`: 418 passed, 0 failed.

**Interim rules.** Marked INTERIM and "not an employer decision" in 0805, Discovery, notes §25 and the report. They are not in the decision log; no employer answer is claimed. N8-2 is called PROVISIONAL in §25 without an entry in the log of this commit.

## D. CHECKS
- R01 ✔ no diff in `control/`, `handoff/` against 1382cc0; edits of other phases are declared.
- R02 ✔ cautious rules named as interim; see EMPLOYER ATTENTION.
- R03 ✔ keys, checks, round trip 0 lines.
- R04 ✘ REV-1310.
- R05 n/a no engine in this step.
- R06 ✔ no new operation; the hold release is limited to one role, MFA, maker is not checker.
- R07 n/a
- R08 ✔ roles_check 418 / 0; secret scan: log read only.
- R09 ✔ Quality writes no table of another phase; the PHASE_07 edit waits for its confirmation.
- R10 n/a
- R11 ✔ rollback guard test passed.
- R12 ✘ REV-1311 (claim wider than the test). The 250-seed run has no log; the report says so.
- R13 ✘ REV-1312, P2.
- R14 n/a left to the employer.

## E. RUN BY ME
| Check | Result |
|---|---|
| Round 1 probes, 19 | 15 refused as they should be; 3 of the other 4 are known and handled elsewhere (P07 tables, dead end), 1 is empty |
| New probes N1 - N9, N1p, N1m | N1, N1p, N1m accepted wrongly; N2, N3 dead ends; the others right |
| Own walker, 240 seeds; parallel runs, 4 | 0 violations; 4 passed |
| Product rework, races, schema; matrix PHASE_08 | 116 passed |
| Matrix PHASE_06 and PHASE_07, table list | 22 passed |
| Migrations PHASE_07 and PHASE_08, privacy PHASE_06 | 37 passed |
| PHASE_08 table and engine races | 19 passed |
| Conservation test with 3 weakened rules | red 3 of 3 |
| ruff, format, mypy (643 files), makemigrations --check | clean |
| Round trip, roles_check | 0 lines; 418 / 0 |

Scripts and logs: `/tmp/p08/rev2/`, not in the repository. One run of three files together with the migrations hit my time limit and was repeated in parts.

## F. NOT RUN
Full suite (DEC-083); other tests of PHASE_01 - 07, contracts, route parity and BOLA (logs read); PHASE_08 API and engine tests except races; `db_roundtrip.sh`; round trip to 0057; the mutations of the implementer;
backup drill, frontend, Playwright; secret scan; golden tests with factory data; a deadlock of two returns.

EMPLOYER ATTENTION (پیشنهادها فعلاً موقت اجرا شده‌اند و تصمیم کارفرما نیستند):
- تعداد شمرده‌شدهٔ برگشتی بیشتر از تعداد اعلام‌شده باشد: تا روشن‌شدن اختلاف ثبت نشود؟ (پیشنهاد: بله)
- بالابردن گرید کالای آزادشده فقط با بازرسی دوباره؟ (پیشنهاد: بله)
- بازرس همان کالا توقف آن را برندارد؟ (پیشنهاد: بله)
- گرید نهایی فقط وقتی همهٔ مشخصه‌ها اندازه‌گیری شده و در حد مجاز باشند؟ (پیشنهاد: بله)
- آزادسازی کالایی که مشتری برگردانده، دیگر باطل نشود و فقط متوقف شود؟ (پیشنهاد: بله)
- مدیر کیفیت می‌تواند بچ‌ها و تابلوی خط تولید را ببیند (فقط مشاهده)؛ تأیید همراه ماتریس دسترسی.
