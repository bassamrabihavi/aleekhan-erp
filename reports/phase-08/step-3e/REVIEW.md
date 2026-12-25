VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.3d (compulsory case, DEC-153) and 08.3e (REV-1350..1358, DEC-156 PROVISIONAL, shipped quantity, faster migrations)    COMMIT: de8caf34 + 8a51c8e5; ef286087 + c59afcc7
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-24. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1. One P2 (REV-1360): settle it with PHASE_09 before its calls are connected.
The merge condition of the review of 08.3c still stands: no received lot can be released through HTTP on this branch, so do not merge it into a line that people or end-to-end tests use before 08.4 routes the inspection.

## A. NEW ISSUES
- REV-1360 [P2] `backend/platform_core/quality/services/returns.py` `request_reinspection`, `_within_shipped`; `migrations/0805_phase08_product_quality_guards.py` `ck_quality_return_disposition_part_shipped` — the shipped quantity limits one return, not the shipment line.
  — repro (own probe, services only): 10 released and received, one `shipment_line_id`, 5 shipped. Three returns of 3 pieces each, all with "5 shipped": all three are requested, inspected and decided RELEASED. So 9 pieces came back of 5 shipped, with new release records for 9. A fourth request for the same line that says "9 shipped" is accepted too. Only the older limit per release record (10 here) stops it.
  — the report (§8, §9 question 4) and notes §31 declare that Quality takes the number as given. The text of the database rule, "a record gets back at most what was shipped under it", is therefore not true over several returns.
  — why not P1: PHASE_09 is not connected, the question to it is written down, and every return needs a count and an inspection by other people.
  — expected fix: agree with PHASE_09 whether the number is gross or net. If gross: the same line and record always have the same number, and all returns of the line together stay within it (engine and 0805). If net: write it into §31 and the planned contract as a duty of PHASE_09. — regression test required: the probe above, and two different numbers for one line.
- REV-1361 [P3] `migrations/0807_phase08_incoming_inspection.py` `phase08_lot_release_refusal`, notes §34 INTERIM 1 — the text is wider than the rule.
  — §34 says that a standard which comes into force after the start of the inspection makes a new inspection necessary. The function checks this only when the inspection had no standard. A lot inspected by a revision that ended before the decision is released (own probe). By reading, the same holds when a newer revision replaced it.
  — expected fix: correct the sentence ("only when there was none at the start"), or apply the rule to a replaced revision too; name it as INTERIM either way. — regression test required: revision 2 in force between submission and decision.
- REV-1362 [P3] `migrations/0807` `phase08_lot_without_standard` — two conditions of the mark "without standard" have no test.
  — I removed `r.effective_to > last.created_at` (a standard that ended before the inspection) and, separately, `r.effective_from <= statement_timestamp()` (a standard for a later day). `test_phase08_lot_inspection.py` stayed green both times (40 passed). The present behaviour is right: my probe shows the mark in both cases and its removal when the standard is in force.
  — expected fix: tests only. — regression test required: both cases.
- REV-1363 [P3] `services/returns.py` `_to_production` — no test for a quality manager without `quality.blocked_goods.hand_over` (declared in report §8).
  — own probe: a wrong grade with REWORK is refused with ACCESS_DENIED and nothing is written; RELEASED alone still works. Safe, but the refusal names neither field nor missing right.
  — expected fix: a test; the page of 08.5 must know the right. — regression test required: this probe.
- REV-1364 [P3] `services/lots.py` `decide_incoming_inspection` — an empty lot can be released.
  — own probe: 10 inspected and submitted, the receipt is reversed (0 in the lot), RELEASE is accepted and the lot is RELEASED. Seven pieces that I then posted into it with a factory were usable at once. It is the same family as REV-1351 and REV-1358 b; I found no service that receives into an existing lot, but an approved count can raise it (REV-1351).
  — expected fix: refuse RELEASE while nothing lies in the lot, or add it to "Not covered" in §34. — regression test required: this probe.
- REV-1365 [P3] `docs/discovery/PHASE_08_DECISION_INPUTS.md` N8-4 — DEC-156 cannot be traced from the repository.
  — DEC-068 asks for a record in `control/decisions/`; there is none (the implementer may not write there). The repository also does not say which options the card had, nor that (b) was the recommended one, although only the recommendation may become the default.
  — expected fix: the orchestrator records it in the decision log with options, recommendation and time asked, and lists it in the Gate packet. — regression test: none.

## B. EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1350 | Closed | hold page refuses RELEASE and REJECT_LOT while an inspection is open and names its id; database too. Tests repeated; I switched the check off and a test failed |
| REV-1351 | Declared, not built, as asked | notes §34, report 3c corrected. Employer question open |
| REV-1352 | Closed | `ck_warehouse_material_lot_rejected_hold`; test repeated |
| REV-1353 | Closed by REV-1350 | the port writes no decision any more |
| REV-1354 | Closed (INTERIM) | engine and database; test repeated |
| REV-1355 | Closed | own probe with a case opened through the real service, and with two holds: another person rejects, then the draft is cancelled. The exception does not open for a lot with stock (own weakened rule detected) |
| REV-1356 | Closed | only decided rules carry a DEC number; test repeated |
| REV-1357 | Closed | own probe: a lone call to Production is refused before and after a partial posting; posting 2, then 5, opens batches of 2 and 3; a repetition opens nothing. The deviation from my expected fix (new field `posted`) is sound |
| REV-1358 | Closed (a) / named (b, c) | defect larger than the lot refused at the submission |

## C. THE CASE AFTER A CRITICAL DEFECT (DEC-153)
- The five places of notes §38 ask for the open case in the engine and in the database; also after a replaced entry, a later inspection of the same pieces, and a critical code named only in the decision. I found no decision on such goods without a case.
- A dead end is not visible: a case can be opened for a serial and for a lot, also for an empty one.
- The three INTERIM rules are marked as such. Blocked goods without a named defect ask for no case: declared in report 3d §7 and acceptable, because the system does not know the defect.

## D. DEC-156 (material without a standard)
It is called PROVISIONAL everywhere I looked (migration, services, notes, planned contract, report), never APPROVED. Everything else still holds without a standard: another person, critical defect, case, hold, quantity. A release needs the written result and the reason, also for a direct write. The two texts are not in the events.

## E. THE MERGE OF 7c6fbcf0
Compared with both parents and with a repeated automatic merge. No file of PHASE_07 is missing. Against 7c6fbcf0, the code of PHASE_07 differs only in `production/interfaces.py` and `production/ports.py`: state and receivable quantity of a release (from earlier steps) and `posted`. Conflicts are resolved with both sides kept.
The changed tests of PHASE_06 and PHASE_07 are not weaker: the inspection is now decided before the hold is lifted; the migration test of PHASE_07 is back to its own form.
Merge and step are one commit, so the state "merge alone" of `logs/merge/` cannot be checked out again. Next time commit the merge first.

## F. CHECKS
- R01 ✔ no change of the step in `control/` or `handoff/`; those of the merge come from 7c6fbcf0. Edits in other phases are declared in report §6.
- R02 ✔ interim rules marked; REV-1361 and REV-1365 on wording and record.
- R03 ✔ 0804, 0805, 0807 changed in place as announced; back and forward tests of PHASE_08 and PHASE_07 repeated; `makemigrations --check`: no changes; schema dumps before and after the speed change have the same hash (log read).
- R04 ✔ conservation repeated with 40 other seeds; races repeated. REV-1360 is the open edge.
- R05 ✔ 6 of 8 rules that I weakened are detected; the other two: REV-1362.
- R06 ✔ no new route; versions and idempotency keys per command, tests repeated.
- R07 n/a no UI step.
- R08 ✔ no grant, no permission seeded; `quality.blocked_goods.hand_over` is only proposed; secret scan 0 (repeated).
- R09 ✔ Quality writes no table of the warehouse or of Production; both ask through ports.
- R10 n/a
- R11 ✔ reverse refused while rows exist; round trip log 11 read.
- R12 ✔ logs exist and my repeats agree with them.
- R13 ✔ notes, discovery and planned contract follow the code, except REV-1361.
- R14 n/a left to the employer.

## G. RUN BY ME (worktree at c59afcc7; probes and weakened rules in a separate copy)
| Check | Result |
|---|---|
| Lot inspection and races, compulsory case, PHASE_06 engine services and races, PHASE_07 interfaces | 164 passed |
| Product engine, returns, both engine reviews, schema, rework, races, PHASE_07 held pieces | 213 passed |
| Matrices of PHASE_06, 07, 08; planned contracts of 07 and 08; table list; pure tests | 160 passed |
| PHASE_08 core services, races, schema, HTTP flows and contract; PHASE_07 floor services; PHASE_01 schema | 210 passed |
| Migration tests of PHASE_08 | 5 passed (319 s) |
| Migration tests of PHASE_07 | 3 passed (580 s) |
| Conservation, 40 other seeds (7000 - 7039) | passed; every rare step occurred |
| Own probes | 8 scenarios, results above; they print results and assert little |
| Own weakened rules | 8: 6 detected, 2 not (REV-1362) |
| ruff, format, mypy (674 files), `makemigrations --check`, secret scan | clean |

Two runs of one probe failed on mistakes in the probe itself, and a third gave a false refusal for the same reason; corrected and repeated. My times are from a machine under load; I did not measure the speed table of report §5 again.
Probes and logs: `/tmp/p08/rev3e/`, not in the repository.

## H. NOT RUN
Full suite (DEC-083); migration tests of PHASE_03 to 06 (their logs on the merge read; this step was not tested with them, as the report says); remaining PHASE_06 and PHASE_07 tests (logs 07 and 10 read); `roles_check.sh` and the full round trip (logs 12 and 11 read); the 31 + 26 weakened rules of the implementer; frontend and end-to-end tests; no golden test with factory data; nothing against the code of PHASE_09.

EMPLOYER ATTENTION (برای تصمیم کارفرما، مانع این گام نیست):
۱) ماده‌ای که استاندارد تأییدشده ندارد: فعلاً به‌صورت موقت، با نتیجهٔ نوشته‌شدهٔ بازرس و دلیل مدیر کیفیت آزاد می‌شود و علامت «بدون استاندارد» می‌گیرد. تأیید می‌کنید؟
۲) اگر شمارش انبار بیشتر از دفتر باشد، مادهٔ آزادشده تا بازرسی دوباره متوقف شود؟ پیشنهاد: بله.
۳) بازرس مادهٔ بازرسی‌شدهٔ خودش را مردود کند؟ پیشنهاد و قاعدهٔ موقت: خیر.
۴) اگر بازرس ایراد بحرانی را اشتباه ثبت و خودش اصلاح کند، باز هم پروندهٔ عدم انطباق لازم است؟ قاعدهٔ موقت: بله.
۵) آیا هر پروندهٔ باز همان سریال یا همان بار کافی است، یا باید دربارهٔ همان ایراد باشد؟ قاعدهٔ موقت: هر پروندهٔ باز کافی است.
