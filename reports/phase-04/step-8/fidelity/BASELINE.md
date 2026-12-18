# PHASE_02 UI fidelity baseline (DEC-061)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `715eb723be35` · 2026-12-18 · browser channel chromium · threshold 95.0% at every width.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 01 مرکز کنترل سریال — نمای خلاصه (hand spec) | 95.9% | 95.7% | 95.8% | 95.7% | 95.7% | yes |
| 02 مرکز کنترل سریال — تب سفارش (hand spec) | 96.2% | 96.0% | 95.8% | 95.9% | 95.8% | yes |
| 04 ردیابی محصولات و استایل‌ها | 96.6% | 96.7% | 95.1% | 95.9% | 95.1% | yes |
| 29 ثبت سفارش و کدگذاری | 98.2% | 98.4% | 97.9% | 97.6% | 97.6% | yes |
| 33 تغییرات سفارش | 98.0% | 95.7% | 98.8% | 95.7% | 95.7% | yes |
| 07 استخراج و شناسایی تیغه از DXF | 97.7% | 97.2% | 97.5% | 96.0% | 96.0% | yes |
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 96.8% | 96.8% | 96.2% | 87.7% | 87.7% | no |
| 09 پرونده فنی و سوابق تیغه | 96.1% | 95.7% | 96.3% | 95.4% | 95.4% | yes |
| 10 درخواست ساخت و پیگیری تأمین تیغه | 96.2% | 96.5% | 96.3% | 94.8% | 94.8% | no |
| 11 بانک کلیشه‌ها و کنترل مشخصات | 97.2% | 97.0% | 96.9% | 96.9% | 96.9% | yes |
| 12 پرونده فنی و گردش تأیید کلیشه | 96.8% | 96.6% | 96.3% | 94.8% | 94.8% | no |
| 13 مدیریت مقر و جیگ (hand spec) | 95.9% | 95.4% | 95.6% | 95.4% | 95.4% | yes |
| 14 نقشه و عملیات لیویس (hand spec) | 96.8% | 96.2% | 95.8% | 95.4% | 95.4% | yes |
| 17 بسته فنی و آزادسازی مهندسی (hand spec) | 97.2% | 96.7% | 95.7% | 96.3% | 95.7% | yes |
| 05 برگه تولید پویا PRD.Form | 93.7% | 91.5% | 92.4% | 91.2% | 91.2% | no |
| 06 فهرست قطعات برش listGH | 94.1% | 91.0% | 92.4% | 81.0% | 81.0% | no |
| 15 ویرایشگر BOM و کنترل معنایی (hand spec) | 96.8% | 94.8% | 95.8% | 95.8% | 94.8% | no |
| 16 مسیر عملیات و OPC (hand spec) | 93.6% | 93.6% | 94.6% | 91.9% | 91.9% | no |

## Page 01 — مرکز کنترل سریال — نمای خلاصه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.6% | 100.0% |
| 1180 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.6% | 100.0% |
| 768 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.9% | 100.0% |
| 390 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.2% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.87 |  |
| topbar (نوار بالا) | ok | 0.90 |  |
| topbar-search (جستجوی سراسری) | ok | 0.53 |  |
| topbar-date (تاریخ امروز) | ok | 0.80 |  |
| topbar-user (کاربر) | ok | 0.87 |  |
| serial-header (سربرگ سریال (شماره، محصول، کد، مشتری، وضعیت، تعداد)) | ok | 0.77 |  |
| header-actions (دکمه‌های اقدام سریال (تصمیم برنامه‌ریزی، تغییر اولویت، Fast Track، سناریو، بیشتر)) [PHASE_05] | ok | 0.74 | later phase: honest «در دست ساخت» in place |
| date-cards (کارت‌های تعهد / پیش‌بینی / اختلاف) [PHASE_05] | ok | 0.79 | later phase: honest «در دست ساخت» in place |
| stage-flow (مراحل تولید سریال) [PHASE_03 … PHASE_09] | ok | 0.76 | later phase: honest «در دست ساخت» in place |
| tabs (زبانه‌های مرکز کنترل سریال) | ok | 0.72 |  |
| side-panel (تصمیم‌ها و پیگیری‌ها / تسک‌ها / ریسک‌ها) | ok | 0.88 |  |
| summary-cards (کارت‌های خلاصه (پیشرفت، موقعیت، مشکلات، آمادگی مواد، کیفیت)) [PHASE_06 … PHASE_09] | ok | 0.95 | later phase: honest «در دست ساخت» in place |
| events (تاریخچه رویدادها) | ok | 0.91 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.54 · topbar-date: form ok; ssim 0.03 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.46 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.45 · side-panel: form ok; ssim 0.24 · summary-cards: form ok; ssim 0.11 · events: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.53 · topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.37 · topbar-date: form ok; ssim 0.10 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.44 · date-cards: form ok; ssim 0.21 · stage-flow: form ok; ssim 0.28 · tabs: form ok; ssim 0.39 · side-panel: form ok; ssim 0.20 · summary-cards: form ok; ssim 0.11 · events: form ok; ssim 0.22
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.47 · side-panel: form ok; ssim 0.28 · summary-cards: form ok; ssim 0.14 · active-problems: form ok; ssim 0.42
- 390: serial-header: form ok; ssim 0.33 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.47 · summary-cards: form ok; ssim -0.02 · active-problems: form ok; ssim 0.40

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 02 — مرکز کنترل سریال — تب سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.1% | 100.0% |
| 1180 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.3% | 100.0% |
| 768 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.5% | 100.0% |
| 390 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.5% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.87 |  |
| topbar (نوار بالا) | ok | 0.90 |  |
| topbar-search (جستجوی سراسری) | ok | 0.53 |  |
| topbar-date (تاریخ امروز) | ok | 0.80 |  |
| topbar-user (کاربر) | ok | 0.87 |  |
| serial-header (سربرگ سریال (شماره، محصول، کد، مشتری، وضعیت، تعداد)) | ok | 0.77 |  |
| header-actions (دکمه‌های اقدام سریال (تصمیم برنامه‌ریزی، تغییر اولویت، Fast Track، سناریو، بیشتر)) [PHASE_05] | ok | 0.74 | later phase: honest «در دست ساخت» in place |
| date-cards (کارت‌های تعهد / پیش‌بینی / اختلاف) [PHASE_05] | ok | 0.79 | later phase: honest «در دست ساخت» in place |
| stage-flow (مراحل تولید سریال) [PHASE_03 … PHASE_09] | ok | 0.76 | later phase: honest «در دست ساخت» in place |
| tabs (زبانه‌های مرکز کنترل سریال) | ok | 0.72 |  |
| side-panel (تصمیم‌ها و پیگیری‌ها / تسک‌ها / ریسک‌ها) | ok | 0.74 |  |
| order-tab (محتوای تب سفارش (سربرگ سفارش، ردیف‌ها، Snapshot، نسخه‌ها، مرجع‌های خارجی، خط زمانی)) | ok | 0.76 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.54 · topbar-date: form ok; ssim 0.03 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.46 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.46 · side-panel: form ok; ssim 0.27 · order-tab: form ok; ssim 0.21
- 1180: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.37 · topbar-date: form ok; ssim 0.10 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.44 · date-cards: form ok; ssim 0.21 · stage-flow: form ok; ssim 0.28 · tabs: form ok; ssim 0.39 · side-panel: form ok; ssim 0.26 · order-tab: form ok; ssim 0.19
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.47 · side-panel: form ok; ssim 0.29 · order-tab: form ok; ssim 0.19
- 390: serial-header: form ok; ssim 0.33 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.47 · order-tab: form ok; ssim 0.09

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 04 — ردیابی محصولات و استایل‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.2% | 100.0% |
| 1180 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.4% | 100.0% |
| 768 | 95.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 50.9% | 100.0% |
| 390 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.7% | 100.0% |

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

- 1440: topbar-date: form ok; ssim 0.11 · kpis: form ok; ssim -0.02 · filters: form ok; ssim 0.24 · product-card: form ok; ssim 0.44 · product-styles: form ok; ssim 0.23 · serial-table: form ok; ssim 0.14 · stage-distribution: form ok; ssim 0.32 · events: form ok; ssim 0.48
- 1180: topbar-date: form ok; ssim 0.10 · kpis: form ok; ssim 0.18 · filters: form ok; ssim 0.12 · product-card: form ok; ssim 0.43 · product-styles: form ok; ssim 0.16 · serial-table: form ok; ssim 0.12 · stage-distribution: form ok; ssim 0.34
- 768: topbar: form ok; ssim 0.18 · topbar-date: form ok; ssim 0.11 · page-header: form ok; ssim 0.42 · header-actions: form ok; ssim 0.45 · kpis: form ok; ssim -0.03 · filters: form ok; ssim 0.14 · product-card: form ok; ssim 0.36 · product-styles: form ok; ssim 0.30 · serial-table: form ok; ssim 0.18 · stage-distribution: form ok; ssim 0.21 · events: form ok; ssim 0.43
- 390: topbar: form ok; ssim 0.42 · page-header: form ok; ssim 0.47 · header-actions: form ok; ssim 0.29 · kpis: form ok; ssim 0.23 · filters: form ok; ssim 0.57 · product-card: form ok; ssim 0.45 · product-styles: form ok; ssim 0.14 · serial-table: form ok; ssim 0.21 · stage-distribution: form ok; ssim 0.26 · events: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 21px vs mockup 21px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 29 — ثبت سفارش و کدگذاری

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.8% | 100.0% |
| 1180 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.8% | 100.0% |
| 768 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.0% | 100.0% |
| 390 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.4% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.63 |  |
| topbar-date (تاریخ امروز) | ok | 0.72 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.87 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.87 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.93 |  |
| order-wizard (فرم مرحله‌ای ثبت سفارش) | ok | 0.96 |  |
| wizard-steps (مراحل فرم) | ok | 0.73 |  |
| coding-validation (کدگذاری راهکاران و اعتبارسنجی) | ok | 0.96 |  |
| similar-styles (بررسی استایل‌های موجود) | ok | 0.73 |  |
| pre-checks (کنترل‌های داده پیش از ثبت) | ok | 0.73 |  |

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
| 390 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 81.9% | 100.0% |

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
| revision-effectivity (قاعده اثرپذیری Revision بر مقدار) [PHASE_04 / PHASE_05] | ok | 0.87 | later phase: honest «در دست ساخت» in place · 1180: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.18 · page-header: form ok; ssim 0.41 · kpis: form ok; ssim 0.16 · change-list: form ok; ssim 0.53 · change-compare: form ok; ssim 0.50
- 1180: topbar: form ok; ssim 0.53 · page-header: form ok; ssim 0.24 · kpis: form ok; ssim 0.13 · change-compare: form ok; ssim 0.44
- 768: topbar-search: form ok; ssim 0.60 · page-header: form ok; ssim 0.41 · kpis: form ok; ssim 0.29 · change-list: form ok; ssim 0.44 · change-compare: form ok; ssim 0.56 · revision-effectivity: form ok; ssim 0.57
- 390: topbar: form ok; ssim 0.58 · page-header: form ok; ssim 0.46 · kpis: form ok; ssim 0.36 · change-list: form ok; ssim 0.17 · change-compare: form ok; ssim 0.46 · revision-effectivity: form ok; ssim 0.48

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 07 — استخراج و شناسایی تیغه از DXF

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.0% | 100.0% |
| 1180 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.1% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.8% | 100.0% |
| 390 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.5% | 100.0% |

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

- 1440: header-actions: form ok; ssim 0.59 · page-tabs: form ok; ssim 0.26 · kpis: form ok; ssim -0.06 · source-settings: form ok; ssim 0.36 · geometry-preview: form ok; ssim 0.11 · run-warnings: form ok; ssim 0.49
- 1180: header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.18 · kpis: form ok; ssim -0.02 · source-settings: form ok; ssim 0.35 · geometry-preview: form ok; ssim -0.02 · control-steps: form ok; ssim 0.55 · run-warnings: form ok; ssim 0.36
- 768: topbar: form ok; ssim 0.60 · topbar-search: form ok; ssim 0.53 · header-actions: form ok; ssim 0.60 · kpis: form ok; ssim -0.05 · source-settings: form ok; ssim 0.24 · geometry-preview: form ok; ssim 0.19 · candidates: form ok; ssim 0.51 · run-warnings: form ok; ssim 0.16
- 390: topbar: form ok; ssim 0.53 · menu-toggle: form ok; ssim 0.57 · header-actions: form ok; ssim 0.56 · page-tabs: form ok; ssim 0.33 · kpis: form ok; ssim 0.08 · source-settings: form ok; ssim 0.28 · geometry-preview: form ok; ssim 0.19 · candidates: form ok; ssim -0.04 · control-steps: form ok; ssim 0.50 · run-warnings: form ok; ssim 0.04

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 08 — بانک تیغه‌ها و کدگذاری راهکاران

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.4% | 100.0% |
| 1180 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.1% | 100.0% |
| 768 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.6% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.57 · header-actions: form ok; ssim 0.59 · page-tabs: form ok; ssim 0.14 · kpis: form ok; ssim -0.11 · die-list: form ok; ssim 0.20 · selected-die: form ok; ssim 0.34 · coding-steps: form ok; ssim 0.08
- 1180: header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.07 · kpis: form ok; ssim -0.01 · die-list: form ok; ssim 0.14 · selected-die: form ok; ssim 0.40 · coding-steps: form ok; ssim 0.14 · responsibilities: form ok; ssim 0.58
- 768: topbar: form ok; ssim 0.53 · topbar-search: form ok; ssim 0.51 · page-header: form ok; ssim 0.21 · header-actions: form ok; ssim 0.41 · page-tabs: form ok; ssim 0.47 · kpis: form ok; ssim 0.26 · die-list: form ok; ssim 0.08 · selected-die: form ok; ssim 0.33 · coding-steps: form ok; ssim 0.06
- 390: die-list: form ok; ssim 0.00 · selected-die: form ok; ssim 0.00

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 09 — پرونده فنی و سوابق تیغه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.9% | 100.0% |
| 1180 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.1% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.2% | 100.0% |
| 390 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 54.1% | 100.0% |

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
| relations (ارتباط تیغه با محصولات، استایل‌ها و سریال‌ها) | ok | 0.87 |  |
| physical-copies (نسخه‌های فیزیکی و نگهداری در انبارک) | ok | 0.87 |  |
| history (Revision، سوابق تصمیم و رخدادها) | ok | 0.81 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim -0.05 · page-header: form ok; ssim 0.31 · header-actions: form ok; ssim 0.34 · kpis: form ok; ssim 0.09 · technical-view: form ok; ssim 0.30 · identity-card: form ok; ssim 0.25 · relations: form ok; ssim 0.51 · physical-copies: form ok; ssim 0.07 · history: form ok; ssim 0.49
- 1180: topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim -0.05 · page-header: form ok; ssim 0.31 · header-actions: form ok; ssim 0.34 · kpis: form ok; ssim 0.22 · technical-view: form ok; ssim 0.30 · identity-card: form ok; ssim 0.23 · relations: form ok; ssim 0.35 · physical-copies: form ok; ssim -0.07 · history: form ok; ssim 0.37
- 768: page-header: form ok; ssim 0.59 · header-actions: form ok; ssim 0.03 · kpis: form ok; ssim 0.15 · technical-view: form ok; ssim 0.34 · identity-card: form ok; ssim 0.24 · relations: form ok; ssim 0.44 · physical-copies: form ok; ssim 0.06 · history: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.37 · page-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.07 · kpis: form ok; ssim 0.32 · technical-view: form ok; ssim 0.37 · identity-card: form ok; ssim 0.18 · relations: form ok; ssim 0.40 · physical-copies: form ok; ssim 0.18 · history: form ok; ssim 0.25

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 26px vs mockup 26px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 10 — درخواست ساخت و پیگیری تأمین تیغه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.9% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.5% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.0% | 100.0% |
| 390 | 94.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 48.0% | 100.0% |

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

- 1440: topbar-date: form ok; ssim -0.05 · page-header: form ok; ssim 0.55 · header-actions: form ok; ssim 0.43 · kpis: form ok; ssim -0.02 · requests: form ok; ssim 0.33 · rahkaran-docs: form ok; ssim 0.07 · request-detail: form ok; ssim 0.38 · promise-history: form ok; ssim 0.06
- 1180: topbar: form ok; ssim 0.54 · topbar-date: form ok; ssim -0.05 · page-header: form ok; ssim 0.54 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.06 · requests: form ok; ssim 0.28 · rahkaran-docs: form ok; ssim 0.12 · request-detail: form ok; ssim 0.42 · promise-history: form ok; ssim 0.23
- 768: page-header: form ok; ssim 0.23 · header-actions: form ok; ssim 0.10 · kpis: form ok; ssim 0.07 · requests: form ok; ssim 0.25 · rahkaran-docs: form ok; ssim 0.13 · request-detail: form ok; ssim 0.58 · promise-history: form ok; ssim 0.16
- 390: topbar: form ok; ssim 0.37 · page-header: form ok; ssim 0.44 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.07 · stage-flow: form ok; ssim 0.31 · requests: form ok; ssim 0.15 · rahkaran-docs: form ok; ssim 0.28 · request-detail: form ok; ssim 0.56 · promise-history: form ok; ssim 0.08

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 26px vs mockup 26px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 11 — بانک کلیشه‌ها و کنترل مشخصات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.3% | 100.0% |
| 1180 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.3% | 100.0% |
| 768 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.7% | 100.0% |
| 390 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.3% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.51 · topbar-search: form ok; ssim 0.58 · header-actions: form ok; ssim 0.55 · kpis: form ok; ssim -0.14 · cliche-list: form ok; ssim 0.18 · conflict-centre: form ok; ssim 0.41 · process-relations: form ok; ssim 0.31
- 1180: topbar: form ok; ssim 0.58 · topbar-search: form ok; ssim 0.57 · header-actions: form ok; ssim 0.54 · kpis: form ok; ssim -0.07 · cliche-list: form ok; ssim 0.25 · conflict-centre: form ok; ssim 0.42 · process-relations: form ok; ssim 0.24
- 768: topbar-search: form ok; ssim 0.56 · header-actions: form ok; ssim 0.15 · kpis: form ok; ssim 0.26 · cliche-list: form ok; ssim 0.10 · conflict-centre: form ok; ssim 0.43 · process-relations: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.51 · kpis: form ok; ssim 0.22 · cliche-list: form ok; ssim 0.13 · conflict-centre: form ok; ssim 0.44 · process-relations: form ok; ssim 0.37

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 12 — پرونده فنی و گردش تأیید کلیشه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.9% | 100.0% |
| 1180 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.5% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.1% | 100.0% |
| 390 | 94.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 47.9% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.51 · topbar-search: form ok; ssim 0.58 · page-header: form ok; ssim 0.43 · header-actions: form ok; ssim 0.19 · approval-flow: form ok; ssim 0.26 · preview: form ok; ssim 0.37 · specs: form ok; ssim 0.29 · checklist: form ok; ssim 0.29 · history: form ok; ssim 0.47 · physical-copies: form ok; ssim 0.30
- 1180: topbar: form ok; ssim 0.58 · topbar-search: form ok; ssim 0.57 · page-header: form ok; ssim 0.43 · header-actions: form ok; ssim 0.18 · approval-flow: form ok; ssim 0.20 · preview: form ok; ssim 0.41 · specs: form ok; ssim 0.30 · checklist: form ok; ssim 0.34 · history: form ok; ssim 0.45 · physical-copies: form ok; ssim 0.26
- 768: topbar-search: form ok; ssim 0.56 · header-actions: form ok; ssim 0.22 · approval-flow: form ok; ssim 0.32 · preview: form ok; ssim 0.29 · specs: form ok; ssim 0.23 · checklist: form ok; ssim 0.32 · history: form ok; ssim 0.28 · physical-copies: form ok; ssim 0.15
- 390: topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.39 · header-actions: form ok; ssim 0.25 · approval-flow: form ok; ssim 0.19 · preview: form ok; ssim 0.31 · specs: form ok; ssim 0.23 · checklist: form ok; ssim 0.21 · history: form ok; ssim 0.09 · physical-copies: form ok; ssim 0.15

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 13 — مدیریت مقر و جیگ

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.3% | 100.0% |
| 1180 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.7% | 100.0% |
| 768 | 95.6% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 56.7% | 100.0% |
| 390 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.5% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.24 · topbar-search: form ok; ssim -0.05 · topbar-date: form ok; ssim 0.28 · page-header: form ok; ssim 0.35 · page-chips: form ok; ssim 0.47 · kpis: form ok; ssim 0.09 · filters: form ok; ssim 0.50 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.41 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.56 · process: form ok; ssim 0.31
- 1180: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.23 · topbar-search: form ok; ssim -0.15 · topbar-date: form ok; ssim 0.49 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.25 · header-actions: form ok; ssim 0.54 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim 0.07 · filters: form ok; ssim 0.22 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.39 · table: form ok; ssim 0.03 · tasks: form ok; ssim 0.52 · process: form ok; ssim 0.29
- 768: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim -0.16 · page-header: form ok; ssim 0.37 · header-actions: form ok; ssim 0.19 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim 0.40 · filters: form ok; ssim 0.37 · qa-gate: form ok; ssim 0.50 · visual: form ok; ssim 0.29 · table: form ok; ssim 0.18 · tasks: form ok; ssim 0.55 · process: form ok; ssim 0.27
- 390: topbar: form ok; ssim 0.39 · topbar-search: form ok; ssim -0.11 · page-header: form ok; ssim 0.27 · header-actions: form ok; ssim 0.28 · page-chips: form ok; ssim 0.39 · kpis: form ok; ssim 0.28 · filters: form ok; ssim 0.32 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.18 · table: form ok; ssim 0.31 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.31

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 14 — نقشه و عملیات لیویس

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.9% | 100.0% |
| 1180 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.1% | 100.0% |
| 768 | 95.8% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 58.2% | 100.0% |
| 390 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.7% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.45 · topbar: form ok; ssim 0.34 · topbar-search: form ok; ssim 0.04 · topbar-date: form ok; ssim 0.21 · topbar-user: form ok; ssim 0.51 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.12 · filters: form ok; ssim 0.52 · qa-gate: form ok; ssim 0.38 · visual: form ok; ssim 0.37 · table: form ok; ssim 0.32 · process: form ok; ssim 0.52
- 1180: side-menu: form ok; ssim 0.46 · topbar: form ok; ssim 0.35 · topbar-search: form ok; ssim -0.01 · topbar-date: form ok; ssim 0.31 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim 0.14 · filters: form ok; ssim 0.40 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.37 · table: form ok; ssim 0.33 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.48
- 768: topbar: form ok; ssim 0.32 · topbar-search: form ok; ssim -0.01 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.42 · header-actions: form ok; ssim 0.04 · page-chips: form ok; ssim 0.54 · kpis: form ok; ssim 0.36 · filters: form ok; ssim 0.34 · qa-gate: form ok; ssim 0.46 · visual: form ok; ssim 0.23 · table: form ok; ssim 0.38 · tasks: form ok; ssim 0.56 · process: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.37 · topbar-search: form ok; ssim 0.02 · topbar-user: form ok; ssim 0.50 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.22 · page-chips: form ok; ssim 0.36 · kpis: form ok; ssim 0.23 · filters: form ok; ssim 0.49 · qa-gate: form ok; ssim 0.39 · visual: form ok; ssim 0.30 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.11 · process: form ok; ssim 0.47

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 17 — بسته فنی و آزادسازی مهندسی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.9% | 100.0% |
| 1180 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.5% | 100.0% |
| 768 | 95.7% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 57.3% | 100.0% |
| 390 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.3% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.45 · topbar-search: form ok; ssim 0.25 · topbar-date: form ok; ssim 0.43 · header-actions: form ok; ssim 0.47 · kpis: form ok; ssim 0.03 · qa-gate: form ok; ssim 0.37 · visual: form ok; ssim 0.19 · table: form ok; ssim 0.19 · process: form ok; ssim 0.48
- 1180: topbar: form ok; ssim 0.51 · topbar-search: form ok; ssim 0.16 · topbar-date: form ok; ssim 0.48 · topbar-user: form ok; ssim 0.57 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim -0.00 · filters: form ok; ssim 0.42 · qa-gate: form ok; ssim 0.32 · visual: form ok; ssim 0.11 · table: form ok; ssim 0.20 · tasks: form ok; ssim 0.60 · process: form ok; ssim 0.47
- 768: topbar: form ok; ssim 0.49 · topbar-search: form ok; ssim 0.13 · page-header: form ok; ssim 0.33 · header-actions: form ok; ssim 0.25 · page-chips: form ok; ssim 0.44 · kpis: form ok; ssim 0.36 · filters: form ok; ssim 0.30 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.08 · table: form ok; ssim 0.18 · process: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.09 · header-actions: form ok; ssim 0.43 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.28 · filters: form ok; ssim 0.56 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.02 · table: form ok; ssim 0.23 · tasks: form ok; ssim 0.33 · process: form ok; ssim 0.45

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 05 — برگه تولید پویا PRD.Form

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 93.7% | 91.4% | 92.9% | 92.9% | 0 | 100.0% | 80.2% | 100.0% |
| 1180 | 91.5% | 90.8% | 84.6% | 84.6% | 0 | 100.0% | 80.7% | 100.0% |
| 768 | 92.4% | 90.0% | 91.7% | 91.7% | 0 | 100.0% | 75.0% | 100.0% |
| 390 | 91.2% | 90.0% | 91.7% | 91.7% | 0 | 100.0% | 66.7% | 97.1% |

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

- 1440: topbar-date: form ok; ssim 0.15 · header-actions: form ok; ssim 0.08 · order-card: form ok; ssim 0.50 · materials: form ok; ssim -0.03
- 1180: topbar: form ok; ssim 0.41 · topbar-date: form ok; ssim 0.16 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.40 · materials: form ok; ssim -0.02
- 768: topbar: form ok; ssim 0.30 · header-actions: form ok; ssim 0.29 · sheet-tabs: form ok; ssim 0.54 · print-header: form ok; ssim 0.27 · materials-head: form ok; ssim 0.45 · materials-summary: form ok; ssim 0.46 · materials: form ok; ssim 0.10
- 390: topbar: form ok; ssim 0.41 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.27 · print-header: form ok; ssim 0.52 · order-card: form ok; ssim 0.38 · materials-head: form ok; ssim -0.09 · materials-summary: form ok; ssim 0.32 · materials: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 06 — فهرست قطعات برش listGH

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 94.1% | 93.6% | 90.9% | 90.9% | 0 | 100.0% | 83.3% | 100.0% |
| 1180 | 91.0% | 92.9% | 80.0% | 80.0% | 0 | 100.0% | 81.7% | 100.0% |
| 768 | 92.4% | 92.1% | 88.9% | 88.9% | 0 | 100.0% | 75.2% | 100.0% |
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
| header-actions (دکمه‌های اقدام برگه) | ok | 0.73 |  |
| sheet-tabs (زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)) | ok | 0.92 |  |
| print-header (سربرگ چاپی فهرست قطعات برش) | incomplete | 0.95 | «برند»، «نماینده مشتری»، «کد پروژه راهکاران»، «نوع محصول» |
| cut-head (عنوان ردیف‌های قطعات و عملیات برش) | ok | 0.79 | 390: misplaced |
| cut-list (جدول قطعات برش (ستون‌های listGH)) | incomplete | 0.89 | «توضیحات تیغه»، «لیست قطعات آستر»، «جنس آستر»، «توضیحات» |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim 0.15 · header-actions: form ok; ssim 0.14 · cut-list: form ok; ssim 0.41
- 1180: topbar: form ok; ssim 0.41 · topbar-date: form ok; ssim 0.16 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.42 · cut-list: form ok; ssim 0.39
- 768: topbar: form ok; ssim 0.30 · header-actions: form ok; ssim 0.34 · sheet-tabs: form ok; ssim 0.56 · print-header: form ok; ssim 0.26 · cut-head: form ok; ssim 0.49 · cut-list: form ok; ssim 0.31
- 390: none

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (2/2 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 15 — ویرایشگر BOM و کنترل معنایی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.0% | 100.0% |
| 1180 | 94.8% | 100.0% | 93.3% | 93.3% | 0 | 100.0% | 64.9% | 100.0% |
| 768 | 95.8% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 58.3% | 100.0% |
| 390 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.1% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 1180 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 768 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 390 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.93 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.59 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.71 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.72 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.89 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.76 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.87 |  |
| filters (نوار فیلتر) | ok | 0.82 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.95 |  |
| visual (شماتیک و مشخصات مقر) | ok | 0.97 |  |
| table (جدول مقرها و نسخه‌ها) | ok | 0.95 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.81 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.82 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.53 · topbar-search: form ok; ssim 0.49 · topbar-date: form ok; ssim 0.11 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.24 · kpis: form ok; ssim 0.17 · filters: form ok; ssim 0.43 · qa-gate: form ok; ssim 0.37 · visual: form ok; ssim 0.17 · table: form ok; ssim -0.10
- 1180: topbar: form ok; ssim 0.53 · topbar-search: form ok; ssim 0.30 · topbar-date: form ok; ssim 0.11 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.29 · page-chips: form ok; ssim 0.60 · kpis: form ok; ssim 0.19 · filters: form ok; ssim 0.27 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.21 · table: form ok; ssim -0.16
- 768: topbar: form ok; ssim 0.52 · topbar-search: form ok; ssim 0.27 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.01 · header-actions: form ok; ssim 0.16 · page-chips: form ok; ssim 0.40 · kpis: form ok; ssim 0.46 · filters: form ok; ssim 0.29 · qa-gate: form ok; ssim 0.32 · visual: form ok; ssim 0.15 · table: form ok; ssim 0.20 · process: form ok; ssim 0.59
- 390: topbar: form ok; ssim 0.40 · topbar-search: form ok; ssim 0.24 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.27 · header-actions: form ok; ssim 0.43 · page-chips: form ok; ssim 0.34 · kpis: form ok; ssim 0.44 · filters: form ok; ssim 0.41 · qa-gate: form ok; ssim 0.17 · visual: form ok; ssim 0.15 · table: form ok; ssim -0.05 · tasks: form ok; ssim 0.49

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 16 — مسیر عملیات و OPC

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 93.6% | 97.5% | 93.3% | 93.3% | 0 | 100.0% | 60.1% | 100.0% |
| 1180 | 93.6% | 97.5% | 93.3% | 93.3% | 0 | 100.0% | 60.5% | 100.0% |
| 768 | 94.6% | 97.1% | 100.0% | 100.0% | 0 | 100.0% | 54.7% | 100.0% |
| 390 | 91.9% | 97.3% | 85.7% | 85.7% | 0 | 100.0% | 62.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.62 |  |
| topbar-date (تاریخ امروز) | misplaced | 0.36 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.69 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.71 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.77 |  |
| filters (نوار فیلتر) | incomplete | 0.59 | «شناسه محصول / سریال» |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.89 |  |
| visual (Manifest بسته فنی) | ok | 0.91 |  |
| table (نسخه‌های داخل بسته) | incomplete | 0.91 | «وضعیت» |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.65 | 390: misplaced |
| process (مسیر فرآیند و مالکیت) | ok | 0.65 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.26 · topbar-date: form ok; ssim -0.03 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.37 · kpis: form ok; ssim 0.12 · filters: form ok; ssim 0.59 · qa-gate: form ok; ssim 0.46 · visual: form ok; ssim 0.26 · table: form ok; ssim -0.03 · tasks: form ok; ssim 0.57 · process: form ok; ssim 0.57
- 1180: topbar: form ok; ssim 0.33 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim -0.03 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.33 · page-chips: form ok; ssim 0.51 · kpis: form ok; ssim 0.15 · filters: form ok; ssim 0.33 · qa-gate: form ok; ssim 0.38 · visual: form ok; ssim 0.28 · table: form ok; ssim -0.02 · tasks: form ok; ssim 0.53 · process: form ok; ssim 0.48
- 768: topbar: form ok; ssim 0.17 · topbar-search: form ok; ssim 0.37 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.25 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.45 · filters: form ok; ssim 0.35 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.18 · table: form ok; ssim -0.05 · process: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.21 · topbar-search: form ok; ssim 0.33 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.50 · page-chips: form ok; ssim 0.45 · kpis: form ok; ssim 0.41 · filters: form ok; ssim 0.59 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.11 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.48 · process: form ok; ssim 0.50

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)



## Comparison with the 03.8 baseline (04.8)

One run of all 18 pages (`npm run fidelity`, no `FIDELITY_PAGES`) on the working tree of commit `715eb723be35` plus the 04.8
fixes (REV-0471, e2e connections, page 17 structure). Reference: `reports/phase-03/step-8/fidelity/baseline.json`
(commit `5cf5daa9fbb1`, 2026-12-17). Cells: 03.8 → 04.8 (difference, percentage points). "dropped" = any width at least
0.5 points lower.

| Page | 1440 | 1180 | 768 | 390 | vs 03.8 |
|---|---|---|---|---|---|
| 01 مرکز کنترل سریال — نمای خلاصه | 95.9 → 95.9 (-0.1) | 95.8 → 95.7 (-0.1) | 95.8 → 95.8 (+0.0) | 95.7 → 95.7 (+0.0) | — |
| 02 مرکز کنترل سریال — تب سفارش | 96.3 → 96.2 (-0.1) | 96.1 → 96.0 (-0.1) | 95.7 → 95.8 (+0.0) | 95.8 → 95.9 (+0.0) | — |
| 04 ردیابی محصولات و استایل‌ها | 96.6 → 96.6 (+0.0) | 96.7 → 96.7 (+0.0) | 95.1 → 95.1 (+0.0) | 95.9 → 95.9 (+0.0) | — |
| 29 ثبت سفارش و کدگذاری | 98.2 → 98.2 (+0.0) | 98.4 → 98.4 (-0.0) | 97.9 → 97.9 (+0.0) | 97.6 → 97.6 (+0.0) | — |
| 33 تغییرات سفارش | 97.9 → 98.0 (+0.0) | 95.7 → 95.7 (-0.0) | 98.8 → 98.8 (+0.0) | 98.2 → 95.7 (-2.5) | **dropped** |
| 07 استخراج و شناسایی تیغه از DXF | 97.7 → 97.7 (+0.0) | 97.2 → 97.2 (+0.0) | 97.5 → 97.5 (+0.0) | 96.1 → 96.0 (-0.2) | — |
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 96.9 → 96.8 (-0.1) | 96.8 → 96.8 (+0.0) | 96.4 → 96.2 (-0.2) | 90.0 → 87.7 (-2.3) | **dropped** |
| 09 پرونده فنی و سوابق تیغه | 96.1 → 96.1 (+0.0) | 95.7 → 95.7 (+0.0) | 96.3 → 96.3 (-0.0) | 95.4 → 95.4 (-0.0) | — |
| 10 درخواست ساخت و پیگیری تأمین تیغه | 96.2 → 96.2 (-0.0) | 96.4 → 96.5 (+0.0) | 96.3 → 96.3 (-0.0) | 94.8 → 94.8 (+0.0) | — |
| 11 بانک کلیشه‌ها و کنترل مشخصات | 97.2 → 97.2 (-0.0) | 97.0 → 97.0 (+0.0) | 96.9 → 96.9 (+0.0) | 96.9 → 96.9 (+0.0) | — |
| 12 پرونده فنی و گردش تأیید کلیشه | 96.8 → 96.8 (-0.0) | 96.6 → 96.6 (+0.0) | 96.3 → 96.3 (+0.0) | 94.8 → 94.8 (+0.0) | — |
| 13 مدیریت مقر و جیگ | 95.9 → 95.9 (+0.0) | 95.4 → 95.4 (-0.0) | 95.5 → 95.6 (+0.1) | 95.3 → 95.4 (+0.0) | — |
| 14 نقشه و عملیات لیویس | 96.8 → 96.8 (-0.1) | 96.3 → 96.2 (-0.0) | 95.7 → 95.8 (+0.1) | 95.3 → 95.4 (+0.0) | — |
| 17 بسته فنی و آزادسازی مهندسی | 97.1 → 97.2 (+0.1) | 96.6 → 96.7 (+0.1) | 95.8 → 95.7 (-0.1) | 96.2 → 96.3 (+0.1) | — |
| 05 برگه تولید پویا PRD.Form | new: 93.7 | new: 91.5 | new: 92.4 | new: 91.2 | new in PHASE_04 |
| 06 فهرست قطعات برش listGH | new: 94.1 | new: 91.0 | new: 92.4 | new: 81.0 | new in PHASE_04 |
| 15 ویرایشگر BOM و کنترل معنایی | new: 96.8 | new: 94.8 | new: 95.8 | new: 95.8 | new in PHASE_04 |
| 16 مسیر عملیات و OPC | new: 93.6 | new: 93.6 | new: 94.6 | new: 91.9 | new in PHASE_04 |

Pages that dropped:
- **33 at 390** (98.2 → 95.7; still ≥ 95 %): region `revision-effectivity` IoU 0.70 → 0.42 (out of place); presence,
  labels and form unchanged. `ChangesPage.tsx` is unchanged since 03.8. Probable cause (not verified): the 04.8 fidelity seed adds a
  second confirmed order (PHASE_04 serial for pages 5 / 6 / 15 / 16), which changes the phone page above that region;
  the side-by-side shots of 03.8 and 04.8 look alike, the box shift is small in pixels.
- **08 at 390** (90.0 → 87.7; below 95 % already in 03.8): `coding-steps` IoU 0.85 → 0.55 and `responsibilities`
  0.69 → 0.44 (out of place). The page code is unchanged; the 04.8 seed adds one more approved die (`f3.approved_die`
  for the released PHASE_04 package); the 390 shot shows a longer die list that pushes the lower panels down
  (seen in `shots/page-08-390.jpg` vs the 03.8 shot). Not fixed in 04.8 (not in this brief).
- A re-run of pages 33 / 08 / 16 only (`logs/fix-fidelity-recheck-33-08-16.log`, output outside the repo) gave
  33: 98.0 / 95.7 / 98.8 / 95.7, 08: 96.8 / 96.8 / 96.1 / 85.5, 16: 93.6 / 93.6 / 94.6 / 91.9 - reproducible, not
  run-to-run noise (08 at 390 varies by ~2 points).
- Page 17 is back at its 03.8 level (97.2 / 96.7 / 95.7 / 96.3 vs 97.1 / 96.6 / 95.8 / 96.2; was 96.5 / 92.9 / 91.3 /
  92.0 at 3085eb0): «سریال هدف» is again a KPI and a manifest card, the QA gate has three items, the BOM / OPC of a
  release are shown in the table rows (pinned links) instead of extra cards.
- Page 16 at 390: 91.9 here vs 93.7 in the earlier 04.8 batch run (region `process` IoU 0.52 → 0.47, out of place);
  pages 5, 6, 15, 16 have no 03.8 reference.
