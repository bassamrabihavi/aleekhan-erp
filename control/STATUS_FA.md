# وضعیت پروژه عالیخان — ۹ دی ۱۴۰۵

> تاریخ‌ها برآورد برنامه‌ریزی‌اند، نه تعهد. با هر گام قبول‌شده، ضریب سرعت واقعی جایگزین فرض می‌شود.

## خلاصه

- **فاز فعال:** ندارد — قابل شروع: PHASE_07
- **گام جاری:** —
- **پیشرفت:** 56/120 گام قبول‌شده
- **آماده تست شما:** 2 مورد
- **تصمیم P0 باز (کل پروژه):** 5
- **شروع پایلوت (PHASE_13):** خوش‌بینانه ۱۱ بهمن ۱۴۰۵ · مبنا **۲۳ بهمن ۱۴۰۵** · بدبینانه ۱۷ اسفند ۱۴۰۵
- **مسیر بحرانی:** 00 → 01 → 02 → 03 → 04 → 05 → 07 → 08 → 09 → 10 → 12 → 13 — تا شروع پایلوت 36 هفته برآوردی

## آماده تست

| شناسه | فاز | چه چیزی | چطور تست کنید |
|---|---|---|---|
| T-005 | PHASE_04 | صفحه‌های فاز ۴: مواد، BOM، مسیر عملیات، مطالعه زمان، آزادسازی بسته و برگه تولید | روی Aio-Prog: git pull، سپس طبق reports/phase-04/UAT_HOWTO_FA.md (ساخت کاربران ساختگی، مراحل هر صفحه، کارهایی که باید رد شوند، آزمون طلایی Gate (b)) |
| T-006 | PHASE_05 | UAT فاز ۵: برنامه‌ریزی ظرفیت، سناریو، گانت، ماشین‌ها و تقویم (داده ساختگی) | راهنما: reports/phase-05/UAT_HOWTO_FA.md — محیط آزمایشی روی Aio-Prog، نشانی http://127.0.0.1:5173/ ، کاربر uat.owner (رمز یک‌بارمصرف جدا داده می‌شود)؛ مراحل بخش ۲ راهنما |

## منتظر تصمیم شما (افق فعلی)

| شناسه | اولویت | موضوع | مالک | وضعیت |
|---|---|---|---|---|
| DEC-018 | P1 | سیاست Offline/Queue در سالن و QR/device policy | تولید + IT | OPEN |
| DEC-158 | P1 | Transfer confirmed by both lines with a wrong count: receiver sends it back with a reason; sender recounts and confirms again; only for units not yet used | Employer | PROVISIONAL |
| DEC-159 | P1 | Unrecorded line stop of an earlier day: recorded later by the production manager only, with a written reason, marked as recorded late | Employer | PROVISIONAL |
| DEC-160 | P1 | Operator starts work only on their own line; help on another line is started by that line's supervisor | Employer | PROVISIONAL |
| DEC-161 | P1 | Next-shift supervisor absent: production manager names another supervisor of that line with a written reason; that person accepts or disputes the waiting handover | Employer | PROVISIONAL |

## گراف وابستگی فازها

```mermaid
flowchart LR
  P00["00 · تثبیت قراردادهای مبنا و راه‌اندازی مخزن امن<br/>2w · پذیرفته‌شده"]:::ok
  P01["01 · هسته سازمانی، امنیت، اسناد و گردش کار<br/>3w · پذیرفته‌شده"]:::ok
  P02["02 · مشتری، محصول، استایل، ثبت سفارش و سریال<br/>3w · پذیرفته‌شده"]:::ok
  P03["03 · تیغه، کلیشه، مقر، لیویس و بسته فنی<br/>4w · پذیرفته‌شده"]:::ok
  P04["04 · ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان<br/>4w · پذیرفته‌شده"]:::ok
  P05["05 · تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی<br/>4w · پذیرفته‌شده"]:::ok
  P06["06 · انبار مواد، راهکاران، تفکیک و GAP<br/>4w · پذیرفته‌شده"]:::ok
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
| PHASE_04 | ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان | 02, 03 | پذیرفته‌شده | 8/8 | 4 | ۱۴۰۵/۰۹/۲۶ | ۱۴۰۵/۰۹/۲۷ |
| PHASE_05 | تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی | 02, 04 | پذیرفته‌شده | 8/8 | 4 | ۱۴۰۵/۰۹/۲۸ | ۱۴۰۵/۱۰/۰۱ |
| PHASE_06 | انبار مواد، راهکاران، تفکیک و GAP | 01, 02, 04 | پذیرفته‌شده | 8/8 | 4 | ۱۴۰۵/۱۰/۰۱ | ۱۴۰۵/۱۰/۰۹ |
| PHASE_07 | برش، خطوط، بچ، اپراتور و توقف‌ها | 03, 04, 05, 06 | شروع‌نشده | 0/8 | 5 | ۱۴۰۵/۱۰/۰۹ | ۱۴۰۵/۱۰/۲۳ |
| PHASE_08 | کیفیت مواد و محصول، گرید و بازکاری | 04, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۰/۲۳ | ۱۴۰۵/۱۱/۰۱ |
| PHASE_09 | انبار محصول، ارسال جزئی و بستن سریال | 02, 07, 08 | شروع‌نشده | 0/8 | 2 | ۱۴۰۵/۱۱/۰۱ | ۱۴۰۵/۱۱/۰۷ |
| PHASE_10 | بهای تمام‌شده، منابع انسانی و داشبورد | 04, 05, 07, 09 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۰۷ | ۱۴۰۵/۱۱/۱۵ |
| PHASE_11 | دستیار AI، قوانین پویا و مانیتورینگ | 01, 02, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۰/۲۳ | ۱۴۰۵/۱۱/۰۱ |
| PHASE_12 | مهاجرت و آزمون سرتاسری روی داده امن | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۵ | ۱۴۰۵/۱۱/۲۳ |
| PHASE_13 | پایلوت عملیاتی کنترل‌شده و بازخورد | 12 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۱/۲۳ | ۱۴۰۵/۱۲/۰۴ |
| PHASE_14 | بهره‌برداری کنترل‌شده و پشتیبانی | 13 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۲/۰۴ | ۱۴۰۵/۱۲/۱۵ |

## آخرین رویدادها

- `2026-12-30T13:17:52+00:00` gate phase=PHASE_06 verdict=ACCEPTED by=Bassam (employer) note=decision card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhVTBhqmaRrprdWGiJKGaME5, 2026-12-30 13:17 UTC: «بله، Gate فاز ۶ را می‌پذیرم» (card consequence: phase closed, merged to main; owner-only opening-balance approval under DEC-056 knowingly accepted); candidate code 887d637, packet 34cacfb
- `2026-12-28T15:03:26+00:00` decision id=DEC-139 status=PROVISIONAL by=DEC-068 default note=PHASE_11 card cmsg_01BqA9vxuJ2bmJsRi2ozj9Rh1AsQoP78bpcV5qpvQe7AgS open since 2026-12-24 ~15:26 UTC: owner and IT see page 36 and repeat failed jobs/events; only the owner discards for good; housekeeping jobs only; card open; no grant now
- `2026-12-28T15:02:59+00:00` decision id=DEC-163 status=PROVISIONAL by=DEC-068 default note=PHASE_08 card asked 2026-12-25 02:57 UTC, unanswered: option (a) from 04:57 UTC; card open
- `2026-12-28T15:02:59+00:00` decision id=DEC-162 status=PROVISIONAL by=DEC-068 default note=PHASE_08 card asked 2026-12-25 01:32 UTC, unanswered: option (a) from 03:32 UTC; card open
- `2026-12-28T15:02:59+00:00` decision_added id=DEC-163 status=OPEN
- `2026-12-28T15:02:59+00:00` decision_added id=DEC-162 status=OPEN
- `2026-12-28T15:02:59+00:00` decision id=DEC-144 status=APPROVED by=Bassam (employer) note=PHASE_11 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhURRMXxaTmLrvjdw3dBiXw8 2026-12-27 05:09 UTC: option (a), the more specific scope (style) wins over the factory rule; product/line/unit order is PHASE_11's reading of the same principle
- `2026-12-28T15:02:35+00:00` decision id=DEC-161 status=PROVISIONAL by=DEC-068 default note=PHASE_07 card asked 2026-12-24 23:24 UTC, unanswered: option (a) from 2026-12-25 02:23 UTC; card open
- `2026-12-28T15:02:35+00:00` decision id=DEC-160 status=PROVISIONAL by=DEC-068 default note=PHASE_07 card asked 2026-12-24 21:22 UTC, unanswered: option (a) from 23:23 UTC; card open
- `2026-12-28T15:02:35+00:00` decision_added id=DEC-161 status=OPEN
- `2026-12-28T15:02:35+00:00` decision_added id=DEC-160 status=OPEN
- `2026-12-25T00:14:51+00:00` decision id=DEC-159 status=PROVISIONAL by=DEC-068 default note=PHASE_07 card asked 19:04 UTC, unanswered: option (a) from 21:19 UTC; card open
- `2026-12-25T00:14:51+00:00` decision id=DEC-158 status=PROVISIONAL by=DEC-068 default note=PHASE_07 card asked 15:38 UTC, unanswered: option (a) from 19:03 UTC; card open
- `2026-12-25T00:14:51+00:00` decision_added id=DEC-159 status=OPEN
- `2026-12-25T00:14:51+00:00` decision_added id=DEC-158 status=OPEN
