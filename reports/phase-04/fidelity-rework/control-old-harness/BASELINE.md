# UI fidelity baseline (DEC-061) — PHASE_02/03/04 pages

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `d8f1656ab9ad` · 2026-12-18 · browser channel chromium · threshold 95.0% at every width.
Working tree: clean.
Environment: node v24.22.3, browser 158.0.8127.88, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 05 برگه تولید پویا PRD.Form | 96.8% | 96.5% | 96.1% | 95.2% | 95.2% | yes |
| 06 فهرست قطعات برش listGH | 97.3% | 96.9% | 96.7% | 89.0% | 89.0% | no |

## Page 05 — برگه تولید پویا PRD.Form

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 96.4% | 100.0% | 100.0% | 0 | 100.0% | 78.6% | 100.0% |
| 1180 | 96.5% | 96.2% | 100.0% | 100.0% | 0 | 100.0% | 76.8% | 100.0% |
| 768 | 96.1% | 95.8% | 100.0% | 100.0% | 0 | 100.0% | 73.9% | 100.0% |
| 390 | 95.2% | 95.8% | 100.0% | 100.0% | 0 | 100.0% | 64.9% | 100.0% |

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
| print-header (سربرگ چاپی برگه تولید) | ok | 0.95 |  |
| order-card (مشخصات سفارش و شناسنامه تولید) | incomplete | 0.95 | «شماره پیوست»، «فصل سفارش»، «وضعیت WBS02» |
| review-card (وضعیت بازبینی و چاپ) | incomplete | 0.95 | «متریال‌های نمونه» |
| materials-head (عنوان جدول متریال‌ها) | ok | 0.80 |  |
| materials-summary (خلاصه نقش‌های متریال) | ok | 0.72 |  |
| materials (جدول متریال‌ها) | ok | 0.98 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim -0.10 · header-actions: form ok; ssim 0.08 · order-card: form ok; ssim 0.52 · materials: form ok; ssim -0.03
- 1180: topbar: form ok; ssim 0.35 · topbar-date: form ok; ssim -0.10 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.40 · order-card: form ok; ssim 0.52 · materials: form ok; ssim -0.03
- 768: topbar: form ok; ssim 0.45 · topbar-user: form ok; ssim 0.52 · header-actions: form ok; ssim 0.29 · sheet-tabs: form ok; ssim 0.54 · print-header: form ok; ssim 0.30 · order-card: form ok; ssim 0.42 · materials-head: form ok; ssim 0.45 · materials-summary: form ok; ssim 0.46 · materials: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.24 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.27 · print-header: form ok; ssim 0.60 · order-card: form ok; ssim 0.39 · materials-head: form ok; ssim -0.09 · materials-summary: form ok; ssim 0.28 · materials: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 06 — فهرست قطعات برش listGH

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 97.2% | 100.0% | 100.0% | 0 | 100.0% | 81.2% | 100.0% |
| 1180 | 96.9% | 96.9% | 100.0% | 100.0% | 0 | 100.0% | 78.2% | 100.0% |
| 768 | 96.7% | 96.6% | 100.0% | 100.0% | 0 | 100.0% | 77.0% | 100.0% |
| 390 | 89.0% | 96.6% | 100.0% | 100.0% | 0 | 100.0% | 0.0% | 100.0% |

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
| print-header (سربرگ چاپی فهرست قطعات برش) | ok | 0.95 |  |
| cut-head (عنوان ردیف‌های قطعات و عملیات برش) | ok | 0.79 |  |
| cut-list (جدول قطعات برش (ستون‌های listGH)) | incomplete | 0.89 | «توضیحات تیغه»، «لیست قطعات آستر»، «جنس آستر»، «توضیحات» |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim -0.10 · header-actions: form ok; ssim 0.14 · cut-list: form ok; ssim 0.42
- 1180: topbar: form ok; ssim 0.35 · topbar-date: form ok; ssim -0.10 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.42 · cut-list: form ok; ssim 0.40
- 768: topbar: form ok; ssim 0.45 · topbar-user: form ok; ssim 0.52 · header-actions: form ok; ssim 0.34 · sheet-tabs: form ok; ssim 0.56 · print-header: form ok; ssim 0.29 · cut-head: form ok; ssim 0.49 · cut-list: form ok; ssim 0.30
- 390: none

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (2/2 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

