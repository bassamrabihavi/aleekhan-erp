# DRAFT packet text — PHASE_11 decisions

Preparatory text for the coordinator; PHASE_11 is not formally started. The coordinator assigns ids, fills in the asked
time and the 2-hour deadline (DEC-068), translates, and asks **one question at a time**. Background:
`PHASE_11_DECISION_INPUTS.md`.

Asked: `<YYYY-MM-DD HH:MM UTC>`. Default after: `<asked + 2 h>`.
Never by default: any further data for the cloud (N11-10), provider, account and cost ceiling (N11-9), a rule value, the period for keeping AI text, Gate acceptance.

Order: N11-9, N11-1, N11-11; later N11-10. To ask as well: the limits of two older services (under DEC-024).

## DEC-023 (P0) — answered, do not ask again
The employer chose (b), an external cloud service, on 2026-12-22 16:46 UTC. It covers the kind of service only.

## N11-5 = DEC-110 (P0) — answered, do not ask again
Option 1, on 2026-12-22 16:47 UTC: orders, serials, plan and stock without customer names; price, payroll and contact data
never. To tell the employer: a person can still type a name in his own question. The system checks the text and shows what
will be sent, but it cannot recognise every name.

## N11-9 = DEC-140 (P0 proposed here, P1 in the register) — which service, which account, what ceiling?
No default. Asked one by one:
1. Which service, and has it confirmed in writing that your company may use it in your country?
2. Will the account belong to the company, and who keeps the key?
3. Do its written terms say that your data is not used for training, how long it is kept and how it is deleted?
4. In which country is the data stored, and do you accept that?
5. What is the highest cost per period? At that amount the assistant stops. You enter it
   yourself, with the price list of the service, its currency, and whether the period is a day or a month (which calendar?).

Without internet the assistant does not work; the rest of the system does.
Blocked while open: turning the assistant on.

## N11-1 = DEC-134 (P0) — who may do what?
- (a) A rule editor drafts, the configuration approver approves, only the owner turns AI on and off, AI users are named by the owner. **Recommended.**
- (b) As (a), and the owner may also approve what others drafted.
- (c) Only existing roles.

Answered for **rules** (DEC-111), 2026-12-22 17:29 UTC («نفر دوم یا مالک»): a second person or the owner approves and publishes, never
the author. Do not ask this part again.
Answered for the **switch of the assistant**, 2026-12-23: only the owner turns it on and off, IT may not stop it (08:14 UTC); the
automatic stop after an abnormal cost report stays, the owner is told and only he turns it on again (10:41 UTC).
Answered on 2026-12-23 too: only people named by the owner use the assistant (06:31 UTC), and only such people draft rules and
layouts (07:29 UTC). Only the owner revokes a tool of the assistant (11:04 UTC). Answered for **layouts**, 2026-12-24 11:33 UTC («نفر دوم یا شما»): the configuration approver or the owner approves, nobody his own work.
To confirm: that the same people also publish a layout (our reading; the card said approve only).
To ask: whether the owner also publishes a new field, how the owner is told.

Blocked while open: access to all new pages.

## N11-3 = DEC-135 (P0) — answered, do not ask again
The question was: how is a rule approved and undone?
- (a) A second person approves; tests must pass; it never applies to the past. To undo, one authorised person puts the
  earlier approved version back, with a reason. **Recommended.**
- (b) As (a), but undoing also needs a second person.
- (c) The author publishes alone (contradicts DEC-032).

The approver is answered (DEC-111, see N11-1); (c) is out. Asked on the card: one person or two for undoing, and the two conditions
(tests must pass, never in the past).

**(b) is APPROVED (employer, 2026-12-24 08:23 UTC)**, also for layouts and for retiring a field. It had been applied as a default (DEC-068) on
2026-12-24, because the card got no answer in time.

## N11-2 = DEC-133 (P1) — answered, do not ask again
Option (a) («نمایش همه، تغییر جدیدها»), on 2026-12-23 04:34 UTC. The question was: which rules belong on
page 47?
- (a) All rules are shown; product code, die code, waste and time rules are still changed in their own pages; new rules are
  made here. **Recommended.**
- (b) Move every rule here and approve them again.
- (c) Show only.

Separate question: which rule should be first, and what is its value? Which scope wins was not on the card: N11-12.

## DEC-024 (P1) — may a running job be force-stopped? — answered, do not ask again
Answer 2026-12-30 16:15 UTC: (a), «نه، فقط توقف امن», card text «کار در نزدیک‌ترین نقطه امن می‌ایستد و داده نیمه‌کاره نمی‌ماند؛ شاید کمی طول بکشد.»
- (a) No. Only safe stop; migration, backup and restore are never stopped. **Recommended.**
- (b) Yes for a named list, by the owner, with a data check by a second person.
- (c) Yes for every job except the protected ones.

Force stop stays refused for good.
Still to ask, it was not on the card: two older services (capacity calculation, sending of events) have a time or memory limit that ends them without a safe point. Keep it?

## N11-4 = DEC-136 (P1) — new fields and form layout — answered, do not ask again
Answer 2026-12-23 11:30 UTC: (a). A second person approves layouts and new fields, never the author.
- (a) First on customer, product, style, order and serial forms; a second person approves; old records stay valid.
  **Recommended.**
- (b) Only change labels and order.
- (c) All forms together, after warehouse and production are ready.

Not part of the answer: no confidential (S3) fields, a limit of our design. Not asked: may the owner be the second person?

## N11-8 = DEC-139 (P1) — repeating failed work from the web page — answered, do not ask again
Answer 2026-12-30 13:17 UTC: (a), «شما و واحد IT», card text «هر دو می‌بینید و دوباره اجرا می‌کنید؛ کنار گذاشتن همیشگی فقط با شماست.»
- (a) Owner and IT may repeat failed messages and housekeeping jobs; only the owner may discard a message. **Recommended.**
- (b) Only from the server console, as before.
- (c) Repeat any job (bypasses DEC-073).

Asked 2026-12-24, about 15:26 UTC, together with «who sees page 36» (DEC-134); a default from 2026-12-28 until the answer. «Housekeeping jobs only» is our reading.
Asked apart, answered 2027-01-02 07:25 UTC (extension of DEC-139): «اگر یک کار نگهداری سیستم نیمه‌کاره قطع شد، خودش دوباره اجرا شود؟» «بله، حداکثر ۳ بار». Three repeats after the first run.

Waits for DEC-134: the buttons work only for people who get the permissions.

## N11-6 = DEC-137 (P1) — keeping questions and answers — answered, do not ask again
Answer 2026-12-23 06:07 UTC: (a), 90 days.
Extension 2026-12-24 04:37 UTC, for older backups: «بله، با کلید جداگانه» (a new key every month, destroyed afterwards). Built.
- (a) Only the user reads his text; the auditor sees time, tool and result; text is deleted after the period you state.
  **Recommended.**
- (b) Text is not kept.
- (c) The auditor may read all text.

The gate waits for the entry APPROVED in the decision log.

## N11-7 = DEC-138 (P1) — suggestions of the assistant — answered, do not ask again
Answer 2026-12-30 16:14 UTC: (a), «یادداشت با لینک صفحه», card text «پیشنهاد فقط نوشته است؛ خود شخص با دسترسی خودش در صفحه اقدام می‌کند.» Which pages are in the list is our reading.
- (a) A note with a link; the person does the work himself. **Recommended.**
- (b) A button prepares a task that the person confirms.
- (c) No suggestions.

Waits for DEC-134 (permissions) and DEC-140 (the assistant itself).

## N11-10 = DEC-141 (P1, later) — may more data be sent to the cloud service?
Your answer named orders, serials, plan and stock. Not named, so not sent: available capacity, machine downtime, material
shortage cases (GAP), production status. No default.
- (a) Not for now; decide after the pilot of the assistant. **Recommended.**
- (b) Yes, for the ones you name, without customer names and without free text.

Blocked while open: only the assistant's answers about these four.

## N11-12 = DEC-144 (P1) — two values of one rule fit: which one applies? — answered, do not ask again
Answer 2026-12-27 05:09 UTC: (a), «قانون دقیق‌تر (استایل)». It was a default from 2026-12-24 14:44 UTC.
Example: a rule has one value for the whole factory and another for one style.
- (a) The more specific one, here the value of the style. **Recommended.**
- (b) None; the system stops until somebody corrects it.
- (c) The more general one.

To tell the employer: once a style has its own value, a new factory value never reaches it again, and nothing in the program ends the value of a style yet.

## N11-11 = DEC-142 (P1) — how long are health samples kept?
How many days? No recommendation and no default. Blocked while open: storing samples; the live view works.
