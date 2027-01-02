# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06/11 pages (2 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `f7e5d8e128a9` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/api/phase11/layout_views.py, backend/platform_core/api/phase11/urls.py, backend/platform_core/devtools/phase11_factories.py, backend/platform_core/engine/events.py, backend/platform_core/engine/rules.py, backend/platform_core/params/fields.py, backend/platform_core/params/layout_models.py, backend/platform_core/params/layouts.py, backend/platform_core/rules/common.py, backend/platform_core/rules/gates.py, backend/platform_core/rules/lifecycle.py, backend/platform_core/rules/p11common.py, backend/platform_core/rules/registry.py, backend/platform_core/tests/golden/event_catalogue.golden.json, backend/platform_core/tests/phase11_world.py, backend/platform_core/tests/test_api_contract_planned_phase11.py, backend/platform_core/tests/test_api_phase06_contract.py, backend/platform_core/tests/test_api_phase11_contract.py, backend/platform_core/tests/test_api_phase11_flows.py, backend/platform_core/tests/test_engine_rules_state.py, backend/platform_core/tests/test_phase03_migrations.py, backend/platform_core/tests/test_phase04_migrations.py, backend/platform_core/tests/test_phase05_migrations.py, backend/platform_core/tests/test_phase06_matrix.py, backend/platform_core/tests/test_phase06_migrations.py, backend/platform_core/tests/test_phase11_db_races.py, backend/platform_core/tests/test_phase11_engine_races.py, backend/platform_core/tests/test_phase11_events.py, backend/platform_core/tests/test_phase11_fields.py, backend/platform_core/tests/test_phase11_migrations.py, backend/platform_core/tests/test_phase11_review_r1.py, backend/platform_core/tests/test_phase11_rules.py, backend/platform_core/tests/test_phase11_schema.py, docs/api/planned/phase-11.yaml, frontend/e2e/phase11-helpers.ts, frontend/e2e/phase11-seed.ts, frontend/e2e/phase11.spec.ts, frontend/e2e/phase11b.spec.ts, frontend/src/api/phase11.ts, frontend/src/lib/labels11.ts, frontend/src/pages/DynamicFields.tsx, frontend/src/pages/LayoutHistory.tsx, frontend/src/pages/RuleDossier.tsx, frontend/src/pages/RulesPage.tsx, frontend/src/pages/phase11Shared.tsx, frontend/src/phase11.test.tsx, frontend/src/phase11b.test.tsx, ops/db/grants.sql, ops/db/roles_check.sh).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 42 مدیریت پارامترها و چیدمان صفحه‌ها | 96.6% | 97.2% | 98.1% | 96.1% | 96.1% | yes |
| 47 داده‌های پایه و موتور قوانین | 98.2% | 96.1% | 96.4% | 96.5% | 96.1% | yes |

## Page 42 — مدیریت پارامترها و چیدمان صفحه‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 96.9% | 72.6% | 100.0% |
| 1180 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 96.9% | 78.5% | 100.0% |
| 768 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 96.9% | 87.1% | 100.0% |
| 390 | 96.1% | 100.0% | 90.0% | 90.0% | 0 | 96.9% | 92.5% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`
Extra sections below all mockup regions at 1180 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`
Extra sections below all mockup regions at 768 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`
Extra sections below all mockup regions at 390 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.67 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.73 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| designer (طراح فیلد و Zone نمایشی) | ok | 0.90 |  |
| preview (پیش‌نمایش فرم و قواعد انتشار) | ok | 0.90 |  |
| config-control (کنترل پیکربندی و دسترسی) | ok | 0.82 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.45 · topbar-date: form ok; ssim 0.13 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.18 · preview: icons 0 (mockup 1; need 1+); ssim 0.51 · config-control: form ok; ssim -0.11
- 1180: topbar: form ok; ssim 0.50 · kpis: form ok; ssim 0.18 · preview: icons 0 (mockup 1; need 1+); ssim 0.43 · config-control: form ok; ssim -0.01
- 768: topbar-search: form ok; ssim 0.59 · page-header: form ok; ssim 0.45 · kpis: form ok; ssim 0.31 · preview: icons 0 (mockup 1; need 1+); ssim 0.56 · config-control: form ok; ssim 0.31
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.57 · kpis: form ok; ssim 0.34 · designer: form ok; ssim 0.55 · preview: icons 0 (mockup 1; need 1+); ssim 0.59 · config-control: form ok; ssim 0.50

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 47 — داده‌های پایه و موتور قوانین

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.7% | 100.0% |
| 1180 | 96.1% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 86.0% | 100.0% |
| 768 | 96.4% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 88.8% | 100.0% |
| 390 | 96.5% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 89.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.73 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.82 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.82 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| rules (فهرست قوانین نسخه‌دار) | ok | 0.82 |  |
| master-data (داده‌های پایه و صحت کدها) | ok | 0.82 |  |
| config-gate (گیت تغییر پیکربندی) | ok | 0.51 | 1180: misplaced, 768: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.26 · master-data: form ok; ssim 0.28
- 1180: topbar: form ok; ssim 0.58 · kpis: form ok; ssim 0.24 · master-data: form ok; ssim 0.14
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.47 · master-data: form ok; ssim 0.07
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · master-data: form ok; ssim 0.40 · config-gate: form ok; ssim 0.41

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

