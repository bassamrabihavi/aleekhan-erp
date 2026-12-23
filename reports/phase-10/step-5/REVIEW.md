VERDICT: REWORK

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
