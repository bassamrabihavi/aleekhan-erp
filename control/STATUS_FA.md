# وضعیت پروژه عالیخان — ۲۸ آذر ۱۴۰۵

> تاریخ‌ها برآورد برنامه‌ریزی‌اند، نه تعهد. با هر گام قبول‌شده، ضریب سرعت واقعی جایگزین فرض می‌شود.

## خلاصه

- **فاز فعال:** PHASE_05 تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی (فعال)
- **گام جاری:** 05.2 Database (در صف)
- **پیشرفت:** 41/120 گام قبول‌شده
- **آماده تست شما:** 1 مورد
- **تصمیم P0 باز (کل پروژه):** 15
- **شروع پایلوت (PHASE_13):** خوش‌بینانه ۸ بهمن ۱۴۰۵ · مبنا **۲۳ بهمن ۱۴۰۵** · بدبینانه ۲۳ اسفند ۱۴۰۵
- **مسیر بحرانی:** 00 → 01 → 02 → 03 → 04 → 05 → 07 → 08 → 09 → 10 → 12 → 13 — تا شروع پایلوت 36 هفته برآوردی

## آماده تست

| شناسه | فاز | چه چیزی | چطور تست کنید |
|---|---|---|---|
| T-005 | PHASE_04 | صفحه‌های فاز ۴: مواد، BOM، مسیر عملیات، مطالعه زمان، آزادسازی بسته و برگه تولید | روی Aio-Prog: git pull، سپس طبق reports/phase-04/UAT_HOWTO_FA.md (ساخت کاربران ساختگی، مراحل هر صفحه، کارهایی که باید رد شوند، آزمون طلایی Gate (b)) |

## منتظر تصمیم شما (افق فعلی)

| شناسه | اولویت | موضوع | مالک | وضعیت |
|---|---|---|---|---|
| DEC-012 | P0 | تعریف رسمی SWU (پیشنهادی ۶۰ نفر-دقیقه استاندارد) و سیاست بازکاری | مدیریت تولید + برنامه‌ریزی | PROVISIONAL |
| DEC-013 | P0 | تقویم و ساعات دقیق شیفت، استراحت، مهارت، تعطیلی/خرابی | منابع انسانی + تولید | PROVISIONAL |
| DEC-014 | P1 | قانون FastTrack priority و جلوگیری از starvation | برنامه‌ریزی | PROVISIONAL |
| DEC-015 | P0 | معنی موجودی آزاد/رزروشده/QA hold/منفی و مرجع وضعیت فیزیکی | انبار + QA | OPEN |
| DEC-016 | P0 | مدت اعتبار Snapshot راهکاران و سیاست reimport/تطبیق | انبار + IT | OPEN |
| DEC-017 | P0 | جدول تبدیل واحدها فوت/متر/رول/جفت/عدد با owner | انبار + مهندسی | OPEN |
| DEC-033 | P1 | نحوه ثبت تأمین ساخت ابزار جدا از خرید ماده | تأمین + مهندسی | PROPOSED |
| DEC-034 | P1 | دو شیفت چرخشی قابل نگاشت به ۱۰/۱۲ نفر؛ وضعیت واقعی و زمان شیفت | تولید + HR | PROVISIONAL |
| DEC-084 | P0 | ماتریس مجوز فاز ۵ نسخه 5.0 (نقش‌های planning_manager، maintenance_officer، line_supervisor) — N5-1 | کارفرما | PROVISIONAL |
| DEC-085 | P0 | قانون تعهد قطعی: فقط اجرای تأییدشده COMMIT_CANDIDATE/REPAIR با وضعیت OPTIMAL یا FEASIBLE و بدون داده نامصوب — N5-2 | کارفرما | PROVISIONAL |
| DEC-086 | P0 | فهرست نفرات برنامه‌ریزی (roster) پیش از ماژول منابع انسانی با حداقل داده شخصی — N5-3 | کارفرما | PROVISIONAL |
| DEC-087 | P1 | ثبت ماشین‌ها و توقف/خرابی توسط مسئول نت (بخش فاز ۵ صفحه ۵۱) — N5-4 | کارفرما | PROVISIONAL |
| DEC-088 | P1 | قواعد حل‌کننده: هدف ترتیبی، حد زمان، افق انجماد با پارامترهای مصوب مالک — N5-5 | کارفرما | PROVISIONAL |
| DEC-089 | P0 | مصرف پیش‌بینی توسط سفارش: همان نسخه برنامه، همان دوره، همان محصول — N5-6 | کارفرما | PROVISIONAL |
| DEC-090 | P1 | دوره‌های برنامه (فصل/ماه/هفته با تاریخ شروع و پایان صریح) و تأیید برنامه — N5-7 | کارفرما | PROVISIONAL |
| DEC-091 | P1 | تأیید انتقال منابع بین خطوط توسط مدیر برنامه‌ریزی (غیر از پیشنهاددهنده، با MFA) — N5-8 | کارفرما | PROVISIONAL |
| DEC-092 | P2 | تقسیم سریال بین خطوط موازی در فاز ۵ نیست (فاز ۷) — N5-9 | کارفرما | PROVISIONAL |
| DEC-093 | P1 | لغو سفارش/خط آزادشده تا فاز ۷ مسدود می‌ماند — N5-10 | کارفرما | PROVISIONAL |

## گراف وابستگی فازها

```mermaid
flowchart LR
  P00["00 · تثبیت قراردادهای مبنا و راه‌اندازی مخزن امن<br/>2w · پذیرفته‌شده"]:::ok
  P01["01 · هسته سازمانی، امنیت، اسناد و گردش کار<br/>3w · پذیرفته‌شده"]:::ok
  P02["02 · مشتری، محصول، استایل، ثبت سفارش و سریال<br/>3w · پذیرفته‌شده"]:::ok
  P03["03 · تیغه، کلیشه، مقر، لیویس و بسته فنی<br/>4w · پذیرفته‌شده"]:::ok
  P04["04 · ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان<br/>4w · پذیرفته‌شده"]:::ok
  P05["05 · تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی<br/>4w · فعال"]:::act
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
| PHASE_04 | ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان | 02, 03 | پذیرفته‌شده | 8/8 | 4 | ۱۴۰۵/۰۹/۲۶ | ۱۴۰۵/۰۹/۲۷ |
| PHASE_05 | تقاضا، تعهد، سناریوی ظرفیت و زمان‌بندی | 02, 04 | فعال | 1/8 | 4 | ۱۴۰۵/۰۹/۲۸ | ۱۴۰۵/۱۰/۰۸ |
| PHASE_06 | انبار مواد، راهکاران، تفکیک و GAP | 01, 02, 04 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۰۹/۲۸ | ۱۴۰۵/۱۰/۰۹ |
| PHASE_07 | برش، خطوط، بچ، اپراتور و توقف‌ها | 03, 04, 05, 06 | شروع‌نشده | 0/8 | 5 | ۱۴۰۵/۱۰/۰۹ | ۱۴۰۵/۱۰/۲۳ |
| PHASE_08 | کیفیت مواد و محصول، گرید و بازکاری | 04, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۰/۲۳ | ۱۴۰۵/۱۱/۰۱ |
| PHASE_09 | انبار محصول، ارسال جزئی و بستن سریال | 02, 07, 08 | شروع‌نشده | 0/8 | 2 | ۱۴۰۵/۱۱/۰۱ | ۱۴۰۵/۱۱/۰۷ |
| PHASE_10 | بهای تمام‌شده، منابع انسانی و داشبورد | 04, 05, 07, 09 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۰۷ | ۱۴۰۵/۱۱/۱۵ |
| PHASE_11 | دستیار AI، قوانین پویا و مانیتورینگ | 01, 02, 06, 07 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۰/۲۳ | ۱۴۰۵/۱۱/۰۱ |
| PHASE_12 | مهاجرت و آزمون سرتاسری روی داده امن | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11 | شروع‌نشده | 0/8 | 3 | ۱۴۰۵/۱۱/۱۵ | ۱۴۰۵/۱۱/۲۳ |
| PHASE_13 | پایلوت عملیاتی کنترل‌شده و بازخورد | 12 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۱/۲۳ | ۱۴۰۵/۱۲/۰۴ |
| PHASE_14 | بهره‌برداری کنترل‌شده و پشتیبانی | 13 | شروع‌نشده | 0/8 | 4 | ۱۴۰۵/۱۲/۰۴ | ۱۴۰۵/۱۲/۱۵ |

## آخرین رویدادها

- `2026-12-19T13:42:44+00:00` decision id=DEC-012 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (b) (SWU not fixed to a value; 60 person-minutes stays a proposal until the production manager confirms). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-034 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-014 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-013 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-093 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-092 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-091 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-090 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-089 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-088 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-087 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-086 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:44+00:00` decision id=DEC-085 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T13:42:43+00:00` decision id=DEC-084 status=PROVISIONAL by=PROVISIONAL (DEC-068 default) note=option (a). Card asked 2026-12-19 11:38 UTC, unanswered 2h; recommendation applied 13:42 UTC; packet control/decisions/DEC-084_PHASE05_PACKET.md; a later employer answer wins
- `2026-12-19T11:38:44+00:00` decision_added id=DEC-093 status=OPEN
