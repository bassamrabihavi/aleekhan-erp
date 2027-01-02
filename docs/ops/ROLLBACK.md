# Rollback (PHASE_00 / 00.7, PHASE_01 / 01.7)

Rule (REPOSITORY_AND_RELEASE_CONTRACT_FA): migration ID, model revision and API version are reviewed together;
no destructive migration without backup/copy/verification and a rollback path. Release tags only after an
approved Gate.

## 1. Before every deploy

1. Fresh backup + sha256 (docs/ops/BACKUP_RESTORE.md section 4) and note the current state:
   `git rev-parse HEAD`, `manage.py showmigrations platform_core` (last applied migration per app).
2. CI green for the commit (`.github/workflows/ci.yml` or `tools/ci_local.sh` logs), including the migration
   round-trip (`backend/scripts/db_roundtrip.sh`: up -> zero -> up, schema diff empty).
3. Read the release notes: which migrations are new, are they reversible (all PHASE_00 migrations 0001-0006 are;
   the round-trip proves it), does the API contract version change.

## 2. Code-only rollback (no new migration in the release)

1. Redeploy the previous image / commit (`ALEEKHAN_BUILD_COMMIT` = previous sha).
2. Check `/api/v1/version` shows the previous commit and `/api/v1/health/ready` is ready.

## 3. Rollback with migrations

1. Stop writers (scale web/workers to 0).
2. With the NEW code still deployed (it contains the reverse operations), migrate back to the last migration
   of the previous release, per app: `manage.py migrate platform_core <previous_migration_name>`.
   Example PHASE_00: back to before integration = `manage.py migrate platform_core 0003`.
3. Deploy the previous code, run `ops/db/grants.sql`, start, check `/health/ready` (migrations up).
4. If a reverse migration is not possible or fails (data-destroying change), restore the pre-deploy backup
   into a new database instead (docs/ops/BACKUP_RESTORE.md section 4) - this is why step 1.1 is mandatory.

Notes:
- Reverse migrations that drop tables delete their data (e.g. 0004 removes the integration tables). The audit
  table is append-only: its reverse migration exists for the round-trip on throw-away databases; on a real
  database do not roll back past 0002 - restore from backup instead.
- The migration role is the OWNER role (docs/ops/DB_ROLES.md); the app role cannot run DDL by design.
- Outbox events created by the newer release remain in the table; their consumers are idempotent.

## 3a. PHASE_01 migrations 0007-0018 (01.7 rehearsal)

| Migration | Reverse | Data note |
|---|---|---|
| 0018 outbox DISCARDED + `document_orphan_cleanup` job | yes | DISCARDED events go back to DEAD_LETTER (the old code knows that state; the owner's discard stays in the audit trail); runs of the orphan job and its definition are removed |
| 0017 matrix v1.3 | yes | owner_admin loses document read/download, `matrix_version` 1.2; downloads already made stay audited |
| 0016 outbox provenance / ordering index | yes | provenance columns dropped |
| 0015 / 0014 matrix v1.2 / v1.1 | yes | owner grants and guard bodies of 0014 / 0008-0013 restored |
| 0011 engine (housekeeping job types) | **refused while job runs exist** (PROTECT FK, by design) | job runs and append-only audit integrity runs are evidence; a rollback below 0011 on a running system = restore from backup instead (section 3 step 4) |

Rehearsal: `ops/backup/rollback_rehearsal.sh <out-dir>` (throw-away `test_aleekhan_drill_rb_*` databases with
synthetic data). Scenario A (data, no job runs): `migrate platform_core 0010` succeeds, schema identical to a
fresh 0010, business rows kept, then forward to head with an empty schema diff. Scenario B (data + job runs):
the reverse stops at 0011 with `ProtectedError` and leaves a consistent state (schema identical to a fresh 0011,
rows kept); forward to head works. Evidence: `reports/phase-01/step-7/logs/rollback_rehearsal*`.

## 3b. PHASE_02 migrations 0019-0029 (02.7 rehearsal; 0029 added by the 02.8 Gate follow-up)

| Migration | Reverse | Data note |
|---|---|---|
| 0029 change-request one-open + expiry (REV-0290) | yes | `expires_at` dropped (EXPIRED rows stay EXPIRED); runs of `change_request_expiry_sweep` and its definition removed. Forward stops (count only) if an order has two open requests |
| 0028 code-rule `golden_summary` (REV-0244) | yes | derived display column dropped; lists recompute on read after a code rollback |
| 0027 matrix v2.2 (integration queue) | yes | steward / owner / viewer lose freshness / conflict grants; items stay |
| 0026 Planning source seed | yes while no batch / conflict references it; with batches the row is kept (PROTECT, nothing lost) | import batches, staging rows and conflict items stay |
| 0025 year numbers (`platform_number_counter`) + planning reject | yes (refused while a planning-rejected request exists) | the counter table is dropped and the 0023 sequences are re-created. **02.7 fix:** the forward re-positions each (kind, Jalali year) counter at the highest CU-/SO-/CR- number already issued, so rollback + forward never re-issues a number (before the fix the counters restarted at 1 and the next number collided with an issued one - found by this rehearsal) |
| 0023 / 0024 engine, matrix v2.1 | yes | |
| 0022 matrix v2.0 (PHASE_02 roles) | **refused while a PHASE_02 role is assigned** (PROTECT FK, by design) | rolling back a used matrix needs a compensation plan; on a running system = restore from backup (section 3 step 4) |
| 0019-0021 schema, guards, seed | only reachable after 0022 | the tables hold orders, serials and snapshots: never drop them on a live system |

Rehearsal: `ops/backup/rollback_rehearsal.sh` scenarios C and D. C (PHASE_01 data, PHASE_02 schema, no PHASE_02
business rows): head -> 0027 -> 0018 succeeds, schema identical to a fresh 0018, no `identity_*` / `commercial_*`
table or PHASE_02 function left, forward with an empty schema diff. D (PHASE_02 data): the reverse stops at
0022 (`IntegrityError` on `platform_role`), 0023-0028 reversed, schema identical to a fresh 0022, every PHASE_02
row and the serial counter kept; forward to head and `ops/backup/drill_verify_phase02.py` passes (gapless
serials, versions, snapshots, number counters, import batches). Evidence:
`reports/phase-02/step-7/logs/rollback_rehearsal.log`, `logs/rollback/rehearsal_report.json`.

## 3c. PHASE_03 integration migrations 0037-0038 (03.7 rehearsal)

| Migration | Reverse | Data note |
|---|---|---|
| 0038 DXF run retry (DEC-073 (a) PROVISIONAL) + matrix v3.2 | yes while every run is attempt 1; **refused once a re-queued attempt 2 exists** (the old three-column input key would be violated - by design, REV-0362) | `attempt_no` / `retry_of` dropped, rows kept; the grant `engineering.extraction_run.retry` and the permission removed, `engineering_approver` back to 3.1. A used retry history needs a compensation plan (or a restore from backup), never a silent delete |
| 0037 integration (tracker register columns, rule golden columns, `dxf_extraction` job type) | yes before the runner executed a run; **refused once an executed DXF run references its `dxf_extraction` job run** (FK) or an ACTIVE rule revision exists (CHECK) - by design | the register keys / golden columns are dropped (re-imported data would be needed after a forward); on a running system = restore from backup (section 3 step 4) |

Rehearsal: `ops/backup/rollback_rehearsal.sh` scenarios E and F (PHASE_03 data from `drill_seed.py`). E (a FAILED
DXF run re-queued as attempt 2): `migrate platform_core 0037` is refused (`IntegrityError`,
`uq_engineering_dxf_run_input`), the DB stays at head with every row, forward is clean and
`ops/backup/drill_verify_phase03.py` passes. F (no re-queue): `migrate platform_core 0036` reverses 0038 (rows
kept, schema identical to a fresh 0037) and stops at 0037 (`IntegrityError` on `platform_job_run`); forward to head
has an empty schema diff and the PHASE_03 invariants pass with every run at attempt 1. Pytest twin:
`test_phase03_step7_ops.py::test_rev0362_*`.

## 3d. PHASE_04 migrations 0039-0045 (04.7 rehearsal)

| Migration | Reverse | Data note |
|---|---|---|
| 0045 integration (Rahkaran item list + legacy BOM sources enabled, column-map table, `bom_import_dry_run` job type) | yes without a column map and without dry-run job runs; **refused while a legacy BOM column map exists** (`PHASE04_ROLLBACK_REFUSED`, by design: a decided / proposed map is engineering evidence) and, since 04.8 (REV-0461), **refused while any `bom_import_dry_run` job run exists** (also FAILED runs that left no map: the operator's dry-run history is never deleted silently) | both PHASE_04 sources are disabled again (rows kept), the job type (without runs) is removed, the column-map table is dropped |
| 0044 release pins (DEC-082 PROVISIONAL) | yes | pin columns dropped; packages keep their release events (0044 backfills from them on the way forward) |
| 0043 numbering of BOM / OPC / study | **refused once BOM / OPC / study numbers were drawn** (`ck_number_counter_kind`, `IntegrityError`) - by design | a used number series is never removed silently |
| 0042 matrix v4.0 (DEC-074) | **refused while a user holds a v4.0 role** (`PHASE04_MATRIX_ROLLBACK_REFUSED`) | a used matrix needs a compensation plan |
| 0039-0041 PHASE_04 tables + seed catalogue | **the 0041 reverse is refused while PHASE_04 rows exist** (`PHASE04_ROLLBACK_REFUSED` + table name) | on a running system = restore from backup (section 3 step 4) |

Rehearsal: `ops/backup/rollback_rehearsal.sh` scenarios G and H (PHASE_04 data from `drill_seed.py`). G (full
PHASE_04 set with a PROPOSED column map): `migrate platform_core 0038` is refused (`PHASE04_ROLLBACK_REFUSED`), the
seven PHASE_04 migrations stay applied, the schema equals a fresh head (nothing half-reversed), every row is kept,
forward is clean and `ops/backup/drill_verify_phase04.py` passes. H (no column map, no v4.0 role holder):
`migrate platform_core 0041` reverses 0045 and 0044 (both sources disabled, rows kept, schema identical to a fresh
0043) and stops at 0043 (`IntegrityError`, `ck_number_counter_kind`); forward to head has an empty schema diff and
the PHASE_04 invariants pass with the sources enabled again. Pytest twins: `test_phase04_migrations.py`
(`test_0045_reverse_is_refused_while_a_column_map_exists`,
`test_0045_reverse_is_refused_while_a_dry_run_job_run_exists` (04.8),
`test_reverse_is_refused_while_phase04_rows_exist_and_the_database_stays_at_the_head`,
`test_0042_reverse_is_refused_while_a_user_holds_a_v40_role`).

## 3e. PHASE_05 migrations 0046-0050 (05.7 rehearsal)

| Migration | Reverse | Data note |
|---|---|---|
| 0050 integration (planning input signals, repair needs) | yes while both tables are empty; **refused while a signal or a need exists** (`PHASE05_INTEGRATION_ROLLBACK_REFUSED`) | staging evidence and the planner's queue are never dropped silently |
| 0049 matrix v5.0 (DEC-084 PROVISIONAL) | **refused while a user holds `planning_manager`, `maintenance_officer` or `line_supervisor`** (`PHASE05_MATRIX_ROLLBACK_REFUSED`) | otherwise grants, the three roles and the 29 permissions are removed, re-used roles go back to their previous version, the 0042 guard bodies are restored byte-identically |
| 0046-0048 PHASE_05 tables, guards, seed catalogue | **the 0048 reverse is refused while any PHASE_05 row or `capacity_solve` job run exists** (`PHASE05_ROLLBACK_REFUSED` + table names) | on a running system = restore from backup (section 3 step 4) |

Rehearsal: `ops/backup/rollback_rehearsal.sh` scenarios I and J (PHASE_05 data from `drill_seed.py`). I (full
PHASE_05 set with signals and an OPEN repair need): `migrate platform_core 0045` is refused at the first step
(`PHASE05_INTEGRATION_ROLLBACK_REFUSED`), the five PHASE_05 migrations stay applied, the schema equals a fresh head,
every row is kept, forward is clean and `ops/backup/drill_verify_phase05.py` passes. J (no signals, no v5.0 role
holder): `migrate platform_core 0045` reverses 0050 and 0049 (matrix v5.0 permissions and roles gone, rows kept)
and stops at 0048 (`PHASE05_ROLLBACK_REFUSED`); the schema equals a fresh 0048; forward to head has an empty schema
diff and the PHASE_05 invariants pass with matrix v5.0 again. Pytest twins: `test_phase05_migrations.py`.

## 3f. PHASE_06 migrations 0051-0059 (06.7 rehearsal)

| Migration | Reverse | Data note |
|---|---|---|
| 0059 profile-revision decision guard | yes (drops the trigger and its function) | no data |
| 0058 integration (warehouse input signals, input needs) | yes while both tables are empty; **refused while a signal or a need exists** (`PHASE06_INTEGRATION_ROLLBACK_REFUSED`) | staging evidence and the warehouse queue are never dropped silently |
| 0057 count entry mark, 0055 same-as-of snapshot guard | yes | column / trigger only |
| 0056 unlotted opening (DEC-095 (c)) | **refused while an UNLOTTED lot exists** (`PHASE06_UNLOTTED_ROLLBACK_REFUSED`) | nothing is deleted |
| 0054 matrix v6.0 (DEC-094 APPROVED) | **refused while a user holds a v6.0 role** (`PHASE06_MATRIX_ROLLBACK_REFUSED`) | otherwise grants, the five roles and the 37 permissions are removed, re-used roles go back to their previous version, the 0049 guard bodies are restored |
| 0051-0053 PHASE_06 tables, guards, rollback guard | **the 0053 reverse is refused while any PHASE_06 row exists** (`PHASE06_ROLLBACK_REFUSED` + table names) | on a running system = restore from backup (section 3 step 4) |

Rehearsal: `ops/backup/rollback_rehearsal.sh` scenarios K and L (PHASE_06 data from `drill_seed.py`). K (engine set
with warehouse input signals): `migrate platform_core 0050` reverses 0059 and is refused at 0058
(`PHASE06_INTEGRATION_ROLLBACK_REFUSED`); 0051-0058 stay applied, the schema equals a fresh 0058, every row is kept,
forward is clean and `ops/backup/drill_verify_phase06.py` passes. L (builder rows only, no signals, no v6.0 role
holder): `migrate platform_core 0050` reverses 0059-0054 (matrix v6.0 permissions and roles gone, rows kept) and
stops at 0053 (`PHASE06_ROLLBACK_REFUSED`); the schema equals a fresh 0053; forward to head has an empty schema diff
and the stock invariants pass with matrix v6.0 again. Scenarios A-J seed no PHASE_06 rows and drain their PHASE_05
seed without the warehouse consumer (`DRILL_WAREHOUSE_CONSUMER=0`, a system on which PHASE_06 never ran); since head
is 0059, scenario I stops at 0050 and compares with a fresh 0050. Pytest twins: `test_phase06_migrations.py`,
`test_phase06_matrix.py`.

## 3g. PHASE_09 migrations 0900-0911 (09.7 rehearsal)

| Migration | Reverse | Data note |
|---|---|---|
| 0911 cancelled counts (09.7d) | yes, the 0904 texts as they were; **refused while a cancelled count exists** | the earlier tables have no place for who, when and why |
| 0910 planned work of a machine that is out of use (REV-1951) | yes, never refused: two guard texts of 0047 as they were | stored rows stay; while it is reversed, no new run is stored if a retired machine has planned work |
| 0909 delivery states of serials and orders | yes, every function text as it was; **refused while a serial or an order is in a delivery state** | forward brings older departures along |
| 0906-0908 picks, departures, proofs, returns, closing rows | **the 0908 reverse is refused while a delivery row exists** | goods that have left cannot be forgotten |
| 0903-0905 receipts, stock ledger, counts | **the 0905 reverse is refused while a stock row exists** | - |
| 0900-0902 locations, sales documents, shipments | **the 0902 reverse is refused while a row exists** | - |

All five refusals say `PHASE09_ROLLBACK_REFUSED` and name the tables. On a running system that uses PHASE_09 the way back
is a restore from backup (section 3 step 4) or a code-only rollback. No permission is seeded by these migrations.

Rehearsal: `ops/backup/rollback_rehearsal.sh` scenarios M and N. M (everything, with deliveries): `migrate platform_core
0811` reverses 0911 and 0910 and is refused at 0909, the DB stays there, every row is kept, forward is clean and
`ops/backup/drill_verify_phase09.py` passes. N (documents and stock, nothing picked or gone): 0911-0906 are reversed and
0905 refuses; the schema equals a fresh 0905; forward to head has an empty schema diff and the stock invariants pass.
Scenarios A-L seed no PHASE_09 rows and pass through 0911-0900 on their way down. No scenario has a cancelled count:
it stops the way back at 0911 already, which the pytest twin shows. Pytest twin: `test_phase09_migrations.py`.

## 4. Frontend rollback

The UI is a static bundle served by the reverse proxy: redeploy the previous `frontend/dist` (its file hashes
are recorded by the CI `artifacts` stage, `frontend-dist.sha256`).

## 5. After any rollback

Record: time stopped / restored, commit before and after, migrations before and after, backup sha256 used (if
any), checks run. A rollback in staging/prod is reported to the employer.
