# DRAFT packet — PHASE_10 decisions (step 10.1, 2026-12-22)

Temporary ids `P10-D*`; real DEC numbers are assigned later. Evidence: `PHASE_10_DISCOVERY.md` §3. Every
recommendation decides only **how** the system works and contains no factory number. Questions go to the employer one at
a time. Defaults under DEC-068 are applied only after the question was asked and two hours passed.
**Never defaulted:** the names of people who may see pay, and every rate, price, margin, target or validity period.

Official numbers were assigned by the PHASE_06 thread on 2027-01-02 (its commit 5d015c14) and stand in the headings below.

## DEC-022 (P0) — who may see individual pay, and who approves a change
Asked by card 2026-12-22 16:38 UTC. **Answered by the employer in the thread 2026-12-22 16:47 UTC:** «مالک بغیر از مالی هم بتواند ببیند».
Applied as (a) plus the owner: HR, the named approvers and the owner see individual pay; Finance does not. The words could
also mean "Finance and the owner"; the narrower reading was applied and told to the employer. **Confirmed by employer card 2026-12-24 07:20 UTC: Finance does not
see individual pay.** To be copied to the shared
decision log when numbers are assigned. Still open: the names of the approvers. The options as asked:
- (a) Only HR and the approvers the employer names. A change goes through the line manager's review, HR, then management;
  nobody decides twice. Finance, system admin and supervisors do not see individual pay. The owner sees it only if he
  gives himself the approver role, and that is recorded. Every view is logged. **Recommended.**
- (b) No individual pay in the system; page 38 keeps skills and training only. Safest, but the phase's pay part is
  dropped.
- (c) The owner and Finance also see all pay.
Difference to know: the handoff role table lets Finance read an "approved payroll subset"; (a) removes that, because
pricing uses rates, not salaries. Blocks: use of every `hr.payroll*` operation. Follow-up if (a) or (c): names of the people.

## DEC-021 (P1) — how labour, machine and overhead are priced
**Answered by employer card 2026-12-22 17:29 UTC: option (c)** (labour rates computed from real pay), not the recommended
(a). Machine and overhead rates are still entered. The options as asked:
- (a) Finance enters a rate per person-minute for each skill group, a rate per machine-minute for each machine group, and
  overhead with a named driver; a second person approves; each rate has a start date. Labour rates are not computed from
  salaries. **Recommended.**
- (b) One average labour rate for the factory. Simpler, less accurate.
- (c) Labour rates computed from real salaries. Can reveal pay in small groups.
**Overhead, answered by employer card 2026-12-23 07:37 UTC: per labour minute.** Finance enters one overhead rate per minute
of labour, a second person approves it. Rejected: a percentage of the material cost; per machine minute; not charged for now.
**Set-up time.** Asked by card 2026-12-23 20:38 UTC: once per order (recommended), per production batch, or not charged.
Applied by the DEC-068 default 2026-12-24 00:16 UTC: **once per order.** **Final: approved by the employer 2026-12-24 08:23 UTC** (his general approval of everything applied as provisional).
**Tooling, packaging, waiting and fixed order cost.** Asked by card 2026-12-24 00:17 UTC: part of the overhead rate
(recommended), each separately, or not charged for now. Applied by the DEC-068 default 2026-12-24 02:59 UTC: **part of the overhead rate.** **Final: approved by the employer 2026-12-24 08:23 UTC** (his general approval of everything applied as provisional).

### Built in 10.3c — our own choices until the employer answers
1. **Set-up:** every operation with set-up minutes is set up once per order, labour and machine, whatever the quantity. The cost is
   spread over the ordered quantity, so a small order is dearer per unit. Set-up minutes that nobody measured are a named
   problem, not zero.
2. **The minutes of set-up labour count for the overhead**, because the answer was «به نسبت دقیقه کار» and set-up is work of people too.
   Without this, the overhead of set-up work would fall on the running minutes of other orders. Finance must therefore divide
   the yearly overhead by **all** labour minutes, set-up included, when it works out the rate.
3. **«در نرخ سربار»:** tooling, packaging, waiting and fixed order cost have no line and no amount of their own, also not zero; the
   estimate names them. **Finance must include these costs in the overhead rate it enters**, or they are missing from every
   price. The system cannot check this. A fixed cost of an order is then charged by minutes, not once per order.
4. Packaging material that is a line of the BOM is still charged as material. It must not be in the overhead rate as well.
5. Work minutes of a person or a machine that were measured on a waiting operation are not waiting: the estimate names them as a
   problem until engineering gives the operation the right kind.
6. An estimate keeps the rule it was calculated with (`p10-standard-cost-4` from now on); older ones do not change.
7. **Name in a pay request** (REV-1262): whoever may read a request sees the name of the person in the list and in the opened
   request (the label of the roster entry). No new permission; no name in audit, events, logs or stored answers.

## DEC-022, approvers of a pay change
**Answered by employer card 2026-12-23 10:32 UTC: the production manager, then the employer himself.** Performance stage: role
of the production manager. HR stage: HR manager (P10-D1). Final management stage: the owner. The option said that the
production manager sees the amount of the request he decides on; he sees no other pay. Rejected: each person's own supervisor.
Built in 10.3b (matrix v10.1). Our own choices: he sees the amount only while the request waits at his stage; the owner sees requests
at every stage, because he may read all pay. **Not asked yet:** who decides a request about the production manager or about the
owner himself. Today it waits until a second person holds the same role; nobody steps in (matrix document).

## P10-D1 = DEC-171 (P0) — roles
Asked by card 2026-12-23 00:33 UTC. Applied by the DEC-068 default 2026-12-23 02:35 UTC:
**option (a)**, roles only. **Final: approved by the employer 2026-12-24 08:23 UTC** (his general approval of everything applied as provisional).
No person is assigned to a role; who holds each role is asked separately.
- (a) Four new roles: cost officer (proposes), finance manager (approves), HR officer (proposes), HR manager (approves).
  Supply proposes material prices and the supply manager approves them; Commercial drafts quotes and the commercial
  manager issues them. **Recommended.**
- (b) Existing roles only; the owner approves.
Built as matrix v10.0 (`docs/security/PHASE_10_PERMISSION_MATRIX.md`). Our own choices there, to be confirmed: the commercial
manager sees cost and margin, the commercial officer does not; the owner sees pay and metrics, not rates or quotes; the HR
officer sees pay. No role decides the performance and management stages of a pay change until the approvers are named.

## P10-D14 = DEC-180 (P0) — names of employees and skill groups for HR and the cost officer
**Answered by employer card 2026-12-24 07:21 UTC: yes, read only.** HR (officer and manager) reads the names of employees and the
skill groups; the cost officer reads the skill groups only. Nobody of them can change either. Rejected: stay closed.
Built in 10.3e **without** a new permission for the roles and without a migration: `resource.workforce.read` and `engineering.opc.read` would
have opened shifts, lines and accounts of everybody and all OPC contents. Three small reads are used instead (matrix document,
"Names of employees and skill groups"). HR also sees the approved skills of each person, also of people who are no longer active,
because it records skill levels there. The employer was told this on 2026-12-24 and may have it removed.

## P10-D2 = DEC-172 (P1) — currency
**Answered by employer card 2026-12-24 11:33 UTC: (a).**
- (a) Stored in rial; the screen can show toman, always labelled. (b) Rial only.

## P10-D15 = DEC-181 (P1) — current BOM and OPC revisions for the cost officer
Asked by card 2026-12-24 15:05 UTC (REV-1371). Since P10-D13 a new BOM or OPC revision makes a new estimate necessary, and the cost
officer cannot read either list: he must type ids.
**PROVISIONAL (DEC-068 default), applied 2026-12-24 17:12 UTC without an answer: (a).** A later answer wins.
- (a) He picks the current revision by name and number; no contents. **Recommended.** (b) Stay closed.

### Built in 10.3f — our own choices until the employer answers
1. He finds active styles that have an approved BOM and an approved OPC, with the names of product, style, type and category and the numbers of
   style, BOM and OPC and their revisions. No material, operation, time or quantity.
2. **Replaced revisions are not offered**, although the system still calculates on them for whoever has the id: such an estimate is outdated at
   once and no offer can use it.
3. When he opens an estimate he sees the same names of its stored basis. **Nobody else does:** the finance manager and the commercial roles
   see the ids as before, because the question was about the cost officer only.
4. The list of estimates marks those that are outdated for certain (REV-1374). An estimate without a mark can still be outdated; opening it decides.

## P10-D3 = DEC-173 (P1) — which material price counts
Asked by card 2026-12-24 12:38 UTC. **PROVISIONAL (DEC-068 default), applied 2026-12-24 15:05 UTC without an answer: (a).** A
later answer wins. It is how the pages and the API already work.
- (a) Supply enters a price with its basis (last purchase, supplier quotation or agreed standard) and a validity date; the
  estimate says which basis it used. **Recommended.**
- (b) Always the last purchase price from Rahkaran; needs a purchase export that is not known to exist.

## P10-D4 = DEC-174 (P1) — quotes and margin
Asked by card 2026-12-24 17:12 UTC. **PROVISIONAL (DEC-068 default), applied 2026-12-24 21:06 UTC without an answer: (a).** A later
answer wins. It is how the pages and the API already work.
- (a) Commercial enters the price and the basis of its margin; the system shows price minus cost. Cost and margin are
  visible only with their own permission; the validity date is entered each time. **Recommended.** (b) A fixed margin and validity the employer gives.

## P10-D5 (P1, needed after PHASE_07) — individual performance
- (a) Each person sees himself, a supervisor sees his line, HR sees all; always with quality and stoppages; no ranking and
  no automatic effect on pay. **Recommended.** (b) Line totals only, no individual figures.
Follow-up: who sets targets.

## P10-D6 (P1) — skill levels
- (a) Levels 1 to 5 as HR detail; scheduling keeps using «آموزش‌دیده / کارآموز» from PHASE_05. **Recommended.**
- (b) Scheduling uses the level; needs a minimum level per operation.

## P10-D7 (P1) — first dashboard metrics
- (a) Start with what accepted phases already hold (open orders, commitments, capacity load); add output after PHASE_07,
  quality after PHASE_08, on-time delivery after PHASE_09. Sales collection stays "unavailable". **Recommended.**
- (b) Wait and publish everything together.
Until decided the lists of approved sources and dimensions (`analytics/policy.py`) are empty and every definition is refused.
Follow-up, not asked yet: from which age of its source a stored value is no longer shown as OK. No duration is proposed here;
every answer shows the time of calculation and of the sources.

## P10-D8 = DEC-175 (P0) — hiding the rate of a small skill group
Asked by card 2026-12-22 20:13 UTC with the group size as options: fewer than 3 people (recommended), fewer than 5, or no
hiding. Applied by the DEC-068 default 2026-12-23 00:33 UTC: **fewer than 3 people hidden**
(`SMALL_GROUP_BELOW = 3`). **Final: approved by the employer 2026-12-24 08:23 UTC** (his general approval of everything applied as provisional).
**Successive and overlapping runs (REV-1081), answered by employer card 2026-12-23 06:07 UTC: way (i), hide that rate from
Finance.** The group size alone does not protect a person in a large group: from two rates that cost readers may see, the pay
of one person can be calculated when somebody joins or leaves between two runs, when one member gets a pay rise, and when two
skill groups share members. Therefore a rate, and every cost figure that depends on it, is also hidden from people without the
pay permission when its members or their pay differ from another visible run by fewer people than the threshold.
Rejected: hiding all labour rates; Finance sees all. Labour rate runs may now be built and opened with this rule.
Follows from DEC-021 (c) together with DEC-022 (Finance sees no individual pay).
- (a) The rate of a small group, and figures that reveal it, are visible only to people who may see pay. The smallest
  group size is given by the employer. **Recommended.**
- (b) Everybody with cost access sees every rate, with a warning; Finance can then learn some people's pay.

## P10-D9 (P1) — what counts as pay in the labour rate
**Answered by employer card 2026-12-22 19:59 UTC: option (a)**, full cost to the employer.
**Minutes, answered by employer card 2026-12-23 04:34 UTC:** the attendance minutes of the working calendar, breaks deducted
(520 a day with the present shift). Idle time is not visible in the rate. Rejected: only real production minutes; calendar
minutes times a productivity factor.
- (a) The full cost to the employer: base pay, benefits, employer insurance and year-end provisions. **Recommended.**
- (b) Base pay and benefits only. (c) Base pay only.
Blocks: nothing more; the question of successive runs (P10-D8, REV-1081) is answered too.

### Period of a pay value
No document said whether the pay value HR enters is for a month or a year. Asked by card 2026-12-23 08:00 UTC. **Answered by
employer card 2026-12-23 08:14 UTC: one Jalali year**, not the recommended month. HR enters the full employer cost of a whole
Jalali year; it is divided by the attendance minutes of the whole year. As the option said, the working calendar of the entire
year must be approved before a labour rate run is possible.

### Built in 10.3b — our own choices until the employer answers
Labour rate run (`hr/labour_runs.py`, `hr/disclosure.py`):
1. **Year of the minutes:** the Jalali year that contains the day of the run, for everybody the whole year.
2. **Calendar and crew of a person:** those of the day of the run, applied to the whole year. A person who joined, left or changed
   crew during the year counts with a full year, like the pay value. Without one assignment on that day the run is refused.
3. **Group:** everybody active who has the approved skill on that day, learners («کارآموز») too; a revoked skill does not count.
4. **Missing data refuse the run**, nothing is estimated: no pay in force, no approved calendar for some day of the year (the
   first missing date is named), a short day without hours. Only a person who may see pay is told which members.
5. **Every break is deducted**, also one that counts as work for planning. **Planned absences and leave are not deducted.**
6. **The HR officer starts a run**; Finance proposes and approves the rate. A hidden rate is approved without seeing the amount,
   because it is computed and never typed, and the system says so.
7. **Finance sees the list of runs**: group, day, hidden or not and the general reason; no number of members and no minutes.
8. **Comparison (P10-D8, way (i)), on the real pay** (corrected after REV-1241 and REV-1242). A new run is hidden when at least one
   and fewer than 3 persons stand out in one of these checks:
   - all visible runs together, once as if pay had never changed and once with the real change of each person's pay;
   - the new run against each visible run: one rule (the same percentage, or a percentage and a fixed amount) explains the pay of the
     common members except those few; joiners and leavers count with them. When a percentage explains everybody, or a percentage
     and a fixed amount do so for at least 4 different old pays, and nobody joined or left, the run stays visible.
   Two pays agree within 0.02 % and 1 rial, because raised pay is rounded; the second check is repeated with 0.1 % and 1 % (1 %
   only for a percentage). One person with another percentage than all others hides the run. One person without the rise hides it
   too when the rise of the others follows one such rule; when fixed amounts differ per person it is **not** always hidden
   (REV-1245, limits below). The old pay is decrypted in memory for this. The answer is given when the run is made and never
   changes. For a threshold above 3 every rate would be hidden until that is built.
9. **How a run works** (10.3e, technical): one run calculates at a time, at most 20 seconds, and 6 runs a minute per person; it does not
   hold up other work. If pay, the group, the calendar or another run changed meanwhile, it is refused and can be started again.
Overhead (`costing/pure.py`):
10. Without an approved overhead rate an estimate is incomplete; it is never zero. Set-up labour: see "Built in 10.3c".

Known limits, to tell the employer:
- A calendar changed in the middle of a year: the new revision replaces the old one as a whole, so it must cover the year from its
  first day, or no run of that year is possible.
- A Finance reader who is himself a member of a group knows his own pay. With it, a comparison that concerns 3 persons concerns
  only 2 for him.
- After a hidden run the next runs of the same group stay hidden, until at least 3 persons differ from the visible one.
- **Not covered, to be decided by the employer (REV-1245):** a rise with fixed amounts that differ per person, for example 20 % and an
  allowance per child. If one person gets nothing, both rates can stay visible, and whoever knows the percentage, the allowances
  and who gets them can work out that person's pay exactly. No rule can cover a reader who knows the rise of everybody else,
  except hiding far more rates. Question: acceptable, or hide more?
- Not covered: a rise with a fixed amount when three or more runs must be combined; rounding coarser than 0.02 % when three or more
  runs must be combined; a difference of one person below 0.02 % of his pay.
- Not covered, rare (REV-1301): recognising equal rises can fail when four or more runs must be combined and people are missing in some
  of them. The review found 1 case in 3000 random worlds with pay rounded up to 120,000 rial and 3 in 3000 with rises that are no
  ordinary percentages (such as 8/7); none in 6000 with percentages of at most two decimals.
- More is hidden than necessary, also in groups of up to about 10 (REV-1249). Two runs, random groups, measured by the review: one
  percentage for all: never hidden. 20 % and allowances for 0 to 3 children: hidden for 99 % of the groups of 3, 95 % of 5, 61 % of 7,
  27 % of 10, 5 % of 15. Own rises of 15 to 25 %: 100 %, 47 %, 6 %, 1 %, 0 %.
- If only one or two people of a group get a rise, or one or two join or leave, its next rates are hidden. Single rises
  spread over the year can therefore hide a large part of the monthly rates; one run a year after the general rise hides few.
- `COMPARISON` itself tells Finance that few persons differ from a visible run; never who or how much.
- Finance can estimate: an average of a group of similar people is close to the pay of each.

## P10-D13 = DEC-179 (P1), offers on an outdated estimate
Asked by card 2026-12-24 02:59 UTC: after a price, BOM, OPC, standard or rate was replaced, may a new offer still be issued on
the old estimate? No, a fresh estimate is needed (recommended); yes with a warning; yes without one (today's behaviour).
Issued offers never change. **Answered by employer card 2026-12-24 04:37 UTC: no, a fresh estimate is needed.**

### Built in 10.3d — our own choices around the answer
1. **Outdated** = a calculation today would use something else: the style revision (or its style, product or type) is not active, BOM
   or OPC is not the approved one, another time standard, rate, material price or unit conversion counts, a price has passed its
   last valid day, or the calculation rule of the system has changed. The same revision on a later day is no change. A new
   revision with the same amount is one: only the replacement counts, never the amount.
2. **The technical package is not a kind of its own**, because a calculation does not use it. It pins BOM and OPC, and a change of these
   is seen there.
3. **Checked four times:** review of the estimate, and draft, review and issue of the offer. Issue decides, under lock and with today's
   date in Tehran. So an old estimate can also not be reviewed any more, only read.
4. **The refusal names only the kinds.** Every rate is just "a rate", so nobody learns that it was a labour rate or that it is hidden.
   Whoever opens an estimate sees the same kinds as an early warning, also the commercial roles that see no amounts.
5. **Together with P10-D10:** after the last valid day a new estimate is needed even if nothing has changed. Before it, a valid offer can be
   renewed on the same estimate only while nothing has changed, and only once (10.3r, second part of DEC-176).
6. **Inactive customer:** no offer is drafted, reviewed or issued for a customer who is not active, as for orders since PHASE_02
   (`MASTER_NOT_ACTIVE`). An offer already issued to him stays valid; whoever may issue can withdraw it.
7. Not checked: whether a price ends **during** the validity of the new offer. Issue looks at today only.

## P10-D10 = DEC-176 (P1) — fresh prices after an offer has ended
Asked 2027-01-02 05:56 UTC. **ANSWERED by the employer 2027-01-02 07:20 UTC: (a), for the same customer and style.** State: as built. The
second question below (REV-1084) was asked 2027-01-02 09:22 UTC with three options: renew once (recommended), without limit
(as built), or never without a fresh estimate. Not answered within two hours: **renew once is PROVISIONAL (DEC-068 default), applied
2027-01-02 13:20 UTC; a later answer wins.** Built in 10.3r (server). The first renewal still needs unchanged prices, rates and recipe.
The question: after the last valid day of an offer, must a new offer to the same customer be based on fresh prices?
- (a) Yes, for the same customer and the same style revision, whichever quote the new offer belongs to. The estimate must be
  dated and calculated after the last valid day. This also holds after an offer that was withdrawn, once its last valid
  day is over. **Recommended (strict).**
- (b) Only for a new revision of the same quote. A second quote for the same customer could then repeat the old price.
- (c) No; whoever issues the offer decides.
Consequence of (a): the estimate is calculated and reviewed again, also when no price has changed. Another customer or
another style is not affected. Changing it later is one condition in `costing/quotes.py`; no stored offer changes.
Second question, about the time **before** the end (REV-1084): may an offer that is still valid be replaced by a new one at the
old prices, with a later last day? Before 10.3r it could be repeated without end. Options: once (the default in force), without
limit, or never without fresh prices.

### Built in 10.3r — our own choices, the default does not name them
1. A **renewal** is an offer with a later last valid day than the offer issued just before it for the same customer, style revision **and quantity**, on figures from before that offer. A corrected price until the
   same or an earlier day is not limited, and first offers for several quantities are not renewals of each other (10.3s, REV-1622). An offer for a slightly different quantity is therefore not caught;
   accepted for now, because every offer still needs unchanged prices, rates and recipe.
2. It holds over all quotes of the customer. Withdrawn offers count, and a far last day that was withdrawn or replaced does not switch the rule off (10.3s, REV-1623).
3. The next renewal needs an estimate calculated **after** the last renewal was issued; one calculated between the first offer and its renewal is not enough. A fresh estimate starts a new round: one offer, one renewal.
   Two consequences: after an offer was shortened, going back to the old day is a renewal; and a renewal issued with too early a day by mistake needs a fresh estimate to be corrected to a later one.
4. How long one renewal may be is not limited; a longest validity is a value the employer has not given (P10-D4).
5. Changing it later is one value, `RENEWALS_WITHOUT_FRESH_ESTIMATE` in `costing/policy.py` (1 = once, None = without limit, 0 = never). The engine guards it, not the database, as for ended offers.

## P10-D11 = DEC-177 (P1) — cancelling an approved pay change before it starts
Asked 2026-12-30 14:42 UTC. **ANSWERED by the employer 2026-12-30 16:14 UTC: (a), until the start date, with a reason and the owner's approval.**
State: built in 10.3m (server). **Before: not possible.** An approved change with a later start date took effect on that day; a mistake could only
be corrected by another change with a later start date.
- (a) Allow it until the start date, with a reason and the approval of management. **Recommended (reviewer).**
- (b) Keep it as it is.
Consequence of (a): a new end state of the request and a place for the reason, so a migration of the pay tables.

### Built in 10.3m — our own choices, the answer does not name them
1. "Before the start date" = the last possible day is the day before, in Tehran time, for asking **and** for approving. If nobody decides in time, the change takes effect;
   nobody is told that it is urgent (see "Nobody is told" below).
2. Any HR officer may ask, not only the one who made the request; nobody for himself.
3. The owner may approve the cancellation of a change that he approved himself. Who asked for the change does not decide, neither for nor against it.
4. About the owner himself: his deputy (P10-D18) or another owner. Without one it waits (`DEPUTY_MISSING`) and the change takes effect on its day.
5. A refused cancellation leaves the change approved; HR may ask again. HR cannot take a cancellation back, the owner can only refuse it.
6. It also works for an inactive person. This is the way to stop a change that was approved before he left (P10-D12).
7. Only this one change ends. Another approved change of the same person, before or after it, stays.

### Nobody is told that a request or a cancellation waits (REV-1530) — not built, for a later step
The system sends no message of any kind; a notification table was planned in PHASE_01 and never made. What exists, and why 10.3n did not use it:
- **"Decisions waiting for me"** on the approvals page (`GET /me/decision-inbox`, 02.5) is the right place. It asks at each opening what the signed-in person may
  decide, so it needs no list of names and nobody has to clean it up. Its items have room for what is harmless: kind, request number, time. Missing:
  1. Two kinds (a pay change waits; a cancellation waits) in the contract `openapi-draft.yaml`, which allows only the four kinds of PHASE_02 and only CU-, SO- and CR- numbers, not PR-. That file was closed for 10.3n.
  2. The page: it would print the raw code of an unknown kind and link it to the code rules. So the server part must not come before the page part.
  3. The feed opens without a fresh MFA, the list of pay changes only with one. Our proposal: show kind, number and time, and leave the requester empty. **The number tells the decider
     that a pay change waits, nothing else**; not about whom and not how much. The security review has to accept that.
  4. The query must leave out requests about the reader, his own requests and those he already decided at an earlier stage. `hr.pay._waiting` leaves out only the first.
- **Tasks** (PHASE_01) go to a named person, unit or position, carry a free text and are seen by others; somebody would have to choose the person, and a request about that person could reach him. Not suitable.
- **The approval requests of PHASE_01** are themselves the decision, and the **warnings of the job timer** go to the operators, who must not learn of pay changes. Not suitable.

It would still be seen only by somebody who opens the page. A message outside the system (e-mail, SMS) is a decision of its own and is not proposed here.
Until then the page of pay changes can help with what the list already gives (`effective_from`, `cancellation_open`, `waiting_for`): open cancellations first, with the days left.
Asked 2027-01-02 13:17 UTC: is the line on the approvals page enough as a reminder? Options: yes, also SMS or e-mail, or no reminder. Not answered within two hours: **yes is PROVISIONAL (DEC-068 default), applied 2027-01-02 16:25 UTC; a later answer wins.** Kind, number and time only; built in 10.3t and 10.5l.

## P10-D12 = DEC-178 (P2) — pay change of an inactive person
Asked 2026-12-28 15:03 UTC. **ANSWERED by the employer 2026-12-30 13:19 UTC: (b), refuse it.** State: built in 10.3k (server).
- (a) Allow it, but show the approvers a warning that the person is inactive (this was our recommendation).
- (b) **Refuse it. Chosen.** A settlement or correction after the person has left is then not possible in the system.
- (c) Keep it as it was (allowed without any notice).

### Built in 10.3k — our own choices, the answer does not name them
1. "Inactive" = the entry in the roster is not ACTIVE at that moment. No new state and no leaving date.
2. Refused: a new request, its submission, and each approval, also when the person became inactive in between. Rejecting a
   waiting request and withdrawing a draft stay possible, so nothing hangs. A submitted request that nobody decides stays open.
3. If the person is active again, the same request goes on where it was.
4. **A change that was fully approved before stays approved and takes effect on its start date**, though the person is inactive then. The pay record is
   written; it counts in a labour rate only if he is active again. It can be stopped by cancelling it (P10-D11, 10.3m).

## P10-D16 = DEC-182 (P1) — who reviews an estimate whose amounts are hidden from Finance
Asked 2026-12-24 21:24 UTC. No answer in two hours, so option (a) was applied on 2026-12-24 23:25 UTC: **PROVISIONAL (DEC-068 default)**.
It came after the general approval of 08:23 UTC, which does not cover it. A later answer of the employer wins.
The question: a labour rate that would reveal one person's pay is hidden from Finance, with every amount that depends on it. The finance
manager would then approve an estimate without seeing its total.
- (a) The owner reviews such an estimate, the finance manager all others. **Recommended, applied.**
- (b) The finance manager reviews it without seeing the amounts (the behaviour before this decision).
Consequence of (a): the owner reviews these estimates only, and reads all of them (item 3 below); maker is still not checker. State: built in 10.3h (server; the page follows).

### Built in 10.3h — our own choices until the employer answers
1. "Hidden" is the test that hides the amounts from the role finance manager, asked again at the moment of the review.
2. A person with both roles may review both kinds, never an estimate he made himself. If the owner made it, another holder of
   the owner role has to review it.
3. **The owner sees every estimate with total, unit cost and lines.** This is our reading of the provisional option (a), not a separate answer of
   the employer: whoever decides on the amounts has to see them, and he said on 2026-12-22 that the owner sees individual pay. He got
   `costing.estimate.read`, `costing.margin.read` and `costing.breakdown.read` besides the review; going back removes all four. Amounts with a
   hidden rate are shown to him after a fresh MFA only, and each time is logged. His review of such an estimate needs the same fresh MFA (10.3k).
4. The offer on such an estimate is unchanged: the commercial manager reviews and issues it without seeing the margin.
5. Who reviews an estimate is shown only to those who read cost (10.3k). The commercial officer does not learn that a rate is hidden.

## P10-D17 = DEC-183 (P1) — second approval for assigning the HR officer role (REV-1204)
Asked 2026-12-24 23:25 UTC. No answer in two hours; option (a) was applied on 2026-12-28 15:05 UTC, when work resumed after the usage
limit: **PROVISIONAL (DEC-068 default)**. A later answer of the employer wins. State: built in 10.3j (server). **Before: the role was active at once.**
The HR officer reads everybody's pay. The HR manager and finance manager roles already wait for a second person, because they hold an
approval permission; the HR officer role holds none and so does not.
- (a) The assignment is active only after a second person has approved it. **Recommended.**
- (b) Keep it as it is: whoever may assign roles opens everybody's pay alone.
Due before a person gets the role.

### Built in 10.3j — our own choices until the employer answers
1. The rule asks whether the role reads individual pay (`hr.payroll.read`), not for its name. A new role with this right waits too.
2. This right is not added to a role that somebody already has: revoke, change the role, assign again with approval.
3. **Somebody besides the owner must be able to approve**, or the HR officer never becomes active: a person with the role `workflow_approver`, or a second owner.
4. Unchanged: the owner may approve the first HR **manager** alone, once (DEC-055), and the HR manager reads pay as well. The answer named the
   HR officer only. **Answered since: it stays, only for the first holder** (P10-D19 (a), the employer 2027-01-02).

## P10-D18 = DEC-184 (P1) — who decides a pay change about the production manager or the owner
Asked 2026-12-30 13:20 UTC. **ANSWERED by the employer 2026-12-30 13:41 UTC: (b), a named deputy.** State: built in 10.3l (server); nobody is named.
Nobody decides a request about himself.
- (a) A second person with the same role. Without one the request waits without end (the behaviour before).
- (b) **A named deputy for each of the two, who sees and decides only these requests. Chosen.** The names are the employer's to give and are
  asked before real pay is entered.
- (c) The stage of the person himself falls away and the other two decide: two approvals instead of three.

### Built in 10.3l — our own choices, the answer does not name them
1. A deputy is a role (`pay_deputy_production`, `pay_deputy_owner`), given to a named user like any other role. It counts only for a request about somebody who holds
   that stage himself, at that stage.
2. Naming him needs a second person. **The owner cannot name his own deputy alone, also not the first one** (the exception of DEC-055 does not apply to these two roles).
   So a person with the role `workflow_approver`, or a second owner, must exist first.
3. A second production manager or owner may still decide too, as before. Whoever is first decides.
4. A request about the HR manager had no deputy. Asked since: he gets one too (P10-D20 (a), built in 10.3n).
5. Without a deputy the request waits and says so (`DEPUTY_MISSING`).
**Still open:** the two names. Limit: the owner can make a second account of his own the approver (P10-D19, way 2); this rule does not close that.

## P10-D19 = DEC-185 (P1) — the owner alone can open everybody's pay (REV-1477)
Asked 2027-01-02 04:28 UTC. **ANSWERED by the employer 2027-01-02 04:32 UTC: (a), only for the first holder.** State: as built, no change. DEC-055 lets the owner approve the FIRST holder of a role with a business approval
himself, once per role and audited. So he can (1) appoint the first `hr_manager` alone, and (2) make a second account the first
`workflow_approver` and approve an `hr_officer` with it.
- (a) Accept it: the owner may read all pay anyway (his own answer of 2026-12-22), and somebody has to be first.
- (b) End the exception for roles that read pay. Then an independent approver must exist before the first HR appointment.
The reviewer recommends (b). It does not close way (2) by itself.

## DEC-011 item 7 — a standard labelled "estimate" (REV-1476)
No question: the signed DEC-011 already requires the label. The cost estimate therefore says which of its lines rest on an estimated,
not measured, time. The price itself is not refused. State: built in 10.3l (server).
Our own choices: the estimate, its lines, the list and each offer carry the label; everybody who may read the estimate or the offer sees it, also the commercial roles. It is stored
with the estimate and does not change when the time is measured later (then the estimate is outdated anyway). Estimates of before say "not recorded".

## DEC-011 item 6 — time of a style group in the cost (built in 10.3o)
No question: the signed DEC-011 and the confirmed DEC-167 let a time stand in for other styles of an approved group, planning uses it, and our database had refused it only "until its rule exists".
Our own choices: the cost takes exactly the time that planning takes. A price may rest on it like on an own time, with the label "estimated" when the source is an estimate. The line names the group. The
day of the group's approval is not compared with the day of the estimate (as for BOM and OPC), the start day of the time is.

## P10-D20 = DEC-186 (P1) — who decides the HR stage for a pay change about the HR manager himself
Asked 2027-01-02 07:22 UTC. **ANSWERED by the employer 2027-01-02 07:26 UTC: (a), a named deputy.** State: built in 10.3n (server); nobody is named. **Before: (b).**
- (a) A named deputy, as in P10-D18: he sees and decides only these requests. **Recommended.**
- (b) A second person with the role HR manager, who then reads everybody's pay. Without one the request waits without end.

### Built in 10.3n — our own choices, the answer does not name them
1. The same rules as P10-D18: a role (`pay_deputy_hr`) for a named user, a second person approves it also the first time, and it counts only for a request about a
   holder of the HR stage, at that stage. The deputy reads no other pay.
2. A second HR manager may still decide too. Whoever is first decides.
3. One person may be deputy for several of the three, but decides only one stage of one request.
   **A deputy holds none of the three stages himself** (10.3p, REV-1566): not the owner, the HR manager or the production manager, also not for another stage. He would decide one stage and then block the other. The system refuses the second
   assignment in both orders. Stricter than needed in two cases (our own choice, not the employer's): with two HR managers one of them could be the owner's deputy while the other decides the HR stage; and a deputy who takes over
   a post for some weeks has to give up his task as deputy first.
4. Cancelling a change of the HR manager is decided by the owner, as for everybody (P10-D11). The deputy of the HR manager has no part in it.
**Still open:** the name.

## P10-D21 (P1) — who reviews the pay access log
Asked 2027-01-02 16:25 UTC. No answer yet; nothing is built. The log names who read whose pay, when and for what purpose, never an amount. Today no page shows it.
- (a) The role security auditor, who reads no pay himself. **Recommended.** The owner names the person later.
- (b) The owner. Nobody then reviews the owner's own reads.
- (c) Nobody for now; reads are still logged.

## Owned elsewhere
SWU scale and rework credit: DEC-012 follow-up, decided in PHASE_07. Time-study method sheet: DEC-011.

## Order of asking
1) DEC-022, 2) DEC-021, 3) P10-D1, then the P1 items when their part is built.
