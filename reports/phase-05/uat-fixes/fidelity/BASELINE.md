# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (3 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `34cacfbe260c` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/phase04.spec.ts, frontend/src/components/ActionError.tsx, frontend/src/lib/labels.ts, frontend/src/lib/labels05.ts, frontend/src/pages/BomPage.tsx, frontend/src/pages/TimeStudyPage.tsx, frontend/src/styles/phase04.css, frontend/src/test/node-fs.d.ts).
Environment: node v24.22.3, browser 158.0.8127.88, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 16 مسیر عملیات و OPC (hand spec) | 95.6% | 95.8% | 95.2% | 96.1% | 95.2% | yes |
| 30 برنامه سفارش‌های فصلی، ماهانه و هفتگی | 97.8% | 98.4% | 97.6% | 98.5% | 97.6% | yes |
| 32 شبیه‌ساز ظرفیت و تخصیص منابع | 96.8% | 97.1% | 97.4% | 97.6% | 96.8% | yes |

## Page 16 — مسیر عملیات و OPC

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.4% | 100.0% |
| 1180 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.9% | 100.0% |
| 768 | 95.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.3% | 100.0% |
| 390 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.9% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.16 · topbar-search: form ok; ssim 0.30 · topbar-date: form ok; ssim -0.21 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.37 · kpis: form ok; ssim 0.12 · filters: form ok; ssim 0.35 · qa-gate: form ok; ssim 0.46 · visual: form ok; ssim 0.26 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.57 · process: form ok; ssim 0.57
- 1180: topbar: form ok; ssim 0.13 · topbar-search: form ok; ssim 0.35 · topbar-date: form ok; ssim -0.07 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.33 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.15 · filters: form ok; ssim 0.32 · qa-gate: form ok; ssim 0.38 · visual: form ok; ssim 0.29 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.53 · process: form ok; ssim 0.48
- 768: topbar: form ok; ssim 0.05 · topbar-search: form ok; ssim 0.37 · topbar-user: form ok; ssim 0.56 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.25 · kpis: form ok; ssim 0.45 · filters: form ok; ssim 0.15 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.21 · table: form ok; ssim -0.05 · process: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.15 · topbar-search: form ok; ssim 0.35 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.50 · page-chips: form ok; ssim 0.45 · kpis: form ok; ssim 0.41 · filters: form ok; ssim 0.45 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.14 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.51

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 30 — برنامه سفارش‌های فصلی، ماهانه و هفتگی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.5% | 100.0% |
| 1180 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.2% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.7% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.5% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی 1YSVK (محیط آزما»`
Extra sections below all mockup regions at 1180 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی 1YSVK (محیط آزما»`
Extra sections below all mockup regions at 768 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی 1YSVK (محیط آزما»`
Extra sections below all mockup regions at 390 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی 1YSVK (محیط آزما»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.63 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.77 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.69 |  |
| program-structure (ساختار برنامه مشتری و تقاضای تجمیعی) | ok | 0.83 |  |
| double-count (جلوگیری از دوباره‌شماری) | ok | 0.83 |  |
| bom-aggregate (BOM تجمیعی) [PHASE_06] | ok | 0.69 | later phase: honest «در دست ساخت» in place |
| coverage (کنترل پوشش داده و Grade) | ok | 0.69 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.05 · bom-aggregate: form ok; ssim 0.28
- 1180: topbar: form ok; ssim 0.49 · kpis: form ok; ssim 0.09 · bom-aggregate: form ok; ssim 0.19
- 768: kpis: form ok; ssim 0.09 · double-count: form ok; ssim 0.17 · bom-aggregate: form ok; ssim 0.26 · coverage: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.33 · program-structure: form ok; ssim 0.42 · double-count: form ok; ssim 0.39 · bom-aggregate: form ok; ssim 0.30

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 32 — شبیه‌ساز ظرفیت و تخصیص منابع

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.4% | 100.0% |
| 1180 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.9% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.0% | 100.0% |
| 390 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.0% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[run-panel] «اجرای حل‌کننده، تأیید و اعمال»`, `section.panel[transfer-list] «انتقال‌های منابع این سناریو»`
Extra sections below all mockup regions at 1180 (free): `section.panel[run-panel] «اجرای حل‌کننده، تأیید و اعمال»`, `section.panel[transfer-list] «انتقال‌های منابع این سناریو»`
Extra sections below all mockup regions at 768 (free): `section.panel[run-panel] «اجرای حل‌کننده، تأیید و اعمال»`, `section.panel[transfer-list] «انتقال‌های منابع این سناریو»`
Extra sections below all mockup regions at 390 (free): `section.panel[run-panel] «اجرای حل‌کننده، تأیید و اعمال»`, `section.panel[transfer-list] «انتقال‌های منابع این سناریو»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.69 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.77 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| transfer-form (آزمایش سناریوی انتقال منابع) | ok | 0.94 |  |
| net-effect (اثر خالص سناریو) | ok | 0.94 |  |
| resources (منابع و محدودیت‌های برنامه) | ok | 0.91 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.47 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.05 · transfer-form: form ok; ssim 0.44 · net-effect: form ok; ssim 0.43 · resources: form ok; ssim -0.31
- 1180: topbar: form ok; ssim 0.54 · kpis: form ok; ssim 0.08 · transfer-form: form ok; ssim 0.24 · net-effect: form ok; ssim 0.39 · resources: form ok; ssim -0.35
- 768: page-header: form ok; ssim 0.60 · kpis: form ok; ssim 0.16 · transfer-form: form ok; ssim 0.33 · net-effect: form ok; ssim 0.35 · resources: form ok; ssim -0.21
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.14 · transfer-form: form ok; ssim 0.16 · net-effect: form ok; ssim 0.40 · resources: form ok; ssim 0.29

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

