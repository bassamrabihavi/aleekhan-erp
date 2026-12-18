VERDICT: REWORK
PHASE/STEP: PHASE_04 / fidelity rework (DEC-061 exceptions rejected, >= 95% at 1440/1180/768/390)   COMMIT: d8f1656 + 3155784 (base f05f3d0), branch claude/project-thread-gezt1z
Reviewer: aleekhan-reviewer (independent, read-only on source), 2026-12-18

## Verification re-run by the reviewer (tree clean at 3155784)
- `npm run lint` (PATH=/opt/node24/bin): exit 0, 0 warnings.
- `npm run typecheck`: exit 0.
- `npm test` (vitest): 145/145 passed; `npx vitest run e2e/fidelity/score.vitest.ts`: 25/25 passed (incl. the 3 new RTL crop tests).
- `npm run fidelity` (E2E_DB=aleekhan_rev_fid1, FIDELITY_OUT=/tmp/rev-fid1): exit 0, `2 passed (6.9m)`, baseline commit `31557843405a`, tree `clean`. **72/72 cells >= 95**; lowest 16@768 95.02, 05@390 95.25, 13@390 95.35. 06@390 = 96.09, 08@768 = 97.25, 08@390 = 96.72, 04@768 = 95.79. These match run3/run4 within 0.01-0.1. 5 full-width captures logged, the same set as RESULT.md (mockup 04@768, 08@768, 08@390, 06@390, built #/changes@390).
- Run summaries in the committed baselines: run1 71/72 (06@390 88.97), run2 71/72, run3 72/72, run4 72/72. These match RESULT.md.
- Harness coordinate check (my own Playwright experiment, /tmp/revexp, outside the repo): an RTL document 1200 px wide in a 390 viewport, at scrollX 0. The header's measured x is 0. In the `fullPage`+clip capture the pixel at x+dx = 815 is the header colour (red), the pixel at the old left-origin x = 5 is white (off-screen content), and a `position:fixed; right:0` element lands at its measured x + dx. Translating by `scrollWidth - clientWidth` is correct, and the capture does not reflow.
- `npm run e2e` (functional, real backend). Run 1 (aleekhan_rev_e2e1): 42 passed, 1 failed: phase04.spec.ts:245 TIME-01/02, `locator.fill: Malformed value` on `obs-start`. Run 2 (aleekhan_rev_e2e2): **47 passed**, backend-down 1 passed, rc 0. The failure is a pre-existing, time-dependent flake in the test helper `localAgo` (see REV-0809), not related to this diff.

## CHECKS
- R01 ✔ Scope. Changes are limited to the PHASE_04 pages 05/06/08/10/12/15/16, the shell top-bar groups (AppShell.tsx p3ShellGroup "s", bom/opc→"t") and the fidelity harness. No backend, migration or handoff change (`git diff f05f3d0 3155784 --stat`).
- R02 ✘ New sheet fields come from real PHASE_02 owners (sheetContext.tsx:1-6, 40-90), and missing values show «ثبت نشده» / «بدون مجوز» / «دریافت نشد». But live values are shown inside the immutable, snapshot-labelled sheet (REV-0805). The mockup fields with no source were left out and listed (RESULT.md "Mockup fields with no data source").
- R03 n/a No schema or migration change.
- R04 ✘ Data integrity of the issued sheet. DEC-079 (approved) says PRD.Form/listGH is an immutable snapshot, but the print head and the order card now show values read live (REV-0805).
- R05 n/a No engine change.
- R06 ✔ Only existing APIs and permissions are used. sheetContext gates each query with can(PERM.orderRead/productRead/refRead/customerRead/serialRead) (sheetContext.tsx:35-46). OpcPage SerialFilter returns null without PERM.serialRead. The OPC `style_revision_id` filter exists in the backend (api/phase04/opc_views.py:215). HeadReserve uses the same rules as ReserveButton plus a selected die, and the server stays authoritative.
- R07 ✘ RTL and responsiveness hold: 72/72 cells, shots at 1440/390 in run3/run4, every width scored. Two UI defects: p4field__val now truncates every sheet value with an ellipsis, and on touch devices the full text cannot be read (REV-0807). HeadReserve loses the near-duplicate warning (REV-0806). Product fields wait forever without serial permission (REV-0808).
- R08 ✔ The representative name is masked server-side (api/phase02/serializers.py:350-364) and shown through the `Representative` component (masked chip). Screens use synthetic seed data only. grep of the run logs finds no password or PG secret (only "PGPASSWORD set: yes/no"). No private source was touched.
- R09 ✔ Read-only GETs to PHASE_02 owners. There are no writes outside PHASE_03/04 endpoints (the die-code reserve is the existing PHASE_03 command).
- R10 n/a No integration or import change.
- R11 n/a. Note: sheetContext makes up to 5 sequential paged external-ref calls per sheet view. That is acceptable for now.
- R12 ✘ The fidelity evidence is reproducible (verified above). The new behaviour has no unit or E2E test: sheetContext states (NO_ACCESS / NOT_RECORDED / error), SerialFilter permission gate and filtering, `opc-op-state`, HeadReserve disabled reasons. RESULT.md has no lint/typecheck/vitest/E2E logs (REV-0810).
- R13 ✔ The harness README has a "RTL crop fix" section (README.md:290-313) that supersedes the 2026-11-19 note. RESULT.md records the method, a control run of the old harness and all four runs.
- R14 n/a Left to the employer.

## Harness change (task point 1): accepted
- THRESHOLD (config.ts:13), WEIGHTS, score.ts, measure.ts, config.ts and every mockup spec are unchanged (`git diff f05f3d0 3155784 --stat -- frontend/e2e/fidelity/` lists only README, fidelity.spec.ts, score.vitest.ts, structure.ts, tools/p04_fit_css.py). The p04_fit_css.py change only regenerates app CSS, not scoring.
- The rule is general: `capturePlan` / `clampToView` (structure.ts:140, 148) run in `tallShot` for both the mockup and the built page. There is no page or width condition.
- No-overflow path: `fullWidth:false, dx:-scrollX = 0, view [0,w]`. This is the same capture and clamp as before (unit test score.vitest.ts "changes nothing"). The control run (control-old-harness) and my run show non-overflowing cells within run-to-run noise (<= 0.15).
- Direction of change: only cells whose mockup overflows moved, and the move is a correction. Before, the crop showed off-screen content or nothing (06@390 structure was null, so its sub-score was 0). I confirmed this empirically. It is not a loosening.

## ISSUES
- REV-0805 [P1] frontend/src/pages/ProductionSheetPage.tsx:214-224, :276-289; frontend/src/pages/sheetContext.tsx:1-6
  Problem: DEC-079 (approved) makes the issued production sheet an immutable snapshot with a verified content hash. The print head now replaces the snapshot facts (order, due date, package/BOM/OPC) with values read LIVE from PHASE_02: brand, order date, representative, Rahkaran project code and product type. The order card still carries the pill «از تصویر سریال» while showing live customer style code, contract number, category and product name. An issued sheet's printed head can therefore change after issue (for example an order revision changes the brand or representative), next to «هش محتوا معتبر است». The UI says this data comes from the snapshot, and that is not true.
  Repro: issue a sheet, then change the order's brand/representative or a live external ref (contract_no). Re-open the issued sheet: the head and card show the new values, and the hash is still reported valid.
  Expected fix (any one, no new business rule): (a) for an issued sheet, read the order at the snapshot's `order_version` (`GET /commercial/customer-orders/{id}/versions/{n}` exists, urls.py:75-77), and visibly mark every value not covered by the snapshot hash as live («داده جاری، خارج از تصویر سریال»), or move those values out of the «از تصویر سریال» card and the print head; or (b) add these facts to the DEC-079 snapshot (backend change, needs a decision packet).
  Regression test: a vitest for PrintHead/order card proving live fields carry the live marker (or come from the order version), and an E2E step that changes the order after issue and asserts that the issued head does not silently show the new value as snapshot.
- REV-0806 [P2] frontend/src/pages/DiesPage.tsx:916
  Problem: after a successful head reserve, the list refetches and the selected die has `code_status != NONE`. HeadReserve then returns early with DisabledAction and drops `<CodeWarnings warnings={warnings}/>`, so the REV-0339 near-duplicate hint disappears. ReserveButton deliberately keeps it (DiesPage.tsx:868-875).
  Repro: as engineering_approver, select a die without a code whose name has a near-duplicate, then click «درخواست کد جدید» in the panel head. The warning flashes and then vanishes after the refetch.
  Expected fix: render the CodeWarnings in the disabled branch too, as ReserveButton does.
  Regression test: a vitest with a mocked reserve response carrying warnings and a refetched die with status RESERVED. The warning must remain visible.
- REV-0807 [P2] frontend/src/styles/phase04.css:487-494 (`.p4field__val` nowrap + ellipsis)
  Problem: every sheet field value is cut to one line. Only 2 fields carry a `title`, and tooltips do not work on touch devices, so on phones a user cannot read the full representative, product type, line or category (visible in run3/shots/page-06-390.jpg: «نماینده ساخ…», «نوع ساختگی (محیط…»). This is data hidden from the shop-floor reader of a production document.
  Expected fix: allow wrapping at <= 900 px (or for all print-head/fields), or give every truncated value an accessible way to reveal the full text. Re-run fidelity to confirm >= 95 holds.
  Regression test: a Playwright check at 390 that the full value text of a long field is visible (not clipped: scrollWidth <= clientWidth).
- REV-0808 [P3] frontend/src/pages/sheetContext.tsx:101-104, :121
  Problem: a user with identity.product.read but without serial read has the serial query disabled, so styleId is null and product type, category and product name show «…» (loading) forever instead of «بدون مجوز» / «ثبت نشده».
  Expected fix: when serial read is missing or the serial has no style, return NO_ACCESS or NOT_RECORDED instead of LOADING.
  Regression test: a vitest rendering useSheetContext with that permission set.
- REV-0809 [P3] frontend/e2e/phase04.spec.ts:49-52 (pre-existing, not in this diff)
  Problem: `localAgo` emits seconds from Date.now(). When the seconds are :00, Chromium normalises the datetime-local value without seconds and Playwright fails with "Malformed value". This is about a 1/60 flake (reproduced in my run 1, gone in run 2).
  Expected fix: zero the seconds and emit `YYYY-MM-DDTHH:mm`, or always pad non-zero seconds consistently.
  Regression test: the suite passes twice in a row.
- REV-0810 [P2] reports/phase-04/fidelity-rework/RESULT.md
  Problem: no lint/typecheck/vitest/functional-E2E logs are attached for the app changes, and the new UI behaviour (SerialFilter, opc-op-state, HeadReserve, sheetContext states) has no tests. My runs above show these checks pass today, but the evidence file must carry them.
  Expected fix: add the logs under reports/phase-04/fidelity-rework/logs/ and add the tests named in REV-0805..0808.
- Note (out of scope, P3, track for the next step): built page 33 `#/changes` overflows 11 px horizontally at 390 (logged by the harness).

## EMPLOYER ATTENTION
- معیار ۹۵٪ اکنون در هر ۷۲ حالت برقرار است (اجرای مستقل بازبین: ۷۲ از ۷۲، کمترین ۹۵٫۰۲ در صفحه ۱۶ با عرض ۷۶۸). ابزار سنجش فقط برای صفحه‌هایی که به پهلو سرریز می‌شوند اصلاح شده و سخت‌گیری آن کم نشده است.
- یک مورد مانع پذیرش است: برگه تولید صادرشده (که طبق DEC-079 باید ثابت بماند) اکنون برند، نماینده، تاریخ سفارش و کد قرارداد را از داده جاری می‌خواند. اگر سفارش بعداً تغییر کند، روی برگه صادرشده هم عوض می‌شود. پیشنهاد: این مقادیر از نسخه سفارشِ زمان صدور خوانده شوند و اگر داده جاری‌اند با برچسب «داده جاری» مشخص شوند. اگر می‌خواهید این فیلدها جزو خود تصویر ثابت برگه باشند، تصمیم شما لازم است.
- این فیلدهای ماکاپ منبع داده ندارند و اضافه نشده‌اند: «شماره پیوست»، «فصل سفارش»، «وضعیت WBS02»، «جنس آستر» و … برای هر کدام باید روشن کنید از کجا بیاید یا حذف شود.
