# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06/11 pages (4 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `b01585a2a9b8` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/ai/conversations.py, backend/platform_core/ai/proposals.py, backend/platform_core/ai/texts.py, backend/platform_core/tests/test_phase11_key_copy.py, backend/platform_core/tests/test_phase11_text_keys.py, docs/api/PHASE_11_RUNTIME.md, docs/api/planned/phase-11.yaml, docs/discovery/PHASE_11_DECISION_INPUTS.md, docs/discovery/PHASE_11_DECISION_PACKET_DRAFT.md, docs/discovery/PHASE_11_DISCOVERY.md, docs/ops/BACKUP_RESTORE.md, docs/ops/JOB_MONITORING.md, frontend/src/lib/labels11.ts, frontend/src/lib/queries11.ts, frontend/src/pages/AssistantChat.tsx, frontend/src/pages/LayoutDesigner.tsx, frontend/src/pages/LayoutHistory.tsx, frontend/src/pages/OpsPage.tsx, frontend/src/pages/RuleDossier.tsx, frontend/src/pages/phase11Shared.tsx, frontend/src/phase11.test.tsx, frontend/src/phase11b.test.tsx, frontend/src/test/phase11Stub.tsx, ops/backup/copy_ai_keys.py, ops/backup/drill_phase11.py, ops/systemd/aleekhan-ai-key-copy.service).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 36 مرکز سلامت سیستم و کنترل پردازش‌ها | 97.3% | 97.1% | 98.7% | 98.5% | 97.1% | yes |
| 42 مدیریت پارامترها و چیدمان صفحه‌ها | 96.6% | 97.2% | 98.1% | 96.1% | 96.1% | yes |
| 45 دستیار هوشمند سازمانی | 98.0% | 98.6% | 98.8% | 98.6% | 98.0% | yes |
| 47 داده‌های پایه و موتور قوانین | 98.2% | 96.1% | 96.4% | 96.5% | 96.1% | yes |

## Page 36 — مرکز سلامت سیستم و کنترل پردازش‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.6% | 100.0% |
| 1180 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.0% | 100.0% |
| 768 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.2% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.2% | 100.0% |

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
| jobs (مدیریت Job و پردازش‌های در حال اجرا) | ok | 0.93 |  |
| subsystems (وضعیت زیرسامانه‌ها) | ok | 0.93 |  |
| events (رخدادهای زیرساختی و امنیت) | ok | 0.88 |  |
| recovery (رفتار Recovery و Audit) | ok | 0.88 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.28 · subsystems: form ok; ssim 0.28 · events: form ok; ssim 0.21 · recovery: form ok; ssim 0.35
- 1180: topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.55 · kpis: form ok; ssim 0.28 · jobs: form ok; ssim 0.55 · subsystems: form ok; ssim 0.18 · events: form ok; ssim 0.09 · recovery: form ok; ssim 0.15
- 768: topbar-search: form ok; ssim 0.58 · kpis: form ok; ssim 0.35 · jobs: form ok; ssim 0.52 · subsystems: form ok; ssim 0.54 · events: form ok; ssim 0.16
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.35 · jobs: form ok; ssim 0.45 · subsystems: form ok; ssim 0.41 · events: form ok; ssim 0.23

Style checks at 1440: side-menu-icons ok (menu visible, 43 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 42 — مدیریت پارامترها و چیدمان صفحه‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 96.9% | 72.6% | 100.0% |
| 1180 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 96.9% | 78.5% | 100.0% |
| 768 | 98.1% | 100.0% | 100.0% | 100.0% | 0 | 96.9% | 87.1% | 100.0% |
| 390 | 96.1% | 100.0% | 90.0% | 90.0% | 0 | 96.9% | 92.5% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`
Extra sections below all mockup regions at 1180 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`
Extra sections below all mockup regions at 768 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`
Extra sections below all mockup regions at 390 (free): `section.panel[layout-history] «نسخه‌های چیدمان فرم سفارش»`, `section.panel[fields-panel] «فیلدهای پویای فرم‌ها»`, `section.panel[parameters-panel] «پارامترهای سامانه»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.67 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.73 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| designer (طراح فیلد و Zone نمایشی) | ok | 0.90 |  |
| preview (پیش‌نمایش فرم و قواعد انتشار) | ok | 0.90 |  |
| config-control (کنترل پیکربندی و دسترسی) | ok | 0.82 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.45 · topbar-date: form ok; ssim 0.13 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.18 · preview: icons 0 (mockup 1; need 1+); ssim 0.51 · config-control: form ok; ssim -0.11
- 1180: topbar: form ok; ssim 0.50 · kpis: form ok; ssim 0.18 · preview: icons 0 (mockup 1; need 1+); ssim 0.43 · config-control: form ok; ssim -0.01
- 768: topbar-search: form ok; ssim 0.59 · page-header: form ok; ssim 0.45 · kpis: form ok; ssim 0.31 · preview: icons 0 (mockup 1; need 1+); ssim 0.56 · config-control: form ok; ssim 0.31
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.57 · kpis: form ok; ssim 0.34 · designer: form ok; ssim 0.55 · preview: icons 0 (mockup 1; need 1+); ssim 0.59 · config-control: form ok; ssim 0.50

Style checks at 1440: side-menu-icons ok (menu visible, 43 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 45 — دستیار هوشمند سازمانی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 79.5% | 100.0% |
| 1180 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 86.5% | 100.0% |
| 768 | 98.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.6% | 100.0% |
| 390 | 98.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.7% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `section.panel[data-policy] «چه داده‌ای از شرکت بیرون می‌رود»`, `section.panel[notes-panel] «یادداشت‌های پیشنهاد من»`, `section.panel[gateway-panel] «روشن و خاموش کردن دستیار»`, `section.panel[cost-panel] «هزینه و مصرف»`, `section.panel[tool-panel] «کدام نقش از کدام ابزار استفاده می‌کند»`, `section.panel[audit-panel] «چه کسی و چه زمانی پرسیده است»`
Extra sections below all mockup regions at 1180 (free): `section.panel[data-policy] «چه داده‌ای از شرکت بیرون می‌رود»`, `section.panel[notes-panel] «یادداشت‌های پیشنهاد من»`, `section.panel[gateway-panel] «روشن و خاموش کردن دستیار»`, `section.panel[cost-panel] «هزینه و مصرف»`, `section.panel[tool-panel] «کدام نقش از کدام ابزار استفاده می‌کند»`, `section.panel[audit-panel] «چه کسی و چه زمانی پرسیده است»`
Extra sections below all mockup regions at 768 (free): `section.panel[data-policy] «چه داده‌ای از شرکت بیرون می‌رود»`, `section.panel[notes-panel] «یادداشت‌های پیشنهاد من»`, `section.panel[gateway-panel] «روشن و خاموش کردن دستیار»`, `section.panel[cost-panel] «هزینه و مصرف»`, `section.panel[tool-panel] «کدام نقش از کدام ابزار استفاده می‌کند»`, `section.panel[audit-panel] «چه کسی و چه زمانی پرسیده است»`
Extra sections below all mockup regions at 390 (free): `section.panel[data-policy] «چه داده‌ای از شرکت بیرون می‌رود»`, `section.panel[notes-panel] «یادداشت‌های پیشنهاد من»`, `section.panel[gateway-panel] «روشن و خاموش کردن دستیار»`, `section.panel[cost-panel] «هزینه و مصرف»`, `section.panel[tool-panel] «کدام نقش از کدام ابزار استفاده می‌کند»`, `section.panel[audit-panel] «چه کسی و چه زمانی پرسیده است»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.97 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.75 |  |
| topbar-date (تاریخ امروز) | ok | 0.75 |  |
| topbar-user (کاربر) | ok | 0.94 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.70 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.80 |  |
| chat (گفتگوی هوشمند درباره سفارش‌ها و کارخانه) | ok | 0.94 |  |
| tools (ابزارها و کنترل دسترسی) | ok | 0.94 |  |
| trace (ثبت پاسخ و ردیابی محاسبه) | ok | 0.92 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim 0.13 · page-header: form ok; ssim 0.47 · kpis: form ok; ssim 0.20 · tools: form ok; ssim 0.45 · trace: form ok; ssim 0.44
- 1180: kpis: form ok; ssim 0.22 · tools: form ok; ssim 0.43 · trace: form ok; ssim 0.33
- 768: topbar: form ok; ssim 0.58 · topbar-search: form ok; ssim 0.60 · page-header: form ok; ssim 0.56 · kpis: form ok; ssim 0.33 · chat: form ok; ssim 0.59 · trace: form ok; ssim 0.20
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.54 · kpis: form ok; ssim 0.40 · tools: form ok; ssim 0.26 · trace: form ok; ssim 0.34

Style checks at 1440: side-menu-icons ok (menu visible, 43 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 47 — داده‌های پایه و موتور قوانین

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 81.7% | 100.0% |
| 1180 | 96.1% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 86.0% | 100.0% |
| 768 | 96.4% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 88.8% | 100.0% |
| 390 | 96.5% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 89.6% | 100.0% |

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
| rules (فهرست قوانین نسخه‌دار) | ok | 0.82 |  |
| master-data (داده‌های پایه و صحت کدها) | ok | 0.82 |  |
| config-gate (گیت تغییر پیکربندی) | ok | 0.51 | 1180: misplaced, 768: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim 0.13 · kpis: form ok; ssim 0.26 · master-data: form ok; ssim 0.28
- 1180: topbar: form ok; ssim 0.58 · kpis: form ok; ssim 0.24 · master-data: form ok; ssim 0.14
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.47 · master-data: form ok; ssim 0.07
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · master-data: form ok; ssim 0.40 · config-gate: form ok; ssim 0.39

Style checks at 1440: side-menu-icons ok (menu visible, 43 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

