# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (1 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `a179d62ffa68` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/phase07-writes.spec.ts).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 03 اتاق کنترل برنامه‌ریزی | 97.0% | 96.9% | 96.4% | 96.2% | 96.2% | yes |

## Page 03 — اتاق کنترل برنامه‌ریزی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.0% | 100.0% |
| 1180 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.2% | 100.0% |
| 768 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.7% | 100.0% |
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
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| gantt (برنامه زمان‌بندی خطوط و ایستگاه‌ها (Gantt)) | ok | 0.88 |  |
| line-load (بار و ظرفیت خطوط) | ok | 0.79 |  |
| bottlenecks (گلوگاه‌ها و محدودیت‌ها) | ok | 0.80 |  |
| risk-serials (سریال‌های در معرض خطر) | ok | 0.80 |  |
| decisions (تصمیم‌های لازم) | ok | 0.90 |  |
| commitments (وضعیت تعهدها) | ok | 0.73 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.46 · gantt: form ok; ssim 0.33 · line-load: form ok; ssim 0.27 · bottlenecks: form ok; ssim 0.49 · risk-serials: form ok; ssim 0.35 · decisions: form ok; ssim 0.23 · commitments: form ok; ssim 0.42
- 1180: side-menu: form ok; ssim 0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.54 · gantt: form ok; ssim 0.42 · line-load: form ok; ssim 0.25 · bottlenecks: form ok; ssim 0.43 · risk-serials: form ok; ssim 0.24 · decisions: form ok; ssim 0.19 · commitments: form ok; ssim 0.41
- 768: side-menu: form ok; ssim -0.00 · topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.33 · gantt: form ok; ssim 0.43 · line-load: form ok; ssim 0.22 · bottlenecks: form ok; ssim 0.39 · risk-serials: form ok; ssim 0.20 · decisions: form ok; ssim 0.17 · commitments: form ok; ssim 0.51
- 390: topbar: form ok; ssim 0.55 · menu-toggle: form ok; ssim 0.44 · filters: form ok; ssim 0.35 · kpis: form ok; ssim 0.28 · gantt: form ok; ssim 0.21 · line-load: form ok; ssim 0.25 · bottlenecks: form ok; ssim 0.46 · risk-serials: form ok; ssim -0.04 · decisions: form ok; ssim 0.15 · commitments: form ok; ssim 0.55

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (8/8 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

