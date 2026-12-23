# UI fidelity baseline (DEC-061) — PHASE_02/03/04 pages

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `a5aff29eb9bd` · 2026-12-23 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/fidelity/README.md, frontend/e2e/fidelity/fidelity.spec.ts, frontend/e2e/fidelity/tools/p10_fit_css.py, frontend/src/lib/labels10.ts, frontend/src/lib/payReveal.ts, frontend/src/pages/HrPay.tsx, frontend/src/pages/HrSkillsPage.tsx, frontend/src/pages/ManagementReportPage.tsx, frontend/src/pages/MaterialPricesPage.tsx, frontend/src/pages/PricingPage.tsx, frontend/src/pages/RatesPage.tsx, frontend/src/styles/phase10-fit.css, frontend/src/styles/phase10.css).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 بهای تمام‌شده و پیشنهاد قیمت | 95.1% | 95.7% | 95.4% | 95.7% | 95.1% | yes |

## Page 34 — بهای تمام‌شده و پیشنهاد قیمت

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.1% | 100.0% | 90.9% | 90.9% | 0 | 100.0% | 73.9% | 100.0% |
| 1180 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.0% | 100.0% |
| 768 | 95.4% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 78.8% | 100.0% |
| 390 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.4% | 100.0% |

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
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.83 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.83 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | misplaced | 0.46 | 1180: misplaced, 768: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.29 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.44 · versions: form ok; ssim 0.35
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.29
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.18 · versions: form ok; ssim 0.13
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · calculator: form ok; ssim 0.23 · versions: form ok; ssim 0.15

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

