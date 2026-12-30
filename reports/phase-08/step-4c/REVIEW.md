VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.4c (merge of PHASE_07; files of records, holds and reversals; compulsory standard; Persian texts; DEC-162)    COMMIT: 21d864ec, merge 7c5baf5e (reviewed at aa222187)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-30. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1. One P2: a remnant escapes DEC-162. The report declares it as a gap; it must be closed or answered by the employer before the Gate.
REV-1370 to 1373 of the previous review are being fixed elsewhere and were not looked at.

## A. ISSUES
- REV-1380 [P2] `migrations/0809_phase08_count_raises_released_lot.py:29-30` — a count that adds to a remnant holds nothing, whatever the amount.
  — DEC-162 (a) as logged: "when an approved count adds quantity to an already released material lot, the whole lot is held". A remnant of an inspected lot is a RELEASED lot, but it has no quarantine hold and no inspection of its own, so the function leaves it out. The reason given (INTERIM rule 7: "no earlier inspection that the surplus could go past") does not fit it: it is RELEASED only because its parent was inspected.
  — repro (own probe, through the services): lot received, inspected, released; a remnant of it; a count finds 500 where the books say 0. Result: remnant RELEASED, 0 holds, the 500 can be reserved.
  — why not P1: declared in report §5, notes §47 and as question 1; a count needs a counter and another approver with MFA; the rule is PROVISIONAL.
  — expected fix: treat a remnant whose parent was in quarantine or inspected like the parent. The release rule of 0807 must follow, otherwise another person lifts that hold at once without an inspection. Or the employer says that remnants are free. — regression test required: surplus on a remnant is held, and the hold is not lifted without an inspection.
- REV-1381 [P3] `quality/services/standards.py` `product_standard_in_force` — its two limits have no test.
  — I weakened it twice: (1) a standard for another kind of product counts too; (2) a standard of another customer counts too. Both times `test_phase08_product_engine.py`, `..._engine_returns.py` and `test_api_phase08_products.py` stayed green (78 passed each).
  — either error would stop all inspections of a customer who has no standard: the inspector must name one, and the database refuses every one he can name. The present code is right by reading and agrees with the rule in 0805. — expected fix: tests only. — regression test required: a standard of another customer, and one of another product kind, do not make the field compulsory.
- REV-1382 [P3] DEC-162 has no test over HTTP. `test_api_phase06_flows.py` approves only a count without a difference; the new tests call the service. — expected fix: one approval over HTTP with a surplus by `warehouse_manager`, who has no right to apply a hold: 200, lot ON_HOLD, body as in the contract. — regression test required: that one.
- REV-1383 [P3] wording.
  1. DEC-156 is called PROVISIONAL and unanswered in `services/lots.py:6`, `lot_models.py:12`, `inspection_views.py:8`, 0807, the contract (among others line 10875) and notes §34. According to the brief the employer approved (b) on 2026-12-30. The decision log on the branches that I can read still says PROVISIONAL, so I could not confirm it. Correct the texts once the log is merged; `test_api_contract_planned_phase08.py:696` pins the old wording.
  2. The code, 0809 and notes §47 and §50 name REV-1351 only; the number DEC-162 is missing. The contract text for the two PHASE_06 operations and the rows for `ROLLBACK.md` and `ERROR_CODES.md` are only proposed in the notes, not entered.
  3. `labels08.ts:5`: `LOT_INSPECTION_REQUIRED` reads "this lot is not released without an inspection". A count that is refused with the same code (Quality not connected, or the trigger of 0809) shows that sentence too, which does not explain it. Rare.
  4. The three orchestrator logs hold only the last lines, without the command or the files that ran.
  — regression test required: none, except the pinned wording in 1.

## B. THE MERGE (7c5baf5e)
Nothing of either side is lost.
- 566 files changed on our side and 456 on the other since the common base, 22 on both. Of the files changed on one side only, a single one differs in the merge: `test_phase04_dec011.py`, the pinned head, as reported.
- All 12 conflicts read in the re-merge diff. `_within` counts both ways goods reach a decision (REV-1215) and keeps our limit of posted pieces; `QcRelease.state` and `receivable_qty` are kept.
- One test of ours was replaced by theirs for the same rule (`test_goods_that_leave_the_store_in_parts_...`); it covers nothing posted, partly posted and more than posted.
- `control/` changed only by the incoming branch.

## C. CHECKS
- R01 ✔ the step touches nothing in `control/` or `handoff/`; the changes in `warehouse/` are the ones notes §47 lists for PHASE_06.
- R02 ✔ DEC-162 is marked PROVISIONAL, DEC-019 Q5 stays open (the system names no standard). REV-1380 and REV-1383.
- R03 ✔ 0809 has no table and no row, reverses cleanly (migration tests repeated); `makemigrations --check`: no changes.
- R04 ✔ hold, suspended reservations, audit and events are in the transaction of the count; the trigger refuses every other writer. Units of work are serialised by the audit chain lock; race with a reservation repeated in both orders.
- R05 ✔ the rule stands once, in the database. Own probes: two raises give one hold; a raise after the new inspection holds again; pieces lowered by one count and found by a later one hold the lot (cautious side); a raise that is reversed leaves the lot on hold until inspected.
- R06 ✔ six new reads: contract parity, permission, 403, 404 for a file of another record, attachment only (repeated).
- R07 n/a no page; the texts only. 92 reasons and one of PHASE_06, no earlier text changes (test repeated).
- R08 ✔ files only CLEAN and at most S2, every download audited; no quantity, lot number or reason in the events of the hold; secret scan log 0 findings.
- R09 ✔ the warehouse asks through its port and never imports Quality; Quality writes no stock table.
- R10 n/a
- R11 ✔ way back written in notes §47 and §50. No load test.
- R12 ✔ the counts in the report agree with the logs; what I repeated agrees too. The three failures are explained rightly.
- R13 ✔ planned contract and notes follow the code, except REV-1383.
- R14 n/a left to the employer.

## D. RUN BY ME
| Check | Result |
|---|---|
| New count tests, lot races, product API, planned contract | 76 passed (248 s) |
| PHASE_07 interfaces and matrix, `test_phase04_dec011.py`, events | 88 passed (352 s) |
| Migrations of PHASE_08, product engine, returns | 64 passed (381 s) |
| ruff, format, mypy (701 files), `makemigrations --check` | clean |
| Frontend: type check; lint of `src/lib` and the new test; the new test file | clean; 3 passed |
| Own probes on counts | 6 (remnant, lowering reversed, two counts, raise reversed, second raise, raise after inspection), results above; they print and assert nothing |
| Own weakened rules | 2, neither detected (REV-1381) |

Probes and weakened rules ran in a separate copy, deleted afterwards. Logs of the two first runs: `/tmp/p08/rev4c/`.

## E. NOT RUN
Full suite (DEC-083). Only the logs were read for: migration tests of PHASE_03 to 07, the full round trip, `roles_check.sh` (437 passed), conservation (80 seeds), the APIs and services of PHASE_06, the PHASE_08 matrix, the whole frontend suite, the secret scan and the 15 weakened rules of the implementer.

## EMPLOYER ATTENTION
- اگر شمارش، موجودی «باقیمانده»ی یک لات بازرسی‌شده را بیشتر کند، اکنون هیچ توقفی ثبت نمی‌شود. پیشنهاد: باقیمانده هم مثل لات اصلی تا بازرسی تازه متوقف شود.
- قاعدهٔ توقف لات پس از شمارش اضافه (DEC-162) هنوز موقت است و پاسخ شما را می‌خواهد.
- اگر شمارش اشتباه بوده و برگردانده شود، لات همچنان تا بازرسی تازه متوقف می‌ماند.
