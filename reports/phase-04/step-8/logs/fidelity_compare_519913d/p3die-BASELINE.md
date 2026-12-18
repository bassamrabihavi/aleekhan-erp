# PHASE_02 UI fidelity baseline (DEC-061)

Measured by `frontend/e2e/fidelity/fidelity.spec.ts` (method: `frontend/e2e/fidelity/README.md`).
Commit `519913dade91` · 2026-12-18 · browser channel chromium · threshold 95.0% at every width.

Score per width = 0.3 × presence + 0.25 × layout (IoU ≥ 0.5) + 0.2 × form checks + 0.1 × structure (blurred SSIM) + 0.15 × style. Colours are checked against the approved brand tokens, not the mockup colours.
Each extra (non-mockup) section above or between the mockup regions (`extra_above`) removes 5.0% of the total from the layout part (DEC-061 amendment).

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 96.9% | 96.8% | 96.2% | 87.7% | 87.7% | no |

## Page 08 — بانک تیغه‌ها و کدگذاری راهکاران

| Width | score | presence | layout | in place | extra_above | form checks | structure | style |
|---|---|---|---|---|---|---|---|---|
| 1440 | 96.9% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.7% | 100.0% |
| 1180 | 96.8% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 68.0% | 100.0% |
| 768 | 96.2% | 100.0% | 100.0% | 100.0% | 0 | 100.0% | 61.6% | 100.0% |
| 390 | 87.7% | 100.0% | 90.9% | 90.9% | 0 | 100.0% | 0.0% | 100.0% |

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
| die-list (۱. فهرست و کدگذاری تیغه‌ها) | ok | 0.99 |  |
| selected-die (۲. پرونده تیغه انتخاب‌شده) | ok | 0.97 |  |
| coding-steps (۳. مراحل ایجاد و اختصاص کد) | ok | 0.88 |  |
| responsibilities (۴. مسئولیت واحدها) | ok | 0.87 | 390: misplaced |

Form failures per width (region: failed checks; ssim when below full):

- 1440: header-actions: form ok; ssim 0.59 · page-tabs: form ok; ssim 0.14 · kpis: form ok; ssim -0.11 · die-list: form ok; ssim 0.19 · selected-die: form ok; ssim 0.35 · coding-steps: form ok; ssim 0.08
- 1180: header-actions: form ok; ssim 0.58 · page-tabs: form ok; ssim 0.07 · kpis: form ok; ssim -0.01 · die-list: form ok; ssim 0.14 · selected-die: form ok; ssim 0.40 · coding-steps: form ok; ssim 0.14 · responsibilities: form ok; ssim 0.58
- 768: topbar: form ok; ssim 0.53 · topbar-search: form ok; ssim 0.51 · page-header: form ok; ssim 0.21 · header-actions: form ok; ssim 0.41 · page-tabs: form ok; ssim 0.47 · kpis: form ok; ssim 0.25 · die-list: form ok; ssim 0.08 · selected-die: form ok; ssim 0.35 · coding-steps: form ok; ssim 0.06
- 390: die-list: form ok; ssim 0.00 · selected-die: form ok; ssim 0.00

Style checks at 1440: side-menu-icons ok (menu visible, 20 icons); panel-radius ok (built 14px vs mockup 14px (±4)); panel-border ok (5/5 built panels with border or shadow); font-family ok (Vazirmatn (approved token)); heading-size ok (built 24px vs mockup 24px (±25%)); content-padding ok (built 28px vs mockup 28px (±8)); brand-colours ok (page bg = --color-bg, primary button = --color-primary)

