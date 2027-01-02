# PHASE_11 / 11.1 — Decision inputs: DEC-023, DEC-024, N11-1 … N11-10

Status: PREPARATORY DRAFT; PHASE_11 is not formally started. Nothing here decides anything. Recommendations are proposals.
No threshold, retention period, price, budget or factory number is given; where one is needed the employer or IT must
state it. Evidence and ids: `PHASE_11_DISCOVERY.md`. Register rows: `handoff/11_PROJECT_MANAGEMENT/DECISION_REGISTER.csv`
(DEC-023 P0, answered 2026-12-22; DEC-024 P1, answered 2026-12-30). `N11-x` names are temporary; the headings give
the number of the decision log (added 2026-12-23). N11-12 is DEC-144.

## DEC-023 (P0) — where the AI model runs: ANSWERED (b)
**Exact card text.** Question: «دستیار هوشمند سیستم با کدام مدل کار کند؟ (DEC-023)». Chosen: «سرویس ابری بیرونی».
Consequence text of that option: «پاسخ‌ها قوی‌ترند، ولی بخشی از داده کارخانه به بیرون از شرکت فرستاده می‌شود.»
**Answer.** External cloud service, chosen by the employer on the decision card, 2026-12-22 16:46 UTC. The options were (a)
company server (it had been recommended), (b) external cloud service, (c) no model for now.
**It covers the kind of provider only.** Which data may be sent is answered in N11-5. Not covered: how long text is kept (N11-6), which
provider, account and ceiling (N11-9). The decision log entry and the CHANGELOG line follow at integration.

**Consequences for the design** (details: Discovery §4.1, P11-INV-14…19):
- only the server connects, to one configured address;
- only allow-listed fields are sent; customer names become placeholders and are put back locally, only for a reader who may
  see that customer;
- each question is sent alone, without earlier questions or answers;
- factory free text is not sent;
- the user's own question is filtered locally and confirmed by him when the filter changed it;
- without internet the assistant answers "not reachable"; nothing is sent later by itself;
- the gateway stays provider-neutral and installed OFF. Tests use a fake provider only.

**Still blocked:** `createAiConversation`, `askAiQuestion`, `confirmAiQuestion`, `enableAiGateway`, now by N11-6 and N11-9
as marked in the contract.

## DEC-024 (P1), APPROVED (a) — force stop of jobs
**Question.** Which jobs may never be force-stopped, and how is a force-stopped job recovered?
**Facts.** Migration, backup and restore are protected and can never be cancelled (`migrations/0010…` l.235, CHECK in
`jobs/models.py`). Safe stop works at checkpoints. A crashed DXF or solver run is closed by a sweep. Nothing can
stop a runner process from the web.
- (a) **No force stop at all; safe stop only. Recommended.** The button stays disabled with a reason and every attempt is
  recorded. Consequence: a job that never reaches a checkpoint is ended by IT on the server. The mockup test "forced stop
  → recovery required" is then not applicable and the employer accepts that.
- (b) Force stop for a named list (for example housekeeping and the solver), by the owner with MFA, reason and typed
  confirmation; the run goes to «نیازمند بازیابی» and a second person confirms the data before a retry. Needs process
  control first.
- (c) Force stop for every unprotected job. Not recommended: DXF and import work could stop halfway.

**Answered by the employer, 2026-12-30 16:15 UTC: (a).** Question: «کاری که در سیستم گیر کرده را بشود با زور متوقف کرد؟». Chosen: «نه، فقط توقف امن»,
card text «کار در نزدیک‌ترین نقطه امن می‌ایستد و داده نیمه‌کاره نمی‌ماند؛ شاید کمی طول بکشد.» `requestJobForceCancel` refuses for good.
**Not on the card:** that a job without a checkpoint is ended by IT on the server; and the time and memory limits of two older services, `capacity-solves` and
`outbox-dispatcher`, which end a process without a safe point. The second stays an open question.

## N11-1 = DEC-134 (P0) — who may do what
**Question.** Who drafts, approves and publishes rules and layouts, who uses and controls the assistant?
- (a) **Table in Discovery §9: two new roles (rule editor, AI user); `config_approver` approves; the owner alone switches the
  gateway on and off. Recommended.** Nobody receives a role automatically.
- (b) As (a), and the owner may also approve and publish rules and layouts (as DEC-056 did for parameters), never his own
  draft. Suits a small team.
- (c) Existing roles only. Consequence: IT would draft business rules; not recommended.

**Default?** (a) yes, no user is assigned. **Blocks:** every new PHASE_11 page and action.

**Answered in part: the switch of the assistant (2026-12-23; DEC-134 stays OPEN).**
- 08:14 UTC: only the owner turns it on and off. IT may not stop it, so the earlier proposal "IT may stop it" is dropped.
- 10:41 UTC: the automatic stop after an abnormal cost report stays; the owner is told; only the owner turns it on again.
- Built: permission and owner role for both; a refusal is audited. Missing: a way to tell the owner (no channel exists).
- 11:04 UTC: only the owner revokes a tool of the assistant, not IT. Without its tools the assistant answers no question
  about data, so this has nearly the effect of the stop. Built: permission and owner role.

**Answered in part: who approves and publishes a rule (DEC-111, logged as N11-3).** Exact card text. Question: «چه کسی قانون جدید سیستم را تأیید و منتشر
کند؟». Chosen: «نفر دوم یا مالک», 2026-12-22 17:29 UTC. Consequence text of that option: «شما هم می‌توانید تأیید کنید، ولی نه
قانونی را که خودتان نوشته‌اید.» This is option (b) for **rules only**: a second person or the owner approves and publishes, never an
author of the rule, also when the author is the owner. The database refuses it by person (migration 1102).
Still open at that time: the rest of the table and who approves layouts (answered below). No right is granted
by a migration of 11.2; the grants follow with a later matrix. Logged as DEC-111.

**Answered in part: who approves a new layout (2026-12-24 11:33 UTC; DEC-134 stays OPEN).** Exact card text. Question: «چه کسی چیدمان جدید فرم‌ها را
تأیید کند؟». Chosen: «نفر دوم یا شما». Consequence text of that option: «مثل قوانین: تأییدکننده تنظیمات یا مالک تأیید می‌کند، ولی هیچ‌کس کار خودش را.»
This is option (b) for **layouts** too: `config_approver` and `owner_admin`, never an author (the database refuses it by person). No grant is seeded.
**Our reading, not his word:** the same people also publish a layout. The card names approving only (for rules it named both). To be confirmed with the rest of DEC-134.
**Answered in part: who sees and operates page 36 (2026-12-30 13:17 UTC; DEC-134 stays OPEN).** The owner and IT, see N11-8. No grant is seeded. `management_viewer` sees the upper part since
PHASE_01.
**PROVISIONAL (DEC-068 default, 2027-01-02 12:15 UTC; DEC-134 stays OPEN): who activates an approved layout.** Card of 10:05 UTC, unanswered: «فرم جدید را چه کسی بعد از تأیید، برای همه فعال کند؟». Applied: «همان تأییدکننده یا شما», never an author. This is how the code works; a later answer wins.

**Answered in part: the viewing managers on page 36 (2027-01-02 07:20 UTC; DEC-134 stays OPEN).** Exact card text. Question: «مدیران بیننده هم خلاصه سلامت سیستم را در صفحه ۳۶ ببینند؟». Chosen: «بله، فقط خلاصه بالای صفحه». Card text: «مثل امروز خلاصه را می‌بینند، ولی فهرست کارها و دکمه‌ها را نه.»
The rights were already so: `management_viewer` holds `platform.ops.health.read` and no other `platform.ops` right; no grant was added or taken away. Two things he still saw were taken away on 2027-01-02, both **our stricter reading, not his word** (the card also says «مثل امروز»):
- «دکمه‌ها را نه» covers every button, so «اجرای خودآزمایی» is hidden for him, although it only reads the same figures again. The page refreshes by itself.
- «فهرست کارها را نه» covers the periodic housekeeping jobs too: he sees how many of them need attention, not one line per job. The server does not send him the lines (`GET /admin/health`, REV-1294).

Both need the right to read jobs (`platform.ops.job.read`). If he wants the lines back for them, it is one condition in `api/phase01/ops_views.py` and one on the page.
**Still open:** whether the owner also publishes a new **field** (`platform.config.field.publish`; the card named layouts only), who publishes a layout, how the owner is told
about a cost stop, and the roles and grants themselves.

## N11-2 = DEC-133 (P1) — what the rule engine covers: ANSWERED (a)
**Question.** Does page 47 replace the module rules, how do scopes rank, and which rule is first?
- (a) **Catalogue of all rules, but rules that already have a home stay there (read-only on page 47); new rules without a
  home use the registry. Recommended.** (The first version of this text also ranked the scopes; see N11-12.)
- (b) Move all existing rules into one engine. Consequence: approved and golden-tested code rules must be migrated and
  re-approved.
- (c) Catalogue only, no registry. Consequence: the Gate item "publish and rollback" is met only by module rules.

**Answer.** Option (a), chosen by the employer on the decision card, 2026-12-23 04:34 UTC. Question: «صفحه قوانین، کدام
قانون‌ها را مدیریت کند؟». Chosen: «نمایش همه، تغییر جدیدها». Page 47 shows all rules; existing rules are changed only in their
modules; new rules are made and changed on page 47. Logged as DEC-133; `createRule` passes this gate.

**Not covered: which scope wins.** The card did not mention it. It is a proposal of its own: N11-12.

**Still needed from the employer:** the first real rule and its value. None is proposed here, and it is never a default.

## N11-3 = DEC-135 (P0) — approval, publication and rollback of a rule
- (a) **Second person approves; publication needs passing golden cases and an approved decision; start time is never in the
  past; rollback republishes earlier approved content as a new revision by one authorised person with MFA and reason.
  Recommended.** Results already produced keep their rule version.
- (b) As (a) but rollback also needs a second person. Safer against misuse, slower in an incident.
- (c) Author may publish alone. Contradicts DEC-032.

**Answered in part = DEC-111 (2026-12-22 17:29 UTC):** the approver and publisher is a second person or the owner, never the
author; option (c) is therefore out. **Open at that time:** start time, golden cases as a condition, and whether a rollback needs one
person (a) or two (b; answered below). In both cases the author of the restored rule cannot put it back alone.

**Rest: APPROVED (employer, 2026-12-24 08:23 UTC: he finally confirmed all provisional items).** The card had got no answer within
2 hours, so this was applied as a default (DEC-068) on 2026-12-24: **two people** put back a rule or layout and retire a field; the second is never an author nor the person who asked, the owner
included. This is variant (b). The recommendation written above (step 11.1) was (a), one person. The card of 2026-12-23 21:54 UTC recommended two people, after the review (REV-1175) and his answers about a second person; that recommendation applied, and he confirmed it.
The log names the two people only. The start time and the golden cases are built as in (a); he was not asked about them by name.
What to change for one person: `docs/engine/PHASE_11_ENGINE.md`, section 12. **Blocks nothing in the program any more.**

## N11-4 = DEC-136 (P1) — dynamic fields and form layout: ANSWERED (a)
**Answer (employer, 2026-12-23 11:30 UTC).** Card question: «فرم‌های قابل تنظیم از کجا شروع شود و چه کسی تغییرشان را تأیید کند؟».
Chosen: «فرم‌های پایه، با تأیید نفر دوم». Meaning: first only customer, product, style, order and serial; a second person approves layouts and new
fields, never the author; a mandatory field applies only to records made after its start date.
- **Not his words:** confidential (S3) fields stay out. This is a limit of our design.
- **Not asked:** whether the owner may be the second person. Rule built: whoever holds the approve permission and is not an author.
- Putting back a layout and retiring a field: DEC-135, APPROVED, two people.
- The gate is open in the program. The entry in the decision log follows.

**Question.** On which forms, who approves, and may a new field be mandatory?
- (a) **First only customer, product, style, order and serial; second person approves; mandatory applies to records created
  after the start date; confidential (S3) fields are not allowed. Recommended.** Warehouse and production forms follow
  after those phases.
- (b) Labels and order only, no new fields. Smallest risk; new data needs still require development.
- (c) All forms at once. Consequence: waits for PHASE_06 and PHASE_07.

**Blocked until then:** publish / retire field, approve / reject / publish / rollback layout, change values.

## N11-5 = DEC-110 (P0) — which data may be sent to the cloud provider: ANSWERED (option 1)
**Exact card text.** Question: «چه داده‌ای اجازه دارد به سرویس ابری دستیار فرستاده شود؟». Chosen: «سفارش و برنامه، بی‌نام».
Consequence text of that option: «سفارش، سریال، برنامه و موجودی بدون نام مشتری؛ قیمت، حقوق و تماس هرگز.» The short label names
orders and plan only; serials and stock come from the consequence text. Logged as DEC-110.
**Answer (2026-12-22 16:47 UTC), translated:** "orders, serials, plan and stock without customer names; price, payroll and contact data
never". Not chosen: the same with customer names; help about the program only.

**How it is read here: narrowly, because the data leaves the company.**
- Approved: orders, serials, plan, stock. The exact fields are `ai_outbound_allow_list` in the contract (Discovery §4.1).
- Capacity is covered only where it is part of the plan view itself (planning control tower, commitments).
- Stock is approved for sending but released only after the PHASE_06 Gate.
- **Not approved, because the card did not name them:** available capacity, machine downtime, GAP cases, production (N11-10).
- Customer and brand names leave only as random placeholders. Employee names, customer order numbers and factory free text are
  withheld. A small risk of recognition from product, quantity and date remains (P11-R-18).

**Unblocks:** approving the tools of the four categories. The assistant itself still waits for N11-6 and N11-9.

## N11-6 = DEC-137 (P1) — keeping questions and answers: ANSWERED (a), 90 days
**Answer (employer, 2026-12-23 06:07 UTC).** Text is kept 90 days, then deleted, and only the user reads it. The owner enters the
days when he turns the assistant on; 90 is the approved value. The gate stays closed until the decision log shows APPROVED.

**Extension: backups (employer, 2026-12-24 04:37 UTC): APPROVED, a key of its own.** Question: may texts older than 90 days stay readable in older
backups? Answer: «بله، با کلید جداگانه». Each month has a new key; when the key is destroyed, the old texts in backups can no longer be
read either. Built in 11.7. A key goes 90 days after the end of its month (UTC), so a text in a backup can be opened up to 31 days
longer than in the system (`docs/ops/BACKUP_RESTORE.md`, section 12).

**Question.** How long, and who may read them?
- (a) **Text encrypted and readable only by the user; the auditor sees who, when, which tool and the result; text is
  deleted after a period the employer states. Recommended.**
- (b) No text kept after the session. Best privacy; a wrong answer cannot be examined later.
- (c) Auditor or manager may read all text. Better investigation; users must be told.

This covers the copy in the company. The provider's own retention is part of N11-9.
**Default?** The access rule of (a) yes; the period no. It is stated now: 90 days.
**Blocks:** `createAiConversation`, `askAiQuestion`, `confirmAiQuestion`.

## N11-7 = DEC-138 (P1), APPROVED (a) — suggestions of the assistant
- (a) **A suggestion is a note with a link to the page; a person acts there with his own permission, and may create a
  task himself with the existing function. Recommended.**
- (b) A button creates a pre-filled task after the person confirms it. Quicker; the task must be marked as AI-suggested.
- (c) No suggestions, answers only.

No option lets the assistant execute anything.
**Answered by the employer, 2026-12-30 16:14 UTC: (a).** Question: «دستیار هوشمند اجازه دارد به کاربر پیشنهاد کار هم بدهد؟». Chosen: «یادداشت با لینک صفحه»,
card text «پیشنهاد فقط نوشته است؛ خود شخص با دسترسی خودش در صفحه اقدام می‌کند.» Built: `PHASE_11_ENGINE.md` section 15.
**Our reading, not his word:** which pages are in the list; the link is optional; the person keeps the note himself; a page closed to the reader shows its number without a link.

## N11-8 = DEC-139 (P1), APPROVED (a) — retry and failed events on the web
- (a) **Owner and IT may replay a failed event; only the owner may discard one (as decided 2026-11-10); owner and IT may
  re-run housekeeping jobs; DXF, solver and BOM jobs are re-run only in their own pages. MFA and reason. Recommended.**
- (b) Keep it on the server console only. No new web risk; IT needs server access for each case.
- (c) Retry for all jobs. Would bypass DEC-073.

**Answered by the employer, 2026-12-30 13:17 UTC.** Card of 2026-12-24, about 15:26 UTC. Question: «چه کسی صفحه سلامت سیستم را ببیند و کار ناموفق را دوباره اجرا کند؟».
Chosen: «شما و واحد IT», card text «هر دو می‌بینید و دوباره اجرا می‌کنید؛ کنار گذاشتن همیشگی فقط با شماست.»
From 2026-12-28 until then (a) was applied as a default (DEC-068). The way back is in `PHASE_11_ENGINE.md` section 14.
**Our reading, not his word:** only housekeeping jobs are repeated on page 36; the jobs of a module stay in its own pages (DEC-073). The card spoke of failed work in general.
Seeing page 36 is also a part answer to DEC-134 (stays OPEN). No permission is granted by it: the three operations still answer 403 to everybody.

**Asked apart, not on that card (both answered):**
- The system itself repeats a housekeeping run whose process died, 3 runs at most. Is that right? **Answered 2027-01-02 07:25 UTC (extension of DEC-139).**
  Question: «اگر یک کار نگهداری سیستم نیمه‌کاره قطع شد، خودش دوباره اجرا شود؟». Chosen: «بله، حداکثر ۳ بار». Card text: «سیستم خودش تکرار می‌کند و اگر باز نشد، در صفحه ۳۶ ناموفق نشان داده می‌شود.» That is three repeats after the first run; it was two before. Our reading: the waiting times 5, 10 and 20 minutes and the 24 hours.
- Answered 2027-01-02 07:20 UTC: `management_viewer` keeps the summary of page 36, without the list of jobs and its buttons (see N11-1).

## N11-9 = DEC-140 (P0 proposed here, P1 in the register) — provider, account and cost ceiling
**Needed from the employer. No default and no recommendation of a provider.** This document does not say which providers are
suitable or available.
1. **Provider.** It must be contractually available to the company in its country; confirmed in writing by the provider or
   the company's legal adviser. No workaround and no intermediary without the employer's own decision.
2. **Account.** Recommended: an account owned by the company, not by a person; the owner names who holds the key.
3. **Terms, in writing:** the data is not used for training; how long questions and answers are kept; deletion; who else
   processes them; what happens at the end of the contract.
4. **Data location.** In which country the data is processed and stored, and whether the employer accepts it.
5. **Cost ceiling** per period, stated by the employer. At the ceiling the assistant stops; it does not only warn.
   The owner enters it on the administration page with MFA, together with the provider's price list; needed too: currency,
   day or month, and which calendar the month follows. Use is counted from the tokens the provider reports.
6. **Outage.** The employer accepts that the assistant is unavailable without internet.

If no provider meets points 1 and 3, the gateway stays OFF and DEC-023 goes back to the employer.
**Blocks:** `createAiConversation`, `askAiQuestion`, `confirmAiQuestion`, `enableAiGateway`, `setAiBudget`.

## N11-10 = DEC-141 (P1, later) — may more data be sent?
**Question.** May available capacity, machine downtime, GAP cases and, once PHASE_07 exists, production status also be sent,
under the same limits as N11-5? Each one can be answered separately.
- (a) **No for now; decide after the pilot of the assistant. Recommended.** The assistant says it may not answer such
  questions; the normal pages show the data.
- (b) Yes for the ones the employer names. Downtime reasons and free text stay withheld.

**Default after 2 hours: none.** Data would leave the company, so only the employer's own word counts.
**Blocks:** approval of `capacity_available`, `machine_downtime`, `material_gap_status`, `production_status`. Nothing else.

## N11-11 = DEC-142 (P1) — how long are health samples kept?
**Question.** After how many days is a stored health sample deleted? **Recommendation:** none; IT or the employer states the
number. A stored sample blocks the rollback of the PHASE_11 database.
**Default?** no. **Blocks:** storing samples. The live health view works without them.

## N11-12 = DEC-144 (P1) — two scopes of one rule fit: which one wins?: ANSWERED (a)
**Question.** A rule has one value for the whole factory and another for one style. Which value applies to that style?
- (a) **The more specific one: style, then product, line, unit, factory. Recommended.**
- (b) None: the system stops and asks for a correction.
- (c) The more general one.

**To tell him with (a):** once a style has its own value, a new factory value never reaches that style again. Today no button ends the value of a style; it can only get a new one.
If he wants «back to the factory value», that is a further operation to build.

**Answer.** Option (a), chosen by the employer on the decision card, 2026-12-27 05:09 UTC. Question: «اگر قانون کارخانه و قانون یک استایل فرق داشت، کدام اجرا شود؟».
Chosen: «قانون دقیق‌تر (استایل)». Card text of that option: «قانون همان استایل اجرا می‌شود و بقیه استایل‌ها قانون کارخانه را دارند.» Before that (a) was in use as a default
(DEC-068) from 2026-12-24 14:44 UTC, because the card of 12:44 UTC got no answer in time.
**Our reading, not his words:** the card named style and factory only. The order of product, line and unit in between follows the same principle (the more precise rule applies).
**Not on the card either:** that a new factory value never reaches a style that has its own (above). He should hear it before the first real rule. DEC-133 does not answer this question.
Technical note for another answer: `PHASE_11_ENGINE.md` section 13. **Blocks:** nothing any more.

## Known limit to test in the UAT
A customer name made only of ordinary words (for example «تولید جدید») is replaced also for a person without the customer
right. The replacement shows that such a customer exists. The alternative is that the name leaves the company. UAT: a
person without the right asks about such a name and about an invented one of the same kind; the employer decides whether
the difference is acceptable.

## Technical defaults for IT to confirm (not business decisions)
Health sampling interval (retention: N11-11), alert receivers, AI limits (rows, calls, time, requests per user). Existing
monitoring limits stay as they are in `docs/ops/JOB_MONITORING.md`. No value is proposed in this step.

## Summary
The priority is the one this paper proposed. The register (`control/decisions/DECISIONS_ADDENDUM.csv`) has **P1** for DEC-134, DEC-135 and DEC-140, and the register counts.

| Decision | Priority | Recommendation | Default possible? | What can proceed meanwhile |
|---|---|---|---|---|
| DEC-023 | P0 | answered: (b) external cloud service | not applicable | gateway frame with a fake provider |
| DEC-024 | P1 | ANSWERED (a), 2026-12-30 16:15 UTC: safe stop only | not applicable | everything; limits of two older services still to ask |
| N11-1 = DEC-134 | P0 | answered for rules and layouts (second person or owner, never the author) and for the switch of the assistant (owner only); rest (a) | rest yes | engine; no page access |
| N11-2 = DEC-133 | P1 | answered: (a) | not applicable | catalogue, creating rules |
| N11-3 = DEC-135 | P0 | ANSWERED: approver (DEC-111); two people for going back and retiring (2026-12-24 08:23 UTC) | not applicable | everything; permissions wait for DEC-134 |
| N11-4 = DEC-136 | P1 | answered: (a) | not applicable | everything; values of a serial wait for DEC-134 |
| N11-5 = DEC-110 | P0 | answered: option 1, without customer names | not applicable | gateway frame, filter, order / serial / plan tools |
| N11-6 = DEC-137 | P1 | answered: (a), 90 days; backups: a key per month, destroyed | not applicable | gateway frame |
| N11-7 = DEC-138 | P1 | ANSWERED (a), 2026-12-30 16:14 UTC: a note with a link to a page | not applicable | everything; permissions wait for DEC-134, the assistant for DEC-140 |
| N11-8 = DEC-139 | P1 | ANSWERED (a), 2026-12-30 13:17 UTC: owner and IT repeat, only the owner discards (a default since 2026-12-28) | not applicable | everything; permissions wait for DEC-134 |
| N11-9 = DEC-140 | P0 | none; employer input | **no** | gateway frame |
| N11-10 = DEC-141 | P1 | (a) keep them inside for now | **no** | the tools with the fake provider |
| N11-11 = DEC-142 | P1 | none; a number of days | **no** | live health view |
| N11-12 = DEC-144 | P1 | ANSWERED (a), 2026-12-27 05:09 UTC: the more specific scope wins (a default since 2026-12-24 14:44 UTC) | not applicable | everything |
