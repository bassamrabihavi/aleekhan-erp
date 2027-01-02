VERDICT: REWORK (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
- **08.5e (REV-1410 to 1415, matrix 8.2, who worked on a case): PASS.** All six points are closed, each checked again. Two P3 points remain.
- **08.5d (page 50): REWORK.** One P2 (REV-1420): on a list of more than 50, older cases and permits cannot be reached, also those that wait for an approval. Small correction. No rule of the page lets anything pass.

PHASE/STEP: PHASE_08 / 08.5d, 08.5e    COMMIT: 8d313a2d, 56c992fe (diff 527f0728..f4f63b15, everything run at f4f63b15)
REVIEWER: aleekhan-reviewer (independent, no source change), 2027-01-02. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

## A. ISSUES
### 08.5d
- REV-1420 **[P2]** `frontend/src/pages/NonconformityPage.tsx:34,70,72` (`SHOWN = 50`) — the page shows the newest 50 and has no way to the others.
  — repro (own page test, simulated answers, quality manager): 51 open cases and 51 permits. The oldest case and the oldest permit are not in the tables, although that permit is the only one that waits for approval; the other 50 are rejected. The page has no search, no next page and no filter for permits. It only says «۵۰ … آخر از ۵۱».
  — consequence: the oldest open matters disappear first. Permits are not filtered by state at all, so finished ones push out a waiting one. A case can still be reached from its goods on page 24 or 25; for a waiting permit I found no other way than typing its address (page 25 lists approved permits only).
  — declared in notes §65, not in the gaps of the report.
  — expected fix: a search by number, or paging as on pages 24 and 25; for permits at least an «open» filter, or what waits for this person first. — regression test required: 51 cases and 51 permits, the oldest can be opened; a waiting permit is visible above finished ones.
- REV-1421 [P3] `backend/platform_core/quality/services/permits.py:80,103` `_check_grades`, `_check_references`; `quality/inputs.py:191` `file_of`; `frontend/src/pages/permitParts.tsx:44` — three things about a permit that only page 50 keeps. The services are older than this diff; page 50 is the first user.
  1. **Required grade.** The server never compares it with the order. Own test: an order without any grade, a permit «required B, accepted C»: approved by both managers. They read «گرید سفارش: B», which is not true.
  2. **Consent.** The maker may name any clean file that he uploaded himself. Own test: one consent file on two permits for two different customers, both accepted, the second one approved. The approvers do see and can open the file.
  3. **Order changed while the request is a draft.** The edit form keeps the old grade, says nothing and cannot change it (own page test). The permit could be approved and would fit nothing.
  — nothing leaks: a release compares the permit with the order of now (`pure.py:102`), so a wrong permit cannot be used. The quantity has no upper limit either (999999 accepted); releases are limited by what was inspected.
  — expected fix: on submission and on each approval the required grade is the grade of the order now; the consent is a file of this request (or a used file is refused); the form says that the order has changed. — regression test required: each of the three.
- REV-1422 [P3] `frontend/src/styles/phase08.css`, table of cases — the box shows about two rows and scrolls inside (screenshots at 1440 and 390: 5 open cases, 2 whole rows). The mockup shows three. On the phone severity, state and order grade lie outside to the side and nothing tells that more rows follow.
  — expected fix: at least three whole rows at 1440, and a line with the number of cases below the table. Measure again: page 50 stands at 95.3 % at 1180. — regression test required: none.
### 08.5e
- REV-1423 [P3] notes §68 and §69, `reports/phase-08/step-5e/REPORT.md` sections 2 and 6 — the state of the two grants is told in two ways. Migration 0811 says PROVISIONAL, DEC-187 and DEC-189; notes and report say «employer card open», «DEC number follows», and ask the question again.
  — expected fix: both as PROVISIONAL with their number; strike question 1, and question 2 as decided provisionally, in the report. — regression test required: none.
- REV-1424 [P3] `backend/platform_core/quality/services/ncr.py:93` `refuse_who_worked`; help text in `NonconformityPage.tsx` — who planned an action for somebody else may check its effect and close the case.
  — own test: a person with all quality rights plans an action, an inspector carries it out, the planner then records EFFECTIVE. DEC-147 only shuts out who **carried out** the action, so this is not a violation. But the page says «کسی که روی پرونده یا اقدام آن کار کرده … تصمیم نمی‌گیرد». It needs a person who is inspector and quality manager at once. Older than this diff.
  — expected fix: ask the employer, then make text and rule say the same. — regression test required: yes, for the answer.

## B. WHAT WAS ASKED ESPECIALLY
| Question | Result |
|---|---|
| REV-1410 | Closed. Implementer's tests repeated (both id orders, service and HTTP, one hold each). Own test with three levels (lot, remnant, remnant of the remnant) in **all six** id orders: each held once. Weakened rule: log read |
| REV-1411 | Closed on pages 24, 25 and 50: unread or too long is said, counts are «—», no start is offered. What is cut off on purpose: REV-1420 |
| REV-1412 | Closed. The upload asks `decided_by_another`, for returns also `of_record`. For lots stricter than the decision, declared; it blocks no decision |
| REV-1413 | Closed by a trigger in 0810; tests and reverse repeated |
| REV-1414 | Closed: grade of the order now, a text when it changed, the reason when a decision is closed |
| REV-1415 | Closed. The English words that stay are on the approved mockup |
| The two grants | Asked over HTTP with the three roles. Opened: material list, one material, other spellings, unit conversions (code, name, units, kind, state), and for the product inspector the instruments with their calibration. No stock, price, supplier or customer. Still 403 for the product inspector: stock files, lots, batches, serials. Writing is not given. Also opened: the menu entry «مواد و واحدها» (declared), and who proposed a spelling, as an id, with the reason. Within DEC-187 and DEC-189 |
| Permits: two people | Kept by service and database. One person with both roles: second approval refused. Who asked or edited neither approves nor revokes |
| Expiry, quantity, revoking | Not approved after the end; not used outside its time, also before the sweep runs (the clock counts); used pieces add up under lock, race repeated; after revoking no release |
| Permit of another customer or serial | Standard of another customer refused; permit of another serial, grade or standard refused at the release. Consent: REV-1421.2 |
| Closing by somebody who took part | Refused by service and database for who opened, edited, contained, analysed, owned or did. Planning only: REV-1424. Who only edited learns it from the refusal, declared |
| Rules that only page 50 keeps | REV-1421. The ban on permits for material, appearance and process is kept by the server too: approval refused (N8-8) |
| Texts | Every refusal reason of cases, actions and permits has a Persian text; no decision number or permission name in the sources of the pages. Short ids of serials for the product inspector until the fields of DEC-189 come |
| Spec from the mockup | Yes: extracted again from the HTML, `page-50.json` byte for byte the same. Threshold unchanged, no exception. Compared with the picture by eye at 1440 |

## C. CHECKS
- R01 ✔ nothing in `control/` or `handoff/`. One line in `warehouse/holds.py` (PHASE_06), declared.
- R02 ✔ no new business rule; N8-8 stays closed. Texts: REV-1423, REV-1424.
- R03 ✔ 0810 and 0811 up and down repeated in the migration and matrix tests; round trip to 0703 and 0057 read from the log: 0 lines. 0810 changed in place, declared.
- R04 ✔ REV-1410 closed; races of lots and of cases and permits repeated.
- R05 ✔ pure engine and product engine tests repeated.
- R06 ✔ planned and real contract repeated; the four new fields are in the contract. REV-1421 is P3.
- R07 ✘ REV-1420. RTL, four widths, G-1, keyboard, axe, empty, error and refused states in order.
- R08 ✔ four read cells; secret scan read from the log: 0 findings. Files download only through the record.
- R09 ✔ Quality writes no table of the warehouse.
- R10 n/a PHASE_09 is not on this branch; dispatched pieces stay zero.
- R11 ✔ limit of 5000 is said. REV-1420.
- R12 ✔ counts in the reports agree with my runs; the browser tests use the real backend.
- R13 ✘ (P3) REV-1423.
- R14 n/a left to the employer.

## D. RUN BY ME (at f4f63b15)
| Check | Result |
|---|---|
| Remnants, counts, uploads, matrix 8.x and 7, real and planned contract | 130 passed (647 s) |
| Engine services, HTTP flows, product engine, compulsory case | 131 passed (319 s) |
| Lot inspection, PHASE_04 contract and privacy, product API | 289 passed (536 s) |
| Races of lots and of the engine, pure engine, events, PHASE_01 schema | 103 passed (136 s) |
| Migrations of PHASE_08, up and down | 5 passed (267 s) |
| Own backend tests | 9 run: REV-1410 in six orders, grants over HTTP, REV-1421.1 and .2, REV-1424 |
| Own page tests | 2 run, simulated answers: REV-1420, REV-1421.3 |
| All unit tests, cache cleared first | 484 passed |
| tsc (both), eslint, ruff, format | clean |
| Fidelity 24, 25, 49, 50, enforced, on the clean commit | passed. Page 50: **97.4 / 95.3 / 98.1 / 98.8**; 25: 95.8 / 95.3 / 96.6 / 95.6; 24: 96.1 / 95.8 / 96.0 / 95.2; 49: 97.7 / 95.3 / 95.9 / 95.5 (1440 / 1180 / 768 / 390) |
| Browser, real stack, pages 24, 25, 50 | 15 passed, 1 with the backend stopped |

One group (races and migrations) was cut off by an interruption of the session and run again from the start; the interrupted run is not counted.
The extraction run also rewrote the specs of nine pages of earlier phases (04, 07 to 12, 29, 33) with other values on this machine. They are not in this diff; I put them back and did not look for the reason.
Own tests and logs: `/tmp/p08/rev5e/`, not in the repository. `node_modules` and my databases are removed.

## E. NOT RUN
Full suite (DEC-083). Only the logs were read for: mypy, `makemigrations --check`, secret scan, round trip to 0703 and 0057, `roles_check.sh` (441), weakened rules, PHASE_06 browser tests, production build. REV-1412, 1414 and 1415 by reading and by the implementer's tests. REV-1420 not against the real server. The batch and serial fields of DEC-189 are not in this diff. DEC-187 and DEC-189 are not in my local copy of the decision register; their state is taken from the assignment. No real virus scanner, no load test, no golden test with factory data.

## EMPLOYER ATTENTION
- اگر یک نفر هم بازرس و هم مدیر کیفیت باشد و اقدامی را فقط برای همکارش برنامه‌ریزی کند، آیا می‌تواند اثر همان اقدام را خودش تأیید کند؟ پیشنهاد: خیر.
- چه کسی مجوز جایگزینی ماده، تغییر ظاهری و تغییر فرایند را تأیید می‌کند؟ تا پاسخ شما، این مجوزها ثبت نمی‌شوند.
- دسترسی دیدن نام مواد و ابزارها هنوز موقت است و تأیید شما را می‌خواهد.
