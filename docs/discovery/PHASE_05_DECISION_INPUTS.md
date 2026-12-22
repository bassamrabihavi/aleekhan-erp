# PHASE_05 / 05.1 — Decision packet inputs (DRAFT): DEC-012, DEC-013, DEC-034, DEC-014, later-phase decisions + new proposals

Status: DRAFT inputs for the orchestrator, who registers new decisions and writes the packets in `control/decisions/`
(draft packet text: `docs/discovery/PHASE_05_DECISION_PACKET_DRAFT.md`). Nothing here decides anything. Every
recommendation is labelled **«فقط پیشنهاد»** (proposal only) and is written so that it is **safe and reversible as a
PROVISIONAL default under DEC-068**: nothing is auto-approved, no calendar, shift time, headcount, SWU value, holiday,
machine or line is invented, and every default keeps a firm commitment impossible until real, approved data exists.
Register rows: `handoff/11_PROJECT_MANAGEMENT/DECISION_REGISTER.csv` l.13 (DEC-012), l.14 (DEC-013), l.15 (DEC-014),
l.16–18 (DEC-015 … DEC-017), l.34 (DEC-033), l.35 (DEC-034). Conflicts (C-146 … C-200) are in
`docs/discovery/PHASE_05_DISCOVERY.md` §3. The next free decision id in the logs is **DEC-084** (DECISIONS_ADDENDUM /
DECISION_LOG end at DEC-083); the new proposals below are numbered **N5-1 … N5-10** until the orchestrator assigns ids.

Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`: no private file was opened. The handoff itself states that the
factory's time, shift and staffing data were **not supplied** (register DEC-013 / DEC-034 "source" column). §6 lists
what must be asked of the employer and what can be read on the work machine (structure and counts only; DEC-028,
DEC-046, DEC-060).

**Which decisions really block PHASE_05** (details in §8):
- Truly blocking for a *firm commitment* (Gate item e) and the Gate: **DEC-013** (+ DEC-034 as its content), **N5-1**
  (permissions), **N5-2** (firm-commit rule), **N5-3** (persons as resources), **N5-4** (machines), **N5-6** (PLAN-01),
  **N5-8** (PLAN-03), and the **DEC-011 method-sheet signature** (no published standard exists, C-169).
- Blocking only part of the scope, safe to build with a PROVISIONAL default: DEC-014 (FastTrack approval), N5-5
  (solver rule set), N5-7 (program approval), DEC-012 (only if the employer keeps its Phase-5 gate).
- Later phases, **not** PHASE_05-blocking: DEC-015, DEC-016, DEC-017, DEC-033 (PHASE_06), N5-9 (PHASE_07), N5-10
  (changes a PHASE_02 refusal).

---

## 1. DEC-012 (P0, gate Phase-5) — official SWU definition and rework policy
**Question.** Is "1 SWU = 60 approved standard person-minutes" the factory's unit, and how are rework and setup credited?

**What the handoff says**
- Proposal: "1 SWU = 60 **approved** standard person-minutes of a **completed** operation; a proposed choice waiting
  for the production manager's approval, not a former factory standard; name / factor configurable with version, never
  rewriting history" (`TC/03` l.32).
- `credited_SCM` = Σ approved std person-min per unit × eligible accepted good quantity per **unique** completion
  event; `SWU = credited_SCM / 60`; "SWU is not calendar time, product count, cost or headcount" (`TC/03` l.33–34).
- Rework: separate route and real time; its SWU credit and costing policy must be approved separately; setup credit
  policy separate and versioned (`TC/03` l.33, l.44; `TC/09` DEC-08 "before KPI/Costing").
- `TC/ENGINE_CONTRACT.json` `swu`: `definition_status PENDING_FACTORY_APPROVAL`, `candidate_scale 60`,
  `rework_credit_policy` and `setup_credit_policy` PENDING. Precedence file: the SWU proposal is not an approved rule.
- Pages 3 and 32 show load / capacity in SWU (C-151); WIP-03 (P0, PHASE_07) "rework credit duplicate → prevent SWU and
  qty double count".

**Options**
| Option | What happens | Consequences |
|---|---|---|
| a — approve the scale for display now, credit policy later | 1 SWU = 60 approved standard person-minutes, version 1, as an owner-approved parameter. PHASE_05 shows SWU **only** as a labelled conversion of person-minutes from **published** standards next to the minutes (load, capacity); rework and setup credit policy stay OPEN and are decided before the PHASE_07 credit ledger (DEC-012 part 2). | Pages 3 / 32 can show SWU as the mockups do; nothing is credited in PHASE_05; the Gate item of DEC-012 is narrowed to the scale. The employer must accept moving the rework/setup part to PHASE_07. |
| b — no SWU in PHASE_05 | Pages 3 / 32 show person-minutes and machine-minutes only; the whole of DEC-012 moves to PHASE_07 (before any credit). | Safest; the mockups' SWU cards are replaced by minute cards (a visible difference from the mockup, needs sign-off). |
| c — a different scale or definition | The employer gives another scale (e.g. based on machine minutes or a family factor). | Needs the employer's number; the system has no default. |

**Recommendation «فقط پیشنهاد»:** **(b) as the PROVISIONAL default, (a) if the production manager confirms the 60-minute
scale.** Reason: (b) needs no number and is fully reversible (adding a derived SWU column later changes no stored data);
(a) uses the handoff's own proposal and is also safe (pure conversion of approved minutes), but the precedence file says
the SWU proposal is not approved by itself, so it should come from the employer's word, not from a 2-hour default.

**Blocks:** no PHASE_05 operation (the contract has no SWU field, pinned by test). The register's Gate link (Phase-5)
blocks the PHASE_05 Gate unless the employer moves DEC-012 (or its part 2) to PHASE_07 — **ask this explicitly**.

---

## 2. DEC-013 (P0) — calendar: shift hours, breaks, skills, holidays, downtime
**Question.** What are the real working windows of the factory (shifts, breaks, working days, holidays, overtime), who
approves them, and how are skills and machine downtime recorded?

**What the handoff says**
- Calendar of person / machine / line: shift, leave, training, service, stoppage, reserved capacity; UTC stored, Jalali
  shown (`TC/03` l.4). `AvailablePersonMinutes` = minutes **really allocatable to production**, working hours, legal
  rest and leave separate; "two shifts does not mean 24 h of machine work" (l.5).
- Shifts rotating and definable; allowed working hours / rest in a **versioned rule table** (l.52). Solver may not
  bypass shift / rest / skill / safety limits (`TC/06` "ایمنی عملیاتی"); without skill or service data no firm plan —
  data in HOLD or labelled estimate.
- `TC/09` DEC-06 (real rotation, people per day, holidays / leave / labour law — HR / Production, "before firm
  capacity"), DEC-07 (shared machines / drying racks: resource ids, real slots, maintenance time — Maintenance +
  Production, "before the solver"), DEC-09 (skill and certification structure — HR + supervisors, "before allocating
  people"). `TC/ENGINE_CONTRACT.json` `explicitly_not_approved`: `operator_calendars`, `worker_certification_rules`,
  `machine_resource_inventory`. The register's source: "factory time data not supplied".
- TC11 (maintenance → zero capacity), TC12 (rotating shifts with breaks and leave → available exactly calendar-effective,
  no double counting).

**Options**
| Option | What happens | Consequences |
|---|---|---|
| a — calendar as approved data, entered by the factory | The system ships with **no calendar content**. Production (interim owner until HR exists) enters calendar revisions: shift definitions in local time, breaks (with "counts as work: yes / no / not decided"), week pattern, crew rotation, exceptions (holidays, closures, short days). A second person (proposal: production manager ≠ maker; HR later) approves with MFA. Capacity answers `NO_APPROVED_CALENDAR` (null, never 0) and no run can be applied until an approved revision covers the horizon. Overtime is not modelled until a rule is given. Skills: per person and skill class, TRAINED / LEARNER with validity, approved by a second person (N5-3). Downtime: recorded by Maintenance (N5-4). | Works with any factory reality; every number has an owner and an approver; nothing is guessed. The employer (or production / HR) must type the calendar once and approve it. |
| b — the employer gives the values in the packet answer, the orchestrator seeds them | The answer (shift times, breaks, days, rotation, holiday list) is entered by the implementer as an approved revision in a migration / seed. | Faster first use; but the approval act is the chat answer, the data is not maintained by its owner in the system, and every change needs a developer. |
| c — use a generic calendar (e.g. one fixed day shift, official holidays only) | A built-in default. | **Not allowed**: invented factory numbers (AGENTS.md "never fabricate a machine time"); violates `TC/06` and DEC-013's own source note. |

**Recommendation «فقط پیشنهاد»:** **(a).** Safe as a PROVISIONAL default: it decides only *how* calendars are entered and
approved, contains no number, and keeps firm commitments impossible until a real calendar is approved. The real
values are asked in §6 A; they are data for the calendar screen, not code.

**Blocks:** `approveCalendarRevision` (409 `RULE_NOT_APPROVED`, DEC-013) and therefore `applyScenarioRun` (no approved
calendar ⇒ `CALENDAR_NOT_APPROVED`). Not blocked: calendar drafting, WHAT_IF runs on draft calendars (labelled), machine
and downtime records, programs, forecast.

---

## 3. DEC-034 (P1) — two rotating shifts mappable to 10 / 12 people; real situation and shift times
**Question.** How do the factory's two rotating shifts actually work, and what does "10 / 12 people" refer to?

**What the handoff says**
- Register DEC-034: "two rotating shifts mappable to 10/12 people; real situation and time of shift"; source "factory
  staffing context, not a time table". `TC/ENGINE_CONTRACT.json` `sources`: "previously in the project conversation: bag
  / belt / pocket routes and two rotating shifts" (no times, no headcount per line).
- Nothing says whether 10 / 12 is per shift, per line, per crew or a total, which lines run two shifts, or how the
  rotation cycles. **These numbers are not used anywhere in this design** — they are the employer's to confirm.

**Options**
| Option | What happens | Consequences |
|---|---|---|
| a — generic model, factory configuration as data | Calendars support N shifts and crew rotation (cycle of days, crew → shift per day); the roster assigns people to lines and crews; the "two rotating shifts / 10–12 people" situation is entered as data once confirmed. | Works for today's setup and for changes (a third shift, a line on one shift) without code. |
| b — hard-code two shifts and crew sizes | Two fixed shifts in code; crew size constants. | Brittle; invents numbers; rejected. |
| c — capacity by headcount only (no persons) | Per line and shift a headcount number; no individual persons. | Simple, but Gate item (a) "zero person overlap" and TC10 (skill per operator) cannot be proven (see N5-3). |

**Recommendation «فقط پیشنهاد»:** **(a)**, merged into the DEC-013 calendar answer. Safe as a default (no number).

**Blocks:** through DEC-013 (`approveCalendarRevision`). Questions in §6 A.

---

## 4. DEC-014 (P1, register PROPOSED) — FastTrack priority and anti-starvation
**Question.** What is FastTrack, who approves it, and how is it prevented from starving the other orders?

**What the handoff says**
- DOMAIN l.12: Planning owns `FastTrackQueue`. PLAN-04 (P1): "FastTrack long-running orders → no starvation and audit".
- Page 3 decision card «تأیید Fast Track سریال …» ("before applying, the effect on other orders' commitments is shown");
  page 31 `priority_mode` "operation-level effect", `freeze_zone` "do not silently move WIP"; 29_36 QA 31 "FastTrack in
  کلاف: the cutting queue does not change without reason and the freeze is respected".
- Nothing defines a cap, an ageing rule or a freeze horizon.

**Options**
| Option | What happens | Consequences |
|---|---|---|
| a — approved FastTrack with impact, cap, ageing and freeze | A planner requests FastTrack for a serial with a reason (and optional end date). Approval (planning manager ≠ requester, MFA) needs a **donor-impact run** that lists which commitments slip and by how much. The solver gives FastTrack serials priority **within** an owner-approved rule set: max share of a resource's horizon for FastTrack work, ageing for waiting serials, frozen operations never moved. Until the rule-set values are approved, FastTrack can be **requested and simulated in WHAT_IF only**; approval answers `FASTTRACK_RULE_NOT_APPROVED`. | Meets PLAN-04 (bounded, audited); the employer must give the cap and the freeze horizon (no default). |
| b — pure priority, manual monitoring | FastTrack always first; planners watch for starvation. | Simple, but fails PLAN-04 ("no starvation") and QA 31 (queue changes without control). |
| c — no FastTrack in PHASE_05 | Only due-date weighting. | Page 3 decision card and PLAN-04 (P1) unmet; the factory's current practice (if any) is ignored. |

**Recommendation «فقط پیشنهاد»:** **(a)** with the values asked in §6 C. Safe as a default: without approved values
nothing is prioritised for real (WHAT_IF only).

**Blocks:** `approveFastTrackRequest` (409, DEC-014). Not blocked: requests, withdrawals, WHAT_IF runs.

---

## 5. Decisions of later phases that touch PHASE_05 (not PHASE_05-blocking)
### 5.1 DEC-015 (P0, PHASE_06) — meaning of free / reserved / QA hold / negative stock
- PHASE_05 touch points: page 30 netting columns («موجودی آزاد مجاز», «رزرو همین برنامه»; QA 30 rows 2–3), the material
  hard constraint (C-164).
- Options for PHASE_05 only: (a) **gross requirement only + `MATERIAL` as an unverified constraint on every
  commitment** (recommended «فقط پیشنهاد»); (b) use the Rahkaran snapshot `ListData` as free stock now — not allowed
  before DEC-015/016 (stale snapshot shown as live, R-12); (c) hold the PHASE_05 Gate until PHASE_06 — reorders phases.
- Blocks in PHASE_05: nothing (netting renders LATER). DEC-015 itself stays a PHASE_06 decision.

### 5.2 DEC-016 (P0, PHASE_06) — Rahkaran snapshot validity and re-import
- PHASE_05 touch point: none beyond showing `as_of` of the material master (PHASE_04) on the gross requirement view.
- Recommendation: keep in PHASE_06; no PHASE_05 option needed. Blocks nothing in PHASE_05.

### 5.3 DEC-017 (P0, PHASE_06) — unit conversion table (foot / metre / roll / pair / piece) with owner
- What is already settled: **DEC-058** (APPROVED) — order output units PIECE / PAIR, shoe = pair; **DEC-076** (APPROVED,
  PHASE_04 N-3) — minimal material master with unit groups; conversions are proposed and **approved by a second
  person**, cross-group factors only per material (PHASE_04 INV-04-08, `material_uom_conversion`); **DEC-011** does
  not concern units (it is the time-study method). TIME-02 / TC17: two shoe pieces are never two pairs.
- What stays open in DEC-017: the content of the warehouse conversion table (which units, which factors, owner) — a
  PHASE_06 matter.
- PHASE_05 needs only: order units (DEC-058) and standards per output unit (PHASE_04). Recommendation: confirm in the
  register that DEC-017 is **not** PHASE_05-blocking (its mechanism exists; its content is PHASE_06).

### 5.4 DEC-033 (P1, PHASE_06, register PROPOSED) — tool fabrication supply recorded separately from material purchasing
- PHASE_03 already records tool fabrication requests and supplier promises separately (`engineering_tool_fabrication_request`,
  `supply_fabrication_follow_up`, `supply_supplier_promise`); PHASE_05 reads a promise date as the earliest start of an
  operation needing that tool, labelled `TOOL_PROMISE` (C-167).
- Recommendation: no PHASE_05 change; DEC-033 stays PHASE_06 (material purchasing). Blocks nothing in PHASE_05.

### 5.5 DEC-011 (P0, PHASE_04, APPROVED (a)) — the method sheet is still unsigned
- DEC-011 (a) keeps approving and publishing standard times **closed** until Engineering + Production sign the one-page
  method sheet (DECISION_LOG 2026-12-17 10:56 UTC). Consequence for PHASE_05: no PUBLISHED standard ⇒ every operation
  is `NO_APPROVED_STANDARD` ⇒ no firm commitment on real data, only WHAT_IF_UNVERIFIED with planning estimates (C-169).
- Not a new decision. **Ask the employer when the method sheet will be signed** (and by whom); until then PHASE_05 can be
  built and its Gate shown on **synthetic** data only (labelled), which the orchestrator must state in the Gate packet.

---

## 6. Questions for the employer and for the work machine
`ALEEKHAN_PRIVATE_DIR` is **not set** on this machine; nothing below was read. Group A–D are questions for the employer
(the answers are data for screens, not code). Group E–G are for the work machine (Aio-Prog): structure and counts only,
no value copied into Git.

**A. Calendar and shifts — DEC-013, DEC-034**
1. Start and end time of each shift today; does a shift cross midnight?
2. Breaks per shift (times) and whether each break counts as working time.
3. Working days of the week and weekly days off; does this differ per line or season?
4. "Two rotating shifts": does each crew alternate day / evening weekly, or another cycle? How many crews?
5. "10 / 12 people": per shift, per line, per crew or in total? Which lines work two shifts, which one?
6. Do machines run in both shifts, or only when an operator of that machine is present?
7. Holidays and closures: which list is used (official calendar + factory closures)? Who maintains it?
8. Overtime: allowed? Who approves it? Any limit per day / week (labour-law rules the factory follows)?
9. Who should approve a calendar revision (production manager, HR, factory manager)?

**B. Lines, machines, tools — N5-4, C-153, C-179, C-180**
1. List of production lines (names / codes as the factory uses them) and which product types each line makes.
2. Shared machines (e.g. machines used by more than one line): list, and which have several independent stations.
3. Is there a maintenance (نت) person / unit who would record breakdowns and planned service? If not, who?
4. Are drying racks / edge-paint racks ever the limit? If yes, how many places?

**C. FastTrack and planning rules — DEC-014, N5-5, N5-7**
1. Is FastTrack used today? Who decides it? Is there a limit (e.g. how many FastTrack serials at once or what share of a
   line)?
2. How many days ahead should the plan be frozen (no automatic moves)?
3. What matters most when the plan cannot meet every date: fewer late serials, smaller total delay, important customers
   first, fewer changes to the current plan? (Ranking only — no numbers needed.)
4. Programs: are "season", "month" and "week" Jalali calendar periods? Which day does a planning week start? Is a
   "campaign" (non-calendar program) needed?

**D. People data — N5-3**
1. May the planning roster show real names, or should it use codes / nicknames?
2. Who confirms that a person is trained for a skill (supervisor, production manager, HR)?

**E. `Planning--.xlsm` (intake sha `113f5400…`, read-only, macros never run) — C-153, C-182**
1. Sheet list beyond NOrder / Sorce / Codding / Order form / PRD.Form / listGH: is there any sheet with a schedule, line
   load, capacity, shift or due-date planning? (names and row counts only)
2. NOrder: is there a production-line column and a due-date / delivery-date column? Distinct line labels (count + list
   of labels; labels are not personal data) and how many rows have a due date.
3. `Prd.Form` «خط تولید / WBS02»: which cell / formula fills it (sheet and column name only)?

**F. `reporting/report.xlsm` (registry row; ReportFlow) — C-120, C-166**
1. Does it record per day / shift / line any headcount, working minutes or output? (sheet and header names, row counts;
   no person names, no values)
2. Station list (titles only) — also asked in PHASE_04 §7 E.

**G. Other files**
1. Is there **any** shift roster, attendance, machine list, maintenance log or capacity sheet in
   `ALEEKHAN_PRIVATE_DIR`? If yes: register its hash first (DEC-037 v2), then sheet / header names and row counts only.
   Attendance or salary files are **not** read (DEC-028, R-01).

---

## 7. New proposals (registered 2026-12-19 as DEC-084 … DEC-093: N5-1 → DEC-084 … N5-10 → DEC-093)
Each is written to be safe as a PROVISIONAL default under DEC-068.

### N5-1 (P0) — PHASE_05 permission matrix v5.0
- **Question.** Which roles may read, prepare, approve and apply plans, calendars, rosters, machines and downtime?
- **Options.** (a) matrix v5.0 of `docs/security/PERMISSION_MATRIX_DRAFT.md` §13: new roles `planning_manager`,
  `maintenance_officer`, `line_supervisor` (proposal only, scope LINE), re-use `planning_officer`, `production_manager`,
  `owner_admin`, `management_viewer`, `it_ops` (job health only); (b) no new roles: `planning_officer` approves its own
  scenarios — breaks maker ≠ checker for a firm commitment (`TC/06` "two separate roles or four-eyes"); (c) owner
  approves everything — admin ≠ business approval (DEC-003) unless explicitly self-assigned.
- **Recommendation «فقط پیشنهاد»:** (a). Safe: no user is assigned by migration (DEC-003); until assigned nobody can act.
- **Blocks:** every PHASE_05 operation (deny by default).

### N5-2 (P0) — firm-commit rule (what may become a firm commitment)
- **Question.** Under which conditions may a solver result become the committed schedule and FIRM commitments?
- **Options.**
  (a) **Strict:** apply only an APPROVED run of kind COMMIT_CANDIDATE or REPAIR whose solver status is OPTIMAL **or
  FEASIBLE** (gap shown, never relabelled optimal), whose inputs are unchanged since the run (hash), with an approved
  calendar covering every working window used, a PUBLISHED standard for every scheduled operation, a RELEASED package,
  approved skills / machine slots only, an APPROVED rule set (N5-5) and no planning estimate; approval by
  `planning_manager` ≠ scenario creator (MFA), apply by a planner (MFA). Every commitment lists
  `unverified_constraints` (MATERIAL, QUALITY_HOLD, WIP_PROGRESS, TOOL_PROMISE) until PHASE_06–08 close them; the UI
  says so on every date. Serials that do not meet the rule get TENTATIVE commitments (shown, never as firm).
  (b) as (a) but OPTIMAL only — FEASIBLE runs can never be committed (risk: large instances never commit within the time
  limit).
  (c) as (a) and additionally require material verification — impossible before PHASE_06; PHASE_05 would have no firm
  commitment at all.
- **Recommendation «فقط پیشنهاد»:** (a). Safe as a default: it only adds guards; with today's data (no published
  standard, no approved calendar) it produces no firm commitment.
- **Blocks:** `applyScenarioRun` (pending N5-2).

### N5-3 (P0) — persons as planning resources before the HR module (planning roster)
- **Question.** How are people represented in PHASE_05 so that no person is double-booked and skills are respected,
  while HR (PHASE_10) does not exist yet?
- **Options.** (a) **planning roster**: a roster entry per person with a display label (may be a code / nickname),
  optional link to an existing user account, home line, crew; skill validities per PHASE_04 skill class (TRAINED /
  LEARNER, valid from / to) proposed by the production side and approved by a second person; planned absences with kind
  only (leave / training / other — no reason text); no salary, contract, contact or performance data; names visible only
  to planning / supervisor / production roles in scope; HR takes ownership in PHASE_10. (b) **headcount only**: capacity
  per line × shift × skill class as numbers — no individual persons (Gate "zero person overlap" degenerates to a count
  check; TC10 per operator not testable). (c) **wait for HR (PHASE_10)**: person resources not modelled in PHASE_05 —
  Gate items (a) and (c) cannot be shown for persons.
- **Recommendation «فقط پیشنهاد»:** (a). Safe: minimal personal data (DEC-080 spirit), reversible (roster rows can be
  re-linked to HR records later).
- **Blocks:** `createWorkforceMember`, `proposeMemberSkill`, `approveMemberSkill`, `recordPlannedAbsence`.

### N5-4 (P1) — machine register and the PHASE_05 part of page 51
- **Question.** Who registers machines, approves parallel slots and records downtime in PHASE_05; which part of page 51
  is PHASE_05?
- **Options.** (a) a `maintenance_officer` role registers machines, proposes slots and records / releases downtime;
  slots approved by the production manager (MFA); page 51 PHASE_05 part = register, downtime calendar, release, capacity
  effect; maintenance orders / calibration / spare parts in PHASE_07; (b) Planning registers machines and downtime
  itself (no maintenance role) — mixes owner and consumer of the data (`TC/04` "no projection edits the owner's data");
  (c) no machine register in PHASE_05 (machine classes only) — Gate "zero machine overlap" cannot be proven.
- **Recommendation «فقط پیشنهاد»:** (a); if the factory has no maintenance person, the production manager holds
  `maintenance_officer` explicitly (audited). Safe: no machine is seeded.
- **Blocks:** `registerMachine`, `approveMachineSlots`.

### N5-5 (P1) — solver rule set (objective order, time limit, freeze horizon)
- **Question.** What does the scheduler optimise, how long may it run, and how far ahead is the plan frozen?
- **Options.** (a) **lexicographic objective, owner-approved parameters**: (1) all hard constraints (never relaxed),
  (2) fewest late serials against their requested dates, (3) least total lateness, (4) fewest moves against the current
  committed schedule; the ranking of 2–4 follows the employer's answer to §6 C.3; time limit and freeze horizon are
  owner-approved parameters; until approved the runs use a **TECHNICAL DEFAULT** (labelled `rule_set_status:
  TECHNICAL_DEFAULT` on every run; time limit set by IT for server load, not a business number) and cannot be applied
  (N5-2). (b) weighted sum with customer weights — needs per-customer weights (none exist; customer priority is a
  commercial decision). (c) minimum makespan — the spec says "not necessarily minimum makespan" (`TC/03` l.21).
- **Recommendation «فقط پیشنهاد»:** (a). Safe: nothing is committed under the technical default.
- **Blocks:** firm commits only (via N5-2).

### N5-6 (P0, PLAN-01) — forecast consumption rule
- **Question.** When a firm order arrives, which forecast does it consume?
- **Options.** (a) consume the forecast line of the **same program version, same period, same product** (and same
  style / customer when the forecast line names them; a customer-specific forecast is consumed only by that customer's
  orders); oldest open forecast first; quantity in the same unit only; an order beyond the forecast counts as firm only;
  total demand per bucket = firm + max(0, forecast − consumed); every consumption is a ledger row with the rule version;
  apply only from a preview with the same hash. (b) as (a) with a ± N-period window (orders may consume a neighbouring
  period's forecast) — needs N from the employer. (c) no consumption: forecast and orders shown side by side, the
  planner reduces forecasts by hand — PLAN-01 then depends on discipline.
- **Recommendation «فقط پیشنهاد»:** (a) (it reproduces QA 30: 10000 + 2000 → 10000). Safe: a ledger, reversible by
  re-versioning the program.
- **Blocks:** `applyForecastConsumption` (preview always allowed).

### N5-7 (P1) — program periods and program approval
- **Question.** What are season / month / week (Jalali? week start?), is a non-calendar "campaign" needed, and who
  approves a program version?
- **Options.** (a) programs with explicit start / end dates (Jalali labels), child inside parent, kinds SEASON / MONTH /
  WEEK (+ CAMPAIGN only if asked), approval by `planning_manager` ≠ maker (MFA); (b) automatic Jalali period generator
  (needs the week / season definitions); (c) no approval (programs are working documents).
- **Recommendation «فقط پیشنهاد»:** (a). Safe: no generator, no guessed boundaries.
- **Blocks:** `approveProgramVersion`.

### N5-8 (P1, PLAN-03) — resource-transfer approval
- **Question.** Who approves moving people / machines from one line to another, and is the donor line's agreement
  needed?
- **Options.** (a) `planning_manager` (≠ proposer, MFA) approves after a run shows donor, receiver and net effect; the
  donor line's supervisor is **notified** (task) and may object before approval; (b) as (a) plus mandatory donor
  supervisor co-approval (two approvals); (c) planner approves alone — breaks four-eyes for a capacity commitment
  (`TC/06`).
- **Recommendation «فقط پیشنهاد»:** (a). Safe: an approved transfer affects only a scenario; it becomes real only through
  N5-2 apply.
- **Blocks:** `approveResourceTransfer`.

### N5-9 (P2) — splitting a serial across parallel lines
- **Question.** May one serial's operation be split between two lines in PHASE_05?
- **Options.** (a) **no split in PHASE_05**; split with batch / bundle traceability in PHASE_07 (`TC/03` l.26); (b) split
  allowed with planning-manager approval now, without batches (traceability gap); (c) automatic split by the solver —
  forbidden without authorisation (`TC/03`).
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** nothing (no split operation exists).

### N5-10 (P1) — cancelling a released order / line (DEC-059 C-A follow-up)
- **Question.** DEC-059 C-A blocked cancellation after release "until PHASE_05, where material and WIP disposition
  arrive"; material is PHASE_06 and WIP PHASE_07. What should PHASE_05 do?
- **Options.** (a) keep the cancel blocked until PHASE_07 (WIP disposition exists); PHASE_05 shows the capacity effect of
  a hypothetical cancel on page 33; (b) allow cancel in PHASE_05 for released serials **not yet started** (no
  production in PHASE_05 means none started) with commitments withdrawn and a capacity-impact preview, material handled
  in PHASE_06; (c) allow any cancel — loses WIP control later.
- **Recommendation «فقط پیشنهاد»:** (a) as the PROVISIONAL default (no change to an approved PHASE_02 behaviour by a
  default); (b) is reasonable if the employer wants it now. **Blocks:** nothing new (PHASE_02 refusal unchanged).

---

## 8. Summary: blocking status and safe defaults
| Decision | Priority | PHASE_05-blocking | Recommendation | Safe as PROVISIONAL (DEC-068)? | Steps that can proceed meanwhile |
|---|---|---|---|---|---|
| DEC-012 SWU | P0 | No (build) / Gate link to clarify | (b) default; (a) on the production manager's word | (b) yes; (a) needs the employer's word | all |
| DEC-013 calendar | P0 | **Yes** (firm commit, Gate) | (a) | yes (no numbers) | 05.2–05.5 build; Gate on real data waits for the values |
| DEC-034 shifts / staffing | P1 | Yes (via DEC-013) | (a) | yes | all build steps |
| DEC-014 FastTrack | P1 | Partly (PLAN-04) | (a) | yes (WHAT_IF only until values) | all |
| DEC-015 / 016 / 017 / 033 | P0 / P1 | No (PHASE_06) | keep in PHASE_06; PHASE_05 option 5.1 (a) | yes | all |
| DEC-011 method sheet | P0 (approved, sheet unsigned) | **Yes in practice** | sign the sheet | not defaultable (needs the signature) | build + synthetic Gate demo |
| N5-1 matrix v5.0 | P0 | **Yes** | (a) | yes (no user assigned) | 05.2 seeds only after it |
| N5-2 firm-commit rule | P0 | **Yes** | (a) | yes (only adds guards) | 05.3 engine |
| N5-3 roster | P0 | **Yes** (person overlap) | (a) | yes | 05.2 |
| N5-4 machines / page 51 | P1 | Yes (machine overlap) | (a) | yes | 05.2 |
| N5-5 solver rule set | P1 | Firm commit only | (a) | yes (technical default labelled) | 05.3 |
| N5-6 forecast consumption | P0 | Yes (PLAN-01) | (a) | yes | 05.3 |
| N5-7 programs | P1 | No | (a) | yes | all |
| N5-8 transfer approval | P1 | Yes (PLAN-03) | (a) | yes | all |
| N5-9 serial split | P2 | No | (a) | yes | all |
| N5-10 cancel after release | P1 | No | (a) | yes (keeps PHASE_02 behaviour) | all |
