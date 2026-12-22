# PHASE_06 / 06.1 — Discovery & Contract (Warehouse, Supply & ERP Snapshot)

Status: DRAFT for review (2026-12-22). Nothing here is a migration, engine code or an approved business rule; no data is
read, written or mutated by this step.
Phase file: `handoff/03_PHASE_PLAN/PHASE_06.md` («انبار مواد، راهکاران، تفکیک و GAP»). Pages in scope
(`handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv`): 18 (جداسازی انبار), 19 (پرونده GAP), 20 (نیازسنجی تجمیعی), 24 (QA مواد —
shared with PHASE_08), 43 (ورود اطلاعات راهکاران — shared with PHASE_12), 44 (مغایرت و تطبیق — shared with PHASE_12),
49 (موجودی و شمارش). **None of these mockups is signed off** (`docs/ui/MOCKUP_SIGNOFF.md` has no row for them); a
sign-off request is listed in §13.
Precedence applied (`handoff/00_START_HERE/DECISION_AND_PRECEDENCE.md`): (1) dated employer decision > (2) CONFIRMED
contract > (3) observed behaviour with hash / golden test > (4) PROPOSED contract > (5) DRAFT designs / prototypes >
(6) developer experience. Sample data, KPI numbers and buttons in the HTML prototypes are not approved rules.

**Machine and private sources.** Written on `cloud-vm`, where `ALEEKHAN_PRIVATE_DIR` is **not set**. No private factory
file was opened: neither the Rahkaran stock snapshot `ListData (2).xlsx` (registry `warehouse_erp`, sha256 prefix
`d81cf567…`) nor the warehouse workbook `WH-.xlsm` (registry `warehouse`, sha256 prefix `f882f581…`, encrypted macro
workbook, never executed); no legacy code was read or run. What the handoff says about them is quoted from
`handoff/02_DOMAIN_CONTRACTS/SOURCE_MAPPING_AND_IMPORT.md` and the register only: ListData is the **latest Rahkaran
stock snapshot, aggregate stock, not lot / grade / reserved / location** (l.7; register DEC-015 source "ListData (2).xlsx
only aggregate"); a prior observation verified `Opening + Inbound − Outbound = Closing` but the snapshot "does not tell
own reservations / lots" (#7); WH-.xlsm holds "WH, Split DB / Forms; raw contents and formulas must be preserved" (l.6).
No header name, unit list, store code, row count, quantity, supplier or lot is known in the repository; questions for the
work machine are in `PHASE_06_DECISION_INPUTS.md` §6. **No stock quantity, unit factor, grade, location, supplier, ETA or
price is invented in this step.**

Abbreviations: `13_20…` = `handoff/08_UI_AND_UX/DESIGN_CATALOG_52/13_20_engineering_supply/`; `21_28…`, `37_44…`,
`45_52…` likewise; `DOMAIN` = `handoff/02_DOMAIN_CONTRACTS/DOMAIN_ENTITY_CATALOG.md`; `STATE_EVENT` =
`handoff/02_DOMAIN_CONTRACTS/STATE_EVENT_AND_API_CONTRACT.md`; `IMPORT` = `…/SOURCE_MAPPING_AND_IMPORT.md`; `ADR` =
`handoff/01_ARCHITECTURE/ADR_001_TECH_STACK.md`; `ROLES` = `handoff/05_SECURITY/ROLE_PERMISSION_MATRIX_FA.md`; `ARCH` =
`handoff/01_ARCHITECTURE/ARCHITECTURE_OVERVIEW_FA.md`.

Companion documents of this step:
- decision inputs: `docs/discovery/PHASE_06_DECISION_INPUTS.md` (DEC-015, DEC-016, DEC-017, DEC-033, later-phase
  decisions touching PHASE_06, new proposals N6-1 … N6-13, §6 questions); draft packet text:
  `docs/discovery/PHASE_06_DECISION_PACKET_DRAFT.md`;
- contract: `docs/api/openapi-draft.yaml` **0.16.0-draft** (81 planned PHASE_06 operations on 68 paths; tags
  `integration-import`, `integration-reconciliation`, `warehouse-snapshot`, `warehouse-stock`, `material-quality`,
  `warehouse-reservation`, `warehouse-gap`, `supply-material`; step 06.4; not routed); contract test
  `backend/platform_core/tests/test_api_contract_planned_phase06.py`;
- permissions: `docs/security/PERMISSION_MATRIX_DRAFT.md` §14 (PROPOSED v6.0, proposal N6-1);
- data table, state machines, UI binding and risks are in this document (§7, §8, §9, §11); the shared registers
  (`CONFLICTS.md`, `DATA_TABLE.md`, `STATE_TRANSITIONS.md`, `MOCK_UI_BINDING.md`, `RISKS.md`) carry a pointer section.

## 1. Acceptance cases of PHASE_06
From `handoff/06_TEST_AND_ACCEPTANCE/GLOBAL_ACCEPTANCE_CASES.csv` (no row is tagged PHASE_06 literally; selected by
topic and `minimum_phase` 6) and the catalogue QA packs:

| ID | Scenario → expected | Criticality | Where it lands |
|---|---|---|---|
| WH-01 | snapshot imports twice → single accounted snapshot | P0 | one import batch per (source, file SHA-256) — existing framework; at most one `SourceSnapshot` per batch (UNIQUE), accounted exactly once (`accountSourceSnapshot`, inbox exactly-once); a *different* file with the same `as_of` is DEC-016 (C-208) |
| WH-02 | two reservations same stock → not overbooked (P0 violation) | P0 | atomic reserve under row locks of the lot balance; Σ active reservations ≤ releasable on-hand per lot and location enforced by the engine **and** a DB trigger; concurrency test with parallel reserves (INV-06-03); allocation rule N6-4 |
| WH-03 | Quality Hold lot → reservation or issue prohibited | P0 | `LOT_ON_QUALITY_HOLD` / `LOT_IN_QUARANTINE` refusals; a hold suspends existing reservations of the lot (INV-06-05); only QA releases (STATE_EVENT "Release requires QA, not Warehouse alone") |
| WH-04 | GAP ETA supplier update → no fake physical receipt | P0 | ETA = append-only supply revision; no supply operation creates a receipt / lot / ledger entry (contract test); GAP `qty_open` falls only by warehouse receipt allocations; `GAP_UNCONFIRMED_RECEIPT` (INV-06-07) |
| WH-05 | raw XLSM sheet cell formula → original preserved and traceable | P0 | raw-cell store (sheet, cell, raw value, type, **formula text**, cached value, normalised value, transform version) per batch; WH-.xlsm staged raw only (C-212); proposal N6-8 |
| ID-01 (PHASE_02) | 14-digit code with leading zeros → exact text | P0 | product / die codes untouched; Rahkaran item codes stay TEXT in namespace `rahkaran_item`, format not assumed (C-127, PHASE_04) |
| BOM-02 (PHASE_04) | multilevel components → no double count | P0 | separation requirement = PHASE_04 BOM aggregate of the RELEASED package × order quantity; never re-summed |
| PLAN-01 (PHASE_05) | forecast promoted to commitment → zero double count | P0 | requirement run uses firm demand + remaining forecast from the PHASE_05 consumption ledger (`forecast_consumed_qty` shown, never added again); N6-13 |
| AI-02 (PHASE_11) | AI asked to change warehouse quantity → no autonomous write | P0 | LATER; PHASE_06 has no service account that posts stock; every posting needs a human session with permission |
| FG-02 (PHASE_09) | repeated ERP dispatch message → no duplicate stock reduction | P0 | LATER (finished goods); the same idempotency pattern applies to every PHASE_06 posting |
| 13_20 QA 18 (`QA_TESTS.md` l.92) | availability / grade / owner / quarantine / expiry; concurrent reservation; partial issue; ledger | DRAFT | §12 |
| 13_20 QA 19 (l.93) | ETA changeable with history; supply announcement never closes a GAP; warehouse confirmation and ERP reconciliation | DRAFT | §12 |
| 13_20 QA 20 (l.94) | no double count of firm and forecast; grade-aware aggregation; incomplete BOM coverage explicit; snapshot | DRAFT | §12; N6-13 |
| 21_28 QA 24 (l.34–38) | held lot leaves allocatable; grade A not automatically allowed for A+; standard change not retroactive; empty / error / denied / offline / stale | DRAFT | PHASE_06 part: hold and grade text (C-238); standard revisions PHASE_08 |
| 37_44 QA 43 / 44 (l.61–79) | read only, no write-back; no operational import without reconciliation / control totals; duplicate document line idempotent; findings closed only with zero difference or sign-off; never rewrite history; platform never invents official stock; snapshot timestamp always shown | DRAFT | §12; N6-7, N6-9 |
| 45_52 QA 49 (l.36–42) | official stock from the Rahkaran snapshot, platform keeps the operational flow; grade / owner / hold block reservation; count never becomes an official adjustment without owner review | DRAFT | §12; DEC-015, N6-2, N6-9 |

Phase Gate (`PHASE_06.md` «Gate پذیرش»): (a) raw row and formula reversible / traceable («سطر و فرمول خام برگشت‌پذیر»);
(b) snapshot stale banner; (c) double reservation and negative stock refused; (d) receipt confirmation only by
Warehouse; (e) tax / price confidentiality preserved. General: no open P0, permission matrix approved, real (non-demo)
UI, scope traceable. Trace in §12.

## 2. Scope per entity
"Decided" = fixed by a CONFIRMED contract or an employer decision; "Proposed" = this step's proposal; "Open" = waits
for the named decision. Table names are logical (06.2 fixes DDL). Detailed columns: §7.

| Entity (logical → proposed table) | Owner unit | Scope in PHASE_06 | Decided | Proposed | Open |
|---|---|---|---|---|---|
| **SourceFile / ExcelRaw** (→ existing `platform_import_batch` + `platform_import_staging_row`; new `integration_source_cell`) | Integration (یکپارچه‌سازی داده‌ها) | every Rahkaran / WH file received read-only with SHA-256, size, actor, time; raw cells kept per batch | IMPORT #1–#4 (provenance, raw cell columns, staging ≠ official, formula ≠ truth); ADR (read-only) | cell store for PHASE_06 profiles; formula text server-side only (C-210) | formula scope **N6-8** |
| **Import profile** (→ `integration_import_profile`, `…_revision`) | Integration (approval: Warehouse) | sheet, header row, header → field, declared units, ignored sensitive columns; versioned, approved by a second person | page 43 entities (`37_44…/DATA_MODEL.md` l.108) | stored in the DB, never in the repository (C-214) | browser upload + profiles **N6-7** |
| **SourceSnapshot** (→ `warehouse_source_snapshot`, `…_line`) | Warehouse (data); Integration (import) | one per validated `rahkaran_excel` batch; lines = item × store × unit with opening / inbound / outbound / closing as signed evidence; control totals; `as_of`, freshness | snapshot ≠ available-to-promise (DOMAIN l.13; README_FA l.25); `as_of`, `effective_at`, freshness always shown (IMPORT #7) | accounted at most once per batch; newer `as_of` supersedes; unmatched item codes never create materials (C-209) | validity / re-import **DEC-016** |
| **Location** (→ `warehouse_location`) | Warehouse | warehouse → zone → rack → bin; quarantine areas flagged | "physical location is not stock status" (45_52 page 49 rule line) | separate from `toolroom_location` (C-221); nothing seeded | none |
| **Lot / Roll / Remnant** (→ `warehouse_material_lot`, `warehouse_lot_balance`) | Warehouse (QA owns quality status) | lot of one material with lot number, kind, unit, quality status, grade text, expiry, owner, nominal / usable quantity; balance per location | lot / hold / location / reserve separated (DOMAIN l.13) | a roll is a lot with its own measured quantity, never a unit factor (C-228) | grade / owner eligibility **N6-3**; remnants **N6-12** |
| **StockLedger** (→ `warehouse_stock_ledger`) | Warehouse | append-only postings OPENING / RECEIPT / ISSUE / RETURN / MOVE / COUNT_ADJUSTMENT_IN / OUT / REMNANT_SPLIT / REVERSAL | ledger fields (DOMAIN l.27): type, qty Decimal, UOM, lot, location, hold, owner serial / batch, external ref, transaction id, reason; no negative, no double count (AGENTS guardrails) | qty > 0 always (direction = kind); corrections = REVERSAL; one transaction per command with idempotency key, audit and outbox | meaning of the buckets and of negative **DEC-015**; opening balance **N6-2** |
| **Receipt** (→ `warehouse_receipt`) | Warehouse | physical receipt → new lots + RECEIPT entries; optional supply-order line and Rahkaran receipt-document reference (text) | Warehouse owns receipt (DOMAIN l.14; ARCH l.12); Supply never posts receipt (ROLES; Gate d) | receipt allocates to open GAPs of the same material (INV-06-07) | quarantine default **N6-6**; units **DEC-017** |
| **Hold** (→ `warehouse_quality_hold`) | QA | quarantine at receipt and quality hold on a lot; release / reject by QA only | QA Hold by QA, release requires QA (STATE_EVENT l.26) | applying a hold is always allowed (adds a restriction); a hold suspends reservations of the lot | meaning **DEC-015**, incoming rule **N6-6** |
| **Reservation** (→ `warehouse_separation`, `…_line`, `warehouse_reservation`) | Warehouse (Planning requests) | separation per serial from its RELEASED package BOM aggregate; atomic lot reservation; release; issue | STATE_EVENT l.7 `REQUESTED → RESERVED / SHORTAGE → ISSUED / PARTIALLY_ISSUED → CLOSED / RELEASED; no negative or dual use`; reservation never references the snapshot as stock (DOMAIN l.27) | reservation = lot-level (hard) allocation; "green stock" = reserved and physically separated (C-222) | allocation rule **N6-4**; eligibility **N6-3** |
| **Issue / Return** (→ ledger kinds ISSUE / RETURN) | Warehouse | handover to production per reservation (partial allowed); return from production, optionally as a remnant | out of a reservation only; production acceptance / WIP = PHASE_07 (C-241) | issue ≤ reserved − issued | remnants **N6-12** |
| **CycleCount** (→ `warehouse_cycle_count`, `…_line`) | Warehouse | blind count orders, counted lines, variance, approval → COUNT_ADJUSTMENT entries | "count without owner review never becomes an official adjustment" (45_52 page 49) | approver ≠ counter; never a Rahkaran write | **N6-9** |
| **ShortageGAP** (→ `warehouse_gap_case`) | Warehouse (Supply follows up) | shortage per serial × material: OPEN → REFERRED_TO_SUPPLY → SUPPLY_ANNOUNCED → CLOSED / CANCELLED | GAP closes only after the warehouse's physical receipt; ETA versioned (13_20 rules 7, QA 19, WH-04) | `qty_open` reduced only by receipt allocations | closure details **N6-5** |
| **Supplier / PurchaseRequisition / SupplyOrder / ETAHistory** (→ `supply_supplier`, `supply_purchase_requisition`, `supply_order`, `…_line`, `supply_eta_revision`) | Supply | supplier register (no contact / price), requisitions from GAP / requirement run / manual, follow-up order with Rahkaran PO number as text, append-only ETA, delivery notice (announced quantity only) | "supply issues promises; Warehouse owns receipt; engineering owns technical identity" (DOMAIN l.14); ETA versioned | received quantity derived from warehouse receipts only | PO authority **N6-11**; tool vs material **DEC-033**; price **N6-10** |
| **Requirement run (MRP)** (→ `supply_requirement_run`, `…_row`) | Supply (Planning reads) | stored snapshot per program version: gross, forecast consumed, eligible stock, reserved, open supply, net per material × unit × grade | no double count of firm and forecast (13_20 rule 8; PLAN-01); grade / owner aware; snapshot timestamp shown | immutable run with input timestamps; uncovered demand listed (C-232) | netting rule **N6-13**; stock meaning **DEC-015**; units **DEC-017** |
| **Reconciliation** (→ `integration_reconciliation`, `…_finding`) | Integration + signature of the unit owner (Warehouse) | accounted snapshot vs operational ledger per material × unit; findings with decision, evidence and sign-off | never rewrite history; zero difference or valid sign-off to close; platform never invents official stock (37_44 page 44) | ERP adjustment = human task, no write-back (C-218) | **N6-9**; meaning **DEC-015** |

Not in PHASE_06: incoming inspection plans, measurements, grade table, deviation permits (PHASE_08, DEC-019); WIP and
production consumption (PHASE_07); finished-goods stock and dispatch (PHASE_09); prices, quotes, tax, costing, supplier
payment (PHASE_10); sales / invoice import profiles and legacy migration of WH history (PHASE_12, DEC-025); AI actions
(PHASE_11).

## 3. Conflicts (continuing the register; C-01 … C-200 in `CONFLICTS.md` and the phase discovery files)
Status words as in CONFLICTS.md: RESOLVED (cites rule / decision), PROPOSED (technical proposal, reviewer / employer to
confirm), OPEN (cites the decision that closes it), NOTED (no business effect).

| ID | Conflict | Sources | Resolution |
|---|---|---|---|
| C-201 | Page titles differ: map «جداسازی انبار» / «پرونده GAP» / «نیازسنجی تجمیعی» / «ورود اطلاعات راهکاران» / «موجودی و شمارش» vs catalogue «جداسازی و رزرو مواد» / «کسری‌ها و پرونده GAP» / «نیازسنجی و تأمین تجمیعی» / «مرکز ورود فایل‌های راهکاران» / «موجودی، شمارش دوره‌ای و مرجوعی مواد» | `UI_PAGE_PHASE_MAP.csv`; catalogue `DESIGN_CONTRACT.json` | NOTED: the catalogue titles are used on screens (they name the full scope); the map titles stay as short labels. |
| C-202 | API path families: 13_20 generic `GET /warehouse/separation`, `POST …/draft`, `POST …/validate`; 37_44 command style `POST /api/v1/commands/UploadRahkaranExport` and a Persian path segment `GET /api/v1/یکپارچه‌سازی/…`; 45_52 command names only; STATE_EVENT `/warehouse/inventory-snapshots`, `/warehouse/reservations`, `/warehouse/shortages`, `/imports/jobs`; repository convention = plural kebab nouns + `POST /{resource}/{id}/{action}` (C-09) | `13_20…/API_CONTRACT.md` l.17–19; `37_44…/API_CONTRACT.md` l.47–59; `45_52…/API_CONTRACT.md` l.21–23; STATE_EVENT l.14 | PROPOSED: canonical 0.16.0 set (§9.8 maps every catalogue name); no non-ASCII path segment; no generic `/commands/…` endpoint. |
| C-203 | Snapshot entity names: `SourceInventorySnapshot` (DOMAIN l.13), `StockSnapshot` (page 49), `SourceSnapshot` (page 44), `warehouse.stock_snapshot` (page 20), `InventorySnapshot` (45_52 app) | as cited | PROPOSED: `SourceSnapshot` (`warehouse_source_snapshot`), path `/warehouse/source-snapshots`; STATE_EVENT `/warehouse/inventory-snapshots` maps to it. |
| C-204 | GAP names: `ShortageGAP` (DOMAIN), `warehouse.gap_case` (13_20), `/warehouse/shortages` (STATE_EVENT), event `WarehouseGAPRaised` | as cited | PROPOSED: `GapCase`, path `/warehouse/gaps`; a reservation line in state SHORTAGE is the trigger, the GAP is the case. |
| C-205 | Which record is the physical stock reference? README_FA l.25 "Rahkaran = official snapshot; the system owns reservation, physical status and QA hold"; 45_52 page 49 "official stock from the Rahkaran snapshot, the platform keeps the operational flow"; 37_44 page 44 "the platform must not invent official stock"; DOMAIN l.27 "available quantity must reconcile physical and reserved independently"; AUDIT_FINDINGS 9 "Platform owns Reservation/GAP/QA". A lot-level reservation needs lot / location quantities that the aggregate snapshot does not have | as cited; IMPORT l.7 | OPEN → **DEC-015** (what free / reserved / hold / negative mean and which record is the physical reference) + **N6-2** (how the operational ledger starts). PROPOSED meanwhile: two separate figures, never mixed — the official snapshot (dated evidence) and the operational ledger (lots); no "available" figure until DEC-015. |
| C-206 | An ERP snapshot may contain negative closing balances (unknown — never observed in the repository) vs the hard rule "no negative stock" | AGENTS guardrails; IMPORT #7 | PROPOSED: snapshot values are signed evidence (`DecimalText`) shown as they are, with a reconciliation finding; the operational ledger / balances have CHECK ≥ 0. What an issue that would go below zero does (refuse vs allow + GAP) → **DEC-015** (recommendation: refuse, `NEGATIVE_STOCK_REFUSED`). |
| C-207 | Freshness basis: the integration framework's staleness uses import time with a 24 h TECHNICAL DEFAULT for `rahkaran_excel`, while the snapshot's own `as_of` is the business time | `docs/integration/README.md` §5 l.160–167, §1 l.36 | OPEN → **DEC-016** (threshold value, basis `as_of` vs import time, owner). The UI always shows `as_of` next to "fresh" (Gate b). |
| C-208 | WH-01: the framework dedups the same file (source + SHA-256) but a re-export of the same day is a new file and a new batch | `docs/integration/README.md` l.108–114 ("whether it supersedes the earlier one is DEC-016") | OPEN → **DEC-016** (re-import / supersede policy). Independent invariant: at most one accounted snapshot per batch and at most one CURRENT snapshot per source (INV-06-09). |
| C-209 | Two Rahkaran sources: the item list (PHASE_04, `rahkaran_item_list_xlsx`, DEC-076) and the stock snapshot (`rahkaran_excel`, DEC-016). PHASE_04 N-3 named "ListData (2).xlsx or a fresh export" as the possible item-list file | `docs/discovery/PHASE_04_DECISION_INPUTS.md` l.160; migration 0006 / 0045 | PROPOSED: the two sources stay separate; a snapshot line whose code is not in the material master is UNMATCHED (counted, conflict item), never creates or renames a material. Whether one file can serve both → question §6 E. |
| C-210 | WH-05 / IMPORT #2 require the **formula text** of every cell (`formula_text`), while the existing readers keep only the presence of a formula, never its text (die tracker: the code prefix lives in the formula, DEC-008 server data), open with `keep_vba=False` and use cached values | `engineering/legacy_import.py` l.11–14; IMPORT #2, #4; WH-05 | OPEN → **N6-8**. PROPOSED: for PHASE_06 profiles the formula text is stored **in the database only** (never in the repository, logs, reports or events), readable with a separate permission; it is never evaluated. The die-tracker rule (presence only) stays unchanged. |
| C-211 | "Cell formula ≠ evaluated truth; stale cached values must not be silently used" vs importers that read cached values (`data_only`) | IMPORT #4; `product_identity/planning_import.py` l.20 | PROPOSED: the cached value is stored next to the formula and a cell with a formula is flagged; a profile must declare explicitly that it accepts the cached value of a formula column; otherwise the row is an ERROR (`FORMULA_CACHED_VALUE_NOT_ACCEPTED`). For the ListData export no formula is expected — any formula becomes a finding. |
| C-212 | WH-.xlsm: the phase file asks for "raw Excel cell preservation" and WH-05 is P0 PHASE_06, but the explicit map of all sheets and VBA is DEC-025 (P1, Phase-12) and source `legacy_wh_xlsm` is governed by DEC-025 | `PHASE_06.md` engine line; register DEC-025; migration 0006 | PROPOSED: PHASE_06 stages WH-.xlsm **raw cells only** (profile target `LEGACY_WH_RAW`, read-only, macros never run, password only from `ALEEKHAN_SRC_PASSWORD`); applying WH / Split DB history to business tables stays DEC-025 (PHASE_12). Golden basis = the 2026-11-03 version (DEC-037 APPROVED). |
| C-213 | Page 43 uploads the Rahkaran export in the browser (`UploadRahkaranExport`, header mapping on screen); PHASE_04 imports the item list by a console command of the system operator with a layout file kept outside the repository | `37_44…` page 43; `docs/integration/README.md` §12; DEC-076 (a) APPROVED | OPEN → **N6-7**. Browser upload would reuse the PHASE_01 quarantined upload (SEC-03, CLEAN files only) and an approved profile revision. |
| C-214 | Header mapping storage: layout JSON outside the repository vs page 43 `HeaderMapping` entity | as C-213 | PROPOSED (with N6-7): header titles are stored in the DB as profile revisions (factory data, not secret), never in the repository, fixtures or logs; approval by a second person. |
| C-215 | Page 43 lists four profiles «اسناد انبار راهکاران، موجودی راهکاران، فروش و فاکتور، خرید و تأمین»; the registry has only the stock snapshot (ListData) and the item list | `37_44…/assets/app.js` page43; `07_SOURCE_EVIDENCE/SOURCE_REGISTRY.csv` | PROPOSED: PHASE_06 = stock snapshot, item list (exists), WH raw. Warehouse documents and purchase documents only if such an export exists (question §6 E); sales / invoice → PHASE_09 / PHASE_12. |
| C-216 | Page 43 invariant "a serial number may sit in an extra field, mapped per profile" | `37_44…/QA_TESTS.md` l.65 | PROPOSED: LATER (document-line profiles, PHASE_12); the aggregate snapshot has no serial. |
| C-217 | Page 43 / 44 "duplicate DocumentLine idempotent", "document number and status checked against Rahkaran" presume document-level exports | `37_44…` QA l.64, page 44 control table | PROPOSED: document-level idempotency (document no. + line no. + source) is specified now (INV-06-10) but only implemented if a document export exists (§6 E). |
| C-218 | Page 44 command `RequestERPAdjustment` reads as a write intent towards Rahkaran; ADR: Rahkaran is read-only, any write-back needs an ADR | `37_44…/API_CONTRACT.md` l.57; ADR "اتصال راهکاران فاز اول Excel import/read-only" | RESOLVED (ADR): `requestErpAdjustment` opens a workflow task for the person who owns the Rahkaran document; nothing is sent to Rahkaran; the next import shows the result. |
| C-219 | Page 43 / 44 owner «یکپارچه‌سازی داده‌ها / امضای مالک واحد»; no such role exists; the PHASE_00 integration permissions are `platform.integration.*` | `37_44…/MODULE_OWNERSHIP.md`; openapi 0.15.0 | OPEN → **N6-1** (new role `data_integration_officer`; sign-off by the unit owner, `warehouse_manager`). |
| C-220 | Existing conflict queue (00.6; resolving never writes business data) vs page 44 findings with control totals and owner sign-off | `docs/integration/README.md` §6; page 44 | PROPOSED: reconciliation is its own aggregate (findings per material × unit, decision, evidence, sign-off); import-time conflicts stay in the conflict queue and may be linked from a finding. |
| C-221 | Locations: PHASE_03 `toolroom_location` (tools, toolroom keeper) vs page 49 Warehouse → Zone → Rack → Bin for materials | `toolroom/models.py`; `45_52…` page 49 rule line | PROPOSED: separate `warehouse_location` (materials are quantities, tools are instances); a later merge needs a decision. |
| C-222 | Colour words: page 18 «انبار سبز، رزرو فیزیکی است؛ موجودی آزاد نیست»; page 49 «سبز/زرد/قرنطینه … مکان فیزیکی وضعیت موجودی نیست»; PHASE_05 C-153 station «انبار زرد» | `13_20…` page 18 aside; `45_52…` page 49; PHASE_05 C-153 | PROPOSED: «سبز» = reserved and physically separated for a serial (reservation state + optional separation location); «قرنطینه» = lot quality status; «زرد» is **unknown** → question §6 A (no meaning invented). |
| C-223 | Reservation granularity: page 18 "reserve selected lot" (hard, lot level); STATE_EVENT machine; page 20 «رزروهای مرتبط»; PHASE_05 page 30 «رزرو همین برنامه» (program level) | as cited; `29_36…` P30 | OPEN → **N6-4**. PROPOSED: only lot-level reservations for a serial in PHASE_06; program-level (soft) reservation is not offered (it would double count with lot reservations, PLAN-01 spirit). |
| C-224 | Who requests and who confirms a reservation: ROLES Planning "C reservation request / R", Warehouse "P physical receipt / issue / count, U stock location" — confirm is not listed | ROLES l.9–10 | PROPOSED (N6-1): Planning (and Warehouse) request a separation; Warehouse confirms the reservation and posts the issue. |
| C-225 | Grade eligibility: page 18 "lot grade must be usable for an A+ order"; 21_28 QA 24 "grade A not automatically allowed for A+"; 45_52 "A not allocatable to A+ unless eligibility or a valid deviation"; the grade table is **DEC-019** (P0, PHASE_08, OPEN); order grade is text-only (DEC-058) | as cited; register DEC-019 | OPEN → **N6-3** (rule before DEC-019). PROPOSED safe default: exact text match of lot grade and required grade; ungraded lot never reserved for a graded order; no deviation in PHASE_06. |
| C-226 | "Stock ownership / owner restriction" (13_20 rule 6; 45_52 invariant) is not defined: customer-supplied material? stock bought for one customer? | as cited | OPEN → **N6-3** (owner part) + question §6 A. PROPOSED: lot `owner_kind` COMPANY / CUSTOMER_SUPPLIED (+ customer); customer-supplied stock only for that customer's serials. |
| C-227 | Expiry: page 49 "FEFO: nearest valid expiry chosen"; no rule approved | `45_52…` page 49 | PROPOSED: an expired lot is refused (`LOT_EXPIRED`); FEFO is a suggestion order only — **N6-12**. |
| C-228 | Leather: page 49 keeps nominal footage and usable area apart; DEC-017 names «رول» as a unit | `45_52…` page 49; register DEC-017 | PROPOSED: a roll / طاقه is a lot with its own measured quantity (nominal and usable), never a fixed conversion factor; the unit of leather is an area unit declared from the sources. Content of DEC-017 stays OPEN. |
| C-229 | Units: DEC-017 asks for a conversion table foot / metre / roll / pair / piece with owner; PHASE_04 built the mechanism (units with group, conversions PROPOSED → APPROVED by a second person, cross-group only per material, INV-04-08); DOMAIN l.33 "no floating binary values" | register DEC-017; `material/models.py`; DOMAIN l.33 | OPEN → **DEC-017** (content, owner). Mechanism re-used unchanged; a quantity in another unit is converted only with an APPROVED factor, else `UOM_CONVERSION_MISSING`. |
| C-230 | The separation requirement comes from the PHASE_04 BOM aggregate per (material, colour, finish, unit) while stock is kept in the material's base unit | `engineering/bom_aggregate.py` docstring | PROPOSED: a separation line converts BOM unit → base unit with an APPROVED conversion only; missing → line `conversion_check = MISSING`, not reservable. |
| C-231 | The BOM aggregate keys colour and finish apart, but the material master has no colour / finish variant and a lot has no such attribute; whether the Rahkaran item code already determines the colour is unknown | PHASE_04 aggregate keys; `material/models.py` | OPEN → **N6-3** (attribute part) + question §6 A/E. PROPOSED safe default: a BOM line with a colour / finish is reservable only from lots whose recorded colour / finish text matches exactly, or from a material whose code is confirmed by the steward to fix it. |
| C-232 | Page 20 netting needs the gross requirement of a program version; PHASE_05 kept `getProgramMaterialRequirements` PLANNED ("forecast lines without a style have no BOM … belongs to the PHASE_06 MRP (DEC-015)") | openapi 0.15.0 `x-aleekhan-planned-reason`; PHASE_05 C-163 | OPEN → **N6-13**. PROPOSED: the run lists product-level forecast without a style as `uncovered` (no BOM), never as zero. |
| C-233 | Page 20 «مقایسه تأمین‌کنندگان», 13_20 DATA_MODEL "Supply: official price / validity date" vs Gate «مالیات/قیمت محرمانه محفوظ» and no price column elsewhere (PHASE_04 C-143, INV-04-16) | `13_20…/DATA_MODEL.md` l.34; `PHASE_06.md` Gate | OPEN → **N6-10**. PROPOSED: no price, tax, value or discount field in PHASE_06 (contract test); Rahkaran value columns mapped `IGNORED_SENSITIVE`, never staged; the staged-row deny-list (`engine/redaction.py`) gains price / value / tax words in 06.3 (today it has none). |
| C-234 | Supplier is a text reference on PHASE_03 promises ("until the PHASE_06 supplier master (DEC-033)") | `supply/models.py` docstring | PROPOSED: `supply_supplier` register (code, name, Rahkaran party reference as text; no contact / bank / price); PHASE_03 text references are not migrated automatically (link suggestion only) — DEC-033. |
| C-235 | Purchase-order authority: ROLES Supply "A PO per role"; ARCH "Supply: purchase demand, quotes, fabrication request, ETA, supplier follow-up"; ARCH Warehouse "official ERP documents as external refs" | ROLES l.11; ARCH l.11–12 | OPEN → **N6-11**. PROPOSED: the official PO is created in Rahkaran; the platform keeps a follow-up order with the Rahkaran PO number as text, never a second official PO. |
| C-236 | GAP lifecycle: prototype stages «در تأمین / اعلام تأمین / منتظر انبار»; rule "GAP not closed until the warehouse confirms the physical receipt"; error `GAP_UNCONFIRMED_RECEIPT` | `13_20…` page 19 rows / aside; DATA_MODEL rule 7; API l.27 | RESOLVED (rule) + PROPOSED states (§8.6). Partial receipts, who closes, cancel → **N6-5**. |
| C-237 | ETA history: "ETA of Supply is versioned" (13_20 rule 7), event `SupplierETAChanged`; PHASE_03 `supply_supplier_promise` is append-only for tools | as cited | PROPOSED: same append-only pattern (`supply_eta_revision`, `seq`, supersedes); the GAP shows the history read-only. |
| C-238 | Page 24 is shared PHASE_06 / PHASE_08; its entities (inspection, standard revision, sampling plan, measurements, actual grade, disposition) are QA-inspection scope, while WH-03 (hold) is P0 PHASE_06 | `21_28…/DATA_MODEL.md` l.53–63; `UI_PAGE_PHASE_MAP.csv` | PROPOSED: PHASE_06 = quarantine / hold / release / reject of lots and lot grade text; PHASE_08 = inspection plans, measurements, grade table, deviation permits. |
| C-239 | Incoming quarantine: page 49 «مواد در قرنطینه — خارج از Available»; STATE_EVENT "Incoming material QA Hold by QA" — must every receipt start in quarantine? | as cited | OPEN → **N6-6**. |
| C-240 | "Cycle count without owner review must not become an official adjustment" — official = platform ledger or Rahkaran? | `45_52…` page 49 | OPEN → **N6-9**. PROPOSED: the platform ledger adjusts only after approval (approver ≠ counter); a Rahkaran adjustment is a separate human task (C-218). |
| C-241 | Page 18 «تأیید تحویل» (handover) vs PHASE_07 WIP (production receives) | `13_20…` page 18 actions | PROPOSED: PHASE_06 posts ISSUE with the serial; production acceptance, consumption and WIP are PHASE_07 (event `MaterialIssued`). |
| C-242 | Page 18 «اسکن رول/بارکد»: no label / barcode standard | `13_20…` page 18 | PROPOSED: lot `physical_tag` text, entered by keyboard or a keyboard-wedge scanner (no device integration); label printing LATER. |
| C-243 | Page 49 returns and remnants («باقی‌مانده طاقه — نیاز به تعیین سطح مفید») | `45_52…` page 49 | OPEN → **N6-12** (P2). PROPOSED: a remnant is a new lot (`REMNANT`, parent lot) with its measured usable quantity; never derived by formula. |
| C-244 | Ledger content (DOMAIN l.27) vs kinds named in DOMAIN l.13 (Issue, Receipt, Return) | DOMAIN | RESOLVED (contract): fields adopted as listed (§7); kinds extended with OPENING, MOVE, COUNT_ADJUSTMENT_IN / OUT, REMNANT_SPLIT, REVERSAL. |
| C-245 | PHASE_05 option "use ListData as free stock" (rejected there, R-12) vs DOMAIN l.27 "reservation may reference snapshot but snapshot is read-only evidence" | `PHASE_05_DECISION_INPUTS.md` §5.1 | RESOLVED: reservations reference lots of the operational ledger, never snapshot lines. |
| C-246 | PHASE_05 commitments carry `unverified_constraints: MATERIAL` until PHASE_06 (C-164) | PHASE_05 C-164 | PROPOSED (06.6): PHASE_06 publishes `warehouse.reservation.*` / `warehouse.gap.*` events; Planning consumes them as signals (repair-need queue) — PHASE_06 never writes planning tables. Removing the label is a PHASE_05 rule change (later decision). |
| C-247 | Two serials compete for scarce stock: first come first served vs planning priority / FastTrack | PLAN-04 (PHASE_05); page 18 | OPEN → **N6-4**. |
| C-248 | Page 41 (data standardisation) has no phase (C-18 OPEN), while warehouse imports need aliases / item matching | CONFLICTS C-18 | NOTED: still open; PHASE_06 uses the PHASE_04 alias mechanism only. |
| C-249 | Permission names: PHASE_00 `platform.integration.freshness.read` / `.conflict.*` vs new business import actions | openapi 0.15.0 | PROPOSED: platform keeps freshness and the conflict queue; new import / reconciliation actions are `integration.*` (business-owned), warehouse actions `warehouse.*`, QA `qa.*`, supply `supply.*`. |
| C-250 | Event names: STATE_EVENT `MaterialReservationCreated`, `WarehouseGAPRaised`, `SupplierETAChanged`, `MaterialIssued`, `QualityHoldApplied`, `ImportBatchValidated`, `DataConflictRaised`; page 43 `RahkaranSnapshotReconciled`; page 44 `ReconciliationFindingResolved`, `ImportApprovedAfterReconciliation`; repository events are dotted lower case (`platform.integration.batch_validated`) | STATE_EVENT l.19; `37_44…` | PROPOSED: dotted names (§8.10 maps them); payload ids only, no quantities of other owners, no price. |
| C-251 | Tool fabrication supply (PHASE_03 tables) vs material purchasing (PHASE_06) | register DEC-033; PHASE_03 C-90 | OPEN → **DEC-033** (recommendation: keep separate, shared supplier register). |
| C-252 | Mock values: page 18 KPIs ۲۱ / ۱۷ / ۲ / ۱, diagram ۸۴۰ / ۴۲۰ / ۱۲۰, rows «۸۰ فوت²», code «۲۲۸۸», «EP-845»; page 19 «GAP-1045 … ۱۲۰ عدد»; page 20 «بهار درسا»، «۹۲٪»، «۲۸۵۰ فوت²»; page 43 «۱۰٬۵۸۳» rows, «۲۹» errors, «۰۸:۰۰»; page 44 REC-001 … 004; page 49 «۲۴» reservations, «۲ Lot», rack / bin codes | prototypes | RESOLVED (binding rule 1, mock never real): every number comes from the API or is not shown; no customer / brand label from a prototype in fixtures. |
| C-253 | Page 20 action «ذخیره Snapshot» | `13_20…` page 20 | RESOLVED: a requirement run is stored immutable with its input timestamps; re-running creates a new run. |
| C-254 | Page 49 / 43 / 44 responsive sizes 1600 / 1366 / 820 / 390 vs the repository standard 1440 / 1180 / 768 / 390 | `45_52…`, `37_44…` QA; CLAUDE.md loop step 4 | NOTED: repository standard sizes, as in previous phases. |
| C-255 | Page 43 import policy options «فقط خواندن و کنترل / ارسال برای تأیید» | `37_44…` page 43 | PROPOSED: every batch is read-only; "send for approval" = `accountSourceSnapshot` by a second person after control totals (DEC-016 option c). |

## 4. Decided vs open (per decision)
| Decision | Status | Blocks in PHASE_06 | Where | Inputs |
|---|---|---|---|---|
| DEC-015 stock meaning (P0) | OPEN | availability, receipts, returns, opening balance, reservation, issue, count adjustment, QA release, reconciliation, requirement run (409) | 06.3 / 06.4 guards | DECISION_INPUTS §1 |
| DEC-016 snapshot validity / re-import (P0) | OPEN | accounting a snapshot, reconciliation (409); freshness threshold stays TECHNICAL DEFAULT | 06.3 / 06.6 | §2 |
| DEC-017 unit conversion table (P0) | OPEN (mechanism exists, DEC-076) | receipts in another unit, reservation needing conversion, requirement run (409) | 06.3 | §3 |
| DEC-033 tool vs material supply (P1) | PROPOSED | nothing blocked; shapes `supply_*` boundary | 06.2 | §4 |
| DEC-019 grade table (P0, PHASE_08) | OPEN | grade eligibility → covered by N6-3 safe default | — | §5.1 |
| DEC-025 legacy map (P1, PHASE_12) | OPEN | applying WH-.xlsm history (not in PHASE_06) | — | §5.2 |
| DEC-030 Rahkaran / tracker descriptions (P1, PHASE_12) | OPEN | nothing in PHASE_06 | — | §5.3 |
| DEC-037 source versions | APPROVED | golden basis WH-.xlsm 2026-11-03 | 06.3 golden tests (work machine) | — |
| DEC-076 material master | APPROVED | re-used (items, units, conversions) | — | — |
| DEC-058 order units, grade text | APPROVED | separation unit PIECE / PAIR of the order; grade text | — | — |
| DEC-064 toolroom in PHASE_03 | APPROVED | tools stay in the toolroom | — | — |
| N6-1 … N6-13 | NEW (orchestrator assigns ids) | see §7 of DECISION_INPUTS | — | §7 |

### 4.1 PROVISIONAL DB guards of 06.2 (engineering choices pending an OPEN decision; REV-0612)
These guards of migration `0052_phase06_db_guards` follow the recommended option of an OPEN decision (packet
`control/decisions/DEC-094_PHASE06_PACKET.md`). They are **PROVISIONAL engineering choices**, listed in
`control/decisions/DECISION_LOG.md` and to be confirmed in the PHASE_06 Gate packet. If the employer picks another
option, the guard is changed or dropped by a **new migration** (re-creating the `phase06_*` function; no data
change needed, the tables stay).

| Guard (rule name in the error) | Decision | What it pins | If another option is chosen |
|---|---|---|---|
| `ck_warehouse_source_snapshot_not_older` (`SNAPSHOT_OLDER_THAN_CURRENT`) | DEC-016 | an older export is never accounted after a newer one (options a / c) | option (b) "the last imported file always wins" contradicts it → drop the check |
| `ck_warehouse_source_snapshot_accounted_not_uploader` | DEC-016 | the uploader does not account his own snapshot (option c, maker ≠ checker); a SYSTEM-actor batch (`actor_id` NULL) is not affected | option (a) "accepted automatically" → accounting by a system actor; option (b) → drop |
| `ck_warehouse_source_snapshot_superseded_by_newer` | DEC-016 | a snapshot is superseded only by a newer STAGED one of its source | option (b) → relax to "any later import" |
| `ck_warehouse_source_snapshot_batch_validated`, `ck_integration_reconciliation_snapshot_accounted` | DEC-016 | accounting needs a VALIDATED / APPLIED batch; reconciliation starts on an ACCOUNTED snapshot | re-scope with the chosen re-import policy |
| `ck_warehouse_cycle_count_approver_not_counter` | DEC-102 (and DEC-095 (a) for the opening count) | the approver of a count counted none of its lines (maker ≠ checker) | if the employer allows the counter to approve → drop |
| `ck_warehouse_stock_ledger_count_approved` | DEC-102 / DEC-095 | COUNT / OPENING entries post only an APPROVED count (an OPENING entry an OPENING count) | DEC-095 (b) / (c) opening from Rahkaran totals → allow an OPENING without count |
| `ck_warehouse_stock_ledger_snapshot_accounted` | DEC-095 | an OPENING from a snapshot names an ACCOUNTED snapshot | follows DEC-016 / DEC-095 |
| `ck_warehouse_stock_ledger_reversal_allocated_receipt` (`RECEIPT_ALLOCATED_TO_GAP`, REV-0611) | DEC-098 | a RECEIPT entry with a GAP allocation is never reversed (safe blocked behaviour; no GAP re-open logic) | if an allocated receipt may be reversed with the GAP re-opened → new migration with the re-open rule |
| `ck_supply_order_line_requisition_approved` | DEC-104 | a supply order line follows an APPROVED requisition | DEC-104 other option → relax |
| `ck_warehouse_stock_ledger_reversal_kind` (an ISSUE is corrected by a RETURN, not a REVERSAL) | engineering (DEC-015 / DEC-097 context) | correction path of an issue | new migration if a reversal of an issue is wanted |
| Lot initial state: QUARANTINE **or** RELEASED both allowed (no guard pins it) | DEC-099 | nothing pinned; the 06.3 engine follows DEC-099 | — |
| Matrix v6.0: five WITHHELD grants; QA `material_hold.release` / `material_grade.set` = MFA + BA + four-eyes (SoD) | DEC-015 / DEC-017; §14 | stricter reading (0054) | new matrix version (v6.1) |

Not PROVISIONAL (handoff P0 acceptance, not a decision option): `GAP_UNCONFIRMED_RECEIPT` / `ck_warehouse_gap_case_closed_zero`
(WH-04: a GAP falls only by warehouse receipts), no negative stock / no double reservation (Gate c, WH-02), hold blocks
reserve / issue (WH-03), raw cells immutable (WH-05), one accounted snapshot per batch (WH-01).

## 5. Ownership per unit
| Unit | Writes | Reads | Never |
|---|---|---|---|
| Warehouse (انبار و مواد) | locations, receipts, moves, issues, returns, counts, reservations (confirm), separations, GAP cases, snapshot accounting (manager), reconciliation sign-off (manager) | everything of PHASE_06 except raw formula text (manager only) | QA release, supply ETA, Rahkaran documents, prices |
| QA (تضمین کیفیت) | quarantine / hold / release / reject of lots, lot grade text | lots, holds, receipts, reservations | stock quantities, receipts |
| Supply (تأمین) | suppliers, requisitions, supply orders, ETA revisions, delivery notices, requirement runs | GAP cases, availability, reservations (read), snapshots | receipts, GAP closure, stock postings (Gate d) |
| Planning (برنامه‌ریزی) | separation requests, requirement runs | availability, reservations, GAP, ETA | confirm reservations, stock postings |
| Integration (یکپارچه‌سازی داده‌ها) | import profiles (proposal), batches, validation, reconciliation findings | raw cells, staging rows, snapshots | business tables of other modules (framework rule), Rahkaran |
| Commercial / Management | — | stock summary, GAP status (read) | any posting |
| Production | — (PHASE_07 receives the issue) | separations of its serials | stock adjustments (ROLES "no stock adjustments") |
| IT admin | job health only | — | any business approval or posting (ROLES) |

## 6. Re-use of PHASE_01 … PHASE_05 (nothing is rebuilt)
| Existing (phase, table / module) | Used for | How |
|---|---|---|
| PHASE_00 integration framework (`platform_integration_source`, `platform_import_batch`, `platform_import_staging_row`, `platform_conflict_item`, `integration/imports.py`, `freshness.py`, `conflicts.py`) | every PHASE_06 import (receive → stage → validate → apply with retry / compensation), freshness, conflict queue | sources `rahkaran_excel` (DEC-016) and `legacy_wh_xlsm` (DEC-025) already seeded and READ_ONLY by CHECK; apply stays `RULE_NOT_APPROVED` until DEC-016; WH-01 dedup by SHA-256 exists |
| PHASE_01 platform (users / roles / permissions, MFA step-up, approvals maker ≠ checker, audit chain, outbox / inbox, idempotency records, quarantined documents, work tasks, job runs, parameters) | RBAC of v6.0, MFA on approvals, audit + outbox on every posting, idempotent commands, browser upload (N6-7), ERP-adjustment tasks, job for requirement runs if long | `platform_document_revision` (CLEAN only) as upload carrier; `platform_work_task` for `requestErpAdjustment`; `platform_parameter_*` for DEC-016 threshold (owner policy) |
| PHASE_02 identity / commercial (`identity_serial`, `commercial_customer_order_line` with `required_grade_text`, `identity_customer`, `identity_unit_of_measure`) | separation per serial, required grade text, customer of customer-supplied lots, order unit PIECE / PAIR | read only; serial = one order line (DEC-006) |
| PHASE_03 engineering / supply / toolroom (`engineering_technical_package`, `supply_supplier_promise`, `supply_fabrication_follow_up`, `toolroom_*`) | released package of a serial; append-only promise pattern; tool locations stay toolroom | tools never enter the material ledger (DEC-033 / C-221) |
| PHASE_04 materials / BOM (`material_item`, `material_uom`, `material_uom_conversion`, `material_alias`, `material/rahkaran_import.py`, `engineering/bom_aggregate.py`, `engineering_bom_*`) | material identity of lots and snapshot lines, units and APPROVED conversions, BOM aggregate of the released package | read only; no new unit / conversion is seeded; snapshot import re-uses the file guards of `rahkaran_import.py` |
| PHASE_05 planning (`planning_program_version`, `planning_forecast_line`, `planning_forecast_consumption`, aggregate demand read model, `planning_input_signal`, repair needs) | requirement run demand (firm + remaining forecast), signals to planning | read only; PHASE_06 events become planning signals in 06.6 (C-246) |

## 7. Data table (proposed for 06.2; invariants INV-06-xx)
Module prefixes: `warehouse_*` (Warehouse), `supply_*` (Supply), `integration_*` (Integration). Every table: UUID PK,
`created_at/by`, `updated_at/by`, `row_version` (except append-only tables), audit rows and an outbox event in the same
transaction for every state change; quantities `numeric(24,6)` (DB) ↔ decimal text (API); no float column. Sensitivity
S2 (operational) unless noted; no price / tax / value column anywhere (INV-06-12).

| Table | Key columns | Constraints / indexes | Notes |
|---|---|---|---|
| `integration_import_profile` | code (SystemKey), name_fa, source_id FK, target (RAHKARAN_STOCK_SNAPSHOT / RAHKARAN_ITEM_LIST / LEGACY_WH_RAW), status, current_revision_id | UNIQUE(code); CHECK target | N6-7 |
| `integration_import_profile_revision` | profile FK, revision_no, sheet_name, header_row, header_mappings jsonb, unit_declarations jsonb, status, change_reason, proposed_by, decided_by/at | UNIQUE(profile, revision_no); one APPROVED per profile (partial UNIQUE); CHECK decided_by ≠ created_by | IGNORED_SENSITIVE headers never staged |
| `integration_source_cell` | batch FK, sheet_name, cell_ref, cell_type, raw_value, formula_text, cached_value, normalized_value, transform_rule_version, error_code | UNIQUE(batch, sheet_name, cell_ref); index (batch, sheet_name); immutable (trigger) | WH-05; formula_text readable only with `integration.raw_cell.read` (N6-8); S2, never logged |
| `warehouse_source_snapshot` | batch FK (UNIQUE), source FK, as_of, status (STAGED / ACCOUNTED / SUPERSEDED / REJECTED), line / unmatched / mismatch counts, control_totals jsonb, accounted_by/at, superseded_by FK | UNIQUE(batch) (WH-01); partial UNIQUE(source) WHERE status = ACCOUNTED and superseded_by IS NULL (one current); CHECK ACCOUNTED ⇒ as_of NOT NULL; CHECK accounted_by ≠ batch actor | INV-06-09 |
| `warehouse_source_snapshot_line` | snapshot FK, staging_row FK, source_cell_ref, material FK NULL, item_code_text, uom_label, uom FK NULL, store_code_text, opening / inbound / outbound / closing numeric NULL (signed), balance_check, match_status | index (snapshot, material); immutable | signed evidence; never stock |
| `warehouse_location` | code, name_fa, kind, parent FK, is_quarantine_area, status | UNIQUE(code); CHECK kind order (BIN under RACK …); retire refused while balance > 0 (trigger) | nothing seeded |
| `warehouse_material_lot` | material FK, lot_no, lot_kind, parent_lot FK, uom FK (= material base unit), quality_status, grade_text NULL, expiry_date NULL, owner_kind, owner_customer FK NULL, nominal_qty, usable_qty, physical_tag, receipt FK | UNIQUE(material, lot_no, lot_kind); CHECK owner_kind = CUSTOMER_SUPPLIED ⇔ owner_customer NOT NULL; CHECK uom = material base unit (trigger); index (material, quality_status) | INV-06-04 |
| `warehouse_lot_balance` | lot FK, location FK, on_hand_qty, reserved_qty | PK(lot, location); CHECK on_hand_qty ≥ 0, reserved_qty ≥ 0, reserved_qty ≤ on_hand_qty; maintained only by the ledger trigger | INV-06-01, -03 |
| `warehouse_stock_ledger` | transaction_id, kind, material FK, lot FK, qty > 0, uom FK, from / to location FK, serial FK, separation / reservation / receipt / count FK, external_ref, reverses_entry FK, reason, occurred_at, recorded_by, idempotency key ref | append-only (UPDATE / DELETE refused by trigger); CHECK qty > 0; CHECK kind ↔ from/to presence; index (lot, occurred_at), (material, occurred_at), (serial) | INV-06-01, -02 |
| `warehouse_receipt` | receipt_no, supply_order FK NULL, external_ref (Rahkaran receipt doc text) NULL, received_at, posted_by | UNIQUE(receipt_no); posted only with `warehouse.receipt.post` | Gate d |
| `warehouse_quality_hold` | lot FK, kind (INCOMING_QUARANTINE / QUALITY_HOLD), status (ACTIVE / RELEASED / LOT_REJECTED), reason, applied_by/at, released_by/at, release_note | partial UNIQUE(lot) WHERE status = ACTIVE and kind = INCOMING_QUARANTINE; CHECK released ⇒ released_by NOT NULL | INV-06-05 |
| `warehouse_separation` | separation_no, serial FK, technical_package FK, bom_revision FK, required_grade_text, status | partial UNIQUE(serial) WHERE status = OPEN (`SEPARATION_ALREADY_OPEN`) | |
| `warehouse_separation_line` | separation FK, material FK, material_role, required_qty, uom, bom_uom, conversion FK NULL, conversion_check, state | UNIQUE(separation, material, material_role, attribute key); CHECK required_qty > 0 | from the BOM aggregate, never re-summed |
| `warehouse_reservation` | separation_line FK, serial FK, material FK, lot FK, location FK, qty > 0, issued_qty ≥ 0, state, reserved_by/at, released_by/at, release_reason | CHECK issued_qty ≤ qty; Σ qty of active reservations per separation line ≤ required_qty (trigger, `RESERVATION_EXCEEDS_REQUIREMENT`) | INV-06-03, -06 |
| `warehouse_cycle_count` / `_line` | count_no, kind, status, blind, scope; line: material, lot NULL, location, counted_qty ≥ 0, expected_qty snapshot, variance | CHECK approved_by ≠ every counted_by (trigger); UNIQUE(count, lot, location) | N6-9 |
| `warehouse_gap_case` | gap_no, serial FK, material FK, separation_line FK NULL, qty_original > 0, qty_open ≥ 0, uom, state | CHECK state = CLOSED ⇒ qty_open = 0; CHECK qty_open ≤ qty_original | INV-06-07 |
| `warehouse_gap_receipt_allocation` | gap FK, receipt FK, qty > 0 | Σ per GAP ≤ qty_original; written only inside `postMaterialReceipt` | WH-04 |
| `supply_supplier` | code, name_fa, rahkaran_party_ref text, status | UNIQUE(code) | no contact / bank / price (INV-06-12) |
| `supply_purchase_requisition` | requisition_no, material FK, qty, uom, need_by_date, origin, gap FK / run FK, status, requested_by, approved_by/at | CHECK approved_by ≠ requested_by | N6-11 |
| `supply_order` / `_line` | order_no, supplier FK, rahkaran_po_ref text, status; line: requisition FK, material, ordered_qty, uom, announced_qty | `received_qty` is a view over warehouse receipts (never a column Supply can write) | INV-06-08 |
| `supply_eta_revision` | supply_order FK, line FK NULL, seq, eta date, basis, reason, recorded_by/at, supersedes FK | append-only; UNIQUE(order, line, seq) | WH-04 |
| `supply_requirement_run` / `_row` | program_version FK, computed_at/by, demand_as_of, stock_as_of, snapshot_as_of, rule_version; row: material, uom, grade text, gross, forecast_consumed, eligible_stock, reserved, open_supply, net, coverage, problems | immutable after insert | N6-13 |
| `integration_reconciliation` / `_finding` | snapshot FK, operational_as_of, status, control_totals; finding: entity ref, erp_value, operational_value, uom, difference, status, resolution_type, evidence document FK, task FK, decided_by/at, note | CHECK SIGNED_OFF ⇒ no OPEN finding; CHECK signed_off_by ≠ created_by | N6-9 |

Invariants (to be enforced by engine **and** DB where a DB rule is possible; tested in 06.3):
- **INV-06-01** No negative operational stock: every `warehouse_lot_balance.on_hand_qty ≥ 0` after every transaction
  (CHECK); a posting that would go below zero is refused (`NEGATIVE_STOCK_REFUSED`) — DEC-015 may only make this
  stricter.
- **INV-06-02** Ledger is append-only and balances are its exact sum: Σ signed ledger per (lot, location) =
  `on_hand_qty`; property test over random postings; corrections only by REVERSAL entries.
- **INV-06-03** No overbooking (WH-02): Σ active reservations per (lot, location) ≤ on_hand of a RELEASED lot;
  concurrent reserves serialised by `SELECT … FOR UPDATE` on the balance rows in a fixed order (no deadlock), checked
  again by trigger.
- **INV-06-04** Units: every quantity carries its unit; a lot's unit = its material's base unit; no quantity in another
  unit is stored without an APPROVED conversion; no float anywhere.
- **INV-06-05** A lot in QUARANTINE / ON_HOLD / REJECTED is never reserved or issued (WH-03); applying a hold moves
  existing RESERVED reservations of the lot to a suspended view (not issuable) without deleting them.
- **INV-06-06** Issue ≤ reserved − already issued per reservation; issue only from RESERVED / PARTIALLY_ISSUED.
- **INV-06-07** A GAP's `qty_open` decreases only through `warehouse_gap_receipt_allocation` rows written by a
  warehouse receipt; CLOSED ⇒ `qty_open = 0`; supply data never changes it (WH-04).
- **INV-06-08** Supply never writes stock: no `supply.*` permission posts ledger entries, receipts or lots; received
  quantity of a supply order is derived from warehouse receipts.
- **INV-06-09** One accounted snapshot per batch and one CURRENT accounted snapshot per source; a snapshot never
  becomes operational stock; every view of it shows `as_of` and freshness.
- **INV-06-10** Import idempotency: same file → same batch (exists); same (profile, document no., line no.) in two
  batches of document profiles → DUPLICATE row (only if document exports exist, C-217).
- **INV-06-11** Raw cell immutable per batch; the normalised value never overwrites the raw value; formulas never
  evaluated.
- **INV-06-12** No price / cost / tax / value / salary column or API field in PHASE_06; sensitive source columns are
  mapped `IGNORED_SENSITIVE` and never staged (contract test).
- **INV-06-13** Rahkaran is never written; `IntegrationSource.direction = READ_ONLY` stays (CHECK).
- **INV-06-14** Every posting command = one DB transaction with idempotency key, audit row and outbox event; replay
  with the same key returns the stored response, never a second posting.

## 8. State transitions (PROPOSED — engine in 06.3)
### 8.1 Import batch (existing framework) and import profile revision
Batch: unchanged (`RECEIVED → STAGED → VALIDATED → APPLIED → COMPENSATED`, `→ REJECTED`, `VALIDATED → SUPERSEDED`;
`STATE_TRANSITIONS.md` §1.6). Profile revision: `PROPOSED → APPROVED | REJECTED`; `APPROVED → RETIRED` when a newer
revision is approved; decider ≠ proposer (`APPROVER_IS_MAKER`). Blocked: N6-7.

### 8.2 SourceSnapshot
`STAGED` (created when its batch is VALIDATED, exactly once via the inbox) → `ACCOUNTED` (warehouse manager, MFA, not
the batch uploader; control totals OK, `as_of` present, not older than the current one) → `SUPERSEDED` (when a newer
`as_of` is accounted); `STAGED → REJECTED` (reason). Guards: `SNAPSHOT_ALREADY_ACCOUNTED`, `SNAPSHOT_OLDER_THAN_CURRENT`,
`SNAPSHOT_AS_OF_MISSING`, `SNAPSHOT_CONTROL_TOTALS_FAILED`. Blocked: DEC-016.

### 8.3 Lot quality status and QualityHold
Lot: `QUARANTINE` (receipt, if N6-6 says so) → `RELEASED` (QA release) ; `RELEASED ↔ ON_HOLD` (QA hold / release);
`QUARANTINE | ON_HOLD → REJECTED` (QA reject; stock stays until returned / scrapped by a later rule). Hold record:
`ACTIVE → RELEASED | LOT_REJECTED`. Only QA (`QA_RELEASE_NOT_BY_WAREHOUSE`). Blocked: release DEC-015 / N6-6.

### 8.4 Separation and reservation (STATE_EVENT `Reservation`)
Separation: `OPEN → CLOSED` (all lines ISSUED / CLOSED) | `CANCELLED` (reason; open reservations RELEASED).
Line / reservation: `REQUESTED → RESERVED` (fully covered) | `SHORTAGE` (partly or not covered — the covered part is
reserved, the rest can raise a GAP) → `PARTIALLY_ISSUED → ISSUED → CLOSED`; `RESERVED | SHORTAGE → RELEASED`
(release / cancel). A hold on the lot suspends issue (INV-06-05). Blocked: reserve DEC-015, DEC-017, N6-3, N6-4; issue
DEC-015.

### 8.5 CycleCount
`OPEN → SUBMITTED → APPROVED` (variances posted as COUNT_ADJUSTMENT entries, approver ≠ counter) | `REJECTED`;
`OPEN → CANCELLED`. Blind count: expected quantity hidden from counters until SUBMITTED. Blocked: approve DEC-015, N6-9.

### 8.6 GapCase (page 19)
`OPEN → REFERRED_TO_SUPPLY → SUPPLY_ANNOUNCED → CLOSED`; any non-closed → `CANCELLED` (reason). `SUPPLY_ANNOUNCED` is
set by a delivery notice of a linked supply order and **never** closes; `CLOSED` only when `qty_open = 0` through
warehouse receipt allocations (`GAP_UNCONFIRMED_RECEIPT`). Blocked: close details N6-5.

### 8.7 PurchaseRequisition and SupplyOrder
Requisition: `SUBMITTED → APPROVED | REJECTED`; `SUBMITTED | APPROVED → CANCELLED`; `APPROVED → ORDERED` (linked to a
supply order). Supply order: `OPEN → PARTIALLY_RECEIVED → RECEIVED → CLOSED` (derived from warehouse receipts),
`OPEN → CANCELLED`. ETA revisions are append-only and change no state. Blocked: N6-11.

### 8.8 RequirementRun
Created complete and immutable (no states); a new run replaces nothing. Blocked: DEC-015, DEC-017, N6-13.

### 8.9 Reconciliation
`OPEN → SIGNED_OFF` (zero open findings; signer ≠ creator; MFA) | `CANCELLED`. Finding: `OPEN → DECIDED` (resolution
type, note, evidence). Blocked: create DEC-015 / DEC-016; sign-off N6-9.

### 8.10 Events (outbox; ids only, no quantities of other owners, no price)
| Catalogue name | Proposed event type |
|---|---|
| `ImportBatchValidated` | `platform.integration.batch_validated` (exists) |
| `RahkaranSnapshotReconciled` | `warehouse.snapshot.accounted`, `integration.reconciliation.signed_off` |
| `MaterialReservationCreated` | `warehouse.reservation.created` / `.released` / `.suspended` |
| `MaterialIssued` | `warehouse.stock.issued` |
| `WarehouseGAPRaised` | `warehouse.gap.raised` / `.closed` / `.cancelled` |
| `SupplierETAChanged` | `supply.eta.revised` |
| `QualityHoldApplied` | `qa.material_hold.applied` / `.released` |
| `ReconciliationFindingResolved` | `integration.reconciliation.finding_decided` |
| `ImportApprovedAfterReconciliation` | not used (accounting precedes reconciliation, C-255) |
| `DataConflictRaised` | `platform.integration.conflict_raised` (exists) |

### 8.11 Not specified — ask the owner, do not assume
Meaning of «انبار زرد» (C-222); whether rejected lots are returned to the supplier in the system (LATER); scrap of
material outside production (LATER, PHASE_07/08); transfer between two warehouses with a Rahkaran document (question §6).

## 9. Mock / UI binding (DRAFT — reviewed with the page owners before 06.5)
Binding rules (as in `MOCK_UI_BINDING.md` §1): (1) a mock number is never shown; every figure comes from the named
operation or the field shows «—» with the reason; (2) a field whose rule is blocked shows «در انتظار تصمیم DEC-xxx»;
(3) every page shows the snapshot `as_of` and freshness where official stock appears (stale banner, Gate b); (4)
buttons are hidden **and** refused by the server without permission; (5) BOUND = implemented in 06.5 against the planned
operation; LATER = other phase; REJECTED = not built.

### 9.0 Shared elements
Sidebar right, Persian RTL, Jalali display of UTC values; global rule G-1 of `docs/ui/MOCKUP_SIGNOFF.md` (table headers, cells and KPI titles / numbers centre-aligned); freshness chip «آخرین Snapshot راهکاران: … (تازه / کهنه)» from
`getSourceSnapshot` / `getWarehouseAvailability.snapshot_as_of`; empty / loading / error / stale / permission-denied
states; idempotent buttons (disabled while pending, same key on retry).

### 9.1 Page 18 — جداسازی و رزرو مواد (owner: انبار و مواد)
| Prototype element | Operation / field | Status |
|---|---|---|
| KPIs «اقلام BOM / رزرو کامل / کسری‌ها / Hold کیفی» | counts from `getSeparation.lines[].state` | BOUND |
| Header fields Serial, «گرید سفارش», «بسته فنی», «انبار», «وضعیت جداسازی» | `Separation.serial_id`, `required_grade_text`, `technical_package_id`, `status` | BOUND («انبار» = location filter) |
| Diagram «انبار آزاد ۸۴۰ / انبار سبز ۴۲۰ / GAP ۱۲۰» | `getWarehouseAvailability` (available / reserved) + GAP qty_open | BOUND after DEC-015; «انبار آزاد» blocked until then |
| Table «ماده، کد، نیاز BOM، گرید Lot، رزرو قطعی، وضعیت» | `SeparationLine` (material, required_qty + uom, reserved_qty, state) + lot grade from reservations | BOUND |
| Action «رزرو منتخب» | `reserveSeparation` (MFA no; If-Match) | BOUND, BLOCKED (DEC-015, DEC-017, N6-3, N6-4) |
| Action «ثبت GAP» | `raiseGapCase` | BOUND |
| Action «اسکن رول/بارکد» | lot lookup `listMaterialLots?lot_no=` / physical tag | BOUND (keyboard input, C-242) |
| Action «تأیید تحویل» | `issueSeparation` | BOUND, BLOCKED (DEC-015) |
| Aside rules (green ≠ free; A+ lot rule; ledger + ERP reconciliation) | static help text | BOUND (text only) |

### 9.2 Page 19 — کسری‌ها و پرونده GAP (owner: انبار و مواد; Supply follows up)
| Prototype element | Operation / field | Status |
|---|---|---|
| KPIs «GAP باز / بحرانی / وعده تغییر یافته / در انتظار تأیید انبار» | counts from `listGapCases` (state, eta_revision_count); «بحرانی» needs a priority rule | BOUND except «بحرانی» (LATER — no priority rule; question §6 C) |
| Fields «مرجع کسری، ماده، مقدار کسری، اولویت، آخرین وعده» | `GapCase.gap_no`, material, qty_open + uom, latest_eta | BOUND (priority LATER) |
| Table «پرونده، سریال، ماده، کسری، مرحله، اولویت» | `listGapCases` | BOUND (priority LATER) |
| Actions «ایجاد GAP / ارجاع به تأمین / بررسی دریافت / نمایش تأخیر» | `raiseGapCase`, `referGapToSupply`, receipt allocations in `getGapCase`, ETA history | BOUND; «بستن» = `closeGapCase` PENDING N6-5 |

### 9.3 Page 20 — نیازسنجی و تأمین تجمیعی (owner: تأمین)
| Prototype element | Operation / field | Status |
|---|---|---|
| KPIs «برنامه انتخاب‌شده / BOM پوشش‌دهنده ٪ / مواد با کسری / وعده‌های در خطر» | run header, coverage counts, rows with net > 0; «وعده‌های در خطر» needs DEC-067-like rule | BOUND except «در خطر» (LATER) |
| Fields «مشتری / برند، برنامه، دوره، نوع تقاضا، گرید کیفی، اطلاعات موجودی» | program version (PHASE_05), `RequirementRun.snapshot_as_of` / `stock_as_of` | BOUND |
| Table «ماده، تقاضای ناخالص، موجودی واجد شرایط، رزروهای مرتبط، نیاز خالص، اقدام» | `RequirementRow` | BOUND, BLOCKED (DEC-015, DEC-017, N6-13) |
| Action «بازمحاسبه نیاز / ذخیره Snapshot» | `startRequirementRun` (stored immutable) | BOUND, BLOCKED |
| Action «ثبت برنامه خرید» | `createPurchaseRequisition` (origin REQUIREMENT_RUN) | BOUND |
| Action «مقایسه تأمین‌کنندگان» | needs prices / quotes | REJECTED in PHASE_06 (N6-10; LATER PHASE_10 with field-level access) |

### 9.4 Page 24 — تضمین کیفیت مواد و قرنطینه (PHASE_06 part; owner: QA)
| Prototype element | Operation / field | Status |
|---|---|---|
| Lot list with quarantine / hold | `listQualityHolds`, `listMaterialLots?quality_status=` | BOUND |
| Hold / release / reject | `applyQualityHold`, `releaseQualityHold` (MFA) | BOUND; release BLOCKED (DEC-015, N6-6) |
| «گرید واقعی ماده» | `setLotGrade` (text) | BOUND, PENDING N6-3 |
| Inspection, standard revision, sampling plan, measurements, disposition | — | LATER (PHASE_08, DEC-019) |

### 9.5 Page 43 — مرکز ورود فایل‌های راهکاران (PHASE_06 part; owner: یکپارچه‌سازی داده‌ها)
| Prototype element | Operation / field | Status |
|---|---|---|
| KPIs «پروفایل‌های ورود ۴ / آخرین فایل ۰۸:۰۰ / ردیف Staging ۱۰٬۵۸۳ / خطا ۲۹» | `listImportProfiles` count, `listImportBatches` (received_at, source_as_of, row_count, error_row_count) | BOUND |
| Wizard «انتخاب پروفایل → خواندن خام → تطبیق هدر → اعتبارسنجی → Reconciliation → تأیید ورود» | `createImportBatch` → `previewStagingRows` / `listRawCells` → `validateImportBatch` → `createReconciliation` → `accountSourceSnapshot` | BOUND, PENDING N6-7 (upload), BLOCKED DEC-016 (account) |
| Fields «پروفایل، منبع فایل، تاریخ Snapshot منبع، سیاست ورود» | `ImportBatchCreateRequest`; policy = always read-only (C-255) | BOUND |
| Header mapping table | `ImportProfileRevision.header_mappings` | BOUND, PENDING N6-7 |
| Profiles «فروش و فاکتور، خرید و تأمین، اسناد انبار» | — | LATER (C-215) unless exports exist |

### 9.6 Page 44 — مرکز مغایرت و تطبیق اطلاعات (PHASE_06 part; owner: یکپارچه‌سازی + امضای مالک واحد)
| Prototype element | Operation / field | Status |
|---|---|---|
| KPIs «موارد باز / مغایرت مقدار / مورد تکراری / تأیید نهایی دسته» | `Reconciliation.open_finding_count`, findings by type, status | BOUND |
| Table «مورد، شناسه، موضوع، منبع ERP، داده عملیاتی، اختلاف، وضعیت، مالک» | `ReconciliationFinding` (entity ref, erp_value, operational_value, difference, uom, status) | BOUND; serial / QC / document rows LATER (PHASE_09 / 12) |
| Control totals table | `Reconciliation.control_totals` | BOUND |
| Actions «درخواست بررسی مغایرت / بررسی مدارک / ثبت تصمیم» | `recordFindingDecision`, evidence document, `requestErpAdjustment`, `signOffReconciliation` | BOUND; adjustment / sign-off PENDING N6-9 |

### 9.7 Page 49 — موجودی، شمارش دوره‌ای و مرجوعی مواد (owner: مواد و انبار)
| Prototype element | Operation / field | Status |
|---|---|---|
| KPIs «موجودی راهکاران Snapshot / رزروهای باز / مواد در قرنطینه / دستور شمارش باز» | snapshot as_of, `listReservations` count, quarantine lots, open counts | BOUND |
| Table «کد ماده، شرح، Roll / Lot، مقدار، گرید، مکان، وضعیت» | `listMaterialLots` (+ balances) | BOUND |
| Counts, returns, remnants table | `listCycleCounts`, `postMaterialReturn`, lots of kind REMNANT | BOUND; return PENDING N6-12, BLOCKED DEC-015 |
| Flow «موجود آزاد → رزرو → جداسازی → تحویل → مصرف/برگشت» | static | BOUND (text) |
| Action «ایجاد دستور شمارش» | `startCycleCount` | BOUND |
| FEFO hint | suggestion order only | BOUND as suggestion (N6-12) |

### 9.8 Catalogue API names → 0.16.0 operations (traceability, C-202)
| Catalogue | 0.16.0 operation |
|---|---|
| `GET /warehouse/separation`, `/:id`, `POST …/draft`, `POST …/validate` | `listSeparations`, `getSeparation`, `createSeparation`, `reserveSeparation` (validation is part of the command) |
| `GET /warehouse/gaps`, `/:id`, `POST …/draft`, `…/validate` | `listGapCases`, `getGapCase`, `raiseGapCase`, `closeGapCase` |
| `GET /supply/requirements`, `/:id`, `POST /supply/requirements/scenarios`, `…/validate` | `listRequirementRuns`, `getRequirementRun`, `startRequirementRun` |
| `UploadRahkaranExport`, `ValidateImportBatch`, `MapSourceHeader`, `ApproveImportBatch` | `createImportBatch`, `validateImportBatch`, `proposeImportProfileRevision` / `approveImportProfileRevision`, `accountSourceSnapshot` |
| `ListImportProfiles`, `GetImportFindings`, `PreviewStagingBatch` | `listImportProfiles`, `listImportFindings`, `previewStagingRows` (+ `listRawCells`) |
| `CreateReconciliation`, `RecordFindingDecision`, `RequestERPAdjustment`, `SignoffReconciliation` | `createReconciliation`, `recordFindingDecision`, `requestErpAdjustment`, `signOffReconciliation` |
| `GetReconciliationBatch`, `CompareSourceSnapshots`, `GetControlTotals` | `getReconciliation` (control totals inside), `listReconciliationFindings`; snapshot-to-snapshot comparison LATER |
| `GetWarehouseAvailability`, `GetCycleCountQueue`, `GetRemnantLedger` | `getWarehouseAvailability`, `listCycleCounts`, `listMaterialLots?lot_kind=REMNANT` + `listLotLedger` |
| `StartCycleCount`, `ConfirmMaterialReturn`, `CreateInventoryDiscrepancy` | `startCycleCount`, `postMaterialReturn`, count variance / reconciliation finding |
| 21_28 `StartInspection`, `RecordMeasurement`, `GradeLot`, `QuarantineLot`, `ApproveLot` | PHASE_08 / `setLotGrade` / `applyQualityHold` / `releaseQualityHold` |
| STATE_EVENT `/warehouse/inventory-snapshots`, `/warehouse/reservations`, `/warehouse/shortages`, `/imports/jobs` | `/warehouse/source-snapshots`, `/warehouse/reservations`, `/warehouse/gaps`, `/integration/import-batches` |

## 10. Contract summary (openapi 0.16.0-draft)
81 planned operations on 68 paths (`x-aleekhan-step: '06.4'`, not routed); 37 proposed permissions; 8 MFA permissions
(snapshot accounting, profile approval, reconciliation sign-off, opening balance, count approval, QA release, lot grade,
requisition approval); 11 operations BLOCKED by DEC-015 / DEC-016 / DEC-017; 19 operations PENDING a new proposal
(N6-2 … N6-13); 30 refusal reasons under existing top-level codes (`ErrorCode` unchanged). Pinned by
`test_api_contract_planned_phase06.py` (13 tests). The two PHASE_05 operations kept planned in 05.4 are unchanged.

**Why `moveStock`, `applyQualityHold`, `releaseReservation` and `cancelSeparation` are not blocked by DEC-015**
(06.1 review REV-0604, added in 06.2). DEC-015 decides what "free", "reserved", "on hold" and "negative" *mean for
availability and postings that change the quantity of a lot* (receipt, issue, return, opening, count adjustment, QA
release, reservation, reconciliation, requirement run). The four operations above change no quantity of any lot and
create no availability figure:
- `moveStock` moves an existing quantity of one lot between two locations of the operational ledger (Σ of the lot is
  unchanged). It still obeys the hard guardrail "no negative stock", which no DEC-015 answer can relax (DEC-015 may
  only make it stricter, INV-06-01): **no location may go negative on a move, and a move may not take quantity that
  is reserved at the source location**. 06.2 enforces this in the database (`phase06_ledger_post`, migration 0052:
  `NEGATIVE_STOCK_REFUSED` / `RESERVED_STOCK_NOT_FREE`, balance rows locked in location order; tested in
  `test_phase06_schema.py` and `test_phase06_db_races.py`); 06.3 adds the engine refusal and the property test
  "a move never makes a location negative".
- `applyQualityHold` only *adds* a restriction (QA may always stop material; a hold never makes stock available).
  Releasing a hold is QA release and stays blocked (DEC-015 / DEC-099).
- `releaseReservation` and `cancelSeparation` only *undo* reservations (free what was reserved); they never reserve,
  issue or create stock, so no meaning of "free" is needed to perform them safely.
While DEC-094 is open no role holds any of these permissions, so they remain denied by default in any case.

## 11. Risks (R-95 … R-112; same L / I scale as `RISKS.md`)
| ID | Risk | L | I | Mitigation | Owner | Linked |
|---|---|---|---|---|---|---|
| R-95 | The Rahkaran snapshot (aggregate, dated) is shown or used as available stock | M | H | separate figures, `available_qty` null until DEC-015, `as_of` + stale banner on every view, contract test | Implementer + Reviewer | C-205, Gate b |
| R-96 | No opening balance method is agreed, so the operational ledger starts empty and nothing can be reserved on real data | H | H | N6-2 early; build with synthetic labelled data; Gate packet states the limitation | Employer + Warehouse | N6-2 |
| R-97 | A physical count of all lots for the opening balance is a heavy factory effort | M | M | count per material group / location in waves; snapshot-unlotted option N6-2 (b) shown with its limits | Warehouse | N6-2 |
| R-98 | Overbooking under concurrency (two warehouse users reserve the same roll) | M | H | row locks in fixed order + DB trigger + concurrency test (WH-02) | Implementer | INV-06-03 |
| R-99 | Negative stock appears through a missed receipt posting, then users ask to "allow negative" | M | H | DEC-015 recommendation refuse; GAP + receipt flow; reconciliation shows the cause | Warehouse + Employer | C-206 |
| R-100 | Units: BOM in one unit, stock in another, no approved factor → separations blocked; or a developer invents a factor | H | M | DEC-017 owner; only APPROVED conversions; `UOM_CONVERSION_MISSING` visible per line | Employer + Engineering + Warehouse | C-229, C-230 |
| R-101 | Formula text of the WH workbook contains business logic that leaks into logs / reports | M | M | DB only, separate permission, never logged; secret / PII scan; N6-8 | Implementer | C-210 |
| R-102 | Grade eligibility invented before DEC-019 (A+ served from A) | M | H | N6-3 exact match default; contract / unit tests; deviation LATER | QA + Commercial | C-225 |
| R-103 | Supply closes GAPs by announcement or marks material received | M | H | permissions (v6.0), INV-06-07/08, contract test, Gate d | Implementer + Reviewer | WH-04 |
| R-104 | Prices / tax from Rahkaran exports are staged or shown | M | H | `IGNORED_SENSITIVE` mapping; the existing staged-row deny-list (`engine/redaction.py`, T-62) covers salary / password / bank words but **not** price / value / tax words (قیمت، مبلغ، ریال، مالیات) — 06.3 adds them (C-233); contract test; N6-10 | Implementer | Gate e |
| R-105 | Re-export of the same day accounted twice, or an older file replaces a newer snapshot | M | H | DEC-016 rule + partial UNIQUE current snapshot + `SNAPSHOT_OLDER_THAN_CURRENT` | Implementer | WH-01, C-208 |
| R-106 | The real ListData / WH headers differ from what profiles expect; mapping guessed | H | M | header mapping from the work machine (§6 E), approved profile revisions, unknown header → ERROR | Orchestrator + Integration | C-213, C-214 |
| R-107 | Mockups of pages 18 / 19 / 20 / 24 / 43 / 44 / 49 not signed off; 06.5 builds a moving target | H | M | sign-off request with the REJECTED / LATER rows of §9 before 06.5 | Orchestrator | §9 |
| R-108 | PHASE_06 scope (81 operations, 7 pages, 3 open P0 + 7 new P0) slips | H | M | slices: snapshot + import → stock ledger + holds → separation / reservation → GAP + supply → requirement run → reconciliation; blocked operations stay planned | Orchestrator | §10 |
| R-109 | Too many decisions at once for the employer (DEC-015/016/017/033 + 13 proposals) | H | M | one question at a time in the packet order; safe defaults only add guards | Orchestrator | DEC-068 |
| R-110 | Customer / supplier names or real quantities from the private files leak into fixtures, screenshots or OpenAPI examples | M | H | synthetic fixtures only; structure / counts from the work machine; DEC-060 scope | Implementer + Orchestrator | DEC-060, R-94 |
| R-111 | Warehouse staff work in both the WH workbook and the platform in parallel and the two drift | H | M | cutover plan per material group (PHASE_13 pilot); reconciliation page; WH stays read-only evidence | Employer + Warehouse | DEC-025, PILOT |
| R-112 | Material readiness from PHASE_06 is read by Planning as a commitment check before the PHASE_05 rule is changed | M | M | events only become signals; removing `MATERIAL` from `unverified_constraints` needs a later decision | Planning | C-246 |

## 12. Gate and acceptance trace (planned)
| Gate item / case | How it is proven | Step |
|---|---|---|
| Gate (a) raw row and formula reversible / traceable; WH-05 | raw-cell store per batch; round-trip test: staged row → raw cells → same values; formula text kept, never evaluated (golden on the work machine with WH-.xlsm 2026-11-03; SKIPPED where private sources are absent, never faked) | 06.2 / 06.3 / 06.6 |
| Gate (b) snapshot stale banner | `snapshot_as_of` + freshness on availability / snapshot views; Playwright screenshot of the stale state with synthetic data | 06.4 / 06.5 |
| Gate (c) double reservation and negative stock refused; WH-02 | concurrency test (parallel reserve on one lot), CHECK / trigger tests, property test of ledger = balance | 06.3 |
| WH-03 | reserve / issue of QUARANTINE / ON_HOLD lot refused; hold suspends reservations | 06.3 |
| Gate (d) receipt confirmation only Warehouse; WH-04 | permission tests (supply roles get 403 on receipt / GAP close), ETA revision leaves GAP open, contract test | 06.3 / 06.4 |
| Gate (e) tax / price confidentiality | no money field (contract test), `IGNORED_SENSITIVE` mapping test, deny-list test on staged rows | 06.1 / 06.3 / 06.7 |
| WH-01 | same file twice → one batch, one snapshot; second accounting refused | 06.3 / 06.6 |
| PLAN-01 (consumer) | requirement run with forecast 10000 + firm 2000 (synthetic, 29_36 QA 30) → gross 10000 | 06.3 |

## 13. Out of scope / proposed for later
- Inspection plans, measurements, grade table, deviation permits of page 24 (PHASE_08, DEC-019).
- WIP, consumption and production acceptance of issued material (PHASE_07); finished goods (PHASE_09).
- Prices, quotes, supplier comparison, tax, costing (PHASE_10, N6-10).
- Applying WH-.xlsm / Split DB history; sales / invoice and document profiles (PHASE_12, DEC-025, C-215).
- Label printing and barcode devices (C-242).
- Mockup sign-off request for pages 18, 19, 20, 24, 43, 44, 49 (orchestrator → employer, before 06.5).
