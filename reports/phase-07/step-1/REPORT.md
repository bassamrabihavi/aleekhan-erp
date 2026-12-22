# PHASE_07 step 07.1 — Discovery & Contract

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.1
COMMIT SHA: a4894b5 (set by the orchestrator)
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

No private file was read. No station, reason, tolerance, person, machine or device is invented; 14 facts are asked in
`PHASE_07_DECISION_INPUTS.md` section 16.

## 2. Actual changes (all new files)
- `docs/discovery/PHASE_07_DISCOVERY.md` — 30 conflicts (P07-C-01 … 30), 16 invariants, 14 risks, quantity model, state
  machines, permission proposal v7.0, UI binding, events, interfaces, integration list.
- `docs/discovery/PHASE_07_DECISION_INPUTS.md` — DEC-018, N7-1 … N7-13, factory facts, blocking table.
- `docs/discovery/PHASE_07_DECISION_PACKET_DRAFT.md` — Persian text, 14 questions in asking order.
- `docs/api/planned/phase-07.yaml` — OpenAPI 3.1, 101 planned operations on 92 paths, 132 own schemas, 12 tags.
- `backend/platform_core/tests/test_api_contract_planned_phase07.py` — 22 static tests.
- `reports/phase-07/step-1/`.

Not touched because other branches work on them: `control/`, `handoff/`, `docs/api/openapi-draft.yaml`,
`CONTRACT_VERSION`, the shared registers and `CHANGELOG.md`. Their content is ready in the discovery document,
section 17. No migration, model, service or screen.

## 3. Data integrity (design only)
Append-only integer ledger, buckets never negative, input rule per predecessor edge, permanent unique key per posting,
Production writes no stock, pinned package / BOM / OPC (P07-INV-01 … 16).

## 4. Security evidence
Session and one of 44 proposed permissions on every operation, none granted to a role (N7-1); 5 permissions with MFA; no
money or grade field; hall board and terminal without personal data (contract tests). Secret scan: `logs/secret_scan.txt`.

## 5. Test evidence (`logs/`)
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS, 786 files | `ruff.txt` |
| `mypy .` (backend) | PASS, 493 files | `mypy.txt` |
| OpenAPI validation of the new file | PASS, 92 paths, 101 operations | `openapi-validate.txt` |
| `pytest test_api_contract_planned_phase07.py` | 22 passed | `pytest-contract-planned-phase07.txt` |
| contract files `-m "not django_db"` | 108 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| `tools/secret_scan.py` | PASS, 0 findings | `secret_scan.txt` |
| throw-away simulation of the replacement rule | new rule: 0 above plan in 12 000 runs | `replacement-rule-simulation.txt` |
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

## 11. Rework 1 (after REVIEW.md, verdict REWORK on a4894b5)
The rework itself is not committed yet; the orchestrator commits it.

| Issue | Change |
|---|---|
| REV-0901 | Tool not ready and quality hold of batch or lot are fixed start blockers (discovery 8.1, inputs section 5, packet question 2, contract `start_blocker_rule`, reasons `TOOL_NOT_READY`, `BATCH_ON_QUALITY_HOLD`, `LOT_ON_QUALITY_HOLD`). N7-5 now asks only about a missing skill record and a missing committed plan; default = no record, no start; the supervisor override is shown as a departure from the handoff and is not defaultable. Expired / revoked / learner always blocks (`SKILL_NOT_VALID`). Conflicts P07-C-27 … 29; what cannot be read today (lasts, tools by kind) is said openly. Contract test added |
| REV-0902 | Formula with multipliers and rounding up, ceiling for every operation, two examples, proof, `SCRAP_USED_BY_REPLACEMENT`, `cancelReplacement` with `REPLACEMENT_ALREADY_USED` (discovery 7.2, 7.3, P07-INV-15). Simulation log; property test listed for 07.3. Contract test for the reasons |
| REV-0903 | State SCRAPPED, HOLD → SCRAPPED, "attainable" rule, order completion and `short_qty` (discovery 8, contract). State tests listed for 07.3 |
| REV-0904 | `StandardState` has NOT_DECIDED; earned minutes are null until N7-2 is decided, also on `getLineBoard`. Contract test added |
| REV-0905 | `closeWorkOrder` and `withdrawLineSplit` added |
| REV-0906 | `startReworkActivity` waits for N7-5 and follows the same blockers |
| REV-0907 | TC/05 cited beside ROLES in N7-9 and in the packet; default unchanged (b) |
| REV-0908 | `commit_sha` = a4894b5 in REPORT.json and REPORT.md |
| PHASE_09 thread | receipt event and reversal, `production_fg_receipt_mirror`, P07-INV-16, serial status ownership, customer returns as open item P07-C-30 (discovery section 15) |
| PHASE_06 facts | REMNANT is a new lot; UNLOTTED never serves graded lines (discovery section 15) |

Still open: tool readiness for shoe lasts and tools named only by kind needs a toolroom record (F-14); the hold status of
a batch needs a read service of PHASE_08; event names of PHASE_09 are not fixed.
