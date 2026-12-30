VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5g (P10-D16 (a), PROVISIONAL; ahead of the formal start, advisory) COMMIT: 5df3963 (frontend/, docs/ui); measured on the clean tree 226dda5, which also holds the newest merge of PHASE_06

No P0 or P1. Two P2 and three P3. The two P2 concern how long amounts stay in the browser and must be closed before real pay is entered. REV-1461 to REV-1464 and the maker's case after a reload are known and not repeated here.

## Own runs (databases `test_rev105r9_*` dropped)
| Command | Result |
|---|---|
| lint, typecheck, `p10_fit_css.py --check` | exit 0 each |
| `npx vitest run` | exit 0, 23 files, 379 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts`, once | exit 0, 21 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34` | exit 0, 19 states x 4 widths, lowest cell 95.3 |
| `tools/secret_scan.py` | 0 findings |
| two temporary probes, unit and browser with real roles (removed) | see below; no amount was printed or pictured |

| State | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.3% |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.3% |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.1% | 98.0% | 97.4% | 98.2% |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.1% | 97.6% | 98.6% |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.1% |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% |
| 34-outdated-fin finance manager, outdated, review closed | 95.5% | 96.5% | 97.7% | 98.4% |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% |

## Points asked for
- **Can the owner approve without amounts on the page?** No, on the page. Without amounts there is no review button. In the dialog the total stands above the note; when the amounts go, sending is closed, and this is checked again after the code. Probe: dialog open, MFA made old, window comes back: "not on the page", button closed. An incomplete estimate has no review at all. Past the page the server still accepts it: REV-1461.
- **Screen and cache:** nothing in storage, cookies, title or address; not in the page after leaving; the query cache is emptied with the page (repo test). Too long in two cases: REV-1496, REV-1497.
- **Hints at the cause:** none on page 34. Finance, commercial officer, commercial manager and cost officer: page HTML with titles and labels, help and source dialogs searched. They read that the amounts are hidden or closed, and that the owner reviews. That `review_by` itself can be read as a sign is REV-1463.
- **Owner role alone:** page and menu work; no offers, rates, prices or runs are shown or asked for. The addresses of rates and prices give a plain "not for your role", no error.
- **Finance and commercial roles:** no amounts in the server's answer, no review button, no "show" button. Finance past the page: 403 `ESTIMATE_REVIEW_BY_OWNER` (e2e). HR manager: 403.
- **Fidelity:** 76 of 76 cells at or above 95 on the merged code.

CHECKS:
- R01 ✔ frontend/, docs/ui and the step's evidence; no backend, `control/` or `handoff/` change by this step.
- R02 ✔ option (a) of P10-D16, marked PROVISIONAL in packet and page notes; our readings are named there as ours.
- R03 ✔ one request for a double click, row version sent, state read again after a refusal.
- R04 ✔ the server decides again; the page only withholds.
- R05 n/a no migration.
- R06 ✔ button and "show" only for the role that reviews (`useReviewer`, by role and permission).
- R07 ✔ table above, axe in the new states, screenshots of the locked owner page viewed at 1440 and 390.
- R08 ✘ minor: REV-1496, REV-1497, REV-1499. No leak to a role that may not see the amounts.
- R09 ✔ public API only.
- R10 ✔ both refusals have a text and a next step; amounts that stay absent after the code are said so.
- R11 ✔ no pay value or MFA secret in the evidence; the picture of the opened owner state is left out on purpose, the one of `34-owner-finance` shows the hidden rows closed.
- R12 ✔ own runs above, on a clean commit.
- R13 ✔ scores match within 0.1 point; REV-1500.
- R14 n/a left to the employer.

ISSUES:
- REV-1496 [P2] `frontend/src/lib/review10.ts:65-69` — the 15 minutes start when the amounts appear, not at the MFA, so they stay on the screen after the server has stopped giving them. The head of the file says that they go "when the MFA is old". Repro (browser probe): MFA 14 minutes old, open the estimate, 11 minutes later the MFA is 25 minutes old: the server's answer has no amounts, the page still shows them; gone after 15 minutes. Up to 15 minutes too long. The same timer can be passed by: an answer on its way when the time ends puts them back for a new 15 minutes (unit probe). The report names the first part as doubt 4. — Expected fix: end at `mfa_verified_at` (in the session answer) plus 15 minutes, and strip answers that arrive later. — Regression test required: MFA 14 minutes old, amounts gone after 1 minute; late answer.
- REV-1497 [P2] `frontend/src/lib/review10.ts:63-64`, `frontend/src/lib/queries10.ts:34`, `frontend/src/pages/PricingQuotes.tsx:108` — the protection follows the reviewer role and the estimates only, but the server gives these amounts to everybody with cost and pay rights and a fresh MFA, and in offers too. (a) Finance manager and HR manager in one person: no timer; the amounts were still there after 60 minutes. (b) Owner who also has a commercial role: the margin of the offer on a hidden estimate stays in the cache after the 15 minutes and after leaving the page; price minus margin is the cost. Repro: unit probes with these permissions and simulated answers. The roles alone are not affected. Several roles in one person are allowed, and likely for the employer himself. — Expected fix: start the timer for whoever holds such amounts; no keeping of offers for a reader of pay, and drop their margin with the rest. — Regression test required: both combinations.
- REV-1498 [P3] `frontend/src/lib/review10.ts:1-3`, `docs/ui/PHASE_10_UI.md` — the text says that the amounts are asked for by a click. With a fresh MFA, for example right after login, they are shown at once, also when the window gets the focus after the 15 minutes. Each read is logged as a view: opening page 34 without a click gave 2 rows, opening one estimate (with one reload, development build) 8. Whoever reviews that log cannot tell a deliberate view from a page that was only opened. — Expected fix: ask for these amounts only on request (needs the server), or correct the texts and tell the person who reviews the log. — Regression test required: with the change.
- REV-1499 [P3] `frontend/src/lib/review10.ts` — the opened amounts stay when the tab is hidden and when the page is printed. The pay box of page 38 drops its value then and after 30 seconds. For a group of one person the labour line (minutes and amount) gives that person's pay per minute, so it deserves similar care. Repro: unit probe. — Expected fix: use `useDropOnLeave` here too, or record the difference as decided. — Regression test required: hidden page and print.
- REV-1500 [P3] `reports/phase-10/step-5g/REPORT.md:7`, `REPORT.json` — names 8c0aede, the base, not 5df3963. Expected: 5df3963. Regression test: none.

EMPLOYER ATTENTION:
- تصمیم P10-D16 هنوز موقت است و تأیید شما را لازم دارد: برآوردی که مبلغش از مالی پنهان است را مالک بازبینی کند و بقیه را مدیر مالی.
- وقتی مالک این مبلغ‌ها را باز می‌کند، تا حدود ۱۵ دقیقه روی صفحه می‌ماند؛ نمایش حقوق افراد فقط ۳۰ ثانیه است. آیا این مدت مناسب است؟
