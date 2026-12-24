# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (4 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `07013c96cfd3` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/src/pages/MaterialQaPage.tsx, frontend/src/styles/phase04.css, frontend/src/styles/phase06.css).
Environment: node v24.22.3, browser 158.0.8127.88, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 05 برگه تولید پویا PRD.Form | 96.5% | 96.6% | 95.9% | 95.1% | 95.1% | yes |
| 16 مسیر عملیات و OPC (hand spec) | 95.6% | 95.8% | 95.2% | 96.1% | 95.2% | yes |
| 18 جداسازی و رزرو مواد (hand spec) | 96.5% | 95.5% | 95.6% | 95.3% | 95.3% | yes |
| 24 تضمین کیفیت مواد و قرنطینه (QA) (hand spec) | 96.5% | 96.0% | 95.9% | 95.9% | 95.9% | yes |

## Page 05 — برگه تولید پویا PRD.Form

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 96.4% | 100.0% | 100.0% | 0 | 100.0% | 75.9% | 100.0% |
| 1180 | 96.6% | 96.2% | 100.0% | 100.0% | 0 | 100.0% | 77.1% | 100.0% |
| 768 | 95.9% | 95.8% | 100.0% | 100.0% | 0 | 100.0% | 72.0% | 100.0% |
| 390 | 95.1% | 95.8% | 100.0% | 100.0% | 0 | 100.0% | 63.7% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 1180 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 768 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 390 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.99 |  |
| topbar-search (جستجوی سراسری) | ok | 0.97 |  |
| topbar-date (تاریخ امروز) | ok | 0.96 |  |
| topbar-user (کاربر) | ok | 0.93 |  |
| page-header (سربرگ و عنوان برگه) | ok | 0.79 |  |
| header-actions (دکمه‌های اقدام برگه) | ok | 0.73 |  |
| sheet-tabs (زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)) | ok | 0.92 |  |
| print-header (سربرگ چاپی برگه تولید) | ok | 0.97 |  |
| order-card (مشخصات سفارش و شناسنامه تولید) | incomplete | 0.98 | «شماره پیوست»، «فصل سفارش»، «وضعیت WBS02» |
| review-card (وضعیت بازبینی و چاپ) | incomplete | 0.98 | «متریال‌های نمونه» |
| materials-head (عنوان جدول متریال‌ها) | ok | 0.96 |  |
| materials-summary (خلاصه نقش‌های متریال) | ok | 0.90 |  |
| materials (جدول متریال‌ها) | ok | 0.99 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim -0.07 · header-actions: form ok; ssim 0.08 · order-card: form ok; ssim 0.30 · materials: form ok; ssim -0.02
- 1180: topbar: form ok; ssim 0.34 · topbar-date: form ok; ssim -0.07 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.40 · order-card: form ok; ssim 0.54 · materials: form ok; ssim -0.02
- 768: topbar: form ok; ssim 0.45 · topbar-user: form ok; ssim 0.52 · header-actions: form ok; ssim 0.29 · sheet-tabs: form ok; ssim 0.54 · print-header: form ok; ssim 0.30 · order-card: form ok; ssim 0.30 · materials-head: form ok; ssim 0.45 · materials-summary: form ok; ssim 0.44 · materials: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.24 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.27 · print-header: form ok; ssim 0.47 · order-card: form ok; ssim 0.42 · materials-head: form ok; ssim -0.09 · materials-summary: form ok; ssim 0.29 · materials: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 16 — مسیر عملیات و OPC

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.4% | 100.0% |
| 1180 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.9% | 100.0% |
| 768 | 95.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.2% | 100.0% |
| 390 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.0% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.71 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.77 |  |
| filters (نوار فیلتر) | ok | 0.59 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.89 |  |
| visual (Manifest بسته فنی) | ok | 0.91 |  |
| table (نسخه‌های داخل بسته) | ok | 0.91 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.65 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.65 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.16 · topbar-search: form ok; ssim 0.30 · topbar-date: form ok; ssim -0.22 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.37 · kpis: form ok; ssim 0.12 · filters: form ok; ssim 0.35 · qa-gate: form ok; ssim 0.46 · visual: form ok; ssim 0.26 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.57 · process: form ok; ssim 0.57
- 1180: topbar: form ok; ssim 0.13 · topbar-search: form ok; ssim 0.35 · topbar-date: form ok; ssim -0.08 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.33 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.15 · filters: form ok; ssim 0.32 · qa-gate: form ok; ssim 0.38 · visual: form ok; ssim 0.29 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.53 · process: form ok; ssim 0.48
- 768: topbar: form ok; ssim 0.05 · topbar-search: form ok; ssim 0.37 · topbar-user: form ok; ssim 0.56 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.25 · kpis: form ok; ssim 0.45 · filters: form ok; ssim 0.15 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.20 · table: form ok; ssim -0.05 · process: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.15 · topbar-search: form ok; ssim 0.35 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.50 · page-chips: form ok; ssim 0.45 · kpis: form ok; ssim 0.41 · filters: form ok; ssim 0.45 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.14 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.51

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 18 — جداسازی و رزرو مواد

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.6% | 100.0% |
| 1180 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 55.3% | 100.0% |
| 768 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.3% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.70 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.74 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.65 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.87 |  |
| filters (نوار فیلتر) | ok | 0.87 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.95 |  |
| visual (Manifest بسته فنی) | ok | 0.96 |  |
| table (نسخه‌های داخل بسته) | ok | 0.94 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.79 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.79 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.31 · topbar-search: form ok; ssim 0.01 · topbar-date: form ok; ssim 0.26 · topbar-user: form ok; ssim 0.57 · page-header: form ok; ssim 0.09 · header-actions: form ok; ssim 0.47 · kpis: form ok; ssim 0.20 · filters: form ok; ssim 0.57 · qa-gate: form ok; ssim 0.55 · visual: form ok; ssim 0.23 · table: form ok; ssim 0.29 · process: form ok; ssim 0.54
- 1180: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.29 · topbar-search: form ok; ssim 0.02 · topbar-date: form ok; ssim 0.03 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.19 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim 0.19 · filters: form ok; ssim 0.33 · qa-gate: form ok; ssim 0.42 · visual: form ok; ssim 0.18 · table: form ok; ssim 0.24 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.51
- 768: topbar: form ok; ssim 0.25 · topbar-search: form ok; ssim 0.04 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.20 · header-actions: form ok; ssim 0.25 · kpis: form ok; ssim 0.44 · filters: form ok; ssim 0.33 · qa-gate: form ok; ssim 0.48 · visual: form ok; ssim 0.13 · table: form ok; ssim 0.34 · tasks: form ok; ssim 0.39 · process: form ok; ssim 0.41
- 390: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.15 · topbar-user: form ok; ssim 0.51 · page-header: form ok; ssim 0.13 · header-actions: form ok; ssim 0.32 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.37 · filters: form ok; ssim 0.51 · qa-gate: form ok; ssim 0.29 · visual: form ok; ssim 0.11 · table: form ok; ssim 0.21 · tasks: form ok; ssim 0.21 · process: form ok; ssim 0.51

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 24 — تضمین کیفیت مواد و قرنطینه (QA)

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.6% | 100.0% |
| 1180 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.5% | 100.0% |
| 768 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.6% | 100.0% |
| 390 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.1% | 100.0% |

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
| table (بازرسی محموله‌ها) | ok | 0.89 |  |
| standard (استاندارد بازرسی) | ok | 0.95 |  |
| alerts (هشدارها و تصمیم‌های لازم) | ok | 0.98 |  |
| tasks (تسک‌ها و رویدادهای اخیر) | ok | 0.90 |  |
| rules (قواعد تخصیصی این صفحه) | ok | 0.90 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.10 · topbar-search: form ok; ssim -0.07 · topbar-date: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.51 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.49 · table: form ok; ssim 0.14 · standard: form ok; ssim 0.30 · alerts: form ok; ssim 0.45 · tasks: form ok; ssim 0.57 · rules: form ok; ssim 0.55
- 1180: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim 0.05 · topbar-date: form ok; ssim 0.02 · topbar-user: form ok; ssim 0.44 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.51 · table: form ok; ssim 0.14 · standard: form ok; ssim 0.24 · alerts: form ok; ssim 0.32 · tasks: form ok; ssim 0.52 · rules: form ok; ssim 0.39
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.08 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.37 · header-actions: form ok; ssim 0.34 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.30 · flow: form ok; ssim 0.53 · table: form ok; ssim 0.01 · standard: form ok; ssim 0.45 · alerts: form ok; ssim -0.08 · rules: form ok; ssim 0.58
- 390: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim 0.07 · topbar-user: form ok; ssim 0.45 · header-actions: form ok; ssim 0.60 · page-chips: form ok; ssim 0.37 · kpis: form ok; ssim 0.39 · flow: form ok; ssim 0.34 · table: form ok; ssim 0.22 · standard: form ok; ssim 0.32 · alerts: form ok; ssim 0.22 · tasks: form ok; ssim 0.41 · rules: form ok; ssim 0.33

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

