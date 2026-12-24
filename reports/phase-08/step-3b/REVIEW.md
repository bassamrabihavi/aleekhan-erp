VERDICT: REWORK (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.3b    COMMIT: 53ee25b6 (parent d1b113c0; 46fdb2e5 adds only the sha to REPORT.json)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-24. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No way found to count a piece twice through the engine, and the booking with PHASE_07 holds. Two P1 remain: one inspector alone ends the hold of a critical defect (REV-1330), and a return is decided on content that the manager has not seen (REV-1331).
Nobody holds these permissions outside tests and nothing is routed, so no live data is at risk. The hold rule is being changed now, and that change makes REV-1330 worse.

## A. ISSUES
- REV-1330 [P1] `backend/platform_core/quality/services/goods.py` `critical_batch` (`status__in=("SUBMITTED", "DECIDED")`) — the hold of a critical defect ends when a later inspection is only **submitted**. No second person decides anything. This is against DEC-143 and against "a critical defect always holds the work" (DEC-149, PROVISIONAL).
  — repro (probe P2): 5 pieces, critical defect, decision SCRAP 1, state ON_HOLD. The **same** inspector starts a second inspection, records nothing and submits it: the batch answers CLEAR and Production may start.
  (P2b) Decision HOLD 5 instead: after such an empty inspection `critical_batch` is False with 5 pieces still held. Today the wide rule for held pieces hides this. With held pieces only, the batch is free.
  `test_a_critical_defect_always_holds_the_work` asserts this behaviour (same inspector `w.m`, then CLEAR).
  — expected fix: the hold ends only by a decision of another person: the open pieces are decided, or a later inspection without a critical finding is DECIDED. A piece in HOLD is not such an end.
  — regression test required: P2 and P2b stay ON_HOLD until the decision.
- REV-1331 [P1] `backend/platform_core/quality/services/returns.py` `decide_return` — `expected_version` is the version of the return request only. Values, defects, files, proposal and submission raise the version of the inspection, not of the request. The module text of `inspections.py` promises the opposite ("nobody submits or decides on content that he has not seen").
  — repro (P3): the manager reads the return while its inspection is an empty DRAFT (request v2, inspection v1). The inspector records a MAJOR defect on both pieces and submits (request v2, inspection v7). The release of both pieces with the old version is accepted.
  — expected fix: the command also takes the version of the inspection, or every write of the inspection raises the version of its return. — regression test required: P3 is refused with 412.
- REV-1332 [P2] `backend/platform_core/quality/services/blocked.py` `decide_blocked` — it accepts more pieces than the store has received, and such a decision can never be finished or taken back.
  — repro (P1): record of 6, 2 received, held, decision REWORK 6 accepted. 2 are posted out. Then lifting the hold (BLOCKED_GOODS_STILL_OPEN), receiving the other 4, withdrawal, reversal and correction are all refused, and Production refuses to post out more than was received (RETURN_EXCEEDS_RETURNED_QTY).
  Four good pieces are stuck for ever after one wrong number.
  — why not P1: nothing is doubled, and it needs a wrong entry. — expected fix: at most net received minus what is gone already; and a way to end the part that is not posted out (or a written decision that there is none).
  — regression test required: P1, also with nothing received.
- REV-1333 [P2] `backend/platform_core/quality/services/inspections.py` `cancel_inspection` — for a **return**, an inspection with a critical finding can be cancelled, also after submission and by the inspector who found it. A new clean inspection then releases the goods.
  — repro (P4): cancel accepted, second inspection without the defect, release of the 2 pieces accepted. The manager is not told of the first finding.
  The code says this on purpose ("a product inspection ... is not cancelled"), but the report does not name the gap. — expected fix: the same rule as for products, or a return with an earlier critical finding needs a second inspector or shows the finding to the decider.
  — regression test required: P4.
- REV-1334 [P2] `backend/platform_core/production/start.py:83`, `facts.py:154`, `preview.py:144` — Production has a wide rule of its own: `units_held > 0` stops every start in the batch, whatever Quality answers.
  So the change that is under way in Quality does not give DEC-150 its effect alone: one held piece still stops the good ones.
  — repro (P10): 1 held, 4 released, Production reads `units_held` = 1; the PHASE_07 test case `{"units_held": 1}` expects BATCH_ON_QUALITY_HOLD (passed in my run).
  — expected fix: agree with PHASE_07 and change both sides together. Held pieces are not in the input of the next operation in any case (`units_waiting`). — regression test required: a start through the services with 1 held and 4 released pieces.
- REV-1335 [P2] tests — engine rules without a test that notices their loss (section B). Needed: unapproved defect code on blocked goods; a reversal without a file; a correction by the person who inspected.
  The first one has **no** rule in the database behind it.
- REV-1336 [P3] `dispositions.py` `_lines`, `blocked.py` — a case (NCR) of another serial or a closed one is accepted on a decision line and on blocked goods; `apply_hold` refuses the same reference. — repro: P8. — expected fix: one shared check. — regression test required.
- REV-1337 [P3] `returns.py`, `records.py` — who submitted the pieces in Production may not decide them (`DECIDER_IS_SUBMITTER`), but he may release the same pieces when they come back (P6); for rework or scrap of the same return Production refuses him. By reading, withdrawal and correction do not check it either.
  — expected fix: the same check, or one line in the notes that it is meant so. — regression test required.
- REV-1338 [P3] `services/holds.py` `quality_hold_state`, lot part — for a caller without `qa.material_hold.read` it raises 403 instead of answering UNKNOWN. When the material port is connected, an operator's start and the list of start blockers (`preview.start_blockers`) fail with 403. Declared in the report §4 and notes §32, but without an owner.
  — expected fix: decide with PHASE_07 before the material port is connected. — regression test required: an operator's start with a lot.
- REV-1339 [P3] documents to change with the narrower hold rule: notes §26 rule 6, `PHASE_08_DISCOVERY.md` l.204-206, `docs/api/planned/phase-08.yaml` `hold_read_rule` and `critical_defect_rule` (it repeats REV-1330: "until a later inspection without one is submitted"); N8-5 becomes DEC-150 in `gates.py`, notes §26 and §29 and the decision inputs.

REV-1320 and REV-1321: the engine calls Production only with its own rows and passes the quantity of the part. That is what the notes ask of it. I leave both open for the work that is running.

## B. THE 12 UNDETECTED RULES
I repeated all 12 against **both whole test files** (48 tests), not only the named test. All 12 stay undetected.
| Rule removed in the engine | What refuses instead | Test needed? |
|---|---|---|
| a later critical inspection clears the batch | nothing; that inspection holds the same open pieces itself | No, same result. Look again after REV-1330 |
| defect code not approved | database for finding, decision line and return part; **nothing for blocked goods** (P11: accepted) | **Yes**, for `decideBlockedGoods` |
| INV-11 who inspected decides | database, for decision, reversal, withdrawal, correction, hold and blocked goods | No for the rule. A **correction** by an inspector is asked by no test: **add it** |
| INV-06 more than undecided or covered | database, same reason | No |
| Q1 permit named for the same grade | database, same reason | No |
| Q1 lines of one decision add up on the permit | database counts row by row | No |
| Q3 inspected without a standard | database, same reason | No |
| a middle gate proposes a grade | database, same reason | No |
| higher grade by correction | database, same reason | No |
| correction of another quantity | database: too many at once, too few in `settle` | No |
| parts of a return do not sum up | database, in `settle` | No |
| part names a record of another return | database, same reason | No |

"No" means that the refusal and its reason stay the same and nothing is written. Only the field name in the answer is lost, and no test looks at it.
My own mutants, 9: 2 detected (defect of materials; return decision without its first checks, noticed by the test for critical defects; the inspector is refused by the database there). 7 not:
- a reversal without a file: the database refuses at the end, but its rule is not in `_DB_RULES`, so the clear reason is lost. **Test needed.**
- the other 6 (grade that the standard does not name, covered quantity, hold lifted by its applier, open blocked goods, inspector on blocked goods, inspector on a correction) have the same rule in the database, with a mapped reason.

## C. WHAT ELSE DEPENDS ON THE WIDE HOLD RULE
1. The hold of a critical defect: REV-1330. Fix it in the same change.
2. Production's own rule: REV-1334. Without it the change has no effect on a start.
3. Handing on to another line and submitting to Quality (`transfers.not_on_hold`) use only our answer. They become free with the change, as DEC-150 wants.
4. A **product hold** (on a release record): with a narrow rule Production may start packing these pieces, because its books call them good. Receipt stays refused by the state of the record. Packed pieces can no longer be un-decided (DISPOSITION_IN_USE); withdrawal and correction stay possible. Say in the notes whether that is wanted.
5. Three tests assert the wide rule: `test_held_pieces_hold_the_batch`, `test_a_hold_stops_receipt_and_start_and_is_lifted_once`, `test_a_critical_defect_always_holds_the_work`.

## D. THE OTHER QUESTIONS OF THE BRIEF
| Question | Result |
|---|---|
| One transaction with PHASE_07, same id | Holds. A refusal of Production leaves nothing; a decision that is not booked is refused before the commit |
| Counting twice | Not found. Second call, other body, old and new version all refused or answered from the store (P9). Posting out more than was received is refused by Production (P1b). Conservation test passed |
| Lock order and races | Order is enforced in code; 14 race tests passed. By reading: a critical finding does not take the batch lock, so a start at the same moment counts as earlier |
| Idempotency | Same key and body: stored answer; other body: refused. The calls for PHASE_09 are idempotent on their own ids |
| Audit and events | Events carry ids and states only. The audit row holds the reason text and no figures; the figures are in the append-only rows |
| Quality port, unknown goods | Unknown batch: UNKNOWN (test). Unknown lot: UNKNOWN by reading. No right on lots: 403, REV-1338 |
| Permit use | Booked once per shipment line, other quantity refused, room given back after a wrong entry |
| Open questions N8-4, N8-7, DEC-019 Q4, Q5 | Closed or without a command; no command applies them. Calibration is recorded and refuses nothing |
| Grades | Same or higher is free, lower only with the named permit; no standard, no grade. Followed |
| DEC-149 | Marked PROVISIONAL in code, contract and report. The hold itself: REV-1330, REV-1333 |

A consequence to know: Quality is connected from start-up on, so a batch answers CLEAR although nobody can use Quality yet. Before, the answer was UNKNOWN and stopped a start. The material port still stops it today.

## E. CHECKS
- R01 ✔ nothing in `control/` or `handoff/`; edits of other phases are declared in REPORT §6.
- R02 ✔ no invented value; interim rules are marked. REV-1330 and REV-1333 fall short of decided or provisional rules.
- R03 n/a no migration; `makemigrations --check` clean (log 03 read).
- R04 ✘ REV-1332 (dead end); otherwise atomic, no duplicate found.
- R05 ✘ REV-1330, REV-1335.
- R06 ✘ REV-1331; no route in this step, permissions per command present and not granted.
- R07 n/a no UI step.
- R08 ✔ secret scan 0 (log 10 read); my search of the diff found no password or token.
- R09 ✔ Quality writes no table of Production; it calls its interface.
- R10 n/a
- R11 ✔ rollback by revert, no migration.
- R12 ✔ logs exist, my repeats agree. They were made on "d1b113c0 + working tree", before the commit.
- R13 ✔ notes, contract, discovery updated; REV-1339 open.
- R14 n/a left to the employer.

## F. RUN BY ME (worktree at 46fdb2e5, databases test_rev1 and test_rev2)
| Check | Result |
|---|---|
| Product engine, returns, pure engine tests | 88 passed |
| Product races, conservation (6 seeds), PHASE_07 floor services and pure engine | 181 passed |
| Probes P1 - P11 | as described above |
| Weakened rules: the 12, and 9 of my own | 12 undetected; 2 of 9 detected |
| ruff, format; mypy on `quality` and `production` (67 files) | clean |

Probes and logs: `/tmp/p08/rev1/`, not in the repository. My two databases are dropped.

## G. NOT RUN
Full suite (DEC-083); the 369 other PHASE_08 tests as a whole, the contract and event tests, the 80 seeds, the other PHASE_07 tests, secret scan, `makemigrations --check` (logs read); the 33 weakened rules that the report calls detected; no test against the code of PHASE_09; no new race test of my own; no golden test with factory data.

EMPLOYER ATTENTION: این گام تصمیم تازه‌ای از کارفرما نمی‌خواهد. DEC-149 (فهرست عیب و توقف کار با عیب بحرانی) هنوز موقت است و منتظر تأیید کارفرما است؛ اجباری بودن پروندهٔ NCR برای عیب بحرانی هم جزو همان سؤال است.
