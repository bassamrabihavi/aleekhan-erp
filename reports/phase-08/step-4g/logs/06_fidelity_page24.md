# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (1 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `39896d35084b` · 2027-01-02 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/migrations/0809_phase08_count_raises_released_lot.py, backend/platform_core/tests/test_phase08_count_raises_lot.py, docs/discovery/PHASE_08_INTEGRATION_NOTES.md, frontend/e2e/phase06.spec.ts, frontend/src/components/ActionError.tsx, frontend/src/components/Form.tsx, frontend/src/pages/MaterialQaPage.tsx, frontend/src/pages/lotInspection.tsx, frontend/src/pages/phase06Shared.tsx, frontend/src/phase06.wiring.test.tsx).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 24 تضمین کیفیت مواد و قرنطینه (QA) (hand spec) | 96.2% | 95.8% | 96.3% | 95.4% | 95.4% | yes |

## Page 24 — تضمین کیفیت مواد و قرنطینه (QA)

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.3% | 100.0% |
| 1180 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.7% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.7% | 100.0% |
| 390 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.85 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.72 |  |
| page-chips (نوار صفحات ۲۱ تا ۲۸) | ok | 0.93 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.82 |  |
| flow (چرخه و جریان عملیاتی) | ok | 0.88 |  |
| table (بازرسی محموله‌ها) | ok | 0.90 |  |
| standard (استاندارد بازرسی) | ok | 0.93 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.88 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.85 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.85 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.10 · topbar-search: form ok; ssim -0.07 · topbar-date: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.26 · table: form ok; ssim 0.12 · standard: form ok; ssim 0.31 · alerts: form ok; ssim 0.44 · tasks: form ok; ssim 0.53
- 1180: side-menu: form ok; ssim 0.43 · topbar: form ok; ssim 0.13 · topbar-search: form ok; ssim 0.05 · topbar-date: form ok; ssim 0.02 · topbar-user: form ok; ssim 0.44 · header-actions: form ok; ssim 0.48 · kpis: form ok; ssim 0.24 · table: form ok; ssim 0.01 · standard: form ok; ssim 0.22 · alerts: form ok; ssim 0.43 · tasks: form ok; ssim 0.36 · rules: form ok; ssim 0.58
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.08 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.40 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim -0.01 · table: form ok; ssim 0.19 · standard: form ok; ssim 0.49 · alerts: form ok; ssim 0.33 · tasks: form ok; ssim 0.50
- 390: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim 0.07 · topbar-user: form ok; ssim 0.45 · page-chips: form ok; ssim 0.41 · kpis: form ok; ssim 0.02 · flow: form ok; ssim 0.54 · table: form ok; ssim 0.08 · standard: form ok; ssim 0.35 · alerts: form ok; ssim 0.29 · tasks: form ok; ssim 0.21 · rules: form ok; ssim 0.28

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

