# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (6 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `6fa6ee29ac13` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/api/phase07/common.py, backend/platform_core/api/phase07/serializers.py, backend/platform_core/api/phase07/shift_views.py, backend/platform_core/production/boards.py, backend/platform_core/production/closed_keys.py, backend/platform_core/production/floor.py, backend/platform_core/production/policy.py, backend/platform_core/production/shiftread.py, backend/platform_core/tests/test_api_phase07_closed_keys.py, backend/platform_core/tests/test_api_phase07_contract.py, backend/platform_core/tests/test_api_phase07_shifts.py, docs/api/planned/phase-07.yaml, docs/discovery/PHASE_07_DISCOVERY.md, frontend/e2e/phase07-hall.spec.ts, frontend/e2e/phase07-helpers.ts, frontend/e2e/phase07-maint.spec.ts, frontend/e2e/phase07-supervisor.spec.ts, frontend/e2e/phase07-writes.spec.ts, frontend/src/api/phase07.ts, frontend/src/lib/labels07.ts, frontend/src/lib/queries07.ts, frontend/src/lib/useIntent.ts, frontend/src/lib/useSaver.ts, frontend/src/pages/MachinesPage.tsx, frontend/src/pages/OperatorTerminalPage.tsx, frontend/src/pages/ShiftSupervisorPage.tsx, frontend/src/pages/maintenanceInstruments.tsx, frontend/src/pages/maintenanceOrders.tsx, frontend/src/phase07.test.tsx, frontend/src/styles/phase07.css).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 03 اتاق کنترل برنامه‌ریزی | 97.1% | 96.8% | 96.4% | 96.3% | 96.3% | yes |
| 51 نگهداری ماشین‌ها و کالیبراسیون | 97.0% | 97.9% | 97.8% | 98.4% | 97.0% | yes |
| 22 مدیریت اجرای خطوط تولید (hand spec) | 96.7% | 95.8% | 96.7% | 95.2% | 95.2% | yes |
| 23 ترمینال اپراتور — ثبت سریع عملیات (hand spec) | 96.7% | 96.5% | 96.6% | 95.3% | 95.3% | yes |
| 28 داشبورد سرپرست خط و تحویل شیفت (hand spec) | 96.5% | 95.7% | 96.7% | 95.3% | 95.3% | yes |
| 48 تابلوی زنده عملکرد سالن تولید | 97.3% | 93.0% | 93.6% | 93.4% | 93.0% | no |

## Page 03 — اتاق کنترل برنامه‌ریزی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.7% | 100.0% |
| 1180 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.1% | 100.0% |
| 768 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.5% | 100.0% |
| 390 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.0% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.94 |  |
| topbar (نوار بالا) | ok | 1.00 |  |
| topbar-search (جستجوی سراسری) | ok | 0.95 |  |
| topbar-date (تاریخ امروز) | ok | 0.93 |  |
| topbar-user (کاربر) | ok | 0.96 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.95 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.90 |  |
| filters (نوار بازه و فیلترها) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| gantt (برنامه زمان‌بندی خطوط و ایستگاه‌ها (Gantt)) | ok | 0.88 |  |
| line-load (بار و ظرفیت خطوط) | ok | 0.79 |  |
| bottlenecks (گلوگاه‌ها و محدودیت‌ها) | ok | 0.80 |  |
| risk-serials (سریال‌های در معرض خطر) | ok | 0.80 |  |
| decisions (تصمیم‌های لازم) | ok | 0.90 |  |
| commitments (وضعیت تعهدها) | ok | 0.73 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.46 · gantt: form ok; ssim 0.33 · line-load: form ok; ssim 0.33 · bottlenecks: form ok; ssim 0.50 · risk-serials: form ok; ssim 0.35 · decisions: form ok; ssim 0.23 · commitments: form ok; ssim 0.42
- 1180: side-menu: form ok; ssim 0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.54 · gantt: form ok; ssim 0.41 · line-load: form ok; ssim 0.18 · bottlenecks: form ok; ssim 0.42 · risk-serials: form ok; ssim 0.24 · decisions: form ok; ssim 0.20 · commitments: form ok; ssim 0.39
- 768: side-menu: form ok; ssim -0.00 · topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.33 · gantt: form ok; ssim 0.43 · line-load: form ok; ssim 0.20 · bottlenecks: form ok; ssim 0.39 · risk-serials: form ok; ssim 0.20 · decisions: form ok; ssim 0.17 · commitments: form ok; ssim 0.51
- 390: topbar: form ok; ssim 0.55 · menu-toggle: form ok; ssim 0.44 · filters: form ok; ssim 0.35 · kpis: form ok; ssim 0.28 · gantt: form ok; ssim 0.21 · line-load: form ok; ssim 0.33 · bottlenecks: form ok; ssim 0.47 · risk-serials: form ok; ssim -0.04 · decisions: form ok; ssim 0.16 · commitments: form ok; ssim 0.55

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (8/8 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 51 — نگهداری ماشین‌ها و کالیبراسیون

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.0% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.9% | 100.0% |
| 768 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.5% | 100.0% |
| 390 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.7% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2D1047C6»`
Extra sections below all mockup regions at 1180 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2D1047C6»`
Extra sections below all mockup regions at 768 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2D1047C6»`
Extra sections below all mockup regions at 390 (free): `section.panel[orders-panel] «دستورهای تعمیر و سرویس»`, `section.panel[instruments-panel] «ابزارهای اندازه‌گیری و کالیبراسیون»`, `section.panel[downtime-panel] «توقف‌های باز ماشین‌ها»`, `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2D1047C6»`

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

- 1440: topbar: form ok; ssim 0.49 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · machines: form ok; ssim -0.09 · maintenance: form ok; ssim 0.50 · service-flow: form ok; ssim 0.21
- 1180: topbar: form ok; ssim 0.53 · page-header: form ok; ssim 0.59 · kpis: form ok; ssim 0.31 · machines: form ok; ssim 0.03 · maintenance: form ok; ssim 0.52 · service-flow: form ok; ssim 0.36
- 768: kpis: form ok; ssim 0.49 · machines: form ok; ssim 0.10 · maintenance: form ok; ssim -0.06 · service-flow: form ok; ssim 0.46
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.45 · machines: form ok; ssim 0.18 · maintenance: form ok; ssim 0.49 · service-flow: form ok; ssim 0.31

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 22 — مدیریت اجرای خطوط تولید

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.5% | 100.0% |
| 1180 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.0% | 100.0% |
| 768 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.5% | 100.0% |
| 390 | 95.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 51.9% | 100.0% |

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
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.84 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.79 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.79 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.12 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.59 · kpis: form ok; ssim 0.35 · table: form ok; ssim 0.31 · resources: form ok; ssim 0.53 · tasks: form ok; ssim 0.35
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.18 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.04 · topbar-user: form ok; ssim 0.44 · page-header: form ok; ssim 0.35 · header-actions: form ok; ssim 0.34 · kpis: form ok; ssim 0.33 · table: form ok; ssim 0.25 · resources: form ok; ssim 0.38 · alerts: form ok; ssim 0.52 · tasks: form ok; ssim 0.16 · rules: form ok; ssim 0.51
- 768: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.56 · header-actions: form ok; ssim 0.51 · page-chips: form ok; ssim 0.57 · kpis: form ok; ssim 0.11 · flow: form ok; ssim 0.59 · table: form ok; ssim 0.19 · resources: form ok; ssim 0.53 · tasks: form ok; ssim 0.31
- 390: topbar: form ok; ssim 0.27 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.30 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim 0.19 · flow: form ok; ssim 0.39 · table: form ok; ssim 0.22 · resources: form ok; ssim 0.52 · tasks: form ok; ssim 0.08 · rules: form ok; ssim 0.16

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 23 — ترمینال اپراتور — ثبت سریع عملیات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.1% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.1% | 100.0% |
| 768 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.4% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.09 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.11 · topbar-user: form ok; ssim 0.48 · page-header: form ok; ssim 0.35 · header-actions: form ok; ssim 0.39 · kpis: form ok; ssim 0.22 · table: form ok; ssim 0.59 · work: form ok; ssim 0.45 · alerts: form ok; ssim 0.48
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.14 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.03 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.51 · header-actions: form ok; ssim 0.58 · kpis: form ok; ssim 0.20 · flow: form ok; ssim 0.56 · table: form ok; ssim 0.45 · work: form ok; ssim 0.41 · alerts: form ok; ssim 0.38 · rules: form ok; ssim 0.40
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.40 · header-actions: form ok; ssim 0.51 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.22 · flow: form ok; ssim 0.30 · table: form ok; ssim 0.30 · work: form ok; ssim 0.46 · rules: form ok; ssim 0.58
- 390: topbar: form ok; ssim 0.24 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.44 · page-chips: form ok; ssim 0.56 · kpis: form ok; ssim 0.10 · flow: form ok; ssim 0.17 · table: form ok; ssim -0.02 · work: form ok; ssim 0.45 · tasks: form ok; ssim 0.49 · rules: form ok; ssim 0.14

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 28 — داشبورد سرپرست خط و تحویل شیفت

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.0% | 100.0% |
| 1180 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.3% | 100.0% |
| 768 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.3% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.5% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.47 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.12 · topbar-user: form ok; ssim 0.48 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.56 · kpis: form ok; ssim 0.31 · table: form ok; ssim 0.29 · oversight: form ok; ssim 0.49 · alerts: form ok; ssim 0.46 · tasks: form ok; ssim 0.39 · rules: form ok; ssim 0.59
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.17 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.04 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.45 · header-actions: form ok; ssim 0.41 · kpis: form ok; ssim 0.29 · table: form ok; ssim 0.20 · oversight: form ok; ssim 0.38 · alerts: form ok; ssim 0.34 · tasks: form ok; ssim 0.24 · rules: form ok; ssim 0.44
- 768: topbar: form ok; ssim 0.35 · topbar-search: form ok; ssim 0.13 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.52 · page-chips: form ok; ssim 0.39 · kpis: form ok; ssim 0.20 · flow: form ok; ssim 0.57 · table: form ok; ssim 0.19 · oversight: form ok; ssim 0.54 · tasks: form ok; ssim 0.38 · rules: form ok; ssim 0.56
- 390: topbar: form ok; ssim 0.29 · topbar-search: form ok; ssim 0.13 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.33 · page-chips: form ok; ssim 0.51 · kpis: form ok; ssim 0.32 · flow: form ok; ssim 0.35 · table: form ok; ssim 0.03 · oversight: form ok; ssim 0.50 · tasks: form ok; ssim 0.19 · rules: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 48 — تابلوی زنده عملکرد سالن تولید

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.3% | 100.0% |
| 1180 | 93.0% | 100.0% | 80.0% | 80.0% | 0 | 100.0% | 79.8% | 100.0% |
| 768 | 93.6% | 100.0% | 80.0% | 80.0% | 0 | 100.0% | 85.6% | 100.0% |
| 390 | 93.4% | 100.0% | 80.0% | 80.0% | 0 | 100.0% | 83.7% | 100.0% |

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
| wall (تابلوی خوانا از فاصله دور) | ok | 0.90 |  |
| hall-alerts (هشدارهای مهم سالن) | ok | 0.56 | 1180: misplaced, 768: misplaced, 390: misplaced |
| public-data (داده مجاز برای نمایشگر عمومی) | ok | 0.56 | 1180: misplaced, 768: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.51 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.11 · wall: form ok; ssim -0.05 · hall-alerts: form ok; ssim 0.52
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.10 · wall: form ok; ssim 0.02 · hall-alerts: form ok; ssim 0.52
- 768: kpis: form ok; ssim 0.12 · wall: form ok; ssim 0.22
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.56 · kpis: form ok; ssim 0.19 · wall: form ok; ssim 0.35 · hall-alerts: form ok; ssim 0.32

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

