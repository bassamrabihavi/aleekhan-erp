# UI fidelity baseline (DEC-061) — PHASE_02/03/04 pages

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `ea65dde86935` · 2026-12-23 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (frontend/e2e/fidelity/README.md, frontend/e2e/fidelity/tools/p11_fit_css.py, frontend/e2e/phase11-helpers.ts, frontend/e2e/phase11.spec.ts, frontend/src/lib/labels11.ts, frontend/src/pages/OpsRuntime.tsx, frontend/src/phase11.test.tsx, frontend/src/styles/phase11-fit.css, frontend/src/styles/phase11.css).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 36 مرکز سلامت سیستم و کنترل پردازش‌ها | 97.5% | 97.2% | 98.6% | 98.6% | 97.2% | yes |
| 47 داده‌های پایه و موتور قوانین | 98.5% | 98.7% | 98.8% | 96.3% | 96.3% | yes |

## Page 36 — مرکز سلامت سیستم و کنترل پردازش‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 74.6% | 100.0% |
| 1180 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.2% | 100.0% |
| 768 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 86.5% | 100.0% |
| 390 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 86.4% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[queues-panel] «صف‌ها»`, `section.panel[dead-letters-panel] «رویدادهای شکست‌خورده نهایی»`, `section.panel[health-panel] «سلامت اجزا»`, `section.panel[integrity-panel] «یکپارچگی زنجیره ممیزی»`, `section.panel «انواع Job»`
Extra sections below all mockup regions at 1180 (free): `section.panel[queues-panel] «صف‌ها»`, `section.panel[dead-letters-panel] «رویدادهای شکست‌خورده نهایی»`, `section.panel[health-panel] «سلامت اجزا»`, `section.panel[integrity-panel] «یکپارچگی زنجیره ممیزی»`, `section.panel «انواع Job»`
Extra sections below all mockup regions at 768 (free): `section.panel[queues-panel] «صف‌ها»`, `section.panel[dead-letters-panel] «رویدادهای شکست‌خورده نهایی»`, `section.panel[health-panel] «سلامت اجزا»`, `section.panel[integrity-panel] «یکپارچگی زنجیره ممیزی»`, `section.panel «انواع Job»`
Extra sections below all mockup regions at 390 (free): `section.panel[queues-panel] «صف‌ها»`, `section.panel[dead-letters-panel] «رویدادهای شکست‌خورده نهایی»`, `section.panel[health-panel] «سلامت اجزا»`, `section.panel[integrity-panel] «یکپارچگی زنجیره ممیزی»`, `section.panel «انواع Job»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.65 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.81 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.82 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| jobs (مدیریت Job و پردازش‌های در حال اجرا) | ok | 0.94 |  |
| subsystems (وضعیت زیرسامانه‌ها) | ok | 0.94 |  |
| events (رخدادهای زیرساختی و امنیت) | ok | 0.92 |  |
| recovery (رفتار Recovery و Audit) | ok | 0.92 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · subsystems: form ok; ssim 0.41 · events: form ok; ssim 0.21 · recovery: form ok; ssim 0.35
- 1180: topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.55 · kpis: form ok; ssim 0.28 · jobs: form ok; ssim 0.53 · subsystems: form ok; ssim 0.27 · events: form ok; ssim 0.09 · recovery: form ok; ssim 0.15
- 768: topbar-search: form ok; ssim 0.58 · kpis: form ok; ssim 0.35 · jobs: form ok; ssim 0.51 · subsystems: form ok; ssim 0.51 · events: form ok; ssim 0.16
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.36 · jobs: form ok; ssim 0.59 · subsystems: form ok; ssim 0.37 · events: form ok; ssim 0.22

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 47 — داده‌های پایه و موتور قوانین

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 84.6% | 100.0% |
| 1180 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 86.7% | 100.0% |
| 768 | 98.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.7% | 100.0% |
| 390 | 96.3% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 88.0% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.73 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.82 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.82 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| rules (فهرست قوانین نسخه‌دار) | ok | 0.86 |  |
| master-data (داده‌های پایه و صحت کدها) | ok | 0.86 |  |
| config-gate (گیت تغییر پیکربندی) | ok | 0.58 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.58 · topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.26 · master-data: form ok; ssim 0.48
- 1180: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.58 · kpis: form ok; ssim 0.24 · master-data: form ok; ssim 0.20
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.47 · master-data: form ok; ssim -0.09
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.40 · master-data: form ok; ssim 0.30 · config-gate: form ok; ssim 0.39

Style checks at 1440: side-menu-icons ok (menu visible, 40 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

