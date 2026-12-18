# PHASE_02 UI fidelity baseline (DEC-061)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `7df109b27ebd` · 2026-12-18 · browser channel chromium · threshold 95.0% at every width.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 29 ثبت سفارش و کدگذاری | 98.2% | 98.4% | 97.9% | 93.5% | 93.5% | no |
| 33 تغییرات سفارش | 98.0% | 95.7% | 98.8% | 98.2% | 95.7% | yes |
| 05 برگه تولید پویا PRD.Form | 93.7% | 91.5% | 92.4% | 91.1% | 91.1% | no |

## Page 29 — ثبت سفارش و کدگذاری

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.8% | 100.0% |
| 1180 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.8% | 100.0% |
| 768 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.0% | 100.0% |
| 390 | 93.5% | 100.0% | 83.3% | 83.3% | 0 | 100.0% | 76.4% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.72 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.86 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.88 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.90 |  |
| order-wizard (فرم مرحله‌ای ثبت سفارش) | ok | 0.95 |  |
| wizard-steps (مراحل فرم) | ok | 0.65 |  |
| coding-validation (کدگذاری راهکاران و اعتبارسنجی) | ok | 0.95 |  |
| similar-styles (بررسی استایل‌های موجود) | ok | 0.69 | 390: misplaced |
| pre-checks (کنترل‌های داده پیش از ثبت) | ok | 0.69 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.44 · topbar-date: form ok; ssim 0.18 · kpis: form ok; ssim 0.23 · order-wizard: form ok; ssim 0.58 · coding-validation: form ok; ssim 0.32 · similar-styles: form ok; ssim 0.43
- 1180: topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.50 · kpis: form ok; ssim 0.19 · coding-validation: form ok; ssim 0.30 · similar-styles: form ok; ssim 0.35
- 768: topbar-search: form ok; ssim 0.60 · kpis: form ok; ssim 0.30 · order-wizard: form ok; ssim 0.47 · wizard-steps: form ok; ssim 0.39 · coding-validation: form ok; ssim 0.33 · similar-styles: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.22 · order-wizard: form ok; ssim 0.54 · wizard-steps: form ok; ssim 0.30 · coding-validation: form ok; ssim 0.30 · similar-styles: form ok; ssim 0.17 · pre-checks: form ok; ssim 0.37

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 33 — تغییرات سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.6% | 100.0% |
| 1180 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.4% | 100.0% |
| 768 | 98.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.8% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.66 |  |
| topbar-date (تاریخ امروز) | ok | 0.72 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.78 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.90 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.90 |  |
| change-list (فهرست درخواست‌ها) | ok | 0.98 |  |
| change-compare (مقایسه قبل و بعد و گیت‌های تأیید) | ok | 0.98 |  |
| revision-effectivity (قاعده اثرپذیری Revision بر مقدار) [PHASE_04 / PHASE_05] | ok | 0.94 | later phase: honest «در دست ساخت» in place · 1180: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.18 · page-header: form ok; ssim 0.41 · kpis: form ok; ssim 0.16 · change-list: form ok; ssim 0.53 · change-compare: form ok; ssim 0.50
- 1180: topbar: form ok; ssim 0.53 · page-header: form ok; ssim 0.24 · kpis: form ok; ssim 0.13 · change-compare: form ok; ssim 0.44
- 768: topbar-search: form ok; ssim 0.60 · page-header: form ok; ssim 0.41 · kpis: form ok; ssim 0.29 · change-list: form ok; ssim 0.44 · change-compare: form ok; ssim 0.56 · revision-effectivity: form ok; ssim 0.57
- 390: topbar: form ok; ssim 0.58 · page-header: form ok; ssim 0.46 · kpis: form ok; ssim 0.36 · change-list: form ok; ssim 0.17 · change-compare: form ok; ssim 0.46 · revision-effectivity: form ok; ssim 0.48

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 05 — برگه تولید پویا PRD.Form

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 93.7% | 91.4% | 92.9% | 92.9% | 0 | 100.0% | 80.2% | 100.0% |
| 1180 | 91.5% | 90.8% | 84.6% | 84.6% | 0 | 100.0% | 80.7% | 100.0% |
| 768 | 92.4% | 90.0% | 91.7% | 91.7% | 0 | 100.0% | 75.1% | 100.0% |
| 390 | 91.1% | 90.0% | 91.7% | 91.7% | 0 | 100.0% | 66.0% | 97.1% |

Extra sections below all mockup regions at 1440 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 1180 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 768 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 390 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.98 |  |
| topbar-search (جستجوی سراسری) | ok | 0.91 |  |
| topbar-date (تاریخ امروز) | misplaced | 0.03 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.78 | 1180: misplaced, 768: misplaced, 390: misplaced |
| page-header (سربرگ و عنوان برگه) | ok | 0.79 |  |
| header-actions (دکمه‌های اقدام برگه) | ok | 0.73 |  |
| sheet-tabs (زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)) | ok | 0.92 |  |
| print-header (سربرگ چاپی برگه تولید) | incomplete | 0.95 | «برند»، «نماینده مشتری»، «کد پروژه راهکاران»، «نوع محصول» |
| order-card (مشخصات سفارش و شناسنامه تولید) | incomplete | 0.95 | «شماره پیوست»، «کد استایل مشتری»، «شماره قرارداد»، «فصل سفارش»، «دسته‌بندی»، «وضعیت WBS02» |
| review-card (وضعیت بازبینی و چاپ) | incomplete | 0.95 | «متریال‌های نمونه» |
| materials-head (عنوان جدول متریال‌ها) | ok | 0.80 |  |
| materials-summary (خلاصه نقش‌های متریال) | ok | 0.72 |  |
| materials (جدول متریال‌ها) | ok | 0.98 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim 0.15 · header-actions: form ok; ssim 0.08 · order-card: form ok; ssim 0.50 · materials: form ok; ssim -0.04
- 1180: topbar: form ok; ssim 0.41 · topbar-date: form ok; ssim 0.16 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.40 · materials: form ok; ssim -0.04
- 768: topbar: form ok; ssim 0.30 · header-actions: form ok; ssim 0.29 · sheet-tabs: form ok; ssim 0.54 · print-header: form ok; ssim 0.27 · materials-head: form ok; ssim 0.45 · materials-summary: form ok; ssim 0.46 · materials: form ok; ssim 0.10
- 390: topbar: form ok; ssim 0.41 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.27 · print-header: form ok; ssim 0.52 · order-card: form ok; ssim 0.38 · materials-head: form ok; ssim -0.09 · materials-summary: form ok; ssim 0.28 · materials: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

