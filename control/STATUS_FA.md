# وضعیت پروژه عالیخان — ۱۲ دی ۱۴۰۵

> تاریخ‌ها برآورد برنامه‌ریزی‌اند، نه تعهد. با هر گام قبول‌شده، ضریب سرعت واقعی جایگزین فرض می‌شود.

## خلاصه

- **فاز فعال:** PHASE_07 برش، خطوط، بچ، اپراتور و توقف‌ها (فعال)
- **گام جاری:** 07.2 Database (در صف)
- **پیشرفت:** 57/120 گام قبول‌شده
- **آماده تست شما:** 2 مورد
- **تصمیم P0 باز (کل پروژه):** 4
- **شروع پایلوت (PHASE_13):** خوش‌بینانه ۱۳ بهمن ۱۴۰۵ · مبنا **۲۴ بهمن ۱۴۰۵** · بدبینانه ۱۷ اسفند ۱۴۰۵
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
  P07["07 · برش، خطوط، بچ، اپراتور و توقف‌ها<br/>5w · فعال"]:::act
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
| PHASE_07 | برش، خطوط، بچ، اپراتور و توقف‌ها | 03, 04, 05, 06 | فعال | 1/8 | 5 | ۱۴۰۵/۱۰/۰۹ | ۱۴۰۵/۱۰/۲۴ |
| PHASE_08 | کیفیت مواد و محصول، گرید و بازکاری | 04, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۰/۲۴ | ۱۴۰۵/۱۱/۰۲ |
| PHASE_09 | انبار محصول، ارسال جزئی و بستن سریال | 02, 07, 08 | شروع‌نشده | 0/8 | 2 | ۱۴۰۵/۱۱/۰۲ | ۱۴۰۵/۱۱/۰۸ |
| PHASE_10 | بهای تمام‌شده، منابع انسانی و داشبورد | 04, 05, 07, 09 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۰۸ | ۱۴۰۵/۱۱/۱۶ |
| PHASE_11 | دستیار AI، قوانین پویا و مانیتورینگ | 01, 02, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۰/۲۴ | ۱۴۰۵/۱۱/۰۲ |
| PHASE_12 | مهاجرت و آزمون سرتاسری روی داده امن | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۶ | ۱۴۰۵/۱۱/۲۴ |
| PHASE_13 | پایلوت عملیاتی کنترل‌شده و بازخورد | 12 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۱/۲۴ | ۱۴۰۵/۱۲/۰۵ |
| PHASE_14 | بهره‌برداری کنترل‌شده و پشتیبانی | 13 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۲/۰۵ | ۱۴۰۵/۱۲/۱۶ |

## آخرین رویدادها

- `2027-01-02T16:51:56+00:00` decision id=DEC-190 status=PROVISIONAL by=DEC-068 default note=PHASE_09 card asked 2027-01-02 14:15 UTC, unanswered: option (a) from 16:15 UTC; card open; built in afc5c925
- `2027-01-02T16:51:56+00:00` decision_added id=DEC-190 status=OPEN
- `2027-01-02T16:22:31+00:00` decision id=DEC-177 status=APPROVED by=Bassam (employer); second part DEC-068 default note=second part PROVISIONAL from 2027-01-02 16:25 UTC (PHASE_10 card unanswered): waiting pay requests and cancellations appear in GET /me/decision-inbox as kind, request number and time only; no requester, person or amount
- `2027-01-02T14:14:13+00:00` decision id=DEC-176 status=APPROVED by=Bassam (employer); second part DEC-068 default note=second part PROVISIONAL since 2027-01-02 13:20 UTC (PHASE_10 card unanswered): a valid offer is renewed at most once without a fresh estimate
- `2027-01-02T13:54:16+00:00` decision id=DEC-189 status=PROVISIONAL by=DEC-068 default note=PHASE_08 card asked 2027-01-02 10:44 UTC, unanswered: option (a) from 12:44 UTC; card open
- `2027-01-02T13:54:16+00:00` decision_added id=DEC-189 status=OPEN
- `2027-01-02T12:40:49+00:00` decision id=DEC-188 status=PROVISIONAL by=DEC-068 default note=PHASE_09 card asked 2027-01-02 10:10 UTC, unanswered: option (a) from 12:10 UTC; card open; one setting reverses it
- `2027-01-02T12:40:49+00:00` decision_added id=DEC-188 status=OPEN
- `2027-01-02T12:16:24+00:00` decision id=DEC-134 status=OPEN by=DEC-068 default (partial) note=PROVISIONAL part: activation of an approved form layout by its approver or the owner, never an author; PHASE_11 card cmsg_01BqA9vxuJ2bmJsRi2ozj9Rh4Zc916KXNqgA53MS4fJ5r9 asked 10:05 UTC, default 12:15 UTC
- `2027-01-02T11:46:13+00:00` decision id=DEC-187 status=PROVISIONAL by=DEC-068 default note=PHASE_08 card asked 2027-01-02 09:24 UTC, unanswered: option (a) read only from 11:24 UTC; card open
- `2027-01-02T11:46:13+00:00` decision_added id=DEC-187 status=OPEN
- `2027-01-02T11:13:28+00:00` decision id=DEC-021 status=OPEN by=Bassam (employer), partial note=answered: overhead per labour minute (card 2026-12-23 07:37 UTC); set-up once per order and tooling/packaging/waiting/fixed order cost inside overhead (defaults approved 2026-12-24 08:23 UTC); remaining parts per PHASE_10 packet
- `2027-01-02T11:13:28+00:00` decision id=DEC-022 status=APPROVED by=Bassam (employer) note=visibility: 2026-12-22 16:47 UTC «مالک بغیر از مالی هم بتواند ببیند» (Finance sees no individual pay); approvers: card 2026-12-23 10:32 UTC production manager, then the owner; deputies P10-D18/D20
- `2027-01-02T11:13:28+00:00` decision id=DEC-186 status=APPROVED by=Bassam (employer) note=P10-D20: employer 2027-01-02 07:26 UTC (a)
- `2027-01-02T11:13:28+00:00` decision_added id=DEC-186 status=OPEN
