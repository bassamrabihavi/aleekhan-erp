# UI fidelity baseline (DEC-061) — PHASE_02/03/04/05/06 pages (2 pages)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `f09b305cd987` · 2026-12-24 · browser channel chromium · threshold 95.0% at every width.
Working tree: modified (backend/platform_core/api/phase05/capacity_views.py, backend/platform_core/api/phase05/common.py, backend/platform_core/api/phase05/maintenance_views.py, backend/platform_core/api/phase05/program_views.py, backend/platform_core/api/phase05/resource_views.py, backend/platform_core/api/views.py, backend/platform_core/authz/policy.py, backend/platform_core/devtools/engine_fixtures.py, backend/platform_core/devtools/phase05_factories.py, backend/platform_core/engine/events.py, backend/platform_core/maintenance/__init__.py, backend/platform_core/maintenance/models.py, backend/platform_core/planning/apply.py, backend/platform_core/planning/calendar_windows.py, backend/platform_core/planning/capacity.py, backend/platform_core/planning/fasttrack.py, backend/platform_core/planning/models.py, backend/platform_core/planning/p5common.py, backend/platform_core/planning/programs.py, backend/platform_core/planning/runs.py, backend/platform_core/planning/scenarios.py, backend/platform_core/planning/snapshot.py, backend/platform_core/resources/models.py, backend/platform_core/tests/test_api_contract.py, backend/platform_core/tests/test_api_phase03_contract.py, backend/platform_core/tests/test_api_phase04_contract.py, backend/platform_core/tests/test_api_phase05_contract.py, backend/platform_core/tests/test_api_phase05_flows.py, backend/platform_core/tests/test_api_phase06_contract.py, backend/platform_core/tests/test_phase01_authz_engine.py, backend/platform_core/tests/test_phase01_schema.py, backend/platform_core/tests/test_phase01_step5_backend.py, backend/platform_core/tests/test_phase02_schema.py, backend/platform_core/tests/test_phase03_schema.py, backend/platform_core/tests/test_phase03_step7_privacy.py, backend/platform_core/tests/test_phase04_schema.py, backend/platform_core/tests/test_phase05_schema.py, backend/platform_core/tests/test_phase05_step7_privacy.py, docs/api/API_RUNTIME.md, docs/api/openapi-draft.yaml, frontend/src/api/phase03.ts, frontend/src/api/phase05.ts, frontend/src/pages/CalendarsPage.tsx, frontend/src/pages/SchedulePage.tsx, frontend/src/phase06.gating.test.ts, frontend/src/phase06.wiring.test.tsx).
Environment: node v24.22.3, browser 158.0.8127.88, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 03 اتاق کنترل برنامه‌ریزی | 97.1% | 97.1% | 96.7% | 96.2% | 96.2% | yes |
| 31 زمان‌بندی تفصیلی و صف عملیات | 97.1% | 97.7% | 98.3% | 98.7% | 97.1% | yes |

## Page 03 — اتاق کنترل برنامه‌ریزی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.8% | 100.0% |
| 1180 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.7% | 100.0% |
| 768 | 96.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.8% | 100.0% |
| 390 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.2% | 100.0% |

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

- 1440: side-menu: form ok; ssim -0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.46 · gantt: form ok; ssim 0.34 · line-load: form ok; ssim 0.29 · bottlenecks: form ok; ssim 0.50 · risk-serials: form ok; ssim 0.37 · decisions: form ok; ssim 0.23 · commitments: form ok; ssim 0.44
- 1180: side-menu: form ok; ssim -0.00 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.54 · gantt: form ok; ssim 0.42 · line-load: form ok; ssim 0.39 · bottlenecks: form ok; ssim 0.45 · risk-serials: form ok; ssim 0.25 · decisions: form ok; ssim 0.20 · commitments: form ok; ssim 0.38
- 768: side-menu: form ok; ssim -0.00 · topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim 0.14 · filters: form ok; ssim 0.33 · gantt: form ok; ssim 0.43 · line-load: form ok; ssim 0.48 · bottlenecks: form ok; ssim 0.40 · risk-serials: form ok; ssim 0.19 · decisions: form ok; ssim 0.17 · commitments: form ok; ssim 0.52
- 390: topbar: form ok; ssim 0.55 · menu-toggle: form ok; ssim 0.44 · filters: form ok; ssim 0.35 · kpis: form ok; ssim 0.29 · gantt: form ok; ssim 0.21 · line-load: form ok; ssim 0.25 · bottlenecks: form ok; ssim 0.48 · risk-serials: form ok; ssim -0.04 · decisions: form ok; ssim 0.15 · commitments: form ok; ssim 0.55

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 12px vs mockup 11px (±4)); panel-border ok (8/8 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 20px vs mockup 22px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 31 — زمان‌بندی تفصیلی و صف عملیات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.0% | 100.0% |
| 1180 | 97.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 77.4% | 100.0% |
| 768 | 98.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 82.8% | 100.0% |
| 390 | 98.7% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 87.3% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.48 · topbar-date: form ok; ssim 0.13 · page-header: form ok; ssim 0.59 · kpis: form ok; ssim 0.24 · gantt: form ok; ssim 0.04 · risk-commitments: form ok; ssim 0.22
- 1180: side-menu: form ok; ssim 0.60 · topbar: form ok; ssim 0.54 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.23 · gantt: form ok; ssim 0.07 · risk-commitments: form ok; ssim 0.29
- 768: page-header: form ok; ssim 0.59 · kpis: form ok; ssim 0.43 · gantt: form ok; ssim 0.17 · risk-commitments: form ok; ssim 0.17
- 390: topbar: form ok; ssim 0.59 · kpis: form ok; ssim 0.37 · gantt: form ok; ssim 0.34 · risk-commitments: form ok; ssim 0.34 · replanning-rules: form ok; ssim 0.59

Style checks at 1440: side-menu-icons ok (menu visible, 38 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 20px vs mockup 20px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

