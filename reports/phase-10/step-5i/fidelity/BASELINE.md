# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (30 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `2cac301fcdb0` · 2027-01-02 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/fidelity/README.md, frontend/e2e/fidelity/fidelity.spec.ts, frontend/e2e/phase01.spec.ts, frontend/e2e/phase10-helpers.ts, frontend/e2e/phase10-seed.ts, frontend/e2e/phase10.spec.ts, frontend/src/api/phase10.ts, frontend/src/lib/action10.ts, frontend/src/lib/amounts10.ts, frontend/src/lib/labels10.ts, frontend/src/lib/payDeputy.ts, frontend/src/lib/review10.ts, frontend/src/pages/HrPay.tsx, frontend/src/pages/HrSkillsPage.tsx, frontend/src/pages/PricingPage.tsx, frontend/src/pages/PricingQuotes.tsx, frontend/src/pages/SecurityPage.tsx, frontend/src/pages/WorkPage.tsx, frontend/src/pages/phase10Shared.tsx, frontend/src/phase01.test.tsx, frontend/src/phase10.test.tsx, frontend/src/styles/phase10.css).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.3% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.3% | 97.0% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.1% | 97.6% | 98.6% | 95.3% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.1% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.5% | 97.7% | 98.4% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-estimated COMPLETE, an estimated time standard | 96.9% | 97.9% | 97.4% | 98.2% | 96.9% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% | 96.9% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.4% | 97.7% | 98.1% | 98.2% | 97.4% | yes |
| 38-list HR officer, list of requests | 97.4% | 97.8% | 97.7% | 97.7% | 97.4% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.0% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.3% | 97.5% | 98.3% | 98.3% | 97.3% | yes |
| 38-hrm-list HR manager, list of requests | 96.8% | 97.1% | 97.7% | 97.9% | 96.8% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.4% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 95.4% | 95.5% | 98.3% | 98.4% | 95.4% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

## Page 34 — COMPLETE, reviewed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.4% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.0% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.1% | 100.0% |
| 390 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.5% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-new — COMPLETE, made through the UI, not reviewed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.4% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.29 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.46 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-toman — the estimate of 34, amounts shown in toman

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.6% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.49 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.25 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.44 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-labour — INCOMPLETE: no labour rate

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.8% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.5% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.30 · versions: form ok; ssim 0.27
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.16 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.39 · versions: form ok; ssim 0.00
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.21

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-overhead — INCOMPLETE: no overhead rate

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.8% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.9% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.5% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.09 · curve: form ok; ssim 0.34 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.21 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.48 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-inputs — INCOMPLETE: no labour, machine and overhead rate, no material price

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.6% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.4% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.0% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.34 · versions: form ok; ssim 0.25
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.45 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.39 · versions: form ok; ssim -0.02
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.36 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.48 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-waiting — INCOMPLETE: work minutes on a waiting operation, no rule

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.6% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.7% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.7% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.8% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.30 · versions: form ok; ssim 0.27
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.39 · versions: form ok; ssim 0.00
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.21

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-hidden — finance manager, hidden labour rate: no amount

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.3% | 97.7% | 100.0% | 100.0% | 0 | 93.8% | 72.1% | 100.0% |
| 1180 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 93.8% | 81.0% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.0% | 100.0% |
| 390 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.6% | 100.0% |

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

- 1440: side-menu: icons 5 (mockup 8; need 6+); ssim 0.74 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.31
- 1180: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.54 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.12 · versions: form ok; ssim -0.08
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.51 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.26

Style checks at 1440: side-menu-icons ok (menu visible, 5 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-owner — owner, his estimate to review, amounts not shown yet

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.7% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 63.9% | 100.0% |
| 1180 | 96.5% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 72.4% | 100.0% |
| 768 | 96.0% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 67.7% | 100.0% |
| 390 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.8% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.06 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.31
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.55 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.13 · curve: form ok; ssim 0.41 · versions: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.12 · versions: form ok; ssim -0.08
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.50 · calculator: form ok; ssim 0.19 · versions: form ok; ssim 0.26

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-owner-finance — owner, an estimate that Finance reviews

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 66.2% | 100.0% |
| 1180 | 96.9% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 76.6% | 100.0% |
| 768 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 68.4% | 100.0% |
| 390 | 96.7% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 74.1% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.29
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.24 · versions: form ok; ssim 0.24
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.16 · versions: form ok; ssim -0.06
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-owner-open — owner, the same estimate after a fresh MFA

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.0% | 97.7% | 100.0% | 100.0% | 0 | 100.0% | 67.0% | 100.0% |
| 1180 | 96.8% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 75.8% | 100.0% |
| 768 | 96.1% | 97.5% | 100.0% | 100.0% | 0 | 100.0% | 68.9% | 100.0% |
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
| calculator (محاسبه و منحنی مقدار سفارش) | ok | 0.95 |  |
| curve (مقایسه هزینه واحد بر اساس تیراژ) | ok | 0.95 |  |
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.87 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.12 · versions: form ok; ssim 0.29
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.24
- 768: topbar: form ok; ssim 0.60 · header-actions: form ok; ssim 0.11 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.20 · versions: form ok; ssim -0.08
- 390: topbar: form ok; ssim 0.59 · header-actions: form ok; ssim 0.01 · kpis: form ok; ssim 0.50 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.25

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg)

## Page 34-commercial — commercial officer, no breakdown

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.1% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.3% | 100.0% |
| 768 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.0% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.5% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.34 · calculator: form ok; ssim 0.06 · curve: form ok; ssim 0.11 · versions: form ok; ssim 0.29
- 1180: topbar: form ok; ssim 0.53 · kpis: form ok; ssim 0.55 · calculator: form ok; ssim 0.16 · curve: form ok; ssim 0.16 · versions: form ok; ssim 0.24
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.15 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.08
- 390: topbar: form ok; ssim 0.58 · kpis: form ok; ssim 0.51 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.44 · versions: form ok; ssim 0.23

Style checks at 1440: side-menu-icons ok (menu visible, 11 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-outdated — outdated: a price and a rate were replaced

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.2% | 100.0% |
| 1180 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.6% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.0% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.26
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.26 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.18 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.55 · calculator: form ok; ssim 0.16 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-outdated-fin — finance manager, outdated, review closed

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.4% | 97.7% | 100.0% | 100.0% | 0 | 93.8% | 73.8% | 100.0% |
| 1180 | 96.5% | 97.5% | 100.0% | 100.0% | 0 | 93.8% | 84.8% | 100.0% |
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

- 1440: side-menu: icons 5 (mockup 8; need 6+); ssim 0.74 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.10 · versions: form ok; ssim 0.29
- 1180: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.54 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.24 · versions: form ok; ssim 0.24
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.16 · versions: form ok; ssim -0.06
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.54 · calculator: form ok; ssim 0.20 · versions: form ok; ssim 0.13

Style checks at 1440: side-menu-icons ok (menu visible, 5 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-replaced — outdated: a newer BOM revision, calculate on the present basis

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.3% | 100.0% |
| 1180 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.3% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.4% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.08 · curve: form ok; ssim 0.40 · versions: form ok; ssim 0.24
- 1180: topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.43 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-estimated — COMPLETE, an estimated time standard

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.7% | 100.0% |
| 1180 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 78.8% | 100.0% |
| 768 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.3% | 100.0% |
| 390 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.8% | 100.0% |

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
| versions (مقایسه نسخه هزینه و قیمت پیشنهادی) | ok | 0.85 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.11 · curve: form ok; ssim 0.29 · versions: form ok; ssim 0.23
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.35 · versions: form ok; ssim 0.20
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.43 · versions: form ok; ssim 0.00
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.16 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.17

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-nobasis — [simulated] outdated, the style has no approved basis now

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.1% | 100.0% |
| 1180 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.7% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.8% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.07 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.26
- 1180: topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.47 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.24 · calculator: form ok; ssim 0.22 · curve: form ok; ssim 0.43 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.52 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.19

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-empty — [simulated] no estimate and no quote yet

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.6% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.28 · calculator: form ok; ssim 0.17 · curve: form ok; ssim 0.08 · versions: form ok; ssim 0.38
- 1180: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.28 · curve: form ok; ssim 0.15 · versions: form ok; ssim 0.32
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.33 · calculator: form ok; ssim 0.32 · curve: form ok; ssim 0.32 · versions: form ok; ssim 0.28
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.46 · versions: form ok; ssim 0.33

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-all — [simulated] INCOMPLETE: every reason of the contract

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.2% | 100.0% |
| 1180 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.1% | 100.0% |
| 768 | 97.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.2% | 100.0% |
| 390 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.0% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.14 · curve: form ok; ssim 0.38 · versions: form ok; ssim 0.26
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.45 · calculator: form ok; ssim 0.23 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.22
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.23 · calculator: form ok; ssim 0.28 · curve: form ok; ssim 0.47 · versions: form ok; ssim -0.01
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.36 · calculator: form ok; ssim 0.19 · curve: form ok; ssim 0.50 · versions: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 34-old — [simulated] an estimate of the older rule: these costs have no rule

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.3% | 100.0% |
| 1180 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.9% | 100.0% |
| 768 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.5% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.50 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · calculator: form ok; ssim 0.09 · curve: form ok; ssim 0.44 · versions: form ok; ssim 0.24
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.55 · kpis: form ok; ssim 0.43 · calculator: form ok; ssim 0.20 · curve: form ok; ssim 0.47 · versions: form ok; ssim 0.21
- 768: topbar: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · calculator: form ok; ssim 0.21 · curve: form ok; ssim 0.46 · versions: form ok; ssim -0.03
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · calculator: form ok; ssim 0.18 · curve: form ok; ssim 0.49 · versions: form ok; ssim 0.18

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 35 — گزارش‌ها و داشبورد مدیریتی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.9% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.9% | 100.0% |
| 768 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.5% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.25 · trend: form ok; ssim 0.14 · quality: form ok; ssim 0.08
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.60 · kpis: form ok; ssim 0.26 · trend: form ok; ssim 0.18 · quality: form ok; ssim 0.06
- 768: kpis: form ok; ssim 0.47 · trend: form ok; ssim 0.15 · quality: form ok; ssim 0.30 · reports: form ok; ssim 0.39
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · trend: form ok; ssim 0.26 · quality: form ok; ssim 0.54 · reports: form ok; ssim 0.50 · definitions: form ok; ssim 0.50

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 37 — عملکرد کارکنان و خطوط

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.9% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.57 · topbar: form ok; ssim 0.57 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.25 · individual: form ok; ssim 0.11 · time-quality: form ok; ssim 0.35 · deviation: form ok; ssim 0.57 · line-trend: form ok; ssim 0.15
- 1180: side-menu: form ok; ssim 0.57 · page-header: form ok; ssim 0.49 · kpis: form ok; ssim 0.25 · individual: form ok; ssim 0.17 · time-quality: form ok; ssim 0.35 · line-trend: form ok; ssim 0.23
- 768: topbar: form ok; ssim 0.60 · topbar-search: form ok; ssim 0.60 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.38 · individual: form ok; ssim 0.11 · time-quality: form ok; ssim 0.37 · deviation: form ok; ssim 0.53 · line-trend: form ok; ssim 0.15
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.38 · individual: form ok; ssim 0.20 · time-quality: form ok; ssim 0.34 · deviation: form ok; ssim 0.26 · line-trend: form ok; ssim 0.30

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38 — HR officer, list not asked for

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.5% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.8% | 100.0% |
| 768 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.1% | 100.0% |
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

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.20 · skill-file: form ok; ssim 0.16 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.41
- 1180: topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.23 · skill-file: form ok; ssim -0.09 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.38
- 768: kpis: form ok; ssim 0.33 · skill-file: form ok; ssim 0.02 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.32
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.38 · skill-file: form ok; ssim 0.15 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim 0.27

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-list — HR officer, list of requests

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.7% | 100.0% |
| 1180 | 97.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.9% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.3% | 100.0% |
| 390 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 76.9% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.21 · skill-file: form ok; ssim 0.16 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.41
- 1180: topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.22 · skill-file: form ok; ssim -0.09 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.45
- 768: kpis: form ok; ssim 0.34 · skill-file: form ok; ssim 0.01 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.36 · skill-file: form ok; ssim 0.15 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim 0.01

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-pm — production manager, list not asked for

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.0% | 100.0% |
| 1180 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 80.3% | 100.0% |
| 768 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.0% | 100.0% |
| 390 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 86.1% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.38 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.28 · skill-file: form ok; ssim 0.49 · pay-effect: form ok; ssim 0.52 · requests: form ok; ssim 0.41
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.32 · skill-file: form ok; ssim 0.25 · pay-effect: form ok; ssim 0.44 · requests: form ok; ssim 0.38
- 768: kpis: form ok; ssim 0.43 · skill-file: form ok; ssim 0.33 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.32
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.47 · skill-file: form ok; ssim 0.45 · pay-effect: form ok; ssim 0.40 · requests: form ok; ssim 0.27

Style checks at 1440: side-menu-icons ok (menu visible, 21 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-pm-list — production manager, requests at his stage

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.3% | 100.0% |
| 1180 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.9% | 100.0% |
| 768 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.8% | 100.0% |
| 390 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.8% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.38 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.30 · skill-file: form ok; ssim 0.49 · pay-effect: form ok; ssim 0.52 · requests: form ok; ssim 0.01
- 1180: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.33 · skill-file: form ok; ssim 0.25 · pay-effect: form ok; ssim 0.44 · requests: form ok; ssim 0.03
- 768: kpis: form ok; ssim 0.45 · skill-file: form ok; ssim 0.33 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.05
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.47 · skill-file: form ok; ssim 0.45 · pay-effect: form ok; ssim 0.40 · requests: form ok; ssim 0.08

Style checks at 1440: side-menu-icons ok (menu visible, 21 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-hrm-list — HR manager, list of requests

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 98.3% | 100.0% | 100.0% | 0 | 100.0% | 72.9% | 100.0% |
| 1180 | 97.1% | 98.1% | 100.0% | 100.0% | 0 | 100.0% | 76.2% | 100.0% |
| 768 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.1% | 100.0% |
| 390 | 97.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.1% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.38 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.21 · skill-file: form ok; ssim 0.22 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.30
- 1180: topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.22 · skill-file: form ok; ssim 0.10 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.26
- 768: kpis: form ok; ssim 0.34 · skill-file: form ok; ssim -0.01 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.36 · skill-file: form ok; ssim 0.31 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim 0.01

Style checks at 1440: side-menu-icons ok (menu visible, 6 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-owner-list — owner, list of requests

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 75.1% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.0% | 100.0% |
| 768 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.2% | 100.0% |
| 390 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.3% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.29 · skill-file: form ok; ssim 0.49 · pay-effect: form ok; ssim 0.56 · requests: form ok; ssim 0.12
- 1180: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.32 · skill-file: form ok; ssim 0.25 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.06
- 768: kpis: form ok; ssim 0.43 · skill-file: form ok; ssim 0.33 · pay-effect: form ok; ssim 0.60 · requests: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.45 · skill-file: form ok; ssim 0.45 · pay-effect: form ok; ssim 0.50 · requests: form ok; ssim 0.05

Style checks at 1440: side-menu-icons ok (menu visible, 44 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-deputy-list — deputy of the production manager, the request about him

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.4% | 97.7% | 100.0% | 100.0% | 0 | 93.8% | 73.7% | 100.0% |
| 1180 | 95.5% | 97.5% | 100.0% | 100.0% | 0 | 93.8% | 75.1% | 100.0% |
| 768 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.5% | 100.0% |
| 390 | 98.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 83.7% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | incomplete | 0.97 | items 4/8 |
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

- 1440: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.38 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.34 · skill-file: form ok; ssim 0.49 · pay-effect: form ok; ssim 0.52 · requests: form ok; ssim -0.02
- 1180: side-menu: icons 5 (mockup 8; need 6+); ssim 0.75 · topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.36 · skill-file: form ok; ssim 0.25 · pay-effect: form ok; ssim 0.44 · requests: form ok; ssim 0.01
- 768: kpis: form ok; ssim 0.50 · skill-file: form ok; ssim 0.33 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.04
- 390: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.49 · skill-file: form ok; ssim 0.45 · pay-effect: form ok; ssim 0.40 · requests: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 5 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 38-run — [simulated] only hr.labour_rate.run

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.3% | 100.0% |
| 1180 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.4% | 100.0% |
| 768 | 98.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 88.9% | 100.0% |
| 390 | 98.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 88.9% | 100.0% |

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

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.14 · kpis: form ok; ssim 0.34 · skill-file: form ok; ssim 0.49 · pay-effect: form ok; ssim 0.52 · requests: form ok; ssim 0.53
- 1180: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.36 · skill-file: form ok; ssim 0.25 · pay-effect: form ok; ssim 0.44 · requests: form ok; ssim 0.48
- 768: kpis: form ok; ssim 0.50 · skill-file: form ok; ssim 0.33 · pay-effect: form ok; ssim 0.54 · requests: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.49 · skill-file: form ok; ssim 0.45 · pay-effect: form ok; ssim 0.40 · requests: form ok; ssim 0.40

Style checks at 1440: side-menu-icons ok (menu visible, 39 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)
