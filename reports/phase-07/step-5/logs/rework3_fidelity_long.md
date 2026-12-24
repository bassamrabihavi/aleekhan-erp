# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (2 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `7c6fbcf076d4` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/phase07-hall.spec.ts, frontend/e2e/phase07-maint.spec.ts, frontend/src/App.tsx, frontend/src/components/AppShell.tsx, frontend/src/lib/nav.ts, frontend/src/lib/queries07.ts, frontend/src/lib/useIntent.ts, frontend/src/lib/useSaver.ts, frontend/src/pages/HallBoardPage.tsx, frontend/src/pages/MachinesPage.tsx, frontend/src/pages/maintenanceInstruments.tsx, frontend/src/pages/phase07Shared.tsx, frontend/src/phase07.test.tsx, frontend/src/styles/phase07.css).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 03 اتاق کنترل برنامه‌ریزی | 97.1% | 97.1% | 96.5% | 96.4% | 96.4% | yes |
| 48 تابلوی زنده عملکرد سالن تولید | 97.4% | 97.9% | 98.4% | 98.4% | 97.4% | yes |

## Page 03 — اتاق کنترل برنامه‌ریزی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.0% | 100.0% |
| 1180 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.2% | 100.0% |
| 768 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.1% | 100.0% |
| 390 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.2% | 100.0% |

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
| kpis (کارت‌های شاخص (KPI)) | ok | 0.91 |  |
| gantt (برنامه زمان‌بندی خطوط و ایستگاه‌ها (Gantt)) | ok | 0.96 |  |
| line-load (بار و ظرفیت خطوط) | ok | 0.93 |  |
| bottlenecks (گلوگاه‌ها و محدودیت‌ها) | ok | 0.93 |  |
| risk-serials (سریال‌های در معرض خطر) | ok | 0.93 |  |
| decisions (تصمیم‌های لازم) | ok | 0.97 |  |
| commitments (وضعیت تعهدها) | ok | 0.81 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim -0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.46 · gantt: form ok; ssim 0.34 · line-load: form ok; ssim 0.30 · bottlenecks: form ok; ssim 0.50 · risk-serials: form ok; ssim 0.37 · decisions: form ok; ssim 0.23 · commitments: form ok; ssim 0.43
- 1180: side-menu: form ok; ssim -0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.54 · gantt: form ok; ssim 0.42 · line-load: form ok; ssim 0.39 · bottlenecks: form ok; ssim 0.45 · risk-serials: form ok; ssim 0.25 · decisions: form ok; ssim 0.20 · commitments: form ok; ssim 0.43
- 768: side-menu: form ok; ssim -0.00 · topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.33 · gantt: form ok; ssim 0.43 · line-load: form ok; ssim 0.34 · bottlenecks: form ok; ssim 0.40 · risk-serials: form ok; ssim 0.19 · decisions: form ok; ssim 0.17 · commitments: form ok; ssim 0.52
- 390: topbar: form ok; ssim 0.55 · menu-toggle: form ok; ssim 0.44 · filters: form ok; ssim 0.35 · kpis: form ok; ssim 0.29 · gantt: form ok; ssim 0.21 · line-load: form ok; ssim 0.39 · bottlenecks: form ok; ssim 0.48 · risk-serials: form ok; ssim -0.04 · decisions: form ok; ssim 0.16 · commitments: form ok; ssim 0.55

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (8/8 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 48 — تابلوی زنده عملکرد سالن تولید

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.7% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.4% | 100.0% |
| 768 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.3% | 100.0% |
| 390 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.1% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.51 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.11 · wall: form ok; ssim 0.00 · hall-alerts: form ok; ssim 0.53
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.10 · wall: form ok; ssim -0.00 · hall-alerts: form ok; ssim 0.52
- 768: kpis: form ok; ssim 0.12 · wall: form ok; ssim 0.14
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.56 · kpis: form ok; ssim 0.19 · wall: form ok; ssim 0.35 · hall-alerts: form ok; ssim 0.34

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

