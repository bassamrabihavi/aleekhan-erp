# وضعیت پروژه عالیخان — ۱۶ آذر ۱۴۰۵

> تاریخ‌ها برآورد برنامه‌ریزی‌اند، نه تعهد. با هر گام قبول‌شده، ضریب سرعت واقعی جایگزین فرض می‌شود.

## خلاصه

- **فاز فعال:** PHASE_03 تیغه، کلیشه، مقر، لیویس و بسته فنی (فعال)
- **گام جاری:** 03.3 Domain Engine (در صف)
- **پیشرفت:** 26/120 گام قبول‌شده
- **آماده تست شما:** 0 مورد
- **تصمیم P0 باز (کل پروژه):** 13
- **شروع پایلوت (PHASE_13):** خوش‌بینانه ۲۶ بهمن ۱۴۰۵ · مبنا **۲۵ اسفند ۱۴۰۵** · بدبینانه ۱۷ اردیبهشت ۱۴۰۶
- **مسیر بحرانی:** 00 → 01 → 02 → 03 → 04 → 05 → 07 → 08 → 09 → 10 → 12 → 13 — تا شروع پایلوت 36 هفته برآوردی

## آماده تست

هنوز چیزی برای تست عملیاتی آماده نیست.

## منتظر تصمیم شما (افق فعلی)

تصمیم بازی در افق فعلی نیست.

## گراف وابستگی فازها

```mermaid
flowchart LR
  P00["00 · تثبیت قراردادهای مبنا و راه‌اندازی مخزن امن<br/>2w · پذیرفته‌شده"]:::ok
  P01["01 · هسته سازمانی، امنیت، اسناد و گردش کار<br/>3w · پذیرفته‌شده"]:::ok
  P02["02 · مشتری، محصول، استایل، ثبت سفارش و سریال<br/>3w · پذیرفته‌شده"]:::ok
  P03["03 · تیغه، کلیشه، مقر، لیویس و بسته فنی<br/>4w · فعال"]:::act
  P04["04 · ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان<br/>4w · شروع‌نشده"]:::ns
  P05["05 · تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی<br/>4w · شروع‌نشده"]:::ns
  P06["06 · انبار مواد، راهکاران، تفکیک و GAP<br/>4w · شروع‌نشده"]:::ns
  P07["07 · برش، خطوط، بچ، اپراتور و توقف‌ها<br/>5w · شروع‌نشده"]:::ns
  P08["08 · کیفیت مواد و محصول، گرید و بازکاری<br/>3w · شروع‌نشده"]:::ns
  P09["09 · انبار محصول، ارسال جزئی و بستن سریال<br/>2w · شروع‌نشده"]:::ns
  P10["10 · بهای تمام‌شده، منابع انسانی و داشبورد<br/>3w · شروع‌نشده"]:::ns
  P11["11 · دستیار AI، قوانین پویا و مانیتورینگ<br/>3w · شروع‌نشده"]:::ns
  P12["12 · مهاجرت و آزمون سرتاسری روی داده امن<br/>3w · شروع‌نشده"]:::ns
  P13["13 · پایلوت عملیاتی کنترل‌شده و بازخورد<br/>4w · شروع‌نشده"]:::ns
  P14["14 · بهره‌برداری کنترل‌شده و پشتیبانی<br/>4w · شروع‌نشده"]:::ns
  P00 ==> P01
  P01 ==> P02
  P01 --> P03
  P02 ==> P03
  P02 --> P04
  P03 ==> P04
  P02 --> P05
  P04 ==> P05
  P01 --> P06
  P02 --> P06
  P04 --> P06
  P03 --> P07
  P04 --> P07
  P05 ==> P07
  P06 --> P07
  P04 --> P08
  P06 --> P08
  P07 ==> P08
  P02 --> P09
  P07 --> P09
  P08 ==> P09
  P04 --> P10
  P05 --> P10
  P07 --> P10
  P09 ==> P10
  P01 --> P11
  P02 --> P11
  P06 --> P11
  P07 --> P11
  P01 --> P12
  P02 --> P12
  P03 --> P12
  P04 --> P12
  P05 --> P12
  P06 --> P12
  P07 --> P12
  P08 --> P12
  P09 --> P12
  P10 ==> P12
  P11 --> P12
  P12 ==> P13
  P13 --> P14
  classDef ns fill:#eef0f3,stroke:#8a94a6,color:#1d2433
  classDef act fill:#dbe9ff,stroke:#2f6fe4,color:#0b2a66,stroke-width:2px
  classDef gp fill:#fff1cc,stroke:#c98a00,color:#5a3d00,stroke-width:2px
  classDef ok fill:#d8f3e3,stroke:#1f9254,color:#0c3d22
  classDef bl fill:#ffe0e0,stroke:#d33b3b,color:#5c0f0f,stroke-width:2px
```

## جدول فازها

| فاز | عنوان | وابستگی | وضعیت | گام قبول | برآورد (هفته) | شروع | پایان (مبنا) |
|---|---|---|---|---|---|---|---|
| PHASE_00 | تثبیت قراردادهای مبنا و راه‌اندازی مخزن امن | — | پذیرفته‌شده | 8/8 | 2 | ۱۴۰۵/۰۸/۱۲ | ۱۴۰۵/۰۸/۱۳ |
| PHASE_01 | هسته سازمانی، امنیت، اسناد و گردش کار | 00 | پذیرفته‌شده | 8/8 | 3 | ۱۴۰۵/۰۸/۱۳ | ۱۴۰۵/۰۸/۲۰ |
| PHASE_02 | مشتری، محصول، استایل، ثبت سفارش و سریال | 01 | پذیرفته‌شده | 8/8 | 3 | ۱۴۰۵/۰۸/۲۰ | ۱۴۰۵/۰۹/۱۲ |
| PHASE_03 | تیغه، کلیشه، مقر، لیویس و بسته فنی | 01, 02 | فعال | 2/8 | 4 | ۱۴۰۵/۰۹/۱۲ | ۱۴۰۵/۰۹/۲۷ |
| PHASE_04 | ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان | 02, 03 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۰۹/۲۷ | ۱۴۰۵/۱۰/۱۲ |
| PHASE_05 | تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی | 02, 04 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۰/۱۲ | ۱۴۰۵/۱۰/۲۷ |
| PHASE_06 | انبار مواد، راهکاران، تفکیک و GAP | 01, 02, 04 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۰/۱۲ | ۱۴۰۵/۱۰/۲۷ |
| PHASE_07 | برش، خطوط، بچ، اپراتور و توقف‌ها | 03, 04, 05, 06 | شروع‌نشده | 0/8 | 5 | ۱۴۰۵/۱۰/۲۷ | ۱۴۰۵/۱۱/۱۵ |
| PHASE_08 | کیفیت مواد و محصول، گرید و بازکاری | 04, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۵ | ۱۴۰۵/۱۱/۲۶ |
| PHASE_09 | انبار محصول، ارسال جزئی و بستن سریال | 02, 07, 08 | شروع‌نشده | 0/8 | 2 | ۱۴۰۵/۱۱/۲۶ | ۱۴۰۵/۱۲/۰۳ |
| PHASE_10 | بهای تمام‌شده، منابع انسانی و داشبورد | 04, 05, 07, 09 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۲/۰۳ | ۱۴۰۵/۱۲/۱۴ |
| PHASE_11 | دستیار AI، قوانین پویا و مانیتورینگ | 01, 02, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۵ | ۱۴۰۵/۱۱/۲۶ |
| PHASE_12 | مهاجرت و آزمون سرتاسری روی داده امن | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۲/۱۴ | ۱۴۰۵/۱۲/۲۵ |
| PHASE_13 | پایلوت عملیاتی کنترل‌شده و بازخورد | 12 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۲/۲۵ | ۱۴۰۶/۰۱/۱۱ |
| PHASE_14 | بهره‌برداری کنترل‌شده و پشتیبانی | 13 | شروع‌نشده | 0/8 | 4 | ۱۴۰۶/۰۱/۱۱ | ۱۴۰۶/۰۱/۲۶ |

## آخرین رویدادها

- `2026-12-07T19:48:26+00:00` step phase=PHASE_03 step=03.2 state=PASS
- `2026-12-07T19:35:29+00:00` step phase=PHASE_03 step=03.2 state=IN_REVIEW commit=ab40ec3
- `2026-12-07T16:37:26+00:00` step phase=PHASE_03 step=03.2 state=IN_PROGRESS
- `2026-12-07T16:35:38+00:00` decision id=DEC-063 status=REJECTED by=بسام ربیهاوی note=Option A: no tooling-only partial release; PHASE_03 packages go up to APPROVED; release locked with 'در دست ساخت — فاز ۴' until BOM/OPC exist
- `2026-12-07T16:35:37+00:00` decision id=DEC-064 status=APPROVED by=بسام ربیهاوی note=Option A: minimal toolroom in PHASE_03 (physical receipt, location, moves, inspection by toolroom_keeper; ENG-05 testable)
- `2026-12-07T16:32:41+00:00` decision id=DEC-062 status=APPROVED by=بسام ربیهاوی note=Matrix v3.0 approved: 4 new roles (engineering_officer, engineering_approver, supply_officer, toolroom_keeper); die_code.issue = engineering_approver only (not PDS); cliche artwork approval = commercial_manager only; package release = engineering_approver only, Planning reads; DXF approve without SoD per DEC-029; other BA rows as draft §9
- `2026-12-07T16:02:12+00:00` decision id=DEC-029 status=APPROVED by=بسام ربیهاوی note=Option A without maker-checker: file registered with hash; an authorised engineering user explicitly marks it CURRENT_APPROVED per (style revision, purpose), registrant may approve own file; previous becomes SUPERSEDED in same transaction; filename tokens only a displayed hint; never newest-mtime
- `2026-12-07T15:55:55+00:00` decision id=DEC-009 status=APPROVED by=بسام ربیهاوی note=Option A: import all rows; same code with different dims/brand -> DISPUTED variants + one conflict item; disputed code blocked from packages and fabrication requests until engineering resolves; if both physical cliches exist engineering assigns a new distinct code to the second; ACTIVE cliche codes unique going forward
- `2026-12-07T15:51:08+00:00` decision id=DEC-008 status=APPROVED by=بسام ربیهاوی note=Option B: formalise the live tracker formula rule (P + T(product type) + product(4) + 01 wood/02 metal + per-product seq(2)) after a golden test on the real formula-built codes; system proposes+reserves, engineering confirms after Rahkaran creation; legacy non-conforming codes imported as LEGACY_EXCEPTION, never auto-corrected; product-type->T table to be supplied by engineering, no proposal for unmapped types
- `2026-12-07T15:47:50+00:00` decision id=DEC-007 status=APPROVED by=بسام ربیهاوی note=Option C hybrid: new dies registered only in the system (page 8 code, page 10 supply) from go-live; legacy tracker Sheet1+Sheet3 imported as evidence with provenance and matched one by one with engineering confirmation; Excel kept read-only for history
- `2026-12-03T03:13:47+00:00` step phase=PHASE_03 step=03.1 state=PASS note=advisory PASS; REV-0311..0314 fixed
- `2026-12-03T03:13:38+00:00` decision_added id=DEC-067 status=OPEN
- `2026-12-03T03:13:37+00:00` decision_added id=DEC-066 status=OPEN
- `2026-12-03T03:13:37+00:00` decision_added id=DEC-065 status=OPEN
- `2026-12-03T03:13:37+00:00` decision_added id=DEC-064 status=OPEN
