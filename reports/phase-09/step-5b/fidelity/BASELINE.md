# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (2 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `9c9ff91f64c1` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/dispatch/commands.py, backend/platform_core/dispatch/partners.py, backend/platform_core/dispatch/rules.py, backend/platform_core/dispatch/services/returns.py, backend/platform_core/tests/phase08_product_world.py, backend/platform_core/tests/test_api_contract_planned_phase09.py, backend/platform_core/tests/test_phase08_migrations.py, backend/platform_core/tests/test_phase08_product_engine_conservation.py, backend/platform_core/tests/test_phase08_product_races.py, backend/platform_core/tests/test_phase08_product_rework.py, backend/platform_core/tests/test_phase08_product_schema.py, backend/platform_core/tests/test_phase09_delivery_engine.py, backend/platform_core/tests/test_phase09_delivery_engine_races.py, backend/platform_core/tests/test_phase09_engine_pure.py, backend/platform_core/tests/test_phase09_rules_pure.py, docs/api/planned/phase-09.yaml, docs/discovery/PHASE_09_DECISION_INPUTS.md, docs/discovery/PHASE_09_INTEGRATION_NOTES.md, frontend/e2e/fidelity/README.md, frontend/e2e/fidelity/config.ts, frontend/e2e/fidelity/fidelity.spec.ts, frontend/e2e/fidelity/tools/p09_fit_css.py, frontend/e2e/fidelity/tools/p09_hand_specs.py, frontend/e2e/phase09-helpers.ts, frontend/e2e/phase09-reasons.vitest.ts, frontend/e2e/phase09-seed.ts, frontend/e2e/phase09.spec.ts, frontend/src/App.tsx, frontend/src/api/phase09.ts, frontend/src/components/AppShell.tsx, frontend/src/lib/labels09.ts, frontend/src/lib/nav.ts, frontend/src/lib/p9pickers.ts, frontend/src/lib/queries09.ts, frontend/src/pages/DispatchPage.tsx, frontend/src/pages/dispatchDialogs.tsx, frontend/src/pages/phase06Shared.tsx, frontend/src/phase09.test.tsx, frontend/src/styles/phase09-fit.css, frontend/src/styles/phase09.css).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 26 انبار محصول نهایی و تحویل از پروژه (hand spec) | 97.1% | 96.4% | 96.7% | 95.6% | 95.6% | yes |
| 27 ارسال، حواله و تحویل مشتری (hand spec) | 96.3% | 95.6% | 96.0% | 95.2% | 95.2% | yes |

## Page 26 — انبار محصول نهایی و تحویل از پروژه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 99.4% | 100.0% | 100.0% | 0 | 100.0% | 72.5% | 100.0% |
| 1180 | 96.4% | 99.4% | 100.0% | 100.0% | 0 | 100.0% | 66.0% | 100.0% |
| 768 | 96.7% | 99.4% | 100.0% | 100.0% | 0 | 100.0% | 68.8% | 100.0% |
| 390 | 95.6% | 99.4% | 100.0% | 100.0% | 0 | 100.0% | 57.8% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[store-panel] «انبار محصول»`
Extra sections below all mockup regions at 1180 (free): `section.panel[store-panel] «انبار محصول»`
Extra sections below all mockup regions at 768 (free): `section.panel[store-panel] «انبار محصول»`
Extra sections below all mockup regions at 390 (free): `section.panel[store-panel] «انبار محصول»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.88 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.74 |  |
| page-chips (نوار صفحات ۲۱ تا ۲۸) | ok | 0.93 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.85 |  |
| flow (چرخه و جریان عملیاتی) | ok | 0.90 |  |
| table (رسیدها و موجودی محصول نهایی) | incomplete | 0.91 | «افزودن نمونه» |
| matching (تطبیق فیزیکی و اسنادی) | ok | 0.94 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.90 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.85 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.85 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.09 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.10 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.55 · header-actions: form ok; ssim 0.57 · flow: form ok; ssim 0.25 · table: form ok; ssim 0.53 · matching: form ok; ssim 0.50 · tasks: form ok; ssim 0.51
- 1180: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.06 · topbar-user: form ok; ssim 0.43 · header-actions: form ok; ssim 0.44 · page-chips: form ok; ssim 0.55 · flow: form ok; ssim 0.27 · table: form ok; ssim 0.47 · matching: form ok; ssim 0.44 · alerts: form ok; ssim 0.55 · tasks: form ok; ssim 0.39 · rules: form ok; ssim 0.41
- 768: topbar: form ok; ssim 0.34 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.39 · header-actions: form ok; ssim 0.27 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim -0.08 · flow: form ok; ssim 0.58 · table: form ok; ssim 0.51 · matching: form ok; ssim 0.60 · alerts: form ok; ssim 0.56 · tasks: form ok; ssim 0.48
- 390: topbar: form ok; ssim 0.33 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.45 · header-actions: form ok; ssim 0.54 · page-chips: form ok; ssim 0.30 · kpis: form ok; ssim 0.25 · flow: form ok; ssim 0.35 · table: form ok; ssim -0.32 · matching: form ok; ssim 0.58 · tasks: form ok; ssim 0.19 · rules: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 27 — ارسال، حواله و تحویل مشتری

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.3% | 97.9% | 100.0% | 100.0% | 0 | 100.0% | 69.1% | 100.0% |
| 1180 | 95.6% | 97.9% | 100.0% | 100.0% | 0 | 100.0% | 62.1% | 100.0% |
| 768 | 96.0% | 97.8% | 100.0% | 100.0% | 0 | 100.0% | 67.0% | 100.0% |
| 390 | 95.2% | 97.8% | 100.0% | 100.0% | 0 | 100.0% | 59.1% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `div.p6qa__bottom «حواله‌های فروش راهکاران»`, `section.panel[commitments-panel] «تعهدهای باز»`
Extra sections below all mockup regions at 1180 (free): `div.p6qa__bottom «حواله‌های فروش راهکاران»`, `section.panel[commitments-panel] «تعهدهای باز»`
Extra sections below all mockup regions at 768 (free): `div.p6qa__bottom «حواله‌های فروش راهکاران»`, `section.panel[commitments-panel] «تعهدهای باز»`
Extra sections below all mockup regions at 390 (free): `div.p6qa__bottom «حواله‌های فروش راهکاران»`, `section.panel[commitments-panel] «تعهدهای باز»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.90 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.73 |  |
| page-chips (نوار صفحات ۲۱ تا ۲۸) | ok | 0.97 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.86 |  |
| flow (چرخه و جریان عملیاتی) | ok | 0.91 |  |
| table (ارسال‌ها و مدارک مرتبط) | incomplete | 0.91 | «افزودن نمونه»، «حواله / فاکتور» |
| precheck (کنترل پیش از خروج) | incomplete | 0.93 | «صدور فاکتور» |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.88 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.89 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.89 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.53 · topbar: form ok; ssim 0.08 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.12 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.49 · flow: form ok; ssim 0.28 · table: form ok; ssim 0.46 · precheck: form ok; ssim 0.28 · alerts: form ok; ssim 0.60 · tasks: form ok; ssim 0.53 · rules: form ok; ssim 0.56
- 1180: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.10 · topbar-search: form ok; ssim 0.11 · topbar-date: form ok; ssim -0.03 · topbar-user: form ok; ssim 0.46 · header-actions: form ok; ssim 0.57 · page-chips: form ok; ssim 0.59 · flow: form ok; ssim 0.25 · table: form ok; ssim 0.40 · precheck: form ok; ssim 0.25 · alerts: form ok; ssim 0.43 · tasks: form ok; ssim 0.38 · rules: form ok; ssim 0.33
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.50 · page-header: form ok; ssim 0.41 · header-actions: form ok; ssim 0.33 · page-chips: form ok; ssim 0.44 · kpis: form ok; ssim -0.06 · flow: form ok; ssim 0.57 · table: form ok; ssim 0.43 · precheck: form ok; ssim 0.48 · alerts: form ok; ssim 0.59 · tasks: form ok; ssim 0.54 · rules: form ok; ssim 0.50
- 390: topbar: form ok; ssim 0.31 · topbar-search: form ok; ssim 0.15 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.56 · header-actions: form ok; ssim 0.56 · page-chips: form ok; ssim 0.36 · kpis: form ok; ssim 0.41 · flow: form ok; ssim 0.44 · table: form ok; ssim -0.06 · precheck: form ok; ssim 0.48 · tasks: form ok; ssim 0.24 · rules: form ok; ssim 0.03

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

