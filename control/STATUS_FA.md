# وضعیت پروژه عالیخان — ۱۲ آذر ۱۴۰۵

> تاریخ‌ها برآورد برنامه‌ریزی‌اند، نه تعهد. با هر گام قبول‌شده، ضریب سرعت واقعی جایگزین فرض می‌شود.

## خلاصه

- **فاز فعال:** PHASE_03 تیغه، کلیشه، مقر، لیویس و بسته فنی (فعال)
- **گام جاری:** 03.1 Discovery & Contract (در صف)
- **پیشرفت:** 24/120 گام قبول‌شده
- **آماده تست شما:** 0 مورد
- **تصمیم P0 باز (کل پروژه):** 15
- **شروع پایلوت (PHASE_13):** خوش‌بینانه ۲۴ بهمن ۱۴۰۵ · مبنا **۲۵ اسفند ۱۴۰۵** · بدبینانه ۱۸ اردیبهشت ۱۴۰۶
- **مسیر بحرانی:** 00 → 01 → 02 → 03 → 04 → 05 → 07 → 08 → 09 → 10 → 12 → 13 — تا شروع پایلوت 36 هفته برآوردی

## آماده تست

هنوز چیزی برای تست عملیاتی آماده نیست.

## منتظر تصمیم شما (افق فعلی)

| شناسه | اولویت | موضوع | مالک | وضعیت |
|---|---|---|---|---|
| DEC-007 | P0 | قرارداد دقیق محل و شیوه درج کاندیدای تیغه در Tracker | مهندسی + برنامه‌ریزی | OPEN |
| DEC-008 | P0 | ستون‌ها و شرایط تخصیص کد ۱۴رقمی تیغه و شرح راهکاران در Tracker | مهندسی + مالک راهکاران | OPEN |
| DEC-009 | P1 | بررسی کدهای تکراری کلیشه با ابعاد/شرح متعارض | مهندسی | OPEN |
| DEC-029 | P1 | معیار انتخاب Revision DXF به جای newest file modified | مهندسی | PROPOSED |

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
| PHASE_03 | تیغه، کلیشه، مقر، لیویس و بسته فنی | 01, 02 | فعال | 0/8 | 4 | ۱۴۰۵/۰۹/۱۲ | ۱۴۰۵/۰۹/۲۷ |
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

- `2026-12-03T01:47:26+00:00` phase_started phase=PHASE_03 by=بسام ربیهاوی
- `2026-12-03T01:24:25+00:00` gate phase=PHASE_02 verdict=ACCEPTED by=بسام ربیهاوی note=UAT T-004 قبول؛ چک‌لیست امنیتی با شرط؛ اصلاحیه‌های DEC-059/032/005 و تطابق ۹۵٪ (DEC-061) اعمال شد؛ مرز برگشت پذیرفته؛ کارت باز صفحه ۳۳ در ابتدای فاز ۳
- `2026-11-19T04:20:40+00:00` decision id=DEC-059 status=APPROVED by=بسام ربیهاوی note=Display definitions 2026-11-19 (REV-0299): page-4 KPI active orders = CONFIRMED/RELEASED_TO_PLAN/ON_HOLD/PARTIAL_FULFILLED (confirmed); page-33 KPI open change requests = SUBMITTED + APPROVED-not-applied, DRAFT excluded (shown separately)
- `2026-11-19T01:41:23+00:00` step phase=PHASE_02 step=02.8 state=PASS note=Gate follow-up rework PASS (advisory); REV-0296 redacted; REV-0300 -> UIP-004
- `2026-11-19T01:41:23+00:00` gate_pending phase=PHASE_02
- `2026-11-19T01:32:07+00:00` step phase=PHASE_02 step=02.8 state=IN_REVIEW note=Gate follow-up rework REV-0290..0295 commit=87e96f3
- `2026-11-18T17:50:25+00:00` decision id=DEC-061 status=APPROVED by=بسام ربیهاوی note=Amendment 2026-11-18: (1) pages without a tablet mockup (1, 2) are measured at 768 against the catalogue's shared shell for shell regions; (2) required sections absent from the mockup are allowed only below the mockup content (or in a separate tab/dialog); the fidelity test penalises extra sections placed above or between mockup regions
- `2026-11-18T14:19:46+00:00` decision id=DEC-005 status=APPROVED by=بسام ربیهاوی note=Amendment 2026-11-18 (REV-0293, option A): a style can be activated and a product code issued only while its product is ACTIVE
- `2026-11-17T17:42:47+00:00` decision id=DEC-061 status=APPROVED by=بسام ربیهاوی note=UI fidelity: every built page must match its design-catalogue mockup at >=95% (orchestrator's fidelity test, 4 widths) before acceptance; each phase's mockups reviewed/approved by the employer before the phase starts; mockup layout frame built from the start, only polish at the end; PHASE_02 pages 1,2,4,29,33 brought to >=95% before the PHASE_02 Gate
- `2026-11-17T17:42:47+00:00` decision_added id=DEC-061 status=OPEN
- `2026-11-17T17:32:07+00:00` step phase=PHASE_02 step=02.8 state=IN_PROGRESS
- `2026-11-17T17:32:07+00:00` step phase=PHASE_02 step=02.8 state=REWORK note=Gate follow-up: REV-0290..0294 (reports/phase-02/step-8/GATE_FOLLOWUP_REVS.md)
- `2026-11-17T17:30:47+00:00` decision id=DEC-005 status=APPROVED by=بسام ربیهاوی note=Amendment 2026-11-17 (Gate PHASE_02 item g): a DISMISSED disputed legacy value also carries over to later Planning imports and is not raised again (overrides the 02.8 re-raise interpretation)
- `2026-11-17T17:28:48+00:00` decision id=DEC-032 status=APPROVED by=بسام ربیهاوی note=Amendment 2026-11-17 (REV-0254): the approval inbox and page 33 show the requester's display name (internal user display name only) next to the short id
- `2026-11-17T17:27:48+00:00` decision id=DEC-059 status=APPROVED by=بسام ربیهاوی note=Amendment 2026-11-17 (REV-0203): at most one open (SUBMITTED/APPROVED) change request per order; an unanswered SUBMITTED/APPROVED change request expires after 30 days
