# وضعیت پروژه عالیخان — ۲۶ آذر ۱۴۰۵

> تاریخ‌ها برآورد برنامه‌ریزی‌اند، نه تعهد. با هر گام قبول‌شده، ضریب سرعت واقعی جایگزین فرض می‌شود.

## خلاصه

- **فاز فعال:** PHASE_04 ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان (فعال)
- **گام جاری:** 04.3 Domain Engine (در حال انجام)
- **پیشرفت:** 34/120 گام قبول‌شده
- **آماده تست شما:** 0 مورد
- **تصمیم P0 باز (کل پروژه):** 11
- **شروع پایلوت (PHASE_13):** خوش‌بینانه ۲۶ بهمن ۱۴۰۵ · مبنا **۲۰ اسفند ۱۴۰۵** · بدبینانه ۳۱ فروردین ۱۴۰۶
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
  P03["03 · تیغه، کلیشه، مقر، لیویس و بسته فنی<br/>4w · پذیرفته‌شده"]:::ok
  P04["04 · ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان<br/>4w · فعال"]:::act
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
| PHASE_03 | تیغه، کلیشه، مقر، لیویس و بسته فنی | 01, 02 | پذیرفته‌شده | 8/8 | 4 | ۱۴۰۵/۰۹/۱۲ | ۱۴۰۵/۰۹/۲۶ |
| PHASE_04 | ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان | 02, 03 | فعال | 2/8 | 4 | ۱۴۰۵/۰۹/۲۶ | ۱۴۰۵/۱۰/۰۷ |
| PHASE_05 | تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی | 02, 04 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۰/۰۷ | ۱۴۰۵/۱۰/۲۲ |
| PHASE_06 | انبار مواد، راهکاران، تفکیک و GAP | 01, 02, 04 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۰/۰۷ | ۱۴۰۵/۱۰/۲۲ |
| PHASE_07 | برش، خطوط، بچ، اپراتور و توقف‌ها | 03, 04, 05, 06 | شروع‌نشده | 0/8 | 5 | ۱۴۰۵/۱۰/۲۲ | ۱۴۰۵/۱۱/۱۰ |
| PHASE_08 | کیفیت مواد و محصول، گرید و بازکاری | 04, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۰ | ۱۴۰۵/۱۱/۲۱ |
| PHASE_09 | انبار محصول، ارسال جزئی و بستن سریال | 02, 07, 08 | شروع‌نشده | 0/8 | 2 | ۱۴۰۵/۱۱/۲۱ | ۱۴۰۵/۱۱/۲۸ |
| PHASE_10 | بهای تمام‌شده، منابع انسانی و داشبورد | 04, 05, 07, 09 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۲۸ | ۱۴۰۵/۱۲/۰۹ |
| PHASE_11 | دستیار AI، قوانین پویا و مانیتورینگ | 01, 02, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۰ | ۱۴۰۵/۱۱/۲۱ |
| PHASE_12 | مهاجرت و آزمون سرتاسری روی داده امن | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۲/۰۹ | ۱۴۰۵/۱۲/۲۰ |
| PHASE_13 | پایلوت عملیاتی کنترل‌شده و بازخورد | 12 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۲/۲۰ | ۱۴۰۶/۰۱/۰۶ |
| PHASE_14 | بهره‌برداری کنترل‌شده و پشتیبانی | 13 | شروع‌نشده | 0/8 | 4 | ۱۴۰۶/۰۱/۰۶ | ۱۴۰۶/۰۱/۲۱ |

## آخرین رویدادها

- `2026-12-17T12:56:45+00:00` step phase=PHASE_04 step=04.3 state=IN_PROGRESS
- `2026-12-17T12:56:45+00:00` step phase=PHASE_04 step=04.2 state=PASS
- `2026-12-17T12:24:21+00:00` step phase=PHASE_04 step=04.2 state=IN_REVIEW commit=538826f
- `2026-12-17T11:40:08+00:00` decision id=DEC-080 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:08+00:00` decision id=DEC-079 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:08+00:00` decision id=DEC-078 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:08+00:00` decision id=DEC-077 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:08+00:00` decision id=DEC-076 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:08+00:00` decision id=DEC-075 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:07+00:00` decision id=DEC-074 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:07+00:00` decision id=DEC-031 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:07+00:00` decision id=DEC-011 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T11:40:07+00:00` decision id=DEC-010 status=APPROVED by=Bassam (employer) note=Employer confirmed the recommended option (was PROVISIONAL DEC-068 default) in chat 2026-12-17 10:56 UTC («بله»); packet control/decisions/DEC-010_PACKET.md
- `2026-12-17T07:28:05+00:00` decision id=DEC-080 status=PROVISIONAL by=orchestrator — PROVISIONAL (DEC-068 default) note=PROVISIONAL (DEC-068 default; asked 2026-12-17 05:30 UTC, no answer by 07:30 UTC): (b) no operator identity stored in time observations (count only) until HR rules exist
- `2026-12-17T07:28:05+00:00` decision id=DEC-079 status=PROVISIONAL by=orchestrator — PROVISIONAL (DEC-068 default) note=PROVISIONAL (DEC-068 default; asked 2026-12-17 05:30 UTC, no answer by 07:30 UTC): (a) PRD.Form/listGH read-only, generated from serial snapshot + released package, issued by planning as immutable snapshot + PDF; no per-serial edits; print parity in UAT
