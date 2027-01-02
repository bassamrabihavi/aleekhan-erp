# PHASE_07 step 07.2, part A - Production schema

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.2 part A (tables without warehouse links)
COMMIT SHA: 3b38bf9 (part A), 5267ec3 (section 12, reviewed: REWORK), 568c0c6 (rework 1, unfinished), section 13: d8c1c8e
BRANCH/PR: claude/project-thread-w4pp16
STATUS: PARTIAL - WORK AHEAD, phase NOT formally started, PHASE_06 not accepted; part B not begun
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm, PostgreSQL 16.16, ALEEKHAN_PRIVATE_DIR not set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose
The database half of discovery sections 6 to 8 and 15: tables, constraints and guards under the engine of 07.3 part A, and
matrix v7.0 (DEC-112). No service, API or screen; no acceptance case is closed by this step.

## 2. Actual changes
**New:** `production/models.py` (43 tables), migrations `0700_phase07_schema`, `0701_phase07_db_guards`,
`0702_phase07_rollback_guard`, `0703_phase07_matrix_v70`, `devtools/phase07_factories.py`, tests `test_phase07_schema`,
`_guards`, `_guards_flows`, `_db_equivalence` (with `phase07_mirror.py`), `_db_races`, `_matrix`, `_migrations`,
`docs/db/PHASE_07_ERD.md` (tables, write order, rules, what the database does not check, how to renumber).

**Existing files, additive:**
| File | Why |
|---|---|
| `platform_core/models.py`, `ruff.toml` | register the models; three style exceptions as for other phases |
| `engine/events.py`, `golden/event_catalogue.golden.json` | newest migration (`SCHEMA_MIGRATION_HEAD`) |
| `devtools/engine_fixtures.py` | matrix v7.0 again after a test flush |
| `test_schema.py` | table list |
| `test_phase03_migrations`, `test_phase04_migrations`, `test_phase05_migrations`, `test_phase06_migrations`, `test_phase06_matrix` | newest migration; v7.0 is reversed first |
| `test_phase01_schema`, `test_phase02_schema`, `test_phase03_schema`, `test_phase04_schema`, `test_phase05_schema`, `test_phase03_step7_privacy`, `test_api_phase02_integration_access` | eleven roles now have version 7.0 |
| `scripts/db_roundtrip.sh`, `ops/db/grants.sql`, `ops/db/roles_check.sh` | PHASE_07 section; the PHASE_05 count leaves out the new `maintenance_*` tables |

The engine and its tests are unchanged. The database work found **no engine error**.

## 3. Migrations
Reversible. 0702 refuses the way back while any PHASE_07 table has a row; 0703 and its rights go back in that attempt,
the data and guards stay (tested, also forward again with the data in place). Nothing about the factory is seeded.
Numbers are temporary; the steps to renumber are in the ERD, section 1.

Rollback, on a machine busy with two other runs (`32_rollback_timing.log`): 0.3 s of SQL for all four; the
whole command 36 s, almost all of it Django building the model state. PHASE_06 (27 tables) took 28 s in the same run. The
time grows with the number of tables, not with its square.

## 4. Test evidence (`logs/`)
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy (522 files), `makemigrations --check`, `manage.py check` | PASS | `01_static.log` |
| PHASE_07: schema, matrix, races, both guard files, equivalence (40 seeds), engine, planned contract; table list, events | 306 passed | `10_pytest_phase07.log` |
| PHASE_07 migrations: empty, with rows of earlier phases, with production rows | 2 passed | `11_pytest_migrations.log` |
| Equivalence, 400 random orders in two parts | 408 passed | `20_equivalence_1.log`, `_2.log` |
| Every rule switched off, one at a time (94) | 92 noticed by the guard tests, 1 by the equivalence runs, 1 not (below) | `21_rules_switched_off.log` |
| PHASE_01 / 02 schema, roles, permissions, privacy | 4823 passed | `10_pytest_phase01_02.log` |
| PHASE_03 / 04 migrations, schema, privacy | 156 passed | `10_pytest_phase03_04.log` |
| PHASE_05 / 06 migrations, schema, matrix, privacy, races | 85 passed | `10_pytest_phase05_06.log` |
| PHASE_06 schema, races, engine; PHASE_01 concurrency | 31 + 140 + 35 passed | `13_pytest_*.log` |
| Backend tests without a database | 909 passed, 6 skipped (private or scanner fixtures) | `12_pytest_backend_no_db.log` |
| Roles and grants of the runtime user | 341 passed, 0 failed (rerun, section 12) | `30_roles_check.log` |
| Whole chain up, to zero, up; partial rollbacks | ROUNDTRIP OK, schema difference empty | `31_db_roundtrip.log` |

- **Equivalence.** 8 552 accepted steps were written and every figure compared. 6 042 steps the engine refused were made by an
  engine without rules and written: the database refused all of them. One seed of the first run failed because the test wrote
  many actions as one transaction; it now writes one action per transaction, as a service will.
- **Two sessions** (the wait is proven with `pg_blocking_pids`): last unit, last unit of the operation before, same posting key,
  same receipt, same released unit, two batches in opposite order, posting against closing, one returned unit on two orders.
- **Not noticed when switched off:** `ck_production_batch_operation_replaced`. Another rule always refuses first; it is a second net.
- The container restarted once during the round trip; it was run again from the start.
- Not run: full CI (DEC-083), UI, golden tests with factory figures (none approved).

## 5. Deviations from discovery section 6
1. More tables: `production_posting` (header of a command, carries the unique key and the "same transaction" rule),
   `production_batch_route_edge`, `production_rework_order_operation`, `production_station_operation`, `production_offline_conflict`.
2. The unique key is on the posting, not on the ledger row: one command writes several rows.
3. `ledger_entry_id` of a submission is left out (circular); the entry names the submission, and a guard requires it.
4. A submission of returned goods may have no parent. `UNIQUE(device, device_seq)` holds for applied events only, so that a
   repeated number is kept as a conflict instead of being lost.
5. Unit of measure is a foreign key instead of a code. Extra columns: `initial_qty`, `route_frozen`, `merged_into`, `route_position`,
   `is_counted`, `section_fork`, `section_branch`, `replaced_qty`, `replacement_qty`, `work_started`, `line_count`, pause reason and note.

## 6. Unit and section are frozen inputs
REV-0941 to 0943 need **no schema change**: `units_per_output`, section and route steps are stored per batch operation as the engine
gives them. The database checks form, ratio and agreement with the OPC. It cannot notice a section the engine failed to state.

## 7. Decisions
DEC-112 (a) APPROVED: 44 permissions, no new role, no user assigned, nothing for `owner_admin`. Withheld (11), because every operation
waits: order cancel (DEC-123), label issue, device manage, offline resolve (DEC-018), ledger reverse (DEC-117), material consume
(DEC-122), shift target (DEC-113), performance (DEC-113, 120), reason approve (DEC-119), public board (DEC-121), instrument
manage (DEC-124). `production.replacement.request` **is granted** because DEC-115 is PROVISIONAL (a); another answer needs a new
matrix version. Cancelling a released order is not in the lifecycle while DEC-123 is open.

## 8. Risks and gaps
- Not checked by the database, the service must: ERD section 6. Most important: the order quantity against the serial, the multiplier
  against the BOM, and the derived statuses.
- The services must keep the write order of ERD section 4 and stay in one transaction, otherwise correct work is refused.
- Every migration test that goes back to an early phase now also removes and restores PHASE_07; the PHASE_03 / 04 group took 39 minutes
  next to other runs. No measurement from before this step exists for comparison.
- Every posting locks its work order; postings of one order run one after another. Load: section 13.

## 9. Rollback
`migrate platform_core 0057` on a database without production rows, then revert the files.

## 10. Part B
`production_material_receipt` (with batches), `production_material_consumption`, `production_material_return_request`; their lifecycle
(`machines.EDGES` has `production_material_receipt`), reason kind `MATERIAL_WASTE` in use, "no open material return" in the closing
check, final migration numbers, ERD text into `ERD.md`.

## 11. Review request
PASS of part A as work ahead. Check first: the deferred rules in 0701, the mirror that writes engine actions, and section 5.

> Sections 1 to 12 are the state before the review. Kits, 33 granted permissions and PROVISIONAL decisions there are replaced by
> section 13.

## 12. Integration with engine Rework 2 (0abc11f, merge 2bfe7d2)
- **Unchanged tables passed:** units, sections and route steps stay inputs. No difference between engine and database was found.
- **New table `production_work_order_kit`** (43 tables; 0700 and 0701 edited in place): the operations the releasing person confirmed
  as kits. Written in the transaction of the release by the same person, of the pinned OPC, without a part and no gate; append-only.
- **Found by the roles check:** the runtime role could still change and delete rows of the new table by privilege (the trigger refused
  it). `ops/db/grants.sql` and `roles_check.sh` now name it.
- **New route rule:** a step into more pieces than before is refused unless a confirmed kit stands in front of it. The database
  does not know every derived kit; the service must call `check_release_confirmed` (ERD section 6).
- **Matrix 0703:** only text. The `production.line_split.*` rights were already granted; DEC-114 is PROVISIONAL (a) now.
- **Equivalence test:** checks that its BOMs are valid and also runs 20 routes written about random processes, with the new unit
  rule and unnamed operations.
- The run "94 rules switched off" (section 4) was not repeated; the two new rules have refusal tests of their own.

| Check | Result | Log |
|---|---|---|
| equivalence, 40 routes and 20 processes: 1 301 steps equal, 868 refused by both | 64 passed | `50_integration_equivalence.log` |
| equivalence, further seeds | 184 passed | `51_integration_equivalence_more.log` |
| guards | 41 passed | `50_integration_guards.log` |
| races, schema, matrix, table list, events | 45 passed | `50_integration_races_schema_matrix.log` |
| PHASE_07 migrations | 2 passed | `50_integration_migrations.log` |
| roles check | 341 passed, 0 failed | `30_roles_check.log` |
| roundtrip of all migrations | ROUNDTRIP OK, schema difference empty | `31_db_roundtrip.log` |
| ruff, format, mypy, makemigrations, check | pass | `50_integration_static.log` |

Other tests of older phases were not repeated: their tables and code did not change.

## 13. Rework 1 (REV-0961 to 0971) and engine Rework 3 (7f4bf3c, merge 30a2d6f)
| Issue | What was done | Regression test |
|---|---|---|
| REV-0961 | all live lines of an operation must stand in **one** approved request that names it; judged at the end of the transaction | B+C approved while A runs; A+B and B+C do not add up; the approved pair passes; two sessions |
| REV-0962 | shares together at most the order; planned quantity on a line at most its share, also after a split or merge. Replaced scrap does not count (reason in the ERD) | `test_a_line_takes_no_more_than_its_share`, `test_replaced_scrap_...` |
| REV-0963 | a start needs an operation with a line and a station of that line; the line stays while work is running or paused. **An operation without a line is refused**, not filled in | `test_work_stands_on_the_line_of_its_operation`, race with a moving line |
| REV-0964 | APPLIED output or scrap has its own posting with that quantity; one posting, one event or conflict; the resolver is not the author | `test_an_applied_quantity_has_its_own_posting` |
| REV-0965 | exclusion constraint per person and activity; no time after the end. Two activities: only the flag | `test_person_time_is_counted_once` |
| REV-0966 | refused, not listed: cancelling under open work; output on closed work (except reversal and offline) | two tests |
| REV-0967 | the rules of a link run again behind the last split or merge entry | `test_a_split_stays_whole_...` |
| REV-0968 | ERD section 4 follows `locks.py`: an UPDATE holds its row before the trigger, so such a command locks the order first | with the 07.4 services |
| REV-0969 | index (`device`, `device_seq`). **It was not enough:** PostgreSQL still read the whole table (generic plan). The guard now asks for `max(device_seq)`; index on open conflicts added | index test ignores partial indexes; load below |
| REV-0970 | ERD section 7: both tables S3, who may read | - |
| REV-0971 | ERD section 1: recreate, or go back to 0057 with the old files; today only scratch databases | - |

**Pairs instead of kits.** `production_work_order_separate_pair` replaces `production_work_order_kit` (still 43 tables). Checked: both operations
of the pinned OPC, smaller id first, confirmed with the release by who releases, append-only. Not checked: that they are parallel
(a `PIECES` line is not). The guard "a step into more pieces needs a kit" is gone; the engine checks completeness.

**Found by the equivalence test (seed 1065, now fixed in the list):** the guard refused a start in a COMPLETED order, but the engine
accepts rework of a surplus part there. The guard was wrong since 3b38bf9 and is corrected.

**Decisions.** DEC-113, 114 and 115 are APPROVED (a). `production.shift_target.manage` is therefore granted: 34 granted, 10 withheld.
`production.performance.read` still waits for DEC-120. The SWU number is open: every earned figure stays `NOT_DECIDED` and null.

**Load.** `pgbench`, one OUTPUT per transaction as the runtime role, 30 operations unless stated, 4 shared CPUs, **`fsync=off`** (a real disk adds
its commit time). The machine was busy in both runs, so small differences mean nothing; this is capacity, no target is known.

| Case | Reviewer (before) | Now |
|---|---|---|
| no triggers | 0.6 ms, 1 770 per s | 0.8 ms, 1 243 per s |
| 1 session, 8 operations | 3.4 ms, 295 | 3.4 ms, 291 |
| 1 session, 30 operations | 3.5 ms, 287 | 4.2 ms, 239 |
| 8 sessions, 40 orders | 6.5 ms, 1 237 | 9.2 ms, 868 |
| 8 sessions, one order | 25 ms, 320 | 38.8 ms, 206 |
| 40 sessions, one order | 157 ms, 254 | 206.2 ms, 194 |
| 1 session, order with over 9 000 entries | 3.1 ms, 324 | 3.4 ms, 292 |
| offline event, 300 000 before | 25 to 45 ms | **0.2 ms**, 4 166 per s (index alone 30.9 ms; as reviewed 34.0 ms) |

| Check | Result | Log |
|---|---|---|
| guards | 52 passed | `60_rw1_guards.log` |
| races, schema, matrix, table list, events | 47 passed | `60_rw1_races_schema_matrix.log` |
| equivalence: 1 323 steps equal, 913 refused by both | 65 passed | `60_rw1_equivalence_0.log` |
| equivalence, further seeds: 3 885 and 2 783 | 185 passed | `60_rw1_equivalence_1000.log` |
| PHASE_07 and PHASE_06 migrations, PHASE_06 matrix | 16 passed | `60_rw1_migrations.log` |
| the 16 new or changed rules switched off one at a time | all noticed | `61_rw1_rules_switched_off.log` |
| engine and planned contract | 451 passed | `64_rw1_engine_contract.log` |
| static contract; backend without a database | 117 passed; 1 182 passed, 6 skipped | `64_rw1_no_db.log` |
| PHASE_01 to 05 schema, roles, privacy | 4 771 passed | `63_rw1_phase01_05.log` |
| ruff, format, mypy (525 files), makemigrations, check | pass | `60_rw1_static.log` |
| roles check | 341 passed, 0 failed | `65_rw1_roles_check.log` |
| round trip of all migrations | ROUNDTRIP OK, schema difference empty | `66_rw1_db_roundtrip.log` |
| secret scan | 0 findings | `67_rw1_secret_scan.log` |

Not repeated: the other switched-off rules, PHASE_03 to 05 migration tests (the round trip covers the way down), PHASE_06 engine, full CI
(DEC-083). Load was measured before the switch to the new engine; after it only the COMPLETED rule of the start guard changed.

**For the services (07.3 part B, 07.4):** a reason code for "operation has no line" and "station on another line" does not exist in the engine
yet; the posting of a decided conflict carries `captured_offline`; post first, then close the activity.

## 14. Settled units of a reversed receipt (`RECEIPT_REVERSED`)
Commit: dd86c8f. Confirmed by PHASE_08 and PHASE_09 by thread message, 2026-12-23 (after this commit). Rules: discovery section 15. Engine: step 3, section 17.

| Part | Change |
|---|---|
| `production_work_batch` | `source_kind` RECEIPT_REVERSED; new column `source_receipt_id`, given exactly for it, never changed; index |
| composite foreign key | (`source_receipt_id`, source batch) to `production_fg_receipt` (`receipt_id`, batch) |
| `phase07_batch_guard` | receipt reversed; units settled from it and `returned_qty` not above it; its release in force; received + settled not above the release |
| receipts, end of transaction, closing, reversal of a disposition, split, merge | count received + settled |
| sent-back rule (INV-17) | leaves settled units out |

No lock on the receipt row: every writer locks its batch first. Four race cases show it: settle or receive again, each first; two settlements
of one receipt; a settlement that waits for the reversal. Migrations 0700 and 0701 are edited in place; 0702 and 0703 are unchanged; no new permission.

| Check | Result | Log |
|---|---|---|
| guards | 57 passed | `70_settle_guards.log` |
| races, schema, matrix, table list, events | 49 passed | `71_settle_races_schema_matrix.log` |
| equivalence, with 20 runs that stay around the receipts: 1 515 steps equal (38 settlements), 1 194 refused by both | 85 passed | `72_settle_equivalence_0.log` |
| equivalence, further seeds: 4 431 and 3 569, 109 settlements | 245 passed | `72_settle_equivalence_1000.log` |
| PHASE_07 and PHASE_06 migrations, PHASE_06 matrix | 16 passed | `73_settle_migrations.log` |
| round trip of all migrations | ROUNDTRIP OK, schema difference empty | `74_settle_db_roundtrip.log` |
| 13 new or extended database rules switched off one at a time | all noticed | `75_settle_switched_off_rules.log` |
| ruff, format, mypy (525 files), makemigrations, check | pass | `76_settle_static.log` |
| backend without a database | 1 194 passed, 6 skipped | `77_settle_no_db.log` |
| secret scan | 0 findings | `78_settle_secret_scan.log` |

The first run of the further seeds had 2 failures in the test itself: it reversed "the last receipt in force" after closing, and an order with
settled units may have none. The test was corrected and the file run again.

The settled part of the merge guard is not tested alone: a batch with a receipt has units at the final gate, and that already stops a merge.

`roundtrip/schema_sha256.txt`: the script does not write it. The hash of "up" comes from a separate migrate up after the round trip (same 46 446
lines); "up 2" is the same because the script found no difference; "zero" is the value of the earlier run, not measured again.

Not repeated: PHASE_01 to 05 tests, roles check (no table, grant or role changed), load, full CI (DEC-083).

## 15. DEC-117 (a) in the matrix; second release record
Commit: 48d022b.
- `0703`: `production.ledger.reverse` is granted (operator OWN, supervisor and production manager SCOPE): 35 granted, 9 withheld.
- Tables, guards and engine rules are unchanged. A second receipt with a new `qc_release_id` under the same disposition and submission was already
  accepted; `test_a_new_release_record_of_the_same_disposition_is_received` shows it, with the rework settled before and after it.
- PHASE_08 and PHASE_09 confirmed RECEIPT_REVERSED (section 14) by thread message on 2026-12-23.

| Check | Result | Log |
|---|---|---|
| guard flows | 21 passed | `80_dec117_guards_flows.log` |
| matrix, PHASE_07 migrations, roles, route parity | 4 502 passed | `80_dec117_matrix_migrations.log` |
| ruff, format, mypy (525 files), makemigrations, check | pass | `81_dec117_static.log` |

Not repeated: equivalence and races (engine rules and guards unchanged), round trip of all migrations and roles check (only seeded rows changed).

## 16. DEC-118 (a): shift handover
Commit: b892fc9.
- **Matrix: no grant changed.** DEC-118 withheld nothing: `production.shift.manage` was granted before, because `openShift` did not wait. Still 35
  granted, 9 withheld; the migration text and a test say so.
- **Already in the database:** one handover per line and shift; `same_person` exactly when giver and receiver are one person; snapshot frozen;
  decided once, which closes the shift.
- **Gap, closed:** anybody could be entered as receiver. New guard `ck_production_shift_handover_receiver` (in `0701`): the receiver is the supervisor of
  the next shift opened on the same line. Without such a shift there is no decision yet.
- **Left to the service:** who submits. The matrix also allows the production manager.

| Check | Result | Log |
|---|---|---|
| guards, schema | 46 passed | `90_dec118_guards_schema.log` |
| matrix, PHASE_07 migrations | 8 passed | `90_dec118_matrix_migrations.log` |
| ruff, format, mypy (525 files), makemigrations, check | pass | `91_dec118_static.log` |

Not repeated: other PHASE_07 tests, round trip of all migrations, roles check.

## 17. REV-0992 and DEC-146 in the guards
Commit: fe044ff. Only `0701` changed; no table, column, constraint or grant. **`production_qc_submission` and `production_fg_receipt` are
unchanged.**
- **REV-0992.** An operation with units keeps its line, except to a line of an APPROVED line split that names the operation
  (`ck_production_batch_operation_used_line`, `PARALLEL_LINE_NEEDS_SPLIT_APPROVAL`). Clearing it is refused.
- **DEC-146 (a).** New function `phase07_lost_after_receipt`; `phase07_check_order` asks for the reason when it is above 0. The equivalence test
  compares the function with the engine and closing without a reason in both.

| Check | Result | Log |
|---|---|---|
| guards, flows, schema | 69 passed | `100_dec146_guards_schema.log` |
| equivalence with the engine | 85 passed | `100_dec146_equivalence.log` |
| races | 13 passed | `100_dec146_races.log` |
| PHASE_07 migrations, empty and filled | 2 passed | `100_dec146_migrations.log` |
| round trip of all migrations | OK, schema diff empty (46 793 lines) | `100_dec146_roundtrip.log`, `roundtrip/` |

## 18. Part B: the material tables (step 4, part 12)
PHASE_06 was accepted on 2026-12-30. In `0700`, `0701` and `0703` in place; 50 tables now, 40 permissions granted. Section 10 is done except the final
migration numbers and the move of the ERD text into `ERD.md`.
- `production_material_receipt`, `..._batch`, `production_material_consumption`, `production_material_return_request`; **one more than planned:**
  `production_measured_material`, the explicit and empty list of the items of leather, lining and upper (DEC-122).
- Batches, consumption: append-only. Receipt, request, list: lifecycle, no delete. `grants.sql` and `roles_check.sh` name all five.
- The balance `phase07_material_left` is checked under the lock of the order. `phase07_check_order` refuses to close with an OPEN request.
- The only foreign keys to the warehouse: two to `warehouse_stock_ledger`; nothing is written there.

Rules: ERD section 8, discovery 8.3. Tests, results and limits: step 4, section 23.
