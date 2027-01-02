# PHASE_07 / 07.1 — Discovery & Contract (Cutting & Production MES)

Status: DRAFT, reviewed PASS for 07.1; sections 6 – 8 and 15 – 17 changed by step 07.3 part A (2026-12-22, see 7.7).
**Work ahead: PHASE_07 is NOT formally started.** PHASE_06 is still being built (its 06.4 is in review) and the phase
file forbids executing a dependent phase before the earlier Gate; this step only writes documents and a planned
contract. No migration, model, service, screen or real data is touched, and nothing here is an approved business rule.

Phase file: `handoff/03_PHASE_PLAN/PHASE_07.md`. Pages: 21 (cutting), 22 (lines), 23 (operator terminal), 28 (line
supervisor), 48 (hall board), 51 (maintenance and calibration, the part left over by PHASE_05, C-157 / C-158). None of
the mockups is signed off (`docs/ui/MOCKUP_SIGNOFF.md` has no row for them); their numbers are samples.

**Machine and private sources.** Written on `cloud-vm`; `ALEEKHAN_PRIVATE_DIR` is not set and no private file was
opened. The station list of the old progress workbook (`reporting/report.xlsm`, C-120) is therefore unknown. Station
names, reason codes, defect codes, tolerances, devices, people and instruments are asked in
`PHASE_07_DECISION_INPUTS.md` section 16; none is invented.

**Gap in the design pack.** `21_28_production_quality/` has no `assets/` folder and no `DESIGN_CONTRACT.json`, although
its README and `index.html` refer to them. Pages 21, 22, 23 and 28 are bound from `DATA_MODEL.md`, `API_CONTRACT.md`,
`QA_TESTS.md` and the preview images only; hidden states of those pages could not be read.

Short names: `DOMAIN`, `STATE_EVENT` = the files in `handoff/02_DOMAIN_CONTRACTS/`; `ROLES` =
`handoff/05_SECURITY/ROLE_PERMISSION_MATRIX_FA.md`; `TC/nn` = `handoff/10_REFERENCE_SPECS/time_capacity_v1/nn_*`;
`21_28`, `45_52` = the design packs. Status words: RESOLVED (cites a rule), PROPOSED (technical, reviewer confirms), OPEN
(cites the decision), NOTED (no business effect).

Companions: decisions `PHASE_07_DECISION_INPUTS.md` (DEC-018, DEC-112 … DEC-124; the decision register and older reports
call them N7-1 … N7-13, N7-k = DEC-(111+k)), Persian packet
`PHASE_07_DECISION_PACKET_DRAFT.md`, contract `docs/api/planned/phase-07.yaml` (122 operations on 109 paths, 12 tags, 44
permissions), test `backend/platform_core/tests/test_api_contract_planned_phase07.py`.

## 1. Acceptance cases and Gate trace

| Source | Requirement | How it is met | Proof in 07.3 / 07.4 |
|---|---|---|---|
| WIP-01 (P0) | output above predecessor input is rejected | quantity rule in section 7, checked by the engine and by a DB trigger under the batch lock (P07-INV-01 … 04) | property test on random OPC graphs with several predecessors and BOM multipliers; two parallel postings for the last unit |
| WIP-02 (P0) | split over parallel lines: complete genealogy and permission | approved line-split request (DEC-114), also when somebody simply opens two batches; split / merge links and paired ledger entries (P07-INV-06, 07) | trace from any unit group back to work order, package and issued lots; attempt without approval |
| WIP-03 (P0) | rework never credits quantity or SWU twice | a returned unit is its own movement, never new intake; first-pass output is the only creditable event (P07-INV-05) | TC15, TC16; repeated rework of one unit |
| WIP-04 (P1) | offline replay is idempotent, conflicts resolved | permanent unique `device_event_id`, conflict queue (section 7.5, DEC-018) | replay after 24 h, reordered batch, wrong clock, activity closed meanwhile |
| Gate | shift handover and undo are audited | frozen handover snapshot; reversal entries only (P07-INV-08, 10) | no UPDATE / DELETE grant or trigger path on the ledger |
| 21_28 QA 21 | issue fits grade and package; complete sets ≤ limiting part; receiver confirms the count | grade is checked by PHASE_06 at reservation; sets are derived (7.2); `receiveBatchTransfer` | contract test, engine test |
| 21_28 QA 22 | no double booking; both lines' capacity visible; plan changed only in Planning | page links to `proposeResourceTransfer` (PHASE_05) | link only |
| 21_28 QA 23 | output ≤ remaining; repeated token has no effect; clock drift before commit | same rules as WIP-01 and WIP-04 | as above |
| 21_28 QA 28 | no comparison of raw piece counts between operations; both targets kept | one row per person **and** operation, no total; target revisions | contract test exists |
| 45_52 QA 48 | no salary, price or confidential data; last-sync time | own schema with a personal-field ban; `as_of` | contract test exists |
| 45_52 QA 51 | expired instrument not valid for QC | only `calibration_state` VALID counts; EXPIRED, FAILED and NEVER_CALIBRATED do not; read by PHASE_08 | PHASE_08 |
| TC13 | held batch or missing material blocks start and names the owner | `BATCH_ON_QUALITY_HOLD`, `LOT_ON_QUALITY_HOLD`, `MATERIAL_NOT_ACCEPTED`, `TOOL_NOT_READY`; fixed, no override (section 8.1) | engine test, contract test |

General Gate conditions still missing by nature of work ahead: employer's start, accepted PHASE_06, approved permission
matrix, real screens.

## 2. Scope per entity

| Entity → table | Decided | Proposed here | Open |
|---|---|---|---|
| Work order → `production_work_order` | linked to serial and approved OPC revision (DOMAIN l.15) | one live order per serial; package, BOM and OPC pinned at release | start conditions DEC-116; cancelling DEC-123 |
| Batch → `production_work_batch` | STATE_EVENT states; `(work_batch_id, serial_id, opc_revision_id)` agreed with PHASE_08 | states SCRAPPED, MERGED and CANCELLED added; quantity in output units | — |
| Batch operation → `production_batch_operation` | output never above input | one row per OPC operation at release, multiplier frozen | — |
| Quantity ledger → `production_quantity_ledger`, `production_wip_balance` | atomic moves, no negative (DOMAIN l.15) | append-only integer entries between buckets | undo rights DEC-117 (a) |
| Split / merge → `production_batch_link`, `production_line_split_request` | split needs permission and trace (DEC-092 PROVISIONAL (a): comes in phase 7) | approval at work-order level | DEC-114 (a) APPROVED: planning manager |
| Bundle, label → `production_bundle`, `production_bundle_label` | — | group only, holds no quantity; opaque label | QR policy DEC-018 |
| Activity → `production_activity`, `…_participant` | real time of people and machines separate from standard (TC/03) | several persons allowed up to `max_persons` | by their minutes, DEC-113 (a) APPROVED |
| Quality interface → `production_qc_submission`, `production_qc_disposition_entry` | agreed with PHASE_08 (section 15) | `batch_operation_id`, `source`, `is_final_gate`, reversal | — |
| Rework, scrap, replacement → `production_rework_order`, `production_replacement_request` | separate route and real time (TC/03) | returned once per failure | — (DEC-113, DEC-115 (a) APPROVED) |
| Material → `production_material_receipt`, `…_batch`, `production_material_consumption`, `production_material_return_request` | Warehouse alone posts stock | mirrors one ISSUE entry, no stock effect | — (DEC-122 (a) APPROVED) |
| Handover between lines → `production_batch_transfer` | receiver confirms (21_28 QA 21) | usable quantity = receiver's count | — |
| Shift → `production_shift_instance`, `…_target_revision`, `…_presence`, `production_shift_handover` | one shift 07:50–17:30, Sun–Thu, three breaks, 520 min (employer) | window from the APPROVED calendar, never typed | DEC-118, DEC-120 |
| Stops → `production_downtime`, `production_reason_code` | machine stops exist: `maintenance_downtime` (PHASE_05) | line / station / activity stops only; reference to the machine stop | — (DEC-119 (a) APPROVED) |
| Station, device, offline event → `production_station`, `production_terminal_device`, `production_offline_event` | personal operator accounts, internal network (DEC-052) | nothing seeded | DEC-018 |
| Maintenance order, instrument, calibration → `maintenance_order`, `maintenance_spare_part_need`, `maintenance_instrument`, `maintenance_calibration_record` | C-157, C-158 | needs and dates only, no stock or purchase | — (DEC-124 (a) APPROVED: the maintenance officer) |
| SWU credit | value not fixed (DEC-012 (b)); DEC-113 (a) APPROVED: only first-pass good work earns | not in the contract | the SWU number |

Not in PHASE_07: inspection, defect master, grade, hold, NCR, CAPA, deviation (PHASE_08); finished goods (09); payroll,
cost (10); AI actions (11); import of old progress records (12).

## 3. Conflicts

| ID | Conflict | Sources | Resolution |
|---|---|---|---|
| P07-C-01 | Path families: `/cutting/boards/commands/StartCut` (21_28), `/production/batches`, `/production/activities` (STATE_EVENT), `POST /production/operation-events` (TC/04), repository style `/{resource}/{id}/{action}` | as named | PROPOSED: repository style (C-09); map in section 11 |
| P07-C-02 | BOM gives two multipliers for a cut part: `path_quantities` (engineering) and `PART.cut_qty_per_unit` (production sheet) | `engineering/bom_aggregate.py`, `bom_models.py` | PROPOSED: they must be equal; otherwise release of the work order is refused (`CUT_QTY_MISMATCH`) and Engineering corrects the BOM. Whether the factory cuts extra on purpose is asked (DEC-115) |
| P07-C-03 | BOM quantities are decimals, pieces are whole | `qty_per_parent` Decimal | PROPOSED: a node used by an operation must have a whole path quantity (`NODE_QUANTITY_NOT_COUNTABLE`); metres of leather are material, not pieces |
| P07-C-04 | "8 single shoes are not 4 pairs" (TC/10 E): with one BOM node of quantity 2 per pair, 2 left shoes would count as a set | TC/10; `UnitOfMeasure` PAIR | PROPOSED: count alone cannot prove a pair. A product counted in PAIR needs separate left / right nodes, or a pairing operation with whole pairs as output; else the work-order release warns `LEFT_RIGHT_NOT_SEPARATE` (07.3: the data does not show a pairing operation, so every PAIR product with an even part quantity is warned). Engineering question F-6 |
| P07-C-05 | The committed schedule has one row per serial and operation, so it cannot show one operation on two lines | `planning/models.py` unique (schedule_version, serial, opc_operation) | PROPOSED: production runs its approved split; Planning keeps one planned row and reads progress. A planning extension is a separate change (section 18) |
| P07-C-06 | "Approval of line split" is a Planning right (DOMAIN l.12) while Production executes it | DOMAIN l.12, l.15 | RESOLVED, DEC-114 (a) APPROVED: the approval stays with Planning |
| P07-C-07 | A split could be bypassed by opening two batches and sending each to another line | own analysis | PROPOSED: the approval is checked at `assignBatchLine`, for every live batch of the work order. One approved request must hold **all** lines of the operation (REV-0961) |
| P07-C-08 | Page 51 and `maintenance_downtime` already record machine stops; pages 22 / 23 want `StartDowntime` / `RegisterDowntime` | PHASE_05 services | PROPOSED: machine stop = existing `recordDowntime`; `production_downtime` covers stops without a machine and only references the machine stop. Minutes of one stop are counted in one table |
| P07-C-09 | The `Idempotency-Key` record lives 24 h (`engine/idempotency.py`), an offline device may come back after a weekend | code | PROPOSED: permanent unique `device_event_id` and `posting_key` in the domain tables |
| P07-C-10 | Names containing "token" are redacted and refused in event payloads; page 23 calls it `ActionToken` | `engine/redaction.py` | RESOLVED: `Idempotency-Key` online, `device_event_id` offline, `label_no` / `qr_text` for labels |
| P07-C-11 | PHASE_06 lets a serial return up to "issued − returned"; consumption by Production is unknown to it, so consumed + returned could exceed issued | `warehouse/postings.py` `_issued_to`, `RETURN_EXCEEDS_ISSUE` | BUILT (07.2 part B) on the side of Production: a return request or a use above what is left is refused, and what the warehouse takes back without a request counts at once. The warehouse can still take back more than is left; `overdrawn_qty` shows it. That the warehouse posts only against a request needs a change there (section 18) |
| P07-C-12 | Extra leather after scrap: PHASE_06 reserves at most the BOM requirement of the serial | `warehouse/separations.py` | OPEN → DEC-115 (right) and a warehouse extension (path); until then an approved replacement that needs material waits with a task |
| P07-C-13 | Opening stock is one unlotted lot per material (DEC-095 (c)), "complete genealogy" ends there | DECISION_LOG | BUILT: genealogy shows `lot_traceable = false` and is never `complete` then; WIP-02 is proven for batches and lines, not for such lots |
| P07-C-14 | `warehouse.stock_transaction.issued` carries only ids of the transaction, no serial or lot | `docs/integration/EVENT_CATALOGUE.md` | BUILT: consumer `production.material_receipts` reads the entries of the transaction in the ledger, read only |
| P07-C-15 | DEC-012 is APPROVED as (b), but its text settles no rework credit; it moves the scale **and** the rework / setup policy before phase 7 | `control/decisions/DEC-084_PHASE05_PACKET.md` l.109–118 | RESOLVED for the credit, DEC-113 (a) APPROVED: rework and setup earn nothing. OPEN: the SWU number. Pages 22, 23, 28 and 48 show SWU in every mockup; until the number is given they show «در انتظار تصمیم» |
| P07-C-16 | No time standard is published (DEC-011 method sheet unsigned), so percent of target cannot be computed | DEC-011; TC/03 | PROPOSED: `NO_APPROVED_STANDARD`, minutes null, never 0 |
| P07-C-17 | A schedule can be committed only with published standards; requiring a committed schedule would stop production | PHASE_05 commit rule | RESOLVED by DEC-116 (a): warning, not a block |
| P07-C-18 | Shift handover presumes a next shift; the factory has one shift a day | employer fact; page 28 | RESOLVED: DEC-118 (a), handed to the supervisor of the next working day |
| P07-C-19 | Page 48 needs a screen without a person; accounts exist only for people, an operator session ends after 8 h idle / 12 h at most | `AccountKind`; DEC-052 | RESOLVED by DEC-121 (a), APPROVED 2026-12-24: the screen has an account of its own (kind DISPLAY), the one exception to DEC-052 (section 9.1) |
| P07-C-20 | ROLES gives the operator "P station quantity", the supervisor only "R WIP" | ROLES l. Production Operator, Line Supervisor | RESOLVED by DEC-112 (a): supervisor may record for his own line, always under his own name |
| P07-C-21 | "Rate of match at delivery" and "operator time overlap" look like judgements of people | pages 21, 28 | PROPOSED: overlap is a flag for review, no score |
| P07-C-22 | Page 21 `InspectLeather` belongs to incoming quality | 21_28 page 24; PHASE_06 / 08 | RESOLVED: page 21 only shows the lot's quality state; inspection stays with Quality |
| P07-C-23 | Setup and waiting operations have no pieces | `op_kind` SETUP, WAIT | PROPOSED: SETUP is time only and left out of the quantity graph; WAIT is passed with its pieces and carries no person minutes (TC/10 C) |
| P07-C-24 | Station title ≠ operation | C-120, `OperationTemplate.legacy_aliases` | PROPOSED: a station groups operation templates; mapping from the old list waits for F-1 |
| P07-C-25 | Is cutting a line? Handover "cut → line" needs both sides to be a `LineInstance` | PHASE_05 `resources` | OPEN → fact F-2; the contract works if cutting is registered as a line |
| P07-C-26 | The audit chain takes one global lock per write; hundreds of taps at the end of a shift queue behind it | audit service | NOTED: measure in 07.7 (P07-R-05), do not weaken the chain |
| P07-C-27 | Skill: TC/03 "a low-skilled operator cannot replace a skilled one just because he is free", TC10 and TC/06 l.18–20 (qualification is not bypassed; without skill data no firm plan) against practice on day one, when skill records may be incomplete | TC/03, TC/06, TC/07; `workforce_skill_validity` | RESOLVED by DEC-116 (a), as in the handoff: no valid record, no start. Applies only to operations whose OPC asks for a skill; LEARNER never counts as TRAINED (existing rule) |
| P07-C-28 | Tool, last, blade, cliche or press missing blocks the operation (TC/03 «شرایط خاص»). Dies, jigs and cliches are readable (`toolroom` condition, linked in `OpcResourceRequirement`); a requirement that names only a tool kind, and shoe lasts, have no readable record today | TC/03; `toolroom/models.py`; `engineering/opc_models.py` | RESOLVED as a rule: `TOOL_NOT_READY`, no override. PROPOSED: ready = an instance of the required revision AVAILABLE or ISSUED to this serial; quarantined, in repair, missing, scrapped or issued to another serial = not ready. A tool that cannot be read counts as not ready; it must be registered first (F-14) |
| P07-C-29 | A lot can go on quality hold after it was issued; PHASE_06 checks only at issue | `warehouse/separations.py`; TC/03, TC13 | RESOLVED as a rule: Production asks `quality_hold_state` (PHASE_08) for batch and lots at each start; ON_HOLD and UNKNOWN stop it (8.1) |
| P07-C-30 | Customer returns: the batch is already delivered, its order may be CLOSED, and "good output never above plan" would be broken by counting the units again | PHASE_08 / 09 threads | RESOLVED between the threads: separate RETURNED_GOODS batch outside the order quantity, service `open_returned_goods_rework` (section 15); the same for goods Quality blocks in the store; no HTTP operation |

## 4. Decided and open

Decided and used: DEC-003 (users only inside the system), DEC-011 (a), DEC-012 (b), DEC-052 (network and personal
operator accounts), DEC-082 (release pins BOM and OPC), DEC-095 (c); the shift facts above. PROVISIONAL and used: DEC-015
(a), DEC-092 (a), DEC-093 (a). "10 / 12 persons" is ignored on the employer's word; staffing is person by person.

| Open | P | Blocks (409 `RULE_NOT_APPROVED`) | Does not block |
|---|---|---|---|
| ~~DEC-112~~ permissions: APPROVED (a), 2026-12-22 | P0 | nothing more; no role has a right until 07.4 seeds section 9 | — |
| ~~DEC-113~~ credit: APPROVED (a), 2026-12-23 | P0 | every SWU and earned figure, until the SWU number is given | quantities, rework, target in person-minutes |
| ~~DEC-114~~ line split: APPROVED (a), 2026-12-23 | P0 | nothing more | split on the same line |
| ~~DEC-115~~ scrap, replacement: APPROVED (a), 2026-12-23 | P0 | nothing more | output, returned rework |
| ~~DEC-116~~ start conditions: APPROVED (a), 2026-12-22 | P0 | nothing more: no skill record stops, no committed plan warns | — |
| ~~DEC-117~~ undo: APPROVED (a), 2026-12-23 | P0 | nothing more: operator, then supervisor, then production manager, also when nobody hands the shift over (7.3.2) | — |
| ~~DEC-118~~ handover: APPROVED (a), 2026-12-23 | P0 | nothing more: the supervisor of the next working day accepts or disputes (section 8) | — |
| ~~DEC-119~~ stops: APPROVED (a), 2026-12-23 | P1 | nothing more: the supervisor records, the production manager approves reasons | machine stops (PHASE_05) |
| ~~DEC-120~~ personal data: APPROVED (c), 2026-12-23 | P1 | nothing more; how long the figures are kept is open (F-10), nothing is deleted | recording work |
| ~~DEC-121~~ hall board: APPROVED (a), 2026-12-24, with an account of its own for the screen | P1 | the percent (SWU number) | `getPublicLineBoard`, the account of the screen |
| ~~DEC-122~~ material: APPROVED (a), 2026-12-24 | P1 | nothing more; open: which items are leather, lining or upper, and the reasons for waste (both lists are empty, 8.3) | — |
| DEC-123 cancelling | P1 | `cancelWorkOrder` | hold / resume |
| ~~DEC-124~~ maintenance: APPROVED (a), 2026-12-24 | P2 | nothing more: the maintenance officer opens and ends repair orders and records calibrations, Quality reads the instruments; the list of instruments with their certificates (F-11) comes from the factory | machine stops (PHASE_05) |
| DEC-018 labels, devices, limits. Its offline part is APPROVED (a), 2026-12-23 06:40 UTC: for now nothing is recorded while the hall network is down | P1 | `registerTerminalDevice`, `revokeTerminalDevice`, `issueBundleLabel`, `lookUpBundleLabel`, `syncOfflineEvents`, `resolveOfflineConflict` | online terminal |

## 5. Reuse of PHASE_02 – 06

| Needed | Existing thing used as it is | PHASE_07 adds |
|---|---|---|
| Serial, quantity, unit | `product_identity` serial; status `IN_PRODUCTION` is reserved for this phase | asks the owner module's service to set it at the first start; never writes the table |
| Route and parts | RELEASED `TechnicalPackage`, `OpcRevision`, `OpcOperation`, `OpcDependency` (FINISH_START), `path_quantities`, `topological_levels` | frozen copy of multipliers and lines per batch |
| Cut list | `ProductionSheet`, `getProductionSheetCutList` | link on page 21 |
| Plan | COMMITTED `ScheduleVersion`, `OperationInstance` | read for line proposal and target source |
| Lines, calendar | `LineInstance`, APPROVED `CalendarRevision`, `CalendarShift`, `CalendarBreak` | shift **instance** per line and date (does not exist today) |
| People | `WorkforceMember`, `SkillValidity`, `ShiftAssignment`, `PlannedAbsence` | presence per shift, participants |
| Machines | `maintenance_machine`, `maintenance_downtime`, `recordDowntime`, `releaseMachineToProduction` | nothing in those tables |
| Moving people or machines | `proposeResourceTransfer`, `approveResourceTransfer` | link on pages 22, 28 |
| Material | `warehouse_stock_ledger` ISSUE / RETURN, `issue_separation`, `post_return` | receipt, consumption, return request |
| Tasks, documents | `createTask`, document revisions | extra material, disputes, certificates |
| Command pattern | first argument `caller: Caller`, keyword arguments, `unit_of_work`, audit and outbox in one transaction, `idempotency_lock` + `guard_replay`, `refuse()`, `check_version`, DB guards | own refusal enum `R7` |

## 6. Data table (logical; 07.2 fixes DDL)

All tables: UUID key, `created_at` UTC, `created_by`; mutable ones `row_version`. Migration numbers are not reserved:
this branch ends at 0056 and other branches also add migrations.

| Table | Main columns | Keys and checks |
|---|---|---|
| `production_work_order` | order_no, serial_id, technical_package_id, bom_revision_id, opc_revision_id, quantity, uom, schedule_version_id?, status, released_by / at | FK all; partial UNIQUE(serial_id) while live; quantity > 0; pins NOT NULL once released and immutable (trigger) |
| `production_work_order_separate_pair` | work_order_id, first_operation_id, second_operation_id, confirmed_by, confirmed_at | UNIQUE(work_order, first, second); first < second by id; written with the release by the releasing person, append-only; both operations are of the pinned OPC. The pair is parallel (`PARALLEL`) or one operation lies behind the other (`PIECES`), 7.2.1 |
| `production_work_batch` | batch_no, batch_kind (STANDARD, RETURNED_GOODS), work_order_id, serial_id, opc_revision_id, planned_qty, status, source_kind (ORDER, CUSTOMER_RETURN, STORE_BLOCKED, RECEIPT_REVERSED), source_id?, returned_qty?, source_work_batch_id?, source_receipt_id?, opening_key? | serial and OPC equal to the work order (composite FK); planned_qty ≥ 0; source_kind ORDER exactly for STANDARD; source_id, returned_qty, source_work_batch_id and opening_key NOT NULL exactly for RETURNED_GOODS; source_receipt_id exactly for RECEIPT_REVERSED, a receipt of the source batch (composite FK); UNIQUE(opening_key); source ≠ itself, same serial |
| `production_batch_operation` | work_batch_id, opc_operation_id, units_per_output, line_id?, station_id?, route_decision, state, is_final_gate, replacement_qty (= allowance, 7.3) | UNIQUE(work_batch, opc_operation); exactly one final gate per batch (partial UNIQUE + check at release), never changed afterwards; units_per_output ≥ 1; replacement ≥ 0 |
| `production_quantity_ledger`, `…_withdrawal` | transaction_id, batch_operation_id, kind, pass_kind, qty, uom, from_bucket?, to_bucket?, activity_id?, rework_order_id?, qc_submission_id?, reason_code_id?, defect_code?, reverses_entry_id?, posting_key, occurred_at, recorded_at, captured_offline; withdrawal: scrap entry, predecessor and successor operation (one row per parallel branch, 7.2.1) | qty integer > 0; allowed (kind, from, to) combinations by CHECK; UNIQUE(posting_key); UNIQUE(reverses_entry_id); UPDATE / DELETE refused by trigger; index (batch_operation, recorded_at) |
| `production_wip_balance` | batch_operation_id, bucket, qty | PK both; qty ≥ 0; written only with a ledger entry |
| `production_batch_link` | kind (SPLIT, MERGE, RETURNED_GOODS), source_batch_id, target_batch_id, qty, transaction_id, line_split_request_id? | source ≠ target; UNIQUE(transaction, source, target) |
| `production_line_split_request`, `…_share`, `…_operation` | work_order_id, reason, status, requested_by, decided_by | decided_by ≠ requested_by; at least 2 different lines; the shares (planned quantity per line) together ≤ work order quantity |
| `production_bundle`, `…_label` | bundle_no, qty, status; label_no, label_code_hash, revision, voided_at | one valid label per bundle (partial UNIQUE); random code, only its hash stored |
| `production_activity`, `…_participant` | batch_operation_id, pass_kind, rework_order_id?, station_id?, machine_id?, state; member_id, from_at, to_at | rework_order NOT NULL exactly when REWORK; to_at > from_at; stretches of one person in one activity do not overlap and end with it (in two activities: a flag only, P07-C-21); the operation has a line and the station stands on it |
| `production_qc_submission` | work_batch_id, batch_operation_id, is_final_gate, submission_no, submitted_qty, uom_code, ledger_entry_id, origin, parent_submission_id?, source_kind, source_id? | UNIQUE(batch_operation, submission_no); FIRST: both optional ids null; REWORK: parent NOT NULL, except submission_no 1 of a batch whose source_kind is not ORDER; source_kind and source_id equal to the batch (composite FK), source_id null exactly for ORDER; is_final_gate equal to the batch operation; uom_code PIECE / PAIR |
| `production_qc_disposition_entry` | qc_submission_id, disposition_id, line_no, outcome, source, qty, defect_code?, ledger_entry_id | UNIQUE(disposition_id, line_no); append-only |
| `production_qc_disposition_reversal` | reversal_id, disposition_id, reason, transaction_id | UNIQUE(reversal_id); UNIQUE(disposition_id): taken back once |
| `production_rework_order` | batch_operation_id, origin (STATION, QUALITY, RETURNED_GOODS), qc_submission_id?, disposition_id?, qty, returned_qty, scrapped_qty, state | returned + scrapped ≤ qty |
| `production_replacement_request`, `…_scrap`, `…_allowance` | work_batch_id, scrapped operation, qty, needs_material, status, requested_by, decided_by; scrap entries; extra intake per operation | decided_by ≠ requested_by; units a scrap entry gives to live requests ≤ its quantity; K ≤ scrap (trigger, also on reversal) |
| `production_fg_receipt` | receipt_id, work_batch_id, qc_submission_id, qc_release_id, disposition_id, qty, reversal_id?, reversal_reason?, reversed_at? | UNIQUE(receipt_id); UNIQUE(reversal_id); written only by the two receipt services; append-only except the reversal fields, once; sum per batch and per submission ≤ released (trigger) |
| `production_material_receipt`, `…_batch` | stock_ledger_entry_id, serial_id, accepted_qty?, state, accepted_by?, difference_note; batch rows | UNIQUE(stock_ledger_entry_id); an ISSUE entry of this serial; counted once, by another person than who issued it; ACCEPTED exactly when counted = issued, otherwise DISPUTED; at least one live batch of the serial |
| `production_material_consumption` | material_receipt_id, batch_operation_id, qty, kind, reason_code_id?, reverses_id? | qty > 0; append-only; only a named item; WASTE exactly with a reason; not more than is left; taken back once |
| `production_measured_material` | material_id, material_group (LEATHER, LINING, UPPER), status, reason | one ACTIVE row per item; empty until the employer fills it (8.3) |
| `production_material_return_request` | material_receipt_id, qty, as_remnant, reason, status, posted_entry_id? | UNIQUE(posted_entry_id); not more than is left; POSTED only with a RETURN of the same serial, lot, form and quantity |
| `production_batch_transfer` | work_batch_id, from_line, to_line, proposed_qty, received_qty?, status; sent_back_qty?, _by?, _at?, send_back_reason, recount_of? | from ≠ to; receiver ≠ sender; an accepted count never changes, it is sent back once and counted again once; sent_back_qty ≤ received_qty + what earlier counts sent back left there (REV-1216) |
| `production_shift_instance` | line_id, business_date, calendar_revision_id, shift_id, planned_start / end, status, supervisor; replaced_supervisor?, supervisor_replaced_by?, _at?, supervisor_replace_reason | UNIQUE(line, business_date, shift); all four or none; the new supervisor ≠ the old one, ≠ who named him, ≠ who handed over |
| `production_shift_target_revision`, `production_shift_presence` | revision_no, target, source, reason; member_id, present | append-only targets; UNIQUE(shift, member) |
| `production_shift_handover`, `…_line` | snapshot figures, given_by, received_by, same_person, status; counted_qty? | one per shift instance; snapshot immutable |
| `production_reason_code` | kind, code, title_fa, outside_operator_control, needs_machine, status | UNIQUE(kind, code); approver ≠ proposer; a row names either its proposer or the decision it comes from (`decision_id`). Seeded: the six reasons of a line stop (F-3, DEC-119, employer 2026-12-24 08:26:36 UTC) with `outside_operator_control` as he answered on 2026-12-30 13:48:34 UTC (DEC-165): all except «مشکل کیفیت»; and the five of a pause (employer 2027-01-02 07:19:37 UTC): نرسیدن کار از مرحله قبل، نبود مواد، خرابی دستگاه، کار دیگر، کار شخصی, with `outside_operator_control` NULL, because that was not asked; nothing for scrap, rework, waste |
| `production_downtime` | line_id, station_id?, activity_id?, reason_code_id, machine_downtime_id?, started_at, ended_at?, late_reason, status, voided_by?, voided_at?, void_reason | ended > started; machine reference NOT NULL when the reason needs a machine; the service refuses a start before the day of the last shift of the line, or of an older open one (without a shift: today), unless the machine stop began earlier (REV-1031); a stop of a day that has ended is late: `late_reason` (DEC-159, 7.3.2) |
| `production_station`, `production_terminal_device` | line_id, code, title; device_no, title, status, last_seen_at | UNIQUE(line, code); empty at start |
| `production_offline_event` | device_event_id, device_id, device_seq, captured_by, kind, payload, payload_hash, device_time, received_at, clock_offset, result, transaction_id? | UNIQUE(device_event_id); UNIQUE(device, device_seq) among APPLIED ones; an APPLIED output or scrap has its own posting (UNIQUE), other kinds none; payload immutable |
| `maintenance_order`, `maintenance_spare_part_need`, `maintenance_instrument`, `maintenance_calibration_record` | machine_id, kind, due_on, status; description, qty; instrument_no; calibrated_on, valid_until, certificate, result | valid_until ≥ calibrated_on, NOT NULL for PASS and NULL for FAIL; calibration records append-only; none ahead of time and none for a RETIRED instrument; no order for a RETIRED machine or a cancelled stop; `closed_at` not before the opening |
| `maintenance_calibration_certificate` | calibration_record_id, document_revision_id, attached_by, attached_at | N7-13b: a certificate that came later. Append-only; only a new document of this calibration, brought by the same person; one per calibration, another only after the virus scan rejected the first (trigger, under the lock of the instrument) |
| `maintenance_posting` | posting_key, command, content_hash, record_id, recorded_by | UNIQUE(posting_key) for ever (P07-INV-05), UNIQUE(record_id); append-only. `production_posting` belongs to a work order and cannot hold these keys |

## 7. Quantity model and invariants

### 7.1 Buckets
Every operation of a batch keeps its units in buckets: GOOD, REWORK, SCRAP and, at a quality gate, QC_UNDECIDED, QC_HELD,
QC_RELEASED. Entries bring units in from outside, or move them between buckets.
- `intake(o)` = sum of all buckets = units that ever entered operation o in this batch.
- `out(o)` = GOOD, or QC_RELEASED at a quality gate: only these feed the next operation.
- `m(o)` = units of the operation per output unit = BOM path quantity of its node; 1 without a node.

### 7.2 The input rule (WIP-01)
- **What an edge means.** `p → s`: the units that leave p go on into s. `m(p) = n × m(s)`: n pieces are built into one.
  `m(s) = n × m(p)`: one **kit** is cut into n pieces. After anything was made, `m` does not rise again
  (`OPERATION_ON_BUILT_IN_PART`, 7.2.1). Any other ratio is refused (`PART_RATIO_NOT_WHOLE`).
- **Edge rule.** For **every** predecessor p of s: `intake(s) × m(p) ≤ (out(p) − withdrawn(p→s)) × m(s)`.
  `withdrawn` is 0 outside the sections of 7.2.1.
- **Ceiling.** For **every** operation: `intake(o) ≤ planned × m(o) + allowance(o)`; `allowance(o)` is 0 without an
  approved replacement (7.3).

With several predecessors every edge must hold, so the scarcest part limits: this *is* the number of complete sets.
Cross multiplication keeps everything in integers. Example (synthetic): bag with 1 body and 2 handles; bodies cut 10,
handles cut 14. Assembly: 10 × 1 ≤ 10 × 1, but 10 × 2 ≤ 14 × 1 fails; at most 7 assemblies.
- An edge that a longer path already implies is left out; it changes neither rule.
- A skipped optional or alternative operation is taken out and its predecessors feed its successors. Exactly one member of
  an alternative group is executed (`ALTERNATIVE_NOT_CHOSEN`). The choice is made before the first quantity of the
  operation and its section, and the resulting route is checked again. A branch is not switched on, nor taken out, after
  any operation of its section has a quantity: it would not know the units the section lost before (REV-0933).
- At release every combination of alternatives and skipped operations is tried, at most 64 (a technical bound). Above it:
  first each optional operation alone, then all of them, then pairs, and so on until 64; the result says that not all were
  tried. A combination without a countable route does not stop the release; it is reported, and a batch that chooses it is
  refused (REV-0935).
- The rules are checked again whenever `out(p)` falls (undo, good unit found faulty), otherwise a reversal could make an
  earlier posting illegal: `REVERSAL_BREAKS_NEXT_OPERATION`.
- After a handover between lines the receiving line may take in only what its receiver counted.
- Every posting locks the batch row first; a DB trigger repeats both checks.

### 7.2.1 Parallel work on the same unit (REV-0915, REV-0941 to 0943)
Two parallel operations work either on **different pieces** (body and handle cut from one kit) or on the **same physical
unit** (edge paint and stamping of one body, in any order). Different pieces are exact with min and max: the pieces of a
lost body do not make the handles unusable. In the second case a unit lost on one branch is lost for all.

**The rule.** What flows into an operation stays in its unit, whatever part the operation names. The BOM cannot say more:
cut parts are always leaves, so body, zip and lining are siblings, joined or not.

| Before both operations there is | Counted as |
|---|---|
| a common operation that made or joined something | **one unit** |
| only a common **kit** | **separate pieces** when they hold different parts, confirmed by a person (below); otherwise one unit |
| no common operation | separate pieces, confirmed by a person; refused when both hold the same part or name none |

A **kit** is material: an operation that names no part, before any work on parts (material check, lamination, common cutting,
a strip). Nothing is made of it yet.

**What is not certain counts as one unit.** That is the lower reading: no unit is counted that does not exist. The release then
warns: `COUNTED_AS_ONE_UNIT` names the parallel operations. There is no warning when the statement is complete: all operations name one part, or the operation before the fork
names the assembly they belong to. Where one unit in parallel has no countable shape (below), the route is refused.

**Separate pieces are confirmed by a person (REV-0951).** Two parallel operations can share a piece only if it existed before both.
When an operation before them made it, the route shows it. When the piece came in **ready made** (a cut body in the kit, a
bought bag), or when an operation cut it and does not say so, the graph is the same as for two pieces, and the losses would be
counted apart: 9 bags where 8 bodies are left. No rule on the graph can find this, so it is asked, exactly where the count uses it:

> *From these two operations on, until both come together: the two sides never work on the same physical piece.*

- **One line per pair of branches**, not per pair of operations. `getWorkOrderRouteCheck` answers them in
  `separate_pairs_to_confirm`: the first operation of each side (this pair is stored), all operations of both sides, and the pairs
  among them that are counted as one unit anyway. Pairs behind two starts with nothing before them are included.
- **Several pieces of one product** at one operation (2 handles) are a separation too: spoiling one handle of bag A and one of
  bag B is one bag less only when the handles are loose. Kind `PIECES`: the first such operation, and the operation that puts
  the pieces together. These two are not parallel; everything else is the same.
- **Complete and as short as possible.** The parallel pairs are visited in route order; one that no earlier line covers becomes
  a line. So every separation is covered, and since a line only covers pairs behind it on both sides, no line can be left
  out. Both statements are tested on arbitrary graphs. The lines are built on the full OPC with every choice of
  optional operations, so one confirmation serves all batches.
- `releaseWorkOrder` carries exactly these pairs, otherwise `SEPARATE_PIECES_NOT_CONFIRMED` names each one that is missing or too
  many. They are stored with the order (`production_work_order_separate_pair`) and pinned with the route. A batch whose choices need
  another pair is refused the same way (possible with more than 64 combinations).
- **Common cutting and a strip can be confirmed:** something is cut there, but the pieces that leave are separate.

**When a pair is not true, the order is not released, and engineering writes what is so.** Both work on one piece: the same part
(or the assembly) on both operations, or on the common operation before them; they then count as **one unit**. Two starts: one common operation
first (for example the check of that part) that names the part, or one after the other. Handles that are already on the bag: no
part, or the assembly. A false confirmation still gives a wrong count; then a named person made a false statement, it is no
assumption of the system.

**A BOM part without an operation is a warning** (`PART_WITHOUT_OPERATION`, REV-0952): it is bought in, cut elsewhere, or forgotten. It says
nothing about the operations that are named, so it no longer stops the release.

**Operations that name no part.** Their unit follows from the place in the route, in this order:

| # | Place | Unit | Shown at release as |
|---|---|---|---|
| 1 | the final gate, everything after it, everything after an operation that names the whole product (BOM root) | the output unit | `PRODUCT` |
| 2 | before any work on parts, with such work after it | the material of one output unit, m = 1 | `KIT` |
| 3 | a WAIT whose predecessors all work on one part (edge paint of the handles, then drying) | that part, with its quantity | `PART` |
| 4 | anything else | what was made so far for one output unit, m = 1; the output unit when no part is missing any more | `SET` / `PRODUCT` |

"Work on parts" means parts that lead to the final gate; a box used at packing says nothing about the bag. A route in which
no operation names a part is counted as whole output units. Kits, sets and every start without a part are listed in
`OPERATION_WITHOUT_PART`.

Example (synthetic): 10 kits, then body and lining of each, then assembly. One body and one lining are spoiled: 9 bodies and
9 linings are left, so 9 bags. If the zip was fixed on the body first and then one unit is spoiled at the body work and
another at the zip work: 8 bags, because each loss is a body with its zip.

**Section.** The same-unit case is counted only in this shape: one fork, two or more plain chains with the multiplier of the
fork, no quality gate inside, one join, and every operation of one chain works on the same unit as every operation of the
others. Material from other branches may enter a chain.

**Rule.** A unit scrapped inside a section is **withdrawn** on every other branch, on the edge where it stood: before the
first operation it had not passed, or before the join. The scrap entry carries these edges. The units stay good output of
the operations they passed (what was made is a fact), but the next one cannot take them. So each loss counts once on each
branch, and `min` over the branches is again the number of whole units. Nothing is estimated: the operator says which
parallel operations the unit had passed (`passed_operation_ids`); if all waiting units of a branch stand at one place, it
is not asked. Missing or impossible: `UNIT_POSITION_UNCLEAR`. One posting = one place. A unit that is in rework at a
parallel operation is scrapped there.

Example (synthetic), 10 bags, pack and tag in any order, then seal: bag A is spoiled at pack after tagging, bag B at tag
after packing. Each branch has 10 − 1 scrap − 1 withdrawn = 8. Seal takes 8, not 9. With both replaced the gate gives 2
more.

**Refused at release of the work order**, naming the operations:

| Route | Reason |
|---|---|
| surely the same unit in parallel, but not a section: a branch forks again, a gate inside, different multipliers, crossed joins, two parallel groups directly after one another | `SHARED_UNIT_ROUTE_NOT_SUPPORTED`. To do for two groups: a joining step (for example a check) between them |
| not stated whether it is the same unit, and not a section either; two starts on the same part or without a part | `OPERATION_UNIT_UNCLEAR`; names the operations. To do: name the part, or the assembly, on every operation; two starts on one piece need one common operation before them |
| separate pieces that nobody confirmed, or a confirmed pair that is not asked | `SEPARATE_PIECES_NOT_CONFIRMED` |
| work on one of **several** pieces of a unit after something was made (one of 2 handles already fixed on the body): losing one handle of bag A and one of B is 1 or 2 bags, the count cannot tell. Also a cutting step that names a strip as its part | `OPERATION_ON_BUILT_IN_PART`. To do: name the assembly when the pieces are fixed to it; when the earlier operation is only material, it names no part |
| neither multiplier is a whole multiple of the other (2 plates, then 3 clips) | `PART_RATIO_NOT_WHOLE` |
| more than one last operation. Even without any loss, 5 packed and 5 tagged may be ten different bags; one last operation shows which bags are whole | `LAST_OPERATION_UNCLEAR` |

Engineering corrects such a route by naming the part, putting two operations in order, or adding a closing operation. The
four families of TC/01 (BAG, PCK, BLT, SHOE) are release cases of the tests, as one line and with parallel work on parts, with
and without their optional steps: all are accepted, and in every run the count equalled the pieces of the shop-floor oracle (7.7).
That holds for these routes and true confirmations, not for every route. Quantities and parts there are synthetic.

Other ways that were looked at: refusing every parallel route on one unit (stops real work without need); counting the
branches in a fixed order (forbids tagging before packing); summing losses without their place (exact only when all
branches are finished, wrong in between and for the allowance of single operations).

**What a count cannot see:** in the middle of a section, 5 painted and 5 stamped bodies may be different ones.
- The join may record up to 5 although none is ready. That is a false statement by the person, like any invented output.
- **`attainable` can then be too high for a while (REV-0953).** Zip and handles go on one body in parallel, 5 bodies and 4 sets of
  each: if the zips go on bodies 1 to 4 and the handles on 2 to 5, only 3 bags can be made, but attainable says 4. The order stays
  open until the half-finished bodies are changed or scrapped. `finished` is never too high: it comes only from the last operation.
- The terminal therefore offers units first that already passed the other branch; whoever works in this order has no such mix.

### 7.3 Scrap and replacement
Scrap uses up intake, so scrapped units cannot be made again by themselves. Let `K(o)` = units of operation o whose
replacement is approved, always `K(o) ≤ scrap(o)`, and `Kw(o→s)` = the replaced part of `withdrawn(o→s)`. The extra intake
is computed **backwards**, from the last operation to the first, in the units of each operation, rounding up at every
step to whole units:

`allowance(o) = K(o) + max over direct successors s of ( ⌈ allowance(s) × m(o) / m(s) ⌉ + Kw(o→s) )`   (last operation: `K(o)`)

There is **one figure per operation**, always from the cumulative totals of the batch. A request shows only what it adds
to that figure. After a merge the figure is computed again from the merged totals.

| Synthetic example, plan 10 | Scrap, approved | Allowance |
|---|---|---|
| bag: body m = 1, handle m = 2, assembly m = 1 | 1 assembly | assembly 1, body ⌈1×1/1⌉ = 1, handle ⌈1×2/1⌉ = 2: one full set can be made again |
| strip (names no part) m = 1 cut into handles m = 2 | 1 handle | handle 1, strip ⌈1×1/2⌉ = 1: the new strip gives 2 handles, but only 21 may be taken in, so 20 are good; the second piece is waste, not output |
| the same, a second handle later | 2 handles in all | handle 2, strip ⌈2×1/2⌉ = 1: no second strip |
| kit m = 1, straps m = 4, sewn in pairs m = 2 | 1 pair | pair 1, strap ⌈1×4/2⌉ = 2, kit ⌈2×1/4⌉ = 1: a kit is only replaced whole |
| section: cut, then paint and stamp in any order | 1 at paint, not stamped yet | paint 1, stamp 0 (it never took the unit), cut max(1, 0 + 1) = 1 |
| the same | 1 at paint after stamping, 1 at stamp after painting | paint 2, stamp 2, cut 2 |

A scrap entry may be used by several requests, never for more units than it has; otherwise the rest of a partly replaced
entry could never be made again. Scrap of a batch that was merged is requested in the batch that took its units over.

**Undoing scrap.** A scrap entry used by a REQUESTED or APPROVED replacement is not reversed
(`SCRAP_USED_BY_REPLACEMENT`). First the request is rejected, or the approval is taken back with `cancelReplacement`,
which is refused once any operation took in more than it may without it (`REPLACEMENT_ALREADY_USED`). Then the scrapped
unit stays scrapped: its replacement exists.

**Why good output never exceeds the plan.** The last operation has nothing after it, so
`good ≤ intake − scrap ≤ planned × m + K − scrap ≤ planned × m`, because `K ≤ scrap` after every step. The order of
scrap, approval, output and reversal does not matter.

### 7.3.1 Split and merge
Units that Quality or the store already refer to do not move.

**Split** takes k output units (`1 ≤ k < planned`, otherwise `SPLIT_TAKES_WHOLE_BATCH`) that stand at one common point. The
list of completed operations C must contain every predecessor of each of its members. Per operation:

| Operation | What moves | Refused |
|---|---|---|
| in C, before the final gate | `k × m(o)` units out of GOOD (QC_RELEASED at an earlier gate) | not that many free good units there: units in REWORK, QC_UNDECIDED, QC_HELD or SCRAP never move (`SPLIT_UNITS_NOT_FREE`) |
| the final gate and everything after it | nothing; may not be in C | `SPLIT_UNITS_NOT_FREE` |
| not in C | nothing; its share of `planned` moves | the source would break the ceiling or edge rule: the units have already gone further (`SPLIT_UNITS_NOT_FREE`) |

`planned` falls by k in the source and is k in the new batch; both must satisfy 7.2. Scrap, `K` and submissions stay with
the source, withdrawn units too. A source left with nothing but scrap becomes SCRAPPED, which is then true. A batch
with a net finished-goods receipt is not split at all. Units of the source at the final gate do not prevent splitting
*other* units.

**Merge** (`MERGE_BATCH_NOT_FREE`) is refused when **any** of the batches has a running activity, any intake at the final
gate or later, any unit in REWORK, QC_UNDECIDED or QC_HELD, or a net receipt. Otherwise `planned`, GOOD, QC_RELEASED of
earlier gates, SCRAP, withdrawn units, `K` and `Kw` are added up. Both batches must have the same route decisions.
Rounding on the total can give one unit less than the batches had apart; if the intake is already above it, the merge
is refused by the ceiling rule. Nothing of a MERGED batch is reversed or cancelled afterwards.

### 7.3.2 What `reverseProductionEntry` accepts
| Entry | Reversal |
|---|---|
| OUTPUT, SCRAP | yes, if 7.2, `K ≤ scrap` and the received quantity still hold |
| REWORK_OPEN | yes, before any work on it; the rework order is CANCELLED |
| REWORK_RETURN at a station, REWORK_SCRAP | yes; the rework order is open again |
| REWORK_RETURN at a gate, all QC_* | no, `QUALITY_ENTRY_NOT_REVERSIBLE`; decisions only through Quality |
| SPLIT_*, MERGE_*, RETURN_IN, REVERSAL | no, `ENTRY_NOT_REVERSIBLE`: one side alone would change units without `planned` or the partner. A wrong split is corrected by a merge |

**Who, and until when: DEC-117 (a), APPROVED 2026-12-23 06:06 UTC.** Always with a reason (`REQUIRED`).
1. The operator: his own entry, while the shift is open and the next operation has not used the pieces.
2. Then the supervisor of the line. 3. After the shift is closed: the production manager.

**A shift nobody handed over** (employer, 2026-12-24 14:07:36 UTC, register entry "DEC-154"): after the end
of its day only the production manager corrects its entries. The late handover stays possible and gives nobody the turn back.
The day ends at 24:00 of `business_date` in Asia/Tehran (`policy.line_corrects_until`), judged by the clock of the database behind the
locks. *Our reading, for the employer:* a calendar may have a shift that ends after midnight; there the turn of the line ends with the planned end of
the shift, because DEC-117 (a) gives the operator his own entry during his shift.
The API names the turn: `corrected_by` (LINE, PRODUCTION_MANAGER) on the entry and on the shift, and `line_corrects_until` on the
shift.

The answer speaks of the records of that day («ثبت‌های آن روز»), so it covers more than ledger entries (REV-1182). Once the day has
ended, only the production manager records presence, revises the target, cancels a stop, or adds a stop to a shift
nobody handed over (`REVERSAL_WINDOW_CLOSED` for the supervisor). Until then nothing changes, also between the
handover and the end of the day: each of these keeps the right of section 9. Ending a stop that still runs stays with the line at any
time. *Our readings:* the end of the day counts for these records whether the shift was handed over or not; a stop outside every
opened shift belongs to its own calendar day.

**A stop of an earlier day that nobody recorded** (DEC-159 (a), PROVISIONAL by the two-hour rule, 2026-12-24 21:19 UTC;
one line in `policy.PROVISIONAL` switches it off, then `LATE_STOP_RULE_NOT_APPROVED`): the production
manager records it with `startProductionDowntime` and a written `late_reason`, whether the day was handed over or not; nobody else
(`REVERSAL_WINDOW_CLOSED`). The reason is the mark: `recorded_late` in the data, the API, the audit and on page 28. With `ended_at` it is over at
once, without it still runs and the line ends it. It lies in the past and over no recorded stop of the same line that counts (neither cancelled nor voided), on whatever
station (`STOP_OVERLAPS`; also a rule of the database). A machine stop it names overlaps its own time, because its minutes are those of the
machine and another day would change (REV-1217, `INVALID` on `machine_downtime_id`; also in the database). A stop recorded while it still ran is asked again when it gets its end (REV-1941, `INVALID` on
`ended_at`; also in the database); one with the wrong machine is cancelled. The figures of a day are computed when read, so they follow; the frozen handover does not change.
*Our readings:* the day of a stop is that of the shift holding its start, else its own calendar day; no late stop before the day of the
first shift of the line; no limit of age, because nobody named one.
Maintenance may release a machine **after** a late stop was recorded with it, with a time that is not after the beginning of that stop. Maintenance
says when the machine ran again and is not hindered; the stop then gives no minutes to any day, and the production
manager voids it and records the right one. The list says so: `counts_for_people` is false (`performance.counts_for_people`, REV-2103), also when the
stop of the machine was cancelled. If the late stop still ran, the line ends it with any time after its beginning (REV-2102; also in the database).

**A late stop that was entered wrongly** (DEC-164 (a), APPROVED by the employer 2026-12-30 13:17:54 UTC;
one line in `policy.APPROVED` switches it off, then `VOID_STOP_RULE_NOT_APPROVED`): the production manager voids a
finished late stop with `voidProductionDowntime` and a written reason; nobody else (`REVERSAL_WINDOW_CLOSED`), and once. The row becomes
`VOIDED` and keeps its times, its cause, who recorded it and `late_reason`; `voided_by`, `voided_at` and `void_reason` stand beside them in the
data, the API, the audit and on page 28. No figure counts it and nothing overlaps it, so the right stop is recorded late again. A stop recorded in
time is never voided, one that still runs is cancelled (`STATE_NOT_ALLOWED`; also rules of the database, `phase07_void_guard`). *Our readings:*
no limit of age, as for the late entry; the person who recorded it may void it himself, because the rule names no second person; everybody who may
read the stops of the line reads who voided it and why. A frozen handover does not change.

The **service** checks this; engine and database know neither the person's right nor the shift. A holder whose time is over gets
`REVERSAL_WINDOW_CLOSED`; an entry outside the record scope answers 404. The table above holds for all three: when the next
operation needs the units, nobody reverses the entry (`REVERSAL_BREAKS_NEXT_OPERATION`); its own entry is reversed first
(confirmed reading, 2026-12-23).

**Built in 07.3 part B with the strictest reading, open for the employer: which shift does an entry belong to?** A ledger entry has no link to a shift, and it is not
decided what applies when no shift was opened. *In force until he answers:*
1. The shift of an entry is the shift instance of the operation's line whose planned window holds `occurred_at`.
2. Operator and supervisor correct only while that instance is OPEN and its day has not ended. HANDOVER_PENDING counts as closed: its figures are already
   frozen in the handover.
3. No such instance (none opened, work outside the window, operation without a line): treated as closed, only the production
   manager.

Looser, if the employer wants it: the supervisor also corrects in HANDOVER_PENDING, or while no shift was opened that day.
Storing the shift instance on the posting would make 1 a fact instead of a derivation; that is a schema change.

An undo or scrap that would push the finished quantity (8) below what the store has received or what is **settled** (15)
answers `GOODS_ALREADY_RECEIVED`.

**CLOSED work order (REV-0918).** Its shortage was accepted, so **no** quantity of its STANDARD batches changes any more:
output, scrap, station rework, rework result, submission, disposition and its reversal, every reversal above, replacement
request, decision and cancelling, split, merge, new batch and route decision all answer `WORK_ORDER_CLOSED`. The only way
back is `reverse_fg_receipt`, which brings the order to COMPLETED. RETURNED_GOODS batches are not concerned.

### 7.3.3 Simulation
A throw-away model (synthetic, 3 graphs × 3 000 random runs × 140 steps, order 2 – 10) plays output, scrap, station and
quality rework, submission, decisions and their reversal, undo, replacement and its cancelling, split, merge, packing
after the final gate, receipts and their reversal, and goods sent back. After every step it recomputes P07-INV-01, 02, 03,
04, 06, 09, 15, 16 and 17 from the ledger. Result: nothing broken in 9 000 runs; after finishing the open work and
replacing all scrap the plan was reached and the order could close in all of them. With single rules switched off (750
runs per graph) the model noticed it each time on at least one graph. It corrected two rules of this section:
- rounding straight from the scrapped operation gave too little for some orders (28 of 750 runs could not reach the plan
  on the third graph); hence the step-by-step allowance of 7.3;
- "good units ≤ planned × m" is true for finished output, not for earlier operations after a replacement; 7.4 says so now.

Superseded where 7.2.1 differs: this model counted numbers, not units, and its third graph (two last operations, plate 2 →
clip 3) is now refused. A rise of `m` is only possible right after a kit, so rounding straight and step by step now agree;
the step-by-step rule stays because it needs no such condition.

Limits: one step at a time, so no concurrency; line splits, transfers between lines and offline replay are not in it;
CUSTOMER_RETURN and STORE_BLOCKED follow the same rules and are one action. Log with source:
`reports/phase-07/step-1/logs/quantity-rules-simulation.txt`. The real proof is the property test of 07.3 (7.7).

### 7.4 Rework (WIP-03)
Failed at the station: outside → REWORK → GOOD or SCRAP. Failed at Quality: QC_UNDECIDED → REWORK → QC_UNDECIDED (next
submission, origin REWORK) or SCRAP. Neither return is new intake.

**Creditable quantity** (`creditable_first_pass`, a number of pieces, no credit): units that arrived in GOOD / QC_RELEASED at
the first pass, less those the operation later found faulty, at most `planned × m(o)`. A unit that went through rework is
not in it, also when it was never good before: 8 good at once and 2 good after rework are 8. The engine takes the lower
figure on purpose, so nothing is credited twice or too early. **DEC-113 (a), APPROVED 2026-12-23:** only first-pass good work
earns, so the 2 never count; rework and setup earn nothing and their time is shown apart. After an approved replacement an earlier operation really makes more
than `planned × m(o)` good units; the surplus is not creditable. The
SWU number is not given, so no SWU figure is shown.

### 7.5 Offline (WIP-04)
Only OUTPUT, SCRAP, PAUSE, RESUME and CLOSE of an activity that was started online. The device stores time, running
number and a random `device_event_id`. At sync the server computes the clock offset from `device_time_now`, applies
events in device order under the online rules, and answers per event: APPLIED, DUPLICATE (same id, same content),
CONFLICT (rule broken, clock or age outside the limit, activity changed) or REJECTED (malformed, revoked device, same id
with other content). One conflict of an activity sends the later events of that activity to the queue as well. A person
sends only his own events. While the limits are not given (F-4) every offline event goes to the queue. Signing in is
impossible offline.

Settled in 07.3: the queue reasons are `OFFLINE_LIMITS_NOT_SET`, `OFFLINE_TIME_IMPLAUSIBLE` (clock, age, in the future,
before the start or before the last change of the activity), `OFFLINE_ACTIVITY_CHANGED`, `OFFLINE_OUT_OF_ORDER` (an older
device number arrives after a newer one), `OFFLINE_EARLIER_CONFLICT`, or the reason of the online rule. An event of
another person is REJECTED (`OFFLINE_ACTOR_MISMATCH`). An open conflict holds the activity also in later syncs. A gap in
the numbers alone stops nothing. **DEC-018, offline part (a), is APPROVED (2026-12-23): a sync is refused (`OFFLINE_NOT_ALLOWED`);** the rules of this section are built, tested and switched off. The posting key of
an offline posting is its `device_event_id`. An offline scrap may carry `passed_operation_ids` (7.2.1); the terminal asks as
online, and the list is part of the content that the id fixes. Without it, where the place is not clear, the event goes
to the queue (`UNIT_POSITION_UNCLEAR`) (REV-0934).

### 7.6 Invariants

| ID | Rule |
|---|---|
| P07-INV-01 | Every bucket ≥ 0; balance = sum of ledger entries |
| P07-INV-02 | Edge rule and ceiling of 7.2 hold after every transaction, for every edge and operation |
| P07-INV-03 | Good output of the last operation ≤ planned quantity of the batch; for a RETURNED_GOODS batch planned = the units it was opened with, and nothing of it is output of the order |
| P07-INV-04 | Sum of STANDARD batches (SCRAPPED included, CANCELLED and MERGED not) ≤ work order quantity = serial quantity; RETURNED_GOODS batches never count |
| P07-INV-05 | Every ledger entry has a permanent unique key; a rework return is never intake; RETURN_IN is intake of its own batch only and is never creditable |
| P07-INV-06 | Split and merge conserve quantity per operation: OUT entries = IN entries, never creditable |
| P07-INV-07 | The same operation of one work order runs on two lines only under an APPROVED line split: one request that names the operation holds every line it stands on (live STANDARD batches), and the planned quantity on a line is at most its share. Replaced scrap is not counted. Work stands on the line of its operation |
| P07-INV-08 | Ledger rows are never changed; one entry is reversed at most once |
| P07-INV-09 | Per submission: undecided + released + rework + scrap + held = submitted, over dispositions not reversed |
| P07-INV-10 | A handover snapshot is never changed |
| P07-INV-11 | One ISSUE entry has at most one receipt; consumed + returned ≤ accepted ≤ issued; Production writes no stock |
| P07-INV-12 | Machine stop minutes come from `maintenance_downtime` only |
| P07-INV-13 | Pins of a released work order never change |
| P07-INV-14 | One offline event has at most one effect, for ever |
| P07-INV-15 | Approved replacement of an operation ≤ its scrap, also after every reversal |
| P07-INV-16 | Net received + settled quantity of a batch ≤ its finished quantity = min(released at the final gate, good output of the last operation); per submission and per disposition ≤ what it released; one receipt id counts once, its reversal once |
| P07-INV-17 | Units opened for one returned-goods source (rework + scrap) ≤ its returned quantity; per source batch, all units sent back (CUSTOMER_RETURN, STORE_BLOCKED) ≤ its net received quantity, also after a receipt is reversed. Settled units (RECEIPT_REVERSED) are not sent back: per reversed receipt, over all source ids, ≤ its quantity |
| P07-INV-18 | A disposition is taken back whole and at most once; afterwards every other invariant still holds |
| P07-INV-19 | In a section every branch has lost the same units: scrap + withdrawn is equal on all branches; withdrawn ≥ 0; `Kw ≤ withdrawn` |

### 7.7 Engine and proof (07.3 part A)
`backend/platform_core/production/` holds these rules as pure functions (no database). Tests:
`test_phase07_engine_pure.py`, `test_phase07_engine_properties.py`, `test_phase07_engine_routes.py`.
- **Unit-level oracle.** Every physical piece is an object that stands somewhere, is built in, or is lost. After each
  step on random routes the finished quantity and the waiting units on every edge equal what is there, and the
  attainable quantity equals what is finally made. With all scrap replaced the plan is reached; with one unit less
  allowed at any one operation it is not.
- **Whole orders.** Random legal and illegal commands of every kind; all invariants recomputed from the entries.
- **Shop-floor oracle** (`phase07_shop.py`, `test_phase07_engine_routes.py`). Routes are written from the physical process:
  what an operation takes in its hands, what is built in, what comes out. It knows no unit, kit or section. It plays the
  reviewer's routes of round 2, the families of TC/01 and random processes with random (also wrong or missing) part names,
  every BOM as `engineering/bom.py` accepts it. A count above what the shop floor can still finish fails the test; a
  count below it is only accepted when the release warned.
  Its releasing person answers from the objects: a pair is true when no object is handled on both sides. Three kinds of
  the reviewer's random processes are played, with separate pieces, with a ready-made part out of the kit, and with one that several starts take.
  A person who confirms everything gets counts that are too high on the last two kinds, so the question is needed.
- **Switched-off rules** are noticed, the counting before REV-0915 and before REV-0941 to 0943 among them.

Not proven here: concurrency, the DB triggers, transfers between lines.

## 8. State machines (PROPOSED)

- **Work order:** DRAFT → RELEASED → IN_PROGRESS (first posting) → COMPLETED (the whole quantity is in batches, every
  STANDARD batch has finished all it can, `finished = attainable`, or is SCRAPPED, MERGED or CANCELLED, and no
  replacement REQUESTED) → CLOSED by `closeWorkOrder` (every finished unit received as finished goods or settled, no open return
  request, no activity of a STANDARD batch RUNNING or PAUSED (`BATCH_HAS_OPEN_WORK`, REV-1009); a short quantity is accepted with a reason). An approved replacement takes COMPLETED back to IN_PROGRESS; a
  reversed finished-goods receipt takes CLOSED back to COMPLETED; a reversed disposition takes COMPLETED back to
  IN_PROGRESS. RETURNED_GOODS batches change no state of the order, and the order may be CLOSED while one runs.
  RELEASED / IN_PROGRESS ↔ ON_HOLD (no new start, running work may be closed; after it the state follows from the
  quantities, COMPLETED included). When the first posting scraps the only units there are, RELEASED goes to COMPLETED
  directly. DRAFT → CANCELLED; released ones only after DEC-123.
- **Batch:** PLANNED → MATERIAL_READY (accepted receipts, DEC-122) → CUTTING (first cutting activity) → WORK_IN_PROGRESS
  → QC_PENDING (every live unit submitted at the final gate) → QC_RELEASED | REWORK | HOLD → FG_RECEIVED (PHASE_09).
  REWORK → QC_PENDING by the next submission. HOLD → QC_RELEASED | REWORK | SCRAPPED by a disposition of held units. Leaving
  QC_PENDING only through dispositions; `reverse_quality_disposition` brings the batch back to QC_PENDING or HOLD,
  also from QC_RELEASED, REWORK or SCRAPPED. A mixed result shows the most restrictive state: HOLD, then REWORK. A route
  without cutting goes from MATERIAL_READY to WORK_IN_PROGRESS. MERGED and CANCELLED are final.
  - **Attainable quantity** decides the end. Going through the graph: an operation can at most take in the smaller of its
    ceiling and what its predecessors can still give, without withdrawn units; what it can give = that minus its scrap.
    The result of the last operation, in output units, is `attainable`. Units on hold, undecided or in rework count as
    attainable.
  - **Finished quantity** = the smaller of the units released at the final gate and the good output of the last operation,
    in output units. A route has exactly one last operation (7.2.1). If the gate is the last operation both are the same.
    Receipts, FG_RECEIVED, completion and closing use this figure, not the released one.
  - Everything that can still come has been released at the final gate → QC_RELEASED; packing may still be open, and scrap
    there with a replacement leads back to WORK_IN_PROGRESS. `attainable = 0` → **SCRAPPED**, from any working state,
    QC_PENDING or HOLD. Left-over good parts of such a batch stay visible in the ledger; they are never output.
  - SCRAPPED ends the batch and does not block completion of the order. Its planned quantity is **not** freed for a new
    batch (P07-INV-04), otherwise the approval of DEC-115 could be bypassed. An approved replacement brings it back to
    WORK_IN_PROGRESS until the order is CLOSED.
  - `short_qty` of the order = quantity − attainable of all STANDARD batches + units of a wrong, reversed receipt that
    ended as scrap (DEC-146 (a), section 15); Planning and Commercial see it, nothing is hidden.
  - QC_RELEASED → FG_RECEIVED when received + settled = finished = attainable (settled: section 15); back when a receipt is reversed or a replacement is
    approved. Example: 10 released, packing spoils 1 and it is not replaced: 9 finished, 9 received, FG_RECEIVED, order
    short by 1. With a replacement: 11 released in total, 10 finished, never more than 10 received.
  - **RETURNED_GOODS batch:** starts in REWORK (or ends at once in SCRAPPED) → QC_PENDING → QC_RELEASED | REWORK | HOLD |
    SCRAPPED → FG_RECEIVED. No material, cutting or line steps.
  - **Final gate:** the quality gate after which no other gate follows. It is fixed at release of the work order; release
    is refused (`FINAL_GATE_UNCLEAR`) without exactly one, if it is optional or an alternative, or if its unit is not the
    output unit, or if a last operation does not come after it (or is it). Packing may follow it (BAG-090, PCK-070,
    BLT-070, SHOE-090 in TC/01).
- **Batch operation:** OPEN → IN_PROGRESS → DONE; OPEN → SKIPPED. DONE falls back to IN_PROGRESS by a reversal.
- **Activity:** RUNNING ↔ PAUSED → CLOSED. Not reopened; a new one is started.
- **Submission:** no stored state; derived from P07-INV-09. HOLD is not final.
- **Rework order:** OPEN → IN_PROGRESS → DONE; OPEN → CANCELLED only by reversing the station entry or
  the disposition that opened it, before any work on it.
- **Line split:** REQUESTED → APPROVED | REJECTED | WITHDRAWN (`withdrawLineSplit`, by the requester).
  **Replacement:** REQUESTED → APPROVED | REJECTED; APPROVED → CANCELLED while unused.
- **Transfer:** PROPOSED → ACCEPTED | DISPUTED | WITHDRAWN; ACCEPTED → SENT_BACK. Built in 07.3 part B: `qty` counts complete sets, that is the
  smallest number over all steps from the sending to the receiving line, less what was handed over before
  (`COMPLETE_SETS_EXCEEDED`). The same count accepts, another one is a dispute and hands nothing over. The receiving line takes
  in at most what it accepted, of each sending line (`TRANSFER_NOT_RECEIVED`); batches split or merged later share that count.
  This is a rule of the services, not of the database.
  **Tied to the goods (REV-1003):** at receipt the units are compared again with what the sender still has for that line
  (`COMPLETE_SETS_EXCEEDED`; he withdraws the handover). What was accepted is neither taken back nor scrapped by the sending
  line, and Quality does not take its release back (`UNITS_HANDED_OVER`). While a handover is PROPOSED the lines of the
  batch do not change and it is not merged. A set the receiving line spoiled in a shared section stays counted as
  handed over, so that its approved replacement can follow. After an accepted count neither end of a step between the two
  lines moves to another line (REV-1017, `UNITS_HANDED_OVER`); steps inside one line stay free.
  **Known limit (REV-1043):** after a split the count holds for all parts, so a part whose units were never handed over cannot
  move to a third line either. Quantities stay right; the part is handed over to the line that counted before, or finished there.
  **A wrong count both sides confirmed** (DEC-158 (a), PROVISIONAL by the two-hour rule, 2026-12-24 19:03 UTC;
  one line in `policy.PROVISIONAL` switches it off, then `SEND_BACK_RULE_NOT_APPROVED`): the receiving line sends the count back
  with a written reason (`sendBackBatchTransfer`; no closed list of reasons exists). The server computes how much under the lock
  of the order: every complete set that no operation of the receiving line took in yet (`sent_back_qty`); none left is
  `TRANSFER_UNITS_USED`. The used sets stay counted, both first figures stay in the row. The sender may correct his own entries again,
  counts and hands over in a new row (`recount_of`, set by the server: the oldest count between the two lines that waits), and the
  receiver counts anew. One count is sent back once and counted again once; a new count that is disputed or withdrawn leaves the old one waiting.
  Who and until when: the right to correct (`production.ledger.reverse`) and the turn of 7.3.2, by the shift of the receiving
  line that holds the count; never the person who handed over. A hold of Quality does not stop it, like an undo; a closed order does.
  **Sent back first, own wrong entry undone later (REV-1216):** these sets go with the next count that is sent back between the two lines
  (`sent_back_qty` is then more than `received_qty` of that row); until then the receiving line may use them. Whoever undoes his wrong entry
  first sends everything back at once.
  *Limit:* if the right count is zero there is nothing to hand over again; the sender corrects his entries and the old row keeps waiting. Without
  a next count the sets of REV-1216 stay with the receiving line too, so there the wrong entry has to be undone first.
- **Material receipt:** PENDING → ACCEPTED | DISPUTED. **Return request:** OPEN → POSTED (by the RETURN of the warehouse) |
  CANCELLED. **Measured item:** ACTIVE → RETIRED. Rules: 8.3.
- **Shift:** OPEN → HANDOVER_PENDING → CLOSED; OPEN → WITHDRAWN. **Handover:** SUBMITTED → ACCEPTED | DISPUTED. A dispute closes the shift
  too; differences are corrected by ledger entries. A handover does not stop running activities, it lists them.
  **DEC-118 (a), APPROVED 2026-12-23 06:31 UTC:** the supervisor closes the day (open pieces, running work, stops, note). The
  supervisor of the next working day accepts or disputes: the one named by the first shift opened on the line for a later day. So a waiting
  handover does not stop the opening of that shift, and nothing is accepted before it is open.
  **A shift is opened on its own calendar day only** (Asia/Tehran; `SHIFT_NOT_TODAY`), neither ahead nor afterwards, and
  handed over only after it has begun (REV-1001, REV-1002). So nothing is accepted on the day of the shift itself, also with
  two shifts a day. A past day nobody opened stays without a shift: its entries are corrected by the production manager.
  **Opened by mistake:** `withdrawShift`, only by the person who opened it, on the same day, with a reason, while it has no
  target, presence or handover and no handover was decided on the line since. It then counts as never opened. This
  follows DEC-117 (a) (an own wrong entry, on the same day) and gives nobody a right over another person.
  **The supervisor who opened the next shift is absent** (DEC-161 (a), APPROVED by the employer 2026-12-30 13:17:28 UTC;
  one line in `policy.APPROVED` switches it off, then `SUPERVISOR_RULE_NOT_APPROVED`; `standin.py`): the production
  manager names another supervisor of that shift with a written reason (`replaceShiftSupervisor`, candidates in `getShiftSupervisorChoice`), only
  while a handover waits for the present one (`NO_HANDOVER_WAITS`). The new one is a line supervisor of that line now
  (`SUPERVISOR_NOT_OF_LINE`), did not hand over (`SUPERVISOR_HANDED_OVER`) and is no production manager, above all not the one who names
  him (`SUPERVISOR_IS_MANAGER`). He accepts or disputes as always. The replaced one neither decides nor withdraws the shift any more; the new one
  does not withdraw it either, he did not open it. Who opened the shift (`created_by`) and all entries and figures stay. A handover may wait longer than
  the shift of the absent one, so a CLOSED shift gets another supervisor too, and nothing else of it changes. The right is
  `production.shift.manage`; that it takes the role of the production manager is a rule of the service. The reason may speak of a person: only
  the audit and the read of the production manager have it, and the event names nobody.
  *Our readings:* the manager may not name another production manager either, also one who is a supervisor too; other rights of the replaced one
  on the line stay, because they belong to his role and not to this shift. If giver and receiver are one
  person, `same_person` is set and the production manager sees it. The database holds: one handover per line and shift, the
  day of opening, the receiver, the marker, the conditions of a withdrawal. The service checks who submits (section 9: supervisor of the line, or production manager).
- **Stop:** OPEN → RESOLVED | CANCELLED; RESOLVED → VOIDED only for a late entry. **Reason code:** PROPOSED → ACTIVE → RETIRED.
- **Offline conflict:** OPEN → APPLIED | DISCARDED. **Maintenance order:** OPEN → DONE | CANCELLED.

### 8.1 What stops a start
Checked at `startOperation`, `startReworkActivity`, `resumeActivity` and at the replay of an offline RESUME; shown before
the tap in `start_blockers`.

| Fixed by the handoff or the Gate, nobody overrides | Reason code | Source |
|---|---|---|
| tool, die, jig, cliche or last not ready | `TOOL_NOT_READY` | TC/03 |
| batch on quality hold | `BATCH_ON_QUALITY_HOLD` | TC13 |
| one of its material lots on quality hold | `LOT_ON_QUALITY_HOLD` | TC/03 |
| the hold state of batch or lot is not known | `QUALITY_HOLD_UNKNOWN` | safe side of the two rows above |
| machine stopped | `MACHINE_DOWN` | TC/03, TC/06 |
| material short or not accepted; handover not counted | `MATERIAL_NOT_ACCEPTED`, `TRANSFER_NOT_RECEIVED` | TC/03 |
| no released package; earlier operation not done; order on hold | `PACKAGE_NOT_RELEASED`, `OUTPUT_EXCEEDS_INPUT`, `WORK_ORDER_ON_HOLD` | DOMAIN l.15, WIP-01 |
| skill record expired, revoked, or only "learner" | `SKILL_NOT_VALID` | TC10, TC/06 |
| the customer order line and its serial are cancelled | `SERIAL_CANCELLED` | REV-1016 |

**Cancelled customer order (REV-1016).** Release, new batch and start read the serial under its lock, the one Commercial takes to
cancel it, so a cancellation and a first start never both succeed; the database refuses release and start as well. Today
Commercial and the guards of PHASE_02 refuse a cancellation once the order is released to planning (`CANCEL_AFTER_RELEASE`), so
this rule is ready for the day a decision allows it. What becomes of an order already released is DEC-123.

The hold state is read with `quality.services.holds.quality_hold_state(caller, *, work_batch_id=None,
material_lot_id=None)` of PHASE_08: CLEAR lets the start through, ON_HOLD and UNKNOWN stop it.

**Held pieces (DEC-150 (a), changed 2026-12-24).** Units Quality holds in Production's own ledger (QC_HELD) no longer stop a
start or a resume: the rest of the batch goes on. The held units themselves stay where they are: they are no intake of any
operation, cannot be worked on, scrapped, reworked, split, handed over or received, and never count as available or waiting.
A hold of the batch or of one of its lots stops everything as before, so TC13 holds.

An operation without a line is not started, nor at a station of another line (P07-INV-07, REV-0963): `assignBatchLine` comes
first, and the line stays while work is running or paused. Once an operation has units its line changes only to a line of
an approved line split and is never cleared (REV-0992). The database refuses all of it; the services answer
`OPERATION_HAS_NO_LINE`, `STATION_ON_OTHER_LINE` and `PARALLEL_LINE_NEEDS_SPLIT_APPROVAL`.

DEC-116 (a), APPROVED by the employer on 2026-12-22: no skill record at all stops (`SKILL_NOT_APPROVED`), no committed plan
only warns (`PLAN_NOT_COMMITTED`). Every fact that cannot be read stops the start with the reason of its row; an
unreadable skill record counts as not valid, an unreadable plan as none. A
quality hold (batch or one of its material lots, ON_HOLD or not known) that arrives during work stops new starts, resuming, handover
and submission (REV-1004); pieces already made may still be recorded and the activity closed, because they are facts. A hold of the
*work order* stops starts and resuming only: finished pieces may still be handed over and given to Quality.

**Own line (DEC-160 (a), APPROVED by the employer 2026-12-30 13:17:18 UTC, `ownline.py`).** An operator starts and resumes
only on his own lines. They come from the roster: the home line and every line he is assigned to today; all of them count, as in the
presence of a shift. Another line: `LINE_NOT_OWN`; no line recorded at all: `PERSON_HAS_NO_LINE`. The scope of his role is not used:
it says where he may be given a right, not where he works. Help on another line is started, and after a pause resumed, by the supervisor of
that line (`production.activity.record` for the line itself), who names the helper. What runs is paused, counted and closed by everybody
who takes part. A repeated key of a start that was accepted before still answers with it. The two reasons depend on the person, so
they stand among the `start_blockers` of the own work (page 23) and not in the lists of a line.
**What the supervisor reads before** (`startfor.py`, the right of the start for the line itself; the `own` right of an operator is not enough, 404):
`findLineHelpers` finds active people of other lines, or without one, by a part of the name of two letters or more, at most 20: name, id, home line, at
work now or not, never where or on what. `getStartNeeds` gives for one operation, or its rework, the largest number of people, the machine class
and for every chosen person yes or no: has what the operation asks for. Neither the skill nor the reason of a "no" is said. Like the other reads of
PHASE_07 both stand in the access log (path and result, without the words of the search) and not in the audit.
**Two people of one name (REV-1964).** Both lists to choose from (`findLineHelpers`, the candidates of `getShiftSupervisorChoice`) carry `name_mark`: null,
or the username when somebody else goes by the same name: everybody in the list of people who can be chosen, with or without an account, and every
account that is not disabled; several spaces are one (REV-2101). For a person without an account the mark is his crew code, which the list of people holds already, if no
other such person of that name has the same one. Nothing else we hold tells two people without an account apart (no personnel number is stored): then there is no mark, and
nothing is invented. The people of the own lines carry the same mark
in the presence of a shift (`getShiftPresence`) and in the list of the people (`listWorkforceMembers`, contract of PHASE_05, optional there);
one query for all of them (`workforce/namesakes.py`).
Switch of the own line rule: `policy.APPROVED`, "b" = every line as before.

`resumeActivity` reads the same facts as a start, the people (still active) and the station included (REV-1008). When somebody
left, the work is closed and started again.

Unknown, not assumed: end-of-day handling of work left running overnight (DEC-118 (a) only lists it in the handover), overtime outside the calendar (F-7).

### 8.2 Calibration state (REV-0920)
Of the records up to today the latest **day** counts. PASS and FAIL on that day: FAILED, because the records carry no
time and their order is not known; it ends with a PASS of a later day. Two PASS on one day: the shorter validity. The
last day of validity still counts as valid. No record up to today: NEVER_CALIBRATED.

### 8.3 Material on the floor (07.2 part B, DEC-122 (a) APPROVED)

- **Only the warehouse posts stock.** Every ISSUE entry becomes one delivery (`production_material_receipt`), made by the event of
  the warehouse; Production writes nothing in its ledger.
- **Count.** The supervisor counts each delivery once and names the batches. Another count than issued is DISPUTED, with a task
  for who issued it; usable is the smaller of the two. A batch made later is added with the same count.
- **What is left** of a delivery is one figure of the database (`phase07_material_left`): the smaller of its own balance and that
  of its lot and serial (`phase07_material_pool`). Use, waste, open requests and everything the warehouse took back count in it
  once. A RETURN nobody asked for first takes what was issued and never came (short or not counted, of deliveries before it);
  only the rest comes from the floor. So a shortage the warehouse corrects with a RETURN is taken off once (REV-2141).
- **A wrong count** (REV-2142, asked 2027-01-02, **not approved**, switched off: `RULE_NOT_APPROVED`): the supervisor of a line of the
  named batches until the end of the shift that holds the count, afterwards the production manager, with a reason. Every earlier
  count stays (`production_material_count_correction`); never below what was used, asked back or gone back.
- **Measured or calculated.** Use and waste are recorded per item, only for leather, lining and upper. The material master cannot
  tell these groups: its kinds know no "upper", the kind comes from an optional column of the import, and the roles of the BOM have no
  upper either. So the items stand in an explicit list, `production_measured_material`. **It is empty**. Who fills it was not asked; for
  now only the production manager can (`nameMeasuredMaterial`). Every other item shows the quantity of the BOM, with the waste rate the BOM
  carries, and is labelled `CALCULATED`; its used and wasted quantity is null, never 0.
- **Waste** needs a reason of the kind `MATERIAL_WASTE`. The employer has given none, so none is seeded and waste answers
  `REASON_CODE_NOT_ACTIVE`. No percentage or figure of waste exists anywhere.
- **Start.** `MATERIAL_NOT_ACCEPTED` until every item of the BOM was counted for the batch in the whole quantity of the order, and
  again when it went back before anything was made of the batch (REV-2143). A later delivery that waits for its count only warns
  (`MATERIAL_NOT_COUNTED`, a reading, not asked). **Closing:** not with an open return request, not with an uncounted delivery.
- **Trace.** The genealogy is complete when every live batch names a counted lot of every item that did not go back whole.
- **Return.** A request holds the quantity; the RETURN entry of the warehouse with the same serial, lot, form and quantity makes it
  POSTED, the oldest request first. A request written after the RETURN shows the entry that fits
  (`unanswered_return_entry_id`), and the supervisor joins them. The warehouse books no return on a remnant, so none is asked for.
- **Nothing to count** (`count_status`): went back whole before its count, or issued for a closed order; in the second case who issued
  it gets a task to take it back.
- **From before the consumer:** `manage.py take_over_material_issues` (docs/ops/JOB_MONITORING.md, 07.2).
- **Switches in `production/materials.py` (`MaterialRules`), none approved:** whole order before the start (strict, not asked); an
  uncounted delivery stops the start (off, not asked); it stops the closing (on, not asked); a wrong count is corrected (off,
  asked); the production manager names the measured items (on, not asked who does).

## 9. Permissions — matrix v7.0 (DEC-112 (a), APPROVED)

Status: APPROVED (a) by the employer, 2026-12-22 19:55 (`control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md`).
No right is seeded in this step.

Roles exist already; one is new, DSP `hall_display`, for the account of the hall screen (9.1). OPT operator_terminal, LSUP
line_supervisor, PM production_manager, PLM planning_manager, PO planning_officer, MNT maintenance_officer, WH
warehouse_officer / warehouse_manager, QA qa_inspector, MV management_viewer, IT it_ops. `own` = own records, `line` = own
line. Other roles: nothing. The owner may give himself a role; being admin approves nothing (DEC-003).

| Permission | Holders | Operations |
|---|---|---|
| `production.order.read` | LSUP line, PM, PLM, PO, MV | `listWorkOrders`, `getWorkOrder`, `getWorkOrderProgress`, `getWorkOrderRouteCheck` |
| `production.order.manage` | PO, PM | `createWorkOrder`, `holdWorkOrder`, `resumeWorkOrder`, `closeWorkOrder` |
| `production.order.release` | PM | `releaseWorkOrder` |
| `production.order.cancel` **BA MFA** | PM (≠ releaser) | `cancelWorkOrder` |
| `production.batch.read` | LSUP line, PM, PLM, PO, QA, WH, MV | `listWorkBatches`, `getWorkBatch`, `getWorkOrderGenealogy`, `listLineSplitRequests`, `listBundles`, `listBatchOperations`, `getCuttingBoard`, `listBatchTransfers`, `getLineBoard` |
| `production.batch.manage` | LSUP line, PM | `createWorkBatch`, `assignBatchLine`, `splitWorkBatch`, `mergeWorkBatches`, `createBundle`, `voidBundle`, `decideBatchOperationRoute` |
| `production.line_split.request` | LSUP line, PO, PM | `requestLineSplit`, `withdrawLineSplit` (own request) |
| `production.line_split.approve` **BA MFA** | PLM (≠ requester) | `approveLineSplit`, `rejectLineSplit` |
| `production.label.issue` | LSUP line | `issueBundleLabel` |
| `production.ledger.read` | LSUP line, PM, QA | `listBatchLedgerEntries` |
| `production.ledger.reverse` | OPT own, LSUP line, PM (who until when: DEC-117 (a), 7.3.2) | `reverseProductionEntry`, `sendBackBatchTransfer` (receiving line; no operator), `reverseMaterialConsumption` (no operator: he records none), `correctMaterialCount` (no operator; switched off, 8.3) |
| `production.activity.read` | OPT own, LSUP line, PM | `listProductionActivities`, `getMyTerminalWork`, `lookUpBundleLabel` |
| `production.activity.record` | OPT own, LSUP line | `startOperation`, `pauseActivity`, `resumeActivity`, `closeActivity`, `recordOperationOutput`, `recordScrap`, `sendToStationRework`, `startReworkActivity`, `findLineHelpers` and `getStartNeeds` (line only, 8.1), `syncOfflineEvents`, `closeCommand` (own keys; also with any other write permission, below) |
| `production.qc.submit` | LSUP line | `submitToQuality` |
| `production.qc.read` | LSUP line, PM, QA | `listQcSubmissions`, `getQcSubmission` |
| `production.rework.read` | LSUP line, PM, QA | `listReworkOrders`, `getReworkOrder`, `listReplacementRequests` |
| `production.rework.manage` | LSUP line, PM | `planRework`, `completeReworkOrder` |
| `production.replacement.request` | LSUP line | `requestReplacement` |
| `production.replacement.approve` **BA MFA** | PM (≠ requester) | `approveReplacement`, `rejectReplacement`, `cancelReplacement` |
| `production.material.read` | LSUP line, PM, WH | `listProductionMaterialReceipts`, `listMaterialReturnRequests`, `getBatchMaterialUse`, `listMeasuredMaterials` |
| `production.material.accept` | LSUP line | `acceptIssuedMaterial`, `requestMaterialReturn`, `cancelMaterialReturnRequest`, `joinMaterialReturnRequest` |
| `production.material.consume` | LSUP line | `recordMaterialConsumption` |
| `production.transfer.propose` | LSUP line (sender) | `proposeBatchTransfer`, `withdrawBatchTransfer` |
| `production.transfer.receive` | LSUP line (receiver ≠ sender) | `receiveBatchTransfer` |
| `production.shift.read` | LSUP line, PM, PLM | `listShiftInstances`, `getShiftInstance`, `getShiftHandover` |
| `production.shift.manage` | LSUP line, PM | `getShiftPlan`, `openShift`, `withdrawShift` (own opening), `getShiftPresence`, `recordShiftPresence`, `submitShiftHandover`, `acceptShiftHandover`, `disputeShiftHandover`, `getShiftSupervisorChoice` and `replaceShiftSupervisor` (PM only, 8) |
| `production.shift_target.manage` | PM | `reviseShiftTarget` |
| `production.performance.read` **S3** | OPT own, LSUP line, PM, MV (DEC-120 (c)) | `getOperatorPerformance` |
| `production.downtime.read` | LSUP line, PM, PLM, MNT | `listProductionDowntimes` |
| `production.downtime.record` | LSUP line, PM | `startProductionDowntime`, `resolveProductionDowntime`, `cancelProductionDowntime`, `voidProductionDowntime` (PM only) |
| `production.reason_code.read` | OPT, LSUP, PM, MNT, QA | `listReasonCodes` |
| `production.reason_code.manage` | LSUP, PM | `proposeReasonCode`, `retireReasonCode` |
| `production.reason_code.approve` **BA MFA** | PM (≠ proposer) | `approveReasonCode` |
| `production.station.read` | OPT, LSUP, PM, PO | `listProductionStations` |
| `production.station.manage` | PM | `createProductionStation`, `updateProductionStation`; for now also `nameMeasuredMaterial`, `retireMeasuredMaterial` (who names the items was not asked, 8.3) |
| `production.terminal_device.read` | LSUP line, PM, IT | `listTerminalDevices` |
| `production.terminal_device.manage` **MFA** | IT | `registerTerminalDevice`, `revokeTerminalDevice` |
| `production.offline_conflict.read` | OPT own, LSUP line, PM | `listOfflineConflicts` |
| `production.offline_conflict.resolve` | LSUP line, PM (≠ author) | `resolveOfflineConflict` |
| `production.public_board.read` | DSP (DEC-121), PM, LSUP | `getPublicLineBoard` |
| `maintenance.order.read` | MNT, PM, LSUP line | `listMaintenanceOrders`, `getMaintenanceOrder` |
| `maintenance.order.manage` | MNT | `openMaintenanceOrder`, `addSparePartNeed`, `completeMaintenanceOrder`, `cancelMaintenanceOrder`, `listMaintenanceUnits` |
| `maintenance.instrument.read` | MNT, QA, PM | `listMeasuringInstruments`, `listCalibrationRecords` |
| `maintenance.instrument.manage` | MNT | `registerMeasuringInstrument`, `recordCalibration`, `attachCalibrationCertificate` |

`closeCommand` stands in the row of `production.activity.record`, but whoever may send any write of this contract may ask
what became of **his own** key, with no second factor (`x-aleekhan-permission-any-of` in the contract, read from the routed
views in the code). It opens no record and no list.

**BA** = business approval: separation of duties and fresh MFA are forced by the existing DB check. Operators sign in
without MFA on the internal network (DEC-052), therefore none of their rights is an approval. Record scope: own line via
the line's org unit; a record outside the scope answers 404. Two same-line supervisors may be needed for
`receiveBatchTransfer`: sender and receiver are different people by rule.

### 9.1 The account of the hall screen (DEC-121, exception to DEC-052)
Employer, 2026-12-24 08:28:33 UTC. The owner creates it like every account (`createUser`, kind DISPLAY) and grants it the role
`hall_display`; the first password is a one-time one.
- **One role, one right.** The account takes no other role, nobody else takes this one, and the role takes no other permission
  (service and database). It reads page 48 and what its own session needs (session, `getMe`, own permissions, sign out, own
  password); every other operation answers 403, also a new one.
- **Internal network only:** sign-in and every request, whatever its policy or a parameter says (`NETWORK_POLICY_DENIED`).
- **Not a person:** no position, no roster member, no task (service and database), so it is in no staffing, skill, approval or
  figure. A screen never becomes a person's account, nor the other way round.
- **Off at once:** `disableUser` ends its sessions; the next request is refused.
- **Session limits are those of every account** (DEC-051): 12 h at most, so somebody signs the screen in again at least once a day;
  the idle limit is not reached, because the page reads every 30 s. The password expires like every other.

## 10. UI binding (DRAFT mockups, sign-off needed before 07.5)

A mock number is never shown. Each page shows `as_of`, and loading / empty / error / denied / offline / stale states.
BOUND = operation exists in this contract or is served today; LATER = other phase.

| Page | Element | Binding |
|---|---|---|
| 21 | complete sets delivered, active batches, table, "limiting part" | BOUND `getCuttingBoard`, `listBatchTransfers` |
| 21 | waiting for leather | BOUND `listProductionMaterialReceipts` (PENDING), `acceptIssuedMaterial`; use, waste and returns: 8.3 |
| 21 | lot quality state | BOUND, PHASE_06 lot read; `InspectLeather` LATER (PHASE_08) |
| 21 | match rate at delivery | computed from transfers, accepted ÷ proposed units; definition confirmed at sign-off |
| 21 | extra material | request and approval DEC-115 (a); needs warehouse extension (P07-C-12) |
| 22 | lines, active station, WIP, stopped stations | BOUND `getLineBoard`, `listProductionDowntimes` |
| 22 | output in SWU, plan achieved | blocked by the open SWU number and published standards; `getLineBoard` answers `NOT_DECIDED` and null until then (DEC-113 (a)), even when a standard is published |
| 22 | shared resource load, move resource | BOUND, PHASE_05 `getAvailableCapacity`, `proposeResourceTransfer` |
| 23 | current serial, remaining, start / output / stop / scrap | BOUND `getMyTerminalWork`, activity operations; scrap DEC-115 (a) |
| 23 | target of this shift | BOUND `reviseShiftTarget`, person-minutes (DEC-113 (a)); no SWU |
| 23 | receipt number after posting | BOUND `LedgerPostingResult` |
| 23 | connection state, waiting items | DEC-018 offline part (a) APPROVED: the page says "not saved" when the connection is lost; no waiting items |
| 23, 28, 51 | an answer that was lost | BOUND `closeCommand` by the own `Idempotency-Key`: recorded, in progress, or not recorded and closed (a late request: `COMMAND_CANCELLED`), for good; the machine stops of PHASE_05 answer the same |
| 28 | a wrong count from another line | BOUND `listBatchTransfers` (by line and state), `sendBackBatchTransfer`, `proposeBatchTransfer` as the new count, `receiveBatchTransfer`; handing over for the first time has no control on page 28 yet |
| 23 | tool | PHASE_03 tool of the operation with its readiness; not ready = start refused (`TOOL_NOT_READY`) |
| 28 | people present | BOUND; DEC-120 (c): yes or no, no reason, `recordShiftPresence`, `getShiftPresence` |
| 28 | operator table, targets | BOUND; DEC-120 (c): own row, own line, both managements; group work marked, not divided; both targets shown, no SWU until its number is given |
| 23, 28 | who may correct | BOUND `corrected_by`, `line_corrects_until` (7.3.2); an entry whose turn is somebody else's cannot be chosen |
| 28 | correction | BOUND `reverseProductionEntry`, DEC-117 (a); `listWorkBatches` finds also a finished batch by `serial_number` |
| 28 | stops outside control | BOUND; DEC-119 (a); of the six reasons all except «مشکل کیفیت» (DEC-165, employer 2026-12-30) |
| 28 | a late stop entered wrongly (DEC-164 (a)) | BOUND `voidProductionDowntime` from the list of late entries (`listProductionDowntimes` with `recorded_late`), production manager |
| 28 | handover | BOUND `submitShiftHandover` …; DEC-118 (a); every waiting day by `status`, offered to its `receiver_user_id`; `getShiftPlan` names the calendar shift that `openShift` needs |
| 28 | an absent supervisor | `getShiftSupervisorChoice`, `replaceShiftSupervisor` for the production manager: BOUND, beside the waiting day among the alerts; a waiting shift names `receiver_shift_instance_id` |
| 28 | start for other people | BOUND `startOperation`, `startReworkActivity`, `resumeActivity`; people of other lines by `findLineHelpers`, what the start checks by `getStartNeeds` (8.1) |
| 28 | register line issue | BOUND: stop (`startProductionDowntime`) or task (`createTask`) |
| 48 | state, percent, alerts, time | BOUND, DEC-121 (a) APPROVED; the screen signs in with its own account (9.1); percent NOT_DECIDED until the SWU number is given; alerts STOP_OPEN, MACHINE_DOWN, BATCH_ON_QUALITY_HOLD (our list) |
| 48 | full screen | browser only |
| 51 | machine calendar, stop, release | served today (PHASE_05) |
| 51 | maintenance orders, spare parts, calibration alerts | BOUND, DEC-124 (a): `listMaintenanceOrders` (by machine and status), `listMeasuringInstruments` (by state), `listCalibrationRecords`; a missing certificate or planned day is shown as missing (`certificate_state`), the officer brings the file right after the calibration or later (`attachCalibrationCertificate`), and the warning ends only with ATTACHED; an order carries `opened_at`, `result_note`, `cancellation_reason`; units from `listMaintenanceUnits`; "late" and "days left" are counted from `as_of` of the lists |

Operator terminal: large touch targets, one action per step, Persian digits shown, both digit sets accepted.

## 11. Contract summary

`docs/api/planned/phase-07.yaml`: valid OpenAPI 3.1; all operations `planned`, step 07.4, session required,
`Idempotency-Key` on every mutation, `If-Match` on every action on an existing record, no DELETE. 6 operations blocked by
DEC-018, 1 wait for open proposals (DEC-123), 104 refusal reasons under existing error codes, 5 permissions with MFA. 30 components
are exact copies of the shared contract (listed in the file, dropped at the merge); the test proves equality and that
nothing else collides.

**Served since 07.4 (work ahead):** every operation, since 07.2 part B also those about material, marked `x-aleekhan-served: work-ahead` in
the file; `openapi-draft.yaml` and its version are unchanged. As in PHASE_05 and PHASE_06, an operation whose rule is undecided is
routed and answers 409 `RULE_NOT_APPROVED` with `decision_id` (DEC-018, 123);
`syncOfflineEvents` answers 409 `OFFLINE_NOT_ALLOWED`. No answer carries an SWU figure:
`standard_state` is always NOT_DECIDED and the earned minutes are null. Bundles are served without labels and
devices: the active bundles of a batch hold no more than its planned units. Changed against the first draft of the
contract: `rework_no` is gone (no column stores such a number), the pinned ids of an order are null before its release,
and `truncated` says when the line board or the own work is cut. The start blockers of the lists are those of a real start,
except skill, machine and station, which depend on who starts and where.

| Catalogue name | Canonical operation |
|---|---|
| StartCut, StartOperation | `startOperation` |
| InspectLeather | PHASE_08 inspection; not here |
| RegisterCompleteSets | `recordOperationOutput` per cut operation; sets are derived, never typed |
| RequestExtraMaterial | `requestReplacement` with `needs_material` |
| CreateBundle | `createBundle` |
| TransferToLine | `proposeBatchTransfer` + `receiveBatchTransfer`; a wrong count: `sendBackBatchTransfer` |
| RequestResourceTransfer | `proposeResourceTransfer` (PHASE_05) |
| StartDowntime, RegisterDowntime | `startProductionDowntime`; machine: `recordDowntime` (PHASE_05) |
| ResolveDowntime | `resolveProductionDowntime`; machine: `releaseMachineToProduction` |
| ViewLineWIP | `getLineBoard` |
| RegisterOutput, OperationAccepted, `POST /production/operation-events` | `recordOperationOutput` |
| PauseOperation, CloseOperation | `pauseActivity`, `closeActivity` |
| RegisterScrap | `recordScrap` |
| ViewEmployeePerformance | `getOperatorPerformance` |
| RecordShiftHandover | `submitShiftHandover`, `acceptShiftHandover`, `disputeShiftHandover` |
| RegisterLineIssue | `startProductionDowntime` or `createTask` |
| GetPublicLineScoreboard | `getPublicLineBoard` |
| GetShiftSummary | `getShiftInstance` (internal); the board carries its own shift line |
| RequestFullscreenMode | browser only |
| GetMaintenanceQueue, OpenMaintenanceOrder | `listMaintenanceOrders`, `openMaintenanceOrder` |
| GetCalibrationAlerts | `listMeasuringInstruments` with `calibration_state` EXPIRED, FAILED |
| GetMachineCalendar, RecordMachineDowntime, ReleaseMachineToProduction | PHASE_05 operations |
| `GET /analytics/swu` | none until the SWU number is given |

## 12. Planned events (outbox; ids, codes and counts only, S1)

Naming follows `engine/events.py`: dotted lower case. No quantity, person name or serial number in a payload.

| Type | Catalogue name | Payload | Consumer |
|---|---|---|---|
| `production.work_order.released` / `.cancelled` | — | work_order_id, serial_id | Planning |
| `production.batch.started` | ProductionBatchStarted | work_batch_id, serial_id | Planning, serial status |
| `production.batch.split` / `.merged` | — | source and target ids, line_split_request_id | Planning |
| `production.line_split.decided` | — | request id, status code | notifications |
| `production.operation.output_recorded` | OperationAccepted, ProductionOperationCompleted | transaction_id, batch_operation_id, work_batch_id | Planning progress |
| `production.scrap.recorded` | ProductionScrapRecorded | transaction_id, batch_operation_id, reason_code_id | Quality |
| `production.returned_goods.opened` | — | work_batch_id, source_work_batch_id, source_kind, source_id, rework_order_id | Quality, finished goods |
| `production.quantity_ledger.reversed` | QuantityLedgerReversed | transaction_id, reversed transaction_id | all progress readers |
| `production.qc_submission.submitted` | ProductionQcSubmitted | qc_submission_id, work_batch_id, submission_no | Quality |
| `production.rework.opened` / `.completed` | — | rework_order_id, qc_submission_id | Quality |
| `production.replacement.approved` | — | request id, serial_id | Warehouse, Planning |
| `production.material.issued` / `.accepted` / `.disputed` / `.batches_added` / `.count_corrected`, `production.material_consumption.recorded` / `.reversed`, `production.material_return.requested` / `.posted` / `.cancelled`, `production.measured_material.named` / `.retired` | — | receipt or request id, stock_ledger_entry_id | Warehouse |
| `production.shift.presence_recorded` | — | shift_instance_id, line_id; nobody is named | page 28 |
| `production.shift.supervisor_replaced` | — | shift_instance_id, line_id; nobody is named | page 28 |
| `production.shift.handed_over` | — | shift_instance_id, handover_id, status code, same_person | notifications |
| `production.downtime.started` / `.resolved` / `.cancelled` / `.voided` | ResourceDowntimeRecorded (machine part exists as `maintenance.downtime.*`) | production_downtime_id, line_id | Planning |
| `production.offline_conflict.raised` | — | offline_conflict_id, line_id | supervisor task |

Built in 07.3 part B and in the catalogue (`docs/integration/EVENT_CATALOGUE.md` is the exact list): the rows above except
`.cancelled` of an order and offline, whose commands wait for DEC-123 and DEC-018; material since 07.2 part B. Added for
the other commands: `work_order.created/.held/.resumed/.closed`, `batch.created/.line_assigned/.route_decided`,
`line_split.requested/.withdrawn`, `activity.started/.paused/.resumed/.closed`, `rework.planned`,
`replacement.requested/.rejected/.cancelled`, `transfer.proposed/.received/.withdrawn/.sent_back`,
`shift.opened/.withdrawn/.target_revised/.handover_submitted`, `reason_code.proposed/.retired`, `station.created/.updated`.
Added in 07.4: `downtime.started/.resolved/.cancelled`, `reason_code.approved`,
`bundle.created/.voided` and, by the owner of the serial, `identity.serial.in_production`.

Added with DEC-124: `maintenance.order.opened/.completed/.cancelled`, `maintenance.spare_part_need.added` (a need; Supply may
read it, nothing is ordered), `maintenance.instrument.registered`, `maintenance.calibration.recorded` (`result`),
`maintenance.calibration_certificate.attached` (N7-13b). Ids and codes only.

Consumed: `warehouse.stock_transaction.issued` / `.returned`, `maintenance.downtime.*`, package release, and Quality's
`quality.disposition.recorded` (QualityDispositionRecorded; for notification only, the effect comes through the
service).

## 13. Risks

| ID | Risk | L / I | Answer |
|---|---|---|---|
| P07-R-01 | Operators record later from memory; figures look exact and are not | H / H | short terminal flow, `occurred_at` beside `recorded_at`, `outside_shift` flag, pilot on one line |
| P07-R-02 | Rules too strict stop the hall when BOM or OPC is wrong | M / H | `start_blockers` name the owner; correction in Engineering, no bypass button; trial on real packages before the pilot |
| P07-R-03 | OPC graphs without BOM node links make every multiplier 1 | M / H | release shows multipliers for confirmation; count unlinked operations before 07.7 |
| P07-R-04 | Warehouse return and production consumption disagree | M / H | P07-C-11 |
| P07-R-05 | Global audit lock slows taps at shift end | M / M | load test in 07.7 with the real number of terminals |
| P07-R-06 | Offline replay after days, wrong clock | M / H | section 7.5; server time decides order |
| P07-R-07 | Shared tablets lead to shared sign-in | H / M | short idle time per device, quick sign-out; O-C asked in DEC-018 |
| P07-R-08 | Personal figures used as ranking or pay | M / H | S3, no ranking, no export; DEC-120 |
| P07-R-09 | A one-person line makes the hall board personal | M / M | `HIDDEN_SMALL_GROUP` |
| P07-R-10 | No published standards: pages 22, 28, 48 look empty | H / M | say so on the page; method sheet of DEC-011 asked again |
| P07-R-11 | Paper travellers and the system in parallel | H / M | cutover plan per line, employer decides |
| P07-R-12 | Two supervisors needed for a transfer, only one present | M / M | DEC-112 (a) needs a second person; staffing in F-8 |
| P07-R-13 | PHASE_06 changes after this draft | M / M | recheck section 5 when PHASE_06 is accepted |
| P07-R-14 | Skill records or tool records are incomplete on day one and the strict start rule stops work | H / H | enter and approve both for the pilot line before the start; list of missing records per line; F-8, F-14 |

## 14. What can be built before PHASE_06 is accepted

**Past:** PHASE_06 was accepted on 2026-12-30; the material tables, rules and operations are built (07.2 part B, 8.3).

Technical view only. **Formally nothing starts before the employer starts PHASE_07**; the phase file forbids dependent work
before the earlier Gate, and only the employer can allow an exception.

| Step | Before PHASE_06 is accepted? | Why |
|---|---|---|
| 07.2 tables without warehouse links (order, batch, ledger, activity, rework, shift, stop, station) | technically yes | depend on PHASE_02–05 only; hold the migrations until the merge order is fixed (numbers after 0056 collide) |
| 07.2 material tables | no | foreign key to `warehouse_stock_ledger` |
| 07.3 quantity engine, split / merge, rework, offline rules, property tests | yes | pure functions on synthetic graphs |
| 07.3 material rules | no | need the final ISSUE / RETURN behaviour |
| 07.4 operations without material | after 07.2 / 07.3 | with DEC-116 (a); MATERIAL_READY cannot be proven |
| 07.4 material operations, 07.6 integration | no | events and read services of PHASE_06 |
| 07.5 pages 23, 28, 48, 51 | after mockup sign-off and 07.4 | page 21 needs material |
| 07.7, 07.8, Gate | no | real issue-to-output run needed |

## 15. Interfaces with other phases

**Quality (PHASE_08).** Production owns `production_qc_submission` and the ledger; Quality calls, inside its own
transaction:

```
apply_quality_disposition(caller, *, qc_submission_id, disposition_id, lines, idempotency_key, request_id=None)
lines = [{outcome, source, qty, defect_code}]   outcome: RELEASED | REWORK | SCRAP | HOLD
```

Idempotent on `disposition_id`: same content returns the first result, other content is refused
(`DISPOSITION_CONTENT_DIFFERS`). More than undecided (or held, for `source = HELD`) is refused. REWORK opens a
`production_rework_order`; its return creates the submission with number + 1, origin REWORK and the parent.
Agreed with the PHASE_08 thread:
1. `batch_operation_id` on the submission: an OPC may have several quality gates; `submission_no` counts per gate.
2. `source` UNDECIDED | HELD on a line: without it, deciding held units is indistinguishable from exceeding the undecided
   quantity. HOLD with source HELD is refused.
3. First argument `caller` (repository pattern) instead of `actor`.
4. Dotted event types (section 12); the agreed names stay as catalogue names.
5. `is_final_gate` on the submission (required, fixed at work-order release, section 8). Only a final gate leads to a
   release record in PHASE_08; a release at an earlier gate only feeds the next operation.

**Taking a disposition back.**

```
reverse_quality_disposition(caller, *, disposition_id, reversal_id, reason, idempotency_key, request_id=None)
```

The only way; `reverseProductionEntry` refuses entries that carry a disposition (`QUALITY_ENTRY_NOT_REVERSIBLE`). It
reverses the whole disposition: each line goes back to where it came from (UNDECIDED or HELD) by a REVERSAL entry.
Idempotent on `reversal_id`; the same id with another disposition or reason is `DISPOSITION_CONTENT_DIFFERS`. A second
reversal, or repeating `apply_quality_disposition` with the reversed id, is refused (`DISPOSITION_REVERSED`): the new
decision gets a new `disposition_id`.

| Refused when | Reason |
|---|---|
| the net received + settled quantity of its release is above 0; fully reversed receipts count only with their settled units | `DISPOSITION_GOODS_RECEIVED` |
| the next operation, packing included, already used the released units | `REVERSAL_BREAKS_NEXT_OPERATION` |
| its rework order has an activity, a returned or a scrapped unit | `DISPOSITION_REWORK_STARTED` |
| a replacement names its scrap (REQUESTED or APPROVED) | `SCRAP_USED_BY_REPLACEMENT` |
| the units are no longer where it put them: held units decided later, units of an earlier gate split off, batch merged since | `DISPOSITION_UNITS_MOVED` |
| the work order is CLOSED (its short quantity was accepted) | `WORK_ORDER_CLOSED`; not for RETURNED_GOODS batches |

Why the rules still hold: the units stay inside the same submission, so P07-INV-09 keeps its sum; intake does not change;
only `out(gate)` can fall, and then the edge rule is checked again under the batch lock; scrap falls only when no
replacement leans on it, so `K ≤ scrap` stays true. A rework order not yet started becomes CANCELLED. Credit is counted
net of reversals, so a unit released twice is credited once.

**Reads for PHASE_11** (services, permission-checked, caller first, out of scope = not found):
`batch_status(caller, work_batch_id)` (`production.batch.read`), `open_wip(caller, *, serial_id, line_id, station_id)`
(`production.batch.read`), `open_downtimes(caller, *, line_id)` (`production.downtime.read`; machine stops through the
existing maintenance read). No personal field in any of them. Personal performance is not offered to PHASE_11.

**What a person who counts must not read (DEC-188 of PHASE_09).** `ports.StockCountPort.hidden_goods(caller, *, serial_ids,
qc_release_ids) -> HiddenGoods(serial_ids, qc_release_ids)`, connected with `ports.connect(stock_count=...)`: of the given ones those
to hide from the caller, asked once per page. Without it nothing is hidden. Every answer with a WorkBatch then has null in
`fg_received_qty` and `receivable_qty`. The internal reads `reads.batch_status` and `reads.receivable_quantity` hide nothing.

**Ports (07.3 part B).** Production reads the other phases through `production/ports.py`: Quality (`qc_release`,
`quality_hold_state`), finished goods (`customer_return`), material (`states`, `open_returns`, `uncounted`). Material is
connected to the own tables since 07.2 part B (8.3); the others are not connected yet: a receipt, a customer return and closing an order are refused (`INTERFACE_NOT_CONNECTED`,
`WORK_ORDER_NOT_SETTLED`), and no work starts.

**Who may write (REV-1005).** The calling phase checks its right with its own record scope. Production checks again, so that a
forgotten check fails closed: the caller reads the batch (`production.batch.read`) **and** holds the right the connected phase
names in its port (`QualityPort.rights`, `FinishedGoodsPort.receipt_rights`); without it `ACCESS_DENIED`, without a
connected phase `INTERFACE_NOT_CONNECTED`. Names and holders confirmed by PHASE_08 and PHASE_09 (thread messages, 2026-12-23):

| Call | Port field | Permission | Held by |
|---|---|---|---|
| `apply_quality_disposition`, `open_returned_goods_rework` of a customer return | `rights.decide` | `quality.qc_disposition.decide` | quality_manager only |
| `open_returned_goods_rework` of STORE_BLOCKED or RECEIPT_REVERSED | `rights.hand_over` | `quality.blocked_goods.hand_over` | whoever hands the goods over; granted by PHASE_08 |
| `reverse_quality_disposition` | `rights.reverse` | `quality.qc_disposition.reverse` | quality_manager only |
| `apply_fg_receipt` | `receipt_rights.receive` | `fg.receipt.post` | warehouse_officer, also for `closeReturn` |
| `reverse_fg_receipt` | `receipt_rights.reverse` | `fg.receipt.return` | warehouse_manager |

All of them also need `production.batch.read`. Matrix v7.0 grants it to warehouse_officer and warehouse_manager. The role
`quality_manager` does not exist in this branch; the migration of PHASE_08 that creates it has to grant it.

Nobody decides units he submitted (`DECIDER_IS_SUBMITTER`, 403 SELF_APPROVAL_FORBIDDEN): the submission decided or taken
back, and for returned goods every submission of the source batch. When goods blocked in the store or taken back from it go to
rework, the one who decided and the one who hands over are two acts: the rule applies to `decided_by` of the disposition, read with
`ports.goods_decision(disposition_id)` (decided_by, outcome, serial, source batch, quantity, in force). One id gives
several rows, exactly one per outcome and source batch, each with the decided quantity and, for goods in the store, the
pieces **really posted out** so far (`posted`; it may grow between calls). The call finds its row by outcome and source batch; serial and "in force" of that row must fit, and all calls
together stay within its quantity and within `posted`. RELEASED rows open nothing and give no room. The rows together are never above
`returned_qty`. A decision that is unknown, taken back or for something else is refused. The audit names both people. Neither discovery nor the contract of PHASE_08 says
otherwise. A receipt is no decision, so there is no such rule for the store. `closeReturn` books the good part
again with `apply_fg_receipt`; its caller holds `fg.receipt.post` (confirmed).

**Planning.** Reads progress from events and a read service; production never changes a schedule.

**Finished goods (PHASE_09).** Receipts are booked synchronously. PHASE_09 calls, inside its own transaction:

```
apply_fg_receipt(caller, *, receipt_id, work_batch_id, qc_submission_id, qc_release_id, qty, idempotency_key,
                 request_id=None)
reverse_fg_receipt(caller, *, receipt_id, reversal_id, reason, idempotency_key, request_id=None)
receivable_quantity(caller, work_batch_id)      read: what may still be received
```

- Both take the batch row lock, the same as `reverse_quality_disposition` and every posting. Check and booking are one
  step, so a receipt and a reversal cannot pass each other. If PHASE_09's transaction fails, the booking goes with it.
  **Lock order for everyone: work batch, then QC release, then stock balance.** PHASE_09 calls the service before it
  locks the release.
- **Lock order in full (REV-0916):** work order, then **all** work batches the step reads or changes, by ascending id,
  then QC release, then stock balance. One function gives it: `production.locks.lock_order`. Every posting takes the
  work order row for update, because it reads CLOSED and may change the state of the order, which depends on all its
  batches. Split, merge and `open_returned_goods_rework` take two batches; the latter locks the **source** batch
  although it posts nothing there, otherwise it could pass `reverse_fg_receipt` or a second call and break P07-INV-17.
  Two calls for one source id with source batches of *different* work orders do not meet on these locks: they first
  need a lock on `(source_kind, source_id)`, and the sum per source id is then read across work orders.
- `fg.receipt.confirmed` and `fg.receipt.reversed` stay as events for other readers; Production does not use them.
- Net received quantity of the batch ≤ finished quantity (section 8), else `RECEIPT_EXCEEDS_FINISHED`; per submission and
  per disposition ≤ what is released, else `RECEIPT_EXCEEDS_RELEASED`. Only a final gate has a release.
- PHASE_08's release record carries `disposition_id` (agreed); Production reads it from there and stores it. Release
  not found, or of another submission or batch: `QC_RELEASE_UNKNOWN`.
- Idempotent for ever on `receipt_id` and `reversal_id`; other content is `RECEIPT_CONTENT_DIFFERS`. A receipt is reversed
  whole; a reversed receipt id is not used again (`RECEIPT_REVERSED`).
- A reversal is refused when units of the batch were already sent back and the rest would no longer cover them
  (`RECEIPT_GOODS_SENT_BACK`). That the goods are still in the store is checked by PHASE_09.
- `receivable_quantity` is the **remaining** figure: min(released at the final gate, good output of the last operation) −
  net receipts − settled units. In all limits above, received means net received + settled. A batch can have several releases with different grades; what is left of each release is PHASE_09's to
  combine with it. Units spoiled in packing after the release stay unreceived; PHASE_09 settles them as a discrepancy.
- Quantity and unit are the output unit of the order (whole pieces or pairs).

**Serial status.** Production owns only ALLOCATED → IN_PRODUCTION (first start). Built in 07.4: the start service makes
it (`product_identity/serials.mark_in_production`), and 0701 adds exactly this step to the serial guard of 0020 - it is accepted
only when an activity exists on a batch of the serial. PHASE_09 owns PARTIALLY_DELIVERED,
DELIVERED and CLOSED. A PARTIALLY_DELIVERED serial does **not** stop production postings: the rest of the order is still
being made, and Production never sets the status back to IN_PRODUCTION.

**Returned goods.** Goods that came back from a customer, or that Quality blocks in the finished-goods store and sends to
rework or scrap. Service, called by Quality in its own transaction; no HTTP operation:

```
open_returned_goods_rework(caller, *, source_kind, source_id, serial_id, source_work_batch_id, outcome, returned_qty,
                           qty, idempotency_key, source_receipt_id=None, request_id=None)
source_kind: CUSTOMER_RETURN (source_id = return id) | STORE_BLOCKED (source_id = Quality's blocked-goods disposition id)
             | RECEIPT_REVERSED (source_id = Quality's disposition id for the quarantined goods)
source_receipt_id: PHASE_09's receipt id; required for RECEIPT_REVERSED, refused for the others
outcome: REWORK | SCRAP
```

One more argument since 07.3 part B, `scrap_confirmed=False`: settled scrap cannot be taken back, so SCRAP without
`scrap_confirmed=True` is refused (`SCRAP_NOT_CONFIRMED`). PHASE_08 passes it after asking the person.

- Each call opens one batch of kind RETURNED_GOODS with a link to the source batch. It takes serial, package, BOM and OPC
  pins from the source. No work order is opened, so "one live work order per serial" is untouched; the original order is
  neither reopened nor counted (P07-INV-03, 04, completion; `short_qty` with the one exception of DEC-146 below).
- The batch has a single operation, the final gate, which is also its last one. There are no predecessors and rule 7.2
  holds with ceiling = qty. Units enter by RETURN_IN: into REWORK with a rework order of origin RETURNED_GOODS, or into
  SCRAP (batch SCRAPPED, no submission). The repeated operations, new packing included, are named with `planRework`; the
  start blockers of 8.1 apply, except material and predecessor.
- After rework the units go to QC as **submission 1, origin REWORK, `parent_submission_id` null**; like every submission
  of the batch it carries `source_kind` and `source_id`. The original submission is deliberately not the parent: it
  belongs to another batch, and its sums must not change. A later failure in the same batch has a normal parent.
  `is_final_gate` is true, so PHASE_08 can release it and PHASE_09 receives it again under the new batch.
- No output and no SWU credit; the real rework time is recorded.
- CUSTOMER_RETURN, STORE_BLOCKED: the receipt of the source batch stays: the goods *were* received. PHASE_09 books them out of the store; it does not
  reverse the receipt for this.
- Split, merge, line split and replacement are refused (`RETURN_BATCH_NOT_ALLOWED`): new units for scrapped ones need a
  new order. Work on another line than the original is no parallel line split.
- Total per (source_kind, source_id), over all calls and both outcomes, ≤ `returned_qty`; the first call fixes that value,
  another one later is refused. All units sent back of one source batch, CUSTOMER_RETURN and STORE_BLOCKED together, ≤ its net received quantity.
  Both: `RETURN_EXCEEDS_RETURNED_QTY`. Goods that come back a second time name the RETURNED_GOODS batch as source.
- `idempotency_key` is stored for ever as `opening_key`: one source may need several calls, so its id alone cannot
  recognise a repetition, and the general key record lives 24 h only.

**Settled units of a reversed receipt (`RECEIPT_REVERSED`; confirmed by PHASE_08 and PHASE_09, thread message of 2026-12-23).** A wrong
receipt is reversed, the goods go through quarantine, recount and QC. Good ones are received again under the old release.
Those Quality sends to rework or scrap leave it here, because `reverse_quality_disposition` stays whole and is refused
while other units of the release are received.
- The receipt is one of the source batch (`INVALID`), and reversed (`STATE_NOT_ALLOWED`).
- `returned_qty` ≤ its quantity, and all units settled from it, over all source ids, ≤ its quantity
  (`RETURN_EXCEEDS_RETURNED_QTY`), besides the limit per source id.
- They were not net received, so they are not "sent back". They count with the net receipts of the batch, of the
  submission and of the disposition of that receipt: received + settled ≤ finished, and ≤ released. Received again first:
  the settlement is refused (`GOODS_ALREADY_RECEIVED`). Settled first: the receipt is refused (`RECEIPT_EXCEEDS_RELEASED`).
- Refused as for a net receipt: reversal of the disposition, split and merge, undo and scrap below received + settled.
  When Quality took the release back before, the units are with Quality again and are decided there
  (`DISPOSITION_REVERSED`).
- FG_RECEIVED and closing count settled units as dealt with. The reversal took a CLOSED order back to COMPLETED; it can
  close again when the rest is received or settled. On a CLOSED order a settlement is possible only from a
  RETURNED_GOODS source batch: a STANDARD batch has nothing receivable there.
- **DEC-146 (a), APPROVED 2026-12-23 08:14 UTC (REV-0981, REV-0991).** These goods were never delivered. What ends as scrap
  there, at once or after rework, counts in `short_qty`, and the order closes only with a reason (`REQUIRED`). Units still in
  rework count as possible. `attainable` of the source batch does not change. Goods of a CUSTOMER_RETURN or STORE_BLOCKED
  source do not count, nor a wrong receipt of such a batch: they had been received before. Making the lost pieces again was not
  part of the question: a replacement stays refused (`RETURN_BATCH_NOT_ALLOWED`). **Open:** an order that closed while such
  units were still in rework stays CLOSED if they are scrapped later; the figure is right, but nobody was asked for a reason.
- One disposition id of Quality may name several reversed receipts; there is no limit to one.
- **Good part.** It is received again by a second receipt with a new release record (`qc_release_id`) of Quality. That record
  must carry the `disposition_id` of the original RELEASED disposition and the original `qc_submission_id`, otherwise
  `apply_fg_receipt` answers `QC_RELEASE_UNKNOWN`. *Confirmed by PHASE_08 (thread message, 2026-12-23).* Settling first or receiving first
  gives the same final figures.
- **Grade wrong, count right** (`GRADE_ERROR`, agreed): the receipt is not reversed. The goods were received, so the return is a
  STORE_BLOCKED source with PHASE_08's disposition id.
- Locks: work order, source batch, then `(source_kind, source_id)`. The receipt row needs none: it belongs to one batch
  for ever, and receiving, reversing, settling and reversing the disposition all lock that batch first.

Example: finished 100, receipts 60 + 40, the 40 reversed: receivable 40. 5 settled for rework: 35. 25 received again: 10.
Then settling 11, receiving 11 and reversing the disposition are all refused.

**To confirm with PHASE_08 / 09.** (1) The name of the read service for the release record. (2) There is no way to take back
a wrongly opened returned-goods batch; until one is agreed it is corrected through QC (scrap or release). (3) Whether a
product hold placed after the release stops a receipt; Production does not check it.

**Warehouse (PHASE_06).** A return booked as remnant becomes a **new REMNANT lot** with a parent lot; genealogy follows
the parent, and a later issue of it is a new receipt here. UNLOTTED lots have no grade and no place and never serve a
graded line, so a batch of a graded order never contains one; if a receipt says otherwise it is DISPUTED.

## 16. Tests planned for 07.3 / 07.4

Property tests (random graph, multipliers other than 1, splits, merges, scrap, replacement, cancelling and reversal in
random order: all invariants after each step, good output never above plan, plan reachable after full replacement);
state tests (all units scrapped at the station; all scrapped by Quality; HOLD → scrap; replacement of a SCRAPPED batch;
order completion and closing); reversal of a disposition per outcome, twice, with other content, after receipt, after the
next operation, after rework started, after a later decision on held units, on a closed order; returned goods of both
kinds: partial calls up to the returned quantity and one above, repeated call after 24 h, scrap outcome, second
failure, order closed, no credit, STANDARD sums unchanged; settled units of a reversed receipt: the example of section
15, both orders of settling and receiving again (same final figures), a second release record of one disposition, two receipts of one release, a release taken back, two sessions; final gate missing, optional or followed by another gate;
start-blocker tests for every row of 8.1; finished-goods receipt twice, above the released quantity, and reversed;
calibration state for every order of PASS / FAIL and dates; concurrency (last unit, double tap, split during output,
disposition twice, receipt against disposition reversal in both orders, receipt against undo of packing); an operation
after the final gate with scrap there, with and without replacement; split and merge refusals per row of 7.3.1;
reversal per ledger kind (7.3.2); two replacement requests on one operation; permission tests per operation incl.
another line's record; offline replay cases of 7.5; trigger tests with direct SQL; migration up / down. Golden tests
need approved factory examples (F-9); none is faked.

## 17. At integration: what goes where

| Shared register | Content to copy |
|---|---|
| `docs/api/openapi-draft.yaml` | paths, tags, own components and `planned_phase07` of the part; drop `shared_components`; raise the version and `CONTRACT_VERSION`; delete the part and point the test at the shared file |
| `docs/discovery/CONFLICTS.md` | section 3, new global numbers for P07-C-01 … 30 |
| `docs/discovery/DATA_TABLE.md` | section 6 and P07-INV-01 … 19 |
| `docs/discovery/STATE_TRANSITIONS.md` | section 8 |
| `docs/discovery/MOCK_UI_BINDING.md` | section 10 |
| `docs/discovery/RISKS.md` | section 13, new global numbers |
| `docs/security/PERMISSION_MATRIX_DRAFT.md` | section 9, v7.0 APPROVED (DEC-112 (a)) |
| `docs/api/API_RUNTIME.md` | section 11: refusal reasons, pending and blocked lists |
| `docs/integration/EVENT_CATALOGUE.md` | section 12, when implemented |
| `CHANGELOG.md` | one entry for step 07.1 |
| `control/decisions/` | packet; the entries of the temporary register move to the log as DEC-112 … DEC-124 (N7-1 … N7-13) |

Tests that count planned paths of the shared contract will need the PHASE_07 paths added at that moment.

## 18. Out of scope, proposed to other owners

1. Warehouse: post a RETURN only against a production return request once 07.6 is live (P07-C-11).
2. Warehouse: reservation above the BOM requirement on an approved replacement (P07-C-12).
3. Planning: show one operation on several lines (P07-C-05).
4. ~~Identity: display account kind for the hall screen (DEC-121)~~ built with DEC-121 (9.1); station sign-in with card / PIN only if DEC-018 asks for it.
5. Toolroom: a readable record for shoe lasts and for tools required only by kind (P07-C-28).
6. Quality: a read "release id → disposition id" for the receipt service (section 15).
7. Engineering: check BOM multipliers and left / right nodes of the pilot packages (P07-C-02 … 04), and whether their routes
   pass the release check of 7.2.1; unclear operations without a part are the likely reason for a refusal (P07-R-02, P07-R-03).
8. Engineering: name on every operation its part, or the assembly once parts are joined, and give every cut part an operation.
   A statement "comes in ready made" on the BOM part would answer most questions of separate pieces at each release (7.2.1); no such
   field exists.
