# وضعیت پروژه عالیخان — ۲۶ آذر ۱۴۰۵

> تاریخ‌ها برآورد برنامه‌ریزی‌اند، نه تعهد. با هر گام قبول‌شده، ضریب سرعت واقعی جایگزین فرض می‌شود.

## خلاصه

- **فاز فعال:** PHASE_03 تیغه، کلیشه، مقر، لیویس و بسته فنی (منتظر تأیید Gate)
- **گام جاری:** —
- **پیشرفت:** 32/120 گام قبول‌شده
- **آماده تست شما:** 0 مورد
- **تصمیم P0 باز (کل پروژه):** 15
- **شروع پایلوت (PHASE_13):** خوش‌بینانه ۱ اسفند ۱۴۰۵ · مبنا **۲۷ اسفند ۱۴۰۵** · بدبینانه ۱۳ اردیبهشت ۱۴۰۶
- **مسیر بحرانی:** 00 → 01 → 02 → 03 → 04 → 05 → 07 → 08 → 09 → 10 → 12 → 13 — تا شروع پایلوت 36 هفته برآوردی

## آماده تست

هنوز چیزی برای تست عملیاتی آماده نیست.

## منتظر تصمیم شما (افق فعلی)

| شناسه | اولویت | موضوع | مالک | وضعیت |
|---|---|---|---|---|
| DEC-069 | P0 | معنای «همه کدهای فرمولی» در اجرای طلایی قاعده کد تیغه (۱۰۴۹ معتبر، ۱۲ نامعتبر) | مهندسی | PROVISIONAL |
| DEC-070 | P1 | نگاشت نوع محصول ردیاب به رقم T (برچسب نرمال‌شده یا جدول صریح) | مهندسی | PROVISIONAL |
| DEC-071 | P0 | مسیر اجرای ایجاد/اجرای طلایی/فعال‌سازی قاعده کد در محیط واقعی | مهندسی | PROVISIONAL |
| DEC-072 | P1 | بارگذاری مرورگری فایل ردیاب و کلیشه یا فقط کنسول | مهندسی | PROVISIONAL |
| DEC-073 | P1 | امکان صف‌گذاری دوباره اجرای ناموفق استخراج DXF | مهندسی | PROVISIONAL |

## گراف وابستگی فازها

```mermaid
flowchart LR
  P00["00 · تثبیت قراردادهای مبنا و راه‌اندازی مخزن امن<br/>2w · پذیرفته‌شده"]:::ok
  P01["01 · هسته سازمانی، امنیت، اسناد و گردش کار<br/>3w · پذیرفته‌شده"]:::ok
  P02["02 · مشتری، محصول، استایل، ثبت سفارش و سریال<br/>3w · پذیرفته‌شده"]:::ok
  P03["03 · تیغه، کلیشه، مقر، لیویس و بسته فنی<br/>4w · منتظر تأیید Gate"]:::gp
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
| PHASE_03 | تیغه، کلیشه، مقر، لیویس و بسته فنی | 01, 02 | منتظر تأیید Gate | 8/8 | 4 | ۱۴۰۵/۰۹/۱۲ | ۱۴۰۵/۰۹/۲۹ |
| PHASE_04 | ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان | 02, 03 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۰۹/۲۹ | ۱۴۰۵/۱۰/۱۴ |
| PHASE_05 | تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی | 02, 04 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۰/۱۴ | ۱۴۰۵/۱۰/۲۹ |
| PHASE_06 | انبار مواد، راهکاران، تفکیک و GAP | 01, 02, 04 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۰/۱۴ | ۱۴۰۵/۱۰/۲۹ |
| PHASE_07 | برش، خطوط، بچ، اپراتور و توقف‌ها | 03, 04, 05, 06 | شروع‌نشده | 0/8 | 5 | ۱۴۰۵/۱۰/۲۹ | ۱۴۰۵/۱۱/۱۷ |
| PHASE_08 | کیفیت مواد و محصول، گرید و بازکاری | 04, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۷ | ۱۴۰۵/۱۱/۲۸ |
| PHASE_09 | انبار محصول، ارسال جزئی و بستن سریال | 02, 07, 08 | شروع‌نشده | 0/8 | 2 | ۱۴۰۵/۱۱/۲۸ | ۱۴۰۵/۱۲/۰۵ |
| PHASE_10 | بهای تمام‌شده، منابع انسانی و داشبورد | 04, 05, 07, 09 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۲/۰۵ | ۱۴۰۵/۱۲/۱۶ |
| PHASE_11 | دستیار AI، قوانین پویا و مانیتورینگ | 01, 02, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۷ | ۱۴۰۵/۱۱/۲۸ |
| PHASE_12 | مهاجرت و آزمون سرتاسری روی داده امن | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۲/۱۶ | ۱۴۰۵/۱۲/۲۷ |
| PHASE_13 | پایلوت عملیاتی کنترل‌شده و بازخورد | 12 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۲/۲۷ | ۱۴۰۶/۰۱/۱۳ |
| PHASE_14 | بهره‌برداری کنترل‌شده و پشتیبانی | 13 | شروع‌نشده | 0/8 | 4 | ۱۴۰۶/۰۱/۱۳ | ۱۴۰۶/۰۱/۲۸ |

## آخرین رویدادها

- `2026-12-17T02:59:37+00:00` step phase=PHASE_03 step=03.8 state=PASS note=advisory reviewer PASS (DEC-036 open); REV-0381/0383/0384 fixed in report text; REV-0382 Gate precondition
- `2026-12-17T02:59:37+00:00` gate_pending phase=PHASE_03
- `2026-12-17T02:07:59+00:00` step phase=PHASE_03 step=03.8 state=IN_REVIEW commit=d04983b
- `2026-12-16T23:41:12+00:00` step phase=PHASE_03 step=03.8 state=IN_PROGRESS
- `2026-12-16T23:36:16+00:00` step phase=PHASE_03 step=03.7 state=PASS note=advisory reviewer PASS (DEC-036 open); REV-0371/0372 P2, REV-0373 P3 to 03.8
- `2026-12-16T23:27:53+00:00` step phase=PHASE_03 step=03.7 state=IN_REVIEW commit=e0db294
- `2026-12-16T19:50:12+00:00` step phase=PHASE_03 step=03.7 state=IN_PROGRESS
- `2026-12-16T19:49:41+00:00` step phase=PHASE_03 step=03.6 state=PASS note=advisory reviewer PASS (DEC-036 open); employer confirmation by DEC-068 2h default if no objection; REV-0361..0364 open (P2/P3) for Gate
- `2026-12-16T19:37:06+00:00` step phase=PHASE_03 step=03.6 state=IN_REVIEW commit=86bce2e
- `2026-12-16T15:04:11+00:00` decision id=DEC-073 status=PROVISIONAL by=orchestrator — PROVISIONAL (DEC-068 default) note=PROVISIONAL (DEC-068 default; asked 2026-12-15 16:46 UTC): option (a) engineering_approver may re-queue a FAILED DXF extraction run (audited, new attempt number, max 3 attempts)
- `2026-12-16T15:04:11+00:00` decision id=DEC-072 status=PROVISIONAL by=orchestrator — PROVISIONAL (DEC-068 default) note=PROVISIONAL (DEC-068 default; asked 2026-12-15 16:46 UTC): option (a) tracker/cliche import stays console-only by system operator; page 11 button disabled with reason shown
- `2026-12-16T15:04:11+00:00` decision id=DEC-071 status=PROVISIONAL by=orchestrator — PROVISIONAL (DEC-068 default) note=PROVISIONAL (DEC-068 default; asked 2026-12-15 16:46 UTC): option (b) MFA-protected API endpoints for engineering_approver (creator != activator), no new page for pilot; rule-admin page later in polish phase
- `2026-12-16T15:04:11+00:00` decision id=DEC-070 status=PROVISIONAL by=orchestrator — PROVISIONAL (DEC-068 default) note=PROVISIONAL (DEC-068 default; asked 2026-12-15 16:46 UTC): option (a) map tracker product type by normalised label; duplicate labels stay unmapped and activation is refused
- `2026-12-16T15:04:11+00:00` decision id=DEC-069 status=PROVISIONAL by=orchestrator — PROVISIONAL (DEC-068 default) note=PROVISIONAL (DEC-068 default; asked 2026-12-15 16:46 UTC, no answer by 18:46 UTC): option (a) golden run checks the 1049 valid formula codes; the 12 invalid rows keep their sequence place and are listed as tracker_code_invalid conflicts for engineering
- `2026-12-15T16:47:13+00:00` decision_added id=DEC-073 status=OPEN
