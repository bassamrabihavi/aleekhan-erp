# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (5 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `d20327b6d056` · 2026-12-28 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/api/phase07/serializers.py, backend/platform_core/api/phase07/shift_views.py, backend/platform_core/api/phase07/urls.py, backend/platform_core/engine/events.py, backend/platform_core/migrations/0700_phase07_schema.py, backend/platform_core/migrations/0701_phase07_db_guards.py, backend/platform_core/production/downtimes.py, backend/platform_core/production/machines.py, backend/platform_core/production/models.py, backend/platform_core/production/performance.py, backend/platform_core/production/policy.py, backend/platform_core/production/refusals.py, backend/platform_core/tests/golden/event_catalogue.golden.json, backend/platform_core/tests/golden/phase07_refusals.golden.json, backend/platform_core/tests/test_api_contract_planned_phase07.py, backend/platform_core/tests/test_api_phase07_shifts.py, backend/platform_core/tests/test_phase07_engine_pure.py, backend/platform_core/tests/test_phase07_floor_races.py, backend/platform_core/tests/test_phase07_late_stops.py, docs/api/planned/phase-07.yaml, docs/db/PHASE_07_ERD.md, docs/discovery/PHASE_07_DISCOVERY.md, docs/integration/EVENT_CATALOGUE.md, frontend/e2e/phase07-latestop.spec.ts, frontend/src/api/phase07.ts, frontend/src/lib/labels07.ts, frontend/src/lib/queries07.ts, frontend/src/pages/ProductionLinesPage.tsx, frontend/src/pages/ShiftSupervisorPage.tsx, frontend/src/phase07.latestop.test.tsx, frontend/src/styles/phase07.css).
Environment: node v22.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 51 نگهداری ماشین‌ها و کالیبراسیون | 97.0% | 97.9% | 97.8% | 98.2% | 97.0% | yes |
| 22 مدیریت اجرای خطوط تولید (hand spec) | 96.8% | 96.1% | 96.9% | 95.2% | 95.2% | yes |
| 23 ترمینال اپراتور — ثبت سریع عملیات (hand spec) | 96.7% | 96.5% | 96.6% | 95.3% | 95.3% | yes |
| 28 داشبورد سرپرست خط و تحویل شیفت (hand spec) | 96.4% | 95.7% | 96.7% | 95.3% | 95.3% | yes |
| 48 تابلوی زنده عملکرد سالن تولید | 97.6% | 98.1% | 98.4% | 98.4% | 97.6% | yes |

## Page 51 — نگهداری ماشین‌ها و کالیبراسیون

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.4% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.9% | 100.0% |
| 768 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.0% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.2% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-53781CA2»`
Extra sections below all mockup regions at 1180 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-53781CA2»`
Extra sections below all mockup regions at 768 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-53781CA2»`
Extra sections below all mockup regions at 390 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-53781CA2»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.70 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.81 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.82 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| machines (ماشین‌آلات و وضعیت عملیات) | ok | 0.94 |  |
| maintenance (تعمیرات، قطعات و آموزش) | ok | 0.94 |  |
| service-flow (گردش سرویس) | ok | 0.61 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.49 · topbar-date: form ok; ssim 0.15 · kpis: form ok; ssim 0.30 · machines: form ok; ssim -0.28 · maintenance: form ok; ssim 0.50 · service-flow: form ok; ssim 0.21
- 1180: topbar: form ok; ssim 0.53 · page-header: form ok; ssim 0.59 · kpis: form ok; ssim 0.34 · machines: form ok; ssim -0.19 · maintenance: form ok; ssim 0.52 · service-flow: form ok; ssim 0.36
- 768: kpis: form ok; ssim 0.52 · machines: form ok; ssim 0.10 · maintenance: form ok; ssim -0.09 · service-flow: form ok; ssim 0.46
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.48 · machines: form ok; ssim 0.06 · maintenance: form ok; ssim 0.49 · service-flow: form ok; ssim 0.31

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 22 — مدیریت اجرای خطوط تولید

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.7% | 100.0% |
| 1180 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.0% | 100.0% |
| 768 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.9% | 100.0% |
| 390 | 95.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.1% | 100.0% |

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
| page-chips (نوار صفحات ۲۱ تا ۲۸) | ok | 0.97 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.99 |  |
| flow (چرخه و جریان عملیاتی) | ok | 0.98 |  |
| table (خط‌ها و عملیات جاری) | ok | 0.94 |  |
| resources (بار منابع مشترک) | ok | 0.97 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.87 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.79 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.79 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.08 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.59 · kpis: form ok; ssim 0.35 · table: form ok; ssim 0.37 · resources: form ok; ssim 0.52 · tasks: form ok; ssim 0.35
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.18 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.07 · topbar-user: form ok; ssim 0.44 · page-header: form ok; ssim 0.35 · header-actions: form ok; ssim 0.34 · kpis: form ok; ssim 0.33 · table: form ok; ssim 0.26 · resources: form ok; ssim 0.46 · tasks: form ok; ssim 0.20 · rules: form ok; ssim 0.55
- 768: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.56 · header-actions: form ok; ssim 0.51 · page-chips: form ok; ssim 0.57 · kpis: form ok; ssim 0.11 · flow: form ok; ssim 0.59 · table: form ok; ssim 0.26 · resources: form ok; ssim 0.56 · tasks: form ok; ssim 0.33
- 390: topbar: form ok; ssim 0.27 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.30 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim 0.19 · flow: form ok; ssim 0.37 · table: form ok; ssim 0.21 · resources: form ok; ssim 0.52 · tasks: form ok; ssim 0.12 · rules: form ok; ssim 0.15

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 23 — ترمینال اپراتور — ثبت سریع عملیات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.6% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.0% | 100.0% |
| 768 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.3% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.7% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.09 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.08 · topbar-user: form ok; ssim 0.48 · page-header: form ok; ssim 0.35 · header-actions: form ok; ssim 0.39 · kpis: form ok; ssim 0.22 · table: form ok; ssim 0.58 · work: form ok; ssim 0.45 · alerts: form ok; ssim 0.48
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.14 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.06 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.51 · header-actions: form ok; ssim 0.58 · kpis: form ok; ssim 0.20 · flow: form ok; ssim 0.56 · table: form ok; ssim 0.44 · work: form ok; ssim 0.41 · alerts: form ok; ssim 0.38 · rules: form ok; ssim 0.40
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.40 · header-actions: form ok; ssim 0.51 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.22 · flow: form ok; ssim 0.30 · table: form ok; ssim 0.30 · work: form ok; ssim 0.46 · rules: form ok; ssim 0.58
- 390: topbar: form ok; ssim 0.24 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.44 · page-chips: form ok; ssim 0.56 · kpis: form ok; ssim 0.10 · flow: form ok; ssim 0.17 · table: form ok; ssim 0.01 · work: form ok; ssim 0.45 · tasks: form ok; ssim 0.48 · rules: form ok; ssim 0.14

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 28 — داشبورد سرپرست خط و تحویل شیفت

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.4% | 100.0% |
| 1180 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.2% | 100.0% |
| 768 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.3% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.2% | 100.0% |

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
| page-chips (نوار صفحات ۲۱ تا ۲۸) | ok | 0.97 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.99 |  |
| flow (چرخه و جریان عملیاتی) | ok | 0.98 |  |
| table (عملکرد و وضعیت اپراتورهای شیفت) | ok | 0.94 |  |
| oversight (نظارت بر شیفت) | ok | 0.94 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.76 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.78 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.78 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.47 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.09 · topbar-user: form ok; ssim 0.48 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.56 · kpis: form ok; ssim 0.31 · table: form ok; ssim 0.27 · oversight: form ok; ssim 0.49 · alerts: form ok; ssim 0.46 · tasks: form ok; ssim 0.39 · rules: form ok; ssim 0.59
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.17 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.06 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.45 · header-actions: form ok; ssim 0.41 · kpis: form ok; ssim 0.29 · table: form ok; ssim 0.19 · oversight: form ok; ssim 0.38 · alerts: form ok; ssim 0.34 · tasks: form ok; ssim 0.24 · rules: form ok; ssim 0.44
- 768: topbar: form ok; ssim 0.35 · topbar-search: form ok; ssim 0.13 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.52 · page-chips: form ok; ssim 0.39 · kpis: form ok; ssim 0.20 · flow: form ok; ssim 0.57 · table: form ok; ssim 0.19 · oversight: form ok; ssim 0.54 · tasks: form ok; ssim 0.38 · rules: form ok; ssim 0.56
- 390: topbar: form ok; ssim 0.29 · topbar-search: form ok; ssim 0.13 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.33 · page-chips: form ok; ssim 0.51 · kpis: form ok; ssim 0.32 · flow: form ok; ssim 0.35 · table: form ok; ssim -0.00 · oversight: form ok; ssim 0.50 · tasks: form ok; ssim 0.20 · rules: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 48 — تابلوی زنده عملکرد سالن تولید

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.2% | 100.0% |
| 1180 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.3% | 100.0% |
| 768 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.1% | 100.0% |
| 390 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.3% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| wall (تابلوی خوانا از فاصله دور) | ok | 0.95 |  |
| hall-alerts (هشدارهای مهم سالن) | ok | 0.72 |  |
| public-data (داده مجاز برای نمایشگر عمومی) | ok | 0.72 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.51 · topbar-date: form ok; ssim 0.15 · kpis: form ok; ssim 0.11 · wall: form ok; ssim 0.14 · hall-alerts: form ok; ssim 0.53
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.10 · wall: form ok; ssim 0.11 · hall-alerts: form ok; ssim 0.52
- 768: kpis: form ok; ssim 0.12 · wall: form ok; ssim 0.13
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.56 · kpis: form ok; ssim 0.19 · wall: form ok; ssim 0.37 · hall-alerts: form ok; ssim 0.34

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

