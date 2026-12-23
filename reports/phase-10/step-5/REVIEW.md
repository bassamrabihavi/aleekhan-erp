VERDICT: PASS

(R2, second review. Advisory: work ahead of the formal start of PHASE_10. R1 follows below, unchanged except its first line.)

PHASE/STEP: PHASE_10 / 10.5 (UI pages 34, 35, 37, 38) COMMIT: ca4d977 (rework, diff base 7b87dd5), checked in the tree 7cc8dd1, which also holds the backend of 10.3b (b950e0d, reviewed separately)
REVIEWER: aleekhan-reviewer, worktree /tmp/wt102, own databases `test_rev105r2_*` (dropped by the runner)

## Own runs at 7cc8dd1 (`git diff ca4d977 HEAD -- frontend` is empty)
| Command | Result |
|---|---|
| lint, typecheck, `vite build`, `p10_fit_css.py --check` | all exit 0 |
| `vitest run` | 17 files, 235 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off` | 16 passed + backend-down 1 passed, rc 0. RATE-01 also passes |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34`, committed harness | **rc 1**, no score: state `34-policy` expects 1 reason and gets 2 (REV-1228) |
| the same, my worktree only: that expected count set to 2 (reverted) | rc 0, all six states, table below |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=35,37,38,16,05`, clean tree | rc 0; min 97.4 / 97.1 / 96.8 / 95.0 / 95.3 |
| `tools/secret_scan.py` | findings=0 |

| Page 34 | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| complete (TEST-ONLY policy) | 97.1 | 98.2 | 97.8 | 98.2 |
| 34-policy (now also without an overhead rate) | 97.4 | 98.2 | 97.7 | 98.1 |
| 34-labour | 97.2 | 98.1 | 97.5 | 98.0 |
| 34-inputs (no labour rate, machine rate, material price) | 97.2 | 98.2 | 97.6 | 98.0 |
| 34-one `[simulated]` | 97.4 | 98.3 | 97.8 | 98.2 |
| 34-all `[simulated]`, seven reasons | 97.3 | 98.4 | 98.0 | 98.1 |

The scoring file `score.ts` and the threshold are unchanged. Not re-run: the other 28 earlier pages; the committed run has them at or above 95.0. With the reasons opened by the user the page is not scored; the report says so.

## R1 issues
| Issue | State | Evidence |
|---|---|---|
| REV-1221 | closed | reasons in a native `<details>`, closed at first (`PricingPage.tsx`, `Breakdown`); at least 97.2 in the missing-rate states; six states in every fidelity run; Enter / Space in PRICE-01; report corrected |
| REV-1222 | closed | `marginOf` in `PricingQuotes.tsx`; unit test of the three cases |
| REV-1223 | closed | `RequestKind` in `labels10.ts`, `logged-read` in `HrPay.tsx`; unit test |
| REV-1224 | closed | every material line needs an amount; unit test with BOM_INCOMPLETE |
| REV-1225 | closed | `fromBom` in `BasisDialog`; unit test with the permission and a 403 |
| REV-1226 | closed | the report names the measured tree; my clean-tree runs give the same scores |
| REV-1227 | closed | new STALE text; REP-02 |

## CHECKS
- R01 ✔ rework touches frontend, docs/ui and this folder only (`git show --stat ca4d977`).
- R02 ✔ no new rule in the UI. Texts that the 10.3b answers made outdated: REV-1229, REV-1230.
- R03 n/a. R05 n/a. R10 n/a. R11 n/a (10.7).
- R04 ✔ ERR-01, PRICE-01 (own run).
- R06 ✔ `git diff e249e89 HEAD` of the costing and hr answers: `hidden_reason` is added and ignored by the pages; `amount_rial` still absent when hidden, shown as «دسترسی محدود».
- R07 ✔ at least 96.8 in every measured cell of the four pages; axe, keyboard and four sizes in the own run.
- R08 ✔ PAY-01, PAY-03 pass against the new backend; secret scan 0.
- R09 ✔ unchanged.
- R12 ✔ own runs above; the committed fidelity gate does not run at 7cc8dd1 (REV-1228).
- R13 ✔ `docs/ui/PHASE_10_UI.md`, fidelity README. R14 n/a (employer, Gate).

## NEW ISSUES
None is a defect of ca4d977 except REV-1231. REV-1228 to REV-1230 come from the merge with 10.3b and belong to the next piece of work; **they must be closed before the 10.5 pages go to a Gate.**
- REV-1228 [P2] `frontend/e2e/fidelity/fidelity.spec.ts` (`p34Variants`, `34-policy`, `reasons: 1`) — the enforced fidelity gate fails on 7cc8dd1. The new policy charges overhead per labour minute, and the seed has no overhead rate, so this state has a second reason (RATE_MISSING). Repro: `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34 scripts/fidelity.sh`. Expected: seed an approved overhead rate for this state (then one reason), and a state without it; correct the README table. Regression test: the gate run itself, on a clean commit.
- REV-1229 [P2] `frontend/src/pages/HrSkillsPage.tsx:35`, `frontend/src/lib/nav.ts:76` — page 38 and its menu entry open only with `hr.skill.read` or `hr.payroll.read`. Matrix v10.1 gives the production manager only `hr.payroll_request.read` and the performance stage, so the approver the employer named cannot reach the requests. `HrPay.tsx:171` still says that the approvers are not named. Read from code and matrix, not run. Expected: the request list opens with `hr.payroll_request.read`, without skills and pay records; new text. Regression test: e2e with a production manager who decides his stage, and the owner the last one.
- REV-1230 [P2] `frontend/src/pages/RatesPage.tsx:31-32`, `:163`, `frontend/src/lib/labels10.ts:56`, `:64` — the pages say that the labour rate calculation is not active and that no overhead driver is approved, and block the proposal of an overhead rate; the server now accepts both. The driver is a free text, the contract allows only `LABOUR_MINUTE`. The reason text of RATE_MISSING speaks only of person and machine groups, also for a missing overhead rate. Expected: forms and texts of the new contract, including the plain notice before a decision on a hidden rate that the contract asks for. Regression test: RATE-01 for the three kinds.
- REV-1231 [P3] `reports/phase-10/step-5/REPORT.md:7`, section 5 — the header still names 7b87dd5, and "No clean-commit run exists yet" stands beside "Committed as ca4d977". Expected: name ca4d977 and refer to the clean-tree runs of this review.

## EMPLOYER ATTENTION
- ایراد نمره صفحه ۳۴ رفع شد: در همه حالت‌های اندازه‌گیری‌شده و هر چهار اندازه، دست‌کم ۹۷٪.
- صفحه حقوق هنوز برای مدیر تولید باز نمی‌شود و صفحه نرخ‌ها هنوز ثبت سربار را نمی‌پذیرد؛ در کار بعدی اصلاح می‌شود.
- هنوز باز: راه‌اندازی، ابزار، بسته‌بندی، هزینه ثابت و انتظار (DEC-021)، نمایش تومان، مقیاس مهارت، شاخص‌های اول داشبورد.

---

# R1 (first review, 7b87dd5)
R1 verdict: REWORK

(Advisory: work ahead of the formal start of PHASE_10.)

PHASE/STEP: PHASE_10 / 10.5 (UI pages 34, 35, 37, 38) COMMIT: 7b87dd5 (WIP 81899d7, report 9bd4b54), diff base c8088d9
REVIEWER: aleekhan-reviewer, fresh context, worktree at 9bd4b54, own databases `test_rev105_*` (all dropped)

## Own runs
| Command | Result |
|---|---|
| `npm run lint`, `npm run typecheck`, `vite build`, `p10_fit_css.py --check` | all exit 0 |
| `vitest run` | 17 files, 228 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off` | 16 passed + backend-down 1 passed, rc 0 |
| `FIDELITY_ENFORCE=1`, pages 34, 35, 37, 38 and the lowest earlier ones 05, 16, 19, 24 (clean tree at 9bd4b54) | rc 0; min 97.5 / 97.4 / 97.1 / 96.8 and 95.1 / 95.0 / 95.2 / 95.1: the report's numbers are reproduced (19 at 390: 95.2 instead of 95.1) |
| `FIDELITY_P34_INCOMPLETE=1`, page 34 | rc 0; 95.1 / 95.7 / 95.4 / 95.7: reproduced |
| the same with the labour line RATE_MISSING (answer rewritten; probe, not committed) | **rc 1**; 95.2 / 95.7 / 95.4 / **93.2** |
| the same with labour, machine and material inputs missing (probe) | **rc 1**; 95.2 / 95.6 / **92.8** / **93.0** |
| the same with an empty estimate list (probe) | rc 0; min 96.9 |
| `tools/secret_scan.py` | findings=0 |

Not re-run: the other 26 earlier pages of the fidelity run (their evidence is `fidelity/BASELINE.md`).

## CHECKS
- R01 ✔ `git diff --stat c8088d9 7b87dd5`: frontend, docs/ui, the packet draft and this folder only; no backend, migration, dependency or control/ change.
- R02 ✔ open rules are named, not guessed (`labels10.ts` OPEN10); no interpolation, no OPC-less estimate, no toman. See REV-1223 for one wrong statement.
- R03 n/a no database change.
- R04 ✔ (UI part) Idempotency-Key kept over 429/503 and ended by 422; a double click makes one request (ERR-01, PRICE-01, own run).
- R05 n/a no engine change; an estimate from the UI is INCOMPLETE with the server's open policy (PRICE-01).
- R06 ✔ calls and fields compared with `costing/views.py`, `hr/views.py`, `analytics/views.py`; If-Match from the live row (`liveRow`).
- R07 ✘ RTL, four sizes, axe, keyboard, loading / error / empty / denied pass in the own run, but page 34 is below 95 % in its real state (REV-1221).
- R08 ✔ pay is only in component state (`payReveal.ts`), no cache / storage / URL / console; Finance, cost and it_ops get 403 (PAY-01, PAY-03, own run); no screenshot shows a pay value among those viewed; secret scan 0.
- R09 ✔ other modules' lists are read only with their own permission (`queries10.ts`, `RefField`).
- R10 n/a no integration in this step.
- R11 n/a step 10.7.
- R12 ✔ real backend; rewritten answers are marked `[simulated]`; limits are listed in the report. Exceptions: REV-1221 (label of the measured state), REV-1226 (tree of the baseline).
- R13 ✔ `docs/ui/PHASE_10_UI.md`, fidelity README; the shared registers are deliberately untouched.
- R14 n/a left to the employer at the Gate.

## ISSUES
- REV-1221 [P1] `frontend/src/pages/PricingPage.tsx` (`Breakdown`, `why-incomplete`), `reports/phase-10/step-5/REPORT.md:42` — page 34 is below 95 % in the state every real estimate with labour has today, and the report calls another state "today's real state". The measured 95.1 has an approved labour rate, which only the seed can make: the server refuses every labour rate (`costing/rates.py`, "a labour rate is never typed in" / `_LABOUR_CLOSED`), so a real estimate also has RATE_MISSING. Its longer reason text pushes the curve and the versions panel out of place.
  Repro: in the `FIDELITY_P34_INCOMPLETE` run rewrite `GET /costing/estimates/{id}`: LABOUR `amount_rial=null, problem=RATE_MISSING` -> 390: 93.2. With MACHINE RATE_MISSING and MATERIAL MATERIAL_PRICE_MISSING as well -> 768: 92.8, 390: 93.0.
  Expected: the panel keeps its height whatever the number of reasons (for example short names, with the explanations in a closed `details`), at least 95 at all four widths with all seven problem codes; correct the report line and the README text.
  Regression test: the INCOMPLETE fidelity run measures an estimate without labour rate, machine rate and material price, with FIDELITY_ENFORCE=1.
- REV-1222 [P2] `frontend/src/pages/PricingQuotes.tsx:131` — a reader WITH `costing.margin.read` sees «دسترسی محدود» for the margin of a quote on an INCOMPLETE estimate. The server leaves the key out while the margin is unknown (`costing/views.py`, `quote_revision`), and sends `margin_basis`. Today this is every real quote with an incomplete estimate; it tells the commercial manager something false about his permission.
  Repro: `QuoteDialog` with a revision that has `margin_basis` and no `margin_amount_rial` -> `quote-margin` = «دسترسی محدود».
  Expected: when `margin_basis` is present, «ناقص — محاسبه نشد»; «دسترسی محدود» only when both are absent. Regression test: unit test of both cases.
- REV-1223 [P2] `frontend/src/lib/labels10.ts:148`, used by the pay views in `HrPay.tsx` (`PurposeForm`) — after no answer or a 5xx on a pay view the page says «همان درخواست فرستاده می‌شود و مورد تکراری ساخته نمی‌شود». This is not true there: `read10` sends no Idempotency-Key, and each repeat is its own logged view.
  Repro: 503 on `/hr/members/{id}/pay/view` -> `action-next` shows that text.
  Expected: an own text for reads; for pay, that a repeat may be logged as another view. Regression test: unit test with 503 on the pay view.
- REV-1224 [P3] `frontend/src/pages/PricingPage.tsx:68` — the card «وضعیت قیمت منابع» says «معتبر» when the material line has BOM_INCOMPLETE: no price was looked up at all (`costing/pure.py:308`, `:347`). Read from the code, not run. Expected: «معتبر» only when every material line has an amount. Regression test: unit test with BOM_INCOMPLETE.
- REV-1225 [P3] `frontend/src/pages/PricingPage.tsx:315` (`BasisDialog`) — with `engineering.bom.read`, the first character typed into «شناسه نسخه استایل» replaces the field by a hint (`style !== ""`), so the id cannot be typed; the same after a 403 of the BOM list. Read from the code; cost_officer alone is not affected (no BOM permission). Expected: hide the field only when the style came from a chosen BOM. Regression test: unit test with the permission and a 403.
- REV-1226 [P3] `reports/phase-10/step-5/fidelity/BASELINE.md:5` — the committed baselines were measured on a modified tree over a5aff29 (13 files), not on 7b87dd5, and the report does not say so. My clean-tree run confirms the four new and four lowest pages. Expected: measure on the commit in the rework, or say so in the report.
- REV-1227 [P3] `frontend/src/pages/ManagementReportPage.tsx:169` — the STALE text says sources were "not updated after the calculation"; the server means that a source was already stale when the value was calculated (`analytics/pure.py`, `_state`). Expected: say that. No metric can exist today. Regression test: text assertion in REP-02.

## EMPLOYER ATTENTION
- صفحه ۳۴ وقتی نرخ دستمزد ثبت نشده باشد (وضع امروز هر برآورد واقعی) در موبایل ۹۳٫۲٪ است و به حد ۹۵٪ نمی‌رسد؛ باید اصلاح شود.
- تصمیم‌های باز که این صفحه‌ها را محدود می‌کند: روش سربار، راه‌اندازی، ابزار و بسته‌بندی (DEC-021)، نام تأییدکنندگان تغییر حقوق (DEC-022)، نمایش تومان، مقیاس مهارت و شاخص‌های اول داشبورد.
- «مالک بغیر از مالی هم بتواند ببیند» به معنی «منابع انسانی و مالک؛ نه مالی» اجرا شده است؛ لطفاً تأیید کنید.
