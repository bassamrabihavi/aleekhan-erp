VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.3c and the fixes of the second engine review (08.3b section 13)    COMMIT: 907585ae (parent 938aacda; 2a8262d4 adds only shas)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-24. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1. I found no way, through a service or a direct write, to release a lot that still lies in its first quarantine without a valid inspection.
Two P2. One release path lets a person decide on an inspection that he has not seen (REV-1350). One kind of growth after the release is neither stopped nor declared (REV-1351). Both should be closed or decided before step 08.4.
**Merge condition:** on this branch no received lot can be released through HTTP. Do not merge it into a line that people use, or that runs end-to-end tests, before 08.4 routes the inspection. The report says the first part, but not this rule.

## A. NEW ISSUES
- REV-1350 [P2] `backend/platform_core/quality/services/lots.py` `HoldGuard.decided`, `backend/platform_core/warehouse/holds.py` `release_quality_hold` — the hold page decides on an inspection that the person has not seen.
  — repro (probe P1): the hold has version 1. Inspection 1 is decided KEEP_ON_HOLD. In inspection 2 the inspector records a critical defect and replaces it by a major one of quantity 9, then submits. A manager who still has the hold page from before both inspections sends RELEASE with version 1: accepted. Inspection 2 is DECIDED / RELEASE in his name, the lot is RELEASED.
  The version of the hold does not change with an inspection, and the port tells him nothing. `decideIncomingInspection` asks for both versions; this path goes round that, and round the warning of REV-1344 about a replaced critical entry. It is the same kind of fault as REV-1331.
  — why not P1: the inspection is complete, has no open critical finding, and the person is another one with the right and MFA.
  — expected fix: while an inspection waits for its decision, the hold page refuses RELEASE and REJECT_LOT and points to the decision of the inspection; or it must name the inspection and its version.
  — regression test required: P1, and a KEEP_ON_HOLD between the view and the release.
- REV-1351 [P2] `backend/platform_core/warehouse/postings.py` `approve_count`, notes §34 "Not covered", REPORT §2 and §6 — a released lot can grow by a count, and the extra quantity is usable without any inspection.
  — repro (probe P3, services only): 8 received, inspected, released. A cycle count finds 20 and is approved: the lot is RELEASED with 20.
  REPORT §2 lists "a lot that grew after its inspection" as closed and says that §6 lists what stays open. Neither §6 nor the notes name this; they name only returns from production and a direct INSERT.
  — why not P1: the count needs a second person, and it may only correct a wrong book figure. Which it is, is a question of the business, not of the code.
  — expected fix: declare it now and correct REPORT §2; ask the employer or PHASE_06 whether a positive count difference on a released lot puts the lot on hold; build the answer. — regression test required: P3 with the decided result.
- REV-1352 [P3] `migrations/0807_phase08_incoming_inspection.py` `trg_warehouse_quality_hold_p08_inspected` — a direct write passes interim rule 4.
  — repro (P2): a lot was inspected and released, a later hold stops it. Direct UPDATE of the hold to RELEASED is refused (INSPECTION_OUTDATED), but to LOT_REJECTED is accepted, and then the lot goes to RELEASED: the lot trigger asks without a hold and finds the old decision. Not possible in the first quarantine (P2b: INSPECTION_MISSING), and no service does it.
  — expected fix: the lot trigger also refuses RELEASED when a hold of the lot is LOT_REJECTED, or when a hold is not covered by the newest inspection. — regression test required: P2.
- REV-1353 [P3] `services/lots.py` `HoldGuard.decided` — the decision of an inspection is recorded without the right of Quality.
  — repro (P4): a person with the role `quality_manager` of matrix 8.0 only is refused by `decide_incoming_inspection` (ACCESS_DENIED); on the hold page he writes the same decision. Notes §36 say "RELEASE and REJECT_LOT need both".
  — why P3: the proposal gives both rights to the same single role. — expected fix: ask for the right there too, or correct the sentence. Falls away if REV-1350 is solved by a refusal. — regression test required: P4.
- REV-1354 [P3] `services/lots.py` `HoldGuard.refusal` — the inspector may reject the lot himself after another person decided to keep it.
  — repro (P5): own inspection, decided KEEP_ON_HOLD by another person, then REJECT_LOT by the inspector on the hold page: accepted, and final. The guard looks only at open inspections. Notes §34 rule 8 allow a rejection without an inspection, but do not say this.
  — expected fix: who worked on the newest inspection does not reject, or a sentence in rule 8 plus a question to the employer (DEC-143). — regression test required: P5.
- REV-1355 [P3] `services/lots.py` `cancel_lot_inspection`, `submit_lot_inspection`, `HoldGuard.refusal` — dead end for a lot that became empty.
  — repro (P22): a draft with a critical finding, then the wrong receipt is reversed (0 in the lot). Submit is refused (more than what lies in the lot), cancel is refused (critical), reject is refused (a draft is open). Nothing is wrong in stock, but the hold and the draft stay open until stock comes into the lot again. Without a critical finding the draft can be cancelled (P21), but the hold is then ended only by a rejection.
  — expected fix: allow another person to reject such a lot. — regression test required: P22.
- REV-1356 [P3] `warehouse/holds.py` `_ask_quality`, `services/lots.py` (`detail="DEC-151: ..."`), messages of 0807 — interim rules answer in the name of the employer's decision.
  — "DEC-151: NO_APPROVED_SPEC", "MEASUREMENT_OUTSIDE_LIMITS", "MEASUREMENTS_INCOMPLETE" and "INSPECTION_OUTDATED" are interim rules 1, 2, 4 and 5. The docstring of `holds.py` also gives the whole rule to DEC-151 without the word INTERIM, and `_check_criteria` in `standards.py` gives interim rule 9 without it.
  — expected fix: name DEC-151 only for the missing inspection, "interim rule" for these causes; mark both docstrings. — regression test required: one check of the text per cause.
- REV-1357 [P3] notes §32 "To build in `open_returned_goods_rework`", `services/returns.py` `goods_decision` — while a decision on blocked goods is OPEN the port answers the decided quantity, after the end the posted one.
  — repro (P7): decision 6, posted 2: the port says 6. A lone call to Production opens 4 more (accepted today, REV-1342). The rest is ended, the port says 2, a third person lifts the hold: 4 pieces are in rework and usable in the store as well. Not reachable through the commands of Quality.
  The check that §32 asks PHASE_07 to build would let this call pass, because it compares with 6.
  — expected fix: for blocked goods the port answers `issued_quantity` always (`goods_issued` writes it before it calls Production), and §32 says so. — regression test required: P7 on both sides.
- REV-1358 [P3] small gaps:
  a) a defect quantity larger than the lot is accepted (P23: 500 in a lot of 10); `lot_quantity` is known at the submission. Compare there.
  b) the inspected goods can be exchanged unseen while the sum does not grow (P10: 10 inspected, 4 come, the 10 go: released). My probe used direct ledger rows; for a held lot a count down and a return from production should have the same effect (by reading). Name it in notes §34, or compare the ledger instead of the sum.
  c) `frontend/src/lib/labels06.ts` holds the Persian texts of the PHASE_06 reasons and does not know `LOT_INSPECTION_REQUIRED`; notes §35 do not name this file.

## B. THE QUESTIONS OF THE BRIEF
**1. Can a quarantined lot become usable without a valid inspection?**
| Way | Result |
|---|---|
| Hold page | No. Missing, draft, kept, critical, incomplete, outside, outdated: refused. Unseen inspection: REV-1350 |
| Partial release, second hold, later hold | No through services. Direct write: REV-1352 |
| Remnants | No. A remnant of a lot that is not released starts in quarantine with its own hold; a RELEASED one is refused, also when the hold of the parent is committed first (own race) |
| Returned material | Of a held lot: stays held. Into a RELEASED lot: usable at once, declared |
| Opening balance, unlotted opening, lots registered in a count | No. All start in quarantine with a hold |
| Lot that grows between inspection and decision | No, on both paths and in a race. After the release: REV-1351. Same sum, other goods: REV-1358 b |
| Quality not connected | Nothing is released or rejected |
| Direct writes | First quarantine: no. Eleven ways refused: six columns of a submitted inspection, deleting or re-assigning the hold, its kind, the material of the lot, the lot status alone |
| Concurrent transactions | No. Growth, hold, two decisions, release against rejection of two holds: the second session waits and sees the committed result |

**2. Does the guard block too much?** A lot that never was in quarantine and was not inspected stays free. Rejection without an inspection still works. REV-1355 is the one real dead end.
PHASE_06 tests were not weakened: each release got its inspection and three new refusals were added. Three tests of the catalogue accept exactly one named reason that waits for the merge; a second missing reason would still fail. In `test_phase06_schema.py` one check of the pair rule moved to a lot that never was in quarantine; it still tests the same constraint.

**3. Roles and records.** Inspector, helper and submitter never decide; the finder of a critical defect never releases later. The old version of the hold or of the inspection is refused in the command of Quality. Units: value and limits in the unit of the standard, quantities as decimal text in the unit of the lot.
Audit and events carry ids and states only, one row per command. The audit row of a decision does not say RELEASE, KEEP_ON_HOLD or REJECT_LOT; the frozen inspection does, and the warehouse writes its own row for a release or rejection. Acceptable. No permission is seeded or granted (0803 unchanged).

**4. Interim rules.** All nine are in notes §34 under INTERIM; the report and the planned contract name the ones with the most effect. None is written as an employer decision in the documents. The refusal texts and two docstrings blur it: REV-1356.
DEC-149, DEC-150 and DEC-151 are not in `control/decisions/DECISION_LOG.csv` of this branch (DEC-143, 145 and 147 are); I rely on the brief for them.

**5. Earlier findings**
| Finding | State | Evidence |
|---|---|---|
| REV-1340 | Closed | Hold comes back after SCRAP and REWORK; an inspection from before the reversal ends nothing; old version refused, also in a race. Tests repeated |
| REV-1341 | Closed | The rest can be ended; count from the customer works again. **Not usable twice through the commands** (P7b: three rounds of decide 1..n, post 1, end: the store falls 6, 5, 4, 3 and each posted piece opens one batch). Posting after the end is refused, ENDED is final, who ended does not lift the hold. If the pieces are still in the store they become usable once, not twice. Rest: REV-1357 |
| REV-1342 | Text for PHASE_07 is there; not built, belongs to PHASE_07 | notes §32 |
| REV-1343 | Closed | The finder cannot take back a decision on these pieces. Test repeated |
| REV-1344 | Closed for the decision page as contract point; the hold page does not have it: REV-1350 | test repeated |
| REV-1345 | Closed | Rule and Gate text in notes §25, "end" and "returned goods handed in" demanded from 40 seeds; test of the order in time |

## C. CHECKS
- R01 ✔ no file of `control/` or `handoff/` in the diff; changes in PHASE_06 declared in REPORT §4.
- R02 ✔ interim rules marked, no invented value; REV-1356 on the wording.
- R03 ✔ 0807 with keys, checks, triggers; back to 0806 and 0057 and forward gives the same schema (tests repeated; log 09 read). 0804 / 0805 changed in place, announced in notes §24.
- R04 ✔ decision, hold and lot in one transaction; own races.
- R05 ✔ 35 weakened rules in logs 10 and 10b, all detected (read, not repeated).
- R06 ✔ no route in this step; versions per command; REV-1350 and REV-1353 open.
- R07 n/a no UI step.
- R08 ✔ secret scan 0 (log 13 read); my search of the diff found no password or token; append-only and no-delete grants for the four tables (log 12 read).
- R09 ✔ Quality writes no warehouse table; the warehouse asks through a port. The triggers of 0807 on two PHASE_06 tables are declared.
- R10 n/a
- R11 ✔ reverse refused while an inspection exists.
- R12 ✔ logs exist, my repeats agree. The red run 08a and the repeat 08b are reported honestly.
- R13 ✔ notes, discovery, planned contract; texts for the shared files wait for the merge (REV-1358 c).
- R14 n/a left to the employer.

## D. RUN BY ME (worktree at 2a8262d4 and a copy of it; databases test_rev1 and test_rev2)
| Check | Result |
|---|---|
| Lot inspection and its races, PHASE_06 engine services and schema | 102 passed |
| Engine review 1 and 2, returns, product schema | 94 passed |
| Pure tests of PHASE_06 and PHASE_08, contracts of both, table list, matrix | 306 passed |
| Product engine races, PHASE_06 engine races | 28 passed |
| PHASE_08 migrations, with 0807 back and forward | 5 passed |
| Conservation, 40 other seeds (9000 - 9039) | passed: 247 decisions, 52 reversals, 26 decisions on blocked goods, 5 ended, every rare step occurred |
| Own probes P1 - P25 (15) and own races (3) | as described above; they print results and assert little |

Two first runs of mine were cut off by my own time limit and repeated in smaller parts; nothing had failed until then.
ruff and format: clean. `makemigrations --check`: no changes.

Probes and logs: `/tmp/p08/rev3c/`, not in the repository. My two databases are dropped.

## E. NOT RUN
Full suite (DEC-083); PHASE_08 tests not named above; PHASE_06 tests with HTTP, import and separation races beyond the named files (log 14 read: 383 passed); PHASE_07 tests (log 07 read); event and contract tests of other phases (logs 08a, 08b read); mypy (log 02 read); `roles_check.sh`, secret scan and the full round trip (logs 12, 13, 09 read); the 35 + 18 weakened rules of the implementer, and none of my own; frontend and end-to-end tests; no golden test with factory data; nothing against PHASE_09.

EMPLOYER ATTENTION (برای تصمیم کارفرما، مانع این گام نیست):
۱) آیا ماده‌ای که هنوز استاندارد تأییدشده ندارد، قابل آزادسازی باشد؟ (همین حالا از شما پرسیده شده است. تا پاسخ شما، آزاد نمی‌شود.)
۲) اگر در شمارش انبار، مقدار یک مادهٔ آزادشده بیشتر از دفتر باشد، آیا آن ماده تا بازرسی دوباره متوقف شود؟ پیشنهاد: بله، چون مقدار اضافه بازرسی نشده است.
۳) آیا بازرس می‌تواند ماده‌ای را که خودش بازرسی کرده، خودش مردود کند؟ پیشنهاد: خیر، نفر دیگر تصمیم بگیرد (مثل DEC-143).
