# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (3 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `a15d9e6eeb21` · 2027-01-02 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (docs/discovery/PHASE_08_INTEGRATION_NOTES.md, frontend/e2e/fidelity/README.md, frontend/e2e/fidelity/config.ts, frontend/e2e/fidelity/fidelity.spec.ts, frontend/src/App.tsx, frontend/src/lib/nav.ts, frontend/src/lib/queries08.ts, frontend/src/pages/phase06Shared.tsx).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 49 موجودی، شمارش دوره‌ای و مرجوعی مواد | 97.6% | 95.3% | 96.0% | 95.5% | 95.3% | yes |
| 24 تضمین کیفیت مواد و قرنطینه (QA) (hand spec) | 96.2% | 95.8% | 96.2% | 95.3% | 95.3% | yes |
| 25 کنترل کیفیت نهایی و درجه‌بندی (QC) (hand spec) | 95.6% | 95.1% | 96.4% | 95.5% | 95.1% | yes |

## Page 49 — موجودی، شمارش دوره‌ای و مرجوعی مواد

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.5% | 100.0% |
| 1180 | 95.3% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 78.2% | 100.0% |
| 768 | 96.0% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 84.5% | 100.0% |
| 390 | 95.5% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 80.3% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.24 · stock: form ok; ssim 0.20 · counts: form ok; ssim 0.49
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.48 · kpis: form ok; ssim 0.27 · stock: form ok; ssim 0.17 · counts: form ok; ssim 0.20
- 768: kpis: form ok; ssim 0.38 · stock: form ok; ssim 0.25 · counts: form ok; ssim 0.27 · flow: form ok; ssim 0.57
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.40 · stock: form ok; ssim 0.55 · counts: form ok; ssim 0.20 · flow: form ok; ssim 0.07

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 24 — تضمین کیفیت مواد و قرنطینه (QA)

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.5% | 100.0% |
| 1180 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.6% | 100.0% |
| 768 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.4% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.0% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.10 · topbar-search: form ok; ssim -0.07 · topbar-date: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.26 · table: form ok; ssim 0.12 · standard: form ok; ssim 0.31 · alerts: form ok; ssim 0.44 · tasks: form ok; ssim 0.49
- 1180: side-menu: form ok; ssim 0.43 · topbar: form ok; ssim 0.13 · topbar-search: form ok; ssim 0.05 · topbar-date: form ok; ssim 0.02 · topbar-user: form ok; ssim 0.44 · header-actions: form ok; ssim 0.48 · kpis: form ok; ssim 0.24 · table: form ok; ssim 0.03 · standard: form ok; ssim 0.22 · alerts: form ok; ssim 0.43 · tasks: form ok; ssim 0.33 · rules: form ok; ssim 0.58
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.08 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.37 · header-actions: form ok; ssim 0.40 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim -0.01 · table: form ok; ssim 0.18 · standard: form ok; ssim 0.49 · alerts: form ok; ssim 0.33 · tasks: form ok; ssim 0.51
- 390: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim 0.07 · topbar-user: form ok; ssim 0.45 · page-chips: form ok; ssim 0.41 · kpis: form ok; ssim 0.02 · flow: form ok; ssim 0.54 · table: form ok; ssim 0.04 · standard: form ok; ssim 0.36 · alerts: form ok; ssim 0.31 · tasks: form ok; ssim 0.19 · rules: form ok; ssim 0.25

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 25 — کنترل کیفیت نهایی و درجه‌بندی (QC)

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 91.7% | 72.6% | 100.0% |
| 1180 | 95.1% | 100.0% | 100.0% | 100.0% | 0 | 91.7% | 67.7% | 100.0% |
| 768 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.6% | 100.0% |
| 390 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 55.3% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `div.p8below «ترخیص‌ها و توقف‌ها»`
Extra sections below all mockup regions at 1180 (free): `div.p8below «ترخیص‌ها و توقف‌ها»`
Extra sections below all mockup regions at 768 (free): `div.p8below «ترخیص‌ها و توقف‌ها»`
Extra sections below all mockup regions at 390 (free): `div.p8below «ترخیص‌ها و توقف‌ها»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.70 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.70 |  |
| page-chips (نوار صفحات ۲۱ تا ۲۸) | ok | 0.93 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.85 |  |
| flow (چرخه و جریان عملیاتی) | ok | 0.90 |  |
| table (نتایج بازرسی بچ‌ها) | ok | 0.87 |  |
| standard (درجه‌بندی محصول) | ok | 0.93 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.87 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.91 |  |
| rules (قواعد تخصصی این صفحه) | ok | 0.91 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.08 · topbar-search: form ok; ssim -0.08 · topbar-date: form ok; ssim 0.12 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.36 · header-actions: form ok; ssim 0.49 · kpis: form ok; ssim 0.57 · table: form ok; ssim 0.35 · standard: cards 1 (mockup 4; need 3+); ssim 0.62 · tasks: form ok; ssim 0.55
- 1180: side-menu: form ok; ssim 0.53 · topbar: form ok; ssim 0.14 · topbar-search: form ok; ssim 0.10 · topbar-date: form ok; ssim -0.05 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.49 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.55 · table: form ok; ssim 0.13 · standard: cards 2 (mockup 4; need 3+); ssim 0.56 · alerts: form ok; ssim 0.41 · tasks: form ok; ssim 0.39 · rules: form ok; ssim 0.58
- 768: topbar: form ok; ssim 0.36 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.50 · page-header: form ok; ssim 0.29 · header-actions: form ok; ssim 0.35 · page-chips: form ok; ssim 0.48 · kpis: form ok; ssim 0.13 · table: form ok; ssim 0.17 · standard: form ok; ssim 0.42 · alerts: form ok; ssim 0.41 · tasks: form ok; ssim 0.52
- 390: topbar: form ok; ssim 0.34 · topbar-search: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.49 · header-actions: form ok; ssim 0.58 · page-chips: form ok; ssim 0.28 · kpis: form ok; ssim 0.03 · flow: form ok; ssim 0.52 · table: form ok; ssim 0.09 · standard: form ok; ssim 0.40 · alerts: form ok; ssim 0.45 · tasks: form ok; ssim 0.25 · rules: form ok; ssim 0.27

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

