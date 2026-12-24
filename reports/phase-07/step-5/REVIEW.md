VERDICT: REWORK

PHASE/STEP: PHASE_07 / 07.5 part 1 (pages 22, 23, 28, 48), work ahead, not a Gate, review round 1. COMMIT: 41722da (code 9ab49b2, base 28eae51)

One P1: after a lost answer the terminal leads the operator to count the same pieces twice. Eight P2, six P3. Rights, server privacy, honesty of figures and fidelity of the four pages are good. Probes ran in a private copy with own databases; only this file was written here.

## FIDELITY (own run, enforced; report values in brackets where they differ by more than 0.1)
| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 22 | 96.8 | 96.1 | 96.9 | 95.2 |
| 23 | 96.7 | 96.6 | 96.7 | 95.2 |
| 28 | 96.8 | 96.2 | 96.9 | 96.2 |
| 28, with the line that has work (own scratch change) | 96.5 | 95.7 | 96.8 | 95.7 |
| 48 | 97.5 | 98.1 | 96.2 | 98.5 |
| 03, 24 as in the harness | 97.1, 95.7 | 97.0, 95.0 | 96.7, 95.6 | 96.2, 95.2 |
| 03, 24 with the PHASE_07 floor seeded first | 96.7, 95.7 | 96.9, 95.0 | 96.3, 95.6 | **89.9**, 95.2 |

With the floor seeded first, pages 04, 05, 06, 15, 16, 17, 20, 30, 31, 32 and 51 all stay at 95.0 or more.

- **By eye:** the four pages follow the pictures: order, columns, cards, cycle, four large buttons, phone order of 23. Different by intent: brand colours, "تعیین نشده" for SWU figures, no second shift.
- **What the score says:** presence, layout, style and form checks are 100 % nearly everywhere (layout of 48 at 768 is 90 %); image structure is only 0.52 to 0.69 on 22, 23 and 28. 95 % means "same regions, labels and places", not "same picture".
- **Specs describe the mockup, not the built page.** Boxes are typed from the contact sheet and from page23_mobile.png; `p07_hand_specs.py` rewrites the committed files identically. The CSS takes its heights from the specs. 22 and 28 have no phone picture; their 390 / 768 target is derived from 23 and is an assumption (stated).
- **Changed seed order:** separating the test data is legitimate, no weight or threshold changed. But it does hide a defect that real use will show: page 3 on the phone falls to 89.9 with two more lines (REV-1058). Page 24 is not affected by the data; it was 95.0 at 1180 in both orders.

## CHECKS
- R01 OK: `git diff 28eae51 9ab49b2` holds PHASE_07 files and small additive shared changes; 21 and 51 are declared as not done.
- R02 OK: no SWU figure, second shift, rank or export. "At risk" on 48 is "تعیین نشده". Display account not built (DEC-052).
- R03 n/a: no migration.
- R04 ✘ REV-1051, REV-1052. The server itself is right: same key = one posting.
- R05 n/a: the engine is unchanged.
- R06 OK: new reads need `production.shift.manage`; other line 404, operator 403 (test and own probe); no-store; contract test counts 105 operations. Names are added only to answers whose permission already gave the record.
- R07 ✘ REV-1053 to REV-1056. RTL, four widths and no sideways scroll also with 95-character titles (own probe). Loading, error, stale, offline and denied states work.
- R08 OK: public-board answer has line, state, alert codes, shift title and time only. Figures of a person: himself, line supervisor, production manager, management; order by name. `secret_scan.py` 0 findings.
- R09 OK: reads only; writes go through the existing 07.4 commands.
- R10 n/a. R11 ✘ REV-1055.
- R12 ✘ REV-1057. Rerun by me: vitest 244 passed; lint, typecheck; ruff check; 79 backend tests (API shifts, contract, shifts, boards) passed; `p07_fit_css.py --check`; the four PHASE_07 specs and phase06 pass, page 48 only when run without phase06 before it.
- R13 OK, except the harness README (REV-1060).
- R14 left to the employer. The mockups are PROVISIONAL.

**Stand-ins.** `phase07_server.py` lies outside the backend, stops unless `ALEEKHAN_ENV=dev`, listens on 127.0.0.1 and is started only by the Playwright config. Nothing in the application refers to it. `days_ago` is in `platform_core/tests` and needs the database owner. Neither can be reached from the application.

**Shared files.** The changes in engTemplate, phase06Shared, ActionError, AppShell and nav only add; `phase06.spec.ts` passes. Nothing is weakened.

## ISSUES
- REV-1051 [P1] frontend/src/lib/useIntent.ts `abandon`, frontend/src/pages/phase07Shared.tsx `SaveState`, `StepDialog` — "رها کردن (اول فهرست ثبت‌ها را ببینید)" forgets the key, but reads nothing again and leaves the dialog open over the list, with the same number typed and the button active. — Repro: the server books 1 piece, the answer is cut, press "رها کردن": the page still says 5 made and 5 rows, "stale = no"; after a reload 6 and 6. One more tap records the pieces again under a new key. — Fix: abandon closes the dialog and reloads the lists; recording stays locked until the fresh list is there. — Regression test: E2E with a booked but lost answer, abandon, the new entry is visible before anything can be recorded.
- REV-1052 [P2] useIntent.ts `noAnswer`, `send` — any 4xx on the retry of an unanswered request counts as final, and the key is dropped. A 429, 401 or a CSRF 403 comes before the idempotency check and says nothing about the first request. — Repro: lost answer, retry gets 429 (simulated), "ذخیره نشد" disappears, press again: 3 became 5, two keys. — Fix: once an answer is missing, keep the key until success or a refusal that proves the first request was not booked. — Test: E2E or unit with 429 and 401 on the retry.
- REV-1053 [P2] ShiftSupervisorPage.tsx `StopDialog`, `EndStopDialog` — times come from the clock of the device. Fast by 10 min: start refused, "started_at: نامعتبر است". Slow by 10 min: end refused "ended_at: نامعتبر است"; when the stop is longer than the error, by the code, a wrong end is saved silently, and it changes the excluded minutes of people. — Fix: use the server time moved on by a monotonic clock, as page 48 does. — Test: E2E with a shifted device clock.
- REV-1054 [P2] ShiftSupervisorPage.tsx `last`, `pendingFrom`, `mayDecide` — only the newest handover is looked at. With the days 12-22 and 12-23 both waiting, accepting 12-23 removes the alert and 12-22 stays HANDOVER_PENDING for ever, unseen. By the code, if another person was the supervisor of 12-23, only he may decide 12-22, and the page never offers it to him. — Fix: list every waiting handover and offer it to the person the server allows. — Test: two waiting days, same and different supervisors.
- REV-1055 [P2] frontend/src/api/http.ts, useIntent.ts — no time limit for a write. When the network hangs without an error, the dialog showed "در حال ارسال…" for 65 s with "بستن" disabled and no word that nothing is confirmed. — Fix: time limit for shop-floor writes, then "ذخیره نشد" with the same key. — Test: request that is never answered.
- REV-1056 [P2] OperatorTerminalPage.tsx `wrong` — the correction keeps the row version from the moment it was opened. After a colleague recorded on the same operation it is refused (412) every time; "بارگذاری دوباره داده" in the message refreshes the list, but by the code not the opened entry. Closing and reopening at once was refused too. — Fix: take the version from the fresh list; reload after a conflict. — Test: a colleague's posting in between, then reload and correct.
- REV-1057 [P2] frontend/e2e/phase07-helpers.ts, tools/ci_local.sh `stage_e2e` — the normal E2E run (CI) does not set `E2E_P07_PORTS_FILE`; the seed then stops with an error (reproduced with the page 48 spec; the four specs share it). Page 48's first test also fails after phase06.spec.ts, because further lines move its line to page 2 of the board. — Fix: the runner sets the variable; the test looks for its line on all pages. — Test: the complete suite in one run, with its log.
- REV-1058 [P2, page 3 of PHASE_05] — 89.9 at 390 with two more lines: the list grows and pushes the panels below it (layout 75 %). The employer asked for 95 % without exceptions, and the factory will have several lines. Not caused by this step, but the new seed order takes it out of the gate. — Fix: a list of fixed height or "first lines + all" on page 3, and a gate run with more lines; or the employer decides. — Test: page 3 with 6 or more lines.
- REV-1059 [P2] ShiftSupervisorPage.tsx `FixDialog` (code read; stated as a risk in the report) — only batches still waiting on a line can be chosen. A wrong last count of a finished batch cannot be corrected on any page after the shift, although DEC-117 gives it to the production manager. — Fix: search by serial or the batches of the shift. — Test: correct a finished batch as production manager.
- REV-1060 [P3] fidelity.spec.ts, e2e/fidelity/README.md — page 28 is measured on a line without a shift: empty table, dashes. The README says "supervises and works on its first line". With the right line it is 95.7 at the lowest. — Fix: measure the filled page; also open the line with a running shift first for people with many lines.
- REV-1061 [P3] frontend/src/lib/nav.ts — management may read page 28 (DEC-120 (c)) but has no menu entry for it (needs `shift.read`); it is reached only through the chip on page 22.
- REV-1062 [P3] `PersonDialog`, `MineDialog` — DEC-113 (a) says rework time is shown apart. The server sends `rework_person_min`; no page shows it, and "دقیقه کار" contains it.
- REV-1063 [P3] OperatorTerminalPage.tsx `Big` and other disabled buttons — the reason is only in a tooltip and for screen readers; a touch screen shows neither.
- REV-1064 [P3] HallBoardPage.tsx `useShiftEnd` — the page also reads `/production/shifts`, whose answer has `supervisor_user_id` and the target texts, while its information box says such data is never sent for the board. Nothing of it is displayed. Give the end time in the board answer, or correct the text.
- REV-1065 [P3] phase07.css, texts — very long person or operation titles do not wrap in the table of 28 and push the other columns out of view; the shift title on 48 is cut. "Traceability", "Attendance + OPC + Targets + Downtime" and DEC numbers are not words for the shop floor.

## NOT CHECKED
The complete E2E suite and all 34 fidelity pages in one run; real phones, tablets and screen readers; load; migrations (none in this step); full backend suite.

EMPLOYER ATTENTION:
- طرح صفحه‌های ۲۲، ۲۳، ۲۸ و ۴۸ هنوز با تأیید موقت است؛ تأیید شما لازم است.
- صفحه ۳ روی گوشی با زیاد شدن خط‌ها به ۸۹٫۹٪ می‌رسد؛ باید اصلاح شود، مگر شما استثنا بدهید.
- تا فهرست علت‌ها تأیید نشود، توقف، مکث و ضایعات ثبت نمی‌شود.
