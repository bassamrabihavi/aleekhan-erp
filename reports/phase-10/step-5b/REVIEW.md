VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5b, second review (R2; ahead of the formal start, advisory) COMMIT: 6335c13 (diff base 4143d10), measured on the clean tree 1b502d4, which also holds the backend of 10.3d

REV-1261 to REV-1265 are closed, REV-1266 all but one header line. No P0 or P1 is open. One new P2 and four P3 remain.

## Own runs (clean tree 1b502d4, one heavy job at a time, databases `test_rev105r4_*` dropped)
| Command | Result |
|---|---|
| lint, typecheck, `vite build`, `p10_fit_css.py --check` | exit 0 each |
| `npx vitest run` | 17 files, 268 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts` | 17 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34` | exit 0, 11 states x 4 widths, lowest cell 95.3 |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=38` | exit 0, 7 states x 4 widths, lowest cell 96.3 |
| `tools/secret_scan.py` | 0 findings |

| State | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 34 | 97.0 | 98.1 | 97.7 | 98.1 |
| 34-new | 97.1 | 98.0 | 97.7 | 98.2 |
| 34-labour | 97.2 | 98.1 | 97.6 | 98.1 |
| 34-overhead | 97.2 | 98.0 | 97.5 | 98.1 |
| 34-inputs | 97.2 | 98.1 | 97.5 | 98.1 |
| 34-waiting | 97.2 | 98.1 | 97.5 | 98.1 |
| 34-hidden | 95.3 | 96.2 | 97.8 | 98.4 |
| 34-commercial | 96.7 | 97.7 | 97.3 | 98.0 |
| 34-empty [simulated] | 96.8 | 97.6 | 98.1 | 98.1 |
| 34-all [simulated] | 97.2 | 98.3 | 97.8 | 98.0 |
| 34-old [simulated] | 97.3 | 98.2 | 97.7 | 98.1 |
| 38 | 96.9 | 97.6 | 98.3 | 98.2 |
| 38-list | 96.8 | 97.3 | 98.0 | 98.0 |
| 38-pm | 97.3 | 97.8 | 98.3 | 98.2 |
| 38-pm-list | 96.8 | 97.3 | 98.0 | 98.0 |
| 38-hrm-list | 96.3 | 96.8 | 97.9 | 98.1 |
| 38-owner-list | 96.9 | 97.6 | 98.0 | 98.2 |
| 38-run [simulated] | 97.5 | 98.0 | 98.5 | 98.5 |

`34-hidden` has a reserve of 0.3 points at 1440. The scoring tool and the threshold are unchanged; the state is now a real finance manager instead of a simulated one.
Not run: fidelity of other pages, e2e of other phases, backend tests, migrations up/down (the UI commit has no migration).

CHECKS:
- R01 ✔ 6335c13 changes the UI, its tests, docs/ui and this step's report; no control/ or handoff/ change.
- R02 ✔ components inside the overhead rate come from `Estimate.in_overhead_rate`; the page keeps no list of its own. Rule `p10-standard-cost-4` stays PROVISIONAL.
- R03 ✔ writes send Idempotency-Key and row version; a double click made one estimate (e2e PRICE-01).
- R04 ✔ no amount is computed in the browser for storage; a component in the overhead rate shows no zero.
- R05 n/a no migration.
- R06 ✔ e2e PAY-02: 403 / 404 / OWN_RECORD as in R1.
- R07 ✔ four widths, axe and fidelity; screenshots viewed.
- R08 ✔ marker scan of answers, URLs, storage and console (PAY-01, PAY-03, RATE-02). `member_name` is only in the list and the logged view; answers of writes have no name.
- R09 ✔ public API only.
- R10 ✔ `LABOUR_DATA_PENDING` and an unknown `LABOUR_*` code have a text and a next step; nothing tells of a pay change.
- R11 ✔ secret scan 0; synthetic data only.
- R12 ✔ own runs above, on a clean commit.
- R13 ✔ report matches my runs within 0.1 point; header line see REV-1271.
- R14 n/a left to the employer.

Earlier issues:
- REV-1261 closed: the name stands in the list, the view and the decision dialog of the production manager and the owner (e2e PAY-02, `38-pm-list`, `38-owner-list`).
- REV-1262 closed: the HR manager gets the name with the request (`member_name`; e2e PAY-02, `38-hrm-list`).
- REV-1263, REV-1264, REV-1265 closed (screenshots, unit tests, e2e RATE-02).
- REV-1266: cause corrected in report and page notes; the header is REV-1271.
- REV-1302 (UI part): the notice stands in the proposal and in the decision of an overhead rate.

ISSUES:
- REV-1267 [P2] `frontend/src/pages/PricingPage.tsx` (`estimate-review-dialog`) — since estimates can be COMPLETE, Finance can review one whose amounts are all hidden from them. The page behind says that the amounts are hidden, but the review dialog does not say that the review is made without seeing any amount, unlike the decision on a hidden rate. Repro: finance manager opens an estimate with a hidden labour rate; «بازبینی مالی» is active (`phase10-pricing-hidden-rate-1440-desktop.png`); the dialog text has no such sentence. Expected: the same plain sentence as for a hidden rate. Regression test required: unit, dialog with absent total. To be closed before the Gate.
- REV-1268 [P3] `frontend/src/styles/phase10.css` (`.p10who`) in the decision dialog — a name longer than 200 px wraps above its label at 1440, so the line reads «درخواست تغییر حقوق برای:» followed by the id only. Repro: `phase10-pay-decide-person-1440-desktop.png`. Expected: no width limit in dialogs, or alignment to the first line. Regression test required: e2e position check with a long name.
- REV-1269 [P3] request list of page 38 at 390 — with names in the rows only about one row is visible in the small scroll box, and the decision button needs a sideways scroll. Section 4 of the report still says two rows. Expected: more height or a card form if the score allows it; otherwise correct the report. Regression test required: e2e, one whole row visible.
- REV-1270 [P3] `frontend/src/lib/labels10.ts` (`COMPONENT_POLICY_MISSING`) — for an estimate of an older rule the text sends the reader to engineering or supply, but the remedy is a new calculation. Expected: say so when `in_overhead_rate` is empty. Regression test required: unit.
- REV-1271 [P3] `reports/phase-10/step-5b/REPORT.md:7`, `:9` — the header says that the rework is "not committed" and waits for review; the end names 6335c13. Expected: name 6335c13. Regression test: none.

For the 10.3d UI in progress (no defect here): the page has no text yet for `ESTIMATE_OUTDATED`. By reading the code, the dialog shows the raw code with the general 409 hint and does not fail; the browser suite passes with that backend. `MASTER_NOT_ACTIVE` in an offer should be checked in the same work.

EMPLOYER ATTENTION:
- اگر نرخ دستمزد یک برآورد برای محرمانگی حقوق پنهان باشد، مدیر مالی باید آن برآورد را بدون دیدن هیچ مبلغی بازبینی کند. آیا این پذیرفتنی است، یا بازبینی چنین برآوردی با مالک باشد؟
- درخواست حقوق درباره مدیر تولید یا مالک، تا تعیین نفر دوم با همان نقش، در همان مرحله می‌ماند.

---
# First review (R1), 4143d10 on a80d198
R1 VERDICT: REWORK
PHASE/STEP: PHASE_10 / 10.5b (work ahead of the formal start; verdict is advisory) COMMIT: 4143d10 (measured on the clean tree a80d198; diff base ca4d977)

One P1: the production manager and the owner approve a pay change without seeing whose pay it is, although the server gives both of them the name.
Everything else that was asked for holds: no pay value or hidden rate leaked in any check, a hidden rate is clearly approved unseen, and all fidelity cells are >= 95 %.

## Own runs (clean tree a80d198, throw-away databases `test_rev105r3_*`, all dropped)
| Command | Result |
|---|---|
| `npm run lint`, `npm run typecheck`, `vite build`, `p10_fit_css.py --check` | exit 0 each |
| `npx vitest run` | 17 files, 257 passed |
| `tools/secret_scan.py` | 0 findings |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts` | 17 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34` | exit 0, 9 states x 4 widths, lowest cell 97.1 |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=38` | exit 0, 6 states x 4 widths, lowest cell 96.5 (`38-list` at 1440) |
| temporary probe with real sessions (removed) | see REV-1261 |

Lowest cell per state, page 34: complete 97.1, policy 97.4, labour 97.2, overhead 97.2, inputs 97.2, one 97.4, all 97.3, hidden 97.5, commercial 97.5.
Page 38: officer 96.9, list 96.5, pm 97.3, pm-list 96.8, owner-list 96.9, run 97.5.
Not run: other pages' fidelity, e2e of other phases, backend tests, migrations up/down (the commit has no backend change).

CHECKS:
- R01 ✔ `git show --stat 4143d10`: frontend, docs/ui and this step's reports; no backend, control/ or handoff/ change.
- R02 ✔ pay period, overhead per labour minute, hiding reasons and the three approvers match the answers of 10.3b; the page adds no rule.
- R03 ✔ run, proposal and decision send Idempotency-Key and row version; nothing is computed in the browser (`RatesPage.tsx`, `HrLabourRun.tsx`).
- R04 ✔ a labour proposal has no amount field and sends only `labour_rate_run_id` (unit test; e2e RATE-02).
- R05 n/a no migration.
- R06 ✔ e2e PAY-02: production manager gets 403 for a pay record, 404 for a request of another stage or about himself; the owner gets OWN_RECORD on his own.
- R07 ✘ screenshots at four widths, axe and fidelity pass, but the approval list does not identify the person (REV-1261).
- R08 ✔ no marker of a pay value outside the logged views in any answer, URL, storage or console line (e2e PAY-01, PAY-03); the pay behind a run is in no answer; Finance gets no amount, member count or minutes of a hidden run (RATE-02); a hidden amount is dropped before the cache (`withoutPay`, unit test).
- R09 ✔ pages use the public API only.
- R10 ✔ every `LABOUR_*` refusal has a reason and a next step; the first day and the members come only from the server.
- R11 ✔ secret scan 0; all test data is synthetic; the screenshots viewed show no pay value.
- R12 ✔ own runs above.
- R13 ✘ report and page notes state a wrong cause for the missing names (REV-1266).
- R14 n/a left to the employer.

Earlier issues: REV-1228 closed (gate runs, exit 0). REV-1229 closed (page and menu open for the production manager). REV-1230 closed (labour and overhead forms and texts). REV-1231 closed (header and clean-tree sentence).

ISSUES:
- REV-1261 [P1] `frontend/src/lib/queries10.ts:29` (`useMemberNames`), `frontend/src/pages/HrPay.tsx` (list, view and decision dialog) — the production manager and the owner see only an 8-character id of the person whose pay they approve. The name lookup needs `resource.workforce.read` AND `hr.skill.read`; both roles have the first (migration 0049) and not the second. The page also tells them «فهرست نیرو برای شما باز نیست», which is false. The decision dialog names no person at all. Repro: real sessions on page 38 with the list open: the page made 0 calls to `/resources/workforce`; the same sessions got 200 from it, with a label for 1 of 1 requests (production manager) and 16 of 16 (owner). Expected: ask for the names whenever `resource.workforce.read` is held; show the person in the list, the view and the decision dialog; measure `38-pm*` and `38-owner-list` again. Regression test required: e2e PAY-02 finds the label in the row and in the decision dialog of both roles.
- REV-1262 [P2] `GET /hr/pay-change-requests` and matrix v10.1 — the HR manager, second approver, has no `resource.workforce.read` (403 in the probe) and also decides on an id. The UI cannot solve this. Expected: a decision between the name in the answer of the request and the permission for HR; then backend and UI. Not caused by this commit; must be closed before the Gate. Regression test required: the HR manager sees the label.
- REV-1263 [P3] `frontend/src/pages/PricingPage.tsx:104-106` — for an estimate with a hidden labour rate the KPI cards tell Finance «برای نقش شما بسته است», while the line below gives the true reason (hidden rate). Repro: `phase10-pricing-hidden-rate-1440-desktop.png`. Expected: the hidden-rate reason in the cards when the caller holds the breakdown permission. Regression test required: unit.
- REV-1264 [P3] `frontend/src/pages/HrLabourRun.tsx` (lead text) — «مبلغ به کسی نشان داده نمی‌شود» is not true: Finance sees the rate of a run that is not hidden, and the result box says so. Expected: say that the amount is not shown here and that Finance sees it unless it is hidden. Regression test required: unit text check.
- REV-1265 [P3] `frontend/src/pages/phase10Shared.tsx` (`DecisionDialog`) — the note is labelled «در ممیزی ثبت می‌شود», but the backend keeps the pay decision note in its own column and not in the audit (`hr/pay.py`, `_audit`). The dialog also does not ask the approver to leave amounts out, unlike the reason fields of a proposal and a new request. Expected: a true label and the same warning for pay and labour rate decisions. Regression test required: unit text check.
- REV-1266 [P3] `reports/phase-10/step-5b/REPORT.md:7`, `:92`, `docs/ui/PHASE_10_UI.md:91` — the header says "COMMIT SHA: none yet" while the end names 4143d10; the report says that production manager and owner see ids because of the missing permission, which they have. Expected: correct both. Regression test: none.

Known and not counted here: page 03 with about 11 production lines is below 95 % (PHASE_05).

EMPLOYER ATTENTION:
- مدیر منابع انسانی اکنون نام فردی را که حقوقش تغییر می‌کند نمی‌بیند و فقط یک شناسه کوتاه دارد. تصمیم لازم: نام فرد در خود درخواست نشان داده شود (پیشنهاد)، یا فهرست نیرو برای منابع انسانی باز شود.
- درخواست حقوق درباره مدیر تولید یا مالک، تا تعیین نفر دوم با همان نقش، در همان مرحله می‌ماند.
