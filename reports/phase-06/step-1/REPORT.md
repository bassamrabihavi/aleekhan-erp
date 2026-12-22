# PHASE_06 step 06.1 — Discovery & Contract

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.1
COMMIT SHA: pending (set by orchestrator at commit)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (documents + planned contract); private-source facts PENDING (see 7)
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Discovery and contract for the material warehouse, Rahkaran Excel import, separation (جداسازی), GAP case, aggregated
requirement, material QA and stock count (pages 18, 19, 20, 24 shared with PHASE_08, 43, 44 shared with PHASE_12, 49).
Acceptance traced in `docs/discovery/PHASE_06_DISCOVERY.md` §1 / §11: WH-01 … WH-05 and the related inventory /
Rahkaran / GAP rows of `GLOBAL_ACCEPTANCE_CASES.csv` (none is tagged PHASE_06 literally; matched by topic), plus the
page QA rows of the UI catalogues. Out of scope: `x-aleekhan-conventions.out_of_scope_phase_06` (any write to
Rahkaran or legacy workbooks, price / valuation / accounting, WIP execution — PHASE_07, finished-goods / QC — PHASE_08,
full reconciliation dashboard — PHASE_12).

**Private-source gap (honest statement):** this step ran on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`. No Rahkaran
export, warehouse workbook (legacy_wh_xlsm), count sheet, unit list or supplier list was read. Nothing here is derived
from their contents. No factory value (opening balance, stock figure, conversion factor, freshness threshold, supplier,
price) is invented. Questions that need the files are in `PHASE_06_DECISION_INPUTS.md` §6 (work-machine groups).

## 2. Actual changes
New:
- `docs/discovery/PHASE_06_DISCOVERY.md` — scope per entity, conflicts **C-201 … C-255 (55)**, decided vs open,
  ownership, reuse of PHASE_00–05 (import framework / staging / conflict queue / freshness, material master and
  approved UOM conversions, BOM aggregate, PHASE_05 requirement consumer), data table + **INV-06-01 … INV-06-14**,
  state machines (§8), UI binding for the 7 pages (§9), contract summary (§10), risks **R-95 … R-112 (18)**, Gate trace.
- `docs/discovery/PHASE_06_DECISION_INPUTS.md` — DEC-015, DEC-016, DEC-017, DEC-033 (options a/b/c, consequences,
  recommendation, what is blocked), related DEC-019 / 025 / 030 / 067, questions §6, new proposals **N6-1 … N6-13**, §8
  blocking table.
- `docs/discovery/PHASE_06_DECISION_PACKET_DRAFT.md` — employer-facing Persian packet text in suggested asking order
  (asked-time placeholders for the orchestrator).
- `backend/platform_core/tests/test_api_contract_planned_phase06.py` — 13 tests pinning the planned contract.
- `reports/phase-06/step-1/` — this report, REPORT.json, `logs/`.

Modified:
- `docs/api/openapi-draft.yaml` 0.15.0-draft → **0.16.0-draft**, additive only (`git diff --patience --numstat`:
  7153 insertions, 2 deletions = `version` and `summary` lines). Adds **81 planned operations on 68 paths**
  (warehouse-stock 20, supply-material 16, integration-import 13, warehouse-reservation 9,
  integration-reconciliation 7, warehouse-gap 6, warehouse-snapshot 5, material-quality 5; `x-aleekhan-status:
  planned`, `x-aleekhan-step: '06.4'`, not routed), 123 schemas, 16 parameters, 8 tags, a 0.16.0 description
  paragraph, `x-aleekhan-conventions.planned_phase06` and `out_of_scope_phase_06`.
- `backend/platform_core/api/views.py` — `CONTRACT_VERSION = "0.16.0-draft"`.
- `backend/platform_core/tests/test_api_phase03_contract.py`, `test_api_phase04_contract.py`,
  `test_api_phase05_contract.py` — version assertion 0.16.0-draft (comment only otherwise).
- Append-only: `docs/discovery/CONFLICTS.md`, `DATA_TABLE.md`, `STATE_TRANSITIONS.md` §9, `MOCK_UI_BINDING.md` §11,
  `RISKS.md`, `docs/security/PERMISSION_MATRIX_DRAFT.md` §14 (PROPOSED v6.0, not seeded; new roles warehouse_officer,
  warehouse_manager, qa_inspector, supply_manager, data_integration_officer), `docs/api/API_RUNTIME.md` §23,
  `CHANGELOG.md` (0 deleted lines per `git diff --numstat`).

No migration, no model / view / service / UI code, no fixture, no real data mutated.

Contract facts: 37 proposed permissions (8 with MFA step-up), 11 operations blocked (409 `RULE_NOT_APPROVED`) by
DEC-015 / DEC-016 / DEC-017, 19 operations carry `x-aleekhan-pending-proposal`, 30 refusal reasons mapped to existing
top-level error codes. Rahkaran operations are import-only (Excel) and every snapshot carries `as_of`; quantities are
non-negative decimal text with a UOM code; no money / price / value field in any PHASE_06 schema; only the warehouse
posts receipts (supply never writes stock).

## 3. Data integrity (design only, no DDL in this step)
Planned in DATA_TABLE (INV-06-01 … 14): append-only stock ledger, no negative balance (CHECK + row lock), no double
count (idempotency key + unique source reference per import row), reservation never exceeds free, QA hold excluded from
free, raw cell kept beside every parsed value (WH-05), snapshot immutable with `as_of`, material codes as strings,
every write transactional + idempotent + audit + outbox.

## 4. Security evidence
- Every planned operation requires the session and a proposed permission; none public (contract test). No role holds a
  PHASE_06 permission until matrix v6.0 is decided (N6-1).
- Approvals / adjustments carry MFA step-up (8 permissions, contract test).
- No price / cost / value property in PHASE_06 schemas (contract test). Note R-104: `engine/redaction.py` deny-list has
  no price/value/tax words yet — proposed for 06.4.
- Secret scan: 0 findings — `logs/secret_scan.txt`. Logs redacted with `tools/redact_paths.py`.

## 5. Test evidence (`reports/phase-06/step-1/logs/`; run on cloud-vm, Python 3.12)
| Command | Result | Log |
|---|---|---|
| `ruff check .` + `ruff format --check .` | PASS (729 files formatted) | `ruff.txt` |
| `mypy .` (backend) | PASS (450 source files) | `mypy.txt` |
| `manage.py makemigrations --check --dry-run` (settings_test) | PASS "No changes detected" (DB unavailable warning) | `makemigrations-check.txt` |
| OpenAPI validation | PASS: 3.1.0, 0.16.0-draft, 465 paths, 570 operations | `openapi-validate.txt` |
| `pytest -q platform_core/tests/test_api_contract_planned_phase06.py` | 13 passed | `pytest-contract-planned-phase06.txt` |
| `pytest -q` contract files `-m "not django_db"` | 84 passed, **1 failed (pre-existing)**, 864 deselected | `pytest-contract-static-all.txt` |
| same failing test against HEAD contract | fails identically on HEAD (not caused by 06.1) | `pytest-phase05-preexisting-failure-on-HEAD.txt` |
| **Orchestrator fix** (root cause: DEC-013/069/071/073/085/086/089 are APPROVED but their operations still carried `x-aleekhan-provisional-by`): 13 markers moved to `x-aleekhan-decided-by`; `implemented_phase05.provisional_operations` reduced to DEC-034/087/090/091/014; PHASE_03/05 contract tests' PROVISIONAL maps updated (phase03 now asserts the 4 die-code/extraction ops are decided-by) | static contract 97 passed / 0 failed; DB contract files 03/04/05/06 **746 passed / 0 failed** | `pytest-contract-db-after-marker-fix.log` |
| `python3 tools/secret_scan.py` | PASS (findings=0) | `secret_scan.txt` |

Pre-existing failure: `test_api_phase05_contract.py::test_every_phase05_operation_needs_session_and_a_matrix_v5_permission`
— 13 PHASE_05 operations still carry `x-aleekhan-provisional-by` for decisions now APPROVED in the decision log
(DEC-013, DEC-069, DEC-071, DEC-073, DEC-085, DEC-086, DEC-089). Not fixed here (out of scope).

Not run: DB-backed tests (no PostgreSQL on this VM), full backend suite, frontend lint / vitest, Playwright (no UI
change), migration round-trip (no migration), golden tests (no private sources — not faked).

## 6. Demo
Nothing for the employer to try (documents + planned contract). `GET /api/v1/version` reports
`contract_version: 0.16.0-draft` after deploy.

## 7. Issues / decisions
- **DEC-015 (P0)** recommendation (a): strict meaning (free = on hand − reserved − QA hold; negative never allowed);
  postings return 409 until decided.
- **DEC-016 (P0)** recommendation (c): snapshot valid with `as_of` + freshness flag; re-import creates a new snapshot,
  never overwrites; threshold value must come from the employer (not defaulted).
- **DEC-017 (P0)** recommendation (b): reuse PHASE_04 approved UOM conversion (second-person approval); factors stay
  PROPOSED until approved; no factor invented.
- **DEC-033 (P1)** recommendation (a): tool fabrication supply recorded separately from material purchasing.
- New proposals **N6-1 … N6-13** need DEC ids (next free: DEC-094), recommendation (a) each. PHASE_06-blocking: N6-1,
  N6-2, N6-3, N6-4, N6-5, N6-8, N6-13; partly: N6-6, N6-7, N6-9, N6-11; not: N6-10, N6-12.
- Private-source facts (§6 work-machine questions) must be read on the work machine.
- UI mockups for pages 18 / 19 / 20 / 24 / 43 / 44 / 49 not signed off (DISCOVERY §9).

## 8. Rollback
Docs / contract / tests only: revert the step commit. No data, no migration.

## 9. Review request
PASS requested. Check: additivity of the OpenAPI change (`git diff --diff-algorithm=patience --stat`), blocked /
pending / MFA sets in `test_api_contract_planned_phase06.py`, Rahkaran read-only, no negative quantity pattern, no
money fields, no invented factory value, no private-source content.

## 10. Next step (proposal only)
06.2 Database after N6-1 / N6-2 / N6-8 answers (or PROVISIONAL defaults under DEC-068); DEC-015 / DEC-016 asked now.
