VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5h (ahead of the formal start, advisory; P10-D16 and P10-D17 PROVISIONAL) COMMIT: ba65088 + fb2781f (frontend/, docs/ui); measured on the clean tree 1076104, which holds the newest backend (10.3m)

No P0 or P1. One P2 and two P3. The two P2 of 10.5g (REV-1496, REV-1497) are closed. Pages for deputies, the estimated-time label and the cancellation are known to be in work and not reported.

## Own runs (databases `test_rev105s_*` dropped, ports released)
| Command | Result |
|---|---|
| `npx vitest run` | exit 0, 23 files, 393 passed |
| lint, typecheck, `p10_fit_css.py --check`, `tools/secret_scan.py` | exit 0 each; 0 findings |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`, once | exit 0, 21 passed, backend-down 1 passed |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off`, once | exit 0, 10 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34,35,37,38` | exit 0, 28 rows x 4 widths, lowest cell 95.2 |
| temporary unit probes (11 cases) and one browser probe, removed | see below |

The browser probe was started twice: the first time port 8000 was in use and nothing ran.

## Fidelity, own run
| State | 1440 | 1180 | 768 | 390 | min | >= 95 |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.2% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 96.9% | 98.0% | 97.4% | 98.1% | 96.9% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 96.9% | 98.0% | 97.4% | 98.0% | 96.9% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0% | 98.0% | 97.4% | 98.2% | 97.0% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.2% | 96.1% | 97.6% | 98.5% | 95.2% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.5% | 97.7% | 98.5% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% | 96.9% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.3% | 97.7% | 98.1% | 98.2% | 97.3% | yes |
| 38-list HR officer, list of requests | 97.1% | 97.4% | 97.7% | 97.7% | 97.1% | yes |
| 38-pm production manager, list not asked for | 97.3% | 97.8% | 98.3% | 98.2% | 97.3% | yes |
| 38-pm-list production manager, requests at his stage | 96.8% | 97.3% | 97.9% | 97.9% | 96.8% | yes |
| 38-hrm-list HR manager, list of requests | 96.5% | 97.0% | 97.7% | 97.9% | 96.5% | yes |
| 38-owner-list owner, list of requests | 96.9% | 97.6% | 98.0% | 97.9% | 96.9% | yes |
| 38-run [simulated] only hr.labour_rate.run | 97.5% | 98.0% | 98.5% | 98.5% | 97.5% | yes |

All 112 cells are >= 95 and within 0.1 point of the report. Page 46 (SecurityPage) has no fidelity measurement; the report says so.

## The points asked for
- **End of the amounts.** Browser, real server, MFA 14 minutes old: still there after 45 s, gone after 65 s; then the button asked for the code and brought them back. `last_seen_at` is written at every request (`identity/sessions.py:361`), so the age is right.
- **Late answer.** An answer held back while the tab was hidden, or while the page was left, came in without amounts, on the screen and in the cache. Coming back online brought nothing back.
- **Clock of the computer.** 10 minutes behind: ends at the right moment. Ahead: ends too early, which is safe, but then the button is a dead end: REV-1551.
- **Several roles (unit, simulated answers).** Owner with a commercial role: margin gone from dialog and cache. HR manager with a commercial role and no fresh MFA: an ordinary margin stays visible, also after a print. Finance and HR manager: repo test. Not tested in a browser; the report says so.
- **Hidden tab and print.** A real print to PDF in the browser: the amounts were gone from the page afterwards, and the button brought them back without a code. The text of the PDF was not examined; the unit probe shows the page empty of amounts at the end of the `beforeprint` event. Hidden tab: simulated, in the suite and in my probe. The focus of the window made 0 new log rows.
- **Changed helper `go`.** The leak check did not become weaker. PAY-03 is not changed: it still scans every answer and fails when an answer of a role without pay stays unread. `go` now waits for the answers so far (at most 3 s) and loads once instead of twice, so there are fewer cut-off answers. A query string gives the full load.
- **Same key after the step-up.** In the suite, on the real server: 401, code, same request, same key. With a hidden tab while the code is typed, the amounts are read again before sending (repo test). If that read fails, nothing is sent.
- **SecurityPage.** `hr_officer`: the warning before and the text after name the reason «حقوق افراد را می‌بیند» and no longer claim a business approval. This agrees with the server rule (`hr.payroll.read`, migration 1008). Both reasons together are covered by a unit test.
- **Newest backend.** The report measured on 21436ed; my runs on 10.3m pass.
- **Evidence.** No amount that only a reader of pay may see, and no MFA secret, found in the pictures I opened and in the logs.

CHECKS:
- R01 ✔ frontend, docs/ui and reports only; no backend, permission or dependency change.
- R02 ✔ P10-D12 and P10-D16/17 as recorded in the decision packet; 15 minutes from DEC-051; up to 15 minutes on screen stays an open question to the employer.
- R03 n/a no database change. R04 ✔ one key per request, kept over the step-up, new after a refusal (suite REVIEW-01, `phase10.test.tsx`).
- R05 n/a no calculation changed.
- R06 ✔ `may_review` and `review_by` used as in the contract; absent fields give neither line nor button (PRICE-03).
- R07 ✔ 112 cells >= 95; axe in both suites; pictures at four widths opened for SecurityPage 390, page 34 locked 390, refused pay change 768. Remark: REV-1551.
- R08 ✔ see the points above; the safe side is taken when the session cannot be read.
- R09 ✔ reads and writes only through the API of the owning module.
- R10, R11 n/a.
- R12 ✔ all claims of the report repeated; failed runs are disclosed with logs.
- R13 ✔ `docs/ui/PHASE_10_UI.md` agrees with the code; REV-1552, REV-1553.
- R14 n/a left to the employer.

Earlier issues: REV-1479 closed. REV-1496, 1497, 1499, 1500 closed. REV-1498 closed for the texts and the focus; log rows without a click remain and need the server. REV-1512 closed.

ISSUES:
- REV-1551 [P2] `frontend/src/lib/amounts10.ts:66-86`, `frontend/src/lib/review10.ts:44-50` — when the page thinks that the MFA is too old but the server still accepts it, «دیدن مبلغ‌ها» is a dead end: `admit` closes the amounts, `useHiddenAmounts` takes that for leaving, and the person reads «با ترک، قفل یا چاپ صفحه مبلغ‌ها پنهان شد» without being asked for a code. A new click does the same. Repro (unit probe): computer 3 minutes ahead, MFA 10 minutes old; 3 minutes later the amounts are gone, the button gives this false text, 0 codes asked. It lasts as many minutes as the clock is ahead. At 15 minutes or more (probed with 20) a code is asked for but the amounts never come, so the owner can never review such an estimate on that computer. The same happens by reading when the parameter `mfa_step_up_window_minutes` is raised above 15, and the same false text appears when the session cannot be read. Nothing leaks. — Expected fix: count with the age by the server only (`Date.now() + 15 min - age`; the clock of the computer is not needed), and keep "too old" and "not readable" apart from "left": too old asks for the code. — Regression test required: computer 3 and 20 minutes ahead, button pressed; session 503 with its own text.
- REV-1552 [P3] `frontend/src/lib/amounts10.ts:15-16` — the 15 minutes are fixed in the page, but the owner can change the parameter. Lowered to 5, the amounts stay up to 10 minutes longer than the server gives them. The report names it (gap 3). — Expected fix: take the end or the window from the server (session answer), or record that the parameter must not be changed before that. — Regression test required: window other than 15.
- REV-1553 [P3] `reports/phase-10/step-5h/REPORT.md:7`, `REPORT.json:4` — names the base 440d804, not fb2781f, as REV-1500 did for 10.5g. — Expected: ba65088 and fb2781f. Regression test: none.

EMPLOYER ATTENTION:
- مبلغ‌های پنهان حداکثر ۱۵ دقیقه پس از کد MFA در صفحه می‌مانند؛ کادر حقوق فقط ۳۰ ثانیه. آیا ۱۵ دقیقه پذیرفته است؟
- تا رفع REV-1551 ساعت رایانه‌ها باید درست باشد؛ اگر ساعت جلو باشد، مالک مبلغ‌ها را نمی‌بیند و پیام نادرست می‌گیرد.
- بازبینی برآورد با مبلغ پنهان توسط مالک (P10-D16) و تأیید نفر دوم برای کارشناس منابع انسانی (P10-D17) هنوز موقت‌اند.
