VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5i (ahead of the formal start, advisory) COMMIT: e00bb5e + 743803c (frontend/, docs/ui); measured on the clean tree 743803c, which holds backend 10.3n

No P0, P1 or P2. Seven P3. REV-1552 stays open until the server sends the end of a fresh MFA.

## Own runs (databases `test_rev105t_*` dropped, ports released)
| Command | Result |
|---|---|
| `npx vitest run` | exit 0, 23 files, 414 passed |
| lint, typecheck, `p10_fit_css.py --check`, `tools/secret_scan.py` | exit 0 each; 0 findings |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`, first run | **exit 1**: PAY-05 failed at a layout check, 14 passed, 9 did not run (REV-1581) |
| the same, second run, needed to reach those 9 | exit 0, 24 passed, backend-down 1 passed |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off`, once | exit 0, 11 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34,35,37,38` | exit 0, 30 rows x 4 widths, lowest cell 95.3 |
| temporary unit probes (16 cases) and three browser probes, removed | see below |

## Fidelity, own run (the report did not measure again after the third deputy)
| State | 1440 | 1180 | 768 | 390 | min | >= 95 |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.2% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.2% | 97.0% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.1% | 97.6% | 98.6% | 95.3% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.5% | 97.7% | 98.4% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-estimated COMPLETE, an estimated time standard | 96.9% | 97.9% | 97.4% | 98.2% | 96.9% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% | 96.9% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.6% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.4% | 97.7% | 98.1% | 98.2% | 97.4% | yes |
| 38-list HR officer, list of requests | 97.4% | 97.8% | 97.7% | 97.7% | 97.4% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.0% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.3% | 97.5% | 98.3% | 98.3% | 97.3% | yes |
| 38-hrm-list HR manager, list of requests | 96.8% | 97.1% | 97.7% | 97.9% | 96.8% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.4% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 95.4% | 95.5% | 98.4% | 98.4% | 95.4% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

All 120 cells are >= 95 and within 0.1 point of the report. Pages 39 and 46 have no fidelity measurement; the report says so.

## The points asked for
- **Three deputies, alone.** Each gets the decision only at his own stage and only where the server says DEPUTY (unit probe). Production and owner: browser suite. HR: my browser probe on the real server; the request about the HR manager went on to the management stage.
- **With other roles.** In the browser: management viewer with HR deputy, and production manager with the owner's deputy. Each saw and could decide only what belongs to him. Unit probe: HR officer, finance, and all three deputies in one person. One text is wrong: REV-1577. The HR manager still gets «تصمیم» on the request about himself and is refused with a clear text; that was so before for the owner too.
- **Cancellation, both sides.** HR asks with a reason; the owner refuses, then approves; for the owner himself his deputy decides (suite, real server). Too late and already waiting: real refusals, each with a next step, and the list is read again.
- **Does the page say that the change goes on?** Yes, plainly: in the row, in the request, in the decision and in the logged view, with the date. On the last day the row says «امروز آخرین روز تصمیم است». On a phone the row does not show it: REV-1580.
- **Reasons and notes.** Only in the answer of the logged view; the suite looks through every other answer. They leave the page with the view.
- **Estimated time.** True: badge with explanation. Null: «نوع زمان ثبت نشده», never "estimated". False: nothing. Offers show it in the list, in the dialog and when an estimate is chosen. Nothing is blocked. REV-1579 for old estimates.
- **Wrong clock of the computer.** REV-1551 is closed: 3, 10 and 20 minutes ahead and 10 and 20 minutes behind all end at the right moment, and the button asks for the code. The cancellation still uses that clock: REV-1578.
- **Phone width.** No page is wider than the screen; the decision is in reach. REV-1580.
- **Approval preselected.** The two answers are written out, the dialog says that it cannot be undone, and a note of at least 3 characters and a fresh MFA are needed. That prevents most mistakes, not all: REV-1576.

CHECKS:
- R01 ✔ frontend, docs/ui and reports only.
- R02 ✔ P10-D11, D18, D20 and DEC-011 item 7 as recorded in the decision packet.
- R03 n/a no database change. R04 ✔ every step sends the version of the row and one key (`phase10.test.tsx`, "each step sends the version of the moment").
- R05 n/a no calculation changed.
- R06 ✔ `waiting_for`, `cancellation_open`, `cancellations`, `estimated_time` used as the server sends them.
- R07 ✔ 120 cells >= 95, axe in both suites, pictures at 390 and 1440 opened. Remarks: REV-1576 to REV-1580.
- R08 ✔ a deputy sees no other pay; the owner alone is not offered the approval of a deputy (suite, page 39); no pay marker and no MFA secret in the logs.
- R09 ✔ only the API of the owning module. R10, R11 n/a.
- R12 ✔ claims repeated, with REV-1581: the suite is not stable.
- R13 ✔ with REV-1582.
- R14 n/a left to the employer.

Earlier issues: REV-1527, 1529, 1551 and 1553 closed. REV-1552 open: the page names the missing server field and the limit until then.

ISSUES:
- REV-1576 [P3] `frontend/src/pages/phase10Shared.tsx:183` — in the decision about a cancellation «تأیید لغو» is already chosen, and it is the only answer that cannot be undone. Whoever wants to refuse and only writes the note stops the change; it then needs a new request through all three stages, with a later start. — Expected fix: nothing chosen in this dialog, and the button closed until one is. — Regression test required: nothing chosen at the start, sending not possible.
- REV-1577 [P3] `frontend/src/pages/HrPay.tsx:173,206` — a person who holds a stage and is deputy for another reads that as deputy he sees only requests about, for example, the owner. His own stage is not mentioned although its requests stand in the same list. Repro (browser): production manager with the owner's deputy, 2 rows, one of each kind. — Expected fix: name both. — Regression test required: stage right and deputy right together.
- REV-1578 [P3] `frontend/src/pages/HrPay.tsx:137,145` — the cancellation button and the days left come from the date of the computer. Repro (browser): change starts tomorrow, computer one day ahead: no «درخواست لغو», although the server would accept it on this last day. — Expected fix: offer the button for every approved change without an open cancellation and let the server refuse, or take the day from the server. — Regression test required: computer one day ahead.
- REV-1579 [P3] `frontend/src/pages/PricingPage.tsx:378` — in an estimate from before 10.3l every line has null, so the material line says «نوع زمان ثبت نشده» too, although material has no time. Repro: unit probe. — Expected fix: no label on MATERIAL lines. — Regression test required: old estimate with material and labour.
- REV-1580 [P3] `frontend/src/pages/HrPay.tsx:191-192` — on a phone the HR officer sees no sign after asking: the dialog closes and the row shows only number, name and «نمایش». That the cancellation waits, that the change still starts and that a deputy is missing stand in columns out of sight (picture `phase10-pay-cancel-open-390-mobile.png`). The report names it. — Expected fix: a short mark beside the number or the name at this width. — Regression test required: mark in sight at 390.
- REV-1581 [P3] `frontend/e2e/phase10.spec.ts:957-977` — `wholeRowAt390` measures directly after the change of width, while the frame of the page still moves (`styles/shell.css:39`). In my first run it found 6.6 px of the name covered and stopped the suite with 9 tests not run. Probe: 20 to 24 px at once, free 0.6 s later, in all 8 tries; with reduced motion always free; 400 other request numbers made no difference. So the page is right and the test is not; that this is the cause of the one failure is likely, not proved, because reduced motion was already set there. — Expected fix: wait until the position no longer changes. — Regression test: none, the check itself.
- REV-1582 [P3] `docs/ui/PHASE_10_UI.md:167`, `frontend/src/api/phase10.ts:419`, `reports/phase-10/step-5i/REPORT.json:4` — the page notes still say that the third deputy "needs one line", which 743803c has added; the comment names P10-D18 only; the JSON names the base 2cac301. — Expected: corrected texts. Regression test: none.

EMPLOYER ATTENTION:
- نام سه جانشین (مدیر تولید، مدیر منابع انسانی، مالک) هنوز داده نشده است؛ انتساب هر کدام تأیید نفر دوم می‌خواهد.
- درخواست لغو به کسی خبر داده نمی‌شود. اگر مالک صفحه را باز نکند، تغییر حقوق سر تاریخ خود اجرا می‌شود.
- تا رفع REV-1552 مقدار «پنجره تأیید دومرحله‌ای» نباید کمتر از ۱۵ دقیقه شود.
