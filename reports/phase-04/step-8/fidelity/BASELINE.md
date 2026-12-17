# PHASE_02 UI fidelity baseline (DEC-061)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `d1bfb852a357` · 2026-12-17 · browser channel chromium · threshold 95.0% at every width.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 11 بانک کلیشه‌ها و کنترل مشخصات | 97.2% | 97.0% | 96.9% | 96.9% | 96.9% | yes |
| 12 پرونده فنی و گردش تأیید کلیشه | 96.8% | 96.6% | 96.3% | 94.8% | 94.8% | no |
| 13 مدیریت مقر و جیگ (hand spec) | 95.9% | 95.4% | 95.6% | 95.4% | 95.4% | yes |
| 14 نقشه و عملیات لیویس (hand spec) | 96.8% | 96.2% | 95.8% | 95.4% | 95.4% | yes |
| 17 بسته فنی و آزادسازی مهندسی (hand spec) | 96.5% | 92.9% | 91.3% | 92.0% | 91.3% | no |
| 05 برگه تولید پویا PRD.Form | 93.7% | 91.5% | 92.4% | 91.1% | 91.1% | no |
| 06 فهرست قطعات برش listGH | 94.2% | 91.1% | 92.4% | 81.0% | 81.0% | no |
| 15 ویرایشگر BOM و کنترل معنایی (hand spec) | 96.8% | 94.8% | 95.8% | 95.8% | 94.8% | no |
| 16 مسیر عملیات و OPC (hand spec) | 93.6% | 93.6% | 94.6% | 93.7% | 93.6% | no |

## Page 11 — بانک کلیشه‌ها و کنترل مشخصات

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 72.3% | 100.0% |
| 1180 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 70.3% | 100.0% |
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

- 1440: topbar: form ok; ssim 0.51 · topbar-search: form ok; ssim 0.58 · header-actions: form ok; ssim 0.55 · kpis: form ok; ssim -0.14 · cliche-list: form ok; ssim 0.18 · conflict-centre: form ok; ssim 0.41 · process-relations: form ok; ssim 0.31
- 1180: topbar: form ok; ssim 0.58 · topbar-search: form ok; ssim 0.57 · header-actions: form ok; ssim 0.54 · kpis: form ok; ssim -0.07 · cliche-list: form ok; ssim 0.25 · conflict-centre: form ok; ssim 0.42 · process-relations: form ok; ssim 0.24
- 768: topbar-search: form ok; ssim 0.56 · header-actions: form ok; ssim 0.15 · kpis: form ok; ssim 0.26 · cliche-list: form ok; ssim 0.10 · conflict-centre: form ok; ssim 0.43 · process-relations: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.51 · kpis: form ok; ssim 0.22 · cliche-list: form ok; ssim 0.13 · conflict-centre: form ok; ssim 0.44 · process-relations: form ok; ssim 0.37

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (4/4 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 12 — پرونده فنی و گردش تأیید کلیشه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.9% | 100.0% |
| 1180 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 65.5% | 100.0% |
| 768 | 96.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 63.1% | 100.0% |
| 390 | 94.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 47.9% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.51 · topbar-search: form ok; ssim 0.58 · page-header: form ok; ssim 0.43 · header-actions: form ok; ssim 0.19 · approval-flow: form ok; ssim 0.26 · preview: form ok; ssim 0.37 · specs: form ok; ssim 0.29 · checklist: form ok; ssim 0.29 · history: form ok; ssim 0.47 · physical-copies: form ok; ssim 0.30
- 1180: topbar: form ok; ssim 0.58 · topbar-search: form ok; ssim 0.57 · page-header: form ok; ssim 0.43 · header-actions: form ok; ssim 0.18 · approval-flow: form ok; ssim 0.20 · preview: form ok; ssim 0.41 · specs: form ok; ssim 0.30 · checklist: form ok; ssim 0.34 · history: form ok; ssim 0.45 · physical-copies: form ok; ssim 0.26
- 768: topbar-search: form ok; ssim 0.56 · header-actions: form ok; ssim 0.22 · approval-flow: form ok; ssim 0.32 · preview: form ok; ssim 0.29 · specs: form ok; ssim 0.23 · checklist: form ok; ssim 0.32 · history: form ok; ssim 0.28 · physical-copies: form ok; ssim 0.15
- 390: topbar: form ok; ssim 0.46 · page-header: form ok; ssim 0.39 · header-actions: form ok; ssim 0.25 · approval-flow: form ok; ssim 0.19 · preview: form ok; ssim 0.31 · specs: form ok; ssim 0.23 · checklist: form ok; ssim 0.21 · history: form ok; ssim 0.09 · physical-copies: form ok; ssim 0.15

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 13 — مدیریت مقر و جیگ

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 95.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.3% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.24 · topbar-search: form ok; ssim -0.05 · topbar-date: form ok; ssim 0.28 · page-header: form ok; ssim 0.35 · page-chips: form ok; ssim 0.47 · kpis: form ok; ssim 0.09 · filters: form ok; ssim 0.50 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.41 · table: form ok; ssim 0.02 · tasks: form ok; ssim 0.56 · process: form ok; ssim 0.31
- 1180: side-menu: form ok; ssim 0.56 · topbar: form ok; ssim 0.23 · topbar-search: form ok; ssim -0.15 · topbar-date: form ok; ssim 0.49 · topbar-user: form ok; ssim 0.54 · page-header: form ok; ssim 0.25 · header-actions: form ok; ssim 0.54 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim 0.07 · filters: form ok; ssim 0.22 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.39 · table: form ok; ssim 0.03 · tasks: form ok; ssim 0.52 · process: form ok; ssim 0.29
- 768: topbar: form ok; ssim 0.28 · topbar-search: form ok; ssim -0.16 · page-header: form ok; ssim 0.37 · header-actions: form ok; ssim 0.19 · page-chips: form ok; ssim 0.42 · kpis: form ok; ssim 0.40 · filters: form ok; ssim 0.37 · qa-gate: form ok; ssim 0.50 · visual: form ok; ssim 0.29 · table: form ok; ssim 0.18 · tasks: form ok; ssim 0.55 · process: form ok; ssim 0.27
- 390: topbar: form ok; ssim 0.39 · topbar-search: form ok; ssim -0.11 · page-header: form ok; ssim 0.27 · header-actions: form ok; ssim 0.28 · page-chips: form ok; ssim 0.39 · kpis: form ok; ssim 0.28 · filters: form ok; ssim 0.32 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.18 · table: form ok; ssim 0.31 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.31

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 14 — نقشه و عملیات لیویس

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 67.9% | 100.0% |
| 1180 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 62.1% | 100.0% |
| 768 | 95.8% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 58.2% | 100.0% |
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

- 1440: side-menu: form ok; ssim 0.45 · topbar: form ok; ssim 0.34 · topbar-search: form ok; ssim 0.04 · topbar-date: form ok; ssim 0.21 · topbar-user: form ok; ssim 0.51 · page-header: form ok; ssim 0.53 · kpis: form ok; ssim 0.12 · filters: form ok; ssim 0.52 · qa-gate: form ok; ssim 0.38 · visual: form ok; ssim 0.37 · table: form ok; ssim 0.32 · process: form ok; ssim 0.52
- 1180: side-menu: form ok; ssim 0.46 · topbar: form ok; ssim 0.35 · topbar-search: form ok; ssim -0.01 · topbar-date: form ok; ssim 0.31 · topbar-user: form ok; ssim 0.46 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim 0.14 · filters: form ok; ssim 0.40 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.37 · table: form ok; ssim 0.33 · tasks: form ok; ssim 0.49 · process: form ok; ssim 0.48
- 768: topbar: form ok; ssim 0.32 · topbar-search: form ok; ssim -0.01 · topbar-user: form ok; ssim 0.53 · page-header: form ok; ssim 0.42 · header-actions: form ok; ssim 0.04 · page-chips: form ok; ssim 0.54 · kpis: form ok; ssim 0.36 · filters: form ok; ssim 0.34 · qa-gate: form ok; ssim 0.46 · visual: form ok; ssim 0.23 · table: form ok; ssim 0.38 · tasks: form ok; ssim 0.56 · process: form ok; ssim 0.37
- 390: topbar: form ok; ssim 0.37 · topbar-search: form ok; ssim 0.02 · topbar-user: form ok; ssim 0.50 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.22 · page-chips: form ok; ssim 0.36 · kpis: form ok; ssim 0.23 · filters: form ok; ssim 0.49 · qa-gate: form ok; ssim 0.39 · visual: form ok; ssim 0.30 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.11 · process: form ok; ssim 0.47

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 17 — بسته فنی و آزادسازی مهندسی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.5% | 98.1% | 100.0% | 100.0% | 0 | 100.0% | 70.8% | 100.0% |
| 1180 | 92.9% | 98.1% | 86.7% | 86.7% | 0 | 100.0% | 67.9% | 100.0% |
| 768 | 91.3% | 97.7% | 85.7% | 85.7% | 0 | 100.0% | 55.8% | 100.0% |
| 390 | 92.0% | 97.9% | 85.7% | 85.7% | 0 | 100.0% | 62.0% | 100.0% |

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
| kpis (کارت‌های شاخص (KPI)) | incomplete | 0.76 | «سریال هدف» |
| filters (نوار فیلتر) | ok | 0.55 |  |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.84 |  |
| visual (Manifest بسته فنی) | incomplete | 0.85 | «سریال هدف» |
| table (نسخه‌های داخل بسته) | ok | 0.83 |  |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.57 | 1180: misplaced, 768: misplaced, 390: misplaced |
| process (مسیر فرآیند و مالکیت) | ok | 0.57 | 1180: misplaced, 768: misplaced, 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.45 · topbar-search: form ok; ssim 0.25 · topbar-date: form ok; ssim 0.43 · header-actions: form ok; ssim 0.47 · kpis: form ok; ssim 0.02 · qa-gate: form ok; ssim 0.35 · visual: form ok; ssim 0.12 · table: form ok; ssim 0.19 · process: form ok; ssim 0.49
- 1180: topbar: form ok; ssim 0.51 · topbar-search: form ok; ssim 0.16 · topbar-date: form ok; ssim 0.48 · topbar-user: form ok; ssim 0.57 · page-chips: form ok; ssim 0.43 · kpis: form ok; ssim 0.02 · filters: form ok; ssim 0.42 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.09 · table: form ok; ssim 0.21 · tasks: form ok; ssim 0.59 · process: form ok; ssim 0.47
- 768: topbar: form ok; ssim 0.49 · topbar-search: form ok; ssim 0.13 · page-header: form ok; ssim 0.33 · header-actions: form ok; ssim 0.25 · page-chips: form ok; ssim 0.44 · kpis: form ok; ssim 0.40 · filters: form ok; ssim 0.30 · qa-gate: form ok; ssim 0.24 · visual: form ok; ssim 0.03 · table: form ok; ssim 0.19 · process: form ok; ssim 0.36
- 390: topbar: form ok; ssim 0.54 · topbar-search: form ok; ssim 0.09 · header-actions: form ok; ssim 0.43 · page-chips: form ok; ssim 0.53 · kpis: form ok; ssim 0.17 · filters: form ok; ssim 0.56 · qa-gate: form ok; ssim 0.28 · visual: form ok; ssim 0.01 · table: form ok; ssim 0.24 · tasks: form ok; ssim 0.34 · process: form ok; ssim 0.45

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 05 — برگه تولید پویا PRD.Form

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 93.7% | 91.4% | 92.9% | 92.9% | 0 | 100.0% | 80.2% | 100.0% |
| 1180 | 91.5% | 90.8% | 84.6% | 84.6% | 0 | 100.0% | 80.7% | 100.0% |
| 768 | 92.4% | 90.0% | 91.7% | 91.7% | 0 | 100.0% | 74.9% | 100.0% |
| 390 | 91.1% | 90.0% | 91.7% | 91.7% | 0 | 100.0% | 66.1% | 97.1% |

Extra sections below all mockup regions at 1440 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 1180 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 768 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 390 (free): `section.panel[sheet-aggregate] «جمع مواد برای ۱۰ واحد»`, `div.p3grid «پیش‌نمایش و صدور»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.98 |  |
| topbar-search (جستجوی سراسری) | ok | 0.91 |  |
| topbar-date (تاریخ امروز) | misplaced | 0.03 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.78 | 1180: misplaced, 768: misplaced, 390: misplaced |
| page-header (سربرگ و عنوان برگه) | ok | 0.79 |  |
| header-actions (دکمه‌های اقدام برگه) | ok | 0.73 |  |
| sheet-tabs (زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)) | ok | 0.92 |  |
| print-header (سربرگ چاپی برگه تولید) | incomplete | 0.95 | «برند»، «نماینده مشتری»، «کد پروژه راهکاران»، «نوع محصول» |
| order-card (مشخصات سفارش و شناسنامه تولید) | incomplete | 0.95 | «شماره پیوست»، «کد استایل مشتری»، «شماره قرارداد»، «فصل سفارش»، «دسته‌بندی»، «وضعیت WBS02» |
| review-card (وضعیت بازبینی و چاپ) | incomplete | 0.95 | «متریال‌های نمونه» |
| materials-head (عنوان جدول متریال‌ها) | ok | 0.80 |  |
| materials-summary (خلاصه نقش‌های متریال) | ok | 0.72 |  |
| materials (جدول متریال‌ها) | ok | 0.98 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim 0.15 · header-actions: form ok; ssim 0.08 · order-card: form ok; ssim 0.50 · materials: form ok; ssim -0.02
- 1180: topbar: form ok; ssim 0.41 · topbar-date: form ok; ssim 0.16 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.40 · materials: form ok; ssim -0.02
- 768: topbar: form ok; ssim 0.30 · header-actions: form ok; ssim 0.29 · sheet-tabs: form ok; ssim 0.54 · print-header: form ok; ssim 0.27 · materials-head: form ok; ssim 0.45 · materials-summary: form ok; ssim 0.46 · materials: form ok; ssim 0.09
- 390: topbar: form ok; ssim 0.41 · page-header: form ok; ssim 0.38 · header-actions: form ok; ssim 0.27 · print-header: form ok; ssim 0.52 · order-card: form ok; ssim 0.38 · materials-head: form ok; ssim -0.09 · materials-summary: form ok; ssim 0.28 · materials: form ok; ssim 0.12

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 06 — فهرست قطعات برش listGH

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 94.2% | 93.6% | 90.9% | 90.9% | 0 | 100.0% | 83.5% | 100.0% |
| 1180 | 91.1% | 92.9% | 80.0% | 80.0% | 0 | 100.0% | 81.8% | 100.0% |
| 768 | 92.4% | 92.1% | 88.9% | 88.9% | 0 | 100.0% | 75.0% | 100.0% |
| 390 | 81.0% | 92.1% | 77.8% | 77.8% | 0 | 100.0% | 0.0% | 92.9% |

Extra sections below all mockup regions at 1440 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 1180 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 768 (free): `div.p3grid «پیش‌نمایش و صدور»`
Extra sections below all mockup regions at 390 (free): `div.p3grid «پیش‌نمایش و صدور»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.98 |  |
| topbar-search (جستجوی سراسری) | ok | 0.91 |  |
| topbar-date (تاریخ امروز) | misplaced | 0.03 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.78 | 1180: misplaced, 768: misplaced, 390: misplaced |
| page-header (سربرگ و عنوان برگه) | ok | 0.79 |  |
| header-actions (دکمه‌های اقدام برگه) | ok | 0.73 |  |
| sheet-tabs (زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)) | ok | 0.92 |  |
| print-header (سربرگ چاپی فهرست قطعات برش) | incomplete | 0.95 | «برند»، «نماینده مشتری»، «کد پروژه راهکاران»، «نوع محصول» |
| cut-head (عنوان ردیف‌های قطعات و عملیات برش) | ok | 0.79 | 390: misplaced |
| cut-list (جدول قطعات برش (ستون‌های listGH)) | incomplete | 0.89 | «توضیحات تیغه»، «لیست قطعات آستر»، «جنس آستر»، «توضیحات» |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar-date: form ok; ssim 0.15 · header-actions: form ok; ssim 0.14 · cut-list: form ok; ssim 0.42
- 1180: topbar: form ok; ssim 0.41 · topbar-date: form ok; ssim 0.16 · page-header: form ok; ssim 0.53 · header-actions: form ok; ssim 0.42 · cut-list: form ok; ssim 0.39
- 768: topbar: form ok; ssim 0.30 · header-actions: form ok; ssim 0.34 · sheet-tabs: form ok; ssim 0.56 · print-header: form ok; ssim 0.26 · cut-head: form ok; ssim 0.49 · cut-list: form ok; ssim 0.30
- 390: none

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 9px vs mockup 10px (±4)); panel-border ok (2/2 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 43px vs mockup 45px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 15 — ویرایشگر BOM و کنترل معنایی

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.0% | 100.0% |
| 1180 | 94.8% | 100.0% | 93.3% | 93.3% | 0 | 100.0% | 64.9% | 100.0% |
| 768 | 95.8% | 99.8% | 100.0% | 100.0% | 0 | 100.0% | 58.2% | 100.0% |
| 390 | 95.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 58.1% | 100.0% |

Extra sections below all mockup regions at 1440 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 1180 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 768 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`
Extra sections below all mockup regions at 390 (free): `div.p3grid «جمع مواد برای تعداد سفارش»`

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.93 |  |
| topbar (نوار بالا) | ok | 0.97 |  |
| topbar-search (جستجوی سراسری) | ok | 0.71 |  |
| topbar-date (تاریخ امروز) | ok | 0.59 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.71 |  |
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

- 1440: topbar: form ok; ssim 0.53 · topbar-search: form ok; ssim 0.49 · topbar-date: form ok; ssim 0.11 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.24 · kpis: form ok; ssim 0.17 · filters: form ok; ssim 0.43 · qa-gate: form ok; ssim 0.37 · visual: form ok; ssim 0.17 · table: form ok; ssim -0.13
- 1180: topbar: form ok; ssim 0.53 · topbar-search: form ok; ssim 0.30 · topbar-date: form ok; ssim 0.11 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.29 · page-chips: form ok; ssim 0.60 · kpis: form ok; ssim 0.19 · filters: form ok; ssim 0.27 · qa-gate: form ok; ssim 0.34 · visual: form ok; ssim 0.22 · table: form ok; ssim -0.17
- 768: topbar: form ok; ssim 0.52 · topbar-search: form ok; ssim 0.27 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.01 · header-actions: form ok; ssim 0.16 · page-chips: form ok; ssim 0.40 · kpis: form ok; ssim 0.46 · filters: form ok; ssim 0.29 · qa-gate: form ok; ssim 0.32 · visual: form ok; ssim 0.16 · table: form ok; ssim 0.18 · process: form ok; ssim 0.59
- 390: topbar: form ok; ssim 0.40 · topbar-search: form ok; ssim 0.24 · topbar-user: form ok; ssim 0.59 · page-header: form ok; ssim 0.27 · header-actions: form ok; ssim 0.43 · page-chips: form ok; ssim 0.34 · kpis: form ok; ssim 0.44 · filters: form ok; ssim 0.41 · qa-gate: form ok; ssim 0.17 · visual: form ok; ssim 0.15 · table: form ok; ssim -0.07 · tasks: form ok; ssim 0.49

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 16 — مسیر عملیات و OPC

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 93.6% | 97.5% | 93.3% | 93.3% | 0 | 100.0% | 60.1% | 100.0% |
| 1180 | 93.6% | 97.5% | 93.3% | 93.3% | 0 | 100.0% | 60.6% | 100.0% |
| 768 | 94.6% | 97.1% | 100.0% | 100.0% | 0 | 100.0% | 54.7% | 100.0% |
| 390 | 93.7% | 97.3% | 92.9% | 92.9% | 0 | 100.0% | 62.8% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.98 |  |
| topbar (نوار بالا) | ok | 0.96 |  |
| topbar-search (جستجوی سراسری) | ok | 0.62 |  |
| topbar-date (تاریخ امروز) | misplaced | 0.36 | 1180: misplaced |
| topbar-user (کاربر) | ok | 0.69 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.71 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.84 |  |
| page-chips (نوار صفحات ۱۳ تا ۲۰) | ok | 0.84 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.77 |  |
| filters (نوار فیلتر) | incomplete | 0.59 | «شناسه محصول / سریال» |
| qa-gate (کنترل‌های پیش از تأیید (QA Gate)) | ok | 0.89 |  |
| visual (Manifest بسته فنی) | ok | 0.91 |  |
| table (نسخه‌های داخل بسته) | incomplete | 0.91 | «وضعیت» |
| tasks (تسک‌ها و هشدارهای مرتبط) | ok | 0.65 | 390: misplaced |
| process (مسیر فرآیند و مالکیت) | ok | 0.65 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.30 · topbar-search: form ok; ssim 0.26 · topbar-date: form ok; ssim -0.03 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.37 · kpis: form ok; ssim 0.12 · filters: form ok; ssim 0.59 · qa-gate: form ok; ssim 0.46 · visual: form ok; ssim 0.26 · table: form ok; ssim -0.03 · tasks: form ok; ssim 0.57 · process: form ok; ssim 0.57
- 1180: topbar: form ok; ssim 0.33 · topbar-search: form ok; ssim 0.36 · topbar-date: form ok; ssim -0.03 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.33 · page-chips: form ok; ssim 0.51 · kpis: form ok; ssim 0.15 · filters: form ok; ssim 0.33 · qa-gate: form ok; ssim 0.38 · visual: form ok; ssim 0.29 · table: form ok; ssim -0.02 · tasks: form ok; ssim 0.53 · process: form ok; ssim 0.48
- 768: topbar: form ok; ssim 0.17 · topbar-search: form ok; ssim 0.37 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.25 · page-chips: form ok; ssim 0.50 · kpis: form ok; ssim 0.45 · filters: form ok; ssim 0.35 · qa-gate: form ok; ssim 0.27 · visual: form ok; ssim 0.19 · table: form ok; ssim -0.05 · process: form ok; ssim 0.40
- 390: topbar: form ok; ssim 0.21 · topbar-search: form ok; ssim 0.33 · topbar-user: form ok; ssim 0.55 · page-header: form ok; ssim 0.17 · header-actions: form ok; ssim 0.50 · page-chips: form ok; ssim 0.45 · kpis: form ok; ssim 0.41 · filters: form ok; ssim 0.59 · qa-gate: form ok; ssim 0.36 · visual: form ok; ssim 0.11 · table: form ok; ssim 0.25 · tasks: form ok; ssim 0.48 · process: form ok; ssim 0.50

Style checks at 1440: side-menu-icons ok (menu visible, 25 icons); panel-radius ok (built 12px vs mockup 12px (±4)); panel-border ok (7/7 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 20px vs mockup 24px (±25%)); content-padding ok (built 24px vs mockup 24px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

