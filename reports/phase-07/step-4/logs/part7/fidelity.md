# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (1 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `f5a75025a5ad` · 2026-12-25 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/migrations/0700_phase07_schema.py, backend/platform_core/production/boards.py, backend/platform_core/production/floor.py, backend/platform_core/production/policy.py, backend/platform_core/production/refusals.py, backend/platform_core/production/shifts.py, backend/platform_core/tests/golden/phase07_refusals.golden.json, backend/platform_core/tests/test_api_contract_planned_phase07.py, backend/platform_core/tests/test_api_phase07_floor.py, backend/platform_core/tests/test_phase07_engine_pure.py, backend/platform_core/tests/test_phase07_migrations.py, docs/api/planned/phase-07.yaml, docs/discovery/PHASE_07_DISCOVERY.md, frontend/e2e/phase07-terminal.spec.ts, frontend/src/lib/labels07.ts, frontend/src/pages/OperatorTerminalPage.tsx, frontend/src/phase07.test.tsx).
Environment: node v22.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 23 ترمینال اپراتور — ثبت سریع عملیات (hand spec) | 96.7% | 96.5% | 96.6% | 95.3% | 95.3% | yes |

## Page 23 — ترمینال اپراتور — ثبت سریع عملیات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.9% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.1% | 100.0% |
| 768 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.5% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.6% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.98 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.98 |  |
| page-chips (نوار صفحات ۲۱ تا ۲۸) | ok | 0.95 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.98 |  |
| flow (چرخه و جریان عملیاتی) | ok | 0.98 |  |
| table (ریز ثبت‌های اخیر اپراتور) | ok | 0.95 |  |
| work (کار فعلی اپراتور) | ok | 0.96 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.80 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.79 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.80 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.09 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.09 · topbar-user: form ok; ssim 0.48 · page-header: form ok; ssim 0.35 · header-actions: form ok; ssim 0.39 · kpis: form ok; ssim 0.22 · table: form ok; ssim 0.59 · work: form ok; ssim 0.45 · alerts: form ok; ssim 0.48
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.14 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.04 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.51 · header-actions: form ok; ssim 0.58 · kpis: form ok; ssim 0.20 · flow: form ok; ssim 0.56 · table: form ok; ssim 0.45 · work: form ok; ssim 0.41 · alerts: form ok; ssim 0.38 · rules: form ok; ssim 0.40
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.40 · header-actions: form ok; ssim 0.51 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.22 · flow: form ok; ssim 0.30 · table: form ok; ssim 0.31 · work: form ok; ssim 0.46 · rules: form ok; ssim 0.58
- 390: topbar: form ok; ssim 0.24 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.44 · page-chips: form ok; ssim 0.56 · kpis: form ok; ssim 0.10 · flow: form ok; ssim 0.17 · table: form ok; ssim -0.01 · work: form ok; ssim 0.45 · tasks: form ok; ssim 0.49 · rules: form ok; ssim 0.14

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

