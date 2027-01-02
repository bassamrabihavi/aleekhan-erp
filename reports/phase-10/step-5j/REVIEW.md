VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5j (ahead of the formal start, advisory) COMMIT: 6e99a929 (frontend/, docs/ui); measured on the clean tree 95f4d2c5, which also holds 10.3o and 10.3p

No P0, P1 or P2. Three P3. REV-1576 to REV-1582 are closed. REV-1552 stays open on purpose (contract field).

## Own runs (databases `test_rev105u_*` dropped, ports released)
| Command | Result |
|---|---|
| `npx vitest run` | exit 0, 23 files, 425 passed (the report had 421; the rest came with the merge) |
| new tests on the page and lib files of bbe9c00a, in a copy outside the repository | 8 failed, 189 passed, as the report says |
| lint, typecheck, `p10_fit_css.py --check`, `tools/secret_scan.py` | exit 0 each; 0 findings |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`, once | exit 0, 24 passed, backend-down 1 passed |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off`, once | exit 0, 11 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1`, pages 34 and 38, then 35 and 37 | exit 0 both, 30 rows x 4 widths, lowest cell 95.3 |
| one temporary browser probe, removed | see below |

Parts longer than 10 minutes: the run of pages 34 and 38 (28 minutes); the harness cannot split the states of one page.

## Fidelity, own run
| State | 1440 | 1180 | 768 | 390 | min | >= 95 |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.2% | 97.0% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.1% | 97.6% | 98.6% | 95.3% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.1% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.5% | 96.5% | 97.7% | 98.4% | 95.5% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-estimated COMPLETE, an estimated time standard | 96.9% | 97.9% | 97.4% | 98.2% | 96.9% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% | 96.9% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.4% | 97.7% | 98.1% | 98.2% | 97.4% | yes |
| 38-list HR officer, list of requests | 97.4% | 97.8% | 97.7% | 97.9% | 97.4% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.0% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.3% | 97.5% | 98.3% | 98.3% | 97.3% | yes |
| 38-hrm-list HR manager, list of requests | 96.8% | 97.1% | 97.7% | 98.1% | 96.8% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.5% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 95.4% | 95.5% | 98.3% | 98.4% | 95.4% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

All 120 cells are >= 95 and within 0.1 point of the report. Page 46 has no fidelity measurement; the report says so.

## The closed issues
- **REV-1576** ✔ Nothing is chosen in the decision about a cancellation; the button is closed and Enter sends nothing (unit test, suite, picture at 390). The other decisions are unchanged.
- **REV-1577** ✔ Both kinds are named. On this tree the server does not allow that combination any more (10.3p); the text stays correct for a reader of pay who is a deputy.
- **REV-1578** ✔ The day comes from `last_seen_at` of the session, read with each list. Unit tests: computer one day ahead, one day behind, session not readable. Not tested in a browser; the report says so.
- **REV-1579** ✔ No time label on material lines; labour lines keep it.
- **REV-1580** ✔ In the browser at 390: mark in sight and not covered, for an open cancellation (suite) and for a missing deputy (my probe, real request). With both texts (simulated) the row is 128 px high and 165 px are free. Hidden at 768.
- **REV-1581** ✔ The helper waits for four equal positions; my run passed at the first try. The check itself is unchanged.
- **REV-1582** ✔ Texts and commits corrected.
- **Changed test ERR-01.** It opens a named estimate instead of "the newest". The checks are the same; the reason is real, see REV-1613.

CHECKS:
- R01 ✔ frontend, docs/ui and reports only; the text for REV-1566 is the only addition and is named.
- R02 ✔ no new rule; P10-D11, D18 and D20 as recorded.
- R03 n/a. R04 ✔ version and key of each step unchanged (`phase10.test.tsx`, "each step sends the version of the moment").
- R05 n/a.
- R06 ✔ with REV-1611; no contract change.
- R07 ✔ 120 cells >= 95, axe in both suites, pictures at 390 opened for pages 38 (two states) and 46.
- R08 ✔ one more read of the own session, no pay data in it; no pay value in the pictures I opened, no pay marker and no MFA secret in the logs.
- R09 ✔ R10, R11 n/a.
- R12 ✔ claims repeated; the failed first run is disclosed with its log and its cause.
- R13 ✔ with REV-1611 and REV-1612.
- R14 n/a left to the employer.

ISSUES:
- REV-1611 [P3] `frontend/src/lib/payDeputy.ts:20`, `frontend/src/lib/labels10.ts`, `docs/ui/PHASE_10_UI.md` — since 10.3p the server refuses a deputy who holds a stage, and a stage for somebody who is a deputy. Page 46 knows neither. Repro (browser, both orders): 409 with the raw line «role_code: PAY_DEPUTY_HOLDS_STAGE» and no next step. Before sending, the text only advises, and when the stage role is the second one nothing is said at all. The notes say that the page refuses nothing, but not that the server does. Nothing wrong is stored. It arose from the merge, not from this commit. — Expected fix: a Persian text with the next step (revoke the other role first, or name somebody else), the advice as a rule, the notes. — Regression test required: the refusal in both orders.
- REV-1612 [P3] `reports/phase-10/step-5j/REPORT.md:7`, `REPORT.json:4` — names the base bbe9c00, not 6e99a929. The header says that the orchestrator enters it. — Expected: 6e99a929. Regression test: none.
- REV-1613 [P3] `frontend/src/lib/money10.ts` (`newestFirst`) — page 34 opened without an estimate shows, and compares, any one of the estimates of the latest day, because their numbers are random and the answer has no time of creation. Older than this step; the report names it without a number. — Expected fix: a time of creation in the answer of the estimate, then sort by it; until then the page could say that the order within a day is not exact. — Regression test required: two estimates of one day, the later one first.

EMPLOYER ATTENTION:
- جانشین هر مرحله باید کسی باشد که خودش مدیر تولید، مدیر منابع انسانی یا مالک نیست؛ سامانه اکنون خلاف آن را نمی‌پذیرد. هنگام نام‌بردن سه جانشین به این توجه کنید.
- تا رفع REV-1552 مقدار «پنجره تأیید دومرحله‌ای» نباید کمتر از ۱۵ دقیقه شود.
