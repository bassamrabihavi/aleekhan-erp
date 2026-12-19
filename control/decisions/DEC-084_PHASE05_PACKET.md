# DRAFT packet text — PHASE_05 decisions (questions from step 05.1)

> Asked of the employer 2026-12-19 (chat card). N5-1…N5-10 = DEC-084…DEC-093. Recommendation: option (a) each; DEC-012 (b) provisional. DEC-068: if unanswered after 2 h, the recommendations apply as PROVISIONAL.

Draft written by the implementer for the orchestrator (step 05.1, 2026-12-19, machine `cloud-vm`). It follows the
format of `control/decisions/DEC-010_PACKET.md` / `DEC-069_PACKET.md`; the orchestrator copies it to
`control/decisions/` (the implementer may not write there), assigns ids to the new proposals (next free id DEC-084),
fills in the asked time and the DEC-068 deadline, and translates it for the employer — **one question at a time**
(CLAUDE.md report rule), starting with the ones that block (order below).
Background and evidence: `docs/discovery/PHASE_05_DECISION_INPUTS.md` §1–§8; conflicts in
`docs/discovery/PHASE_05_DISCOVERY.md` §3.

Asked: `<YYYY-MM-DD HH:MM UTC>` (`<Tehran time>`). DEC-068 default: if unanswered by `<asked + 2 h>`, the
recommendation is applied as `PROVISIONAL (DEC-068 default)`. Every recommendation below decides only **how** plans,
calendars and approvals work; it contains **no factory number** (no shift time, headcount, holiday, SWU value, line or
machine), it can be reversed without data loss, and with today's data it produces **no firm delivery commitment**.
Not defaultable (needs the employer's own word): the real calendar values (§A questions), the DEC-011 method-sheet
signature, Gate acceptance.
Blocks: 05.2–05.5 can be built with all of them open (blocked operations answer 409 `RULE_NOT_APPROVED`); the PHASE_05
Gate on real data needs DEC-013 values, the method sheet (DEC-011) and N5-1/2/3/4/6/8.

Suggested order of asking: 1) N5-1 roles, 2) DEC-013 + DEC-034 calendar (+ questions A), 3) N5-2 firm-commit rule,
4) N5-3 people, 5) N5-4 machines, 6) N5-6 forecast, 7) N5-8 transfers, 8) DEC-014 FastTrack (+ questions C),
9) DEC-012 SWU, 10) N5-5, N5-7, N5-9, N5-10, 11) the DEC-011 method-sheet date.

## N5-1 (P0) — who may plan, approve and apply
Today: no role holds any planning permission (deny by default).
- (a) New roles: planning manager (approves programs, scenarios, transfers, FastTrack), maintenance officer (machines and
  downtime), line supervisor (proposes only, own line); planning officer prepares and applies; production manager
  approves calendars, skills and machine slots; management reads. A planner never approves his own plan.
  **Recommended.**
- (b) No new roles: the planning officer approves his own plans. Not recommended (no second pair of eyes on a delivery
  promise).
- (c) The owner approves everything. Not recommended (admin ≠ business approval, DEC-003).
What is blocked while open: every planning page and action.

## DEC-013 + DEC-034 (P0 / P1) — the factory calendar and the two rotating shifts
Today: the system has no factory calendar; the factory's shift times, breaks, days off, holidays and crew rotation were
never supplied. Without them the system cannot know how many working minutes exist.
- (a) The calendar is entered in the system by production (later HR) — shifts, breaks, working days, rotation of the
  crews, holidays — and approved by a second person. Until a calendar is approved, capacity shows «تقویم تأییدشده
  ندارد» and no plan can become a firm commitment. Overtime is not planned until you give a rule. **Recommended.**
- (b) You give the values now and the developer loads them once.
- (c) The system uses a generic calendar. Not allowed (invented numbers).
Questions (one by one, the answers are typed into the calendar screen): shift start/end times; breaks and whether they
count as work; working days and days off; how the two shifts rotate and how many crews; what «۱۰/۱۲ نفر» refers to (per
shift, per line, total?); which lines and machines work two shifts; holiday list and who keeps it; overtime rules; who
approves the calendar.
What is blocked while open: approving a calendar, and therefore any firm commitment.

## N5-2 (P0) — when a plan may become a firm delivery commitment
Today: the planner can try scenarios; nothing becomes a promise automatically.
- (a) Only an approved "commit candidate" scenario whose result is feasible (optimal or "feasible, not proven optimal" —
  the gap is shown), with unchanged inputs, an approved calendar, an approved time standard for every operation, a
  released technical package and approved skills / machine slots, and no estimates. The planning manager approves, the
  planner applies. Every date carries the labels «مواد / کیفیت / پیشرفت کار هنوز بررسی نشده» until phases 6–8 add
  those checks. Other serials get a tentative date, never a firm one. **Recommended.**
- (b) Same, but only a proven-optimal result may be committed (large plans may never commit).
- (c) Same, and also require material checks — not possible before phase 6 (no firm commitment at all in phase 5).
What is blocked while open: turning a scenario into the committed schedule.

## N5-3 (P0) — people as planning resources (before the HR module)
Today: there is no list of people for planning; HR comes in phase 10.
- (a) A planning roster: one entry per person (name or a code / nickname — your choice), home line, crew, skills
  (trained / learner, valid until) confirmed by a second person, planned absences (leave / training / other, no
  reason). No salary, contract or contact data. Names visible only to planning, supervisors and production.
  **Recommended.**
- (b) Only head-counts per line and shift (no individual persons): simpler, but "no person double-booked" and "skill per
  person" cannot be checked.
- (c) Wait for HR (phase 10): no person planning in phase 5.
Question: real names or codes in the roster? Who confirms a person's skill?
What is blocked while open: the roster, skills and absences.

## N5-4 (P1) — machines and breakdowns (page 51, phase-5 part)
- (a) A maintenance officer (or the production manager, if there is no maintenance person) registers each physical
  machine once (shared machines are one machine for all lines), records breakdowns / service and releases the machine;
  parallel stations of a machine are approved by the production manager. Maintenance orders, spare parts and
  calibration come in phase 7. **Recommended.**
- (b) Planning registers machines and breakdowns itself.
- (c) No machine list in phase 5 (machine double-booking cannot be checked).
Questions: list of lines and shared machines; who records breakdowns today?
What is blocked while open: registering machines and approving their stations.

## N5-6 (P0) — forecast and firm orders must not be counted twice
- (a) A firm order consumes the forecast of the same program, period and product (and same style / customer when the
  forecast names them), oldest first; beyond the forecast it counts once as firm. Example: forecast 10000 + order 2000 →
  demand 10000 (8000 forecast left). **Recommended.**
- (b) Same, but an order may also consume a neighbouring period's forecast (you give how many periods).
- (c) No automatic consumption; planners reduce forecasts by hand.
What is blocked while open: applying the consumption (preview works).

## N5-8 (P1) — moving people or machines between lines
- (a) The planning manager approves after the system shows the loss on the donor line, the gain on the receiving line
  and the net effect; the donor line's supervisor is notified and may object. **Recommended.**
- (b) Same, plus the donor supervisor must co-approve.
- (c) The planner decides alone.
What is blocked while open: approving a transfer.

## DEC-014 (P1) — FastTrack without starving other orders
- (a) A planner asks FastTrack for a serial with a reason; the planning manager approves after seeing which other orders
  slip and by how much; FastTrack work is limited to a share you set, waiting orders gain priority over time, and the
  frozen part of the plan is never moved. Until you give the limit and the freeze period, FastTrack can only be tried
  in "what if" scenarios. **Recommended.**
- (b) FastTrack always first, watched by hand.
- (c) No FastTrack in phase 5.
Questions: is FastTrack used today, who decides it, is there a limit, how many days ahead is the plan frozen?
What is blocked while open: approving FastTrack.

## DEC-012 (P0) — SWU (standard work unit)
Today: SWU = 60 approved standard person-minutes is only a proposal; rework / setup credit is not defined; crediting
completed work happens in phase 7.
- (a) Approve 60 person-minutes per SWU now, show SWU in phase 5 only as a converted view of approved minutes; decide
  rework / setup credit before phase 7.
- (b) No SWU in phase 5: load and capacity shown in person-minutes and machine-minutes; decide SWU before phase 7.
  **Recommended as the default**; (a) if the production manager confirms 60.
- (c) Another definition (you give it).
Also asked: may DEC-012 (or its rework / setup part) move from the phase-5 Gate to phase 7?
What is blocked while open: nothing in phase 5 except SWU figures.

## N5-5, N5-7, N5-9, N5-10 (P1 / P2) — short questions
- N5-5 scheduling priorities: rank «fewer late orders», «less total delay», «fewer changes to the current plan»
  (important customers first only if you want it); freeze period; until then scenarios run with a labelled technical
  default and cannot be committed. Recommended (a).
- N5-7 programs: are season / month / week Jalali periods, which day starts the week, is a "campaign" needed; programs
  approved by the planning manager. Recommended (a).
- N5-9 one serial on two lines: not in phase 5; comes with batches in phase 7. Recommended (a).
- N5-10 cancelling a released order: stays blocked until phase 7 (work-in-progress handling); phase 5 only shows the
  capacity effect. Recommended (a); (b) allow it now for serials not started.

## DEC-011 follow-up — the time-study method sheet
Not a new decision: DEC-011 (a) keeps time standards unapproved until Engineering + Production sign a one-page method
sheet. Until then **no operation has an approved time**, so phase 5 can show plans only as «بدون زمان تأییدشده — فقط
سناریو». Question: when will the sheet be signed, and by whom?

## Later phases (for information, no answer needed now)
DEC-015 (stock meaning), DEC-016 (Rahkaran snapshot validity), DEC-017 (unit conversion table) and DEC-033 (tool
fabrication supply) stay in phase 6; phase 5 shows gross material needs only and marks every date «مواد هنوز بررسی
نشده». The unit mechanism (pair / piece, approved conversions) already exists from phases 2 and 4.
