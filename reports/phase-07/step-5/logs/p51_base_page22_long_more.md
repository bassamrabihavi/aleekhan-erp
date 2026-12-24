# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (2 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified ((git status failed)).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 51 نگهداری ماشین‌ها و کالیبراسیون | 96.6% | 97.6% | 97.8% | 97.6% | 96.6% | yes |
| 22 مدیریت اجرای خطوط تولید (hand spec) | 96.8% | 90.8% | 96.8% | 95.1% | 90.8% | no |

## Page 51 — نگهداری ماشین‌ها و کالیبراسیون

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.3% | 100.0% |
| 1180 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.9% | 100.0% |
| 768 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.5% | 100.0% |
| 390 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.7% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2305C2A4»`
Extra sections below all mockup regions at 1180 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2305C2A4»`
Extra sections below all mockup regions at 768 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2305C2A4»`
Extra sections below all mockup regions at 390 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-2305C2A4»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.70 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.81 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.81 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| machines (ماشین‌آلات و وضعیت عملیات) | ok | 0.94 |  |
| maintenance (تعمیرات، قطعات و آموزش) | ok | 0.94 |  |
| service-flow (گردش سرویس) | ok | 0.73 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.49 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.21 · machines: form ok; ssim -0.04 · maintenance: form ok; ssim 0.34 · service-flow: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.53 · kpis: form ok; ssim 0.25 · machines: form ok; ssim 0.08 · maintenance: form ok; ssim 0.35 · service-flow: form ok; ssim 0.36
- 768: kpis: form ok; ssim 0.36 · machines: form ok; ssim 0.19 · maintenance: form ok; ssim 0.05 · service-flow: form ok; ssim 0.51
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.35 · machines: form ok; ssim 0.17 · maintenance: form ok; ssim 0.14 · service-flow: form ok; ssim 0.29

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 22 — مدیریت اجرای خطوط تولید

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.9% | 100.0% |
| 1180 | 90.8% | 100.0% | 80.0% | 80.0% | 0 | 100.0% | 57.6% | 100.0% |
| 768 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.4% | 100.0% |
| 390 | 95.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 50.6% | 100.0% |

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
| resources (بار منابع مشترک) | ok | 0.95 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.75 | 1180: misplaced |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.79 | 1180: misplaced |
| rules (قواعد تخصصی این صفحه) | ok | 0.79 | 1180: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.12 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.59 · kpis: form ok; ssim 0.35 · table: form ok; ssim 0.37 · resources: form ok; ssim 0.51 · tasks: form ok; ssim 0.35
- 1180: side-menu: form ok; ssim 0.48 · topbar: form ok; ssim 0.18 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.04 · topbar-user: form ok; ssim 0.44 · page-header: form ok; ssim 0.35 · header-actions: form ok; ssim 0.34 · kpis: form ok; ssim 0.33 · table: form ok; ssim 0.26 · resources: form ok; ssim 0.32 · alerts: form ok; ssim 0.52 · tasks: form ok; ssim 0.16 · rules: form ok; ssim 0.51
- 768: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.56 · header-actions: form ok; ssim 0.51 · page-chips: form ok; ssim 0.57 · kpis: form ok; ssim 0.11 · flow: form ok; ssim 0.59 · table: form ok; ssim 0.26 · resources: form ok; ssim 0.53 · tasks: form ok; ssim 0.31
- 390: topbar: form ok; ssim 0.27 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.30 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim 0.19 · flow: form ok; ssim 0.39 · table: form ok; ssim 0.13 · resources: form ok; ssim 0.51 · tasks: form ok; ssim 0.08 · rules: form ok; ssim 0.16

Style checks at 1440: side-menu-icons ok (menu visible, 42 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

