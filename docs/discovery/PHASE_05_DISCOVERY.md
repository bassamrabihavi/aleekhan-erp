# PHASE_05 / 05.1 — Discovery & Contract (Planning & Finite Capacity)

Status: DRAFT for review (2026-12-19). Nothing here is a migration, engine code or an approved business rule.
Phase file: `handoff/03_PHASE_PLAN/PHASE_05.md`. Pages in scope (`handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv`): 3 (اتاق
کنترل برنامه‌ریزی), 30 (برنامه فصلی/هفتگی), 31 (زمان‌بندی تفصیلی), 32 (شبیه‌ساز ظرفیت), 33 (تغییرات سفارش و مهندسی —
shared with PHASE_02), 51 (تعمیرات و کالیبراسیون — shared with PHASE_07). **None of these mockups is signed off**
(`docs/ui/MOCKUP_SIGNOFF.md` has rows for pages 5, 6, 12–17 only; page 33 was bound in PHASE_02 without a sign-off row);
a sign-off request is listed in §8.
Precedence applied (`handoff/00_START_HERE/DECISION_AND_PRECEDENCE.md`): (1) dated employer decision > (2) CONFIRMED
contract > (3) observed behaviour with hash/golden test > (4) PROPOSED contract > (5) DRAFT designs/prototypes >
(6) developer experience. "No automatic approval": sample data, KPI demo numbers, a button in HTML and **the SWU
proposal** are not approved rules (same file, last paragraph). The time/capacity spec is
`PROPOSED_FOR_REVIEW_NOT_APPROVED` and lists as explicitly not approved: shoe route, SWU scale, allowance, performance
factor, sample size, **machine resource inventory, operator calendars, worker certification rules, solver objective
weights** (`TC/ENGINE_CONTRACT.json` `explicitly_not_approved`).

**Machine and private sources.** Written on `cloud-vm`, where `ALEEKHAN_PRIVATE_DIR` is **not set**. No private
factory file was opened (no Planning workbook, no `report.xlsm`, no staffing or shift sheet), and no legacy code was read
or executed. The handoff says plainly that factory time data was **not supplied** (register DEC-013 source "factory
time data not supplied"; DEC-034 "factory staffing context not time table"; `TC/00` "فایل آماده زمان‌سنجی … وجود
ندارد"). `docs/discovery/PLANNING_EXTRACTION_SUMMARY.md` (orchestrator, work machine, 2026-11-12) covers only the serial
and 14-digit code structure of `Planning--.xlsm`; it contains **no** capacity, shift, line or machine fact. Questions that
need the work machine are in `PHASE_05_DECISION_INPUTS.md` §6. No shift time, headcount, line name, machine, SWU value,
holiday or solver number is invented in this step.

Abbreviations: `TC/…` = `handoff/10_REFERENCE_SPECS/time_capacity_v1/`; `29_36…` =
`handoff/08_UI_AND_UX/DESIGN_CATALOG_52/29_36_commercial_planning_admin/`; `45_52…` = `…/45_52_ai_security_pilot/`;
`03_planning` = `…/03_planning/planning_control_tower.html`; `DOMAIN` = `handoff/02_DOMAIN_CONTRACTS/DOMAIN_ENTITY_CATALOG.md`;
`STATE_EVENT` = `handoff/02_DOMAIN_CONTRACTS/STATE_EVENT_AND_API_CONTRACT.md`; `ADR` = `handoff/01_ARCHITECTURE/ADR_001_TECH_STACK.md`.

Companion documents of this step:
- decision inputs: `docs/discovery/PHASE_05_DECISION_INPUTS.md` (DEC-012, DEC-013, DEC-014, DEC-015, DEC-016,
  DEC-017, DEC-033, DEC-034 + new proposals N5-1 … N5-10, §6 private-source questions); draft packet text:
  `docs/discovery/PHASE_05_DECISION_PACKET_DRAFT.md`;
- data model: `docs/discovery/DATA_TABLE.md` "PHASE_05 / 05.1 additions" (INV-05-01 … INV-05-20);
- state machines: `docs/discovery/STATE_TRANSITIONS.md` §8;
- contract: `docs/api/openapi-draft.yaml` **0.13.0-draft** (99 planned PHASE_05 operations on 76 paths; tags
  `planning-program`, `planning-capacity`, `planning-schedule`, `resources`, `maintenance`; step 05.4; not routed);
  contract test `backend/platform_core/tests/test_api_contract_planned_phase05.py`;
- UI binding: `docs/discovery/MOCK_UI_BINDING.md` §10;
- permissions: `docs/security/PERMISSION_MATRIX_DRAFT.md` §13 (PROPOSED v5.0);
- risks: `docs/discovery/RISKS.md` "PHASE_05 / 05.1 additions" (R-77 … R-94).

## 1. Acceptance cases of PHASE_05
From `handoff/06_TEST_AND_ACCEPTANCE/GLOBAL_ACCEPTANCE_CASES.csv` (minimum_phase 5) and the special packs:

| ID | Scenario → expected | Criticality | Where it lands |
|---|---|---|---|
| PLAN-01 | forecast promoted to commitment → zero double demand count | P0 | forecast consumption ledger, `total_demand = firm + forecast_remaining` (INV-05-01, 29_36 QA 30 row 1); matching rule N5-6 |
| PLAN-02 | shared machine scheduled twice → solver rejects conflict | P0 | one machine = one resource for every line, no-overlap per slot in the model **and** an independent checker before approve/apply (INV-05-05); `RESOURCE_DOUBLE_BOOKED` |
| PLAN-03 | resource moved to destination → donor effect calculated and approved | P1 | `ResourceTransfer` with donor / receiver / net effect from a finished run; approval refused without the effect (`TRANSFER_EFFECT_NOT_COMPUTED`); approver N5-8 |
| PLAN-04 | FastTrack long-running orders → no starvation and audit | P1 | FastTrack request + approval with a donor-impact run, capacity cap, ageing and freeze zone (DEC-014); every decision audited |
| TIME-01 (PHASE_04, re-used) | unapproved standard cannot commit capacity → blocked with explicit reason | P0 | `NO_APPROVED_STANDARD` in demand coverage, screening rows and `firm_commit_blockers`; estimates only in WHAT_IF_UNVERIFIED |
| WIP-03 (PHASE_07) | rework credit duplicate → prevent SWU and qty double count | P0 | **not PHASE_05** (credit ledger PHASE_07); PHASE_05 carries no SWU field (C-151) |
| TC08–TC14, TC19 (`TC/07`) | shared machine, transfer, skill eligibility, maintenance, shift calendar, WIP/QC hold, solver timeout, proposed vs approved capacity | spec | §7; TC13 material/QC part needs PHASE_06/08 (C-164, C-165) |
| TC24 (`TC/07`) | E2E style → OPC → time study → approval → capacity scenario → shift allocation → production → QC → SWU | spec | PHASE_05 covers the scenario + shift-allocation segment; the rest is PHASE_04/07/08 |
| 29_36 QA 30–32 (`QA_TESTS.md` l.17–23) | forecast 10000 + firm 2000 → 10000; free stock of A not counted for A+; reserved + free not double counted; FastTrack keeps cutting queue and freeze; shared machine no double booking; two workers moved → both lines change; Scenario Draft does not change the live plan | DRAFT | §7; stock rows LATER (PHASE_06, C-163) |
| 45_52 QA 51 (`QA_TESTS.md` l.53–56) | breakdown affects capacity calendar; machine state change evaluated against forecast; expired measuring instrument not valid for QC | DRAFT | downtime → capacity read model + repair scenario; calibration LATER (PHASE_07/08, C-158) |
| Security 7, 8 (`TC/06`) | solver timeout/kill is never an approved scenario; calendar conflict never forced to release by an unauthorised role | spec | run states + apply guard; no override operation exists |

Phase Gate (`PHASE_05.md` "Gate پذیرش"): (a) zero person / machine overlap; (b) WHAT_IF output separate from Commit;
(c) effect of a resource transfer on both lines; (d) safe scenario timeout / cancel; (e) unapproved data never creates a
firm commitment. General: no open P0, permission matrix approved, real (non-demo) UI, scope traceable. Trace in §7.
**Gate item (e) interacts with DEC-011 (a):** standard approval/publication is closed until the method sheet is signed
(DECISION_LOG 2026-12-17 10:56 UTC), so today **no PUBLISHED standard exists** and every operation is
`NO_APPROVED_STANDARD`; a firm commitment can only be demonstrated on synthetic test data until that changes (C-169,
R-77).

## 2. Scope per entity
"Decided" = fixed by a CONFIRMED contract or an employer decision; "Proposed" = this step's proposal; "Open" = waits
for the named decision. Table names are logical (05.2 fixes DDL). Owning module per `TC/04` "مالکیت داده" and
`TC/ENGINE_CONTRACT.json` `ownership` unless noted.

| Entity (logical → proposed table) | Owner unit | Scope in PHASE_05 | Decided | Proposed | Open |
|---|---|---|---|---|---|
| **Program** Season / Month / Week (→ `planning_program`, `planning_program_version`) | Planning | hierarchy of planning periods (season ⊃ month ⊃ week; optional campaign), each with immutable versions DRAFT → SUBMITTED → APPROVED → SUPERSEDED / CLOSED | versions and snapshots kept (29_36 `DATA_MODEL.md` row 2); entity list (`PHASE_05.md`; DOMAIN l.12) | Jalali-labelled ISO period dates (C-161); a child period lies inside its parent; program approval by a second person | kinds (CAMPAIGN?), week definition, approver **N5-7** |
| **Forecast** (→ `planning_forecast_line`) | Planning (Commercial informs) | forecast quantity per period × product (× style × customer optional) inside a program version | forecast ≠ commitment; versioned (29_36 page 30 field `forecast_qty` "versioned") | quantities `DecimalText` in the order unit PIECE / PAIR (DEC-058); never summed across units | matching level **N5-6** |
| **Demand** (→ read model `planning_demand_v`, snapshot per run) | Commercial owns orders; Planning reads | firm demand = PHASE_02 order lines RELEASED_TO_PLAN with their serial, style revision, released package / OPC and standard coverage | serial = one order line (DEC-006 L-A); order states (STATE_EVENT l.4) | projection, never edited in Planning (C-194); "committable" flag = released package + every operation with a PUBLISHED standard | none |
| **Forecast consumption** (→ `planning_forecast_consumption`) | Planning | ledger: which firm order line consumed how much of which forecast line, under which rule version | "forecast consumed must not be added to demand again" (29_36 `DATA_MODEL.md` row 2); PLAN-01 P0 | one consumption per (order line, program version) — UNIQUE; preview → apply with the same hash | rule **N5-6** |
| **Commit / Commitment** (→ `planning_commitment`) | Planning | planning-promised completion date per serial, versioned; FIRM or TENTATIVE; status ON_TRACK / AT_RISK / LATE | solver output is not an autonomous promise (DOMAIN l.12); unapproved standard cannot commit (TIME-01) | separate from the customer-requested due date of the order (C-182); `unverified_constraints` (MATERIAL / QUALITY_HOLD / WIP_PROGRESS / TOOL_PROMISE) on every commitment until PHASE_06–08 (C-164) | firmness rule **N5-2** |
| **Shift / Calendar** (→ `resource_calendar`, `resource_calendar_revision`) | Production + HR (interim: Production; HR module is PHASE_10) | shift definitions (local wall time), breaks, week pattern, crew rotation, exceptions (holiday, closure, short day, extra day) as approved revisions; materialised to UTC working windows | UTC stored, Asia/Tehran displayed (`TC/03` l.4); shifts rotating and definable, allowed working hours / rest in a versioned rule table (`TC/03` l.52); two shifts ≠ 24 h machine time (l.5) | **no calendar content is seeded**; IANA tz conversion (C-160); maker ≠ checker | all values **DEC-013**, rotation and staffing **DEC-034** |
| **Skill** (→ `workforce_skill_validity` against PHASE_04 `engineering_resource_class` kind SKILL) | HR (TC/04) — interim Production manager | validity of a roster entry for a skill class: TRAINED / LEARNER, valid from / to, approved by a second person | a low-skill operator never replaces a skilled one by count (`TC/03` l.7); expired skill never chosen (TC10) | vocabulary of PHASE_04 (C-122); approval with MFA; expiry is automatic | interim owner and levels **N5-3**, (spec DEC-09) |
| **Person resource** (→ `workforce_member`, `workforce_shift_assignment`, `workforce_planned_absence`) | Production (planning roster) | roster entry with display label (may be a pseudonym), optional link to a platform user, home line, crew; planned absences (kind only); shift / line assignments | personal operational data minimised (`TC/06` "داده‌های محرمانه"); no salary in this engine | no HR field at all (INV-05-14) | whether a roster exists in PHASE_05 **N5-3** |
| **Machine** (→ `maintenance_machine`) | Maintenance (نت) — page 51 | physical machine register: code, title, machine class (PHASE_04), home line, `shared`, parallel slots (approved), status | one ResourceID for a machine shared by all lines (`TC/03` l.6, TC08); `machine_slots` must be approved (`TC/03` l.23) | slots NULL = capacity 1 (C-179) | owner / who registers **N5-4** (spec DEC-07) |
| **Downtime** (→ `maintenance_downtime`) | Maintenance / Production | planned service, breakdown, cleaning, reservation intervals; estimated and actual recovery; release to production | breakdown reduces capacity (`TC/06` "ایمنی عملیاتی"; 45_52 QA 51); capacity of that interval zero (TC11) | open-ended downtime = unavailable to horizon end; every change triggers "repair suggested" | none |
| **Line instance** (→ `resource_line`) | Planning / Production | production line instances; capacity = assigned resources only | "line capacity comes from existing resources, not from the line name" (29_36 `DATA_MODEL.md` row 4) | no line name seeded (C-153) | line list from the factory (§6) |
| **CapacityScenario** (→ `planning_capacity_scenario`) | Planning | kind WHAT_IF / WHAT_IF_UNVERIFIED / COMMIT_CANDIDATE / REPAIR, horizon, demand scope, base schedule, transfers, scenario-only estimates | scenario draft never changes the live plan (29_36 QA 32; `API_CONTRACT.md` "اصول متقاطع") | kind fixed at creation; only COMMIT_CANDIDATE / REPAIR can be applied (INV-05-03) | none |
| **Scenario run (solver job)** (→ `planning_scenario_run`, `planning_resource_allocation`, `planning_constraint_violation`) | Planning (job: IT operates) | asynchronous solve of an input snapshot (hash), CP-SAT, time limit, cancel; allocations per resource interval; violations; impact vs committed | async + cancellable (`TC/04` API list); timeout never optimal (`TC/04` "رفتار خطا", TC14); OR-Tools only for finite-capacity decisions (ADR) | PHASE_01 job runs (job type `capacity_solve`, page 36), DB-backed runner like `dxf_jobs` until Celery is wired (C-173) | objective / weights / time limit **N5-5** |
| **ScheduleVersion** (→ `planning_schedule_version`, `planning_operation_instance`) | Planning | immutable committed schedule; one COMMITTED at a time; operations with resources and intervals; freeze flag | approved OPC version, no double booking, freeze zone, operation effectivity (29_36 `DATA_MODEL.md` row 3); every scenario snapshots its contract version (`TC/04` "روابط") | created only by `applyScenarioRun` (INV-05-04) | firmness **N5-2** |
| **Resource transfer** (→ `planning_resource_transfer`) | Planning (+ donor line) | persons / machines moved between lines for an interval inside a scenario; donor / receiver / net effect | approval by planning + donor negative effect report (`TC/03` l.25; TC09; PLAN-03) | effect computed by a run of the same scenario (INV-05-09) | approver(s) **N5-8** |
| **FastTrack** (→ `planning_fasttrack_request`) | Planning | request per serial with reason; approval after a donor-impact run; validity; cap and ageing in the solver rule set | DOMAIN l.12 `FastTrackQueue`; PLAN-04; cutting queue and freeze respected (29_36 QA 31) | WHAT_IF-only until approved rules exist | rule **DEC-014** |
| **Planning estimate** (→ `planning_estimate`) | Planning | labelled estimate with confidence and approver for an operation without a standard, usable only in WHAT_IF_UNVERIFIED | estimate allowed only for scenario comparison, human plan review before a firm promise (`TC/03` l.49; `TC/09` DEC-11) | separate table, never an engineering standard (C-170) | none |
| **Planning rule set** (objective, time limit, FastTrack cap, freeze horizon, ageing) | Planning (owner policy) | typed parameters in the PHASE_01 parameter framework (`planning.solver.*`, `planning.fasttrack.*`), versioned, approved by `config_approver` | parameter framework (PHASE_01, page 42) | run records `rule_set_version` and `TECHNICAL_DEFAULT` vs `APPROVED` | values **N5-5**, **DEC-014** |
| **Capacity read model** (`getAvailableCapacity`, `screenCapacity`, control tower) | Planning (reads Production / Maintenance) | available person / machine minutes per line and class after downtime and absences; level-A screening; page 3 counts | formulas of `TC/03` A (upper bound only); null = unknown (TC12) | computed on demand, never stored as truth | none |

Not in PHASE_05: stock netting and material shortages (PHASE_06), execution events / WIP / batches / actual times /
serial split (PHASE_07), quality holds and calibration validity (PHASE_08), SWU credit ledger and person performance
(PHASE_07/10), maintenance orders / spare parts (PHASE_07 part of page 51), HR skill master and salary (PHASE_10).

## 3. Conflicts (continuing the register; C-01 … C-145 in `CONFLICTS.md` / `PHASE_03_DISCOVERY.md` §3 / `PHASE_04_DISCOVERY.md` §3)
Status words as in CONFLICTS.md: RESOLVED (cites rule/decision), PROPOSED (technical proposal, reviewer/employer to
confirm), OPEN (cites the decision that closes it), NOTED (no business effect).

| ID | Conflict | Sources | Resolution |
|---|---|---|---|
| C-146 | Schedule entity name: `ScheduleRevision` (DOMAIN l.12) vs `ScheduleVersion` (`PHASE_05.md`; 29_36 `DATA_MODEL.md`) vs `ScenarioVersion` (`TC/04` entity table) | as cited | PROPOSED: `ScheduleVersion` = immutable committed schedule; a scenario is solved by **runs** (`ScenarioRun`), each with its own input snapshot; "ScenarioVersion" = a run. |
| C-147 | Three scenario lifecycles: page 31 `Baseline → ScenarioDraft → ImpactReviewed → PlanningApproved → Applied`; page 32 `Draft → Calculated → ImpactReviewed → Approved → Applied`; `TC/03` `WHAT_IF_UNVERIFIED` and the Gate "WHAT_IF separate from Commit" | 29_36 `DESIGN_CONTRACT.json` P31/P32 `state_transitions`; `TC/03` l.27; `PHASE_05.md` Gate | PROPOSED: one machine (STATE_TRANSITIONS §8.4/8.5): scenario (DRAFT / ARCHIVED, kind fixed) + run (QUEUED → RUNNING → SUCCEEDED / FAILED / CANCELLED; approval NONE → APPROVED / REJECTED; APPLIED) — "Calculated" = run SUCCEEDED, "ImpactReviewed" = approval with acknowledged warnings, "Applied" = ScheduleVersion created. |
| C-148 | Page 30 states `Forecast → Reviewed → Approved → PartiallyConsumed → Closed` mix the program-version state with the consumption state of its lines | 29_36 P30 `state_transitions` | PROPOSED: program version DRAFT → SUBMITTED → APPROVED → SUPERSEDED / CLOSED; "partially consumed" is a derived figure per forecast line (consumed / remaining), not a state. |
| C-149 | API path families differ: catalogue `/planning/programs`, `/planning/capacity-scenarios/compute`, `/planning/replanning/scenarios`, `/planning/scenarios/{id}/apply`; `TC/04` `/planning/capacity/scenarios/{id}/solve`, `/results`, `/approve`, `/planning/capacity/available`; STATE_EVENT `/planning/demands`, `/planning/scenarios` | 29_36 `API_CONTRACT.md`; `TC/04` "APIهای قراردادی"; STATE_EVENT l.14 | PROPOSED: canonical 0.13.0 set (MOCK_UI_BINDING §10.8 maps every catalogue name): `/planning/programs`, `/planning/demands`, `/planning/capacity/available`, `/planning/capacity-scenarios/{id}/runs`, `/planning/scenario-runs/{id}/apply`, `/resources/...`, `/maintenance/...`. |
| C-150 | Synchronous `POST /planning/capacity-scenarios/compute` (catalogue) vs "Job asynchronous, cancellable" (`TC/04`) and Gate (d) safe timeout/cancel | 29_36 `API_CONTRACT.md` page 32; `TC/04`; `TC/06` "SolverJob" | RESOLVED (spec + Gate): every finite-capacity solve is an asynchronous job (202 + run id) under the PHASE_01 job-run lifecycle; only the level-A screening (`screenCapacity`) is synchronous and side-effect free. |
| C-151 | Pages 3 and 32 express load and capacity in SWU («بار برنامه امروز ۱۶۴ SWU», «ظرفیت قابل استفاده ۱۸۰ SWU», field `net_swu_delta`), while SWU is a **proposal** pending the production manager, is "not calendar time, product count, cost or headcount", and is defined on **completed** operations (credit), not on planned load | `03_planning` KPI cards; 29_36 P32 fields; `TC/03` l.32–34; `TC/ENGINE_CONTRACT.json` `swu.definition_status`; DECISION_AND_PRECEDENCE last paragraph | OPEN → **DEC-012**. PROPOSED meanwhile: PHASE_05 load / capacity in person-min and machine-min only; no SWU field in any PHASE_05 schema (contract test). If DEC-012 (a) approves the scale, SWU is shown only as a labelled conversion of **approved** person-minutes next to the minutes. |
| C-152 | Page 3 KPI values (351 active serials, 164 / 180 SWU, 78 %, 8 commitments at risk, 4 shortages, «آخرین محاسبه نمایشی ۱۱:۴۵») | `03_planning` | RESOLVED (binding rule 1, mock never real): every number comes from `getPlanningControlTower` or is not shown. |
| C-153 | Page 3 / 31 line and station names («کیف ۱»، «کیف ۲»، «جیبی»، «کفش»، «کلاف»، «قطعه‌سازی»، «لیویس»، «کارکشی»، «انبار زرد») are mockup labels; no line / work-centre master exists | `03_planning`; 29_36 page 31 | PROPOSED: line instances are registered by Planning from the factory's own list (§6 B.1); nothing is seeded; station titles stay PHASE_07 (ReportFlow mapping, C-120). |
| C-154 | Page 3 shows a load % per line, but "a new line's capacity is created from existing resources, not from the line name" | `03_planning` «بار و ظرفیت خطوط»; 29_36 `DATA_MODEL.md` row 4 | RESOLVED (catalogue rule): line capacity = Σ available minutes of the persons / machines assigned to the line in the window; a line without resources has `NO_RESOURCES`, never a number. |
| C-155 | Person resources: `TC/04` Resource PERSON + `Skill`, `WorkerSkillValidity`, `ShiftAssignment` owned by **HR** (PHASE_10); DEC-080 keeps operator identity out of time observations; page 32 field `employee_ids`; Gate (a) "zero person overlap" needs individual persons | `TC/04` entity table; DECISION_LOG DEC-080; 29_36 P32; `PHASE_05.md` Gate | OPEN → **N5-3** (planning roster in PHASE_05 without HR data). |
| C-156 | Machine master: owner is Maintenance (page 51, `TC/04` DowntimeEvent "نگهداری/تولید", ENGINE_CONTRACT `machine_availability: Maintenance`), but PHASE_04 has only machine **classes** (C-123) and the machine inventory is "explicitly not approved" | 45_52 `MODULE_OWNERSHIP.md` row 51; `TC/ENGINE_CONTRACT.json` | OPEN → **N5-4** (who registers machines and approves slots in PHASE_05; spec DEC-07). |
| C-157 | Page 51 is shared PHASE_05 / PHASE_07 without a split; its entities include MaintenanceOrder, CalibrationRecord, SparePartRequirement | `UI_PAGE_PHASE_MAP.csv` row 51; 45_52 `DATA_MODEL.md` §51 | PROPOSED: PHASE_05 = machine register, downtime calendar, release to production, capacity impact (`GetMachineCalendar`, `RecordMachineDowntime`, `ReleaseMachineToProduction`); PHASE_07 = maintenance orders, spare parts, calibration (`OpenMaintenanceOrder`, `GetCalibrationAlerts`). Confirm with **N5-4**. |
| C-158 | "Expired measuring instrument is not valid for QC" (page 51 QA) — QC is PHASE_08 | 45_52 `QA_TESTS.md` l.56 | PROPOSED: LATER (PHASE_07/08); not a PHASE_05 constraint. |
| C-159 | Shifts: "two rotating shifts mappable to 10/12 people" (register DEC-034) vs "two shifts do not mean 24 h of machine time" vs no time table supplied | register DEC-034; `TC/03` l.5, l.52; `TC/09` DEC-06 | OPEN → **DEC-013**, **DEC-034**. PROPOSED model: N shift definitions + crew rotation per calendar revision; the factory values are data entered from the answer, never a code default. |
| C-160 | Calendar storage: shift times are local wall times, storage is UTC | `TC/03` l.4; `TC/04` ShiftPattern "UTC timestamps, local TZ"; ADR convention | RESOLVED (convention): revisions keep local `HH:MM` + IANA zone `Asia/Tehran`; working windows are derived in UTC with the tz database (no fixed offset in code); a tzdata change re-derives windows and suggests repair. |
| C-161 | Program periods are Jalali (season / month / week) but storage is UTC dates; week start and season boundaries are not defined in the handoff | `PHASE_05.md` entity list; 29_36 P30 `program_type` | PROPOSED: each program stores explicit ISO `period_start` / `period_end`; the UI labels them in Jalali; no automatic season/week generator until **N5-7** answers the definitions. |
| C-162 | Forecast dedup level not defined: QA 30 gives only "forecast 10000 + firm 2000 → remaining 8000, total 10000"; customer-specific vs product-level forecast; period window; style level | 29_36 `QA_TESTS.md` l.17; P30 fields `customer_id` "required for customer-specific plan", `forecast_consumed_qty` "no double count" | OPEN → **N5-6**. Invariant independent of the rule: total = firm + max(0, forecast − consumed) per bucket (INV-05-01). |
| C-163 | Page 30 nets stock («موجودی آزاد مجاز», «رزرو همین برنامه»; QA 30 rows 2–3) while stock meaning and snapshot validity are open (DEC-015, DEC-016, PHASE_06) | 29_36 P30 fields; QA l.18–19; register DEC-015/016 | PROPOSED: PHASE_05 shows **gross** requirement from the released BOM aggregate only; netting columns render LATER (PHASE_06); decisions stay with PHASE_06. |
| C-164 | `material_release` is a hard constraint (ENGINE_CONTRACT; TC13 "material shortage blocks start") but material availability is PHASE_06 | `TC/ENGINE_CONTRACT.json` `capacity.hard_constraints`; `TC/07` TC13 | OPEN → **N5-2** part (c): a PHASE_05 commitment carries `unverified_constraints: [MATERIAL, …]` and is labelled «مواد هنوز بررسی نشده (فاز ۶)»; it is never shown as material-checked. |
| C-165 | `quality_release` hard constraint / QC hold (TC13) — QA is PHASE_08 | as C-164 | Same as C-164 (`QUALITY_HOLD` in `unverified_constraints`). |
| C-166 | `WIPReadyQty` and "repair on absence / quality hold" need execution events (PHASE_07) | `TC/03` l.8, l.28 | PROPOSED: PHASE_05 schedules released serials from their first operation (no progress); repair triggers in PHASE_05 = downtime, planned absence, calendar change, manual; progress-based repair LATER (PHASE_07). `WIP_PROGRESS` in `unverified_constraints`. |
| C-167 | Tool availability (ENGINE_CONTRACT `tool_available`; `TC/03` l.53 "missing shoe last / die / cliche / press blocks the operation"): PHASE_03 has tool instances (toolroom condition / location), fabrication requests and supplier promises; DEC-033 (tool fabrication supply) is PROPOSED for PHASE_06 | `TC/03` l.53; PHASE_03 tables `toolroom_tool_instance`, `engineering_tool_fabrication_request`, `supply_supplier_promise`; register DEC-033 | PROPOSED: an operation needing a tool (PHASE_04 resource requirement → approved die / jig / cliche revision) needs a usable toolroom instance at its start; a tool still in fabrication gives `earliest_start = supplier promise` with `TOOL_PROMISE` in `unverified_constraints`. DEC-033 itself stays PHASE_06. |
| C-168 | A physical tool copy (die) can be needed by two lines at the same time | `TC/03` l.24 (shared resources keep their own capacity) | PROPOSED: tool copies are resources with no-overlap like machines (INV-05-05). |
| C-169 | DEC-011 (a) APPROVED keeps standard approval / publication **closed until the method sheet is signed**, so no PUBLISHED standard exists; TIME-01 then refuses every firm commitment | DECISION_LOG 2026-12-17 10:56 UTC; `time_views.py` `TIME_METHOD_NOT_APPROVED`; TIME-01 | OPEN → DEC-011 follow-up (method sheet signature by Engineering + Production) — **not a new decision**, but it gates any real firm commitment and the Gate demonstration on real data (R-77). |
| C-170 | Estimate without a standard: `TC/03` "expert estimate with confidence and approver, only for scenario comparison" and `TC/09` DEC-11 vs PHASE_04 C-112 "no estimate stored as a standard" | `TC/03` l.49; `TC/09` DEC-11; `PHASE_04_DISCOVERY.md` C-112 | PROPOSED: `planning_estimate` (Planning-owned, per scenario, labelled, approved by a second planning person) usable only in WHAT_IF_UNVERIFIED runs; never in `engineering_time_standard`, never in a committable run (`ESTIMATE_IN_COMMITTABLE_SCENARIO`). |
| C-171 | Solver outcome after a time limit: FEASIBLE / UNKNOWN must never be "optimal and final" (TC14), but may a FEASIBLE (non-proven-optimal) run be committed? | `TC/04` "رفتار خطا"; `TC/07` TC14; `TC/06` test 7 | RESOLVED part: status + gap + stop reason are stored and shown; never relabelled OPTIMAL. OPEN part → **N5-2** (commit of a FEASIBLE run with gap shown; UNKNOWN / INFEASIBLE never). |
| C-172 | Solver objective and weights are "explicitly not approved" (`solver_objective_weights`); spec suggests weighted tardiness + order moves, "not necessarily minimum makespan" | `TC/ENGINE_CONTRACT.json`; `TC/03` l.21; `TC/09` DEC-12 | OPEN → **N5-5**. Runs record `rule_set_status = TECHNICAL_DEFAULT` until approved; a committable run needs an APPROVED rule set (part of N5-2). |
| C-173 | ADR: worker = Celery + Redis, solver = OR-Tools with fallback and timeout; the repository has neither Celery wired nor OR-Tools installed (ADR-001 D4, D6) | `ADR`; `docs/adr/ADR-001.md` rows D4, D6 | PROPOSED (technical, ADR note in 05.3): OR-Tools CP-SAT as a pinned dependency (licence + dependency scan in 05.7), run in a separate worker process under the PHASE_01 job-run lifecycle with a DB-backed queue (same pattern as `engineering/dxf_jobs.py`); Celery wiring optional; memory / time caps per run. |
| C-174 | Resource-transfer approval: page 32 "approval button only for the Planner", page 31 supervisor "proposes resources", `TC/03` "with planning approval and a report of the negative effect on the donor line", PLAN-03 "donor effect calculated and approved"; `TC/05` "Planning / production manager see and approve the capacity effect" | 29_36 P31/P32 `permissions`; `TC/03` l.25; `TC/05` card 32 | OPEN → **N5-8**. |
| C-175 | FastTrack semantics: page 3 decision card «تأیید Fast Track سریال …», page 31 `priority_mode` "operation-level effect", QA 31 "cutting queue does not change without reason and freeze is respected", PLAN-04 "no starvation and audit" | `03_planning`; 29_36 P31; QA l.20; PLAN-04 | OPEN → **DEC-014**. |
| C-176 | Freeze zone (page 31 `freeze_zone` "do not silently move WIP") — horizon length and what is frozen are not defined | 29_36 P31 | OPEN → **DEC-014** / **N5-5** (freeze horizon parameter; no default number). PROPOSED behaviour: frozen operations of the committed version are fixed inputs of every run; moving one is refused (`FROZEN_OPERATION_MOVED`). |
| C-177 | Serial split across parallel lines: "needs split authorisation, batch / bundle traceability and approval" (`TC/03` l.26; DOMAIN l.12) — batches / bundles are PHASE_07 | as cited | OPEN → **N5-9**. PROPOSED: no split in PHASE_05 (one serial operation → one line). |
| C-178 | Sequence-dependent setup (`TC/03` B) vs standards that store setup per batch only (PHASE_04) | `TC/03` l.21; PHASE_04 `DurationSet` | PROPOSED: setup = per-batch value of the published standard, independent of sequence; sequence-dependent setup LATER (no data). |
| C-179 | Machines with several independent stations need an approved `machine_slots` | `TC/03` l.23 | PROPOSED: capacity 1 unless `slots_approved` is set by a second person (MFA); proposed slots are never used. |
| C-180 | Drying rack as a finite resource only "if rack space is limited" (`TC/03` l.54, TC07); rack capacities unknown | `TC/03`; PHASE_04 resource class kind RACK | PROPOSED: a WAIT operation consumes calendar time only; it occupies a rack resource only if a rack is registered with an approved capacity (cumulative constraint). |
| C-181 | Allowed working hours / rest / overtime "in a versioned rule table", labour law | `TC/03` l.52; `TC/09` DEC-06 | OPEN → **DEC-013** (overtime is not modelled until answered; the solver never schedules outside approved windows, `TC/06` "Solver حق دورزدن … ندارد"). |
| C-182 | "Commit" (DOMAIN), page 3 «تعهدها» (on track / at risk / late) and the PHASE_02 order line due date (customer-requested) | DOMAIN l.12; `03_planning` «وضعیت تعهدها»; PHASE_02 `commercial_customer_order_line` | PROPOSED: Commitment = Planning's promised completion per serial, versioned, separate from the requested due date; a gap between them is shown, not hidden. |
| C-183 | A changed commitment vs a changed customer due date (PHASE_02 CR, `decidePlanningChangeRequest`) | DECISION_LOG DEC-059 amendments; PHASE_02 contract | PROPOSED: a new schedule version creates new commitment versions; it never edits the order; a customer due-date change stays a PHASE_02 change request. |
| C-184 | Page 33 "impact analysis": PHASE_02 serves the identity / order part and answers `available: false` for materials / WIP / capacity / cost | `MOCK_UI_BINDING.md` §7.5; `getChangeRequestImpact` | PROPOSED: 05.4 fills the **capacity** section (affected commitments and load against the committed schedule, optionally a WHAT_IF run) as an additive response change; materials / WIP / cost stay LATER. |
| C-185 | DEC-059 C-A: cancelling a released order / line is "blocked until PHASE_05, where material and WIP disposition arrive" — but material is PHASE_06 and WIP PHASE_07 | DECISION_LOG l.178–180 | OPEN → **N5-10** (keep the cancel blocked until PHASE_07, or allow it in PHASE_05 for serials with no WIP and no material issue, with a capacity-impact check). |
| C-186 | Which OPC / standards drive the load of a serial: style revision → released package (DEC-082 pins BOM/OPC) → OPC revision → standards per exact scope (C-118) | DECISION_LOG DEC-082; PHASE_04 C-118 | RESOLVED: load = operations of the OPC revision pinned by the RELEASED package of the serial's style revision; standard per operation via `resolveTimeStandard` (exact scope). |
| C-187 | A serial whose style revision has no RELEASED package has no route | `TC/ENGINE_CONTRACT.json` `approved_OPC_revision` | RESOLVED (hard constraint): not schedulable (`OPC_NOT_RELEASED`); listed as "needs engineering" on page 3. |
| C-188 | Output units across families (shoe = pair, others = piece; DEC-058) on line load and page 3 counts | `TC/03` l.31; DEC-058 | RESOLVED: load in minutes; output counts are never summed across units / families (INV-05-12). |
| C-189 | Page 3 filters and rows show customer names | `03_planning` filters | NOTED: Planning already reads customers (`identity.customer.read`, matrix v2.1); field-level rules of PHASE_02 apply (customer representative masked for `management_viewer`). |
| C-190 | Page 3 «کسری‌های بحرانی», «یراق کد ۲۲۸۸ · کسری ۱۲۰ عدد» and the decision «تصمیم درباره کسری یراق» | `03_planning` | PROPOSED: LATER (PHASE_06); the card renders «به داده واقعی متصل نیست»; the code 2288 is a mockup example (C-127). |
| C-191 | Page 3 / 31 Gantt legend «اجرای واقعی», «انحراف» (actual vs plan) | `03_planning` Gantt | PROPOSED: LATER (PHASE_07); PHASE_05 shows the committed plan and the current scenario only. |
| C-192 | Page 30 `program_type` enum includes `campaign`; `PHASE_05.md` lists Season / Month / Week only | 29_36 P30; `PHASE_05.md` | OPEN → **N5-7** (CAMPAIGN kept as an optional kind only if the employer wants it). |
| C-193 | Forecast with or without customer: P30 `customer_id` "required for customer-specific plan" | 29_36 P30 | PROPOSED: `customer_id` nullable on a forecast line; consumption matching per N5-6. |
| C-194 | "Demand" as an entity (DOMAIN) vs PHASE_02 owning order lines | DOMAIN l.12; module ownership (`ARCHITECTURE_OVERVIEW_FA.md`) | PROPOSED: Demand is a read model over released order lines; each run snapshots it (hash); Planning never edits orders. |
| C-195 | Schedule repair "minimum moves, effect on due dates, need for re-approval" vs automatic application | `TC/03` l.28 | RESOLVED (spec + catalogue "scenarios do not change the live plan until approved"): repair creates a REPAIR scenario run; applying it needs the same approval as any commit; nothing is auto-applied. |
| C-196 | Any write of plans, dates or capacity to Rahkaran or to the legacy Planning workbook | ADR (Rahkaran read-only) | RESOLVED: none (ADR-001). |
| C-197 | Person names on the Gantt / roster vs personal-data minimisation (`TC/06`) and DEC-080 | `TC/06` "داده‌های محرمانه"; DEC-080 | PROPOSED (with N5-3): roster `display_label` may be a pseudonym; names visible only to planning / supervisor roles in scope; management sees counts; absences store kind only (S3). |
| C-198 | Solver jobs belong on page 36 (`TC/05` row 36 "Jobهای Solver, duration, cancellation, unsafe retry") — page 36 is a PHASE_01 page | `TC/05`; PHASE_01 page 36 | PROPOSED: job type `capacity_solve` appears on page 36 with the existing `requestJobCancel` (IT, `platform.ops.job.cancel`); planners cancel their own runs through `cancelScenarioRun`; both reach the same safe-cancel path. |
| C-199 | Page 32 «Download report with watermark of scenario state and hash of input data» | `TC/05` card 32 | PROPOSED: LATER (05.5 decides; export must neutralise CSV/formula injection, `TC/06` test 6); the run page shows state and `input_hash` on screen. |
| C-200 | `SnapshotAt` / `DataAge` on page 32 and "every scenario snapshots its contract version" | `TC/05` card 32; `TC/04` "روابط"; TC05 | RESOLVED (spec): a run stores `input_hash`, calendar revision ids, standard ids, rule-set version and `queued_at`; apply refuses a run whose inputs changed since (`INPUT_SNAPSHOT_STALE`). |

Summary:
- RESOLVED by rule / precedence: C-150, C-152, C-154, C-160, C-171 (reporting part), C-186, C-187, C-188, C-195,
  C-196, C-200.
- PROPOSED (technical, for reviewer / employer): C-146, C-147, C-148, C-149, C-153, C-157, C-158, C-161, C-163, C-166,
  C-167, C-168, C-170, C-173, C-176 (behaviour), C-178, C-179, C-180, C-182, C-183, C-184, C-190, C-191, C-193, C-194,
  C-197, C-198, C-199.
- OPEN, owned by decisions: DEC-012 (C-151), DEC-013 (C-159, C-181), DEC-034 (C-159), DEC-014 (C-175, C-176),
  DEC-011 follow-up (C-169), new N5-2 (C-164, C-165, C-171), N5-3 (C-155, C-197), N5-4 (C-156, C-157), N5-5 (C-172,
  C-176), N5-6 (C-162), N5-7 (C-161, C-192), N5-8 (C-174), N5-9 (C-177), N5-10 (C-185).
- NOTED: C-189.
- Count: **55** (C-146 … C-200).

## 4. Decided vs open (per decision)
| Decision | Register status | PHASE_05-blocking? | What it blocks | Inputs |
|---|---|---|---|---|
| DEC-012 SWU definition + rework policy (P0, gate Phase-5) | OPEN | **No for building; yes for the Gate as registered** (gate Phase-5) unless the employer moves the rework/setup credit part to PHASE_07 | any SWU figure on pages 3 / 32 (no field exists); rework credit is PHASE_07 anyway | DECISION_INPUTS §1 |
| DEC-013 calendar, shifts, breaks, skills, holidays / downtime (P0) | OPEN | **Yes** — no approved calendar ⇒ no available minutes ⇒ no firm commitment | `approveCalendarRevision`, `applyScenarioRun` (409); capacity read model answers `NO_APPROVED_CALENDAR` | §2 |
| DEC-034 two rotating shifts, 10/12 people (P1) | OPEN | Yes, through DEC-013 (content of the calendar and roster) | `approveCalendarRevision` | §3 |
| DEC-014 FastTrack + anti-starvation (P1) | PROPOSED | No for building; yes for PLAN-04 | `approveFastTrackRequest` (requests and WHAT_IF simulation allowed) | §4 |
| DEC-015 stock meaning (P0, PHASE_06) | OPEN | No (PHASE_05 does not net stock, C-163) | netting columns of page 30 (LATER) | §5.1 |
| DEC-016 Rahkaran snapshot validity (P0, PHASE_06) | OPEN | No | nothing in PHASE_05 (material master `as_of` shown) | §5.2 |
| DEC-017 unit conversion table (P0, PHASE_06) | OPEN | No — PHASE_04 already built approved conversions (DEC-076) and DEC-058 fixes order units | nothing in PHASE_05 | §5.3 |
| DEC-033 tool fabrication supply (P1, PHASE_06) | PROPOSED | No — PHASE_03 already separates tool fabrication (supplier promises) from material purchasing | nothing; promise dates are read as `TOOL_PROMISE` (C-167) | §5.4 |
| DEC-011 time method sheet (P0, PHASE_04) | APPROVED (a) — closed until the sheet is signed | **Yes in practice** (C-169): without PUBLISHED standards every serial is non-committable | firm commitments on real data | §5.5 |
| DEC-058 units, DEC-082 package pins BOM/OPC, DEC-059 C-A cancel | APPROVED / PROVISIONAL | reused | — | — |
| N5-1 PHASE_05 permission matrix v5.0 (new, P0) | — | **Yes** (deny by default) | every PHASE_05 operation | PERMISSION_MATRIX_DRAFT §13 |
| N5-2 firm-commit rule (new, P0) | — | **Yes** | `applyScenarioRun` | DECISION_INPUTS §7 |
| N5-3 planning roster without HR data (new, P0) | — | **Yes** (Gate "zero person overlap" needs persons) | `createWorkforceMember`, `proposeMemberSkill`, `approveMemberSkill`, `recordPlannedAbsence` | §7 |
| N5-4 machine register and page 51 split (new, P1) | — | Yes (Gate "zero machine overlap" needs machines) | `registerMachine`, `approveMachineSlots` | §7 |
| N5-5 solver rule set (objective, time limit, freeze horizon) (new, P1) | — | No for WHAT_IF (technical default labelled); yes for a firm commit (via N5-2) | committable runs | §7 |
| N5-6 forecast consumption rule (new, P0 — PLAN-01) | — | Yes for PLAN-01 | `applyForecastConsumption` | §7 |
| N5-7 program periods and approver (new, P1) | — | No (programs can be drafted) | `approveProgramVersion` | §7 |
| N5-8 resource-transfer approver (new, P1) | — | Yes for PLAN-03 / Gate (c) | `approveResourceTransfer` | §7 |
| N5-9 serial split across lines (new, P2) | — | No (default: no split) | nothing (no operation) | §7 |
| N5-10 cancel after release (new, P1) | — | No for PHASE_05 build; changes a PHASE_02 refusal | PHASE_02 `createChangeRequest` cancel kinds after release (unchanged until decided) | §7 |

Already decided and reused: DEC-001 (stack incl. OR-Tools / Celery), DEC-002 (web), DEC-003/056 (users created by the
owner; admin ≠ business approval), DEC-028 (raw files local only), DEC-032 (maker-checker), DEC-047 (deny by default),
DEC-058 (order units PIECE / PAIR), DEC-061 + employer 2026-12-18 (mockup fidelity ≥ 95 % on every page and width),
DEC-068 (2-hour default: every recommendation in the packet draft is written to be safe as PROVISIONAL), DEC-074
(matrix v4.0: `planning_officer` already reads OPC / standards), DEC-075 / DEC-082 (release rule set; package pins BOM /
OPC), DEC-080 (no operator identity in observations), DEC-083 (targeted tests per step, full CI before the Gate).

## 5. Ownership per unit
| Unit | Owns (writes) | Reads | Never |
|---|---|---|---|
| Planning (برنامه‌ریزی) | programs, forecast lines, consumption, line instances, scenarios, transfers, estimates, runs, schedule versions, commitments, FastTrack requests | released orders / serials (PHASE_02), released packages, OPC, published standards (PHASE_04), tools (PHASE_03), calendars, roster, machines, downtime | edit orders, standards, OPC, calendars, machines or downtime; apply a WHAT_IF run; commit from an unpublished standard (TIME-01) |
| Planning manager (new role, N5-1) | approval of programs, runs, transfers, estimates, FastTrack | as Planning | approve own scenario / request (maker ≠ checker) |
| Production (manager) | calendar revisions (interim, DEC-013), roster entries and shift assignments (N5-3), skill approval (interim) | committed schedule of own lines | approve the schedule alone; see salary (none exists) |
| HR | — in PHASE_05 (module PHASE_10); later owner of skills and absences | — | — |
| Maintenance (نت) | machine register, slots (approval), downtime, release to production (N5-4) | committed schedule (affected operations) | change the schedule |
| Line supervisor | propose transfers / planned absences in own line (scope LINE, proposal) | own line's schedule | approve transfers of own line alone (N5-8) |
| Commercial | — (orders stay PHASE_02) | commitments of own customers' serials | edit commitments |
| IT ops | solver job health and safe cancel (page 36) | job runs | approve or apply runs |
| Rahkaran owner | — | — | — (no write from our system, ADR-001) |

## 6. Interfaces to PHASE_02, PHASE_03 and PHASE_04
| From | Object (table) | Used by PHASE_05 for | Rule |
|---|---|---|---|
| PHASE_02 | `commercial_customer_order` / `_line` (status RELEASED_TO_PLAN), `identity_serial` (ALLOCATED), `identity_serial_snapshot` | firm demand, serial identity, requested due date, quantity, unit | read only; a released order line = one serial (DEC-006 L-A); never edited (C-194) |
| PHASE_02 | `identity_style_revision`, `identity_product_class` (`uom_code`, product type) | style revision of the serial → package → OPC; unit PIECE / PAIR (DEC-058); line ↔ product types | read only |
| PHASE_02 | `commercial_order_change_request` + `getChangeRequestImpact` | page 33 capacity section (C-184); cancel after release (N5-10) | additive response change in 05.4; PHASE_02 decisions unchanged |
| PHASE_03 | `engineering_technical_package` (RELEASED, DEC-075 / DEC-082 pins) | route of the serial | no release ⇒ not schedulable (C-187) |
| PHASE_03 | `toolroom_tool_instance` (condition, location), `engineering_die_revision` / `_jig_revision` / `_cliche_revision` | tool availability; tool copies as no-overlap resources | APPROVED revision + usable instance; no PHASE_05 write to the toolroom (C-167, C-168) |
| PHASE_03 | `engineering_tool_fabrication_request`, `supply_supplier_promise` | earliest start for operations needing a tool in fabrication | `TOOL_PROMISE` unverified constraint; DEC-033 stays PHASE_06 |
| PHASE_04 | `engineering_opc_revision` / `_opc_operation` / `_opc_dependency` (FINISH_START) / `_opc_resource_requirement` | operations, precedence, required resource classes (SKILL, MACHINE_CLASS, TOOL_KIND, RACK) | APPROVED revision pinned by the RELEASED package; OPC never assigns a line (PHASE_04 sign-off row 19) |
| PHASE_04 | `engineering_time_standard` (PUBLISHED) via `resolveTimeStandard` | person-min / machine-min per unit, setup per batch, wait calendar-min | exact scope only; otherwise `NO_APPROVED_STANDARD` → warning in WHAT_IF, **block** for commit (TIME-01, TC01, TC19); each run snapshots the standard ids (TC05) |
| PHASE_04 | `engineering_resource_class` | skill classes for skill validities, machine classes for machines | read only; classes stay Engineering-owned |
| PHASE_04 | `getBomAggregate` (released BOM) | gross material requirement of a program (page 30) | no netting (C-163) |
| PHASE_01 | job runs (`platform_job_run`, page 36), parameters (rule set), approvals / tasks, audit / outbox, org units | solver jobs, rule-set values, decision inbox, events | job type `capacity_solve` is cancellable, not protected |

Events (proposals for `docs/integration/EVENT_CATALOGUE.md`, 05.6): `ProgramVersionApproved`, `ForecastConsumed`,
`CalendarRevisionApproved`, `MachineRegistered`, `MachineUnavailable` (handoff), `MachineReleasedToProduction`,
`ScenarioRunQueued`, `ScenarioCalculated` (handoff), `ScenarioApproved` (handoff), `ScheduleReleased` (handoff, =
ScheduleVersion committed), `CommitmentChanged`, `ResourceTransferApproved`, `FastTrackApproved`,
`ShiftAssignmentPublished` (handoff).

## 7. Gate and acceptance trace (planned)
| Gate item / case | Proof planned | Step |
|---|---|---|
| (a) zero person / machine overlap | CP-SAT `NoOverlap` per person, machine slot and tool copy + an **independent checker** (pure Python, sweep over intervals) run on every SUCCEEDED run and again at apply; property test with random instances; DB EXCLUDE constraint (`tstzrange` overlap per resource) on committed allocations as the last line of defence; PLAN-02, TC08 | 05.2, 05.3 |
| (b) WHAT_IF separate from Commit | WHAT_IF / WHAT_IF_UNVERIFIED runs refused by `applyScenarioRun` (`SCENARIO_NOT_COMMITTABLE`); a WHAT_IF run writes no schedule version / commitment (DB CHECK + test); 29_36 QA 32 "Scenario Draft does not change the live plan" | 05.2–05.4 |
| (c) resource transfer effect on both lines | `ResourceTransfer` effects computed from one run (donor, receiver, net); approval refused without them; QA 32 "two workers moved", TC09 | 05.3, 05.4 |
| (d) safe timeout / cancel | time limit → stop reason TIME_LIMIT + FEASIBLE / UNKNOWN + gap, never OPTIMAL (TC14); cancel QUEUED → CANCELLED at once, RUNNING → CANCEL_REQUESTED → CANCELLED at the next solver callback, no partial result kept; worker crash → FAILED `RUN_STALE`; `TC/06` test 7 | 05.3, 05.4, 05.7 |
| (e) unapproved data never creates a firm commitment | apply guard list (N5-2): APPROVED calendar(s), PUBLISHED standard for every operation, RELEASED package, APPROVED rule set, approved skills / slots only, no estimate; tests per refusal reason; TIME-01, TC01, TC19 | 05.3, 05.4 |
| PLAN-01 | consumption ledger + UNIQUE + aggregate invariant; QA 30 example as a synthetic golden test | 05.3 |
| PLAN-03 / PLAN-04 | transfer approval; FastTrack with cap / ageing / freeze (after DEC-014) — property test "no non-FastTrack serial waits beyond the approved bound" | 05.3 |
| TC10–TC12 | skill eligibility (expired / LEARNER never chosen for a TRAINED-only requirement), downtime = zero capacity, calendar-effective minutes without double counting of a person / machine | 05.3 |
| TC13 | PHASE_05 part: tool availability; material / QC parts are `unverified_constraints` (C-164/165) → full TC13 in PHASE_06 / 08 | 05.3, later |
| Pages 3, 30, 31, 32, 33 (capacity part), 51 (PHASE_05 part) | E2E + 4 widths ≥ 95 % fidelity after sign-off (§8) | 05.5 |

## 8. Out of scope / proposed for later
- Stock netting, shortages, reservations, material ETA (PHASE_06; DEC-015 / DEC-016 / DEC-017).
- Execution events, WIP progress, batches / bundles, actual vs plan, serial split (PHASE_07; N5-9).
- Quality holds and calibration validity (PHASE_08).
- SWU credit ledger, rework / setup credit, labour performance (PHASE_07 / PHASE_10; DEC-012 part 2).
- Maintenance orders, spare parts, calibration records (PHASE_07 part of page 51).
- HR skill master, certificates, salary (PHASE_10).
- Sequence-dependent setup matrix (C-178), overtime planning (DEC-013), scenario report export (C-199).
- **UI sign-off request (not a decision):** pages 3, 30, 31, 32, 51 and the PHASE_05 additions of page 33 have no
  sign-off row; the orchestrator should ask the employer to confirm each mockup (with the rejected mock elements of
  MOCK_UI_BINDING §10) before 05.5, as was done for pages 5 / 6 / 15 / 16.
