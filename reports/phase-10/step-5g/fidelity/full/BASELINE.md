# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (58 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `8c0aede6e69c` · 2026-12-25 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/fidelity/README.md, frontend/e2e/fidelity/fidelity.spec.ts, frontend/e2e/phase10-helpers.ts, frontend/e2e/phase10.spec.ts, frontend/src/api/phase10.ts, frontend/src/lib/action10.ts, frontend/src/lib/labels10.ts, frontend/src/lib/queries10.ts, frontend/src/lib/review10.ts, frontend/src/pages/PricingPage.tsx, frontend/src/pages/phase10Shared.tsx, frontend/src/phase10.test.tsx).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 01 مرکز کنترل سریال — نمای خلاصه (hand spec) | 95.9% | 95.7% | 95.8% | 95.7% | 95.7% | yes |
| 02 مرکز کنترل سریال — تب سفارش (hand spec) | 96.3% | 96.1% | 95.7% | 95.8% | 95.7% | yes |
| 04 ردیابی محصولات و استایل‌ها | 96.6% | 96.7% | 95.7% | 95.9% | 95.7% | yes |
| 29 ثبت سفارش و کدگذاری | 98.1% | 98.4% | 97.9% | 97.6% | 97.6% | yes |
| 33 تغییرات سفارش | 97.9% | 95.7% | 98.8% | 98.3% | 95.7% | yes |
| 07 استخراج و شناسایی تیغه از DXF | 97.7% | 97.2% | 97.5% | 96.1% | 96.1% | yes |
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 97.2% | 97.3% | 97.2% | 96.7% | 96.7% | yes |
| 09 پرونده فنی و سوابق تیغه | 96.1% | 95.7% | 96.3% | 95.4% | 95.4% | yes |
| 10 درخواست ساخت و پیگیری تأمین تیغه | 96.2% | 96.5% | 96.3% | 96.0% | 96.0% | yes |
| 11 بانک کلیشه‌ها و کنترل مشخصات | 97.2% | 97.0% | 96.9% | 96.9% | 96.9% | yes |
| 12 پرونده فنی و گردش تأیید کلیشه | 96.8% | 96.5% | 96.3% | 95.4% | 95.4% | yes |
| 13 مدیریت مقر و جیگ (hand spec) | 96.0% | 95.4% | 95.6% | 95.4% | 95.4% | yes |
| 14 نقشه و عملیات لیویس (hand spec) | 96.8% | 96.3% | 95.8% | 95.4% | 95.4% | yes |
| 17 بسته فنی و آزادسازی مهندسی (hand spec) | 97.0% | 96.5% | 95.7% | 96.3% | 95.7% | yes |
| 05 برگه تولید پویا PRD.Form | 96.5% | 96.6% | 96.0% | 95.2% | 95.2% | yes |
| 06 فهرست قطعات برش listGH | 97.3% | 96.9% | 96.7% | 96.1% | 96.1% | yes |
| 15 ویرایشگر BOM و کنترل معنایی (hand spec) | 96.5% | 96.5% | 95.6% | 95.8% | 95.6% | yes |
| 16 مسیر عملیات و OPC (hand spec) | 95.6% | 95.8% | 95.2% | 96.1% | 95.2% | yes |
| 03 اتاق کنترل برنامه‌ریزی | 97.2% | 97.1% | 96.7% | 96.2% | 96.2% | yes |
| 30 برنامه سفارش‌های فصلی، ماهانه و هفتگی | 97.8% | 98.4% | 97.6% | 98.6% | 97.6% | yes |
| 31 زمان‌بندی تفصیلی و صف عملیات | 97.1% | 97.8% | 98.3% | 98.7% | 97.1% | yes |
| 32 شبیه‌ساز ظرفیت و تخصیص منابع | 96.8% | 97.1% | 97.4% | 97.6% | 96.8% | yes |
| 51 نگهداری ماشین‌ها و کالیبراسیون | 96.7% | 97.6% | 97.8% | 97.4% | 96.7% | yes |
| 49 موجودی، شمارش دوره‌ای و مرجوعی مواد | 97.7% | 95.3% | 96.0% | 95.6% | 95.3% | yes |
| 18 جداسازی و رزرو مواد (hand spec) | 96.5% | 95.5% | 95.6% | 95.3% | 95.3% | yes |
| 19 کسری‌ها و پرونده GAP (hand spec) | 95.8% | 95.5% | 95.9% | 95.4% | 95.4% | yes |
| 20 نیازسنجی و تأمین تجمیعی (hand spec) | 95.7% | 95.6% | 95.4% | 95.7% | 95.4% | yes |
| 24 تضمین کیفیت مواد و قرنطینه (QA) (hand spec) | 96.5% | 96.0% | 95.8% | 95.9% | 95.8% | yes |
| 43 مرکز ورود فایل‌های راهکاران | 97.7% | 98.3% | 95.4% | 96.3% | 95.4% | yes |
| 44 مرکز مغایرت و تطبیق اطلاعات | 96.8% | 97.6% | 97.6% | 97.6% | 96.8% | yes |
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.2% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.0% | 97.9% | 97.3% | 98.2% | 97.0% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 96.9% | 98.0% | 97.4% | 98.1% | 96.9% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 96.9% | 98.0% | 97.4% | 98.0% | 96.9% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0% | 98.0% | 97.4% | 98.1% | 97.0% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.2% | 96.0% | 97.6% | 98.5% | 95.2% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.6% | 96.5% | 96.0% | 96.8% | 95.6% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.4% | 97.7% | 98.5% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.8% | 97.6% | 98.1% | 98.1% | 96.8% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.3% | 97.7% | 98.1% | 98.2% | 97.3% | yes |
| 38-list HR officer, list of requests | 97.1% | 97.4% | 97.7% | 97.7% | 97.1% | yes |
| 38-pm production manager, list not asked for | 97.3% | 97.8% | 98.3% | 98.2% | 97.3% | yes |
| 38-pm-list production manager, requests at his stage | 96.7% | 97.2% | 97.9% | 97.8% | 96.7% | yes |
| 38-hrm-list HR manager, list of requests | 96.5% | 97.0% | 97.7% | 97.9% | 96.5% | yes |
| 38-owner-list owner, list of requests | 96.9% | 97.6% | 98.0% | 97.9% | 96.9% | yes |
| 38-run [simulated] only hr.labour_rate.run | 97.5% | 98.0% | 98.5% | 98.5% | 97.5% | yes |

## Page 01 — مرکز کنترل سریال — نمای خلاصه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.3% | 100.0% |
| 1180 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.0% | 100.0% |
| 768 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.8% | 100.0% |
| 390 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.1% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.54 · topbar-date: form ok; ssim 0.07 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.46 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.45 · side-panel: form ok; ssim 0.24 · summary-cards: form ok; ssim 0.11 · events: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.53 · topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.37 · topbar-date: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.49 · header-actions: form ok; ssim 0.44 · date-cards: form ok; ssim 0.21 · stage-flow: form ok; ssim 0.28 · tabs: form ok; ssim 0.39 · side-panel: form ok; ssim 0.20 · summary-cards: form ok; ssim 0.11 · events: form ok; ssim 0.23
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.47 · side-panel: form ok; ssim 0.28 · summary-cards: form ok; ssim 0.14 · active-problems: form ok; ssim 0.42
- 390: serial-header: form ok; ssim 0.33 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.47 · summary-cards: form ok; ssim -0.02 · active-problems: form ok; ssim 0.40

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 02 — مرکز کنترل سریال — تب سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.7% | 100.0% |
| 1180 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.6% | 100.0% |
| 768 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.5% | 100.0% |
| 390 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.3% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.54 · topbar-date: form ok; ssim 0.07 · topbar-user: form ok; ssim 0.48 · serial-header: form ok; ssim 0.50 · header-actions: form ok; ssim 0.46 · date-cards: form ok; ssim 0.24 · stage-flow: form ok; ssim 0.26 · tabs: form ok; ssim 0.46 · side-panel: form ok; ssim 0.27 · order-tab: form ok; ssim 0.21
- 1180: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.37 · topbar-date: form ok; ssim 0.14 · topbar-user: form ok; ssim 0.51 · serial-header: form ok; ssim 0.49 · header-actions: form ok; ssim 0.44 · date-cards: form ok; ssim 0.21 · stage-flow: form ok; ssim 0.28 · tabs: form ok; ssim 0.39 · side-panel: form ok; ssim 0.26 · order-tab: form ok; ssim 0.19
- 768: serial-header: form ok; ssim 0.42 · stage-flow: form ok; ssim 0.47 · side-panel: form ok; ssim 0.29 · order-tab: form ok; ssim 0.20
- 390: serial-header: form ok; ssim 0.33 · stage-flow: form ok; ssim 0.52 · side-panel: form ok; ssim 0.47 · order-tab: form ok; ssim 0.09

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 10px vs mockup 10px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 26px vs mockup 26px (±25%)); content-padding ok (built 20px vs mockup 16px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 04 — ردیابی محصولات و استایل‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.0% | 100.0% |
| 1180 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.1% | 100.0% |
| 768 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.5% | 100.0% |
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

- 1440: topbar-date: form ok; ssim 0.08 · kpis: form ok; ssim -0.02 · filters: form ok; ssim 0.24 · product-card: form ok; ssim 0.44 · product-styles: form ok; ssim 0.23 · serial-table: form ok; ssim 0.15 · stage-distribution: form ok; ssim 0.32 · events: form ok; ssim 0.48
- 1180: topbar-date: form ok; ssim 0.08 · kpis: form ok; ssim 0.18 · filters: form ok; ssim 0.12 · product-card: form ok; ssim 0.43 · product-styles: form ok; ssim 0.16 · serial-table: form ok; ssim 0.12 · stage-distribution: form ok; ssim 0.34
- 768: topbar: form ok; ssim 0.31 · topbar-date: form ok; ssim 0.08 · page-header: form ok; ssim 0.51 · kpis: form ok; ssim 0.01 · filters: form ok; ssim 0.05 · product-card: form ok; ssim 0.54 · product-styles: form ok; ssim 0.35 · serial-table: form ok; ssim 0.16 · stage-distribution: form ok; ssim 0.29 · events: form ok; ssim 0.39
- 390: topbar: form ok; ssim 0.42 · page-header: form ok; ssim 0.47 · header-actions: form ok; ssim 0.29 · kpis: form ok; ssim 0.23 · filters: form ok; ssim 0.57 · product-card: form ok; ssim 0.45 · product-styles: form ok; ssim 0.14 · serial-table: form ok; ssim 0.21 · stage-distribution: form ok; ssim 0.26 · events: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 21px vs mockup 21px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 29 — ثبت سفارش و کدگذاری

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.1% | 100.0% |
| 1180 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.9% | 100.0% |
| 768 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.0% | 100.0% |
| 390 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.4% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.44 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.23 · order-wizard: form ok; ssim 0.58 · coding-validation: form ok; ssim 0.32 · similar-styles: form ok; ssim 0.43
- 1180: topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.50 · kpis: form ok; ssim 0.19 · coding-validation: form ok; ssim 0.30 · similar-styles: form ok; ssim 0.35
- 768: topbar-search: form ok; ssim 0.60 · kpis: form ok; ssim 0.30 · order-wizard: form ok; ssim 0.47 · wizard-steps: form ok; ssim 0.39 · coding-validation: form ok; ssim 0.33 · similar-styles: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.22 · order-wizard: form ok; ssim 0.54 · wizard-steps: form ok; ssim 0.30 · coding-validation: form ok; ssim 0.30 · similar-styles: form ok; ssim 0.17 · pre-checks: form ok; ssim 0.37

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 33 — تغییرات سفارش

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.8% | 100.0% |
| 1180 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.5% | 100.0% |
| 768 | 98.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.8% | 100.0% |
| 390 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.7% | 100.0% |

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
| revision-effectivity (قاعده اثرپذیری Revision بر مقدار) [PHASE_04 / PHASE_05] | ok | 0.71 | later phase: honest «در دست ساخت» in place · 1180: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.13 · page-header: form ok; ssim 0.41 · kpis: form ok; ssim 0.16 · change-list: form ok; ssim 0.53 · change-compare: form ok; ssim 0.50
- 1180: topbar: form ok; ssim 0.54 · page-header: form ok; ssim 0.24 · kpis: form ok; ssim 0.13 · change-compare: form ok; ssim 0.44
- 768: topbar-search: form ok; ssim 0.60 · page-header: form ok; ssim 0.41 · kpis: form ok; ssim 0.29 · change-list: form ok; ssim 0.44 · change-compare: form ok; ssim 0.56 · revision-effectivity: form ok; ssim 0.57
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.46 · kpis: form ok; ssim 0.35 · change-list: form ok; ssim 0.21 · change-compare: form ok; ssim 0.46 · revision-effectivity: form ok; ssim 0.48

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 07 — استخراج و شناسایی تیغه از DXF

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.9% | 100.0% |
| 1180 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.2% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.5% | 100.0% |
| 390 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.4% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.60 · header-actions: form ok; ssim 0.59 · page-tabs: form ok; ssim 0.25 · kpis: form ok; ssim -0.06 · source-settings: form ok; ssim 0.36 · geometry-preview: form ok; ssim 0.11 · run-warnings: form ok; ssim 0.49
- 1180: header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.19 · kpis: form ok; ssim -0.01 · source-settings: form ok; ssim 0.35 · geometry-preview: form ok; ssim -0.02 · control-steps: form ok; ssim 0.55 · run-warnings: form ok; ssim 0.35
- 768: topbar: form ok; ssim 0.59 · topbar-search: form ok; ssim 0.53 · header-actions: form ok; ssim 0.60 · kpis: form ok; ssim -0.05 · source-settings: form ok; ssim 0.24 · geometry-preview: form ok; ssim 0.19 · candidates: form ok; ssim 0.51 · run-warnings: form ok; ssim 0.15
- 390: topbar: form ok; ssim 0.53 · menu-toggle: form ok; ssim 0.57 · header-actions: form ok; ssim 0.56 · page-tabs: form ok; ssim 0.33 · kpis: form ok; ssim 0.08 · source-settings: form ok; ssim 0.32 · geometry-preview: form ok; ssim 0.19 · candidates: form ok; ssim -0.04 · control-steps: form ok; ssim 0.50 · run-warnings: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 08 — بانک تیغه‌ها و کدگذاری راهکاران

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.8% | 100.0% |
| 1180 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.0% | 100.0% |
| 768 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.3% | 100.0% |
| 390 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.4% | 100.0% |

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
| die-list (۱. فهرست و کدگذاری تیغه‌ها) | ok | 0.96 |  |
| selected-die (۲. پرونده تیغه انتخاب‌شده) | ok | 0.94 |  |
| coding-steps (۳. مراحل ایجاد و اختصاص کد) | ok | 0.75 |  |
| responsibilities (۴. مسئولیت واحدها) | ok | 0.75 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · header-actions: form ok; ssim 0.59 · page-tabs: form ok; ssim 0.14 · kpis: form ok; ssim -0.11 · die-list: form ok; ssim 0.45 · selected-die: form ok; ssim 0.33 · coding-steps: form ok; ssim 0.08
- 1180: header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.07 · kpis: form ok; ssim -0.01 · die-list: form ok; ssim 0.48 · selected-die: form ok; ssim 0.36 · coding-steps: form ok; ssim 0.17
- 768: topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.53 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.60 · kpis: form ok; ssim -0.14 · die-list: form ok; ssim 0.34 · selected-die: form ok; ssim 0.28 · coding-steps: form ok; ssim 0.10
- 390: topbar: form ok; ssim 0.53 · menu-toggle: form ok; ssim 0.57 · header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.18 · kpis: form ok; ssim 0.08 · die-list: form ok; ssim 0.28 · selected-die: form ok; ssim 0.27 · coding-steps: form ok; ssim 0.32 · responsibilities: form ok; ssim 0.44

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 09 — پرونده فنی و سوابق تیغه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.0% | 100.0% |
| 1180 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.2% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.2% | 100.0% |
| 390 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 54.2% | 100.0% |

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

- 1440: topbar-date: form ok; ssim -0.04 · page-header: form ok; ssim 0.31 · header-actions: form ok; ssim 0.34 · kpis: form ok; ssim 0.09 · technical-view: form ok; ssim 0.30 · identity-card: form ok; ssim 0.25 · relations: form ok; ssim 0.51 · physical-copies: form ok; ssim 0.07 · history: form ok; ssim 0.49
- 1180: topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim -0.04 · page-header: form ok; ssim 0.31 · header-actions: form ok; ssim 0.34 · kpis: form ok; ssim 0.22 · technical-view: form ok; ssim 0.30 · identity-card: form ok; ssim 0.24 · relations: form ok; ssim 0.35 · physical-copies: form ok; ssim -0.07 · history: form ok; ssim 0.37
- 768: page-header: form ok; ssim 0.59 · header-actions: form ok; ssim 0.03 · kpis: form ok; ssim 0.15 · technical-view: form ok; ssim 0.34 · identity-card: form ok; ssim 0.25 · relations: form ok; ssim 0.44 · physical-copies: form ok; ssim 0.06 · history: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.37 · page-header: form ok; ssim 0.52 · header-actions: form ok; ssim 0.07 · kpis: form ok; ssim 0.32 · technical-view: form ok; ssim 0.37 · identity-card: form ok; ssim 0.19 · relations: form ok; ssim 0.40 · physical-copies: form ok; ssim 0.18 · history: form ok; ssim 0.25

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 26px vs mockup 26px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 10 — درخواست ساخت و پیگیری تأمین تیغه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.0% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.5% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.2% | 100.0% |
| 390 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.2% | 100.0% |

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

- 1440: topbar-date: form ok; ssim -0.04 · page-header: form ok; ssim 0.55 · header-actions: form ok; ssim 0.43 · kpis: form ok; ssim -0.02 · requests: form ok; ssim 0.33 · rahkaran-docs: form ok; ssim 0.07 · request-detail: form ok; ssim 0.38 · promise-history: form ok; ssim 0.07
- 1180: topbar: form ok; ssim 0.54 · topbar-date: form ok; ssim -0.04 · page-header: form ok; ssim 0.54 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.06 · requests: form ok; ssim 0.28 · rahkaran-docs: form ok; ssim 0.12 · request-detail: form ok; ssim 0.42 · promise-history: form ok; ssim 0.22
- 768: page-header: form ok; ssim 0.23 · header-actions: form ok; ssim 0.10 · kpis: form ok; ssim 0.07 · requests: form ok; ssim 0.25 · rahkaran-docs: form ok; ssim 0.13 · request-detail: form ok; ssim 0.58 · promise-history: form ok; ssim 0.18
- 390: topbar: form ok; ssim 0.37 · page-header: form ok; ssim 0.44 · kpis: form ok; ssim 0.21 · stage-flow: form ok; ssim 0.32 · requests: form ok; ssim 0.17 · rahkaran-docs: form ok; ssim 0.28 · request-detail: form ok; ssim 0.56 · promise-history: form ok; ssim 0.07

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 26px vs mockup 26px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 11 — بانک کلیشه‌ها و کنترل مشخصات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.5% | 100.0% |
| 1180 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.2% | 100.0% |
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

- 1440: topbar: form ok; ssim 0.52 · topbar-search: form ok; ssim 0.58 · header-actions: form ok; ssim 0.55 · kpis: form ok; ssim -0.14 · cliche-list: form ok; ssim 0.18 · conflict-centre: form ok; ssim 0.41 · process-relations: form ok; ssim 0.31
- 1180: topbar: form ok; ssim 0.57 · topbar-search: form ok; ssim 0.57 · header-actions: form ok; ssim 0.54 · kpis: form ok; ssim -0.07 · cliche-list: form ok; ssim 0.25 · conflict-centre: form ok; ssim 0.42 · process-relations: form ok; ssim 0.24
- 768: topbar-search: form ok; ssim 0.56 · header-actions: form ok; ssim 0.15 · kpis: form ok; ssim 0.26 · cliche-list: form ok; ssim 0.10 · conflict-centre: form ok; ssim 0.43 · process-relations: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.51 · kpis: form ok; ssim 0.22 · cliche-list: form ok; ssim 0.13 · conflict-centre: form ok; ssim 0.44 · process-relations: form ok; ssim 0.37

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 12 — پرونده فنی و گردش تأیید کلیشه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.0% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.5% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.1% | 100.0% |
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

- 1440: topbar: form ok; ssim 0.52 · topbar-search: form ok; ssim 0.58 · page-header: form ok; ssim 0.43 · header-actions: form ok; ssim 0.19 · approval-flow: form ok; ssim 0.26 · preview: form ok; ssim 0.37 · specs: form ok; ssim 0.29 · checklist: form ok; ssim 0.29 · history: form ok; ssim 0.47 · physical-copies: form ok; ssim 0.30
- 1180: topbar: form ok; ssim 0.57 · topbar-search: form ok; ssim 0.57 · page-header: form ok; ssim 0.43 · header-actions: form ok; ssim 0.18 · approval-flow: form ok; ssim 0.20 · preview: form ok; ssim 0.41 · specs: form ok; ssim 0.30 · checklist: form ok; ssim 0.34 · history: form ok; ssim 0.45 · physical-copies: form ok; ssim 0.26
- 768: topbar-search: form ok; ssim 0.56 · header-actions: form ok; ssim 0.22 · approval-flow: form ok; ssim 0.32 · preview: form ok; ssim 0.29 · specs: form ok; ssim 0.23 · checklist: form ok; ssim 0.32 · history: form ok; ssim 0.28 · physical-copies: form ok; ssim 0.15
- 390: topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.39 · approval-flow: form ok; ssim 0.19 · preview: form ok; ssim 0.31 · specs: form ok; ssim 0.23 · checklist: form ok; ssim 0.21 · history: form ok; ssim 0.09 · physical-copies: form ok; ssim 0.15

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 13 — مدیریت مقر و جیگ

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.4% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.24 · topbar-search: form ok; ssim -0.05 · topbar-date: form ok; ssim 0.33 · page-header: form ok; ssim 0.35 · page-chips: form ok; ssim 0.52 · kpis: form ok; ssim 0.10 · filters: form ok; ssim 0.50 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.41 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.56 · process: form ok; ssim 0.31
- 1180: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.23 · topbar-search: form ok; ssim -0.15 · topbar-date: form ok; ssim 0.45 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.25 · header-actions: form ok; ssim 0.54 · page-chips: form ok; ssim 0.46 · kpis: form ok; ssim 0.07 · filters: form ok; ssim 0.22 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.39 · table: form ok; ssim 0.03 · tasks: form ok; ssim 0.52 · process: form ok; ssim 0.29
- 768: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim -0.16 · page-header: form ok; ssim 0.37 · header-actions: form ok; ssim 0.19 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim 0.40 · filters: form ok; ssim 0.37 · qa-gate: form ok; ssim 0.50 · visual: form ok; ssim 0.29 · table: form ok; ssim 0.18 · tasks: form ok; ssim 0.55 · process: form ok; ssim 0.27
- 390: topbar: form ok; ssim 0.39 · topbar-search: form ok; ssim -0.11 · page-header: form ok; ssim 0.27 · header-actions: form ok; ssim 0.28 · page-chips: form ok; ssim 0.39 · kpis: form ok; ssim 0.28 · filters: form ok; ssim 0.32 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.18 · table: form ok; ssim 0.31 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.31

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 14 — نقشه و عملیات لیویس

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.8% | 100.0% |
| 1180 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.6% | 100.0% |
| 768 | 95.8% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 58.3% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.35 · topbar-search: form ok; ssim 0.04 · topbar-date: form ok; ssim 0.22 · topbar-user: form ok; ssim 0.51 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.12 · filters: form ok; ssim 0.52 · qa-gate: form ok; ssim 0.38 · visual: form ok; ssim 0.37 · table: form ok; ssim 0.32 · process: form ok; ssim 0.52
- 1180: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.35 · topbar-search: form ok; ssim -0.01 · topbar-date: form ok; ssim 0.38 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim 0.14 · filters: form ok; ssim 0.40 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.37 · table: form ok; ssim 0.33 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.48
- 768: topbar: form ok; ssim 0.32 · topbar-search: form ok; ssim -0.01 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.42 · header-actions: form ok; ssim 0.04 · page-chips: form ok; ssim 0.54 · kpis: form ok; ssim 0.36 · filters: form ok; ssim 0.34 · qa-gate: form ok; ssim 0.46 · visual: form ok; ssim 0.23 · table: form ok; ssim 0.38 · tasks: form ok; ssim 0.56 · process: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.37 · topbar-search: form ok; ssim 0.02 · topbar-user: form ok; ssim 0.50 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.22 · page-chips: form ok; ssim 0.36 · kpis: form ok; ssim 0.23 · filters: form ok; ssim 0.49 · qa-gate: form ok; ssim 0.39 · visual: form ok; ssim 0.30 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.11 · process: form ok; ssim 0.47

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 17 — بسته فنی و آزادسازی مهندسی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.9% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.9% | 100.0% |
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

- 1440: topbar: form ok; ssim 0.46 · topbar-search: form ok; ssim 0.25 · topbar-date: form ok; ssim 0.25 · header-actions: form ok; ssim 0.47 · kpis: form ok; ssim 0.03 · qa-gate: form ok; ssim 0.37 · visual: form ok; ssim 0.19 · table: form ok; ssim 0.19 · process: form ok; ssim 0.48
- 1180: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.50 · topbar-search: form ok; ssim 0.16 · topbar-date: form ok; ssim 0.23 · topbar-user: form ok; ssim 0.57 · page-chips: form ok; ssim 0.45 · kpis: form ok; ssim -0.00 · filters: form ok; ssim 0.42 · qa-gate: form ok; ssim 0.32 · visual: form ok; ssim 0.11 · table: form ok; ssim 0.20 · tasks: form ok; ssim 0.60 · process: form ok; ssim 0.47
- 768: topbar: form ok; ssim 0.49 · topbar-search: form ok; ssim 0.13 · page-header: form ok; ssim 0.33 · header-actions: form ok; ssim 0.25 · page-chips: form ok; ssim 0.44 · kpis: form ok; ssim 0.36 · filters: form ok; ssim 0.30 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.08 · table: form ok; ssim 0.18 · process: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.09 · header-actions: form ok; ssim 0.43 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.28 · filters: form ok; ssim 0.56 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.02 · table: form ok; ssim 0.23 · tasks: form ok; ssim 0.33 · process: form ok; ssim 0.45

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 05 — برگه تولید پویا PRD.Form

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 96.4% | 100.0% | 100.0% | 0 | 100.0% | 76.0% | 100.0% |
| 1180 | 96.6% | 96.2% | 100.0% | 100.0% | 0 | 100.0% | 77.1% | 100.0% |
| 768 | 96.0% | 95.8% | 100.0% | 100.0% | 0 | 100.0% | 72.3% | 100.0% |
| 390 | 95.2% | 95.8% | 100.0% | 100.0% | 0 | 100.0% | 64.1% | 100.0% |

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

- 1440: topbar-date: form ok; ssim -0.07 · header-actions: form ok; ssim 0.08 · order-card: form ok; ssim 0.30 · materials: form ok; ssim -0.03
- 1180: topbar: form ok; ssim 0.34 · topbar-date: form ok; ssim -0.07 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.40 · order-card: form ok; ssim 0.54 · materials: form ok; ssim -0.02
- 768: topbar: form ok; ssim 0.45 · topbar-user: form ok; ssim 0.52 · header-actions: form ok; ssim 0.29 · sheet-tabs: form ok; ssim 0.54 · print-header: form ok; ssim 0.30 · order-card: form ok; ssim 0.30 · materials-head: form ok; ssim 0.45 · materials-summary: form ok; ssim 0.46 · materials: form ok; ssim 0.10
- 390: topbar: form ok; ssim 0.24 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.27 · print-header: form ok; ssim 0.47 · order-card: form ok; ssim 0.42 · materials-head: form ok; ssim -0.09 · materials-summary: form ok; ssim 0.32 · materials: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 06 — فهرست قطعات برش listGH

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 97.2% | 100.0% | 100.0% | 0 | 100.0% | 81.2% | 100.0% |
| 1180 | 96.9% | 96.9% | 100.0% | 100.0% | 0 | 100.0% | 77.8% | 100.0% |
| 768 | 96.7% | 96.6% | 100.0% | 100.0% | 0 | 100.0% | 77.5% | 100.0% |
| 390 | 96.1% | 96.6% | 100.0% | 100.0% | 0 | 100.0% | 71.2% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 1180 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 768 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 390 (free): `div.p3grid «پیش‌نمایش و صدور»`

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
| print-header (سربرگ چاپی فهرست قطعات برش) | ok | 0.97 |  |
| cut-head (عنوان ردیف‌های قطعات و عملیات برش) | ok | 0.95 |  |
| cut-list (جدول قطعات برش (ستون‌های listGH)) | incomplete | 0.88 | «توضیحات تیغه»، «لیست قطعات آستر»، «جنس آستر»، «توضیحات» |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim -0.07 · header-actions: form ok; ssim 0.14 · cut-list: form ok; ssim 0.42
- 1180: topbar: form ok; ssim 0.34 · topbar-date: form ok; ssim -0.07 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.42 · cut-list: form ok; ssim 0.38
- 768: topbar: form ok; ssim 0.45 · topbar-user: form ok; ssim 0.52 · header-actions: form ok; ssim 0.34 · sheet-tabs: form ok; ssim 0.56 · print-header: form ok; ssim 0.31 · cut-head: form ok; ssim 0.49 · cut-list: form ok; ssim 0.31
- 390: topbar: form ok; ssim 0.24 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.31 · cut-head: form ok; ssim 0.20 · cut-list: form ok; ssim 0.32

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (2/2 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 15 — ویرایشگر BOM و کنترل معنایی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.0% | 100.0% |
| 1180 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.4% | 100.0% |
| 768 | 95.6% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 56.9% | 100.0% |
| 390 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.2% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 1180 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 768 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 390 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.93 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.52 |  |
| topbar-date (تاریخ امروز) | ok | 0.77 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.38 · topbar-search: form ok; ssim 0.46 · topbar-date: form ok; ssim 0.07 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.24 · kpis: form ok; ssim 0.17 · filters: form ok; ssim 0.43 · qa-gate: form ok; ssim 0.37 · visual: form ok; ssim 0.17 · table: form ok; ssim -0.09
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.42 · topbar-search: form ok; ssim 0.32 · topbar-date: form ok; ssim 0.38 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.29 · kpis: form ok; ssim 0.19 · filters: form ok; ssim 0.27 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.21 · table: form ok; ssim -0.15
- 768: topbar: form ok; ssim 0.40 · topbar-search: form ok; ssim 0.27 · topbar-user: form ok; ssim 0.58 · page-header: form ok; ssim 0.01 · header-actions: form ok; ssim 0.16 · page-chips: form ok; ssim 0.40 · kpis: form ok; ssim 0.46 · filters: form ok; ssim 0.29 · qa-gate: form ok; ssim 0.32 · visual: form ok; ssim 0.15 · table: form ok; ssim 0.20 · process: form ok; ssim 0.59
- 390: topbar: form ok; ssim 0.45 · topbar-search: form ok; ssim 0.23 · topbar-user: form ok; ssim 0.56 · page-header: form ok; ssim 0.27 · header-actions: form ok; ssim 0.43 · page-chips: form ok; ssim 0.34 · kpis: form ok; ssim 0.44 · filters: form ok; ssim 0.41 · qa-gate: form ok; ssim 0.17 · visual: form ok; ssim 0.15 · table: form ok; ssim -0.05 · tasks: form ok; ssim 0.49

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 16 — مسیر عملیات و OPC

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.4% | 100.0% |
| 1180 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.9% | 100.0% |
| 768 | 95.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.0% | 100.0% |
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
- 768: topbar: form ok; ssim 0.05 · topbar-search: form ok; ssim 0.37 · topbar-user: form ok; ssim 0.56 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.25 · kpis: form ok; ssim 0.45 · filters: form ok; ssim 0.15 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.19 · table: form ok; ssim -0.05 · process: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.15 · topbar-search: form ok; ssim 0.35 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.50 · page-chips: form ok; ssim 0.45 · kpis: form ok; ssim 0.41 · filters: form ok; ssim 0.45 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.14 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.51

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 03 — اتاق کنترل برنامه‌ریزی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.5% | 100.0% |
| 1180 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.3% | 100.0% |
| 768 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.8% | 100.0% |
| 390 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.8% | 100.0% |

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

- 1440: side-menu: form ok; ssim -0.00 · topbar-date: form ok; ssim 0.16 · filters: form ok; ssim 0.46 · gantt: form ok; ssim 0.34 · line-load: form ok; ssim 0.31 · bottlenecks: form ok; ssim 0.52 · risk-serials: form ok; ssim 0.37 · decisions: form ok; ssim 0.24 · commitments: form ok; ssim 0.44
- 1180: side-menu: form ok; ssim -0.00 · topbar-date: form ok; ssim 0.16 · filters: form ok; ssim 0.54 · gantt: form ok; ssim 0.42 · line-load: form ok; ssim 0.39 · bottlenecks: form ok; ssim 0.45 · risk-serials: form ok; ssim 0.25 · decisions: form ok; ssim 0.23 · commitments: form ok; ssim 0.38
- 768: side-menu: form ok; ssim -0.00 · topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim 0.17 · filters: form ok; ssim 0.33 · gantt: form ok; ssim 0.43 · line-load: form ok; ssim 0.48 · bottlenecks: form ok; ssim 0.39 · risk-serials: form ok; ssim 0.19 · decisions: form ok; ssim 0.15 · commitments: form ok; ssim 0.52
- 390: topbar: form ok; ssim 0.55 · menu-toggle: form ok; ssim 0.44 · filters: form ok; ssim 0.35 · kpis: form ok; ssim 0.29 · gantt: form ok; ssim 0.21 · line-load: form ok; ssim 0.26 · bottlenecks: form ok; ssim 0.47 · risk-serials: form ok; ssim -0.04 · decisions: form ok; ssim 0.12 · commitments: form ok; ssim 0.55

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (8/8 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 30 — برنامه سفارش‌های فصلی، ماهانه و هفتگی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.5% | 100.0% |
| 1180 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.2% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.7% | 100.0% |
| 390 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.5% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی CZTBD (محیط آزما»`
Extra sections below all mockup regions at 1180 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی CZTBD (محیط آزما»`
Extra sections below all mockup regions at 768 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی CZTBD (محیط آزما»`
Extra sections below all mockup regions at 390 (free): `section.panel[version-panel] «نسخه‌ها و خطوط پیش‌بینی — برنامه ماه ساختگی CZTBD (محیط آزما»`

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
- 1180: topbar: form ok; ssim 0.49 · kpis: form ok; ssim 0.08 · bom-aggregate: form ok; ssim 0.19
- 768: kpis: form ok; ssim 0.09 · double-count: form ok; ssim 0.17 · bom-aggregate: form ok; ssim 0.26 · coverage: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.34 · program-structure: form ok; ssim 0.42 · double-count: form ok; ssim 0.39 · bom-aggregate: form ok; ssim 0.30

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 31 — زمان‌بندی تفصیلی و صف عملیات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.3% | 100.0% |
| 1180 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.7% | 100.0% |
| 768 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.0% | 100.0% |
| 390 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.4% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[fasttrack-panel] «درخواست‌های مسیر سریع (Fast Track)»`
Extra sections below all mockup regions at 1180 (free): `section.panel[fasttrack-panel] «درخواست‌های مسیر سریع (Fast Track)»`
Extra sections below all mockup regions at 768 (free): `section.panel[fasttrack-panel] «درخواست‌های مسیر سریع (Fast Track)»`
Extra sections below all mockup regions at 390 (free): `section.panel[fasttrack-panel] «درخواست‌های مسیر سریع (Fast Track)»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.69 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.78 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.86 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| gantt (زمان‌بندی محدود به ظرفیت — Gantt) | ok | 0.95 |  |
| risk-commitments (ریسک و تعهدها) | ok | 0.86 |  |
| replanning-rules (قواعد Replanning و Fast Track) | ok | 0.86 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.13 · page-header: form ok; ssim 0.59 · kpis: form ok; ssim 0.24 · gantt: form ok; ssim 0.04 · risk-commitments: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.54 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.23 · gantt: form ok; ssim 0.07 · risk-commitments: form ok; ssim 0.30
- 768: page-header: form ok; ssim 0.59 · kpis: form ok; ssim 0.43 · gantt: form ok; ssim 0.17 · risk-commitments: form ok; ssim 0.19
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · gantt: form ok; ssim 0.34 · risk-commitments: form ok; ssim 0.35 · replanning-rules: form ok; ssim 0.59

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 32 — شبیه‌ساز ظرفیت و تخصیص منابع

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.5% | 100.0% |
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
- 768: page-header: form ok; ssim 0.60 · kpis: form ok; ssim 0.16 · transfer-form: form ok; ssim 0.33 · net-effect: form ok; ssim 0.36 · resources: form ok; ssim -0.22
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.14 · transfer-form: form ok; ssim 0.16 · net-effect: form ok; ssim 0.40 · resources: form ok; ssim 0.29

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 51 — نگهداری ماشین‌ها و کالیبراسیون

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.3% | 100.0% |
| 1180 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.0% | 100.0% |
| 768 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.4% | 100.0% |
| 390 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.2% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-12247A5F»`
Extra sections below all mockup regions at 1180 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-12247A5F»`
Extra sections below all mockup regions at 768 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-12247A5F»`
Extra sections below all mockup regions at 390 (free): `section.panel[machine-capacity] «اثر ظرفیت ماشین SYN-M-12247A5F»`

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

- 1440: topbar: form ok; ssim 0.49 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.21 · machines: form ok; ssim 0.04 · maintenance: form ok; ssim 0.34 · service-flow: form ok; ssim 0.23
- 1180: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.53 · kpis: form ok; ssim 0.25 · machines: form ok; ssim 0.10 · maintenance: form ok; ssim 0.32 · service-flow: form ok; ssim 0.36
- 768: kpis: form ok; ssim 0.35 · machines: form ok; ssim 0.16 · maintenance: form ok; ssim 0.09 · service-flow: form ok; ssim 0.51
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.34 · machines: form ok; ssim 0.13 · maintenance: form ok; ssim 0.09 · service-flow: form ok; ssim 0.29

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 49 — موجودی، شمارش دوره‌ای و مرجوعی مواد

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.6% | 100.0% |
| 1180 | 95.3% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 78.4% | 100.0% |
| 768 | 96.0% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 84.9% | 100.0% |
| 390 | 95.6% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 80.5% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.24 · stock: form ok; ssim 0.23 · counts: form ok; ssim 0.48
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.48 · kpis: form ok; ssim 0.27 · stock: form ok; ssim 0.19 · counts: form ok; ssim 0.20
- 768: kpis: form ok; ssim 0.38 · stock: form ok; ssim 0.28 · counts: form ok; ssim 0.26 · flow: form ok; ssim 0.57
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.40 · stock: form ok; ssim 0.56 · counts: form ok; ssim 0.20 · flow: form ok; ssim 0.07

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 18 — جداسازی و رزرو مواد

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.6% | 100.0% |
| 1180 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 55.1% | 100.0% |
| 768 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.3% | 100.0% |
| 390 | 95.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.5% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.31 · topbar-search: form ok; ssim 0.01 · topbar-date: form ok; ssim 0.29 · topbar-user: form ok; ssim 0.57 · page-header: form ok; ssim 0.09 · header-actions: form ok; ssim 0.47 · kpis: form ok; ssim 0.20 · filters: form ok; ssim 0.56 · qa-gate: form ok; ssim 0.55 · visual: form ok; ssim 0.22 · table: form ok; ssim 0.29 · process: form ok; ssim 0.54
- 1180: side-menu: form ok; ssim 0.52 · topbar: form ok; ssim 0.29 · topbar-search: form ok; ssim 0.02 · topbar-date: form ok; ssim 0.04 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.19 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim 0.19 · filters: form ok; ssim 0.32 · qa-gate: form ok; ssim 0.42 · visual: form ok; ssim 0.18 · table: form ok; ssim 0.23 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.51
- 768: topbar: form ok; ssim 0.25 · topbar-search: form ok; ssim 0.04 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.20 · header-actions: form ok; ssim 0.25 · kpis: form ok; ssim 0.44 · filters: form ok; ssim 0.34 · qa-gate: form ok; ssim 0.48 · visual: form ok; ssim 0.13 · table: form ok; ssim 0.33 · tasks: form ok; ssim 0.39 · process: form ok; ssim 0.41
- 390: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.15 · topbar-user: form ok; ssim 0.51 · page-header: form ok; ssim 0.13 · header-actions: form ok; ssim 0.32 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.37 · filters: form ok; ssim 0.50 · qa-gate: form ok; ssim 0.29 · visual: form ok; ssim 0.11 · table: form ok; ssim 0.20 · tasks: form ok; ssim 0.21 · process: form ok; ssim 0.51

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 19 — کسری‌ها و پرونده GAP

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.9% | 100.0% |
| 1180 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 54.8% | 100.0% |
| 768 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.1% | 100.0% |
| 390 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.69 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.73 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.80 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.77 |  |
| filters (نوار فیلتر) | ok | 0.64 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.90 |  |
| visual (Manifest بسته فنی) | ok | 0.91 |  |
| table (نسخه‌های داخل بسته) | ok | 0.84 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.61 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.61 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.22 · topbar-search: form ok; ssim 0.25 · topbar-date: form ok; ssim -0.02 · topbar-user: form ok; ssim 0.50 · page-header: form ok; ssim 0.13 · header-actions: form ok; ssim 0.43 · kpis: form ok; ssim 0.25 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.20 · table: form ok; ssim 0.21 · tasks: form ok; ssim 0.48 · process: form ok; ssim 0.52
- 1180: side-menu: form ok; ssim 0.55 · topbar: form ok; ssim 0.17 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim -0.04 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.30 · page-chips: form ok; ssim 0.45 · kpis: form ok; ssim 0.26 · filters: form ok; ssim 0.38 · qa-gate: form ok; ssim 0.18 · visual: form ok; ssim 0.21 · table: form ok; ssim 0.22 · tasks: form ok; ssim 0.30 · process: form ok; ssim 0.50
- 768: topbar: form ok; ssim 0.08 · topbar-search: form ok; ssim 0.39 · topbar-user: form ok; ssim 0.52 · page-header: form ok; ssim 0.08 · header-actions: form ok; ssim 0.21 · kpis: form ok; ssim 0.51 · filters: form ok; ssim 0.42 · qa-gate: form ok; ssim 0.54 · visual: form ok; ssim 0.10 · table: form ok; ssim 0.37 · tasks: form ok; ssim 0.42 · process: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.18 · topbar-search: form ok; ssim 0.38 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.12 · header-actions: form ok; ssim 0.24 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.40 · filters: form ok; ssim 0.50 · qa-gate: form ok; ssim 0.42 · visual: form ok; ssim 0.08 · table: form ok; ssim 0.27 · tasks: form ok; ssim 0.14 · process: form ok; ssim 0.48

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 20 — نیازسنجی و تأمین تجمیعی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 57.5% | 100.0% |
| 1180 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.4% | 100.0% |
| 768 | 95.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 53.5% | 100.0% |
| 390 | 95.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.5% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.56 |  |
| topbar-user (کاربر) | ok | 0.82 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.73 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.86 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.95 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.74 |  |
| filters (نوار فیلتر) | ok | 0.58 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.89 |  |
| visual (Manifest بسته فنی) | ok | 0.90 |  |
| table (نسخه‌های داخل بسته) | ok | 0.82 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.58 |  |
| process (مسیر فرآیند و مالکیت) | ok | 0.58 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.21 · topbar-search: form ok; ssim 0.25 · topbar-date: form ok; ssim -0.03 · topbar-user: form ok; ssim 0.50 · page-header: form ok; ssim 0.25 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.21 · filters: form ok; ssim 0.15 · qa-gate: form ok; ssim 0.39 · visual: form ok; ssim 0.19 · table: form ok; ssim 0.40 · tasks: form ok; ssim 0.42
- 1180: side-menu: form ok; ssim 0.55 · topbar: form ok; ssim 0.16 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim -0.04 · topbar-user: form ok; ssim 0.45 · page-header: form ok; ssim 0.29 · page-chips: form ok; ssim 0.59 · kpis: form ok; ssim 0.25 · filters: form ok; ssim 0.17 · qa-gate: form ok; ssim 0.31 · visual: form ok; ssim 0.16 · table: form ok; ssim 0.40 · tasks: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.07 · topbar-search: form ok; ssim 0.39 · topbar-user: form ok; ssim 0.52 · page-header: form ok; ssim 0.18 · header-actions: form ok; ssim 0.20 · kpis: form ok; ssim 0.44 · filters: form ok; ssim 0.04 · qa-gate: form ok; ssim 0.16 · visual: form ok; ssim 0.12 · table: form ok; ssim 0.58 · tasks: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.17 · topbar-search: form ok; ssim 0.38 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.26 · header-actions: form ok; ssim 0.50 · page-chips: form ok; ssim 0.55 · kpis: form ok; ssim 0.39 · filters: form ok; ssim -0.27 · qa-gate: form ok; ssim 0.16 · visual: form ok; ssim 0.22 · table: form ok; ssim 0.56 · tasks: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 24 — تضمین کیفیت مواد و قرنطینه (QA)

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.6% | 100.0% |
| 1180 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.4% | 100.0% |
| 768 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.4% | 100.0% |
| 390 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.3% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.10 · topbar-search: form ok; ssim -0.07 · topbar-date: form ok; ssim 0.13 · topbar-user: form ok; ssim 0.47 · page-header: form ok; ssim 0.51 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.49 · table: form ok; ssim 0.15 · standard: form ok; ssim 0.30 · alerts: form ok; ssim 0.45 · tasks: form ok; ssim 0.57 · rules: form ok; ssim 0.55
- 1180: side-menu: form ok; ssim 0.44 · topbar: form ok; ssim 0.12 · topbar-search: form ok; ssim 0.05 · topbar-date: form ok; ssim 0.02 · topbar-user: form ok; ssim 0.44 · header-actions: form ok; ssim 0.44 · kpis: form ok; ssim 0.51 · table: form ok; ssim 0.14 · standard: form ok; ssim 0.24 · alerts: form ok; ssim 0.32 · tasks: form ok; ssim 0.52 · rules: form ok; ssim 0.39
- 768: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.08 · topbar-user: form ok; ssim 0.49 · page-header: form ok; ssim 0.37 · header-actions: form ok; ssim 0.34 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.30 · flow: form ok; ssim 0.53 · table: form ok; ssim -0.01 · standard: form ok; ssim 0.45 · alerts: form ok; ssim -0.08 · rules: form ok; ssim 0.58
- 390: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim 0.07 · topbar-user: form ok; ssim 0.45 · header-actions: form ok; ssim 0.60 · page-chips: form ok; ssim 0.37 · kpis: form ok; ssim 0.39 · flow: form ok; ssim 0.34 · table: form ok; ssim 0.24 · standard: form ok; ssim 0.32 · alerts: form ok; ssim 0.22 · tasks: form ok; ssim 0.41 · rules: form ok; ssim 0.33

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 43 — مرکز ورود فایل‌های راهکاران

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.4% | 100.0% |
| 1180 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.9% | 100.0% |
| 768 | 95.4% | 100.0% | 90.9% | 90.9% | 0 | 100.0% | 76.6% | 100.0% |
| 390 | 96.3% | 100.0% | 90.9% | 90.9% | 0 | 100.0% | 85.7% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[import-batches] «دسته‌های ورود»`, `section.panel[batch-detail] «دسته syn-stock-cztbd.xlsx»`, `section.panel[snapshots-panel] «Snapshotهای راهکاران»`
Extra sections below all mockup regions at 1180 (free): `section.panel[import-batches] «دسته‌های ورود»`, `section.panel[batch-detail] «دسته syn-stock-cztbd.xlsx»`, `section.panel[snapshots-panel] «Snapshotهای راهکاران»`
Extra sections below all mockup regions at 768 (free): `section.panel[import-batches] «دسته‌های ورود»`, `section.panel[batch-detail] «دسته syn-stock-cztbd.xlsx»`, `section.panel[snapshots-panel] «Snapshotهای راهکاران»`
Extra sections below all mockup regions at 390 (free): `section.panel[import-batches] «دسته‌های ورود»`, `section.panel[batch-detail] «دسته syn-stock-cztbd.xlsx»`, `section.panel[snapshots-panel] «Snapshotهای راهکاران»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.78 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.81 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| wizard (جادوگر ورود Excel به Staging) | ok | 0.94 |  |
| mapping (نگاشت هدرهای راهکاران) | ok | 0.94 |  |
| load-control (کنترل بارگذاری و تکرار) | ok | 0.83 |  |
| data-flow (منبع حقیقت و گردش داده) | ok | 0.83 | 768: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.49 · topbar-date: form ok; ssim 0.13 · header-actions: form ok; ssim 0.55 · kpis: form ok; ssim 0.19 · wizard: form ok; ssim 0.44 · mapping: form ok; ssim 0.20 · data-flow: form ok; ssim 0.57
- 1180: topbar: form ok; ssim 0.56 · header-actions: form ok; ssim 0.56 · kpis: form ok; ssim 0.20 · wizard: form ok; ssim 0.36 · mapping: form ok; ssim 0.27 · data-flow: form ok; ssim 0.53
- 768: topbar: form ok; ssim 0.60 · topbar-search: form ok; ssim 0.59 · header-actions: form ok; ssim 0.54 · kpis: form ok; ssim 0.29 · wizard: form ok; ssim 0.26 · mapping: form ok; ssim 0.09 · data-flow: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.56 · kpis: form ok; ssim 0.25 · wizard: form ok; ssim 0.45 · mapping: form ok; ssim 0.31 · data-flow: form ok; ssim 0.49

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 44 — مرکز مغایرت و تطبیق اطلاعات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 99.4% | 100.0% | 100.0% | 0 | 100.0% | 69.9% | 100.0% |
| 1180 | 97.6% | 99.3% | 100.0% | 100.0% | 0 | 100.0% | 77.7% | 100.0% |
| 768 | 97.6% | 99.3% | 100.0% | 100.0% | 0 | 100.0% | 78.0% | 100.0% |
| 390 | 97.6% | 99.3% | 100.0% | 100.0% | 0 | 100.0% | 77.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.70 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.81 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| findings (فهرست مغایرت و منبع داده) | incomplete | 0.94 | «نیازمند QA» |
| control (کنترل مجموع و امضای ورود داده) | ok | 0.94 |  |
| authority (مرجع رسمی و حدود اختیار) | ok | 0.92 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.47 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.26 · findings: form ok; ssim 0.20 · control: form ok; ssim 0.24 · authority: form ok; ssim 0.34
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.54 · kpis: form ok; ssim 0.27 · findings: form ok; ssim 0.24 · control: form ok; ssim 0.29 · authority: form ok; ssim 0.35
- 768: kpis: form ok; ssim 0.47 · findings: form ok; ssim 0.19 · control: form ok; ssim 0.19 · authority: form ok; ssim 0.23
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.42 · findings: form ok; ssim 0.29 · control: form ok; ssim 0.22 · authority: form ok; ssim 0.14

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34 — COMPLETE, reviewed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.9% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.0% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.0% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.2% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.86 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.23
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.02
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.20

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-new — COMPLETE, made through the UI, not reviewed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.9% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.3% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.7% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.3% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.86 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.29 · calculator: form ok; ssim 0.12 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.23
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.46 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.02
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.53 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.20

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-toman — the estimate of 34, amounts shown in toman

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.1% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.3% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.3% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.3% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.86 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.23
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.49 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.53 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.20

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-labour — INCOMPLETE: no labour rate

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.4% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.5% | 100.0% |
| 768 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.5% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.88 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.88 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.60 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.30 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.16 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-overhead — INCOMPLETE: no overhead rate

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.3% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.8% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.4% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.6% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.93 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.93 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.78 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.09 · curve: form ok; ssim 0.34 · versions: form ok; ssim 0.22
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.48 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-inputs — INCOMPLETE: no labour, machine and overhead rate, no material price

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.1% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.4% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.9% | 100.0% |
| 390 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.0% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.93 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.93 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.78 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.34 · versions: form ok; ssim 0.22
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.45 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.48 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-waiting — INCOMPLETE: work minutes on a waiting operation, no rule

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.1% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.7% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.5% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.5% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.88 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.88 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.60 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.30 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-hidden — finance manager, hidden labour rate: no amount

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.2% | 97.7% | 100.0% | 100.0% | 0 | 93.8% | 71.4% | 100.0% |
| 1180 | 96.0% | 97.5% | 100.0% | 100.0% | 0 | 93.8% | 80.4% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.0% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.0% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | incomplete | 0.97 | items 4/8 |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.65 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.97 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.97 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.93 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: icons 5 (mockup 8; need 6+); ssim 0.74 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.27
- 1180: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.53 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.12 · versions: form ok; ssim -0.09
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.51 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 5 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-owner — owner, his estimate to review, amounts not shown yet

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.6% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 63.2% | 100.0% |
| 1180 | 96.5% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 72.1% | 100.0% |
| 768 | 96.0% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 67.7% | 100.0% |
| 390 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.2% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | incomplete | 0.53 | «ایجاد پیش‌نویس پیشنهاد قیمت» |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.97 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.97 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.93 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.06 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.27
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.56 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.12 · versions: form ok; ssim -0.09
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.50 · calculator: form ok; ssim 0.19 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-owner-open — owner, the same estimate after a fresh MFA

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.0% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 66.3% | 100.0% |
| 1180 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.5% | 100.0% |
| 768 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 68.9% | 100.0% |
| 390 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.2% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | incomplete | 0.53 | «ایجاد پیش‌نویس پیشنهاد قیمت» |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.87 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.12 · versions: form ok; ssim 0.26
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.19 · versions: form ok; ssim -0.09
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.50 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.21

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-owner-finance — owner, an estimate that Finance reviews

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 65.6% | 100.0% |
| 1180 | 96.9% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 76.3% | 100.0% |
| 768 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 68.3% | 100.0% |
| 390 | 96.7% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 74.8% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | incomplete | 0.53 | «ایجاد پیش‌نویس پیشنهاد قیمت» |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.85 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.26
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.24 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.16 · versions: form ok; ssim -0.08
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.17

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-commercial — commercial officer, no breakdown

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.6% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.9% | 100.0% |
| 768 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.8% | 100.0% |
| 390 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.3% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.65 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.97 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.97 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.91 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.34 · calculator: form ok; ssim 0.06 · curve: form ok; ssim 0.11 · versions: form ok; ssim 0.27
- 1180: topbar: form ok; ssim 0.52 · kpis: form ok; ssim 0.55 · calculator: form ok; ssim 0.16 · curve: form ok; ssim 0.16 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.07
- 390: topbar: form ok; ssim 0.58 · kpis: form ok; ssim 0.51 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.44 · versions: form ok; ssim 0.20

Style checks at 1440: side-menu-icons ok (menu visible, 11 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-outdated — outdated: a price and a rate were replaced

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.8% | 100.0% |
| 1180 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.5% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.9% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.8% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.84 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.26 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.18 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.16 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-outdated-fin — finance manager, outdated, review closed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.4% | 97.7% | 100.0% | 100.0% | 0 | 93.8% | 73.2% | 100.0% |
| 1180 | 96.4% | 97.5% | 100.0% | 100.0% | 0 | 93.8% | 84.3% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.6% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | incomplete | 0.97 | items 4/8 |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.65 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.85 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: icons 5 (mockup 8; need 6+); ssim 0.74 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.26
- 1180: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.53 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.24 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.16 · versions: form ok; ssim -0.08
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 5 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-replaced — outdated: a newer BOM revision, calculate on the present basis

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.7% | 100.0% |
| 1180 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.3% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.3% | 100.0% |
| 390 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.2% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.89 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.89 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.62 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.22
- 1180: topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.43 · versions: form ok; ssim -0.04
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-nobasis — [simulated] outdated, the style has no approved basis now

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.6% | 100.0% |
| 1180 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.6% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.7% | 100.0% |
| 390 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.2% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.84 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.24
- 1180: topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.43 · versions: form ok; ssim -0.04
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-empty — [simulated] no estimate and no quote yet

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.4% | 100.0% |
| 1180 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.3% | 100.0% |
| 768 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.7% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.6% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.97 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.97 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.95 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.08 · versions: form ok; ssim 0.38
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.28 · curve: form ok; ssim 0.15 · versions: form ok; ssim 0.32
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.33 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.33

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-all — [simulated] INCOMPLETE: every reason of the contract

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.8% | 100.0% |
| 1180 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.1% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.1% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.88 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.88 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.60 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.29 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.38 · versions: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.45 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.28 · curve: form ok; ssim 0.47 · versions: form ok; ssim -0.02
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.36 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.20

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-old — [simulated] an estimate of the older rule: these costs have no rule

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.7% | 100.0% |
| 1180 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.9% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.4% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.80 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.83 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.93 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.93 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.78 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.09 · curve: form ok; ssim 0.44 · versions: form ok; ssim 0.22
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.20
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.21 · curve: form ok; ssim 0.46 · versions: form ok; ssim -0.04
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 35 — گزارش‌ها و داشبورد مدیریتی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.7% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.0% | 100.0% |
| 768 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.4% | 100.0% |
| 390 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.3% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[metric-dictionary] «دیکشنری شاخص‌ها»`
Extra sections below all mockup regions at 1180 (free): `section.panel[metric-dictionary] «دیکشنری شاخص‌ها»`
Extra sections below all mockup regions at 768 (free): `section.panel[metric-dictionary] «دیکشنری شاخص‌ها»`
Extra sections below all mockup regions at 390 (free): `section.panel[metric-dictionary] «دیکشنری شاخص‌ها»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.72 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.79 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.93 |  |
| trend (روند خروجی استاندارد و برنامه) | ok | 0.99 |  |
| quality (کیفیت / تحویل / منابع) | ok | 0.99 |  |
| reports (گزارش‌های قابل انتخاب) | ok | 0.99 |  |
| definitions (شفافیت تعریف شاخص‌ها) | ok | 0.99 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.25 · trend: form ok; ssim 0.14 · quality: form ok; ssim 0.08
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · trend: form ok; ssim 0.18 · quality: form ok; ssim 0.06
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.47 · trend: form ok; ssim 0.15 · quality: form ok; ssim 0.30 · reports: form ok; ssim 0.39
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · trend: form ok; ssim 0.26 · quality: form ok; ssim 0.54 · reports: form ok; ssim 0.50 · definitions: form ok; ssim 0.50

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 37 — عملکرد کارکنان و خطوط

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.8% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.8% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.7% | 100.0% |
| 390 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.0% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.74 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.82 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.86 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| individual (عملکرد فردی و هدف نسخه‌دار) [PHASE_07] | ok | 0.97 | later phase: honest «در دست ساخت» in place |
| time-quality (توزیع زمان و کیفیت کار) [PHASE_07] | ok | 0.97 | later phase: honest «در دست ساخت» in place |
| deviation (دلیل انحراف از برنامه) [PHASE_07] | ok | 0.95 | later phase: honest «در دست ساخت» in place |
| line-trend (روند خروجی خطوط) [PHASE_07] | ok | 0.95 | later phase: honest «در دست ساخت» in place |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.57 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.25 · individual: form ok; ssim 0.11 · time-quality: form ok; ssim 0.35 · deviation: form ok; ssim 0.57 · line-trend: form ok; ssim 0.15
- 1180: side-menu: form ok; ssim 0.57 · page-header: form ok; ssim 0.49 · kpis: form ok; ssim 0.25 · individual: form ok; ssim 0.17 · time-quality: form ok; ssim 0.35 · line-trend: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.59 · topbar-search: form ok; ssim 0.60 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.38 · individual: form ok; ssim 0.11 · time-quality: form ok; ssim 0.37 · deviation: form ok; ssim 0.53 · line-trend: form ok; ssim 0.15
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.38 · individual: form ok; ssim 0.20 · time-quality: form ok; ssim 0.34 · deviation: form ok; ssim 0.26 · line-trend: form ok; ssim 0.30

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38 — HR officer, list not asked for

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.1% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.7% | 100.0% |
| 768 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.7% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.7% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 1180 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 768 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 390 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.83 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| skill-file (پرونده مهارت و صلاحیت فرد) | ok | 0.97 |  |
| pay-effect (عملکرد، آموزش و تأثیر بر حقوق) | ok | 0.97 |  |
| requests (درخواست‌های تأیید و تغییرات نسخه‌دار) | ok | 0.94 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.20 · skill-file: form ok; ssim 0.14 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.41
- 1180: topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.21 · skill-file: form ok; ssim -0.00 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.38
- 768: kpis: form ok; ssim 0.32 · skill-file: form ok; ssim -0.00 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.32
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · skill-file: form ok; ssim 0.16 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim 0.27

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-list — HR officer, list of requests

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.8% | 100.0% |
| 1180 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.4% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.0% | 100.0% |
| 390 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.8% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 1180 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 768 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 390 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`, `div.grid-half «گواهی‌ها»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.83 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| skill-file (پرونده مهارت و صلاحیت فرد) | ok | 0.97 |  |
| pay-effect (عملکرد، آموزش و تأثیر بر حقوق) | ok | 0.97 |  |
| requests (درخواست‌های تأیید و تغییرات نسخه‌دار) | ok | 0.74 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.21 · skill-file: form ok; ssim 0.14 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.25
- 1180: topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.21 · skill-file: form ok; ssim -0.00 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.24
- 768: kpis: form ok; ssim 0.33 · skill-file: form ok; ssim -0.01 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.35 · skill-file: form ok; ssim 0.16 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim -0.03

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-pm — production manager, list not asked for

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.8% | 100.0% |
| 1180 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.6% | 100.0% |
| 768 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.2% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.9% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.65 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.83 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| skill-file (پرونده مهارت و صلاحیت فرد) | ok | 0.97 |  |
| pay-effect (عملکرد، آموزش و تأثیر بر حقوق) | ok | 0.97 |  |
| requests (درخواست‌های تأیید و تغییرات نسخه‌دار) | ok | 0.94 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · skill-file: form ok; ssim 0.09 · pay-effect: form ok; ssim 0.52 · requests: form ok; ssim 0.41
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.45 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.31 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.44 · requests: form ok; ssim 0.38
- 768: kpis: form ok; ssim 0.42 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.32
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.47 · skill-file: form ok; ssim 0.21 · pay-effect: form ok; ssim 0.40 · requests: form ok; ssim 0.27

Style checks at 1440: side-menu-icons ok (menu visible, 21 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-pm-list — production manager, requests at his stage

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.5% | 100.0% |
| 1180 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.4% | 100.0% |
| 768 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.4% | 100.0% |
| 390 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.5% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.65 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.83 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| skill-file (پرونده مهارت و صلاحیت فرد) | ok | 0.97 |  |
| pay-effect (عملکرد، آموزش و تأثیر بر حقوق) | ok | 0.97 |  |
| requests (درخواست‌های تأیید و تغییرات نسخه‌دار) | ok | 0.87 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · skill-file: form ok; ssim 0.09 · pay-effect: form ok; ssim 0.52 · requests: form ok; ssim 0.03
- 1180: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.45 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.32 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.44 · requests: form ok; ssim 0.05
- 768: kpis: form ok; ssim 0.44 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.07
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.47 · skill-file: form ok; ssim 0.21 · pay-effect: form ok; ssim 0.40 · requests: form ok; ssim 0.07

Style checks at 1440: side-menu-icons ok (menu visible, 21 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-hrm-list — HR manager, list of requests

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 98.3% | 100.0% | 100.0% | 0 | 100.0% | 69.7% | 100.0% |
| 1180 | 97.0% | 98.1% | 100.0% | 100.0% | 0 | 100.0% | 75.2% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.0% | 100.0% |
| 390 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.0% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 1180 (free): `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 768 (free): `div.grid-half «گواهی‌ها»`
Extra sections below all mockup regions at 390 (free): `div.grid-half «گواهی‌ها»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | incomplete | 0.97 | items 5/8 |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.65 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.83 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| skill-file (پرونده مهارت و صلاحیت فرد) | ok | 0.97 |  |
| pay-effect (عملکرد، آموزش و تأثیر بر حقوق) | ok | 0.97 |  |
| requests (درخواست‌های تأیید و تغییرات نسخه‌دار) | ok | 0.74 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.21 · skill-file: form ok; ssim 0.21 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.11
- 1180: topbar: form ok; ssim 0.45 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.21 · skill-file: form ok; ssim 0.18 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.15
- 768: kpis: form ok; ssim 0.33 · skill-file: form ok; ssim -0.02 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.35 · skill-file: form ok; ssim 0.32 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim -0.03

Style checks at 1440: side-menu-icons ok (menu visible, 6 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-owner-list — owner, list of requests

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.6% | 100.0% |
| 1180 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.9% | 100.0% |
| 768 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.4% | 100.0% |
| 390 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.3% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.83 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| skill-file (پرونده مهارت و صلاحیت فرد) | ok | 0.97 |  |
| pay-effect (عملکرد، آموزش و تأثیر بر حقوق) | ok | 0.97 |  |
| requests (درخواست‌های تأیید و تغییرات نسخه‌دار) | ok | 0.74 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.29 · skill-file: form ok; ssim 0.09 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.10
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.31 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.15
- 768: kpis: form ok; ssim 0.42 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.45 · skill-file: form ok; ssim 0.21 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim -0.03

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-run — [simulated] only hr.labour_rate.run

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.1% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.1% | 100.0% |
| 768 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.3% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.8% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`
Extra sections below all mockup regions at 1180 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`
Extra sections below all mockup regions at 768 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`
Extra sections below all mockup regions at 390 (free): `section.panel[labour-run] «محاسبه نرخ گروه مهارت»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.64 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.83 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.85 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.92 |  |
| skill-file (پرونده مهارت و صلاحیت فرد) | ok | 0.97 |  |
| pay-effect (عملکرد، آموزش و تأثیر بر حقوق) | ok | 0.97 |  |
| requests (درخواست‌های تأیید و تغییرات نسخه‌دار) | ok | 0.94 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.34 · skill-file: form ok; ssim 0.09 · pay-effect: form ok; ssim 0.52 · requests: form ok; ssim 0.53
- 1180: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.36 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.44 · requests: form ok; ssim 0.48
- 768: kpis: form ok; ssim 0.50 · skill-file: form ok; ssim 0.11 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.49 · skill-file: form ok; ssim 0.21 · pay-effect: form ok; ssim 0.40 · requests: form ok; ssim 0.40

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

