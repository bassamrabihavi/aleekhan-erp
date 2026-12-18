# PHASE_02 UI fidelity baseline (DEC-061)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `7df109b27ebd` · 2026-12-18 · browser channel chromium · threshold 95.0% at every width.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 29 ثبت سفارش و کدگذاری | 98.3% | 98.3% | 97.7% | 97.7% | 97.7% | yes |
| 33 تغییرات سفارش | 98.3% | 96.0% | 98.7% | 98.2% | 96.0% | yes |
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 96.9% | 97.0% | 95.9% | 87.7% | 87.7% | no |
| 05 برگه تولید پویا PRD.Form | 93.8% | 91.5% | 83.3% | 91.3% | 83.3% | no |
| 06 فهرست قطعات برش listGH | 94.2% | 91.2% | 80.3% | 81.0% | 80.3% | no |

## Page 29 — ثبت سفارش و کدگذاری

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.8% | 100.0% |
| 1180 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.3% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.1% | 100.0% |
| 390 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.72 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.86 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.92 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.90 |  |
| order-wizard (فرم مرحله‌ای ثبت سفارش) | ok | 0.95 |  |
| wizard-steps (مراحل فرم) | ok | 0.65 |  |
| coding-validation (کدگذاری راهکاران و اعتبارسنجی) | ok | 0.95 |  |
| similar-styles (بررسی استایل‌های موجود) | ok | 0.69 |  |
| pre-checks (کنترل‌های داده پیش از ثبت) | ok | 0.69 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.29 · kpis: form ok; ssim 0.24 · order-wizard: form ok; ssim 0.58 · coding-validation: form ok; ssim 0.30 · similar-styles: form ok; ssim 0.36
- 1180: topbar: form ok; ssim 0.51 · page-header: form ok; ssim 0.56 · kpis: form ok; ssim 0.22 · wizard-steps: form ok; ssim 0.47 · coding-validation: form ok; ssim 0.29 · similar-styles: form ok; ssim 0.35
- 768: kpis: form ok; ssim 0.29 · order-wizard: form ok; ssim 0.46 · wizard-steps: form ok; ssim 0.26 · coding-validation: form ok; ssim 0.33 · similar-styles: form ok; ssim 0.00
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.23 · order-wizard: form ok; ssim 0.52 · wizard-steps: form ok; ssim 0.35 · coding-validation: form ok; ssim 0.28 · similar-styles: form ok; ssim 0.15 · pre-checks: form ok; ssim 0.45

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 33 — تغییرات سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.0% | 100.0% |
| 1180 | 96.0% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 84.8% | 100.0% |
| 768 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.2% | 100.0% |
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
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.92 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.90 |  |
| change-list (فهرست درخواست‌ها) | ok | 0.98 |  |
| change-compare (مقایسه قبل و بعد و گیت‌های تأیید) | ok | 0.98 |  |
| revision-effectivity (قاعده اثرپذیری Revision بر مقدار) [PHASE_04 / PHASE_05] | ok | 0.94 | later phase: honest «در دست ساخت» in place · 1180: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.52 · topbar-date: form ok; ssim 0.29 · page-header: form ok; ssim 0.49 · kpis: form ok; ssim 0.17 · change-list: form ok; ssim 0.53 · change-compare: form ok; ssim 0.48
- 1180: topbar: form ok; ssim 0.56 · page-header: form ok; ssim 0.32 · kpis: form ok; ssim 0.17 · change-list: form ok; ssim 0.59 · change-compare: form ok; ssim 0.44
- 768: page-header: form ok; ssim 0.45 · kpis: form ok; ssim 0.32 · change-list: form ok; ssim 0.36 · change-compare: form ok; ssim 0.55 · revision-effectivity: form ok; ssim 0.54
- 390: topbar: form ok; ssim 0.56 · page-header: form ok; ssim 0.50 · kpis: form ok; ssim 0.35 · change-list: form ok; ssim 0.20 · change-compare: form ok; ssim 0.43 · revision-effectivity: form ok; ssim 0.46

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 08 — بانک تیغه‌ها و کدگذاری راهکاران

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.6% | 100.0% |
| 1180 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.3% | 100.0% |
| 768 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.5% | 100.0% |
| 390 | 87.7% | 100.0% | 90.9% | 90.9% | 0 | 100.0% | 0.0% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.86 |  |
| topbar (نوار بالا) | ok | 0.95 |  |
| topbar-search (جستجوی سراسری) | ok | 0.95 |  |
| topbar-user (کاربر) | ok | 0.96 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.86 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.94 |  |
| page-tabs (زبانه‌های مدیریت تیغه) | ok | 0.57 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.96 |  |
| die-list (۱. فهرست و کدگذاری تیغه‌ها) | ok | 0.99 |  |
| selected-die (۲. پرونده تیغه انتخاب‌شده) | ok | 0.97 |  |
| coding-steps (۳. مراحل ایجاد و اختصاص کد) | ok | 0.88 |  |
| responsibilities (۴. مسئولیت واحدها) | ok | 0.87 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.57 · topbar-search: form ok; ssim 0.57 · page-tabs: form ok; ssim 0.17 · kpis: form ok; ssim -0.08 · die-list: form ok; ssim 0.18 · selected-die: form ok; ssim 0.33 · coding-steps: form ok; ssim 0.11
- 1180: topbar-search: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.07 · kpis: form ok; ssim 0.03 · die-list: form ok; ssim 0.13 · selected-die: form ok; ssim 0.40 · coding-steps: form ok; ssim 0.25
- 768: topbar: form ok; ssim 0.51 · topbar-search: form ok; ssim 0.42 · page-header: form ok; ssim 0.10 · header-actions: form ok; ssim 0.32 · page-tabs: form ok; ssim 0.43 · kpis: form ok; ssim 0.35 · die-list: form ok; ssim 0.10 · selected-die: form ok; ssim 0.32 · coding-steps: form ok; ssim 0.11
- 390: die-list: form ok; ssim 0.00 · selected-die: form ok; ssim 0.00

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 05 — برگه تولید پویا PRD.Form

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 93.8% | 91.4% | 92.9% | 92.9% | 0 | 100.0% | 81.5% | 100.0% |
| 1180 | 91.5% | 90.8% | 84.6% | 84.6% | 0 | 100.0% | 81.4% | 100.0% |
| 768 | 83.3% | 90.0% | 58.3% | 58.3% | 0 | 100.0% | 66.7% | 100.0% |
| 390 | 91.3% | 90.0% | 91.7% | 91.7% | 0 | 100.0% | 68.2% | 97.1% |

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
| header-actions (دکمه‌های اقدام برگه) | ok | 0.73 | 768: misplaced |
| sheet-tabs (زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)) | ok | 0.92 | 768: misplaced |
| print-header (سربرگ چاپی برگه تولید) | incomplete | 0.95 | «برند»، «نماینده مشتری»، «کد پروژه راهکاران»، «نوع محصول» |
| order-card (مشخصات سفارش و شناسنامه تولید) | incomplete | 0.95 | «شماره پیوست»، «کد استایل مشتری»، «شماره قرارداد»، «فصل سفارش»، «دسته‌بندی»، «وضعیت WBS02» |
| review-card (وضعیت بازبینی و چاپ) | incomplete | 0.95 | «متریال‌های نمونه» |
| materials-head (عنوان جدول متریال‌ها) | ok | 0.80 | 768: misplaced |
| materials-summary (خلاصه نقش‌های متریال) | ok | 0.72 | 768: misplaced |
| materials (جدول متریال‌ها) | ok | 0.98 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim 0.22 · header-actions: form ok; ssim 0.06 · order-card: form ok; ssim 0.57 · materials: form ok; ssim -0.04
- 1180: topbar: form ok; ssim 0.42 · topbar-date: form ok; ssim 0.23 · page-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.38 · materials-head: form ok; ssim 0.60 · materials: form ok; ssim -0.09
- 768: topbar: form ok; ssim 0.33 · page-header: form ok; ssim 0.12 · header-actions: form ok; ssim 0.30 · sheet-tabs: form ok; ssim 0.48 · print-header: form ok; ssim 0.25 · materials-head: form ok; ssim 0.44 · materials-summary: form ok; ssim 0.44 · materials: form ok; ssim 0.04
- 390: topbar: form ok; ssim 0.38 · page-header: form ok; ssim 0.34 · header-actions: form ok; ssim 0.25 · print-header: form ok; ssim 0.49 · order-card: form ok; ssim 0.42 · materials-head: form ok; ssim -0.09 · materials-summary: form ok; ssim 0.50 · materials: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 06 — فهرست قطعات برش listGH

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 94.2% | 93.6% | 90.9% | 90.9% | 0 | 100.0% | 84.5% | 100.0% |
| 1180 | 91.2% | 92.9% | 80.0% | 80.0% | 0 | 100.0% | 83.4% | 100.0% |
| 768 | 80.3% | 92.1% | 44.4% | 44.4% | 0 | 100.0% | 65.2% | 100.0% |
| 390 | 81.0% | 92.1% | 77.8% | 77.8% | 0 | 100.0% | 0.0% | 92.9% |

Extra sections below all mockup regions at 1440 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 1180 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 768 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 390 (free): `div.p3grid «پیش‌نمایش و صدور»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.98 |  |
| topbar-search (جستجوی سراسری) | ok | 0.91 |  |
| topbar-date (تاریخ امروز) | misplaced | 0.03 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.78 | 1180: misplaced, 768: misplaced, 390: misplaced |
| page-header (سربرگ و عنوان برگه) | ok | 0.79 |  |
| header-actions (دکمه‌های اقدام برگه) | ok | 0.73 | 768: misplaced |
| sheet-tabs (زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)) | ok | 0.92 | 768: misplaced |
| print-header (سربرگ چاپی فهرست قطعات برش) | incomplete | 0.95 | «برند»، «نماینده مشتری»، «کد پروژه راهکاران»، «نوع محصول» |
| cut-head (عنوان ردیف‌های قطعات و عملیات برش) | ok | 0.79 | 768: misplaced, 390: misplaced |
| cut-list (جدول قطعات برش (ستون‌های listGH)) | incomplete | 0.89 | «توضیحات تیغه»، «لیست قطعات آستر»، «جنس آستر»، «توضیحات» · 768: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim 0.22 · header-actions: form ok; ssim 0.10 · cut-list: form ok; ssim 0.45
- 1180: topbar: form ok; ssim 0.42 · topbar-date: form ok; ssim 0.23 · page-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.40 · cut-list: form ok; ssim 0.43
- 768: topbar: form ok; ssim 0.33 · page-header: form ok; ssim 0.12 · header-actions: form ok; ssim 0.35 · sheet-tabs: form ok; ssim 0.46 · print-header: form ok; ssim 0.23 · cut-head: form ok; ssim 0.48 · cut-list: form ok; ssim 0.34
- 390: none

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (2/2 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

