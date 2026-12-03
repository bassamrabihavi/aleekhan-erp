# PHASE_03 / 03.1 — Decision packet inputs (DRAFT): DEC-007, DEC-008, DEC-009, DEC-029

Status: DRAFT inputs for the orchestrator, who writes the Persian packets in `control/decisions/` after reading the
private sources himself. Nothing here decides anything. Every recommendation is labelled **«فقط پیشنهاد»** (proposal
only). Register rows: `handoff/11_PROJECT_MANAGEMENT/DECISION_REGISTER.csv` l.8–10 (DEC-007/008/009) and l.30 (DEC-029).
Conflicts referred to (C-77 … C-103) are in `docs/discovery/PHASE_03_DISCOVERY.md` §3.

No private file was opened for this document. §7 lists exactly what must be read there (sheet/column names and
questions only — no values are to be copied into the repository, DEC-028/DEC-046/DEC-060).

---

## 1. DEC-007 (P0) — where and how a die candidate enters the die tracker
**Question.** When the DXF extraction finds candidates, how does a candidate become a row of the «جدول پیگیری تیغه»
(the place where the 14-digit code and the Rahkaran description are handled), and who does it?

**What the handoff says**
- Employer-confirmed flow: DXF → candidates → recorded/reviewed in the tracker with the source file and the matching
  tool; repeated operations must not create untraced duplicates; the tracker is where the code and Rahkaran
  description are received/allocated "per the current process"; the parser never creates a code or stock
  (`02_DOMAIN_CONTRACTS/DIE_AND_ENGINEERING_PROCESS.md` steps 1–5).
- Special precedence rule: the goal is "DXF → record in the tracker → code/description in the tracker"; the exact
  table match must be tested on a real sample (`00_START_HERE/DECISION_AND_PRECEDENCE.md` l.13).
- The legacy script has no tracker writer: the Blade List branch is missing, `component_list` is commented and
  undefined (`die_legacy_audit_v1/SOURCE_BEHAVIOR_FA.md` l.5, 10; `KNOWN_GAPS_FA.md` K-01, K-02;
  `LEGACY_DIE_EXCERPTS.txt` l.103–104, 136–137).
- "Tool follow-up DXF → DieCandidate → tracking file is a separate stage" (`SOURCE_MAPPING_AND_IMPORT.md` §8).
- A script for "scan the day folder and move to the tracker" was not found; page 7 names `final Pc.py` as not a proven
  replacement (`07_08_die_extract_registry/index.html` page 7 section 5; `09_10…/README_FA.md` l.19) — C-83.
- Earlier Gate-0 proposal: "a real sample (DXF ← tracker row) from engineering is needed"
  (`control/decisions/DECISION_PROPOSALS_GATE0_FA.md` l.135).
- Contract machine `EXTRACTED → TRIAGED → LINKED_TO_TRACKER → CODE_PENDING → ERP_MATCHED → ENGINEERING_APPROVED →
  TOOL_READY` (`STATE_EVENT_AND_API_CONTRACT.md` l.6) vs target workflow with approval before coding
  (`TARGET_CONTRACT_FA.md` l.17) — C-78.

**Options**
| Option | What happens | Consequences |
|---|---|---|
| A — the system becomes the tracker | The latest tracker is imported once (read-only legacy rows with provenance). From go-live, triage of a candidate creates a tracker entry **inside the system** (one entry per approved die identity, linked to candidate(s), DXF hash, product/style). Excel tracker frozen after a parallel-run period. | One source of truth, web-only (DEC-002), audit and dedup by design. Needs a cut-over date and the engineering team's acceptance; the Rahkaran item still has to be created manually from an export. Parallel-run period needs a reconciliation report. |
| B — Excel tracker stays master | The system only exports candidate rows (preview file) for manual entry into the Excel tracker and periodically re-imports the tracker to link rows (snapshot, staleness shown). | No process change for engineering. Two-way manual copying, stale links, duplicate risk (T06/T09 harder), the Gate "latest tracker linkage" depends on import timing; no write to Excel ever (K-08). |
| C — hybrid (staged) | As A for **new** dies; legacy rows stay imported evidence and are matched one by one (suggestion + confirmation); Excel kept read-only for history. | Same benefits as A without a big-bang migration; matching of old rows takes engineering time; needs the column contract (DEC-008) before the first import. |

**Recommendation «فقط پیشنهاد»:** C. It follows the confirmed flow (the tracker step stays a separate stage with its
own record), avoids writing to Excel, and lets old rows be matched with provenance instead of being re-typed. The
candidate machine keeps the contract enum, but code and readiness are tracked on the die (C-78).

**What is blocked by it:** `linkDieCandidateToTracker`, `issueDieCode`, candidate states from LINKED_TO_TRACKER on,
creation of system tracker entries, the PHASE_03 Gate item "latest tracker linkage". Not blocked: extraction, triage
(REJECT / MATCH_EXISTING / PROPOSE_NEW / NEEDS_INFO), die identity and revisions, the read-only tracker import as
staging (dry run).

**Questions for the employer/engineering (beyond the private-source facts of §7):** one tracker row per die or per
(die, product)? Is there a script or macro that writes into the tracker today (C-83)? Who types the Rahkaran item
today (engineering or the Rahkaran owner)? May a candidate be linked to an existing tracker row of another product
(shared die, K-11)?

---

## 2. DEC-008 (P0) — tracker columns and the rule for the 14-digit die code and the Rahkaran description
**Question.** Which tracker sheets/columns are authoritative for the die code, the Aleekhan description and the
Rahkaran description, and under which rule is a new 14-digit die code allocated?

**What the handoff says**
- Die and product codes are 14-character text in **separate namespaces**, no shared sequence; format validation is
  not an algorithm; issuing needs golden tests and approved rules (`DOMAIN_ENTITY_CATALOG.md` l.22–23).
- No die-code algorithm exists in the script (`KNOWN_GAPS_FA.md` K-03; manifest `critical_gaps`); do not invent one
  (`HANDOFF_TO_CODEX_FA.md` l.3, 9; `README_FA.md` l.20).
- The die algorithm is independent and must not be guessed from the product pattern (`09_10…/README_FA.md` l.18;
  `09_10…/DATA_MODEL.md` rule 1).
- Tracker cells named by the catalogue: `Sheet3!M` Aleekhan 14-digit code, `Sheet3!P` Aleekhan description;
  `Code search!H:K` code, Aleekhan description, Rahkaran description, mismatch flag; sheet `خروجی تیغه راهکاران`
  official code and description (`05_06_prd_listgh/README_FA.md` l.14) — from the **older** tracker (C-82).
- Three examples (`05_06_prd_listgh/die_code_examples.csv` rows 2–4): columns source, sheet, cell, die_code_14,
  product_code, type, description. Observation (hypothesis only, not a rule): in all three the first four digits are
  the same, digits 5–6 differ with the "type" column, digits 7–10 equal the product_code column, digits 11–14 are
  not explained; one example is in `Sheet2!H` rather than `Sheet3!M` (C-80, C-81). Three rows prove nothing.
- Uniqueness "in the active scope with historical control"; `die_code_allocation` with UNIQUE and an atomic sequence
  in the DRAFT catalogue (`09_10…/DATA_MODEL.md` l.6; `05_06…/DATA_MODEL.md` l.11).
- Rahkaran is read-only; a mismatch of code vs description opens a conflict, never an automatic code (DIE-08; T09).

**Options**
| Option | What happens | Consequences |
|---|---|---|
| A — format + registry only (no issuing) | The system validates format, imports codes from the tracker/Rahkaran export, and stores the code a person typed after creating it in Rahkaran. No allocation rule. | Safest; works without a rule; the system cannot prevent two engineers picking the same next number in Excel (T10) and the tracker stays the place of allocation. |
| B — reserve under an approved rule (like DEC-005 for products) | After a golden extraction (segments + next-number rule per die type, ≥ N real cases per type, all reproduced) the engineering approver activates a `DieCodeRuleRevision`; the system then **reserves** the next code race-safely (`RESERVED` / `ERP_PENDING`), Rahkaran item is created by its owner, and an import marks it `ERP_MATCHED`. | Prevents duplicates (T10), same proven pattern as product codes, auditable. Needs the extraction on the private tracker and a signed table from engineering + Rahkaran owner; reserved-but-never-created codes must be reported (R-45 analogue). |
| C — Rahkaran-first | The Rahkaran owner creates the item and code first; the system only links the code from the next Rahkaran import. | No rule needed; slow (wait for import), code unknown at engineering approval time; depends on DEC-016 snapshot frequency (PHASE_06). |

**Recommendation «فقط پیشنهاد»:** A now (from 03.4) so the registry, import and conflicts work, then B once the golden
extraction is signed — mirroring the product-code decision the employer already approved (DEC-005, ≥ 20 golden cases
per family). The column contract must be signed on the **latest** tracker.

**What is blocked by it:** `issueDieCode`, `reconcileDieTrackerEntry`, the tracker import mapping (apply step; dry run
allowed), die-code golden tests, Gate item "latest tracker linkage".

---

## 3. DEC-009 (P1) — duplicate cliche codes with conflicting dimensions/descriptions
**Question.** When the cliche workbook has the same code on several rows with different dimensions (or brand/
description), what is the cliche identity and who decides which row is right?

**What the handoff says**
- Cliche code may be non-numeric (e.g. DOR51); history of code/brand/dimension; "prevent re-issuing a shared code with
  conflicting dimensions until manual review" (`DIE_AND_ENGINEERING_PROCESS.md` "کلیشه"; `SOURCE_MAPPING_AND_IMPORT.md`
  l.41).
- ENG-04 (P1): same code with conflicting dimensions → flag for manual decision (`GLOBAL_ACCEPTANCE_CASES.csv` row ENG-04).
- Page 11 mockup: "codes in several rows with different sizes; the system must not silently merge them or use them as
  one definite cliche"; conflict centre lists two codes with "2 rows, different dimensions"; KPI "duplicate codes in
  source" (`11_12_cliche/index.html` page 11) — demo numbers, not facts (C-84 rule).
- Page 12: "count in the reference file is not a confirmed physical stock" (`11_12_cliche/index.html` page 12).
- Owner: engineering (register l.10).

**Options**
| Option | What happens | Consequences |
|---|---|---|
| A — keep all variants, block use until resolved | Import every row; same code + different dims/brand → each row a DISPUTED variant + one conflict item; a disputed code cannot be used in a package or a fabrication request until engineering resolves (KEEP_AS_SEPARATE with distinct suffix / ONE_IS_CORRECT / DATA_ERROR). | Nothing lost, ENG-04 satisfied, clear queue. Engineering workload proportional to the number of duplicates (§7 asks for the count). |
| B — composite identity (code + size) | Accept that the code is not unique: identity = (code, length, width). | No queue, but two physical cliches may share a code on the shop floor; contradicts "prevent re-issuing a shared code" and invites wrong picks. |
| C — first/latest row wins | Import keeps one row per code by a fixed rule (first or last row). | Silent data choice — forbidden by precedence ("never auto-correct"), fails ENG-04. Listed only for completeness. |

**Recommendation «فقط پیشنهاد»:** A. A resolution that keeps two cliches under one code should give the second a new
distinct code (engineering assigns) so that codes are unique for every ACTIVE cliche going forward.

**What is blocked by it:** `resolveClicheConflict`, use of disputed cliches in packages / fabrication requests, the
UNIQUE rule for ACTIVE cliche codes (03.2 keeps it partial until DEC-009).

---

## 4. DEC-029 (P1, PROPOSED in the register) — choosing the DXF revision instead of "newest modified file"
**Question.** How does the system know which DXF file is the valid revision for a product/style (and per purpose:
pattern, die, jig, skiving), now that "newest file by modification time" is rejected?

**What the handoff says**
- Legacy: newest `.dxf` by `getmtime` in the product folder (`LEGACY_DIE_EXCERPTS.txt` l.140–147, source l.548–558);
  paths on mapped drives N:/Y:, Shoes has no path (`SOURCE_BEHAVIOR_FA.md` l.5–6; K-07).
- T07: a new file with a different revision becomes Current Approved **only after approval**; newest mtime is not
  enough (`ACCEPTANCE_TESTS_FA.md` T07); K-05.
- Engineering selects a DXF "with a specific Revision/Hash" (`DIE_AND_ENGINEERING_PROCESS.md` step 1); every run
  records hash and rule version (`HANDOFF_TO_CODEX_FA.md` l.8).
- File names carry version/date tokens (registry rows: `PRD279_V6_03.04.31.dxf`, `livis279_05.06.31 _foloter_V9 -.dxf`,
  `maghar279_v1_02.02.30.dxf`); two names share one hash (C-23/C-98).
- Register status PROPOSED, owner engineering (l.30).

**Options**
| Option | What happens | Consequences |
|---|---|---|
| A — explicit approval per (style revision, purpose) | Engineering registers the file (hash), an approver marks it CURRENT_APPROVED; the previous one becomes SUPERSEDED in the same transaction; maker ≠ checker. | Deterministic, auditable, satisfies T07. Needs an approver per change (small overhead). |
| B — file-name convention + approval | As A, plus the system parses the name tokens (`_V<n>_`, date) and **suggests** the candidate; approval still required. | Faster review; the convention must be written and signed; names that do not follow it are flagged, not guessed. |
| C — automatic by name/date | The highest `V` token or latest date wins automatically. | Fails T07 and K-05 in spirit (another automatic heuristic); rejected. |

**Recommendation «فقط پیشنهاد»:** A, with B's parsing used only as a displayed hint (`filename_version_hint`). Whether
the approver must differ from the registrant (maker-checker) is part of the question.

**What is blocked by it:** `approveDxfArtifactAsCurrent`; "current pattern" for jig/skiving revisions (they reference a
DXF artifact explicitly until then); the watched-folder flow (also N-5).

---

## 5. Other inputs (new decisions the orchestrator may register; ids assigned by the orchestrator)
| Id (working) | Question | Options (short) | Proposal «فقط پیشنهاد» | Blocks |
|---|---|---|---|---|
| N-1 (P0) | PHASE_03 permission matrix: roles and who approves what (C-100) | as PERMISSION_MATRIX_DRAFT §9 (new roles engineering_officer / engineering_approver / supply_officer / toolroom_keeper; commercial_manager for artwork) vs re-use of existing roles only | §9 as written | every PHASE_03 operation (deny by default) |
| N-2 (P1) | May a package be released with tools only, before BOM/OPC exist (C-92)? | A: no release before PHASE_04; B: "tooling release" status that Planning may not use for production | A | `releaseTechnicalPackage` |
| N-3 (P1) | Does PHASE_03 include the toolroom (tool copies, receipts, moves) (C-89)? | A: yes, minimal toolroom now; B: projection only, toolroom in PHASE_06 (ENG-05 then untestable in PHASE_03) | A | toolroom operations, ENG-05, Gate "Warehouse responsibility" |
| N-4 (P1) | Skiving F-number ↔ thickness table (C-96) | A: engineering signs a table (F label → mm) per material; B: free entry of both, no conversion | B until a table is signed | conversion only |
| N-5 (P2) | Automatic scan of the engineering DXF folder (C-85, T13) | A: later phase with a read-only service account and allowed roots; B: never, upload only | decide after PHASE_03; upload only now | watched folder |
| N-6 (P2) | Definition of "at risk" for a fabrication request (C-99) | A: latest promise date passed and nothing received; B: A or needed-by date within N days | A | page 10 KPI wording |
| DEC-033 (P1, PROPOSED, PHASE_06) | Tool fabrication recorded apart from material purchasing | pull forward to PHASE_03 vs keep in PHASE_06 with C-90 boundary | keep PHASE_06; PHASE_03 uses the C-90 aggregate with a text supplier reference | nothing in PHASE_03 |
| Extraction rule upgrade (part of DEC-029 or separate) | Should a later rule resolve BYLAYER colours or use layers (`boresh`) instead of entity ACI=1 (C-77)? | A: keep LEGACY_ACI1_V1 only; B: approve a V2 rule after parity is shown | A first, B after the golden comparison (T17) is signed | nothing (V1 works) |

---

## 6. Dependencies between the decisions
DEC-008 needs DEC-007 (where the code lives) and the §7 extraction. DEC-029 is independent and can be decided first.
DEC-009 is independent. N-1 is needed before 03.4 can be tested with real roles (as DEC-057 in PHASE_02).

---

## 7. Facts the orchestrator must read from the private sources (questions only; copy no values into the repo)
Sources by registry row (`handoff/07_SOURCE_EVIDENCE/SOURCE_REGISTRY.csv`); verify each file's SHA-256 against the
registry before reading (DEC-037).

**A. Latest die tracker `جدول پیگیری تیغه(1).xlsx` (sha256 `99319dfb…d9f18b`) — DEC-007 / DEC-008**
1. List of sheet names; for each: number of used rows, header row number and header texts.
2. Does `Sheet3` still have the code in column M and the Aleekhan description in column P? Header texts of M and P.
3. `Code search`: header texts of H, I, J, K; what values the mismatch flag (K) takes; is K a formula? (formula text only)
4. Sheet `خروجی تیغه راهکاران`: column headers; row count; is it a pasted Rahkaran export (static values) or formulas?
5. Code cells: stored as text or as numbers with a 14-digit format? Any 13-digit values (lost leading zero)? Any
   non-14-length values? Count only.
6. Hypothesis check on all codes (counts only, no codes): do digits 1–4 take one value or several? Does digits 5–6
   correspond 1:1 to the die-type column (wood/metal/…)? Do digits 7–10 equal the product-code column in every row?
   What do digits 11–14 look like: sequence per (type, product)? per product? Gaps? Duplicates of the full code?
7. Is there one row per die, per (die, product) or per DXF file? Is there any column with a DXF file name, a path or a
   revision? Any column with a date of entry or the person?
8. Description format: share of rows that follow «تیغه <type> <finglish text> کد محصول: <nnnn>»; rows where the
   Aleekhan and Rahkaran descriptions differ (count).
9. Duplicates: same code on several rows (count); same description with different codes (count).
10. Differences against the older tracker `جدول پیگیری تیغه.xlsx` (sha256 `78166f75…f44adc2`): sheets added/removed,
    rows added/changed (counts).

**B. Cliche workbook `جدول کلیشه.xlsx` (sha256 `6d3b5c5f…71cd214`) — DEC-009**
1. Sheet names; header row and header texts of the main sheet (the mockup says `Sheet1`).
2. Row count (the mockup shows a number; confirm or correct).
3. Number of codes that appear on more than one row; for those, how many differ in length/width, brand, size, model.
4. Units of the dimension columns (cm? mm?), decimal separator, Persian digits present?
5. Are there images or embedded objects (the file is ~7.7 MB)? Which sheet/column refers to them?
6. Is there a column linking a cliche to a product code / customer / brand code (e.g. the alphabetic prefix of the codes)?

**C. DXF samples (engineering_dxf rows) — DEC-029 and the C-77 rule**
1. `PRD279_V6_03.04.31.dxf` (= `مهندسی.dxf`, same hash): `$INSUNITS` value; number of modelspace entities; count of
   entities with entity colour 1 vs BYLAYER (256) on red layers; layer names in use; number of legacy-style groups
   with colour 1 and > 2 members (run only a new read-only reader in a sandbox — never `AutoJ-BoM.py`).
2. Do the file-name tokens (`_V6_`, `03.04.31`) match a date/version convention engineering uses everywhere? Ask for
   the convention if it exists.
3. For jig/skiving samples: confirm only the layer inventory already noted (`MIGRATION_AND_SOURCE.md` l.5–6); no
   interpretation.

**D. Legacy code (text only)**
1. `AutoJ-BoM.py` (sha256 `82e3e6c2…a8030c`): confirm the excerpt lines (433–506, 548–558) match the file; any other
   place that reads or writes the tracker (search for the tracker file name or `openpyxl` writes)?
2. Is there a `Pc.py` / `final Pc.py` in the private directory (not in the registry)? If yes: register it with a hash
   first; read as text only; does it write to the tracker?
