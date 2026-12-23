# PHASE_07 step 07.2, part A - Production schema

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.2 part A (tables without warehouse links)
COMMIT SHA: 3b38bf9 (section 12, integration: not committed yet)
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
- Every posting locks its work order; postings of one order run one after another. Not measured under load.

## 9. Rollback
`migrate platform_core 0057` on a database without production rows, then revert the files.

## 10. Part B
`production_material_receipt` (with batches), `production_material_consumption`, `production_material_return_request`; their lifecycle
(`machines.EDGES` has `production_material_receipt`), reason kind `MATERIAL_WASTE` in use, "no open material return" in the closing
check, final migration numbers, ERD text into `ERD.md`.

## 11. Review request
PASS of part A as work ahead. Check first: the deferred rules in 0701, the mirror that writes engine actions, and section 5.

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
