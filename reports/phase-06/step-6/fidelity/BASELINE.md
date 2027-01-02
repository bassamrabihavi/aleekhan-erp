# UI fidelity baseline (DEC-061) — PHASE_02/03/04 pages

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `c0fb9f41f366` · 2026-12-23 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/api/phase06/bodies.py, backend/platform_core/api/phase06/import_views.py, backend/platform_core/api/phase06/stock_views.py, backend/platform_core/api/phase06/urls.py, backend/platform_core/api/views.py, backend/platform_core/engine/events.py, backend/platform_core/integration/dispatcher.py, backend/platform_core/integration/phase06_import.py, backend/platform_core/models.py, backend/platform_core/tests/golden/event_catalogue.golden.json, backend/platform_core/tests/test_api_phase03_contract.py, backend/platform_core/tests/test_api_phase04_contract.py, backend/platform_core/tests/test_api_phase05_contract.py, backend/platform_core/tests/test_api_phase06_contract.py, backend/platform_core/tests/test_phase03_integration_jobs.py, backend/platform_core/tests/test_phase03_migrations.py, backend/platform_core/tests/test_phase04_migrations.py, backend/platform_core/tests/test_phase05_migrations.py, backend/platform_core/tests/test_phase06_matrix.py, backend/platform_core/tests/test_phase06_migrations.py, docs/api/openapi-draft.yaml, docs/integration/EVENT_CATALOGUE.md, frontend/src/pages/StockPage.tsx, frontend/src/phase06.paging.test.tsx).
Environment: node v24.22.3, browser 158.0.8127.88, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 49 موجودی، شمارش دوره‌ای و مرجوعی مواد | 97.6% | 95.4% | 96.0% | 95.6% | 95.4% | yes |

## Page 49 — موجودی، شمارش دوره‌ای و مرجوعی مواد

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.8% | 100.0% |
| 1180 | 95.4% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 78.6% | 100.0% |
| 768 | 96.0% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 84.6% | 100.0% |
| 390 | 95.6% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 80.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.63 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.84 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| stock (موجودی فیزیکی با مکان و کیفیت) | ok | 0.89 |  |
| counts (شمارش، بازگشت و Remnant چرم) | ok | 0.89 |  |
| flow (گردش رزرو و مکان انبار) | ok | 0.64 | 1180: misplaced, 768: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.24 · stock: form ok; ssim 0.20 · counts: form ok; ssim 0.45
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.48 · kpis: form ok; ssim 0.27 · stock: form ok; ssim 0.18 · counts: form ok; ssim 0.21
- 768: kpis: form ok; ssim 0.38 · stock: form ok; ssim 0.27 · counts: form ok; ssim 0.25 · flow: form ok; ssim 0.57
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.40 · stock: form ok; ssim 0.56 · counts: form ok; ssim 0.22 · flow: form ok; ssim 0.07

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

