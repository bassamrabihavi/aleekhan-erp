# DEC-094 packet — PHASE_06 decisions (questions from step 06.1)

Draft written by the implementer for the orchestrator (step 06.1, 2026-12-22, machine `cloud-vm`). It follows the format
of `docs/discovery/PHASE_05_DECISION_PACKET_DRAFT.md`; the orchestrator copies it to `control/decisions/` (the
implementer may not write there), assigns ids to the new proposals (next free id DEC-094), fills in the asked time and
the DEC-068 deadline, and translates it for the employer — **one question at a time** (CLAUDE.md report rule),
starting with the ones that block (order below).
Background and evidence: `docs/discovery/PHASE_06_DECISION_INPUTS.md` §1–§8; conflicts in
`docs/discovery/PHASE_06_DISCOVERY.md` §3.

Asked: 2026-12-22 06:40 UTC (10:10 Tehran), one question at a time; each question's own asked time is logged in DECISION_LOG.md. DEC-068 default: if unanswered by 2 h after each question is asked, the
recommendation is applied as `PROVISIONAL (DEC-068 default)`. Every recommendation below decides only **how** stock,
holds, reservations, shortages and imports work; it contains **no factory number** (no quantity, unit factor, grade,
location, supplier, date or price), it can be reversed without data loss, and with today's data it posts **no stock**.
Not defaultable (needs the employer's own word): the snapshot staleness value (DEC-016), the real answers of the
questions (A–D), Gate acceptance.
Blocks: 06.2–06.5 can be built with all of them open (blocked operations answer 409 `RULE_NOT_APPROVED`); the PHASE_06
Gate on real data needs DEC-015, DEC-016, DEC-017 (where units differ), DEC-094 (N6-1), DEC-095 (N6-2), DEC-097 (N6-4), DEC-098 (N6-5), DEC-101 (N6-8) and an opening
balance.

Suggested order of asking: 1) DEC-094 (N6-1) roles, 2) DEC-015 meaning of stock (+ questions A), 3) DEC-095 (N6-2) opening balance,
4) DEC-016 snapshot (+ questions B), 5) DEC-097 (N6-4) reservation, 6) DEC-096 (N6-3) grade / owner, 7) DEC-098 (N6-5) GAP (+ questions C),
8) DEC-017 units, 9) DEC-101 (N6-8) raw cells, 10) DEC-106 (N6-13) net requirement, 11) DEC-099 (N6-6), DEC-100 (N6-7), DEC-102 (N6-9), DEC-103 (N6-10), DEC-104 (N6-11), DEC-105 (N6-12), DEC-033.

## DEC-094 (N6-1) (P0) — who may post, confirm and approve
Today: no role holds any warehouse, QA-hold, supply or import permission (deny by default).
- (a) New roles: warehouse officer (receipts, moves, issues, counts, reservations), warehouse manager (approves
  snapshots, counts, reconciliations, import profiles), QA inspector (quarantine, hold, release, lot grade), supply
  manager (approves purchase requests), data-integration officer (uploads and validates Rahkaran files). Supply never
  records a physical receipt; Warehouse never releases a QA hold; nobody approves his own work. **Recommended.**
- (b) Only existing roles (toolroom keeper also handles materials, supply officer approves his own requests). Not
  recommended (no second pair of eyes).
- (c) The owner approves everything. Not recommended (admin ≠ business approval, DEC-003).
What is blocked while open: every warehouse, supply and import page and action.

## DEC-015 (P0) — what "free", "reserved", "on hold" and "negative" stock mean
Today: Rahkaran gives a dated total per item (no roll, grade, place or reservation). The system must not invent
official stock, but reservations need rolls and places.
- (a) Two separate figures, never mixed: Rahkaran = official dated total (shown with its date, never reserved);
  the system's own ledger = rolls / lots, places, quarantine / hold and reservations. Free = released stock minus
  reservations. Negative stock is refused; a shortfall becomes a GAP. Differences between the two figures go to the
  reconciliation page. **Recommended.**
- (b) Use the Rahkaran total as stock and subtract reservations — no rolls, grades or holds; old totals look live.
- (c) As (a) but allow negative stock (issue before receipt) — breaks the "no negative stock" rule.
Questions A (one by one): where the real roll quantity is known today; which materials have lots / rolls; meaning of
«انبار سبز» and «انبار زرد»; customer-supplied material; whether an item code fixes the colour; who decides between two
serials; whether issue before receipt ever happens.
What is blocked while open: availability, receipts, issues, returns, counts, reservations, QA release, reconciliation,
requirement runs.

## DEC-095 (N6-2) (P0) — how the system's stock starts (opening balance)
- (a) A physical count per material group / place (blind count, approved by the warehouse manager); a group not yet
  counted has no stock in the system. **Recommended.**
- (b) Start from the Rahkaran totals as one "unlotted" lot per material (no grade, no place); usable only for orders
  without a grade requirement.
- (c) (b) now, (a) in waves.
What is blocked while open: the opening balance — and therefore every reservation on real data.

## DEC-016 (P0) — when a Rahkaran export counts and when it is too old
- (a) Every valid export with a date is accepted automatically; newer replaces older.
- (b) The last imported file always wins (an old file imported by mistake would replace a new one).
- (c) As (a), but the warehouse manager accepts each export after checking its totals; two files with the same date
  are flagged; items missing from a file are only counted. The age limit is your number (until you give it, the
  technical default of 24 hours stays labelled as such). **Recommended.**
Questions B: how often the export is made and by whom; how old it may be; upload in the browser or by the operator;
who accepts a new snapshot.
What is blocked while open: accepting a snapshot as official; reconciliation.

## DEC-097 (N6-4) (P0) — reserving material for a serial
- (a) The warehouse reserves specific rolls / lots for one serial (the system suggests: nearest expiry, then oldest);
  what is missing is marked as shortage; two serials are served in the order the warehouse confirms; releasing needs a
  reason. **Recommended.**
- (b) The system picks rolls automatically.
- (c) Reserve per program without rolls (double-count risk).
What is blocked while open: reserving.

## DEC-096 (N6-3) (P0) — which lot may serve which order (grade, owner, colour)
- (a) Exact match only until the grade table (DEC-019) exists: lot grade = order grade; an ungraded lot never for a
  graded order; customer-supplied material only for that customer; colour / finish must match. **Recommended.**
- (b) Higher grade may serve a lower one (needs the grade table first).
- (c) No check (breaks the A+ rule).
What is blocked while open: reserving for a graded order; recording a lot grade.

## DEC-098 (N6-5) (P0) — shortages (GAP)
- (a) A GAP stays open until the warehouse receives the material; supply records dates and "supplier announced
  delivery" but cannot close it; a partial delivery keeps the GAP open for the rest; the warehouse manager may cancel
  with a reason. **Recommended.**
- (b) Supply closes on announcement (not allowed: fake receipt, WH-04).
- (c) A new GAP for each partial delivery.
Questions C: official PO always in Rahkaran?; who approves purchase requests today?; who may cancel a GAP?; is there a
priority rule?; must prices be visible (recommended: no)?
What is blocked while open: closing a GAP.

## DEC-017 (P0) — units
- (a) Units come from the Rahkaran files; every needed conversion is proposed and approved by a second person; a roll is
  a lot with its own measured length / area, never a fixed factor.
- (b) As (a), and the system pre-fills exact physical factors (foot ↔ metre, ft² ↔ m²) as proposals that you still
  approve; leather weight ↔ area and roll ↔ metre only per material. **Recommended.**
- (c) No conversion: every BOM must be in the Rahkaran unit.
Who owns the table (recommended: warehouse for stock units, engineering for BOM units, approval by the material steward).
What is blocked while open: receipts or reservations where the unit differs; requirement runs.

## DEC-101 (N6-8) (P0) — keeping the original Excel cells (WH-05)
- (a) Every cell of an imported file (value, type, formula text, cached value) is kept in the database, unchanged; the
  formula text is visible only to the data-integration officer, the warehouse manager and you, never in reports or
  logs; formulas are never run. The WH workbook is kept as raw cells only (its history is applied in phase 12).
  **Recommended.**
- (b) Keep only the mapped columns.
- (c) Keep only "this cell had a formula" (fails WH-05).
What is blocked while open: showing raw cells (the storage is built either way).

## DEC-106 (N6-13) (P0) — net requirement (page 20)
- (a) Gross need from released serials and from forecasts that have a style; forecasts without a style are listed as
  "not covered" (never zero); free eligible stock and open purchase orders are subtracted; forecast already taken by
  firm orders is shown, never counted twice; each calculation is saved with its date. **Recommended.**
- (b) As (a) without subtracting open purchase orders.
- (c) Use the Rahkaran totals as stock (old and grade-blind).
What is blocked while open: the requirement calculation.

## DEC-099 (N6-6), DEC-100 (N6-7), DEC-102 (N6-9), DEC-103 (N6-10), DEC-104 (N6-11), DEC-105 (N6-12), DEC-033 (P1 / P2) — short questions
- DEC-099 (N6-6) incoming material: (a) every receipt starts in quarantine until QA releases; QA may exempt material groups
  later. **Recommended.**
- DEC-100 (N6-7) Rahkaran upload: (a) upload in the browser by the data-integration officer against an approved column mapping;
  the console import stays. **Recommended.**
- DEC-102 (N6-9) differences: (a) count differences change the system's stock only after the warehouse manager approves; nothing
  is sent to Rahkaran — a correction there is a task for its owner. **Recommended.** (b) a second approver above a
  threshold you give.
- DEC-103 (N6-10) prices: (a) no price, tax or value in phase 6; such Excel columns are dropped at import. **Recommended.**
- DEC-104 (N6-11) purchasing: (a) supplier list without contact / bank / price; purchase requests approved by the supply manager;
  the official PO stays in Rahkaran, the system follows it up by its number. **Recommended.**
- DEC-105 (N6-12) leather remnants: (a) a remnant is a new lot with its measured usable area; expired lots cannot be reserved.
  **Recommended.** Questions D: opening count, who approves differences, remnant labels, expiry.
- DEC-033 tools vs materials: (a) keep tool fabrication (phase 3) separate from material purchasing, one shared supplier
  list. **Recommended.**

## Later phases (for information, no answer needed now)
- DEC-019 grade table (phase 8) — covered meanwhile by DEC-096 (N6-3) (a).
- DEC-025 full map of the WH / Planning workbooks (phase 12) — phase 6 keeps raw cells only.
- DEC-030 differing Rahkaran / tracker descriptions (phase 12).
