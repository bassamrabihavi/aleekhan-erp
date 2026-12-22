# PHASE_06 step 06.3 — Domain Engine

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.3
COMMIT SHA: pending-orchestrator (not committed by the implementer)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (pending orchestrator verification and review)
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read; every test value SYNTHETIC)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Service layer (no HTTP / UI) of PHASE_06 on the 06.2 schema (migrations 0051–0054): stock ledger postings
(receipt / move / return / reversal / count adjustment / opening), QA holds and lot grades, separation from the
released BOM (BOM-02), reservation and issue, GAP cases, the Rahkaran workbook import (profiles, raw cells,
staging, validation, snapshot), snapshot accounting and its freshness, reconciliation of the snapshot against the
ledger, the net requirement run. Phase Gate items covered by the engine: raw rows / formulas reversible (WH-05:
raw value, formula text and cached value stored side by side, never evaluated, normalised value separate);
snapshot stale banner (WH-01: `snapshot_status` returns `as_of` and `FRESH / STALE / UNKNOWN`; UNKNOWN while the
allowed age is not configured); double reservation and negative stock refused (WH-02: pure book pre-check + 0052
triggers, races proven on two connections); receipt confirmation only by Warehouse (Gate d:
`RECEIPT_NOT_BY_SUPPLY`; QA release only by QA, `QA_RELEASE_NOT_BY_WAREHOUSE`); tax / price confidential (no money
field anywhere; price / amount / tax / discount words added to the sensitive-key deny-list, a price column of an
import must be mapped `IGNORED_SENSITIVE` and is never stored nor staged). Acceptance: WH-01, WH-02, WH-03 (held /
ineligible lots refused), WH-04 (a GAP falls only by real receipts), WH-05, BOM-02, PLAN-01 (requirement formula
shows the consumed forecast, never adds it twice).

## 2. Actual changes
- `backend/platform_core/warehouse/` (new modules)
  - `refusals.py` — `R6` (59 reasons) -> existing top-level codes (`REASON_CODE`), rule-gate reasons per decision
    (`GATE_REASON`), `CONTRACT_REASONS` (= the 30 reasons of the OpenAPI `planned_phase06.refusal_reasons`).
  - `gates.py` — the single rule switch: `OPERATION_GATES` (= contract `x-aleekhan-blocked-by` + `reverseEntry`
    DEC-015 + `startRequirementRun` DEC-106), `CONDITIONAL_GATES` (unit conversion used → DEC-017,
    SNAPSHOT_UNLOTTED opening → DEC-095, non-exact grade → DEC-096), `PROVISIONAL` texts. Uses
    `engine/rules.is_rule_approved` (same registry as PHASE_00–05, e.g. DEC-014 FastTrack). Opening a gate later
    is one reviewed line in `engine/rules._APPROVED_RULE_DECISIONS`; no env / DB toggle (REV-0010).
  - `pure.py` — quantities (decimal text / int / Decimal, never float), `Book` (no negative, no taking reserved
    stock, no over-reservation, issue lowers on hand + reserved), lot eligibility, suggestion order, reservation
    plan, `freshness` (threshold `None` → UNKNOWN), balance check / control totals per source unit label,
    `reconcile` (differences only), `separation_requirements` (BOM-02), `net_requirement` (DEC-106 (a)).
  - `machines.py` — 13 state machines equal to the 0052 `LIFECYCLES` (asserted; the supplier / requisition /
    supply-order machines are not used by 06.3).
  - `w6common.py` — authorize (+ SoD reason on 403), text / uuid / edge / maker≠checker helpers, `record6` (audit
    `<resource>.<verb>` + catalogued outbox `<resource>.<event>`), `doc_number` (`RC|SP|GP|CC-<Jalali year>-<hex>`,
    no counter migration), `idempotency_lock` (transaction advisory lock per scope + key), `db_guard` (0052 rule
    names → refusal reasons, so a guard firing under a race is a clean 409).
  - `postings.py` — locations (create / retire, `LOCATION_NOT_EMPTY` by trigger), receipt (lots in QUARANTINE +
    INCOMING_QUARANTINE hold, RECEIPT entries, unit conversion only through an APPROVED PHASE_04 factor), move,
    return (≤ issued − returned for the serial; remnant = new REMNANT lot), reversal (mirror once; ISSUE never
    reversed; RECEIPT allocated to a GAP never reversed), counts (start / register lot (OPENING) / record line /
    submit freezes expected + variance / approve posts COUNT_ADJUSTMENT_IN|OUT / reject / cancel), opening balance
    from an APPROVED OPENING count. Every posting idempotent by key: same key + same payload = replay of the first
    result with nothing written; another payload = 422 `IDEMPOTENCY_PAYLOAD_MISMATCH`.
  - `holds.py` — apply hold (active reservations suspended, lot ON_HOLD), release (four-eyes against the person who
    applied the hold; lot RELEASED only when no other hold is active; reservations resumed) / REJECT_LOT, lot grade.
  - `separations.py` — create from `planning_demand_v` + the RELEASED package's BOM × order quantity (rounded up to
    6 dp), reserve (explicit picks or suggestion order; converging: a second run reserves only what is missing),
    release, cancel (active reservations released, partially issued ones closed), issue (only out of active,
    not suspended reservations of a RELEASED lot; separation CLOSED when every line is ISSUED / CLOSED).
  - `gaps.py` — raise (≤ uncovered shortage of the line), refer, allocate a RECEIPT entry, close only at
    `qty_open = 0`, cancel with reason; never re-opened.
  - `snapshots.py` — snapshot from a VALIDATED batch (lines MATCHED / DISPUTED / UNMATCHED against the material
    master, never creating a material), account (gated DEC-016; not the uploader; dated; batch without row errors;
    consistent totals; strictly newer than every accounted one; previous one SUPERSEDED), reject, `snapshot_status`
    (banner), `stock_availability` (gated DEC-015; free only for RELEASED lots).
- `backend/platform_core/integration/phase06_import.py` (new) — profiles / revisions (mapping checks, sensitive
  header must be `IGNORED_SENSITIVE`, proposer ≠ approver, approving retires the previous APPROVED revision),
  `import_stock_workbook` (openpyxl `read_only`, `keep_vba=False`, `keep_links=False`, read twice: formulas and
  cached values; header row fully mapped else `HEADER_NOT_MAPPED`; all checks before any write; one transaction:
  receive (same file = same batch = same snapshot) → raw cells → staging → validation → snapshot), `raw_cells`
  (`integration.raw_cell.read`), batch reject.
- `backend/platform_core/integration/reconciliation.py` (new) — create (gated DEC-015 + DEC-016), decide finding,
  sign off (not the creator, no open finding), cancel. Never adjusts the ledger or Rahkaran.
- `backend/platform_core/supply/requirements.py` (new) — `start_requirement_run` (gated DEC-015 + DEC-017 +
  DEC-106) storing the run + rows of the pure formula.
- `backend/platform_core/engine/events.py` — 52 PHASE_06 event types (`_PHASE06`; S1 payloads: ids, codes, counts;
  never a quantity, item / lot code, name, grade or price); catalogue 306 → 358.
- `backend/platform_core/engine/redaction.py` — deny-list fragments `price`, `amount`, `unitcost`, `totalcost`,
  `costprice`, `taxrate`, `taxamount`, `taxcode`, `vatrate`, `vatamount`, `valueadded`, `discount`,
  `invoicevalue`, `قیمت`, `مبلغ`, `ریال`, `تومان`, `مالیات`, `ارزشافزوده`, `بهایتمام`, `فیبها`, `تخفیف`; exact keys
  `vat`, `tax`, `cost`, `فی`, `بها`, `ارزش` (as substrings they would hit `reservation`, `syntax`, `فیلد` …;
  `value` deliberately not added: `raw_value` / `erp_value` / parameter `value` keys are legitimate).
- Golden: `tests/golden/event_catalogue.golden.json` (additive), `tests/golden/phase06_refusals.golden.json` (new).
- Tests (new): `test_phase06_engine_pure.py`, `test_phase06_engine_services.py`, `test_phase06_engine_races.py`,
  helper `tests/phase06_world.py` (TEST-ONLY grant of the five WITHHELD v6.0 permissions on the throw-away test
  DB; monkeypatched rule registry; synthetic workbook builder).
- Docs: `docs/engine/ERROR_CODES.md` (PHASE_06 section), `docs/integration/EVENT_CATALOGUE.md` (358 rows),
  `CHANGELOG.md` (06.3).

## 3. Data integrity
- Every write: one unit of work (audit chain lock first, then row locks), READ COMMITTED (nothing raises the
  isolation level; the 0052 lock design relies on it), audit + one catalogued outbox event per state change.
- No negative stock / no double reservation: pure `Book` pre-check in the same order as `phase06_ledger_post`,
  then the 0052 triggers (second line). The reservation run reads balances `FOR UPDATE` after the lot locks.
- Idempotency: stock postings carry `idempotency_key` on the ledger entries; a transaction advisory lock per
  (scope, key) serialises equal keys; the replay compares a fingerprint (kind, material, qty, from, to) of the
  stored entries with the request.
- Double count (REV-0531 class): a reservation counts once in `_covered` (active = its quantity, closed = its issued
  part); a second reservation run converges; an issue sets aside only the reservation's open part on the pre-check
  book; GAP shortage = required − covered − already raised.
- Scoped apply (REV-0532 class): a count approval re-reads the system figure of every line and refuses
  `COUNT_STALE` if any changed since submit (never posts a partial adjustment); opening posts every lot line of the
  count or nothing; the import writes nothing before every file check passed.
- 14-digit / item codes stay text (a code cell typed as a number is a row error `ITEM_CODE_NUMERIC`; leading zeros
  of text cells kept — asserted with `0012`). Dates stored UTC (`as_of` aware).
- No migration in 06.3 (the staleness threshold is an absent parameter definition, document numbers use random
  suffixes, the rule switch is the code registry).

## 4. Verification (logs in `reports/phase-06/step-3/logs/`, PG 16 local, DEC-083 related tests only)
Environment of every pytest / manage.py command: `PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres ALEEKHAN_ENV=test`,
a unique `ALEEKHAN_TEST_DB_NAME=test_p063_*`, `--create-db`, venv `.venv` (REV-0534 class).

| # | Command | Result | Log |
|---|---|---|---|
| 1 | `ruff check .` + `ruff format --check .` (repo) | PASS (766 files formatted) | `01_ruff.log` |
| 2 | `mypy platform_core` (strict) | PASS (473 files) | `02_mypy.log` |
| 3 | `manage.py makemigrations --check --dry-run` | PASS (No changes detected) | `03_makemigrations_check.log` |
| 4 | `pytest test_phase06_engine_pure.py test_phase06_engine_services.py test_phase06_engine_races.py` | PASS 114 (81 + 26 + 7) | `04_pytest_phase06_engine.log` |
| 5 | `pytest test_phase06_schema.py test_phase06_db_races.py test_phase06_matrix.py test_phase06_migrations.py test_api_contract_planned_phase06.py` | PASS 59 | `05_pytest_phase06_schema_matrix_migrations_contract.log` |
| 6 | `pytest test_integration_events.py test_engine_rules_state.py test_redaction_persian.py test_log_redaction.py` + PHASE_01–05 privacy / PII tests (14 files) | PASS 290 | `06_pytest_events_rules_redaction_privacy.log` |

Not run: the full unit suite, API / E2E / Playwright (no UI in 06.3), perf, golden tests from private sources
(no `ALEEKHAN_PRIVATE_DIR` on this machine — the golden import test uses a synthetic workbook created by the test).

Property tests (hypothesis): any sequence of in / move / out / reserve / unreserve / issue never leaves a negative
balance or reserved > on hand, a refused operation changes nothing, each lot's total = in − out (conservation);
the reservation plan never exceeds need or free stock; reconciliation lists exactly the unequal pairs; the net
formula is never negative and never adds the consumed forecast.

## 5. Security evidence
- Permission first in every use case (403 / 404 / fresh MFA via `authz`), then the rule gate, then the input.
  Withheld v6.0 permissions stay granted to nobody in production; the tests grant them only on the throw-away
  test DB (`phase06_world.grant_withheld`, guarded by `assert_throwaway_test_db`).
- Maker ≠ checker: profile revision, snapshot accounting (engine + DB CHECK), count approval (creator and
  counters), opening (count approver), QA release (hold applier), lot grade (lot creator), reconciliation sign-off.
- Event payloads S1 only (asserted: no qty / code / name / grade / price field in any PHASE_06 event).
- Import: no macro loading, no external links, formulas never evaluated; sensitive columns never stored, never
  staged; raw cells readable only with `integration.raw_cell.read`.
- Rahkaran read only: nothing writes to Rahkaran; reconciliation creates findings only.

## 6. Decisions & questions
Gates closed in 06.3 (409 `RULE_NOT_APPROVED`, nothing written; one switch = `engine/rules` registry):
DEC-015 (every stock-changing / availability operation), DEC-016 (snapshot accounting, reconciliation), DEC-017
(receipt, reservation, requirement run; plus every path that converts units), DEC-106 (requirement run), DEC-095
option (b) SNAPSHOT_UNLOTTED, DEC-096 non-exact grade.

PROVISIONAL engineering choices (recommended option (a) where it decides only HOW; DEC-068 default, reversible):
- DEC-015 (a): Rahkaran dated total separate from the system ledger; free = RELEASED on hand − reserved; negative
  refused; shortfall → GAP; differences → reconciliation — implemented, behind the DEC-015 gate.
- DEC-095 (a): opening = APPROVED physical OPENING count (counter ≠ approver ≠ poster); once per count / lot.
- DEC-096 (a): exact grade match; an ungraded lot never serves a graded line; customer-supplied lots only for that
  customer; expired lots never reserved. Colour / finish match not checked (lots carry no colour / finish in the
  06.2 schema — see 7). Lot grade recording is not gated (the packet lists it as blocked by DEC-096; the contract
  lists `setLotGrade` only as pending N6-3) — the orchestrator / employer should confirm.
- DEC-097 (a): hard reservation of chosen lots; suggestion = nearest expiry, then oldest lot; rest SHORTAGE;
  release with reason.
- DEC-098 (a): GAP falls only by receipt allocations; closed only at zero; cancel with reason; never re-opened.
- DEC-099 (a): every receipt lot (and every opening-count lot) starts in QUARANTINE with an INCOMING_QUARANTINE hold.
- DEC-100 (a): upload against an APPROVED profile revision (proposer ≠ approver).
- DEC-101 (a): every non-empty cell stored raw (value, type, formula text, cached value) except
  IGNORED_SENSITIVE columns; formulas never evaluated.
- DEC-102 (a): count variances post only on approval by a person who neither created the count nor counted a line;
  reconciliation lists differences only, never adjusts; sign-off by another person.
- DEC-103 (a): no price / value / tax; such columns IGNORED_SENSITIVE (refused otherwise), never stored / staged.
- DEC-105 (a): a returned remnant is a new REMNANT lot (parent = issued lot) with its measured usable quantity.
- DEC-106 (a): `net = max(0, gross − eligible free − open supply)`, consumed forecast shown — formula only, the
  run stays gated.
- DEC-016 (recommended (c) in the packet): accounting by the warehouse manager (not the uploader), strictly newer
  `as_of` than every accounted snapshot (two files with the same date: the second is refused
  `SNAPSHOT_OLDER_THAN_CURRENT`, not merely flagged), allowed age = parameter `warehouse.snapshot.max_age_hours`
  **not defined** → freshness `UNKNOWN` (the 0006 source's 24 h TECHNICAL DEFAULT is not used for the banner).
- Engineering: a batch with any row error is never accounted (`BATCH_NOT_VALIDATED`); an unbalanced unit group
  refuses accounting (`SNAPSHOT_CONTROL_TOTALS_FAILED`); reconciliation compares figures in the unit they carry
  (no conversion while DEC-017 is open); document numbers `<prefix>-<Jalali year>-<10 hex>` (no counter).

Questions for the orchestrator / employer:
1. Brief said `UOM_CONVERSION_NOT_APPROVED`; the PHASE_06 contract reason is `UOM_CONVERSION_MISSING` — the engine
   uses the contract name (PHASE_04's `material.units` keeps its own code). Confirm.
2. DEC-017 gate: the contract blocks receipt and reservation as a whole on DEC-017, so a base-unit receipt is
   blocked too; discovery §4 said "only where units differ". The engine follows the contract (conditional gate
   kept in the converting paths). Confirm which one is intended.
3. Same-date snapshot: refuse (current) or accept-and-flag (DEC-016 (c) wording)?

## 7. Risks / open
- Suspended reservations: the 06.2 schema keeps a suspended reservation ACTIVE while its lot is not RELEASED, so it
  can be neither released nor closed until QA decides; `REJECT_LOT` is refused while the lot has suspended
  reservations (`RESERVATION_SUSPENDED`). A later migration could allow RELEASED / CLOSED of suspended reservations.
- `ConversionCheck.MISSING` is never written: a separation whose BOM unit has no APPROVED factor is refused
  `UOM_CONVERSION_MISSING` instead of being created with a MISSING line.
- Requirement run: the service takes assembled `NetInput` rows; assembling them (firm demand × released BOM,
  remaining forecast with / without style → "not covered", eligible free stock, open supply orders) is not in 06.3.
- Colour / finish eligibility (DEC-096 (a)) and QA exemptions of material groups (DEC-099 (a)) not implemented.
- Supplier / purchase requisition / supply order / ETA use cases (DEC-104) not implemented (no step text asked for
  them here; their machines exist in 0052).
- The import holds the whole sheet in memory (openpyxl read-only twice); `MAX_ROWS_PER_BATCH` of the framework
  applies at staging. Large exports should be measured in 06.x perf.
- Test helper `grant_withheld` sets `SET CONSTRAINTS ALL DEFERRED` after its trigger bypass (the schema has no
  deferrable-initially-immediate constraint today; if one is added the helper must restore it explicitly).

## 8. Rollback
Revert the step commit (no migration, no seed, no dependency change).

## Out of scope / proposed
- 06.4 API views / serializers for the planned PHASE_06 operations (engine functions are ready).
- Supply engine (suppliers, requisitions, supply orders, ETA revisions, delivery notices) — DEC-104 (a).
- Migration allowing release / close of suspended reservations; `MISSING` separation lines; colour / finish on lots.
- Requirement-run input assembly from the database.
