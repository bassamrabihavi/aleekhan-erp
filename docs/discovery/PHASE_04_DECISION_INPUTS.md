# PHASE_04 / 04.1 — Decision packet inputs (DRAFT): DEC-010, DEC-011, DEC-031 + new proposals

Status: DRAFT inputs for the orchestrator, who registers new decisions and writes the packets in `control/decisions/`
(draft packet text: `docs/discovery/PHASE_04_DECISION_PACKET_DRAFT.md`). Nothing here decides anything. Every
recommendation is labelled **«فقط پیشنهاد»** (proposal only) and is written so that it is **safe and reversible as a
PROVISIONAL default under DEC-068**: nothing is auto-approved, auto-published or auto-released, and no number is
invented. Register rows: `handoff/11_PROJECT_MANAGEMENT/DECISION_REGISTER.csv` l.11 (DEC-010), l.12 (DEC-011), l.32
(DEC-031). Conflicts referred to (C-104 … C-145) are in `docs/discovery/PHASE_04_DISCOVERY.md` §3.

Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`: no private file was opened. §7 lists exactly what must be read on
the work machine (Aio-Prog) — sheet/column names, formula *shapes* and counts only; no value is copied into the
repository (DEC-028, DEC-046, DEC-060).

---

## 1. DEC-010 (P0) — detailed route (operations and dependencies), shoe route
**Question.** Which operations and which precedence relations make the approved route (OPC) of a style, and in
particular what is the real route of each shoe model? Who confirms it?

**What the handoff says**
- An OPC is a graph of operations with precedence, material / machine / skill constraints and inspections; operations
  may be optional, alternative, parallel or repeatable; "activity ≠ station ≠ work centre ≠ machine"; ReportFlow
  progress is not a standard time (`TC/01_FAMILY_ROUTES_FA.md` "اصول مشترک").
- Reference routes: BAG-010…090, PCK-010…070, BLT-010…070 marked "existing route" / "conditional" / "proposed";
  SHOE-010…090 "**technical proposal for approval, not the real line**"; sandals / loafers / leather shoes may have
  completely different routes (`TC/01` tables; `TC/ENGINE_CONTRACT.json` provenance LEGACY_ROUTE / CONDITIONAL /
  PROPOSED, every `std_*_min` = null).
- The style route is derived from the template; engineering may remove/repeat/parallelise operations; after release a
  change needs ECR/ECO and WIP analysis (`TC/01` "تغییر مسیر و عملیات مشترک").
- OPC-01 (P0): a dependency cycle prevents approval. Page 16: DAG without cycle, parallel operations, wait without
  person-minutes, several resources, line by Planning (`13_20…/QA_TESTS.md` l.16; sign-off row 16).
- Shoe output = pair; a rejected half can hold the pair (`TC/01` SHOE "قاعده بحرانی"; DEC-058 unit pair).
- Spec decisions DEC-01 (shoe models) and DEC-13 (station vs operation) are listed as open (`TC/09`).
- Families vs product types: four families vs six product types (C-109).

**Options**
| Option | What happens | Consequences |
|---|---|---|
| a — per-style approval, templates are only starting points | The reference operations of the handoff are loaded as **templates with their provenance** (LEGACY_ROUTE / CONDITIONAL / PROPOSED). An engineer builds each style's OPC (copy from templates or from scratch), the system checks the DAG, and **engineering_approver (≠ maker) approves that style's OPC**; the approval is the route confirmation for that style. A SHOE OPC can be approved only by an approver who confirms the shoe route for that model (checkbox + note «مسیر کفش این مدل تأیید شد»). ACCESSORY / SET: no template, OPC drafted from scratch. | Works now, nothing generic is approved; each approval is traceable to a person and a style. More approver work per style; no "standard family route" for reports until templates are approved later. No time value is involved (DEC-011 separate). |
| b — approve family templates first | Engineering signs the four family template routes (and the shoe route after a site review) as standard routes; a style OPC must derive from an approved template revision; deviations need a reason. | Consistent routes, simpler style approval later. Blocks every OPC approval until the templates are signed (shoe likely late); slower start. |
| c — no OPC approval before a full site survey | All OPCs stay DRAFT until engineering has surveyed and documented every family route including all shoe models. | Safest on paper, but nothing can be released (N-2 needs an approved OPC) → PHASE_04 Gate and the pilot slip. |

**Recommendation «فقط پیشنهاد»:** (a). Safe as a PROVISIONAL default: it approves nothing by itself (every approval is
a human act on one style revision), keeps templates labelled with their provenance, and is reversible (templates can be
approved later under (b) without touching approved OPC revisions). Dependency semantics as C-139 (finish-to-start
edges, alternative groups, WAIT operations, QC operations).

**What is blocked by it:** `approveOpcRevision`, `approveOperationTemplate` (409 `RULE_NOT_APPROVED`, DEC-010);
consequently the release of any package (N-2 needs an APPROVED OPC). Not blocked: templates, OPC drafting, DAG
validation, resource requirements, time studies on a DRAFT OPC (the study references the OPC revision).

**Questions for engineering (beyond §7):** which shoe models are produced now (loafer / sandal / leather shoe / …)?
Is «خط جیبی» one route or several (card holder vs multi-layer wallet, `TC/01` POCKET rule)? Is QC a separate
operation per family? Are repeated passes (edge paint, BELT-030) separate operations or one operation with a pass
count?

---

## 2. DEC-011 (P0) — time sampling, allowance / rating, review authority
**Question.** How are observations sampled and summarised, are rating and allowance applied (with which basis and
values), and who reviews, approves and publishes a standard time?

**What the handoff says**
- Three quantities never merged: person-minutes, machine-minutes, calendar/wait time; setup per batch separate
  (`TC/02` "سؤال اصلی", "فرمول‌های قرارداد"; TIME-02).
- Sample size "by dispersion and target precision", approved per study plan; centre method (median / trimmed mean)
  defined before publication (`TC/02` steps 3, 5).
- Rating only if formally measured and the method approved; otherwise `rating = unrated` and the standard needs
  specialist approval — the system never picks a number (`TC/02` step 6).
- Allowance = an approved policy parameter, **% of basic time**, no global default, respecting safety and labour law;
  if defined as % of standard time the formula differs and must be explicit; changing the basis needs a revision
  (`TC/02` step 7 and l.35).
- Data-quality approval and OPC publication are two separate controls; Planning / production manager see and approve
  the capacity effect; the standard applies only to matching orders (`TC/02` steps 8–9).
- Publish needs an approval role + MFA (`TC/04` API list); publishing a standard needs two separate roles or four-eyes
  (`TC/06`); matrix: engineering lead approves with separation of duties, Planner does not approve standards (`TC/05`).
- Spec open decisions DEC-03 (allowance/rating), DEC-04 (generalisation), DEC-05 (sample size/error), DEC-11 (estimate
  without standard), DEC-14 (privacy/retention) (`TC/09`).
- No time-study file exists (`TC/00`; C-137). TIME-01: an unapproved standard cannot commit capacity.

**Sub-questions** (the employer can answer them one by one)
1. Sampling: minimum valid cycles per study (or the dispersion rule), how many operators/shifts must be covered.
2. Centre method: median, or mean after excluding approved anomalies.
3. Rating: not used (UNRATED) / used with a named method and who may rate.
4. Allowance: basis (% of basic time) and the value(s) per condition, signed by Engineering + HR/HSE.
5. Authority: who approves (data quality) and who publishes (effect on production/planning).
6. Scope: exact style revision only, or approved equivalence groups.
7. Estimates without a study: never stored / stored only as a labelled non-committable estimate.
8. Which engineering changes force a re-study (impact matrix, C-142).

**Options**
| Option | What happens | Consequences |
|---|---|---|
| a — capture now, publish after the method sheet | PHASE_04 builds study plans, raw observations (append-only), corrections, anomaly flags with approved exclusion, and statistics (count, median, min, max, dispersion) — **approve and publish stay blocked** (`RULE_NOT_APPROVED`, DEC-011) until Engineering + Production sign a method sheet (answers 1–8) recorded as a `TimePolicy` revision. Proposed authority already modelled: engineering_approver approves (≠ study owner), production_manager publishes (≠ approver), both fresh MFA. | No standard time exists until the factory decides; nothing invented; data collection can start in the pilot. Capacity (PHASE_05) shows `NO_APPROVED_STANDARD` until then. |
| b — minimal method now | Median of at least N valid cycles, UNRATED, allowance X % of basic time, scope = style revision, same authority as (a). N and X **must be given by the employer** (no default). | Standards available sooner; quality depends on N/X; re-study when the full method sheet is signed. |
| c — expert entry | Engineering types standard times from experience, approved by the engineering approver, without observations. | Fast but contradicts the spec ("no '3 minutes average' without source", TC01, sign-off row 16); not recommended. |

**Recommendation «فقط پیشنهاد»:** (a) as the PROVISIONAL default (blocks only approve/publish; reversible by simply
recording the method sheet later), with (b) as the target once the employer gives N, the centre method and the
allowance values. Answer 7 default: no estimate is stored as a standard. Answer 6 default: exact scope only (C-118).

**What is blocked by it:** `approveTimeStandard`, `publishTimeStandard`, `approveTimePolicy` (409
`RULE_NOT_APPROVED`, DEC-011); the "candidate standard" part of `evaluateTimeStudy` returns a `RuleNotApprovedMarker`
instead of numbers. Not blocked: studies, observations, corrections, statistics, drafts of standards (clearly
labelled DRAFT, never shown as approved), resolve (always answers `NO_APPROVED_STANDARD` until something is
published).

---

## 3. DEC-031 (P1, PROPOSED in the register) — multiple material and colour columns, «خرجکار», waste
**Question.** How are the legacy fixed columns (main material, «خرجکار 1/2/3», «رویه 2», lining, colours, finishes,
prints) represented, where do waste values come from, and how are colours/finishes/prints recorded?

**What the handoff says**
- Material roles are rows; the count per role is unlimited; «خرجکار n» / «آستر n» is generated from role + display
  order; each line has its own material, colour, print, finish, unit, coefficient and waste (`05_06…/README_FA.md`
  "قانون مهم"; `DATA_MODEL.md` l.6–7, l.15; BOM-01).
- Legacy Prd.Form has fixed labelled cells for main, «خرج کار 1…3», «رویه 2», lining, hardware colour, print type,
  stamp type (`05_06…/source_cell_map.csv` Prd.Form `I12…M33`); listGH columns B…M (`README_FA.md` finding 3).
- Waste: line field (page 15), `waste_rule_version` (05_06), WasteRule entity (DOMAIN l.10), "standard waste specific
  to each material, approved UOMs" (05_06 QA 16) — C-129.
- Colour / finish / print are FKs in the design contract but free text in the sources and in `StyleRevision.attributes`
  (C-131).
- Register: PROPOSED, owner engineering, source "user dynamic materials".

**Options**
| Option | What happens | Consequences |
|---|---|---|
| a — rows + per-line waste with mandatory source | Every material is a line (role + display order); colour / finish / print reference three small controlled lists (raw legacy text kept); waste is stored per line as a fraction of net with `waste_source` = RULE (approved rule revision) or LINE (engineering value with reason); UNKNOWN blocks BOM approval; **no default waste**. Legacy import maps each fixed column to (role, order) by a signed column map. | Satisfies BOM-01 and QA 2–4; nothing invented; every waste value has a person and a reason. Engineering must enter/confirm waste per line until a rule library exists. |
| b — (a) + approved waste-rule library | As (a), plus waste rules by role / material kind / material (versioned, approved); a line inherits the rule unless overridden with reason. | Less typing, consistent waste; needs a signed waste table from engineering (§7 A shows what exists). Can be added later on top of (a) without migration of lines. |
| c — keep fixed columns | Schema mirrors the Excel columns (N extra-leather slots). | Violates BOM-01 (P0) and the catalogue rule; rejected. |

**Recommendation «فقط پیشنهاد»:** (a) now, (b) when engineering signs a waste table. Safe as PROVISIONAL default:
it only constrains storage (rows, explicit waste source), approves no value, and the legacy column map is applied only
after engineering confirms it on a dry run (no automatic import).

**What is blocked by it:** `applyBomImport` (legacy column mapping), `approveWasteRule`; BOM approval of lines whose
waste source is UNKNOWN. Not blocked: manual BOM entry, controlled lists, dry-run import preview.

---

## 4. Other register decisions touching PHASE_04
| Decision | Status | Effect on PHASE_04 |
|---|---|---|
| DEC-058 (units) | APPROVED | output UOM per product type: shoe = pair, others = piece; reused for BOM base quantity and standards. The shoe piece ↔ pair factor is still recorded as an approved conversion (Gate "shoe pair"). |
| DEC-063 (tooling-only release) | REJECTED | the PHASE_03 release lock lifts only with BOM + OPC; the rule set is N-2. |
| DEC-012 / DEC-013 / DEC-034 (SWU, calendar, shifts) | OPEN (PHASE_05) | nothing in PHASE_04; no SWU or capacity figure is shown. |
| DEC-016 (Rahkaran snapshot validity) | OPEN (PHASE_06) | the material master import shows `as_of`; no freshness rule is assumed. |
| DEC-065 (skiving F ↔ thickness) | OPEN | skiving data used by BOM parts as stored; no conversion. |

---

Registered 2026-12-17 (orchestrator): N-1 = DEC-074, N-2 = DEC-075, N-3 = DEC-076, N-4 = DEC-077, N-5 = DEC-078, N-6 = DEC-079, N-7 = DEC-080 (`control/decisions/DEC-010_PACKET.md`). OpenAPI `x-aleekhan-pending-proposal` N-4 / N-6 become DEC-077 / DEC-079 blocks in 04.4 (REV-0402).

## 5. New decisions proposed (ids assigned by the orchestrator)
| Id (working) | Question | Options (short) | Proposal «فقط پیشنهاد» (safe default) | Blocks |
|---|---|---|---|---|
| N-1 (P0) | PHASE_04 permission matrix v4.0 (C-140) | A: PERMISSION_MATRIX_DRAFT §12 (new roles `time_study_observer`, `production_manager`; material steward = `product_data_steward` extended); B: re-use existing roles only (engineering_officer records observations, engineering_approver approves and publishes) | A | every PHASE_04 operation (deny by default) |
| N-2 (P0) | Release rule set once BOM/OPC exist (C-124) | A: APPROVED BOM (every line resolved, waste source approved) + APPROVED OPC (valid DAG) + PHASE_03 items; operations may have **no** standard, never an unpublished value; B: A + every operation needs a PUBLISHED standard; C: A + BOM/DXF reconciliation passed (N-4) | A, plus C once N-4 is signed | `releaseTechnicalPackage` stays refused until decided |
| N-3 (P1) | Minimal material master + UOM catalogue in PHASE_04 (C-107, C-108) | A: read-only import of the Rahkaran item list (registry `warehouse_erp/ListData (2).xlsx` or a fresh export) by the system operator, steward approves aliases/conversions; B: the `WH` sheet of `WH-.xlsm` as source; C: free-text materials until PHASE_06 | A (official source; console import like DEC-072 (a)) | `material.*` operations; BOM approval needs resolved materials |
| N-4 (P1) | BOM ↔ DXF reconciliation rule for the Gate (C-126) | A: PART nodes ↔ closed pieces of the CURRENT_APPROVED pattern DXF (count + labels) and one APPROVED die per cut part; B: A + area-based consumption check once an AutoBOM rule is golden-tested; C: manual reconciliation report signed by engineering | A now, B later | Gate item (b); `getBomDxfReconciliation` verdict |
| N-5 (P1) | BOM granularity (C-104) | A: per style revision, created by copying a product-level base / another style with lineage; B: per product with colour variants inside the BOM | A (matches the PHASE_03 package per style revision) | nothing (A is the default model) |
| N-6 (P1) | Production sheet PRD.Form / listGH (C-106, C-145, C-133, C-134) | A: read-only, generated from the serial snapshot + released package; issued by planning_officer as an immutable snapshot + PDF; no per-serial edits (changes via BOM/ECR); form code per product type as a parameter; print parity checked in UAT; B: as A but a per-serial deviation list (approved by engineering) is allowed | A | `issueProductionSheet` |
| N-7 (P1) | Personal data in time observations (C-121) | A: operator user ids stored, visible only to the study's observer/approver; lists and exports pseudonymous; retention = until the standard is superseded + N years (employer value); B: no operator identity stored (count only) | B until HR rules exist (PHASE_10), switch to A by decision | per-person views and exports |

---

## 6. Dependencies between the decisions
DEC-010 is needed before any release (N-2 requires an APPROVED OPC). DEC-011 is independent of DEC-010 for capture,
but a published standard needs an APPROVED OPC revision. DEC-031 needs §7 A/B facts for the legacy column map, not
for manual BOMs. N-3 is needed before BOM approval (resolved materials). N-4 needs §7 A/G facts. N-1 is needed before
04.4 can be tested with real roles (as DEC-062 in PHASE_03).

---

## 7. Facts to read on the work machine (Aio-Prog) — questions only; copy no values into the repo
`ALEEKHAN_PRIVATE_DIR` is not set on `cloud-vm`; none of the following was read. Sources by registry row
(`handoff/07_SOURCE_EVIDENCE/SOURCE_REGISTRY.csv`) or by `control/SOURCE_INTAKE.csv`. Verify each file's SHA-256
against the registry/intake and add a new intake row for every file read for the first time (DEC-037). Read in
memory only (openpyxl `read_only`, plain-text reader for `.py`/DXF); never run macros or scripts. Record answers like
`PHASE_03_SOURCE_FACTS.md`: structure, formula *shapes* (references replaced by `#`) and counts only — new file
`docs/discovery/PHASE_04_SOURCE_FACTS.md`.

**A. BOM sample workbooks (`bom_samples/`, 33 registry rows; none in the intake yet) — DEC-031, N-4, N-5**
1. Per file: sheet names; for each sheet the header row number and header texts; number of data rows.
2. Are all files the same layout (same headers in the same columns)? How many distinct layouts? Which files are the
   `_review…` / `_aggregate…` variants and what extra columns / sheets do they add?
3. Which columns exist for: material code, material name, role («خرجکار», «آستر», «یراق», …), colour, finish, print,
   unit, net quantity / coefficient, waste, gross quantity, part name, part count, size? (header texts only)
4. Distinct **role labels** and how many lines per role per file (max) — e.g. the largest number of «خرجکار» lines.
5. Distinct **unit labels** (unit names are not sensitive; list them) and for each unit the number of lines.
6. Material code cells: stored as text or number; length distribution; any lost leading zeros; same code with two
   different names (count); lines without a code (count).
7. Waste: is there a waste column? Is it a constant per role / per material / per line? Formula shapes. (Report the
   pattern, not the values.)
8. Multilevel structure: any assembly / sub-assembly grouping (indentation, level column, separate sheets)?
9. File naming: how many files are per product number, how many per style; is `BOM-0279` (two copies `(1)`) the same
   content (hash / differing cells count)?
10. Formula shapes in quantity columns: do they reference DXF-derived values (areas/perimeters) or other sheets?

**B. `Planning--.xlsm` (intake sha `113f5400…`) — N-6, C-133, C-134, DEC-031**
1. `Prd.Form`: confirm the labelled cells of `05_06…/source_cell_map.csv`; which cells are formulas and their shapes
   (which sheet do header values come from: NOrder? Sorce? the BOM workbook?).
2. `Prd.Form!P4`/`P5`: is the BOM file reference used by a formula or a macro (external link `[BOM-####.xlsx]`)?
   Which cells read from it?
3. Maximum number of material slots per role in Prd.Form (e.g. how many «خرج کار n» rows exist).
4. `listGH`: header row (B11:M11) confirmed? Data rows: formulas or typed? Which cells come from Prd.Form / BOM / die
   tracker?
5. Page setup of `Prd.Form` and `listGH` (paper size, orientation, print area, fit-to-page) — for print parity.
6. Distinct form codes (`FO-…`) in the workbook and where they are chosen (per product type?).
7. VBA module names and the procedures that fill / print Prd.Form or listGH (read as text; names and purpose only).

**C. Material master candidates — N-3, C-107, C-108, C-127**
1. `warehouse_erp/ListData (2).xlsx` (registry: "latest Rahkaran stock snapshot"): sheet names, header texts, row
   count; is there an item code + item name + unit column? Code format (length distribution, text/number, leading
   zeros, non-digit characters). Distinct unit labels. Duplicated codes (count). No stock quantity is copied.
2. `warehouse/WH-.xlsm` (registry row; **not in the intake** — register its hash first, DEC-037 v2 copy): sheet `WH`
   (A1:M1 headers per the cell map): row count; same code questions as C.1; does it contain the same items as
   ListData (count of common codes)?
3. `WH-.xlsm` sheet `BOM` (20 header cells in the cell map): what is it (per serial requirement? copy of a BOM?),
   row count, link to `Split DB!V` «ضریب مصرف».
4. Leather in kg and foot² (`Split DB!AD`, `AE`): for how many materials are both filled? Is a conversion factor
   stored anywhere?

**D. Legacy code (text only; never executed)**
1. `legacy_code/AutoJ-BoM.py` (sha `82e3e6c2…`, intake row exists): for each DXF colour it reads (1, 3, 5, 6, 30, 96,
   `PHASE_03_SOURCE_FACTS.md` D.1), what does it compute (area, perimeter, count, text)? Which units / `$INSUNITS`
   handling? Output workbook layout (`BOM-<code>.xlsx`: sheets, columns)? Are there constants that look like waste or
   coefficients (count only; values stay private)? Any multi-level or role logic?
2. `PSD.py` (named in DEC-037 as part of the 2026-11-03 v2 uploads; **not in the registry and not in the intake**): is
   it in `ALEEKHAN_PRIVATE_DIR`? If yes: register its hash first; read as text only; purpose, inputs/outputs; does it
   touch BOM, OPC, time or production-sheet data?

**E. Reporting workbook — C-120**
1. `reporting/report.xlsm` (registry): is it the ReportFlow source? Sheet names; the list of station / operation
   titles used (titles are not sensitive; count + list) and whether they map to the family operation codes.

**F. Time-study data — DEC-011, C-137**
1. Is there **any** file with timings (time study, capacity, piece rates, shift output) anywhere in
   `ALEEKHAN_PRIVATE_DIR`? If yes: register it, list sheets/headers, count observations per family/operation. These
   are evidence for the method decision only; they are never imported as standards.

**G. DXF / BOM reconciliation sample — N-4, Gate (b)**
1. `PRD279_V6_03.04.31.dxf` (intake `e9f3bd6e…`): number of closed contours per colour and per layer; number of TEXT
   entities that look like piece labels (count); `$INSUNITS` (already: 5 = cm).
2. `BOM-0279.xlsx` / `BOM-0279(1).xlsx`: number of part / piece rows; can each BOM part be matched by label to a DXF
   piece (count matched / unmatched)?
3. Are the dies of product 279 in the die tracker (count of rows with product 279), so a cut part ↔ die link can be
   tested on real data?
