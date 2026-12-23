# DRAFT packet — PHASE_10 decisions (step 10.1, 2026-12-22)

Temporary ids `P10-D*`; real DEC numbers are assigned later. Evidence: `PHASE_10_DISCOVERY.md` §3. Every
recommendation decides only **how** the system works and contains no factory number. Questions go to the employer one at
a time. Defaults under DEC-068 are applied only after the question was asked and two hours passed.
**Never defaulted:** the names of people who may see pay, and every rate, price, margin, target or validity period.

## DEC-022 (P0) — who may see individual pay, and who approves a change
Asked by card 2026-12-22 16:38 UTC. **Answered by the employer in the thread 2026-12-22 16:47 UTC:** «مالک بغیر از مالی هم بتواند ببیند».
Applied as (a) plus the owner: HR, the named approvers and the owner see individual pay; Finance does not. The words could
also mean "Finance and the owner"; the narrower reading was applied and told to the employer. To be copied to the shared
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
Blocks: a complete estimate. Follow-up: whether set-up and waiting time are charged;
how tooling, packaging and the fixed cost of an order are charged (until then an estimate says it is incomplete).

## P10-D1 (P0) — roles
Asked by card 2026-12-23 00:33 UTC. **PROVISIONAL (DEC-068 default), applied 2026-12-23 02:35 UTC without an answer:
option (a)**, roles only. No person is assigned to a role; who holds each role is asked separately. A later answer wins.
- (a) Four new roles: cost officer (proposes), finance manager (approves), HR officer (proposes), HR manager (approves).
  Supply proposes material prices and the supply manager approves them; Commercial drafts quotes and the commercial
  manager issues them. **Recommended.**
- (b) Existing roles only; the owner approves.
Built as matrix v10.0 (`docs/security/PHASE_10_PERMISSION_MATRIX.md`). Our own choices there, to be confirmed: the commercial
manager sees cost and margin, the commercial officer does not; the owner sees pay and metrics, not rates or quotes; the HR
officer sees pay. No role decides the performance and management stages of a pay change until the approvers are named.

## P10-D2 (P1) — currency
- (a) Stored in rial; the screen can show toman, always labelled. **Recommended.** (b) Rial only.

## P10-D3 (P1) — which material price counts
- (a) Supply enters a price with its basis (last purchase, supplier quotation or agreed standard) and a validity date; the
  estimate says which basis it used. **Recommended.**
- (b) Always the last purchase price from Rahkaran; needs a purchase export that is not known to exist.

## P10-D4 (P1) — quotes and margin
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

## P10-D8 (P0) — hiding the rate of a small skill group
Asked by card 2026-12-22 20:13 UTC with the group size as options: fewer than 3 people (recommended), fewer than 5, or no
hiding. **PROVISIONAL (DEC-068 default), applied 2026-12-23 00:33 UTC without an answer: fewer than 3 people hidden**
(`SMALL_GROUP_BELOW = 3`). A later answer of the employer wins.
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
No document says whether the pay value HR enters is for a month or a year. Asked by card 2026-12-23 08:00 UTC: one Jalali month,
with yearly items as one twelfth (recommended), or one Jalali year. DEC-068 default from 10:00 UTC.

## P10-D10 (P1) — fresh prices after an offer has ended
Not asked yet. **Our own choice until the employer answers: (a), built in 10.3.**
The question: after the last valid day of an offer, must a new offer to the same customer be based on fresh prices?
- (a) Yes, for the same customer and the same style revision, whichever quote the new offer belongs to. The estimate must be
  dated and calculated after the last valid day. This also holds after an offer that was withdrawn, once its last valid
  day is over. **Recommended (strict).**
- (b) Only for a new revision of the same quote. A second quote for the same customer could then repeat the old price.
- (c) No; whoever issues the offer decides.
Consequence of (a): the estimate is calculated and reviewed again, also when no price has changed. Another customer or
another style is not affected. Changing it later is one condition in `costing/quotes.py`; no stored offer changes.
Second question, about the time **before** the end (REV-1084): may an offer that is still valid be replaced by a new one at the
old prices, with a later last day? Today it may: on its last valid day an offer can be renewed on the same old estimate, and
this can be repeated without end. Options: allow it (as built), or ask for fresh prices also for a renewal. No change is
made before the answer.

## P10-D11 (P1) — cancelling an approved pay change before it starts
Not asked yet. **Today: not possible.** An approved change with a later start date takes effect on that day; a mistake can only
be corrected by another change with a later start date.
- (a) Allow it until the start date, with a reason and the approval of management. **Recommended (reviewer).**
- (b) Keep it as it is.
Consequence of (a): a new end state of the request and a place for the reason, so a migration of the pay tables.

## P10-D12 (P2) — pay change of an inactive person
Not asked yet. **Today: allowed without any notice.**
- (a) Allow it, but show the approvers a warning that the person is inactive (settlement or correction of the past).
  **Recommended (reviewer).**
- (b) Refuse it. A settlement after the person has left is then impossible in the system. (c) Keep it as it is.

## Owned elsewhere
SWU scale and rework credit: DEC-012 follow-up, decided in PHASE_07. Time-study method sheet: DEC-011.

## Order of asking
1) DEC-022, 2) DEC-021, 3) P10-D1, then the P1 items when their part is built.
