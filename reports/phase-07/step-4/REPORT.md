# PHASE_07 step 07.4 — HTTP API, stops (DEC-119) and personal figures (DEC-120)

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.4
COMMIT SHA: 26f3c38 (first part in the WIP commit 0868475)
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
| Work (84 since rework 1, before 83) | the hall board since rework 1; orders, batches, bundles, floor, approvals, transfers, shifts, stops, reasons, stations, boards, personal figures, and the reads of maintenance and offline conflicts |
| Rule open (12) | Only `lookUpBundleLabel` answers 409 `RULE_NOT_APPROVED` to a real role. The other 11 need a permission that is withheld from every role until the decision, so everybody gets 403; the 409 behind it is shown by tests with a granted right (REV-1029). DEC-018: `issueBundleLabel`, `lookUpBundleLabel`, `registerTerminalDevice`, `revokeTerminalDevice`, `resolveOfflineConflict`. DEC-123: `cancelWorkOrder`. DEC-124: `openMaintenanceOrder`, `registerMeasuringInstrument`, `recordCalibration`, `addSparePartNeed`, `completeMaintenanceOrder`, `cancelMaintenanceOrder` |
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
never the answer. Matrix 0703 grants `production.performance.read`; 36 permissions are granted, 8 withheld (37 and 7 since rework 1).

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
3. DEC-122 (approved, not built), the rest of DEC-018, the SWU number. DEC-121, DEC-123 and DEC-124 are APPROVED since.

**Technical**
1. The operator and `management_viewer` have no `production.shift.read`. Management finds the shift that runs now on the line board; the
   operator has no way to find the id of a shift yet, and nobody but the holders of `production.shift.read` finds an older one.
2. Presence has no read of its own: only the answer of the command shows it.
3. Work outside the planned window (overtime) belongs to no shift and is in no person's figures (F-7).
4. A good unit that the same work spoils later counts as good and as scrap of the person.
5. `min_persons`: discovery says nothing; the strict reading is proposed in the packet, not built.

## 8. Rollback
Revert the files. Databases with 0700 to 0703: recreate, or go back to 0060 with the old files.

## 9. Review request
PASS for the served part. Please look at `performance.py`, `api/phase07/common.py` (scope) and the serial guard.

## 10. Next step
Proposal only: 07.5, the screens over the 83 working operations.

## 11. Rework 1 (REV-1026 to REV-1032), merge of PHASE_06 and DEC-121
Commit: e981e51, except the merge (`5ae5512`).

**Merge of the PHASE_06 branch (06.8, matrix v6.1).** 15 conflicts. 0700 now depends on `0060_dec015_matrix_v61`, and 0703 builds v7.0 on v6.1. `test_nothing_of_v61_is_lost`
and the reverse test compare every other grant before and after. Tests on exactly the committed tree: section below, first three rows.

| Issue | What was done | Test |
|---|---|---|
| REV-1026 P1 | `command` answers the existing record with the status of the contract and writes one audit row `production.<command>.no_change` (`effect: none`), no event, no ledger entry | presence, target and station again without a change; all 14 keyed commands repeated after their stored answers were deleted (`Person.whole`) |
| REV-1027 P2 (REV-1020) | `recorded_by` in the ledger only for the person himself and for holders of `production.performance.read` on the line of the entry; otherwise null, and nullable in the contract. A caller without a fresh second factor still sees it where he holds the right; the figures themselves ask for it | `test_who_recorded_an_entry_is_not_shown_to_everybody`: a batch on two lines, Quality, production manager |
| REV-1028 P3 | The shared text check of `api/phase01/common.py` refuses NUL and lone surrogates: 400 `INVALID_CHARACTER`. Text inside free JSON objects (`map`) and lists is not covered | `test_a_text_the_database_cannot_keep_is_refused` |
| REV-1029 P3 | Section 2 above and the text of `shift_views.py` | none |
| REV-1030 P3 | Line board and own work read figures for 50 batches at a time and stop behind the last shown row. 201 batches of one order, shared busy machine: own work about 330 ms (all at once 1130 ms), line board about 300 ms; there all 201 rows are shown, so nothing is cut (`board_time.txt`) | `test_boards_compute_only_what_they_show` |
| REV-1031 P3 | A stop begins not before the day of the last shift of the line, or of an older open one; without a shift, today; a machine stop that began earlier allows its own start. **Assumption**, no number invented | `test_a_stop_begins_on_the_day_of_the_last_shift`, year 0001 |
| REV-1032 P2 | Solved by the merge | `ops/db/roles_check.sh`: 352 passed, 0 failed (`roles_check.log`) |

**Later: DEC-121 is APPROVED** (employer, 2026-12-24 08:23 UTC; the display account by its own card, 08:28 UTC) and the account is built, section 14. The two paragraphs below are the state of this round.

**DEC-121 (a), PROVISIONAL by the 2-hour default since 2026-12-23 20:55 UTC, not approved.** In `policy.PROVISIONAL` / `IN_FORCE`, not in `APPROVED`; removing one line in
`engine/rules.py` closes it again. `getPublicLineBoard` shows line, RUNNING / STOPPED / NO_SHIFT, alerts and time; the percent is null and `NOT_DECIDED`. Granted to production manager
and line supervisor (his lines). Our own readings: STOPPED means an open stop that names the line as a whole; alerts are STOP_OPEN, MACHINE_DOWN and BATCH_ON_QUALITY_HOLD.
The rule "no percent for a line with one person" (`HIDDEN_SMALL_GROUP`) has nothing to hide until the SWU number exists and is not built.

**The display account is not built; this needs a decision.** It is not small and additive: DEC-052 (approved) says there is no shared terminal account, and
`test_no_directory_or_shared_account_kinds` holds that. It would need a new account kind (constraint `ck_user_account_kind`, a migration of the users table), the value in the shared contract, its own
session length (an operator session ends after 12 hours at most), a role with this one right, and a rule that no other right can be given to it.

| Check | Result | Log (`logs/rework1/`) |
|---|---|---|
| merge tree: matrix, warehouse, parity, services and HTTP of PHASE_07 | 313, 157, 5442, 114, 46 passed | `merge_*.log` |
| merge tree: migrations of PHASE_03 to 06 | 5, 9, 5, 9 passed | `merge_m03.log` to `merge_m06.log` |
| merge tree: static | pass, 589 files | rerun below |
| HTTP and planned contract | first run 3 failed (audit name of the target command; two test inputs), then 86 passed | `api_shifts_first_run.log`, `api07.log` |
| success of every working operation | 84 of 84 | `api07_success_coverage.txt` |
| orders, people, stops, boards, shifts, store | first run 1 failed (order of two guards), then 98 passed | `services_orders_first_run.log`, `phase07_services.log` |
| approvals, floor, engine | 183 passed | `services_approvals_floor_engine.log` |
| approvals, floor and races of the floor again on the final tree; planned contract and rule registry | 47; 15; 53 passed | `services_approvals_floor.log`, `floor_races.log`, `planned_contract_final.log` |
| races of the floor; other races and cross-phase | 15; 60 passed | `floor_races.log`, `phase07_races.log` |
| guards, schema; equivalence, walk; engine | 69; 92; 436 passed | `phase07_guards.log`, `phase07_equivalence.log`, `phase07_engine.log` |
| migrations and matrix v7.0 | 9 passed | `phase07_migrations.log` |
| registries, privacy, contracts, roles, parity | 148; 153; 870 and 304; 427; 5393 passed | `registries.log`, `privacy.log`, `contract_*.log`, `roles.log`, `authz_parity.log` |
| static, makemigrations --check | pass, 590 files; no model change | `static.txt` |
| round trip up, to zero, up | pass, schema difference empty, 46 856 lines | `roundtrip.log` |
| secret scan | 0 findings | `secret_scan.txt` |

Not run: full CI (DEC-083), UI, realistic load.

**Files of other modules touched in this round:** `api/phase01/common.py` (REV-1028), `engine/rules.py`, `tests/test_engine_rules_state.py`, `tests/test_api_phase06_contract.py`.
`production_qc_submission` and `production_fg_receipt` did not change.

## 12. After round 2 (REV-1041 to REV-1044)
Commit: `3167dac5`.

| Issue | What was done | Test |
|---|---|---|
| REV-1041 | The hall board shows STOPPED only for an open stop that names nothing but the line; a stop with a machine is an alert (`STOP_OPEN`, `MACHINE_DOWN`) | `test_the_hall_board_names_no_person_and_no_order`, extended |
| REV-1042 | Behaviour unchanged. The limit is marked as our assumption in `downtimes.py`; packet, part 4, question 10 asks whether the production manager may record yesterday's stop late, with a reason | after the answer |
| REV-1043 | Behaviour unchanged; known limit in discovery, section 8 (Transfer) | none |
| REV-1044 | Contract text of `getPublicLineBoard` names the two roles that hold the right, and STOPPED as above | planned contract test |

| Check | Result | Log (`logs/rework2/`) |
|---|---|---|
| HTTP of the shifts and of the grid, stops, boards, planned contract | 91 passed, 1 failed: my new contract text had lost the reference to DEC-112 | `tests.log` |
| planned contract after the correction | 35 passed | `planned_contract_rerun.log` |
| ruff, format, mypy | pass, 590 files (two earlier runs found one line too long, a docstring) | `static.txt` |

## 13. DEC-124 (a): repair orders and calibration (page 51), and two merges of PHASE_06
Commit: `bf306be1` (first version as WIP `05edf0d3`; merge up to c3a92cc: `ea737a5a`; merge up to 6161e15: `990677ac`).

### 13.1 Merges
| Conflict of substance | Resolution |
|---|---|
| Migration order | 0700 depends on `0061_dec017_matrix_v62`; 0703 starts from 6.2 for the two warehouse roles and puts them back on 6.2. `owner_admin` stays 6.1 |
| 0061 changed in place (6161e15): `warehouse.gap.cancel` for `warehouse_manager`, new label of the close | 0703 only adds rows of its own, so its code needs no change. `test_nothing_of_v61_and_v62_is_lost` and the reverse test hold the new grant and row too; the migration tests of PHASE_03 to 05 take out the rows of 0061 and of 0703 |
| Approved rules | PHASE_06's nine decisions and ours side by side; PHASE_06's texts for its own |
| Two text checks for one thing (REV-1028, REV-0956) | PHASE_06's body parser stays, it covers keys, nested text and depth. Ours in `api/phase01/common.py` is removed; the answer is now 400 `INVALID`, not `INVALID_CHARACTER`, and nothing in the frontend read the old code |
| `test_phase06_engine_services`: "the registry is exactly the PHASE_06 decisions" (no conflict, failed) | "contains them"; the exact list stays in `test_engine_rules_state` |
| `_ensure_matrix_v62` of PHASE_06 (6161e15; no conflict) rewrites the label of the GAP close even when it is right; the app role may not, so `roles_check.sh` failed | written only when it differs (`devtools/phase06_factories.py`). PHASE_06 needs the same correction on its branch |

A database that has the earlier 0061 (before 6161e15) must be recreated: the file changed in place.

### 13.2 What was built
| | |
|---|---|
| Services | `production/maintenance.py`: open, add a part need, complete, cancel; register an instrument, record a calibration |
| HTTP | the six operations of page 51; new reads `listCalibrationRecords` (history with certificates) and `status` of `listMaintenanceOrders`. Contract: 107 operations on 96 paths; `completed_at` may be left out, then the server's clock counts |
| Rights | `maintenance.order.manage`, `maintenance.instrument.manage`: `maintenance_officer` only; 39 permissions granted, 5 withheld. Quality reads instruments and calibrations. No new role or permission |
| Permanent key | new table `maintenance_posting` (append-only) for the four commands that add a record: `production_posting` belongs to a work order. 44 tables. Complete and cancel take the version |
| Database | no order for a retired machine or a cancelled stop, none closed before it was opened, no need on an ended order, no calibration ahead of time or for a retired instrument, the key names its row |
| Locking | adding a need raises the version of the order: who completes it without having seen the need gets 412 |
| Audit, events | `maintenance.order.opened/.completed/.cancelled`, `.spare_part_need.added`, `.instrument.registered`, `.calibration.recorded`; ids and codes only |

An order neither stops nor releases a machine. A part need reserves, buys and moves nothing. No machine, instrument, interval or reason is seeded or proposed.
`production_qc_submission` and `production_fg_receipt`, `ports.py` and `interfaces.py` did not change.

### 13.3 Our stricter readings, for the employer
Points 1 and 2 are settled since, section 14: a calibration may be recorded without its certificate, with a visible warning (employer, 2026-12-24 11:33 UTC), the officer uploads it, and he reads the units.

1. **Certificate.** A PASS without a certificate is accepted and shown as missing. This one is the reading of the contract, not the stricter one: the maintenance officer has no right to upload a document, so a duty would stop every
   calibration. To decide: is it a duty, and who uploads it?
2. **Units.** The officer may not read the material list (`material.master.read`), which also holds the units. The page cannot offer him a unit or a material for a part need until he gets the right.
3. A planned day in the past is refused; without a day it is shown as missing.
4. An order ends neither before it was opened nor ahead of time: a repair done earlier is entered with the time of entry, the real time in the note.
5. An officer bound to one line sees only its machines; instruments, and machines without a line, need the factory-wide role.
6. A calibration is never corrected or deleted. A wrong FAIL ends with a PASS of a later day; a PASS with a too long validity is limited by a second one of the same day.
7. Missing in the design, not built: retiring or renaming an instrument, changing the day or text of an open order, filling `supply_reference`.
8. From the factory (F-11): the instruments, certificates and ends of validity.

### 13.4 Tests
Runs on the tree after 6161e15 (`logs/dec124/after_6161e15/`):

| Check | Result | Log |
|---|---|---|
| matrices 6.x and 7.0, schema 01 to 07, migrations of PHASE_07 | 160 passed | `matrix.log` |
| warehouse, exact-factor proposals | 168 passed | `warehouse.log` |
| maintenance, shifts, guards, HTTP grid, planned contract | 134 passed | `maintenance_shifts.log` |
| registries | 162 passed | `registries.log` |
| contracts and route parity; privacy | 6173; 135 passed | `contracts.log`, `privacy.log` |
| migrations of PHASE_03, 04, 05, 06 | 5, 9, 5, 9 passed | `migrations03.log` to `migrations06.log` |
| 2xx per working operation | 94 of 94 | `api07_success_coverage.txt` |
| roles of the database first run 355 passed, 1 failed (13.1, last row); then 356 passed; the tests that use the corrected helper again: 65 passed | `roles_check_first_run.log`, `roles_check.log`, `races_and_flows.log` |
| round trip up, to zero, up | pass, schema difference empty | `roundtrip.log` |
| ruff, format, mypy (598 files), makemigrations, secret scan, frontend | pass; 268 frontend tests | `static.txt` |

Not repeated, because 6161e15 touches nothing they use (`logs/dec124/`): services of PHASE_07 194, database rules 164, races 37, engine 443, orders and floor in `api07.log` (93). The first
merge alone (`logs/merge0061/`): all groups pass; the warehouse group had 1 failure of 353 (row 5 of 13.1), 44 passed after the correction (`warehouse_rerun.log`).
The runs of PHASE_03 and 04 that the coordinator stopped are not evidence and were removed.
In the first version five test expectations (`first_run_services.log`, `first_run_http.log`) and one syntax error in a new trigger were corrected before these runs.

Not run: full CI (DEC-083), browser tests, load.

**Outside production, additive:** `engine/events.py`, `engine/rules.py`, `ops/db/grants.sql`, `ops/db/roles_check.sh`, `backend/scripts/db_roundtrip.sh`, `test_engine_rules_state.py`, `test_api_phase06_contract.py`.
**Rollback:** revert the files; a database goes back to 0061 with these files, refused while a PHASE_07 table has rows.

## 14. Screen account, stop reasons, held pieces, returned goods, certificates (part 3, 2026-12-24)
Commit: `c279c2c9`, on top of the merge of PHASE_06 up to 07013c96 (`d12981d6`).

### 14.1 What was built
| Point | Built |
|---|---|
| Hall screen (DEC-121, exception to DEC-052) | Account kind DISPLAY, created by the owner with `createUser`; role `hall_display`, granted by the owner, holds `production.public_board.read` only. Service and database: no other role for it, the role for nobody else, no second permission in the role, no change of kind, no position, roster member or task. It reaches the board, its session, `getMe`, own permissions, sign out and own password; every other operation answers 403, a new view too. Outside the internal network sign-in and every request are refused by the existing check. `disableUser` ends its sessions at once. The page opens by itself after sign-in |
| Reasons of a line stop (F-3, DEC-119) | `0702` enters the six, ACTIVE, naming DEC-119 and the time of the answer instead of two people. `outside_operator_control` is NULL = not decided; the personal figures show such minutes apart (`undecided_stop_min`), page 28 says it. The application can neither add a reason with a decision nor leave the question open. Undo: retire a reason, or migrate back while nobody touched the six |
| Held pieces (DEC-150 (a)) | QC_HELD stops no start or resume any more; hold or unknown hold of the batch or a lot, and missing material, still do (TC13, parametrised test). Held units are not worked on, handed over, received or shown as available |
| `open_returned_goods_rework` | Port `goods_decision` (closed while nothing is connected), same text as on the branch of PHASE_08. STORE_BLOCKED and RECEIPT_REVERSED: the call must equal the record (outcome, serial, batch, quantity, in force), "not your own submission" applies to `decided_by`, the caller needs `rights.hand_over`. A customer return names no disposition: it keeps the decide right and the check on the caller. The audit names both people |
| Migration test | the migrations above ours go back first, untimed; 90 s and every assertion kept |
| Certificate (N7-13b) | `attachCalibrationCertificate`: one file, existing pipeline (type, size, quarantine, virus scan), always a new document of that calibration. No right on documents: the officer cannot list, read, download or change any, not even this one. `certificate_state` NONE / CHECKING / REJECTED / ATTACHED on calibration and instrument; only ATTACHED ends the warning. One per calibration, another only after a rejected scan. Permanent key |
| Units | `listMaintenanceUnits`: code and name of the active units, under `maintenance.order.manage` |

Contract 109 operations on 98 paths; 45 tables; one new event. One role is new, no permission.

### 14.2 The screen and the session limits
Unchanged (DEC-051): 12 h at most, so somebody signs the screen in **at least once every 12 hours**; the idle limit of 2 h is not reached, the page
reads every 30 s; at most 3 sessions per account, the oldest ends; the password expires after 90 days; the first one is for once, valid 72 h.
Without configured internal networks (`ALEEKHAN_INTERNAL_CIDRS`) the screen is refused everywhere.

### 14.3 Material per item (checked, nothing built)
The planned design holds use and waste **per item**: a receipt mirrors one warehouse ISSUE entry with one material and one lot, and
`recordMaterialConsumption` writes USED or WASTE on that receipt, per operation. Figures per group are sums of it, never the other way. Missing for DEC-122:
1. which items are measured: a dated list of items. It cannot follow from the material kind, which knows LEATHER and LINING but no upper («پستایی»);
2. a mark "measured" or "computed from the BOM" on each figure: the contract has none;
3. each type must be an item of its own in the material list; opening stock without lots is exact per item, not per lot;
4. a WASTE entry has room for a reason, and that list is empty (F-3).

A planned waste per item has its place in the BOM line and in a waste rule for one material. No figure exists; none is assumed.

### 14.4 Our readings and open points
1. **Employer:** is each of the six reasons outside the operator's control? Reasons for pauses, scrap, rework and waste.
2. "Machine failure" asks for the record in Maintenance first (`needs_machine`): our rule P07-INV-12, not his word.
3. A certificate is class S2, and a wrong one that passed the scan cannot be replaced. Both ours.
4. **PHASE_08:** its notes let the quality manager call `open_returned_goods_rework` with the decide right. For goods of the store only `hand_over` counts now, so that role needs it, or the coordinator decides otherwise.
5. Two orders can no longer share one decision of Quality through the service, because a decision names one batch. The race test now runs on one order; the database rule for two is still tested (`test_phase07_db_races`).

### 14.5 Files outside production
Tables of PHASE_01, in 0700, 0701 and 0703: `platform_user` (kind DISPLAY, `ck_user_display_internal_only`), triggers on `platform_user`, `platform_role_assignment`,
`platform_role_permission`, `platform_position_assignment`, `platform_work_task`; PHASE_05: a trigger on `workforce_member`.
Code: `identity/` (models, users, roles, sessions), `org/service.py`, `workflow/tasks.py`, `workforce/roster.py`, `documents/service.py` (split into parts, doors unchanged), `api/session_auth.py`,
`api/phase01/` (common, auth_views), `engine/` (events, rules). Tests of phases 01 to 06: identity, schema, privacy 02 and 03, migrations 04 and 05, contract 06, rules state. `docs/api/openapi-draft.yaml` (enum), event catalogue and golden, `ops/db/`, `db_roundtrip.sh`.
Frontend: `App.tsx`, `api/phase01.ts`, `api/phase07.ts`, `lib/labels.ts`, `HallBoardPage.tsx`, `ShiftSupervisorPage.tsx`.

### 14.6 Tests (`logs/part3/`)
| Check | Result | Log |
|---|---|---|
| screen, reasons, certificates, held pieces, interfaces, maintenance | 81 passed | `phase07_new.log` |
| engine of PHASE_07 | 468 passed | `phase07_engine.log` |
| database rules | 147 passed | `phase07_guards.log` |
| races | 36 passed, 1 failed (14.4, point 5); after the change of the test the two files 22 passed | `phase07_races_first_run.log`, `phase07_races_rerun.log` |
| services | 119 passed | `phase07_services.log` |
| HTTP and planned contract | 97 passed, 1 failed (a list expected without the six reasons); then 98 passed | `api07_first_run.log`, `api07.log` |
| migrations, matrix 7.0, schema of PHASE_07 | 18 passed | `migrations_07.log` |
| migrations of PHASE_03 and 04; 05 and 06 | 14; 14 passed | `migrations_03_04.log`, `migrations_05_06.log` |
| matrix 6.x, schema 02 to 06 | 195 passed | `matrix_schema.log` |
| registries | 150 passed | `registries.log` |
| identity, organisation, documents, workflow of PHASE_01 | 197 passed, 1 skipped (no real virus scanner here), 1 failed (list of roles) | `phase01_touched.log` |
| privacy 01 to 06 | 181 passed, 2 failed (list of roles) | `privacy.log` |
| the three files with the list of roles, and the screen, again | 92 passed | `roles_and_rights_rerun.log` |
| contracts, route parity, BOLA | 6653 passed, **1 failed, not from this work** | `contracts.log` |
| roles of the database | 358 passed | `roles_check.log` |
| round trip up, to zero, up | pass, schema difference empty | `roundtrip.log` |
| ruff, format, mypy (596 files), makemigrations, secret scan, tsc, eslint | pass | `static.txt` |
| frontend, PHASE_01 and 07 | 70 passed | `frontend_vitest.log` |

**The open failure:** `test_api_phase05_contract.py::test_every_phase05_operation_needs_session_and_a_matrix_v5_permission`. Commit `afacf803` made DEC-090 APPROVED in the
register, the shared contract still marks its operation as provisional. It belonged to PHASE_05 and was left alone; the merge `b1c741d4` closed it (section 15).

Not run: full CI (DEC-083), the other frontend tests, browser tests with a real screen account, a real virus scanner, load.

**Rollback:** revert the files. A database goes back to 0061 with these files, refused while a PHASE_07 table has rows other than the six untouched reasons, or while a screen account exists.

## 15. Joining page 51, corrections after the end of the day (part 4, 2026-12-24)
Commit: `8d4ad0e3` (the number DEC-154 followed in `2e62bfcd`). No migration, no new permission, table, event or operation.

**Merges of PHASE_06 around this part**
| Merge | Up to | What it brought |
|---|---|---|
| `db05c514` | f09b305c | review of 06.8 and its final documents |
| `b1c741d4` | 887d6371 | shared contract 0.21.0-draft: approved decisions carry their "decided by", with guard tests. It closes the known DEC-090 failure of `test_api_phase05_contract.py`. Tests after it (`logs/merge887/`): 44, 107, 377, 376 and 155 passed, frontend 300 passed |

| Point | Built |
|---|---|
| `closeCommand` | open to whoever may send any write of this contract (`require_sender`, the permissions are read from the routed views; contract: `x-aleekhan-permission-any-of`), for his own keys only, without a second factor. Permission class `SessionOperation`, default policy: the guard test `test_production_views_use_allowlisted_permissions_and_default_policy` stopped a first version with a policy of its own; the test is unchanged |
| `closed_keys._known` | looks in `maintenance_posting` too, so a recorded maintenance write is known after its idempotency record is gone |
| Answers for page 51 | order: `opened_at`, `result_note` (DONE), `cancellation_reason` (CANCELLED). Lists of orders, instruments and calibrations: `as_of`. `certificate_state` was there already |
| A shift nobody handed over (employer, 2026-12-24 14:07:36 UTC, "Packet part 4, question 8") | `policy.corrected_by` and `line_corrects_until`: the line corrects while the shift is OPEN and its day has not ended (24:00 Asia/Tehran), then only the production manager; the late handover works and gives no turn back. Clock of the database, behind the locks. `corrected_by` on entries and shifts, `line_corrects_until` on shifts |

**Our readings, for the employer:** (1) a shift whose calendar ends after midnight stays with the line until its planned end, because DEC-117 (a) gives the operator his
own entry during his shift. (2) The rule covers ledger entries; presence, stops and targets keep their own rules. **Changed after round 3 (REV-1182), section 16.**

**Limit:** complete and cancel of a maintenance order, and the PHASE_05 stop commands of page 51, take a version and have no permanent key. If their idempotency
record were deleted, a closed key could still be reported as not recorded. No job deletes these records today, and a second attempt meets the version check.
The marker of a closed key itself expired after 24 hours in this part (REV-1183); corrected in section 16.

| Check (`logs/part4/`) | Result | Log |
|---|---|---|
| PHASE_07 services, HTTP, planned contract | 282 passed (before the last change of `closeCommand`; closed keys, shifts, corrections and display ran again after it) | `join_related.log` |
| shared contracts, route parity, BOLA, contracts 01 to 06 | 6661 passed, 2 failed: the known DEC-090 one, and the guard test above | `join_contracts.log` |
| after the change of `closeCommand` | 5578 passed | `join_contracts_rerun.log` |
| privacy 01 to 06, matrices 6.x and 7.0, schema and migrations of PHASE_07 | 213 passed, 1 failed: section 9 of the discovery did not name `closeCommand` under the permission of the contract; discovery corrected, test unchanged | `join_privacy_matrix.log` |
| matrix 7.0, planned contract, contract of PHASE_07 after that | 60 passed | `join_matrix_rerun.log` |
| races of PHASE_07 | 24 passed | `join_races.log` |
| ruff, format, mypy (597 files), makemigrations | pass | `join_static.txt` |

`join_new.log` is the first run (92 passed, 1 failed: a wrong expectation of the test about `it_ops`, whose right on devices is withheld), corrected in `join_closed_keys.log` (16 passed).
Not run: the engine and database rule groups (not touched), the round trip (no migration changed), full CI.

## 16. After review round 3, a wrong count between two lines, late line stops (part 5, 2026-12-24)
Commit: points 1 to 6 as WIP `4aa2bfc6`; late stops, the hook for PHASE_09 and the last tests: `31f55abd`; decided quantity and posted pieces in `goods_decision`: `624015da`. Tests on the merged tree `1945d56f` (page rework of
07.5 and PHASE_06 up to c64af738, which changes no backend file).

### 16.1 What was built
| Point | Built |
|---|---|
| REV-1182 | After the end of the day (DEC-154) only the production manager records presence, revises the target and cancels a stop: `REVERSAL_WINDOW_CLOSED` for everybody else. Until then every right stays as it was. Ending a stop that still runs stays with the line |
| REV-1183 | The marker of a closed key expires in the year 9999 (`closed_keys.NEVER`), also a refusal that somebody asked about. No table changed. `idempotency.purge_expired` says what comes first before anybody schedules it: the commands with a version leave no permanent trace of their key |
| REV-1184 | `recordCalibration` refuses every document id (400 `INVALID`); a certificate comes only through `attachCalibrationCertificate` |
| REV-1163, REV-1165 | The four writes for machine stops of PHASE_05 answer a closed key with `COMMAND_CANCELLED`; a release later than the clock of the server is refused |
| `ports.goods_decision` | several rows for one disposition, one per outcome and source batch, each with what was really posted out. The call finds its row by both and compares serial, quantity and "in force". RELEASED opens nothing |
| A wrong count both lines confirmed (packet part 4, question 9 (a), PROVISIONAL) | `sendBackBatchTransfer`: the receiver sends back, with a written reason, every complete set his line has not used. The sender counts and hands over again in a new row (`recount_of`), the receiver counts anew. First figures stay; one count goes back once and is counted again once |
| A stop of an earlier day nobody recorded (question 10 (a), PROVISIONAL) | `startProductionDowntime` with `late_reason`, and `ended_at` when it is over. Production manager only; it lies in the past and over no recorded stop of the line (`STOP_OVERLAPS`); `recorded_late`, `late_reason`, `recorded_at` in the API, the mark also in the audit and on page 28. The figures of that day are computed when read and follow |

Both provisional rules are one line each in `policy.PROVISIONAL`. Without it: `SEND_BACK_RULE_NOT_APPROVED`, `LATE_STOP_RULE_NOT_APPROVED`. They have no DEC number, so the refusal names DEC-068.

Database: `production_batch_transfer` has the new state and five columns, `production_downtime` has `late_reason` (0700, in place); guards `phase07_transfer_guard` and
`phase07_late_downtime` (0701, in place). No new table, role or permission. Contract: 110 operations on 99 paths, 96 refusal reasons. A database with the earlier 0700 or 0701 must be recreated.

Page 28: "شمارش و دریافت" and "شمارش دوباره" among the alerts, sending back inside "اصلاح ثبت", the late stop inside "توقف خط".

### 16.2 Our readings, for the employer
1. The calendar day decides for presence, target and stops, whether the shift was handed over or not. A stop outside every opened shift belongs to its own calendar day.
2. A wrong count is sent back by whoever has the turn to correct on the receiving line: its supervisor, then the production manager; never the person who handed over. Used sets stay counted.
3. If the right count is zero there is nothing to hand over again; the reminder on page 28 stays.
4. A late stop begins no earlier than the day of the first shift of the line; nobody named a limit of age. "Of the same line" is taken literally: a stop of another station counts too.
   So a supervisor who enters today a stop that began yesterday and still runs is refused as well; the production manager enters it, the line ends it.
5. A wrong late stop with an end cannot be taken back, because a finished stop is never cancelled. To decide: may the production manager do it?

### 16.3 PHASE_09
Its trigger lets no reversal of a receipt commit without a `dispatch_return`. `tests/phase07_reversal.py` (`taken_back`) is the one way our tests reverse a receipt; without PHASE_09 it adds nothing.
**It always uses `unreceived_alone`, never `send_receipt_back`.** That one needs a receipt of the store (`fg_receipt`) and a release of Quality; our tests have neither, and `dispatch_return.receipt` cannot name what does not exist.
Tried on a copy of their branch (4db8a656) with our change: see the table. The trigger itself is not tested by us.

### 16.4 Files of other phases
PHASE_05: `api/phase05/maintenance_views.py` (one import, four calls), `maintenance/register.py` (two lines). Shared: `engine/idempotency.py` (docstring), `engine/events.py` (one event), `docs/engine/README.md`,
`docs/integration/EVENT_CATALOGUE.md` with its golden. Tests: `test_phase05_engine_services.py`: a stop released in 2030 is now one of the past, and the count of events leaves out those of page 51, which had made it fail since `c279c2c9`.

### 16.5 Tests
| Check (`logs/part6/`, on the final tree unless said otherwise) | Result | Log |
|---|---|---|
| services of PHASE_07, with send back and late stops | 262 passed | `phase07_services.log` |
| two sessions at once | 39 passed | `phase07_races.log` |
| engine, equivalence, database rules, schema and matrix 7.0, events, rules state | 665 passed | `phase07_engine_guards.log` |
| HTTP and planned contract | 113 passed | `api07.log` |
| contracts 01 to 06, route parity, BOLA, idempotency | 6735 passed | `contracts.log` |
| privacy 01 to 06, matrix 6.x, schemas 01 to 06 | 418 passed | `privacy_matrix_schema.log` |
| migrations of PHASE_07 and 03; 04; 05; 06 | 8; 9; 5; 9 passed | `migrations_03_07.log`, `migrations_04.log`, `_05`, `_06` |
| round trip up, to zero, up | pass, schema difference empty | `roundtrip.log` |
| roles of the database | 358 passed | `roles_check.log` |
| ruff, format, mypy (608 files), makemigrations, secret scan (tree) | pass | `static.log` |
| machine stops of PHASE_05 (part 5) | 47 of 48 passed; the file of the failed one again: 21 passed | `../part5/phase05_stops.log`, `../part5/phase05_engine_services_rerun.log` |
| our six files on a copy of the PHASE_09 branch, with its trigger (107 failed there before) | 223 passed | `phase09_branch.log` |
| frontend lint, typecheck, build; unit tests | pass; 327 passed | `frontend_static.log`, `frontend_vitest.log` |
| E2E: all specs of PHASE_07 and `phase05.spec.ts` | 72 passed, 1 failed, 6 behind it not run; that spec again after the correction: 14 passed | `e2e.log`, `e2e_maint_rerun.log` |
| fidelity, enforced, lowest width: 22, 23, 28, 48, 51 | 95.2, 95.3, 95.3, 97.6, 97.0 % | `fidelity.log`, `fidelity.md` |

The E2E run used the Chromium that is installed here (build 1243) in the place of the one this Playwright asks for (1248), as in 07.5.

First runs that failed and what was changed: `phase05_stops_first_run.log` (the two tests above; `phase05_stops.log` is the second try, 1 failed: a stale version in the corrected test). `logs/part5/e2e_page28.log`: the new spec asked for a second line without a
split, corrected in the spec. `e2e.log`: a test of page 51 still handed `recordCalibration` a document id (REV-1184); it now uses the upload and the scan (the second run, `e2e_maint_second_run.log`, failed on a first correction that the database refused). Late stops: a test an hour after midnight showed that the first shift of a line may begin the evening before; service and test corrected.
Once, four groups ran at the same time on two databases; those results were thrown away. The runs of 04 to 06 and of the fidelity that a restart of the server cut off are no evidence (`part5/migrations_04_05_06.log`, `part5/fidelity_28.log`).

Not repeated since part 5, because nothing they use changed: the machine stops of PHASE_05.
Not run: full CI (DEC-083), load, a real virus scanner.

**Rollback:** revert the files; a database goes back to 0061 with these files, refused while a PHASE_07 table has rows.

## 17. Starting only on the own line, and a faster way back over 0700 (part 7, 2026-12-25)
Commit: `546f6521`, on `f5a75025`.

### 17.1 Own line (packet part 4, question 7 (a), PROVISIONAL by the two-hour rule)
| Point | Built |
|---|---|
| Rule (`production/ownline.py`) | `startOperation`, `startReworkActivity` and `resumeActivity` only on an own line: the home line and every line he is assigned to today (roster of PHASE_05, the same reading as the presence of a shift). Checked behind the locks |
| Refusals (409) | `LINE_NOT_OWN`; `PERSON_HAS_NO_LINE` when the roster knows no line of him. Texts in `labels07.ts` |
| Help | the supervisor of that line starts it with `member_ids`, and resumes it. Counting, pausing and closing stay with everybody who takes part |
| Page 23 | offers ready work of all own lines; a paused work on another line says why "ادامه" is off; the same without a line. A person with an assignment but no home line sees the assigned line |
| Switch | one line in `policy.PROVISIONAL`; "b" = every line as before; without the line a start elsewhere answers `OWN_LINE_RULE_NOT_APPROVED` |

Contract: `own_line_rule`, 98 refusal reasons (before 96). No table, right or migration for it.

**Our readings, for the employer.** (1) The scope of the role is not used as "his line". (2) The rule looks at who presses the button: a colleague of the line who
takes part in the same group work may resume it for the helper too. (3) Whoever supervises a line may start his own work there.
(4) Work accepted before the person was moved stays his; after a pause the supervisor resumes it.

**Gap, closed by section 54 of step 5 and by 19.1.** No page lets a supervisor start or resume work for a helper; only the API does. Until one has it, help on another line cannot be started from the screens.

### 17.2 Migration 0700
Every key and constraint already stood in its `CreateModel`, so what PHASE_08 did (moving them there) had nothing left to join. The time went into Django: it
built the historical models of the whole application again for each of the 49 steps. They now run as one operation (`InOneStep`, in the file itself).

| | before | after |
|---|---|---|
| back from 0703 to 0061 | 43.4 s | 4.0 s |
| 0700 alone, back | 37.0 s | 3.4 s |
| forward from 0061 to 0703 | 22.0 s | 4.2 s |

The dumps at 0700, at 0703, back at 0061 and after a round trip are identical, as is the one from an empty database; so are the SQL statements and their order in both directions
(`migration_0700.log`). A database that has the earlier 0700 needs nothing: same name, same schema. The test of the way back now allows 40 s instead of 90.

### 17.3 Tests (`logs/part7/`)
| Check | Result | Log |
|---|---|---|
| services of PHASE_07 and rules state, two halves | 166 and 122 passed | `phase07_services.log`, `phase07_services_2.log` |
| HTTP and planned contract | 116 passed | `api07.log` |
| two sessions at once | 39 passed | `phase07_races.log` |
| engine, equivalence, schema, matrix; database rules | 535; 62 passed | `phase07_engine_schema.log`, `phase07_guards.log` |
| migrations of PHASE_07; 06 | 3; 9 passed | `phase07_migrations.log`, `migrations_06.log` |
| round trip | pass, schema difference empty, 47 400 lines | `roundtrip.log` |
| roles of the database | 358 passed | `roles_check.log` |
| ruff, format, mypy (610 files), makemigrations, secret scan (tree) | pass | `static.log` |
| frontend lint, typecheck, build; unit tests | pass; 330 passed | `frontend_static.log`, `frontend_vitest.log` |
| E2E page 23, final tree | 12 passed | `e2e_terminal_final.log` |
| E2E pages 23, writes; hall, late answers (before the last two texts of page 23) | 22; 12 passed | `e2e.log`, `e2e_hall_late.log` |
| fidelity of page 23, enforced | 95.3 % at the lowest width | `fidelity.log`, `fidelity.md` |

The first run of the new tests failed in three places, all in the tests (a client inside an outer transaction, an assignment created as ended); corrected. Chromium 1243 stands in for 1248 as in part 6.
Not run: contracts and privacy of phases 01 to 06, migrations of 03 to 05, the other E2E specs of PHASE_07, full CI (DEC-083), and the branches of PHASE_08 and PHASE_09 with this 0700.

**Rollback:** revert the files; nothing in a database changes.

---

## 18. PHASE_06 up to 0063, review round 4, an absent supervisor (part 8, 2026-12-25)
Commit: committed in 3061ea76; on `546f6521`. The merge of PHASE_06 (`95194758`) is a commit of its own; everything else of this section comes after it.

### 18.1 Merge of PHASE_06 (matrix 6.3, time method, contract 0.22.0-draft)
| Place | Resolved to |
|---|---|
| order of the migrations | 0700 depends on `0063_dec011_time_method`; the way back, the round trip and the factories of PHASE_07 end there too |
| matrix 7.0 (0703) | starts from version 6.3 of production manager and planning manager and goes back to it. `time_standard.publish` stays with the planning manager; `test_nothing_of_v61_to_v63_is_lost` |
| rules in force | DEC-011 of PHASE_06 and the rules of PHASE_07 side by side |
| events | the list of PHASE_07, with everything PHASE_06 added |
| merged without a conflict, wrong all the same | 0700, 0703, `phase07_factories.py`, `db_roundtrip.sh`, the ERD, `test_phase07_matrix.py`, `test_phase04_dec011.py` (it named 0063 as the last migration) |

### 18.2 Review round 4
| Point | Changed |
|---|---|
| REV-1215 | `_within` counts what a decision opened as STORE_BLOCKED and as RECEIPT_REVERSED together. `apply_fg_receipt` is untouched |
| REV-1216 | the next count sent back between the two lines takes the rest of the earlier ones, so `sent_back_qty` may be more than `received_qty` of its row. The CHECK `sent_back_qty <= received_qty` became a rule of the trigger: at most the count and that rest. Both orders tested. **Limit:** without a next count (the right number is zero) the rest stays with the receiving line; there the wrong entry is undone first |
| REV-1217 | a late stop names only a machine stop that overlaps its own time (`INVALID` on `machine_downtime_id`), in the service and in the database |
| REV-1218 | sections 16 and 17 and `REPORT.json` name their commits |
| DEC-158, DEC-159 | refusals, policy, contract, discovery, ERD and golden files. The own-line rule (question 7) and 18.3 (question 6) have no number yet; their refusals name DEC-068 |

### 18.3 The supervisor of the next shift is absent (packet part 4, question 6 (a), PROVISIONAL)
Asked 2026-12-24 23:24 UTC; by the two-hour rule not in force before 2026-12-25 01:24. One line in `policy.PROVISIONAL` switches it off (`SUPERVISOR_RULE_NOT_APPROVED`).

| Point | Built |
|---|---|
| Service (`production/standin.py`) | the production manager names another supervisor of that shift with a written reason, only while a handover waits for the present one |
| Refused | `NO_HANDOVER_WAITS`, `SUPERVISOR_NOT_OF_LINE` (409); `SUPERVISOR_HANDED_OVER`, `SUPERVISOR_IS_MANAGER` (403); the same person again (400) |
| Afterwards | the new one accepts or disputes. The old one neither decides nor withdraws the shift. Who opened it, presence, targets, entries and figures stay |
| API | `getShiftSupervisorChoice`, `replaceShiftSupervisor` on `/production/shifts/{shift_instance_id}/supervisor`; a shift also names `opened_by`, `supervisor_replaced_at` and `receiver_shift_instance_id`. Contract: 112 operations on 100 paths, 102 refusal reasons |
| Database | four columns, two CHECKs, `phase07_supervisor_guard`: with whom, who, when and why; only while a handover waits; never who handed over |
| Record | audit with reason, before and after; event `production.shift.supervisor_replaced`, which names nobody |

**Our readings, for the employer.** (1) No other production manager can be named either, also one who is a supervisor too. (2) A closed shift gets another supervisor as well when the
handover before it still waits. (3) The new supervisor cannot withdraw the shift, because he did not open it. (4) The replaced one keeps the ordinary rights of his role on
the line. (5) The row keeps the last change; earlier ones are in the audit.

**Gap, closed by section 19.** No page yet (page 28).

### 18.4 Tests (`logs/part8/`)
| Check | Result | Log |
|---|---|---|
| services of PHASE_07 and rules state, two halves | 158 and 147 passed | `phase07_services.log`, `phase07_services_2.log` |
| two sessions at once | 40 passed | `phase07_races.log` |
| database rules | 62 passed | `phase07_guards.log` |
| engine, equivalence, schema, matrix 7.0 | 535 passed | `phase07_engine_schema.log` |
| HTTP of PHASE_07 and planned contract | 119 passed | `api07.log` |
| contracts 01 to 06, planned contracts, route parity, BOLA, events | 6716 passed | `contracts.log` |
| privacy 01 to 06 | 188 passed | `privacy.log` |
| PHASE_04 time (DEC-011, services, engine, flows) | 108 passed | `phase04_time.log` |
| services of PHASE_05 and 06, flows of PHASE_05 | 86 passed | `phase05_06_services.log` |
| migrations 03 to 07 | 31 passed | `migrations_03_07.log` |
| schemas 00 to 06, matrix 6.x | 231 passed | `schema_matrix_all.log` |
| round trip | pass, schema difference empty, 47 526 lines | `roundtrip.log` |
| roles of the database | 360 passed | `roles_check.log` |
| ruff, format, mypy (616 files), makemigrations, secret scan (tree) | pass | `static.log` |
| frontend typecheck, lint; unit tests | pass; 333 passed | `frontend_static.log`, `frontend_vitest.log` |

The first run of the database rules had one failure (`phase07_guards_first_run.log`): an older test changed the supervisor of a shift freely to set up its case, which the new guard
refuses. The test now asks for that refusal and sets the case up without triggers. The merge alone: `merge_matrix_migrations.log` (189 passed) and `merge_contracts.log` (919 passed;
files of 18.2 and 18.3 were already being edited during that run, so `contracts.log` is the evidence).

Not run: E2E and fidelity (no page changed; the frontend got only five texts), the other tests of phases 00 to 06, full CI (DEC-083), load, and the branches of PHASE_08 and PHASE_09 with these migrations.

**Rollback:** revert the files; a database goes back to 0063 with these files, refused while a PHASE_07 table has rows. One with an earlier 0700 or 0701 is recreated.

---

## 19. What the supervisor reads before a start, and voiding a wrong late stop (part 9, 2026-12-25 and 2026-12-28)
Commit: committed in a8efa262 (first half saved as WIP `b40d2a7c`; built on `d20327b6`). Not reviewed. Pages: section 55 of step 5.

### 19.1 Two reads for the supervisor (`production/startfor.py`)
Both need `production.activity.record` on the line itself, without the "own" reading: an operator and another line get 404, the production manager 403. Nothing else is new in the matrix.

| Operation | Says | Does not say |
|---|---|---|
| `findLineHelpers` (`GET /production/lines/{line_id}/helpers?q=`) | active people whose home line is another one or none: name, id, home line, busy now (yes or no); at most 20, `truncated` says that there are more | with what, where, since when; contact, figures, shifts. `q` needs 2 to 64 letters, so nobody lists all people |
| `getStartNeeds` (`GET /production/batch-operations/{id}/start-needs`) | largest number of people, machine classes, whether a skill is needed, and per chosen person yes or no | which skill, or why it is missing |

No read of PHASE_07 is audited. Like the comparable ones, these stand in the access log only: method, path and status, without the searched name.

### 19.2 A late stop that was entered wrongly (register entry "Late stop entered wrongly" (a), PROVISIONAL)
Applied 2026-12-28 15:03 UTC by the two-hour rule. One line in `policy.PROVISIONAL` switches it off (`VOID_STOP_RULE_NOT_APPROVED`); what was voided stays voided.

| Point | Built |
|---|---|
| Service, API | `void_downtime`, `voidProductionDowntime` (`POST /production/downtimes/{id}/void`), body with the reason, `If-Match`, `Idempotency-Key`; right `production.downtime.record` and the role of the production manager |
| Refused | the supervisor `REVERSAL_WINDOW_CLOSED`; an operator 403, another line 404; a stop recorded in time, one that still runs and a second time `STATE_NOT_ALLOWED`; an old version 412 |
| Afterwards | status `VOIDED`. Times, cause, who recorded it and `late_reason` stay; `voided_by` (with name), `voided_at`, `void_reason` stand beside them. No figure counts it, nothing overlaps it: the right stop is recorded late again |
| List | `listProductionDowntimes` filters by `VOIDED` and `recorded_late` |
| Database | 0700: three columns, index, CHECK `ck_production_downtime_voided`; 0701: edge `RESOLVED>VOIDED`, `phase07_void_guard`, overlap rule without voided rows. No new migration file |
| Record | audit `production.downtime.void` with the reason; event `production.downtime.voided` |

Contract: 115 operations on 103 paths, 102 refusal reasons (the new one is a rule gate, which the contract names in `void_stop_rule`).

**Our readings, for the employer.** (1) No limit of age. (2) Who recorded the stop may void it himself; the rule names no second person. (3) Everybody who may read the stops of
the line reads who voided it and why. (4) A handover that was already frozen does not change. (5) Voiding cannot be undone; the stop is recorded again.

### 19.3 Tests (`logs/part9/`)
| Check | Result | Log |
|---|---|---|
| services of PHASE_07 and rules state, two halves | 177 and 147 passed | `phase07_services.log`, `phase07_services_2.log` |
| two sessions at once | 41 passed | `phase07_races.log` |
| database rules | 62 passed | `phase07_guards.log` |
| engine, equivalence, schema, matrix 7.0 | 535 passed | `phase07_engine_schema.log` |
| HTTP of PHASE_07 and planned contract | 120 passed | `api07.log` |
| contracts 01 to 06, planned contracts, route parity, BOLA, events | 6746 passed | `contracts.log` |
| privacy 01 to 06 | 188 passed | `privacy.log` |
| migrations of PHASE_07 | 3 passed | `phase07_migrations.log` |
| schemas 00 to 06, matrix 6.x | 231 passed | `schema_matrix_all.log` |
| round trip | pass, schema difference empty, 47 578 lines | `roundtrip.log` |
| roles of the database | 360 passed | `roles_check.log` |
| ruff, format, mypy (618 files), makemigrations | pass | `static.log` |

Not run: migrations of phases 03 to 06, the other tests of phases 00 to 06, full CI (DEC-083), load, and the branches of PHASE_08 and PHASE_09 with these migrations.

**Rollback:** revert the files; a database goes back to 0063 with these files, refused while a PHASE_07 table has rows. One with an earlier 0700 or 0701 is recreated.

## 20. After review round 5: REV-1941 to 1944, REV-1964 (server), approved rules, control of the operator (part 10, 2026-12-30)
Commit: `5d8d6863`, built on `b9ad90ce`. Not reviewed. Backend and documents only; the page side of REV-1964 belongs to step 5.

### 20.1 What changed
| Point | Built |
|---|---|
| REV-1941 | A late stop that names the stop of a machine is compared with it again when it gets its end: `_end` in `downtimes.py` (`INVALID` on `ended_at`) and the new trigger `trg_production_downtime_late_end` (0701). Only the machine is asked again, not the overlap with other stops: a stop recorded in time while the late one still ran must not keep it from ending. A stop with the wrong machine is cancelled by the production manager; a CANCELLED or VOIDED one is no longer compared |
| REV-1942 | NUL in `q` of `findLineHelpers`: 400 `INVALID`. The list of users (`GET /admin/users?q=`) had the same fault, seen as 500 on the old code; corrected the same way |
| REV-1943 | DEC-160 (a) and DEC-161 (a) are APPROVED in `policy.py`, in the registry `engine/rules.py`, in `GATE_REASON`, contract, discovery, ERD and packet; a refusal names them. DEC-158 and DEC-159 stay PROVISIONAL |
| Voiding a late stop | APPROVED in the same places, **still without a DEC number**. The registry takes only DEC numbers, so `policy.APPROVED` alone switches this rule, and a refusal (only if it is switched off) still carries DEC-068, by which it first came into force |
| F-3, control of the operator | `0702` seeds all of the six as outside the control of the operator except «مشکل کیفیت» (register entry "F-3, control of the operator", 2026-12-30 13:48:34 UTC). The minutes of a quality stop stay in the figures of the person; those of the other five are `excluded_stop_min`. `undecided_stop_min` stays in the API and is 0 for the six. Reasons for pauses, scrap and rework stay undecided, none is seeded |
| REV-1964 | `name_mark` in `LineHelper` and in the new schema `ShiftSupervisorCandidate` (`production/namesakes.py`): null, or the username when another active user goes by the same name. `ShiftSupervisorPerson` (present supervisor, who voided) does not have it |
| REV-1944 | `REPORT.json`: commit of part 9, parts 9 and 10, decisions |

Migrations: 0701 and 0702 edited in place, no new file, no change of the models. A database made with an earlier 0701 or 0702 is recreated; it would keep NULL for the six reasons and lack the trigger.

### 20.2 Our readings
1. "The same name" is the name of the account or the name in the list of people (the lists show one or the other); Arabic and Persian letters are the same. The other person need not stand in the same answer.
2. A person without an account has no username: two of them with one name still look alike.
3. The mark follows the wording "another active user": of an active and a disabled person of one name only the disabled one is marked.
4. The username of a namesake is now seen by the supervisor who searches and by the production manager. It appears nowhere else.

### 20.3 Tests (`logs/part10/`)
| Check | Result | Log |
|---|---|---|
| the new tests on the old code: they fail there (10 failed, 3 passed) | as expected | `regression_on_old_code.log` |
| services of PHASE_07 and rules state, two halves | 188 and 147 passed | `phase07_services.log`, `phase07_services_2.log` |
| HTTP of PHASE_07 and planned contract, first run | 120 passed, 1 failed (a test still expected NULL for the six) | `api07_first_run.log` |
| the same, all again after the correction of that test | 121 passed | `api07.log` |
| database rules | 62 passed | `phase07_guards.log` |
| engine, equivalence, schema, matrix 7.0 | 535 passed | `phase07_engine_schema.log` |
| two sessions at once | 41 passed | `phase07_races.log` |
| migrations of PHASE_07 | 3 passed | `phase07_migrations.log` |
| contracts (shared, planned, PHASE_01), users over HTTP, events, engine of PHASE_06 | 291 passed | `contracts.log` |
| privacy 01 to 06 | 188 passed | `privacy.log` |
| round trip | pass, schema difference empty, 47 585 lines | `roundtrip.log` |
| roles of the database | 360 passed | `roles_check.log` |
| ruff, format, mypy (619 files), makemigrations, secret scan | pass | `static.log` |

Both probes of the reviewer were run again on this tree: the late stop is refused with `INVALID`, the search with NUL answers without an error of the server (not kept as a log).

Not run: route parity, BOLA and the contracts of PHASE_02 to 06 (no route or right changed), schemas and migrations of the other phases, frontend and E2E, full CI (DEC-083), load.

### 20.4 Found, not changed
- The shared search of PHASE_02 (`api/phase02/common.py`, `search_q`), also used by lists of PHASE_03, has the same fault: `q` with NUL on `/identity/products` and `/identity/customers` answers 500 (own probe).
- By reading only: when Maintenance releases a machine with a recovery time before the start of a late stop that names it, nothing compares the two again. The figures then follow the machine. That write belongs to PHASE_05.

**Rollback:** as in section 19.

## 21. DEC-164, DEC-165, people of the own line with one name, NUL in the shared search, a machine released earlier (part 11, 2026-12-30 and 2027-01-02)
Commit: saved as WIP `668eb5e0`, built on `66dde803`; the whole part is commit `7bfb88d9` (REV-2104). Judged in review round 6. Pages: section 57 of step 5.

### 21.1 What changed
| Point | Built |
|---|---|
| DEC-164 (a), voiding a wrong late stop | In `GATE_REASON`, `policy.APPROVED`, the registry `engine/rules.py`, golden file, contract, discovery, ERD, packet and register. A refusal names DEC-164; the special way for a rule without a number (`UNNUMBERED`) is gone. The registry can now switch this rule off as well |
| DEC-165, reasons outside the control of the operator | Named as the source in `0702`, `performance.py`, contract, discovery, inputs, ERD and register. It opens no operation, so it is **no** line of `policy.py` or `engine/rules.py`, only a comment there. The six rows keep `decision_id` DEC-119, which decided the reasons themselves |
| REV-1964, own line | `name_mark` in `ShiftPresencePerson` (required, PHASE_07) and in `WorkforceMember` (optional, only in `listWorkforceMembers`, contract of PHASE_05). One query for the whole list. `namesakes.py` moved from `production/` to `workforce/`, so PHASE_05 does not depend on PHASE_07. `openapi-draft.yaml` stays `0.22.0-draft`, amended in place |
| NUL in `q` | `search_q` (`api/phase02/common.py`): 400 `INVALID`, for every list of PHASE_02, 03 and 04 that uses it; tested on the customers |
| PHASE_05 side of REV-1941 | **Reproduced** (`01_rev1941_release_before_fix.log`): a stop is recorded late for yesterday with a machine that still stands; Maintenance then releases it with a time of the day before. That day got 10, in another case 120 minutes outside the control of the person, from a stop recorded for another day. Now such a late stop gives no minutes to any day (`performance._stood_then`) |

**Why the last one is not a rule of the database.** A trigger on `maintenance_downtime` would have to refuse the release. The service of PHASE_05 does not translate such a refusal, so
Maintenance would get an error 500 (by reading), and a repaired machine would stay blocked because of a mistake in the record of Production. Who has to give way there is a question for the employer, so nothing is refused.

Migrations: 0701 and 0702 changed in comments only.

### 21.2 Our readings and limits
1. After such a release the late stop stays in the list unchanged and nobody is told that it gives no minutes. The production manager voids it and records the right one.
2. The username of a namesake is now seen by everybody who may read the list of people of a line: owner, planning officer, planning manager, production manager, line supervisor.
3. The numbers DEC-164 and DEC-165 come from the coordinator; `DECISION_LOG` of this branch does not hold them yet. The answers themselves are in the register of PHASE_07.

### 21.3 Tests (`logs/part11/`, results in `summary.txt`)
| Check | Result | Log |
|---|---|---|
| services of PHASE_07 and rules state, two halves | 190 and 147 passed | `10_services_a.log`, `11_services_b.log` |
| HTTP of PHASE_07 and planned contract | 121 passed | `12_api07.log` |
| database rules | 62 passed | `13_guards.log` |
| engine, equivalence, schema, matrix 7.0 | 535 passed | `14_engine_schema.log` |
| two sessions at once | 41 passed | `15_races.log` |
| migrations of PHASE_07 | 3 passed | `16_migrations.log` |
| contracts (shared, planned, PHASE_01), users over HTTP, events, engine of PHASE_06, route parity | 5804 passed | `17_contracts.log` |
| PHASE_05: contract, HTTP, services | 218 passed | `18_phase05.log` |
| PHASE_02 over HTTP (search), HTTP flows of PHASE_03 and 04 | 264 passed | `19_phase02_search.log` |
| privacy, personal data, operations: step 7 of PHASE_01 to 06 | 259 passed | `20_privacy.log` |
| response times of PHASE_05, with the list of 300 people | 3 passed | `21_perf_phase05.log` |
| round trip | pass, schema difference empty, 47 585 lines | `30_roundtrip.log` |
| roles of the database | 360 passed | `31_roles_check.log` |
| ruff, format, mypy (619 files), makemigrations, secret scan | pass | `40_` to `44_` |

Not run: full CI (DEC-083), schemas and migrations of the other phases. The NUL test was not run on the old code in this part; the fault was seen there in part 10.

**Rollback:** revert the files; a database made before is recreated only for the comments of 0701 and 0702, nothing in it differs.

---

## 22. Merge of PHASE_06 up to 0064 (matrix 6.4, style time groups, contract 0.23.0-draft) (2027-01-02)
Merge of `ad6651a` into `7bfb88d9`; commit `fc901adc` (REV-2104). 15 files had conflicts.

### 22.1 What was resolved
| Place | Resolved to |
|---|---|
| order of the migrations | 0700 depends on `0064_dec011_style_time_groups`; the factories, the way back and the round trip of PHASE_07 end there too |
| matrix 7.0 (0703) | starts from 6.4 of production manager and planning manager and goes back to it. The two engineering roles get no right of PHASE_07 and stay on 6.4 |
| more in 0702 or 0703 | not needed. 0703 deletes only grants of its own 44 permissions, so the three permissions and six grants of 0064 stay. 0702 watches only the tables of PHASE_07; 0064 refuses by itself while a group exists |
| tests | the leaf is PHASE_07; 0064 is reversed on the way down; its tables, permissions and grants are counted. Where 6.4 is no longer the last version, the test asks for 7.0 now **and** for 6.4 as the version 7.0 came from |
| events, golden file | head of PHASE_07, with the five events of 0064 |
| `API_RUNTIME.md`, `openapi-draft.yaml` | both contents; 0.23.0-draft, with `name_mark` and the NUL answer named as an addition on top of it, no longer under 0.22.0 |
| merged without a conflict, wrong all the same | 0700, 0703, `phase07_factories.py`, `db_roundtrip.sh`, `PHASE_07_ERD.md`, `ERD.md` (head), `EVENT_CATALOGUE.md` (head; on our side it still named 0059), `test_phase07_matrix.py`, `test_phase04_style_time_groups.py` (it named 0064 as the last migration and 6.4 for all four roles) |
| frontend | nothing to change: no generated types, no label names 0063, v6.3 or 0.22.0 as the present state |

`control/` and `handoff/` were not edited; the status, lock and decision log files are those of `ad6651a`.

### 22.2 A failure that is older than the merge
`test_api_phase06_contract.py::test_contract_markers_equal_the_engine_rule_gates` failed: its exact list of the rules in force lacked DEC-160, DEC-161 and DEC-164, which parts 10 and 11 had put into
`engine/rules.py`. Part 11 did not run this file. The three are added; the comparison is still exact. First run: `14_contracts_events.log`; after it: `14b_contracts_phase06_rerun.log`.

### 22.3 Checks (`logs/merge0064/`, results in `summary.txt`)
| Check | Result | Log |
|---|---|---|
| migrations of phases 03 to 05 | 19 passed | `10_migrations_03_05.log` |
| migrations of phases 06 and 07, and 0029 | 13 passed | `11_migrations_06_07.log` |
| DEC-011 and style time groups | 44 passed | `12_dec011_style_groups.log` |
| schemas 00 to 07, roles, matrix 6.x and 7.0 | 278 passed | `13_schema_matrix.log` |
| contracts, planned contracts, route parity, events, outbox | 6960 passed, 1 failed (22.2) | `14_contracts_events.log` |
| contract of PHASE_06 and rules state, after the correction | 138 passed | `14b_contracts_phase06_rerun.log` |
| engine of PHASE_07, equivalence, interfaces, rules state | 582 passed | `15_engine07.log` |
| step 7 of phases 01 to 06 (privacy, personal data, operations), rights grid, redaction | 357 passed | `16_privacy.log` |
| HTTP contract of PHASE_07 with its role grid, BOLA, services and flows of PHASE_06 | 79 passed | `17_api07_grid.log` |
| services and flows of PHASE_04 and 05 (time standards, snapshot) | 110 passed | `18_phase04_05_time.log` |
| round trip | pass, schema difference empty | `30_roundtrip.log` |
| roles of the database | 368 passed | `31_roles_check.log` |
| ruff, format, mypy (622 files), makemigrations, secret scan | pass | `40_` to `44_` |
| frontend: unit, typecheck, lint, build | 376 passed; pass | `50_` to `53_` |

The frontend ran on Node 22.24; `package.json` asks for 24. Not run: services, races, guards and the other HTTP files of PHASE_07 (no code of them changed), E2E and fidelity, response times,
`ops/backup/drill.sh` and `rollback_rehearsal.sh`, full CI (DEC-083).

**Rollback:** do not commit, or revert the merge commit. A database goes back to 0064 with these files, refused while a PHASE_07 table has rows. **A database with 0700 to 0703 from before this merge**
has them recorded without 0064, and Django refuses to migrate it (by reading, not tried): recreate it, or take it back to 0063 with the old files first.

## 23. Review issues REV-2101 to 2105, material on the floor (07.2 part B), five reasons of a pause (part 12, 2027-01-02)
Built on `0a925a1b`; saved by the coordinator as WIP `f4cdd287` (merge `a6808e39`), the rest is not committed. Backend only.

### 23.1 Review issues
| Point | Built |
|---|---|
| REV-2101 | `workforce/namesakes.py`: compared with every ACTIVE person who can be chosen and every account that is not disabled; several spaces are one. Without an account the mark is the crew (`crew_code`, already in the list of people), only if it tells the two apart. **Otherwise nothing suitable exists** (no personnel number is stored), and the mark is null |
| REV-2102 | a late stop that still runs can be ended also after its machine stop was cancelled or released before it (service and trigger `phase07_late_downtime`) |
| REV-2103 | `counts_for_people` in `ProductionDowntime`; false for a late stop that no longer overlaps its machine stop and for a stop whose machine stop was cancelled |
| REV-2104 | sections 21 and 22 and `REPORT.json` name `7bfb88d9` and `fc901adc` |
| REV-2105 | `api/base.py`: a NUL in any query parameter of any operation is 400 `VALIDATION_FAILED` with the parameter, after session and permission |

### 23.2 Material (DEC-122 (a)); rules in discovery 8.3, tables in step 2 section 18
| Part | Built |
|---|---|
| Delivery | consumer `production.material_receipts` makes one PENDING receipt per ISSUE entry. No stock effect: the ledger of the warehouse is only read |
| Count | once, by another person than who issued; a difference is DISPUTED, with a task for who issued |
| Use and waste | per item, only for items named as leather, lining or upper; one mirror corrects an entry. Everything else `CALCULATED` from the BOM |
| Return | a request holds the quantity; the RETURN of the warehouse posts it |
| Nothing twice | `phase07_material_left`: the smaller of the balance of the delivery and that of its lot and serial |
| Start, closing, genealogy | `MATERIAL_NOT_ACCEPTED` until everything was counted; no closing with an open return or an uncounted delivery; the genealogy names the lots and says `complete` |
| API | the six planned operations, and two that were missing for them: `getBatchMaterialUse`, `reverseMaterialConsumption`. 117 operations on 105 paths, 103 refusal reasons; `production.material.consume` is granted now (40 of 44) |

**The master data cannot tell the three groups:** the kinds of the material master know no upper, the kind comes from an optional import column, and the roles of the BOM have no upper.
So they are an explicit list per item, `production_measured_material`. It is empty and has no operation: until it is filled, no use and no waste can be recorded. No reason for waste is seeded; waste answers `REASON_CODE_NOT_ACTIVE`.

### 23.3 Five reasons of a pause
Employer, 2027-01-02 07:19:37 UTC (register "F-3, pauses"): seeded by `0702` like the six of a line stop, source DEC-119 with that time. `outside_operator_control` is NULL, because it was not asked.
Time does not run during a pause and the pause stands in no figure; that was so before. `needs_machine` is false: a pause has no field for a machine stop.

### 23.4 Found by the tests of this part
- Two dispatchers with one ISSUE event: the second failed instead of finding the delivery. Corrected.
- First runs of four groups failed (`*_first_run.log`): one wrong test body, and pins that had to follow the material (order port, lifecycles, decisions in force, and in PHASE_06 the test
  that nobody consumes its issue and return events yet: Production does now, as that list foresaw). No product defect; the groups passed afterwards.

### 23.5 Readings, strictest first (`MaterialRules` in `production/materials.py`), and limits
1. Work starts only when every item of the BOM was counted in the whole quantity of the **order**; an uncounted delivery stops start and closing; nobody may name measured items.
2. A delivery counted short stops the start until the warehouse issues the rest, or the switch is changed. A wrong count cannot be corrected.
3. A RETURN with another quantity than asked leaves the request OPEN until it is cancelled. None is asked for on a remnant: the warehouse books none.
4. The warehouse can still take back more than Production has left (P07-C-11); `overdrawn_qty` shows it. PHASE_06 is unchanged.
5. Issues from before this consumer have no delivery; they count as uncounted and block. Taking them over belongs to 07.6.
6. Seen in PHASE_06, not changed: `_issued_to` does not add back a RETURN that was reversed.
7. Closing does not ask whether measured material that is left over was accounted for.
8. DEC-168 (goods that became scrap in the store are no shortage of the order) is today's behaviour; nothing was built.

### 23.6 Checks (`logs/part12/`, results in `summary.txt`)
| Check | Result | Log |
|---|---|---|
| services of PHASE_07, first half | 183 passed | `10_services_a.log` |
| services, second half, with material and reasons | 170 passed | `11_services_b.log` |
| HTTP of PHASE_07 with contract and role grid, NUL | 119 passed | `12_api07.log` |
| database rules | 62 passed | `13_guards.log` |
| engine, equivalence, schema, matrix 7.0, rules state | 553 passed | `14_engine_schema.log` |
| two sessions at once, with 8 for material | 49 passed | `15_races.log` |
| migrations of PHASE_06 and 07 | 12 passed | `16_migrations.log` |
| contracts of PHASE_01 to 06 and planned, route parity, events, consumers | 1301 passed | `17_contracts.log` |
| people over HTTP, tasks | 18 passed | `18_people_tasks.log` |
| PHASE_06: services with issue and return, races, events, reads, HTTP | 87 passed | `19_phase06_issue_return.log` |
| privacy and operations of PHASE_01 to 06, rights grid | 186 passed | `20_privacy.log` |
| round trip | pass, schema difference empty, 49 023 lines | `30_roundtrip.log` |
| roles of the database | 375 passed | `31_roles_check.log` |
| ruff, format, mypy (629 files), makemigrations, secret scan | pass | `40_` to `44_` |

Groups 10, 13 and 15 ran before the pause reasons were added and were not repeated: none of their code changed. Not run: full CI, E2E, response times, backup drill (DEC-083), anything of the frontend.

**Migrations:** 0700 to 0703 changed in place, no new file. A database with the earlier ones is made anew. **Rollback:** revert the files; the way back is refused while a PHASE_07 table has rows of its own.
