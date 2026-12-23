# PHASE_06 step 06.3 — Domain Engine

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.3
COMMIT SHA: 3afb13d (rework 1; first b309221)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE — rework cycle 1 (REV-0631..0635) done; verified by the orchestrator and reviewed: VERDICT PASS (R2, commit 3afb13d), `reports/phase-06/step-3/REVIEW.md`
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
snapshot stale banner (WH-01: `snapshot_status` returns `as_of` and `FRESH / STALE / UNKNOWN`; R1: against the
labelled 24 h TECHNICAL_DEFAULT while the allowed age is not configured, UNKNOWN when nothing is accounted); double reservation and negative stock refused (WH-02: pure book pre-check + 0052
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
  (scope, key) serialises equal keys; R1 (REV-0632): the replay compares the **full canonical request** of the
  posting kind, rebuilt from what the first request stored (see Rework cycle 1).
- Double count (REV-0531 class): a reservation counts once in `_covered` (active = its quantity, closed = its issued
  part); a second reservation run converges; an issue sets aside only the reservation's open part on the pre-check
  book; GAP shortage = required − covered − already raised.
- Scoped apply (REV-0532 class): a count approval re-reads the system figure of every line and refuses
  `COUNT_STALE` if any changed since submit (never posts a partial adjustment); opening posts every lot line of the
  count or nothing; the import writes nothing before every file check passed.
- 14-digit / item codes stay text (a code cell typed as a number is a row error `ITEM_CODE_NUMERIC`; leading zeros
  of text cells kept — asserted with `0012`). Dates stored UTC (`as_of` aware).
- R0 had no migration. Rework cycle 1 adds `0055_phase06_snapshot_same_as_of` (function body only, reversible;
  see the Rework cycle 1 section). Document numbers use random suffixes, the rule switch is the code registry.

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
Gates closed in 06.3 (409 `RULE_NOT_APPROVED`, nothing written; one switch = `engine/rules` registry, empty).
Rework cycle 1 (REV-0631): every operation that `control/decisions/DEC-094_PHASE06_PACKET.md` lists under "What
is blocked while open" is gated by **its own** decision:

| Decision | State (DECISION_LOG.md) | Gated operations |
|---|---|---|
| DEC-015 | asked 2026-12-22 10:25 UTC, pending | receipt, return, opening, reversal, count adjustment, QA release, reservation, issue, availability, reconciliation, requirement run |
| DEC-016 | OPEN, not yet asked | snapshot accounting, reconciliation |
| DEC-017 | OPEN, not yet asked | receipt, reservation, requirement run (contract, as a whole) + every converting path |
| DEC-095 (N6-2) | OPEN, not yet asked | opening balance (whole operation; R0: only option b) |
| DEC-096 (N6-3) | OPEN, not yet asked | `setLotGrade`; `reserveSeparation` (whole operation: its eligibility rules - exact grade, owner, colour - are DEC-096 (a) for every line; the contract's `pending_new_decisions` list N6-3 on it; the packet's "reserving for a graded order" is covered) |
| DEC-097 (N6-4) | OPEN, not yet asked | `reserveSeparation` |
| DEC-098 (N6-5) | OPEN, not yet asked | `closeGapCase`, `cancelGapCase` (cancelling also ends a GAP; "who may cancel" is question C) |
| DEC-101 (N6-8) | OPEN, not yet asked | `listRawCells` / `raw_cells` (storage built either way, as the packet says) |
| DEC-106 (N6-13) | OPEN, not yet asked | requirement run |

Opening only DEC-015 (or DEC-015 + DEC-017) opens none of DEC-095 / 096 / 097 (tested).

**Recommended option implemented behind its closed gate; not yet asked** (REV-0633 — this is NOT a DEC-068
default and NOT an approval: only DEC-094 is APPROVED; DEC-015 is asked and pending, its own DEC-068 default
applies only after its own 2 h; DEC-095 .. DEC-106 have not been asked, so no default applies. Each must be asked
one at a time; every item below is reversible and posts nothing while its gate is closed). In code:
`gates.PROVISIONAL` + `gates.PROVISIONAL_LABEL` + `gates.DECISION_STATE`.
- DEC-015 (a) [asked, pending]: Rahkaran dated total separate from the system ledger; free = RELEASED on hand −
  reserved; negative refused; shortfall → GAP; differences → reconciliation.
- DEC-095 (a): opening = APPROVED physical OPENING count (counter ≠ approver ≠ poster); once per count / lot;
  option (b) SNAPSHOT_UNLOTTED not built.
- DEC-096 (a): exact grade match; an ungraded lot never serves a graded line; customer-supplied lots only for that
  customer; expired lots never reserved. Colour / finish match not checked (lots carry no colour / finish in the
  06.2 schema — see 7). Recording a lot grade is now gated (R0 question 4 answered by the reviewer).
- DEC-097 (a): hard reservation of chosen lots; suggestion = nearest expiry, then oldest lot; rest SHORTAGE;
  release with reason.
- DEC-098 (a): GAP falls only by receipt allocations; closed only at zero; cancel with reason; never re-opened.
- DEC-099 (a): every receipt lot (and every opening-count lot) starts in QUARANTINE with an INCOMING_QUARANTINE hold.
- DEC-100 (a): upload against an APPROVED profile revision (proposer ≠ approver).
- DEC-101 (a): every non-empty cell stored raw (value, type, formula text, cached value) except
  IGNORED_SENSITIVE columns; formulas never evaluated; showing them gated.
- DEC-102 (a): count variances post only on approval by a person who neither created the count nor counted a line;
  reconciliation lists differences only, never adjusts; sign-off by another person.
- DEC-103 (a): no price / value / tax; such columns IGNORED_SENSITIVE (refused otherwise), never stored / staged.
- DEC-105 (a): a returned remnant is a new REMNANT lot (parent = issued lot) with its measured usable quantity.
- DEC-106 (a): `net = max(0, gross − eligible free − open supply)`, consumed forecast shown — formula only, the
  run stays gated.
- DEC-016 (c) as written in the packet (REV-0634; accounting stays gated by DEC-016): accounting by the warehouse
  manager (not the uploader); a strictly older export is refused `SNAPSHOT_OLDER_THAN_CURRENT`; **a second export
  with the same `as_of` is accepted and flagged `SAME_AS_OF`** (it supersedes the current one; flag in the
  accounting audit `after.flags`, in `snapshots.snapshot_flags()` for a staged one, and in the banner `flags`;
  DB rule relaxed by migration 0055); **allowed age**: parameter `warehouse.snapshot.max_age_hours` when the
  employer gives it (`threshold_basis = PARAMETER`); until then the labelled technical default of the source —
  defined in the repo and the packet: packet DEC-016 (c) "until you give it, the technical default of 24 hours
  stays labelled as such" (`control/decisions/DEC-094_PHASE06_PACKET.md` l.63-64, DEC-016 option (c)) and
  `backend/platform_core/migrations/0006_seed_integration_sources.py` l.16-20 (`rahkaran_excel`,
  `staleness_threshold = timedelta(hours=24)`), seeded with `threshold_basis = TECHNICAL_DEFAULT` (l.48). The
  banner returns `threshold_hours`, `threshold_basis = TECHNICAL_DEFAULT`, `threshold_configured = false` and
  `blocked_by_decisions = ["DEC-016"]`, so 06.5 can label it; `UNKNOWN` only when nothing is accounted.
- Engineering: a batch with any row error is never accounted (`BATCH_NOT_VALIDATED`); an unbalanced unit group
  refuses accounting (`SNAPSHOT_CONTROL_TOTALS_FAILED`); reconciliation compares figures in the unit they carry
  (no conversion while DEC-017 is open); document numbers `<prefix>-<Jalali year>-<10 hex>` (no counter).

Questions for the orchestrator / employer:
1. `UOM_CONVERSION_MISSING` (contract name) — agreed by the reviewer R1, no change.
2. DEC-017 gating as a whole (contract) — accepted by the reviewer R1 for now; align contract and packet when
   DEC-017 is decided.
3. **Inside DEC-016 (to ask the employer, one at a time):**
   (a) If two Rahkaran files with the same date arrive, should the second one be accepted and only flagged (now
   implemented, DEC-016 (c) wording) or refused (R0 behaviour)?
   (b) Until you give the allowed age, should the banner use the labelled technical default of 24 hours (now
   implemented, DEC-016 (c) wording + seed 0006) or show "freshness unknown"? And what is the allowed age?
4. Lot grade recording — now gated by DEC-096 (reviewer R1).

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
Revert the step commit. Rework cycle 1 adds migration 0055 (function body only): `migrate platform_core 0054`
restores the 0052 body verbatim, then revert. No seed, no dependency change.

## Rework cycle 1 (R1 review `REVIEW.md`, VERDICT REWORK)
Fixed exactly REV-0631 .. REV-0635; nothing else changed in behaviour.

- **REV-0631 [P1] rule gates per packet decision.** `warehouse/gates.py` `OPERATION_GATES`: `postOpeningBalance`
  + DEC-095; `reserveSeparation` + DEC-097 + DEC-096; new `setLotGrade` (DEC-096), `closeGapCase` /
  `cancelGapCase` (DEC-098), `listRawCells` (DEC-101). Calls added right after `authorize` in
  `holds.set_lot_grade`, `gaps.close_gap`, `gaps.cancel_gap`, `phase06_import.raw_cells` (reserve / opening use
  their existing `require_operation`). New reasons `RESERVATION_RULE_NOT_APPROVED` (DEC-097),
  `GAP_RULE_NOT_APPROVED` (DEC-098), `RAW_CELL_RULE_NOT_APPROVED` (DEC-101) in `refusals.py` (`GATE_REASON` now 9
  decisions; golden `phase06_refusals.golden.json` regenerated: 62 reasons + 9 gates; `docs/engine/ERROR_CODES.md`).
  Tests: `test_r1_every_packet_blocked_operation_is_refused_by_its_own_decision_writing_nothing` (closed registry →
  409 for each op, nothing written; every other gate open → 409 naming exactly its own decision; reviewer probe:
  grade not written), `test_r1_opening_only_dec015_does_not_open_the_unasked_dec095_096_097_rules`,
  `test_r1_packet_and_contract_pending_p0_decisions_are_all_gated` (packet table + contract
  `pending_new_decisions` N6-n of P0 decisions); existing raw-cell, opening tests adjusted (open DEC-101 /
  DEC-095 explicitly; SNAPSHOT_UNLOTTED with DEC-095 open → `STATE_NOT_ALLOWED`, closed → `OPENING_RULE_NOT_APPROVED`).
  `phase06_world.ALL_GATES` covers the 9 decisions.
- **REV-0632 [P2] full-payload idempotency.** `postings.py`: the 5-tuple fingerprint is replaced by canonical
  request documents per scope (`receipt_doc` / `receipt_line_doc`, `move_doc`, `return_doc`, `reversal_doc`,
  `opening_doc`, `issue_doc`) compared with `stored_doc(scope, entries)` rebuilt from receipt + lots + entries:
  receipt = received_at (UTC), supply order, external ref, note, per line material, lot no, lot kind, quantity
  (stock unit), place, expiry, owner kind, customer, nominal / usable quantity, physical tag, supply order line;
  move = lot, quantity, from, to, reason; return = lot (parent of a remnant), serial, quantity, place, remnant
  flag + usable quantity, reason; reversal = entry, reason; opening = method, count, reason; issue = separation,
  items, note. Any difference → 422 `IDEMPOTENCY_PAYLOAD_MISMATCH`, nothing written; a key of another kind → 422.
  The separate post-hoc checks of opening / issue are folded into the same guard. Tests:
  `test_r1_receipt_replay_with_any_other_field_is_a_payload_mismatch` (11 field changes incl. the reviewer's
  `lot_no` probe, an extra line; the same instant in another time zone replays),
  `test_r1_move_return_reversal_issue_replays_compare_every_field`, opening mismatch in
  `test_opening_balance_from_an_approved_opening_count_once`.
- **REV-0633 [P2] labels.** `gates.py` docstring + `PROVISIONAL_LABEL` ("recommended option implemented behind its
  closed gate; not yet asked") + `DECISION_STATE` (DEC-015 `ASKED_PENDING`, DEC-095..106 `NOT_YET_ASKED`); §6
  rewritten; `test_provisional_choices_name_only_open_decisions_of_phase06` asserts no DEC-068 / approval wording
  and that no PROVISIONAL decision is in the registry. DECISION_LOG.md is not touched by the implementer
  (control/ is the orchestrator's): the orchestrator should log DEC-095..106 as "not yet asked".
- **REV-0634 [P2] DEC-016 (c).** `snapshots.account_snapshot`: refuses only a strictly older `as_of`; same `as_of`
  accepted, flagged `SAME_AS_OF` (audit `after.flags`); `snapshot_flags()`; banner via `threshold_of()` =
  parameter (`PARAMETER`) or the source's seeded threshold with its label (`TECHNICAL_DEFAULT`, 24 h) and new
  keys `threshold_hours`, `threshold_basis`, `flags`. **Migration `0055_phase06_snapshot_same_as_of`**: replaces
  only the body of `phase06_snapshot_guard()` (`as_of >= NEW.as_of` → `>`; successor `nx.as_of > NEW.as_of` →
  `>=`), reverse restores the 0052 body verbatim; no table / column / row change. Head pins moved to 0055:
  `engine/events.SCHEMA_MIGRATION_HEAD`, `tests/golden/event_catalogue.golden.json` (`schema_migration_head`
  only), `docs/integration/EVENT_CATALOGUE.md`, HEAD constants of `test_phase03/04/05/06_migrations.py` and
  `test_phase06_matrix.py`. Test: `test_snapshot_accounting_is_gated_dated_four_eyes_and_never_older` (same-date
  export accepted + flagged + supersedes; banner technical default; STALE / FRESH boundary at 24 h). Both points
  are questions inside DEC-016 (§6 question 3).
- **REV-0635 [P3] raw cells paging.** `raw_cells`: `offset` int ≥ 0, `limit` int 1..100 (bool rejected) → 400
  `VALIDATION_FAILED` / `INVALID` naming the field; tested (−1, 0, 101, "1", True; a valid page equals the slice).

Verification R1 (PG 16 at 127.0.0.1:5432, `ALEEKHAN_ENV=test`, unique `ALEEKHAN_TEST_DB_NAME=test_rw0631_*`,
`--create-db`, venv `.venv`; logs redacted with `tools/redact_paths.py --in-place`):

| # | Command | Result | Log |
|---|---|---|---|
| 8 | `ruff check .` + `ruff format --check .` (repo) | PASS (769 files formatted) | `08_r1_ruff.log` |
| 9 | `mypy platform_core` | PASS (474 files) | `09_r1_mypy.log` |
| 10 | `manage.py makemigrations --check --dry-run` | PASS (No changes detected) | `10_r1_makemigrations_check.log` |
| 11 | `pytest test_phase06_engine_pure/services/races + test_integration_events + test_redaction_persian + test_log_redaction + test_engine_rules_state` | PASS 252 (R1 review run of the same files: 247; +5 new R1 tests) | `11_r1_pytest_engine_events_redaction.log` |
| 12 | `pytest test_phase06_schema + test_phase06_db_races + test_phase06_matrix + test_phase06_migrations + test_api_contract_planned_phase06` | PASS 59 | `12_r1_pytest_phase06_schema_matrix_migrations_contract.log` |
| 13 | `pytest test_phase03_migrations + test_phase04_migrations + test_phase05_migrations` (head pin moved to 0055) | PASS 19 | `13_r1_pytest_phase03_05_migrations_head.log` |

Not run in R1: the full suite, PHASE_01–05 privacy tests of R0 log 06 (untouched code paths), API / E2E /
Playwright (no UI), private golden (no `ALEEKHAN_PRIVATE_DIR`).

## Out of scope / proposed
- Contract (06.4): add `setLotGrade` DEC-096, `closeGapCase` / `cancelGapCase` DEC-098, `listRawCells` DEC-101,
  `postOpeningBalance` DEC-095, `reserveSeparation` DEC-096 / DEC-097 to `x-aleekhan-blocked-by` /
  `planned_phase06.blocked_by_decisions` (engine is already stricter); `listRawCells` limit/offset bounds in the
  OpenAPI parameters; banner fields `threshold_hours` / `threshold_basis` / `flags` in the snapshot status schema.
- 06.5 UI: render `threshold_basis = TECHNICAL_DEFAULT` and `UNKNOWN` as a visible warning banner; show the
  `SAME_AS_OF` flag to the warehouse manager before accounting.
- DECISION_LOG.md (orchestrator): record DEC-095..106 as "not yet asked" and the two DEC-016 sub-questions.
- 06.4 API views / serializers for the planned PHASE_06 operations (engine functions are ready).
- Supply engine (suppliers, requisitions, supply orders, ETA revisions, delivery notices) — DEC-104 (a).
- Migration allowing release / close of suspended reservations; `MISSING` separation lines; colour / finish on lots.
- Requirement-run input assembly from the database.
