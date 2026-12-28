# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (19 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `8c0aede6e69c` · 2026-12-25 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/fidelity/README.md, frontend/e2e/fidelity/fidelity.spec.ts, frontend/e2e/phase10-helpers.ts, frontend/e2e/phase10.spec.ts, frontend/src/api/phase10.ts, frontend/src/lib/action10.ts, frontend/src/lib/labels10.ts, frontend/src/lib/queries10.ts, frontend/src/lib/review10.ts, frontend/src/pages/PricingPage.tsx, frontend/src/pages/phase10Shared.tsx, frontend/src/phase10.test.tsx).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.3% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 96.9% | 98.0% | 97.5% | 98.3% | 96.9% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 96.9% | 98.0% | 97.4% | 98.0% | 96.9% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0% | 98.0% | 97.4% | 98.2% | 97.0% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.2% | 96.1% | 97.6% | 98.6% | 95.2% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.1% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.4% | 97.7% | 98.4% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.8% | 97.6% | 98.1% | 98.1% | 96.8% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |

## Page 34 — COMPLETE, reviewed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.1% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.9% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.0% | 100.0% |
| 390 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.6% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.00
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-new — COMPLETE, made through the UI, not reviewed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.1% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.3% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.7% | 100.0% |
| 390 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.6% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.29 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.46 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.00
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.53 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-toman — the estimate of 34, amounts shown in toman

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.4% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.3% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.3% | 100.0% |
| 390 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.6% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.49 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.53 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-labour — INCOMPLETE: no labour rate

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.5% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.5% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.6% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.0% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.30 · versions: form ok; ssim 0.26
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.16 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.39 · versions: form ok; ssim 0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.21

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-overhead — INCOMPLETE: no overhead rate

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.6% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.8% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.4% | 100.0% |
| 390 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.5% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.09 · curve: form ok; ssim 0.34 · versions: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.48 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-inputs — INCOMPLETE: no labour, machine and overhead rate, no material price

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.4% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.4% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.9% | 100.0% |
| 390 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.9% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.34 · versions: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.45 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.48 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-waiting — INCOMPLETE: work minutes on a waiting operation, no rule

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.3% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.7% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.6% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.9% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.30 · versions: form ok; ssim 0.26
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.39 · versions: form ok; ssim 0.00
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.21

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-hidden — finance manager, hidden labour rate: no amount

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.2% | 97.7% | 100.0% | 100.0% | 0 | 93.8% | 71.8% | 100.0% |
| 1180 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 93.8% | 80.7% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.0% | 100.0% |
| 390 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.5% | 100.0% |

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

- 1440: side-menu: icons 5 (mockup 8; need 6+); ssim 0.74 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.30
- 1180: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.53 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.12 · versions: form ok; ssim -0.07
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.51 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.25

Style checks at 1440: side-menu-icons ok (menu visible, 5 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-owner — owner, his estimate to review, amounts not shown yet

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.7% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 63.6% | 100.0% |
| 1180 | 96.5% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 72.4% | 100.0% |
| 768 | 96.0% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 67.7% | 100.0% |
| 390 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.7% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.06 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.30
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.56 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.12 · versions: form ok; ssim -0.07
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.50 · calculator: form ok; ssim 0.19 · versions: form ok; ssim 0.25

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-owner-finance — owner, an estimate that Finance reviews

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 65.9% | 100.0% |
| 1180 | 96.9% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 76.5% | 100.0% |
| 768 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 68.3% | 100.0% |
| 390 | 96.7% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 74.2% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.28
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.24 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.16 · versions: form ok; ssim -0.06
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-owner-open — owner, the same estimate after a fresh MFA

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.0% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 66.6% | 100.0% |
| 1180 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.8% | 100.0% |
| 768 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 68.9% | 100.0% |
| 390 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.6% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.12 · versions: form ok; ssim 0.28
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.19 · versions: form ok; ssim -0.07
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.50 · calculator: form ok; ssim 0.19 · versions: form ok; ssim 0.24

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-commercial — commercial officer, no breakdown

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.9% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.1% | 100.0% |
| 768 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.0% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.6% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.34 · calculator: form ok; ssim 0.06 · curve: form ok; ssim 0.11 · versions: form ok; ssim 0.29
- 1180: topbar: form ok; ssim 0.52 · kpis: form ok; ssim 0.55 · calculator: form ok; ssim 0.16 · curve: form ok; ssim 0.16 · versions: form ok; ssim 0.24
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.08
- 390: topbar: form ok; ssim 0.58 · kpis: form ok; ssim 0.51 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.44 · versions: form ok; ssim 0.23

Style checks at 1440: side-menu-icons ok (menu visible, 11 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-outdated — outdated: a price and a rate were replaced

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.0% | 100.0% |
| 1180 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.6% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.9% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.7% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.26 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.18 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.16 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-outdated-fin — finance manager, outdated, review closed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.4% | 97.7% | 100.0% | 100.0% | 0 | 93.8% | 73.6% | 100.0% |
| 1180 | 96.4% | 97.5% | 100.0% | 100.0% | 0 | 93.8% | 84.4% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.6% | 100.0% |
| 390 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.0% | 100.0% |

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

- 1440: side-menu: icons 5 (mockup 8; need 6+); ssim 0.74 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.28
- 1180: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.53 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.24 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.16 · versions: form ok; ssim -0.06
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 5 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-replaced — outdated: a newer BOM revision, calculate on the present basis

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.0% | 100.0% |
| 1180 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.3% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.3% | 100.0% |
| 390 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.1% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.24
- 1180: topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.43 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-nobasis — [simulated] outdated, the style has no approved basis now

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.8% | 100.0% |
| 1180 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.6% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.7% | 100.0% |
| 390 | 95.7% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 82.1% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.25
- 1180: topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.43 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.18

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
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.9% | 100.0% |
| 1180 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.1% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.1% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.1% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.29 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.38 · versions: form ok; ssim 0.26
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.45 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.28 · curve: form ok; ssim 0.47 · versions: form ok; ssim -0.00
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.36 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-old — [simulated] an estimate of the older rule: these costs have no rule

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.0% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.09 · curve: form ok; ssim 0.44 · versions: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.56 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.21 · curve: form ok; ssim 0.46 · versions: form ok; ssim -0.02
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

