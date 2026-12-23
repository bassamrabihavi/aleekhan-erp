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
3. DEC-121 (display account), DEC-122 to DEC-124, the rest of DEC-018, the SWU number.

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
Commit: not committed yet.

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
