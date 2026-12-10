# PHASE_02 UI fidelity baseline (DEC-061)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `ddb149428ca9` · 2026-12-10 · browser channel msedge · threshold 95.0% at every width.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 01 مرکز کنترل سریال — نمای خلاصه (hand spec) | 96.0% | 95.9% | 96.0% | 95.8% | 95.8% | yes |
| 02 مرکز کنترل سریال — تب سفارش (hand spec) | 96.3% | 96.1% | 95.7% | 96.0% | 95.7% | yes |
| 04 ردیابی محصولات و استایل‌ها | 96.4% | 96.5% | 95.3% | 96.1% | 95.3% | yes |
| 29 ثبت سفارش و کدگذاری | 98.0% | 98.3% | 97.9% | 97.8% | 97.8% | yes |
| 33 تغییرات سفارش | 97.6% | 95.5% | 98.4% | 97.9% | 95.5% | yes |
| 07 استخراج و شناسایی تیغه از DXF | 97.5% | 97.2% | 96.7% | 96.1% | 96.1% | yes |
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 97.0% | 96.8% | 95.9% | 90.0% | 90.0% | no |
| 09 پرونده فنی و سوابق تیغه | 95.9% | 95.5% | 96.3% | 95.5% | 95.5% | yes |
| 10 درخواست ساخت و پیگیری تأمین تیغه | 96.1% | 95.6% | 96.0% | 95.9% | 95.6% | yes |
| 11 بانک کلیشه‌ها و کنترل مشخصات | 97.1% | 96.8% | 96.0% | 97.0% | 96.0% | yes |
| 12 پرونده فنی و گردش تأیید کلیشه | 96.4% | 96.1% | 96.1% | 95.4% | 95.4% | yes |
| 13 مدیریت مقر و جیگ (hand spec) | 96.0% | 95.4% | 95.6% | 95.3% | 95.3% | yes |
| 14 نقشه و عملیات لیویس (hand spec) | 96.9% | 96.4% | 95.7% | 95.5% | 95.5% | yes |
| 17 بسته فنی و آزادسازی مهندسی (hand spec) | 96.7% | 96.5% | 95.8% | 96.2% | 95.8% | yes |

## Page 01 — مرکز کنترل سریال — نمای خلاصه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.6% | 100.0% |
| 1180 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.5% | 100.0% |
| 768 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.6% | 100.0% |
| 390 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.9% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.53 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.57 · topbar-date: form ok; ssim 0.09 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.24 · tabs: form ok; ssim 0.44 · side-panel: form ok; ssim 0.25 · summary-cards: form ok; ssim 0.11 · events: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.53 · topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim 0.17 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.22 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.45 · side-panel: form ok; ssim 0.25 · summary-cards: form ok; ssim 0.10 · events: form ok; ssim 0.27
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.48 · side-panel: form ok; ssim 0.28 · summary-cards: form ok; ssim 0.14 · active-problems: form ok; ssim 0.47
- 390: serial-header: form ok; ssim 0.33 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.49 · summary-cards: form ok; ssim -0.02 · active-problems: form ok; ssim 0.40

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 02 — مرکز کنترل سریال — تب سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.1% | 100.0% |
| 1180 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.0% | 100.0% |
| 768 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.2% | 100.0% |
| 390 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.8% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.57 · topbar-date: form ok; ssim 0.09 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.44 · side-panel: form ok; ssim 0.27 · order-tab: form ok; ssim 0.20
- 1180: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim 0.17 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.43 · date-cards: form ok; ssim 0.22 · stage-flow: form ok; ssim 0.22 · tabs: form ok; ssim 0.42 · side-panel: form ok; ssim 0.27 · order-tab: form ok; ssim 0.22
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.48 · side-panel: form ok; ssim 0.29 · order-tab: form ok; ssim 0.19
- 390: serial-header: form ok; ssim 0.33 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.49 · order-tab: form ok; ssim 0.09

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 04 — ردیابی محصولات و استایل‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.2% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.4% | 100.0% |
| 768 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.7% | 100.0% |
| 390 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.2% | 100.0% |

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

- 1440: topbar-date: form ok; ssim 0.08 · kpis: form ok; ssim 0.04 · filters: form ok; ssim 0.14 · product-card: form ok; ssim 0.42 · product-styles: form ok; ssim 0.21 · serial-table: form ok; ssim 0.12 · stage-distribution: form ok; ssim 0.33 · events: form ok; ssim 0.45
- 1180: topbar-date: form ok; ssim 0.08 · kpis: form ok; ssim 0.15 · filters: form ok; ssim 0.06 · product-card: form ok; ssim 0.42 · product-styles: form ok; ssim 0.14 · serial-table: form ok; ssim 0.11 · stage-distribution: form ok; ssim 0.33
- 768: topbar: form ok; ssim 0.22 · topbar-date: form ok; ssim 0.08 · page-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim -0.00 · filters: form ok; ssim 0.14 · product-card: form ok; ssim 0.36 · product-styles: form ok; ssim 0.31 · serial-table: form ok; ssim 0.18 · stage-distribution: form ok; ssim 0.22 · events: form ok; ssim 0.44
- 390: topbar: form ok; ssim 0.43 · header-actions: form ok; ssim 0.29 · kpis: form ok; ssim 0.24 · product-card: form ok; ssim 0.45 · product-styles: form ok; ssim 0.16 · serial-table: form ok; ssim 0.22 · stage-distribution: form ok; ssim 0.27 · events: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 21px vs mockup 21px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 29 — ثبت سفارش و کدگذاری

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.7% | 100.0% |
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

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 33 — تغییرات سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.8% | 100.0% |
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
| change-list (فهرست درخواست‌ها) | ok | 0.97 |  |
| change-compare (مقایسه قبل و بعد و گیت‌های تأیید) | ok | 0.97 |  |
| revision-effectivity (قاعده اثرپذیری Revision بر مقدار) [PHASE_04 / PHASE_05] | ok | 0.86 | later phase: honest «در دست ساخت» in place · 1180: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.44 · topbar-date: form ok; ssim 0.15 · page-header: form ok; ssim 0.27 · kpis: form ok; ssim 0.09 · change-list: form ok; ssim 0.58 · change-compare: form ok; ssim 0.47
- 1180: topbar: form ok; ssim 0.50 · page-header: form ok; ssim 0.18 · kpis: form ok; ssim 0.14 · change-list: form ok; ssim 0.58 · change-compare: form ok; ssim 0.40
- 768: topbar-search: form ok; ssim 0.56 · page-header: form ok; ssim 0.25 · kpis: form ok; ssim 0.28 · change-list: form ok; ssim 0.45 · change-compare: form ok; ssim 0.54 · revision-effectivity: form ok; ssim 0.56
- 390: topbar: form ok; ssim 0.58 · page-header: form ok; ssim 0.28 · kpis: form ok; ssim 0.33 · change-list: form ok; ssim 0.23 · change-compare: form ok; ssim 0.44 · revision-effectivity: form ok; ssim 0.47

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 07 — استخراج و شناسایی تیغه از DXF

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.3% | 100.0% |
| 1180 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.9% | 100.0% |
| 768 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.0% | 100.0% |
| 390 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.7% | 100.0% |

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
| source-settings (۱. منبع فایل و تنظیمات استخراج) | ok | 0.99 |  |
| geometry-preview (۲. پیش‌نمایش هندسه DXF) | ok | 0.97 |  |
| candidates (۳. موارد شناسایی‌شده برای بررسی مهندسی) | ok | 0.70 |  |
| control-steps (۴. مراحل کنترل قبل از ثبت تیغه) | ok | 0.69 |  |
| run-warnings (هشدارها و پوشش اجرای استخراج (جای §5)) | ok | 0.69 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: page-header: form ok; ssim 0.57 · header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.30 · kpis: form ok; ssim -0.00 · source-settings: form ok; ssim 0.26 · geometry-preview: form ok; ssim 0.10 · run-warnings: form ok; ssim 0.46
- 1180: page-header: form ok; ssim 0.57 · header-actions: form ok; ssim 0.57 · page-tabs: form ok; ssim 0.20 · kpis: form ok; ssim 0.07 · source-settings: form ok; ssim 0.32 · geometry-preview: form ok; ssim 0.03 · candidates: form ok; ssim 0.57 · control-steps: form ok; ssim 0.52 · run-warnings: form ok; ssim 0.35
- 768: topbar: form ok; ssim 0.55 · page-header: form ok; ssim 0.51 · header-actions: form ok; ssim 0.57 · page-tabs: form ok; ssim 0.50 · kpis: form ok; ssim -0.03 · source-settings: form ok; ssim 0.24 · geometry-preview: form ok; ssim 0.24 · candidates: form ok; ssim 0.09 · control-steps: form ok; ssim 0.58 · run-warnings: form ok; ssim 0.13
- 390: topbar: form ok; ssim 0.51 · page-header: form ok; ssim 0.55 · header-actions: form ok; ssim 0.56 · page-tabs: form ok; ssim 0.39 · kpis: form ok; ssim 0.08 · source-settings: form ok; ssim 0.30 · geometry-preview: form ok; ssim 0.19 · candidates: form ok; ssim 0.00 · control-steps: form ok; ssim 0.45 · run-warnings: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 08 — بانک تیغه‌ها و کدگذاری راهکاران

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.0% | 100.0% |
| 1180 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.2% | 100.0% |
| 768 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.1% | 100.0% |
| 390 | 90.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 0.0% | 100.0% |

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
| responsibilities (۴. مسئولیت واحدها) | ok | 0.87 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: page-header: form ok; ssim 0.60 · header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.24 · kpis: form ok; ssim -0.07 · die-list: form ok; ssim 0.28 · selected-die: form ok; ssim 0.31 · coding-steps: form ok; ssim 0.03
- 1180: page-header: form ok; ssim 0.60 · header-actions: form ok; ssim 0.57 · page-tabs: form ok; ssim 0.12 · kpis: form ok; ssim 0.09 · die-list: form ok; ssim 0.10 · selected-die: form ok; ssim 0.37 · coding-steps: form ok; ssim 0.07 · responsibilities: form ok; ssim 0.59
- 768: topbar: form ok; ssim 0.52 · page-header: form ok; ssim 0.28 · header-actions: form ok; ssim 0.49 · page-tabs: form ok; ssim 0.21 · kpis: form ok; ssim 0.13 · die-list: form ok; ssim 0.04 · selected-die: form ok; ssim 0.41 · coding-steps: form ok; ssim 0.01
- 390: die-list: form ok; ssim 0.00 · selected-die: form ok; ssim 0.00

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 09 — پرونده فنی و سوابق تیغه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.9% | 100.0% |
| 1180 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 55.2% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.5% | 100.0% |
| 390 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 54.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.88 |  |
| topbar-search (جستجوی سراسری) | ok | 0.98 |  |
| topbar-date (تاریخ امروز) | ok | 0.97 |  |
| topbar-user (کاربر) | ok | 0.90 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.79 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.98 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.74 |  |
| technical-view (نمای فنی و فایل‌های تیغه) | ok | 0.94 |  |
| identity-card (شناسنامه فنی و تطبیق کد راهکاران) | ok | 0.94 |  |
| relations (ارتباط تیغه با محصولات، استایل‌ها و سریال‌ها) | ok | 0.86 |  |
| physical-copies (نسخه‌های فیزیکی و نگهداری در انبارک) | ok | 0.86 |  |
| history (Revision، سوابق تصمیم و رخدادها) | ok | 0.81 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.55 · topbar-date: form ok; ssim -0.09 · page-header: form ok; ssim 0.15 · header-actions: form ok; ssim 0.32 · kpis: form ok; ssim 0.14 · technical-view: form ok; ssim 0.29 · identity-card: form ok; ssim 0.24 · relations: form ok; ssim 0.48 · physical-copies: form ok; ssim 0.04 · history: form ok; ssim 0.58
- 1180: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim -0.09 · page-header: form ok; ssim 0.15 · header-actions: form ok; ssim 0.33 · kpis: form ok; ssim 0.26 · technical-view: form ok; ssim 0.28 · identity-card: form ok; ssim 0.22 · relations: form ok; ssim 0.32 · physical-copies: form ok; ssim -0.10 · history: form ok; ssim 0.48
- 768: header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.19 · technical-view: form ok; ssim 0.33 · identity-card: form ok; ssim 0.23 · relations: form ok; ssim 0.44 · physical-copies: form ok; ssim 0.02 · history: form ok; ssim 0.27
- 390: topbar: form ok; ssim 0.40 · header-actions: form ok; ssim 0.03 · kpis: form ok; ssim 0.26 · technical-view: form ok; ssim 0.41 · identity-card: form ok; ssim 0.18 · relations: form ok; ssim 0.41 · physical-copies: form ok; ssim 0.16 · history: form ok; ssim 0.25

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 26px vs mockup 26px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 10 — درخواست ساخت و پیگیری تأمین تیغه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.8% | 100.0% |
| 1180 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.3% | 100.0% |
| 768 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.6% | 100.0% |
| 390 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.1% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.88 |  |
| topbar-search (جستجوی سراسری) | ok | 0.98 |  |
| topbar-date (تاریخ امروز) | ok | 0.97 |  |
| topbar-user (کاربر) | ok | 0.90 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.64 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.98 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.51 |  |
| stage-flow (جریان شش‌مرحله‌ای ساخت تیغه) | ok | 0.66 |  |
| requests (لیست درخواست‌های ساخت و تعمیر) | ok | 0.82 |  |
| rahkaran-docs (تطبیق با اسناد رسمی راهکاران) [PHASE_06] | ok | 0.67 | later phase: honest «در دست ساخت» in place |
| request-detail (جزئیات درخواست انتخاب‌شده و ثبت پیگیری) | ok | 0.91 |  |
| promise-history (تاریخچه وعده و تحویل) | ok | 0.67 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim -0.09 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim 0.03 · requests: form ok; ssim 0.25 · rahkaran-docs: form ok; ssim 0.12 · request-detail: form ok; ssim 0.42 · promise-history: form ok; ssim 0.05
- 1180: topbar: form ok; ssim 0.49 · topbar-date: form ok; ssim -0.09 · page-header: form ok; ssim 0.19 · header-actions: form ok; ssim 0.10 · kpis: form ok; ssim 0.10 · requests: form ok; ssim 0.30 · rahkaran-docs: form ok; ssim 0.13 · request-detail: form ok; ssim 0.46 · promise-history: form ok; ssim 0.23
- 768: page-header: form ok; ssim 0.10 · header-actions: form ok; ssim 0.06 · kpis: form ok; ssim 0.04 · requests: form ok; ssim 0.23 · rahkaran-docs: form ok; ssim 0.13 · request-detail: form ok; ssim 0.55 · promise-history: form ok; ssim 0.19
- 390: topbar: form ok; ssim 0.39 · kpis: form ok; ssim 0.06 · stage-flow: form ok; ssim 0.27 · requests: form ok; ssim 0.18 · rahkaran-docs: form ok; ssim 0.25 · request-detail: form ok; ssim 0.53 · promise-history: form ok; ssim 0.05

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 26px vs mockup 26px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 11 — بانک کلیشه‌ها و کنترل مشخصات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.1% | 100.0% |
| 1180 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.7% | 100.0% |
| 768 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.4% | 100.0% |
| 390 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.5% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.87 |  |
| topbar-search (جستجوی سراسری) | ok | 0.98 |  |
| topbar-user (کاربر) | ok | 0.93 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.99 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.96 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.99 |  |
| cliche-list (فهرست کلیشه‌ها) | ok | 0.99 |  |
| conflict-centre (مرکز مغایرت داده) | ok | 0.94 |  |
| process-relations (ارتباط با فرآیندها) | ok | 0.92 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.49 · topbar-search: form ok; ssim 0.56 · header-actions: form ok; ssim 0.51 · kpis: form ok; ssim -0.10 · cliche-list: form ok; ssim 0.24 · conflict-centre: form ok; ssim 0.38 · process-relations: form ok; ssim 0.29
- 1180: topbar: form ok; ssim 0.53 · topbar-search: form ok; ssim 0.58 · header-actions: form ok; ssim 0.51 · kpis: form ok; ssim -0.07 · cliche-list: form ok; ssim 0.23 · conflict-centre: form ok; ssim 0.39 · process-relations: form ok; ssim 0.21
- 768: topbar-search: form ok; ssim 0.49 · page-header: form ok; ssim 0.32 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.21 · cliche-list: form ok; ssim 0.17 · conflict-centre: form ok; ssim 0.39 · process-relations: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.49 · kpis: form ok; ssim 0.20 · cliche-list: form ok; ssim 0.12 · conflict-centre: form ok; ssim 0.43 · process-relations: form ok; ssim 0.34

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 12 — پرونده فنی و گردش تأیید کلیشه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.9% | 100.0% |
| 1180 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.0% | 100.0% |
| 768 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.7% | 100.0% |
| 390 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.87 |  |
| topbar-search (جستجوی سراسری) | ok | 0.98 |  |
| topbar-user (کاربر) | ok | 0.93 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.68 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.97 |  |
| approval-flow (نوار هویت و گردش شش‌مرحله‌ای) | ok | 0.64 |  |
| preview (نمای کلیشه و فایل فنی) | ok | 0.91 |  |
| specs (مشخصات اصلی و کد کلیشه) | ok | 0.90 |  |
| checklist (الزامات فنی و کنترل تأیید) | ok | 0.89 |  |
| history (سوابق و تأییدهای کلیشه) | ok | 0.86 |  |
| physical-copies (نسخه‌های فیزیکی در انبارک) | ok | 0.85 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.49 · topbar-search: form ok; ssim 0.56 · page-header: form ok; ssim 0.29 · header-actions: form ok; ssim 0.21 · approval-flow: form ok; ssim 0.23 · preview: form ok; ssim 0.35 · specs: form ok; ssim 0.28 · checklist: form ok; ssim 0.28 · history: form ok; ssim 0.45 · physical-copies: form ok; ssim 0.27
- 1180: topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.58 · page-header: form ok; ssim 0.29 · header-actions: form ok; ssim 0.20 · approval-flow: form ok; ssim 0.19 · preview: form ok; ssim 0.39 · specs: form ok; ssim 0.31 · checklist: form ok; ssim 0.26 · history: form ok; ssim 0.45 · physical-copies: form ok; ssim 0.22
- 768: topbar-search: form ok; ssim 0.49 · header-actions: form ok; ssim 0.26 · approval-flow: form ok; ssim 0.29 · preview: form ok; ssim 0.25 · specs: form ok; ssim 0.28 · checklist: form ok; ssim 0.32 · history: form ok; ssim 0.24 · physical-copies: form ok; ssim 0.08
- 390: topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.50 · approval-flow: form ok; ssim 0.17 · preview: form ok; ssim 0.28 · specs: form ok; ssim 0.20 · checklist: form ok; ssim 0.20 · history: form ok; ssim 0.14 · physical-copies: form ok; ssim 0.11

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 13 — مدیریت مقر و جیگ

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.6% | 100.0% |
| 1180 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.8% | 100.0% |
| 768 | 95.6% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 56.6% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.2% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.93 |  |
| topbar (نوار بالا) | ok | 0.93 |  |
| topbar-search (جستجوی سراسری) | ok | 0.97 |  |
| topbar-date (تاریخ امروز) | ok | 0.88 |  |
| topbar-user (کاربر) | ok | 0.92 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.93 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.87 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.82 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| filters (نوار فیلتر) | ok | 0.75 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.91 |  |
| visual (شماتیک و مشخصات مقر) | ok | 0.92 |  |
| table (جدول مقرها و نسخه‌ها) | ok | 0.91 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.87 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.87 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.20 · topbar-search: form ok; ssim -0.04 · topbar-date: form ok; ssim 0.31 · page-header: form ok; ssim 0.36 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim 0.09 · filters: form ok; ssim 0.49 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.43 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.58 · process: form ok; ssim 0.30
- 1180: topbar: form ok; ssim 0.20 · topbar-search: form ok; ssim -0.14 · topbar-date: form ok; ssim 0.43 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.26 · header-actions: form ok; ssim 0.54 · page-chips: form ok; ssim 0.34 · kpis: form ok; ssim 0.08 · filters: form ok; ssim 0.29 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.41 · table: form ok; ssim 0.03 · tasks: form ok; ssim 0.55 · process: form ok; ssim 0.29
- 768: topbar: form ok; ssim 0.29 · topbar-search: form ok; ssim -0.14 · page-header: form ok; ssim 0.37 · header-actions: form ok; ssim 0.19 · page-chips: form ok; ssim 0.29 · kpis: form ok; ssim 0.52 · filters: form ok; ssim 0.36 · qa-gate: form ok; ssim 0.50 · visual: form ok; ssim 0.31 · table: form ok; ssim 0.15 · tasks: form ok; ssim 0.57 · process: form ok; ssim 0.26
- 390: topbar: form ok; ssim 0.40 · topbar-search: form ok; ssim -0.10 · page-header: form ok; ssim 0.27 · header-actions: form ok; ssim 0.28 · page-chips: form ok; ssim 0.36 · kpis: form ok; ssim 0.45 · filters: form ok; ssim 0.13 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.20 · table: form ok; ssim 0.28 · tasks: form ok; ssim 0.50 · process: form ok; ssim 0.31

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 14 — نقشه و عملیات لیویس

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.2% | 100.0% |
| 1180 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.6% | 100.0% |
| 768 | 95.7% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 57.7% | 100.0% |
| 390 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 54.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.93 |  |
| topbar (نوار بالا) | ok | 0.93 |  |
| topbar-search (جستجوی سراسری) | ok | 0.97 |  |
| topbar-date (تاریخ امروز) | ok | 0.88 |  |
| topbar-user (کاربر) | ok | 0.92 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.93 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.87 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.82 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| filters (نوار فیلتر) | ok | 0.75 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.91 |  |
| visual (نواحی لیویس روی قطعه) | ok | 0.92 |  |
| table (جدول نواحی لیویس) | ok | 0.90 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.85 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.85 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.07 · topbar-date: form ok; ssim 0.21 · topbar-user: form ok; ssim 0.51 · page-header: form ok; ssim 0.54 · kpis: form ok; ssim 0.15 · filters: form ok; ssim 0.56 · qa-gate: form ok; ssim 0.39 · visual: form ok; ssim 0.39 · table: form ok; ssim 0.30 · process: form ok; ssim 0.51
- 1180: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim -0.01 · topbar-date: form ok; ssim 0.33 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim 0.17 · filters: form ok; ssim 0.45 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.38 · table: form ok; ssim 0.33 · tasks: form ok; ssim 0.50 · process: form ok; ssim 0.47
- 768: topbar: form ok; ssim 0.32 · topbar-search: form ok; ssim -0.00 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.42 · header-actions: form ok; ssim 0.02 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim 0.47 · filters: form ok; ssim 0.29 · qa-gate: form ok; ssim 0.47 · visual: form ok; ssim 0.23 · table: form ok; ssim 0.39 · tasks: form ok; ssim 0.57 · process: form ok; ssim 0.36
- 390: topbar: form ok; ssim 0.36 · topbar-search: form ok; ssim 0.03 · topbar-user: form ok; ssim 0.51 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.22 · page-chips: form ok; ssim 0.32 · kpis: form ok; ssim 0.37 · filters: form ok; ssim 0.42 · qa-gate: form ok; ssim 0.39 · visual: form ok; ssim 0.31 · table: form ok; ssim 0.30 · tasks: form ok; ssim 0.12 · process: form ok; ssim 0.47

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 17 — بسته فنی و آزادسازی مهندسی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.0% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.7% | 100.0% |
| 768 | 95.8% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 58.8% | 100.0% |
| 390 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.4% | 100.0% |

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
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.93 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.76 |  |
| filters (نوار فیلتر) | ok | 0.55 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.89 |  |
| visual (Manifest بسته فنی) | ok | 0.90 |  |
| table (نسخه‌های داخل بسته) | ok | 0.91 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.63 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.63 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.45 · topbar-search: form ok; ssim 0.27 · topbar-date: form ok; ssim 0.25 · header-actions: form ok; ssim 0.48 · kpis: form ok; ssim 0.03 · filters: form ok; ssim 0.31 · qa-gate: form ok; ssim 0.33 · visual: form ok; ssim 0.21 · table: form ok; ssim 0.21 · process: form ok; ssim 0.49
- 1180: topbar: form ok; ssim 0.48 · topbar-search: form ok; ssim 0.20 · topbar-date: form ok; ssim 0.21 · topbar-user: form ok; ssim 0.57 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim 0.01 · filters: form ok; ssim 0.46 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.11 · table: form ok; ssim 0.21 · process: form ok; ssim 0.46
- 768: topbar: form ok; ssim 0.46 · topbar-search: form ok; ssim 0.16 · page-header: form ok; ssim 0.39 · header-actions: form ok; ssim 0.25 · page-chips: form ok; ssim 0.38 · kpis: form ok; ssim 0.44 · filters: form ok; ssim 0.31 · qa-gate: form ok; ssim 0.35 · visual: form ok; ssim 0.09 · table: form ok; ssim 0.19 · process: form ok; ssim 0.36
- 390: topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.13 · header-actions: form ok; ssim 0.43 · page-chips: form ok; ssim 0.49 · kpis: form ok; ssim 0.24 · filters: form ok; ssim 0.45 · qa-gate: form ok; ssim 0.30 · visual: form ok; ssim 0.03 · table: form ok; ssim 0.23 · tasks: form ok; ssim 0.39 · process: form ok; ssim 0.47

Style checks at 1440: side-menu-icons ok (menu visible, 19 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

