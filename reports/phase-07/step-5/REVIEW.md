VERDICT: REWORK

PHASE/STEP: PHASE_07 / 07.5 pages (rework 6), step review, not a Gate, round 7. COMMIT: 9ed4494d (frontend compared with 7bfb88d9)

One P1: a message of the page (saved, not saved, offline) pushes everything down, and pages 22, 23 and 28 fall to 84.0 to 93.0 %. With data alone the three pages now hold 95 % in everything I tried. Three P2 (loading failed, unknown is shown as "nothing", widths between the measured ones), five P3. Only this file was written here; probes ran in a private copy with own ports and databases, all dropped.

## FIDELITY (own runs, 1440 / 1180 / 768 / 390, threshold 95.0)
**The measuring was not loosened.** `config`, `score`, `measure`, `structure`, specs and the Playwright configuration are identical to 7bfb88d9 (`git diff --quiet`); `fidelity.spec.ts` only got data switches, off by default. My probe uses the same functions; its usual figures equal the implementer's to 0.01.

| Data state | 22 | 23 | 28 |
|---|---|---|---|
| usual | 96.70 / 96.13 / 96.97 / 95.65 | 96.69 / 96.52 / 97.14 / 95.83 | 96.30 / 95.55 / 96.58 / 95.57 |
| real data, all together: names of 200 characters, two works (one paused), 15 more people, 12 entries, 6 lines, 3 machines down, open stop, 5 days waiting | 96.29 / 95.93 / 96.47 / 95.67 | 96.03 / 96.02 / 96.38 / 95.42 | 96.02 / 95.55 / 96.32 / 95.49 |
| the same, reader without rights to act | 96.63 / 96.46 / 96.89 / 95.94 | - | 96.15 / 95.51 / 96.44 / **95.39** (lowest of the data states) |
| altered answers (22 states): no line, several warnings, numbers of 8 digits, 100 entries cut, long marks for namesakes, reasons of 480 characters, 30 and 90 more lines, 0 and 1 line, closed shift, no target, all paused, missing single reads, search without a hit, lists scrolled to the end | none below 95.48 | none below 95.57 | none below 95.39 |
| server fails after loading (old data stay, "قدیمی") | 96.42 / 95.95 / 96.73 / 95.40 | 96.46 / 96.44 / 97.42 / 96.23 | 96.48 / 95.69 / 96.86 / 95.60 |

| Message or failure | 22 | 23 | 28 |
|---|---|---|---|
| offline | **89.97 / 89.42 / 92.99 / 87.85** | **89.76 / 89.54 / 92.87 / 87.74** | **89.24 / 88.58 / 92.59 / 88.04** |
| saved | no writes | **89.87 / 89.84 / 93.01 / 91.98** | **89.87 / 89.03 / 92.95 / 91.78** |
| not saved, answer lost, dialog closed | no writes | **86.40 / 86.30 / 87.22 / 84.02** | **86.24 / 85.43 / 87.23 / 84.19** |
| main read fails at the first load | **92.89 / 92.55 / 93.18 / 92.28** | **91.84 / 91.85 / 91.79 / 90.95** | **91.85 / 91.57 / 91.56 / 90.76** |
| figures of people fail at the first load | - | - | **94.33 / 93.58 / 94.46 / 93.37** |
| history of five events opened by the person | 96.70 / 96.12 / 96.97 / 95.57 | 96.69 / 96.51 / 97.13 / 95.83 | 96.24 / 95.46 / 96.64 / **93.63** |

## THE PRICE OF THE FIXED HEIGHTS
- **At the four measured widths it is acceptable.** The four large buttons and "پایان این کار" stay outside the scrolling part; the reason why a button is off is its first line, so it is in view at the start. The first alert is in view. At 1440 and 1180 the table shows one to three people at once; all others must be scrolled.
- **Between these widths it is not:** REV-2164.
- **The line under the lists** was true at the measured widths, in both directions and with "فوری". At 901 it lies behind the next panel (REV-2164).
- **The opened history** makes its panel taller (28 at 390: 93.63). The person opens it himself and closes it with the same button; I do not count it as an issue, but the rule "without exception" would be met if it scrolled inside or opened as a dialog.
- **Keyboard:** every control and list is reached with Tab, in a sensible order, with a visible focus. After a stop is ended by keyboard the focus is on the list of alerts (run).
- **Touch:** the 44 px test passes on 22, 23 and 28 at the four widths, and no button lies under a neighbour at 1440, 1180, 768, 390 and 320 (own run). Exceptions at other widths: REV-2164.
- **200 % zoom:** a 1440 window (720 px) works. A 1280 window (640 px) does not: REV-2164.
- On the phone and tablet the alerts are still the last panel of the page. Known since round 5, no new issue.

## EARLIER ISSUES
| REV | State | Evidence |
|---|---|---|
| 2121 P1 | closed for data | tables above; the messages are REV-2161 |
| 2122 P2 | closed | run: open stop first, then five waiting days; page 22 the same |
| 2123 P3 | closed | run: list and dialog path, also their E2E test |
| 2124 P3 | closed at the measured widths | own hit test; rest in REV-2164 |
| 2125 P3 | partly | run: "علی رضایی CREW_A / CREW_B" are told apart; two without account and crew still look the same. REV-2168 |
| 2126 P3 | closed | maint spec passed once here; ten runs taken from the log |
| 2127 P3 | closed | run with cut lists, the note is in view |
| 2103, page side | text correct | field and sentence match `counts_for_people` of the server, also for a voided stop; KPI see REV-2167 |

## CHECKS
- R01 OK. R02 OK: no new rule in the pages. R03, R05, R10 n/a for the pages. R04 OK: tables above.
- R06, R08 OK: no permission changed. `tools/secret_scan.py`: 0 findings (tree only, own run).
- R07 ✘ REV-2161 to REV-2164. R09 OK: existing reads, one optional field.
- R11 OK: E2E specs include axe checks. R12 OK, own runs: `phase07-full` and `-maint` 23 passed; vitest of PHASE_07 141 passed, with the contract test that failed in the report; fit CSS check clean.
- R13 OK: the report says itself that "saved" and "offline" push the page down and that 44 px is not met by the page chips. Section 58 still shows 1 failed unit test; 9ed4494d corrected it.
- R14 left to the employer.

ISSUES:
- REV-2161 [P1] frontend/src/pages/phase07Shared.tsx:33 (`{notices}` in the flow of `T7Page`), SavedStrip, OfflineStrip, SaveState; styles/phase07.css:105 — a message moves all panels down (72 px on page 28 at 1180 for "saved"); pages 22, 23 and 28 fall to 84.0 to 93.0 %. "Saved" appears after every record and stays until it is closed, so this is the normal state of an operator. Offline comes twice: the band of the shell (components/AppShell.tsx:239) and the strip. On the phone the "saved" strip is also out of view: after "توقف" it stood 212 px above the screen. — Repro: score after `do-pause` and `step-go`; `context.setOffline(true)`; abort the POST, close the dialog. — Expected: at least 95 % with each message at the four widths, without a change of scoring, and the message in view where the person stands. For example a message fixed at the edge of the screen that covers no button and no alert, or a reserved place. "Not saved" keeps its two buttons and stays until it is settled. Offline is said once. — Test: switches `saved`, `offline`, `notsaved` in the harness, enforced; at 390 the message is in the viewport after a record.
- REV-2162 [P2] components/States.tsx:43 inside the fixed panels, phase07Shared.tsx `Table7` — the first load fails: the error box is higher than its panel and stands 15 to 44 px outside it (pages 23 and 28 at 1440 and 1180, page 28 also at 390), with the button "تلاش مجدد" over the edge. The pages have 90.8 to 94.5 %, because the whole content is replaced. — Repro: 503 for `/production/terminal/my-work` or `/production/line-board`. — Expected: the box stays inside its panel (compact or scrolling). The frame stays: head of the table, bars, tiles and the buttons switched off, with the error in it; then 95 % is reachable too. — Test: the two reads fail, no child leaves its panel, score enforced.
- REV-2163 [P2] OperatorTerminalPage.tsx:149, 158 and 168 (`loading={work.isPending}`, `current-strip`), ShiftSupervisorPage.tsx `AlertsPanel` and ProductionLinesPage.tsx:154 — what could not be read is shown as "nothing". Page 23 after a failed read: "هشداری نیست", "۰ مورد", "در این شیفت چیزی ثبت نکرده‌اید", "بدون کار باز". Page 28 with an open stop, when only `/production/downtimes` fails: the stop is missing in the alerts, the count says 1, and no error is on the page; the only sign is "—" in the KPI. Page 22 uses the same reads in the same way (read in the code). Not new in this rework. — Expected: a panel whose source failed says that it does not know, and the alerts say which part is missing ("توقف‌ها دریافت نشد"), as an urgent entry. — Test: each read of the alerts fails alone; "هشداری نیست" does not appear.
- REV-2164 [P2] styles/phase07-fit.css (`height` in cqw), phase07.css (`.p7scroll` min-height 96 / 60 px) — the heights are right at four widths only; between them the panels are too low for their content. Own run: 1280x720, 1201, 1024x768, 901, 601 and 320: page 23 shows no whole row of the table. 1366x768, page 28: one of 15 people and one of six alerts. 1201 and 1101: no whole alert; the open stop is cut. 901: "پایان این کار" stands 13 px outside its panel, and the line under the table lies behind the next panel, so rows are hidden without a sign. Events cut at 1280, 1201, 1024, 901, 601, 320 (4 to 28 px). "اصلاح" and names cannot be hit over 44 px in such a low list. 640 (a 1280 window at 200 % zoom) and 601, page 28: names stand letter by letter, the serial is broken in two. — Expected: a smallest height for each panel that holds at least two whole rows, one whole alert and everything that does not scroll; below that the panel grows. The four measured widths do not change. Table columns get a smallest width and scroll sideways. — Test: widths 1366, 1280, 1024, 901, 640 and 320: nothing leaves its panel, at least one whole row, the 44 px test.
- REV-2165 [P3] phase07.css `.p7tiles` (min-height 58 px) — with "داده قدیمی" in the panel (page 23 at 1180), or with a low panel (1024, 901), the figure stands over the upper edge of its tile. — Expected: smaller figure or a higher smallest tile. — Test: the tile check of `phase07-full` also in the stale state.
- REV-2166 [P3] phase07Shared.tsx `SavedStrip` — after "بستن پیام" the focus is on the page body (run). — Expected: back to the last control, as after a dialog. — Test: `activeElement` after closing by keyboard.
- REV-2167 [P3] ShiftSupervisorPage.tsx (`stopsWhere`, KPI "توقف خارج از کنترل") — a stop with `counts_for_people === false` still counts in the minutes of this card, while the dialog says that it gives no minutes to people. Read in the code. — Expected: leave it out, or say on the card that it is the time of the line. — Test: one such stop, the card and the sentence agree.
- REV-2168 [P3] phase07Shared.tsx `Name`, labels07.ts `nameText` — the mark can now be a crew code and is shown bare ("علی رضایی CREW_A"); nobody says what it is. Two people without account and crew ("حسن کریمی" twice) have no mark and no hint. — Expected: "گروه CREW_A" for a crew (the server must say which kind it is), and for the others a hint that the system can not tell them apart and that a crew code can be added. — Test: the three cases in the presence and start dialogs.
- REV-2169 [P3] phase07.css `.p7table td` (`overflow-wrap: anywhere`) — next to a long username the serial breaks: "۶۳۰۱ / ۲" on page 28 at 1180. It can be read wrongly. — Expected: the serial never breaks. — Test: height of the serial cell with a long mark is one line.

## RUN HERE / TAKEN FROM LOGS
- Run: about 45 states on the three pages with the scorer of the harness, one run with real data of all switches together; 20 window sizes from 320 to 2560; keyboard, focus, hit areas; `phase07-full`, `phase07-maint`; vitest of PHASE_07; fit CSS; secret scan.
- From logs: the implementer's 15 enforced runs and 31 states, pages 48 and 51, the other PHASE_07 E2E specs (94 passed), ten runs of maint, lint, typecheck, build.
- Not checked: the other 29 fidelity pages, backend suites, a real phone, a real screen reader. Zoom was tested as the matching window width.

EMPLOYER ATTENTION:
- با هر نوع داده‌ای که آزمایش شد، صفحه‌های ۲۲، ۲۳ و ۲۸ بالای ۹۵٪ ماندند.
- ولی وقتی پیام «ثبت شد»، «ذخیره نشد» یا «ارتباط قطع است» می‌آید، صفحه پایین می‌رود و شباهت به ۸۴ تا ۹۳٪ می‌رسد؛ باید اصلاح شود.
- اگر فهرست توقف‌ها از سرور نیاید، صفحه سرپرست توقف باز را نشان نمی‌دهد و چیزی هم نمی‌گوید؛ این هم باید اصلاح شود.
- تصمیم تازه‌ای از شما لازم نیست. این بررسی جای پذیرش Gate را نمی‌گیرد.

---

# ROUND 6 (7bfb88d9), superseded

Round 6 result: REWORK

PHASE/STEP: PHASE_07 / 07.5 pages (rework 5 and part 11), step review, not a Gate, round 6. COMMIT: 7bfb88d9 (frontend compared with 4d3d5894)

One P1: pages 22 and 23 still fall below 95 % with ordinary data (REV-2121). Page 28 holds. More people, rows and alerts no longer move any panel: that part of REV-1961 is solved. One P2 (order of alerts), five P3. Only this file was written here; probes ran in a private copy with own ports and databases, all dropped.

## FIDELITY (own runs, threshold 95.0, scoring untouched)
| Data | Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|---|
| usual | 22 | 96.7 | 95.9 | 96.9 | 95.1 |
| usual | 23 | 96.6 | 96.4 | 96.9 | 95.5 |
| usual | 28 | 96.4 | 95.7 | 96.7 | 95.4 |
| A. 40 more people, 25 more lines, 5 broken machines, open stops on two lines | 22 | 96.9 | 96.0 | 97.2 | 95.2 |
| A | 23 | 96.6 | 96.4 | 96.9 | 95.5 |
| A | 28 | 96.5 | 95.6 | 96.8 | 95.5 |
| B. four handovers waiting and an open stop | 22 | 96.8 | 96.0 | 97.0 | 95.3 |
| B | 23 | 96.6 | 96.4 | 96.9 | 95.5 |
| B | 28 | 96.5 | 95.7 | 96.8 | 95.6 |
| C. no work runs (before the first start), run 1 / run 2 | 22 | 96.5 / 96.5 | 95.7 / 95.7 | 96.7 / 96.7 | **94.92 / 94.89** |
| C | 23 | 96.6 | 96.5 | 96.6 | 95.2 |
| C | 28 | 96.4 | 95.7 | 96.7 | 95.5 |
| D. no work and no shift today | 22 | 96.5 | 95.7 | 96.7 | **94.96** |
| D | 23 | 96.7 | 96.6 | 96.6 | 95.3 |
| D | 28 | 96.3 | 96.0 | 97.0 | 95.8 |
| E. two machines down, names of about 60 characters | 22 | 96.2 | **93.9** | 96.9 | 95.1 |
| F. operator has two open works, both running | 23 | 96.2 | 96.2 | 96.6 | 95.2 |
| G. the same, the first one paused | 23 | **91.2** | **91.1** | 96.3 | **94.9** |
| H. one work, paused | 23 | 96.4 | 96.2 | 96.4 | 95.01 |
| G with names of 30 to 50 characters for line, station and operation | 22 | 96.3 | 95.8 | 96.7 | **94.9** |
| the same | 23 | **91.0** | **90.9** | 96.0 | **94.9** |
| the shipped switch `FIDELITY_FLOOR_LONG_NAMES=1` alone | 22 | 96.2 | 95.8 | 96.6 | **94.94** |

Stress case, not the basis of the verdict: A with names of about 110 characters gives 22 94.2 / 90.4 / 96.2 / 90.9, 23 94.2 / 90.8 / 96.4 / 95.1, 28 96.3 / 95.5 / 96.3 / 95.2.

- **The measuring was not loosened.** `config`, `score`, `measure`, `structure`, the specs, `handoff` and the Playwright configuration are identical to 4d3d5894 (`git diff --quiet`). The change in `fidelity.spec.ts` adds data only, off by default.
- **Two causes remain.** (1) The panels above the alerts have no limit: "کار فعلی اپراتور" (23) grows by the list "کارهای باز من" and the line of the reason; "بار منابع مشترک" (22) grows by the names of broken machines. Then the alerts, and on page 23 also tasks and rules, leave their place. (2) Page 22 at 390 has all panels in place, but the picture comparison leaves a margin of about 0.1 points, so ordinary data decide whether it passes.
- The report's 95.017 for page 22 with long names was not repeatable: the same switch gave 94.94 here.

## CAN AN ALERT OR A ROW BE MISSED?
- **Nothing is cut without a sign.** In every run above each list with hidden entries had its line with the right direction, also the clipped last row. The head gives the total of the alerts.
- **But the most urgent alert can be the hidden one:** REV-2122.
- Arrow keys, Page Down, End, Home and Space move the list and the line follows (run). Regions have names; the lists are complete in the accessibility tree.

## REV-1961 TO REV-1965
| REV | State | Evidence |
|---|---|---|
| 1961 P1 | open in part | solved for people, entries, lines and alerts; remainder is REV-2121 |
| 1962 P3 | closed | run: dialogs and alerts 44 px. Buttons of the pages themselves: REV-2124 |
| 1963 P3 | closed | own probe at 390: after Space, twice, with helpers of the own and another line, the focus stays on the person; after Escape it is on the opening button |
| 1964 P3 | closed for people with an account | own probe, six people with one name: the four with an account have their username in table and dialog. Remainder REV-2125 |
| 1965 P3 | closed | no "جانشین" and no "موقت" left in the PHASE_07 pages and labels |

## THE TEST phase07-maint.spec.ts:430
**Likely cause found; it is the test, not the page.** `shots7` ends at 1440, then the test sets 390 and measures at once, while the shell still slides (`app/padding-right`, about 230 ms). In an own probe buttons failed the same check only while that transition ran: the upper edge lay under the sticky head of the table ("درخواست"). After 60 ms or more, and with reduced motion, there was no failure. The failed run itself cannot be replayed (nine buttons there, five here), so this is not proven for it. REV-2126.

## CHECKS
- R01 OK. R02 OK: DEC-160, 161, 164 and 165 are approved; DEC-158 and 159 are still provisional and are marked so in the code.
- R03, R05, R10 n/a for the pages. R04 OK: tables above.
- R06, R08 OK: no permission changed in the pages. `tools/secret_scan.py`: 0 findings (tree only, own run).
- R07 ✘ REV-2121. R09 OK: existing reads, one additional optional field.
- R11 OK: covered by the specs run.
- R12 OK, own runs: `phase07-full`, `-startfor`, `-standin`, `-maint` 31 passed; vitest of PHASE_07 127 passed; typecheck, eslint and the three fit CSS checks clean.
- R13 ✘ minor: the report calls page 22 with long names passed with 95.017, which does not repeat.
- R14 left to the employer.

ISSUES:
- REV-2121 [P1] frontend/src/styles/phase07.css (`.p7t__side`, `.p7work`), OperatorTerminalPage.tsx (`my-open-work`, `pad-why`), ProductionLinesPage.tsx (`downNames`, `fact-down`) — pages 22 and 23 below 95 %. — Repro: after `seed7` in `fidelity.spec.ts`, each alone: close all activities (22 at 390: 94.9); start the first operation of the second batch for the same operator, then `pause_activity` on the first (23: 91.2 / 91.1 / 94.9 at 1440 / 1180 / 390); two machines down with 60-character names (22 at 1180: 93.9); `FIDELITY_FLOOR_LONG_NAMES=1` (22 at 390: 94.94). `FIDELITY_ENFORCE=1`. — Expected: at least 95 % in all of these, without a change of scoring. The panels above the alerts keep the height of the picture too, and page 22 at 390 gets a real margin. — Test: switches for "no work running", "two open works, one paused" and "long machine names, two down", enforced alone and together.
- REV-2122 [P2] ShiftSupervisorPage.tsx:212 and 367-398 (`transferAlerts`, `alertsOf`), OperatorTerminalPage.tsx:210 — alerts are not ordered by urgency. Page 28 at 1180 with four handovers waiting: one yellow entry is in view, and the only red one (open line stop, with "پایان توقف") is the last of five. The line says "۵ هشدار پایین‌تر", not that one is urgent. Page 22 is right already. — Expected: red first, then decisions, then information, in a stable order; the line names urgent entries when some are out of view. — Test: four waiting days and an open stop, the stop is the first alert.
- REV-2123 [P3] phase07Shared.tsx, `ScrollBox` — the focus is lost when the list shrinks. Put the focus on the alert list, let the alerts be settled elsewhere: on the next refresh `tabindex` goes and the focus is on the page body. — Expected: `tabindex` stays while the list has the focus. — Test: `activeElement` after the list fits again.
- REV-2124 [P3] styles of `.p7t` page actions and table tools — below 44 px outside the dialogs. Page 28: "ثبت تحویل شیفت" 28 px at 1440 and 34 px at 390; "حضور و غیاب", "توقف خط", "اصلاح ثبت", "شروع یا ادامه کار" 37 px; "مشاهده تاریخچه" and names 32 px. Not new; the report names only the small text buttons. — Expected: 44 px to press, an invisible edge as on page 51 is enough. — Test: the hit test of page 51 on 22, 23 and 28.
- REV-2125 [P3] supervisorStart.tsx, ShiftSupervisorPage.tsx (people table, presence) — two people of one line with the same name and no account look exactly alike (own probe). The wrong one can be given the work or the absence. The report says so. — Expected: another mark the server may show, for example the personnel number, or a clear hint that the two cannot be told apart. — Test: two namesakes without accounts.
- REV-2126 [P3] e2e/phase07-maint.spec.ts:444 (width set, no wait before the measurement) — measures during the slide of the shell, see above. — Expected: wait for the end of the transition (as `atEveryWidth` does) or use reduced motion. — Test: ten runs in a row.
- REV-2127 [P3] OperatorTerminalPage.tsx:272, ShiftSupervisorPage.tsx (`truncated`) — "فقط ۱۰۰ ثبت آخر نشان داده شده است" and "همه ردیف‌ها نشان داده نشده‌اند" stand inside the scrolling list, below its last row, so they are out of view. The line counts only what was loaded. Read in the code, not run. — Expected: the note outside the scrolling part. — Test: a truncated answer, the note is in view.

## TAKEN FROM LOGS, NOT RUN
All PHASE_07 E2E specs (`part11_e2e_phase07.log`: 90 passed and 1); build; the implementer's other switches; page 48 and 51 fidelity. Not checked: the other 29 fidelity pages, backend suites, real phones and a real screen reader (only the accessibility tree was read).

EMPLOYER ATTENTION:
- صفحه ۲۸ با هر تعداد نفر و هشدار بالای ۹۵٪ ماند. صفحه‌های ۲۲ و ۲۳ در چند وضعیت عادی هنوز زیر ۹۵٪ می‌روند (کمترین ۹۰٫۹٪) و باید اصلاح شوند.
- هیچ هشداری بی‌نشانه پنهان نمی‌شود، ولی هشدار فوری گاهی آخر فهرست می‌آید.
- تصمیم تازه‌ای از شما لازم نیست. این بررسی جای پذیرش Gate را نمی‌گیرد.

---

# ROUND 5 (4d3d5894), superseded

Round 5 result: REWORK

PHASE/STEP: PHASE_07 / 07.5 pages (rework 4 and part 9), work ahead, not a Gate, review round 5. COMMIT: 4d3d5894 (frontend compared with 624015da)

One P1: pages 22, 23 and 28 fall below 95 % with more rows or one more alert (REV-1961). The new actions of page 28 work, REV-1221 to REV-1225 are closed. Four P3. Only this file was written here; probes ran in private copies (other ports, own databases, dropped again).

## FIDELITY, PAGE 28 (own runs, threshold 95.0)
| Data | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| usual | 96.5 | 95.7 | 96.7 | 95.3 |
| long names of line, people and stations | 96.4 | 95.6 | 96.6 | 95.3 |
| 6 more people | 96.4 | 95.7 | 96.6 | **93.3** |
| 15 more people | 96.4 | 95.7 | 96.6 | **93.3** |
| long names and 6 more people | 96.4 | 95.6 | 96.5 | **93.4** |
| one open line stop (one more alert) | 96.6 | **92.3** | 96.9 | 95.3 |
| open stop and 6 more people | 96.5 | **92.3** | 96.7 | **93.3** |
| long names, 15 more people, open stop | 96.4 | **92.2** | 96.6 | **93.3** |

Other pages:

| Page, data | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 22 usual | 96.8 | 96.1 | 96.9 | 95.2 |
| 23 usual | 96.7 | 96.5 | 96.6 | 95.2 |
| 48 usual | 97.6 | 98.1 | 98.4 | 98.4 |
| 22, all together* | 95.8 | **91.9** | 96.6 | **93.3** |
| 23, all together* | 96.6 | **91.5** | 96.5 | 95.2 |
| 48, all together* | 97.3 | 97.7 | 98.2 | 98.4 |

\* long names, 15 more people, an open stop and three more output entries. The single causes were not separated for 22 and 23.

- **Not new, but never seen before.** The old pages (frontend/src of 624015da) give the same: 93.4 at 390 with 6 more people, 92.3 at 1180 with an open stop.
- **Why the earlier rounds missed it.** `FIDELITY_LONG_NAMES` and `FIDELITY_MORE_LINES` act before page 3. The floor of pages 22, 23 and 28 is seeded later, so its line, people and stations kept short names and three rows. The "long names" rows for these pages in rounds 3 and 4 therefore proved nothing. My runs changed the data after the floor was seeded; scoring, specs and thresholds are untouched (`frontend/e2e/fidelity` is identical to 624015da in the commit).

## REV-1221 TO REV-1225
| REV | State | Evidence |
|---|---|---|
| 1221 P2 | closed | run: hall account without a touch, also after a new sign-in, all 14 lines come. Own sizes: 1920x1200, 1366x768, 1280x560, 1280x720, 2560x1080, 1080x1400, 2160x3840, 1600x900: nothing cut. F11 only simulated |
| 1222 P3 | closed | pictures: number in one piece, Latin, in the right place |
| 1223 P3 | closed | own probe: "9:00" and "۱۰:۰۰" are taken; the sentences for the refusals were read |
| 1224 P3 | closed | run: focus inside the dialog after "look" |
| 1225 P3 | closed | (a) unit test; (b) run at 390; 360 not measured |

## NEW ACTIONS OF PAGE 28 (real backend)
| Case | Start for others | Stand-in | Void |
|---|---|---|---|
| double click | one request (run) | one (run) | one (own probe) |
| answer lost, sent again | same key, once (run) | same key, once (run) | same key, once (run) |
| dropped, delivered late (own probe) | 409 COMMAND_CANCELLED, nobody added | 409, supervisor unchanged | 409, still valid |
| colleague was faster (412) | shown when resuming (run) | new name shown first (run) | "قبلاً باطل شده است", nothing sent twice (own probe) |

- **Check before pressing:** number of people, skill and machine are said, the button is off and no request goes out (run). If that check fails, the button stays on and the page says that the server decides at the start (own probe).
- **Who:** the supervisor gets no stand-in button and 403 on its read, and no void button. The production manager cannot start work and reads why. Management sees everything disabled; Quality and operators have no access (own probe).
- **Decisions:** the pages follow DEC-160, DEC-161 and the approved voiding of a late stop.
- **Honesty:** SWU stays "تعیین نشده"; skill is only yes or no; the page says that the new supervisor gets no message. Nothing made up found.

## CHECKS
- R01 OK. R02 OK: all three rules are approved by the employer.
- R03, R05, R10 n/a for the pages. R04 OK: table above.
- R06, R08 OK: roles probed; `tools/secret_scan.py` 0 findings (tree only).
- R07 ✘ REV-1961. RTL, axe and four widths run; 44 px REV-1962; focus REV-1963.
- R09 OK: existing commands only. R11 OK: lost answers and offline run.
- R12 OK, own runs: six PHASE_07 specs (latestop, standin, startfor, hall, terminal, sendback) 40 passed, backend stopped 1 passed; vitest of PHASE_04, 06 and 07 185 passed; typecheck and eslint of src clean.
- R13 ✘ minor: the report shows only the usual data for page 28, and still calls the approved rules provisional (REV-1965).
- R14 left to the employer.

ISSUES:
- REV-1961 [P1] frontend/src/styles/phase07.css (table and alerts panel of `.p7t`), pages 22, 23, 28 — more rows or one more alert push the lower panels down. Page 28 at 390: from the fourth person on, "rules" is misplaced. Page 28 at 1180: with one open stop, "tasks" and "rules" are misplaced. Pages 22 and 23 fail at 1180, page 22 also at 390. — Repro: in `fidelity.spec.ts`, after `seed7`, add 6 `f5.member(home_line=<SYN-L1 line>)`, or `start_downtime` on that line; `FIDELITY_ENFORCE=1 FIDELITY_PAGES=28`. — Expected: at least 95 % at every width; table and alerts keep the height of the picture and scroll inside, reachable by keyboard, nothing cut. — Test: switches for long names, more people, more entries and an open stop that act after the floor is seeded; enforced runs of 22, 23, 28, each cause alone and together.
- REV-1962 [P3] frontend/src/pages/supervisorStart.tsx:133, 190; ShiftSupervisorPage.tsx:727, 728 — the text buttons are 25 px high (measured at 390: "انتخاب کار دیگر", "توقف روزهای قبل…", "ثبت‌های دیرهنگام این خط"; "ادامه کار متوقف" has the same class). They are the only way to those steps, and two lie directly below each other. The button "تعیین سرپرست جانشین" in the alert is 39 px. The start test leaves `.btn--link` out of its 44 px check. — Expected: 44 px to press. — Test: the same check without the exception.
- REV-1963 [P3] supervisorStart.tsx, `matches` / `others` — choose somebody of another line, search for another name, take the first one out by keyboard: his row disappears and the focus falls to the page body; the next Tab starts at the top of the dialog. — Expected: the row stays until the search changes, or the focus goes to the next person. — Test: `activeElement` inside the dialog after Space.
- REV-1964 [P3] supervisorStart.tsx (people), supervisorStandin.tsx:57 — people with the same name look exactly alike: two "علی رضایی" of one line, two supervisors with one name. A wrong choice books the work, or gives the handover, to the wrong person. With more than 20 of one name the hint "نام را کامل‌تر بنویسید" cannot help. — Expected: when names are equal, one more distinguishing mark that the server may show; needs a small API addition. — Test: two equal names can be told apart.
- REV-1965 [P3] labels07.ts:11, 101, 133, 154, and headers of the three supervisor*.tsx files — wording. The page says "جانشین", the refusals say "جایگزین" for the same person. `DEC-068` still calls the stand-in, the own-line rule and voiding "موقت", though they are approved (shown only if a rule is switched off). — Expected: one word, and only the rules that are still provisional. — Test: text of the refusals.

## NOT CHECKED
Backend suites and migrations; build; the specs supervisor, writes, late, lines and maint (taken from log `part9_e2e_phase07`: 84 passed); page 51 and the other 29 fidelity pages; page 48 at 360; F11, real phones, wall screens and screen readers. In my probe "booked, answer lost, dropped" for the start the work was there once, but I did not capture the message. PHASE_04 parts of the difference were not reviewed (merged from PHASE_06).

EMPLOYER ATTENTION:
- صفحه‌های ۲۲، ۲۳ و ۲۸ با نفرات یا هشدار بیشتر زیر ۹۵٪ می‌روند (کمترین ۹۱٫۵٪) و باید اصلاح شوند.
- سه قاعده تازه (شروع کار کمکی، سرپرست جانشین، باطل کردن توقف) با تصمیم شما می‌خواند.
- این بررسی جای پذیرش Gate را نمی‌گیرد.

---

# ROUND 4 (624015da), superseded

Round 4 result: PASS

PHASE/STEP: PHASE_07 / 07.5 pages (rework 3) and the two new actions of page 28 (07.4), work ahead, not a Gate, review round 4. COMMIT: 624015da (frontend compared with b1c741d4)

No P0 or P1 is open. REV-1161 to REV-1167 are closed; REV-1162 leaves a remainder for F11 and kiosk browsers (REV-1221, P2), to be closed before a real screen hangs in the hall. Four P3. Only this file was written here; probes ran in a private copy (other ports, nothing else changed) with own databases, dropped again.

## FIDELITY (own runs, enforced, threshold 95.0, all passed)
| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 03 | 97.1 | 97.1 | 96.6 | 96.2 |
| 22 | 96.8 | 96.1 | 96.9 | 95.1 |
| 23 | 96.7 | 96.5 | 96.6 | 95.3 |
| 28 | 96.5 | 95.7 | 96.7 | 95.3 |
| 48 | 97.6 | 98.2 | 98.4 | 98.4 |
| 51 | 97.0 | 97.9 | 97.8 | 98.2 |

Long names and six more lines together:

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 03 | 97.0 | 96.9 | 96.4 | 96.3 |
| 22 | 96.7 | 95.8 | 96.8 | 95.2 |
| 23 | 96.7 | 96.5 | 96.6 | 95.3 |
| 28 | 96.5 | 95.7 | 96.7 | 95.3 |
| 48 | 97.4 | 97.9 | 98.4 | 98.4 |
| 51 | 97.0 | 97.9 | 97.8 | 98.4 |

Page 48, one cause at a time:

| Data | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| long names only | 97.4 | 97.9 | 98.4 | 98.4 |
| six more lines only | 97.6 | 98.2 | 98.4 | 98.4 |

`frontend/e2e/fidelity` is identical to b1c741d4; config, score, measure, structure, specs and tools also to 6c0582fa (`git diff --quiet`). Page 22 at 390 has almost no margin.

**Names near 200 characters: not a realistic case, no issue.** Own probe, 12 lines, all three alerts on every card, how far the alerts panel moves down:

| Characters | 1440, 1180 | 768 | 390 |
|---|---|---|---|
| 60 | 0 px | 0 | 0 |
| 95 | 0 | 6 | 0 |
| 120 | 0 | 0 | 0 |
| 150 | 0 | 29 | 9 |
| 199 | 0 | 59 | 62 |

So the page holds up to 120 characters with every alert at once. 200 is the limit of the field, not the length of a line name. No fidelity score was taken for these lengths.

## REV-1161 TO REV-1167
| REV | State | Evidence |
|---|---|---|
| 1161 P1 | closed | tables above |
| 1162 P2 | closed for the button | own probe at 1920x1080, 1366x768, 3840x2160, also 1280x1024, 1024x768 and 1080x1920, names of 16, 60 and 199 characters, 9 lines, 7 alerts: nothing below the edge or outside a card. Turning by itself: run (hall spec). F11 and kiosk: REV-1221 |
| 1163 P3 | closed (read) | the four machine stop commands of PHASE_05 use the closed key rule. Same rule seen working on the new writes of page 28 |
| 1164 P3 | closed | own probe, next section |
| 1165 P3 | closed | run: a future return time is refused in the dialog (maint spec); command read |
| 1166, 1167 P3 | closed | run: slow lists and lost answer in the maint spec: "بستن" works, the certificate step comes back with the page |

## DISPLAY ACCOUNT, OWN PROBE
15 addresses, typed while signed in and also with a reload (status, home, sessions, users, orders, unknown ones, sub-paths): always the board and its address. The only links are the skip link and the board; no search, no bottom bar; the user menu has only "خروج". Production reads give 403. Session gone while in full screen: sign-in page within 45 s, browser full screen ends, after signing in the board again, but not in full screen (REV-1221).

## PAGE 28, NEW ACTIONS, OWN PROBES ON THE REAL BACKEND
| Case | Send back and count | Late stop |
|---|---|---|
| double click, answer lost, sent again | one record, one key (count and recount) | one record, one key |
| dropped, delivered late | 409 "the sender dropped this request", nothing booked | 409, nothing booked |
| booked, answer lost, dropped | "در سرور ثبت شده بود؛ دوباره ثبت نکنید" | not probed |
| colleague was faster (412) | "این شمارش در این فاصله برگردانده شده است", choice cleared, no second write | no version; an overlap is refused and explained |

- **Who, same day:** the receiving supervisor sends back. The production manager sees the count, disabled, with "برگرداندن: سرپرست خط گیرنده", as the server rules.
- **Who, after the end of the day:** the supervisor is disabled with "فقط مدیر تولید"; the production manager's went through.
- **Others:** management sees page 28 without these actions; Quality and operators get no access. The late stop is offered to the production manager only.
- **Recount that differs again:** disputed, nothing handed over, and the sender's alert comes back.
- **Late stop:** today is refused in the dialog; end before start becomes the next day and is said; mark and reason stand in the events and the list.

## MERGE WITH PHASE_06
Error texts through `errorLabels.ts`: seen in the refusals above. BOM dialog and observer picker: unit tests and all 7 tests of `phase04.spec.ts` pass; the difference was read, nothing found.

## CHECKS
- R01 OK: rework 3, the two actions of questions 9 and 10, the merge.
- R02 OK: both rules PROVISIONAL in `PHASE_07_WORKAHEAD_DECISIONS.md` and switchable.
- R03, R05, R10 n/a for the pages (backend: other reviewer).
- R04 OK: one key per action, probes above.
- R06, R08 OK: roles probed; `tools/secret_scan.py` 0 findings (tree only).
- R07 OK with P3: 44 px measured in the new dialogs at 390; RTL REV-1222; focus REV-1224; axe clean in the run.
- R09 OK: existing commands only.
- R11 OK: lost answers, offline and slow lists run.
- R12 OK, own runs: complete E2E 138 passed, backend stopped 1 passed; vitest 327 passed; lint and typecheck clean; fit CSS of PHASE_05 and 07 up to date.
- R13 OK: the report names the F11 limit and the 200 characters itself.
- R14 left to the employer.

ISSUES:
- REV-1221 [P2] frontend/src/pages/HallBoardPage.tsx `useFullScreen` — only the button gives the wall layout. With F11, a kiosk browser, or after every new sign-in, the ordinary page is shown: at 1920x1080 it is 1258 px high, at 1366x768 the second row of cards is cut (851 px), at 3840x2160 names stay 18 px; and the lines do not turn: after 36 s still lines 1 to 4 of 14. A stop on line 5 or later is not on the visible cards, and the alerts panel is cut. The page itself advises F11 when the browser refuses. — Repro: display account, viewport 1920x1080, 14 lines, do not press the button. — Fix: wall layout and turning also when `matchMedia("(display-mode: fullscreen)")` matches, and always for the DISPLAY account. — Test: display account at the three sizes without the button: nothing below the edge, all lines come.
- REV-1222 [P3] frontend/src/pages/ShiftSupervisorPage.tsx:307 `goodsOf` — the Latin batch number is not isolated in the Persian line, and its digits are turned into Persian ones ("WB-۱۴۰۵-CD۵۳F۹۵۰D۶"). In the send-back list the day of the date jumps before it: "دسته ۴ · WB-1405-CD53F950D6 دی ۱۴۰۵". — Fix: `<bdi dir="ltr">` around the number, isolation characters in plain texts. — Test: the order of the two parts on the screen.
- REV-1223 [P3] same file, `LateStopDialog`, `StopDialog` — refusals name the field in English and do not help: "ended_at: نامعتبر است" (end not reached yet), "started_at: نامعتبر است" (before the first shift), "late_reason: الزامی است" (production manager enters 1500 minutes in the ordinary stop, where that field does not exist). "9:00" disables the button without a reason. With the rule switched off, the topic of `DEC-068` in labels07.ts:11 names the handover between lines instead of the late stop (simulated answer). — Fix: `fields` with Persian names, one sentence for each case, accept "9:00" or say the format, a topic that fits both rules. — Test: these cases.
- REV-1224 [P3] frontend/src/pages/phase07Shared.tsx `LookButton` — after "وضعیت تازه را دیدم" the focus falls to the page body; the next Tab does return into the dialog. — Fix: focus the first field or the submit button. — Test: `activeElement` inside the dialog.
- REV-1225 [P3] ShiftSupervisorPage.tsx:898, `transferAlerts`; phase07.css:746, 749 — two small ones. (a) Two counts sent back between the same lines: "شمارش دوباره" on the second one is booked by the server for the oldest; the first alert goes, the second stays, and `recount_of` names the other reason. No quantity is wrong. — Fix: offer the button only on the oldest of a batch and pair of lines. (b) Page 48 with long names: "شیفت باز نشده" covers the dash by 5 px at 390 and 20 px at 360; a real percent will be wider. — Fix: let the chip take its own row there. — Tests: two counts sent back, the second alert; chip and figure do not overlap.

## NOT CHECKED
Backend suites, migrations and the build; the other 28 fidelity pages; real phones, wall screens and screen readers; F11 itself (the ordinary page at the size of the screen was measured, headless); the 12-hour session limit by waiting; ClamAV; own clicks in the BOM dialog and observer picker beyond the existing tests; a hand-over for the first time, which has no page yet, so a first count that ends in dispute is not shown to the sender on page 28.

EMPLOYER ATTENTION:
- نمایشگر سالن فعلاً باید بعد از هر ورود با دکمه «نمایش تمام‌صفحه» باز شود؛ با F11 همه خط‌ها دیده نمی‌شوند (REV-1221).
- دو قاعده هنوز موقت است: برگرداندن شمارش اشتباه بین دو خط، و ثبت دیرهنگام توقف خط با مدیر تولید.
- این بررسی جای پذیرش Gate را نمی‌گیرد.

---

# ROUND 3 (b1c741d4), superseded

Round 3 result: REWORK

PHASE/STEP: PHASE_07 / 07.5 pages (rework 2, page 51, joining), work ahead, not a Gate, review round 3. COMMIT: b1c741d4 (compared with 6c0582fa)

One P1: page 48 falls below 95 % (REV-1161), with long line names alone at all four widths. The employer's rule has no exceptions, so it has to be fixed in this step. Everything else asked for works: REV-1071 to REV-1074 are closed, page 51 is right against the real backend, and DEC-154 holds on pages 23 and 28. One P2, five P3. Only this file was written here; probes ran in a private copy with own databases.

## FIDELITY (own runs, threshold 95.0)
| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 03 | 97.2 | 97.1 | 96.6 | 96.3 |
| 22 | 96.8 | 96.1 | 96.9 | 95.2 |
| 23 | 96.7 | 96.5 | 96.7 | 95.3 |
| 28 | 96.5 | 95.7 | 96.7 | 95.3 |
| 48 | 97.6 | 98.1 | 96.2 | 98.5 |
| 51 | 97.0 | 97.9 | 97.8 | 98.2 |

The table above is the enforced run with the usual data (passed). The next one is with long names and six more rows:

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 03 | 97.1 | 96.8 | 96.3 | 96.3 |
| 22 | 96.8 | 95.8 | 96.8 | 95.2 |
| 23 | 96.7 | 96.5 | 96.7 | 95.3 |
| 28 | 96.5 | 95.7 | 96.7 | 95.3 |
| 48 | **92.8** | **92.9** | **93.5** | **93.4** |
| 51 | 97.0 | 97.8 | 97.7 | 98.3 |

Page 48, one cause at a time:

| Data | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| long names only | **92.8** | **92.9** | **93.6** | **93.6** |
| six more lines only | 97.6 | 98.2 | 96.2 | **93.3** |
| two more lines only | 97.6 | 98.1 | 96.2 | 98.5 |

The report says "together", and gives 97.3 at 1440. Each cause is enough alone, and I measured 92.8 at 1440. The two lower panels lie near the limit of the layout check (overlap 0.42, limit 0.50).

Harness: config, score, measure, structure, specs and tools are unchanged since 6c0582fa (`git diff --quiet`). Only data was added: orders and instruments before page 51, the maintenance role for the viewer, and the switch `FIDELITY_LONG_NAMES`, off by default.

## REV-1071 TO REV-1074
| REV | State | Evidence |
|---|---|---|
| 1071 P2 | closed | Run: late output refused with 409 COMMAND_CANCELLED, count unchanged. Own probe on page 51: a stop held for 15 s, dropped, delivered late = refused, no row; a certificate dropped, delivered late = refused, warning stays; a stop that was booked = "در سرور ثبت شده بود". See REV-1163 |
| 1072 P2 | closed | Run: pause, reversal and handover with a list slowed by 6 s: "ثبت شد" within 3 s, no false message. Own probe: reversal by the production manager with ledger, line board and shifts slowed by 5 s, and a calibration with slow instruments: no false message |
| 1073 P3 | closed (read) | the key can be closed after its lease; backend tests are the second reviewer's part |
| 1074 P3 | closed | Run: 44 px hit at both edges, names whole at 390; 96.3 at 390 with long names and six more lines |

REV-1075 stays open with phases 01, 02 and 04.

## PAGE 51
- **Officer:** orders, part need with unit, instruments, calibrations, stops: run on the real backend. Own probes: lost answer to a certificate = same key again, one file; order cancelled by a colleague while the dialog was open = 412, "پایان یافته یا لغو شده", nothing booked; a file that is no PDF = refused.
- **Virus scan:** run with the test double only: a refused file keeps "بدون گواهی" and another one may come. ClamAV itself was not run.
- **Others (own probe):** production manager: stops yes, orders and instruments read only. Supervisor: his line, records and cancels a stop, no release. Quality: instruments only. Management: machines only. Operator: no access. Every disabled button had its reason as visible text.
- **Mockup:** no sample number is shown. The steps without a record are pale and the page says so.

## PAGES 23 AND 28 (DEC-154), OWN PROBE
Shift moved back two days, not handed over. The operator's open correction was refused (409) with the right text, and afterwards he has no button. The supervisor sees "اصلاح: فقط مدیر تولید" at every entry, all disabled. The production manager's reversal went through. The late handover still works.

## PAGE 48, DISPLAY ACCOUNT, OWN PROBE
Made by an owner on page 46, role granted there, first sign-in, board shown. No person on the board or in its answer. Disabled on page 46 while in full screen: login page after 19 s. The other business addresses show the board (run); `#/status` does not (REV-1164).

## CHECKS
- R01 OK: page 51, rework 2, DEC-154 and page 22; page 3 as asked in REV-1074.
- R02 OK: no invented interval, unit, figure or reason. DEC-154 as the employer decided it.
- R03, R05 n/a for the pages (backend: second reviewer).
- R04 OK: one key per action, late requests book nothing.
- R06, R08 OK: roles probed as above; 403 and 404 in the run; `tools/secret_scan.py` 0 findings.
- R07 ✘ REV-1161. RTL, four widths, keyboard, focus and 44 px on page 51 run; axe clean there.
- R09 OK: writes go through the existing commands.
- R10 n/a. R11 OK: time limit, offline and slow lists run.
- R12 OK, own runs: E2E of the seven PHASE_07 specs and phase05 69 passed, backend stopped 1 passed; vitest 300 passed; lint and typecheck clean; both fit CSS checks up to date.
- R13 ✘ minor: the report's sentence on page 48 (REV-1161) and "its board from every address" (REV-1164).
- R14 left to the employer.

ISSUES:
- REV-1161 [P1] frontend/src/styles/phase07.css `.p7hall__top`, `.p7hall__bar`, `.p7hall__line` — page 48 below 95 %: names of two lines make the cards taller, and a third page button makes a second row at 390; both push the two lower panels down. — Repro: `FIDELITY_LONG_NAMES=1`, then `FIDELITY_MORE_LINES=6`, pages 03,48. — Fix: keep the wall at the height of the picture: let the card absorb a second title line (smaller space around the dash and the rail), and keep the page buttons in one row on the phone. Names stay whole. — Regression test: enforced run of page 48 with each switch alone and with both.
- REV-1162 [P2] frontend/src/styles/phase07.css `.p7hall--full` — full screen at 1920 x 1080 does not fit, and nobody can scroll a wall. With names such as "خط ساختگی یک دوخت سفارشی مجلسی زنانه" the lower cards end at 1121 px and the page at 1351 px; with short names the alerts panel is already cut. The alert of a line is also on its card, so it is not lost while the card is visible. — Fix: grid with the height of the screen; title limited to the free room; alerts panel inside the screen or left out in full screen. — Test: at 1920 x 1080 and 1366 x 768 nothing of the board lies below the edge.
- REV-1163 [P3] backend/platform_core/production/closed_keys.py with the stop commands of PHASE_05 — a dropped stop that arrives late is refused as 422 IDEMPOTENCY_KEY_REUSED, not COMMAND_CANCELLED. Nothing is booked. By the code, if the lists did not come after "رها کردن", "ارسال دوباره" of a stop stays "نتیجه معلوم نیست" (`finalAnswer`) until it is dropped again. — Fix: the same reason for a closed key on these commands. — Test: `phase07-maint.spec.ts`, dropped stop.
- REV-1164 [P3] frontend/src/App.tsx, AppShell — the display account's menu offers home, own sessions and infrastructure status, and `#/status` shows the technical status page instead of the board. No person or production data there. — Fix: for DISPLAY only the board in the menu, and the board on `#/status` too. — Test: hall spec, add `/status`.
- REV-1165 [P3] frontend/src/pages/MachinesPage.tsx `ReleaseDialog` (rule in maintenance/register.py `release_downtime`, PHASE_05) — "زمان واقعی بازگشت" one year ahead is accepted and the page says "آزاد شد". — Fix: refuse a future time in the dialog and in the command. — Test: release tomorrow.
- REV-1166 [P3] frontend/src/pages/phase07Shared.tsx `StepDialog` — right after a calibration the certificate dialog shows "در حال ارسال…" and a disabled "بستن" while only the lists are read again; nothing is being sent. — Fix: use `settling` ("فهرست‌ها تازه می‌شود") and leave "بستن" active. — Test: calibration with a slow list.
- REV-1167 [P3] frontend/src/lib/useSaver.ts `then` — calibration answer lost, page left, back, "ارسال دوباره": recorded, but the certificate dialog does not open. "سابقه" still offers it. — Fix: open it from the current page, or name "سابقه" in the message. — Test: this path.

## NOT CHECKED
Backend suites, migrations and the build (second reviewer or not run); the other 28 fidelity pages; E2E of phases 01 to 04 and 06; ClamAV; real phones, wall screens and screen readers; full screen after a restart of the browser; 44 px on pages 22, 23, 28 and 48. The absolute session limit (12 h, read in `sessions.py`) also holds for the display account, so the wall must be signed in again at least that often; not waited for.

EMPLOYER ATTENTION:
- صفحه ۴۸ با نام بلند خط‌ها به ۹۲٫۸٪ می‌رسد و باید اصلاح شود، مگر شما استثنا بدهید.
- نمایشگر سالن حداکثر بعد از ۱۲ ساعت باید دوباره وارد شود؛ آیا همین خوب است؟
- این بررسی جای پذیرش Gate را نمی‌گیرد.

---

# ROUND 2 (d423b2ff), superseded

Round 2 result: PASS

PHASE/STEP: PHASE_07 / 07.5 part 1 (pages 22, 23, 28, 48), work ahead, not a Gate, review round 2 (rework of REV-1051 to REV-1065). COMMIT: d423b2ff (code 6c0582fa, compared with c05becd1)

All 15 points of round 1 are closed; no P0 or P1 is open. Two new P2 (REV-1071, REV-1072) belong in the next rework of these pages and must be closed before real use on the floor. Three P3. Only this file was written here; probes ran in private copies with own databases. The round 1 text stands below, unchanged except its headline.

## THE 15 POINTS
"Run" = in my own complete E2E run (109 + 1 passed) or my own probe; "read" = code only.

| REV | State | Evidence |
|---|---|---|
| 1051 P1 | closed | Own probe: booked, answer lost, "رها کردن" pressed twice: 3 to 4 pieces once, dialog closed, list fresh, message says the server has it. See REV-1071 for a rare remainder |
| 1052 | closed | Run: lost answer, then 429, then an ended session: same key, counted once. `useIntent.ts` `finalAnswer` |
| 1053 | closed | Run: device 10 min fast and 10 min slow; the server sets the time (`downtimes.py` `_past`) |
| 1054 | closed | Run: two days waiting, one and two supervisors; seen in the picture of page 28 |
| 1055 | closed | Run: hanging request ends after 15 s as "unknown", request aborted, same key again |
| 1056 | closed | Run: change by a colleague is shown (before, now) and confirmed. Side effect: REV-1072 |
| 1057 | closed | I ran `scripts/e2e.sh` without setting `E2E_P07_PORTS_FILE` |
| 1058 | closed | See FIDELITY and PAGE 3 |
| 1059 | closed | Run: finished batch found by serial and corrected after the handover |
| 1060 | closed | Page 28 is now measured on the line that has work, 95.4 at the lowest |
| 1061 | closed | Own probe: management has the menu entry |
| 1062 | closed | Read: rework minutes have their own column |
| 1063 | closed | Seen at 390: "کار متوقف است؛ اول آن را ادامه دهید" under the buttons |
| 1064 | closed | Own probe: page 48 reads only `/production/public-board` |
| 1065 | closed | Run: long names wrap on 28 and 48. DEC numbers remain only in the shared `ActionError` (disclosed) |

## FIDELITY (own run, enforced)
| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 22 | 96.8 | 96.1 | 96.9 | 95.1 |
| 23 | 96.7 | 96.6 | 96.7 | 95.1 |
| 28 | 96.5 | 95.7 | 96.7 | 95.4 |
| 48 | 97.5 | 98.1 | 96.2 | 98.5 |
| 24 | 95.7 | 95.0 | 95.6 | 95.2 |
| 03 | 97.1 | 97.1 | 96.7 | 96.2 |
| 03, PHASE_07 floor seeded first and 6 more lines | 97.0 | 96.9 | 96.4 | 96.2 |

The last row repeats the method that gave 89.9 in round 1. Margins stay thin: 24 at 1180, 22 and 23 at 390.

## PAGE 3, FOR PHASE_06 ALONE: ACCEPTABLE
- `PlanningTowerPage.tsx`, `phase05.css` and `phase05.test.tsx` applied alone to c05becd1: typecheck clean, 18 tests passed. No PHASE_07 import.
- By eye at 390 the card keeps the four rows of the mockup. "۸ خط دیگر" opens the rest; fullest first, and planned work without a known capacity before them. The totals above count all lines.
- After taking it over, PHASE_06 must run its own fidelity gate on its own tree. The option `FIDELITY_MORE_LINES` is in the harness files, not in these three.

## NEW PARTS
- `GET /production/command-outcome`: filtered by the caller and the key; answers only `state` and `as_of`, no-store. 400 without or with a malformed key, 403 without `production.activity.read` (own probe). Another person's key looks like an unknown one (read, and in the backend tests). No leak.
- Optional `started_at` / `ended_at`: absent means server time. Right.
- `serial_number` filter: 3 to 14 digits, inside the caller's scope. Right.
- Shift times on the board: start and end only when all running lines share them; no person or line detail. Right.

## REVERSED ORDER OF THE SPECS
The claim is true. On 28eae51, before 07.5 and without any PHASE_07 spec, I ran phase06 to phase01 in reversed order: 43 passed, 3 failed, 22 did not run. The failing specs are the same: phase04 (timeout), phase02 (segment 97 exists already) and phase01 (organisation not empty). It does not matter for this step: CI runs in name order, and that order passed in full. It is test debt of phases 01, 02 and 04.

## CHECKS
- R01 OK: 07.5 files, plus the page 3 fix asked for in REV-1058.
- R02 OK: no new business rule; no SWU figure, second shift, rank or export.
- R03 n/a: no migration.
- R04 OK with REV-1071: same key = one posting; keys survive 429, 401 and timeouts.
- R05 n/a: engine unchanged.
- R06, R08 OK: `shift_views.py` `CommandOutcomeView`; 400 and 403 probed.
- R07 OK: E2E at four widths, pictures and fidelity above.
- R09 OK: changes stay in production, api/phase07 and the frontend; page 3 is separable.
- R10 to R13 OK: own runs of lint, typecheck, vitest 258 passed; 81 backend tests (shifts, contract, boards, downtimes); ruff and mypy (590 files) clean; both CSS checks up to date; secret scan 0 findings.
- R14: left to the employer.

ISSUES:
- REV-1071 [P2] backend/platform_core/api/phase07/shift_views.py `CommandOutcomeView`, frontend/src/lib/useIntent.ts `abandon` — NOT_RECORDED does not close the key. A request still queued in a proxy or server is accepted afterwards, although the page has said "ثبت نشده است. اگر لازم است دوباره ثبت کنید". — Repro (late delivery simulated): hold the POST, abandon, enter again (5 pieces), release the held POST: 201, 6 pieces, two keys. Rare, because the browser aborts after 15 s, but it counts twice; the operator can correct it. — Fix: dropping an action must close the key on the server in one transaction (a POST that marks it cancelled), so that a late request is refused. — Regression test: held request after the abandon is refused, count unchanged.
- REV-1072 [P2] frontend/src/lib/useIntent.ts `send`, OperatorTerminalPage.tsx, ShiftSupervisorPage.tsx (`ChangedBox`, `GoneDialog`) — after a successful write the dialog stays open until all lists are read again and takes the person's own change for a colleague's. — Repro: slow one list by 6 s. Pause: "این داده در این فاصله عوض شده است … دوباره بزنید". Own reversal: "این ثبت برگشت خورده است؛ دوباره برگردانده نمی‌شود". Handover: "این شیفت دیگر باز نیست". "ثبت شد" comes only later. Nothing is counted twice, since the key is still open, but on a slow network the person reads a refusal after a success. — Fix: no such message while the own action is pending; say "ثبت شد" directly after the 2xx. — Regression test: one slow list for pause, reversal and handover.
- REV-1073 [P3] shift_views.py `CommandOutcomeView` — ignores the expiry (24 h) and the lease (5 min) of a key: after a crash it says IN_PROGRESS until someone retries, and after the key has gone, NOT_RECORDED (read). — Fix: with REV-1071. — Test: expired lease.
- REV-1074 [P3] frontend/src/styles/phase05.css `.caplist5__more` — the button for more lines is 24 px high, small for a finger; at 390 line names are cut ("خط کفش س…"), so similar names look alike. — Fix: larger touch area without more height; full name on tap. — Test: size of the touch area at 390.
- REV-1075 [P3] frontend/e2e/phase01, phase02, phase04 specs — depend on running first on an empty database (see above). Owner: those phases, not this step. — Fix: own data per spec. — Test: reversed run.

## NOT CHECKED
All 34 fidelity pages in one run (I ran six); the complete backend suite; `tools/ci_local.sh` itself (I called its scripts directly); a real proxy queue for REV-1071; real phones, tablets and screen readers; load; MFA cancelled in the middle of a write; the merge with PHASE_06.

EMPLOYER ATTENTION:
- طرح صفحه‌های ۲۲، ۲۳، ۲۸ و ۴۸ هنوز با تأیید موقت است؛ تأیید شما لازم است.
- تا فهرست علت‌ها تأیید نشود، توقف، مکث و ضایعات ثبت نمی‌شود.
- این بررسی جای پذیرش Gate را نمی‌گیرد.

---

# ROUND 1 (41722da), superseded

Round 1 result: REWORK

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
