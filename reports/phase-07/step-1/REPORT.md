# PHASE_07 step 07.1 — Discovery & Contract

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.1
COMMIT SHA: a4894b5 (first version), 3afadde (rework 1), 1e48a7d (rework 1b);
        42cdc72 (rework 2, reviewed PASS)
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
- `docs/discovery/PHASE_07_DISCOVERY.md` — 30 conflicts (P07-C-01 … 30), 18 invariants, 14 risks, quantity model, state
  machines, permission proposal v7.0, UI binding, events, interfaces, integration list.
- `docs/discovery/PHASE_07_DECISION_INPUTS.md` — DEC-018, N7-1 … N7-13, factory facts, blocking table.
- `docs/discovery/PHASE_07_DECISION_PACKET_DRAFT.md` — Persian text, 14 questions in asking order.
- `docs/api/planned/phase-07.yaml` — OpenAPI 3.1, 101 planned operations on 92 paths, 135 own schemas, 12 tags.
- `backend/platform_core/tests/test_api_contract_planned_phase07.py` — 26 static tests.
- `reports/phase-07/step-1/`.

Not touched because other branches work on them: existing files in `control/` (only the new
`control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md` was added, by the orchestrator), `handoff/`, `docs/api/openapi-draft.yaml`,
`CONTRACT_VERSION`, the shared registers and `CHANGELOG.md`. Their content is ready in the discovery document,
section 17. No migration, model, service or screen.

## 3. Data integrity (design only)
Append-only integer ledger, buckets never negative, input rule per predecessor edge, permanent unique key per posting,
Production writes no stock, pinned package / BOM / OPC (P07-INV-01 … 18).

## 4. Security evidence
Session and one of 44 proposed permissions on every operation, none granted to a role (N7-1); 5 permissions with MFA; no
money or grade field; hall board and terminal without personal data (contract tests). Secret scan: `logs/secret_scan.txt`.

## 5. Test evidence (`logs/`)
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS, 786 files | `ruff.txt` |
| `mypy .` (backend) | PASS, 493 files | `mypy.txt` |
| OpenAPI validation of the new file | PASS, 92 paths, 101 operations | `openapi-validate.txt` |
| `pytest test_api_contract_planned_phase07.py` | 26 passed | `pytest-contract-planned-phase07.txt` |
| contract files `-m "not django_db"` | 112 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| `tools/secret_scan.py` | PASS, 0 findings | `secret_scan.txt` |
| throw-away simulation of all quantity rules (rework 2) | 0 invariants broken in 9 000 runs of 140 steps; every switched-off rule noticed | `quantity-rules-simulation.txt` |
| older simulation of the replacement rule (rework 1) | superseded: its rounding was corrected in rework 2 | `replacement-rule-simulation.txt` |
| REPORT.json against the schema | valid | `report-json-schema.txt` |

Not run: the 1111 deselected contract tests and every other DB test (no PostgreSQL here), full backend suite, front end,
Playwright, migration round trip (no migration), golden tests (no approved example).

## 6. Demo
None: documents and a planned contract.

## 7. Issues and decisions
- P0 proposals: N7-1 (PROVISIONAL (a) under DEC-068), N7-2 … N7-7. P1: DEC-018, N7-8 … N7-12. P2: N7-13. All open except N7-1.
- DEC-012 is approved as (b), but its text holds no rework credit policy; that remainder is N7-2.
- PHASE_08 accepted the four interface additions; three small points wait for PHASE_08 / 09 (section 13).
- Two gaps in PHASE_06 (return after consumption; material above the BOM) are proposed to the warehouse owner.
- Collisions with the PHASE_08 / PHASE_11 contract parts cannot be checked here; they are on other branches.
- The mockups are not signed off; the 21_28 pack lacks `assets/` and `DESIGN_CONTRACT.json`.

## 8. Rollback
Delete the new files (revert the commit). No data, no migration.

## 9. Review request
PASS of the documents and contract as work ahead. Check first: quantity rule (section 7), P07-C-05 / 07 / 11 / 12, the
blocked and pending sets, and that no factory value is invented.

## 10. Next step (proposal only)
Formal start by the employer; then N7-5, N7-4, N7-3 in that order (N7-1 asked, PROVISIONAL). Buildable before PHASE_06 is accepted:
discovery section 14.

## 11. Rework 1 (after REVIEW.md, verdict REWORK on a4894b5)
Committed as 3afadde.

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
| PHASE_09 thread | receipt event and reversal, `production_fg_receipt_mirror`, P07-INV-16, serial status ownership, customer returns P07-C-30 (settled in rework 1b, section 12) |
| PHASE_06 facts | REMNANT is a new lot; UNLOTTED never serves graded lines (discovery section 15) |

Still open: tool readiness for shoe lasts and tools named only by kind needs a toolroom record (F-14); the hold status of
a batch needs a read service of PHASE_08.

## 12. Rework 1b (additions agreed with PHASE_08 and PHASE_09)
Committed as 1e48a7d. Services and rules only, no new HTTP operation. Partly replaced by section 13 (receipts, names of the
returned-goods service).

| Point | Change |
|---|---|
| Taking a disposition back | `reverse_quality_disposition`, whole and once, six refusal cases, state changes, P07-INV-09 / 18 (discovery 8, 15); `reverseProductionEntry` refuses such entries |
| Customer returns | `open_customer_return_rework`, batch kind CUSTOMER_RETURN outside order quantity, completion and credit; P07-INV-03, 04, 05, 17; first submission: number 1, origin REWORK, no parent, `customer_return_id` set |
| Final gate | `is_final_gate` on batch operation and submission, fixed at work-order release, `FINAL_GATE_UNCLEAR` |
| Calibration | FAILED ranks above EXPIRED and ends only with a later PASS; `valid_until` is null for a failed calibration |
| PHASE_09 events | `fg.receipt.confirmed`, `fg.receipt.reversed`, whole receipts |
| Quoted numbers | a contract test compares the counts in the discovery document with the contract |

To confirm with PHASE_08 / 09 (discovery section 15): `returned_qty` added to the return service, because Production
cannot check the limit without it; the link from a QC release id to its disposition (a stricter rule applies until then);
no way yet to take back a wrongly opened return batch. The new rules are argued, not simulated; tests are planned for
07.3 (discovery section 16).

## 13. Rework 2 (REVIEW.md round 2, verdict REWORK on 1e48a7d)
The commit of this round is recorded by the orchestrator.

| Issue | Change |
|---|---|
| REV-0909 | Finished quantity = min(released at the final gate, good output of the last operation). Receipts, FG_RECEIVED, completion and closing use it; undo or scrap below the received quantity is refused (`GOODS_ALREADY_RECEIVED`). Fields `finished_qty`, `receivable_qty`; P07-INV-16 |
| REV-0910 | Split and merge refuse instead of moving: table per operation in discovery 7.3.1, `SPLIT_UNITS_NOT_FREE`, `MERGE_BATCH_NOT_FREE`, no split or merge with a net receipt |
| REV-0911 | `apply_fg_receipt` and `reverse_fg_receipt` are called inside PHASE_09's transaction under the batch lock; lock order work batch, QC release, stock balance; events only for other readers. The stricter per-submission rule is gone, net receipts per disposition count |
| REV-0912 | One allowance per operation from cumulative totals, a request shows its increment, computed again after a merge |
| REV-0913 | Table of reversible ledger kinds (7.3.2), `ENTRY_NOT_REVERSIBLE`; a split leaves at least one unit (`SPLIT_TAKES_WHOLE_BATCH`) |
| REV-0914 | All commits named here and in REPORT.json |
| PHASE_08 / 09 | `open_returned_goods_rework` with CUSTOMER_RETURN and STORE_BLOCKED; batch and submission carry `source_kind` and `source_id`; `receivable_quantity` = what remains; `quality_hold_state`, UNKNOWN stops the start (`QUALITY_HOLD_UNKNOWN`) |

Rules corrected because of the simulation: (1) the allowance is rounded step by step along the route, not straight from the
scrapped operation; (2) earlier operations may make more good units than planned × m after a replacement, so N7-2 now
says that such units earn nothing beyond the plan; (3) a receipt is not reversed when units of the batch were already sent
back and would no longer be covered (`RECEIPT_GOODS_SENT_BACK`).

To confirm with PHASE_08 / 09: the name of the read service for the release record; how a wrongly opened returned-goods
batch is taken back; whether a product hold after the release stops a receipt.
