VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.4d (REV-1370..1373) and 08.4e (REV-1380..1383)    COMMIT: a498dc5a, beea2c7c (diff aa222187..beea2c7c, tests run at f03f7f93, same backend code)
REVIEWER: aleekhan-reviewer (independent, no source change), 2027-01-02. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1. All eight earlier points are closed. One new P2: it is older than these commits, but the texts of 08.4e now read as if it were covered. Close it, or ask the employer, before the Gate.
Commit a67990c7 (page 24, unfinished) was not reviewed.

## A. ISSUES
- REV-1390 [P2] `backend/platform_core/warehouse/holds.py` `release_quality_hold` (REJECT_LOT) and `_apply`; notes §53 and §54 — a remnant stays free when the lot that it was cut from is held or rejected later. Nothing says so.
  — repro (own probe, through the services): lot inspected and released; 3 issued, 1 comes back as a remnant; the lot is held again and then REJECTED. Result: parent REJECTED, remnant RELEASED with 0 holds, and 1 of it can be reserved.
  — the CHANGELOG text of §54 says "a remnant of an inspected lot is held and released like the lot itself", and the header of 0809 "a remnant follows the lot that it was cut from". That is true for a count on the remnant and for the end of its own hold, not for what happens to the parent.
  — why not P1: behaviour of PHASE_06, not changed here; the quality manager can hold each remnant himself. Neither the rejection nor a hold points him to them.
  — expected fix: name the gap in notes §47 or §53 and correct the two sentences; ask the employer whether a hold or a rejection of a lot also stops its remnants that are still in the store (proposal: yes). Build it only after the answer. — regression test required: when it is built, parent rejected -> remnant held.
- REV-1391 [P3] `migrations/0807_phase08_incoming_inspection.py` `phase08_lot_under_inspection` — three of its conditions have no test. I weakened it five times and ran the count, lot inspection and race files (69 tests) for each; only one was detected.
  1. An inspection of the **parent** does not count: 69 passed. Notes §53 promise exactly this case (remnant cut before its parent was inspected).
  2. A quarantine hold of the **parent** does not count: 69 passed.
  3. A **cancelled** inspection counts: 69 passed.
  4. The quarantine status of the parent does not count: 69 passed; harmless, such a parent has the hold as well.
  — cause: in the tests every parent had both the quarantine hold and the inspection, so one hides the other. The code is right: my probes for 1 to 3 give the intended result. — expected fix: tests only. — regression test required: 1 to 3, each alone.
- REV-1392 [P3] evidence and wording.
  1. `reports/phase-08/step-4d/logs/orchestrator_*.log` still hold only the last lines, without the command (REV-1383, point 4). Those of 08.4e have it.
  2. Notes §47, row "the way out", names `INSPECTION_OUTDATED` only. For a remnant that was never inspected itself the detail is `INSPECTION_MISSING`.
  — regression test required: none.

## B. EARLIER POINTS
| Point | State | Evidence |
|---|---|---|
| REV-1370 | Closed | `services/lots.py:216,254,288` ask `qa.material_hold.read` before anything is read. HTTP test repeated: 403 on measurement, defect, file, submit and cancel (start as well), version unchanged, the material inspector can cancel. He can still read it (declared) |
| REV-1371 | Closed as a named gap | contract of both operations and notes §44 name the owner entities; the real way over HTTP is tested, 403 for three quality roles included. Nothing was granted |
| REV-1372 | Closed | tests for all five rules, repeated; their weakened rules in log 08 were read, not repeated |
| REV-1373 | Closed | §42 is named; `decision_id` DEC-143 only on the four settled permissions, pinned in the test. The test factory now follows the migration; the six failures in log 05 are explained rightly and the files pass (repeated in part) |
| REV-1380 | Closed (PROVISIONAL, DEC-162) | own probe with a remnant made by the real return: a count of 500 holds it, it cannot be reserved (`LOT_ON_QUALITY_HOLD`), another person cannot lift the hold (`INSPECTION_MISSING`), an inspection of the remnant frees it, a second surplus holds it again. Rejecting it stays possible |
| REV-1381 | Closed | test repeated; it covers both limits and the positive case |
| REV-1382 | Closed | test repeated. The implementer is right: `warehouse_manager` has `qa.material_hold.apply` (0054, line 144); my predecessor was wrong |
| REV-1383 | Closed | no "PROVISIONAL" beside DEC-156 in code, contract or notes; DEC-162 named; own Persian text for a refused count, chosen by the field `count` that `holds.py:146` sends. Point 4: see REV-1392 |

DEC-156 (b) and DEC-163 (a) confirmed in `ef35f13`. The cells of notes §42 were answered according to the brief; "proposal" in these commits is older and no issue. The nine rows still need their DEC number in a later migration.

## C. CHECKS
- R01 ✔ nothing in `control/` or `handoff/`; the `warehouse/` edits are comments only.
- R02 ✔ the remnant rule is marked PROVISIONAL everywhere, with its effect on other holds (§53) and the way to take it back (§54). REV-1390 on wording.
- R03 ✔ 0807, 0808, 0809 changed in place, declared; reverse and forward tests repeated; `makemigrations --check`: no changes; round trip log 06: 0 lines of difference.
- R04 ✔ hold and count stay in one transaction; trigger and service ask the same function; races repeated.
- R05 ✔ one function for both sides. REV-1391.
- R06 ✔ 403 before any read; contract test repeated.
- R07 n/a no page in the two commits; one error text, type check, lint and its test repeated.
- R08 ✔ no role gained a right; secret scan: 0 findings.
- R09 ✔ Quality only reads the tables of the warehouse; the warehouse asks through its port.
- R10 n/a
- R11 ✔ way back in §54; databases must be created anew (declared). No load test.
- R12 ✔ counts in the reports agree with the logs; what I repeated agrees. REV-1392.
- R13 ✔ contract and notes follow the code, except REV-1390 and 1392.
- R14 n/a left to the employer.

## D. RUN BY ME
| Check | Result |
|---|---|
| Product API, planned contract, count, lot inspection, lot races | 135 passed (262 s) |
| PHASE_08 matrix and migrations | 33 passed (493 s) |
| PHASE_06 engine services, product engine, compulsory case, PHASE_08 HTTP flows and API contract | 133 passed (272 s) |
| ruff, format, mypy (701 files), `makemigrations --check`, secret scan | clean |
| Frontend at beea2c7c: type check, lint of `src/lib` and `src/components`, label test | clean; 4 passed |
| Own probes | 6 passed; the sixth is REV-1390 |
| Own weakened rules | 5: 1 detected, 4 not (REV-1391) |

Probes and weakened rules ran in a separate copy, deleted afterwards. Probes and logs: `/tmp/p08/rev4e/`, not in the repository.

## E. NOT RUN
Full suite (DEC-083). Only the logs were read for: matrices of PHASE_06 and 07, migrations of PHASE_07, the APIs of PHASE_06, returns engine, schema, events, `roles_check.sh` (437 passed), the full round trip and the 17 weakened rules of the implementer. No end-to-end test, no load test, no golden test with factory data, nothing of page 24.

## EMPLOYER ATTENTION
- اگر لاتی بعداً متوقف یا مردود شود، باقیمانده‌هایی که قبلاً از آن جدا شده و در انبار است آزاد می‌ماند. آیا آن‌ها هم خودکار متوقف شوند؟ پیشنهاد: بله.
- قاعدهٔ توقف پس از شمارش اضافه (DEC-162)، اکنون همراه با باقیمانده‌ها، هنوز موقت است و پاسخ شما را می‌خواهد. نتیجهٔ آن: هر توقف دیگری روی باقیماندهٔ لات بازرسی‌شده هم فقط با بازرسی همان باقیمانده برداشته می‌شود.
- بارگذاری مدرک توسط کیفیت برای پرونده‌های خودش (REV-1371) هنوز پاسخ می‌خواهد. پیشنهاد: بله، فقط برای همان پرونده.
