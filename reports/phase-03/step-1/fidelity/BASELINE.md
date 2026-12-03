# PHASE_02 UI fidelity baseline (DEC-061)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `3fa930b4796b` · 2026-12-03 · browser channel msedge · threshold 95.0% at every width.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 01 مرکز کنترل سریال — نمای خلاصه (hand spec) | 96.0% | 96.0% | 96.0% | 95.8% | 95.8% | yes |
| 02 مرکز کنترل سریال — تب سفارش (hand spec) | 96.3% | 96.2% | 95.7% | 96.0% | 95.7% | yes |
| 04 ردیابی محصولات و استایل‌ها | 96.4% | 96.5% | 95.2% | 96.1% | 95.2% | yes |
| 29 ثبت سفارش و کدگذاری | 98.0% | 98.3% | 97.9% | 97.8% | 97.8% | yes |
| 33 تغییرات سفارش | 97.6% | 95.5% | 98.4% | 97.9% | 95.5% | yes |

## Page 01 — مرکز کنترل سریال — نمای خلاصه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.4% | 100.0% |
| 1180 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.4% | 100.0% |
| 768 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.6% | 100.0% |
| 390 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.8% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.87 |  |
| topbar (نوار بالا) | ok | 0.90 |  |
| topbar-search (جستجوی سراسری) | ok | 0.53 |  |
| topbar-date (تاریخ امروز) | ok | 0.80 |  |
| topbar-user (کاربر) | ok | 0.87 |  |
| serial-header (سربرگ سریال (شماره، محصول، کد، مشتری، وضعیت، تعداد)) | ok | 0.75 |  |
| header-actions (دکمه‌های اقدام سریال (تصمیم برنامه‌ریزی، تغییر اولویت، Fast Track، سناریو، بیشتر)) [PHASE_05] | ok | 0.74 | later phase: honest «در دست ساخت» in place |
| date-cards (کارت‌های تعهد / پیش‌بینی / اختلاف) [PHASE_05] | ok | 0.79 | later phase: honest «در دست ساخت» in place |
| stage-flow (مراحل تولید سریال) [PHASE_03 … PHASE_09] | ok | 0.71 | later phase: honest «در دست ساخت» in place |
| tabs (زبانه‌های مرکز کنترل سریال) | ok | 0.61 |  |
| side-panel (تصمیم‌ها و پیگیری‌ها / تسک‌ها / ریسک‌ها) | ok | 0.87 |  |
| summary-cards (کارت‌های خلاصه (پیشرفت، موقعیت، مشکلات، آمادگی مواد، کیفیت)) [PHASE_06 … PHASE_09] | ok | 0.95 | later phase: honest «در دست ساخت» in place |
| events (تاریخچه رویدادها) | ok | 0.88 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.57 · topbar-date: form ok; ssim 0.09 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.24 · tabs: form ok; ssim 0.44 · side-panel: form ok; ssim 0.25 · summary-cards: form ok; ssim 0.11 · events: form ok; ssim 0.25
- 1180: topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim 0.18 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.22 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.45 · side-panel: form ok; ssim 0.25 · summary-cards: form ok; ssim 0.10 · events: form ok; ssim 0.27
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.48 · side-panel: form ok; ssim 0.28 · summary-cards: form ok; ssim 0.14 · active-problems: form ok; ssim 0.47
- 390: serial-header: form ok; ssim 0.32 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.49 · summary-cards: form ok; ssim -0.02 · active-problems: form ok; ssim 0.40

Style checks at 1440: side-menu-icons ok (menu visible, 12 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 02 — مرکز کنترل سریال — تب سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.4% | 100.0% |
| 1180 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.7% | 100.0% |
| 768 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.1% | 100.0% |
| 390 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.6% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.87 |  |
| topbar (نوار بالا) | ok | 0.90 |  |
| topbar-search (جستجوی سراسری) | ok | 0.53 |  |
| topbar-date (تاریخ امروز) | ok | 0.80 |  |
| topbar-user (کاربر) | ok | 0.87 |  |
| serial-header (سربرگ سریال (شماره، محصول، کد، مشتری، وضعیت، تعداد)) | ok | 0.75 |  |
| header-actions (دکمه‌های اقدام سریال (تصمیم برنامه‌ریزی، تغییر اولویت، Fast Track، سناریو، بیشتر)) [PHASE_05] | ok | 0.74 | later phase: honest «در دست ساخت» in place |
| date-cards (کارت‌های تعهد / پیش‌بینی / اختلاف) [PHASE_05] | ok | 0.79 | later phase: honest «در دست ساخت» in place |
| stage-flow (مراحل تولید سریال) [PHASE_03 … PHASE_09] | ok | 0.71 | later phase: honest «در دست ساخت» in place |
| tabs (زبانه‌های مرکز کنترل سریال) | ok | 0.61 |  |
| side-panel (تصمیم‌ها و پیگیری‌ها / تسک‌ها / ریسک‌ها) | ok | 0.74 |  |
| order-tab (محتوای تب سفارش (سربرگ سفارش، ردیف‌ها، Snapshot، نسخه‌ها، مرجع‌های خارجی، خط زمانی)) | ok | 0.76 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.57 · topbar-date: form ok; ssim 0.09 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.44 · side-panel: form ok; ssim 0.27 · order-tab: form ok; ssim 0.20
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim 0.18 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.22 · stage-flow: form ok; ssim 0.22 · tabs: form ok; ssim 0.42 · side-panel: form ok; ssim 0.27 · order-tab: form ok; ssim 0.22
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.48 · side-panel: form ok; ssim 0.29 · order-tab: form ok; ssim 0.19
- 390: serial-header: form ok; ssim 0.32 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.49 · order-tab: form ok; ssim 0.09

Style checks at 1440: side-menu-icons ok (menu visible, 12 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 04 — ردیابی محصولات و استایل‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.1% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.6% | 100.0% |
| 768 | 95.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 51.8% | 100.0% |
| 390 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.1% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[style-detail] «استایل 0001 · استایل ساختگی (محیط آزمایشی — داده ساختگی)»`, `div.split «محصولات»`
Extra sections below all mockup regions at 1180 (free): `section.panel[style-detail] «استایل 0001 · استایل ساختگی (محیط آزمایشی — داده ساختگی)»`, `div.split «محصولات»`
Extra sections below all mockup regions at 768 (free): `section.panel[style-detail] «استایل 0001 · استایل ساختگی (محیط آزمایشی — داده ساختگی)»`, `div.split «محصولات»`
Extra sections below all mockup regions at 390 (free): `section.panel[style-detail] «استایل 0001 · استایل ساختگی (محیط آزمایشی — داده ساختگی)»`, `div.split «محصولات»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 1.00 |  |
| topbar (نوار بالا) | ok | 1.00 |  |
| topbar-search (جستجوی سراسری) | ok | 0.65 |  |
| topbar-date (تاریخ امروز) | ok | 0.73 |  |
| topbar-user (کاربر) | ok | 0.88 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.84 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.81 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.93 |  |
| filters (نوار فیلتر) | ok | 0.91 |  |
| product-card (شناسنامه محصول) | ok | 0.96 |  |
| product-styles (استایل‌های این محصول) | ok | 0.82 |  |
| serial-table (جدول سریال‌های مرتبط) | ok | 0.98 |  |
| stage-distribution (نمودار توزیع سریال‌ها در چرخه تولید) [PHASE_07] | ok | 0.94 | later phase: honest «در دست ساخت» in place |
| events (آخرین رخدادهای مرتبط) [PHASE_07] | ok | 0.94 | later phase: honest «در دست ساخت» in place |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim 0.07 · kpis: form ok; ssim 0.04 · filters: form ok; ssim 0.14 · product-card: form ok; ssim 0.42 · product-styles: form ok; ssim 0.21 · serial-table: form ok; ssim 0.13 · stage-distribution: form ok; ssim 0.33 · events: form ok; ssim 0.45
- 1180: topbar-date: form ok; ssim 0.07 · kpis: form ok; ssim 0.16 · filters: form ok; ssim -0.02 · product-card: form ok; ssim 0.42 · product-styles: form ok; ssim 0.14 · serial-table: form ok; ssim 0.11 · stage-distribution: form ok; ssim 0.33
- 768: topbar: form ok; ssim 0.22 · topbar-date: form ok; ssim 0.07 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim -0.02 · filters: form ok; ssim 0.12 · product-card: form ok; ssim 0.33 · product-styles: form ok; ssim 0.31 · serial-table: form ok; ssim 0.20 · stage-distribution: form ok; ssim 0.22 · events: form ok; ssim 0.45
- 390: topbar: form ok; ssim 0.43 · header-actions: form ok; ssim 0.29 · kpis: form ok; ssim 0.24 · product-card: form ok; ssim 0.45 · product-styles: form ok; ssim 0.16 · serial-table: form ok; ssim 0.22 · stage-distribution: form ok; ssim 0.27 · events: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 12 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 21px vs mockup 21px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 29 — ثبت سفارش و کدگذاری

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.6% | 100.0% |
| 1180 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.7% | 100.0% |
| 768 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.0% | 100.0% |
| 390 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.5% | 100.0% |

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
| similar-styles (بررسی استایل‌های موجود) | ok | 0.69 |  |
| pre-checks (کنترل‌های داده پیش از ثبت) | ok | 0.69 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.40 · topbar-date: form ok; ssim 0.15 · page-header: form ok; ssim 0.59 · kpis: form ok; ssim 0.21 · order-wizard: form ok; ssim 0.55 · coding-validation: form ok; ssim 0.32 · similar-styles: form ok; ssim 0.39
- 1180: topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.51 · kpis: form ok; ssim 0.17 · order-wizard: form ok; ssim 0.57 · coding-validation: form ok; ssim 0.31 · similar-styles: form ok; ssim 0.32
- 768: topbar-search: form ok; ssim 0.56 · page-header: form ok; ssim 0.51 · kpis: form ok; ssim 0.29 · order-wizard: form ok; ssim 0.49 · wizard-steps: form ok; ssim 0.44 · coding-validation: form ok; ssim 0.39 · similar-styles: form ok; ssim -0.00
- 390: topbar: form ok; ssim 0.60 · page-header: form ok; ssim 0.52 · kpis: form ok; ssim 0.22 · order-wizard: form ok; ssim 0.52 · wizard-steps: form ok; ssim 0.30 · coding-validation: form ok; ssim 0.29 · similar-styles: form ok; ssim 0.14

Style checks at 1440: side-menu-icons ok (menu visible, 12 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 33 — تغییرات سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.6% | 100.0% |
| 1180 | 95.5% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 80.0% | 100.0% |
| 768 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.1% | 100.0% |
| 390 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.1% | 100.0% |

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
| change-list (فهرست درخواست‌ها) | ok | 0.94 |  |
| change-compare (مقایسه قبل و بعد و گیت‌های تأیید) | ok | 0.94 |  |
| revision-effectivity (قاعده اثرپذیری Revision بر مقدار) [PHASE_04 / PHASE_05] | ok | 0.70 | later phase: honest «در دست ساخت» in place · 1180: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.44 · topbar-date: form ok; ssim 0.15 · page-header: form ok; ssim 0.27 · kpis: form ok; ssim 0.09 · change-list: form ok; ssim 0.58 · change-compare: form ok; ssim 0.47
- 1180: topbar: form ok; ssim 0.50 · page-header: form ok; ssim 0.18 · kpis: form ok; ssim 0.14 · change-list: form ok; ssim 0.58 · change-compare: form ok; ssim 0.40
- 768: topbar-search: form ok; ssim 0.56 · page-header: form ok; ssim 0.25 · kpis: form ok; ssim 0.28 · change-list: form ok; ssim 0.45 · change-compare: form ok; ssim 0.54 · revision-effectivity: form ok; ssim 0.56
- 390: topbar: form ok; ssim 0.58 · page-header: form ok; ssim 0.28 · kpis: form ok; ssim 0.33 · change-list: form ok; ssim 0.23 · change-compare: form ok; ssim 0.44 · revision-effectivity: form ok; ssim 0.47

Style checks at 1440: side-menu-icons ok (menu visible, 12 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

