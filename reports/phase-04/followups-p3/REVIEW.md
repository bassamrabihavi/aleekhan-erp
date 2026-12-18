VERDICT: PASS
PHASE/STEP: PHASE_04 / fidelity rework, P3 follow-ups of Re-review R2 (REV-0811, REV-0812, REV-0813, page 33 phone overflow)   COMMIT: b29ea73 (base cffa13b), branch claude/project-thread-gezt1z
Reviewer: aleekhan-reviewer (independent, read-only on source), 2026-12-18. The tree was clean at b29ea73 before and after my runs. I made one temporary swap of ProductionSheetPage.tsx for a regression-sensitivity check and restored it; `git status` was empty afterwards.

## Verification re-run by the reviewer
- `npm run lint` (PATH=/opt/node24/bin): exit 0 (`eslint --max-warnings=0`).
- `npm run typecheck`: exit 0.
- `npx vitest run`: **159 passed (159)**. This matches logs/vitest.log.
- Regression sensitivity: I replaced ProductionSheetPage.tsx with the cffa13b version and ran src/phase04.rework.test.tsx. Result: **2 failed / 12 passed** (the REV-0805 page test and the REV-0811 observer test). After restoring the file, the suite passes. This confirms the RESULT.md claim.
- `npm run e2e` (E2E_DB=aleekhan_rev3_e2e1, outputs under /tmp): **47 passed (5.2m)**, backend-down 1 passed, `real-backend rc=0, backend-down rc=0`. This includes the new page 33 390-overflow assertion and the REV-0812/0813 sheet assertions.
- `npm run fidelity` (E2E_DB=aleekhan_rev3_fid1, FIDELITY_OUT=/tmp/rev3-fid1): rc=0, `2 passed (7.9m)`, baseline commit `b29ea7387bf8`, tree **clean**, threshold 0.95. From baseline.json: **72/72 cells >= 0.95**. Lowest: 16@768 0.9502, 13@390 0.9535, 05@390 0.9537, 12@390 0.9537, 14@390 0.9537. Page 33 scored 97.99 / 95.74 / 98.78 / 98.27. Page 05 scored 96.52 / 96.57 / 95.97 / 95.37. This matches the implementer's log (which ran on a modified tree at cffa13b) within 0.25, so the committed tree reproduces it.
- Page 33 shot at 390 (/tmp/rev3-fid1/shots/page-33-390.jpg): the two head filters («وضعیت», «نوع») share the row and fit the viewport, and the selects stay readable.
- Out of scope: `git diff --stat cffa13b b29ea73 -- backend handoff control frontend/e2e/fidelity` is empty.

## REV verification
- REV-0811 **fixed**. ProductionSheetPage.tsx:276-303: the measuring effect has `[]` deps and creates one ResizeObserver and one MutationObserver, both disconnected in cleanup. `open` is read through `openRef`, and a separate `[open]` effect re-measures on close. The MutationObserver does not observe attributes, so writing `title` cannot loop. A `setCut` with an equal value does not re-render. The new vitest counts constructions (live observers = values, no new observers on open/close) and fails on the old code.
- REV-0812 **fixed**. ProductionSheetPage.tsx:385: «تعداد برش‌خورده» shows the muted «نامشخص (ثبت برش، فاز ۵)» without `live`. The live group has 4 markers (vitest + E2E). No value is fabricated.
- REV-0813 **fixed (labelling)**. sheetContext.tsx:180-191: `brandNameLive` is true only when a name was resolved from the current brand list. PrintHead (ProductionSheetPage.tsx:217) wraps it in `<Live>`. The caption now says «تاریخ و شناسه برند از نسخه N سفارش», which is accurate because the version image (commercial/orders.py order_image) holds brand_id only. Placeholders get no marker (4 context tests).
- Page 33 overflow **fixed**. pages.css:705-713 is inside `@media (max-width: 600px)`. The `.panel__head--wrap` pattern is used only by ChangesPage.tsx (grep). E2E phase02 asserts `scrollWidth - clientWidth <= 0` at 390, and fidelity for page 33 is unchanged.

## CHECKS
- R01 ✔ The diff is limited to ProductionSheetPage.tsx, sheetContext.tsx, pages.css (phone media query), a vitest, 2 E2E specs and reports (git show --stat b29ea73). No backend, handoff, control or harness change.
- R02 ✔ No invented rule or value. The cut quantity is an honest placeholder naming PHASE_05. The brand name is labelled current data.
- R03 n/a No schema or migration change.
- R04 ✔ Snapshot vs live labelling is now exact. Versioned: order date and brand ID. Live: brand name, rep, project, type and the 4 order-card fields. The placeholder is unmarked (vitest phase04.rework «REV-0805» test, E2E release test).
- R05 n/a No engine change.
- R06 ✔ No permission change. The brand name still requires `canCustomer` (sheetContext.tsx:180).
- R07 ✔ 72/72 cells >= 95 in my clean-tree fidelity run. The page 33 390 overflow is gone (E2E plus the shot). The axe check in the E2E release test passes.
- R08 ✔ Only synthetic seed values appear. A grep of the committed logs for password/secret/home paths finds only endpoint names and "PGPASSWORD set: no". No values, no private paths.
- R09 ✔ Frontend-only. Read-only GETs to PHASE_02 owners, unchanged.
- R10 n/a
- R11 ✔ Observers are now created once per value instead of on every render (an improvement).
- R12 ✔ The required regression tests exist and are shown to fail on the old code (2 failed / 12 passed).
- R13 ✔ RESULT.md records each fix, the diagnosis (scrollWidth 401 vs 390), the runs and the deleted temporary probe. The claims match my runs.
- R14 n/a Left to the employer at Gate time.

## ISSUES (none blocking)
- REV-0814 [P3] frontend/src/pages/sheetContext.tsx:180-186. `brandName` is computed from `brands.data` without checking `brands.isError`. If a refetch of the brand list fails while cached data is kept (React Query keeps `data` on refetch error), the cell shows «دریافت نشد» but `brandNameLive` is true, so «(فعلی)» appears next to an error placeholder. Repro: the brands query succeeds, then a refetch returns 5xx. Expected fix: `brandNameLive: brandName !== null && !brands.isError` (or derive it from the same branch that returns the name). Regression test: a context test with an error after data → `brandNameLive === false`. This is cosmetic and can be done with the next touch of this file.

## EMPLOYER ATTENTION
- سه نکتهٔ جزئی بازبینی قبلی و سرریز صفحهٔ ۳۳ روی گوشی رفع شد. نام برند در سربرگ برگهٔ تولید اکنون برچسب «(فعلی)» دارد، چون نسخهٔ سفارش فقط شناسهٔ برند را نگه می‌دارد. «تعداد برش‌خورده» تا فاز ۵ «نامشخص» نمایش داده می‌شود.
- معیار ۹۵٪ در اجرای مستقل بازبین روی کامیت b29ea73 در هر ۷۲ حالت برقرار است (کمترین: صفحهٔ ۱۶ در عرض ۷۶۸ با ۹۵٫۰۲).
- تست پیشنهادی برای شما (UAT): صفحهٔ «تغییرات سفارش» را روی گوشی باز کنید. صفحه نباید اسکرول افقی داشته باشد.
