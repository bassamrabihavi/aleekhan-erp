# دفتر تصمیم‌ها

| تاریخ | شناسه | متن تصمیم | تصمیم‌گیرنده |
|---|---|---|---|
| 2026-11-03 | DEC-044 | گزینه B: بازگردانی یک‌باره بایت‌های CRLF برای ۱۳ CSV در handoff/؛ هش PACKAGE_MANIFEST.json نقص شناخته‌شده بسته | کارفرما |
| 2026-11-03 | DEC-045 | گزینه A: CI روی GitHub-hosted Actions فقط با داده ساختگی و بدون راز؛ اولین تمرین بازیابی Gate-0 روی محیط محلی؛ با آماده شدن سرور داخلی شرکت به runner خودمیزبان و تمرین روی staging منتقل شود | کارفرما |
| 2026-11-04 | DEC-046 | مخزن GitHub عمومی بماند (اصلاح نمایانی DEC-041؛ پاسخ REV-0701). همچنان هیچ داده خصوصی، رمز یا داده مشتری در مخزن؛ اسکن راز در CI گیت است | کارفرما |
| 2026-11-04 | DEC-047 | Gate-0: پذیرش حالت همه‌چیز بسته (deny-all)؛ تأیید ماتریس نقش‌ها و DEC-032 به گام ۰۱.۱ منتقل شد | بسام ربیهاوی (کارفرما) |

## 2026-11-04 — DEC-048 APPROVED
- **Decision:** جزئیات درخت سازمانی (ادامه DEC-043). پاسخ کارفرما ۲۰۲۶-۱۱-۰۴: (۴) مسیر تأیید ترکیبی (گزینه C)، ولی در فاز ۱ همه گردش‌ها فقط نقش + دامنه واحد (A)؛ هر ماژول مسیرش را در فاز خودش تصویب می‌کند. (۱) سطوح ثابت قابل افزایش توسط ادمین: COMPANY, DEPARTMENT, SECTION, LINE، حداکثر ۶ سطح. (۲) یک سمت اصلی + ACTING با تاریخ پایان؛ بدون سمت اضافی در فاز ۱. (۳) reports-to بین سمت‌ها. (۵) ویرایش فقط کارفرما/ادمین در فاز ۱. (۶) نام واحد/سمت/فرد برای همه کاربران داخلی؛ بدون اطلاعات تماس. (۷) تاریخچه با تاریخ اثر.
- **Decided by:** بسام ربیهاوی (کارفرما)
- **Unblocks:** createOrgUnit / createPosition / createPositionAssignment (01.4); Approval.route stays role+scope only in PHASE_01.

## 2026-11-04 — DEC-049 APPROVED
- **Decision:** تصویب ماتریس دسترسی فاز ۱ (`docs/security/PERMISSION_MATRIX_DRAFT.md`). matrix v0.1 approved (2026-11-04). پاسخ‌ها: (۱) هر ۱۱ نقش ساخته شوند. (۲) it_ops هم قفل کاربر را باز کند (با MFA و Audit؛ بدون تغییر رمز). (۴) کارفرما در شروع فقط owner_admin دارد؛ نقش‌های کسب‌وکار بعداً و صریح با علامت خودانتسابی. (۵) MFA تازه برای همه ردیف‌های MFA حتی داخل شبکه کارخانه. (۳) سطح دیدن اسناد جدا پرسیده نشد: پیش‌فرض v0.1 (EMP: S1، MGR/MGT: S1–S2) اجرا می‌شود و کارفرما می‌تواند تغییر دهد.
- **Decided by:** بسام ربیهاوی (کارفرما)
- **Unblocks:** activateRole / createRoleAssignment (01.4). Matrix doc to be promoted to APPROVED v1.0 in 01.2.

## 2026-11-04 — DEC-050 APPROVED
- **Decision:** روش ورود دومرحله‌ای. پاسخ کارفرما ۲۰۲۶-۱۱-۰۴: عامل دوم = TOTP (برنامه کد روی گوشی، مثل Google/Microsoft Authenticator)؛ کلید سخت‌افزاری/passkey بعداً اختیاری. بازیابی = ۱۰ کد بازیابی یک‌بارمصرف + بازنشانی توسط ادمین با دلیل، MFA ادمین و Audit (R1+R2)؛ بازیابی مالک طبق DEC-054. پنجره step-up در DEC-051.
- **Decided by:** بسام ربیهاوی (کارفرما)
- **Unblocks:** MFA enrolment/verify and resetUserMfa (01.3/01.4).

## 2026-11-04 — DEC-051 APPROVED
- **Decision:** سیاست رمز، قفل و جلسه. پاسخ کارفرما ۲۰۲۶-۱۱-۰۴: (۱) رمز به روش سنتی (گزینه B): حداقل ۸ نویسه + ترکیب اجباری (حرف بزرگ، عدد، نماد) + تعویض هر ۹۰ روز. (۲) رمز اولیه یک‌بارمصرف ساخته ادمین، اعتبار ۷۲ ساعت، تعویض اجباری در اولین ورود. (۳) قفل L1: ۵ ورود ناموفق در ۱۵ دقیقه → قفل خودکار ۱۵ دقیقه + اعلان در صفحه ۳۶/۴۶. (۴) جلسه S2 برای کاربران عادی (بی‌کاری ۲ ساعت، حداکثر ۱۲ ساعت) و S3 برای اپراتورها (بی‌کاری ۸ ساعت، فقط شبکه داخلی). (۵) حداکثر ۳ جلسه همزمان. (۶) پنجره step-up ۱۵ دقیقه.
- **Decided by:** بسام ربیهاوی (کارفرما)
- **Unblocks:** createUser / resetUserPassword / session policy (01.3/01.4).

## 2026-11-04 — DEC-052 APPROVED
- **Decision:** شبکه داخل کارخانه و مدل حساب اپراتور. پاسخ کارفرما ۲۰۲۶-۱۱-۰۴: شبکه N-A: فهرست صریح CIDR فقط در تنظیمات سرور (نه Git)، IP فقط از پراکسی معتمد؛ نامعلوم = بیرون؛ VPN = بیرون (MFA لازم). حساب اپراتور O-A: حساب شخصی هر اپراتور، فقط از شبکه داخلی؛ حساب ایستگاه + کارت/PIN در فاز ۷ با DEC-018 بررسی می‌شود.
- **Decided by:** بسام ربیهاوی (کارفرما)
- **Note:** IT must supply the factory CIDR list at deployment (server config only).

## 2026-11-04 — DEC-053 APPROVED
- **Decision:** بارگذاری فایل و قرنطینه (SEC-03). پاسخ کارفرما ۲۰۲۶-۱۱-۰۴: ضدبدافزار AV-A = ClamAV در کانتینر ایزوله روی همان سرور (بدون ارسال فایل به بیرون) + فهرست سفید نوع + بررسی magic bytes + سقف حجم. انواع مجاز: PDF، PNG، JPG، DXF، XLSX بدون ماکرو؛ XLSM/DOCM/EXE/اسکریپت هرگز. حداکثر ۲۵ مگابایت (تغییر برای DXF با تصمیم تازه). ذخیره ST-A: پوشه رمزگذاری‌شده روی سرور داخلی. فایل ردشده ۳۰ روز قرنطینه سپس حذف بایت‌ها (متادیتا و هش می‌ماند). هیچ فایل در مرورگر نمایش/اجرا نمی‌شود؛ فقط دانلود.
- **Decided by:** بسام ربیهاوی (کارفرما)

## 2026-11-04 — DEC-054 APPROVED
- **Decision:** دسترسی اضطراری و بازیابی ادمین تنها. پاسخ کارفرما ۲۰۲۶-۱۱-۰۴: C از ابتدا (دستور بازیابی روی کنسول سرور با دسترسی فیزیکی/SSH، بازنشانی رمز/MFA مالک با Audit) + A پیش از Production (حساب اضطراری مهروموم در گاوصندوق، هشدار فوری و Audit ویژه، جلسه ۲ ساعته، تعویض رمز پس از هر استفاده). B (ادمین دوم) فعلاً نه.
- **Decided by:** بسام ربیهاوی (کارفرما)

## 2026-11-04 — DEC-032 APPROVED
- **Decision:** الگوی maker-checker و نگهداری Audit. پاسخ کارفرما ۲۰۲۶-۱۱-۰۴: بخش ۱ = B (متوسط): maker≠checker برای approveDocumentRevision، publishParameterValue پارامترهای BUSINESS_RULE، و createRoleAssignment نقش‌های دارای حق تأیید کسب‌وکار؛ تا تعریف نفر دوم این موارد «در انتظار» می‌مانند. بن‌بست یک‌نفره = D1 (هرگز خودتأیید؛ تأیید اضطراری فقط با تصمیم بعدی). انقضای درخواست تأیید ۳۰ روز. بخش ۲ = R-A: Audit کسب‌وکار و دسترسی هرگز حذف نشود (بایگانی سالانه)؛ رخدادهای ورود ۲ سال؛ مدت الزام قانونی را مشاور حقوقی/مالی تأیید کند.
- **Decided by:** بسام ربیهاوی (کارفرما)

## 2026-11-05 — Employer answers to 01.2 open questions (detail of DEC-051/053/048/032; REV-0110)
- **Q-0101 (DEC-051):** on the 4th concurrent login the oldest session is ended automatically (audited).
- **Q-0102 (DEC-051):** operator absolute session limit 12 h.
- **Q-0103 (DEC-032):** OWNER_POLICY parameters are changed by the owner alone (owner_admin), no second person; MFA step-up + reason + audit.
- **Q-0104 (DEC-053):** 25 MB = 26,214,400 bytes.
- **Q-0105 (DEC-051):** password reuse check refuses the last 5 passwords.
- **Q-0106 (DEC-048):** a position may have several PRIMARY holders up to a per-position capacity (default 1).
- **Back-dating (DEC-048):** org-tree changes take effect only from now on; no past effective dates.
- **Decided by:** بسام ربیهاوی (کارفرما), in the Claude Code session.
- **2026-11-05 (REV-0109 follow-up, DEC-048):** no back-dating applies to person-to-position assignments too (valid_from and valid_to only from now on). Unit-head positions always have exactly one PRIMARY holder; a stand-in is recorded as ACTING. Decided by بسام ربیهاوی (کارفرما).

## 2026-11-05 — DEC-055 APPROVED: first holder of a business-approval role (REV-0116)
- **Decision:** option B. The owner (owner_admin) may approve, inside the system, his own request for the **first** holder of each business-approval role, once per role: only while that role has no ACTIVE holder, with a fresh MFA step-up, a mandatory reason, and a special audit flag (`bootstrap_self_approval`). From the second holder on, DEC-032 maker-checker applies unchanged.
- **Decided by:** بسام ربیهاوی (کارفرما), in the Claude Code session.
- **2026-11-05 (REV-0111 follow-up, DEC-049 operator cell):** an operator sees only the current APPROVED revision of a document linked to one of their open tasks. If a task is pinned to a revision and a newer revision is approved, the operator sees no revision until the task is re-linked (prevents building from a stale drawing). Decided by بسام ربیهاوی (کارفرما).

## 2026-11-06 — DEC-056 APPROVED: owner approval rights (permission matrix v1.1; amends DEC-003 for the owner)
- **Decision:** the owner role (`owner_admin`) reads **all** approval requests and holds the business **decide** right directly, without assigning himself a separate approver role. Every decision by the owner is audited with his role.
- **Unchanged:** nobody decides their own request (DEC-032 maker ≠ checker), except the one-time bootstrap approval of DEC-055. Other technical roles (IT, auditor) still hold no business approval.
- **Implementation:** permission matrix v1.1, a seed migration, and the DB guard "TECHNICAL role holds no business-approval permission" gets an explicit owner_admin exception. Scheduled with step 01.5.
- **Decided by:** بسام ربیهاوی (کارفرما), in the Claude Code session, as the answer to the 01.4 review question.
- **2026-11-10 (DEC-056 follow-up):** an in-app grant of `owner_admin` to another person needs a second approver (DEC-032); the console bootstrap of the owner stays exempt. Decided by بسام ربیهاوی (کارفرما).
- **2026-11-10 (DEC-056 extension, REV-0125; matrix v1.2):** the owner (`owner_admin`) also decides document revisions (approve/reject) and BUSINESS_RULE parameter publish requests directly. Maker ≠ checker unchanged: never his own request/proposal (except DEC-055). Decided by بسام ربیهاوی (کارفرما).
- **2026-11-10 (DEC-056 extension 2; matrix v1.3, scheduled in 01.7):** the owner (`owner_admin`) also reads all documents and downloads them (download only CLEAN files, audited), so he can open a file before deciding. Decided by بسام ربیهاوی (کارفرما), answer to the 01.6 question.
- **2026-11-10 (failed-event handling, REV-0133):** IT (`it_ops`) may also **replay** a dead-lettered event; **discard** stays owner-only (`owner_admin`, reason required). Both audited. Decided by بسام ربیهاوی (کارفرما), answer to the 01.7 question.

## 2026-11-11 — PHASE_01 Gate items (employer, Claude Code session)
- **UAT T-003 PASS:** the employer ran steps 1–5 in the browser. The orchestrator verified the rest on the UAT DB, and E2E passed 22.
- **Security checklist PHASE_01:** accept with conditions. Items 1.10, 2.6, 2.7, 3.4, 3.11 and 4.8 close before the production server and the pilot.
- **Technical defaults confirmed:**
  - login rate limit 20/min per IP and 10/min per username;
  - upload limit 25 MB;
  - housekeeping overdue alert after 26 h;
  - orphan-file grace 24 h;
  - notification retention 180 days.

  They stay changeable later. Decided by بسام ربیهاوی (کارفرما).
- **Scope splits confirmed:** as proposed in 01.1 and built:
  - C-33: page 42 has parameters and DRAFT dynamic fields; the rest is in PHASE_11.
  - C-34: page 36 has health, jobs and event delivery; the monitoring dashboards are in PHASE_11.
  - C-46: document check-out is in PHASE_12.

  Decided by بسام ربیهاوی (کارفرما).
- **Rollback boundary acknowledged:** once job runs exist, reversing 0011 is refused by design, and the way back is restore from backup (`docs/ops/ROLLBACK.md` §3a; drill PASS). Acknowledged by بسام ربیهاوی (کارفرما).

## 2026-11-11 — DEC-060 APPROVED: real customer data in handoff/ (public repo)
- **Facts:** the names in the handoff catalogue files are **real**. They are customer and brand names, a customer representative's name, a Rahkaran project code and an internal network path.
- **Decision:** option X-B + X-D.
  - The repo `bassamrabihavi/aleekhan-erp` becomes **private**. This amends DEC-046.
  - A one-time exception allows editing `handoff/`, like DEC-044. The values are replaced with a "redacted" label, and the changed hashes are recorded as a registered exception in `verify_handoff`.
  - Git history is **not** rewritten (no X-C).
- **Decided by:** بسام ربیهاوی (کارفرما).
- **2026-11-11 (DEC-060 amended, X-D only):** the permission system blocked the edit to `handoff/`. A read-only dry run then showed a much wider scope: 108 text values in 10 files, the concept images, about 140 preview images, a file name, and other brand names. So the employer chose **X-D only**:
  - The repo is made private.
  - `handoff/` stays untouched, so no exception is opened.
  - Rule R-38 stays in force: no new document, test, fixture or image may repeat these values.

  The X-B redaction is withdrawn. Decided by بسام ربیهاوی (کارفرما).

## 2026-11-11 — DEC-006 (serial), answers 1/2/4/5 — format still open
- **Namespace:** S-A, one counter for the whole factory.
- **Timing:** L-A. Every line gets its serial when the order is confirmed, in the same transaction. No confirmed line is ever without a serial.
- **Gaps:** **G-B, gapless.** The employer chose this over the recommended G-A. Allocation takes a row lock on the counter inside the confirm transaction, so a failed confirm does not consume a number. This trades throughput under high concurrency for no gaps. The ID-02 race test must prove both: no duplicates and no gaps.
- **Legacy:** P-A. Numbering continues after the largest legacy serial (Planning, paper, Rahkaran), plus a safety margin. The largest value comes from the Planning extraction.
- **Still open:** question 3, the format (prefix, length, leading zeros, check digit). It is to be read from the Planning workbook, with synthetic examples only. DEC-006 stays open until then.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-006 APPROVED (serial format closed)
- **Evidence:** read-only, in-memory profile of `NOrder!B` in the Planning workbook (intake sha `113f5400…`, see `control/SOURCE_INTAKE.csv`). Only aggregates were taken. No serial value is stored in the repo.
  - 3,779 of the 3,920 entries are plain integers. They have no prefix and no leading zeros.
  - The recent entries are consecutive 5-digit numbers, and the largest legacy serial is below 63000. The column holds values entered by hand, with no formulas.
  - 141 legacy entries have other shapes: an `S` prefix (40), a `-digit` suffix (85), a `-P` suffix (13), a `-N` suffix (2) and a `BG` prefix (1). In addition, 2 values are duplicated.
- **Format (Q3):** a plain integer, with no prefix, no fixed length, no leading zeros and no check digit. It is stored as text (`varchar(32)`) so that legacy variants can be imported.
- **Start (P-A):** the first serial issued by the system is **63001**. The gap above the legacy maximum is the safety margin. The condition is that no paper or Rahkaran serial is 63000 or above; the import must verify this.
- **Legacy variants:** they are imported as **history only** and kept as text, exactly as they are. The new system never generates them. If a special kind is needed later, it gets its own decision. The 2 legacy duplicates are flagged at import and are not merged silently.
- **Combined with the 2026-11-11 answers:** S-A + L-A + G-B (gapless, counter row lock) + P-A.
- **Q6 (who allocates):** decided in DEC-057.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-037 amendment (Planning baseline)
- **Decision:** the Planning workbook in `ALEEKHAN_PRIVATE_DIR` is the golden baseline. It has intake sha `113f5400…` and file mtime 2026-11-11.
- **Supersedes:** the 2026-11-03 copy, which is now history.
- **Scope:** golden tests and the DEC-005 extraction are locked to this hash.
- **Resolves:** C-22 / C-74 for Planning (hash recorded in `control/SOURCE_INTAKE.csv`).
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-060 amended again: repo stays public (X-A)
- **Decision:** the employer does **not** want the repo made private. It stays public so that it can be used without passwords or logins. This withdraws X-D and **reaffirms DEC-046 (public repo)**.
- **Accepted consequence:** the real names already present in the `handoff/` catalogue files stay publicly visible. The employer knows that these values are real (DEC-060, 2026-11-11). `handoff/` stays untouched.
- **Still in force:**
  - R-38: no new document, test, fixture, image, log or message may repeat these values.
  - DEC-005 / DEC-028 / DEC-046: real Planning values, codes, serials and customer names never enter Git. They stay only in `F:/aleekhan/private-extract` (outside the repo) and in the server DB.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-005 APPROVED (14-digit product code rule)
- **Evidence:** `docs/discovery/PLANNING_EXTRACTION_SUMMARY.md` (aggregates only). Real cases and cell addresses are only in the private report outside the repo.
- **Rule:** `02` (nature = product) + product-type code (2) + category code (2) + product number (4) + style number (4).
  - **New product number:** the largest number of the same product type + 1.
  - **Belt:** the product number is the buckle-type code (2) followed by the belt width (2).
  - **New style:** numbered sequentially from 0001 for each product within each category.
  - Codes are always 14-character strings.
- **Q-B:** **B1**. The system builds and reserves the code (`RESERVED / ERP_PENDING`). The item is created by hand in Rahkaran, and the code becomes `ERP_MATCHED` when the Rahkaran import shows it. Nothing is written to Rahkaran.
- **Q-C:** "family" means the **product type**. All 5 types have more than 20 real cases. Belt is tested on its own because of its special product-number rule.
- **Q-D:** the 634 legacy rows whose code is not 14 digits are imported as history and flagged `DISPUTED`. They are never corrected automatically, and planning decides each one.
- **Q-A (confirmer):** the employer approves the rule and the golden cases **himself**. This replaces the recommended planning + commercial maker-checker for the rule.
- **Technical note C-77:** the code preview in `Order form` and `NOrder!FY` look up the category code from different `Sorce` columns. Golden tests must assert that both give the same code.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-057 APPROVED (PHASE_02 permission matrix, M-A)
- **Roles:** five new BUSINESS roles, `commercial_officer`, `commercial_manager`, `planning_officer`, `product_data_steward` and `code_rule_approver`, with the permission table of `DEC-057_PACKET.md` as written.
- **Fresh MFA:** required for 4 actions: `identity.product_code.issue`, `identity.code_rule.approve`, `commercial.order.confirm` and `commercial.change.decide`.
- **Order confirm:** `commercial.order.confirm` goes to **`planning_officer`**, and the serials are allocated in the same transaction (DEC-006 L-A). This answers DEC-006 Q6.
- **Customer scope:** all customers for all the roles above. There is no per-officer customer assignment; every read and change is audited.
- **Owner:** `owner_admin` may decide directly on code-rule approval, order confirm and change-request decisions (an extension of DEC-056). **Self-approval stays forbidden:** the owner never approves his own request.
- **Unchanged:**
  - `management_viewer` is read-only.
  - `employee` has no PHASE_02 access.
  - Technical roles get no business approvals (DEC-003).
- **Implementation:** matrix v2.0 is a seed migration in 02.2.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-059 APPROVED (change after confirmation, cancel, hold)
- **Base rule:** a confirmed order is never edited directly.
  - Every change is a change request (CR).
  - Applying an approved CR creates a new order version and a new serial snapshot. Earlier versions are never modified.
- **Page 33 split (C-61):**
  - PHASE_02 covers commercial order changes: lines, serials and snapshots.
  - ECR/ECO belongs to PHASE_03 and PHASE_04.
  - Effects on material, WIP, capacity and cost come in PHASE_05 and later.
- **Change types:** quantity, due date, add line, cancel line, cancel whole order, hold and resume.
  - **After the order is released to planning:** only due date and hold/resume are allowed.
  - **Line cancel after release:** the employer also accepted it in the change-type answer. It is **blocked by C-A below** until PHASE_05, and the more specific cancel answer prevails.
- **Cancel (C-A):** a confirmed order or line may be cancelled only before release to planning.
  - After release, cancel is blocked until PHASE_05, where material and WIP disposition arrive.
  - The serial of a cancelled line becomes `CANCELLED` and its number is never reused.
- **Quantity increase:** the line keeps the same serial; only a new order version is created. No threshold exists. If the employer later wants one, he sets it; the system never guesses a number.
- **Hold:** a single `ON_HOLD` state. Resume returns the order to its previous state.
- **Approval:**
  - `commercial_manager` decides every CR and `planning_officer` applies it.
  - A **due-date change** also needs **planning approval**: a second approval by `planning_officer`, in addition to `commercial_manager`. This replaces the recommended "notify planning".
  - The owner may decide directly, but never on his own request (DEC-057).
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-058 APPROVED (customer and order master data)
- **Brand:** B-A. Brand is a separate table under the customer (one customer, many brands). The brand on an order is optional.
- **Customer representative:** the employer chose to **record the name** (overriding the recommendation "do not record").
  - **Name only.** No phone, email or other contact details are stored (DEC-028 is still in force for contact data).
  - The field is classified as personal data (`PII`) and every read and change is audited.
  - It is visible only with `identity.customer.read`; `management_viewer` sees it masked.
  - It never appears in exports, logs, tests or fixtures; tests use synthetic names only.
- **Customer PO number:** there is no uniqueness constraint. A duplicate within the same customer gives a warning, and the user must acknowledge it.
- **External references:** Rahkaran project code, contract number, customer style code and customer serial. Each one has a system and a type, and none is ever used as our serial. `product_data_steward` may add new reference types.
- **Units:** shoe = pair (جفت). Bag, belt, pocket item (جیبی), accessory and set = piece (عدد); a set counts as one piece. The six product types come from the Planning `Sorce` sheet.
- **Order types:** the four Planning types: پیش تولید، سری تولید، نمونه‌سازی، تولید آزمایشی. The page 29 concept labels are not used.
- **Q7 (required grade on the order):** not asked. The packet default applies, so the grade is free text only, with no comparison, until DEC-019 (PHASE_08). The employer can change this.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-12 — DEC-057 amendment (owner read) and DEC-059 amendment (due-date approver, cancel from hold)
Raised by the 02.2 implementation and review (REV-0222); asked with AskUserQuestion; employer chose the recommended option each time.
- **DEC-057, owner read:** `owner_admin` gets every PHASE_02 `identity.*`/`commercial.*` **read** permission. This is the same fix v1.3 made for documents. The no-self-approval rule is unchanged.
- **DEC-059, due-date planning approval:**
  - The approval is given by `planning_officer`.
  - The approver must be a **different person** from the requester and from the commercial manager who decided the request. This is enforced in the DB and the engine.
  - A matrix permission for this approval is added (commercial.change_request.planning_approve, final name set in 02.3).
- **DEC-059, cancel from hold:** an order or line that is ON_HOLD may be **cancelled directly** when its stored previous state is before release. After release, cancel stays blocked (C-A).
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-13 — DEC-005 amendment: style number 0000
Found by the 02.3 golden run on the Planning baseline (aggregates only): 14 real 14-digit codes, all of product type code 02, have style segment 0000. Asked with AskUserQuestion; the employer chose the recommended option.
- **Legacy only:** existing codes with style 0000 are accepted as history at import, and may be registered or matched like any other legacy code.
- **Never issued:** the system never generates style 0000; new styles always start at 0001.
- **Golden tests:** these cases are marked legacy-only. They must parse exactly, and the build path must refuse them.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-14 — PHASE_02 engine rules (02.3 review REV-0232 + implementer open items)
Asked with AskUserQuestion, in Persian.
- **Number format (DEC-058 amendment):** the employer chose **with the year**: `SO-1405-000001`, and likewise `CU-` for customers and `CR-` for change requests.
  - The year is the Jalali year of creation, in Asia/Tehran time.
  - Numbering restarts at 1 every year.
  - Numbers are unique and race-safe; gaps are allowed.
  - This replaces the PROPOSED plain format of 02.3.
- **Held order (DEC-059 amendment):** recommended option. While ON_HOLD, only resume or cancel is allowed, and cancel only before release. Quantity, due-date and add-line changes are refused.
- **Style number collision (DEC-005 amendment, REV-0232):** recommended option.
  - If count + 1 is already used, the system takes the **first free number after it**.
  - It records an audit reason. A duplicate code is never created.
  - This replaces the STYLE_NO_COLLISION refusal.
- **Planning reject (DEC-059 amendment):** recommended option. Planning may approve **or reject** a due-date change.
  - A rejection needs a reason.
  - The change request is closed as REJECTED and the old due date stays.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-14 — DEC-005 / DEC-006 follow-ups (02.4 review REV-0241, open item allocateSerial)
Asked with AskUserQuestion, in Persian. The first question was unclear and was asked again with a synthetic example.
- **Legacy belt rows whose order "buckle type" differs from the product number (15 rows):** the **14-digit code is authoritative**. The rows are accepted at import without review, and the order's buckle-type column is kept only as a note.
  - Golden evidence for belts uses only rows where the order's buckle agrees with the code.
- **Belt width:** for a new belt product, the **user enters the two-digit width in the form** (for example 35 for 3.5 cm), and the system stores it. For legacy codes the width is read from the code (`product_no[2:4]`).
- **`allocateSerial`:** **removed** from the API. A serial is created only by order confirmation (DEC-006 L-A).
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-15 — DEC-027 APPROVED (P-A) and PHASE_02 approval follow-ups
Asked with AskUserQuestion, in Persian; the employer chose the recommended option each time.
- **DEC-027 = P-A, with the proposed structure:** pages 1 and 2 are built in PHASE_02 from the mobile design images, using PHASE_02 data only.
  - Page 1 is the serial summary.
  - Page 2 is the order tab.
  - Sections owned by later phases show «در دست ساخت — به داده واقعی متصل نیست» with no numbers.
  - The layout is confirmed in the 02.5 UAT.
- **Approval inbox:** PHASE_02 decisions also appear in the PHASE_01 approval inbox (کارتابل), linking to their page. These are order confirm, change-request decide, planning decision and code-rule approve.
- **`commercial.change.planning_approve` flags:** fresh MFA, business approval and maker-checker are confirmed. The approver must be neither the requester nor the deciding manager.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-15 — DEC-057 amendment (conflict queue access) and DEC-005 follow-up (imported catalogue status)
Raised by step 02.6. Asked with AskUserQuestion, in Persian; the employer chose the recommended option each time.
- **Conflict queue (Planning imports):** `product_data_steward` and the owner may read the conflict queue and resolve items. `management_viewer` sees counts and data freshness only. This is matrix v2.2.
- **Imported catalogue status:** product types and categories imported from the approved Planning baseline are created **ACTIVE**. Any later change comes only from a new import plus the conflict queue.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-15 — DEC-005 Q-D clarification and conflict-queue rules (02.6 review REV-0261/0263)
Asked with AskUserQuestion, in Persian; the employer chose the recommended option each time.
- **Who decides disputed legacy codes:** `product_data_steward` and the owner, through the conflict queue. This replaces the "planning decides" wording of DEC-005 Q-D. Planning takes part only if the owner gives a planner the steward role.
- **Granularity:** one decision per **distinct value**. There are 224 values in the Planning baseline, covering 634 order rows. The decision applies to every row carrying that value, and the item shows the row count.
- **Raiser cannot resolve:** confirmed. Whoever raised a conflict item cannot resolve it (maker-checker). System-raised import items are not affected.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-16 — DEC-005 Q-D follow-up: a decision on a disputed value carries over to later imports (02.7 review REV-0271)
Asked with AskUserQuestion, in Persian; the employer chose the recommended option.
- **Carry-over:** once the steward + owner have resolved a disputed legacy value, a later Planning file that carries the same value does **not** open a new conflict item. The earlier resolution is applied, and the import records that it reused it (item reference in its counts and audit).
- **Count note:** the 02.7 counting includes identical repeated rows, so the baseline is 224 values over 640 rows (634 above counted distinct rows).
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-17 — DEC-059 amendment: order change-request limits (Gate PHASE_02 item c-1, REV-0203)
Asked with AskUserQuestion, in Persian; the employer chose the recommended option (both rules).
- **One open request:** an order may have at most one change request in SUBMITTED or APPROVED at a time; a second submit is refused until the first is applied, rejected, withdrawn or expired.
- **Expiry:** a change request that stays SUBMITTED or APPROVED (not applied) for 30 days moves to EXPIRED, the same period as platform approval requests (DEC-032).
- **Status:** decided; not yet enforced in code (STATE_TRANSITIONS §5.5 still marks them PROPOSED). Implementation follows as a separate reviewed change.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-17 — DEC-032 amendment: requester name in the approval inbox (Gate PHASE_02 item c-2, REV-0254)
Asked with AskUserQuestion, in Persian; the employer chose the recommended option.
- **Display:** the approval inbox and page 33 show the requester's display name (internal user display name only, no other personal data) instead of only the short id.
- **Status:** decided; not yet implemented. Implementation follows as a separate reviewed change.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-17 — DEC-005 amendment: a dismissed disputed value is not raised again (Gate PHASE_02 item g)
Asked with AskUserQuestion, in Persian; the employer chose **against** the implementer's recommendation.
- **Rule:** a disputed legacy value that the steward + owner DISMISSED carries over to later Planning imports exactly like a RESOLVED one: no new conflict item; the import records that it reused the earlier decision.
- **Replaces:** the 02.8 interpretation "DISMISSED re-raises" (`test_dismissed_disputed_value_is_raised_again`). Not yet changed in code; follows as a separate reviewed change.
- **Also recorded at the Gate (acknowledgements, no rule change):** item d — rollback boundary accepted (after real orders/serials exist, rollback is restore-from-backup only); item e — keep the unused `identity.serial.allocate` permission row for possible future manual allocation.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-17 — DEC-061: ≥95% visual fidelity to the design-catalogue mockups (new employer requirement)
Given by the employer in chat, in Persian, after the orchestrator compared page 4 (mockup) with the built page and found the built page much simpler.
- **Acceptance rule:** a page is accepted only when the orchestrator's fidelity test shows ≥95% match with its mockup in `handoff/08_UI_AND_UX/DESIGN_CATALOG_52` (all four widths 1440/1180/768/390). Reaching it is the orchestrator's responsibility.
- **Mockup review first:** before each phase starts, the employer reviews and approves (or amends) that phase's mockup pages; the approved/amended mockup is the target.
- **Frame from the start:** the mockup's layout frame (KPI cards, full tables, icon side menu, sections in the same place) is built in the step itself; only final polish waits for the polish phase (narrows the earlier UI-polish-backlog approach).
- **PHASE_02:** pages 1, 2, 4, 29, 33 are brought to ≥95% before the PHASE_02 Gate.
- **Unchanged guardrail:** demo numbers in a mockup are never shown as real; an element whose data comes from a later phase sits in the same place with an honest "در دست ساخت" / empty state.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-18 — DEC-005 amendment: ACTIVE product required for style activation and code issue (REV-0293)
Asked in chat, in Persian (options A/B/C); the employer chose A (the recommended option).
- **Rule:** activating a style and issuing a product code are refused while the style's product is not ACTIVE. Removes the T-004 dead end (style active + code issued under a DRAFT product that the order wizard cannot list).
- **Status:** decided; implementation follows in 02.8 rework.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-18 — DEC-061 amendment: tablet target for pages 1/2 and extra sections
Asked with AskUserQuestion, in Persian; the employer chose both recommended options.
- **Tablet (768) for pages 1 and 2:** they have no tablet mockup (only a phone concept). At 768 their shell regions (side menu/menu button, top-bar search, user element) are measured against the catalogue's shared shell, the same targets as pages 29/33. The phone-concept scaling stays for the page body.
- **Extra sections:** a section the work needs but the mockup lacks (e.g. page 4 style detail, code issue, revisions) is allowed only below all mockup content, or in a separate tab/dialog. The fidelity test adds a penalty for any non-mockup section placed above or between mockup regions.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-11-19 — KPI display definitions (REV-0299)
Asked with AskUserQuestion, in Persian; the employer chose both recommended options.
- **Page 4 «سفارش‌های فعال»:** CONFIRMED, RELEASED_TO_PLAN, ON_HOLD, PARTIAL_FULFILLED — confirmed as implemented.
- **Page 33 «درخواست‌های باز»:** SUBMITTED + APPROVED-not-yet-applied only (same set as the DEC-059 one-open-request rule); DRAFT is not counted as open and is shown separately.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-12-03 — DEC-061: PHASE_03 mockups signed off + global rule G-1
Reviewed one page at a time in chat, in Persian.
- **Pages 7, 8, 9, 10, 11, 12, 13, 14, 17:** approved as the ≥95% fidelity targets for PHASE_03 (`docs/ui/MOCKUP_SIGNOFF.md`).
- **G-1 (all pages, including built PHASE_02 pages):** table header and cell text and KPI/summary card titles and numbers are centre-aligned; page titles, explanatory text and forms stay right-aligned. Overrides the mockups' alignment.
- **Gap:** pages 13–20 mockup HTML has no assets in the handoff; the contact-sheet images are the targets.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-12-07 — DEC-007 APPROVED (option C, hybrid)
Packet: `control/decisions/DEC-007_PACKET.md`; facts: `docs/discovery/PHASE_03_SOURCE_FACTS.md`.
- New dies are registered only in the system from go-live: page 8 (code register), page 10 (supply follow-up).
- The legacy tracker (Sheet1 supply log + Sheet3 code register) is imported read-only as evidence with source hash and row provenance; rows are matched one by one (system suggestion + engineering confirmation); inconsistencies go to a review queue, never auto-corrected.
- The Excel tracker stays read-only for history; the system never writes to it.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-07 — DEC-008 APPROVED (option B, formalise the current rule)
Packet: `control/decisions/DEC-008_PACKET.md`; facts: `docs/discovery/PHASE_03_SOURCE_FACTS.md` §A.4–A.11.
- Rule = the live `Sheet3!M` formula: fixed prefix P + 2-digit product-type segment T + 4-digit product code + `01` wood / `02` metal + 2-digit per-product sequence (same product + die name + type reuses its code). Literal P and the T table stay in private/server data, not Git.
- Activated only after a golden test reproduces every formula-built code of the current tracker (run on the machine with the private sources) and an engineering approver activates the rule revision (same pattern as DEC-005).
- The system proposes and reserves the next code (atomic, unique); engineering confirms after the item exists in Rahkaran.
- Legacy codes that do not follow the rule (`00` segment, product mismatch, other prefix, 13-digit) are imported as legacy exceptions and flagged, never auto-corrected.
- Engineering must supply the full product-type → T table (the file has 1 row, history shows 4 values); until then no code is proposed for unmapped types.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-07 — DEC-009 APPROVED (option A, disputed until resolved)
Packet: `control/decisions/DEC-009_PACKET.md`; facts: `docs/discovery/PHASE_03_SOURCE_FACTS.md` §B (12 codes on two rows, all with different length/width).
- Every source row is imported; a code on several rows with different dimensions/brand becomes DISPUTED variants plus one conflict item (ENG-04).
- A disputed code cannot be used in a technical package or a fabrication request until engineering resolves it.
- If both physical cliches exist, engineering assigns a new distinct code to the second; ACTIVE cliche codes are unique from then on.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-07 — DEC-029 APPROVED (explicit approval; registrant may approve)
Packet: `control/decisions/DEC-029_PACKET.md`; facts: `docs/discovery/PHASE_03_SOURCE_FACTS.md` §C–D.
- A DXF file is registered with its SHA-256; an authorised engineering user explicitly marks it CURRENT_APPROVED per (style revision, purpose: pattern/die/jig/skiving). The previous current file becomes SUPERSEDED in the same transaction (T07).
- **No maker-checker:** the user who registered the file may approve it (employer's choice; the recommended separate approver was not chosen). Both actions are audited with user and time.
- File-name tokens (`V<n>`, date) are shown only as a hint; "newest modified file" is never used.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-07 — DEC-062 APPROVED (PHASE_03 permission matrix v3.0)
Draft: `docs/security/PERMISSION_MATRIX_DRAFT.md` §9. Employer answers (chat, three questions):
1. The four new business roles are accepted: `engineering_officer` (maker), `engineering_approver` (head of engineering), `supply_officer` (fabrication follow-up, never physical receipt), `toolroom_keeper` (receipt, moves, inspection). Who holds each role is set by the owner in user admin.
2. `engineering.die_code.issue` (reserve + confirm the proposed die code, DEC-008): **engineering_approver only** — the product data steward column is removed.
3. `commercial.cliche_artwork.approve`: **commercial_manager only**. `engineering.package.release`: **engineering_approver only**; Planning has read access, no co-signature.
- Consequence of DEC-029: `engineering.dxf.approve` has no SoD flag (registrant may approve own file); MFA + audit stay.
- All other rows as in §9 (MFA/BA/SoD flags, owner column per DEC-056). Seeded in step 03.3/03.4 with the matrix version bump.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-07 — DEC-064 APPROVED (minimal toolroom in PHASE_03)
- PHASE_03 includes a minimal toolroom: physical receipt of die/cliche/jig/skiving copies, storage location, moves, inspection (`toolroom_keeper`, DEC-062). Stage 5 «دریافت فیزیکی» of page 10 is real; ENG-05 is tested in PHASE_03. Full warehouse remains PHASE_06.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-07 — DEC-063 REJECTED (no tooling-only release before PHASE_04)
- No partial "tooling release". In PHASE_03 a technical package goes up to APPROVED; `releaseTechnicalPackage` stays locked with «در دست ساخت — فاز ۴» until BOM/OPC exist (PHASE_04).
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-08 — DEC-062 amendment (owner holds no cliche-approval / package-release cell; REV-0322)
- The owner/admin (DEC-056 exception) does **not** hold `commercial.cliche_artwork.approve` or `engineering.package.release`. Strict reading of "only" in DEC-062 confirmed. Per DEC-003, admin rights are not business approval; if needed the owner assigns himself the role explicitly (audited).
- No matrix change: migration 0033 already denies these cells.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat (accepted the orchestrator's recommendation).

## 2026-12-08 — DEC-008 amendment (REV-0335: re-issue after a cancelled die-code reservation)
- A die whose reserved code was cancelled may get a code again, but only through an explicit action by `engineering_approver` (head of engineering), audited with reason. No automatic re-issue.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat («بله فقط با تایید رئیس مهندسی»).

## 2026-12-08 — Pilot scope and schedule (employer)
- Option B: all phases PHASE_04..PHASE_12 (including PHASE_10 Cost/HR/BI and PHASE_11 AI) are built before the pilot (PHASE_13). Target: pilot by end of Dey 1405.
- Work on the project runs 24 hours a day without stopping; the orchestrator chains steps and only stops at Gates, P0 blockers or employer tests.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat.

## 2026-12-15 — DEC-062 amendment (engineering roles read documents and products)
- `engineering_officer` and `engineering_approver` get **read-only** `platform.document.read` and `identity.product.read`. No write, approve or release cell is added. Found by the 03.5 E2E run: the die/cliche/package pages need these reads for the approved roles alone.
- Applied by a new migration (reviewed migrations are not edited).
- **Decided by:** بسام ربیهاوی (کارفرما), in chat («بله، فقط خواندن»).

## 2026-12-15 — DEC-061 exception (page 08 at 390 px)
- Page 08 (dies list) at 390 px is accepted at 90.0% instead of >=95%. Reason: the approved phone mockup of page 08 is the desktop layout overflowing the phone screen, so the structure crops cannot match a real phone layout. Presence, layout and style sub-scores are 100%.
- All other PHASE_03 page-widths stay >=95%. The item goes to `control/UI_POLISH_BACKLOG.md` and is re-measured and fixed before the PHASE_03 Gate packet.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat («استثنا قبول»).

## 2026-12-15 — DEC-062 amendment, cap confirmed (engineering document read up to S2)
- The read-only `platform.document.read` grant for `engineering_officer` and `engineering_approver` (migration 0036) is capped at sensitivity S2. S3 documents stay hidden from these roles.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat («بله، تا S2»), on the reviewer's request (REVIEW_R1 03.5).

## 2026-12-15 — DEC-068 (2-hour default, continuous work)
- Work continues 24 hours a day without stopping for the employer.
- When the orchestrator asks the employer for an approval or decision (step confirmation while DEC-036 is open, P0/P1 business decision, mockup choice, scope question) and there is **no answer within 2 hours**, the orchestrator applies **its own recommended option** from the decision packet and continues.
  - Such a choice is recorded as `PROVISIONAL (DEC-068 default)` in the decision log with the time the question was asked, is built so it can be reversed (no data destruction, migration reversible), and is listed in every report and in the next Gate packet for the employer to confirm or change.
  - An employer answer that arrives later wins; the orchestrator then reworks to the employer's choice.
- Not covered by the default (still need the employer's own word, because the handoff requires them or they cannot be undone): formal **Gate acceptance** (employer + auditor), any change to production, permanent deletion of data, messages or uploads outside the project, force-push / history rewrite. While such an item waits, the orchestrator keeps working on everything that does not depend on it.
- **Decided by:** بسام ربیهاوی (کارفرما), in chat («هر چی از من تاییدیه میخواستی و بعد از 2 ساعت جوابتو ندادم پیشنهاد خودت رو انجام بده ولی پروژه متوقف نشه»).

## 2026-12-16 — DEC-069..DEC-073 applied as PROVISIONAL (DEC-068 default)
Asked 2026-12-15 16:46 UTC (packet `control/decisions/DEC-069_PACKET.md`); no employer answer by 18:46 UTC. The orchestrator's recommended option is applied, reversible, listed in every report and in the PHASE_03 Gate packet. A later employer answer wins.
- **DEC-069 (P0):** (a) golden run checks the 1049 valid formula codes; the 12 invalid rows keep their place and stay open as `tracker_code_invalid` conflicts.
- **DEC-070 (P1):** (a) tracker product type mapped by normalised label; shared labels stay unmapped and block activation.
- **DEC-071 (P0):** (b) MFA-protected API endpoints for `engineering_approver` (creator ≠ activator); no new page in the pilot.
- **DEC-072 (P1):** (a) tracker/cliche import stays console-only; page 11 button disabled with reason.
- **DEC-073 (P1):** (a) `engineering_approver` may re-queue a FAILED DXF extraction run (audited, new attempt number, max 3).
- Context: work moved to a cloud session because Aio-Prog went offline around 2026-12-15 16:58 UTC; the Aio-Prog lock (since 2026-12-15 14:49 UTC) had expired. Anything Aio-Prog did not push after commit e9479bd must be reconciled when it is back.
- **Decided by:** orchestrator, PROVISIONAL (DEC-068 default).

## 2026-12-17 — employer confirms the recommendations (DEC-069..073, DXF retry MFA, UIP-005)
- In chat, after the PHASE_03 Gate packet («طبق پیشنهادت تاییده»), the employer confirmed the orchestrator's recommendations:
  - **DEC-069 (a), DEC-070 (a), DEC-071 (b), DEC-072 (a), DEC-073 (a)**: PROVISIONAL → APPROVED, no rework.
  - **DXF retry MFA (open question of 03.6/03.7):** no fresh MFA for `engineering.extraction_run.retry`; audited only (current build).
  - **UIP-005 / DEC-061 exception:** page 08 at 390 px stays accepted at 90.0% until the UI polish phase (re-measured 2026-12-17 on 5cf5daa: still 90.0%).
- Not covered (still the employer's own explicit word): PHASE_03 Gate acceptance; pages 10/12 @390 (REV-0382: Edge re-measure on Aio-Prog pending).
- **Decided by:** بسام ربیهاوی (کارفرما), in chat 2026-12-17 04:44 UTC.

## 2026-12-17 — PHASE_03 Gate ACCEPTED
- The employer accepted the PHASE_03 Gate in chat 2026-12-17 04:46 UTC («Gate فاز ۳ پذیرفته است انجام بده»), after the Gate packet `reports/phase-03/GATE_PACKET_FA.md`.
- Accepted with follow-ups that stay open and run on Aio-Prog (they need the private sources / Edge): REV-0361 private golden run (counts-only log), REV-0382 Edge re-measure of pages 10/12 at 390 px, reconcile any Aio-Prog work not pushed after `e9479bd`. Security checklist signature rows (employer + auditor) are still blank; the handoff names an auditor, none was named in chat.
- **Decided by:** بسام ربیهاوی (کارفرما).

## 2026-12-17 — DEC-010, DEC-011, DEC-031, DEC-074..DEC-080 applied as PROVISIONAL (DEC-068 default)
Asked 2026-12-17 05:24–05:30 UTC (packet `control/decisions/DEC-010_PACKET.md`, decision card in chat); no employer answer. Recorded at 07:28 UTC, two minutes before the 07:30 deadline (orchestrator clock slip, noted for honesty; no answer had arrived and none arrived by 07:30). Recommendations applied, reversible, listed in every report and in the PHASE_04 Gate packet; a later employer answer wins.
- DEC-010 (a), DEC-011 (a), DEC-031 (a), DEC-074 (a, owner_admin without time_standard.publish), DEC-075 (a), DEC-076 (a), DEC-077 (a), DEC-078 (a), DEC-079 (a), DEC-080 (b: no operator identity).
- None of these approves a route, a time or a waste value; they decide how such values are approved later.
- **Decided by:** orchestrator, PROVISIONAL (DEC-068 default).

## 2026-12-17 10:56 UTC — employer confirms PHASE_04 decisions
Employer answered «بله» to the coordinator's summary of the PHASE_04 decisions. DEC-010, DEC-011, DEC-031, DEC-074, DEC-075, DEC-076, DEC-077, DEC-078, DEC-079, DEC-080 move from PROVISIONAL (DEC-068 default, 07:28 UTC) to APPROVED with the recommended options of control/decisions/DEC-010_PACKET.md. No code change: the approved options themselves keep standard approval/publication closed until the DEC-011 method sheet is signed, keep generic templates and waste-rule approval closed (DEC-010 (a), DEC-031 (a)), and keep BOM/DXF reconciliation out of release until golden samples exist (DEC-077).

## 2026-12-17 15:32 UTC — DEC-081 PROVISIONAL (DEC-068 default)
Question (card 13:31 UTC): may an observation be excluded from a time study after the study is CLOSED? No answer in 2 h. Recommended option applied: no — exclusion requests / decisions after CLOSED are refused (`STUDY_CLOSED`); a correction needs a new study or standard revision. Implemented in 04.3 (`time_study.py`), reversible. Employer answer wins.

## 2026-12-17 18:20 UTC — DEC-082 PROVISIONAL (DEC-068 default)
Question (card 16:05 UTC): after a technical package is released, what happens when BOM / OPC get a new revision? No answer in 2 h. Recommended option applied: the released package stays pinned to the revisions its release check covered (0044); a newer revision is used only after a new release (new package revision). Alternative (ECR) remains possible later; pins stay valid. Employer answer wins.

## 2026-12-17 19:41 UTC — DEC-083 APPROVED (employer, card)
To go faster: each step runs the tests related to its change (plus lint/type and the independent review); the full `tools/ci_local.sh` (all 13 stages) runs once on a single commit before every Gate packet.

## 2026-12-18 — PHASE_04 Gate ACCEPTED; fidelity exceptions rejected
- Employer (chat 09:46 UTC): «Gate فاز ۴ پذیرفته است — نه، حتماً به بالاتر از ۹۵ درصد برسد».
- PHASE_04 Gate ACCEPTED (status.py gate).
- Proposed DEC-061 exceptions UIP-005 (87.7%), UIP-008..013 are **rejected**: every page/width must reach >= 95%. Fidelity rework is now required follow-up work before further UI phases close.

## 2026-12-18 — PR 3 merge (PROVISIONAL, DEC-068 default)
- Card «PR 3 در main ادغام شود؟» asked 15:32 UTC, recommendation «بله، ادغام کن»; no answer after 2 h.
- Applied as PROVISIONAL (DEC-068 default) at 22:52 UTC: PR 3 (fidelity rework, 72/72 cells >= 95 %, review R2 PASS, CI green) merged into main. Reversible by a revert commit; a later employer answer wins.

## 2026-12-19 — PR 4 merge and PHASE_05 start (PROVISIONAL, DEC-068 default)
- Cards asked 2026-12-18 22:55 UTC (PHASE_05 formal start, recommended «بله») and 2026-12-19 00:15 UTC (merge PR 4, recommended «بله»); no answer after 2 h.
- Applied 2026-12-19 10:52 UTC as PROVISIONAL (DEC-068 default): PR 4 (REV-0811..0814, page 33 overflow; review PASS, CI green) merged into main; PHASE_05 started. Both reversible; a later employer answer wins.

## 2026-12-19 13:42 UTC — PHASE_05 decisions PROVISIONAL (DEC-068 default)
- Card asked 11:38 UTC (recommendation «بله، طبق پیشنهاد»), no answer after 2 h.
- Applied as PROVISIONAL: DEC-084…DEC-093 (N5-1…N5-10) option (a); DEC-013, DEC-014, DEC-034 option (a); DEC-012 option (b).
- No factory number is fixed by these (shift times, headcount, SWU value stay employer questions, §6 of PHASE_05_DECISION_INPUTS.md). Reversible; a later employer answer wins.

## 2026-12-21 — PHASE_05 05.7 engineering choices (PROVISIONAL, to confirm at the PHASE_05 Gate)
- REV-0538: per-person capacity in getAvailableCapacity only for callers with `resource.workforce.read` on that line (least privilege); management_viewer / maintenance_officer see line and machine totals + WARNING PERSONS_NOT_VISIBLE. Rests on PROVISIONAL DEC-084.
- REV-0560: an owner's audited discard of an outbox dead letter clears the PLANNING_INPUT_LOST alarm; the repair need stays OPEN for the planner.
- Both reversible; listed in the PHASE_05 Gate packet for the employer's confirmation.

## 2026-12-22 — PHASE_05 Gate accepted by employer; recording blocked by PROVISIONAL P0 decisions
- Employer (chat 05:05 UTC): «پذیرفته است انجام بده و سوالت رو هم بپرس راجب شیفت ها».
- status.py gate REFUSED: P0 decisions DEC-012, DEC-013, DEC-084, DEC-085, DEC-086, DEC-089 are only PROVISIONAL (DEC-068 default). Gate is not recorded yet; the employer is asked to confirm these six (a Gate needs APPROVED P0 decisions and is never defaulted). PR 5 waits for the recorded Gate.

## 2026-12-22 05:43 UTC — PHASE_05 P0 decisions APPROVED; Gate recorded
- Employer card: DEC-012 (b), DEC-013 (a), DEC-084 (a), DEC-085 (a), DEC-086 (a), DEC-089 (a) confirmed as applied → APPROVED.
- PHASE_05 Gate ACCEPTED (status.py gate). PR 5 merged on the employer's ask. Other PROVISIONAL items of GATE_PACKET_FA.md §4 stay PROVISIONAL.

## 2026-12-22 06:40 UTC — DEC-094 (N6-1) asked (card); DEC-068 default at 08:40 UTC = option (a)
- 06:40 UTC: DEC-094 APPROVED (a) by employer card.
- 2026-12-22 (06.2, engineering choices, PROVISIONAL, confirm at PHASE_06 Gate): matrix v6.0 withholds grants of 5 permissions whose every operation is blocked by DEC-015/DEC-017 (warehouse.receipt.post, warehouse.issue.post, warehouse.opening.post, qa.material_hold.release, supply.requirement.run) until those close (v6.1); QA hold release and grade set carry MFA + business approval + four-eyes (stricter reading, DB constraint ck_permission_ba_is_sod_and_mfa).

## 2026-12-22 — PHASE_06 06.2 review R1 (REV-0612): DB guards that follow a recommended option of an OPEN decision — PROVISIONAL engineering choices, confirm at PHASE_06 Gate
- Migration 0052_phase06_db_guards keeps these guards; if the employer picks another option, a NEW migration changes/drops the guard (no data change). Full table: docs/discovery/PHASE_06_DISCOVERY.md §4.1.
- DEC-016 (OPEN): snapshot not older than current; accounter != uploader; superseded by newer; batch validated; reconciliation needs accounted snapshot.
- DEC-102 / DEC-095 (OPEN): count approver != counter; COUNT/OPENING only from an APPROVED count; OPENING only from an ACCOUNTED snapshot.
- DEC-098 (OPEN): reversal of a GAP-allocated receipt refused (RECEIPT_ALLOCATED_TO_GAP, REV-0611); GAP re-open not implemented.
- DEC-104 (OPEN): supply order line needs an approved requisition.
- Engineering: an ISSUE is corrected by a RETURN, never a REVERSAL. Lot initial state not pinned (DEC-099).
- 10:25 UTC: DEC-015 asked (card); DEC-068 default at 12:25 UTC = option (a)
- 12:31 UTC: DEC-015 PROVISIONAL (DEC-068 default) option (a) — card asked 10:25 UTC, unanswered 2 h. Engine gate opens in 06.4 together with the contract alignment.
- Status note: DEC-095..DEC-106 not yet asked (recommended option built behind closed gates). DEC-016 sub-questions to ask with DEC-016: same-date export accepted+flagged (built, 0055) or refused; allowed age = labelled 24 h technical default (seed 0006) until the employer gives a value.
- 13:16 UTC: DEC-095 asked (card); DEC-068 default at 15:16 UTC = option (a)
- 13:33 UTC: DEC-095 APPROVED option (c) by employer card (NOT the recommended (a)): Rahkaran totals as unlotted opening now, physical counts in waves. Engine/contract to be changed in 06.4 (SNAPSHOT_UNLOTTED path).
- 14:40 UTC: employer supplied calendar data (DEC-013 (a), entered as calendar data in the system, not code): two shifts, 06:00–18:00 and 18:00–06:00. Still asked: breaks, working days/days off, crew rotation, «۱۰/۱۲ نفر», holidays, overtime, approver.
- 16:09 UTC: employer CORRECTION: the factory currently works ONE shift, 07:50–17:30 (replaces the 14:40 entry of two 06–18/18–06 shifts). Next asked: breaks.
- 16:10 UTC: employer calendar data: breaks 10:30–10:45, lunch 13:00–13:30, 15:30–15:45 (not line work time; 580 min presence − 60 = 520 min line time/day). Next asked: working days.
- 16:13 UTC: employer calendar data: working days Sunday–Thursday, all 07:50–17:30 with the same breaks (Saturday and Friday off — asked to correct if wrong). Next asked: meaning of «۱۰/۱۲ نفر».
- 16:24 UTC: employer: «۱۰/۱۲ نفر» unknown — not to be used; line staff are defined person by person (roster, DEC-086). Next asked: holidays owner + overtime.

## 2026-12-22 — answers given in the parallel phase threads (cards there; logged here)
- 16:46 UTC (PHASE_11 thread): DEC-023 partial — the assistant may use an EXTERNAL CLOUD service (not an on-premise model). Provider and the data scope that may leave the company are still OPEN; gateway stays off. DEC-023 remains OPEN.
- 16:46 UTC (PHASE_08 thread): DEC-019 Q1 — a finished product ships freely if its actual grade >= ordered grade; lower grade needs a deviation permit (products only, not material lots). DEC-019 remains OPEN.
- 17:30 UTC (PHASE_08 thread): DEC-019 Q2 — product grades A+ > A > B > C; materials get a separate list (to be asked). DEC-019 remains OPEN.
- 17:30 UTC (PHASE_09 thread): DEC-107 (N9-2) APPROVED (a) — before dispatch only the sales issue (حواله) is required; a missing Rahkaran product receipt is a warning, not a block.
- 06.4 rework (pending employer, asked with DEC-095 sub-questions later): Q1 waves by material group only; Q2 unlotted lots start in QUARANTINE (with DEC-099); Q3 an approved group count is the truth for every lot/place of the group (only if nothing moved since submit — COUNT_STALE otherwise); Q4 the unlotted opening runs once system-wide.
- 17:31 UTC (PHASE_09): DEC-108 (N9-1) APPROVED (b) — finished goods + dispatch run by the DEC-094 warehouse roles; no new role.
- 17:33 UTC (PHASE_09): DEC-020 APPROVED (b) — a serial closes automatically when its full quantity has left the factory; a later return re-opens it.
- ~19:35 UTC (PHASE_09): DEC-109 (N9-7) PROVISIONAL (DEC-068 default, card asked 17:35 UTC) option (a) — pre-system finished goods counted, earlier deliveries of open serials recorded, second-person approval; later answer wins.
- 16:47 UTC (PHASE_11): DEC-110 (N11-5) APPROVED — data allowed to the external assistant service: orders, serials, plan, stock without customer names; never price, payroll, contact. (Settles the data-scope part of DEC-023; provider/account/cost ceiling still OPEN.)
- 17:29 UTC (PHASE_11): DEC-111 (N11-3) APPROVED — a new rule is approved/published by a second person or the owner, never by its author.
- ~19:31 UTC (PHASE_08): DEC-019 Q3 PROVISIONAL (DEC-068 default, card asked ~17:31 UTC) — grade criteria kept as one standard per product family plus one per customer that has its own; no values set. DEC-019 stays OPEN.
- 19:50 UTC: calendar question (holiday list owner + overtime, asked 16:24 UTC) unanswered 2 h → PROVISIONAL (DEC-068 default) per DEC-013 (a): production enters holidays/factory closures in the calendar screen and a second person approves; overtime is NOT planned until the employer gives a rule. Later answer wins.
- 19:54 UTC (PHASE_09): DEC-109 APPROVED (b) — new production only; pre-system finished goods ship outside the system, half-shipped old orders are not closed in it. Replaces the PROVISIONAL (a).
- 19:55 UTC (PHASE_08): DEC-019 Q3 answered — grade criteria kept PER CUSTOMER only; until a customer's standard is registered, grading of that customer's products stays closed. Replaces the PROVISIONAL per-family default. DEC-019 stays OPEN.
- PHASE_07: DEC-112..DEC-124 reserved for N7-1..N7-13 in order. 19:55 UTC DEC-112 (N7-1) APPROVED (a) — each acts in own role, nobody approves own request. 19:58 UTC DEC-116 (N7-5) APPROVED (a) — no skill record → work does not start; missing committed plan only warns.
- PHASE_09 batch: DEC-125 (N9-5) APPROVED (a) 19:58 UTC returns → quarantine + QC re-inspection; DEC-126 (N9-10) APPROVED (a) 19:59 UTC count < QC → counted received + discrepancy, count > QC → back to QC; DEC-127 (N9-12) APPROVED (a) 20:01 UTC goods lost in transit still owed, serial re-opens; DEC-128 (N9-3) PROVISIONAL (DEC-068 default, asked 20:01 UTC) (a) never ship more than ordered, fewer keeps serial open.
- 2026-12-23 02:37 UTC (PHASE_09): DEC-129 (N9-6) PROVISIONAL (DEC-068 default, asked 00:32 UTC) (a) — warehouse manager reverses a wrong dispatch before customer receipt, or a wrong receipt while goods are in store, with a reason; both entries stay visible.
- 2026-12-23 batch (employer cards in parallel threads):
  - DEC-019 (PHASE_08) 04:32 UTC: purchased materials use ONE factory standard per material, the same for all customers; lots are not tied to a customer (product standards stay per customer). 04:34 UTC Q6: a lower-grade shipping permit needs the quality manager AND the commercial manager (two different people) plus the customer's written consent. DEC-019 stays OPEN (material grade list, required grade per order line, effective version, off-grade goods without permit).
  - DEC-128 APPROVED (a) 04:31 (confirms default). DEC-129 APPROVED (b) 04:33 — replaces PROVISIONAL (a): no in-place reversal; a wrong dispatch/receipt goes the return route (quarantine + QC).
  - DEC-125 addition 04:45: re-sending returned or lost goods needs a new sales issue; a mis-entered dispatch keeps its own.
  - DEC-130 (N9-8) APPROVED (a) 04:33; DEC-131 (N9-11) APPROVED (a) 04:49; DEC-132 (N9-9) APPROVED (a) 04:56.
  - DEC-133 (N11-2) APPROVED (a) 04:34 (employer answered; the earlier DEC-068 default is not needed).
  - DEC-134..142 reserved OPEN for N11-1, N11-3b, N11-4, N11-6, N11-7, N11-8, N11-9, N11-10, N11-11.
- 2026-12-23 later batch:
  - DEC-109 addition (PHASE_09 card 06:06 UTC, (a)): orders half-delivered before go-live are entered with the REMAINING quantity only; the delivered part stays outside. Add to the pilot data-entry checklist.
  - DEC-143 (N8-1) APPROVED (a) 06:06 UTC: material and product inspectors inspect, the quality manager decides; nobody decides on their own inspection.
  - DEC-137 (N11-6) APPROVED (a) 06:07 UTC: assistant Q&A kept 90 days, then text deleted; only the user can read it.
  - DEC-144 reserved OPEN for N11-12 (which rule wins when several scopes fit one record).
  - PHASE_07, all (a): DEC-115 (N7-4) 04:32:02 production manager approves scrap replacement, at most the scrapped qty; DEC-114 (N7-3) 04:32:15 one order on two lines asked by supervisor/planner, approved by planning manager; DEC-113 (N7-2) 04:32:43 only first-pass good work earns SWU (SWU value still OPEN); DEC-117 (N7-6) 06:06:02 operator corrects own entry until shift end if the next operation has not used the pieces, then line supervisor, after shift close the production manager, always with a reason.
- 2026-12-23 08:30 UTC batch:
  - DEC-134 (N11-1, roles) partial, stays OPEN: 06:31 UTC the assistant may be used only by people the owner names; 07:29 UTC rule drafts and form layouts are written only by owner-named people through a new rule-editor role.
  - DEC-023 answered in part: external cloud service (16:46 UTC 2026-12-22); data scope DEC-110; provider, account and cost ceiling are DEC-140 (OPEN).
  - DEC-145 (N8-3) APPROVED (a) 06:31 UTC: final inspection checks every product until a factory sampling table is registered and approved.
  - DEC-118 (N7-7) APPROVED (a) 06:31:49 UTC: the supervisor closes the day; the next working day's supervisor accepts or disputes; if the same person, it is marked and the production manager sees it.
  - DEC-018 offline part (PHASE_07 card 06:40:59 UTC, (a)): for now nothing is recorded while the hall network is down. Labels, devices and limits stay OPEN.
  - DEC-146 reserved OPEN for N7-14 (order closed complete or short when goods from a reversed receipt became scrap).
- 2026-12-23 10:30–11:20 UTC:
  - DEC-015 APPROVED (a) — employer card in the PHASE_06 thread 10:32 UTC; confirms the PROVISIONAL default.
  - DEC-147 (N8-6) APPROVED (a) 10:32 UTC: an NCR closes only after at least one corrective action, and its effect is verified with evidence by a quality manager who did not carry it out.
  - DEC-146 (N7-14) APPROVED (a) 08:14:08 UTC: when goods from a reversed receipt become scrap, the order closes as short, with a reason.
  - DEC-119 (N7-8) APPROVED (a) 10:34:20 UTC: the supervisor records a line stop with a reason; an operator only pauses their own work. The reason list stays OPEN.
  - DEC-134 (N11-1) more partials, stays OPEN: 08:14 UTC only the owner switches the assistant on/off (IT may not); 10:41 UTC on an abnormal cost report the system stops the assistant itself, tells the owner, only the owner restarts it; 11:04 UTC only the owner cuts the assistant's access to a data area.
  - PHASE_08 matrix migration moves qa.material_grade.set and the withheld qa.material_hold.release recipient from qa_inspector to quality_manager (per DEC-143).
- 2026-12-23 11:30 UTC: DEC-016 APPROVED (c) — employer card in the PHASE_06 thread: warehouse manager accepts each Rahkaran export after checking totals; two files with the same date are flagged; items missing from a file are only counted; the 24 h age limit stays as a labelled technical default until the employer gives a number.
- 2026-12-23 11:46 UTC: DEC-097 (N6-4) APPROVED (a) — employer card in the PHASE_06 thread: the warehouse reserves specific rolls/lots per serial (system suggests nearest expiry, then oldest); the missing part becomes a shortage; two serials are served in the order the warehouse confirms; releasing a reservation needs a reason.
- 2026-12-23 18:40 UTC:
  - DEC-136 (N11-4) APPROVED (a), PHASE_11 card 11:30 UTC: configurable forms start with customer, product, style, order and serial; a second person approves a change; a mandatory field applies only to records created after its start date. (Excluding confidential S3 fields is the PHASE_11 design limit, not the employer's words.)
  - DEC-096 (N6-3) PROVISIONAL (DEC-068 default) option (a): card asked in the PHASE_06 thread ~15:45 UTC, unanswered for 2 h. Exact match only until the material grade list exists (lot grade = order grade, ungraded lot never for a graded order, customer-supplied material only for that customer, colour/finish must match). Reversible; a later employer answer wins. NOT enough for the Gate (P0 needs APPROVED).
- 2026-12-23 19:58 UTC (PHASE_07): DEC-120 (N7-9) APPROVED (c), card 11:29:48 UTC — one person's figures are seen by that person, the line supervisor, the production manager and management; no ranking, no export, no link to pay (differs from the recommended (a)). Retention stays OPEN. DEC-121 (N7-10) asked 18:34 UTC.
- 2026-12-23 20:46 UTC: DEC-098 (N6-5) PROVISIONAL (DEC-068 default) option (a) — card asked 18:41 UTC, unanswered 2 h: a GAP stays open until the warehouse receives the material; supply records dates and 'supplier announced delivery' but cannot close it; a partial delivery keeps it open for the rest; the warehouse manager may cancel with a reason. Reversible; a later answer wins. NOT enough for the Gate.
- 2026-12-23 21:14 UTC (PHASE_09): DEC-148 (N9-13) PROVISIONAL (DEC-068 default) (a) — a havaleh number entered again with other content: the second entry is refused and the first document is stopped (CONFLICT) until resolved. Card asked 19:00 UTC, still open.
- 2026-12-23 22:51 UTC: DEC-017 PROVISIONAL (DEC-068 default) option (b) — card asked 20:46 UTC, unanswered 2 h: units from the Rahkaran files; exact physical factors (ft↔m, ft²↔m²) pre-filled as proposals a second person approves; leather weight↔area and roll↔metre only per material; a roll is a lot with its measured size. Reversible; a later answer wins. NOT enough for the Gate.
- 2026-12-23 22:57 UTC (PHASE_07): DEC-121 (N7-10) PROVISIONAL (DEC-068 default, 20:55 UTC) (a), hall board — the separate display-account part is NOT defaulted (conflicts with DEC-052) and stays OPEN. DEC-123 (N7-12) PROVISIONAL (DEC-068 default, 22:56 UTC) (a): an order in production is only put on hold, not cancelled, for now.
- 2026-12-24 00:25 UTC (PHASE_11): DEC-135 (N11-3b) PROVISIONAL (DEC-068 default) — card 21:54 UTC: restoring an earlier rule/form version or retiring a field needs two people, the second never an author of what is restored or retired.
- 2026-12-24 00:56 UTC: DEC-101 (N6-8) PROVISIONAL (DEC-068 default) option (a) — card asked 22:51 UTC, unanswered 2 h: every imported cell (value, type, formula text, cached value) kept unchanged; formula text visible only to the data-integration officer, the warehouse manager and the owner; formulas never run. Reversible; NOT enough for the Gate.
- 2026-12-24 01:30 UTC (PHASE_08): DEC-149 (N8-2) PROVISIONAL (DEC-068 default) (a) — fixed defect list approved by the quality manager, one severity per defect (critical/major/minor), a critical defect always holds the work; list content entered by the quality manager. qa.material_hold.release goes to quality_manager in PHASE_08 matrix 8.0.
- 2026-12-24 03:01 UTC: DEC-106 (N6-13) PROVISIONAL (DEC-068 default) option (a) — card asked 00:56 UTC, unanswered 2 h: gross need from released serials and styled forecasts (unstyled forecasts listed 'not covered', never zero); free eligible stock and open POs subtracted; forecast consumed by firm orders shown, never double-counted; each run saved with its date. Reversible; NOT enough for the Gate. All PHASE_06 P0s now answered or defaulted; the PROVISIONAL ones (DEC-017, 096, 098, 101, 106) stay closed in code until the employer approves.
- 2026-12-24 04:34 UTC: DEC-096 (N6-3) APPROVED (a) by the employer (card in the PHASE_06 thread), replacing the PROVISIONAL default: exact match only until the material grade list exists.
- 2026-12-24 04:35 UTC: DEC-098 (N6-5) APPROVED (a) by the employer, replacing the PROVISIONAL default: a GAP closes only on a warehouse receipt; supply records dates/announcements but cannot close it; partial delivery keeps it open; warehouse manager may cancel with a reason.
- 2026-12-24 04:35 UTC: DEC-017 APPROVED (b) by the employer, replacing the PROVISIONAL default: units from the Rahkaran files; exact physical factors pre-filled as proposals a second person approves; leather weight↔area and roll↔metre only per material.
- 2026-12-24 04:36 UTC: DEC-101 (N6-8) APPROVED (a) by the employer, replacing the PROVISIONAL default: all cells kept unchanged; formula text shown only to the data-integration officer, warehouse manager and owner; never run.
- 2026-12-24 04:36 UTC: DEC-106 (N6-13) APPROVED (a) by the employer, replacing the PROVISIONAL default. All PHASE_06 P0 decisions are now APPROVED (DEC-094, 095, 015, 016, 097, 096, 098, 017, 101, 106).
- 2026-12-24 04:38 UTC: DEC-148 (N9-13) APPROVED (a) by the employer (PHASE_09 card cmsg_01BqA9vxuJ2bmJsRi2ozj9Rh1Um8m2FfMAzXhe2zxmHDzJ), confirming the provisional default: a re-entered sales-issue number with different content is refused and the first document is stopped until resolved.
- 2026-12-24 04:36 UTC: DEC-150 (N8-5) APPROVED (a) by the employer (PHASE_08 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhLDRfunhNLaaAzmKZDz3ZQd): production hands QC a counted quantity; QC splits it into good, rework, held and scrap; every reworked piece is inspected again.
- 2026-12-24 04:36 UTC: DEC-124 (N7-13) APPROVED (a), as relayed by the PHASE_07 thread (card not attached to the relay): machine repair orders and calibration of measuring instruments belong to the maintenance officer.
- 2026-12-24 04:37 UTC: DEC-137 extension APPROVED by the employer (PHASE_11 card cmsg_01BqA9vxuJ2bmJsRi2ozj9Rh5GckbRrTt5qsT6asw6oux6): the 90-day deletion also binds backups, via a separate monthly key that is destroyed afterwards (crypto-shredding).
- 2026-12-24 06:54 UTC: DEC-122 (N7-11) APPROVED (a) by the employer (PHASE_07 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhLwX7GvmH9wGgd4h3tjDC8q): the supervisor counts each warehouse hand-over; only materials the employer names are measured for real consumption and scrap, the rest computed from the BOM. The list of measured materials stays open. (DEC-124 card cmsg_01BqA9vxuJ2bmJsRi2ozj9Rh8FfnPXooMkUeFkSmzGx5i3 now attached.)

## 2026-12-24 08:23 UTC — employer final approval of all provisional items
Employer message cmsg_01BqA9vxuJ2bmJsRi2ozj9RhF8Eq3xCVhZYF4eaFLvyCvT («موارد که موقت پیش رفته رو تایید نهایی کن ... کلا توو پروژه هم تایید کن»). Every item applied as PROVISIONAL (DEC-068 default) is now APPROVED with the option that was applied:
DEC-014, DEC-034 (holidays/overtime part), DEC-081, DEC-082, DEC-087, DEC-088, DEC-090, DEC-091, DEC-092, DEC-093, DEC-121, DEC-123, DEC-135, DEC-149.
Not covered (no default was ever applied, still OPEN): DEC-014 FastTrack limit and freeze period; DEC-088 parameter values; DEC-121 hall-board display account; open questions in other threads. Work-ahead items held in phase threads (PHASE_07 page designs, PHASE_10 P10-D1/P10-D8, DEC-021 parts) are recorded by those threads. The PHASE_06 Gate is not covered by this message.
- 2026-12-24 08:13 UTC: DEC-151 (N8-4) APPROVED (a) by the employer (PHASE_08 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhCx1e8tsYNriYuZc48jZ8Av): every material needs a recorded inspection before it leaves quarantine; material groups may be exempted later. The guard on releaseQualityHold (a submitted inspection by someone other than the releaser) is built on the PHASE_08 branch; on the PHASE_06 branch qa.material_hold.release stays withheld.
- 2026-12-24 11:33 UTC: DEC-011 time-study method sheet, signed by Engineering and Production (roles only; signers' names and the photo are not kept in Git), dated 1405/10/03, delivered by the employer (cmsg_01BqA9vxuJ2bmJsRi2ozj9RhJLSZ6iLMyAuC4g9dfYcw1h). Content: (1) at least 3 valid measurements from 3 different operators; (2) median; (3) unrated (no operator rating); (4) allowance on basic time: seated 5%, standing 7%, heavy or hot 7%; (5) the head of engineering approves and PLANNING publishes (read as the planning manager; this moves engineering.time_standard.publish away from production_manager); (6) a time may be reused for other styles in groups approved by engineering; (7) an estimate may be stored, labelled as an estimate, never a delivery commitment; (8) re-study on a change of machine or tool, method, number of people, or part shape (part shape confirmed by employer card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhABEMs2HNqyoaHkna45x6Sw at 11:34 UTC); a change of material alone does not need one. Items 5–7 differ from the earlier proposal; code change scheduled after the PHASE_06 Gate packet (PHASE_04 engine/matrix).
- 2026-12-24 11:35 UTC: DEC-152 APPROVED: the employer has no time for hands-on tests; Claude runs the UAT steps (T-005, T-006 and later) with synthetic data, and the employer does all own tests and corrections in the pilot. T-005/T-006 stay without an employer PASS (run by Claude 2026-12-24 on 07013c9: phase04+phase05 specs 16/16 and 6 extra scenarios passed; findings: BomPage dialog parent/node stale initial state, raw codes on pages 30/32, observer UUID entry, phase04 denied-roles spec CSRF gap). Gates still need the employer's own acceptance.
- 2026-12-24 08:26 UTC: DEC-119 extension APPROVED (dashboard card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhPpARCxbS3fMCZUwFpQ8c7g): line-stop reasons are exactly six: machine breakdown, material not arrived, power cut, no staff, quality problem, die/model change. Reasons for pauses, scrap and rework stay OPEN.
- 2026-12-24 08:28 UTC: DEC-122 extension (employer message cmsg_01BqA9vxuJ2bmJsRi2ozj9RhBbpRGwzx8EoudwSTHEDBsK): the measured materials are leather, lining and upper; each has several types with different waste, so waste is kept per item. No waste figure given (never defaulted).
- 2026-12-24 08:28 UTC: DEC-121 display account APPROVED (dashboard card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhJgn4cu41pML8xzBFxnmAYa): the hall board opens with its own display account that sees only that board and works only from the factory network; a named exception to DEC-052 (one person per account). DEC-121 is now fully settled.
- 2026-12-24 11:33 UTC: DEC-124 extension APPROVED (PHASE_07 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhA5a2Hhn7MsxGmCvfnfXZVD): a calibration may be recorded without its certificate, with a visible «بدون گواهی» warning on the instrument.
- 2026-12-24: PHASE_07 page mockups 21, 22, 23, 28, 48, 51 (DEC-061) covered by the employer's general approval of 08:23 UTC.
- 2026-12-24 11:33 UTC: DEC-134 partial (PHASE_11 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhBfQrDUoUaZLD4oKy74tSh6): a new form layout is approved by the settings approver or the owner, never by its own author. DEC-134 stays OPEN for its remaining rows.
- 2026-12-24 11:33 UTC: DEC-153 APPROVED by the employer (PHASE_08 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhPaprLPRL7MEYWtdfCQmfLv): a critical defect makes an NCR compulsory; until the case is opened no decision about those goods can be recorded.
- 2026-12-24 14:44 UTC: DEC-144 (N11-12) PROVISIONAL (DEC-068 default; card asked 12:44 UTC, unanswered): option (a), the more specific scope wins (style before product, line, unit, factory). Reversible; a later employer answer wins.
- 2026-12-24 14:07 UTC: DEC-154 APPROVED by the employer (PHASE_07 card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhFNHUsLeqL1gfb8oC5kBKp5): when a shift is not handed over, the day's entries close after the day ends and only the production manager corrects them; the supervisor can still hand the shift over late.
- 2026-12-24 ~15:57 UTC: DEC-155 PROVISIONAL (DEC-068 default; PHASE_09 card asked 13:57 UTC, unanswered): option (a), the warehouse manager corrects a wrongly recorded customer delivered quantity with a reason; the old number and the reason stay in history. Reversible; a later employer answer wins.
- 2026-12-24 ~15:29 UTC: DEC-156 PROVISIONAL (DEC-068 default; PHASE_08 card asked 13:29 UTC, unanswered): option (b), a material without an approved standard may be released after a recorded inspection with a written result; the quality manager gives a reason, and the lot stays marked «بدون استاندارد» until its standard is approved. Reversible; a later employer answer wins.
- 2026-12-24 18:57 UTC: DEC-157 (N9-15) PROVISIONAL (DEC-068 default; PHASE_09 card asked 16:57 UTC, unanswered): option (a), a departure recorded on a later day is entered with its real time and a reason; the recorder stays visible. Reversible; a later employer answer wins.
- 2026-12-24: DEC-023 reconciled to OPEN in both registers (REV-1111): provider kind and data scope (DEC-110) settled; provider, account and cost ceiling (DEC-140) open.
- 2026-12-24 19:03 UTC: DEC-158 PROVISIONAL (DEC-068 default; PHASE_07 card asked 15:38 UTC, unanswered): option (a), a transfer confirmed by both lines with a wrong count is sent back by the receiver with a reason; the sender recounts and confirms again; only for units not yet used. Reversible; a later employer answer wins.
- 2026-12-24 21:19 UTC: DEC-159 PROVISIONAL (DEC-068 default; PHASE_07 card asked 19:04 UTC, unanswered): option (a), an unrecorded line stop of an earlier day is recorded later by the production manager only, with a written reason, and marked as recorded late. Reversible; a later employer answer wins.
- 2026-12-24 23:23 UTC: DEC-160 PROVISIONAL (DEC-068 default; PHASE_07 card asked 21:22 UTC, unanswered): option (a), an operator starts work only on their own line; help on another line is started by that line's supervisor. Reversible; a later employer answer wins.
- 2026-12-25 02:23 UTC: DEC-161 PROVISIONAL (DEC-068 default; PHASE_07 card asked 2026-12-24 23:24 UTC, unanswered): option (a), when the next-shift supervisor is absent, the production manager names another supervisor of that line with a written reason; that person accepts or disputes the waiting handover. Reversible; a later employer answer wins.
- 2026-12-28: DECISION_LOG.csv duplicate manual rows for DEC-154, DEC-158, DEC-159 removed (status.py already writes a row per decide).
- 2026-12-27 05:09 UTC: DEC-144 APPROVED (employer card, PHASE_11): option (a), the more specific scope wins: a style's rule applies to that style, all other styles keep the factory rule. The order for product, line and unit in between is PHASE_11's reading of the same principle.
- 2026-12-25 03:32 UTC: DEC-162 PROVISIONAL (DEC-068 default; PHASE_08 card asked 01:32 UTC, unanswered): option (a), when an approved count adds quantity to an already released material lot, the whole lot is held until a new inspection is recorded (REV-1351). Reversible; a later employer answer wins.
- 2026-12-25 04:57 UTC: DEC-163 PROVISIONAL (DEC-068 default; PHASE_08 card asked 02:57 UTC, unanswered): option (a), mockups of pages 24, 25 and 50 approved as shown, with global rule G-1. Reversible; a later employer answer wins.
- 2026-12-28: DEC-139 (N11-8) PROVISIONAL (DEC-068 default; PHASE_11 card open since 2026-12-24 ~15:26 UTC): owner and IT see page 36 and repeat failed jobs and events; only the owner discards for good; housekeeping jobs only. Viewing also belongs to DEC-134 (OPEN). No permission granted now. Reversible; a later employer answer wins.
- 2026-12-30 13:17 UTC: PHASE_06 Gate ACCEPTED by the employer (decision card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhVTBhqmaRrprdWGiJKGaME5). The card stated that the owner alone approves opening balances (DEC-056 exception, migration 0060); accepting the card accepts that exception knowingly (DEC-003). Candidate code 887d637; Gate packet 34cacfb merged to main.
- 2026-12-30 13:16–13:48 UTC, employer cards relayed by phase threads: DEC-155 APPROVED (a) (warehouse manager corrects a wrong delivered quantity with a reason; PHASE_09); DEC-156 APPROVED (b) (material without an approved standard released after visual inspection, quality manager with a reason, label «بدون استاندارد»; PHASE_08); DEC-139 APPROVED (a) (owner and IT see page 36 and repeat failed jobs; permanent discard only by the owner; DEC-134 stays OPEN; PHASE_11); DEC-163 APPROVED (a) (pages 24/25/50 designs; PHASE_08); DEC-160 APPROVED (a) and DEC-161 APPROVED (a) (PHASE_07); new DEC-164 APPROVED (a) (a finished late line stop entered wrongly is voided only by the production manager with a reason; it leaves the figures, trace kept); new DEC-165 APPROVED (b), against the recommendation (of the six stop reasons, all except quality problem are outside the operator's control; extends DEC-119).
- 2026-12-30 13:45 UTC: PHASE_07 formally started by the employer (card cmsg_01BqA9vxuJ2bmJsRi2ozj9RhTdYcUFvaEfnfDmtQGEA46M).
- 2026-12-30 16:14 UTC: DEC-138 (N11-7) APPROVED (a) (employer card, PHASE_11): an assistant suggestion is only a note with a link to the page; the person acts there with their own rights. Logged 2027-01-02 after the full stop.
- 2026-12-30 16:14–16:15 UTC, employer cards (logged 2027-01-02 after the full stop): DEC-157 APPROVED (a) (late departure with real time and a reason; PHASE_09); new DEC-166 APPROVED (quality access rights, matrix 8.1 as listed; PHASE_08); DEC-024 APPROVED (a) for the stop rule only: no forced stop of a stuck job, only the safe stop (PHASE_11). The time and memory limits of the two older services are NOT decided.
- 2027-01-02 04:32 UTC: DEC-167 APPROVED (employer card in the PHASE_06 thread): all 10 DEC-011 interpretations confirmed as recommended (list: reports/phase-04/dec011/RULE6_REPORT.md section 7 and the PHASE_04 DEC-011 report; no code change).
- 2027-01-02 04:32 UTC: DEC-168 APPROVED (a) (employer card, PHASE_07): goods received as good by the store that later become scrap there count as store scrap with a reason, not as a production-order shortage (today's behaviour).
- 2027-01-02: PHASE_07 step 07.1 recorded PASS (review reports/phase-07/step-1/REVIEW.md, commit 42cdc72, work-ahead review of 2026-12-22 accepted after formal start).
- 2027-01-02 07:20 UTC: DEC-134 partial answer (employer card, PHASE_11): management_viewer keeps seeing only the summary at the top of page 36, without the job list and without the buttons. DEC-134 stays OPEN for its remaining rows.
- 2027-01-02 07:19 UTC: DEC-169 APPROVED (a) (employer card, PHASE_08, REV-1371): inspectors and the quality manager upload photos and evidence themselves, only for their own quality records; other departments' documents stay closed to them.
- 2027-01-02 07:25 UTC: DEC-139 extension APPROVED (employer card, PHASE_11): an interrupted housekeeping run is repeated automatically at most 3 times; after that it shows as failed on page 36.
- 2027-01-02 07:26 UTC: DEC-170 APPROVED (a) (employer card, PHASE_08, REV-1390): when a material lot is rejected or held, its remnants in the store are stopped with it until inspected and decided again (today they stay usable; PHASE_08 builds it through the DEC-151 port).
- DEC-171 = P10-D1 (P0) APPROVED: Roles for cost/HR/BI: option (a), roles only. Source: PROVISIONAL default 2026-12-23 02:35 UTC; APPROVED by employer 2026-12-24 08:23 UTC (general approval). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-172 = P10-D2 (P1) APPROVED: Currency: stored in rial, screen may show toman, always labelled. Source: employer card 2026-12-24 11:33 UTC (a). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-173 = P10-D3 (P1) PROVISIONAL: Which material price counts: option (a). Source: DEC-068 default applied 2026-12-24 15:05 UTC (card 12:38 UTC unanswered). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-174 = P10-D4 (P1) PROVISIONAL: Quotes and margin: option (a). Source: DEC-068 default applied 2026-12-24 21:06 UTC (card 17:12 UTC unanswered). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-175 = P10-D8 (P0) APPROVED: Hide the labour rate of a skill group with fewer than 3 people; successive/overlapping runs way (i). Source: APPROVED by employer 2026-12-24 08:23 UTC (general approval); REV-1081 answered by card 2026-12-23 06:07 UTC. (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-176 = P10-D10 (P1) APPROVED: Fresh prices after an offer has ended: option (a), for the same customer and style. Source: employer 2027-01-02 07:20 UTC. (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-177 = P10-D11 (P1) APPROVED: Cancel an approved pay change before it starts: until the start date, with a reason and the owner's approval. Source: employer 2026-12-30 16:14 UTC (a). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-178 = P10-D12 (P2) APPROVED: Pay change of an inactive person: refused. Source: employer 2026-12-30 13:19 UTC (b). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-179 = P10-D13 (P1) APPROVED: Offers on an outdated estimate: no, a fresh estimate is needed. Source: employer card 2026-12-24 04:37 UTC. (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-180 = P10-D14 (P0) APPROVED: HR reads employee names and skill groups, cost officer reads skill groups only, read only. Source: employer card 2026-12-24 07:21 UTC. (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-181 = P10-D15 (P1) PROVISIONAL: Current BOM and OPC revisions readable by the cost officer: option (a). Source: DEC-068 default applied 2026-12-24 17:12 UTC (card 15:05 UTC unanswered). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-182 = P10-D16 (P1) PROVISIONAL: Estimate with amounts hidden from Finance is reviewed by the owner: option (a). Source: DEC-068 default applied 2026-12-24 23:25 UTC (card 21:24 UTC unanswered). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-183 = P10-D17 (P1) PROVISIONAL: HR officer role assignment active only after a second person approves (REV-1204): option (a). Source: DEC-068 default applied 2026-12-28 15:05 UTC (card 2026-12-24 23:25 UTC unanswered). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-184 = P10-D18 (P1) APPROVED: Pay change about the production manager or the owner: decided by a named deputy. Source: employer 2026-12-30 13:41 UTC (b). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-185 = P10-D19 (P1) APPROVED: Owner alone opens everybody's pay only for the first holder of a role (REV-1477). Source: employer 2027-01-02 04:32 UTC (a). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- DEC-186 = P10-D20 (P1) APPROVED: HR stage of a pay change about the HR manager: a named deputy. Source: employer 2027-01-02 07:26 UTC (a). (PHASE_10 packet docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, branch claude/project-thread-nqm510)
- 2027-01-02: DEC-022 APPROVED (pay visibility and approvers, PHASE_10 packet). DEC-021 partial answers recorded (overhead per labour minute; set-up once per order; tooling, packaging, waiting and fixed order cost inside overhead); stays OPEN for any part the PHASE_10 packet has not closed.
- 2027-01-02 11:24 UTC: DEC-187 PROVISIONAL (DEC-068 default; PHASE_08 card asked 09:24 UTC, unanswered): option (a), material inspector, product inspector and quality manager read material names and stock freshness, read only. Reversible; a later employer answer wins.
- 2027-01-02 12:15 UTC: DEC-134 part PROVISIONAL (DEC-068 default; PHASE_11 card asked 10:05 UTC, unanswered): an approved form layout is activated by its approver or the owner, never by an author. DEC-134 stays OPEN. Reversible; a later employer answer wins.
- 2027-01-02 12:10 UTC: DEC-188 PROVISIONAL (DEC-068 default; PHASE_09 card asked 10:10 UTC, unanswered): option (a), while a finished-goods count is open the book quantity of that place is hidden from its starter and counters until submitted (extends DEC-131; setting FG_COUNT_HIDES_STOCK). Reversible; a later employer answer wins.
- 2027-01-02 12:44 UTC: DEC-189 PROVISIONAL (DEC-068 default; PHASE_08 card asked 10:44 UTC, unanswered): option (a), the product inspector reads measuring instruments and, only inside the QC hand-over read, batch and serial numbers; read only, no production boards, work orders, customers or orders. Reversible; a later employer answer wins.
- 2027-01-02 13:20 UTC: DEC-176 (P10-D10) second part PROVISIONAL (DEC-068 default; PHASE_10 card unanswered): a valid offer is renewed at most once without a fresh estimate. The first part stays APPROVED. Reversible; a later employer answer wins.
- 2027-01-02 16:25 UTC: DEC-177 (P10-D11) second part PROVISIONAL (DEC-068 default; PHASE_10 card unanswered): waiting pay requests and cancellations show in the decision inbox as kind, PR number and time only, with no requester, person or amount. The first part stays APPROVED. Reversible; a later employer answer wins.
- 2027-01-02 16:15 UTC: DEC-190 PROVISIONAL (DEC-068 default; PHASE_09 card asked 14:15 UTC, unanswered): option (a). The person who started a finished-goods count by mistake may cancel it, with a reason, while it has no line; once a number is recorded the count is submitted and another person decides. Extends DEC-131. Reversible; a later employer answer wins.
