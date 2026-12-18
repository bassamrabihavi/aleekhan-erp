# Fidelity rework (DEC-061 exceptions rejected), result

Harness, THRESHOLD, weights and mockup specs are unchanged. Before = 04.8 run1/run2 (app code identical to f05f3d0). After = run1/ and run2/ in this folder (`npm run fidelity`, all 18 pages x 4 widths, both exit 0). When the two runs differ, both values are shown.

| Page | 1440 before → after | 1180 before → after | 768 before → after | 390 before → after | min after | ≥ 95 everywhere? |
|---|---|---|---|---|---|---|
| 01 | 95.9 → 95.9 | 95.7 → 95.7 | 95.8 → 95.8 | 95.7 → 95.7 | 95.7 | yes |
| 02 | 96.2 → 96.2 | 96.0 → 96.0 | 95.7 → 95.7 / 95.8 | 95.8 / 95.9 → 95.8 / 95.9 | 95.7 | yes |
| 04 | 96.6 → 96.6 | 96.7 → 96.7 | 95.1 → 95.1 | 95.9 → 95.9 | 95.1 | yes |
| 29 | 98.2 → 98.2 | 98.4 → 98.4 | 97.9 → 97.9 | 97.6 → 97.6 | 97.6 | yes |
| 33 | 98.0 → 98.0 | 95.7 → 95.7 | 98.8 → 98.8 | 98.2 → 98.2 | 95.7 | yes |
| 07 | 97.7 → 97.7 | 97.2 → 97.2 | 97.5 → 97.5 | 96.1 → 96.1 | 96.1 | yes |
| 08 | 96.8 → 97.3 | 96.8 → 97.3 | 96.1 / 96.2 → 95.6 | **87.7** → 95.1 / 95.3 | 95.1 | yes |
| 09 | 96.1 → 96.1 | 95.7 → 95.7 | 96.3 → 96.3 | 95.4 → 95.4 | 95.4 | yes |
| 10 | 96.2 → 96.2 | 96.4 / 96.5 → 96.5 | 96.3 → 96.3 | **94.8** → 96.0 | 96.0 | yes |
| 11 | 97.2 → 97.2 | 97.0 → 97.0 | 96.9 → 96.9 | 96.9 → 96.9 | 96.9 | yes |
| 12 | 96.8 → 96.8 | 96.6 → 96.6 | 96.3 → 96.3 | **94.8** → 95.4 | 95.4 | yes |
| 13 | 95.9 → 95.9 | 95.4 → 95.4 | 95.6 → 95.6 | 95.4 → 95.4 | 95.4 | yes |
| 14 | 96.8 → 96.8 | 96.2 → 96.2 | 95.8 → 95.8 | 95.4 → 95.4 | 95.4 | yes |
| 17 | 97.2 → 97.2 | 96.7 → 96.7 | 95.7 → 95.7 | 96.3 → 96.3 | 95.7 | yes |
| 05 | **93.7** → 96.8 | **91.5** → 96.5 | **92.4** → 96.2 | **91.1 / 91.3** → 95.5 | 95.5 | yes |
| 06 | **94.1 / 94.2** → 97.3 / 97.4 | **91.1 / 91.2** → 97.1 | **92.5** → 96.9 | **81.0** → **89.0** | 89.0 | NO |
| 15 | 96.8 → 96.5 | **94.8** → 96.4 | 95.7 / 95.8 → 95.6 | 95.8 → 95.8 | 95.6 | yes |
| 16 | **93.6** → 95.6 | **93.6** → 95.8 | **94.6** → 95.0 | **93.7** → 96.1 | 95.0 | yes |

Result: 71 of 72 cells are >= 95 in both runs. The one failure is 06@390 = 89.0. The mockup listGH table has an inline min-width of 1200px, so every mockup region sits outside the capture at the RTL left origin, structure is null, and the structure sub-score is 0. The ceiling is 0.3*presence + 0.6, about 90.0 even with every field present. Reaching 95 needs a general harness change (crop at the RTL content origin), which needs authorisation. No page-specific change was made.

Thin margins: 16@768 95.0, 08@390 95.1/95.3, 04@768 95.1 (page unchanged).

Estimate with every no-source field present (presence -> 1, run1 sub-scores): 05 97.9 / 97.7 / 97.4 / 96.8; 06 98.2 / 98.0 / 97.9 / 90.0.

Mockup fields with no data source (not added): «شماره پیوست», «فصل سفارش», «وضعیت WBS02», «متریال‌های نمونه» (wording only), listGH «توضیحات تیغه», «لیست قطعات آستر», «جنس آستر», «توضیحات». See the implementer handback for what each needs.

## Harness RTL crop fix

Cause of 06@390 = 89.0: the page-6 mockup's listGH table has an inline `min-width:1200px`, so at 390 the mockup document is 1212 px wide. The harness scrolled an overflowing RTL page to its LEFT origin before measuring and taking a viewport capture (fix of 2026-11-19), so every region of the visible (right) part was measured off-screen: no crop, structure null, structure sub-score 0.

Fix (general, every page / width, mockup and built side through the same `tallShot`): measure at the start scroll position (scrollX 0, where specs were extracted and pages are scored); if the document overflows sideways, capture the whole scroll width (Playwright `fullPage` + clip) and translate every rectangle by the RTL scroll origin (`x + (scrollWidth - clientWidth)` in RTL, `+0` in LTR); clamp a mockup region wider than the screen to the visible viewport in those coordinates. Without overflow the capture, translation (0) and clamp window ([0, width]) are the same as before. Code: `frontend/e2e/fidelity/structure.ts` (`capturePlan`, `clampToView`), `fidelity.spec.ts` (`tallShot`, `mockupCrops`); unit tests in `score.vitest.ts` (synthetic 1200-px RTL document in a 390 viewport + no-overflow RTL/LTR + LTR overflow); method in `README.md` "Structure". THRESHOLD, weights, mockup specs and app code unchanged; no per-page case.

Full-width captures logged in run3 and run4 `run.log` (`fidelity capture: …`), identical in both runs: mockup 04@768 (942 px), mockup 08@768 (915), mockup 08@390 (845), mockup 06@390 (1212), and built page 33 (`#/changes`) @390 (401 px, an 11-px horizontal overflow of the built page, see note below). Every other cell used the unchanged viewport path.

run1/run2 = previous result (above); run3/run4 = this fix (`npm run fidelity`, all 18 pages x 4 widths, both exit 0, `2 passed`). Two values when the runs differ. Flag = mean change > 0.3.

| Page | 1440 run1/2 → run3/4 | 1180 run1/2 → run3/4 | 768 run1/2 → run3/4 | 390 run1/2 → run3/4 | min run3/4 |
|---|---|---|---|---|---|
| 01 | 95.9 → 95.9 | 95.7 → 95.7 | 95.8 → 95.8 | 95.7 → 95.7 | 95.7 |
| 02 | 96.2 → 96.2 | 96.0 → 96.0 | 95.7 / 95.8 → 95.7 | 95.8 / 95.9 → 95.8 | 95.7 |
| 04 | 96.6 → 96.6 | 96.7 → 96.7 | 95.1 → 95.8 **(Δ+0.7)** | 95.9 → 95.9 | 95.8 |
| 29 | 98.2 → 98.2 | 98.4 → 98.4 | 97.9 → 97.9 | 97.6 → 97.6 | 97.6 |
| 33 | 98.0 → 98.0 | 95.7 → 95.7 | 98.8 → 98.8 | 98.2 → 98.2 | 95.7 |
| 07 | 97.7 → 97.7 | 97.2 → 97.2 | 97.5 → 97.5 | 96.1 → 96.1 | 96.1 |
| 08 | 97.3 → 97.3 | 97.3 → 97.3 | 95.6 → 97.2 **(Δ+1.6)** | 95.1 / 95.3 → 96.7 **(Δ+1.5)** | 96.7 |
| 09 | 96.1 → 96.1 | 95.7 → 95.7 | 96.3 → 96.3 | 95.4 → 95.4 | 95.4 |
| 10 | 96.2 → 96.2 | 96.5 → 96.5 | 96.3 → 96.3 | 96.0 → 96.0 | 96.0 |
| 11 | 97.2 → 97.2 | 97.0 → 97.0 | 96.9 → 96.9 | 96.9 → 96.9 | 96.9 |
| 12 | 96.8 → 96.8 | 96.6 → 96.6 | 96.3 → 96.3 | 95.4 → 95.4 | 95.4 |
| 13 | 95.9 → 95.9 | 95.4 → 95.4 | 95.6 → 95.6 | 95.4 → 95.4 | 95.4 |
| 14 | 96.8 → 96.8 | 96.2 → 96.2 | 95.8 → 95.8 | 95.4 → 95.4 | 95.4 |
| 17 | 97.2 → 97.2 | 96.7 → 96.7 | 95.7 → 95.7 | 96.3 → 96.3 | 95.7 |
| 05 | 96.8 → 96.8 | 96.5 → 96.5 | 96.2 → 96.1 | 95.5 → 95.2 / 95.3 | 95.2 |
| 06 | 97.4 / 97.3 → 97.3 / 97.2 | 97.1 → 96.9 | 96.9 → 96.7 / 96.8 | 89.0 → 96.1 **(Δ+7.1)** | 96.1 |
| 15 | 96.5 → 96.5 | 96.4 → 96.4 | 95.6 → 95.6 | 95.8 → 95.8 | 95.6 |
| 16 | 95.6 → 95.6 | 95.8 → 95.8 | 95.0 → 95.0 | 96.1 → 96.1 | 95.0 |

Result: 72 of 72 cells >= 95 in both run3 and run4 (lowest 95.0 at 16@768, unchanged). Flagged changes (> 0.3), all cells whose mockup overflows sideways, i.e. exactly the cells the fix targets: 06@390 +7.1 (structure 0 -> 0.712/0.708), 08@768 +1.6 (structure 0.56 -> 0.72), 08@390 +1.5 (structure 0.51 -> 0.67), 04@768 +0.7 (structure 0.51 -> 0.58). Page 33@390 (built page overflows 11 px) moved 98.19 -> 98.22 (not flagged).

Non-flagged differences on non-overflowing cells (05@390 -0.25, 06@1180 -0.17, 06@768 -0.12, 06@1440 -0.11) are not caused by the harness change: run1/run2 measured the pre-commit working tree, not d8f1656. Control: the OLD harness (HEAD versions of `frontend/e2e/fidelity/*`, temporarily restored) on d8f1656, pages 05/06 (`control-old-harness/`): 05 = 96.79 / 96.53 / 96.14 / 95.24, 06 = 97.28 / 96.89 / 96.68 / 88.97 at 1440 / 1180 / 768 / 390; new harness run3: 05 = 96.78 / 96.53 / 96.14 / 95.25, 06 = 97.28 / 96.90 / 96.68 / 96.09. On the non-overflowing cells the two harnesses agree within 0.13 (run-to-run noise: run1 vs run2 max 0.15, run3 vs run4 max 0.13).

Note (out of scope, app): the built page 33 (`#/changes`) is 401 px wide at a 390 viewport (11-px horizontal overflow on phone).
