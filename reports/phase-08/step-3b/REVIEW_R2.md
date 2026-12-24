VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.3b, rework 1    COMMIT: 938aacda with da06f6d8 (round 1 reviewed 53ee25b6)
REVIEWER: aleekhan-reviewer, round 2 (independent, no source change), 2026-12-24. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1 is left. Both P1 of round 1 are closed. I found no way to count a piece twice through the commands of Quality.
Two new P2: the critical hold does not come back when the decision on the bad piece is reversed (REV-1340), and a decision on blocked goods can still get stuck after normal shipments (REV-1341).
Nothing is routed and nobody holds these permissions outside tests. Both P2 should be closed before the operations get routes (08.4).

## A. EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1320 | Closed for Quality | A decision whose booking Production reversed is refused; the test fails when I remove the rule. The question to PHASE_07 (a rule on its side) is open in notes §24 |
| REV-1321 | Closed | Notes §25; the conservation run compares every opened batch |
| REV-1322 | Closed | Middle gate and rework of returned goods are in the run; the helper finds the submission by its id |
| REV-1323 | Closed, by reading | `API_RUNTIME.md` is on the list in notes §19. The frontend tests I did not run |
| REV-1330 | Closed for the reported cases | P2 and P2b stay ON_HOLD. Rest: REV-1340, REV-1343 |
| REV-1331 | Closed | Stale inspection, hold and case versions are refused with 412 (tests). Rest: REV-1340, case 2 |
| REV-1332 | Closed for the reported case | P1 and P1b are refused at the decision. Rest: REV-1341 |
| REV-1333 | Closed | P4 is refused in DRAFT and SUBMITTED. Rest: REV-1344 |
| REV-1334 | Open on purpose | Waits for PHASE_07 (`production/start.py:83`); one held piece still stops every start in the batch |
| REV-1335 | Closed | Three tests; the defect code is now in the database too (P11) |
| REV-1336 | Closed | P8: refused in all three places |
| REV-1337 | Closed | P6 refused; the test fails without the check |
| REV-1338 | Closed | UNKNOWN instead of 403. Whose right counts is still to agree with PHASE_07 (notes §32) |
| REV-1339 | Closed | Notes, discovery and contract describe the new rule |

## B. NEW ISSUES
- REV-1340 [P2] `backend/platform_core/quality/services/goods.py` `_still_critical` — the critical hold does not come back when the decision on the bad piece is reversed.
  — repro (probe A, with SCRAP and with REWORK): 5 pieces, critical defect. D1 scraps the bad piece, a later clean inspection releases the other 4, batch CLEAR. Another manager reverses D1. The bad piece is undecided again, and the batch stays CLEAR, because the later clean decision still counts. That inspection never covered this piece. It can then be released on a further clean inspection.
  Case 2 (A2): D1 is reversed after the second inspection was submitted. The manager decides on the old version of that inspection, although 5 pieces are open now and not 4. Accepted, batch CLEAR, bad piece open. The quantity stays right.
  — why not P1: it needs a reversal with a reason and a file by a person who did not inspect, and the piece still needs a new inspection and decision.
  — expected fix: a clean decision ends the hold only while the decision on the critical inspection stands, or only when it was made after the last reversal in the submission. For case 2, a reversal raises the version of an open inspection of the same submission, or its decision is refused.
  — regression test required: A with SCRAP and REWORK, and A2.
- REV-1341 [P2] `services/blocked.py` `decide_blocked`, `goods.in_store`, notes §31 — the dead end of REV-1332 is still reachable after normal shipments. Quality sees only shipments under a permit; most goods need none.
  — repro (probe B): record of 10, 6 received, 4 of them shipped without a permit, hold, decision REWORK 6: accepted. Only 2 can be posted out. After that the hold cannot be lifted (BLOCKED_GOODS_STILL_OPEN), and when the customer sends back 2 of the shipped pieces, the count is refused (RETURN_QUANTITY_EXCEEDED). Without the blocked decision the same return is accepted (B2).
  The 4 pieces not yet received have a way out now: the correction.
  — why not P1: nothing is doubled and it needs a wrong number. But the system knows the right number in PHASE_09 and does not ask. Notes §31 tell PHASE_09 to check before **posting out**; that is too late.
  — expected fix: ask the stock of PHASE_09 through a port when the decision is made, or let another person end the part that is not posted out. The sentence "cannot be ended" is then to be changed. — regression test required: B.
- REV-1342 [P3] `production/interfaces.py` `open_returned_goods_rework`, notes §32 — after a decision on a wrong grade, Production opens rework up to the **whole counted** quantity, not up to the rework part.
  — repro (probe M): counted 4: rework 2, released 1, scrap 1. A direct call for 1 more piece of rework with the same decision is accepted; for 2 more it is refused. The released piece is then counted twice.
  Not reachable through the commands of Quality; it needs a lone call, which notes §25 forbid. It becomes important when Production accepts the warehouse officer with `hand_over`.
  — expected fix: one sentence in notes §32: compare `goods_decision` per outcome and source batch, RELEASED rows open nothing; PHASE_07 builds it with a test. — regression test required: M, on the side of PHASE_07.
- REV-1343 [P3] `services/dispositions.py` `reverse` — whoever found the critical defect may reverse a decision on somebody else's inspection of the same pieces, and by this end the hold alone.
  — repro (probe C): a clean decision stands, a later decision holds 3 pieces, batch ON_HOLD. The finder reverses that later decision: CLEAR, 3 pieces undecided. `decide` refuses him, `reverse` asks only `outsider`. The docstring of `critical_batch` says the opposite.
  — why P3: a clean decision of another person stands already, and the right to reverse is proposed for the quality manager alone. — expected fix: `decided_by_another` in `reverse` too. — regression test required: C.
- REV-1344 [P3] `services/dispositions.py` `deciding`, notes §33 — an inspector can replace his critical entry by a minor one before he submits, and the goods are then released (probe H, a return). Only a decision of another person does it, as intended, but nothing tells this person. The read `defects_found` returns both rows.
  — expected fix: a contract point in §33: the decision page shows a replaced critical entry. — regression test required: the answer of the read or route carries it.
- REV-1345 [P3] tests and rule of the long conservation run (section C, question 4) — expected fix: put the rule where it is followed (CI on a schedule, or the Gate list, and notes §25), and require "returned goods handed in" too.
  Also no test notices when an **earlier** clean decision ends the hold of a later critical finding (my weakened rule stayed green; the code is right, probe K). — regression test required: K.

## C. THE QUESTIONS OF THE BRIEF
**1. Earlier findings:** section A.

**2. Dead ends of the critical hold**
| Case | Result |
|---|---|
| Two people, one inspector and one manager | No dead end. The finder may inspect again, the manager decides (probe I) |
| The finder is the only one who may decide | Stops until another person has the right. This follows DEC-143. It applies to scrap as well, and to **every** person who found a critical defect on these pieces. With one quality manager who inspects himself, there is no way on |
| All pieces to rework | Batch CLEAR; the pieces come back under a new number and are inspected and decided normally (probe J) |
| Return with 1 critical and 4 good pieces | The good ones are not released directly; the whole count goes to rework or scrap (probe G). There is a way out through rework, but not the one of DEC-150. For goods sent back by a customer not even that works until PHASE_09 is connected. Both are declared. Business question below |
| Wrong entry | Replace, submit, another person decides |

**3. `goods_decision` and STORE_BLOCKED after a wrong grade**
- Quantities: right. Counted 4 (rework 2, released 1, scrap 1): Production opened 2 and 1, the port gives the same rows (probe E).
- Not twice: a second decision is refused; taking the receipt back is refused by Production; receiving again and reversing are refused.
- Together with blocked goods: 5 blocked leave room for a count of 1, not 4; at the end 6 of 6 (probe F).
- People: inspector and submitter are refused. The port only reads and carries the decider. Production does not use it yet, see REV-1342.

**4. Short conservation run:** the sums are checked in every run; only the demand that each rare step occurs is gone below 40 seeds. That is acceptable, because each rare step has a direct test.
The rule for the long run is not enough: it stands only in REPORT §12. Notes, CI and the Gate list do not have it, and nobody is told when it was not run. In my short run no wrong grade occurred (0 of 6 seeds), and it passed.
I ran 40 **other** seeds (5000 - 5039): 230 decisions, every rare step occurred, no wrong sum.

**5. New ways:** stale view REV-1340 (case 2); own work REV-1343; counting twice only by a lone call, REV-1342. The case follows its actions without making the person who checks an effect an editor: he may still verify (probe D).

## D. CHECKS
- R01 ✔ nothing in `control/` or `handoff/`; the change of `production/ports.py` is declared.
- R02 ✔ no invented value; interim rules are marked. DEC-149 and DEC-150 are quoted as approved; `control/` of this branch does not hold these decisions, I rely on the brief.
- R03 ✔ 0805 changed in place, announced in notes §24; round trip 0 lines and `makemigrations --check` clean (logs 09, 03 read).
- R04 ✔ no doubling through the commands; REV-1341 is a dead end, not a wrong sum.
- R05 ✔ weakened rules, see E; REV-1340 and REV-1345 open.
- R06 ✔ no route in this step; versions checked per command.
- R07 n/a no UI step.
- R08 ✔ secret scan 0 (log 13 read); my search of the diff found no password or token.
- R09 ✔ Quality writes no table of Production.
- R10 n/a
- R11 ✔ rollback by revert; databases with an earlier 0805 must be created again.
- R12 ✔ logs exist, my repeats agree. They were made on "da06f6d8 + rework 1330, uncommitted".
- R13 ✔ notes, discovery, contract updated.
- R14 n/a left to the employer.

## E. RUN BY ME (copy of 938aacda; databases test_rev1 and test_rev2)
| Check | Result |
|---|---|
| Engine, returns, review, rework, pure tests, conservation with 6 seeds | 146 passed |
| Product races (both files), schema, conservation with 6 seeds | 89 passed |
| Engine services, planned contract | 85 passed |
| Conservation, 40 other seeds | passed |
| Probes of round 1 | P2, P2b, P6, P8, P9, P11 as wanted; P1, P1b, P4 stop at the new refusal, as wanted; P10 unchanged (REV-1334). P3 now sends the current inspection version by itself, so it says nothing; the test for 412 does |
| New probes A - M | as described above |
| Weakened rules, 9 of my own | 7 noticed. 2 not: REV-1345, and one without effect (a critical inspection cannot be cancelled) |
| ruff, format; mypy on `quality` and `production` (67 files) | clean |

Probes and logs: `/tmp/p08/rev2b/`, not in the repository. My two databases are dropped.

## F. NOT RUN
Full suite (DEC-083); the PHASE_08 tests not named above; the PHASE_07 tests, contract and event tests of other phases, migration round trip, `makemigrations --check`, secret scan, 80 seeds (logs read); the implementer's 20 weakened rules; the frontend tests; no new race test of my own; no test against PHASE_09, and none against the PHASE_07 side of `goods_decision`, which does not exist yet; no golden test with factory data.

EMPLOYER ATTENTION (برای تصمیم کارفرما، مانع این گام نیست):
۱) در کالای برگشتی، اگر حتی یک قطعه عیب بحرانی داشته باشد، الان همهٔ قطعات همان برگشت باید بازکاری یا ضایعات شوند. آیا قطعات سالم بعد از بازرسی دوباره، بدون بازکاری آزاد شوند؟ پیشنهاد: بله، مثل تولید (DEC-150).
۲) هر کس عیب بحرانی را ثبت کند، دربارهٔ همان قطعات تصمیم نمی‌گیرد. پس دست‌کم دو نفر با اختیار تصمیم کیفیت لازم است، اگر مدیر کیفیت خودش هم بازرسی می‌کند.
