# PHASE_08 / 08.1 — Discovery & Contract (QA / QC / NCR / CAPA)

Status: DRAFT for review (2026-12-22). **WORK-AHEAD: PHASE_08 has NOT formally started.** Its dependencies PHASE_06 and
PHASE_07 are not accepted (`handoff/03_PHASE_PLAN/PHASE_08.md` l.5; `control/PROJECT_STATUS.json` keeps the phase
NOT_STARTED). The employer asked for phases to be worked on in parallel; that is not a phase start and not a Gate
acceptance. Nothing here is a migration, model, engine, view, UI or an approved rule, and no data is read or changed.

Phase file: `PHASE_08.md` («کیفیت مواد و محصول، گرید و بازکاری»). Pages (`UI_PAGE_PHASE_MAP.csv` l.25, 26, 51): 24 (QA مواد,
shared with PHASE_06), 25 (QC نهایی), 50 (NCR و CAPA). **None of the three is signed off** (`docs/ui/MOCKUP_SIGNOFF.md` has no
row for them).

**Sources and machine.** Written on `cloud-vm`; `ALEEKHAN_PRIVATE_DIR` is **not set**. No private factory file was opened and
nothing here is derived from one. The repository contains no grade criterion, defect list, sampling table, tolerance or
severity threshold of the factory; the figures in the prototypes are display samples. **None is invented here.**

Precedence: `DECISION_AND_PRECEDENCE.md` (dated employer decision > CONFIRMED contract > observed behaviour > PROPOSED contract
> DRAFT design > experience). Every rule below is marked **DECIDED** (handoff contract, acceptance case or employer decision),
**PROPOSED** (this step) or **OPEN** (named decision).

Abbreviations: `P08` = PHASE_08.md; `ROLES` = `handoff/05_SECURITY/ROLE_PERMISSION_MATRIX_FA.md`; `SEC` =
`SECURITY_BASELINE_FA.md`; `STATE_EVENT`, `DOMAIN` = the files in `handoff/02_DOMAIN_CONTRACTS/`; `ARCH` =
`ARCHITECTURE_OVERVIEW_FA.md`; `21_28…`, `45_52…` = the two design-catalogue folders; `WH` = `backend/platform_core/warehouse/`.

**Revision 20 (2026-12-24, step 08.3e).** The hold page of PHASE_06 decides on no inspection any more: while one is open it refuses and names it (REV-1350). A material **without an approved standard** may be released after an inspection with a written result, with a reason of the quality
manager and the mark "without standard" (**DEC-156, PROVISIONAL (b) by DEC-068, not an employer decision**). A return keeps what was shipped under each release record, and no decision goes above it. 0804, 0805 and 0807 changed in place. Notes §31, §32, §34, §35, §39, §40.

**Revision 19 (2026-12-24, step 08.3d).** A critical defect makes a case (NCR) compulsory (DEC-153, employer card, 11:33 UTC, option (a)): no decision on the goods, a product inspection, a return, blocked goods or a
material lot, without an open case that it names. 0804, 0805 and 0807 changed in place. N7-13b answers only the certificate part of N8-7. Notes §38. The merge of PHASE_06 up to 0061 brings DEC-017, DEC-096, DEC-098, DEC-101 and DEC-106 as APPROVED.

**Revision 18 (2026-12-24, second engine review).** The hold of a critical defect comes back when a decision of the submission is reversed: only an inspection submitted after the last reversal ends it (REV-1340). A decision on blocked goods can be **ended** by
another person for the part that left the store before (REV-1341, INTERIM; 0804 and 0805 changed in place). Notes §26, §31 - §33.

**Revision 17 (2026-12-24, step 08.3c).** N8-4 = **DEC-151 APPROVED (a)**: no lot leaves the quarantine without a recorded inspection. Built as services with four tables of their own (migration **0807**, the last one of PHASE_08 now) and a guard in `release_quality_hold` of PHASE_06.
DEC-015 is APPROVED (a) since 2026-12-23 10:32 UTC. Interim rules, contract points and proposals: notes §34 - §37. Where a text below says otherwise, those notes count.

**Revision 16 (2026-12-24, rework 1330).** N8-2 = **DEC-149 is APPROVED** (employer message, 08:23 UTC) and **N8-4 is decided**, option (a) (employer card, 08:13 UTC, no DEC number yet; not built, the next slice).
The hold of a critical defect ends only by the decision of another person, never by a further inspection alone (REV-1330). A decision checks the version of everything that somebody else can still change (REV-1331).
Blocked goods are decided only as far as the store holds them (REV-1332). Rework and scrap after a wrong grade go to Production with source STORE_BLOCKED. Where a text below says otherwise, this note and the notes §26 - §33 count.

**Revision 15 (2026-12-24, rework 1320).** N8-5 = **DEC-150** (APPROVED, option a). Held pieces stop only themselves and an active product hold stops only its own release record; `quality_hold_state` answers ON_HOLD
for a batch only while a critical defect holds it (DEC-149). §4.1 is corrected. Production still refuses every start in a batch with held pieces by a rule of its own: notes §32.

**Revision 14 (2026-12-24, step 08.3b).** The product part has its engine as services inside the process and Quality is connected to Production; no operation is routed and nobody holds a right.
**N8-5 = DEC-150 is decided** (employer card, 04:36 UTC): production submits a counted quantity, QC divides it into good, rework, held and scrap, every reworked piece is inspected again. N8-2 = DEC-149 was a default of DEC-068 then; approved since (revision 16).
Where a text below still calls N8-5 or N8-2 open, this note and `PHASE_08_INTEGRATION_NOTES.md` §26 - §33 count.

**Revision 13 (2026-12-24, rework REV-1310 - REV-1314).** Production books our decision and its reversal in the same transaction (P08-INV-31), so Quality takes nothing back that Production has passed on. A return that was counted
stays decidable when its receipt is taken back later, and a shipment under a record with a permit is booked even when the order needs the permit no more (REV-1313).

**Revision 12 (2026-12-23, rework REV-1290 - REV-1300).** The database counts the pieces of a release record as one sum (P08-INV-29), and a record that later steps name is never withdrawn (P08-INV-23).
Choices marked **INTERIM** are cautious rules of this step. **They are not employer decisions** and may be relaxed: a count above the notice is refused; a grade needs a value for every characteristic and no value
outside its limits; a correction never raises the grade; the inspector of the goods does not lift their hold; the record of goods that a customer sent back is never withdrawn. 0060 is merged and `quality_manager` releases lot holds (REV-1286).

**Revision 11 (2026-12-23, step 08.2b).** The tables of the product part exist: migrations 0804 (17 tables), 0805 (rules), 0806 (rollback guard). They have no engine, no
operation and no connected port yet. §5 describes the design; where the built form differs, `PHASE_08_INTEGRATION_NOTES.md` §20 says so. The rule of DEC-145 is a database rule.
The lock order starts with the work order (P08-INV-27). Incoming (lot) inspection has its own order: hold, lot, inspection (08.3c).

**Revision 10 (2026-12-23, integration).** The branches of PHASE_06 (to 0059, later 0060) and PHASE_07 (0700 - 0703) are merged; the migrations are 0800 - 0803. N8-1 is DEC-143.
**N8-3 is decided** (DEC-145, employer card, 06:31 UTC): every product is inspected until a sampling table of the factory is registered and approved. The hold read uses the
public read of PHASE_06. **N8-6 is decided** (DEC-147, employer card, 10:32 UTC): a case closes only when at least one corrective action was done and the quality manager, who did not carry it out,
verifies its effect with evidence. Not part of the answer: number format (INTERIM), a waiting period before the check (none enforced), who verifies when the quality manager acted himself
(refused). Material grade and the later hold release move from `qa_inspector` to `quality_manager` (request of PHASE_06). The end that a person gave to a standard is kept when a scheduled successor is retired (REV-1260: `planned_effective_to`).

**Revision 9 (2026-12-23, permission matrix).** New: N8-1 decided (employer card, 06:06 UTC) and the matrix of the routed operations (§10), N8-3 asked, all findings of §4.2c
closed with PHASE_09 (read at **c005ba5**) and PHASE_07 (read at **2c492b5**): notice of PHASE_09, source_kind RECEIPT_REVERSED, origin GRADE_ERROR.

**Revision 8 (2026-12-23, with 08.4).** New: one factory standard per material (employer card, 04:32 UTC), the review of 08.3 (REV-1240, -1241, -1245:
P08-INV-12, §6.1, §6.2), the agreement with PHASE_09 on the permit row in the lock order and the booking of its use (§4.2), DEC-019 **Q6**
(employer card, 2026-12-23 04:34 UTC: two approvers and consent for a lower grade), and wrong entries that go the way of a return (employer card, 2026-12-23 04:33 UTC, §4.2c). PHASE_09 was read again at **eeca1c2**, PHASE_07 at **5267ec3**.

**Revision 7 (2026-12-23, with 08.2).** New: DEC-019 **Q3** (employer card, 2026-12-22 19:55 UTC: criteria per customer only), new production only
(employer, 19:54 UTC, PHASE_09 N9-7 b), REV-1208 and REV-1209 (one formula for a permit, "used up" is no state), `source_kind` / `source_id` of a
submission. PHASE_07 was read again at **ebb2820** and PHASE_09 at **c578b08**: every point of §4.4 is now in their texts.

**Revision 6 (2026-12-22, rework 1 after `REVIEW.md` REV-1201 … 1207, plus later answers).** Employer's answers: DEC-019 Q1 (16:46 UTC) and
**Q2 (17:30 UTC)**. Texts compared here: PHASE_07 branch commit **1e48a7d**, PHASE_09 **4c0d715**, PHASE_11 **b2d13ab**. "AGREED" is used only
where the pushed text of the other phase says it; otherwise "agreed in messages, not yet in their text". Everything stays subject to each phase's
own review.

Companions: `PHASE_08_DECISION_INPUTS.md` (DEC-019 in seven questions, N8-1 … N8-9), `PHASE_08_DECISION_PACKET_DRAFT.md` (Persian
text), `docs/api/planned/phase-08.yaml` (102 planned operations on 83 paths), contract test
`backend/platform_core/tests/test_api_contract_planned_phase08.py`.

## 1. Acceptance trace
| ID | Scenario → expected | Crit. | Where it lands |
|---|---|---|---|
| QC-01 (`GLOBAL_ACCEPTANCE_CASES.csv` l.29) | required vs actual grade → customer rule enforced | P0 | **DECIDED (DEC-019 Q1): same grade or higher ships freely, a lower grade only with a deviation permit** (products). One function, `getGradeAllowance`, answers it; grades and order are decided too (Q2: A+ > A > B > C); until they are approved in the system every answer is REFUSED |
| QC-02 (l.30) | QC Hold product → shipping blocked | P0 | release record state ON_HOLD, changed and read under the same row lock as pick / dispatch; possible after FG receipt; units not yet released are held in the submission (outcome HOLD) and have no release record |
| QC-03 (l.31) | NCR CAPA closure → no closure without verification | P1 | CLOSED only from VERIFIED, with evidence (§6.6); pinned in the schema and the contract test |
| WH-03 (l.22, PHASE_06) | Quality Hold lot → reservation or issue prohibited | P0 | exists: `WH/holds.py`, guards in migration 0052. PHASE_08 only calls the service |
| WIP-03 (l.27, PHASE_07) | rework credit duplicate → no SWU / quantity double count | P0 | every disposition is immutable and idempotent by its id; rework returns as `submission_no + 1`, origin REWORK (§4) |
| FG-01 (l.32, PHASE_09) | 3 of 10 then 7 of 10 → closed only after full delivery | P0 | release records carry integer quantities; partial shipment and closing are PHASE_09 |
| FG-02 (l.33, PHASE_09) | repeated ERP dispatch message | P0 | permit use is keyed by shipment line, so a repeated message never uses a permit twice |
| 21_28 QA 24 (`QA_TESTS.md` l.34–38) | held lot leaves allocatable; grade A not automatic for A+; new standard not retroactive; empty / error / denied / offline / stale | DRAFT | §5 P08-INV-02, -04; UI states in 08.5 |
| 21_28 QA 25 (l.40–44) | QC batch reconciles with the QuantityLedger; lower grade never shipped without concession; every rework returns to QC | DRAFT | P08-INV-06, -07, -09 |
| 45_52 QA 50 (l.44–51) | no closure without Effectiveness Pass; deviation limited to serial / quantity / revision / time; grades separate; calibrated instrument | DRAFT | P08-INV-01, -10, -12, -14 |
| `ACCEPTANCE_TESTS_FA.md` l.19, 25 | grade A lot not issued to an A+ serial without a deviation; grades separate | spec | material part PHASE_06 (DEC-096); permit effect on lots N8-8 |
| TC13 / TC16 (`07_TEST_ACCEPTANCE_FA.md` l.29, 36) | QC Hold blocks start; reworked output counted once | spec | events for Planning (§7); PHASE_07 ledger |

Gate (`PHASE_08.md` l.36): lot hold never passed; customer grade ≠ actual grade; inspection and CAPA with evidence; tests by
supervisor / QA / QC / warehouse / sales. Trace in §13.

## 2. Scope per entity
Tables are logical names; 08.2 fixes the DDL.

| Entity → table | Owner | Scope | Decided | Proposed | Open |
|---|---|---|---|---|---|
| **Grade code** → `quality_grade` | QA | code, name and (product only) rank | **product: A+ > A > B > C, DECIDED (DEC-019 Q2, employer card 2026-12-22 17:30 UTC)**; material: a separate list | entered, then approved by a second person; unknown or unranked = refuse; material has no rank | content of the material list (rest of Q2) |
| **QualitySpec + version** → `quality_spec`, `quality_spec_revision`, `…_characteristic`, `…_grade_criterion` | QA | product: standard of **one customer**; material: one standard of the factory, no customer (**DECIDED**, employer card, 2026-12-23 04:32 UTC, §5.1); characteristics Target / Lower / Upper / UOM; grade criteria as factory text | **per customer only, no general or family standard, no fallback (DEC-019 Q3, employer card 2026-12-22 19:55 UTC)**; versioned (P08 l.15); measurement needs Target / Lower / Upper / UOM (`app.js` l.45) | draft → review → approved, immutable; source document linked; **optional narrowing by product type inside one customer's standard (§5.1)** | the criteria of each customer (factory); which revision applies **Q5** |
| **SamplePlan** → `quality_sample_plan`, `…_revision`, `…_rule` | QA | full inspection or a factory table (quantity range → sample size, accept / reject numbers) | sample size and limits must come from the valid standard (page 24 alert) | versioned, second-person approval | all numbers **N8-3** |
| **Inspection, incoming** → `quality_lot_inspection` (0807) | QA | one material lot; measurements, defects, evidence, decision through the PHASE_06 service | QA holds, only QA releases (STATE_EVENT l.26) | one open inspection per lot | compulsory for every material (DEC-151) |
| **Inspection, product** → `quality_inspection` kind PRODUCT | QC | one QC submission of a batch | QC gives the product grade; planner cannot override (STATE_EVENT l.27) | inspector proposes, second person decides | hand-over **N8-5** |
| **Measurement** → `quality_measurement` | QA / QC | append-only value per characteristic and sample, instrument reference | typed, with UOM (45_52 `DATA_MODEL.md` l.93) | judgement derived from the pinned revision; correction = superseding row | register: PHASE_07 (its N7-13); effect of a missing calibration **N8-7** |
| **Defect master** → `quality_defect` | QA | code, name, severity class | classes Critical / Major / Minor (`app.js` l.44) | second-person approval; nothing seeded | list and meaning of classes **N8-2** |
| **Defect record** → `quality_inspection_defect`, `quality_defect_report` | QA / QC; operator and supervisor report | defect found in an inspection; raw shop-floor report | operator "C defect report", supervisor "C QA request" (ROLES l.12–13) | a report changes no quantity | — |
| **RequiredGrade** → snapshot columns of the inspection | Commercial (value), Quality (copy) | copy of the order's text when the inspection starts | Q1 compares it for products; the order field is still free text (DEC-058 Q7, `DECISION_LOG.md` l.201) | exact text ↔ grade code, otherwise NOT_MAPPED = refuse | header or line **DEC-019 Q4** |
| **ActualGrade** → `quality_grade_result` | QC | quantity per grade of a submission | separate from RequiredGrade (DOMAIN l.16) | PROPOSED → FINAL by another person; refused without an approved standard of the customer | — |
| **Disposition** → `quality_disposition`, `…_line` | QC | RELEASED / REWORK / SCRAP / HOLD quantities, each line for UNDECIDED or HELD units | same or higher free, lower only with permit (Q1); rework loop (P08 l.15) | one per inspection, several per submission; immutable; a line of a lower grade names its permit | **N8-5** |
| **QC release record** → `quality_release_record` | QC | work batch, serial, **one** actual grade, integer quantity, unit, the permit it relies on, released by / at; state ACTIVE / ON_HOLD / WITHDRAWN | needed by PHASE_09 (its C9-9, C9-10, INV-09-04) | one per RELEASED line at the **final** gate; immutable; correction = withdrawal + new record; names the return if it comes from one | §4.4 |
| **Return re-inspection** → `quality_return_reinspection`, `quality_return_disposition`, `…_part` | QC | goods that came back, one request per PHASE_09 return | DOMAIN l.17; agreed with PHASE_09 | RELEASED / REWORK / SCRAP parts = counted quantity; no customer name or contact | whether returns are inspected at all: PHASE_09 N9-5 |
| **Hold, material** → `warehouse_quality_hold` (exists) | QA decides, PHASE_06 stores | — | PHASE_06 | PHASE_08 reads it and calls the service; no second hold table | — |
| **Hold, product** → `quality_product_hold` | QC | one release record, also after FG receipt | QC-02 | always allowed to apply; applier ≠ releaser; one active hold per record | who lifts it **N8-1 / N8-5** |
| **NCR** → `quality_ncr`, `…_defect`, `…_evidence`, `…_transition` | QA | case on a lot, serial, batch or submission | six states, closure needs evidence (STATE_EVENT l.9) | guards of §6.6 | when compulsory, who closes **N8-6** |
| **CAPA + effectiveness** → `quality_capa_action`, `quality_capa_check` | QA; any unit may own an action | corrective / preventive action, evidence, check | no closure without a passed check (45_52 `QA_TESTS.md` l.45) | checker ≠ owner | is an action compulsory **N8-6** |
| **Blocked-goods disposition** (post-receipt) → `quality_blocked_goods_disposition` | QC | REWORK or SCRAP quantity of goods in the FG store under an ON_HOLD release | agreed with PHASE_09 (INV-09-12) | needs an active hold; moves no stock; limit for PHASE_09 | **N8-5** |
| **DeviationPermit** → `quality_deviation_permit`, `…_approval`, `…_use` | QA | serial + quantity + revision + time window | needed for a lower grade (Q1); the limits (45_52 `QA_TESTS.md` l.46) | reserved by the release that names it, **used** at dispatch inside that reservation, given back only when the return of a wrong entry is decided (§4.2b; P08-C-35) | approvers of a lower grade: **DECIDED (DEC-019 Q6)**, quality and commercial manager, two people, with consent; longest window open; other kinds **N8-8** |

Not in PHASE_08: stock, reservations (06); batches, ledgers, rework / scrap execution, instrument register (07); packing, receipt,
dispatch, returns (09); cost of poor quality (10); AI (11).

## 3. Conflicts
RESOLVED cites a rule; PROPOSED is a technical proposal; OPEN names its decision; NOTED has no business effect.

| ID | Conflict | Sources | Resolution |
|---|---|---|---|
| P08-C-01 | QA and QC are one row in ROLES, two owners in the catalogue and in STATE_EVENT | ROLES l.14; `21_28…/README_FA.md` pages 24 / 25; STATE_EVENT l.26–27 | OPEN → N8-1 (separate roles proposed) |
| P08-C-02 | Paths: `/qa/incoming-inspection/commands/…`, `/qc/final-inspection/…`, `/quality/inspections`, `/quality/ncr`; PHASE_06 already serves `/qa/material-holds` | `21_28…/API_CONTRACT.md` l.45–60; STATE_EVENT l.14 | PROPOSED: `/quality/…`, plural nouns and sub-actions (C-09); the PHASE_06 `/qa/…` paths stay |
| P08-C-03 | The standard has five names: QualitySpecVersion, QualitySpec, `qa.standard_revision`, QualityStandardRevision, CustomerQualityStandardRevision | DOMAIN l.16; P08 l.9; `21_28…/DATA_MODEL.md` l.59; 45_52 l.84; `app.js` l.8 | PROPOSED: `QualitySpec` + `QualitySpecRevision` |
| P08-C-04 | Required grade is one free text on the order **header**, but page 25 reads it per serial (`core.serial_quality`); lines have no grade | `commercial/models.py` l.144, l.249–263; `21_28…/DATA_MODEL.md` l.71 | OPEN → DEC-019 Q4 (needs a change in the accepted PHASE_02 if per line) |
| P08-C-05 | Lot grade is limited to 32 characters in the PHASE_06 API but 64 in its table and in the order. A required grade of 33–64 characters can never be matched exactly | `api/phase06/bodies.py` l.161; `WH/models.py` l.45; DEC-058 | Finding passed on to PHASE_06 (align to 64). Not changed here |
| P08-C-06 | Material grade is a foreign key in the mock and free text in PHASE_06 | `21_28…/DATA_MODEL.md` l.62; `WH/holds.py` | PROPOSED: Quality approves codes; the text sent to `set_lot_grade` is that code |
| P08-C-07 | "Approve lot" of page 24 is one click; PHASE_06 needs release permission, MFA, another person than the applier, the gate DEC-015 (APPROVED since 2026-12-23), and the grant was WITHHELD from every role until matrix 8.0 | `WH/holds.py` header; migration 0054 l.24–30 | RESOLVED: the PHASE_06 rules win. Matrix 8.0 gives it to the quality manager alone |
| P08-C-08 | Page 24 "reject lot" vs the known PHASE_06 limit: a lot with suspended reservations cannot be rejected | `WH/holds.py` "Known 06.2 schema limit" | NOTED: 409 `RESERVATION_SUSPENDED` is passed on and shown; the fix belongs to PHASE_06 |
| P08-C-09 | "Lower than required never without concession" presumes an order between grades | `21_28…/QA_TESTS.md` l.42; DEC-019 Q1 | RESOLVED for products by Q1 (employer, 2026-12-22 16:46 UTC). The order is DECIDED by Q2 (17:30 UTC): A+ > A > B > C. Material: separate list, content OPEN |
| P08-C-10 | Cards «عالی / استاندارد / قابل بررسی / دارای محدودیت» and «عیب بحرانی: صفر مجاز (نمونه)» look like rules | page 24 / 25 previews | RESOLVED: DRAFT samples, not rules (`DECISION_AND_PRECEDENCE.md` last line; `21_28…/README_FA.md`) |
| P08-C-11 | Sample sizes in the page 24 table; "Sampling/AQL" required on page 50; no table in the handoff | previews; `app.js` l.45 | decided, N8-3: all products until the own table of the factory is approved |
| P08-C-12 | NCR has six states; page 50 shows seven steps and other status words | STATE_EVENT l.9; `app.js` l.43, l.45 | PROPOSED: the six states are stored; the seven steps are a display (§8.3) |
| P08-C-13 | Evidence (STATE_EVENT), verification (QC-03), effectiveness pass (page 50): one gate or three? | as cited | PROPOSED: effectiveness is per action; VERIFIED = all actions effective; CLOSED = VERIFIED + evidence |
| P08-C-14 | The handoff does not say that verifier and action owner are different people | STATE_EVENT l.9; ROLES l.21 (general split of duty) | DECIDED (N8-6): different person |
| P08-C-15 | NCR needs `serial_or_batch`, yet page 24 opens an NCR on a material lot | 45_52 `DATA_MODEL.md` l.89; `21_28…/API_CONTRACT.md` l.51 | PROPOSED: typed subject, exactly one reference |
| P08-C-16 | NCR `required_grade` is mandatory in the mock; an order may have none | 45_52 `DATA_MODEL.md` l.90 | PROPOSED: nullable snapshot |
| P08-C-17 | `ProductionBatch` has one state after QC, but a batch can be split; SCRAP is missing | STATE_EVENT l.8 | Hand-over with quantities (§4), N8-5; the batch state is derived by PHASE_07 |
| P08-C-18 | Scrap comes from `qa.scrap_event` in the mock; DOMAIN gives Scrap and Rework to Production | `21_28…/DATA_MODEL.md` l.50; DOMAIN l.15 | RESOLVED: PHASE_07 owns the records; Quality decides quantities |
| P08-C-19 | Shoes are counted in pairs; single shoes are not half a pair | `01_FAMILY_ROUTES_FA.md` l.60; `10_SCENARIO_EXAMPLES_FA.md` l.21; DEC-058 | RESOLVED: unit = order unit, integer |
| P08-C-20 | Calibration has no clear owner: page 51 is mapped to PHASE_05 / PHASE_07; PHASE_07 does not list it in its data scope; PHASE_05 gives records to PHASE_07 and validity to PHASE_08. No instrument table exists | `UI_PAGE_PHASE_MAP.csv` l.52; `PHASE_07.md` l.9; `PHASE_05_DISCOVERY.md` l.97, 117, 256–258; `maintenance/__init__.py` | RESOLVED between the threads: PHASE_07 owns the register and `calibration_state` (page 51) and asks the employer as its N7-13. PHASE_08 only reads it when a measurement is recorded |
| P08-C-21 | Expired instrument: "Warning/Block" vs "not valid for QC" | `app.js` l.49; 45_52 `QA_TESTS.md` l.56 | OPEN → N8-7 |
| P08-C-22 | Permit approvals: DEC-019 speaks of the customer; page 50 of QA / Engineering / Planning | register l.20; `app.js` l.46 | RESOLVED for a lower grade by DEC-019 Q6 (employer card, 2026-12-23 04:34 UTC): quality manager and commercial manager, two different people, with the customer's written consent. Other kinds OPEN → N8-8 |
| P08-C-23 | "Deviation is not a substitute approval", yet "material substitution" is the first option in the list | `app.js` l.46 | OPEN → N8-8 |
| P08-C-24 | Quality spec is an immutable part of the release package (DOMAIN l.30); the package has a `QUALITY_SPEC` item that may only be NOT_AVAILABLE | migration 0030 (item check); `docs/db/ERD.md` l.513 | PROPOSED: pin the revision on the inspection now; opening the package item is a later change with DEC-019 Q5 |
| P08-C-25 | "Approve packaging" is a QC command; packing has no phase entity | `21_28…/API_CONTRACT.md` l.59 | PROPOSED: = quantity RELEASED; packing and receipt are PHASE_09 |
| P08-C-26 | In-process gates: OPC operations have a `quality_gate` flag, page 25 covers final QC only | `engineering/opc_models.py` l.196 | The PHASE_07 submission names the gate (`batch_operation_id`), so submissions of intermediate gates reach Quality too. They get a disposition but no grade and no release record (P08-C-36) |
| P08-C-27 | Material: a lower-grade lot "with deviation" vs DEC-096 (a) without deviation; product rule Q1 allows a higher grade, DEC-096 (a) does not | `ACCEPTANCE_TESTS_FA.md` l.19; `DEC-094_PHASE06_PACKET.md` l.77–82 | RESOLVED: Q1 covers products only, lots stay with DEC-096. Permit effect on lots OPEN → N8-8 |
| P08-C-28 | `QualityHoldApplied`, `QCGradeAssigned` vs dotted event names | STATE_EVENT l.19 | PROPOSED: §7 |
| P08-C-29 | Page 47 shows quality rules ("strict inspection for A+") | `app.js` l.32 | RESOLVED: sample rows of another page, not rules |
| P08-C-30 | `21_28…/assets/app.js` is missing, so pages 24 / 25 do not render | folder listing | NOTED: the contact sheets are the only target (as pages 13–20) |
| P08-C-31 | ERD names the hold end state SCRAPPED; the code has LOT_REJECTED | `docs/db/ERD.md` l.728; openapi `QualityHoldStatus` | Finding passed on to PHASE_06 (documentation) |
| P08-C-32 | Customer returns are not in the PHASE_08 text, but PHASE_09 expects a new QC decision for them | DOMAIN l.17; `PHASE_09_DISCOVERY.md` §4, INV-09-10, §7.2 | the result, the return mark and `closeReturn` are AGREED (INV-09-10, §7.2). The **request** is AGREED too (§4 at c578b08). §4.2 request and result; a RELEASED part creates a new release record that names the return |
| P08-C-33 | One disposition for all undecided units (our revision 2) vs lines that name UNDECIDED or HELD units (PHASE_07) | `PHASE_07_DISCOVERY.md` §15 point 2 | RESOLVED, PHASE_07 form accepted: partial decisions are possible, the rest stays UNDECIDED; held units are decided explicitly; HOLD with source HELD is refused |
| P08-C-34 | A correction changes the grade only. What happens to a wrong **quantity**? | §5; `PHASE_07` N7-6; `PHASE_09` `fg_receipt_discrepancy` | By moment. **Before a decision:** PHASE_07 reverses the submission entry and submits again; the open inspection is cancelled. **Too few released:** the extra units were never submitted; they come as a new submission. **Too many released, found at FG receipt:** the record stays; PHASE_09 receives only the counted pieces and settles the rest as a discrepancy. **Spoiled in packing after release:** the units stay unreceived, PHASE_09 settles them as SPOILED_AFTER_RELEASE (AGREED, INV-09-13); the release quantity does not change. **Released units that should be rework or scrap, or a wrong split:** the whole disposition is reversed and decided again while the net received quantity is zero and no return of a wrong receipt names it (AGREED, PHASE_07 §15; second part ours, §4.2c); in the FG store: hold and blocked-goods disposition; shipped: customer return. A release record is never edited |
| P08-C-35 | A permit limits a quantity, so its use must be booked when goods leave; one shipment line may draw on several release records, and a departure may be reversed and repeated | `PHASE_09_DISCOVERY.md` INV-09-11, `dispatch_seq` | **AGREED** (PHASE_09 INV-09-11, INV-09-04, at eeca1c2). Picking only checks; dispatch books per permit, release record and shipment line; not covered = refused. A dispatch is never reversed (employer card, 2026-12-23 04:33 UTC): a wrong one comes back as a return, and its counted quantity is given back when that return is decided. Other returns give nothing back. What is left of a permit: §4.2b |
| P08-C-36 | An OPC may have several quality gates. RELEASED at an intermediate gate feeds the next operation; as a release record it would let the FG warehouse receive half-made goods | `PHASE_07_DISCOVERY.md` §15 point 1 | **AGREED** (PHASE_07 §15 no. 5). `is_final_gate` is a required boolean on the submission, fixed when the work order is released; only true creates a release record |
| P08-C-37 | Withdrawal after a partial dispatch; goods in the store under a held record | `PHASE_09_DISCOVERY.md` §4, INV-09-12 | **AGREED** (PHASE_09 §4, INV-09-12). Withdrawal is refused; the rest goes ON_HOLD, shipped goods come back as a return. Held goods leave the store only on a blocked-goods disposition |
| P08-C-38 | A correction after FG receipt creates a new record, but the stock stays under the old one, so the same goods could be received twice | INV-09-02 | **CHANGED** by the employer card, 2026-12-23 04:33 UTC: a wrong receipt goes through return, quarantine and QC. Withdrawal and correction only while the **net received quantity is zero and neither a notice nor a return of a wrong receipt names the record**. After a receipt the grade is given anew by the re-inspection. The old route (reverse the receipt, correct, receive again) is gone. AGREED, §4.2c |
| P08-C-39 | A calibration record may have result FAIL, but `calibration_state` was only VALID / EXPIRED / NEVER_CALIBRATED | `phase-07.yaml` `CalibrationRecord` | **AGREED** (PHASE_07 l.44, `phase-07.yaml` enum). PHASE_07 adds FAILED. PHASE_08 accepts only VALID (effect: N8-7) |
| P08-C-40 | Goods in the FG store that need rework were never a customer return, but the PHASE_07 entry was keyed by `return_id` | §4.1; INV-09-12 | **CLOSED**, in their text since ebb2820 (REV-1211): `open_returned_goods_rework` takes a source kind CUSTOMER_RETURN or STORE_BLOCKED. `decideBlockedGoods` accepts REWORK |
| P08-C-41 | "Valid permits of the serial" would let a permit for grade B ship grade C, or an appearance permit ship a lower grade | our revision 4, REV-1201; QC-01; 45_52 `QA_TESTS.md` l.46 | RESOLVED: one match rule, §4.2a. Whether a permit may also cover the grades between is part of DEC-019 Q6; default no |
| P08-C-42 | After a failed action, or an approved one that became impossible, a case could never be closed | our revision 4, REV-1202; STATE_EVENT l.9 | PROPOSED (N8-6): §6.6, §6.7 |

## 4. Boundaries and the hand-over with PHASE_07
| Other phase | It owns | PHASE_08 does |
|---|---|---|
| PHASE_06 | lots, `warehouse_quality_hold`, `apply_quality_hold` / `release_quality_hold` / `set_lot_grade`, lot grade text | calls these services in one transaction (`engine/uow.py`: nested use joins the outer transaction); never writes a `warehouse_*` table |
| PHASE_07 | work order, batch, bundle, quantity ledger, scrap, rework execution, machine maintenance, instrument register (P08-C-20) | decides quantities; never posts a ledger entry |
| PHASE_09 | FG receipt, pick, dispatch, shipped quantity | gives the release record and one grade function; PHASE_09 **must** use both inside its own transaction |

**4.1 PHASE_07 (AGREED, its §15 at ebb2820).**
- In: `production_work_batch` (work_batch_id, serial_id, opc_revision_id); `production_qc_submission` (qc_submission_id, work_batch_id,
  batch_operation_id, is_final_gate **required boolean**, submission_no **per quality gate**, submitted_qty integer, uom_code PIECE | PAIR, ledger_entry_id, origin FIRST | REWORK,
  parent_submission_id, **source_kind ORDER | CUSTOMER_RETURN | STORE_BLOCKED | RECEIPT_REVERSED, source_id** null for ORDER; the same on every submission of a batch, 2c492b5). Event `production.qc_submission.submitted` (ProductionQcSubmitted).
- Out: `production.services.qc.apply_quality_disposition(caller, *, qc_submission_id, disposition_id, lines, idempotency_key, request_id=None)`,
  `lines = [{outcome, source, qty, defect_code}]`. Idempotent by `disposition_id`; other content is refused. Event `quality.disposition.recorded`
  (QualityDispositionRecorded), for information only.
- `source` UNDECIDED: at most the undecided quantity. `source` HELD: at most the held quantity. HOLD with source HELD is refused. HOLD is not final.
  Always: undecided + released + rework + scrap + held = submitted.
- REWORK opens a PHASE_07 rework order; its return is a new submission, number + 1 at that gate, origin REWORK, with the parent.
- Taking back: `production.services.qc.reverse_quality_disposition(caller, *, disposition_id, reversal_id, reason, idempotency_key,
  request_id=None)` is the only way; `reverseProductionEntry` refuses QC entries. Whole disposition only; the new decision gets a new id. Their text
  refuses it when goods are received and not reversed; when the next operation, **packing included**, used the units; when rework started; when a
  replacement names the scrap; when held units were decided later or the batch was split or merged; when the work order is CLOSED. So a release
  cannot be reversed while later packing is recorded. Quality calls it in `reverseQcDisposition` and withdraws the release records.
- "Received" means the **net** received quantity (their table, ebb2820: "fully reversed receipts do not count"). PHASE_09 books each receipt and
  its reversal through a PHASE_07 service in one transaction (AGREED by PHASE_09, INV-09-13 `apply_fg_receipt`, `reverse_fg_receipt`; the same in the
  PHASE_07 text) under the batch lock, and `reverse_quality_disposition` checks under the same lock.
- Link asked by PHASE_07 ("to confirm" no. 2): every release record names its `disposition_id`; a **correction keeps it**. In their text
  (ebb2820: Production reads and stores it).
- Returned or blocked goods: `production.services.qc.open_returned_goods_rework(caller, *, source_kind CUSTOMER_RETURN | STORE_BLOCKED |
  RECEIPT_REVERSED, source_id, serial_id, source_work_batch_id, outcome REWORK | SCRAP, returned_qty, qty, idempotency_key, source_receipt_id=None, request_id=None)`
  (in their text, 2c492b5). A separate batch linked to the source, outside the work-order quantity, without output or SWU
  credit. The first call fixes `returned_qty`.
  - CUSTOMER_RETURN: `source_id` = return id, `returned_qty` = counted quantity; called in `decideReturnDisposition`, once per source batch and
    outcome. Goods returned a second time name the return batch as source; our original release record gives it.
  - STORE_BLOCKED: `source_id` = our blocked-goods disposition id, `returned_qty` = its quantity; called for REWORK and SCRAP after PHASE_09 posted
    the goods out, once per posting, `qty` = posted quantity.
  - RECEIPT_REVERSED (AGREED by all three threads, 2026-12-23): `source_id` = our return disposition id, `source_receipt_id` = the receipt that was taken back (only for this
    kind); called in `decideReturnDisposition`. The original RELEASED disposition stays in force; units settled this way count with the net received quantity.
- After rework of a customer return: **submission 1, origin REWORK, no parent, `source_kind` CUSTOMER_RETURN, `source_id` = return id, `is_final_gate` true.** The release record made from it has
  origin QC_DISPOSITION and does **not** carry the return mark, so PHASE_09 can receive it.
  Goods of kind STORE_BLOCKED or RECEIPT_REVERSED come back the same way with our disposition id as `source_id`.
- A return batch opened by mistake cannot be taken back; it is settled only through QC (scrap, or release after inspection). In their text as
  "until one is agreed"; confirmed in messages as the rule.
- Instruments: PHASE_07 owns the register and `calibration_state` VALID | EXPIRED | NEVER_CALIBRATED | FAILED; Quality reads it (P08-C-20, -39).
- **Read for PHASE_07 (its P07-C-29 and §18 no. 6, before every start; in their text, ebb2820):**
  `quality.services.holds.quality_hold_state(caller, *, work_batch_id=None, material_lot_id=None) -> CLEAR | ON_HOLD | UNKNOWN`, exactly one id.
  Lot part: delegates to the quality status that PHASE_06 keeps with `warehouse_quality_hold`. Batch part (ours): ON_HOLD while a critical
  defect holds the batch (DEC-149). Held units and an ACTIVE product hold stop only themselves (DEC-150, revision 15). UNKNOWN blocks like ON_HOLD. No HTTP operation; it returns no
  reason text.

**4.2 PHASE_09. Lock protocol, shared by 07, 08 and 09: work batch → QC release record → deviation permit → stock balance** (P08-INV-27; PHASE_09: AGREED,
INV-09-13; PHASE_07: ebb2820, §15, which locks the work order before its batches). The audit-chain lock, which every unit of work takes first, stays before all of them.
- A command takes only the locks it needs, never backwards, several rows of one kind in ascending id.
- Hold, lift, withdrawal, correction, pick and dispatch lock the row of `quality_release_record` (`FOR UPDATE`). Whoever comes second sees the new
  state.
- Quality commands that call PHASE_07 (`decideQcDisposition`, `reverseQcDisposition`, `decideReturnDisposition`, opening the rework of blocked goods)
  take the batch **before** any release record; Quality never locks a stock balance.
- Dispatch takes its order line and document line before the release record (INV-09-05) and no batch. Our permit row is locked after the release
  record and before the balance: **AGREED with PHASE_09 (2026-12-23, passed on by the orchestrator)**.
- **Booking of permit use (AGREED with PHASE_09, same message; the ledger table and its rules exist since 0804 / 0805, the booking function does not).** PHASE_09 calls our
  booking function once per shipment, with all its lines. The function locks the permits in ascending id. It never locks an order line, a sales
  document line or a stock balance.

One quality function answers "is this grade allowed for this serial, and for what quantity" (operation `getGradeAllowance`; service form for the
transaction; PHASE_09 asks it for a release record, whose serial and grade are fixed):
1. serial without a mapped required grade, or a grade that is unknown, unapproved or unranked → REFUSED (same as PHASE_09 N9-4);
2. actual rank same or higher → ALLOWED_SAME_OR_HIGHER, up to the ACTIVE released quantity;
3. lower → ALLOWED_BY_PERMIT, up to the smaller of the ACTIVE released quantity and the open quantity of the permits that **match** (§4.2a); without
   one → REFUSED.

PHASE_09 limits the answer further by its own undispatched stock.

**4.2a Permit match rule (P08-INV-12; the same for release, pick and dispatch; `permit_match_rule` in the contract).** A permit covers a lower grade
only if **all** of this holds at that moment:
- kind = GRADE_DIFFERENCE and state = APPROVED;
- now is inside its window (from ≤ now < to, server time);
- same serial and same unit;
- its accepted grade **is** the actual grade; a grade between it and the required grade is not covered (not part of the Q6 answer, default no);
- its required grade **is** the grade the order requires now, mapped as in §2 RequiredGrade;
- each revision it names is the one in force: quality-standard revision = the one pinned by the inspection, technical package = that of the serial;
- the quantity fits §4.2b.
A missing fact refuses. A permit of another kind never changes the grade answer.

**4.2b What is left of a permit (P08-INV-20; `permit_quantity_rule` in the contract; settles REV-1208 and REV-1209).**
- **One formula: remaining = permitted quantity − Σ (quantity − given back) of the release records that name the permit and are not WITHDRAWN.**
- Release: the remaining quantity covers the whole new release, read under the lock of the permit row.
- Dispatch: the whole match rule of §4.2a again, with the grade that the order requires now (REV-1293), and quantity **inside the reservation of its release record**: Σ USE of the record + new quantity ≤ quantity of
  that record − blocked goods − returns of a wrong receipt or grade − part closed for receipt (REV-1292). When the grade needs no permit any more, because the order asks for less by now, only the quantity is checked and
  the shipment is still booked (REV-1313). The remaining quantity does not change, so goods are never subtracted twice. Example (synthetic): permit 20, release 10, dispatch 10,
  release 10 more: allowed, remaining 0.
- **Given back** (employer card, 2026-12-23 04:33 UTC; agreed with PHASE_09): only by **our decision** on a return of origin DISPATCH_ENTRY_ERROR or
  RECEIPT_ENTRY_ERROR (GRADE_ERROR the same, PROPOSED), per original release record, for the **counted** quantity, whatever the outcome (RELEASED, REWORK, SCRAP). These goods did not
  really leave. Pieces that were not found give nothing back. It is booked in every state of the permit. Example (synthetic): permit 10, release 10,
  dispatch 10 by mistake, 7 counted: 7 given back, new release of 7 fits, remaining 0.
- A return of refused goods or after acceptance gives nothing back: its new release needs room of its own.
- Withdrawal, correction or reversal of a release gives the room back. It is possible only while no return, use or blocked-goods decision names the record (P08-INV-23).
- **"Used up" is remaining = 0 and no stored state.** There is no EXHAUSTED; the permit stays APPROVED until it expires or is revoked.
- **Which permit: the user names it.** Every release of a grade lower than required carries `deviation_permit_id`, chosen by the person who releases
  among the permits that fit, also when only one fits; the system never fills it in. One release record names one permit; a quantity over two
  permits needs two lines and two records. The name is immutable; pick and dispatch use this permit only. Not named = `DEVIATION_PERMIT_NOT_NAMED`.

Permits (**AGREED**, INV-09-11), all in the PHASE_09 transaction: `quality.services.permits.check_coverage` when picking, `book_use` at dispatch.
Not covered = refused. There is no `give_back` call and no `reverseDispatch` any more: Quality writes the GIVE_BACK rows itself in `decideReturnDisposition`.

Goods in store under a held release (**AGREED**, INV-09-12; `issueBlockedStock` names our id as `qc_disposition_id`): they leave only on our blocked-goods disposition (id, release id, REWORK | SCRAP,
quantity), readable under lock. The release stays ON_HOLD meanwhile. PHASE_09 posts out never above that quantity and emits
`fg.stock.issued_blocked` with our disposition id (INV-09-12); then we call `open_returned_goods_rework` (§4.1). Reworked goods return under a new
release; the old one gets no room back.

Withdrawal and correction (**AGREED**, PHASE_09 §4): only while the net received quantity is zero, read under the release lock, and never once a notice or a
returned part, permit use or blocked-goods decision names the record (§4.2c, P08-INV-23). A record that names a customer
return has no receipt to reverse: once `closeReturn` posted it, only hold and blocked-goods disposition remain.

Return re-inspection (**result AGREED**, INV-09-10 and §7.2; request AGREED, §4 at c578b08):
- Notice (**AGREED** 2026-12-23): in the transaction that takes goods back PHASE_09 tells us the return id, the receipt id if there is one, the release record ids and the
  received quantity. From then on we refuse withdrawal, correction and reversal, until the request is decided or a count of 0 ends the notice.
- Request, in the transaction of the count; none for a count of 0 (**AGREED**): service `quality.services.returns.request_reinspection`, idempotent on the return id; other content under the same id is refused.
  Fields: return id, **exactly one of** shipment line id, receipt id (RECEIPT_ENTRY_ERROR) and wrongly graded release record id (GRADE_ERROR); the last two with one original record; serial,
  original release record id(s), counted quantity, unit, origin REFUSED | AFTER_ACCEPTANCE | DISPATCH_ENTRY_ERROR | RECEIPT_ENTRY_ERROR | GRADE_ERROR, reason, received at. No customer name or contact.
- Result per part: RELEASED, REWORK or SCRAP; the parts sum to the counted quantity. Each part names one original record, which gives its work
  batch. PHASE_09 reads the result in `closeReturn`. Event `quality.return_reinspection.decided`.
- RELEASED: new release record with one grade that names the return id. `postFgReceipt` never receives it, except the good part of a wrong receipt (§4.2c no. 4); a correction
  keeps the mark.
- REWORK: the goods come back later as a normal new release without that mark.
- A lower grade needs permit coverage again. The earlier use is given back only for wrong entries (§4.2b, INV-09-11).

**4.2c Wrong entries are not reversed (employer card, 2026-12-23 04:33 UTC, PHASE_09 card; PHASE_09 N9-6 b, its DEC-129).** A dispatch or receipt entered by
mistake goes through return, quarantine and QC. All nine findings are closed: agreed on 2026-12-23, passed on by the orchestrator (PHASE_09 c005ba5,
PHASE_07 2c492b5).

| No. | Finding | Resolution |
|---|---|---|
| 1 | "Permit quantity returns when the return is settled": the new release of a lower grade needs the room earlier than `closeReturn` | CLOSED: it returns with our QC decision, first the GIVE_BACK, then the new release, in one transaction |
| 2 | After a wrong receipt is taken back, the net received quantity of the old release is 0, so its units could be decided twice | RESOLVED: refused from the notice on (no. 3, P08-INV-23) |
| 3 | Between `reverse_fg_receipt` and the re-inspection request Quality knew of no return | CLOSED: the notice of PHASE_09 comes in the transaction that takes the goods back (§4.2) |
| 4 | The new release of the good part has neither submission nor disposition, which `apply_fg_receipt` asks for | CLOSED: the good part is received with the original `qc_submission_id` and the original RELEASED `disposition_id`; the new release record carries the latter |
| 5 | Rework and scrap after a wrong receipt exceeded the net received quantity | CLOSED: `open_returned_goods_rework` with source_kind RECEIPT_REVERSED (§4.1). The original disposition and release record stay in force for the goods received rightly |
| 6 | A disposition reversed later would free its units although a part has a new release | covered by no. 2 and by PHASE_07: refused below the received and settled quantity |
| 7 | A wrong **grade** found after a correct receipt | CLOSED: origin GRADE_ERROR (below) |
| 8 | Wrong receipt, fewer pieces counted: release records of the batch together exceed the submission | no conflict: INV-09-02 subtracts the part that was not there, §4.2b what was given back; a sum over release records must subtract it too |
| 9 | Return with a count of 0 | CLOSED: no request; the count ends the notice |

**GRADE_ERROR (AGREED with PHASE_09, INV-09-14).** The count is right and the grade is wrong. The receipt is **not** taken back. We put the release record ON_HOLD; the goods still in
store move to quarantine and are inspected again; the good part returns to the store under a new release record. The old record stays for the pieces that were shipped.
**Still open:** (a) whether PHASE_07 wants its own source_kind for the rework of these goods; its text uses STORE_BLOCKED with our disposition id. (b) Pieces of that release that
were not received yet: the hold blocks their receipt; `closed_for_receipt_quantity` releases them under a corrected grade (integration notes §20).

**4.3 PHASE_06 (confirmed by that thread).** `warehouse_quality_hold` may be referenced by a foreign key; it changes only by addition. PHASE_08
supplies a pure function `eligible(lot_facts, line_requirement) -> refusal | None`; PHASE_06 wires it behind its DEC-096 gate. Today the same
decision is in `WH/pure.py` l.203 `lot_refusal` (exact text). The function must give the same result for the exact rule and takes no product rank.

**4.4 State of the open points.**
| No. | With | Point | State |
|---|---|---|---|
| 1 | PHASE_07 | taking back released units; rework or scrap of customer returns | AGREED, §15 (ebb2820), with `open_returned_goods_rework`, `returned_qty`, `source_kind` / `source_id` and our `disposition_id` link |
| 2 | PHASE_09 | permit use booked at dispatch; given back with our decision on the return of a wrong entry | AGREED, INV-09-11 |
| 3 | PHASE_07 | `is_final_gate` | AGREED, §15 no. 5 |
| 4 | PHASE_09 | withdrawal after partial dispatch; way out for blocked goods | AGREED, §4 and INV-09-12, with the event `fg.stock.issued_blocked` |
| 5 | PHASE_09 | correction after receipt | CHANGED: no correction, re-inspection instead; AGREED (§4.2c); open: source_kind of a GRADE_ERROR (PHASE_07) and its pieces not received yet (PHASE_09) |
| 6 | PHASE_07 | `calibration_state` FAILED | AGREED, l.44 and contract |
| — | PHASE_09 | re-inspection request of a return | AGREED, §4 at c578b08 |
| — | 07, 09 | lock order batch → release → balance | AGREED (PHASE_09 INV-09-13; PHASE_07 ebb2820, §15, with the work order before the batch) |
| — | PHASE_09 | permit row between release and balance; use booked once per shipment with all lines, permits in id order | AGREED (2026-12-23, passed on by the orchestrator), §4.2 |
| — | PHASE_09 | spoiled in packing after release: SPOILED_AFTER_RELEASE, release unchanged | AGREED, INV-09-13 |
| — | PHASE_07 | rework of goods from the FG store (P08-C-40) | CLOSED, in their text (ebb2820) |
| — | PHASE_09 | opening stock | CLOSED: new production only (below) |
| — | PHASE_07 | name of our hold read | in their text (ebb2820) |

All of it stays subject to each phase's own review and to the N7, N8-5 and N9 decisions.

**Opening stock: CLOSED.** The employer decided (card, 2026-12-22 19:54 UTC, PHASE_09 N9-7 b, its C9-16): the system starts with new production only.
**No release without a work batch**: `work_batch_id` is never null and no operation releases older goods; they are shipped outside the system.

## 5. Data table and invariants (for 08.2)
All tables: UUID key, audit columns, `row_version` (except append-only), audit row and outbox event in the same transaction,
quantities of products as positive integers with PIECE / PAIR, other values `numeric`, no float. FK = PROTECT.

| Table | Key columns | Constraints and indexes | Migration (temporary name) |
|---|---|---|---|
| `quality_grade` | code, name_fa, applies_to, rank NULL, status, approved_by | UNIQUE(applies_to, code); partial UNIQUE(rank) for APPROVED PRODUCT; CHECK MATERIAL ⇒ rank NULL; rank frozen after approval (trigger); approved_by ≠ created_by | `phase08_quality_core` |
| `quality_spec` | code, subject, **customer FK: compulsory for PRODUCT, NULL for MATERIAL (DECIDED, §5.1)**, product_class FK NULL (PRODUCT only), material FK (MATERIAL only) | UNIQUE(code); UNIQUE(customer, product_class) with NULL as a value; UNIQUE(material); CHECK customer and references fit the subject; product_class is a product type (trigger); §5.1 | core |
| `quality_spec_revision` | spec FK, revision_no, status, sample_plan_revision FK NULL, source document FK | effective_from / effective_to; UNIQUE(spec, revision_no); periods in force of one spec never overlap (EXCLUDE, §6.1); one level per customer in a period (trigger, §5.1); decided_by ≠ author, submitter or any editor; immutable after DRAFT (trigger) | core |
| `quality_spec_characteristic`, `…_grade_criterion` | revision FK, no, target / lower / upper / uom; grade FK, text | UNIQUE(revision, no); CHECK lower ≤ target ≤ upper where present; UOM when a limit exists | core |
| `quality_sample_plan`, `…_revision`, `…_rule` | quantity range, sample size, accept / reject | UNIQUE(plan, revision_no); no overlapping range (exclusion); as revision above | core |
| `quality_defect` | code, severity, status | UNIQUE(code); severity frozen after approval (trigger) | core |
| `quality_defect_report` | serial FK, text, status, ncr FK NULL | CHECK LINKED ⇔ ncr | core (batch FK later) |
| `quality_ncr` | ncr_no, state, subject_kind, lot / serial FK, severity, root cause, verified_by, closed_by | UNIQUE(ncr_no); exactly one subject; CHECK CLOSED ⇒ verified_by, closed_by, closed_at; CLOSED terminal and transition trigger | core (FKs to hold, batch, submission: later) |
| `quality_ncr_evidence` | ncr FK, stage, document_revision FK | UNIQUE(ncr, stage, document); append-only | core |
| `quality_ncr_transition` | ncr FK, from, to, actor, at | append-only; legal pairs only | core |
| `quality_capa_action`, `quality_capa_check` | ncr FK, kind, owner, state; result, checked_by | UNIQUE(ncr, action_no); supersedes FK NULL: same case, target NOT_EFFECTIVE, partial UNIQUE(supersedes) WHERE not CANCELLED; CHECK CANCELLED ⇔ cancelled_by, at and reason; an APPROVED action is cancelled by neither owner nor planner (trigger); checked_by ≠ owner (trigger); checks append-only | core |
| `quality_deviation_permit`, `…_approval`, `…_use` | serial FK, kind, required_grade FK NULL, accepted_grade FK NULL, quantity, unit, valid_from / to, spec_revision FK NULL, technical_package FK NULL; capacity; quantity | CHECK quantity > 0, from < to; **CHECK kind = GRADE_DIFFERENCE ⇔ required and accepted grade both set (else both null)**; CHECK the two grades differ; **CHECK spec_revision or technical_package set**; accepted rank lower than required (engine, trigger); UNIQUE(permit, capacity); approver ≠ requester; **GRADE_DIFFERENCE is APPROVED only with consent and with QA and COMMERCIAL approvals of two people (trigger, DEC-019 Q6)**; no EXHAUSTED state; Σ use per release record ≤ its quantity − given back from wrong receipts (trigger, with the use rows) | core (use rows later: USE, UNIQUE(permit, release_record, shipment_line), written from PHASE_09; GIVE_BACK with return id, UNIQUE(release_record, return), written by our return decision) |
| `quality_inspection` | kind, lot FK NULL, warehouse_quality_hold FK NULL, submission FK NULL, return re-inspection FK NULL, spec / sample revision FK, required-grade snapshot, status | kind ⇔ subject reference; one open per lot, submission and return (partial UNIQUE); decided_by ≠ inspected_by | `phase08_incoming_inspection` (needs 0051); submission FK later |
| `quality_measurement`, `quality_inspection_defect` | inspection FK, value, judgement, instrument ref, copied calibration state | append-only; one successor per row | incoming |
| `quality_release_record` | work_batch, serial, inspection, disposition_line FK NULL, replaces FK NULL, customer_return_id NULL, **deviation_permit FK NULL**, origin, grade FK, quantity integer, unit, released_by / at, state, withdrawn_by / at / reason | work_batch NOT NULL (no opening stock); CHECK quantity > 0; Σ not withdrawn per permit ≤ permit quantity (trigger under the permit row lock, §4.2b); final gate only (`is_final_gate`); customer_return_id set for CUSTOMER_RETURN, null for QC_DISPOSITION, inherited by CORRECTION; disposition FK, kept by CORRECTION, null for returns, except the good part after a wrong receipt (original disposition); grade APPROVED PRODUCT; all but state and withdrawal fields immutable (trigger); legal state pairs; WITHDRAWN terminal; UNIQUE(disposition_line) for origin QC_DISPOSITION; index (serial, grade, state) | `phase08_product_quality` (needs PHASE_07) |
| `quality_product_hold` | release_record FK, status, reason, applied / released by | partial UNIQUE(release_record) WHERE ACTIVE; released_by ≠ applied_by; record ON_HOLD ⇔ an ACTIVE hold exists (deferred trigger) | product quality |
| `quality_grade_result`, `quality_disposition`, `…_line` | submission ref, sequence_no, grade FK, kind, source, quantity | UNIQUE(inspection); UNIQUE(submission, sequence_no); append-only; reversal in `quality_disposition_reversal`, UNIQUE(disposition); CHECK not (HOLD and HELD); Σ per source ≤ undecided / held (also refused by the PHASE_07 service) | product quality |
| `quality_blocked_goods_disposition` | release_record FK, product_hold FK, kind, quantity, issued_quantity, state (OPEN, ISSUED, ENDED), reason, decided_by / at, ended_by / at, end_reason | CHECK quantity > 0, 0 ≤ issued ≤ quantity, ISSUED ⇔ equal; ENDED ⇔ the three end columns, issued < quantity, ended_by ≠ decided_by, then only the issued pieces count (REV-1341); hold ACTIVE and of the same record; Σ quantity ≤ record quantity (trigger under the release lock); kind and quantity immutable | `phase08_return_reinspection` |
| `quality_return_reinspection`, `quality_return_disposition`, `…_part` | return_id, shipment line id, receipt id or graded release record FK (CHECK exactly one, by origin); before the count: notice (return id, receipt id NULL, release records, received quantity, ended_at NULL); serial, original records, counted quantity, unit, origin, reason, received_at, state; outcome, quantity, original record FK, grade FK NULL | UNIQUE(return_id); UNIQUE(return) on the disposition; request content immutable; original records have the same serial and unit; grade ⇔ RELEASED; deferred trigger Σ parts = counted; append-only | `phase08_return_reinspection` (needs PHASE_07 and PHASE_09) |

### 5.1 The standard belongs to one customer
**DECIDED (DEC-019 Q3, employer card 2026-12-22 19:55 UTC): criteria are defined per customer only.** It replaces the provisional default of 19:31 UTC
(family with optional customer).
- No general and no family standard exists, so nothing can be a fallback. A customer without an APPROVED standard: grading refuses (`NO_APPROVED_SPEC`).
- **PROPOSAL, ours:** a customer's standard may be divided by product type. A customer has APPROVED revisions either on the standard for all his
  products or on standards per product type, never on both (`SPEC_LEVEL_CONFLICT`). So at most one fits a product, and a missing one for a type refuses.
  Changing from one level to the other without a gap: order of steps in §6.1.
- **DECIDED (employer card, 2026-12-23 04:32 UTC): one standard of the factory per material, the same for all customers.** A received lot belongs to no customer,
  so an incoming inspection uses the one standard of its material.

Further temporary names: `phase08_db_guards`, `phase08_permission_matrix`. Numbers are assigned at integration, because PHASE_07 also
adds migrations.

Invariants:
- **P08-INV-01** (DECIDED) RequiredGrade and ActualGrade are different records; no Quality operation writes the required grade.
- **P08-INV-02** (DECIDED) An approved revision is immutable and never applies backwards: an inspection keeps the revision it pinned.
- **P08-INV-03** (DECIDED) Only the PHASE_06 service changes a lot's quality status; PHASE_08 has no other way.
- **P08-INV-04** (DECIDED, DEC-019 Q1, products) Same or higher rank is allowed; lower only by a matching permit (P08-INV-12); unknown, unapproved, unranked or
  unmapped = refuse. No rank is derived from a name. Material lots follow DEC-096.
- **P08-INV-05** (PROPOSED) One open inspection per lot, QC submission and return; each decided product inspection has exactly one disposition.
- **P08-INV-06** (PROPOSED, both threads) Always undecided + released + rework + scrap + held = submitted, integers in one unit. A line never decides
  more than its source holds.
- **P08-INV-07** (DECIDED: rework returns to QC; PROPOSED: form) A REWORK quantity is releasable only through a submission with origin REWORK.
- **P08-INV-08** (DECIDED, QC-02) Only the quantity of ACTIVE release records can be shipped. ON_HOLD, WITHDRAWN and undecided units never.
- **P08-INV-09** (PROPOSED) Submitted quantity equals the PHASE_07 ledger entry it names; a difference is refused, not corrected here.
- **P08-INV-10** (DECIDED) CLOSED ⇒ evidence ≥ 1 and a verification.
- **P08-INV-11** (first part DECIDED: DEC-143, DEC-147; REV-1281) Who verifies, closes or checks an effect has not worked on the case, whatever roles he holds; (PROPOSED) decider ≠ inspector; releaser ≠ applier; who edited a draft inspection counts as its inspector (`content_editors`), and
  (INTERIM, REV-1296) who inspected the goods does not lift their hold. The grade part follows
  "maker-checker … grade" (SEC l.7), which is DECIDED.
- **P08-INV-12** (limits DECIDED; exact form PROPOSED) A permit covers a grade only by the match rule of §4.2a: kind GRADE_DIFFERENCE, APPROVED, inside
  its window, same serial and unit, accepted grade = actual grade, required grade = required grade of the order, named revision in force. The same
  rule at release, pick and dispatch. The quantity follows P08-INV-20; concurrent releases are serialised by the permit row lock.
  A permit is written only for a standard that can cover it: of the product type of the serial or of all types, and with a period that overlaps the
  window of the permit (REV-1240; engine and database).
- **P08-INV-13** (DECIDED) Evidence is a CLEAN document revision (SEC-03, DEC-053); otherwise `FILE_NOT_RELEASED`.
- **P08-INV-14** (PROPOSED; effect OPEN N8-7) A measurement never claims a valid calibration that was not checked (`NOT_VERIFIED`).
- **P08-INV-15** (DECIDED) Every command: one transaction, idempotency key, audit, outbox; a replay returns the stored answer.
- **P08-INV-16** (DECIDED) No price, cost, salary or contact field; event payloads carry ids and codes only.
- **P08-INV-17** (PROPOSED) A release record has one grade and one integer quantity and never changes; Σ replacements = withdrawn quantity.
  A record withdrawn alone may be corrected later, whole (REV-1299). (INTERIM) A correction never gives a higher grade: that needs a new inspection.
- **P08-INV-18** (PROPOSED) Each RELEASED line of a final gate, and each RELEASED part of a return, creates exactly one record of the same quantity.
  Besides that only a correction creates one.
- **P08-INV-19** (PROPOSED) Every change or shipping use of a record holds its row lock; hold and dispatch can never both succeed on a stale state.
- **P08-INV-20** (PROPOSED) Per permit: Σ (quantity − given back) of the non-withdrawn release records that name it ≤ its quantity (a returned piece
  counts again, except after a wrong entry). Per record: P08-INV-29.
- **P08-INV-21** (PROPOSED by both threads) One return has one request and at most one disposition; its parts sum to the counted quantity; a record
  from a return names it for ever, also after a correction, and is never received as new production.
- **P08-INV-22** (PROPOSED by both threads) A release record comes only from a submission with `is_final_gate` = true, or from a customer return.
- **P08-INV-23** (PROPOSED by both threads; stricter since REV-1290) A record is withdrawn or corrected, and its disposition reversed, only while its net received quantity is
  zero, no open notice of PHASE_09 names it, and no returned part, permit use or blocked-goods decision ever named it (§4.2, §4.2c). (INTERIM) A record of goods that a customer sent back is never withdrawn, because its
  goods are in the store and PHASE_09 cannot show that yet: hold and blocked-goods decision remain.
- **P08-INV-24** (PROPOSED by both threads) A disposition is reversed at most once and only as a whole; the PHASE_07 reversal and the withdrawal of
  all its release records happen in one transaction.
- **P08-INV-25** (PROPOSED by both threads) Goods in store under a held release leave only on a blocked-goods disposition; the hold is not lifted
  while one is OPEN.
- **P08-INV-26** (N8-6 decided: a corrective action worked; the chain rule is our method) A case is VERIFIED only when every action is EFFECTIVE, CANCELLED or superseded by an EFFECTIVE one (directly or
  through a chain), and at least one **corrective** action is EFFECTIVE. A plan is approved only with a corrective action that can still work. A failed action and its check stay visible.
- **P08-INV-28** (DECIDED, DEC-145; database rule since 0805) Without an approved sampling table that the standard names, the inspected quantity equals every open piece:
  the submitted ones at the first inspection, the undecided and held ones later, the counted ones of a return. A decision covers at most the pieces that were open when its inspection was submitted (`open_quantity`, REV-1294).
- **P08-INV-29** (REV-1291, -1292; `phase08_record_balance`) Per release record, read under its row lock: blocked goods + returned for a wrong grade + max(shipped under the permit, sent back by the customer) + returned after a
  wrong receipt + closed for receipt ≤ quantity. A return brings back at most what is received and not gone yet (as far as the database sees receipts), under a permit at most what was shipped, and (INTERIM) never more
  than its notice says. All returns of one shipment line together bring back at most what left on it, per record and in sum (REV-1360). One receipt is corrected by one return. An undecided return keeps its room. What Production may still receive is `phase08_receivable`.
- **P08-INV-31** (REV-1310) A QC decision is booked by Production in its own transaction, with the same pieces per outcome and source; its reversal together with Production's reversal of the same decision under
  the same id. Both are checked at commit. Production refuses its part once rework started, the pieces went on, were packed or received, or their scrap was replaced.
- **P08-INV-30** (INTERIM, REV-1297) A FINAL grade needs at least one value for every characteristic of the pinned standard, and no value outside its limits that was not replaced. How many values a characteristic needs, and whether a
  found defect stops a grade, is not decided. Way out: scrap or rework the bad pieces, hold the others, inspect again.
- **P08-INV-27** (PROPOSED, state of agreement §4.4) Locks are taken in the order work order → work batch → QC release record → deviation permit → stock balance, never backwards;
  several rows of one kind in ascending id, all orders before the first batch (REV-1298).

## 6. State machines
### 6.1 Spec and sampling revision — PROPOSED
`DRAFT → IN_REVIEW → APPROVED → SUPERSEDED | RETIRED`; `IN_REVIEW → REJECTED` (a new revision follows). Same pattern as
`TechnicalPackage` (STATE_EVENT l.5).
- **No gap (standards).** In force = APPROVED and effective_from ≤ now < effective_to (null = open). A revision approved with a later start ends the one
  before it at that start; until then the old one stays APPROVED and in force. A start now ends it at once (SUPERSEDED). Retiring a revision that has not
  started gives the one before it its old end back. A revision whose period is over is written SUPERSEDED by the next approval; reads use the period only.
- **From one level to the other without a gap (REV-1245).** A customer moves from one standard for all products to one per product type (or back) so:
  1. prepare and submit the new standards; 2. `retireQualitySpecRevision` of the old one with a later `effective_to`: it stays APPROVED and in force
  until then; 3. approve the new ones with the same time as `effective_from`. Without `effective_to` a retirement works at once, and the customer has
  no standard until another is approved. The same holds when a new standard is not approved by the planned end: grading then refuses (`NO_APPROVED_SPEC`).
- **Second person (all of §6.1, §6.2, permit, action plan).** Nobody decides content he wrote, edited or submitted. The database records the editors of the
  record and of its rows (`content_editors`) and refuses the decision (REV-1220).
### 6.2 Grade code, defect code — PROPOSED
`PROPOSED → APPROVED → RETIRED`.
RETIRED is final, so a grade is retired only when nothing depends on it (REV-1241; engine and database): the decided product grades A+, A, B, C never
(`GRADE_IS_DECIDED`, a change needs a new employer decision), and no grade that an approved standard uses, in force now or later (`GRADE_IN_USE`).
### 6.3 Inspection — PROPOSED
`DRAFT → SUBMITTED → DECIDED`; `DRAFT | SUBMITTED → CANCELLED` (reason). INCOMING decision: RELEASE / KEEP_ON_HOLD / REJECT_LOT.
### 6.4 Batch result
`QC_PENDING → QC_RELEASED / REWORK / HOLD` (STATE_EVENT l.8) stays in PHASE_07 and follows the disposition.
### 6.5 QC release record and its hold — PROPOSED
Record: `ACTIVE → ON_HOLD → ACTIVE`; `ACTIVE | ON_HOLD → WITHDRAWN` (terminal). Hold: `ACTIVE → RELEASED | RECORD_WITHDRAWN`. A hold may be applied at
any time, also after FG receipt; it does not bring back goods that were already dispatched. Held units of a submission are **not** in this
machine: a later disposition moves them.
Withdrawal and correction: P08-INV-23 (P08-C-37, -38, §4.2c). A reversed disposition withdraws its records.
Blocked-goods disposition: `OPEN → ISSUED`. If fewer goods are found than decided, it cannot be closed yet; to settle in 08.3 with PHASE_09.
### 6.5a Return re-inspection — PROPOSED (agreement per §4.4)
`REQUESTED → IN_INSPECTION → DECIDED`; a cancelled inspection returns it to REQUESTED. DECIDED is terminal and matches `REINSPECTED` of the
PHASE_09 return. A return can be cancelled there only before the goods arrive, so no request exists yet. Before it: the notice (§4.2), ended by our decision or by a count of 0.
### 6.6 NCR — states DECIDED (STATE_EVENT l.9), guards as marked
| Step | Guard | Status |
|---|---|---|
| → OPEN | one subject, severity, description | PROPOSED |
| OPEN → CONTAINED | containment note; an active hold, or a reason why none is needed | PROPOSED; compulsory hold for CRITICAL = N8-2 |
| CONTAINED → INVESTIGATED | root cause text | PROPOSED |
| INVESTIGATED → ACTION_APPROVED | ≥ 1 planned action; at least one corrective; approver is not the author or an owner | corrective action DECIDED (N8-6); approver PROPOSED |
| ACTION_APPROVED → INVESTIGATED | a new action is planned because one is NOT_EFFECTIVE or was cancelled after approval; same transaction; the new plan needs a new approval; actions already approved keep running | PROPOSED, N8-6 |
| ACTION_APPROVED → VERIFIED | P08-INV-26; evidence; verifier did not work on the case (opened, contained, analysed or edited it, owns or carried out an action); the same rule for the effect check and for CLOSED (REV-1281) | effectiveness and **different person DECIDED** (N8-6); superseding PROPOSED |
| VERIFIED → CLOSED | evidence ≥ 1; no linked hold still ACTIVE | evidence DECIDED; hold check PROPOSED |
CLOSED is terminal. A recurrence is a new case. A case opened by mistake has no exit in the handoff; not part of the N8-6 answer.
### 6.7 CAPA action — PROPOSED
`PLANNED → APPROVED → DONE → EFFECTIVE | NOT_EFFECTIVE`; `PLANNED → CANCELLED`; `APPROVED → CANCELLED` (cannot be done any more: reason, and a second
person who is neither owner nor planner). NOT_EFFECTIVE is final and is answered by a new action that names it (`supersedes_action_id`); if that
one fails too, the next answers it. A cancelled answer frees the place for another. Our method; the N8-6 answer does not name it.
Path that must work (08.3 test): action 1 NOT_EFFECTIVE → case INVESTIGATED → action 2 supersedes 1 → approve → EFFECTIVE → VERIFIED → CLOSED.
### 6.8 Deviation permit — PROPOSED
`DRAFT → SUBMITTED → APPROVED → EXPIRED | REVOKED`; `SUBMITTED → REJECTED`. Expiry is evaluated at use time, not only by a job. "Used up" is no state:
it is derived from the remaining quantity (§4.2b), so a permit is usable again as soon as room comes back (REV-1208).

## 7. Events
| Event (PROPOSED; ids and codes only) | Consumer |
|---|---|
| `quality.spec_revision.approved`, `quality.sample_plan_revision.approved`, `quality.defect.approved`, `quality.grade.approved` | — |
| `quality.inspection.started / submitted / decided / cancelled` | — |
| `quality.disposition.recorded` (= `QualityDispositionRecorded`, STATE_EVENT `QCGradeAssigned`) | PHASE_07 (information only), Planning signal |
| `quality.disposition.reversed`, `quality.blocked_goods_disposition.decided` | PHASE_07 / PHASE_09 (information only) |
| `quality.return_reinspection.decided` | PHASE_09 (information only; it reads the result) |
| `quality.release_record.created / held / hold_released / withdrawn` (`held` = `QualityHoldApplied` for products) | PHASE_09 (refresh only; the lock is binding), PHASE_07, Planning (removes nothing from `unverified_constraints` by itself) |
| `quality.ncr.opened / contained / investigated / action_approved / verified / closed`, `quality.capa_action.*` | tasks |
| `quality.deviation_permit.approved / used / revoked / expired` | — |
| consumed: `qa.material_hold.*`, `warehouse.receipt.posted` (06, exist in `engine/events.py`); `production.qc_submission.submitted`, `production.rework.completed` (07, proposed); `fg.stock.issued_blocked` (09, agreed); the return request of 09 is a service call, not an event | page 24 queue; page 25 queue |

## 8. UI binding
BOUND = operation exists in the planned contract. LATER = other phase. REJECTED = must not be built as shown. All sample numbers,
serials, suppliers and the customer name in the mocks are never shown. G-1 (centred tables and KPI cards) applies.

**Shell, all three pages:** search box → existing page-level search only; "داده نمایشی" pill REJECTED; bell / avatar / date → existing shell;
page strip "21 … 28" / "45 … 52" REJECTED (catalogue navigation); «منبع و مالک داده», «قواعد و کنترل‌ها» / «راهنمای صفحه» → static help;
«افزودن نمونه» REJECTED (demo row); «کنترل داده‌ها» REJECTED (server validates every write).

### 8.1 Page 24 — QA مواد
| Element | Binding | Status |
|---|---|---|
| Button «ثبت نتیجه بازرسی» | `startIncomingInspection` → `submitInspection` → `decideIncomingInspection` | BOUND; decision N8-4, needs 06 |
| KPI «Lot در انتظار بازرسی / Lot قرنطینه / قبول‌شده امروز» | `getQualitySummary` | BOUND |
| KPI «استاندارد فعال» | `getEffectiveQualitySpec` | BLOCKED DEC-019 Q5; per customer (Q3); «ثبت نشده» until then |
| Stepper ثبت رسید → نمونه‌برداری → بازرسی ورودی → تخصیص گرید → آزاد/Hold/رد | receipt from 06, inspection status, lot grade, disposition | BOUND |
| "Traceability" line, «مشاهده تاریخچه», recent events | `listQualityActivity` | BOUND |
| Panel «استاندارد بازرسی», grade cards | `listQualityGrades` (approved codes only, no quality adjectives) | BOUND, empty until the codes are approved |
| Rows customer / grade / revision / sampling / «صرفاً Lot تأییدشده» | `getQualitySpecRevision`; last row = PHASE_06 rule | BOUND |
| Table: Lot, ماده, وضعیت | `listInspections?kind=INCOMING` + PHASE_06 lot read | BOUND |
| Table: تأمین‌کننده | PHASE_06 receipt → supply order; empty when the receipt has none | BOUND, nullable |
| Table: گرید پیشنهادی, نمونه, نتیجه اولیه | lot grade text; `sample_size`; judgement of the rows | BOUND; grade DEC-096 |
| Search, status filter | query of `listInspections` | BOUND |
| Alerts | derived: held lots, inspections without an approved plan | BOUND |
| Rule list | static text | BOUND |
| Hold / release / reject without inspection | PHASE_06 operations stay as they are | BOUND (06) |
| Open NCR | `createNcr` (subject MATERIAL_LOT) | BOUND |

### 8.2 Page 25 — QC نهایی
| Element | Binding | Status |
|---|---|---|
| Button «ثبت نتیجه QC» | `startProductInspection` → `proposeActualGrades` → `submitInspection` → `decideQcDisposition` | needs 07; N8-5; the customer's approved criteria (Q3) |
| KPI «دریافت QC», «منتظر بازکاری», «مغایرت گرید» | `getQualitySummary` | needs 07; "unavailable" until then |
| KPI «گرید A+» | one card per approved grade code | A+, A, B, C are decided (Q2); shown once approved |
| Stepper دریافت بچ → بازرسی → طبقه‌بندی عیب → تخصیص گرید → بسته‌بندی/بازکاری | submission, inspection, defects, grades, disposition | needs 07 |
| Panel «درجه‌بندی محصول»: cards, required grade, standard, rework, actual grade | snapshot, spec revision, grade sheet | BOUND as page 24 |
| Row «عیب بحرانی: صفر مجاز (نمونه)» | from the approved sampling rule only | REJECTED as a fixed text (N8-3) |
| Table: بچ, سریال, نیاز مشتری, خروجی QC, وضعیت | `listSubmissionsForInspection` + inspection | needs 07 |
| Table columns A+ / A / B/C | columns per approved product grade | BOUND, codes decided (Q2) |
| Alert "A and B for an A+ order not shippable without a decision" | `getReleaseStatus` (matches Q1: lower needs a permit) | needs 07 |
| Hold, release record, withdrawal | no mock element exists; to be shown with the sign-off request | needs a design |
| Other alerts, events, rules, search, filter | as page 24 | BOUND |
| Commands RecordDefect, OpenNCR | `recordInspectionDefect`, `createNcr` | BOUND |
| RequestRework, ApprovePackaging | disposition REWORK / RELEASED | needs 07 (P08-C-25) |

### 8.3 Page 50 — NCR, CAPA, deviation
| Element | Binding | Status |
|---|---|---|
| Button «ایجاد پرونده NCR» | `createNcr` | BOUND |
| KPI open / critical / waiting for effectiveness / valid permits | `getQualitySummary` | BOUND |
| Table کد NCR, عیب, شدت, وضعیت, گرید سفارش | `listNcrs` | BOUND |
| Severity explanations | texts come from N8-2 | PENDING; the mock texts are not shown as rules |
| Steps NCR ثبت / Containment / علت ریشه‌ای / CAPA / اجرا / اثربخشی / بسته‌شدن | OPEN / CONTAINED / INVESTIGATED / ACTION_APPROVED / all actions DONE / VERIFIED / CLOSED | BOUND (display map) |
| Callout «استاندارد مشتری» | spec revision pinned on the case's inspection | BOUND, nullable |
| Control table (limits, calibration, re-QC, effectiveness) | static rules; calibration read from PHASE_07, effect N8-7 | BOUND |
| Form serial, quantity, kind; «درخواست مجوز» | `createDeviationPermit` + `submitDeviationPermit`; the form also needs revision, window and reason | BOUND; approval of a lower grade DEC-019 Q6 (decided), other kinds N8-8 |
| Warning text (scope, approvals) | static | BOUND |
| Case detail, CAPA list, evidence, close dialog | no mock exists | **needs a design and the employer's sign-off** before 08.5 |

## 9. Contract summary (`docs/api/planned/phase-08.yaml`, 0.7.0-planned)
102 operations on 83 paths (42 reads, 60 writes); 41 permissions, 16 with MFA; 135 new schemas; 86 refusal reasons under existing error codes. Tags:
standard 25, defect 9, inspection 21, release 15, NCR 17, deviation 9, overview 2.
- Blocked by DEC-019 (1), with the open question in `x-aleekhan-open-questions`: `getEffectiveQualitySpec` (Q5). Q6 is decided: `approveDeviationPermit` is
  open for a lower grade and waits for N8-8 for the other kinds.
- Q3 is decided, so no operation waits for it as a decision. `proposeActualGrades`, `decideQcDisposition`, `correctReleaseRecord` and
  `decideReturnDisposition` wait for **data**: the approved criteria of that customer (`x-aleekhan-needs-customer-standard`, 409 `NO_APPROVED_SPEC`).
  `approveQualitySpecRevision` is open, with the second person.
- Q2 is decided for products: `approveQualityGrade` is open for A+, A, B, C and closed only for the material list. The approval step stays.
- Q1 is decided: `getReleaseStatus` and `releaseProductHold` are no longer blocked by DEC-019. Operations that apply Q1 or Q2 name it in
  `x-aleekhan-decided-questions`.
- N8-3 is decided (DEC-145): `approveSamplePlanRevision` is open, with the second person. Without an approved table the inspected quantity is the submitted quantity.
- N8-6 is decided (DEC-147): plan approval, effect check, verification, closing and the cancelling of an approved action are open.
- N8-5 and N8-2 (DEC-149) are decided: `approveDefectCode` and the nine operations of the hand-over are open (`startProductInspection`, `decideQcDisposition`, `releaseProductHold`, `withdrawReleaseRecord`, `correctReleaseRecord`,
  `startReturnInspection`, `decideReturnDisposition`, `reverseQcDisposition`, `decideBlockedGoods`, `endBlockedGoodsDisposition`), in the engine, not yet as routes.
- Waiting for an answer: N8-8 `approveDeviationPermit` for other kinds. `applyProductHold` has no gate: stopping is always possible.
- `x-aleekhan-build-order`: INDEPENDENT 62, WAITS_PHASE_06 11 (the inspection table is created with
  the incoming inspection), WAITS_PHASE_07 17, WAITS_PHASE_09 8. 59 operations are independent **and** have no open rule gate.
- N8-1 is decided: the 62 routed operations have a holder (§10); the 13 permissions that only other operations use follow with their step.
- No path, operation id or own schema name collides with the drafts of PHASE_07 (1e48a7d), PHASE_09 (4c0d715) and
  PHASE_11 (b2d13ab). For that `listQcSubmissions` and `QcSubmission` were renamed here (PHASE_07 owns those names).
- Not offered: delete, NCR reopen or cancel, edit of a release record, any stock or ledger posting, creation of a re-inspection
  request (service call of PHASE_09 only).

Catalogue names: StartInspection → `startIncomingInspection` / `startProductInspection`; RecordMeasurement → `recordInspectionMeasurement`;
GradeLot, QuarantineLot → PHASE_06 `setLotGrade`, `applyQualityHold`; ApproveLot, RejectLot → `decideIncomingInspection`; ReceiveBatch →
`listSubmissionsForInspection` + start; GradeUnits → `proposeActualGrades`; SubmitCAPA → `createCapaAction`; ApproveDeviation → `approveDeviationPermit`;
VerifyCAPAEffectiveness → `recordCapaEffectiveness`; GetDeviationEffectivity → `getDeviationPermit`.

## 10. Permission matrix (N8-1 = DEC-143; version 8.0, extended by 8.1)
**Version 8.1 (0808, step 08.4b)** grants the permissions of inspection, decision, release and holds and the hand-over of blocked goods. Its cells and which of them are only proposals: `PHASE_08_INTEGRATION_NOTES.md` §42.

**DECIDED (employer card, 2026-12-23 06:06 UTC):** inspectors of materials and inspectors of products inspect, the quality manager decides, nobody decides on
his own inspection. Built for the **routed** operations: migration `0803_phase08_matrix_v80`, on top of the production matrix 7.0.
OA = owner_admin, QAI = `qa_inspector` (materials, exists since v6.0), QCI = `qc_inspector` (products, new), QM = `quality_manager` (new), CM =
commercial_manager, OP = operator_terminal. ● = granted, own = own records only.

| Permission `quality.…` | Flags | OA | QAI | QCI | QM | CM | OP |
|---|---|---|---|---|---|---|---|
| grade.read | | ● | ● | ● | ● | ● | |
| spec.read, sample_plan.read, defect.read, ncr.read | | ● | ● | ● | ● | | |
| grade.manage, spec.manage, sample_plan.manage | | | ● | | | | |
| defect.manage | | | ● | ● | | | |
| grade.approve, spec.approve, sample_plan.approve, defect.approve | MFA, BA, SoD | | | | ● | | |
| defect_report.read | | ● | ● | ● | ● | | own |
| defect_report.create | | | ● | ● | | | own |
| defect_report.triage | | | | | ● | | |
| ncr.create, ncr.manage, capa.manage | | | ● | ● | | | |
| capa.complete | | | own | own | | | |
| ncr.approve_action, ncr.verify, ncr.close, capa.verify_effectiveness | MFA, BA, SoD | | | | ● | | |
| deviation.read | | ● | | ● | ● | ● | |
| deviation.request | | | | ● | | | |
| deviation.approve | MFA, BA, SoD | | | | ● | ● | |
| deviation.revoke | MFA, BA, SoD | | | | ● | | |

**Files (REV-1280): no general document right.** `platform.document.read` / `.download` are not given to these roles. A file is read through its record:
`GET /quality/ncrs/{id}/files` and `/quality/deviation-permits/{id}/files`, each with `/{document_revision_id}/content`. Needed: the read permission of the record, a link
(attached evidence or consent, or a document that was registered with the record as its owner), CLEAN, at most S2. Every download is audited like one of the document service.
Any other file is 404. A person may attach a file that he uploaded himself, that he may read, or that was registered for this record.
QM also reads stock and material holds and sets the grade of a lot (`qa.material_grade.set`, taken from QAI).

**No role both prepares and decides.** One person may still get two roles; then the record rules stop him on his own work. A right opens no rule gate.
The owner reads and decides nothing (DEC-003). No user is assigned.

**Cells that neither the answer nor the handoff matrix settles; the narrower right was taken:**
| No. | Cell | Taken | Wider possibility |
|---|---|---|---|
| 1 | who drafts grades, standards and sampling plans | QAI only (owner of the standard per DOMAIN; one permission cannot separate product and material) | also QCI |
| 2 | may QM draft | no: he would have to find a second manager for the approval | yes |
| 3 | who triages a defect report | QM only (it can dismiss a report) | also the inspectors |
| 4 | reads of engineering, production, planning, management ("R QC grade", "R aggregate") | none now: these reads belong to operations that are not routed (`release_status.read`, `summary.read`) | reads of standards and cases |
| 5 | line supervisor ("C QA request") | none; the operator reports defects | create a defect report |
| 6 | commercial reads of standards; commercial officer requests a permit | none; CM reads grades and permits only | commercial drafts the permit, as he has the consent of the customer |
| 7 | QAI and permits | none (permits are for products) | read, request |
| 8 | engineering and planning approve other kinds of permit | none (N8-8 open) | in their own capacity |
| 9 | owner of a CAPA action outside quality | cannot complete it; an inspector must own it | `capa.complete` own for every business role |
| 10 | operator reads his own defect reports | own only | none at all |
| 11 | OA reads | all reads of the matrix, as in v6.0 | — |

**Later permissions, granted by 8.1 except `summary.read` (13):** inspection.read / .record, incoming_inspection.decide, actual_grade.propose, qc_disposition.decide / .reverse,
product_hold.read / .apply / .release, release_status.read, release_record.withdraw / .correct, summary.read. After the N8-1 answer
`incoming_inspection.decide` belongs to QM only (this text had proposed QAI too).

**Material (settled with PHASE_06, 2026-12-23):** `qa.material_grade.set` moved from `qa_inspector` to `quality_manager`; `qa.material_hold.release` belongs to `quality_manager` alone
(granted by matrix 8.0 since the merge of 0060, REV-1286). Whoever applied a hold does not release it. The inspector keeps reading and applying holds.

**Work batches:** `quality_manager` got `production.batch.read` (existing permission of matrix 7.0): `apply_quality_disposition` and `reverse_quality_disposition` of PHASE_07 refuse
a caller who may not read the batch. `qa_inspector` has it since 7.0. `qc_inspector` does **not** have it: no operation that exists needs it from him. Whether the product inspector may open
the batch, its history and the line board is a cell to decide with the inspection screens.

**Staffing risk:** with one quality manager, a case he worked on cannot be decided by him, and no substitute is named yet (still open from the N8-1 question).

## 11. Independent now / waits / blocked — decides what is built next
"Now" = can be built and tested with synthetic data on this branch without a decision. **Building is not the same as formally starting the
phase.** A decision blocks *use*, not building: gated operations are built closed (409), as in PHASE_06.

| Entity / operation | INDEPENDENT NOW | WAITS FOR 06 | WAITS FOR 07 | BLOCKED BY DECISION (use) |
|---|---|---|---|---|
| Permission seed | routed operations: built (§10) | with their operations | with their operations | none (N8-1 decided); 11 cells listed in §10 |
| Grade codes and rank | table, propose, retire, list; comparison function with synthetic ranks | — | — | product: none (Q2 decided); material list: rest of Q2 |
| QualitySpec + revision | tables, draft, submit, reject, retire, diff | — | — | approve: none (Q3 decided); grading waits for the customer's approved criteria; effective revision: Q5 |
| SamplePlan | tables, draft, submit, reject, approve | — | — | none (N8-3 decided); no table is shipped |
| Defect master | table, propose, edit, retire | — | — | approve: N8-2 |
| Defect report | create, list, triage (serial) | — | batch reference | — |
| Inspection core (measurement, defect rows, evidence, submit, cancel) | pure engine, judgement function | table and its 9 operations: migration needs the lot table (exists here, phase unaccepted) | submission reference | instrument register from 07; effect N8-7 |
| Incoming decision | adapter with a fake | real `release_quality_hold`: built (08.3c) | — | grade part DEC-096 |
| Product inspection, actual grade, disposition | pure balance check; tables and rules built (0804 / 0805) | — | ledger service, all operations | N8-5; needs the customer's approved criteria |
| QC release record, hold, withdrawal | pure state machine; tables and rules built (0804 / 0805) | — | locks in the engine, all operations | lift, withdraw, correct: N8-5; correct also needs the customer's approved criteria |
| Grade allowance, release status | pure rule of Q1 (decided) with synthetic ranks and permits | — | released quantities | none; answers REFUSED until the grades are approved in the system |
| Lot eligibility function `eligible(...)` | pure function with the exact rule, compared with `lot_refusal` | wiring by PHASE_06 | — | use: DEC-096 |
| NCR | full machine for LOT / SERIAL subjects | lot FK (exists here) | batch / submission subjects | none (N8-6 decided) |
| CAPA + effectiveness | all | — | — | none (N8-6 decided) |
| Deviation permit | draft, submit, reject, revoke, expiry, use arithmetic | — | coverage check at release; use at dispatch (PHASE_09) | approve: none for a lower grade (Q6 decided); other kinds and effect on lots N8-8 |
| Reversal of a disposition | — | — | ledger service `reverse_quality_disposition` | N8-5 |
| Blocked-goods disposition | pure limit rule; table and rules built (0804 / 0805) | — | operations; also **waits for 09** | N8-5 |
| Hold state for PHASE_07 (`quality_hold_state`) | — | lot status read | critical defect of a batch | DEC-149, decided |
| Return re-inspection | pure rule: parts = counted, mark inherited; tables and rules built (0804 / 0805) | — | operations; also **waits for 09** (return, shipment line) | decide: N8-5; PHASE_09 N9-5; needs the customer's approved criteria |
| Summary / activity | NCR, CAPA, permit figures | lot figures | QC figures | — |

Per step:
| Step | Independent part | Waits |
|---|---|---|
| 08.2 Database | `phase08_quality_core` + its guards (**recommended next**) | `phase08_incoming_inspection`: built as 0807; `phase08_product_quality`: built as 0804 - 0806; the rest of the permission matrix with its operations |
| 08.3 Engine | spec / sample / defect / NCR / CAPA / permit machines, Q1 rule, lot eligibility, closed gates, property tests | hold adapter (06), disposition and release record (07); golden tests need approved factory fixtures (criteria of a customer, N8-3) |
| 08.4 API | the 62 INDEPENDENT operations | 35 marked operations: 11 for 06, 17 for 07, 7 for 09 |
| 08.5 UI | page 50 after sign-off and a detail design | page 24 (06, sign-off); page 25 (07, sign-off) |
| 08.6 Integration | own events | 06 hold events, 07 hand-over, 09 consumer, returns, blocked goods |
| 08.7 Security & Ops | tests of the built part | full checklist at the end |
| 08.8 Report & Gate | — | formal start, 06 and 07 accepted, all P0 decided |

**Recommended order:** 08.2 core → 08.3 NCR / CAPA → 08.3 grade rule (Q1), permits, lot eligibility → 08.3 spec / sampling / defects → incoming
inspection → product quality.

## 12. Risks
| ID | Risk | L | I | Mitigation |
|---|---|---|---|---|
| P08-R-01 | A grade or rank other than the four decided ones is used, or a material order is assumed | L | H | codes with source in the contract and a test; approval by a second person; unknown = refuse |
| P08-R-02 | Factory standards and defect list never arrive, so QC cannot be used. Since Q3 this holds **per customer**: every active customer needs approved criteria, or his products cannot be released | H | H | ask early (packet items 3, 4, 5, 6); list the customers without an approved standard; drafts can be typed in before approval |
| P08-R-03 | The PHASE_07 interface changes in the 07.1 review | M | H | nothing with a 07 reference is built before that review |
| P08-R-04 | Held products are shipped in a race between hold and dispatch | L | H | same row lock and lock order (P08-INV-27); race and deadlock test together with 07 and 09 |
| P08-R-05 | Rework counted twice | M | H | immutable disposition, new submission number, idempotent key (WIP-03) |
| P08-R-06 | Two parallel releases or dispatches overuse a permit | M | H | row lock, Σ trigger, race test |
| P08-R-07 | PHASE_06 changes after its review and the hold service differs | M | M | one adapter, contract tests on the service |
| P08-R-08 | Migration numbers and permission-matrix versions collide with 07 | H | M | temporary names; numbers at integration |
| P08-R-09 | Separation of duties impossible with few quality people | M | M | open part of N8-1 (substitute of the manager); no silent exception |
| P08-R-10 | Measurements with uncalibrated instruments look valid | M | M | explicit NOT_VERIFIED; N8-7 |
| P08-R-11 | Page 50 has no detail mock; UI is rejected later | H | M | design and sign-off before 08.5 |
| P08-R-12 | Free texts (NCR, defect report) contain personal data | M | M | S2, no text in events or logs, field hint |
| P08-R-13 | Work-ahead is taken for a started phase | M | M | label on every document; status file unchanged |
| P08-R-14 | Higher-grade goods ship for lower orders and are missing for higher ones (allowed by Q1) | M | M | shown in the release status; allocation is Planning / FG, no quality rule |
| P08-R-15 | A wrong rank approved once ships goods that cannot be called back | L | H | second person with MFA; rank frozen; order decided by the employer (Q2) |
| P08-R-16 | Half-made goods get a release record at an intermediate gate | M | H | final gate only, unknown = none (P08-INV-22) |
| P08-R-17 | A correction after receipt lets the same goods be received twice | M | H | refused after receipt (P08-INV-23); joint test with PHASE_09 |

## 13. Gate trace (planned)
| Gate item | Proof | Step |
|---|---|---|
| Lot hold never passed | PHASE_06 tests + adapter test: no other path changes the status | 08.3, 08.6 |
| Customer grade ≠ actual grade (QC-01) | rule table of Q1: same, higher, lower with / without / not named / expired / used-up permit, **release–dispatch–release and wrong dispatch–return–new release on one permit (§4.2b)**, **permit for another grade (between, lower), of another kind, serial, revision or required grade**, unranked, unmapped; each at release, pick and dispatch | 08.3, 08.4 |
| QC hold not shippable (QC-02) | hold / dispatch race test on the record lock; hold after receipt | 08.3, 09 |
| Inspection and CAPA with evidence (QC-03) | close without evidence / verification / effectiveness refused in engine and DB; failed action superseded, approved action cancelled, then closed | 08.2, 08.3 |
| Tests by supervisor / QA / QC / warehouse / sales | UAT script per role | 08.8 |
| General: matrix approved, no open P0, real UI | N8-1 (decided; cells of §10), DEC-019, sign-off of 24 / 25 / 50 | — |

## 14. To fold in at integration (no shared register was edited)
- `CONFLICTS.md`: P08-C-01 … P08-C-42. `RISKS.md`: P08-R-01 … P08-R-17. `DATA_TABLE.md`: §5. `STATE_TRANSITIONS.md`: §6.
- `MOCK_UI_BINDING.md`: §8. `PERMISSION_MATRIX_DRAFT.md`: §10 as a new version (number after PHASE_07).
- `openapi-draft.yaml`: merge `docs/api/planned/phase-08.yaml`; drop the copies listed in
  `x-aleekhan-conventions.shared_components`; bump the version and `CONTRACT_VERSION`; move the test helpers to `openapi_contract`.
- `API_RUNTIME.md`, `CHANGELOG.md`: "08.1 planned contract (work-ahead): 102 planned operations, 62 routed as work-ahead".
- `control/decisions`: DEC-019 Q1, Q2, Q3 (with materials) and Q6 answers; N8-1 = DEC-143, N8-3 = DEC-145, N8-6 = DEC-147 (both APPROVED); DEC ids for the other N8 questions; asked times of the other questions.
- PHASE_06 thread: findings P08-C-05 and P08-C-31 passed on; `eligible(...)` to be wired there. PHASE_05 text l.97 / 256 vs l.258: P08-C-20.
- PHASE_07 thread: `open_returned_goods_rework`, the lock order, the `disposition_id` link and the hold read are in their text since ebb2820. PHASE_09 thread: the permit row in the lock order and the booking per shipment are agreed (§4.2); still open: closing a blocked-goods disposition short, and the two points at the end of §4.2c.
