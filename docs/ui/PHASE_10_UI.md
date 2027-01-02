# PHASE_10 UI notes (step 10.5; pages 34, 35, 37, 38)

Work ahead of the formal start. Design basis: `PHASE_10_DISCOVERY.md` §9, matrix v10.1, `docs/api/phase10-planned.yaml`.

## Routes and guards
| Page | Route | Opens with (any of) |
|---|---|---|
| 34 estimate and quote | `#/pricing`, `#/pricing/estimates/{id}` | `costing.estimate.read`, `costing.quote.read` |
| 34 rates | `#/pricing/rates[/{card}]` | `costing.rate.read` |
| 34 material prices | `#/pricing/material-prices` | `costing.material_price.read` |
| 35 management report | `#/reports/management` | `analytics.metric.read` |
| 37 staff performance | `#/hr/performance` | `hr.performance.read`, `hr.skill.read` |
| 38 skills and pay | `#/hr/skills` | `hr.skill.read`, `hr.payroll.read`, `hr.payroll_request.read`, `hr.labour_rate.run` |

`#/pricing` leads a role without estimates to the first page of the group that it may read (supply: material prices).
A closed page asks the server for nothing.

## Prototype elements that are adapted
| Page | Prototype | Built | Why |
|---|---|---|---|
| 34 | «تخمین بدون OPC», copied similar sample | not built | rejected (discovery §9) |
| 34 | curve between quantities | bars only for calculated quantities; no figure = dashed bar | no interpolation |
| 34 | «واحد پول» | changes how amounts are shown, not what is stored or sent; open to everybody who reads the page | P10-D2, answered 2026-12-24 |
| 34 | cost rows with demo amounts | one row per contract component; a gap has a name; a component with one missing line has no partial sum | never zero |
| 34 | «سرشکن» rows (tooling, packaging, waiting, fixed order cost) | one row each, «در نرخ سربار», no amount and no zero | rule `p10-standard-cost-4` (approved by the employer on 2026-12-24): the overhead rate pays for them |
| 34 | set-up | own rows for person and machine, «یک بار در سفارش × نرخ» | one set-up per order |
| 34 | overhead row | rate per labour minute; without a rate «نرخ سربار ثبت نشده» | employer card 2026-12-23 |
| 35 | KPI figures, trend, progress rows | «—» and «تعریف مصوب ندارد»; «فروش/وصول» is UNAVAILABLE | P10-D7; no source |
| 35 | «ذخیره گزارش انتخابی», report tiles | disabled with the reason | no operation, no metric |
| 37 | all figures, table, donut, lines | the form with «در دست ساخت … PHASE_07»; no request to the server | data comes with PHASE_07; P10-D5 |
| 38 | shift filter | disabled «در این صفحه داده ندارد» | no shift in the answers |
| 38 | «گواهی رو به انقضا» | number of EXPIRED certificates | no «about to expire» rule |
| 38 | «درخواست افزایش حقوق», «علت» in the list | number after the list was asked for; reason only in the logged view | the list is an audited read and has no reason |
| 38 | «دسترسی محدود به منابع انسانی …» | exactly «دسترسی محدود» | brief |

Added, not in the prototype: rates and material prices as own pages, metric dictionary (35), certificates and training
(38), all below or beside the prototype regions.

## Page 34: an incomplete estimate
- With approved inputs an estimate is COMPLETE (10.3c). It is incomplete when a rate or price is missing, or when a cost has no
  rule (work minutes on a waiting operation; estimates of an older rule).
- An incomplete estimate always says «ناقص است و عدد کل ندارد» with the number of reasons. The reasons themselves are in a native
  `<details>`, closed when the page opens: Enter or Space opens it, a screen reader gets its state. The short name of
  each reason also stands in the row of its cost component. The form of the page therefore does not depend on the number
  of reasons (REV-1221).
- An estimate of an older rule (`in_overhead_rate` empty) says that only a new calculation helps, not a repair of BOM, OPC or price (REV-1270).
- The list is generic: a reason code that this version does not know is shown as «علت دیگر» with the code.
- «وضعیت قیمت منابع» is «معتبر» only when every material line has an amount.
- At 390 px the cost table wraps and shows its three columns; it scrolls down inside its panel. The number of lines per
  component is left out there; it is in «ردیف‌های محاسبه».

## Rial and toman (10.5e; P10-D2, answered by the employer on 2026-12-24)
- Amounts are stored, sent and entered in rial. «واحد پول» on page 34 chooses rial or toman for reading; the unit stands beside every amount.
- **One choice** (`src/lib/currency10.ts`) for page 34, offers, rates, material prices and page 35. Rates and material prices have the same field, because some
  roles never open page 34 (supply). On page 35 it changes only a metric whose unit is «ریال»; none exists yet.
- It is remembered in this browser (`aleekhan.money.unit`), like the pin of the menu, also after a logout. It holds no data. An unknown stored value means rial.
- Toman = rial with the decimal point one digit to the left, on text: nothing is rounded. A share per unit that was rounded to a whole rial keeps its «≈».
- **Entry** says «ریال» and shows both readings, «۲۱۰٬۰۰۰ ریال (۲۱٬۰۰۰ تومان)». So do the dialogs that decide a rate or a material price and those that review or
  issue an offer.
- **Always rial:** an offer that is issued, expired, replaced or withdrawn (its whole row and its margin), and pay (page 38). There is no export on these pages.

## Page 34: an outdated estimate (10.5c; P10-D13, answered by the employer on 2026-12-24)
- `outdated_kinds` comes only with ONE estimate (`getEstimate`). In lists `known_outdated: true` gives the mark «قدیمی» (versions table, choice of an
  estimate in an offer, an offer that is still open); `false` gives nothing, because it is no proof, and both places say that only certain cases have
  the mark and that opening or choosing decides (REV-1374, 10.5f). In the table it stands at the number (on a phone under it), so that a phone shows it and the unit cost (REV-1418). The opened estimate goes by its own `outdated_kinds`.
- The calculator shows «این برآورد قدیمی است؛ عوض شده: …» with the Persian kinds. `RATE` is only «نرخ»: the page never says which rate, or that
  one is hidden. An unknown kind is «ورودی دیگر». With an outdated price «وضعیت قیمت منابع» is «قدیمی», not «معتبر».
- The review is disabled and says why. The button of the form is then «محاسبه دوباره با همین مبنا و تعداد»: one button, with the day of
  today (an estimate of a future day keeps its day). After an edit it is a normal «محاسبه» again.
- When the style, BOM or OPC revision is not the current one, a calculation on the same basis would be outdated at once. The page asks
  `/costing/estimate-bases?style_of_revision_id=…`, names the present BOM and OPC, and the button is «محاسبه دوباره با مبنای جاری» (10.5f, REV-1371).
  An empty answer says that the style has no approved basis now; a failed one can be asked again. Only a holder of `costing.estimate.manage` asks.
- **Offers.** The new draft, the new revision, the review and the issue open the estimate they are based on, where the caller holds
  `costing.estimate.read`, and warn before sending. They do not block: the server decides when the form is sent.
- **Refusals.** `ESTIMATE_OUTDATED` shows one line per kind from `errors[].field` and the next step; the estimate is then read again.
  `MASTER_NOT_ACTIVE` says that the customer is not active and what to do.
- Approving a rate or a material price reads the estimates again.

**Renewing an offer (10.5k; 10.3r, DEC-176 second question, PROVISIONAL).** A valid offer is renewed once without a fresh estimate; a longer validity after that needs one
that was calculated after the renewal. Another selling price changes nothing. The last day is compared with the offer issued just before for the same customer, style and quantity (10.3s, REV-1642). The page does not count renewals and says nothing before: the server decides, and the text of `QUOTE_RENEWAL_USED` names the rule and two ways out.

## Page 34: the basis by name (10.5f; P10-D15, PROVISIONAL)
- «مبنای دیگر» is one list with a search on the server (`/costing/estimate-bases`): style, product, group, BOM and OPC with their numbers. No id is typed,
  and the lists of BOM and OPC are not asked for. Several words, the type and the category, and Persian digits work (10.3g). Enter searches at once
  and never uses a row (REV-1416). Only a row in sight, of a good answer to the present question, can be used: nothing of an earlier opening is
  kept, and an error stands above the rows with a retry (REV-1417).
- Where the answer has `basis` (the cost officer, the opened estimate) the field and «ردیف‌های محاسبه» show it by name. Other estimates in that field, and every other role, keep the
  short ids: their answers have no names.
- If the employer answers P10-D15 with «stay closed», the server refuses the list and the page needs its former id fields again.

## Labour rates, overhead and runs (10.5b)
- **Run (38, `HrLabourRun.tsx`).** «محاسبه نرخ گروه مهارت» opens with `hr.labour_rate.run` alone. HR has no list of runs, so
  the result (group, day, number of people, hidden or not, id) is shown once, in the answer. The page says before the run
  that the calendar of the whole Jalali year must be approved.
- **Refusals.** Each `LABOUR_*` reason has a text, what to do, the first day (the only part of `detail` the client keeps:
  `ApiError.detailDate`) and the members when the server names them. Otherwise it says who may be told the names.
- **Rate (34).** A labour proposal chooses a run of the card's group and has no amount field. Proposal and decision say that
  the amount is computed, never typed, and for a hidden rate that it is decided without seeing it.
- **Hidden.** «پنهان» with the general reason (`SMALL_GROUP`, `COMPARISON`). The amount is dropped before the query cache also
  when the server sends it (a reader of pay): a list is no logged view.
- **Finance and pay.** Finance does not see the pay of a person (DEC-022, confirmed by the employer on 2026-12-24).
- **Estimate.** With a hidden rate Finance gets no line and no amount at all; the page and the KPI cards say that they are hidden in
  this estimate, not «closed to your role» (REV-1263) and, since 10.5g, not why. A role without cost and margin reads «برای نقش شما بسته است». The commercial manager normally sees the totals; for such an
  estimate he reads only «در این برآورد نشان داده نمی‌شود», without a reason (REV-1372).
  Finance does not review such an estimate; the owner does (next section).
- **Overhead.** The driver is fixed («دقیقه کار») and there is one card. The proposal and the decision both say that the rate must
  contain tooling, packaging, waiting and fixed order cost, and that yearly overhead is divided by all labour minutes, set-up
  included (REV-1302). The system cannot check this.
- **Which components are in the overhead rate** comes from `Estimate.in_overhead_rate`; the page keeps no list of its own.
- **Try again.** `LABOUR_DATA_PENDING`, `LABOUR_RUN_BUSY`, `LABOUR_DATA_CHANGED` and `LABOUR_RUN_TIME_LIMIT` say that the run can be sent again; they name neither
  pay nor people nor missing data. The 429 of the run (a few runs a minute per person) says to wait about a minute. An unknown `LABOUR_*` code gets a general
  text with the code.

## Who reviews an estimate (10.5g, 10.5h; P10-D16 PROVISIONAL)
- **Said plainly.** A calculated estimate shows «بازبینی این برآورد با مدیر مالی / مالک است», from `review_by`. No text names a rate, a person
  or pay as the reason. Without `costing.margin.read` the server sends no `review_by`: the page then shows neither line nor button.
- **Button.** Offered when `may_review` is true and the amounts are on the page. Otherwise closed with the reason: other reviewer,
  outdated, incomplete, or, when none of these is left, that its maker does not review it. The page keeps no list of makers.
- **Owner alone.** He has no offers, rate cards, material prices or labour runs: those tabs, the offer button and the filter of
  versions are absent and nothing is asked from the server for them.
- **Review.** The dialog shows the total. It cannot be sent while the amounts are not on the page; this is checked again at sending. The
  owner's review needs a fresh MFA: after a 401 the code is asked for, amounts that left meanwhile are read again, and the same
  request goes out with the same key.
- **Refusals.** `ESTIMATE_REVIEW_BY_OWNER` / `_BY_FINANCE` have a text and a next step, and the estimate is read again.

### Hidden amounts on the page (`lib/amounts10.ts`)
- **Whose.** Everybody with `costing.margin.read` and `hr.payroll.read` and a fresh MFA, whatever the roles are, for example finance manager and
  HR manager in one person. It covers total, unit cost and lines of an estimate with `review_by` OWNER, and margin and margin basis of an offer on it.
- **When they appear.** As soon as the server sends them: right after a login also without a click. Without them «دیدن مبلغ‌ها (با MFA)» reads again and asks
  for the code only when it is needed.
- **When they go.** When the MFA is no longer fresh, when the tab is hidden, the page is printed or the session ends, and with the page. Not when
  another estimate of the same page is opened. An answer that arrives later comes in without them; only the button brings them back. When the
  session cannot be read they are not shown, and the text says so.
- **Clock.** What is left of the MFA is `mfa_fresh_until` minus `last_seen_at`, two times of the server; the clock of the computer is not used (REV-1551). Too old asks
  for the code. Left, hidden or printed asks again without a code.
- **Window.** The page has no window of its own. `mfa_fresh_until` of `GET /auth/session` (contract 0.24.0-draft) is the end that the server itself goes by, so a
  changed `mfa_step_up_window_minutes` counts from the next read with such amounts on, also when it is shorter: the latest answer sets the end (REV-1552, REV-1641). Null = not fresh; an answer without the field = not known, nothing is shown.
  The field is used in `mfaEnds()` only, because the shared change still waits for the review of its owner.
- **Log.** The server logs every read with amounts, also those that no click asked for: opening the page, a change of the estimate, the list beside it.
  **Several rows are one visit; a row is no proof of a deliberate view.** The window getting the focus back makes no read any more for these people.
- **Not like the pay box.** There a value stays 30 seconds; here as long as the MFA is fresh (now 15 minutes), because an estimate has to be read before it is reviewed. Open for the employer.
- **Pictures.** No test or fidelity run keeps a picture of the page with such amounts.

## Approval of a pay change (10.5b)
**Inactive person (P10-D12, decided by the employer).** `PAY_MEMBER_INACTIVE` refuses creating, submitting and approving; rejecting, and withdrawing a draft, stay
possible, and the page says both. Submit and decision warn before when the list of people shows him as inactive. After the refusal the next attempt has a new key.
A change approved before he left still takes effect on its day; the page does not show that.

Production manager, HR manager, owner; one stage each. The production manager opens page 38 with
`hr.payroll_request.read`: he sees the requests at his stage and the amount of these only; skills, certificates, the pay box and the run
stay closed. A request about himself is not in his list (404 by its id); another holder of the role decides it. The owner may read
all pay, so he sees the one about himself; when he decides it, `OWN_RECORD` says that it waits for another holder of the role. A 404 says that
somebody has decided in the meantime, and the list is read again.

**The person (REV-1261, REV-1262).** The list, the view, the submit / withdraw dialog and the decision dialog show the name. It comes from
`member_name` of the request; if that is missing, from the workforce list for a caller with `resource.workforce.read`. The short id
stands beside it. Without any name the decision dialog says so and cannot be sent (a choice of this UI, not a rule of the server).

**Notes (REV-1265).** A decision note is kept with the decision and is not copied to the audit; the label says that, and the
hint asks for no amount and no name of a person.

A pay value is always named: «هزینه کامل کارفرما برای یک سال کامل شمسی (ریال)، شامل مزایا، بیمه سهم کارفرما، عیدی و سنوات» (new
request, pay box, request view).

## Who a request waits for, and the deputies (10.5i; P10-D18, answered by the employer on 2026-12-30)
- The path column of the list and the stage in the view say `waiting_for` in plain words; `null` says nothing. A missing decider (`DEPUTY_MISSING`,
  `STAGE_HOLDER_MISSING`) is said in the colour of a problem, because the request then waits until somebody is named.
- «تصمیم» is offered to the holder of the stage and, when the server says `DEPUTY`, to a deputy of that stage. The server decides again. A deputy has
  no other permission: page 38 shows him the requests about the person he stands in for, and nothing else (no skills, pay box, runs, names of others).
- **Three deputies (P10-D18, P10-D20).** Production, HR and management stage, each with its own permission in `DEPUTY_PERM` (`lib/payDeputy.ts`) and `PERM10`.
  The texts are built from the name of the stage's holder.
- The line below the list says what it holds: the own stage, the requests as a deputy, or both for somebody who has both (REV-1577). A reader of pay
  sees all requests; if he is a deputy as well, the line says so.
- Page 46 states the rule before sending, in both orders (REV-1566, REV-1611): when the role of a deputy is chosen, that the person holds none of the three
  stages; when a role with a stage is chosen, that the person is no deputy. Each with the reason and the way out; only for the whole factory, as the server does. The page
  does not look up the roles of the person; the server refuses the second of the two assignments (`PAY_DEPUTY_HOLDS_STAGE`, 10.3p). The text of that refusal is in `REASON10`, so every
  page that gets the code shows it: why, that nothing was stored, and to name somebody else or take the other role away first.
- Names of the roles and their permissions come from the server (`name_fa`, `description_fa`); page 46 shows them as every other role.
- Page 46 and page 39 (`lib/payDeputy.ts`): a role with one of these permissions is never approved by the owner alone, so «تأیید اولیه نخستین دارنده» is not
  offered and the text says that a second person approves it. The page asks for the assignment and the roles; if it may not read them, the
  button stays and the server refuses. A scope other than GLOBAL gets a warning, because it has no effect.

## Cancelling an approved change (10.5i; P10-D11, answered by the employer on 2026-12-30)
- «درخواست لغو» for `hr.payroll_request.create`, when the change is APPROVED, starts after today in Tehran and has no open cancellation; a reason is needed.
- **Today is the server's (REV-1578).** It comes from `last_seen_at` of `GET /auth/session`, read with each list (the source of REV-1551), so the date of this
  computer changes nothing. If it cannot be read, the button is offered for every approved change without an open cancellation, no days are counted, and the server decides.
- «تصمیم لغو» for the owner, or the deputy when `waiting_for` is `DEPUTY`; note and fresh MFA. The two answers are written out («تأیید لغو؛ تغییر حقوق اجرا
  نمی‌شود» / «رد لغو؛ تغییر حقوق تأییدشده می‌ماند»), because a bare «تأیید» could be read as approving the change.
  Nothing is chosen at the start and nothing can be sent until one is, because «تأیید لغو» cannot be undone (REV-1576). The other decisions of phase 10 still start at «تأیید».
- The row, the request and the decision say that asking stops nothing, and on which day the change starts. Waiting cancellations stand first in the list, with the days that are left (REV-1530);
  nobody is notified.
- On a phone (up to 640 px) the columns with the state are out of sight, so a short mark stands under the name: that a cancellation waits and from when the change
  starts, that no deputy is named, or that nobody can decide (REV-1580). Wider screens do not show it.
- Reason and note are pay texts: only in the logged view, under the same rules as the amount. The dialogs of the decision point to the view.
- Every step sends the version of the list row; after a step, a 412, a 404 or a `PAY_CANCEL_*` refusal the list is read again.

## Pay requests in the decision inbox (10.5l; REV-1530, server part 10.3t)
- Page 39, tab «تصمیم‌های منتظر من» (`DecisionInbox.tsx`): `PAY_CHANGE_DECIDE` and `PAY_CANCELLATION_DECIDE` show the kind, the number and the time, and lead to page 38, which asks
  for the code itself. The answer has no requester for them, so there is no such line; whom it is about is said on page 38 only.
- `hr.payroll_request.decide` opens the page and the tab, also for a deputy. After a decision on page 38 the inbox is read again.
- A kind or a record the page does not know is called «تصمیمی از نوع دیگر», without its code and without a link.

## Estimated times (10.5i; DEC-011, item 7)
`estimated_time` true = «زمان تخمینی», null = «نوع زمان ثبت نشده», false = nothing. At the estimate and on an offer the badge opens its explanation (keyboard
and touch); in the lines and the list it is a label (never on a material line, which has no time, REV-1579): the estimate or offer that the row opens explains it, and so does the help of the page. It closes no button and changes no figure.

**Time of a style group (10.5k; DEC-011, item 6).** A line with `style_time_group_id` has the label «زمان استاندارد گروه», the words of page 20, beside «زمان تخمینی» when both apply; a line below
the table explains it. Estimates in a list and offers do not have it: the API sends it with the lines only, so a reader without the breakdown does not see it.

## Pay (`src/lib/payReveal.ts`)
- A value exists only in the state of the mounted box. It is never a query or mutation cache entry, and it has no query
  key, URL, title, storage or console line. An answer that breaks the contract gives a general error without its body.
- Asking needs a purpose (3+ characters) and the server wants a fresh MFA. The box says that the view is logged.
- It is dropped after 30 seconds (`PAY_VISIBLE_MS`), when the tab is hidden or the screen locked, before printing, on
  every route change, on logout or a lost session, and on unmount. An answer that arrives later is thrown away.
- A window that only loses the focus shows nothing but keeps the value until its time is over. A native MFA or date
  dialog therefore does not cost a second logged view.
- The request list is read only after a click. The form of a new request clears the typed amount when the tab is hidden
  and after two minutes; its retry key follows an edit counter, not the amount.

## Names of people and skill groups (10.5d; P10-D14, answered by the employer on 2026-12-24)
HR officer and HR manager see the names of the people and the skill groups, the cost officer the skill groups; view only.
- Source, the first that is open: `/resources/workforce` and `/engineering/resource-classes` for a caller with the permission of these modules; else
  `/hr/members` and `/hr/skill-groups` (`hr.skill.read`); else `/costing/skill-groups` (`costing.rate.propose`); else the short id or the typed id.
- These lists have no search and come in the order of the ids: they are read whole (20 pages of 100 at most, never cut) and sorted by name. An inactive
  person is marked «(غیرفعال)» wherever a person is shown or chosen, also in the decision on a pay request (REV-1373); an inactive group in the pickers.
  **The mark is the only guard:** the server does not look at the status when a certificate, a training or a pay request is made or decided. When the list of
  people cannot be read, the decision dialog says that it is unknown whether the person is active.
- Certificate: the list has skill groups only. «گروه ماشین (با شناسه)» switches to the typed id.
- Proposal of a skill level: the approved skills are listed as «person — group». A skill that is not approved keeps its short id.
- 390 px: the actions of a pay request stay at the edge of the list, and one whole request is visible (REV-1269).

## Pick lists of other modules
`RefField` uses the normal picker when the caller holds the list's own read permission. Without it, or after a 403, it
names the missing permission, offers the records the PHASE_10 answers already contain and takes the id.

| Page, field | Permission | Roles without it (matrix v10.1) |
|---|---|---|
| 34 «مبنای دیگر» | `costing.estimate.manage` | none: only this role calculates |
| 34 machine group of a new rate card | `engineering.opc.read` | cost_officer (skill groups: open) |
| 34 material and unit of a price; material names | `material.master.read` | supply_manager, cost_officer, finance_manager (supply_officer has it) |
| 38 people | `resource.workforce.read` or `hr.skill.read` | none |
| 38 skill groups | `engineering.opc.read` or `hr.skill.read` | none |
| 38 machine group of a certificate | `engineering.opc.read` | hr_officer, hr_manager |
| 34 customer of a quote | `identity.customer.read` | none: both commercial roles have it |
| 35 lineage rows | read permission of each source module | rows are only counted, «قابل دیدن نیست» |

## Errors
`useAction10` keeps the Idempotency-Key while the outcome is unknown (no answer, 5xx, 429, MFA asked, still in
progress). The server stores a definite 4xx and would replay it, so that ends the key. 409, 412, 422, 429 and «no
answer» each have their own next step.
Only a write says «the same request, no duplicate». A read says that nothing has changed; a read of pay says that a repeat
may be recorded as one more view (`RequestKind` in `labels10.ts`). After a 412 the dialog takes the new row version from the reloaded list.

## API gaps seen from the UI
1. Lists come in random id order and have no creation time: the page sorts by date and number and puts the shown
   estimate first.
2. No names in the answers (customer, material, resource class; person outside the pay change requests), only ids. HR and the cost officer
   have own reads for people and skill groups; machine groups and materials stay unnamed for them. The
   list of estimates has no names of their bases.
3. The pay request summary has no requester: a maker sees the refusal only after the decision is sent.
4. No rule or field for «about to expire»; no shift of a person.
5. The metric source and dimension lists are empty, so no metric can be defined: the OK / STALE / lineage views were
   tested with a rewritten answer only.
6. No operation to save a report; `/hr/performance-summary` is not routed.
7. HR has no list of its own runs: a lost answer of a run cannot be looked up by HR (Finance sees the run).
8. `/hr/members` has approved skills only: a level on a skill that is not approved, or no longer, has no group name for HR.
9. A decided request disappears for the production manager; he has no list of his own decisions.
10. (closed by 10.3k: `may_review`)
11. An approval request names the assignment but not its role: page 39 needs two more reads to know that it is one of a deputy.
12. (closed by 10.3q: `mfa_fresh_until`)
13. `hr.pay_change_request` in the list does not say who asked for the change or its cancellation: an owner who did so sees «تصمیم لغو» and is refused.
