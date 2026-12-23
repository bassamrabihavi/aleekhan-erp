# PHASE_10 UI notes (step 10.5; pages 34, 35, 37, 38)

Work ahead of the formal start. Design basis: `PHASE_10_DISCOVERY.md` §9, matrix v10.0, `docs/api/phase10-planned.yaml`.

## Routes and guards
| Page | Route | Opens with (any of) |
|---|---|---|
| 34 estimate and quote | `#/pricing`, `#/pricing/estimates/{id}` | `costing.estimate.read`, `costing.quote.read` |
| 34 rates | `#/pricing/rates[/{card}]` | `costing.rate.read` |
| 34 material prices | `#/pricing/material-prices` | `costing.material_price.read` |
| 35 management report | `#/reports/management` | `analytics.metric.read` |
| 37 staff performance | `#/hr/performance` | `hr.performance.read`, `hr.skill.read` |
| 38 skills and pay | `#/hr/skills` | `hr.skill.read`, `hr.payroll.read` |

`#/pricing` leads a role without estimates to the first page of the group that it may read (supply: material prices).
A closed page asks the server for nothing.

## Prototype elements that are adapted
| Page | Prototype | Built | Why |
|---|---|---|---|
| 34 | «تخمین بدون OPC», copied similar sample | not built | rejected (discovery §9) |
| 34 | curve between quantities | bars only for calculated quantities; no figure = dashed bar | no interpolation |
| 34 | تومان | option visible and disabled; every amount says «ریال» | P10-D2 open |
| 34 | cost rows with demo amounts | one row per contract component; a gap has a name; a component with one missing line has no partial sum | never zero |
| 34 | «سرشکن», overhead rows | one row each, «قاعده مصوب ندارد» | DEC-021 follow-ups open |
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
- The page always says «ناقص است و عدد کل ندارد» with the number of reasons. The reasons themselves are in a native
  `<details>`, closed when the page opens: Enter or Space opens it, a screen reader gets its state. The short name of
  each reason also stands in the row of its cost component. The form of the page therefore does not depend on the number
  of reasons (REV-1221).
- The list is generic: a reason code that this version does not know is shown as «علت دیگر» with the code.
- «وضعیت قیمت منابع» is «معتبر» only when every material line has an amount.
- At 390 px the cost table wraps and shows its three columns; it scrolls down inside its panel. The number of lines per
  component is left out there; it is in «ردیف‌های محاسبه».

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

## Pick lists of other modules
`RefField` uses the normal picker when the caller holds the list's own read permission. Without it, or after a 403, it
names the missing permission, offers the records the PHASE_10 answers already contain and takes the id.

| Page, field | Permission | Roles without it (matrix v10.0) |
|---|---|---|
| 34 «مبنای دیگر» BOM | `engineering.bom.read` | cost_officer |
| 34 «مبنای دیگر» OPC; class of a new rate card | `engineering.opc.read` | cost_officer |
| 34 material and unit of a price; material names | `material.master.read` | supply_manager, cost_officer, finance_manager (supply_officer has it) |
| 38 person names and choice, the person's registered skills | `resource.workforce.read` | hr_officer, hr_manager (owner_admin has it) |
| 38 skill / machine group names, group of a certificate | `engineering.opc.read` | hr_officer, hr_manager |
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
2. No names in the answers (person, customer, material, resource class), only ids.
3. The pay request summary has no requester: a maker sees the refusal only after the decision is sent.
4. No rule or field for «about to expire»; no shift of a person.
5. The metric source and dimension lists are empty, so no metric can be defined: the OK / STALE / lineage views were
   tested with a rewritten answer only.
6. No operation to save a report; `/hr/performance-summary` is not routed.
