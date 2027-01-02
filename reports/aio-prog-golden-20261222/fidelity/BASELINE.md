# UI fidelity baseline (DEC-061) — PHASE_02/03/04 pages

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `8d28349c71bc` · 2026-12-22 · browser channel msedge · threshold 95.0% at every width.
Working tree: clean.
Environment: node v24.20.0, browser 159.0.4402.72, reduced motion, Vazirmatn loaded.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 97.2% | 97.3% | 97.0% | 96.6% | 96.6% | yes |
| 10 درخواست ساخت و پیگیری تأمین تیغه | 96.1% | 95.6% | 96.0% | 95.2% | 95.2% | yes |
| 12 پرونده فنی و گردش تأیید کلیشه | 96.4% | 96.1% | 96.1% | 95.5% | 95.5% | yes |

## Page 08 — بانک تیغه‌ها و کدگذاری راهکاران

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 97.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 71.9% | 100.0% |
| 1180 | 97.3% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 73.3% | 100.0% |
| 768 | 97.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 69.5% | 100.0% |
| 390 | 96.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 66.3% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.86 |  |
| topbar (نوار بالا) | ok | 0.95 |  |
| topbar-search (جستجوی سراسری) | ok | 0.95 |  |
| topbar-user (کاربر) | ok | 0.96 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.86 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.94 |  |
| page-tabs (زبانه‌های مدیریت تیغه) | ok | 0.57 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.96 |  |
| die-list (۱. فهرست و کدگذاری تیغه‌ها) | ok | 0.96 |  |
| selected-die (۲. پرونده تیغه انتخاب‌شده) | ok | 0.94 |  |
| coding-steps (۳. مراحل ایجاد و اختصاص کد) | ok | 0.75 |  |
| responsibilities (۴. مسئولیت واحدها) | ok | 0.75 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: side-menu: form ok; ssim 0.59 · page-header: form ok; ssim 0.60 · header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.23 · kpis: form ok; ssim -0.04 · die-list: form ok; ssim 0.43 · selected-die: form ok; ssim 0.31 · coding-steps: form ok; ssim 0.04
- 1180: page-header: form ok; ssim 0.60 · header-actions: form ok; ssim 0.57 · page-tabs: form ok; ssim 0.12 · kpis: form ok; ssim 0.09 · die-list: form ok; ssim 0.42 · selected-die: form ok; ssim 0.41 · coding-steps: form ok; ssim 0.08 · responsibilities: form ok; ssim 0.59
- 768: topbar: form ok; ssim 0.48 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.42 · kpis: form ok; ssim -0.12 · die-list: form ok; ssim 0.30 · selected-die: form ok; ssim 0.30 · coding-steps: form ok; ssim 0.07
- 390: topbar: form ok; ssim 0.51 · page-header: form ok; ssim 0.57 · header-actions: form ok; ssim 0.57 · page-tabs: form ok; ssim 0.16 · kpis: form ok; ssim 0.11 · die-list: form ok; ssim 0.27 · selected-die: form ok; ssim 0.26 · coding-steps: form ok; ssim 0.34 · responsibilities: form ok; ssim 0.37

Style checks at 1440: side-menu-icons ok (menu visible, 31 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 10 — درخواست ساخت و پیگیری تأمین تیغه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.9% | 100.0% |
| 1180 | 95.6% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 56.3% | 100.0% |
| 768 | 96.0% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 59.7% | 100.0% |
| 390 | 95.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 52.3% | 100.0% |

To-do for the restyle (regions at 1440; widths where a region differs are listed after it):

| Region | state | IoU | missing labels / note |
|---|---|---|---|
| side-menu (منوی کناری (آیکون‌دار)) | ok | 0.91 |  |
| topbar (نوار بالا) | ok | 0.88 |  |
| topbar-search (جستجوی سراسری) | ok | 0.98 |  |
| topbar-date (تاریخ امروز) | ok | 0.97 |  |
| topbar-user (کاربر) | ok | 0.90 |  |
| page-header (سربرگ و عنوان صفحه) | ok | 0.64 |  |
| header-actions (دکمه‌های اقدام صفحه) | ok | 0.98 |  |
| kpis (کارت‌های شاخص (KPI)) | ok | 0.51 |  |
| stage-flow (جریان شش‌مرحله‌ای ساخت تیغه) | ok | 0.66 |  |
| requests (لیست درخواست‌های ساخت و تعمیر) | ok | 0.82 |  |
| rahkaran-docs (تطبیق با اسناد رسمی راهکاران) [PHASE_06] | ok | 0.67 | later phase: honest «در دست ساخت» in place |
| request-detail (جزئیات درخواست انتخاب‌شده و ثبت پیگیری) | ok | 0.91 |  |
| promise-history (تاریخچه وعده و تحویل) | ok | 0.67 |  |

Form failures per width (region: failed checks; ssim when below full):

- 1440: topbar: form ok; ssim 0.56 · topbar-date: form ok; ssim -0.08 · page-header: form ok; ssim 0.46 · header-actions: form ok; ssim 0.46 · kpis: form ok; ssim 0.03 · requests: form ok; ssim 0.25 · rahkaran-docs: form ok; ssim 0.12 · request-detail: form ok; ssim 0.42 · promise-history: form ok; ssim 0.06
- 1180: topbar: form ok; ssim 0.49 · topbar-date: form ok; ssim -0.08 · page-header: form ok; ssim 0.19 · header-actions: form ok; ssim 0.10 · kpis: form ok; ssim 0.10 · requests: form ok; ssim 0.30 · rahkaran-docs: form ok; ssim 0.13 · request-detail: form ok; ssim 0.46 · promise-history: form ok; ssim 0.22
- 768: page-header: form ok; ssim 0.10 · header-actions: form ok; ssim 0.06 · kpis: form ok; ssim 0.04 · requests: form ok; ssim 0.23 · rahkaran-docs: form ok; ssim 0.13 · request-detail: form ok; ssim 0.55 · promise-history: form ok; ssim 0.19
- 390: topbar: form ok; ssim 0.39 · header-actions: form ok; ssim -0.10 · kpis: form ok; ssim 0.22 · stage-flow: form ok; ssim 0.28 · requests: form ok; ssim 0.19 · rahkaran-docs: form ok; ssim 0.28 · request-detail: form ok; ssim 0.54 · promise-history: form ok; ssim 0.04

Style checks at 1440: side-menu-icons ok (menu visible, 31 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 22px vs mockup 22px (±25%)); content-padding ok (built 26px vs mockup 26px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

## Page 12 — پرونده فنی و گردش تأیید کلیشه

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.4% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 64.0% | 100.0% |
| 1180 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.2% | 100.0% |
| 768 | 96.1% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 60.7% | 100.0% |
| 390 | 95.5% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 55.3% | 100.0% |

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

- 1440: topbar: form ok; ssim 0.49 · topbar-search: form ok; ssim 0.56 · page-header: form ok; ssim 0.29 · header-actions: form ok; ssim 0.21 · approval-flow: form ok; ssim 0.23 · preview: form ok; ssim 0.35 · specs: form ok; ssim 0.28 · checklist: form ok; ssim 0.28 · history: form ok; ssim 0.45 · physical-copies: form ok; ssim 0.27
- 1180: topbar: form ok; ssim 0.55 · topbar-search: form ok; ssim 0.58 · page-header: form ok; ssim 0.29 · header-actions: form ok; ssim 0.20 · approval-flow: form ok; ssim 0.19 · preview: form ok; ssim 0.39 · specs: form ok; ssim 0.31 · checklist: form ok; ssim 0.26 · history: form ok; ssim 0.45 · physical-copies: form ok; ssim 0.22
- 768: topbar-search: form ok; ssim 0.49 · header-actions: form ok; ssim 0.26 · approval-flow: form ok; ssim 0.29 · preview: form ok; ssim 0.25 · specs: form ok; ssim 0.28 · checklist: form ok; ssim 0.32 · history: form ok; ssim 0.24 · physical-copies: form ok; ssim 0.08
- 390: topbar: form ok; ssim 0.49 · page-header: form ok; ssim 0.52 · approval-flow: form ok; ssim 0.17 · preview: form ok; ssim 0.28 · specs: form ok; ssim 0.20 · checklist: form ok; ssim 0.20 · history: form ok; ssim 0.14 · physical-copies: form ok; ssim 0.11

Style checks at 1440: side-menu-icons ok (menu visible, 31 icons); panel-radius ok (built 13px vs mockup 13px (±4)); panel-border ok (6/6 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 23px vs mockup 23px (±25%)); content-padding ok (built 27px vs mockup 27px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

