# PHASE_07 step 07.1 — Discovery & Contract

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.1
COMMIT SHA: PENDING (set by the orchestrator)
BRANCH/PR: claude/project-thread-w4pp16 (based on 0277598)
STATUS: PARTIAL — WORK AHEAD, phase NOT formally started; documents and planned contract finished,
        shared registers not updated, private-source facts missing
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm, ALEEKHAN_PRIVATE_DIR not set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and acceptance IDs
Discovery and contract for cutting and production (pages 21, 22, 23, 28, 48, and the PHASE_07 part of 51); WIP-01 …
WIP-04 and the phase Gate are traced in `docs/discovery/PHASE_07_DISCOVERY.md` section 1. Out of scope: quality results
(PHASE_08), finished goods (09), payroll and cost (10), AI (11), old progress records (12).

PHASE_06 is still open. This work was prepared in parallel; it does not start PHASE_07 and asks for no Gate.

No private file was read. No station, reason, tolerance, person, machine or device is invented; 13 facts are asked in
`PHASE_07_DECISION_INPUTS.md` section 16.

## 2. Actual changes (all new files)
- `docs/discovery/PHASE_07_DISCOVERY.md` — 26 conflicts (P07-C-01 … 26), 14 invariants, 13 risks, quantity model, state
  machines, permission proposal v7.0, UI binding, events, interfaces, integration list.
- `docs/discovery/PHASE_07_DECISION_INPUTS.md` — DEC-018, N7-1 … N7-13, factory facts, blocking table.
- `docs/discovery/PHASE_07_DECISION_PACKET_DRAFT.md` — Persian text, 14 questions in asking order.
- `docs/api/planned/phase-07.yaml` — OpenAPI 3.1, 98 planned operations on 89 paths, 131 own schemas, 12 tags.
- `backend/platform_core/tests/test_api_contract_planned_phase07.py` — 19 static tests.
- `reports/phase-07/step-1/`.

Not touched because other branches work on them: `control/`, `handoff/`, `docs/api/openapi-draft.yaml`,
`CONTRACT_VERSION`, the shared registers and `CHANGELOG.md`. Their content is ready in the discovery document,
section 17. No migration, model, service or screen.

## 3. Data integrity (design only)
Append-only integer ledger, buckets never negative, input rule per predecessor edge, permanent unique key per posting,
Production writes no stock, pinned package / BOM / OPC (P07-INV-01 … 14).

## 4. Security evidence
Session and one of 44 proposed permissions on every operation, none granted to a role (N7-1); 5 permissions with MFA; no
money or grade field; hall board and terminal without personal data (contract tests). Secret scan: `logs/secret_scan.txt`.

## 5. Test evidence (`logs/`)
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS, 785 files | `ruff.txt` |
| `mypy .` (backend) | PASS, 493 files | `mypy.txt` |
| OpenAPI validation of the new file | PASS, 89 paths, 98 operations | `openapi-validate.txt` |
| `pytest test_api_contract_planned_phase07.py` | 19 passed | `pytest-contract-planned-phase07.txt` |
| contract files `-m "not django_db"` | 105 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| `tools/secret_scan.py` | PASS, 0 findings | `secret_scan.txt` |
| REPORT.json against the schema | valid | `report-json-schema.txt` |

Not run: the 1111 deselected contract tests and every other DB test (no PostgreSQL here), full backend suite, front end,
Playwright, migration round trip (no migration), golden tests (no approved example).

## 6. Demo
None: documents and a planned contract.

## 7. Issues and decisions
- P0 proposals: N7-1 … N7-7. P1: DEC-018, N7-8 … N7-12. P2: N7-13. All open.
- DEC-012 is approved as (b), but its text holds no rework credit policy; that remainder is N7-2.
- Four additions to the interface agreed with PHASE_08 (discovery section 15) need that thread's confirmation.
- Two gaps in PHASE_06 (return after consumption; material above the BOM) are proposed to the warehouse owner.
- Collisions with the PHASE_08 / PHASE_11 contract parts cannot be checked here; they are on other branches.
- The mockups are not signed off; the 21_28 pack lacks `assets/` and `DESIGN_CONTRACT.json`.

## 8. Rollback
Delete the new files (revert the commit). No data, no migration.

## 9. Review request
PASS of the documents and contract as work ahead. Check first: quantity rule (section 7), P07-C-05 / 07 / 11 / 12, the
blocked and pending sets, and that no factory value is invented.

## 10. Next step (proposal only)
Formal start by the employer; then N7-1, N7-5, N7-4, N7-3 in that order. Buildable before PHASE_06 is accepted:
discovery section 14.
