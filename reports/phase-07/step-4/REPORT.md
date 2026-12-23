# PHASE_07 step 07.4 — HTTP API, stops (DEC-119) and personal figures (DEC-120)

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.4
COMMIT SHA: not committed yet (first part in the WIP commit 0868475)
BRANCH/PR: claude/project-thread-w4pp16
STATUS: PARTIAL — WORK AHEAD, phase NOT formally started, PHASE_06 not accepted; material, labels and devices are missing
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm, PostgreSQL 16, ALEEKHAN_PRIVATE_DIR not set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and acceptance IDs
The HTTP API over the services of 07.3 part B, for WIP-01 to WIP-04, and the operations that DEC-119 (a) and DEC-120 (c) opened. No
acceptance case is closed: no screen, no material, nothing of another phase connected. The rework of 07.3 (REV-1001 to 1010) is in
`reports/phase-07/step-3/REPORT.md`, section 21.

## 2. What is served
Of the 103 planned operations 97 are routed.

| | Operations |
|---|---|
| Work (83) | orders, batches, bundles, floor, approvals, transfers, shifts, stops, reasons, stations, boards, personal figures, and the reads of maintenance and offline conflicts |
| 409 `RULE_NOT_APPROVED` with `decision_id` (13), as in PHASE_05 and 06 | DEC-018: `issueBundleLabel`, `lookUpBundleLabel`, `registerTerminalDevice`, `revokeTerminalDevice`, `resolveOfflineConflict`. DEC-121: `getPublicLineBoard`. DEC-123: `cancelWorkOrder`. DEC-124: `openMaintenanceOrder`, `registerMeasuringInstrument`, `recordCalibration`, `addSparePartNeed`, `completeMaintenanceOrder`, `cancelMaintenanceOrder` |
| 409 `OFFLINE_NOT_ALLOWED` (1) | `syncOfflineEvents` (DEC-018, offline part (a)) |
| Not routed (6) | the material operations: no service, waits for PHASE_06 |

Permission of matrix v7.0 per action, record scope by line (another line is 404), Idempotency-Key, If-Match and ETag, pages, request id, rate
limits, problem answers with the reason, no DELETE. `openapi-draft.yaml` and CONTRACT_VERSION are unchanged: the served paths carry
`x-aleekhan-served: work-ahead` in `docs/api/planned/phase-07.yaml`, and the parity test reads them from there. Other phases keep their rule.

**DEC-119 (a).** `downtimes.py`: start, resolve, cancel by the supervisor (or production manager); the operator only pauses his own work.
`approveReasonCode` by another person. No reason is seeded.

**DEC-120 (c).** `getOperatorPerformance` (`performance.py`): the person sees his own rows (404 if he took no part), the supervisor his line,
production manager and `management_viewer` everybody. One row per person and operation, in the order of names, no total, no ranking, no export,
no earned figure. Work of a group is marked (`group_work`) and not divided. Minutes in stops outside the control of
the operator are shown apart, each once. `recordShiftPresence`: yes or no, no reason; the event names nobody, the audit names the people but
never the answer. Matrix 0703 grants `production.performance.read`; 36 permissions are granted, 8 withheld.

**Serial.** The first start moves ALLOCATED to IN_PRODUCTION. 0701 replaces the guard of 0020 with its own text plus this one step, allowed only
when work on the serial exists; the reverse puts the text of 0020 back.

**Contract changes** (planned file): `route_decisions` (create batch), `line_split_request_id` (split), `from_good` (scrap) added; new
`withdrawShift`; new fields `group_work`, `rework_person_min`, `truncated`, `row_version` (presence); `rework_no` removed, no column holds it.
Bundles are served: they need neither label nor device.

## 3. Data integrity
Migrations 0700, 0701 and 0703 edited in place (unreleased; `docs/db/PHASE_07_ERD.md`, section 1). `production_qc_submission` and
`production_fg_receipt` did not change. Every write audits and emits in its own transaction; a repeated key writes nothing.

## 4. Security evidence
Role grid of 13 roles over all routed operations; another line's record, stale version and repetition tested per write; presence and figures by role.
Sensitive answers are `no-store`. Figures of a person never leave through an event.

## 5. Test evidence (`logs/`)
PostgreSQL 16, each group on its own database. State: the tree of this report.

| Check | Result | Log |
|---|---|---|
| ruff, format, mypy (583 files), check, makemigrations --check | pass | `ruff.txt`, `mypy.txt` |
| HTTP of PHASE_07 and the planned contract | 81 passed | `api07.log` |
| success of every working operation, validated against the contract | 83 of 83 | `api07_success_coverage.txt` |
| services of 07.3 and 07.4 | 139 passed, 1 failed: a count in the test still expected the two DEC-120 commands to wait | `phase07_services.log` |
| that file after the correction, which now names the commands | 12 passed | `phase07_shifts_rerun.log` |
| two sessions at once; cross-phase services | 74 passed | `phase07_races.log` |
| guards by SQL, schema | 69 passed | `phase07_guards.log` |
| random runs against the database and through the services | 92 passed | `phase07_equivalence.log` |
| engine | 434 passed | `phase07_engine.log` |
| migrations up, down, up; matrix v7.0 | 8 passed | `phase07_migrations.log` |
| migrations of PHASE_02 to 06 | 29 passed (1, 5, 9, 5, 9); a first run in one process was stopped by me as too slow | `migrations_old_*.log`, `migrations_old.log` |
| registries, other contracts, BOLA, outbox | 146 passed | `registries.log` |
| contracts of PHASE_01 to 04; 05 and 06 | 870; 304 passed | `contract_p0104.log`, `contract_p0506.log` |
| route and permission parity | 5 393 passed | `authz_parity.log` |
| roles, serials, orders, integration of earlier phases | 427 passed | `roles.log` |
| privacy of all phases | 153 passed | `privacy.log` |
| round trip from empty, to zero, up again: no difference | pass, 46 844 lines equal | `roundtrip.log` |
| planned contract and engine again, after the last text changes | 187 passed | `contract_final_docs.log` |
| secret scan | 0 findings | `secret_scan.txt` |

Not run: full CI (DEC-083), UI, golden tests with factory figures (none approved), load.

## 6. Demo
None: no screen and no seeded reason, station or calendar.

## 7. Issues and decisions
Files of other modules touched, smallest additive change: `product_identity/serials.py` (`mark_in_production`), `engine/events.py`,
`engine/rules.py`, `api/urls.py`, `tests/openapi_contract.py`, `tests/test_api_contract.py`, `tests/test_phase05_step7_privacy.py`,
`tests/test_api_phase06_contract.py`, `tests/test_engine_rules_state.py`, event goldens and catalogue.

**For the employer** (short Persian text in `docs/discovery/PHASE_07_DECISION_PACKET_DRAFT.md`, part 4)
1. How long are the figures of a person and the presence kept? Not decided; nothing is deleted (F-10).
2. Questions 1 to 3 and 6 to 9 of part 4.
3. DEC-121 to DEC-124, the rest of DEC-018, the SWU number.

**Technical**
1. The operator and `management_viewer` have no `production.shift.read`. Management finds the shift that runs now on the line board; the
   operator has no way to find the id of a shift yet, and nobody but the holders of `production.shift.read` finds an older one.
2. Presence has no read of its own: only the answer of the command shows it.
3. Work outside the planned window (overtime) belongs to no shift and is in no person's figures (F-7).
4. A good unit that the same work spoils later counts as good and as scrap of the person.
5. `min_persons`: discovery says nothing; the strict reading is proposed in the packet, not built.

## 8. Rollback
Revert the files. Databases with 0700 to 0703: recreate, or go back to 0059 with the old files.

## 9. Review request
PASS for the served part. Please look at `performance.py`, `api/phase07/common.py` (scope) and the serial guard.

## 10. Next step
Proposal only: 07.5, the screens over the 83 working operations.
