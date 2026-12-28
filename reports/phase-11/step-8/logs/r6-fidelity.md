# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06/11 pages (2 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `08467f25b2be` · 2026-12-28 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/engine/rules.py, backend/platform_core/jobs/retry.py, backend/platform_core/ops/dead_letters.py, backend/platform_core/rules/effective.py, backend/platform_core/rules/gates.py, backend/platform_core/rules/models.py, backend/platform_core/tests/test_api_contract_planned_phase11.py, backend/platform_core/tests/test_api_phase06_contract.py, backend/platform_core/tests/test_api_phase11_contract.py, backend/platform_core/tests/test_api_phase11_flows.py, backend/platform_core/tests/test_engine_rules_state.py, backend/platform_core/tests/test_phase06_engine_services.py, backend/platform_core/tests/test_phase11_engine_races.py, backend/platform_core/tests/test_phase11_monitoring.py, backend/platform_core/tests/test_phase11_rules.py, docs/api/PHASE_11_RUNTIME.md, docs/api/planned/phase-11.yaml, docs/db/PHASE_11_ERD.md, docs/discovery/PHASE_11_DECISION_INPUTS.md, docs/discovery/PHASE_11_DECISION_PACKET_DRAFT.md, docs/discovery/PHASE_11_DISCOVERY.md, docs/engine/PHASE_11_ENGINE.md, docs/security/PHASE_11_SECURITY_CHECKLIST.md, frontend/e2e/phase11-helpers.ts, frontend/e2e/phase11.spec.ts, frontend/src/api/phase11.ts, frontend/src/pages/OpsPage.tsx, frontend/src/pages/OpsRuntime.tsx, frontend/src/pages/RulesPage.tsx, frontend/src/pages/phase11Shared.tsx, frontend/src/phase11.test.tsx).
Environment: node v24.24.0, browser 159.0.8154.112, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 36 مرکز سلامت سیستم و کنترل پردازش‌ها | 97.3% | 97.1% | 98.7% | 98.5% | 97.1% | yes |
| 47 داده‌های پایه و موتور قوانین | 98.2% | 96.1% | 96.4% | 96.5% | 96.1% | yes |

## Page 36 — مرکز سلامت سیستم و کنترل پردازش‌ها

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.9% | 100.0% |
| 1180 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.0% | 100.0% |
| 768 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.2% | 100.0% |
| 390 | 98.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 85.3% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.39 · topbar-date: form ok; ssim 0.15 · kpis: form ok; ssim 0.28 · subsystems: form ok; ssim 0.28 · events: form ok; ssim 0.21 · recovery: form ok; ssim 0.35
- 1180: topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.55 · kpis: form ok; ssim 0.28 · jobs: form ok; ssim 0.55 · subsystems: form ok; ssim 0.18 · events: form ok; ssim 0.09 · recovery: form ok; ssim 0.15
- 768: topbar-search: form ok; ssim 0.58 · kpis: form ok; ssim 0.35 · jobs: form ok; ssim 0.51 · subsystems: form ok; ssim 0.54 · events: form ok; ssim 0.17
- 390: topbar: form ok; ssim 0.59 · page-header: form ok; ssim 0.58 · kpis: form ok; ssim 0.35 · jobs: form ok; ssim 0.45 · subsystems: form ok; ssim 0.41 · events: form ok; ssim 0.23

Style checks at 1440: side-menu-icons ok (menu visible, 43 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 47 — داده‌های پایه و موتور قوانین

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 98.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.0% | 100.0% |
| 1180 | 96.1% | 100.0% | 90.0% | 90.0% | 0 | 100.0% | 85.9% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.59 · topbar: form ok; ssim 0.53 · topbar-date: form ok; ssim 0.15 · kpis: form ok; ssim 0.26 · master-data: form ok; ssim 0.28
- 1180: topbar: form ok; ssim 0.57 · kpis: form ok; ssim 0.24 · master-data: form ok; ssim 0.14
- 768: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.47 · master-data: form ok; ssim 0.07
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.39 · master-data: form ok; ssim 0.40 · config-gate: form ok; ssim 0.39

Style checks at 1440: side-menu-icons ok (menu visible, 43 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

