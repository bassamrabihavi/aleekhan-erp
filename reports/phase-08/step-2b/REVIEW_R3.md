VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.2b, rework 2    COMMIT: 054e9757 (parent e2896af6; d1b113c0 adds only the sha to REPORT.json)
REVIEWER: aleekhan-reviewer, round 3 (independent, no source change), 2026-12-24. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1 is left. REV-1310 is closed. My own search found no way, through the commands as agreed, to get more pieces than were submitted.
One P2: if Production books or takes back a decision without Quality, our tables notice nothing. No code does this today, but it has to be written down for step 08.3 and for PHASE_07 before the engine is built.

## A. EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1310 | Closed | (a), (b), (c) refused with and without Production. Three weakened rules (no Production, another id, not booked) each turned a test red |
| REV-1311 | Closed | Rework comes back in the conservation test, and it counts from rows. It turned red without the reversal rule and without the withdrawal rule. Limits: REV-1322 |
| REV-1312 | Closed here | Notes §24 has both points and "sent to PHASE_09". The sending itself, and the text in the PHASE_09 branch, I did not check |
| REV-1313 | Closed, (a) and (b) | Tests and 5 weakened rules, all red |
| REV-1314 | Closed for the UI, open for the documents | See REV-1323 |

## B. ISSUES
- REV-1320 [P2] `backend/platform_core/migrations/0805_phase08_product_quality_guards.py`, `phase08_disposition_complete`; `REPORT.md` §11 "Not visible"; notes §24 and §25
  — the rule P08-INV-31 is checked only when Quality writes. Production alone can still take a decision back or book one.
  — repro (`/tmp/p08/rev3/probes/test_r3.py`):
  (B) Production takes a RELEASED decision back alone. The record stays ACTIVE and still reports 10 receivable. New inspection, packing and receipt are refused, so the pieces are blocked, as the report says. But a permit use of 5 is accepted.
  (B8 - B10) if Production then also books a REWORK decision alone and the pieces come back, Quality releases them again: 20 ACTIVE and 20 permit uses from 10. Receiving the second 10 is refused. "Blocked, not doubled" is right for the reversal alone, not for this.
  (C1, F1) our decision is accepted although Production has already taken the same decision back, in the same transaction or earlier. The rule looks at the booking and not at its reversal.
  — why not P1: no code outside the tests calls these functions, there is no HTTP operation, the functions need the right of Quality, and it takes two calls that the agreement forbids. The state after a lone reversal can be repaired: our reversal with the same id is accepted (B6, BB5).
  — why P2: two of the three cases that the tables cannot see stand only in the report. The notes tell the engine what the database refuses, not what it does not refuse.
  — expected fix: (1) `ck_quality_disposition_booked` also refuses when Production has reversed the decision; (2) in notes §24 for PHASE_07 and §25 for step 08.3: only the engine of Quality calls these functions, always with its own rows, and a lone reversal is repaired with the same id; correct the sentence in the report;
  (3) decide with PHASE_07 whether a rule on its side (booking without a decision of Quality) is wanted. — regression test required: C1 or F1, and the lone reversal with its repair.
- REV-1321 [P3] notes §25 — the quantity with which rework of returned or blocked goods is opened: `PHASE_08_DISCOVERY.md` §4.1 says which quantity to pass, but nowhere outside the report is it said that no table checks it.
  — repro (`probes/test_cons.py` H): a return of 6 is decided RELEASED 6, Production opens 6 as rework of the same return, Quality releases them again: accepted, 6 pieces too many.
  — expected fix: one line in §25 for `decideReturnDisposition` and the blocked goods. — regression test required: in 08.3, the opened quantity equals the REWORK and SCRAP parts of the decision.
- REV-1322 [P3] tests — (a) two parts of the new rule are not tested: comparing the source (UNDECIDED or HELD), and that the booking belongs to the same submission. Both weakened rules stayed green in the `rev1310` tests.
  (b) the test helper `Goods.rework` returns the wrong submission when there are several gates or batches (it takes a place in one list and reads it in another order): 24 and 83 times in my two walks. In today's tests, with one gate, it is right.
  (c) the conservation test has no middle gate and no rework of returned goods; the report says so. My walk covers both. — expected fix: two cases more, read the new submission by its id. — regression test required: the tests themselves.
- REV-1323 [P3] `docs/api/openapi-draft.yaml` (lines 335, 25820, 50561), `docs/security/PHASE_06_SECURITY_CHECKLIST.md` line 31, `docs/security/PERMISSION_MATRIX_DRAFT.md` line 625, `docs/api/API_RUNTIME.md` line 673 — still say that the hold release is withheld from every role. The first three are declared in notes §19 for the integration; `API_RUNTIME.md` is on no list.
  The new branch of the page for the quality manager (`HoldEnd`, "not built yet") has no unit test. — expected fix: add `API_RUNTIME.md` to the list, one test. — regression test required: that one.

## C. THE QUESTIONS OF THE BRIEF
**Is P08-INV-31 correct?** Yes. It closes the case that a decision taken back by us is booked later, and it follows the agreement (same transaction, same id).

**Does it fit PHASE_07 as it is?** Yes. I called the real services `apply_quality_disposition` and `reverse_quality_disposition` with our rows, all four outcomes, two grades in one decision, held pieces decided later. It works in both orders, our rows first or Production first, because Production runs only its own deferred rules early.
It also works for the batch of returned goods, up to receipt and a second return. The implementer's tests use the books of Production and not these services; my run closes that gap. The commit changes no file of PHASE_07.

**Dead ends?** None found. What Production refuses has a way out:
- packed pieces: take the packing entry back, then the reversal (run: accepted; DEC-117 lets the production manager do it later). Or withdraw and correct downwards, or hold;
- held pieces decided later: reverse the later decision first (run: accepted);
- rework that came back: decide on the new submission;
- a new consequence: whoever submitted the pieces in Production cannot decide in Quality either, because Production refuses it. That is intended there.

**The three cases that the tables cannot see**
| Case | Result | Written where it will be seen? |
|---|---|---|
| Raw receipt under a held or withdrawn record | accepted by the tables, as said; the port refuses | Yes, notes §24 |
| Production reverses alone | blocks; doubles only with a second lone booking | **No**, REV-1320 |
| Quantity of rework of returned or blocked goods | not checked, doubles if wrong | Partly, REV-1321 |

**More pieces than submitted?** My walk now has a middle gate, rework of decisions, rework of returned, blocked and wrongly received goods, and reversals with and without Production. It counts from raw rows. 90 walks (45 seeds, with and without the middle gate): 0 violations.
In the walks the splitting of records and customer returns with rework were rare (8 and 11 times). Four sessions at once, 4 runs with rework and reversals: exactly 20 of 20 each time, permits kept, 13 to 28 deadlocks per run (raw statements without the full lock order; known, notes §24).

**Do the tests fail when the rules are weakened?** 11 of 11 of the implementer's weakened rules that I repeated turned red. Of 4 of my own, 2 show a gap (REV-1322) and 2 say nothing against the tests: that conservation test always books its decisions, and for held pieces Production refuses as well.

**Frontend and matrix.** The text matches 0803: only `quality_manager` holds `qa.material_hold.release`, and whoever applied the hold does not release it. Type check and the gating test pass.

## D. CHECKS
- R01 ✔ nothing in `control/` or `handoff/` changed; edits of PHASE_06 files are declared.
- R02 ✔ no new business rule; the interim rules are still marked as such.
- R03 ✔ migration tests passed (own run); round trip 0 lines (log 08 read).
- R04 ✔ no doubling through the agreed commands; REV-1320 for step 08.3.
- R05 n/a no engine in this step.
- R06 ✔ no new operation; permission text matches 0803.
- R07 n/a no UI step; text change only, Playwright not run.
- R08 ✔ secret scan 0 and roles check 418 / 0 (logs read); a search of the changed files found no password or token.
- R09 ✔ Quality only reads tables of Production.
- R10 n/a
- R11 ✔ the change of 0805 in place is announced in notes §24.
- R12 ✔ logs exist and my repeats agree. `orchestrator_6` to `_8.log` name neither command nor tree.
- R13 ✔ Discovery and notes updated; REV-1320, -1321, -1323 are open.
- R14 n/a left to the employer.

## E. RUN BY ME
| Check | Result |
|---|---|
| Product rework and race tests | 53 passed |
| Product schema, matrix PHASE_08, interfaces PHASE_07, migrations PHASE_08 | 120 passed |
| Probes A - I (services, lone Production, dead ends, returned goods) | as described above |
| Own walk, 90 walks | 0 violations. An earlier short run showed 2; the cause was the helper of REV-1322 (b), and with the right submission they were gone |
| Parallel runs, 4 | 4 passed, total 20 of 20 |
| Weakened rules, 11 + 4 | 11 red; 4 stayed green, see C |
| ruff, format, mypy (643 files), makemigrations --check | clean |
| Frontend type check, `phase06.gating.test.ts` | clean, 9 passed (Node 22) |

Scripts and logs: `/tmp/p08/rev3/`, not in the repository. My two databases are dropped.

## F. NOT RUN
Full suite (DEC-083); PHASE_08 engine and API tests, `roles_check.sh`, `db_roundtrip.sh`, secret scan, conservation with 250 seeds (logs read); the other 109 weakened rules; the other frontend tests, lint, Playwright; backup drill; golden tests with factory data; a real deadlock of two returns.

EMPLOYER ATTENTION: این گام تصمیم تازه‌ای از کارفرما نمی‌خواهد. پنج قاعدهٔ موقت و دسترسی مشاهدهٔ مدیر کیفیت، که در بازبینی دوم (REVIEW_R2.md) آمده، هنوز منتظر تأیید است.
