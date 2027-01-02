VERDICT: REWORK (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
- **08.4g (small points of 08.4d/e): PASS.**
- **08.5c (own files, remnants, points of page 24): REWORK.** One P1 (REV-1410): an ordinary count can no longer be approved. The upload right and the remnant rule are otherwise sound.
- **08.5b (page 25): REWORK.** R07 is not met in one place (REV-1411, P2): the page states a false inspection state when it cannot read the inspections. Small correction; no rule of the page lets anything pass.

PHASE/STEP: PHASE_08 / 08.4g, 08.5c, 08.5b    COMMIT: 677fee00, 8abfa958, c2df1f96 (diff 39896d35..f2e32bd2, everything run at f2e32bd2)
REVIEWER: aleekhan-reviewer (independent, no source change), 2027-01-02. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

## A. ISSUES
### 08.5c
- REV-1410 **[P1]** `backend/platform_core/warehouse/holds.py:164` `hold_raised_lots` — a count that finds more of a lot **and** of its remnant cannot be approved.
  — The list of raised lots is read once. When the lot comes first, `_stop_remnants` already holds the remnant; the loop then puts a second active `QUALITY_HOLD` on it, and `uq_warehouse_quality_hold_one_active` refuses.
  — repro (own test): released lot of 10 with a released remnant of 4; one count says 12 and 5. Lot id lower than remnant id: `IntegrityError`. Lot id higher: correct, both held once. Over HTTP `POST /warehouse/cycle-counts/{id}/approve`: **500 INTERNAL_ERROR, and 500 again on repeat**; the count stays SUBMITTED, nothing is written. The ids are random, so about every second such pair is hit, and for that pair always.
  — why P1: new with this commit (before, each lot got one hold), deterministic, blocks the whole count with all its other lines, and the user gets no reason. No wrong stock arises. The report, section 5, names this meeting only as a rare deadlock with a second person, "Not tested"; it needs no second person.
  — expected fix: after taking the lock, skip a lot that is no longer RELEASED, as `_stop_remnants` does. — regression test required: one count that raises lot and remnant, **both id orders**, and one hold each.
- REV-1412 [P3] `quality/services/uploads.py` `upload_inspection_file` — "who decides" is wider than the decision.
  — The decision asks `goods.decided_by_another`, which also shuts out who found a critical defect in another inspection of the same pieces (for returns also `of_record`). The upload asks only for work on this one inspection. A person with both roles may so bring files to an inspection that he may not decide. By reading, not run. Files of decisions and releases do ask the full question.
  — expected fix: the same check as the decision, for lots as well. — regression test required: such a person gets 403 `RECORD_NOT_YOURS`.
- REV-1413 [P3] `migrations/0810` and notes §62 — two statements are not exact.
  1. "At any depth" has a hole for other writers: a piece cut from an **empty** free remnant after the stop starts RELEASED with stock (own test with rows written directly; the lot above was on hold). `phase08_remnant_missed_stop` compares with the creation time of the new piece, 0807 looks only at the direct parent. No service can do this today: `post_return` refuses a remnant as source (`postings.py:833`). — expected fix: let the start of a new remnant look at all lots above it, or name the gap.
  2. Notes §62 and report section 5 say that PostgreSQL may end a count or a hold as a deadlock. The services take one lock for the whole audit chain first (`engine/uow.py:152`), so they wait for each other; my six races ended without one. The real fault is REV-1410. — expected fix: correct the text.
  — regression test required: point 1.
### 08.5b
- REV-1411 **[P2]** `frontend/src/pages/ProductQcPage.tsx` row state, `toInspect`, `SubmissionDialog` — when the inspections cannot be read, the page says that nothing was inspected.
  — repro (own test, `GET /quality/inspections` fails): the row says «در انتظار بازرسی», the cycle says «۱ تحویل تازه», and the dialog says «این تحویل هنوز بازرسی نشده است» and offers «شروع بازرسی». The goods may have a submitted inspection, or a critical defect. The server would refuse a second inspection, so no damage.
  — the same happens by itself and for good once there are more than 5000 inspections (the limit in notes §59), for every row. The report says that an unread part is never a number; this part of REV-1403 was missed. The unit test for failed reads does not look at the row.
  — expected fix: «—» or «نامعلوم» in the row, the cycle and «کنترل داده‌ها»; a sentence instead of the empty text and no start form in the dialog. — regression test required: failed read, checking row, cycle and dialog.
- REV-1414 [P3] `pages/qcInspection.tsx` `useRules` — two dead ends without an explanation.
  1. The page compares with the grade that the order asked for when the inspection was **started**; the server compares with the order of **now** (`goods.releasable`). If the order was raised in between, the row is not marked, there is no permit field, and the server answers that the permit is missing (own test with that answer). Way out: another inspection. Nothing leaks. — expected fix: use the current required grade, or show the permit field after that refusal.
  2. If the defects of an earlier inspection cannot be read, «ثبت تصمیم» stays disabled and nothing says why (own test). Page 24 says it (`seen.failed`), page 25 drops the field. — expected fix: the same sentence.
  — regression test required: both.
- REV-1415 [P3] words and margin.
  1. English words are left in visible texts: `Traceability` (pages 24 and 25), `Hold`, `Snapshot` (page 24). They come from the mockup or are older, but a factory user does not need them. The error line still shows `STATE_TRANSITION_NOT_ALLOWED · HTTP 409`; declared, support needs it. — expected fix: Persian words, `Traceability` only if the fidelity label allows it, otherwise ask the employer.
  2. Page 25 stands at **95.1 %** at 1180, page 24 at 95.4 % at 390. Measure again after the correction of REV-1411.
  — regression test required: none.

## B. WHAT WAS ASKED ESPECIALLY
| Question | Result |
|---|---|
| Upload to a foreign or decided record | Not possible in the paths tried: foreign inspector, other department, decider before submission, inspector after it, everybody after the decision (six record kinds, tests repeated). The state is checked under the row lock. No document right was given; foreign documents stay 403 or 404. Until the scan only the uploader sees the file. Rest: REV-1412 |
| Hold of a lot against a reversal, a count, a reservation on its remnant | Own test with two connections, each pair in both orders (6): no deadlock, no free remnant with stock, every reservation suspended |
| Hold against a return from production | Not run as a race. Same chain lock and the lock of the parent (`postings.py:832`); one after the other tested by the implementer, repeated |
| Count of lot and remnant together | **Fails, REV-1410** |
| Split of the counted quantity | Agrees with the server: undecided and held separately, held is not held again, returns must be complete, whole numbers, both versions sent. The server checks source, sum and covered quantity again, the database too |
| Lower grade without a permit | Refused by page and server (`releasable`), browser test repeated. See REV-1414.1 for the other direction |
| Rules that only the page enforces | None found: standard, grade of the standard, case, critical defect, own work, MFA, scrap confirmation, evidence for a reversal and a correction are all asked by the server |
| Spec from the mockup | Yes: sheet hash in the spec, generator run again gives `page-25.json` byte for byte, boxes and labels compared with the picture by eye. Threshold and weights unchanged. The mockup has one picture (1440); the other widths are derived by rule, as on page 24 |
| Texts | No decision number, permission name or machine word found by the tests for four roles; REV-1415.1 |

## C. EARLIER POINTS
REV-1390 closed by DEC-170. REV-1391, 1392 closed (three tests, repeated; the three weakened rules read from the log). REV-1400 closed, except REV-1415.1. REV-1401, 1402, 1404, 1406 closed. REV-1403 closed on page 24; the same kind of fault on page 25 is REV-1411. REV-1405 closed, the margin stays thin.
DEC-163, 166, 169, 170 APPROVED and DEC-162 PROVISIONAL: confirmed in the register of `origin/claude/project-thread-gezt1z`.

## D. CHECKS
- R01 ✔ nothing in `control/` or `handoff/`. The change in `warehouse/` is needed by DEC-170 and listed for PHASE_06.
- R02 ✔ no new business rule; gaps are written down. REV-1413.
- R03 ✔ 0810 reversible, tests of migrations repeated; round trip read from the log: 0 lines of difference. 0807 and 0808 changed in place, declared.
- R04 ✘ REV-1410. Otherwise hold, remnants, reservations, audit and events in one transaction.
- R05 ✔ one database function for service and trigger.
- R06 ✔ contract tests repeated; idempotency of the upload tested.
- R07 ✘ REV-1411. RTL, four widths, G-1, keyboard and axe in order.
- R08 ✔ one right added (DEC-169), three roles; no file name in audit or events. Secret scan read from the log: 0 findings.
- R09 ✔ the warehouse asks Quality through its port; Quality writes no table of the warehouse.
- R10 n/a PHASE_09 is not on this branch.
- R11 ✔ databases to be created anew (declared). Limit of 5000: REV-1411.
- R12 ✔ counts in the reports agree with my runs. The fidelity baseline carries build a15d9e6eeb21 with a changed tree; my run on the commit agrees.
- R13 ✘ (P3) REV-1413.2.
- R14 n/a left to the employer.

## E. RUN BY ME (at f2e32bd2)
| Check | Result |
|---|---|
| Uploads, remnants, counts, lot inspection and its races, migrations, planned and real contract | 144 passed (389 s) |
| Matrix, product API, PHASE_06 services, races and contract, events, pure engine | 289 passed (693 s) |
| Own backend tests | 10 run: 8 as expected or passed, 2 failed = REV-1410, REV-1413.1; one of the 10 is the HTTP repro of REV-1410 |
| ruff, format | clean |
| tsc, eslint | clean |
| All unit tests, cache cleared first | 417 passed |
| Own page tests (REV-1411, 1414) | 3 run, simulated answers |
| Fidelity 24, 25, 49, enforced | passed. Page 25: **95.6 / 95.1 / 96.4 / 95.5**; page 24: 96.1 / 95.7 / 96.2 / 95.4; page 49: 97.6 / 95.3 / 96.0 / 95.5 (1440 / 1180 / 768 / 390) |
| Browser, real stack, `phase08.spec.ts`, `phase08qc.spec.ts` | 10 passed, 1 with the backend stopped |

A first browser run took all specs by mistake and was stopped by its time limit; not counted. Own tests ran in a separate copy, deleted afterwards with its `node_modules` and databases. Tests and logs: `/tmp/p08/rev5b/`, not in the repository.

## F. NOT RUN
Full suite (DEC-083). Only the logs were read for: mypy, `makemigrations --check`, secret scan, round trip, `roles_check.sh` (438), weakened rules, documents tests, PHASE_06 browser tests, production build. REV-1412 by reading only; REV-1411 and 1414 not against the real server. No real virus scanner, no load test, no golden test with factory data.

## EMPLOYER ATTENTION
- مدیر کیفیتی که یک لات را رد کند، خودش نمی‌تواند باقیمانده‌های آن را آزاد کند؛ مدیر کیفیت دومی لازم است. آیا دو نفر این نقش را خواهند داشت؟
- آیا بازرس محصول شمارهٔ بچ و سریال و ابزارهای اندازه‌گیری را فقط ببیند؟ پیشنهاد: بله. بدون آن، بازرسی‌هایی که ابزار می‌خواهند ارسال نمی‌شوند.
- قاعدهٔ توقف پس از شمارش اضافه (DEC-162) هنوز موقت است و پاسخ شما را می‌خواهد.
