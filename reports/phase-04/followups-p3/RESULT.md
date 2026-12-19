# PHASE_04 fidelity rework: P3 follow-ups of Re-review R2 (REV-0811..REV-0813, page 33 overflow)

Base: `cffa13b` (branch claude/project-thread-gezt1z). Not committed by the implementer. No backend, migration,
handoff, control, fidelity harness, threshold or spec change.

## Fixes
- **REV-0811** `frontend/src/pages/ProductionSheetPage.tsx` `Val`: the measuring effect now has `[]` deps. It creates
  one ResizeObserver (box size) and one MutationObserver (late-loading content: the context values arrive after the
  first render), both disconnected in the cleanup. `open` is read through a ref, which is updated in a separate
  `[open]` effect. That effect also re-measures when a value is closed.
- **REV-0812** «تعداد برش‌خورده» no longer carries «(فعلی)». It shows the honest placeholder
  «نامشخص (ثبت برش، فاز ۵)» (muted, `data-testid="sheet-cut-qty"`). The live group now has 4 markers.
- **REV-0813** The order version image (`commercial/orders.py` `order_image`) holds `brand_id` only, with no name, so the
  backend snapshot is unchanged. `sheetContext.tsx` now returns `brandNameLive`, which is true only when a brand
  name was resolved from the current brand list. The print head wraps that name in `<Live>` («(فعلی)»). Placeholders
  («ثبت نشده», «بدون مجوز», «یافت نشد», «دریافت نشد») get no marker. The head caption now reads
  «تاریخ و شناسه برند از نسخه N سفارش».
- **Page 33 overflow** (`#/changes`, 390): the cause was `.panel__head--wrap .field .input { width: 150px }`. Two
  row-direction filter fields (label + fixed 150 px select) in a `nowrap` `.filters--compact` came to 379 px and
  started 11.2 px left of the viewport (measured: documentElement scrollWidth 401 vs clientWidth 390). The fix is in
  `frontend/src/styles/pages.css`, `@media (max-width: 600px)`. There the selects flex (`flex: 1 1 0; width: auto;
  min-width: 0`) and the filter row is capped at 100%. After the fix: scrollWidth 390 = clientWidth 390, and 768 is unchanged.

## Tests added or adjusted
- vitest `src/phase04.rework.test.tsx`:
  - REV-0805 page test: the brand cell has «(فعلی)», the order-date cell has none, and the caption text is the new
    one. The live group has 4 markers, and the cut-quantity field shows «نامشخص» without a marker.
  - New «REV-0811: one ResizeObserver and one MutationObserver per value, created once». The test counts the
    observer constructions, checks that live observers equal the number of values, and checks that open/close
    re-renders create none.
  - Context tests: `brandNameLive` is true for a resolved name and false for «بدون مجوز», «یافت نشد» and «ثبت نشده».
  - I checked that the tests can catch a regression: with the old `ProductionSheetPage.tsx`, the REV-0805 page test
    and the REV-0811 test both fail (2 failed / 12 passed). With the fix, 14/14 pass.
- E2E `e2e/phase04.spec.ts`: 4 live markers in the order card, the cut quantity is «نامشخص», and the brand cell's
  marker count matches whether a name is shown. The caption text is updated.
- E2E `e2e/phase02.spec.ts` page 33 test: `#/changes` at 390 has `scrollWidth - clientWidth <= 0`.

## Runs (logs/ are redacted with tools/redact_paths.py)
| Command | Result | Log |
|---|---|---|
| `npm run lint` | exit 0 | logs/lint.log |
| `npm run typecheck` | exit 0 | logs/typecheck.log |
| `npm test` (vitest) | 13 files, 159 passed | logs/vitest.log |
| `npm run e2e` (E2E_DB=aleekhan_p3_e2e1) | 47 passed (5.4m), backend-down 1 passed, both rc=0 | logs/e2e-run1.log |
| `npm run fidelity` (E2E_DB=aleekhan_p3_fid1, FIDELITY_OUT=/tmp/fid-p3) | rc=0, 2 passed (7.9m), 72/72 cells >= 95 | logs/fidelity.log, logs/fidelity-BASELINE.md |

Fidelity: the lowest cells are 16@768 95.05, 05@390 95.16, 13@390 95.35, 12@390 95.37, 14@390 95.37. Page 33 scored
97.99 / 95.74 / 98.78 / 98.27 (run5: 97.96 / 95.74 / 98.78 / 98.22). Page 05 scored 96.53 / 96.57 / 95.97 / 95.16
(run5: 96.53 / 96.60 / 95.99 / 95.16). The baseline records the tree as "modified" because the run was made before any commit.

The page 33 overflow was diagnosed with a temporary Playwright probe (a spec file under `frontend/e2e/`, run once against a throwaway DB). It was deleted and is not part of the diff.
