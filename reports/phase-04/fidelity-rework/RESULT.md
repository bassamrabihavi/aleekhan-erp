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
