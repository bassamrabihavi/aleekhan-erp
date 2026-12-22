# PHASE_06 / 06.1 — Decision packet inputs (DRAFT): DEC-015, DEC-016, DEC-017, DEC-033, later-phase decisions + new proposals

Status: DRAFT inputs for the orchestrator, who registers new decisions and writes the packets in `control/decisions/`
(draft packet text: `docs/discovery/PHASE_06_DECISION_PACKET_DRAFT.md`). Nothing here decides anything. Every
recommendation is labelled **«فقط پیشنهاد»** (proposal only) and is written so that it is **safe and reversible as a
PROVISIONAL default under DEC-068**: nothing is auto-approved, no stock quantity, unit factor, grade, location,
supplier, ETA or price is invented, and every default keeps stock postings either refused or stricter than any
alternative until real, approved data exists.
Register rows: `handoff/11_PROJECT_MANAGEMENT/DECISION_REGISTER.csv` l.16 (DEC-015), l.17 (DEC-016), l.18 (DEC-017),
l.34 (DEC-033). Conflicts (C-201 … C-255) are in `docs/discovery/PHASE_06_DISCOVERY.md` §3. The last decision id in the
logs is **DEC-093** (DECISIONS_ADDENDUM / DECISION_LOG), so the next free id is DEC-094; the new proposals below are
numbered **N6-1 … N6-13** until the orchestrator assigns ids.

Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`: no private file was opened (no ListData, no WH-.xlsm). §6 lists
what must be asked of the employer and what can be read on the work machine (structure and counts only; DEC-028,
DEC-046, DEC-060).

**Which decisions really block PHASE_06** (details in §8):
- Blocking stock postings on real data and the Gate: **DEC-015** (meaning of free / reserved / hold / negative), **N6-1**
  (permissions), **N6-2** (opening balance), **N6-4** (reservation rule, WH-02), **N6-5** (GAP closure, WH-04), **N6-8**
  (raw cells, WH-05), **DEC-016** (snapshot accounting, WH-01), **DEC-017** (units, wherever a unit differs).
- Blocking only part of the scope, safe with a PROVISIONAL default: N6-3 (grade / owner eligibility; safe default exact
  match), N6-6 (incoming quarantine), N6-7 (browser upload), N6-9 (count adjustment / sign-off), N6-10 (no price),
  N6-11 (supplier / PO), N6-12 (remnants / FEFO), N6-13 (net requirement), DEC-033 (tool vs material supply).
- Later phases touching PHASE_06, **not** PHASE_06-blocking: DEC-019 (grade table, PHASE_08), DEC-025 (legacy map,
  PHASE_12), DEC-030 (descriptions, PHASE_12).

---

## 1. DEC-015 (P0, gate Phase-6) — meaning of free / reserved / QA hold / negative stock, and the physical reference
- **Question.** What do "free", "reserved", "QA hold" and "negative" mean, and which record is the reference for the
  physical stock (lot, location, quantity) — the Rahkaran snapshot or the platform's own ledger?
- **Facts.** ListData is an aggregate snapshot (no lot, grade, reservation or location; IMPORT l.7); README_FA l.25
  "Rahkaran inventory is the official snapshot; the system owns reservation, physical status and QA hold; adding
  reservations to stock by mistake is forbidden"; DOMAIN l.27 "available must reconcile physical and reserved
  independently"; page 44 "the platform must not invent official stock" (C-205, C-206).
- **Options.**
  (a) **Two references, never mixed.** Rahkaran snapshot = official, dated accounting evidence (shown with `as_of`,
  never used for reservation). Platform ledger = physical reference for lots, locations, quarantine / hold and
  reservations. Per lot and location: *on hand* = Σ ledger; *reserved* = Σ active reservations; *held* = on hand of
  lots in QUARANTINE / ON_HOLD / REJECTED; *free (available)* = on hand of RELEASED lots − reserved (never below zero).
  *Negative* operational stock is **refused** (`NEGATIVE_STOCK_REFUSED`); a shortage becomes a SHORTAGE line / GAP.
  Differences between the two references are reconciliation findings decided by the warehouse manager. **Recommended
  «فقط پیشنهاد».**
  (b) Snapshot as the stock base: free = snapshot closing − platform reservations, without a platform ledger. Lighter,
  but the snapshot has no lot / grade / location / hold, so WH-03 (held lot) and lot-level WH-02 cannot be proven, and a
  stale snapshot is used as live stock (R-95).
  (c) As (a) but negative operational stock allowed (issue first, receipt later) with an automatic GAP. Matches some
  shop-floor habits, but breaks the hard rule "no negative stock" (AGENTS guardrails) and hides missing receipts.
- **Consequences.** (a) needs an opening balance (N6-2) before anything can be reserved on real data; (b) blocks the
  Gate items (c) for lots and WH-03; (c) needs an explicit employer exception to a hard rule.
- **Safe as PROVISIONAL?** (a) yes — it only refuses; until approved every posting that depends on the meaning answers
  409 `RULE_NOT_APPROVED` (decision_id DEC-015).
- **Blocks:** `getWarehouseAvailability`, `postMaterialReceipt`, `postMaterialReturn`, `postOpeningBalance`,
  `reserveSeparation`, `issueSeparation`, `approveCountAdjustment`, `releaseQualityHold`, `createReconciliation`,
  `startRequirementRun`.

## 2. DEC-016 (P0, gate Phase-6) — Rahkaran snapshot validity and re-import policy
- **Question.** How long is a Rahkaran stock snapshot valid, what happens when a file is imported again or a new export
  arrives, and who approves it?
- **Facts.** Same file → same batch (framework, WH-01 part); a re-export is a new batch (C-208); freshness basis today =
  import time, 24 h TECHNICAL DEFAULT (C-207); page 43 / 44 "no import becomes operational without control totals".
- **Options.**
  (a) Automatic: a validated batch with `as_of` and passing control totals is accounted at once; a newer `as_of`
  supersedes; an older one is kept as history; staleness by `as_of` with a threshold the warehouse owner sets.
  (b) Latest import wins regardless of `as_of`. Simple, but an old file re-imported by mistake replaces a newer one.
  (c) **As (a), but a second person (warehouse manager, MFA, not the uploader) accounts each snapshot after reviewing
  the control totals; two files with the same `as_of` raise a conflict item (never two current); items missing from a
  file are counted, never retired automatically; threshold basis = `as_of`, value set by the owner as an owner policy
  parameter (until then the 24 h TECHNICAL DEFAULT stays labelled).** **Recommended «فقط پیشنهاد».**
- **Consequences.** (c) adds one approval per export (a few minutes for the manager) and satisfies the page 43 / 44
  invariants; (a) is faster but skips the human check of control totals.
- **Safe as PROVISIONAL?** (c) yes (adds a check). The threshold **value** is not defaultable (needs the owner's number;
  TECHNICAL DEFAULT stays shown as such).
- **Blocks:** `accountSourceSnapshot`, `createReconciliation`; freshness label basis.

## 3. DEC-017 (P0, gate Phase-6) — unit conversion table (foot / metre / roll / pair / piece) with owner
- **Already settled.** DEC-076 (APPROVED): material units with a unit group, conversions PROPOSED → APPROVED by a second
  person, cross-group factors only per material (PHASE_04, `material_uom_conversion`, INV-04-08). DEC-058 (APPROVED):
  order units PIECE / PAIR, shoe = pair. DOMAIN l.33: no float.
- **Question.** Which units does the warehouse use per material group, which conversions are needed (e.g. BOM unit →
  stock unit), who owns them, and what is a «رول»?
- **Options.**
  (a) Units are declared from the source files only (no seed); every needed conversion is proposed by Warehouse or
  Engineering and approved by a second person; a roll / طاقه is a **lot with its own measured quantity**, never a unit
  factor; pair ↔ piece only where the material really is counted both ways, per material.
  (b) **As (a), plus the exact physical in-group factors (foot ↔ metre, square foot ↔ square metre) proposed by the
  system as PROPOSED rows (definitions, not factory values) that still need the owner's approval; cross-group factors
  (kg ↔ ft² of leather, roll → metre) never generic.** **Recommended «فقط پیشنهاد».**
  (c) No conversion in the platform: every BOM and stock quantity must already be in the Rahkaran base unit of the
  material. Simplest, but BOMs written in another unit cannot be separated.
- **Consequences.** (a)/(b) keep separations blocked line by line (`UOM_CONVERSION_MISSING`) until a factor is approved;
  (c) moves the work to Engineering (rewrite BOM units).
- **Safe as PROVISIONAL?** (b) yes — the seeded rows are only PROPOSED and inactive until approved.
- **Owner (to confirm):** Warehouse (stock units) + Engineering (BOM units), approval by the material steward ≠ proposer.
- **Blocks:** `postMaterialReceipt` (receipt unit ≠ base unit), `reserveSeparation` (BOM unit ≠ base unit),
  `startRequirementRun`.

## 4. DEC-033 (P1, register PROPOSED) — tool fabrication supply recorded apart from material purchasing
- **Facts.** PHASE_03 records tool fabrication requests, follow-ups and supplier promises (append-only); the supplier is a
  text reference "until the PHASE_06 supplier master" (C-234, C-251).
- **Options.** (a) **Keep separate: tools stay in the PHASE_03 tables, materials get requisitions / supply orders / ETA
  revisions; one shared supplier register; PHASE_03 text references are linked only by a human (suggestion list).**
  **Recommended «فقط پیشنهاد».** (b) One supply-order table with kind TOOL / MATERIAL (migrates PHASE_03 data; risk to
  an accepted phase). (c) Tools purchased through material purchasing only (loses the engineering need link and the
  toolroom receipt rule).
- **Safe as PROVISIONAL?** (a) yes (no change to PHASE_03). **Blocks:** nothing; shapes 06.2.

## 5. Decisions of other phases that touch PHASE_06 (not PHASE_06-blocking)
### 5.1 DEC-019 (P0, PHASE_08) — grade table A+ / A / B / C and deviation permits
PHASE_06 needs only a safe eligibility rule until DEC-019 exists → **N6-3**. No grade order (A+ > A …) is assumed.
### 5.2 DEC-025 (P1, PHASE_12) — explicit map of all sheets and VBA with golden tests
PHASE_06 stages WH-.xlsm raw cells only (C-212, N6-8); applying WH / Split DB history waits for DEC-025.
### 5.3 DEC-030 (P1, PHASE_12) — owner of the snapshot and of differing Rahkaran / tracker descriptions
PHASE_06 shows unmatched / disputed snapshot lines as findings; description reconciliation stays PHASE_12.
### 5.4 DEC-067 (OPEN) — "at risk" for supplier promises
Page 19 / 20 «وعده‌های در خطر» stays LATER until a rule exists (MOCK binding §9.2 / §9.3).

---

## 6. Questions for the employer and for the work machine
`ALEEKHAN_PRIVATE_DIR` is **not set** on this machine; nothing below was read. Groups A–D are for the employer (answers
become data or decisions, not code); E–F are for the work machine (structure and counts only, no value copied into Git).

**A. Warehouse practice — DEC-015, N6-2, N6-3, N6-4, C-222, C-226, C-231**
1. Today, where is the "real" quantity of a roll or lot known — only in Rahkaran, in the WH workbook, on paper, nowhere?
2. Are materials stored per lot / roll with a number or label? Which material groups have lots, which are bulk?
3. What do «انبار سبز» and «انبار زرد» mean on your floor (place, status, or both)?
4. Is there customer-supplied material (owned by the customer)? Is material ever bought for one customer only?
5. Does a Rahkaran item code already fix the colour / finish of a material, or can one code have several colours?
6. When two serials need the same scarce material, who decides who gets it (warehouse, planning, first come)?
7. May an issue to production ever happen before the receipt is recorded (negative stock)? If yes, why?

**B. Rahkaran exports — DEC-016, N6-7**
1. How often is the ListData export made, by whom, and how old may it be for you to still trust it?
2. Should exports be uploaded in the browser or handed to the system operator (console import)?
3. Who should approve that a new snapshot becomes the official one?

**C. Supply — N6-5, N6-10, N6-11, N6-13**
1. Is the official purchase order always created in Rahkaran? Who approves a purchase request today?
2. When a supplier delivers only part, does the GAP stay open for the rest (recommended) or is a new GAP created?
3. Who may cancel a GAP (e.g. the order was cancelled)?
4. Priority / criticality of a GAP: is there a rule (customer, due date), or does the warehouse set it?
5. Must prices or tax ever be visible in phase 6 (recommended: no)?

**D. Counts and differences — N6-2, N6-9, N6-12**
1. Opening balance: full physical count before go-live, or start from the Rahkaran totals without lots?
2. Who approves count differences? Should a big difference need a higher approver?
3. Leather remnants: are usable areas measured and labelled today? Are expiry dates relevant (adhesives, finishes)?

**E. `ListData (2).xlsx` (intake sha `d81cf567…`, read-only) — C-209, C-215**
1. Sheet names, header row and header titles (titles only, no values); is there a store / warehouse column?
2. Column of the snapshot date (or is it only in the file name / properties)?
3. Unit labels used (distinct list) and whether price / value / tax columns exist (names only — never imported).
4. Row count; does `Opening + Inbound − Outbound = Closing` hold for every row (count of mismatches only)?
5. Do the item codes match the item-list export used in PHASE_04 (count of matched / unmatched)?
6. Any negative closing values (count only)?

**F. `WH-.xlsm` (intake sha `f882f581…`, 2026-11-03 version per DEC-037; macros never run) — C-212, N6-8**
1. Sheet list with row / column extents; which sheets are WH, Split DB, Forms.
2. Count of formula cells per sheet; does any formula reference another workbook?
3. Whether any sheet has lot / roll / location / reservation columns (header titles only).
4. Personal or price columns present (names only, never imported).

---

## 7. New proposals (orchestrator assigns ids from DEC-094; N6-x → DEC-…)
Each is written to be safe as a PROVISIONAL default under DEC-068.

### N6-1 (P0) — PHASE_06 permission matrix v6.0
- **Question.** Which roles may read, post, confirm and approve warehouse, QA-hold, supply and import actions?
- **Options.** (a) matrix v6.0 of `docs/security/PERMISSION_MATRIX_DRAFT.md` §14: new roles `warehouse_officer`,
  `warehouse_manager`, `qa_inspector`, `supply_manager`, `data_integration_officer`; re-use `supply_officer`,
  `planning_officer`, `production_manager`, `commercial_manager`, `management_viewer`, `owner_admin`; Supply never
  posts receipts, Warehouse never releases QA holds, approvals maker ≠ checker with MFA. (b) Re-use existing roles only
  (`toolroom_keeper` posts material receipts, `supply_officer` approves its own requisitions) — breaks split of duty.
  (c) Owner approves everything — admin ≠ business approval (DEC-003).
- **Recommendation «فقط پیشنهاد»:** (a). Safe: no user is assigned by migration (DEC-003); until assigned nobody can act.
- **Blocks:** every PHASE_06 operation (deny by default).

### N6-2 (P0) — opening balance of the operational ledger
- **Question.** How does the platform's lot ledger start?
- **Options.** (a) **Physical count per material group / location (count kind OPENING, blind, approved by the warehouse
  manager); until a group is counted its lots do not exist in the platform and cannot be reserved.** (b) Start from the
  accounted Rahkaran snapshot closing per material as one "unlotted" lot per material (grade unknown, location unknown):
  reservable only for orders without a required grade; differences found later by counts. (c) Both: (b) at once, (a) by
  waves; unlotted stock is replaced when a group is counted.
- **Recommendation «فقط پیشنهاد»:** (a) — no invented lot, grade or location. (c) is a reasonable faster path if the
  employer accepts unlotted stock labelled as such.
- **Blocks:** `postOpeningBalance` (and therefore every reservation on real data).

### N6-3 (P0, WH-03 / page 18) — grade, owner and attribute eligibility before DEC-019
- **Question.** Which lot may be reserved for a serial with a required grade, a customer, a colour / finish?
- **Options.** (a) **Exact match: lot grade text = required grade text (no order assumed; ungraded lot never for a graded
  order); customer-supplied lots only for that customer; BOM colour / finish must match the lot's recorded text (or the
  steward confirms that the item code fixes it); no deviation in PHASE_06 (`LOT_GRADE_INELIGIBLE`,
  `LOT_OWNER_INELIGIBLE`).** (b) A grade order A+ > A > B > C where a higher grade may serve a lower requirement —
  needs DEC-019 first. (c) No grade check in PHASE_06 — violates page 18 / 24 / 49 rules.
- **Recommendation «فقط پیشنهاد»:** (a). Safe (strictest).
- **Blocks:** `reserveSeparation`, `setLotGrade`.

### N6-4 (P0, WH-02) — reservation and allocation rule
- **Question.** How are lots chosen and what happens when two serials compete?
- **Options.** (a) **Hard lot-level reservation for one serial, chosen by the warehouse user from eligible RELEASED lots
  (system suggests: expiry first, then oldest receipt); partial cover reserves what exists and marks the rest SHORTAGE;
  competing serials are served in the order the warehouse confirms (no automatic preemption); releasing needs a reason.**
  (b) Automatic allocation by the system (FEFO / FIFO) at request time — faster, but picks a physical roll without a
  person seeing it. (c) Soft reservation per program / material without lots — double count risk with lot reservations.
- **Recommendation «فقط پیشنهاد»:** (a). Priority by planning (FastTrack) can be added later as a suggestion order.
- **Blocks:** `reserveSeparation`.

### N6-5 (P0, WH-04) — GAP lifecycle and closure
- **Options.** (a) **GAP open per serial × material; Supply follows up (ETA history, delivery notice → SUPPLY_ANNOUNCED);
  only a warehouse receipt allocated to the GAP lowers `qty_open`; partial receipt keeps the GAP open for the rest;
  CLOSED automatically when `qty_open = 0` or by the warehouse user once covered; CANCELLED by the warehouse manager with
  a reason.** (b) Supply closes on announcement and Warehouse confirms later — violates WH-04. (c) A new GAP per partial
  receipt — loses the history.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** `closeGapCase`.

### N6-6 (P1, WH-03 / page 24) — incoming material quarantine and QA release
- **Options.** (a) **Every receipt starts in QUARANTINE; QA releases or rejects; QA may later mark whole material groups
  as "no incoming inspection" (an approved list), after which their receipts start RELEASED.** (b) Receipts start RELEASED;
  QA puts holds when needed — faster, but held-lot rule depends on QA acting first. (c) Warehouse decides per receipt —
  violates "release requires QA, not Warehouse alone".
- **Recommendation «فقط پیشنهاد»:** (a). Safe (strictest); the exemption list removes the burden later.
- **Blocks:** `postMaterialReceipt`, `releaseQualityHold`.

### N6-7 (P1, page 43) — browser upload and import profiles
- **Options.** (a) **Browser upload through the PHASE_01 quarantined upload (CLEAN files only) by the data-integration
  officer, against an APPROVED profile revision (header mapping stored in the DB, approved by the warehouse manager);
  the console import stays for the system operator.** (b) Console only, as PHASE_04 (layout file outside the repo) —
  page 43 then shows batches but has no upload. (c) Upload by any warehouse user without profiles — unknown headers
  guessed.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** `createImportProfile`, `proposeImportProfileRevision`,
  `approveImportProfileRevision`, `createImportBatch`.

### N6-8 (P0, WH-05) — raw cell and formula preservation
- **Options.** (a) **Store every cell of a PHASE_06 profile (sheet, cell, raw value, type, formula text, cached value,
  normalised value, transform version, error) in the database per batch, immutable; formula text readable only with
  `integration.raw_cell.read` (data-integration officer, warehouse manager, owner), never in logs, events, reports or
  the repository; never evaluated. WH-.xlsm: raw cells only, no apply (DEC-025).** (b) Store only cells of mapped
  columns (smaller, but WH-05 "original preserved" only partly). (c) Keep formula presence only, as the die tracker
  (fails WH-05).
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** `listRawCells` (storage is built in 06.2 either way).

### N6-9 (P1) — closing differences: count adjustments, reconciliation sign-off, ERP adjustment requests
- **Options.** (a) **Count variances become platform COUNT_ADJUSTMENT entries only after the warehouse manager approves
  (≠ counter, MFA); a reconciliation is signed off by the warehouse manager (≠ creator, MFA) only with zero open
  findings; an ERP adjustment is a task for the Rahkaran document owner — nothing is sent to Rahkaran.** (b) As (a) with
  a second approver above a variance threshold (needs a number from the owner). (c) Automatic adjustment to the
  snapshot value — overwrites physical truth with dated evidence.
- **Recommendation «فقط پیشنهاد»:** (a); (b) once the owner gives a threshold. **Blocks:** `approveCountAdjustment`,
  `signOffReconciliation`, `requestErpAdjustment`.

### N6-10 (P1, Gate e) — price and tax confidentiality
- **Options.** (a) **No price, cost, tax, value or discount field in PHASE_06; such source columns mapped
  `IGNORED_SENSITIVE` and refused at staging; supplier comparison without prices LATER (PHASE_10 with field-level
  access).** (b) Store prices with field-level permission now — new sensitive data before its owner rules exist.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** nothing (page 20 «مقایسه تأمین‌کنندگان» REJECTED in PHASE_06).

### N6-11 (P1) — supplier register and purchase follow-up
- **Options.** (a) **Supplier register (code, name, Rahkaran party reference; no contact / bank / price) kept by Supply;
  requisitions approved by the supply manager (≠ requester, MFA); the official PO lives in Rahkaran, the platform keeps a
  follow-up order with the Rahkaran PO number as text, ETA history and delivery notices.** (b) Official PO in the platform
  — a second source of truth for purchasing. (c) No requisitions, Supply works from GAPs only.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** `createSupplier`, `approvePurchaseRequisition`, `createSupplyOrder`.

### N6-12 (P2) — leather rolls, remnants, usable area, expiry / FEFO
- **Options.** (a) **Roll = lot with nominal and usable quantity measured at receipt; a return may create a REMNANT lot
  (parent link) with its measured usable quantity; expired lots refused; FEFO only as suggestion order.** (b) Remnants
  not tracked (returned to the parent lot quantity). (c) Usable area computed by formula — none approved.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** `postMaterialReturn` (remnant part).

### N6-13 (P0, page 20, PLAN-01) — net requirement rule
- **Options.** (a) **Per program version: gross = Σ (firm released serials' BOM aggregate × quantity) + Σ (remaining
  forecast with a style × its released BOM); forecast without a style is listed `uncovered` (never zero); eligible stock =
  free RELEASED stock matching grade / owner (N6-3) minus reservations of other serials; open supply = ordered − received
  of open supply orders (never counted as stock); net = max(0, gross − eligible − open supply) per material × unit ×
  grade; forecast consumed by firm orders is shown, never added again; stored immutable with input timestamps.**
  (b) As (a) but open supply not subtracted (more conservative purchasing). (c) Use the Rahkaran snapshot closing as
  eligible stock — stale and grade-blind.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** `startRequirementRun`.

---

## 8. Summary: blocking status and safe defaults
| Decision | Priority | PHASE_06-blocking | Recommendation | Safe as PROVISIONAL (DEC-068)? | Steps that can proceed meanwhile |
|---|---|---|---|---|---|
| DEC-015 stock meaning | P0 | **Yes** (postings, availability) | (a) | yes (only refuses) | 06.2–06.5 build; postings 409 until decided |
| DEC-016 snapshot validity | P0 | **Yes** (WH-01 accounting) | (c) | yes (threshold value not defaultable) | all build steps |
| DEC-017 unit table | P0 | Yes where units differ | (b) | yes (factors PROPOSED only) | all build steps |
| DEC-033 tool vs material supply | P1 | No | (a) | yes | all |
| N6-1 matrix v6.0 | P0 | **Yes** | (a) | yes (no user assigned) | 06.2 seeds only after it |
| N6-2 opening balance | P0 | **Yes** (real data) | (a) | yes | all build steps; synthetic Gate demo |
| N6-3 eligibility | P0 | Yes (reservation) | (a) | yes (strictest) | all |
| N6-4 reservation rule | P0 | **Yes** (WH-02) | (a) | yes | 06.3 engine |
| N6-5 GAP closure | P0 | **Yes** (WH-04) | (a) | yes | 06.3 |
| N6-6 incoming quarantine | P1 | Partly | (a) | yes (strictest) | all |
| N6-7 browser upload | P1 | Partly (page 43 upload) | (a) | yes | console import works |
| N6-8 raw cells | P0 | **Yes** (WH-05) | (a) | yes | 06.2 |
| N6-9 differences | P1 | Partly | (a) | yes | all |
| N6-10 no price | P1 | No | (a) | yes | all |
| N6-11 supplier / PO | P1 | Partly | (a) | yes | all |
| N6-12 remnants / FEFO | P2 | No | (a) | yes | all |
| N6-13 net requirement | P0 | Yes (page 20) | (a) | yes | all |
| DEC-019 / DEC-025 / DEC-030 | P0 / P1 | No (other phases) | keep; N6-3 / N6-8 cover PHASE_06 | — | all |
